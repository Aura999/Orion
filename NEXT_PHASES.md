# ProjectX Next Phases

## Phase 1: Audit and Stabilization

Goal: stabilize the existing FastAPI, React, SSE, PDF/RAG, LangGraph, markdown, and image-generation flows without changing the core architecture.

Files likely to change:

- `backend/app/api/routes/chat.py`
- `backend/app/api/documents.py`
- `backend/app/schemas/chat.py`
- `frontEnd/src/services/api.js`
- `frontEnd/src/store/chatStore.js`
- `frontEnd/src/components/Chat/MessageBubble.jsx`
- `frontEnd/src/components/Chat/SourceDrawer.jsx`
- `PROJECT_AUDIT.md`
- `NEXT_PHASES.md`

Risks: accidental frontend/backend contract drift, over-refactoring, masking real backend errors, or changing current app behavior.

Expected outcome: current flows are documented, obvious bugs are fixed, and the project is ready for persistent storage work.

## Phase 2: Persistent Document/Vector Storage

Goal: replace process-memory document metadata, chunks, and FAISS state with durable local storage.

Files likely to change:

- `backend/app/services/document_store.py`
- `backend/app/services/rag_service.py`
- `backend/app/api/documents.py`
- `backend/app/api/routes/chat.py`
- `backend/storage/uploads/`
- `backend/storage/documents/`
- `backend/storage/indexes/`

Risks: stale frontend document IDs, vector/document mismatch, duplicate indexing, slow startup, and unclear ownership/session boundaries.

Expected outcome: uploaded PDFs survive backend restarts, document IDs remain valid, and FAISS can be reloaded or rebuilt from saved chunks.

Status: implemented with local disk persistence. Uploaded PDFs are saved under `backend/storage/uploads`, document/chunk metadata is saved to `backend/storage/documents/documents.json`, and FAISS state is saved under `backend/storage/indexes`.

## Phase 3: Semantic Memory

Goal: add controlled long-term memory for user preferences, reusable project context, and content style guidance on top of the now-persistent document RAG layer.

Files likely to change:

- `backend/app/api/routes/chat.py`
- `backend/app/services/memory_store.py`
- `backend/app/services/rag_service.py`
- `backend/app/agents/blog_agent.py`
- `backend/app/main.py`
- `backend/storage/memory/`

Risks: leaking unrelated context into answers, storing sensitive user data, confusing memory with uploaded-document grounding, and increased prompt complexity.

Expected outcome: the assistant can remember useful user/project preferences while keeping document RAG and conversational memory separate.

Status: implemented with local disk persistence. Semantic memories are saved under `backend/storage/memory`, indexed in a separate FAISS index, and injected only as personalization context.

## Phase 3.1: Output Quality Cleanup

Goal: clean visible generated output before observability work by fixing encoding damage, raw image-generation failure leakage, weak research citation placeholders, and unsafe markdown rough edges.

Files likely to change:

- `backend/app/utils/text_cleanup.py`
- `backend/app/agents/blog_agent.py`
- `backend/app/api/routes/chat.py`
- `backend/app/services/rag_service.py`
- `frontEnd/src/components/Chat/MessageBubble.jsx`
- `frontEnd/src/utils/markdown.js`

Risks: over-cleaning legitimate markdown, accidentally changing PDF source text, or weakening citation/source behavior.

Expected outcome: generated blogs and chat responses are cleaner for demos while PDF source chips and source drawer behavior remain unchanged.

Status: implemented as a narrow cleanup pass. Generated/displayed output is cleaned, image provider errors are logged server-side, and blog references are built only from available research evidence.

## Phase 3.2: Source UX Fix

Goal: separate PDF RAG source chips from blog/research web references so citations behave according to the source type.

Files likely to change:

- `backend/app/agents/blog_agent.py`
- `backend/app/api/routes/chat.py`
- `backend/app/services/rag_service.py`
- `backend/app/schemas/chat.py`
- `backend/app/utils/text_cleanup.py`
- `frontEnd/src/components/Chat/MessageBubble.jsx`
- `frontEnd/src/pages/Home.jsx`
- `frontEnd/src/utils/markdown.js`

