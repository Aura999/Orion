from __future__ import annotations

import json
import logging
import re
from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any
from uuid import uuid4

import numpy as np
from langchain_openai import OpenAIEmbeddings

from app.config.user_profile import DEFAULT_USER_ID
from app.config.settings import database_backend, memory_backend, storage_dir
from app.services.supabase_service import get_admin_client, is_configured as supabase_is_configured
from app.utils.observability import add_trace_outputs, trace_block

logger = logging.getLogger(__name__)

MEMORY_CATEGORIES = {
    "writing_preference",
    "brand_voice",
    "audience_preference",
    "formatting_preference",
    "seo_preference",
    "image_preference",
    "topic_history",
    "general_preference",
}

MEMORY_DIR = storage_dir() / "memory"
MEMORIES_JSON = MEMORY_DIR / "memories.json"
MEMORY_FAISS_INDEX_PATH = MEMORY_DIR / "memory_faiss.index"
MEMORY_MAP_JSON = MEMORY_DIR / "memory_map.json"


@dataclass
class MemoryRecord:
    memory_id: str
    user_id: str
    category: str
    text: str
    created_at: str
    updated_at: str
    importance: float = 0.5
    source: str = "explicit"
    is_active: bool = True


@dataclass
class MemorySearchResult:
    memory: MemoryRecord
    distance: float


MEMORIES: dict[str, MemoryRecord] = {}
_EMBEDDINGS: OpenAIEmbeddings | None = None
_FAISS_INDEX = None
_MEMORY_ID_MAP: list[str] = []
_INITIALIZED = False
EMBEDDING_MODEL = "text-embedding-3-small"
EMBEDDING_DIMENSION = 1536


def _timestamp() -> str:
    return datetime.utcnow().isoformat() + "Z"


def _using_supabase_memory() -> bool:
    return memory_backend() == "supabase"


def _supabase_available() -> bool:
    return database_backend() == "supabase" and supabase_is_configured()


def _client():
    if not _supabase_available():
        raise RuntimeError("Supabase semantic memory is not configured.")
    return get_admin_client()


def _ensure_memory_dir() -> None:
    MEMORY_DIR.mkdir(parents=True, exist_ok=True)


def _get_embeddings() -> OpenAIEmbeddings:
    global _EMBEDDINGS
    if _EMBEDDINGS is None:
        _EMBEDDINGS = OpenAIEmbeddings(model=EMBEDDING_MODEL)
    return _EMBEDDINGS


def _validate_embedding(vector: list[float]) -> list[float]:
    if len(vector) != EMBEDDING_DIMENSION:
        raise ValueError(f"Embedding dimension mismatch: expected {EMBEDDING_DIMENSION}, got {len(vector)}.")
    return [float(value) for value in vector]


def _normalize_content(text: str) -> str:
    return " ".join(text.lower().split()).strip()


def _rows(response: Any) -> list[dict[str, Any]]:
    data = getattr(response, "data", None)
    return data if isinstance(data, list) else []


def _memory_from_row(row: dict[str, Any]) -> MemoryRecord:
    metadata = row.get("metadata") if isinstance(row.get("metadata"), dict) else {}
    importance = row.get("importance")
    try:
        importance_value = max(0.0, min(1.0, float(importance) / 10.0))
    except (TypeError, ValueError):
        importance_value = 0.5
    return MemoryRecord(
        memory_id=str(row.get("id") or metadata.get("local_memory_id") or f"mem_{uuid4().hex}"),
        user_id=str(row.get("user_id") or ""),
        category=str(row.get("category") or "general_preference"),
        text=str(row.get("content") or ""),
        created_at=str(row.get("created_at") or _timestamp()),
        updated_at=str(row.get("updated_at") or row.get("created_at") or _timestamp()),
        importance=importance_value,
        source=str(row.get("source") or metadata.get("source") or "explicit"),
        is_active=bool(row.get("is_active", True)),
    )


def _add_memory_supabase(
    text: str,
    user_id: str,
    category: str | None,
    importance: float,
    source: str,
) -> MemoryRecord:
    clean_text = " ".join(text.split()).strip()
    if not clean_text:
        raise ValueError("Memory text cannot be empty.")
    selected_category = category if category in MEMORY_CATEGORIES else _infer_category(clean_text)
    embedding = _validate_embedding(list(_get_embeddings().embed_query(clean_text)))
    importance_score = int(round(max(0.0, min(1.0, importance)) * 10))
    response = (
        _client()
        .table("semantic_memories")
        .insert(
            {
                "user_id": user_id,
                "category": selected_category,
                "content": clean_text,
                "normalized_content": _normalize_content(clean_text),
                "embedding": embedding,
                "source": source,
                "importance": importance_score,
                "is_active": True,
                "metadata": {
                    "embedding_model": EMBEDDING_MODEL,
                    "embedding_dimension": EMBEDDING_DIMENSION,
                    "memory_version": 1,
                },
            }
        )
        .execute()
    )
    rows = _rows(response)
    if not rows:
        raise RuntimeError("Supabase semantic memory insert returned no row.")
    return _memory_from_row(rows[0])


