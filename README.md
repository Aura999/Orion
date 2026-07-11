# ProjectX AI Studio

A full-stack AI research and content-generation workspace with persistent RAG, semantic memory, multi-agent orchestration, evaluation, observability, and export.

ProjectX AI Studio helps users research, generate, refine, ground, evaluate, and export long-form content. It combines a React streaming chat UI with a FastAPI backend powered by LangGraph, persistent FAISS-based document RAG, semantic memory, LangSmith observability, evaluator scoring, and multi-format exports.

ProjectX is not just a chatbot. It is built as an AI content and research workspace that demonstrates production-style AI engineering patterns for blogs, reports, document-grounded answers, and iterative research workflows.

## Feature Highlights

- Streaming ChatGPT-like UX with SSE.
- PDF upload and source-grounded RAG.
- Persistent local FAISS storage for uploaded document chunks.
- Semantic memory for writing preferences and personalization.
- LangGraph multi-agent blog generation.
- Research augmentation with citations when Tavily is configured.
- Typed source chips and PDF source drawer.
- Image-assisted Markdown generation with graceful image failure handling.
- LangSmith observability for chat, RAG, memory, document, and graph flows.
- LLM-based evaluation and quality scoring for blog, RAG, and refinement outputs, with subtle UI badges.
- Human feedback loop for rating generated outputs and correlating feedback with evaluation scores.
- Optional one-pass evaluator-driven auto-revision for low-scoring eligible outputs.
- Approval-gated publishing foundation with DEV.to draft/publish workflow.
- Publishing dashboard and job history for drafts, published posts, and failed attempts.
- Multi-platform rewrite packs for DEV.to, LinkedIn, X/Twitter threads, newsletters, and SEO drafts.
- Content calendar and manual publishing queue for scheduled DEV.to jobs.
- Supabase Auth foundation with Google OAuth and backend JWT verification.
- Supabase backend/storage foundation with safe local/hybrid/supabase mode configuration.
- Branded Markdown, PDF, and DOCX export, with PDF/DOCX metadata and quality summaries when available.
- Docker Compose setup for local full-stack runtime.

## Architecture Overview

```text
React + Vite + Zustand frontend
        |
        | SSE / REST
        v
FastAPI backend
        |
        v
Intent router
  |-- Conversational response
  |-- PDF RAG pipeline
  |-- Refinement pipeline
  `-- LangGraph blog agent
        |-- Router
        |-- Research node
        |-- Orchestrator
        |-- Parallel workers
        |-- Reducer
        |-- Image decision
        `-- Image generation/placement

Cross-cutting services:
  - Semantic memory
  - LangSmith tracing
  - Evaluation layer
  - Human feedback store
  - Supabase Auth / current-user context
  - Export service
  - Approval-gated publishing service
  - Publishing rewrite service
  - Persistent local storage
```

```mermaid
flowchart TD
    U[User] --> FE[React/Vite Frontend]
    FE -->|SSE/REST| API[FastAPI Backend]
    API --> ROUTER[Intent Router]
    ROUTER --> CHAT[Conversational LLM]
    ROUTER --> RAG[PDF RAG Pipeline]
    ROUTER --> REFINE[Refinement Pipeline]
    ROUTER --> BLOG[LangGraph Blog Agent]
    BLOG --> RESEARCH[Research Node]
    BLOG --> ORCH[Orchestrator]
    ORCH --> WORKERS[Parallel Workers]
    WORKERS --> REDUCER[Reducer]
    REDUCER --> IMAGE[Image Decision + Generation]
    RAG --> FAISS[Persistent FAISS Store]
    API --> MEMORY[Semantic Memory Store]
    API --> EVAL[Evaluation Layer]
    API --> FEEDBACK[Human Feedback Store]
    API --> AUTH[Supabase JWT Verification]
    API --> EXPORT[Export Service]
    API --> LS[LangSmith Tracing]
```

For deeper architecture notes, see [docs/architecture.md](docs/architecture.md). For the planned Supabase database, pgvector, and production storage migration, see [docs/database_schema.md](docs/database_schema.md).

## Tech Stack