Risks: breaking PDF source drawer behavior, treating memory as a source, or creating clickable web citations without trustworthy URLs.

Expected outcome: PDF chunks open the source drawer, web references open in a new tab, and unavailable citations render neutrally without a prohibited cursor or "Source not available" tooltip.

Status: implemented. The `sources` payload now supports typed `pdf_chunk` and `web_reference` records, with unavailable citations rendered as inert badges.

## Phase 4: LangSmith Observability

Goal: add tracing for chat, RAG, intent routing, and LangGraph blog generation.

Files likely to change:

- `backend/app/agents/blog_agent.py`
- `backend/app/api/routes/chat.py`
- `backend/app/services/rag_service.py`
- `backend/app/services/memory_store.py`
- `backend/app/services/document_store.py`
- `backend/app/api/documents.py`
- `backend/app/utils/observability.py`
- backend configuration and environment documentation

Risks: leaking private prompts/documents to tracing, noisy traces, missing run metadata, and environment misconfiguration.

Expected outcome: generation failures, routing decisions, retrieved chunks, and graph node timings are inspectable.

Status: implemented as optional LangSmith tracing. The app runs normally without LangSmith credentials, and trace metadata avoids full PDF text, full memory text, API keys, and full generated blogs.

## Phase 5: Evaluation and Quality Scoring

Goal: create repeatable checks for answer quality, source grounding, citation behavior, and content structure.

Files likely to change:

- `backend/app/services/evaluation_service.py`
- `backend/app/api/routes/chat.py`
- `backend/app/services/rag_service.py`
- `backend/app/agents/blog_agent.py`
- `backend/storage/evaluations/`
- test fixtures for PDFs and prompts
- CI or local validation scripts

Risks: brittle eval prompts, high evaluation cost, false confidence from shallow metrics, and insufficient test fixtures.

Expected outcome: regressions in RAG grounding, source formatting, and blog output quality become measurable.

Status: implemented as a non-blocking evaluator for blog outputs, PDF RAG answers, and refinement outputs. Results are saved locally and traced through LangSmith when enabled.

## Phase 6: Export System

Goal: export generated long-form assistant content to useful formats such as Markdown, PDF, and DOCX.

Files likely to change:

- `backend/app/api/exports.py`
- `backend/app/services/export_service.py`
- `backend/app/main.py`
- `backend/storage/exports/`
- `backend/requirements.txt`
- `frontEnd/src/services/api.js`
- `frontEnd/src/components/Chat/MessageBubble.jsx`

Risks: broken image paths, inconsistent Markdown conversion, untracked generated files, format-specific layout issues, and unsafe file download paths.

Expected outcome: users can save and download generated work as `.md`, `.pdf`, and `.docx` files with common Markdown structure and references preserved.

Status: implemented as a local-first export service. Long assistant outputs show compact export controls, files are saved under `backend/storage/exports`, and downloads are resolved by export ID.

## Phase 7: UI/UX Polish

Goal: improve the existing interface without changing the product architecture.

Files likely to change:

- `frontEnd/src/pages/Home.jsx`
- `frontEnd/src/components/Chat/*`
- `frontEnd/src/components/Composer/*`
- `frontEnd/src/components/Sidebar/*`
- `frontEnd/src/components/Header/*`
- `frontEnd/src/index.css`
- `frontEnd/tailwind.config.js`

Risks: heavy redesign before storage and observability are stable, mobile layout regressions, inaccessible controls, and unclear document/source state.

Expected outcome: chat, uploads, streaming, source inspection, and generated artifacts feel clearer and more reliable.

Status: implemented as ProjectX AI Studio branding and UI polish. Placeholder branding and fake upgrade/profile/settings/voice/share controls were removed or replaced with truthful local-workspace/status UI. Empty state, sidebar, header, composer, message rendering, source drawer, and export controls were polished without changing backend architecture.

