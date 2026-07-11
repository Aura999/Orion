# Phase 16.4: Evaluations and Feedback Persistence

## Goal

Persist AI evaluation records and human feedback records in Supabase Postgres when `DATABASE_BACKEND=supabase`, while preserving the existing local JSON fallback when `DATABASE_BACKEND=local`.

This phase does not migrate documents, chunks, FAISS, semantic memory, exports, generated images, or file storage.

## Tables Used

- `public.evaluations`
- `public.feedback`
- `public.messages` for compact evaluation and feedback linkage

## Evaluation Persistence

When `DATABASE_BACKEND=local`, evaluations continue to be saved to:

```text
backend/storage/evaluations/evaluations.json
```

When `DATABASE_BACKEND=supabase`, evaluation records are inserted into `public.evaluations` with:

- `user_id`
- `conversation_id` when available
- `message_id` when linked after assistant message persistence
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

The Supabase table uses UUID IDs. Existing local-style IDs such as `eval_...` are preserved in `metadata.local_evaluation_id`, and the returned frontend `evaluation_id` becomes the Supabase UUID in DB mode.

## Message Linkage

The streaming chat route now links final evaluation metadata after saving the final assistant message:

1. Assistant message is persisted.
2. Evaluation row is updated with `conversation_id` and `message_id`.
3. Message row is updated with `evaluation_id`.
4. Compact evaluation metadata is stored in `messages.metadata.evaluation`.

This keeps evaluation badges available after a refresh without adding a complex join in Phase 16.4.

## Auto-Revision Compatibility

Auto-revision remains one-pass and unchanged in behavior.

In Supabase DB mode:

- initial evaluations are saved as evaluation rows,
- final evaluations are saved as evaluation rows,
- final evaluation revision metadata is updated in `public.evaluations.revision`,
- assistant messages link to the final evaluation when the final response is persisted.

## Feedback Persistence

When `DATABASE_BACKEND=local`, feedback continues to be saved to:

```text
backend/storage/feedback/feedback.json
```

When `DATABASE_BACKEND=supabase`, feedback is inserted into `public.feedback` with:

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

The backend uses `current_user.user_id` from the verified JWT. Frontend-supplied `user_id` is not trusted.

## Feedback Message Summary

When a feedback record is saved in Supabase mode, the service attempts to update `messages.feedback_summary` with:

```json
{
  "rating": "positive",
  "reason": null,
  "created_at": "...",
  "feedback_id": "..."
}
```

If this update fails, the feedback record itself is still saved.

## Local vs Supabase Mode

### Local

```env
PROJECTX_STORAGE_MODE=local
DATABASE_BACKEND=local
VECTOR_BACKEND=faiss
FILE_STORAGE_BACKEND=local
```

Evaluations and feedback use local JSON files.

### Hybrid Supabase DB

```env
PROJECTX_STORAGE_MODE=hybrid
DATABASE_BACKEND=supabase
VECTOR_BACKEND=faiss
FILE_STORAGE_BACKEND=local
```

Conversations, messages, evaluations, and feedback use Supabase Postgres. Documents, RAG chunks, FAISS, memory, exports, generated images, and files remain local.

## Tests Run

- `cd backend && .\\.venv\\Scripts\\python.exe -m compileall app`

Result: passed.

Frontend build was not run in this shell because `node` and `npm` are not available on PATH.

## Manual Test Checklist

- Generate a blog or PDF RAG answer in hybrid mode.
- Confirm `public.evaluations` receives a row.
- Confirm the assistant message row has `evaluation_id` and `metadata.evaluation`.
- Refresh the app and reopen the conversation.
- Confirm the evaluation badge still appears.
- Submit helpful feedback and confirm a `public.feedback` row.
- Submit negative feedback with a reason/comment and confirm row linkage.
- Confirm source chips, source drawer, exports, and conversation reloads still work.
- Confirm local mode still writes evaluations/feedback to JSON files.

## Known Limitations

- Documents and RAG chunks still use local filesystem/FAISS.
- Semantic memory still uses local storage.
- Exports and generated images still use local files.
- Feedback is stored but not yet used to improve future answers.
- Some older pre-16.4 messages may not have evaluation metadata in Supabase.
- Local JSON and Supabase rows can diverge during hybrid migration.

## Next Phase

Phase 16.5 should migrate document metadata and uploaded PDF file storage while preserving FAISS retrieval until the pgvector migration.