| Layer | Technology |
| --- | --- |
| Frontend | React, Vite, Zustand, Tailwind/CSS |
| Backend | FastAPI, Python |
| AI Orchestration | LangGraph, LangChain |
| LLM | OpenAI models |
| Search/Research | Tavily |
| RAG | FAISS, OpenAI embeddings, PyMuPDF |
| Memory | Local persistent semantic memory + FAISS |
| Observability | LangSmith |
| Evaluation | LLM evaluator |
| Export | Markdown, PDF, DOCX |
| Containerization | Docker, Docker Compose |

## Core Workflows

### Blog Generation

User prompt -> intent router -> optional research -> orchestrator -> workers -> reducer -> image decision -> final Markdown -> evaluation -> export.

### PDF RAG

Upload PDF -> text extraction -> chunking -> embeddings -> persistent FAISS -> retrieval -> grounded answer -> source chips/source drawer -> evaluation.

### Semantic Memory

Remember preference -> store memory -> retrieve relevant memory -> inject as personalization -> keep separate from factual RAG.

### Evaluation

Generate answer -> evaluate eligible outputs -> save score locally -> trace in LangSmith when enabled.

### Human Feedback

Assistant response -> evaluation/source/export controls -> helpful or needs-improvement feedback -> local feedback record.

### Auth Foundation

Supabase Google OAuth -> frontend session -> Bearer token API calls -> FastAPI JWT verification -> user-aware request context.

### Storage Migration Foundation

Default runtime remains local JSON/filesystem/FAISS. Phase 16 adds Supabase backend mode configuration and `/api/health/storage` diagnostics for the staged migration to Postgres, pgvector, and Supabase Storage.

### Rewrite and Publishing

Assistant content -> rewrite pack endpoint -> platform-ready drafts for DEV.to, LinkedIn, X/Twitter, newsletter, and SEO -> optional DEV.to draft handoff -> explicit approval -> publish now or schedule -> publishing job/calendar.

### Export

Assistant content -> export endpoint -> branded Markdown/PDF/DOCX file -> local download or private Supabase Storage signed URL.

## Folder Structure

```text
project-root/
  backend/
    app/
      agents/
      api/
      config/
      schemas/
      services/
      utils/
    storage/
      uploads/
      documents/
      indexes/
      memory/
      evaluations/
      exports/
    images/
  frontEnd/
    src/
      components/
      services/
      store/
      utils/
  docs/
  docker-compose.yml
```

## Setup: Docker Recommended

Create backend environment variables first:

```powershell
Copy-Item backend\.env.example backend\.env
```

Fill in the required API keys in `backend/.env`. Do not commit real keys.

Start the full app from the project root:

```bash
docker compose up --build
```

URLs:

- Frontend: `http://localhost:5173`
- Backend: `http://localhost:8000`
- Health: `http://localhost:8000/api/health`

Docker Compose starts both frontend and backend. Backend runtime files are persisted through mounted local folders:

- `backend/storage:/app/storage`
- `backend/images:/app/images`

## Setup: Manual Local Development

