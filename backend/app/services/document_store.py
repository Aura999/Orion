from __future__ import annotations

import json
import logging
import re
import shutil
from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, BinaryIO

import numpy as np
from langchain_openai import OpenAIEmbeddings

from app.services.pdf_loader import DocumentChunk
from app.config.settings import storage_dir
from app.utils.observability import add_trace_outputs, trace_block

logger = logging.getLogger(__name__)

STORAGE_DIR = storage_dir()
UPLOADS_DIR = STORAGE_DIR / "uploads"
DOCUMENTS_DIR = STORAGE_DIR / "documents"
INDEXES_DIR = STORAGE_DIR / "indexes"
DOCUMENTS_JSON = DOCUMENTS_DIR / "documents.json"
FAISS_INDEX_PATH = INDEXES_DIR / "faiss.index"
CHUNK_MAP_JSON = INDEXES_DIR / "chunk_map.json"


@dataclass
class StoredChunk:
    document_id: str
    filename: str
    page_number: int
    chunk_index: int
    text: str
    chunk_id: str = ""

    def __post_init__(self) -> None:
        if not self.chunk_id:
            self.chunk_id = f"{self.document_id}_chunk_{self.chunk_index}"

    @property
    def source_id(self) -> str:
        return self.chunk_id


@dataclass
class DocumentMetadata:
    document_id: str
    filename: str
    pages: int
    characters: int
    user_id: str | None = None
    status: str = "indexed"
    created_at: str = field(default_factory=lambda: datetime.utcnow().isoformat() + "Z")
    original_filename: str = ""
    upload_time: str = ""
    file_path: str = ""
    num_chunks: int = 0
    file_size_bytes: int = 0

    def __post_init__(self) -> None:
        if not self.original_filename:
            self.original_filename = self.filename
        if not self.upload_time:
            self.upload_time = self.created_at


DOCUMENT_REGISTRY: dict[str, DocumentMetadata] = {}
DOCUMENT_CHUNKS: dict[str, list[StoredChunk]] = {}
_EMBEDDINGS: OpenAIEmbeddings | None = None
_FAISS_INDEX: Any | None = None
_VECTOR_CHUNKS: list[StoredChunk] = []
_CHUNK_ID_MAP: list[str] = []
_INITIALIZED = False


def _timestamp() -> str:
    return datetime.utcnow().isoformat() + "Z"


def _ensure_storage_dirs() -> None:
    UPLOADS_DIR.mkdir(parents=True, exist_ok=True)
    DOCUMENTS_DIR.mkdir(parents=True, exist_ok=True)
    INDEXES_DIR.mkdir(parents=True, exist_ok=True)


def _safe_display_filename(filename: str | None) -> str:
    basename = Path(filename or "document.pdf").name.strip() or "document.pdf"
    basename = re.sub(r"[\x00-\x1f\x7f]+", "", basename)
    basename = re.sub(r"[\\/]+", "-", basename)
    basename = re.sub(r"\s+", " ", basename).strip()
    if not basename.lower().endswith(".pdf"):
        basename = f"{basename}.pdf"
    if len(basename) > 160:
        stem = Path(basename).stem[:145].rstrip() or "document"
        basename = f"{stem}.pdf"
    return basename or "document.pdf"


def _safe_upload_path(document_id: str) -> Path:
    if not re.fullmatch(r"doc_[a-f0-9]{32}", document_id):
        raise ValueError("Invalid document_id format.")
    return UPLOADS_DIR / f"{document_id}.pdf"


def _get_embeddings() -> OpenAIEmbeddings:
    global _EMBEDDINGS
    if _EMBEDDINGS is None:
        _EMBEDDINGS = OpenAIEmbeddings(model="text-embedding-3-small")
    return _EMBEDDINGS


def _load_faiss():
    try:
        import faiss  # type: ignore
    except ImportError as exc:
        raise RuntimeError("faiss-cpu is not installed. Install faiss-cpu to index documents.") from exc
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
        logger.warning("Could not read %s: %s", path, exc)
        return None