## Phase 8: Dockerization and Local Production Setup

Goal: make ProjectX runnable with Docker Compose while preserving local-first storage and non-Docker development.

Files likely to change:

- `docker-compose.yml`
- `backend/Dockerfile`
- `frontEnd/Dockerfile`
- `backend/.dockerignore`
- `frontEnd/.dockerignore`
- environment examples
- `backend/app/main.py`
- `frontEnd/src/services/api.js`
- README and portfolio documentation
- scripts for local and production startup

Risks: secret leakage, CORS mistakes, static asset path bugs, bind-mount permission issues, FAISS/PyMuPDF dependency problems, port conflicts, and unclear setup instructions.

Expected outcome: the app can be run locally with `docker compose up --build`, with persistent uploads, FAISS indexes, memory, evaluations, exports, and generated images mounted from the host.

Status: implemented and build-validated for local Docker Compose. Backend runs on port `8000`, frontend runs on port `5173`, and runtime data is preserved through `backend/storage` and `backend/images` bind mounts. Docker troubleshooting now documents the `invalid file request` failure mode caused by optional `COPY` targets or OneDrive placeholder files.

## Phase 9: README and Architecture Documentation

Goal: package ProjectX for GitHub, recruiters, and technical interviews with clear setup instructions, architecture explanations, demo flow, and honest limitations.

Files likely to change:

- `README.md`
- `docs/architecture.md`
- `docs/demo_script.md`
- `docs/setup.md`
- `docs/screenshots/`
- `PROJECT_AUDIT.md`
- `NEXT_PHASES.md`

Risks: overclaiming features, exposing secrets, documenting stale behavior, or making setup instructions too hard to follow.

Expected outcome: a reviewer can understand the product in under a minute, then inspect deeper architecture and setup docs.

Status: implemented. Root README, architecture guide, setup guide, demo script, and screenshot placeholder directory are now present.

## Phase 10: Deployment Hardening

Goal: prepare the Dockerized app for a real deployment target.

Files likely to change:

- `backend/app/main.py`
- `backend/app/config/settings.py`
- `backend/.env.example`
- `frontEnd/package.json`
- `frontEnd/Dockerfile.prod`
- `README.md`
- `docs/setup.md`
- `docs/deployment.md`
- `PROJECT_AUDIT.md`
- `NEXT_PHASES.md`

Risks: breaking local Docker, overclaiming deployed status, exposing secrets, misconfiguring CORS, or ignoring ephemeral filesystem behavior.

Expected outcome: ProjectX supports local development, local Docker, production-style frontend builds, production-style backend commands, env-driven CORS, and clear deployment planning docs.

Status: implemented. Backend CORS and runtime paths are env-configurable with safe local defaults, `/api/health` returns safe environment metadata, frontend build/preview commands are documented, an optional nginx frontend Dockerfile is available, and deployment docs cover Vercel plus Render/Railway/Fly.io with persistent storage caveats.

## Phase 10.1: RAG Source Drawer and Upload UX Polish

Goal: improve evidence UX polish without changing RAG retrieval, persistence, source chip behavior, or core architecture.

Files likely to change:

- `backend/app/api/documents.py`
- `backend/app/services/rag_service.py`
- `backend/app/utils/source_context.py`
- `frontEnd/src/store/chatStore.js`
- `frontEnd/src/components/Chat/MessageBubble.jsx`
- `frontEnd/src/components/Chat/SourceDrawer.jsx`
- `PHASE_10_1_RAG_SOURCE_UPLOAD_UX.md`

Risks: over-sanitizing source evidence, breaking source drawer loading, or changing upload response compatibility.

Expected outcome: uploaded PDFs appear as polished status cards and PDF source drawer content is cleaner while raw source chunks remain preserved.

Status: implemented as a display-layer UX refinement. Upload responses now expose ready/page/chunk metadata, upload success renders as a compact card, and source drawer display uses cleaned excerpts while preserving raw chunk text.

