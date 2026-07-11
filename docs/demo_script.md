# ProjectX Demo Script

This guide is written for recruiter, interviewer, or portfolio demos.

## 30-Second Intro Pitch

ProjectX AI Studio is a full-stack AI research and content-generation workspace. It combines a streaming React chat UI with a FastAPI backend, Supabase Auth, user-scoped persistence, pgvector PDF RAG, semantic memory, LangGraph multi-agent blog generation, source inspection, LangSmith observability, evaluation scoring, human feedback, auto-revision, and branded Markdown/PDF/DOCX export. The goal is to show production-style AI engineering patterns with a working local fallback.

## Setup Command

From the project root:

```bash
docker compose up --build
```

Open:

```text
http://localhost:5173
```

Backend health:

```text
http://localhost:8000/api/health
http://localhost:8000/api/health/storage
http://localhost:8000/api/health/readiness
```

## Demo Steps

1. Open the app and log in with Google if auth is enabled.
2. Say: `hi`
3. Ask: `What do you remember about me?`
4. Add a preference:

   ```text
   Remember that I prefer detailed consulting-style blogs.
   ```

5. Generate a short blog:

   ```text
   Write a short consulting-style blog about AI in rural India.
   ```

6. Point out:

   - Streaming chat UX.
   - Structured Markdown output.
   - Semantic memory influence.
   - Current request still overrides memory when it says "short".
   - Citations or references when research is available.

7. Export the blog as:

   - Markdown
   - PDF
   - DOCX

8. Click `Generate Pack` under Repurpose:

   - Generate a multi-platform rewrite pack.
   - Copy the LinkedIn version.
   - Review the X/Twitter thread.
   - Use the DEV.to rewrite in the Publish modal.

9. If publishing is enabled, click `Publish` or use the DEV.to rewrite:

   - Review the title/body/tags.
   - Keep mode as Draft.
   - Choose Schedule and pick a future time.
   - Click `Approve & Schedule`.
   - Open the `Publishing` dashboard from the sidebar.
   - Show the Calendar tab with the scheduled DEV.to draft.
   - Use Publish now to create the DEV.to draft, or show the Queue tab for due jobs.
   - Show the job history/details timeline.

10. Upload a PDF.
11. Ask:

   ```text
   Summarize this PDF in 5 bullet points.
   ```

12. Click a PDF source chip and show the source drawer.
13. If LangSmith is configured, open the trace and show:

   - Intent routing.
   - Memory retrieval.
   - RAG retrieval.
   - Blog graph nodes.
   - Evaluation trace.

14. Submit Helpful or Needs improvement feedback.
15. Show Supabase tables/storage if configured:

   - `conversations`
   - `messages`
   - `evaluations`
   - `feedback`
   - `documents`
   - `document_chunks`
   - `semantic_memories`
   - `exports`
   - `generated_images`
   - `publishing_jobs`
   - `publishing_events`
   - `content_rewrites`
   - `projectx-uploads`, `projectx-exports`, `projectx-images`

## What To Say While Demoing

"This is not just a wrapper around a chat API. The backend routes each request into different execution paths: normal conversation, document-grounded RAG, refinement, or a LangGraph blog agent. In Supabase mode, conversations, messages, evaluations, feedback, documents, chunks, semantic memories, exports, and generated image metadata are user-scoped and persisted. Local JSON/FAISS/filesystem fallback remains available for demos."

"The source UX is typed. PDF chunks open the source drawer, while web research references open URLs. Memory never appears as a source. Evaluation and LangSmith tracing are non-blocking observability layers, so they help debug quality without blocking the user response."

## Backup Plan If API Keys Fail

If OpenAI or Tavily keys are unavailable:

- Show the frontend UI and architecture docs.
- Show persisted storage folders under `backend/storage`.
- Show Docker services with `docker compose ps`.
- Show code paths:
  - `backend/app/api/routes/chat.py`
  - `backend/app/services/document_store.py`
  - `backend/app/services/memory_store.py`
  - `backend/app/agents/blog_agent.py`
  - `backend/app/services/evaluation_service.py`
  - `backend/app/services/export_service.py`
- Use existing generated Markdown/export files only as examples if they are already present locally.

## Key Technical Talking Points

- Streaming UX: frontend parses SSE `data:` events and updates an assistant placeholder.
- RAG persistence: PDF metadata/uploads/chunks can persist to Supabase, and retrieval can run through pgvector.
- Memory separation: memory uses a separate semantic memory table/vector path and is not a source.
- LangGraph: explicit stages for research, planning, parallel writing, reduction, and images.
- Source semantics: PDF chunks and web references have different UI behavior.
- Evaluation: scores eligible outputs and can trigger one-pass auto-revision when enabled.
- Export: backend converts assistant Markdown to branded `.md`, `.pdf`, and `.docx`, then can upload artifacts to Supabase Storage.
- Docker: two-service Compose setup with bind-mounted storage and images.

## Common Interviewer Questions

### Q: Why LangGraph?

A: The workflow has explicit stages: routing, optional research, planning, parallel section writing, reduction, image decision, and final cleanup. LangGraph makes those stages visible and traceable instead of hiding them in one long prompt.

### Q: Why persistent FAISS instead of in-memory?

A: Uploaded document indexes should survive backend and Docker restarts. The local FAISS index and chunk map are persisted under `backend/storage`, and the index can be rebuilt from saved chunks if index files are missing or corrupted.

### Q: How do you prevent memory from polluting RAG?

A: Memory is injected only as personalization context for style, tone, structure, and format. PDF chunks remain the factual evidence, and only PDF chunks are shown as PDF source chips.

### Q: What does the evaluator do?

A: It scores eligible outputs for instruction following, grounding, citation quality, structure, completeness, conciseness, and hallucination risk. It is non-blocking, saves records locally, and traces metadata through LangSmith when enabled.

### Q: How do exports work?

A: The frontend sends assistant Markdown to `POST /api/exports`. The backend cleans an export copy, converts it to Markdown, PDF, or DOCX, stores it under `backend/storage/exports`, and returns a download URL resolved by export ID.

### Q: What would you improve next?

A: Auth, database-backed storage, multi-user isolation, production deployment, feedback loops, auto-revision based on evaluator score, richer export templates, and stronger regression tests.