def _persist_documents() -> None:
    payload = {
        "version": 1,
        "documents": [asdict(metadata) for metadata in DOCUMENT_REGISTRY.values()],
        "chunks": [asdict(chunk) for chunks in DOCUMENT_CHUNKS.values() for chunk in chunks],
        "saved_at": _timestamp(),
    }
    try:
        _write_json(DOCUMENTS_JSON, payload)
    except Exception as exc:
        logger.warning("Failed to persist document metadata: %s", exc)
        raise


def _persist_chunk_map() -> None:
    try:
        _write_json(CHUNK_MAP_JSON, {"version": 1, "chunk_ids": _CHUNK_ID_MAP, "saved_at": _timestamp()})
    except Exception as exc:
        logger.warning("Failed to persist FAISS chunk map: %s", exc)
        raise


def _persist_faiss_index() -> None:
    if _FAISS_INDEX is None:
        return
    faiss = _load_faiss()
    try:
        faiss.write_index(_FAISS_INDEX, str(FAISS_INDEX_PATH))
    except Exception as exc:
        logger.warning("Failed to persist FAISS index: %s", exc)
        raise


def _load_documents_from_disk() -> None:
    DOCUMENT_REGISTRY.clear()
    DOCUMENT_CHUNKS.clear()

    payload = _read_json(DOCUMENTS_JSON)
    if not isinstance(payload, dict):
        if payload is None:
            logger.info("No persisted document metadata found at startup.")
        else:
            logger.warning("Persisted document metadata has an invalid shape.")
        return

    documents = payload.get("documents", [])
    chunks = payload.get("chunks", [])
    if not isinstance(documents, list) or not isinstance(chunks, list):
        logger.warning("Persisted document metadata is missing documents or chunks lists.")
        return

    loaded_docs = 0
    for item in documents:
        if not isinstance(item, dict):
            continue
        try:
            metadata = DocumentMetadata(**item)
        except TypeError as exc:
            logger.warning("Skipping invalid document metadata entry: %s", exc)
            continue
        DOCUMENT_REGISTRY[metadata.document_id] = metadata
        DOCUMENT_CHUNKS.setdefault(metadata.document_id, [])
        loaded_docs += 1

    loaded_chunks = 0
    for item in chunks:
        if not isinstance(item, dict):
            continue
        try:
            chunk = StoredChunk(**item)
        except TypeError as exc:
            logger.warning("Skipping invalid chunk metadata entry: %s", exc)
            continue
        if chunk.document_id not in DOCUMENT_REGISTRY:
            logger.warning("Skipping chunk for missing document_id=%s", chunk.document_id)
            continue
        DOCUMENT_CHUNKS.setdefault(chunk.document_id, []).append(chunk)
        loaded_chunks += 1

    for document_id, document_chunks in DOCUMENT_CHUNKS.items():
        document_chunks.sort(key=lambda chunk: chunk.chunk_index)
        metadata = DOCUMENT_REGISTRY.get(document_id)
        if metadata:
            metadata.num_chunks = len(document_chunks)

    logger.info("Loaded %s persisted documents and %s chunks.", loaded_docs, loaded_chunks)


def _load_chunk_map() -> list[str] | None:
    payload = _read_json(CHUNK_MAP_JSON)
    if not isinstance(payload, dict):
        return None
    chunk_ids = payload.get("chunk_ids")
    if not isinstance(chunk_ids, list) or not all(isinstance(item, str) for item in chunk_ids):
        logger.warning("Persisted chunk map has an invalid shape.")
        return None
    return chunk_ids


def _all_chunks_by_id() -> dict[str, StoredChunk]:
    return {
        chunk.chunk_id: chunk
        for chunks in DOCUMENT_CHUNKS.values()
        for chunk in sorted(chunks, key=lambda item: item.chunk_index)
    }


def _set_vector_chunks_from_chunk_ids(chunk_ids: list[str]) -> bool:
    global _VECTOR_CHUNKS, _CHUNK_ID_MAP

    chunks_by_id = _all_chunks_by_id()
    if len(chunk_ids) != len(chunks_by_id):
        return False

    vector_chunks: list[StoredChunk] = []
    for chunk_id in chunk_ids:
        chunk = chunks_by_id.get(chunk_id)
        if chunk is None:
            return False
        vector_chunks.append(chunk)

    _CHUNK_ID_MAP = list(chunk_ids)
    _VECTOR_CHUNKS = vector_chunks
    return True


