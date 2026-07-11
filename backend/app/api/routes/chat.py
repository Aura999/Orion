import json
import logging
import re
import asyncio
from datetime import date, datetime
from typing import Literal
from uuid import uuid4

from anyio import fail_after, to_thread
from fastapi import APIRouter, BackgroundTasks, Depends, status
from fastapi.responses import JSONResponse
from fastapi.responses import StreamingResponse
from langchain_core.messages import HumanMessage, SystemMessage
from langchain_openai import ChatOpenAI

from app.agents.blog_agent import app as graph_app
from app.config.settings import vector_backend
from app.config.user_profile import DEFAULT_USER_ID, DEFAULT_USER_PROFILE, format_user_profile_context
from app.schemas.chat import ChatRequest
from app.services.auth_service import CurrentUser, get_current_user
from app.services.conversation_service import (
    create_message as persist_conversation_message,
    ensure_conversation_for_message,
    is_enabled as conversation_persistence_enabled,
)
from app.services.evaluation_service import EvaluationRecord, evaluate_output, link_evaluation_to_message, update_evaluation_revision
from app.services.document_chunk_service import resolve_supabase_document_ids
from app.services.document_store import has_documents, missing_document_ids
from app.services.memory_store import (
    MemoryRecord,
    add_memory,
    forget_memory,
    format_memory_context,
    list_memories,
    search_memories,
)
from app.services.rag_service import DOCUMENT_RAG_SYSTEM, answer_from_documents, get_rag_llm, retrieve_document_context
from app.services.revision_service import revise_answer_once, should_auto_revise
from app.utils.text_cleanup import clean_generated_text, polish_markdown
from app.utils.observability import add_trace_outputs, safe_metadata, trace_block

router = APIRouter(prefix="/api", tags=["chat"])
logger = logging.getLogger(__name__)

TIMEOUT_SECONDS = 180
MEMORY_PRIORITY_RULE = (
    "User personalization memory is a default preference. It must never override explicit instructions "
    "in the current user request. If the current request conflicts with memory, follow the current request."
)
Intent = Literal[
    "casual_chat",
    "clarification_or_planning",
    "generate_content",
    "edit_or_refine_content",
    "document_qa_or_generation",
    "identity_question",
]
INTENTS: set[str] = {
    "casual_chat",
    "clarification_or_planning",
    "generate_content",
    "edit_or_refine_content",
    "document_qa_or_generation",
    "identity_question",
}
IDENTITY_REQUEST_TERMS = {
    "who are you",
    "who are u",
    "who r you",
    "who r u",
    "what are you",
    "what r you",
    "are you chatgpt",
    "are u chatgpt",
    "are you gpt",
    "are u gpt",
    "are you openai",
    "are u openai",
    "what model",
    "which model",
    "model are you",
    "model r u",
}
DOCUMENT_REQUEST_TERMS = {
    "summarize this",
    "summarize it",
    "summarise this",
    "summarise it",
    "this pdf",
    "the pdf",
    "this document",
    "the document",
    "uploaded file",
    "uploaded document",
    "from this report",
    "from this document",
    "from the report",
    "based on this pdf",
    "based on this document",
    "use this document",
    "use the document",
    "extract insights",
    "key insights",
    "key points",
    "what does page",
    "page ",
}

CLASSIFIER_SYSTEM = """You are an intent classifier for a content-generation chatbot.

Classify the user's message into exactly one of these intents:
- casual_chat: greetings, small talk, capability questions, identity questions.
- clarification_or_planning: the user wants help, ideas, options, planning, or has an ambiguous content goal but has not clearly asked for a finished draft.
- generate_content: the user clearly asks to write, generate, create, draft, or make a specific piece of content.
- edit_or_refine_content: the user asks to revise, shorten, rewrite, improve, change tone, add hooks, or transform existing content.
- document_qa_or_generation: the user asks to summarize, answer questions about, extract insights from, compare arguments in, or generate content using an uploaded PDF/document/report/file.
- identity_question: the user asks who/what the assistant is, whether it is ChatGPT/OpenAI/GPT, or what model/provider powers it.

Return only the intent label and nothing else."""

ASSISTANT_PERSONA = """You are the AI content assistant inside this workspace.
You help users brainstorm, write, refine, summarize documents, reason over uploaded PDFs, and generate source-grounded content.
Do not introduce yourself as ChatGPT, OpenAI, GPT, or any underlying provider.
If asked who you are, describe yourself as this app's AI content assistant.
If asked what you can do, explain your product capabilities.
Keep replies concise, friendly, and useful.
Do not expose implementation details like API provider, model name, LangGraph, embeddings, vector store, or OpenAI unless the user is in a technical/debug context."""

CONVERSATION_SYSTEM = f"""{ASSISTANT_PERSONA}

For casual chat, answer naturally and briefly.
For planning or ambiguous content requests, ask one useful follow-up question or suggest a few format options.
Do not write a full long-form article unless the user clearly requested generation."""

REFINE_SYSTEM = f"""{ASSISTANT_PERSONA}

You refine existing content for a content-generation chatbot.

Follow the user's edit instruction closely.
Preserve the original meaning unless the user asks to change it.
Do not insert placeholder reference language such as "Full reference list available upon request",
"selected references from original list", "references omitted for brevity", "sources available on request",
or "full citations available upon request".
If valid references are present in the original content, preserve valid references when appropriate.
If shortening references for an executive summary, use a clean "Selected References" heading with real reference items.
Never say references, sources, or citations are "available upon request".
If references are removed for brevity, do not include a fake placeholder.
Return only the revised content."""

IDENTITY_RESPONSE = (
    "I'm your AI content assistant inside this workspace. I can help you brainstorm, write, refine, "
    "summarize PDFs, reason over documents, and generate source-grounded content."
)

MODEL_IDENTITY_RESPONSE = (
    "I'm the AI assistant powering this app. I use language models behind the scenes, but my role here "
    "is to help you create, refine, summarize, and reason over content."
)

CAPABILITY_RESPONSE = (
    "I can help you brainstorm ideas, write blogs and LinkedIn posts, draft newsletters or threads, "
    "summarize PDFs, extract insights, create source-grounded content, and refine existing drafts."
)

_chat_llm: ChatOpenAI | None = None


def get_chat_llm() -> ChatOpenAI:
    global _chat_llm
    if _chat_llm is None:
        _chat_llm = ChatOpenAI(model="gpt-4.1-mini", temperature=0)
    return _chat_llm