def _list_memories_supabase(user_id: str) -> list[MemoryRecord]:
    response = (
        _client()
        .table("semantic_memories")
        .select("*")
        .eq("user_id", user_id)
        .eq("is_active", True)
        .order("created_at")
        .execute()
    )
    return [_memory_from_row(row) for row in _rows(response)]


def _search_memories_supabase(user_id: str, query: str, top_k: int) -> list[MemorySearchResult]:
    query_embedding = _validate_embedding(list(_get_embeddings().embed_query(query)))
    response = (
        _client()
        .rpc(
            "match_semantic_memories",
            {
                "query_embedding": query_embedding,
                "match_user_id": user_id,
                "match_count": max(1, min(int(top_k or 5), 20)),
            },
        )
        .execute()
    )
    results: list[MemorySearchResult] = []
    for row in _rows(response):
        metadata = row.get("metadata") if isinstance(row.get("metadata"), dict) else {}
        memory = MemoryRecord(
            memory_id=str(row.get("memory_id") or metadata.get("local_memory_id") or f"mem_{uuid4().hex}"),
            user_id=user_id,
            category=str(row.get("category") or "general_preference"),
            text=str(row.get("content") or ""),
            created_at=str(metadata.get("created_at") or _timestamp()),
            updated_at=str(metadata.get("updated_at") or metadata.get("created_at") or _timestamp()),
            importance=0.5,
            source=str(metadata.get("source") or "explicit"),
            is_active=True,
        )
        similarity = float(row.get("similarity") or 0.0)
        results.append(MemorySearchResult(memory=memory, distance=1.0 - similarity))
    return results


def _forget_memory_supabase(user_id: str, query: str) -> tuple[bool, MemoryRecord | None]:
    candidates = search_memories(user_id, query, top_k=10)
    if not candidates:
        return False, None
    best = candidates[0]
    overlap = _lexical_overlap(query, best.memory.text)
    if best.distance > 0.65 and overlap < 0.2:
        return False, None
    response = (
        _client()
        .table("semantic_memories")
        .update({"is_active": False})
        .eq("user_id", user_id)
        .eq("id", best.memory.memory_id)
        .execute()
    )
    if not _rows(response):
        return False, None
    best.memory.is_active = False
    best.memory.updated_at = _timestamp()
    return True, best.memory


def _load_faiss():
    try:
        import faiss  # type: ignore
    except ImportError as exc:
        raise RuntimeError("faiss-cpu is not installed. Install faiss-cpu to index memories.") from exc
    return faiss


def _write_json(path: Path, payload: dict | list) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.with_suffix(f"{path.suffix}.tmp")
    tmp_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp_path.replace(path)


def _read_json(path: Path) -> dict | list | None:
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception as exc:
        logger.warning("Could not read memory file %s: %s", path, exc)
        return None


def _active_memories() -> list[MemoryRecord]:
    return [memory for memory in MEMORIES.values() if memory.is_active]


def _persist_memories() -> None:
    payload = {
        "version": 1,
        "memories": [asdict(memory) for memory in MEMORIES.values()],
        "saved_at": _timestamp(),
    }
    _write_json(MEMORIES_JSON, payload)


def _persist_memory_map() -> None:
    _write_json(MEMORY_MAP_JSON, {"version": 1, "memory_ids": _MEMORY_ID_MAP, "saved_at": _timestamp()})


def _persist_faiss_index() -> None:
    if _FAISS_INDEX is None:
        return
    faiss = _load_faiss()
    faiss.write_index(_FAISS_INDEX, str(MEMORY_FAISS_INDEX_PATH))


def _load_memories_from_disk() -> None:
    MEMORIES.clear()
    payload = _read_json(MEMORIES_JSON)
    if payload is None:
        logger.info("No persisted semantic memories found at startup.")
        return
    if not isinstance(payload, dict) or not isinstance(payload.get("memories"), list):
        logger.warning("Semantic memory JSON has an invalid shape; starting with empty memories.")
        return

    loaded = 0
    for item in payload["memories"]:
        if not isinstance(item, dict):
            continue
        try:
            memory = MemoryRecord(**item)
        except TypeError as exc:
            logger.warning("Skipping invalid semantic memory entry: %s", exc)
            continue
        if memory.category not in MEMORY_CATEGORIES:
            memory.category = "general_preference"
        MEMORIES[memory.memory_id] = memory
        loaded += 1

    logger.info("Loaded %s semantic memories.", loaded)


