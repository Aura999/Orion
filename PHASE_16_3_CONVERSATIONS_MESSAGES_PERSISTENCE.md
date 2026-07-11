# Phase 16.3: Conversations and Messages Persistence

## Goal

Persist user-scoped conversations and messages in Supabase Postgres when `DATABASE_BACKEND=supabase`, while preserving the current local Zustand chat behavior when `DATABASE_BACKEND=local`.

This phase only migrates conversation history. Documents, RAG chunks, FAISS, semantic memory, evaluations, feedback, exports, and generated files remain on the existing local backends.

## What Changed

### Backend

- Added `backend/app/services/conversation_service.py`.
- Added protected conversation routes in `backend/app/api/conversations.py`.
- Registered the conversations router in `backend/app/main.py`.
- Extended `ChatRequest` with optional `conversation_id`.
- Updated the streaming chat route to:
  - create a Supabase conversation when needed,
  - save the user message before generation,
  - save the final assistant message after generation/revision,
  - return `conversation_id`, `user_message_id`, and `assistant_message_id` on SSE metadata/done events.

### Frontend

- Added conversation API helpers in `frontEnd/src/services/api.js`.
- Updated `frontEnd/src/store/chatStore.js` to:
  - load recent Supabase conversations after login,
  - fetch messages for the active remote conversation,
  - send `conversation_id` with streaming chat requests,
  - attach backend conversation/message IDs from SSE events,
  - keep local Zustand chats untouched when the backend reports local mode.
- Updated message/export/feedback wiring to prefer backend IDs when available.

## Backend API

All conversation routes are protected by the existing Supabase-auth current-user dependency.

- `GET /api/conversations`
- `POST /api/conversations`
- `GET /api/conversations/{conversation_id}`
- `PATCH /api/conversations/{conversation_id}`
- `DELETE /api/conversations/{conversation_id}`

`DELETE` archives the conversation instead of hard-deleting it.

## User Isolation

The backend never trusts a frontend `user_id`. Every insert, select, update, and archive operation uses `current_user.user_id` from the verified JWT and filters by `user_id`.

Messages store:

- role
- content
- route type
- intent
- request ID
- sources JSON
- frontend-safe metadata such as evaluation summary

No secrets, hidden prompts, chain-of-thought, service-role keys, or full source chunks are stored by this phase.

## Mode Behavior

### Local Mode

```env
PROJECTX_STORAGE_MODE=local
DATABASE_BACKEND=local
VECTOR_BACKEND=faiss
FILE_STORAGE_BACKEND=local
```

The frontend keeps using the existing Zustand/local persisted chat state. Conversation endpoints return local-mode responses and chat streaming does not persist messages to Supabase.

### Hybrid Mode

```env
PROJECTX_STORAGE_MODE=hybrid
DATABASE_BACKEND=supabase
VECTOR_BACKEND=faiss
FILE_STORAGE_BACKEND=local
```

Conversations and messages are persisted to Supabase. RAG documents, FAISS indexes, memory, evaluations, feedback, exports, and images remain local.

## SSE Contract Additions

Metadata and final done events may include:

```json
{
  "conversation_id": "...",
  "user_message_id": "...",
  "assistant_message_id": "...",
  "request_id": "..."
}
```

Existing fields such as `sources`, `evaluation`, and revision metadata remain unchanged.

## Tests Run

- `cd backend && .\\.venv\\Scripts\\python.exe -m compileall app`

Result: passed.

Frontend build was not run in this shell because `node` and `npm` were not available on PATH.

## Manual Test Checklist

- In local mode, confirm existing local chats still work.
- In hybrid mode, log in and confirm recent conversations load from Supabase.
- Send a message and confirm one conversation row and two message rows are created.
- Refresh the browser and confirm the conversation reloads from Supabase.
- Confirm source chips, source drawer, evaluation badges, feedback controls, and exports still work.
- Confirm `GET /api/conversations` returns `401` without a valid token when auth is enabled.
- Confirm another user cannot see the same conversation rows.

## Known Limitations

- Existing pre-migration local chats are not automatically imported into Supabase.
- Evaluations and feedback still use their existing local storage until Phase 16.4.
- Documents, chunks, embeddings, and FAISS remain local until Phase 16.5/16.6.
- Semantic memory remains local until Phase 16.7.
- Local and Supabase conversation histories may differ during hybrid migration.

## Next Phase

Phase 16.4 should migrate evaluations and feedback persistence to Supabase while keeping local JSON fallback.