## Phase 10.2: Source Excerpt Boundary Fix

Goal: make source drawer excerpts start and end at more natural sentence, bullet, or heading boundaries without changing retrieval behavior or stored source chunks.

Files likely to change:

- `backend/app/utils/source_context.py`
- `backend/app/api/documents.py`
- `frontEnd/src/components/Chat/SourceDrawer.jsx`
- `PHASE_10_2_SOURCE_EXCERPT_BOUNDARY_FIX.md`

Risks: over-trimming evidence text, hiding useful context, or making drawer display diverge too far from the retrieved chunk.

Expected outcome: drawer excerpts no longer begin with obvious broken fragments such as `lar AI Models` or `tion...` when a nearby natural boundary is available.

Status: implemented as display-only boundary repair. Raw source text, persisted chunks, FAISS indexes, embeddings, source metadata, and retrieval ranking remain unchanged.

## Phase 10.3: RAG Source Deduplication and Boundary Cleanup

Goal: improve RAG source quality by removing duplicate/near-duplicate source chips and strengthening display-only source excerpt boundaries.

Files likely to change:

- `backend/app/services/rag_service.py`
- `backend/app/services/pdf_loader.py`
- `backend/app/utils/source_context.py`
- `backend/app/api/documents.py`
- `frontEnd/src/components/Chat/SourceDrawer.jsx`
- `PHASE_10_3_RAG_SOURCE_DEDUPE_BOUNDARY.md`

Risks: over-deduplicating genuinely different evidence, changing source label alignment, or over-cleaning displayed context.

Expected outcome: existing PDFs immediately show fewer duplicate source chips and cleaner drawer excerpts, while future uploads benefit from more natural chunk boundaries.

Status: implemented. RAG now retrieves extra candidates, filters exact and near-duplicate source chunks before formatting source labels, builds drawer display text from neighboring chunk context, removes repeated overlap text, and improves future PDF chunking without mutating existing stored chunks or rebuilding FAISS.

## Phase 11: Evaluation Score Badge / Quality UI

Goal: make evaluation records easier to inspect from the UI.

Files likely to change:

- `backend/app/api/routes/chat.py`
- `frontEnd/src/store/chatStore.js`
- `frontEnd/src/components/Chat/EvaluationBadge.jsx`
- `frontEnd/src/components/Chat/MessageBubble.jsx`
- `PHASE_11_EVALUATION_SCORE_UI.md`

Risks: delaying stream completion, surfacing malformed evaluation metadata, cluttering assistant messages, or overclaiming evaluation certainty.

Expected outcome: eligible blog, RAG, and refinement responses show a compact quality badge with expandable evaluator scores while casual chat and memory/status messages stay clean.

Status: implemented. Streaming responses now attach compact evaluation metadata on the final `done` event when the evaluator runs, and assistant messages render a subtle expandable evaluation badge without changing source chips, exports, or message streaming.

## Phase 11.1: Export Formatting Fix

Goal: fix PDF/DOCX export fidelity issues without changing chat output or the export architecture.

Files likely to change:

- `backend/app/services/export_service.py`
- `PHASE_11_1_EXPORT_FORMATTING_FIX.md`

Risks: accidentally removing meaningful first paragraphs, corrupting source citations, or breaking ordered/bullet list rendering.

Expected outcome: exported PDF/DOCX files show the title once and render ordered lists with sequential numbering.

Status: implemented. PDF/DOCX export now strips only duplicate title-like first body lines, avoids treating list items as titles, normalizes ordered list markers before rendering, and preserves Markdown export behavior.

## Phase 12: Export Polish / Branded Templates

Goal: improve exported file quality and artifact management.

Files likely to change:

- `backend/app/services/export_service.py`
- `frontEnd/src/components/Chat/MessageBubble.jsx`
- `PHASE_12_EXPORT_POLISH_BRANDED_TEMPLATES.md`

Risks: overcomplicating document rendering, breaking Markdown export, reintroducing title duplication, or corrupting citations.