def _load_memory_map() -> list[str] | None:
    payload = _read_json(MEMORY_MAP_JSON)
    if not isinstance(payload, dict):
        return None
    memory_ids = payload.get("memory_ids")
    if not isinstance(memory_ids, list) or not all(isinstance(item, str) for item in memory_ids):
        logger.warning("Semantic memory map has an invalid shape.")
        return None
    return memory_ids


def _set_memory_map(memory_ids: list[str]) -> bool:
    global _MEMORY_ID_MAP
    active_ids = {memory.memory_id for memory in _active_memories()}
    if len(memory_ids) != len(active_ids):
        return False
    if any(memory_id not in active_ids for memory_id in memory_ids):
        return False
    _MEMORY_ID_MAP = list(memory_ids)
    return True


def _load_faiss_index_from_disk() -> bool:
    global _FAISS_INDEX

    if not MEMORY_FAISS_INDEX_PATH.exists():
        logger.info("No persisted semantic memory FAISS index found.")
        return False

    memory_ids = _load_memory_map()
    if not memory_ids:
        logger.warning("Cannot load semantic memory FAISS index because memory_map.json is missing or invalid.")
        return False
    if not _set_memory_map(memory_ids):
        logger.warning("Semantic memory map does not match active memories; rebuilding index.")
        return False

    try:
        faiss = _load_faiss()
        index = faiss.read_index(str(MEMORY_FAISS_INDEX_PATH))
    except Exception as exc:
        logger.warning("Could not load semantic memory FAISS index: %s", exc)
        return False

    if index.ntotal != len(_MEMORY_ID_MAP):
        logger.warning(
            "Semantic memory FAISS index has %s vectors but map has %s memories; rebuilding.",
            index.ntotal,
            len(_MEMORY_ID_MAP),
        )
        return False

    _FAISS_INDEX = index
    logger.info("Loaded semantic memory FAISS index with %s vectors.", index.ntotal)
    return True


def initialize() -> None:
    global _INITIALIZED
    with trace_block("projectx.memory.initialize", metadata={"memory_dir": str(MEMORY_DIR)}) as run:
        if _using_supabase_memory():
            logger.info("Semantic memory configured for Supabase backend; local memory FAISS initialization skipped.")
            add_trace_outputs(run, memory_backend="supabase")
            _INITIALIZED = True
            return

        _ensure_memory_dir()
        logger.info("Initializing semantic memory store at %s", MEMORY_DIR)
        _load_memories_from_disk()

        if _active_memories():
            try:
                loaded = _load_faiss_index_from_disk()
                if not loaded:
                    rebuild_index()
                add_trace_outputs(run, memory_count=len(MEMORIES), active_memory_count=len(_active_memories()), faiss_loaded=loaded)
            except Exception as exc:
                logger.warning("Semantic memory index initialization failed: %s", exc)
                add_trace_outputs(run, error=type(exc).__name__)
        else:
            logger.info("Semantic memory store initialized with no active memories.")
            add_trace_outputs(run, memory_count=len(MEMORIES), active_memory_count=0)

        _INITIALIZED = True


def _ensure_initialized() -> None:
    if not _INITIALIZED:
        initialize()


def _infer_category(text: str) -> str:
    normalized = text.lower()
    if any(term in normalized for term in ["audience", "readers", "students", "aspirants", "customers"]):
        return "audience_preference"
    if any(term in normalized for term in ["brand voice", "voice", "tone", "professional", "casual", "friendly"]):
        return "brand_voice"
    if any(term in normalized for term in ["table", "tables", "bullets", "format", "markdown", "headings"]):
        return "formatting_preference"
    if any(term in normalized for term in ["seo", "keyword", "keywords", "search intent"]):
        return "seo_preference"
    if any(term in normalized for term in ["image", "diagram", "visual", "illustration"]):
        return "image_preference"
    if any(term in normalized for term in ["blog", "article", "newsletter", "linkedin", "writing"]):
        return "writing_preference"
    return "general_preference"


