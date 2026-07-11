# ProjectX Database Schema Plan

Phase 16.1 defined the target Supabase database and storage model for ProjectX AI Studio. Later Phase 16 sub-phases implemented the staged migration while preserving local JSON/filesystem/FAISS fallback.

## Overview

Local fallback stores runtime state locally:

- Uploaded PDFs in `backend/storage/uploads`.
- Document metadata and chunks in `backend/storage/documents/documents.json`.
- Document vectors in `backend/storage/indexes/faiss.index` with `chunk_map.json`.
- Semantic memories in `backend/storage/memory/memories.json`.
- Memory vectors in `backend/storage/memory/memory_faiss.index`.
- Evaluations in `backend/storage/evaluations/evaluations.json`.
- Feedback in `backend/storage/feedback/feedback.json`.
- Exports in `backend/storage/exports`.
- Generated images in `backend/images`.
- Conversations/messages in frontend Zustand local storage.

The target production architecture uses:

- Supabase Postgres for relational metadata and records.
- Supabase pgvector for document and memory embeddings.
- Supabase Storage for PDFs, exports, and generated images.
- Existing local storage as a development/demo fallback until migration is complete.

## Current Data Inventory

### User And Auth Context

Supabase Auth provides the authenticated user. The backend extracts:

- `user_id` from JWT `sub`.
- `email` when present.
- `role` when present.
- raw claims for backend-only request context.

The frontend stores Supabase session state in `frontEnd/src/store/authStore.js`, including user, session, access token, display name, and auth loading/configuration state.

### Conversations And Messages

Conversation state is currently frontend-local through Zustand persistence in `frontEnd/src/store/chatStore.js`.

Current chat fields include:

- chat `id`
- `title`
- `preview`
- `updatedAt`
- `documentIds`
- `documents`
- `messages`

Message fields include:

- `id`
- `role`
- `content`
- `intent`
- `requestId`
- `sources`
- `evaluation`
- `statusMessage`
- `messageType`
- `uploadStatus`
- `createdAt`
- streaming/error flags

There is no backend conversation/message table yet. Phase 16.3 should introduce this persistence.

### Documents

`backend/app/services/document_store.py` currently defines:

- `DocumentMetadata`
  - `document_id`
  - `filename`
  - `pages`
  - `characters`
  - `user_id`
  - `status`
  - `created_at`
  - `original_filename`
  - `upload_time`
  - `file_path`
  - `num_chunks`
  - `file_size_bytes`
- `StoredChunk`
  - `chunk_id`
  - `document_id`
  - `filename`
  - `page_number`
  - `chunk_index`
  - `text`

PDF upload returns document readiness metadata, including page count and chunk count when available.

### Document Chunks And RAG Index

PDF text extraction uses `backend/app/services/pdf_loader.py`.

Current chunking:

- `CHUNK_SIZE = 1200`
- `CHUNK_OVERLAP = 120`
- natural separators: paragraphs, lines, sentence punctuation, bullets, hyphens, spaces

Current embeddings:

- `OpenAIEmbeddings(model="text-embedding-3-small")`
- Document FAISS index: `backend/storage/indexes/faiss.index`
- Chunk map: `backend/storage/indexes/chunk_map.json`

`text-embedding-3-small` normally produces 1536-dimensional vectors. The SQL draft uses `vector(1536)` and should be updated if the embedding model or configured dimension changes.

### Semantic Memory

`backend/app/services/memory_store.py` currently defines:

- `MemoryRecord`
  - `memory_id`
  - `user_id`
  - `category`
  - `text`
  - `created_at`
  - `updated_at`
  - `importance`
  - `source`
  - `is_active`
- `MemorySearchResult`
  - `memory`
  - `distance`

Memory categories include writing, brand voice, audience, formatting, SEO, image, topic history, and general preferences.

Semantic memory uses the same OpenAI embedding model and a separate FAISS index.

### Evaluations

`backend/app/services/evaluation_service.py` defines:

- `EvaluationRecord`
  - `evaluation_id`
  - `request_id`
  - `user_id`
  - `route_type`
  - `intent`
  - `created_at`
  - `model`
  - `scores`
  - `flags`
  - `summary`
  - `recommendations`
  - `passed`
  - `revision`

Scores include instruction following, grounding, structure, citation quality, completeness, conciseness, and overall.

### Feedback

`backend/app/services/feedback_service.py` defines:

- `feedback_id`
- `user_id`
- `message_id`
- `request_id`
- `conversation_id`
- `route_type`
- `intent`
- `rating`
- `reason`
- `comment`
- `message_preview`
- `evaluation_id`
- `evaluation_overall`
- `evaluation_passed`
- `sources_count`
- `created_at`

Feedback intentionally stores a preview, not full source chunks or hidden prompts.

### Exports

`backend/app/services/export_service.py` defines:

- `export_id`
- `format`
- `filename`
- `file_path`
- `title`
- `created_at`
- `content_length`
- `source_message_id`
- `route_type`
- `user_id`
- `status`
- `error`

Files are currently stored locally under `backend/storage/exports/markdown`, `pdf`, and `docx`.

### Generated Images

Generated images are served from local `backend/images`. Metadata is not yet first-class in the database. The target schema adds `generated_images` for storage path, prompt, alt text, message relation, and user ownership.

## Entity Relationship Summary

```mermaid
erDiagram
    profiles ||--o{ conversations : owns
    conversations ||--o{ messages : contains
    profiles ||--o{ documents : uploads
    documents ||--o{ document_chunks : has
    profiles ||--o{ semantic_memories : remembers
    messages ||--o{ evaluations : evaluated_by
    messages ||--o{ feedback : receives
    messages ||--o{ exports : exported_as
    messages ||--o{ generated_images : references
    conversations ||--o{ agent_runs : traces
```

## Table Design

### profiles

Stores basic user profile data derived from Supabase Auth.

Primary key:

- `id uuid references auth.users(id)`

Fields:

- `email`
- `full_name`
- `avatar_url`
- `created_at`
- `updated_at`

### conversations

Stores user-scoped chat threads.

Important fields:

- `user_id`
- `title`
- `archived`
- `metadata`
- `created_at`
- `updated_at`

### messages

Stores user, assistant, system, and status messages.

Important fields:

- `conversation_id`
- `user_id`
- `role`
- `content`
- `route_type`
- `intent`
- `request_id`
- `sources`
- `evaluation_id`
- `feedback_summary`
- `export_ids`
- `metadata`

### documents

Stores uploaded PDF metadata and Supabase Storage location.

Important fields:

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

### document_chunks

Stores extracted chunk text and vector embeddings.

Important fields:

- `document_id`
- `user_id`
- `chunk_index`
- `page_number`
- `content`
- `token_count`
- `embedding vector(1536)`
- `metadata`

Search must always filter by `user_id`.

### semantic_memories

Stores user personalization memories and embeddings.

Important fields:

- `user_id`
- `category`
- `content`
- `normalized_content`
- `embedding vector(1536)`
- `source`
- `importance`
- `is_active`
- `metadata`

### evaluations

Stores evaluator output for eligible assistant responses.

Important fields:

- `user_id`
- `conversation_id`
- `message_id`
- `request_id`
- `route_type`
- `intent`
- `model`
- `scores`
- `flags`
- `summary`
- `recommendations`
- `passed`
- `revision`
- `metadata`

### feedback

Stores human feedback on assistant responses.

Important fields:

- `user_id`
- `conversation_id`
- `message_id`
- `evaluation_id`
- `request_id`
- `route_type`
- `rating`
- `reason`
- `comment`
- `message_preview`
- `evaluation_overall`
- `evaluation_passed`
- `sources_count`
- `metadata`

### exports

Stores exported file metadata. File bytes belong in Supabase Storage.

Important fields:

- `user_id`
- `conversation_id`
- `message_id`
- `format`
- `filename`
- `storage_bucket`
- `storage_path`
- `size_bytes`
- `metadata`

The current app uses `markdown`, `pdf`, and `docx`. The SQL draft allows both `markdown` and `md`.