Expected outcome: PDF and DOCX exports look like clean ProjectX-branded research/consulting deliverables with metadata, better typography, preserved numbering, and optional quality evaluation summaries.

Status: implemented. PDF exports now include ProjectX branding, metadata, footer/page numbers, improved spacing/styles, explicit sequential numbering, and optional evaluation summaries. DOCX exports now include brand/tagline, metadata and quality tables, style tweaks, and preserved sequential numbering. Markdown export remains intentionally plain and content-preserving.

## Phase 13: Human Feedback Loop

Goal: collect user feedback on assistant outputs and use it for quality tracking.

Files likely to change:

- `backend/app/api/feedback.py`
- `backend/app/services/feedback_service.py`
- `backend/storage/feedback/`
- `frontEnd/src/services/api.js`
- `frontEnd/src/components/Chat/FeedbackControls.jsx`
- `frontEnd/src/components/Chat/MessageBubble.jsx`

Risks: storing too much generated content, cluttering chat messages, duplicate submissions, or breaking evaluation/source/export controls.

Expected outcome: users can mark outputs as helpful or needing improvement, optionally add a reason/comment, and persist feedback locally for later quality analysis.

Status: implemented. Eligible assistant responses now show compact feedback controls, feedback is linked to request/message/evaluation/source-count metadata, and records are saved under `backend/storage/feedback/feedback.json` without storing full source chunks or hidden prompts.

## Phase 14: Auto-Revision

Goal: optionally revise weak outputs when evaluator scores fall below a threshold.

Files likely to change:

- `backend/app/services/revision_service.py`
- `backend/app/services/evaluation_service.py`
- `backend/app/api/routes/chat.py`
- `frontEnd/src/store/chatStore.js`
- `frontEnd/src/components/Chat/EvaluationBadge.jsx`
- `backend/.env.example`

Risks: creating revision loops, adding latency, weakening RAG grounding, changing source citations, or returning both original and revised answers.

Expected outcome: when enabled, eligible low-scoring blog, RAG, and refinement outputs can be revised once using evaluator feedback, then re-evaluated and returned as the final assistant message.

Status: implemented. Auto-revision is off by default, hard-limited to one pass, triggered only after successful evaluation, and final evaluation metadata records revision status, initial/final scores, and trigger reason.

## Phase 15: Supabase Auth and Multi-User Foundation

Goal: add Supabase Auth, Google OAuth login, backend JWT verification, protected APIs, and user-aware request context without migrating storage yet.

Files likely to change:

- `frontEnd/src/services/supabaseClient.js`
- `frontEnd/src/store/authStore.js`
- `frontEnd/src/components/Auth/LoginPage.jsx`
- `backend/app/services/auth_service.py`
- backend API routes and local storage services
- environment examples and docs

Risks: breaking local dev, exposing secrets, confusing auth context with full storage isolation, or breaking SSE Authorization headers.

Expected outcome: users can sign in with Supabase Google OAuth, protected backend routes verify JWTs, and new records carry user IDs where safe.

Status: implemented as an auth foundation. Frontend auth is opt-in with `VITE_AUTH_ENABLED=true`; backend auth is opt-in with `AUTH_ENABLED=true`. Docker remains auth-disabled by default for local demos. Storage is only partially user-scoped until Phase 16.

## Phase 16.1: Database Schema and Migration Plan

Goal: design the Supabase database, storage, pgvector, RLS, and migration roadmap before changing runtime storage behavior.

Files likely to change:

- `docs/database_schema.md`
- `supabase/migrations/0001_projectx_core_schema.sql`
- `PHASE_16_DATABASE_STORAGE_MIGRATION_PLAN.md`
- `NEXT_PHASES.md`

Risks: overclaiming multi-user isolation before storage migration, designing a schema that breaks local fallback, applying SQL before review, or replacing FAISS too early.

Expected outcome: ProjectX has a reviewed target schema and staged implementation plan for Supabase Postgres, pgvector, and Supabase Storage.