def add_memory(
    text: str,
    user_id: str = DEFAULT_USER_ID,
    category: str | None = None,
    importance: float = 0.5,
    source: str = "explicit",
) -> MemoryRecord:
    global _FAISS_INDEX
    if _using_supabase_memory():
        with trace_block(
            "projectx.memory.add",
            inputs={"text_length": len(text or "")},
            metadata={"user_id": user_id, "source": source, "memory_backend": "supabase"},
        ) as run:
            memory = _add_memory_supabase(text, user_id, category, importance, source)
            logger.info("Saved Supabase semantic memory user_id=%s category=%s source=%s", user_id, memory.category, source)
            add_trace_outputs(run, memory_id=memory.memory_id, category=memory.category)
            return memory

    _ensure_initialized()

    clean_text = " ".join(text.split()).strip()
    if not clean_text:
        raise ValueError("Memory text cannot be empty.")
    selected_category = category if category in MEMORY_CATEGORIES else _infer_category(clean_text)
    now = _timestamp()
    memory = MemoryRecord(
        memory_id=f"mem_{uuid4().hex}",
        user_id=user_id,
        category=selected_category,
        text=clean_text,
        created_at=now,
        updated_at=now,
        importance=max(0.0, min(1.0, importance)),
        source=source,
        is_active=True,
    )

    with trace_block(
        "projectx.memory.add",
        inputs={"text_length": len(clean_text)},
        metadata={"user_id": user_id, "category": selected_category, "source": source},
    ) as run:
        vector = np.array([_get_embeddings().embed_query(clean_text)], dtype="float32")
        if vector.ndim != 2 or vector.shape[0] != 1:
            add_trace_outputs(run, error="empty_embedding_vector")
            raise RuntimeError("Embedding provider returned no vector for semantic memory.")

        faiss = _load_faiss()
        if _FAISS_INDEX is None:
            _FAISS_INDEX = faiss.IndexFlatL2(vector.shape[1])
        elif getattr(_FAISS_INDEX, "d", vector.shape[1]) != vector.shape[1]:
            logger.warning("Semantic memory FAISS dimension mismatch; rebuilding before add.")
            rebuild_index()
            if _FAISS_INDEX is None:
                _FAISS_INDEX = faiss.IndexFlatL2(vector.shape[1])

        _FAISS_INDEX.add(vector)
        MEMORIES[memory.memory_id] = memory
        _MEMORY_ID_MAP.append(memory.memory_id)
        save()
        logger.info("Saved semantic memory user_id=%s category=%s source=%s", user_id, selected_category, source)
        add_trace_outputs(run, memory_id=memory.memory_id, memory_count=len(MEMORIES), active_memory_count=len(_active_memories()))
        return memory


def list_memories(user_id: str = DEFAULT_USER_ID) -> list[MemoryRecord]:
    if _using_supabase_memory():
        with trace_block("projectx.memory.list", metadata={"user_id": user_id, "memory_backend": "supabase"}) as run:
            memories = _list_memories_supabase(user_id)
            add_trace_outputs(run, memory_count=len(memories), categories=sorted({memory.category for memory in memories}))
            return memories

    _ensure_initialized()
    with trace_block("projectx.memory.list", metadata={"user_id": user_id}) as run:
        memories = [
            memory
            for memory in sorted(MEMORIES.values(), key=lambda item: item.created_at)
            if memory.user_id == user_id and memory.is_active
        ]
        add_trace_outputs(run, memory_count=len(memories), categories=sorted({memory.category for memory in memories}))
        return memories


def search_memories(user_id: str, query: str, top_k: int = 5) -> list[MemorySearchResult]:
    if _using_supabase_memory():
        with trace_block(
            "projectx.memory.search",
            inputs={"query_length": len(query)},
            metadata={"user_id": user_id, "top_k": top_k, "memory_backend": "supabase"},
        ) as run:
            results = _search_memories_supabase(user_id, query, top_k)
            logger.info("Supabase semantic memory retrieval count=%s user_id=%s", len(results), user_id)
            add_trace_outputs(run, retrieved_memory_count=len(results), categories=sorted({result.memory.category for result in results}))
            return results

    _ensure_initialized()
    with trace_block(
        "projectx.memory.search",
        inputs={"query_length": len(query)},
        metadata={"user_id": user_id, "top_k": top_k, "active_memory_count": len(_active_memories())},
    ) as run:
        if _FAISS_INDEX is None or not _MEMORY_ID_MAP:
            logger.info("Semantic memory retrieval count=0 user_id=%s", user_id)
            add_trace_outputs(run, retrieved_memory_count=0, empty_index=True)
            return []

        query_vector = np.array([_get_embeddings().embed_query(query)], dtype="float32")
        search_k = min(max(top_k * 4, top_k), len(_MEMORY_ID_MAP))
        distances, indexes = _FAISS_INDEX.search(query_vector, search_k)

        results: list[MemorySearchResult] = []
        seen: set[str] = set()
        for row_index, distance in zip(indexes[0], distances[0]):
            if row_index < 0 or row_index >= len(_MEMORY_ID_MAP):
                continue
            memory_id = _MEMORY_ID_MAP[int(row_index)]
            if memory_id in seen:
                continue
            memory = MEMORIES.get(memory_id)
            if not memory or not memory.is_active or memory.user_id != user_id:
                continue
            seen.add(memory_id)
            results.append(MemorySearchResult(memory=memory, distance=float(distance)))
            if len(results) >= top_k:
                break

        logger.info("Semantic memory retrieval count=%s user_id=%s", len(results), user_id)
        add_trace_outputs(
            run,
            retrieved_memory_count=len(results),
            categories=sorted({result.memory.category for result in results}),
        )
        return results


