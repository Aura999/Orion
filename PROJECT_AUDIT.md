# ProjectX Technical Audit

## 1. Current Architecture Summary

ProjectX is a full-stack AI research and content-generation app.

- Frontend: React + Vite, ProjectX AI Studio branding, Zustand persisted chat state, streaming fetch client, markdown rendering, source drawer UI, export controls, and PDF upload control.
- Backend: FastAPI, JSON and SSE chat endpoints, PDF upload endpoints, export endpoints, local persistent document/chunk storage, persisted document FAISS vector index, local persistent semantic memory storage, separate memory FAISS index, OpenAI chat/embedding calls, optional LangSmith observability, optional non-blocking evaluation/quality scoring, LangGraph blog-generation workflow, generated image files served as static assets, and conservative generated-output cleanup.
- Static files: generated images are written to `backend/images` and exposed by FastAPI at `/images`.

The app currently has local disk persistence for uploaded PDFs, extracted chunks, document metadata, document FAISS index files, semantic memories, memory FAISS index files, export records, and generated export files. LangSmith tracing is optional and controlled by environment variables. It still has no external database.

The app can also run through Docker Compose for local production-style development with separate backend and frontend containers. Backend runtime data is preserved through bind mounts to `backend/storage` and `backend/images`.

Phase 9 adds GitHub-ready documentation: a root `README.md`, deeper architecture guide, setup guide, demo script, and screenshot placeholder directory under `docs/`.

Phase 10 adds deployment hardening for planning real deployments: env-driven CORS, configurable runtime storage/image/export paths, safe health metadata, frontend build/preview documentation, an optional production frontend Dockerfile, and deployment guidance for Vercel plus Render/Railway/Fly.io.

Phase 10.3 improves RAG evidence quality by deduplicating exact and near-duplicate retrieved chunks before source labels are sent to the frontend, while keeping raw persisted chunks and FAISS indexes unchanged.

Phase 11 exposes evaluator results in the chat UI. Eligible streamed blog, RAG, and refinement responses can attach compact evaluation metadata to the final `done` event, and the frontend renders this as a subtle expandable quality badge.

## 2. Backend Request Flow

Main files:

- `backend/app/main.py`
- `backend/app/api/routes/chat.py`
- `backend/app/api/documents.py`
- `backend/app/services/pdf_loader.py`
- `backend/app/services/document_store.py`
- `backend/app/services/rag_service.py`
- `backend/app/agents/blog_agent.py`
- `backend/app/schemas/chat.py`

Chat flow:

1. `POST /api/chat` or `POST /api/chat/stream` receives `ChatRequest`.
2. The request carries `topic`, previous `messages`, and `document_ids`.
3. `resolve_intent()` classifies the prompt, with keyword guards for identity and document requests.
4. Explicit memory commands are handled before normal routing.
5. Normal requests retrieve semantic memories for personalization context.
6. Document requests use `retrieve_document_context()` or `answer_from_documents()`.
7. Casual, planning, and identity requests use direct chat LLM calls.
8. Refinement requests pull the latest generated assistant content from prior messages.
9. Content-generation requests invoke the LangGraph blog agent.
10. Generated output is cleaned for common encoding damage, raw provider error leakage, and placeholder/meta reference language such as "references available upon request".
11. JSON responses return `success`, `intent`, `topic`, `content`, `sources`, and `generated_at`.
12. Each chat request gets a backend `request_id` for logs and traces.
13. Eligible blog, RAG, and refinement outputs can be evaluated after generation when `ENABLE_EVALUATION=true`.
14. SSE responses stream event payloads through `data: {...}` frames.

## 3. Frontend Request Flow

Main files:

- `frontEnd/src/main.jsx`
- `frontEnd/src/App.jsx`
- `frontEnd/src/pages/Home.jsx`
- `frontEnd/src/store/chatStore.js`
- `frontEnd/src/services/api.js`
- `frontEnd/src/components/Composer/PromptComposer.jsx`
- `frontEnd/src/components/Chat/ChatWindow.jsx`
- `frontEnd/src/components/Chat/MessageBubble.jsx`
- `frontEnd/src/components/Chat/SourceDrawer.jsx`

Message flow:

1. `PromptComposer` calls `sendMessage()`.
2. `chatStore` trims the prompt, creates a user message, and creates an empty assistant placeholder.
3. The store sends prior messages plus active document IDs to `streamContent()`.
4. `streamContent()` opens a fetch request to `/api/chat/stream` and parses SSE `data:` frames.
5. `metadata` events update assistant intent.
6. `token` events append content to the assistant message.
7. `sources` events attach typed source metadata for PDF chunks or blog/research web references.
8. `done` events can attach optional evaluation metadata for eligible blog, RAG, and refinement outputs.
9. `error` events mark the assistant message as failed.
10. `done` events stop loading state and ensure the assistant bubble has visible content.
11. `MessageBubble` renders markdown, code blocks, links, images, and single or grouped `[Source N]` badges.
12. PDF source chips call `getDocumentChunk()` and display full source text in `SourceDrawer`; web reference chips open URLs in a new tab.
13. Eligible long-form assistant messages show compact export controls for Markdown, PDF, and DOCX.
14. Assistant messages with evaluator metadata show a compact expandable quality badge.
15. The shell uses ProjectX AI Studio branding, a local-workspace sidebar footer, a real streaming/ready header state, and product-specific empty-state prompts.

## 4. SSE Event Contract

The backend currently uses unnamed SSE events with JSON payloads in `data:` frames. The `type` field is the event discriminator.

Supported event payloads:

- `{"type":"metadata","intent":"...","request_id":"..."}`: sent once after intent resolution.
- `{"type":"token","content":"..."}`: sent one or more times for assistant text.
- `{"type":"sources","sources":[...]}`: sent for document/RAG flows and blog/research flows. Empty list is valid.
- `{"type":"error","message":"..."}`: sent when generation fails.
- `{"type":"done"}`: terminal event. The frontend uses it to clear loading state.

PDF source object shape:

- `type: "pdf_chunk"`
- `label`
- `source_id`
- `chunk_id`
- `document_id`
- `filename`
- `page`
- `chunk_index`
- `snippet`

Web reference source object shape:

- `type: "web_reference"`
- `label`
- `title`
- `url`
- `source_index`

Contract notes:

- Frontend and backend both use `document_ids` in API payloads.
- The browser store uses camelCase internally and converts to snake_case at the API boundary.
- The backend now sends `done` after stream errors to keep terminal state explicit.
- Missing sources are handled as an empty array, and unavailable citation labels render as neutral non-clickable badges.
- Semantic memory is never sent in the `sources` array and is never displayed as source chips.
- Blog/research web references are used for inline citation links but are not rendered as a duplicate bottom source list.
- Export does not use SSE. The frontend posts assistant Markdown to `POST /api/exports` and downloads the created file from `GET /api/exports/{export_id}/download`.

## 5. PDF Upload and RAG Flow

Upload flow:

1. `PromptComposer` accepts PDF files and calls `uploadFiles()`.
2. `chatStore` sends files to `uploadDocuments()`.
3. `POST /api/documents/upload` saves the PDF under `backend/storage/uploads/<document_id>.pdf`.
4. `pdf_loader.py` extracts text with PyMuPDF and chunks text by page with overlap.
5. `document_store.py` persists metadata and chunks to `backend/storage/documents/documents.json`.
6. Chunks are embedded using `text-embedding-3-small`.
7. FAISS vectors are added to a local `IndexFlatL2` and saved to `backend/storage/indexes/faiss.index`.
8. The FAISS vector-to-chunk mapping is saved to `backend/storage/indexes/chunk_map.json`.
9. Metadata is returned to the frontend with `document_id`, `filename`, `pages`, `characters`, and `status`.
10. The active chat stores `documentIds` and document metadata.
11. Future document questions include those IDs in `document_ids`.
12. RAG retrieves matching chunks, filters exact and near-duplicate source candidates, formats context with `[Source N]` labels, and sends typed sources back to the UI.

Current storage behavior:

- Document metadata, chunk text, uploaded PDFs, FAISS index, and chunk map are persisted locally.
- On backend startup, `initialize_document_store()` loads metadata and attempts to load FAISS.
- If the FAISS index or chunk map is missing/corrupted/inconsistent, the backend rebuilds FAISS from saved chunks.
- If frontend localStorage contains a document ID that does not exist in backend storage, the backend returns a clear missing-document response.

## 6. Semantic Memory Flow

Storage files:

- `backend/storage/memory/memories.json`
- `backend/storage/memory/memory_faiss.index`
- `backend/storage/memory/memory_map.json`

Flow:

1. `initialize_memory_store()` loads memories on backend startup.
2. Explicit commands such as "Remember that..." add a memory and return confirmation.
3. "What do you remember..." lists active memories grouped by category.
4. "Forget..." searches active memories and deactivates the closest matching memory.
5. Normal requests retrieve relevant memories for `default_user`.
6. Memory is formatted as personalization context for tone, structure, format, and audience.
7. Document RAG remains factual grounding and uses only PDF chunks as sources.
8. Memory is not cited, not exposed as source chips, and not mixed with document vectors.

## 7. LangGraph Blog-Generation Flow

Main graph file: `backend/app/agents/blog_agent.py`.

Flow:

1. `router_node` decides closed-book, hybrid, or open-book mode.
2. `research_node` optionally uses Tavily when `TAVILY_API_KEY` is available.
3. `orchestrator_node` creates a structured `Plan`.
4. `fanout` sends section tasks to worker nodes.
5. `worker_node` writes each section in Markdown.
6. Reducer subgraph merges sections.
7. `decide_images` decides whether image placeholders are needed.
8. `generate_and_place_images` generates images with Gemini when configured, writes files under `backend/images`, and replaces placeholders with Markdown image references.
9. Failed image generation is logged server-side and omitted from final markdown instead of exposing provider errors.
10. Final Markdown is polished for encoding cleanup, spacing, dangling placeholders, placeholder/meta reference language, and references.
11. Available research references are returned as `web_reference` source metadata and rendered as external links in the frontend.
12. Explicit current-request constraints, such as short/brief/concise, override semantic memory preferences.
13. The final Markdown is returned to the chat route.

Generated image contract:

- Disk path: `backend/images/<filename>`.
- Markdown path: `images/<filename>`.
- Frontend resolution: API base URL + `/images/<filename>`.
- FastAPI static mount: `/images`.

## 8. Export Flow

Main files:

- `backend/app/api/exports.py`
- `backend/app/services/export_service.py`
- `frontEnd/src/services/api.js`
- `frontEnd/src/components/Chat/MessageBubble.jsx`

Flow:

1. `MessageBubble` shows export controls only for assistant messages that are long enough or have generation/refinement intent.
2. The frontend sends Markdown content, requested format, inferred title, and safe message metadata to `POST /api/exports`.
3. `export_service.py` cleans a copy of the content, removes any remaining placeholder/meta reference language, creates a UUID export ID, sanitizes the filename, and writes the file under `backend/storage/exports`.
4. Markdown export preserves headings, lists, tables, citations, references, and image Markdown links.
5. PDF export uses ReportLab for reliable basic rendering of headings, paragraphs, lists, tables, references, and image captions.
6. DOCX export uses `python-docx` for headings, paragraphs, bullets, numbered lists, tables, and references.
7. The frontend triggers the returned download URL. Downloads are resolved by export ID, not by user-supplied file paths.
8. Export operations are logged and traced when LangSmith tracing is enabled, but they are not evaluated by the Phase 5 evaluator.

## 9. Docker Local Runtime

Main files:

- `docker-compose.yml`
- `backend/Dockerfile`
- `frontEnd/Dockerfile`
- `backend/.dockerignore`
- `frontEnd/.dockerignore`
- `frontEnd/.env.example`

Runtime:

1. `docker compose up --build` starts the FastAPI backend on `http://localhost:8000`.
2. The Vite frontend runs on `http://localhost:5173`.
3. Frontend API calls use `VITE_API_BASE_URL=http://localhost:8000`, which is browser-accessible.
4. Backend storage is mounted from `./backend/storage` to `/app/storage`.
5. Generated images are mounted from `./backend/images` to `/app/images`.
6. Uploaded PDFs, FAISS indexes, semantic memory, evaluations, exports, and generated images survive container rebuilds through bind mounts.

## 10. Current Limitations