def _load_faiss_index_from_disk() -> bool:
    global _FAISS_INDEX

    if not FAISS_INDEX_PATH.exists():
        logger.info("No persisted FAISS index found.")
        return False

    chunk_ids = _load_chunk_map()
    if not chunk_ids:
        logger.warning("Cannot load FAISS index because chunk_map.json is missing or invalid.")
        return False

    if not _set_vector_chunks_from_chunk_ids(chunk_ids):
        logger.warning("FAISS chunk map does not match persisted chunks; rebuilding index.")
        return False

    try:
        faiss = _load_faiss()
        index = faiss.read_index(str(FAISS_INDEX_PATH))
    except Exception as exc:
        logger.warning("Could not load persisted FAISS index: %s", exc)
        return False

    if index.ntotal != len(_VECTOR_CHUNKS):
        logger.warning(
            "Persisted FAISS index has %s vectors but chunk map has %s chunks; rebuilding index.",
            index.ntotal,
            len(_VECTOR_CHUNKS),
        )
        return False

    _FAISS_INDEX = index
    logger.info("Loaded persisted FAISS index with %s vectors.", index.ntotal)
    return True


def _ordered_persisted_chunks() -> list[StoredChunk]:
    chunks: list[StoredChunk] = []
    for document_id in sorted(DOCUMENT_CHUNKS):
        chunks.extend(sorted(DOCUMENT_CHUNKS[document_id], key=lambda chunk: chunk.chunk_index))
    return chunks


def rebuild_faiss_index() -> None:
    global _FAISS_INDEX, _VECTOR_CHUNKS, _CHUNK_ID_MAP

    with trace_block("projectx.documents.rebuild_index", metadata={"store": "document_faiss"}) as run:
        chunks = _ordered_persisted_chunks()
        _VECTOR_CHUNKS = []
        _CHUNK_ID_MAP = []
        _FAISS_INDEX = None

        if not chunks:
            logger.info("No persisted chunks available for FAISS rebuild.")
            _persist_chunk_map()
            add_trace_outputs(run, rebuilt_chunk_count=0)
            return

        texts = [chunk.text for chunk in chunks]
        vectors = np.array(_get_embeddings().embed_documents(texts), dtype="float32")
        if vectors.ndim != 2 or vectors.shape[0] == 0:
            add_trace_outputs(run, error="empty_embedding_vectors")
            raise RuntimeError("Embedding provider returned no vectors while rebuilding FAISS.")

        faiss = _load_faiss()
        index = faiss.IndexFlatL2(vectors.shape[1])
        index.add(vectors)

        _FAISS_INDEX = index
        _VECTOR_CHUNKS = chunks
        _CHUNK_ID_MAP = [chunk.chunk_id for chunk in chunks]
        _persist_faiss_index()
        _persist_chunk_map()
        logger.info("Rebuilt FAISS index from %s persisted chunks.", len(chunks))
        add_trace_outputs(run, rebuilt_chunk_count=len(chunks), document_count=len(DOCUMENT_REGISTRY))


def initialize_document_store() -> None:
    global _INITIALIZED

    with trace_block("projectx.documents.initialize", metadata={"storage_dir": str(STORAGE_DIR)}) as run:
        _ensure_storage_dirs()
        logger.info("Initializing persistent document store at %s", STORAGE_DIR)
        _load_documents_from_disk()

        if DOCUMENT_CHUNKS:
            try:
                loaded = _load_faiss_index_from_disk()
                if not loaded:
                    rebuild_faiss_index()
                add_trace_outputs(run, faiss_loaded=loaded, document_count=len(DOCUMENT_REGISTRY), chunk_count=sum(len(chunks) for chunks in DOCUMENT_CHUNKS.values()))
            except Exception as exc:
                logger.warning("FAISS startup initialization failed: %s", exc)
                add_trace_outputs(run, error=type(exc).__name__)
        else:
            logger.info("Document store initialized with no persisted chunks.")
            add_trace_outputs(run, document_count=len(DOCUMENT_REGISTRY), chunk_count=0)

        _INITIALIZED = True


