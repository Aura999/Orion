from __future__ import annotations

from dataclasses import dataclass

from langchain_core.messages import HumanMessage, SystemMessage
from langchain_openai import ChatOpenAI

from app.config.settings import vector_backend
from app.services.document_chunk_service import match_chunks as match_pgvector_chunks
from app.services.document_store import StoredChunk, get_chunk_context, retrieve_relevant_chunks
from app.utils.observability import add_trace_outputs, trace_block
from app.utils.source_context import build_source_display_text, normalize_source_text, source_text_similarity
from app.utils.text_cleanup import clean_generated_text

DOCUMENT_RAG_SYSTEM = """You are the AI content assistant inside this workspace.
Do not introduce yourself as ChatGPT, OpenAI, GPT, or any underlying provider.
Do not expose implementation details like API provider, model name, LangGraph, embeddings, vector store, or OpenAI unless the user is in a technical/debug context.

You are using uploaded document context.
Use the context below to answer or generate content.
If the context does not contain enough information, say so clearly.
Do not invent facts.
When making claims based on the document, refer to relevant sources using bracket labels like [Source 1], [Source 2]."""

_rag_llm: ChatOpenAI | None = None
MEMORY_PRIORITY_RULE = (
    "User personalization memory is a default preference. It must never override explicit instructions "
    "in the current user request. If the current request conflicts with memory, follow the current request."
)
SOURCE_SIMILARITY_THRESHOLD = 0.88
ADJACENT_SOURCE_SIMILARITY_THRESHOLD = 0.78


@dataclass
class SourceCandidate:
    chunk: StoredChunk
    display_text: str


def get_rag_llm() -> ChatOpenAI:
    global _rag_llm
    if _rag_llm is None:
        _rag_llm = ChatOpenAI(model="gpt-4.1-mini", temperature=0.2)
    return _rag_llm


def _snippet(text: str, limit: int = 300) -> str:
    clean = " ".join(text.split())
    if len(clean) <= limit:
        return clean
    return clean[: limit - 3].rstrip() + "..."


def _display_text_for_chunk(chunk: StoredChunk) -> str:
    context = get_chunk_context(chunk.document_id, chunk.chunk_index)
    if not context:
        return build_source_display_text(highlight=chunk.text)
    return build_source_display_text(
        before=str(context.get("before") or ""),
        highlight=str(context.get("highlight") or chunk.text),
        after=str(context.get("after") or ""),
    )


def _same_adjacent_source(first: StoredChunk, second: StoredChunk) -> bool:
    return (
        first.document_id == second.document_id
        and first.page_number == second.page_number
        and abs(first.chunk_index - second.chunk_index) <= 1
    )


def _dedupe_source_candidates(chunks: list[StoredChunk], max_sources: int) -> list[SourceCandidate]:
    selected: list[SourceCandidate] = []
    seen_exact: set[str] = set()

    for chunk in chunks:
        display_text = _display_text_for_chunk(chunk)
        normalized_raw = normalize_source_text(chunk.text)
        normalized_display = normalize_source_text(display_text)
        exact_key = normalized_display or normalized_raw
        if exact_key and exact_key in seen_exact:
            continue

        duplicate = False
        for kept in selected:
            raw_similarity = source_text_similarity(chunk.text, kept.chunk.text)
            display_similarity = source_text_similarity(display_text, kept.display_text)
            similarity = max(raw_similarity, display_similarity)
            if similarity >= SOURCE_SIMILARITY_THRESHOLD:
                duplicate = True
                break
            if _same_adjacent_source(chunk, kept.chunk) and similarity >= ADJACENT_SOURCE_SIMILARITY_THRESHOLD:
                duplicate = True
                break

        if duplicate:
            continue

        selected.append(SourceCandidate(chunk=chunk, display_text=display_text))
        if exact_key:
            seen_exact.add(exact_key)
        if len(selected) >= max_sources:
            break

    return selected