def _build_initial_state(topic: str) -> dict:
    return {
        "topic": topic,
        "memory_context": "",
        "request_constraints": "",
        "as_of": date.today().isoformat(),
        "mode": "",
        "needs_research": False,
        "queries": [],
        "evidence": [],
        "plan": None,
        "recency_days": 0,
        "sections": [],
        "merged_md": "",
        "md_with_placeholders": "",
        "image_specs": [],
        "final": "",
        "sources": [],
    }


def _timestamp() -> str:
    return datetime.utcnow().isoformat() + "Z"


def _success_response(
    intent: Intent,
    topic: str,
    content: str,
    sources: list[dict] | None = None,
    request_id: str | None = None,
) -> dict:
    return {
        "success": True,
        "intent": intent,
        "topic": topic,
        "content": content,
        "sources": sources or [],
        "generated_at": _timestamp(),
        "request_id": request_id,
    }


def _route_type_for_intent(intent: str | None, sources: list[dict] | None = None) -> str:
    if intent == "document_qa_or_generation":
        return "rag"
    if intent == "generate_content":
        return "blog"
    if intent == "edit_or_refine_content":
        return "refinement"
    if sources and any(source.get("type") == "pdf_chunk" for source in sources):
        return "rag"
    return "chat"


def _sse_event(payload: dict) -> str:
    return f"data: {json.dumps(payload, ensure_ascii=False)}\n\n"


def _source_summary(sources: list[dict] | None) -> dict:
    source_list = sources or []
    return {
        "source_count": len(source_list),
        "source_types": sorted({str(source.get("type") or "unknown") for source in source_list}),
        "pages": [source.get("page") for source in source_list[:8] if source.get("page") is not None],
        "filenames": list({source.get("filename") for source in source_list if source.get("filename")})[:8],
    }


def _evaluate_generated_output(
    *,
    request_id: str,
    user_id: str | None = None,
    user_query: str,
    assistant_output: str,
    route_type: str,
    intent: str,
    sources: list[dict] | None = None,
    memory_context_present: bool = False,
    generation_metadata: dict | None = None,
    revision_metadata: dict | None = None,
    parent_run=None,
) -> EvaluationRecord | None:
    try:
        record = evaluate_output(
            request_id=request_id,
            user_id=user_id,
            user_query=user_query,
            assistant_output=assistant_output,
            route_type=route_type,
            intent=intent,
            sources=sources,
            memory_context_present=memory_context_present,
            retrieved_context_summary=_source_summary(sources),
            generation_metadata=generation_metadata or {},
            revision_metadata=revision_metadata,
        )
        if record is not None:
            add_trace_outputs(
                parent_run,
                evaluation_overall=record.scores.overall,
                evaluation_passed=record.passed,
                evaluation_flags=record.flags,
            )
            return record
        return None
    except Exception as exc:
        logger.warning("Evaluation integration failed request_id=%s route_type=%s error=%s", request_id, route_type, exc)
        return None


def _evaluation_metadata(record: EvaluationRecord | None) -> dict | None:
    if record is None:
        return None
    scores = record.scores.model_dump() if hasattr(record.scores, "model_dump") else dict(record.scores)
    metadata = {
        "evaluation_id": record.evaluation_id,
        "passed": record.passed,
        "scores": {
            "overall": scores.get("overall"),
            "instruction_following": scores.get("instruction_following"),
            "grounding": scores.get("grounding"),
            "structure": scores.get("structure"),
            "citation_quality": scores.get("citation_quality"),
            "completeness": scores.get("completeness"),
            "conciseness": scores.get("conciseness"),
        },
        "flags": record.flags or [],
        "summary": record.summary or "",
        "recommendations": record.recommendations or [],
        "model": record.model,
        "created_at": record.created_at,
    }
    if record.revision:
        metadata["revision"] = record.revision
    return metadata


async def _evaluate_record_for_stream(**kwargs) -> EvaluationRecord | None:
    record = await to_thread.run_sync(lambda: _evaluate_generated_output(**kwargs))
    return record


async def _evaluate_for_stream(**kwargs) -> dict | None:
    record = await _evaluate_record_for_stream(**kwargs)
    return _evaluation_metadata(record)


async def _maybe_revise_for_stream(
    *,
    request_id: str,
    user_id: str | None = None,
    user_query: str,
    assistant_output: str,
    route_type: str,
    intent: str,
    sources: list[dict] | None = None,
    memory_context: str | None = None,
    memory_context_present: bool = False,
    generation_metadata: dict | None = None,
    parent_run=None,
) -> tuple[str, dict | None, dict]:
    initial_record = await _evaluate_record_for_stream(
        request_id=request_id,
        user_id=user_id,
        user_query=user_query,
        assistant_output=assistant_output,
        route_type=route_type,
        intent=intent,
        sources=sources,
        memory_context_present=memory_context_present,
        generation_metadata=generation_metadata or {},
    )
    decision = should_auto_revise(initial_record, route_type)
    if not initial_record or not decision.should_revise:
        if initial_record:
            add_trace_outputs(
                parent_run,
                auto_revision_triggered=False,
                auto_revision_reason=decision.reason,
                evaluation_attached=True,
                evaluation_overall=initial_record.scores.overall,
            )
        return assistant_output, _evaluation_metadata(initial_record), {
            "attempted": False,
            "triggered": False,
            "reason": decision.reason,
        }

    add_trace_outputs(
        parent_run,
        auto_revision_triggered=True,
        auto_revision_reason=decision.reason,
        initial_evaluation_id=initial_record.evaluation_id,
        initial_overall=initial_record.scores.overall,
    )
    try:
        revision_result = await to_thread.run_sync(
            lambda: revise_answer_once(
                user_prompt=user_query,
                original_answer=assistant_output,
                evaluation=initial_record,
                route_type=route_type,
                sources=sources,
                memory_context=memory_context,
            )
        )
    except Exception as exc:
        logger.warning("Auto-revision failed request_id=%s route_type=%s error=%s", request_id, route_type, exc)
        evaluation = _evaluation_metadata(initial_record) or {}
        evaluation["revision"] = {
            "auto_revised": False,
            "attempted": True,
            "revision_passes": 0,
            "initial_evaluation_id": initial_record.evaluation_id,
            "initial_overall": initial_record.scores.overall,
            "reason": decision.reason,
            "error": "revision_failed",
        }
        add_trace_outputs(parent_run, auto_revision_failed=True, auto_revision_error=type(exc).__name__)
        return assistant_output, evaluation, {
            "attempted": True,
            "triggered": True,
            "revised": False,
            "reason": decision.reason,
        }

    revision_metadata = {
        "auto_revised": True,
        "attempted": True,
        "revision_passes": 1,
        "initial_evaluation_id": initial_record.evaluation_id,
        "initial_overall": initial_record.scores.overall,
        "reason": decision.reason,
        "revision_summary": revision_result.revision_summary,
        "revision_model": revision_result.model,
        "created_at": revision_result.created_at,
    }
    final_record = await _evaluate_record_for_stream(
        request_id=request_id,
        user_id=user_id,
        user_query=user_query,
        assistant_output=revision_result.revised_text,
        route_type=route_type,
        intent=intent,
        sources=sources,
        memory_context_present=memory_context_present,
        generation_metadata={**(generation_metadata or {}), "auto_revision": True},
        revision_metadata={
            **revision_metadata,
            "final_overall": None,
        },
    )
    if final_record:
        revision_metadata["final_evaluation_id"] = final_record.evaluation_id
        revision_metadata["final_overall"] = final_record.scores.overall
        final_record.revision = revision_metadata
        try:
            await to_thread.run_sync(lambda: update_evaluation_revision(final_record.evaluation_id, revision_metadata))
        except Exception as exc:
            logger.warning("Could not update final evaluation revision metadata request_id=%s: %s", request_id, exc)
        evaluation = _evaluation_metadata(final_record)
        add_trace_outputs(
            parent_run,
            auto_revision_completed=True,
            final_evaluation_id=final_record.evaluation_id,
            final_overall=final_record.scores.overall,
        )
    else:
        evaluation = _evaluation_metadata(initial_record) or {}
        evaluation["revision"] = {
            **revision_metadata,
            "auto_revised": True,
            "final_evaluation_unavailable": True,
        }
        add_trace_outputs(parent_run, auto_revision_completed=True, final_evaluation_unavailable=True)

    return revision_result.revised_text, evaluation, {
        "attempted": True,
        "triggered": True,
        "revised": True,
        "reason": decision.reason,
    }