def _ensure_initialized() -> None:
    if not _INITIALIZED:
        initialize_document_store()


def save_uploaded_pdf(document_id: str, source: BinaryIO) -> Path:
    _ensure_initialized()
    with trace_block("projectx.documents.upload", metadata={"document_id": document_id}) as run:
        out_path = _safe_upload_path(document_id)
        try:
            source.seek(0)
        except Exception:
            pass
        with out_path.open("wb") as target:
            shutil.copyfileobj(source, target)
        logger.info("Saved uploaded PDF for document_id=%s at %s", document_id, out_path)
        add_trace_outputs(run, file_size_bytes=out_path.stat().st_size)
        return out_path


def add_document(
    document_id: str,
    filename: str,
    chunks: list[DocumentChunk],
    pages: int,
    characters: int,
    file_path: str | Path | None = None,
    file_size_bytes: int = 0,
    user_id: str | None = None,
) -> DocumentMetadata:
    global _FAISS_INDEX

    _ensure_initialized()
    display_filename = _safe_display_filename(filename)
    upload_time = _timestamp()
    persisted_file_path = str(file_path) if file_path else str(_safe_upload_path(document_id))

    with trace_block(
        "projectx.documents.index",
        metadata={
            "document_id": document_id,
            "filename": display_filename,
            "pages": pages,
            "chunk_count": len(chunks),
            "file_size_bytes": file_size_bytes,
            "user_id": user_id,
        },
    ) as run:
        stored_chunks = [
            StoredChunk(
                chunk_id=f"{document_id}_chunk_{chunk.chunk_index}",
                document_id=document_id,
                filename=display_filename,
                page_number=chunk.page_number,
                chunk_index=chunk.chunk_index,
                text=chunk.text,
            )
            for chunk in chunks
        ]

        if not stored_chunks:
            add_trace_outputs(run, error="no_chunks")
            raise RuntimeError("Cannot index a document with no chunks.")

        texts = [chunk.text for chunk in stored_chunks]
        vectors = np.array(_get_embeddings().embed_documents(texts), dtype="float32")
        if vectors.ndim != 2 or vectors.shape[0] == 0:
            add_trace_outputs(run, error="empty_embedding_vectors")
            raise RuntimeError("Embedding provider returned no vectors.")

        faiss = _load_faiss()
        if _FAISS_INDEX is None:
            _FAISS_INDEX = faiss.IndexFlatL2(vectors.shape[1])
        elif getattr(_FAISS_INDEX, "d", vectors.shape[1]) != vectors.shape[1]:
            logger.warning("Existing FAISS dimension does not match new vectors; rebuilding before add.")
            rebuild_faiss_index()
            if _FAISS_INDEX is None:
                _FAISS_INDEX = faiss.IndexFlatL2(vectors.shape[1])

        _FAISS_INDEX.add(vectors)

        metadata = DocumentMetadata(
            document_id=document_id,
            filename=display_filename,
            original_filename=display_filename,
            pages=pages,
            characters=characters,
            user_id=user_id,
            status="indexed",
            created_at=upload_time,
            upload_time=upload_time,
            file_path=persisted_file_path,
            num_chunks=len(stored_chunks),
            file_size_bytes=file_size_bytes,
        )
        DOCUMENT_REGISTRY[document_id] = metadata
        DOCUMENT_CHUNKS[document_id] = stored_chunks
        _VECTOR_CHUNKS.extend(stored_chunks)
        _CHUNK_ID_MAP.extend(chunk.chunk_id for chunk in stored_chunks)

        _persist_documents()
        _persist_faiss_index()
        _persist_chunk_map()
        logger.info(
            "Indexed document_id=%s filename=%s chunks=%s pages=%s",
            document_id,
            display_filename,
            len(stored_chunks),
            pages,
        )
        add_trace_outputs(run, indexed_chunk_count=len(stored_chunks), vector_count=len(_VECTOR_CHUNKS))
        return metadata


