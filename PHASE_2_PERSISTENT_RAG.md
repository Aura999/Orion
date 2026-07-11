# Phase 2 Persistent RAG

## What Was Implemented

ProjectX now persists uploaded PDFs, extracted document chunks, document metadata, FAISS index files, and the FAISS vector-to-chunk map on local disk.

The design is intentionally simple and portfolio-friendly:

- no external database
- no hosted vector DB
- stable document IDs
- JSON metadata for easy inspection
- FAISS index persistence for fast restarts
- automatic FAISS rebuild from saved chunks when index files are missing or corrupted

## Storage Layout

Runtime storage lives under `backend/storage/`.

```text
backend/storage/
  uploads/
    <document_id>.pdf
  documents/
    documents.json
  indexes/
    faiss.index
    chunk_map.json
```

Files:

- `uploads/<document_id>.pdf`: original uploaded PDF saved under a generated safe filename.
- `documents/documents.json`: document metadata and extracted chunks.
- `indexes/faiss.index`: persisted FAISS `IndexFlatL2`.
- `indexes/chunk_map.json`: ordered list of chunk IDs matching FAISS vector positions.

## Document Upload Flow

1. Frontend sends PDFs to `POST /api/documents/upload`.
2. Backend generates a stable ID such as `doc_<uuid_hex>`.
3. Backend saves the original PDF as `backend/storage/uploads/<document_id>.pdf`.
4. `pdf_loader.py` extracts page text from the saved file.
5. Extracted text is chunked with page numbers and chunk indexes.
6. `document_store.py` saves metadata and chunk text to `documents.json`.
7. Chunks are embedded with `text-embedding-3-small`.
8. Vectors are added to FAISS.
9. FAISS index and `chunk_map.json` are saved.
10. The response shape remains compatible with the frontend.

## Backend Restart Behavior

On FastAPI startup, `initialize_document_store()` runs from `backend/app/main.py`.

Startup behavior:

1. Create storage directories if needed.
2. Load `documents.json`.
3. Load persisted chunks into memory.
4. Try to load `faiss.index`.
5. Load `chunk_map.json`.
6. Validate that FAISS vector count matches the chunk map and saved chunks.
7. If validation passes, use the saved FAISS index.
8. If validation fails, rebuild FAISS from saved chunks.

The frontend can keep old document IDs in localStorage. If those IDs exist in persisted backend storage, RAG works after restart without re-uploading.

## FAISS Persistence and Rebuild Strategy

The FAISS index is treated as a rebuildable cache.

- `documents.json` is the source of truth for document metadata and chunk text.
- `chunk_map.json` maps FAISS row order to chunk IDs.
- `faiss.index` stores the vector index.

If `faiss.index` is deleted or corrupted, the backend rebuilds it from persisted chunks and saves a new index.

If `chunk_map.json` is missing or inconsistent, the backend rebuilds FAISS and writes a fresh chunk map.

If `documents.json` is missing or corrupted, the backend logs a warning and starts with no recovered documents.

## Stale Document Handling

If a request includes document IDs that are not in backend storage:

- the backend logs the missing IDs
- if at least one requested ID still exists, retrieval continues against the existing documents
- if none exist, the backend returns a clear missing-document message
- the frontend receives normal token/source/done events and does not crash

## Limitations

- Storage is local to one backend instance.
- There is no user/session isolation yet.
- There is no document deletion endpoint yet.
- There is no duplicate upload detection yet.
- `documents.json` stores chunk text directly, which is simple but not ideal for very large collections.
- Embeddings are not stored separately; FAISS can be rebuilt by re-embedding chunks.
- A corrupted `documents.json` cannot be recovered unless backups exist.

## Manual Test Checklist

- Start backend.
- Upload PDF.
- Ask question from PDF.
- Verify sources appear.
- Stop backend.
- Restart backend.
- Ask question from same PDF without re-uploading.
- Verify old document ID still works.
- Delete or corrupt FAISS index.
- Restart backend.
- Verify index rebuilds from chunks.
- Ask question again.
- Verify sources still work.
- Upload second PDF.
- Ask question using both documents.
- Verify selected document filtering works.

## How To Test Manually

1. Run the backend and frontend normally.
2. Upload a PDF from the composer.
3. Ask a document-specific question such as "Summarize this PDF in five bullets."
4. Confirm source chips appear under the assistant response.
5. Open a source chip and confirm the drawer loads chunk text.
6. Stop the backend process.
7. Start the backend again.
8. Ask another question in the same chat without uploading again.
9. Confirm the response still uses the previous document ID.
10. Stop the backend and delete `backend/storage/indexes/faiss.index`.
11. Restart backend and confirm logs show FAISS rebuild.
12. Ask another document question and confirm sources still work.

## Future Migration Path

This local design can migrate cleanly later:

- Move `documents.json` metadata into Postgres tables.
- Move chunk rows into Postgres with document ID, page, chunk index, text, and checksum.
- Replace local FAISS with pgvector, Qdrant, Chroma, or another vector backend.
- Keep the frontend API contract stable by continuing to send `document_ids` and return `sources`.
- Keep uploaded PDF files local for portfolio demos, or move them to object storage in production.

Recommended production direction:

- Postgres for documents, chunks, users, projects, and chat sessions.
- pgvector or Qdrant for vector search.
- Object storage for uploaded PDFs and generated artifacts.
- Background indexing jobs for large PDFs.
