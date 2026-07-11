# Phase 16.8: Export + Image Storage Migration

## Goal

Move generated artifacts toward production storage without changing the current user experience:

- PDF/DOCX/Markdown exports are still generated locally first.
- When `FILE_STORAGE_BACKEND=supabase`, export files are uploaded to private Supabase Storage.
- Generated blog images are still created locally first.
- When `FILE_STORAGE_BACKEND=supabase`, generated images are uploaded to private Supabase Storage.
- Local filesystem fallback remains available.

This phase does not change RAG, memory, conversations, evaluations, feedback, or export formatting.

## Export Storage Behavior

Local mode remains unchanged:

```env
FILE_STORAGE_BACKEND=local
```

Exports are generated under the existing local export directory and downloaded through the existing backend endpoint.

Supabase file mode:

```env
DATABASE_BACKEND=supabase
FILE_STORAGE_BACKEND=supabase
```

The backend:

1. Generates the export locally using the existing branded export pipeline.
2. Uploads the file to the private `projectx-exports` bucket.
3. Inserts a row into `public.exports`.
4. Returns a signed download URL to the frontend.

Storage path pattern:

```text
users/{user_id}/exports/{conversation_id_or_standalone}/{export_id}/{filename}
```

The frontend export buttons continue to use `download_url`; they do not need to know whether the file is local or in Supabase Storage.

## Export Metadata

Rows are written to `public.exports` with:

- `user_id`
- `conversation_id` when a valid backend UUID is available
- `message_id` when a valid backend UUID is available
- `format`
- `filename`
- `storage_bucket`
- `storage_path`
- `size_bytes`
- compact metadata such as title, route type, source count, and evaluation summary

Frontend-supplied user IDs are not trusted. The backend uses the authenticated `current_user.user_id`.

## Generated Image Storage Behavior

Local mode remains unchanged. Blog images are written to `backend/images` and embedded as local image paths.

Supabase file mode:

1. The image is generated locally as before.
2. The image is uploaded to the private `projectx-images` bucket.
3. A row is inserted into `public.generated_images`.
4. The markdown image URL is replaced with a signed Supabase URL when upload succeeds.
5. If Supabase image persistence fails, the local image URL remains in the generated markdown.

Storage path pattern:

```text
users/{user_id}/images/{conversation_id_or_standalone}/{image_id}/{filename}
```

## Generated Image Metadata

Rows are written to `public.generated_images` with:

- `user_id`
- `conversation_id` when available
- `filename`
- `storage_bucket`
- `storage_path`
- safe prompt text
- `alt_text`
- metadata including caption, placeholder, content type, and size

Generated image prompts are stored only as the user-facing image generation prompt/spec. Secrets, hidden prompts, and chain-of-thought are not stored.

## Signed URL Behavior

Exports and images use short-lived signed URLs. This keeps buckets private and avoids exposing the Supabase service role key.

Known behavior:

- Export signed URLs are returned at export time and are intended for immediate download.
- Generated image signed URLs are embedded directly in markdown for Phase 16.8.
- Signed image URLs may expire after conversation reloads.
- A future stable backend image proxy or signed URL refresh pass can make stored image references permanent in rendered chat history.

## Local Fallback

If `FILE_STORAGE_BACKEND=local`, no Supabase artifact upload is attempted.

If Supabase artifact persistence fails in Supabase file mode, the backend logs a safe warning and preserves the local artifact path where possible. This avoids breaking exports or blog rendering during transient storage issues.

## Files Changed

- `backend/app/services/export_persistence_service.py`
- `backend/app/services/image_persistence_service.py`
- `backend/app/api/exports.py`
- `backend/app/agents/blog_agent.py`
- `backend/app/api/routes/chat.py`
- `NEXT_PHASES.md`
- `docs/setup.md`
- `docs/deployment.md`

## Tests Run

- `cd backend; .\.venv\Scripts\python.exe -m compileall app`

Frontend build was not run in this environment because `npm`/`node` were not available on PATH.

## Known Limitations

- Local temp generation is still used before Supabase upload.
- Existing old local exports/images are not automatically migrated.
- Signed image URLs may expire if a conversation is reloaded after URL expiry.
- Generated image rows may not always have `message_id` because images are created before the assistant message is persisted.
- Buckets remain private; public bucket access is intentionally not used.
