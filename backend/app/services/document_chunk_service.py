from __future__ import annotations

import logging
from typing import Any

from langchain_openai import OpenAIEmbeddings

from app.config.settings import database_backend, vector_backend
from app.services.document_store import StoredChunk
from app.services.pdf_loader import DocumentChunk
from app.services.supabase_service import get_admin_client, is_configured as supabase_is_configured

logger = logging.getLogger(__name__)

EMBEDDING_MODEL = "text-embedding-3-small"
EMBEDDING_DIMENSION = 1536
MAX_INSERT_BATCH = 100

_EMBEDDINGS: OpenAIEmbeddings | None = None


def is_enabled() -> bool:
    return database_backend() == "supabase"


def pgvector_enabled() -> bool:
    return vector_backend() == "pgvector"


def _client():
    if not supabase_is_configured():
        raise RuntimeError("Supabase document chunk persistence is not configured.")
    return get_admin_client()


def _get_embeddings() -> OpenAIEmbeddings:
    global _EMBEDDINGS
    if _EMBEDDINGS is None:
        _EMBEDDINGS = OpenAIEmbeddings(model=EMBEDDING_MODEL)
    return _EMBEDDINGS


def _validate_embedding(vector: list[float]) -> list[float]:
    if len(vector) != EMBEDDING_DIMENSION:
        raise ValueError(
            f"Embedding dimension mismatch: expected {EMBEDDING_DIMENSION}, got {len(vector)}."
        )
    return [float(value) for value in vector]


def _rows(response: Any) -> list[dict[str, Any]]:
    data = getattr(response, "data", None)
    return data if isinstance(data, list) else []


def _local_document_id(row: dict[str, Any]) -> str:
    metadata = row.get("metadata") if isinstance(row.get("metadata"), dict) else {}
    return str(metadata.get("local_document_id") or row.get("document_id") or "")


def resolve_supabase_document_ids(user_id: str, document_ids: list[str] | None) -> list[str] | None:
    if not document_ids:
        return None
    local_ids = [document_id for document_id in document_ids if document_id]
    if not local_ids:
        return None
    response = (
        _client()
        .table("documents")
        .select("id,metadata")
        .eq("user_id", user_id)
        .execute()
    )
    matches: list[str] = []
    requested = set(local_ids)
    for row in _rows(response):
        row_id = str(row.get("id") or "")
        metadata = row.get("metadata") if isinstance(row.get("metadata"), dict) else {}
        local_document_id = metadata.get("local_document_id")
        if row_id in requested or local_document_id in requested:
            matches.append(row_id)
    return matches


def delete_document_chunks(user_id: str, supabase_document_id: str) -> None:
    if not is_enabled():
        return
    _client().table("document_chunks").delete().eq("user_id", user_id).eq("document_id", supabase_document_id).execute()


def save_document_chunks(
    *,
    user_id: str,
    supabase_document_id: str | None,
    local_document_id: str,
    filename: str,
    chunks: list[DocumentChunk],
    original_filename: str | None = None,
) -> int:
    if not is_enabled() or not supabase_document_id:
        return 0
    if not chunks:
        return 0

    texts = [chunk.text for chunk in chunks]
    embeddings = _get_embeddings().embed_documents(texts)
    if len(embeddings) != len(chunks):
        raise RuntimeError("Embedding provider returned a different number of vectors than chunks.")

    delete_document_chunks(user_id, supabase_document_id)
    rows = []
    for chunk, embedding in zip(chunks, embeddings):
        rows.append(
            {
                "document_id": supabase_document_id,
                "user_id": user_id,
                "chunk_index": chunk.chunk_index,
                "page_number": chunk.page_number,
                "content": chunk.text,
                "embedding": _validate_embedding(list(embedding)),
                "metadata": {
                    "filename": filename,
                    "original_filename": original_filename or filename,
                    "local_document_id": local_document_id,
                    "local_chunk_id": f"{local_document_id}_chunk_{chunk.chunk_index}",
                    "source_type": "pdf",
                    "embedding_model": EMBEDDING_MODEL,
                    "embedding_dimension": EMBEDDING_DIMENSION,
                },
            }
        )

    inserted = 0
    for start in range(0, len(rows), MAX_INSERT_BATCH):
        batch = rows[start : start + MAX_INSERT_BATCH]
        response = _client().table("document_chunks").insert(batch).execute()
        inserted += len(_rows(response)) or len(batch)
    return inserted


def match_chunks(
    *,
    user_id: str,
    query: str,
    document_ids: list[str] | None = None,
    match_count: int = 6,
) -> list[StoredChunk]:
    if not pgvector_enabled():
        return []
    query_embedding = _validate_embedding(list(_get_embeddings().embed_query(query)))
    supabase_document_ids = resolve_supabase_document_ids(user_id, document_ids)
    if document_ids and not supabase_document_ids:
        return []

    response = _client().rpc(
        "match_document_chunks",
        {
            "query_embedding": query_embedding,
            "match_user_id": user_id,
            "match_document_ids": supabase_document_ids,
            "match_count": max(1, min(int(match_count or 6), 20)),
        },
    ).execute()

    chunks: list[StoredChunk] = []
    for row in _rows(response):
        metadata = row.get("metadata") if isinstance(row.get("metadata"), dict) else {}
        local_document_id = metadata.get("local_document_id") or row.get("document_id")
        filename = row.get("filename") or metadata.get("filename") or "document.pdf"
        chunk_index = int(row.get("chunk_index") or 0)
        chunks.append(
            StoredChunk(
                document_id=str(local_document_id),
                filename=str(filename),
                page_number=int(row.get("page_number") or 1),
                chunk_index=chunk_index,
                text=str(row.get("content") or ""),
                chunk_id=str(metadata.get("local_chunk_id") or f"{local_document_id}_chunk_{chunk_index}"),
            )
        )
    return chunks


def get_chunk_by_local_id(*, user_id: str, local_document_id: str, chunk_index: int) -> StoredChunk | None:
    if not is_enabled():
        return None
    supabase_ids = resolve_supabase_document_ids(user_id, [local_document_id])
    if not supabase_ids:
        return None
    document_id = supabase_ids[0]
    document_response = (
        _client()
        .table("documents")
        .select("filename,metadata")
        .eq("user_id", user_id)
        .eq("id", document_id)
        .limit(1)
        .execute()
    )
    document_rows = _rows(document_response)
    document_row = document_rows[0] if document_rows else {}
    filename = document_row.get("filename") or "document.pdf"

    response = (
        _client()
        .table("document_chunks")
        .select("*")
        .eq("user_id", user_id)
        .eq("document_id", document_id)
        .eq("chunk_index", chunk_index)
        .limit(1)
        .execute()
    )
    rows = _rows(response)
    if not rows:
        return None
    row = rows[0]
    metadata = row.get("metadata") if isinstance(row.get("metadata"), dict) else {}
    return StoredChunk(
        document_id=str(metadata.get("local_document_id") or local_document_id),
        filename=str(filename or metadata.get("filename") or "document.pdf"),
        page_number=int(row.get("page_number") or 1),
        chunk_index=int(row.get("chunk_index") or chunk_index),
        text=str(row.get("content") or ""),
        chunk_id=str(metadata.get("local_chunk_id") or f"{local_document_id}_chunk_{chunk_index}"),
    )