Backend:

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python -m uvicorn app.main:app --reload
```

Frontend:

```powershell
cd frontEnd
npm install
npm run dev
```

For more setup detail and troubleshooting, see [docs/setup.md](docs/setup.md).

## Production-Style Build and Deployment Planning

Frontend production build:

```powershell
cd frontEnd
npm run build
npm run preview
```

Backend production-style command:

```bash
python -m uvicorn app.main:app --host 0.0.0.0 --port $PORT
```

Deployment planning notes for Vercel, Render, Railway, Fly.io, CORS, environment variables, and persistent storage are documented in [docs/deployment.md](docs/deployment.md).

Storage modes: local fallback remains available for demos, while the Supabase-backed mode persists conversations, messages, evaluations, feedback, documents, chunks, semantic memory, exports, and generated image metadata/files through Supabase Postgres, Storage, and pgvector. See [docs/deployment.md](docs/deployment.md) for readiness checks and required env vars.

## Environment Variables

Backend variables are documented in `backend/.env.example`:

```text
OPENAI_API_KEY=
OPENAI_MODEL=gpt-4.1-mini
EMBEDDING_MODEL=text-embedding-3-small
TAVILY_API_KEY=
GOOGLE_API_KEY=
GEMINI_API_KEY=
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
SUPABASE_AUDIENCE=authenticated
SUPABASE_SERVICE_ROLE_KEY=
LANGCHAIN_TRACING_V2=true
LANGCHAIN_API_KEY=
LANGCHAIN_PROJECT=projectx-ai-content-studio
LANGCHAIN_ENDPOINT=https://api.smith.langchain.com
ENABLE_EVALUATION=true
EVALUATOR_MODEL=gpt-4.1-mini
EVALUATION_STORE_PATH=storage/evaluations/evaluations.json
```

Frontend variable:

```text
VITE_API_BASE_URL=http://localhost:8000
VITE_AUTH_ENABLED=true
VITE_SUPABASE_URL=
VITE_SUPABASE_ANON_KEY=
```

LangSmith and evaluation are optional. The app should still run when those features are disabled or not configured.

## Demo Workflow

1. Start the app:

   ```bash
   docker compose up --build
   ```

2. Open `http://localhost:5173`.
3. Ask: `hi`.
4. Ask: `What do you remember about me?`
5. Save a preference: `Remember that I prefer detailed consulting-style blogs.`
6. Generate content: `Write a short consulting-style blog about AI in rural India.`
7. Generate a rewrite pack and copy the LinkedIn or X/Twitter draft.
8. Publish or schedule the DEV.to rewrite as a draft if publishing is enabled.
9. Export the response as Markdown, PDF, or DOCX.
10. Upload a PDF.
11. Ask a factual PDF question.
12. Click a PDF source chip and open the source drawer.
13. Check LangSmith traces and local evaluation records if configured.

See [docs/demo_script.md](docs/demo_script.md) for a recruiter/interviewer demo script.

## Screenshots

Screenshots can be added under `docs/screenshots/`.

Suggested captures:

- Chat workspace
- Blog generation with citations
- PDF source drawer
- Export controls
- LangSmith trace view

## Evaluation and Observability

ProjectX includes optional LangSmith tracing for:

- Chat lifecycle and request IDs.
- Intent routing.
- Semantic memory commands and retrieval.
- PDF document indexing and RAG retrieval.
- Blog agent router, research, orchestrator, worker, reducer, and image steps.
- Export operations.
- Evaluation results.

The evaluator scores eligible outputs only:

- Blog/research generation.
- PDF RAG answers.
- Refinement outputs.

Casual chat, greetings, memory confirmations, and short utility responses are skipped. Evaluation records persist to Supabase when `DATABASE_BACKEND=supabase`; local JSON remains the fallback.

## Persistence Model

ProjectX supports two persistence modes:

- Local fallback: JSON/filesystem/FAISS under `backend/storage/` and `backend/images/`.
- Supabase-backed mode: user-scoped Postgres records, private Storage buckets, and pgvector retrieval for document chunks and semantic memory.

The Supabase-backed mode is designed for production-style demos. Old local data still requires explicit migration scripts if it needs to move to Supabase.

## Known Limitations

- Old local data is not automatically migrated to Supabase.
- Generated image signed URLs may need future refresh/proxy polish after expiry.
- Rate limits and cost controls are not a full product feature yet.
- No admin dashboard or team/workspace sharing yet.
- Image embedding in PDF/DOCX may be partial.
- RAG quality depends on PDF text extraction quality.
- Evaluator scoring is heuristic and not a formal guarantee.
- Docker uses the Vite dev server for the frontend in local Compose mode.
- Cloud deployment needs persistent disk or database migration.
- Production CORS must be configured with the deployed frontend URL.

## Roadmap

Next possible phases:

- Evaluation score badge/dashboard.
- Export polish and branded templates.
- Human feedback loop.
- Auto-revision based on evaluator score.
- Auth and multi-user storage.
- Production frontend build with nginx.
- More publishing platforms and scheduling.
- Better image embedding in exports.

See [NEXT_PHASES.md](NEXT_PHASES.md) for the full roadmap.

## What This Project Demonstrates

- Full-stack AI product development.
- LangGraph orchestration.
- RAG architecture with persistent vector storage.
- Semantic memory design.
- Source-grounded UX.
- Observability and evaluation.
- Export pipeline.
- Dockerized local deployment.

## License

MIT License - update as needed.