def get_document_metadata(document_id: str) -> DocumentMetadata | None:
    _ensure_initialized()
    return DOCUMENT_REGISTRY.get(document_id)


def list_document_metadata(user_id: str | None = None) -> list[DocumentMetadata]:
    _ensure_initialized()
    documents = list(DOCUMENT_REGISTRY.values())
    if user_id:
        documents = [document for document in documents if document.user_id in {None, user_id}]
    return sorted(documents, key=lambda document: document.created_at, reverse=True)


def get_document_chunk(document_id: str, chunk_index: int) -> StoredChunk | None:
    _ensure_initialized()
    for chunk in DOCUMENT_CHUNKS.get(document_id, []):
        if chunk.chunk_index == chunk_index:
            return chunk
    return None


def get_document_chunks(document_id: str) -> list[StoredChunk]:
    _ensure_initialized()
    return list(DOCUMENT_CHUNKS.get(document_id, []))


def get_chunk_context(document_id: str, chunk_index: int) -> dict | None:
    chunk = get_document_chunk(document_id, chunk_index)
    if chunk is None:
        return None

    chunks = sorted(DOCUMENT_CHUNKS.get(document_id, []), key=lambda item: item.chunk_index)
    before = []
    after = []
    for candidate in chunks:
        if candidate.chunk_index in {chunk_index - 2, chunk_index - 1}:
            before.append(candidate.text)
        elif candidate.chunk_index in {chunk_index + 1, chunk_index + 2}:
            after.append(candidate.text)

    return {
        "document_id": chunk.document_id,
        "filename": chunk.filename,
        "page": chunk.page_number,
        "chunk_index": chunk.chunk_index,
        "before": "\n\n".join(before),
        "highlight": chunk.text,
        "after": "\n\n".join(after),
    }


def missing_document_ids(document_ids: list[str] | None = None) -> list[str]:
    _ensure_initialized()
    if not document_ids:
        return []
    missing = [document_id for document_id in document_ids if document_id not in DOCUMENT_REGISTRY]
    if missing:
        logger.warning("Missing document IDs requested: %s", ", ".join(missing))
    return missing


def has_documents(document_ids: list[str] | None = None) -> bool:
    _ensure_initialized()
    if document_ids:
        return any(document_id in DOCUMENT_REGISTRY for document_id in document_ids)
    return bool(DOCUMENT_REGISTRY)


def retrieve_relevant_chunks(
    query: str,
    document_ids: list[str] | None = None,
    k: int = 5,
) -> list[StoredChunk]:
    _ensure_initialized()
    with trace_block(
        "projectx.documents.search",
        inputs={"query_length": len(query)},
        metadata={"selected_document_ids_count": len(document_ids or []), "k": k, "vector_count": len(_VECTOR_CHUNKS)},
    ) as run:
        if not _VECTOR_CHUNKS or _FAISS_INDEX is None:
            add_trace_outputs(run, retrieved_chunk_count=0, empty_index=True)
            return []

        allowed_ids = set(document_ids or [])
        search_k = min(max(k * 8, k), len(_VECTOR_CHUNKS))
        query_vector = np.array([_get_embeddings().embed_query(query)], dtype="float32")
        distances, indexes = _FAISS_INDEX.search(query_vector, search_k)  # type: ignore[union-attr]

        results: list[StoredChunk] = []
        seen: set[tuple[str, int]] = set()
        for index in indexes[0]:
            if index < 0 or index >= len(_VECTOR_CHUNKS):
                continue
            chunk = _VECTOR_CHUNKS[int(index)]
            if allowed_ids and chunk.document_id not in allowed_ids:
                continue
            key = (chunk.document_id, chunk.chunk_index)
            if key in seen:
                continue
            seen.add(key)
            results.append(chunk)
            if len(results) >= k:
                break
        add_trace_outputs(
            run,
            retrieved_chunk_count=len(results),
            top_pages=[chunk.page_number for chunk in results[:5]],
            filenames=list({chunk.filename for chunk in results})[:5],
        )
        return results