def _schedule_evaluation(background_tasks: BackgroundTasks | None = None, **kwargs) -> None:
    if background_tasks is not None:
        background_tasks.add_task(_evaluate_generated_output, **kwargs)
        return

    try:
        asyncio.create_task(asyncio.to_thread(_evaluate_generated_output, **kwargs))
    except RuntimeError:
        logger.warning("No running event loop available for background evaluation; running inline as fallback.")
        _evaluate_generated_output(**kwargs)


def _missing_document_message() -> str:
    return (
        "I cannot access the selected PDF context. The document may have been deleted from local storage "
        "or the saved document metadata could not be recovered. Upload the PDF again to restore it."
    )


def _selected_documents_available(document_ids: list[str] | None, user_id: str) -> bool:
    if vector_backend() == "pgvector":
        try:
            return bool(resolve_supabase_document_ids(user_id, document_ids))
        except Exception as exc:
            logger.warning("Could not check pgvector document availability error=%s", type(exc).__name__)
            return False
    return has_documents(document_ids)


def _stream_chat_llm(system_prompt: str, user_prompt: str, llm: ChatOpenAI | None = None):
    model = llm or get_chat_llm()
    for chunk in model.stream(
        [
            SystemMessage(content=system_prompt),
            HumanMessage(content=user_prompt),
        ]
    ):
        content = getattr(chunk, "content", "")
        if content:
            yield clean_generated_text(str(content))


def _prompt_with_memory(user_prompt: str, memory_context: str) -> str:
    if not memory_context:
        return user_prompt
    return (
        f"{memory_context}\n\n"
        f"{MEMORY_PRIORITY_RULE}\n"
        "Apply the personalization context only to style, structure, tone, and format. "
        "Do not treat it as factual evidence.\n\n"
        f"{user_prompt}"
    )


def _prompt_with_profile_and_memory(user_prompt: str, memory_context: str) -> str:
    prompt = f"{format_user_profile_context()}\n\n{user_prompt}"
    return _prompt_with_memory(prompt, memory_context)


def _memory_context_for(user_input: str, user_id: str = DEFAULT_USER_ID) -> str:
    with trace_block(
        "projectx.memory.retrieve",
        inputs={"query_length": len(user_input)},
        metadata={"user_id": user_id},
    ) as run:
        try:
            results = search_memories(user_id, user_input, top_k=5)
            add_trace_outputs(run, retrieved_memory_count=len(results))
            return format_memory_context(results, limit=5)
        except Exception as exc:
            logger.warning("Semantic memory retrieval failed: %s", exc)
            add_trace_outputs(run, error=type(exc).__name__)
            return ""


def _clean_memory_text(user_input: str) -> str:
    text = user_input.strip()
    patterns = [
        r"^remember\s+(?:that\s+)?",
        r"^from now on,?\s+",
        r"^going forward,?\s+",
        r"^for my content,?\s+",
        r"^for future\s+(?:content|blogs|posts)?,?\s+",
    ]
    for pattern in patterns:
        text = re.sub(pattern, "", text, flags=re.IGNORECASE).strip()
    return text.rstrip(". ")


def _infer_memory_command(user_input: str) -> tuple[str, str | None]:
    normalized = " ".join(user_input.lower().split())
    if re.search(r"\b(what do you remember|list my saved memories|show my memory|show my memories|what are my writing preferences)\b", normalized):
        return "list", None
    if re.match(r"^(forget|delete|remove)\b", normalized) and re.search(r"\b(memory|preference|remember|saved)\b", normalized):
        query = re.sub(r"^(forget|delete|remove)\s+(?:my\s+)?(?:memory\s+)?(?:about\s+|that\s+|the\s+saved\s+preference\s+about\s+)?", "", user_input, flags=re.IGNORECASE).strip()
        return "forget", query or user_input
    if re.match(r"^(remember\s+(?:that\s+)?|from now on\b|going forward\b|for my content\b|for future\b)", normalized):
        return "add", _clean_memory_text(user_input)
    durable_patterns = [
        r"\bi prefer\b",
        r"\bi usually like\b",
        r"\bmy audience is\b",
        r"\bmy target audience is\b",
        r"\bmy brand voice is\b",
    ]
    if any(re.match(pattern, normalized) for pattern in durable_patterns) and len(user_input) <= 240:
        return "add", _clean_memory_text(user_input)
    return "none", None


