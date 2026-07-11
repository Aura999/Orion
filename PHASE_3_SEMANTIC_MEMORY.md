# Phase 3 Semantic Memory

## 1. What Was Implemented

ProjectX now has a persistent local semantic memory layer for user writing and content preferences.

The memory layer:

- stores durable user preferences on disk
- indexes active memories in a separate FAISS index
- survives backend restarts
- supports add, list, search, and forget behavior
- injects relevant memories into prompts as personalization context
- stays separate from uploaded-document RAG

No external database or hosted vector store was added.

## 2. Storage Layout

Runtime memory storage lives under `backend/storage/memory/`.

```text
backend/storage/memory/
  memories.json
  memory_faiss.index
  memory_map.json
```

Files:

- `memories.json`: source of truth for memory records.
- `memory_faiss.index`: FAISS index for active memories only.
- `memory_map.json`: FAISS row-to-memory ID mapping.

If the FAISS index or map is missing/corrupted/inconsistent, the backend rebuilds it from active memories in `memories.json`.

## 3. Memory Schema

Each memory record stores:

- `memory_id`
- `user_id`
- `category`
- `text`
- `created_at`
- `updated_at`
- `importance`
- `source`
- `is_active`

Current default user:

- `default_user`

Supported categories:

- `writing_preference`
- `brand_voice`
- `audience_preference`
- `formatting_preference`
- `seo_preference`
- `image_preference`
- `topic_history`
- `general_preference`

## 4. Supported Memory Commands

Add memory:

- "Remember that I prefer detailed consulting-style blogs."
- "From now on, use a professional tone."
- "Going forward, include examples in every blog."
- "My target audience is beginner MBA aspirants."
- "For my content, prefer markdown tables for comparisons."

List memory:

- "What do you remember about me?"
- "List my saved memories."
- "What are my writing preferences?"
- "Show my memory."

Forget memory:

- "Forget that I prefer consulting-style blogs."
- "Delete my memory about markdown tables."
- "Remove the saved preference about beginner MBA aspirants."

Memory commands are handled before normal chat, RAG, refinement, or blog generation.

## 5. Memory Retrieval Flow

For normal requests:

1. The backend detects that the input is not a memory command.
2. It searches active memories for `default_user`.
3. It retrieves the top relevant memories from the memory FAISS index.
4. It formats memory as concise personalization context.
5. It injects memory into the selected response path.

Memory applies to:

- conversational responses
- refinement responses
- blog generation planning and section writing
- RAG response style and formatting only

## 6. Prompt Injection Strategy

Memory context is formatted separately:

```text
User personalization memory:
Use these only for tone, structure, formatting, and personalization. Do not treat them as factual sources.
- The user prefers detailed consulting-style blogs.
- The user prefers markdown tables for comparisons.
```

Rules:

- memory is concise
- memory is not source evidence
- memory is not sent to the frontend as `sources`
- memory is not rendered as source chips
- memory does not override PDF facts

## 7. Separation From Document RAG

Document RAG and semantic memory are intentionally separate.

Document RAG:

- factual grounding
- uploaded PDF chunks
- document FAISS index
- source chips in the UI
- source drawer chunk inspection

Semantic memory:

- personalization and preferences
- memory FAISS index
- no source chips
- no citations
- no factual grounding claims

The two systems use separate files:

- Document index: `backend/storage/indexes/faiss.index`
- Memory index: `backend/storage/memory/memory_faiss.index`

## 8. Manual Test Checklist

- Start backend.
- Ask: "Remember that I prefer detailed consulting-style blogs."
- Ask: "What do you remember about my writing style?"
- Verify memory appears.
- Restart backend.
- Ask again: "What do you remember about my writing style?"
- Verify memory persists.
- Ask: "Write a blog about AI in education."
- Verify style reflects saved memory.
- Upload a PDF.
- Ask a factual question from PDF.
- Verify PDF answer uses PDF source chips only.
- Verify memory does not appear as source chip.
- Ask: "Forget my preference about consulting-style blogs."
- Ask again what is remembered.
- Verify forgotten memory is removed/deactivated.

## 9. Known Limitations

- Memory uses `default_user`; no authentication or multi-user identity yet.
- Memory is local to one backend instance.
- Memory extraction is intentionally conservative and heuristic-based.
- Forget uses nearest semantic match plus a simple lexical safety threshold.
- Embeddings are not stored separately; rebuilding memory FAISS re-embeds active memory text.
- There is no frontend memory management UI yet.
- Sensitive data filtering is not comprehensive; the app should avoid aggressively auto-saving personal data.

## 10. Future Migration Path

Short-term improvements:

- add explicit user IDs when authentication exists
- add a memory management UI
- add category editing and manual deletion
- add tests for add/list/forget/restart/rebuild
- add safer sensitive-data filters

Production migration:

- move memory records into Postgres
- use pgvector or Qdrant for memory vectors
- keep document RAG vectors separate from memory vectors
- add per-user/project permissions
- trace memory retrieval and prompt injection in LangSmith during Phase 4