Status: implemented as a planning/schema phase only. Runtime behavior is unchanged. The SQL draft includes profiles, conversations, messages, documents, chunks, semantic memories, evaluations, feedback, exports, generated images, optional agent runs, RLS policies, private storage bucket policies, and pgvector match RPCs.

## Phase 16.2: Supabase DB Client and Storage Backend Foundation

Goal: add backend Supabase client/configuration foundations without moving feature behavior yet.

Likely work:

- Backend-only Supabase service client.
- `PROJECTX_STORAGE_MODE=local|hybrid|supabase`.
- `DATABASE_BACKEND=local|supabase`.
- `VECTOR_BACKEND=faiss|pgvector`.
- Safe database health checks.
- Documentation for service role key handling.

Status: implemented. Backend settings now expose local/hybrid/supabase storage modes, database/vector/file backend selectors, and backend-only Supabase service role/storage env helpers. A lazy Supabase service provides admin-client access and `/api/health/storage` diagnostics without changing existing local JSON/FAISS/filesystem behavior.

## Phase 16.3: Conversation and Message Persistence

Goal: persist conversations and messages in Postgres while keeping frontend state compatible.

Files changed:

- `backend/app/services/conversation_service.py`
- `backend/app/api/conversations.py`
- `backend/app/api/routes/chat.py`
- `backend/app/schemas/chat.py`
- `frontEnd/src/services/api.js`
- `frontEnd/src/store/chatStore.js`
- chat message/export/feedback UI wiring
- `PHASE_16_3_CONVERSATIONS_MESSAGES_PERSISTENCE.md`

Status: implemented. In `DATABASE_BACKEND=supabase` mode, ProjectX now persists user-scoped conversations and user/assistant messages in Supabase Postgres, returns backend conversation/message IDs through SSE metadata and done events, and hydrates recent conversations after login. In `DATABASE_BACKEND=local` mode, existing Zustand/local chat behavior remains the fallback.

## Phase 16.4: Evaluations and Feedback Migration

Goal: migrate structured quality records from local JSON to Postgres.

Files changed:

- `backend/app/services/evaluation_service.py`
- `backend/app/services/feedback_service.py`
- `backend/app/api/routes/chat.py`
- `backend/app/api/feedback.py`
- `PHASE_16_4_EVALUATIONS_FEEDBACK_PERSISTENCE.md`

Status: implemented. In `DATABASE_BACKEND=supabase` mode, evaluations and feedback are now persisted in Supabase Postgres with verified `user_id` scoping and links to conversations/messages/evaluations where available. Assistant messages are updated with `evaluation_id` plus a compact `metadata.evaluation` snapshot so badges survive conversation reloads. In `DATABASE_BACKEND=local` mode, existing JSON storage remains the fallback.

## Phase 16.5: Document Metadata and Upload Storage

Goal: move PDF metadata and uploaded file bytes toward Supabase without replacing retrieval yet.

Files changed:

- `backend/app/services/document_persistence_service.py`
- `backend/app/api/documents.py`
- `backend/app/services/document_store.py`
- `PHASE_16_5_DOCUMENTS_UPLOAD_STORAGE.md`

Status: implemented. In `DATABASE_BACKEND=supabase` mode, uploaded PDF metadata is written to Supabase `documents` with user scoping and lifecycle status updates. In `FILE_STORAGE_BACKEND=supabase` mode, original PDF bytes are uploaded to the private `projectx-uploads` bucket under `users/{user_id}/documents/{document_id}/...`. The existing local PDF copy, local chunks, and FAISS retrieval remain active so PDF RAG/source drawer behavior is unchanged.

## Phase 16.6: pgvector RAG Migration

Goal: move document chunks and embeddings to pgvector behind a feature flag.

Files changed:

- `backend/app/services/document_chunk_service.py`
- `backend/app/api/documents.py`
- `backend/app/services/rag_service.py`
- `backend/app/api/routes/chat.py`
- `backend/app/services/supabase_service.py`
- `PHASE_16_6_PGVECTOR_RAG_MIGRATION.md`

