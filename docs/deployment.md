# ProjectX Deployment Planning

ProjectX is deployment-ready for planning and portfolio demos with two supported runtime modes: local fallback mode and Supabase-backed production-like mode. This guide explains how to deploy the frontend and backend, what environment variables are required, and which health checks to run before a demo.

## 1. Deployment Overview

Recommended split:

- Frontend: Vercel
- Backend: Render, Railway, or Fly.io
- Runtime storage: local filesystem for local fallback mode, or Supabase Postgres/Storage/pgvector for production-like mode

Do not deploy without reviewing the storage section. Local mode is still useful for demos, but production-like mode should use Supabase-backed persistence.

## 2. Required Environment Variables

Backend:

```text
ENVIRONMENT=production
APP_ENV=production
APP_NAME=ProjectX AI Studio
API_BASE_URL=https://your-backend-url
BACKEND_HOST=0.0.0.0
BACKEND_PORT=8000
FRONTEND_ORIGIN=https://your-frontend-url.vercel.app
CORS_ORIGINS=https://your-frontend-url.vercel.app
STORAGE_DIR=storage
IMAGES_DIR=images
EXPORTS_DIR=storage/exports
PROJECTX_STORAGE_MODE=hybrid
DATABASE_BACKEND=supabase
VECTOR_BACKEND=pgvector
FILE_STORAGE_BACKEND=supabase
MEMORY_BACKEND=supabase

OPENAI_API_KEY=...
OPENAI_MODEL=gpt-4.1-mini
EMBEDDING_MODEL=text-embedding-3-small
TAVILY_API_KEY=...
GOOGLE_API_KEY=...
GEMINI_API_KEY=...

LANGCHAIN_TRACING_V2=true
LANGCHAIN_API_KEY=...
LANGCHAIN_PROJECT=projectx-ai-content-studio
LANGCHAIN_ENDPOINT=https://api.smith.langchain.com

ENABLE_EVALUATION=true
EVALUATOR_MODEL=gpt-4.1-mini
EVALUATION_STORE_PATH=storage/evaluations/evaluations.json
ENABLE_AUTO_REVISION=false
AUTO_REVISION_MIN_OVERALL=7
AUTO_REVISION_ON_FLAGS=true
AUTO_REVISION_MAX_PASSES=1
AUTO_REVISION_MODEL=gpt-4.1-mini
PUBLISHING_ENABLED=false
PUBLISHING_REQUIRE_APPROVAL=true
DEVTO_PUBLISHING_ENABLED=false
DEVTO_API_KEY=
DEVTO_DEFAULT_PUBLISH_MODE=draft
PUBLISHING_QUEUE_ENABLED=true
PUBLISHING_QUEUE_MANUAL_ONLY=true

AUTH_ENABLED=true
SUPABASE_URL=...
SUPABASE_JWKS_URL=https://your-project-ref.supabase.co/auth/v1/.well-known/jwks.json
SUPABASE_JWT_SECRET=
SUPABASE_AUDIENCE=authenticated
DEV_AUTH_BYPASS=false

SUPABASE_SERVICE_ROLE_KEY=
SUPABASE_DB_URL=
SUPABASE_STORAGE_URL=
SUPABASE_STORAGE_UPLOADS_BUCKET=projectx-uploads
SUPABASE_STORAGE_EXPORTS_BUCKET=projectx-exports
SUPABASE_STORAGE_IMAGES_BUCKET=projectx-images
```

Frontend:

```text
VITE_API_BASE_URL=https://your-backend-url
VITE_AUTH_ENABLED=true
VITE_SUPABASE_URL=...
VITE_SUPABASE_ANON_KEY=...
VITE_APP_NAME=ProjectX AI Studio
```

Use real values in platform dashboards only. Do not commit secrets.

## 3. Frontend on Vercel

Suggested Vercel settings:

- Root directory: `frontEnd`
- Build command: `npm run build`
- Output directory: `dist`
- Install command: `npm install`

Environment:

```text
VITE_API_BASE_URL=https://your-backend-url
VITE_AUTH_ENABLED=true
VITE_SUPABASE_URL=...
VITE_SUPABASE_ANON_KEY=...
```

After deploying the frontend, add the Vercel URL to the backend:

```text
CORS_ORIGINS=https://your-vercel-app.vercel.app
```

For local plus deployed frontend access:

```text
CORS_ORIGINS=https://your-vercel-app.vercel.app,http://localhost:5173,http://127.0.0.1:5173
```