### generated_images

Stores generated image metadata. File bytes belong in Supabase Storage.

Important fields:

- `user_id`
- `conversation_id`
- `message_id`
- `filename`
- `storage_bucket`
- `storage_path`
- `prompt`
- `alt_text`
- `metadata`

### agent_runs Optional Table

Stores internal agent execution metadata when useful.

Important fields:

- `user_id`
- `conversation_id`
- `message_id`
- `request_id`
- `route_type`
- `model`
- `started_at`
- `completed_at`
- `status`
- `langsmith_run_id`
- `metadata`

This should remain metadata-only. Do not store hidden prompts, chain-of-thought, API keys, or full private documents.

## User Isolation Model

Every user-owned table has `user_id uuid references auth.users(id)`.

RLS principle:

```sql
user_id = auth.uid()
```

`profiles` uses:

```sql
id = auth.uid()
```

The backend may eventually use either:

- the authenticated user's JWT and rely on RLS; or
- a backend-only service role key and explicit `user_id` scoping in every query.

The service role path is practical for server-side indexing and file operations, but it must never be exposed to the frontend.

## Storage Bucket Design

Use private buckets by default:

- `projectx-uploads`
- `projectx-exports`
- `projectx-images`

Recommended paths:

```text
users/{user_id}/documents/{document_id}/{filename}
users/{user_id}/exports/{export_id}/{filename}
users/{user_id}/images/{image_id}/{filename}
```

Downloads and image display should use signed URLs unless a later product decision makes specific assets public.

## pgvector Design

The SQL draft enables:

```sql
create extension if not exists vector;
```

Vector columns:

- `document_chunks.embedding vector(1536)`
- `semantic_memories.embedding vector(1536)`

Indexes use HNSW with cosine distance:

```sql
using hnsw (embedding vector_cosine_ops)
```

If the target Supabase project does not support HNSW, use IVFFLAT instead:

```sql
using ivfflat (embedding vector_cosine_ops) with (lists = 100)
```

## RPC Search Functions

The SQL draft includes:

- `match_document_chunks(query_embedding, match_user_id, match_document_ids, match_count)`
- `match_semantic_memories(query_embedding, match_user_id, match_count)`

Both functions filter by `user_id`. `match_document_chunks` also filters document status to `ready` and optionally filters by document IDs.

## Local Fallback Modes

Recommended future config:

```env
PROJECTX_STORAGE_MODE=local
DATABASE_BACKEND=local
VECTOR_BACKEND=faiss
```

Modes:

- `local`: current JSON, filesystem, and FAISS behavior.
- `hybrid`: selected metadata in Supabase while RAG still uses local FAISS.
- `supabase`: Postgres, Supabase Storage, and pgvector.

Phase 16.2 adds these switches and the backend Supabase client foundation, but existing features still use local storage until later migration phases.

## Migration Phases

1. Phase 16.2: Supabase client and storage backend foundation. Completed as configuration/client/health infrastructure only.
2. Phase 16.3: Conversations and messages persistence.
3. Phase 16.4: Evaluations and feedback migration.
4. Phase 16.5: Documents metadata and upload storage.
5. Phase 16.6: Document chunks and pgvector RAG.
6. Phase 16.7: Semantic memory migration.
7. Phase 16.8: Exports and generated image storage.
8. Phase 16.9: Legacy migration scripts.
9. Phase 16.10: Production validation.

## Risks And Mitigations

- Risk: storage isolation looks complete before it is actually complete.
  Mitigation: keep documenting local/hybrid/supabase modes separately.
- Risk: service role usage bypasses RLS.
  Mitigation: backend queries must explicitly scope by `current_user.user_id`.
- Risk: embeddings dimension changes.
  Mitigation: store embedding model/version in metadata and confirm dimensions before applying pgvector migrations.
- Risk: migrating RAG all at once breaks source UX.
  Mitigation: introduce pgvector behind `VECTOR_BACKEND=pgvector`, compare with FAISS, then switch.
- Risk: storage URLs leak private files.
  Mitigation: private buckets and signed URLs by default.
