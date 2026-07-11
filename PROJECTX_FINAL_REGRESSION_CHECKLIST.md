# ProjectX Final Regression Checklist

Use this before portfolio demos and deployment-style test runs.

## Auth

- [ ] Google login works.
- [ ] Logout clears the session.
- [ ] Protected API calls without a token return 401 when `AUTH_ENABLED=true`.
- [ ] Local auth-disabled mode works when frontend/backend auth are both disabled.

## Chat

- [ ] Simple chat prompt works.
- [ ] SSE streamed assistant answer completes with a `done` event.
- [ ] Conversation persists after browser refresh in Supabase DB mode.
- [ ] Logout/login restores the authenticated user's conversations.

## Memory

- [ ] `Remember that...` saves a memory.
- [ ] `What do you remember about me?` recalls the memory.
- [ ] `Forget...` deactivates or removes the matching memory.
- [ ] Memory does not appear as source evidence.

## RAG

- [ ] PDF upload succeeds.
- [ ] Document metadata persists.
- [ ] Chunks persist when `DATABASE_BACKEND=supabase`.
- [ ] pgvector retrieval works when `VECTOR_BACKEND=pgvector`.
- [ ] Local FAISS retrieval works when `VECTOR_BACKEND=faiss`.
- [ ] Source chips render.
- [ ] Source drawer opens and shows chunk text.

## Evaluation

- [ ] Evaluation badge appears for eligible outputs.
- [ ] Score details expand.
- [ ] Badge survives conversation reload when persisted metadata exists.
- [ ] Auto-revision metadata appears when auto-revision is enabled and triggered.

## Feedback

- [ ] Helpful feedback saves.
- [ ] Needs-improvement feedback saves with reason/comment.
- [ ] Feedback row links to message/evaluation where available.

## Exports

- [ ] Markdown export downloads.
- [ ] PDF export downloads and keeps branded formatting.
- [ ] DOCX export downloads and keeps readable formatting.
- [ ] Supabase file mode creates `exports` row and Storage object.

## Publishing

- [ ] Publishing disabled mode hides/disables publishing or returns a clean disabled response.
- [ ] Creating a publishing job does not publish externally.
- [ ] `Approve & Publish` is required before any external publish call.
- [ ] DEV.to draft publish creates a `publishing_jobs` row and `publishing_events` rows.
- [ ] DEV.to API key is backend-only and never appears in frontend code/env.
- [ ] Failed external publish shows a sanitized error.

## Images

- [ ] Blog image generation works when provider key is configured.
- [ ] Supabase file mode creates `generated_images` row and Storage object.
- [ ] Image renders in generated markdown while signed URL is valid.

## Health

- [ ] `GET /api/health` returns 200.
- [ ] `GET /api/health/storage` returns expected backend statuses.
- [ ] `GET /api/health/readiness` returns 200 only when configured dependencies are ready.

## Build

- [ ] Backend compile: `cd backend && python -m compileall app`.
- [ ] Frontend build: `cd frontEnd && npm run build`.
- [ ] Docker build starts backend/frontend services where applicable.

## Security

- [ ] No service role key appears in frontend env or source.
- [ ] No raw secrets appear in docs.
- [ ] Backend uses `current_user.user_id`; frontend `user_id` is not trusted.
- [ ] Supabase object paths include authenticated `user_id`.
- [ ] User-scoped DB operations filter by authenticated user.