## 4. Backend on Render

Suggested Render settings:

- Root directory: `backend`
- Runtime: Python
- Build command:

```bash
pip install -r requirements.txt
```

- Start command:

```bash
python -m uvicorn app.main:app --host 0.0.0.0 --port $PORT
```

Environment:

```text
APP_ENV=production
CORS_ORIGINS=https://your-vercel-app.vercel.app
OPENAI_API_KEY=...
TAVILY_API_KEY=...
GOOGLE_API_KEY=...
LANGCHAIN_TRACING_V2=true
LANGCHAIN_API_KEY=...
LANGCHAIN_PROJECT=projectx-ai-content-studio
ENABLE_EVALUATION=true
EVALUATOR_MODEL=gpt-4.1-mini
AUTH_ENABLED=true
SUPABASE_URL=...
SUPABASE_JWKS_URL=https://your-project-ref.supabase.co/auth/v1/.well-known/jwks.json
SUPABASE_JWT_SECRET=
SUPABASE_AUDIENCE=authenticated
DEV_AUTH_BYPASS=false
```

Persistent disk:

If using a Render persistent disk, configure mounted paths and set:

```text
STORAGE_DIR=/var/data/storage
IMAGES_DIR=/var/data/images
EXPORTS_DIR=/var/data/storage/exports
EVALUATION_STORE_PATH=/var/data/storage/evaluations/evaluations.json
```

## 5. Backend on Railway

Suggested Railway setup:

- Root directory: `backend`
- Build command: `pip install -r requirements.txt`
- Start command:

```bash
python -m uvicorn app.main:app --host 0.0.0.0 --port $PORT
```

Set the same backend environment variables listed above.

Use the generated Railway backend URL as:

```text
VITE_API_BASE_URL=https://your-railway-backend-url
```

Railway storage behavior depends on the selected service and volume configuration. If persistent volumes are available, point `STORAGE_DIR`, `IMAGES_DIR`, and `EXPORTS_DIR` at the mounted volume.

## 6. Backend on Fly.io

Fly.io is a reasonable path if deploying the backend container.

Use the backend Dockerfile or a Fly-generated configuration, then set:

```bash
python -m uvicorn app.main:app --host 0.0.0.0 --port $PORT
```

For persistence, create and mount a Fly volume. Then configure:

```text
STORAGE_DIR=/data/storage
IMAGES_DIR=/data/images
EXPORTS_DIR=/data/storage/exports
EVALUATION_STORE_PATH=/data/storage/evaluations/evaluations.json
```

## 7. Docker Deployment Option

Local Compose remains the default Docker path:

```bash
docker compose up --build
```

The existing `frontEnd/Dockerfile` runs the Vite dev server and is intended for local Docker development.

An optional production frontend image is available:

```bash
docker build -f frontEnd/Dockerfile.prod -t projectx-frontend-prod ./frontEnd
```

The production frontend Dockerfile builds static assets and serves them with nginx. It does not replace the current local Docker Compose flow.

## 8. Persistent Storage Warning

ProjectX currently stores runtime data on local disk:

- Uploaded PDFs
- Extracted chunks
- FAISS indexes
- Semantic memory
- Evaluation records
- Export files
- Generated images

On many hosted platforms, the filesystem is ephemeral unless a persistent disk or volume is configured. A restart or redeploy can erase local runtime files.

For demo deployments:

- Configure a persistent disk/volume when the platform supports it.
- Set `STORAGE_DIR`, `IMAGES_DIR`, `EXPORTS_DIR`, and `EVALUATION_STORE_PATH` to mounted paths.

For real production:

- Move PDF files, exports, and images to S3-compatible object storage.
- Move metadata, memory, evaluation records, and export records to Postgres or another managed database.
- Move vector search to Postgres + pgvector, Qdrant, or another managed vector store.

This migration is not implemented yet.

Phase 15 adds authentication and `user_id` metadata on new records, but it does not fully isolate physical storage. True production multi-user isolation requires Phase 16 storage migration.

Phase 16.2 adds backend Supabase configuration and `/api/health/storage` diagnostics only. Existing features still use local storage until later migration phases.

