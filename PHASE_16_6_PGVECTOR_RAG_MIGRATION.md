# Phase 16.6: Document Chunks and pgvector RAG Migration

## Goal

Persist extracted PDF chunks and embeddings in Supabase `document_chunks`, and enable user-scoped RAG retrieval through Supabase pgvector when `VECTOR_BACKEND=pgvector`.

The existing local JSON + FAISS RAG path remains available and unchanged when `VECTOR_BACKEND=faiss`.

## Modes Supported

### Local FAISS

```env
PROJECTX_STORAGE_MODE=local
DATABASE_BACKEND=local
VECTOR_BACKEND=faiss
FILE_STORAGE_BACKEND=local
```

Current local PDF RAG behavior remains unchanged.

### Hybrid FAISS

```env
PROJECTX_STORAGE_MODE=hybrid
DATABASE_BACKEND=supabase
VECTOR_BACKEND=faiss
FILE_STORAGE_BACKEND=supabase
```

Documents and chunks are written to Supabase, original PDFs can be uploaded to Supabase Storage, but retrieval still uses local FAISS.

### Hybrid pgvector

```env
PROJECTX_STORAGE_MODE=hybrid
DATABASE_BACKEND=supabase
VECTOR_BACKEND=pgvector
FILE_STORAGE_BACKEND=supabase
```

PDF chunks and embeddings are saved to Supabase `document_chunks`, and RAG retrieval uses the `match_document_chunks` RPC.

## Chunk Persistence

Upload indexing now writes chunk rows to Supabase when `DATABASE_BACKEND=supabase`.

Each chunk row stores:

- `document_id` as the Supabase UUID from `documents.id`
- `user_id`
- `chunk_index`
- `page_number`
- `content`
- `embedding`
- `metadata`

Chunk metadata includes:

```json
{
  "filename": "example.pdf",
  "original_filename": "example.pdf",
  "local_document_id": "doc_...",
  "local_chunk_id": "doc_..._chunk_0",
  "source_type": "pdf",
  "embedding_model": "text-embedding-3-small",
  "embedding_dimension": 1536
}
```

The local `doc_...` ID is preserved because the existing frontend, source chips, source drawer, and local FAISS store use that ID. Supabase UUIDs are used internally for Postgres foreign keys and pgvector RPC calls.

## Embedding Dimension

ProjectX uses:

```python
OpenAIEmbeddings(model="text-embedding-3-small")
```

The SQL schema uses:

```sql
embedding vector(1536)
```

Phase 16.6 validates every stored query/chunk vector has length `1536` before inserting or searching. A mismatch raises a clear backend error instead of corrupting pgvector rows.

## pgvector Retrieval

When `VECTOR_BACKEND=pgvector`:

1. The RAG service embeds the user query.
2. Local `doc_...` IDs from the UI are resolved to Supabase `documents.id` UUIDs using `documents.metadata.local_document_id`.
3. The backend calls `match_document_chunks`.
4. Returned DB rows are converted into the existing `StoredChunk` shape.
5. Existing source deduplication and source formatting are reused.

This keeps source chips and source drawer behavior compatible.

## Source Drawer Compatibility

Source chips continue to use the local `doc_...` ID. In pgvector mode, if a local chunk lookup misses, the document chunk endpoint falls back to Supabase `document_chunks` and returns the same response shape:

- `document_id`
- `filename`
- `page`
- `chunk_index`
- `text`
- `display_text`

## Health Status

`GET /api/health/storage` now includes a safe pgvector status:

```json
{
  "supabase": {
    "pgvector": "ok"
  }
}
```

Possible statuses include `disabled`, `ok`, `schema_missing`, `misconfigured`, and `error`.

## Files Changed

- `backend/app/services/document_chunk_service.py`
- `backend/app/api/documents.py`
- `backend/app/services/rag_service.py`
- `backend/app/api/routes/chat.py`
- `backend/app/services/supabase_service.py`
- `PHASE_16_6_PGVECTOR_RAG_MIGRATION.md`
- `NEXT_PHASES.md`
- `docs/setup.md`
- `docs/deployment.md`

## Tests Run

- `cd backend && .\\.venv\\Scripts\\python.exe -m compileall app`

Result: passed.

Frontend build was not run in this shell because `node` and `npm` are not available on PATH.

## Manual Test Checklist

- Local FAISS mode: upload PDF, ask PDF question, open source drawer.
- Hybrid FAISS mode: upload PDF and confirm `document_chunks` rows are created while retrieval still uses FAISS.
- Hybrid pgvector mode: upload fresh PDF, ask PDF question, confirm `match_document_chunks` retrieval returns grounded sources.
- Confirm source chips open source drawer.
- Confirm conversations/messages/evaluations/feedback still persist.
- Confirm another user cannot retrieve the first user’s chunks.

## Known Limitations

- Semantic memory still uses local FAISS until Phase 16.7.
- Exports and generated images still use local storage until Phase 16.8.
- Existing pre-16.6 PDFs may need re-upload/re-indexing to populate `document_chunks`.
- pgvector ranking can differ from FAISS ranking.
- Local FAISS remains the development fallback.
- If HNSW indexes are unsupported in the Supabase project, switch the SQL migration to IVFFLAT as noted in the schema comments.

## Next Phase

Phase 16.7 should migrate semantic memory records and embeddings to Supabase `semantic_memories` with pgvector retrieval.