def _format_memory_list(memories: list[MemoryRecord]) -> str:
    if not memories:
        return "I do not have any saved memories for you yet."
    grouped: dict[str, list[MemoryRecord]] = {}
    for memory in memories:
        grouped.setdefault(memory.category, []).append(memory)
    lines = ["Here is what I remember:"]
    for category in sorted(grouped):
        title = category.replace("_", " ").title()
        lines.append(f"\n**{title}**")
        for memory in grouped[category]:
            lines.append(f"- {memory.text}")
    return "\n".join(lines)


def _normalize_profile_text(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", text.lower()).strip()


def _looks_like_local_profile_question(user_input: str) -> bool:
    normalized = _normalize_profile_text(user_input)
    local_name = _normalize_profile_text(str(DEFAULT_USER_PROFILE["name"]))
    profile_patterns = [
        r"\bwho am i\b",
        r"\bdo you know me\b",
        r"\bdo u know me\b",
        r"\bwhat do you know about me\b",
        r"\bwhat do u know about me\b",
        r"\bwhat is my profile\b",
        r"\bshow my profile\b",
        r"\bmy profile\b",
    ]
    if any(re.search(pattern, normalized) for pattern in profile_patterns):
        return True
    if local_name in normalized and re.search(r"\b(who is|who s|do you know who is|do u know who is|know who)\b", normalized):
        return True
    return False


def _local_profile_response(user_input: str, user_id: str = DEFAULT_USER_ID) -> str:
    normalized = _normalize_profile_text(user_input)
    local_name = str(DEFAULT_USER_PROFILE["name"])
    local_name_normalized = _normalize_profile_text(local_name)

    if "who is" in normalized and local_name_normalized not in normalized:
        return (
            f"I only have a local workspace profile for {local_name}. "
            "I cannot identify other people from local profile data, and I am not using web lookup here."
        )

    memories = list_memories(user_id)
    lines = [
        f"Yes - in this ProjectX local workspace, **{local_name}** refers to you.",
        "",
        "Local profile:",
        f"- Name: {DEFAULT_USER_PROFILE['name']}",
        f"- Role: {DEFAULT_USER_PROFILE['role']}",
        f"- Workspace: {DEFAULT_USER_PROFILE['workspace']}",
        "",
        "This is local workspace context, not public web knowledge.",
    ]
    if memories:
        lines.append("")
        lines.append("Saved personalization memories:")
        for memory in memories[:5]:
            lines.append(f"- {memory.text}")
    else:
        lines.append("")
        lines.append("I do not have any saved personalization memories beyond this local profile yet.")
    return "\n".join(lines)


def _looks_sensitive_memory(text: str) -> bool:
    normalized = text.lower()
    sensitive_terms = {"password", "api key", "secret key", "token", "ssn", "social security", "credit card"}
    if any(term in normalized for term in sensitive_terms):
        return True
    if re.search(r"\b\d{3}-\d{2}-\d{4}\b", text):
        return True
    if re.search(r"\b[\w.+-]+@[\w-]+\.[\w.-]+\b", text):
        return True
    return False


def _handle_memory_command(user_input: str, user_id: str = DEFAULT_USER_ID) -> str | None:
    command, value = _infer_memory_command(user_input)
    if command == "none":
        return None
    logger.info("Memory command detected: %s", command)
    with trace_block(
        "projectx.memory.command",
        inputs={"command_type": command, "input_length": len(user_input)},
        metadata={"user_id": user_id, "command_type": command},
    ) as run:
        response = _execute_memory_command(command, value, user_input, user_id)
        add_trace_outputs(run, response_length=len(response or ""))
        return response


def _execute_memory_command(command: str, value: str | None, user_input: str, user_id: str) -> str:
    if command == "list":
        memories = list_memories(user_id)
        return _format_memory_list(memories)

    if command == "forget":
        forgotten, memory = forget_memory(user_id, value or user_input)
        if forgotten and memory:
            return f"Forgot this saved preference: {memory.text}"
        return "I could not find a matching saved memory to forget."

    if command == "add":
        memory_text = (value or "").strip()
        if not memory_text:
            return "I could not find a clear preference to remember."
        if _looks_sensitive_memory(memory_text):
            logger.info("Memory command skipped because content appears sensitive.")
            return "I did not save that because it looks like sensitive information."
        memory = add_memory(memory_text, user_id=user_id, source="explicit")
        return f"Saved this memory under **{memory.category.replace('_', ' ')}**: {memory.text}"

    return None


def _maybe_auto_capture_memory(user_input: str, has_document_context: bool, user_id: str = DEFAULT_USER_ID) -> None:
    if has_document_context:
        logger.info("Memory extraction skipped because request includes document context.")
        return
    command, value = _infer_memory_command(user_input)
    if command != "add" or not value:
        normalized = " ".join(user_input.lower().split())
        durable_patterns = [
            r"\bi prefer\b",
            r"\bi usually like\b",
            r"\bfor future\b",
            r"\bgoing forward\b",
            r"\bfrom now on\b",
            r"\bmy audience is\b",
            r"\bmy target audience is\b",
            r"\bmy brand voice is\b",
        ]
        if len(user_input) <= 260 and any(re.search(pattern, normalized) for pattern in durable_patterns):
            value = _clean_memory_text(user_input)
        else:
            return
    if not value:
        return
    try:
        if _looks_sensitive_memory(value):
            logger.info("Memory extraction skipped because content appears sensitive.")
            return
        add_memory(value, user_id=user_id, source="auto")
    except Exception as exc:
        logger.warning("Automatic semantic memory capture failed: %s", exc)


def classify_intent(user_input: str) -> Intent:
    with trace_block(
        "projectx.intent.resolve",
        inputs={"input_length": len(user_input)},
        metadata={"classifier": "llm_with_keyword_guards"},
    ) as run:
        try:
            result = get_chat_llm().invoke(
                [
                    SystemMessage(content=CLASSIFIER_SYSTEM),
                    HumanMessage(content=user_input),
                ]
            )
            label = str(result.content).strip().lower()
            if label in INTENTS:
                add_trace_outputs(run, intent=label)
                return label  # type: ignore[return-value]
        except Exception as exc:
            add_trace_outputs(run, fallback=True, error=type(exc).__name__)
        add_trace_outputs(run, intent="clarification_or_planning", fallback=True)
        return "clarification_or_planning"


def _looks_like_identity_question(user_input: str) -> bool:
    normalized = user_input.strip().lower()
    return any(term in normalized for term in IDENTITY_REQUEST_TERMS)


def _looks_like_capability_question(user_input: str) -> bool:
    normalized = user_input.strip().lower()
    return any(term in normalized for term in {"what can you do", "what can u do", "help me do", "your capabilities"})


def _looks_like_document_request(user_input: str) -> bool:
    normalized = user_input.strip().lower()
    return any(term in normalized for term in DOCUMENT_REQUEST_TERMS)


def resolve_intent(user_input: str) -> Intent:
    if _looks_like_identity_question(user_input):
        return "identity_question"
    intent = classify_intent(user_input)
    if _looks_like_document_request(user_input):
        return "document_qa_or_generation"
    return intent


def identity_response(user_input: str) -> str:
    normalized = user_input.strip().lower()
    if "what model" in normalized or "which model" in normalized or "model are you" in normalized or "model r u" in normalized:
        return MODEL_IDENTITY_RESPONSE
    if "chatgpt" in normalized or "openai" in normalized or "gpt" in normalized:
        return MODEL_IDENTITY_RESPONSE
    if _looks_like_capability_question(user_input):
        return CAPABILITY_RESPONSE
    return IDENTITY_RESPONSE


def conversational_response(user_input: str, intent: Intent, memory_context: str = "") -> str:
    if intent == "identity_question":
        return identity_response(user_input)
    if _looks_like_capability_question(user_input):
        return CAPABILITY_RESPONSE

    try:
        result = get_chat_llm().invoke(
            [
                SystemMessage(content=CONVERSATION_SYSTEM),
                HumanMessage(content=_prompt_with_profile_and_memory(f"Intent: {intent}\nUser message: {user_input}", memory_context)),
            ]
        )
        content = str(result.content).strip()
        if content:
            return polish_markdown(content, remove_generic_sources=True)
    except Exception:
        pass

    if intent == "casual_chat":
        return "Hey. I can help you brainstorm, draft, or polish content. What are we creating today?"
    return "I can help with that. Do you want a LinkedIn post, blog, Twitter/X thread, newsletter, or carousel-style outline?"


def _last_generated_content(payload: ChatRequest) -> str | None:
    for message in reversed(payload.messages):
        if message.role != "assistant":
            continue
        if message.intent in {"generate_content", "edit_or_refine_content"} and message.content.strip():
            return message.content.strip()
    return None


def refine_existing_content(user_input: str, previous_content: str, memory_context: str = "") -> str:
    try:
        result = get_chat_llm().invoke(
            [
                SystemMessage(content=REFINE_SYSTEM),
                HumanMessage(
                    content=_prompt_with_memory(
                        f"Edit instruction:\n{user_input}\n\n"
                        f"Existing content:\n{previous_content}",
                        memory_context,
                    )
                ),
            ]
        )
        content = str(result.content).strip()
        if content:
            return clean_generated_text(content)
    except Exception:
        pass
    return "I can refine it, but I need the content you want changed. Paste the draft or generate one first."


@router.post("/chat")
async def generate_chat(
    payload: ChatRequest,
    background_tasks: BackgroundTasks,
    current_user: CurrentUser = Depends(get_current_user),
):
    request_id = f"req_{uuid4().hex}"
    user_id = current_user.user_id
    logger.info(
        "Chat request started request_id=%s streaming=false document_count=%s",
        request_id,
        len(payload.document_ids or []),
    )
    try:
        input_text = payload.topic.strip()
        with trace_block(
            "projectx.chat.non_stream",
            inputs={"input_length": len(input_text)},
            metadata={
                "request_id": request_id,
                "streaming": False,
                "has_document_ids": bool(payload.document_ids),
                "document_count": len(payload.document_ids or []),
            },
        ) as run:
            if not input_text:
                add_trace_outputs(run, error="empty_message")
                return JSONResponse(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    content={"success": False, "error": "Message cannot be empty.", "request_id": request_id},
                )
            memory_command_response = _handle_memory_command(input_text, user_id=user_id)
            if memory_command_response is not None:
                add_trace_outputs(run, route_type="memory_command", intent="clarification_or_planning")
                return _success_response("clarification_or_planning", input_text, memory_command_response, request_id=request_id)

            if _looks_like_local_profile_question(input_text):
                content = _local_profile_response(input_text, user_id=user_id)
                add_trace_outputs(run, route_type="local_profile", intent="identity_question", answer_length=len(content))
                return _success_response("identity_question", input_text, content, request_id=request_id)

            memory_context = _memory_context_for(input_text, user_id=user_id)
            _maybe_auto_capture_memory(input_text, has_document_context=bool(payload.document_ids), user_id=user_id)
            intent = resolve_intent(input_text)
            add_trace_outputs(run, intent=intent, memory_context_present=bool(memory_context))

            if intent == "document_qa_or_generation":
                if not payload.document_ids:
                    add_trace_outputs(run, route_type="rag_missing_upload")
                    return _success_response(
                        intent,
                        input_text,
                        "Upload a PDF first, then I can summarize it, extract insights, or generate content from it.",
                        request_id=request_id,
                    )
                missing = missing_document_ids(payload.document_ids)
                if not _selected_documents_available(payload.document_ids, user_id):
                    add_trace_outputs(run, route_type="rag_missing_documents", missing_document_ids_count=len(missing))
                    return _success_response(intent, input_text, _missing_document_message(), sources=[], request_id=request_id)
                content, sources = answer_from_documents(
                    input_text,
                    document_ids=payload.document_ids,
                    memory_context=memory_context,
                    user_id=user_id,
                )
                _schedule_evaluation(
                    background_tasks,
                    request_id=request_id,
                    user_id=user_id,
                    user_query=input_text,
                    assistant_output=content,
                    route_type="rag",
                    intent=intent,
                    sources=sources,
                    memory_context_present=bool(memory_context),
                    generation_metadata={"document_count": len(payload.document_ids or [])},
                )
                add_trace_outputs(run, evaluation_scheduled=True)
                add_trace_outputs(run, route_type="rag", source_count=len(sources), answer_length=len(content))
                return _success_response(intent, input_text, content, sources=sources, request_id=request_id)

            if intent in {"casual_chat", "clarification_or_planning", "identity_question"}:
                with trace_block("projectx.chat.conversational", inputs={"input_length": len(input_text)}, metadata={"request_id": request_id, "intent": intent}) as child_run:
                    content = conversational_response(input_text, intent, memory_context=memory_context)
                    add_trace_outputs(child_run, answer_length=len(content))
                add_trace_outputs(run, route_type="conversation", answer_length=len(content))
                return _success_response(intent, input_text, content, request_id=request_id)

            if intent == "edit_or_refine_content":
                with trace_block("projectx.chat.refine", inputs={"input_length": len(input_text)}, metadata={"request_id": request_id}) as child_run:
                    previous_content = _last_generated_content(payload)
                    if not previous_content:
                        content = "Sure. Share the content you want refined, or give me a topic to generate first."
                        add_trace_outputs(child_run, fallback=True, answer_length=len(content))
                        return _success_response(intent, input_text, content, request_id=request_id)
                    content = refine_existing_content(input_text, previous_content, memory_context=memory_context)
                    add_trace_outputs(child_run, previous_content_length=len(previous_content), answer_length=len(content))
                _schedule_evaluation(
                    background_tasks,
                    request_id=request_id,
                    user_id=user_id,
                    user_query=input_text,
                    assistant_output=content,
                    route_type="refinement",
                    intent=intent,
                    memory_context_present=bool(memory_context),
                    generation_metadata={"previous_content_length": len(previous_content or "")},
                )
                add_trace_outputs(run, evaluation_scheduled=True)
                add_trace_outputs(run, route_type="refine", answer_length=len(content))
                return _success_response(intent, input_text, content, request_id=request_id)

            initial_state = _build_initial_state(input_text)
            initial_state["memory_context"] = memory_context
            initial_state["user_id"] = user_id
            initial_state["conversation_id"] = payload.conversation_id
            with trace_block("projectx.blog.generate", inputs={"input_length": len(input_text)}, metadata={"request_id": request_id}) as child_run:
                with fail_after(TIMEOUT_SECONDS):
                    result = await to_thread.run_sync(
                        lambda: graph_app.invoke(
                            initial_state,
                            config={
                                "run_name": "projectx.blog.langgraph",
                                "metadata": {"request_id": request_id},
                            },
                        )
                    )

                content = result.get("final") if isinstance(result, dict) else None
                add_trace_outputs(
                    child_run,
                    output_length=len(content or ""),
                    research_source_count=len(result.get("evidence") or []) if isinstance(result, dict) else 0,
                    source_count=len(result.get("sources") or []) if isinstance(result, dict) else 0,
                )
            if not content:
                add_trace_outputs(run, error="empty_generation")
                return JSONResponse(
                    status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                    content={"success": False, "error": "Generation returned no content.", "request_id": request_id},
                )

            sources = result.get("sources") if isinstance(result, dict) else []
            _schedule_evaluation(
                background_tasks,
                request_id=request_id,
                user_id=user_id,
                user_query=input_text,
                assistant_output=content,
                route_type="blog",
                intent=intent,
                sources=sources,
                memory_context_present=bool(memory_context),
                generation_metadata={
                    "source_count": len(sources),
                    "needs_research": bool(result.get("needs_research")) if isinstance(result, dict) else None,
                    "section_count": len(result.get("sections") or []) if isinstance(result, dict) else None,
                },
            )
            add_trace_outputs(run, evaluation_scheduled=True)
            add_trace_outputs(run, route_type="blog", answer_length=len(content), source_count=len(sources))
            return _success_response(intent, input_text, content, sources=sources, request_id=request_id)
    except TimeoutError:
        return JSONResponse(
            status_code=status.HTTP_504_GATEWAY_TIMEOUT,
            content={"success": False, "error": "Generation timed out.", "request_id": request_id},
        )
    except Exception as exc:
        logger.exception("Chat request failed request_id=%s", request_id)
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={"success": False, "error": f"{type(exc).__name__}: {exc}", "request_id": request_id},
        )