Status: implemented. Uploaded PDF chunks and 1536-dimensional `text-embedding-3-small` embeddings are saved to Supabase `document_chunks` when `DATABASE_BACKEND=supabase`. RAG retrieval uses local FAISS when `VECTOR_BACKEND=faiss` and the Supabase `match_document_chunks` RPC when `VECTOR_BACKEND=pgvector`, with user-scoped document ID translation and source chip/source drawer compatibility preserved.

## Phase 16.7: Semantic Memory Migration

Goal: move semantic memory records and embeddings to Postgres/pgvector.

Files changed:

- `backend/app/config/settings.py`
- `backend/.env.example`
- `backend/app/services/memory_store.py`
- `backend/app/services/supabase_service.py`
- `PHASE_16_7_SEMANTIC_MEMORY_MIGRATION.md`

Status: implemented. `MEMORY_BACKEND=local` preserves the existing JSON + FAISS memory store. `MEMORY_BACKEND=supabase` stores new semantic memories in Supabase `semantic_memories`, validates 1536-dimensional `text-embedding-3-small` vectors, retrieves memories through `match_semantic_memories`, and deactivates forgotten memories with `is_active=false`. Memory remains personalization-only and is not exposed as source evidence.

## Phase 16.8: Export and Image Storage Migration

Goal: move exported files and generated images to Supabase Storage.

Files changed:

- `backend/app/services/export_persistence_service.py`
- `backend/app/services/image_persistence_service.py`
- `backend/app/api/exports.py`
- `backend/app/agents/blog_agent.py`
- `backend/app/api/routes/chat.py`
- `PHASE_16_8_EXPORT_IMAGE_STORAGE.md`

Status: implemented. Export files continue to be generated locally first, then upload to the private `projectx-exports` bucket with `public.exports` metadata when `FILE_STORAGE_BACKEND=supabase`. Generated blog images continue to be generated locally first, then upload to the private `projectx-images` bucket with `public.generated_images` metadata when Supabase file storage is enabled. Local fallback remains available, and signed URLs are used for download/rendering compatibility.

## Phase 16.9: Production Cleanup and Cloud Deployment Readiness

Goal: harden the Supabase-backed runtime for deployed operation.

Files changed:

- `backend/app/config/settings.py`
- `backend/app/services/config_validation_service.py`
- `backend/app/main.py`
- `backend/.env.example`
- `frontEnd/.env.example`
- `README.md`
- `docs/setup.md`
- `docs/deployment.md`
- `docs/architecture.md`
- `docs/demo_script.md`
- `PHASE_16_9_PRODUCTION_CLEANUP.md`
- `PROJECTX_FINAL_REGRESSION_CHECKLIST.md`

Status: implemented. Backend startup now validates critical mode combinations, production mode fails fast on unsafe static config, and `/api/health/readiness` reports deployment readiness with clean 200/503 semantics. Env examples and docs now distinguish local fallback from Supabase-backed mode and clearly keep service role/JWT secrets backend-only.

## Phase 17.1: Approval-Gated Publishing Foundation + DEV.to MVP

Goal: add a user-approved publishing workflow for generated content.

Files changed:

- `supabase/migrations/0002_publishing_foundation.sql`
- `backend/app/schemas/publishing.py`
- `backend/app/services/publishing_service.py`
- `backend/app/services/publishers/devto_publisher.py`
- `backend/app/api/publishing.py`
- `backend/app/main.py`
- `backend/app/config/settings.py`
- `backend/app/services/config_validation_service.py`
- `backend/.env.example`
- `frontEnd/src/services/api.js`
- `frontEnd/src/components/Chat/PublishModal.jsx`
- `frontEnd/src/components/Chat/MessageBubble.jsx`
- `PHASE_17_1_PUBLISHING_FOUNDATION.md`

