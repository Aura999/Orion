# Phase 16.1: Database and Production Storage Migration Plan

## Goal

Phase 16.1 designs the database, storage, pgvector, and migration roadmap for moving ProjectX AI Studio from local-first storage to production-ready Supabase-backed storage.

This phase does not change runtime behavior. The app still uses local JSON files, local file storage, and FAISS.

## Why Migration Is Needed

ProjectX now has Supabase Auth and user-aware request context, but runtime data is still physically local:

- PDFs live on local disk.
- FAISS indexes live on local disk.
- Evaluations, feedback, memories, exports, and document metadata are JSON files.
- Conversations live in frontend local storage.

This is acceptable for local demos, but not for real multi-user production. A backend restart, redeploy, or different server instance can lose data unless persistent disks are configured. Local files also do not provide strong multi-user isolation or queryable analytics.

## Current Local Storage Limitations

- No backend conversation/message persistence.
- No durable cloud object storage for PDFs, exports, or generated images.
- FAISS indexes are local process/server artifacts.
- JSON files are not a concurrent multi-user database.
- Existing records are only partially user-scoped from Phase 15.
- Deployment platforms may have ephemeral filesystems.

## Target Supabase Architecture

Supabase Postgres:

- profiles
- conversations
- messages
- documents
- document_chunks
- semantic_memories
- evaluations
- feedback
- exports
- generated_images
- optional agent_runs

Supabase pgvector:

- document chunk embeddings
- semantic memory embeddings

Supabase Storage:

- uploaded PDFs
- exported Markdown/PDF/DOCX files
- generated images

Local fallback:

- JSON/FAISS/filesystem remains available for development and demos until each migration step is complete.

## Schema Deliverables

Created:

- `docs/database_schema.md`
- `supabase/migrations/0001_projectx_core_schema.sql`

The SQL file is a draft migration. It should be reviewed in a Supabase development project before production use.

## Implementation Roadmap

### Phase 16.2: Supabase DB Client And Storage Backend Foundation

Add backend configuration and clients without changing feature behavior.

Planned work:

- Add backend-only Supabase service client.
- Add env vars:
  - `SUPABASE_SERVICE_ROLE_KEY`
  - `DATABASE_URL` optional
  - `PROJECTX_STORAGE_MODE=local|hybrid|supabase`
  - `DATABASE_BACKEND=local|supabase`
  - `VECTOR_BACKEND=faiss|pgvector`
- Add database health check.
- Keep all existing services on local storage by default.

Status: completed in Phase 16.2 as configuration, lazy service-role client foundation, and safe storage health diagnostics only.

### Phase 16.3: Conversations And Messages Persistence

Move chat history from frontend-only persistence to backend/Supabase persistence.

Planned work:

- Create conversations on backend.
- Persist user and assistant messages.
- Attach request IDs, route type, intent, sources, evaluation IDs, and metadata.
- Keep Zustand compatible by hydrating from backend.
- Local fallback remains available.

### Phase 16.4: Evaluations And Feedback Migration

Move quality records first because they are structured and low-risk.

Planned work:

- Write evaluations to Postgres when database backend is enabled.
- Write feedback to Postgres when database backend is enabled.
- Keep JSON fallback.
- Add optional JSON migration scripts.

### Phase 16.5: Documents Metadata And Upload Storage

Move document metadata and PDF bytes without changing retrieval yet.

Planned work:

- Upload PDFs to `projectx-uploads`.
- Store document rows in Postgres.
- Preserve local FAISS retrieval initially.
- Add signed URL read path.
- Keep local upload path in local mode.

### Phase 16.6: Document Chunks And pgvector RAG

Introduce pgvector retrieval behind a config flag.

Planned work:

- Store chunks in `document_chunks`.
- Store embeddings in `vector(1536)`.
- Implement `match_document_chunks` retrieval.
- Compare FAISS and pgvector results.
- Switch with `VECTOR_BACKEND=pgvector` only after validation.

### Phase 16.7: Semantic Memory Migration

Move semantic memory to Postgres and pgvector.

Planned work:

- Store memories in `semantic_memories`.
- Store embeddings in pgvector.
- Implement `match_semantic_memories`.
- Preserve local memory fallback.

