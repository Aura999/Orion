# Phase 16.2: Supabase Backend Foundation

## Goal

Phase 16.2 adds backend infrastructure for future Supabase Postgres, Storage, and pgvector migration without changing existing ProjectX runtime behavior.

Current features still use local JSON files, local filesystem storage, and FAISS.

## What Was Added

- Storage mode configuration.
- Database/vector/file backend configuration.
- Backend-only Supabase service role client foundation.
- Safe Supabase configuration status helpers.
- Safe `/api/health/storage` diagnostics endpoint.
- Supabase Python client dependency for later migration phases.
- Environment documentation for local, hybrid, and Supabase modes.

## Environment Variables

Defaults preserve current behavior:

```env
PROJECTX_STORAGE_MODE=local
DATABASE_BACKEND=local
VECTOR_BACKEND=faiss
FILE_STORAGE_BACKEND=local
```

Supabase backend foundation variables:

```env
SUPABASE_SERVICE_ROLE_KEY=
SUPABASE_DB_URL=
SUPABASE_STORAGE_URL=
SUPABASE_STORAGE_UPLOADS_BUCKET=projectx-uploads
SUPABASE_STORAGE_EXPORTS_BUCKET=projectx-exports
SUPABASE_STORAGE_IMAGES_BUCKET=projectx-images
```

Existing auth variables remain:

```env
AUTH_ENABLED=true
SUPABASE_URL=
SUPABASE_JWKS_URL=
SUPABASE_JWT_SECRET=
SUPABASE_AUDIENCE=authenticated
```

`SUPABASE_SERVICE_ROLE_KEY` is backend-only. It must never be placed in frontend `.env` files or browser-visible code.

## Storage Modes

### local

```env
PROJECTX_STORAGE_MODE=local
DATABASE_BACKEND=local
VECTOR_BACKEND=faiss
FILE_STORAGE_BACKEND=local
```

This is the current behavior:

- JSON metadata files.
- Local uploaded PDFs.
- Local exports/images.
- Local FAISS for RAG and semantic memory.

### hybrid

```env
PROJECTX_STORAGE_MODE=hybrid
DATABASE_BACKEND=supabase
VECTOR_BACKEND=faiss
FILE_STORAGE_BACKEND=local
```

Future migration mode for moving structured records to Supabase while keeping RAG on FAISS.

### supabase

```env
PROJECTX_STORAGE_MODE=supabase
DATABASE_BACKEND=supabase
VECTOR_BACKEND=pgvector
FILE_STORAGE_BACKEND=supabase
```

Future production target:

- Postgres metadata.
- pgvector retrieval.
- Supabase Storage for PDFs, exports, and images.

## Supabase Service Role Safety

The backend service role client is lazy:

- It is not initialized in default local mode.
- It requires `SUPABASE_URL` and `SUPABASE_SERVICE_ROLE_KEY`.
- It is used only by backend code.
- It is never returned from API responses.
- Health checks expose only high-level configured/degraded status, never the key.

Future service-role database code must explicitly scope every query by `current_user.user_id`.

## Health Endpoints

Existing public health endpoint remains:

```text
GET /api/health
```

New storage/backend diagnostics endpoint:

```text
GET /api/health/storage
```

Example local response:

```json
{
  "status": "ok",
  "storage_mode": "local",
  "database_backend": "local",
  "vector_backend": "faiss",
  "file_storage_backend": "local",
  "supabase": {
    "enabled": false,
    "configured": false,
    "reason": "Supabase backend disabled in local mode",
    "database": "disabled",
    "storage": "disabled",
    "buckets": {
      "uploads": "unknown",
      "exports": "unknown",
      "images": "unknown"
    }
  }
}
```

When Supabase mode is enabled but the schema is not applied, database status may report `schema_missing`. This is expected until the Phase 16.1 SQL is applied in a Supabase project.

## What Was Intentionally Not Migrated

- Conversations.
- Messages.
- Evaluations.
- Feedback.
- Documents.
- Document chunks.
- Semantic memories.
- FAISS indexes.
- Uploaded files.
- Export files.
- Generated images.

No app feature now depends on Supabase database/storage. Existing local flows remain the source of truth.

## Tests Run

- Backend compile:

```powershell
cd backend
.\.venv\Scripts\python.exe -m compileall app
```

Additional endpoint checks should verify:

- `/api/health` returns public safe status.
- `/api/health/storage` returns local/disabled Supabase status in default local mode.
- Missing service role in Supabase mode reports degraded/misconfigured rather than crashing.

## Known Limitations

- No data is migrated yet.
- The Supabase schema may not be applied yet.
- pgvector retrieval is not implemented yet.
- Supabase Storage writes are not implemented yet.
- Health checks are diagnostics only.
- The service role client foundation does not imply production multi-user storage isolation yet.

## Next Step

Phase 16.3 should add conversation and message persistence in Postgres while keeping local fallback and existing chat UI behavior intact.
