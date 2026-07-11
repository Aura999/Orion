# Phase 16.7: Semantic Memory Migration

## Goal

Move semantic personalization memory from local JSON + local FAISS to Supabase `semantic_memories` + pgvector retrieval when `MEMORY_BACKEND=supabase`, while preserving the existing local memory fallback.

Memory remains personalization context only. It is not factual evidence and is never rendered as PDF source chips.

## Backend Modes

### Local Memory

```env
MEMORY_BACKEND=local
```

Uses the existing local files:

```text
backend/storage/memory/memories.json
backend/storage/memory/memory_faiss.index
backend/storage/memory/memory_map.json
```

### Supabase Memory

```env
PROJECTX_STORAGE_MODE=hybrid
DATABASE_BACKEND=supabase
VECTOR_BACKEND=pgvector
FILE_STORAGE_BACKEND=supabase
MEMORY_BACKEND=supabase
```

Uses:

- `public.semantic_memories`
- `public.match_semantic_memories`

`MEMORY_BACKEND` is explicit. Supabase database mode alone does not force memory migration.

## Supabase Memory Storage

New memories are saved with:

- `user_id`
- `category`
- `content`
- `normalized_content`
- `embedding`
- `source`
- `importance`
- `is_active`
- `metadata`

Metadata includes:

```json
{
  "embedding_model": "text-embedding-3-small",
  "embedding_dimension": 1536,
  "memory_version": 1
}
```

Embeddings are validated as 1536-dimensional vectors before insertion.

## Retrieval

When `MEMORY_BACKEND=supabase`, memory retrieval:

1. Embeds the current query.
2. Calls `match_semantic_memories`.
3. Passes `match_user_id=current_user.user_id`.
4. Formats returned memories into the existing personalization context.

The rest of the chat, RAG, refinement, and blog pipelines continue to consume memory through the existing `format_memory_context` output.

## Forget Behavior

Forget commands now deactivate Supabase memories:

```sql
is_active = false
```

Hard delete is not used by default. Local mode keeps the existing local deactivation/rebuild behavior.

## Source Separation

Semantic memory remains separate from factual document grounding:

- Memory influences style, tone, formatting, and personalization.
- PDF RAG source chips continue to represent only retrieved PDF chunks.
- Memory is not displayed as a citation source.

## Files Changed

- `backend/app/config/settings.py`
- `backend/.env.example`
- `backend/app/services/memory_store.py`
- `backend/app/services/supabase_service.py`
- `PHASE_16_7_SEMANTIC_MEMORY_MIGRATION.md`
- `NEXT_PHASES.md`
- `docs/setup.md`
- `docs/deployment.md`

## Tests Run

- `cd backend && .\\.venv\\Scripts\\python.exe -m compileall app`

Result: passed.

Frontend build was not run in this shell because `node` and `npm` are not available on PATH.

## Manual Test Checklist

- Local mode: `MEMORY_BACKEND=local`, remember/list/forget still work.
- Supabase mode: remember a preference and confirm a `semantic_memories` row.
- Confirm `user_id` matches the authenticated user.
- Confirm `embedding` is not null.
- Ask what the assistant remembers and verify Supabase retrieval.
- Forget the memory and confirm `is_active=false`.
- Ask a PDF RAG question and confirm source chips are still only PDF chunks.
- Generate a blog and confirm memory affects style without becoming a source.

## Known Limitations

- Existing local memories are not automatically migrated.
- Memory retrieval quality depends on embedding similarity and the RPC ranking.
- No memory management dashboard exists yet.
- Forget deactivates records rather than hard deleting them.
- Human feedback is not yet used to modify memory.

## Next Phase

Phase 16.8 should migrate export files and generated images to Supabase Storage.