### Phase 16.8: Export And Image Storage Migration

Move generated files to Supabase Storage.

Planned work:

- Store exports in `projectx-exports`.
- Store image files in `projectx-images`.
- Store metadata in `exports` and `generated_images`.
- Generate signed download/view URLs.

### Phase 16.9: Legacy Migration Scripts

Provide explicit migration scripts. Do not auto-migrate on startup.

Planned work:

- Migrate local evaluations JSON.
- Migrate feedback JSON.
- Migrate memory JSON.
- Migrate document metadata JSON.
- Optionally re-index local PDFs into pgvector.

### Phase 16.10: Production Readiness Validation

Validate that Supabase mode is safe for deployment.

Checklist:

- Backend restart does not lose data.
- User A cannot access User B rows.
- RLS policies pass direct client tests.
- Service role code paths explicitly scope `user_id`.
- Signed URLs expire correctly.
- pgvector RAG preserves source chips/source drawer behavior.
- Local fallback still works.

## What Not To Migrate First

Do not begin with RAG replacement. RAG touches uploads, chunking, embeddings, retrieval ranking, source chips, source drawer, evaluator grounding, and export behavior.

Recommended first implementation order:

1. DB client foundation.
2. Conversations/messages.
3. Evaluations/feedback.
4. Documents metadata/storage.
5. pgvector RAG.

## Rollback And Fallback Plan

Every Phase 16 service should support local fallback until Supabase mode is fully validated.

Recommended config:

```env
PROJECTX_STORAGE_MODE=local
DATABASE_BACKEND=local
VECTOR_BACKEND=faiss
```

Fallback behavior:

- If database is disabled, use existing JSON files.
- If Supabase Storage is disabled, use local folders.
- If pgvector is disabled, use FAISS.
- Do not delete local data during migration.
- Do not auto-rebuild or auto-upload legacy data on startup.

## RLS And Backend Access Strategy

Frontend direct access should rely on RLS:

```sql
user_id = auth.uid()
```

Backend service operations may use a service role key later for indexing and storage operations. If that path is used:

- service role key must be backend-only;
- frontend must never receive it;
- every query must explicitly filter or write `current_user.user_id`;
- tests must verify cross-user isolation.

## Supabase Storage Strategy

Private buckets:

- `projectx-uploads`
- `projectx-exports`
- `projectx-images`

Path format:

```text
users/{user_id}/documents/{document_id}/{filename}
users/{user_id}/exports/{export_id}/{filename}
users/{user_id}/images/{image_id}/{filename}
```

Use signed URLs for downloads and display. Keep public buckets out of the default design.

## Testing Checklist

Before applying the schema:

- Review SQL in a throwaway Supabase project.
- Confirm `vector(1536)` matches the embedding model.
- Confirm HNSW support; use IVFFLAT if unavailable.
- Confirm RLS policies compile and enforce user ownership.
- Confirm storage object policies match the path format.

Before enabling Supabase mode:

- Local mode still works.
- Auth-enabled local mode still works.
- Conversations persist per user.
- Evaluations/feedback persist per user.
- PDF upload still works.
- Source chips and source drawer still work.
- Export download still works.
- Memory retrieval remains user-scoped.

## Known Risks

- pgvector retrieval may not match FAISS exactly.
- Existing local records may not have Supabase UUID user IDs.
- Service role usage can bypass RLS if not carefully scoped.
- Supabase Storage signed URL handling changes frontend/backend file serving assumptions.
- Migrating document chunks without re-embedding may be brittle if old metadata is incomplete.
- Large PDFs can increase database size quickly if chunk content and embeddings are stored in Postgres.

## Recommended Next Prompt For Phase 16.3

Implement Phase 16.3: Conversation and message persistence.

Scope:

- Persist conversations and messages in Supabase Postgres when `DATABASE_BACKEND=supabase`.
- Keep local/Zustand-compatible fallback behavior.
- Preserve streaming chat behavior.
- Store request IDs, route type, intent, sources, evaluation IDs, export IDs, and message metadata where available.
- Do not migrate RAG, documents, memory, exports, evaluations, or feedback yet.