- Document/vector persistence is local filesystem based, not database backed.
- Semantic memory persistence is local filesystem based, not database backed.
- Export files and export records are local filesystem based, not user/account scoped.
- Docker Compose is local-only and does not include cloud deployment, TLS, auth, or production frontend static hosting.
- No per-user/session isolation for backend document storage.
- Semantic memory currently uses `default_user`.
- No database-backed chat history.
- No persistent generated artifact registry.
- LangSmith observability is optional and depends on `LANGCHAIN_TRACING_V2=true` plus a valid `LANGCHAIN_API_KEY`.
- Evaluation/quality scoring is optional, local JSON backed, and non-blocking; it does not auto-regenerate weak outputs yet.
- Export PDF styling is basic and intended for reliable demo/download use, not publication-grade layout.
- DOCX conversion supports common Markdown constructs but is not a full Markdown renderer.
- Export history exists as local JSON but has no management UI.
- Streamed LangGraph generation currently emits final content as one token event after the graph completes.
- Long-running graph calls can still be opaque to the user beyond the typing indicator.
- Research depends on optional Tavily configuration and silently degrades to no evidence.
- Inline blog citations depend on available web reference metadata; unresolved citations are displayed neutrally instead of as broken source-drawer controls.
- Semantic memory is a default personalization layer; current request constraints must continue to take precedence as prompt logic evolves.

## 11. Known Technical Debt

- `document_store.py` owns global mutable registries and FAISS state hydrated from local disk.
- `memory_store.py` owns a separate global memory registry and FAISS state hydrated from local disk.
- `text_cleanup.py` is a pragmatic cleanup layer, not a full markdown sanitizer or evaluator.
- `chat.py` mixes routing, intent classification, response generation, and SSE formatting.
- Intent classification relies on an LLM plus keyword guards; it needs tests before expanding behavior.
- Refinement uses only the last generated assistant message, not explicit user-selected content.
- Uploaded documents are attached to chats only on the frontend; backend storage is global/local.
- Error responses are simple strings, not structured error codes.
- Source drawer fetches only a single chunk; the context endpoint exists but is not yet wired into the UI.
- Markdown files generated by the blog agent are written to `backend/` without a managed artifact index.
- Existing server logs and generated markdown/images are in the project tree and should be handled deliberately before packaging.
- Evaluation records are stored in local JSON and are not yet exposed through a dashboard or analytics UI.
- Export records are stored in local JSON and are not yet exposed through a user-facing export history.

## 12. Phase 8 Readiness Checklist

- Add explicit user/project/session scope before expanding semantic memory.
- Keep document RAG grounding separate from semantic memory retrieval.
- LangSmith tracing is now present for chat lifecycle, intent routing, memory operations, document operations, RAG retrieval/answering, and LangGraph nodes.
- Add document deletion and stale-ID cleanup.
- Add tests for memory add/list/forget/restart, upload, backend restart hydration, FAISS rebuild, RAG retrieval, typed source payload shape, web reference links, and source drawer fetches.
- Consider checksums for uploaded PDFs and chunks to detect duplicate uploads.
- Keep the existing API contract stable: `document_ids` in requests and `sources` in assistant responses.
- Use saved evaluation records and LangSmith evaluation traces as the base for regression tests and future evaluator improvements.
- Phase 8 Dockerization is complete for local Compose usage; deployment hardening and portfolio packaging remain next.
- Improve export polish later with branded templates, cover pages, export history, and optional export-with-evaluation reports.

## 13. Phase 9 Documentation Status

- Root `README.md` now explains ProjectX AI Studio, feature highlights, architecture, workflows, setup, environment variables, demo flow, persistence, limitations, roadmap, and interview talking points.
- `docs/architecture.md` documents frontend/backend architecture, request flow, LangGraph blog generation, PDF RAG, semantic memory, observability, evaluation, export, Docker runtime, tradeoffs, and production migration.
- `docs/demo_script.md` provides a recruiter/interviewer demo flow, backup plan, talking points, and common Q&A.
- `docs/setup.md` provides Docker and manual setup instructions plus troubleshooting.
- `docs/screenshots/.gitkeep` reserves a location for future real screenshots.

## 14. Phase 10 Deployment Hardening Status

- Backend CORS now reads explicit comma-separated origins from `CORS_ORIGINS` with local-safe defaults.
- Backend runtime mode and paths are documented through `APP_ENV`, `STORAGE_DIR`, `IMAGES_DIR`, `EXPORTS_DIR`, and `EVALUATION_STORE_PATH`.
- `/api/health` returns safe app/environment/timestamp metadata without exposing secrets.
- The backend Docker command supports platform-provided `PORT` while preserving local Docker defaults.
- Frontend `npm run preview` now binds to `0.0.0.0:4173`.
- `frontEnd/Dockerfile.prod` provides an optional nginx static frontend image path.
- `docs/deployment.md` documents Vercel frontend deployment, Render/Railway/Fly.io backend deployment, CORS setup, persistent storage caveats, and troubleshooting.
