# ProjectX Setup Guide

This guide covers Docker and manual local development.

## Prerequisites

- Python 3.12
- Node.js 20+
- Docker Desktop
- OpenAI API key
- Tavily API key for web research
- Google/Gemini API key if image generation is enabled
- LangSmith API key, optional but recommended for tracing
- Supabase project, optional unless auth is enabled

## Docker Setup

From the project root:

```powershell
Copy-Item backend\.env.example backend\.env
```

Edit `backend/.env` and fill in your keys. Do not commit real secrets.

For local Docker without Supabase Auth, keep:

```env
AUTH_ENABLED=false
```

Docker Compose sets `VITE_AUTH_ENABLED=false` for the frontend by default.

Start the app:

```bash
docker compose up --build
```

Open:

- Frontend: `http://localhost:5173`
- Backend: `http://localhost:8000`
- Health: `http://localhost:8000/api/health`

Stop:

```bash
docker compose down
```

View logs:

```bash
docker compose logs -f backend
docker compose logs -f frontend
```

## Manual Backend Setup

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python -m uvicorn app.main:app --reload
```

Backend URL:

```text
http://localhost:8000
```

Health:

```text
http://localhost:8000/api/health
```

## Manual Frontend Setup

```powershell
cd frontEnd
npm install
npm run dev
```

Frontend URL:

```text
http://localhost:5173
```

## Production-Style Local Commands

Frontend production build:

```powershell
cd frontEnd
npm run build
npm run preview
```

Preview URL:

```text
http://localhost:4173
```

Backend production-style run command:

```bash
cd backend
python -m uvicorn app.main:app --host 0.0.0.0 --port $PORT
```

On Windows PowerShell for a local production-style test:

```powershell
cd backend
$env:PORT = "8000"
python -m uvicorn app.main:app --host 0.0.0.0 --port $env:PORT
```

## Environment Variables

Backend variables live in `backend/.env`.

Start from:

```text
backend/.env.example
```

Important backend variables:

```text
ENVIRONMENT=development
APP_ENV=development
APP_NAME=ProjectX AI Studio
API_BASE_URL=http://localhost:8000
BACKEND_HOST=0.0.0.0
BACKEND_PORT=8000
FRONTEND_ORIGIN=http://localhost:5173
CORS_ORIGINS=http://localhost:5173,http://127.0.0.1:5173
STORAGE_DIR=storage
IMAGES_DIR=images
EXPORTS_DIR=storage/exports
PROJECTX_STORAGE_MODE=local
DATABASE_BACKEND=local
VECTOR_BACKEND=faiss
FILE_STORAGE_BACKEND=local
MEMORY_BACKEND=local
AUTH_ENABLED=true
SUPABASE_URL=
SUPABASE_JWKS_URL=
SUPABASE_JWT_SECRET=
SUPABASE_AUDIENCE=authenticated
DEV_AUTH_BYPASS=false
DEFAULT_DEV_USER_ID=local-dev-user
SUPABASE_SERVICE_ROLE_KEY=
SUPABASE_DB_URL=
SUPABASE_STORAGE_URL=
SUPABASE_STORAGE_UPLOADS_BUCKET=projectx-uploads
SUPABASE_STORAGE_EXPORTS_BUCKET=projectx-exports
SUPABASE_STORAGE_IMAGES_BUCKET=projectx-images
OPENAI_API_KEY=
OPENAI_MODEL=gpt-4.1-mini
EMBEDDING_MODEL=text-embedding-3-small
TAVILY_API_KEY=
GOOGLE_API_KEY=
GEMINI_API_KEY=
LANGCHAIN_TRACING_V2=true
LANGCHAIN_API_KEY=
LANGCHAIN_PROJECT=projectx-ai-content-studio
LANGCHAIN_ENDPOINT=https://api.smith.langchain.com
ENABLE_EVALUATION=true
EVALUATOR_MODEL=gpt-4.1-mini
EVALUATION_STORE_PATH=storage/evaluations/evaluations.json
ENABLE_AUTO_REVISION=false
AUTO_REVISION_MIN_OVERALL=7
AUTO_REVISION_MAX_PASSES=1
AUTO_REVISION_ON_FLAGS=true
AUTO_REVISION_MODEL=gpt-4.1-mini
PUBLISHING_ENABLED=false
PUBLISHING_REQUIRE_APPROVAL=true
DEVTO_PUBLISHING_ENABLED=false
DEVTO_API_KEY=
DEVTO_DEFAULT_PUBLISH_MODE=draft
PUBLISHING_QUEUE_ENABLED=true
PUBLISHING_QUEUE_MANUAL_ONLY=true
```

Frontend variables live in `frontEnd/.env`.

Start from:

```text
frontEnd/.env.example
```

```text
VITE_API_BASE_URL=http://localhost:8000
VITE_AUTH_ENABLED=true
VITE_SUPABASE_URL=
VITE_SUPABASE_ANON_KEY=
VITE_APP_NAME=ProjectX AI Studio
```

For production frontend deployments, set:

```text
VITE_API_BASE_URL=https://your-backend-url
VITE_AUTH_ENABLED=true
```

## Supabase Auth Setup

ProjectX uses Supabase Auth with Google OAuth when auth is enabled.

1. Create a Supabase project.
2. Enable the Google provider in Supabase Auth.
3. Add redirect URLs:
   - `http://localhost:5173`
   - deployed frontend URL later