@router.post("/chat/stream")
async def stream_chat(payload: ChatRequest, current_user: CurrentUser = Depends(get_current_user)):
    request_id = f"req_{uuid4().hex}"
    user_id = current_user.user_id
    logger.info(
        "Chat request started request_id=%s streaming=true document_count=%s",
        request_id,
        len(payload.document_ids or []),
    )

    async def event_generator():
        with trace_block(
            "projectx.chat.stream",
            inputs={"input_length": len(payload.topic or "")},
            metadata={
                "request_id": request_id,
                "streaming": True,
                "has_document_ids": bool(payload.document_ids),
                "document_count": len(payload.document_ids or []),
            },
        ) as run:
          try:
            input_text = payload.topic.strip()
            if not input_text:
                add_trace_outputs(run, error="empty_message")
                yield _sse_event({"type": "error", "message": "Message cannot be empty."})
                yield _sse_event({"type": "done"})
                return

            conversation_id = payload.conversation_id
            user_message_id = None

            async def persist_user_message() -> None:
                nonlocal conversation_id, user_message_id
                if not conversation_persistence_enabled():
                    return
                try:
                    conversation = await to_thread.run_sync(
                        lambda: ensure_conversation_for_message(user_id, conversation_id, input_text)
                    )
                    conversation_id = conversation.get("id") or conversation_id
                    if conversation_id:
                        user_message = await to_thread.run_sync(
                            lambda: persist_conversation_message(
                                user_id,
                                conversation_id,
                                "user",
                                input_text,
                                request_id=request_id,
                                metadata={"document_ids": payload.document_ids or []},
                            )
                        )
                        user_message_id = user_message.get("id")
                        add_trace_outputs(run, conversation_id=conversation_id, user_message_id=user_message_id)
                except Exception as exc:
                    logger.warning("Conversation persistence failed for user message request_id=%s error=%s", request_id, type(exc).__name__)
                    add_trace_outputs(run, conversation_persistence_error=type(exc).__name__)

            async def persist_assistant_message(
                *,
                content: str,
                intent_value: str | None,
                route_type: str | None = None,
                sources: list[dict] | None = None,
                evaluation: dict | None = None,
                metadata: dict | None = None,
            ) -> str | None:
                if not conversation_persistence_enabled() or not conversation_id:
                    return None
                try:
                    safe_metadata = {
                        **(metadata or {}),
                        "evaluation": evaluation,
                        "user_message_id": user_message_id,
                    }
                    assistant_message = await to_thread.run_sync(
                        lambda: persist_conversation_message(
                            user_id,
                            conversation_id,
                            "assistant",
                            content,
                            route_type=route_type or _route_type_for_intent(intent_value, sources),
                            intent=intent_value,
                            request_id=request_id,
                            sources=sources or [],
                            metadata=safe_metadata,
                        )
                    )
                    assistant_message_id = assistant_message.get("id")
                    add_trace_outputs(run, assistant_message_id=assistant_message_id)
                    return assistant_message_id
                except Exception as exc:
                    logger.warning("Conversation persistence failed for assistant message request_id=%s error=%s", request_id, type(exc).__name__)
                    add_trace_outputs(run, conversation_persistence_error=type(exc).__name__)
                    return None

            async def done_event(
                *,
                content: str = "",
                intent_value: str | None = None,
                route_type: str | None = None,
                sources: list[dict] | None = None,
                evaluation: dict | None = None,
                metadata: dict | None = None,
                extra: dict | None = None,
            ) -> str:
                assistant_message_id = None
                if content:
                    assistant_message_id = await persist_assistant_message(
                        content=content,
                        intent_value=intent_value,
                        route_type=route_type,
                        sources=sources,
                        evaluation=evaluation,
                        metadata=metadata,
                    )
                    if evaluation and assistant_message_id:
                        linked = await to_thread.run_sync(
                            lambda: link_evaluation_to_message(
                                user_id=user_id,
                                evaluation_id=evaluation.get("evaluation_id"),
                                conversation_id=conversation_id,
                                message_id=assistant_message_id,
                                evaluation=evaluation,
                            )
                        )
                        if linked:
                            add_trace_outputs(run, evaluation_message_linked=True)
                payload_done = {
                    "type": "done",
                    "conversation_id": conversation_id,
                    "user_message_id": user_message_id,
                    "assistant_message_id": assistant_message_id,
                    "request_id": request_id,
                    **(extra or {}),
                }
                if evaluation is not None:
                    payload_done["evaluation"] = evaluation
                return _sse_event(payload_done)

            await persist_user_message()
            memory_command_response = _handle_memory_command(input_text, user_id=user_id)
            if memory_command_response is not None:
                add_trace_outputs(run, route_type="memory_command", intent="clarification_or_planning")
                yield _sse_event({"type": "metadata", "intent": "clarification_or_planning", "request_id": request_id, "conversation_id": conversation_id, "user_message_id": user_message_id})
                yield _sse_event({"type": "token", "content": memory_command_response})
                yield await done_event(content=memory_command_response, intent_value="clarification_or_planning", route_type="memory_command")
                return

            if _looks_like_local_profile_question(input_text):
                content = _local_profile_response(input_text, user_id=user_id)
                add_trace_outputs(run, route_type="local_profile", intent="identity_question", answer_length=len(content))
                yield _sse_event({"type": "metadata", "intent": "identity_question", "request_id": request_id, "conversation_id": conversation_id, "user_message_id": user_message_id})
                yield _sse_event({"type": "token", "content": content})
                yield await done_event(content=content, intent_value="identity_question", route_type="local_profile")
                return

            memory_context = _memory_context_for(input_text, user_id=user_id)
            _maybe_auto_capture_memory(input_text, has_document_context=bool(payload.document_ids), user_id=user_id)
            intent = resolve_intent(input_text)
            add_trace_outputs(run, intent=intent, memory_context_present=bool(memory_context))

            yield _sse_event({"type": "metadata", "intent": intent, "request_id": request_id, "conversation_id": conversation_id, "user_message_id": user_message_id})

            if intent == "document_qa_or_generation":
                if not payload.document_ids:
                    yield _sse_event(
                        {
                            "type": "token",
                            "content": "Upload a PDF first, then I can summarize it, extract insights, or generate content from it.",
                        }
                    )
                    yield _sse_event({"type": "sources", "sources": []})
                    yield await done_event(
                        content="Upload a PDF first, then I can summarize it, extract insights, or generate content from it.",
                        intent_value=intent,
                        route_type="rag_missing_upload",
                        sources=[],
                    )
                    return

                missing = missing_document_ids(payload.document_ids)
                if not _selected_documents_available(payload.document_ids, user_id):
                    add_trace_outputs(run, route_type="rag_missing_documents", missing_document_ids_count=len(missing))
                    missing_message = _missing_document_message()
                    yield _sse_event({"type": "token", "content": missing_message})
                    yield _sse_event({"type": "sources", "sources": []})
                    yield await done_event(content=missing_message, intent_value=intent, route_type="rag_missing_documents", sources=[])
                    return

                context, sources = retrieve_document_context(input_text, document_ids=payload.document_ids, user_id=user_id)
                if not context:
                    add_trace_outputs(run, route_type="rag_empty_context")
                    yield _sse_event(
                        {
                            "type": "token",
                            "content": "I could not find relevant extractable text in the uploaded document context.",
                        }
                    )
                    yield _sse_event({"type": "sources", "sources": []})
                    yield await done_event(
                        content="I could not find relevant extractable text in the uploaded document context.",
                        intent_value=intent,
                        route_type="rag_empty_context",
                        sources=[],
                    )
                    return

                style_context = (
                    f"\n\nSTYLE/PERSONALIZATION CONTEXT (not a factual source):\n"
                    f"{MEMORY_PRIORITY_RULE}\n{memory_context}"
                    if memory_context
                    else ""
                )
                user_prompt = f"DOCUMENT CONTEXT:\n{context}\n\nUSER REQUEST:\n{input_text}{style_context}"
                answer_length = 0
                answer_parts = []
                with trace_block("projectx.rag.answer", inputs={"input_length": len(input_text)}, metadata={"request_id": request_id, "streaming": True, "source_count": len(sources)}) as child_run:
                    for token in _stream_chat_llm(DOCUMENT_RAG_SYSTEM, user_prompt, llm=get_rag_llm()):
                        answer_length += len(token)
                        answer_parts.append(token)
                        yield _sse_event({"type": "token", "content": token})
                    add_trace_outputs(child_run, answer_length=answer_length)
                answer_text = "".join(answer_parts)
                yield _sse_event({"type": "sources", "sources": sources})
                final_text, evaluation, revision_state = await _maybe_revise_for_stream(
                    request_id=request_id,
                    user_id=user_id,
                    user_query=input_text,
                    assistant_output=answer_text,
                    route_type="rag",
                    intent=intent,
                    sources=sources,
                    memory_context=memory_context,
                    memory_context_present=bool(memory_context),
                    generation_metadata={"document_count": len(payload.document_ids or []), "streaming": True},
                    parent_run=run,
                )
                if revision_state.get("revised"):
                    yield _sse_event({"type": "status", "message": "Improving answer based on quality check..."})
                    yield _sse_event({"type": "replace", "content": final_text})
                if evaluation:
                    add_trace_outputs(run, evaluation_attached=True, evaluation_overall=evaluation.get("scores", {}).get("overall"))
                add_trace_outputs(run, route_type="rag", answer_length=len(final_text), source_count=len(sources))
                yield await done_event(content=final_text, intent_value=intent, route_type="rag", sources=sources, evaluation=evaluation)
                return

            if intent in {"casual_chat", "clarification_or_planning", "identity_question"}:
                if intent == "identity_question" or _looks_like_capability_question(input_text):
                    content = conversational_response(input_text, intent, memory_context=memory_context)
                    yield _sse_event({"type": "token", "content": content})
                    yield await done_event(content=content, intent_value=intent, route_type="conversation")
                    return

                user_prompt = _prompt_with_profile_and_memory(f"Intent: {intent}\nUser message: {input_text}", memory_context)
                answer_length = 0
                answer_parts = []
                with trace_block("projectx.chat.conversational", inputs={"input_length": len(input_text)}, metadata={"request_id": request_id, "intent": intent, "streaming": True}) as child_run:
                    for token in _stream_chat_llm(CONVERSATION_SYSTEM, user_prompt):
                        answer_length += len(token)
                        answer_parts.append(token)
                        yield _sse_event({"type": "token", "content": token})
                    add_trace_outputs(child_run, answer_length=answer_length)
                add_trace_outputs(run, route_type="conversation", answer_length=answer_length)
                yield await done_event(content="".join(answer_parts), intent_value=intent, route_type="conversation")
                return

            if intent == "edit_or_refine_content":
                previous_content = _last_generated_content(payload)
                if not previous_content:
                    yield _sse_event(
                        {
                            "type": "token",
                            "content": "Sure. Share the content you want refined, or give me a topic to generate first.",
                        }
                    )
                    yield await done_event(
                        content="Sure. Share the content you want refined, or give me a topic to generate first.",
                        intent_value=intent,
                        route_type="refinement_missing_content",
                    )
                    return

                user_prompt = _prompt_with_memory(
                    f"Edit instruction:\n{input_text}\n\n"
                    f"Existing content:\n{previous_content}",
                    memory_context,
                )
                answer_length = 0
                answer_parts = []
                with trace_block("projectx.chat.refine", inputs={"input_length": len(input_text)}, metadata={"request_id": request_id, "streaming": True}) as child_run:
                    for token in _stream_chat_llm(REFINE_SYSTEM, user_prompt):
                        answer_length += len(token)
                        answer_parts.append(token)
                    answer_text = polish_markdown("".join(answer_parts), remove_generic_sources=True)
                    add_trace_outputs(child_run, answer_length=len(answer_text), raw_answer_length=answer_length)
                yield _sse_event({"type": "token", "content": answer_text})
                final_text, evaluation, revision_state = await _maybe_revise_for_stream(
                    request_id=request_id,
                    user_id=user_id,
                    user_query=input_text,
                    assistant_output=answer_text,
                    route_type="refinement",
                    intent=intent,
                    memory_context=memory_context,
                    memory_context_present=bool(memory_context),
                    generation_metadata={"previous_content_length": len(previous_content), "streaming": True},
                    parent_run=run,
                )
                if revision_state.get("revised"):
                    yield _sse_event({"type": "status", "message": "Improving answer based on quality check..."})
                    yield _sse_event({"type": "replace", "content": final_text})
                if evaluation:
                    add_trace_outputs(run, evaluation_attached=True, evaluation_overall=evaluation.get("scores", {}).get("overall"))
                add_trace_outputs(run, route_type="refine", answer_length=len(final_text))
                yield await done_event(content=final_text, intent_value=intent, route_type="refinement", evaluation=evaluation)
                return

            initial_state = _build_initial_state(input_text)
            initial_state["memory_context"] = memory_context
            initial_state["user_id"] = user_id
            initial_state["conversation_id"] = conversation_id
            with trace_block("projectx.blog.generate", inputs={"input_length": len(input_text)}, metadata={"request_id": request_id, "streaming": True}) as child_run:
                result = await to_thread.run_sync(
                    lambda: graph_app.invoke(
                        initial_state,
                        config={
                            "run_name": "projectx.blog.langgraph",
                            "metadata": {"request_id": request_id},
                        },
                    )
                )
                add_trace_outputs(
                    child_run,
                    output_length=len((result or {}).get("final") or "") if isinstance(result, dict) else 0,
                    source_count=len((result or {}).get("sources") or []) if isinstance(result, dict) else 0,
                )
            content = result.get("final") if isinstance(result, dict) else None
            if not content:
                add_trace_outputs(run, error="empty_generation")
                yield _sse_event({"type": "error", "message": "Generation returned no content."})
                yield _sse_event({"type": "done"})
                return
            yield _sse_event({"type": "token", "content": content})
            sources = result.get("sources") or []
            yield _sse_event({"type": "sources", "sources": sources})
            final_content, evaluation, revision_state = await _maybe_revise_for_stream(
                request_id=request_id,
                user_id=user_id,
                user_query=input_text,
                assistant_output=content,
                route_type="blog",
                intent=intent,
                sources=sources,
                memory_context=memory_context,
                memory_context_present=bool(memory_context),
                generation_metadata={
                    "source_count": len(sources),
                    "needs_research": bool(result.get("needs_research")) if isinstance(result, dict) else None,
                    "section_count": len(result.get("sections") or []) if isinstance(result, dict) else None,
                    "streaming": True,
                },
                parent_run=run,
            )
            if revision_state.get("revised"):
                yield _sse_event({"type": "status", "message": "Improving answer based on quality check..."})
                yield _sse_event({"type": "replace", "content": final_content})
            if evaluation:
                add_trace_outputs(run, evaluation_attached=True, evaluation_overall=evaluation.get("scores", {}).get("overall"))
            add_trace_outputs(run, route_type="blog", answer_length=len(final_content), source_count=len(sources))
            yield await done_event(content=final_content, intent_value=intent, route_type="blog", sources=sources, evaluation=evaluation)
          except Exception as exc:
            logger.exception("Streaming chat request failed request_id=%s", request_id)
            add_trace_outputs(run, error=type(exc).__name__)
            yield _sse_event({"type": "error", "message": "The chat request failed. Please try again."})
            yield await done_event(extra={"error": True})

    return StreamingResponse(event_generator(), media_type="text/event-stream")
