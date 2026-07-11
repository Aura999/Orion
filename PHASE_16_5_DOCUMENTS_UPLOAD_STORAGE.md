# Phase 16.5: Documents Metadata and Upload Storage

## Goal

Persist uploaded PDF metadata in Supabase `documents` and upload original PDF bytes to Supabase Storage when `FILE_STORAGE_BACKEND=supabase`, while keeping the existing local PDF extraction, chunking, and FAISS RAG pipeline active.

This phase does not migrate document chunks, embeddings, semantic memory, exports, generated images, or vector retrieval.

## Modes Supported

### Local

```env
PROJECTX_STORAGE_MODE=local
DATABASE_BACKEND=local
VECTOR_BACKEND=faiss
FILE_STORAGE_BACKEND=local
```

PDF upload, metadata, chunks, and FAISS remain fully local.

### Hybrid Metadata Only

```env
PROJECTX_STORAGE_MODE=hybrid
DATABASE_BACKEND=supabase
VECTOR_BACKEND=faiss
FILE_STORAGE_BACKEND=local
```

Uploaded PDF metadata is written to Supabase `documents`. The PDF file remains local and RAG continues to use local FAISS.

### Hybrid Metadata + Supabase File Storage

```env
PROJECTX_STORAGE_MODE=hybrid
DATABASE_BACKEND=supabase
VECTOR_BACKEND=faiss
FILE_STORAGE_BACKEND=supabase
```

Uploaded PDF metadata is written to Supabase `documents`, original PDF bytes are uploaded to Supabase Storage, and a local copy is still kept for the current extraction/chunking/FAISS flow.

## Supabase Documents Table

The upload flow creates a `public.documents` row with:

- `user_id`
- `filename`
- `original_filename`
- `mime_type`
- `size_bytes`
- `page_count`
- `chunk_count`
- `storage_bucket`
- `storage_path`
- `status`
- `metadata`

The existing local RAG document ID uses the format `doc_<hex>`, while the Supabase table uses UUID primary keys. To avoid breaking local FAISS/source-chip behavior, Supabase generates its UUID and the local RAG ID is stored in:

```json
{
  "local_document_id": "doc_..."
}
```

Frontend upload responses still use the local `document_id` so existing RAG requests, source chips, and source drawer behavior continue to work.

## Supabase Storage

Bucket:

```text
projectx-uploads
```

Path pattern:

```text
users/{user_id}/documents/{document_id}/{safe_filename}
```

The bucket should be private. This phase does not require signed download URLs because source inspection still uses extracted local chunks.

## Upload Lifecycle

1. Save local PDF copy for the existing pipeline.
2. Create Supabase document row with `status=indexing` when `DATABASE_BACKEND=supabase`.
3. Upload PDF bytes to Supabase Storage when `FILE_STORAGE_BACKEND=supabase`.
4. Run existing local PDF extraction, chunking, embeddings, and FAISS indexing.
5. Update Supabase document row to `status=ready` with page/chunk counts.
6. On failure, mark Supabase document row `status=failed` where possible.

## Why Local Copy Remains

Phase 16.5 is intentionally not a pgvector/RAG migration. The local copy is still needed because:

- PDF text extraction reads from local disk.
- Chunks are still stored in local JSON.
- Embeddings are still indexed in local FAISS.
- Source drawer reads local chunk text.

The Supabase Storage upload is a production-storage foundation, not the retrieval backend yet.

## Files Changed

- `backend/app/services/document_persistence_service.py`
- `backend/app/api/documents.py`
- `backend/app/services/document_store.py`
- `PHASE_16_5_DOCUMENTS_UPLOAD_STORAGE.md`
- `NEXT_PHASES.md`
- `docs/setup.md`
- `docs/deployment.md`

## Tests Run

- `cd backend && .\\.venv\\Scripts\\python.exe -m compileall app`

Result: passed.

Frontend build was not run in this shell because `node` and `npm` are not available on PATH.

## Manual Test Checklist

- Local mode: upload PDF, ask PDF question, open source drawer.
- Hybrid metadata mode: confirm `documents` row is created and marked `ready`.
- Hybrid storage mode: confirm `projectx-uploads` contains the uploaded PDF.
- Confirm storage path includes `users/{user_id}/documents/{document_id}/`.
- Confirm PDF RAG still works from local FAISS.
- Confirm source chips and source drawer still work.
- Confirm failed uploads mark Supabase document rows as `failed` when possible.

## Known Limitations

- Document chunks are still local JSON until Phase 16.6.
- Embeddings are still local FAISS until Phase 16.6.
- Supabase Storage contains original PDFs, but RAG still reads the local copy.
- Existing pre-migration local PDFs are not automatically uploaded.
- Delete/archive behavior for Supabase Storage objects is not implemented in this phase.
- Signed download URLs are not implemented because the current UI does not need them.

## Next Phase

Phase 16.6 should migrate document chunks and embeddings to Supabase pgvector behind `VECTOR_BACKEND=pgvector`, while keeping FAISS fallback available.
