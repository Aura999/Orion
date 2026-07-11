# Phase 8: Dockerization + Local Production Setup

## 1. What Was Added

Phase 8 adds a local Docker Compose setup for ProjectX.

New files:

- `docker-compose.yml`
- `backend/Dockerfile`
- `frontEnd/Dockerfile`
- `backend/.dockerignore`
- `frontEnd/.dockerignore`
- `frontEnd/.env.example`

Updated files:

- `backend/.env.example`
- `PROJECT_AUDIT.md`
- `NEXT_PHASES.md`

## 2. Docker Architecture

Docker Compose runs two services:

1. `backend`
   - FastAPI app
   - Uvicorn server
   - Exposes `8000`
   - Uses `backend/.env`
   - Mounts persistent runtime storage

2. `frontend`
   - React + Vite dev server
   - Exposes `5173`
   - Uses browser-accessible backend URL: `http://localhost:8000`

## 3. Services

### Backend

Container name:

```text
projectx-backend
```

Build context:

```text
./backend
```

Command:

```text
uvicorn app.main:app --host 0.0.0.0 --port 8000
```

### Frontend

Container name:

```text
projectx-frontend
```

Build context:

```text
./frontEnd
```

Command:

```text
npm run dev -- --host 0.0.0.0 --port 5173
```

## 4. Ports

- Frontend: `http://localhost:5173`
- Backend: `http://localhost:8000`
- Backend health: `http://localhost:8000/api/health`

## 5. Environment Variables

Backend uses:

```text
backend/.env
```

Create it from:

```text
backend/.env.example
```

Important backend variables:

- `OPENAI_API_KEY`
- `TAVILY_API_KEY`
- `GOOGLE_API_KEY`
- `LANGCHAIN_TRACING_V2`
- `LANGCHAIN_API_KEY`
- `LANGCHAIN_PROJECT`
- `LANGCHAIN_ENDPOINT`
- `ENABLE_EVALUATION`
- `EVALUATOR_MODEL`
- `EVALUATION_STORE_PATH`

Frontend uses:

```text
VITE_API_BASE_URL=http://localhost:8000
```

This is intentionally `localhost`, not `http://backend:8000`, because frontend API calls happen from the browser.

## 6. Persistent Volumes

Compose bind mounts:

```text
./backend/storage:/app/storage
./backend/images:/app/images
```

This preserves:

- uploaded PDFs
- extracted document/chunk metadata
- FAISS indexes
- semantic memory
- evaluation records
- export files
- generated images

These directories are not baked into the Docker image.

## 7. Local Docker Commands

Start everything:

```bash
docker compose up --build
```

Stop containers:

```bash
docker compose down
```

View backend logs:

```bash
docker compose logs -f backend
```

View frontend logs:

```bash
docker compose logs -f frontend
```

Rebuild without cache:

```bash
docker compose build --no-cache
```

## 8. Non-Docker Local Commands

Backend:

```powershell
cd backend
.\.venv\Scripts\Activate.ps1
python -m uvicorn app.main:app --reload
```

Frontend:

```powershell
cd frontEnd
npm run dev
```

Docker is optional and does not replace normal local development.

## 9. Storage Persistence Behavior

Runtime data remains on the host under:

```text
backend/storage/
backend/images/
```

Container rebuilds do not erase this data.

If these folders are deleted on the host, ProjectX will recreate empty storage on startup where possible. Existing uploaded PDFs, FAISS indexes, memory, evaluations, exports, and generated images would be lost if the host directories are deleted.

## 10. Troubleshooting

### Invalid File Request During Build

If Docker fails with an error like:

```text
failed to solve: invalid file request app/__init__.py
failed to solve: invalid file request .eslintrc.cjs
```

check that the Dockerfile is not trying to `COPY` optional or missing files directly. Prefer copying stable project folders after dependency installation:

```dockerfile
COPY app ./app
```

for the backend, and:

```dockerfile
COPY . .
```

for the frontend.

Also check `.dockerignore`. It should exclude runtime and dependency folders such as `.venv`, `storage`, `images`, `node_modules`, and `dist`, but it must not exclude required source folders such as `app`, `src`, or `index.html`.

On OneDrive-backed workspaces, this error can also happen when source files are cloud placeholders/reparse points instead of normal local files. Mark the project files as available locally before rebuilding.

Run Docker Compose from the project root:

```bash
docker compose up --build
```

Do not run Compose from inside the `backend` or `frontEnd` folder.

### Missing `.env`

If Compose fails because `backend/.env` is missing, copy:

```text
backend/.env.example
```

to:

```text
backend/.env
```

Then fill in required API keys.

### Invalid API Keys

The backend can start without optional Tavily/LangSmith keys, but generation or tracing features may degrade or fail depending on the missing key.

At minimum, OpenAI-backed chat/embedding flows require `OPENAI_API_KEY`.

### Frontend Cannot Reach Backend

Make sure:

```text
VITE_API_BASE_URL=http://localhost:8000
```

Do not use `http://backend:8000` for browser-side calls.

### Backend Dependency Build Failures

Try:

```bash
docker compose build --no-cache backend
```

If the failure mentions Python wheels, FAISS, PyMuPDF, or platform libraries, confirm Docker Desktop is running on a supported architecture.

### FAISS Import Issues

The backend Dockerfile installs `libgomp1`, which FAISS CPU commonly needs. If FAISS still fails, rebuild the backend image and inspect backend logs:

```bash
docker compose logs -f backend
```

### Storage Permission Issues

Because storage is bind-mounted, file permissions come from the host. If writes fail, check permissions on:

```text
backend/storage
backend/images
```

### Port Already In Use

If `8000` or `5173` is already occupied, stop the conflicting local service or change the host port mapping in `docker-compose.yml`.

### Docker Desktop Not Running

Start Docker Desktop, then retry:

```bash
docker compose up --build
```

## 11. Known Limitations

- This is local Docker Compose, not cloud deployment.
- Runtime data persists through bind mounts.
- No external database yet.
- No multi-user isolation yet.
- Frontend uses Vite dev server in Docker for Phase 8.
- Production deployment may later use an nginx/static frontend build.
- No TLS, auth, reverse proxy, or cloud packaging in this phase.

## 12. Manual Test Checklist

- Run `docker compose build`.
- Run `docker compose up`.
- Open `http://localhost:8000/api/health`.
- Open `http://localhost:5173`.
- Send `hi`.
- Generate a blog.
- Upload or use a PDF.
- Ask a PDF question.
- Verify source chips appear.
- Verify SourceDrawer opens correctly.
- Ask `What do you remember about my writing style?`
- Verify memory loads from mounted storage.
- Generate a blog with evaluation enabled.
- Verify evaluation saves under `backend/storage/evaluations`.
- Export Markdown/PDF/DOCX.
- Verify export files save under `backend/storage/exports`.
- Generate images if configured.
- Verify images are served from `/images`.

## 13. Phase Status

Phase 8 is implemented for local Docker Compose. ProjectX is ready for Phase 9 documentation/package polish and deployment hardening.