Phase 16.3 can persist conversations and messages in Supabase when `DATABASE_BACKEND=supabase`. Phase 16.4 also persists evaluations and feedback in Supabase. Phase 16.5 writes uploaded PDF metadata to Supabase `documents` and can upload original PDFs to the `projectx-uploads` bucket when `FILE_STORAGE_BACKEND=supabase`. Phase 16.6 writes document chunks/embeddings to `document_chunks` and can use pgvector retrieval through `VECTOR_BACKEND=pgvector`. Phase 16.7 moves semantic memory to `semantic_memories` when `MEMORY_BACKEND=supabase`. Phase 16.8 uploads generated exports and generated blog images to private Supabase Storage buckets when `FILE_STORAGE_BACKEND=supabase`, with metadata in `exports` and `generated_images`.

Recommended default deployment/demo mode until migration is complete:

```text
PROJECTX_STORAGE_MODE=local
DATABASE_BACKEND=local
VECTOR_BACKEND=faiss
FILE_STORAGE_BACKEND=local
```

Supabase-backed mode requires `SUPABASE_SERVICE_ROLE_KEY` in the backend environment only. Never expose it to Vercel/frontend env vars.

For artifact storage, keep `projectx-exports` and `projectx-images` private. The backend returns short-lived signed URLs for export downloads and generated image rendering.

For DEV.to publishing, configure `DEVTO_API_KEY` only in the backend hosting environment. Keep `PUBLISHING_REQUIRE_APPROVAL=true`; ProjectX should never publish during generation or export. The Phase 17.4 publishing queue is manual by default; scheduled jobs are only published by explicit `Publish now` or manual due processing unless you later add a protected worker/cron.

Production readiness checks:

```text
GET /api/health
GET /api/health/storage
GET /api/health/readiness
```

`/api/health/readiness` returns HTTP 503 when critical configured dependencies are missing or degraded.

## Supabase Auth Notes

Use Supabase Auth with Google OAuth:

- Enable Google as an OAuth provider in Supabase.
- Add local and deployed frontend redirect URLs.
- Frontend uses only `VITE_SUPABASE_URL` and `VITE_SUPABASE_ANON_KEY`.
- Backend prefers `SUPABASE_JWKS_URL` to verify access tokens from new Supabase JWT Signing Keys / ECC projects.
- `SUPABASE_JWT_SECRET` is only a backend-only fallback for legacy HS256 projects.
- Do not expose the service role key or JWT secret to the frontend.
- Do not use custom OTP/backend email in this project phase.

## 9. CORS Configuration

The backend reads comma-separated origins from:

```text
CORS_ORIGINS
```

Example:

```text
CORS_ORIGINS=https://your-vercel-app.vercel.app,http://localhost:5173,http://127.0.0.1:5173
```

Do not use wildcard CORS for production by default. Add only the frontend origins that should call the backend.

## 10. Health Check

Backend health endpoint:

```text
GET /api/health
```

It returns safe metadata:

```json
{
  "status": "ok",
  "app": "ProjectX AI Studio",
  "environment": "production",
  "timestamp": "..."
}
```

It does not expose secrets or detailed API key status.

## 11. Troubleshooting

### Frontend Cannot Reach Backend

Check `VITE_API_BASE_URL` in the frontend deployment. It must be browser-accessible.

### CORS Error

Add the deployed frontend URL to backend `CORS_ORIGINS` and restart the backend.

### Backend Starts But Data Disappears

The platform likely uses ephemeral filesystem storage. Configure persistent disk/volume or migrate to managed storage.

### OpenAI or Embedding Calls Fail

Check `OPENAI_API_KEY`. Chat, embeddings, RAG indexing, semantic memory indexing, and evaluation may need OpenAI depending on the route.

### Tavily Search Does Not Run

Check `TAVILY_API_KEY`. Without Tavily, the blog agent can still generate, but research augmentation may be unavailable.

### Images Are Missing

Check `GOOGLE_API_KEY` and whether `IMAGES_DIR` points to persistent mounted storage. Image generation failures should not break blog generation.

### LangSmith Traces Do Not Appear

Check:

```text
LANGCHAIN_TRACING_V2=true
LANGCHAIN_API_KEY=...
LANGCHAIN_PROJECT=projectx-ai-content-studio
LANGCHAIN_ENDPOINT=https://api.smith.langchain.com
```

### Export Downloads Fail

Check that `EXPORTS_DIR` is writable and persistent. The download endpoint resolves files from export records, not arbitrary paths.

## 12. Deployment Status

This guide prepares ProjectX for deployment planning. It does not claim that ProjectX is currently deployed to a cloud provider.