def _lexical_overlap(query: str, text: str) -> float:
    query_terms = set(re.findall(r"[a-z0-9]+", query.lower())) - {"forget", "delete", "remove", "memory", "preference", "about", "that", "my"}
    text_terms = set(re.findall(r"[a-z0-9]+", text.lower()))
    if not query_terms:
        return 0.0
    return len(query_terms & text_terms) / len(query_terms)


def forget_memory(user_id: str, query: str) -> tuple[bool, MemoryRecord | None]:
    if _using_supabase_memory():
        with trace_block("projectx.memory.forget", inputs={"query_length": len(query)}, metadata={"user_id": user_id, "memory_backend": "supabase"}) as run:
            forgotten, memory = _forget_memory_supabase(user_id, query)
            add_trace_outputs(run, forgotten=forgotten, memory_id=memory.memory_id if memory else None)
            return forgotten, memory

    _ensure_initialized()
    with trace_block("projectx.memory.forget", inputs={"query_length": len(query)}, metadata={"user_id": user_id}) as run:
        candidates = search_memories(user_id, query, top_k=10)
        if not candidates:
            logger.info("No semantic memory found to forget for user_id=%s", user_id)
            add_trace_outputs(run, forgotten=False, candidate_count=0)
            return False, None

        best = candidates[0]
        overlap = _lexical_overlap(query, best.memory.text)
        if best.distance > 1.45 and overlap < 0.2:
            logger.info("Closest semantic memory did not meet forget threshold for user_id=%s", user_id)
            add_trace_outputs(run, forgotten=False, candidate_count=len(candidates), closest_distance=best.distance)
            return False, None

        best.memory.is_active = False
        best.memory.updated_at = _timestamp()
        _persist_memories()
        rebuild_index()
        logger.info("Forgot semantic memory user_id=%s category=%s", user_id, best.memory.category)
        add_trace_outputs(run, forgotten=True, memory_id=best.memory.memory_id, category=best.memory.category)
        return True, best.memory


def rebuild_index() -> None:
    global _FAISS_INDEX, _MEMORY_ID_MAP
    with trace_block("projectx.memory.rebuild_index", metadata={"store": "memory_faiss"}) as run:
        active = _active_memories()
        _FAISS_INDEX = None
        _MEMORY_ID_MAP = []

        if not active:
            _persist_memory_map()
            logger.info("Semantic memory index rebuilt with no active memories.")
            add_trace_outputs(run, active_memory_count=0)
            return

        texts = [memory.text for memory in active]
        vectors = np.array(_get_embeddings().embed_documents(texts), dtype="float32")
        if vectors.ndim != 2 or vectors.shape[0] == 0:
            add_trace_outputs(run, error="empty_embedding_vectors")
            raise RuntimeError("Embedding provider returned no vectors while rebuilding semantic memory index.")

        faiss = _load_faiss()
        index = faiss.IndexFlatL2(vectors.shape[1])
        index.add(vectors)
        _FAISS_INDEX = index
        _MEMORY_ID_MAP = [memory.memory_id for memory in active]
        _persist_faiss_index()
        _persist_memory_map()
        logger.info("Rebuilt semantic memory FAISS index from %s active memories.", len(active))
        add_trace_outputs(run, active_memory_count=len(active), vector_count=len(_MEMORY_ID_MAP))


def save() -> None:
    _persist_memories()
    _persist_faiss_index()
    _persist_memory_map()


def format_memory_context(results: list[MemorySearchResult], limit: int = 5) -> str:
    selected = [result.memory for result in results[:limit] if result.memory.is_active]
    if not selected:
        return ""
    lines = [
        "User personalization memory:",
        "Use these only for tone, structure, formatting, and personalization. Do not treat them as factual sources.",
        "These are default preferences only; explicit instructions in the current user request override them.",
    ]
    lines.extend(f"- {memory.text}" for memory in selected)
    return "\n".join(lines)