Status: implemented. Publishing is disabled by default, DEV.to uses backend-only API key config, creating a job never publishes, and external publishing requires an explicit `Approve & Publish` action. Publishing jobs/events are user-scoped in Supabase.

## Phase 17.2: Publishing Dashboard + Job History

Goal: make publishing jobs visible, traceable, and demo-ready.

Files changed:

- `backend/app/api/publishing.py`
- `backend/app/services/publishing_service.py`
- `frontEnd/src/services/api.js`
- `frontEnd/src/pages/Home.jsx`
- `frontEnd/src/components/Sidebar/Sidebar.jsx`
- `frontEnd/src/components/Publishing/PublishingDashboard.jsx`
- `PHASE_17_2_PUBLISHING_DASHBOARD.md`

Status: implemented. The Publishing sidebar view lists user-owned jobs, supports status filtering, shows draft/published/failed badges, links drafts to the DEV.to dashboard, links published posts to the public URL, and exposes a details modal with publishing events.

## Phase 17.3: Publishing Rewrite Pack

Goal: generate platform-specific repurposed drafts before publishing or export.

Files changed:

- `supabase/migrations/0003_content_rewrites.sql`
- `backend/app/schemas/rewrites.py`
- `backend/app/services/rewrite_service.py`
- `backend/app/api/rewrites.py`
- `backend/app/main.py`
- `frontEnd/src/services/api.js`
- `frontEnd/src/components/Chat/RewritePackModal.jsx`
- `frontEnd/src/components/Chat/PublishModal.jsx`
- `frontEnd/src/components/Chat/MessageBubble.jsx`
- `PHASE_17_3_PUBLISHING_REWRITE_PACK.md`

Status: implemented. Long assistant outputs can be repurposed into DEV.to, LinkedIn, X/Twitter thread, newsletter, and SEO drafts. DEV.to rewrites can prefill the existing Publish modal, but publishing still requires explicit approval.

## Phase 17.4: Content Calendar and Publishing Queue

Goal: schedule approved publishing jobs and show planned content in a calendar/queue view.

Files changed:

- `supabase/migrations/0004_publishing_schedule_queue.sql`
- `backend/app/schemas/publishing.py`
- `backend/app/services/publishing_service.py`
- `backend/app/api/publishing.py`
- `backend/app/config/settings.py`
- `backend/app/services/config_validation_service.py`
- `frontEnd/src/services/api.js`
- `frontEnd/src/components/Chat/PublishModal.jsx`
- `frontEnd/src/components/Chat/MessageBubble.jsx`
- `frontEnd/src/components/Publishing/PublishingDashboard.jsx`
- `PHASE_17_4_CONTENT_CALENDAR_QUEUE.md`

Status: implemented. Publishing jobs can now be explicitly approved and scheduled, displayed in the Publishing dashboard calendar, cancelled before publishing, published immediately, or processed through a manual due queue. Immediate DEV.to publishing remains unchanged.

## Upcoming: Phase 17.5 Publishing Analytics

Goal: track publishing volume, status, drafts, failures, and platform outcomes.

## Upcoming: Phase 17.6 Medium Publisher

Goal: add a second publishing adapter with the same approval-gated workflow.

## Upcoming: Phase 17.7 LinkedIn Assist/OAuth

Goal: add account connection and LinkedIn publishing once OAuth/account management is designed.

## Upcoming: Phase 17.8 Public Deployment

Goal: deploy the production-style Supabase-backed app with documented environment and readiness checks.

## Upcoming: Phase 16.10 Legacy Migration Scripts

Goal: provide explicit scripts to migrate local JSON/files into Supabase.

Likely work:

- Migrate evaluations JSON.
- Migrate feedback JSON.
- Migrate memory JSON.
- Migrate document metadata.
- Optional PDF re-indexing into pgvector.

## Paused Future Work

These remain valuable, but should wait until the production storage foundation is clearer:

- Evaluation and feedback dashboard.
- Advanced retrieval controls.
- Prompt and version management.
- Background jobs.
- Advanced export studio.
- Agentic research mode.