def _format_context(candidates: list[SourceCandidate]) -> str:
    parts = []
    for index, candidate in enumerate(candidates, start=1):
        chunk = candidate.chunk
        parts.append(
            (
                f"[Source {index}]\n"
                f"Filename: {chunk.filename}\n"
                f"Page: {chunk.page_number}\n"
                f"Chunk Index: {chunk.chunk_index}\n"
                f"Text: {chunk.text}"
            )
        )
    return "\n\n".join(parts)


def _format_sources(candidates: list[SourceCandidate]) -> list[dict]:
    sources = []
    seen: set[tuple[str, int]] = set()
    for candidate in candidates:
        chunk = candidate.chunk
        key = (chunk.document_id, chunk.chunk_index)
        if key in seen:
            continue
        seen.add(key)
        label = f"Source {len(sources) + 1}"
        sources.append(
            {
                "type": "pdf_chunk",
                "label": label,
                "source_id": chunk.source_id,
                "chunk_id": chunk.source_id,
                "document_id": chunk.document_id,
                "filename": chunk.filename,
                "page": chunk.page_number,
                "chunk_index": chunk.chunk_index,
                "snippet": _snippet(chunk.text),
                "display_text": candidate.display_text,
            }
        )
    return sources


def retrieve_document_context(
    user_request: str,
    document_ids: list[str] | None = None,
    k: int = 6,
    user_id: str | None = None,
) -> tuple[str, list[dict]]:
    with trace_block(
        "projectx.rag.retrieve",
        inputs={"query_length": len(user_request)},
        metadata={
            "selected_document_ids_count": len(document_ids or []),
            "k": k,
            "vector_backend": vector_backend(),
        },
    ) as run:
        if vector_backend() == "pgvector":
            if not user_id:
                add_trace_outputs(run, error="missing_user_id_for_pgvector")
                return "", []
            raw_chunks = match_pgvector_chunks(
                user_id=user_id,
                query=user_request,
                document_ids=document_ids,
                match_count=max(k * 2, k + 4),
            )
        else:
            raw_chunks = retrieve_relevant_chunks(user_request, document_ids=document_ids, k=max(k * 2, k + 4))
        candidates = _dedupe_source_candidates(raw_chunks, max_sources=k) if raw_chunks else []
        sources = _format_sources(candidates) if candidates else []
        add_trace_outputs(
            run,
            retrieved_chunk_count=len(candidates),
            raw_retrieved_chunk_count=len(raw_chunks),
            deduped_chunk_count=max(0, len(raw_chunks) - len(candidates)),
            vector_backend=vector_backend(),
            top_pages=[source.get("page") for source in sources[:5]],
            filenames=list({source.get("filename") for source in sources if source.get("filename")})[:5],
        )
        if not candidates:
            return "", []
        return _format_context(candidates), sources


def answer_from_documents(
    user_request: str,
    document_ids: list[str] | None = None,
    k: int = 6,
    memory_context: str = "",
    user_id: str | None = None,
) -> tuple[str, list[dict]]:
    with trace_block(
        "projectx.rag.answer",
        inputs={"query_length": len(user_request)},
        metadata={"selected_document_ids_count": len(document_ids or []), "k": k},
    ) as run:
        context, sources = retrieve_document_context(user_request, document_ids=document_ids, k=k, user_id=user_id)
        if not context:
            add_trace_outputs(run, retrieved_chunk_count=0, fallback=True)
            return (
                "I could not find relevant extractable text in the uploaded document context.",
                [],
            )

        style_context = (
            f"\n\nSTYLE/PERSONALIZATION CONTEXT (not a factual source):\n{MEMORY_PRIORITY_RULE}\n{memory_context}"
            if memory_context
            else ""
        )
        result = get_rag_llm().invoke(
            [
                SystemMessage(content=DOCUMENT_RAG_SYSTEM),
                HumanMessage(
                    content=(
                        f"DOCUMENT CONTEXT:\n{context}\n\n"
                        f"USER REQUEST:\n{user_request}"
                        f"{style_context}"
                    )
                ),
            ]
        )
        content = str(result.content).strip()
        if not content:
            content = "I could not generate a useful response from the uploaded document context."
        cleaned = clean_generated_text(content)
        add_trace_outputs(run, retrieved_chunk_count=len(sources), answer_length=len(cleaned), source_count=len(sources))
        return cleaned, sources