4. Put the Supabase project URL and anon key in `frontEnd/.env`.
5. Put the Supabase JWKS URL in `backend/.env`. New Supabase JWT Signing Keys / ECC projects should use `SUPABASE_JWKS_URL`; legacy HS256 projects can use `SUPABASE_JWT_SECRET`.
6. Set:

```env
VITE_AUTH_ENABLED=true
AUTH_ENABLED=true
```

For local development without auth:

```env
VITE_AUTH_ENABLED=false
AUTH_ENABLED=false
```

The frontend must never receive the service role key or JWT secret. `SUPABASE_JWT_SECRET` is backend-only and only needed for legacy HS256 projects. This phase does not implement custom OTP, backend email sending, Resend, SendGrid, or SMTP.

## Storage Backend Modes

Default local mode preserves the current app behavior:

```env
PROJECTX_STORAGE_MODE=local
DATABASE_BACKEND=local
VECTOR_BACKEND=faiss
FILE_STORAGE_BACKEND=local
```

Future migration modes:

```env
PROJECTX_STORAGE_MODE=hybrid
DATABASE_BACKEND=supabase
VECTOR_BACKEND=faiss
FILE_STORAGE_BACKEND=local
```

In this hybrid mode, Phase 16.3 persists conversations/messages in Supabase Postgres, and Phase 16.4 persists evaluations/feedback there as well. With `FILE_STORAGE_BACKEND=local`, uploaded PDFs and FAISS retrieval remain fully local.

To also upload original PDFs to Supabase Storage while keeping FAISS local:

```env
PROJECTX_STORAGE_MODE=hybrid
DATABASE_BACKEND=supabase
VECTOR_BACKEND=faiss
FILE_STORAGE_BACKEND=supabase
```

This writes document metadata to Supabase `documents`, uploads PDF bytes to `projectx-uploads`, and writes chunk embeddings to `document_chunks`. Retrieval still uses FAISS while `VECTOR_BACKEND=faiss`.

To use Supabase pgvector for PDF RAG retrieval:

```env
PROJECTX_STORAGE_MODE=hybrid
DATABASE_BACKEND=supabase
VECTOR_BACKEND=pgvector
FILE_STORAGE_BACKEND=supabase
MEMORY_BACKEND=local
```

This uses the `match_document_chunks` RPC for PDF RAG while semantic memory remains local.

To move semantic memory to Supabase pgvector as well:

```env
MEMORY_BACKEND=supabase
```

This uses the `semantic_memories` table and `match_semantic_memories` RPC.

With `FILE_STORAGE_BACKEND=supabase`, Phase 16.8 also uploads generated exports and generated blog images to private Supabase Storage:

```env
SUPABASE_STORAGE_EXPORTS_BUCKET=projectx-exports
SUPABASE_STORAGE_IMAGES_BUCKET=projectx-images
```

Exports are written to `public.exports` and downloaded through short-lived signed URLs. Generated images are written to `public.generated_images` and embedded with signed URLs in generated markdown. Buckets should remain private; do not expose the service role key to the frontend.

Supabase backend mode requires backend-only configuration:

```env
SUPABASE_SERVICE_ROLE_KEY=
SUPABASE_STORAGE_UPLOADS_BUCKET=projectx-uploads
SUPABASE_STORAGE_EXPORTS_BUCKET=projectx-exports
SUPABASE_STORAGE_IMAGES_BUCKET=projectx-images
```

Never place `SUPABASE_SERVICE_ROLE_KEY` in `frontEnd/.env`.

## Publishing Setup

Phase 17.1 adds approval-gated publishing for DEV.to. It is disabled by default.

Backend-only env:

```env
PUBLISHING_ENABLED=true
PUBLISHING_REQUIRE_APPROVAL=true
DEVTO_PUBLISHING_ENABLED=true
DEVTO_API_KEY=your_devto_api_key_here
DEVTO_DEFAULT_PUBLISH_MODE=draft
PUBLISHING_QUEUE_ENABLED=true
PUBLISHING_QUEUE_MANUAL_ONLY=true
```

Never put `DEVTO_API_KEY` in `frontEnd/.env`. The frontend opens a review modal and calls ProjectX backend routes; it never calls DEV.to directly.

Apply the publishing SQL manually before enabling publishing:

```text
supabase/migrations/0002_publishing_foundation.sql
```

Recommended demo mode is draft publishing.

Storage diagnostics:

```text
GET http://localhost:8000/api/health/storage
GET http://localhost:8000/api/health/readiness
```

This endpoint is safe and high-level. It does not expose secrets.

## Environment Modes and CORS

Backend mode is controlled by:

```text
APP_ENV=development
```

The backend reads explicit CORS origins from:

```text
CORS_ORIGINS=http://localhost:5173,http://127.0.0.1:5173
```

For deployment, add the deployed frontend URL:

```text
CORS_ORIGINS=https://your-vercel-app.vercel.app,http://localhost:5173
```

Do not use wildcard CORS for production by default.

## Persistent Runtime Storage

Docker and local development both use:

```text
backend/storage/
backend/images/
```

Storage contains:

- Uploaded PDFs.
- Document metadata and chunks.
- FAISS indexes.
- Semantic memory.
- Evaluation records.
- Export files.
- Generated images.

Do not commit secrets or private uploaded documents.

## Troubleshooting

### PowerShell venv Activation

If activation is blocked:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.\.venv\Scripts\Activate.ps1
```

### Docker Desktop Not Running

Start Docker Desktop, wait for it to finish booting, then run:

```bash
docker compose up --build
```

### Port Already In Use

ProjectX uses:

- Backend: `8000`
- Frontend: `5173`

Stop conflicting local services or adjust host port mappings in `docker-compose.yml`.

### Missing API Keys

The backend may start without optional keys, but generation, embeddings, research, tracing, image generation, or evaluation can fail depending on which key is missing.

At minimum, OpenAI-backed chat and embeddings require `OPENAI_API_KEY`.

### Supabase Login Not Showing

Set `VITE_AUTH_ENABLED=true` in `frontEnd/.env`. If it is missing or `false`, ProjectX bypasses login for local development.

### Protected API Returns 401

When backend `AUTH_ENABLED=true`, the frontend must be logged in and must send a Supabase access token. For local no-auth mode, set backend `AUTH_ENABLED=false`.

If your Supabase project uses new JWT Signing Keys, set:

```text
SUPABASE_JWKS_URL=https://<project-ref>.supabase.co/auth/v1/.well-known/jwks.json
```

`SUPABASE_JWT_SECRET` can remain blank for JWKS/ECC projects.

### Google OAuth Redirect Fails

Check Supabase Auth redirect URLs. Local development needs:

```text
http://localhost:5173
```

### FAISS AVX2 Warning

You may see a log saying FAISS could not load AVX2 support and then loaded regular FAISS. This is usually acceptable if the app continues startup.

### Frontend Cannot Reach Backend

For browser-side requests, use:

```text
VITE_API_BASE_URL=http://localhost:8000
```

Do not use `http://backend:8000` in the frontend environment. That Docker service name is not resolvable by the browser.

### PDF Upload Issues

Check:

- File is a PDF.
- File is under the backend size limit.
- `OPENAI_API_KEY` is configured for embeddings.
- Backend can write to `backend/storage/uploads`, `backend/storage/documents`, and `backend/storage/indexes`.

### LangSmith Not Showing Traces

Check:

```text
LANGCHAIN_TRACING_V2=true
LANGCHAIN_API_KEY=...
LANGCHAIN_PROJECT=projectx-ai-content-studio
LANGCHAIN_ENDPOINT=https://api.smith.langchain.com
```

Then restart the backend.

### Export File Not Downloading

Check backend logs and verify:

- `backend/storage/exports` exists.
- The export endpoint returned a download URL.
- The requested export ID exists in `backend/storage/exports/export_records.json`.

### Docker Invalid File Request

If Docker fails with `invalid file request <filename>`, check that:

- The Dockerfile is not copying optional/missing files directly.
- `.dockerignore` is not excluding source folders.
- OneDrive-backed workspaces have source files available locally, not only as cloud placeholders.

Run Compose from the project root, not from `backend` or `frontEnd`:

```bash
docker compose up --build
```
