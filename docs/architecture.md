# ProjectX Architecture

ProjectX AI Studio is a full-stack AI content and research workspace with local fallback and Supabase-backed production-style persistence. It combines a streaming React chat frontend with a FastAPI backend that handles Supabase Auth/JWT verification, user-scoped persistence, PDF RAG, semantic memory, LangGraph blog generation, image-assisted Markdown, observability, evaluation, feedback, auto-revision, and export.

## System Overview

```mermaid
flowchart TD
    U[User] --> UI[React + Vite + Zustand]
    UI --> AUTH[Supabase Auth Google OAuth]
    UI -->|Bearer JWT| API[FastAPI API]
    API --> VERIFY[JWT Verification + Current User]
    VERIFY --> CHAT[Chat/SSE Pipeline]
    CHAT --> ROUTER[Intent Routing]
    ROUTER --> CONV[Conversation]
    ROUTER --> RAG[PDF RAG]
    ROUTER --> REFINE[Refinement]
    ROUTER --> BLOG[LangGraph Blog/Research Agent]
    CHAT --> EVAL[Evaluation + Auto-Revision]
    CHAT --> FEEDBACK[Human Feedback]
    API --> EXPORT[Branded Export Service]
    API --> REWRITE[Publishing Rewrite Pack]
    API --> PUBLISH[Approval-Gated Publishing]

    API --> PG[(Supabase Postgres)]
    PG --> TABLES[profiles conversations messages documents chunks memories evaluations feedback exports images]
    API --> STORAGE[(Supabase Storage)]
    STORAGE --> BUCKETS[uploads exports images]
    RAG --> PGVECTOR[pgvector document_chunks]
    CHAT --> MEMVECTOR[pgvector semantic_memories]
    API --> LOCAL[Local fallback JSON files FAISS filesystem]
    CHAT --> TRACE[LangSmith Tracing]
```

## Frontend Architecture

The frontend lives under `frontEnd/src`.

Key responsibilities:

- `services/api.js` owns REST/SSE calls and reads `VITE_API_BASE_URL`.
- `store/chatStore.js` owns persisted chat state through Zustand.
- `components/Composer/PromptComposer.jsx` handles prompts and PDF uploads.
- `components/Chat/MessageBubble.jsx` renders Markdown, source badges, web references, and export controls.
- `components/Chat/SourceDrawer.jsx` displays retrieved PDF chunk text.
- `components/Sidebar/*` and `components/Header/*` provide the polished ProjectX AI Studio shell.

Frontend state keeps the active chat session responsive while authenticated Supabase mode loads and persists conversations/messages through the backend. Local browser persistence remains useful for fallback/demo mode and for UI continuity during streaming.

## Backend Architecture

The backend lives under `backend/app`.

Key areas:

- `main.py`: FastAPI app, CORS, static image mount, startup initialization.
- `api/routes/chat.py`: chat JSON/SSE endpoints, intent routing, memory command handling, RAG/blog/refinement dispatch.
- `api/documents.py`: PDF upload and chunk lookup endpoints.
- `api/exports.py`: export creation and download endpoints.
- `services/conversation_service.py`: user-scoped conversations and messages in Supabase.
- `services/document_store.py`: local PDF metadata, chunks, and document FAISS fallback.
- `services/document_persistence_service.py`: Supabase document metadata/upload storage.
- `services/document_chunk_service.py`: Supabase `document_chunks` persistence and pgvector retrieval.
- `services/rag_service.py`: PDF context retrieval and grounded answer generation.
- `services/memory_store.py`: local memory fallback and Supabase semantic memory mode.
- `services/evaluation_service.py`: optional LLM evaluation with Supabase/local persistence.
- `services/feedback_service.py`: human feedback persistence.
- `services/export_service.py`: Markdown/PDF/DOCX conversion and export records.
- `services/export_persistence_service.py`: Supabase export object/metadata persistence.
- `services/image_persistence_service.py`: Supabase generated image object/metadata persistence.
- `services/rewrite_service.py`: platform-specific rewrite packs for generated content.
- `services/publishing_service.py`: approval-gated publishing jobs/events.
- `services/publishers/devto_publisher.py`: DEV.to / Forem publisher adapter.
- `services/config_validation_service.py`: startup validation and readiness checks.
- `agents/blog_agent.py`: LangGraph blog/research/image workflow.
- `utils/observability.py`: LangSmith-safe tracing helpers.
- `utils/text_cleanup.py`: generated-output cleanup and Markdown polish.

## End-to-End Request Flow

```mermaid
sequenceDiagram
    participant User
    participant FE as React/Zustand
    participant API as FastAPI Chat Route
    participant Mem as Semantic Memory
    participant Rag as PDF RAG
    participant Blog as LangGraph Blog Agent
    participant Eval as Evaluator

    User->>FE: Send prompt
    FE->>FE: Create user message and assistant placeholder
    FE->>API: POST /api/chat/stream
    API->>API: Generate request_id
    API->>API: Detect memory/profile commands
    API->>Mem: Retrieve relevant memories
    API->>API: Resolve intent
    API-->>FE: metadata event
    alt PDF request
        API->>Rag: Retrieve PDF chunks and generate answer
        Rag-->>API: Answer + pdf_chunk sources
    else Refinement
        API->>API: Refine latest generated assistant content
    else Blog generation
        API->>Blog: Invoke graph
        Blog-->>API: Final Markdown + web_reference sources
    else Conversation
        API->>API: Generate direct conversational response
    end
    API-->>FE: token event
    API-->>FE: sources event when available
    API-->>FE: done event
    API->>Eval: Evaluate eligible output in background
```

## Intent Routing

The chat route classifies messages into:

- `casual_chat`
- `clarification_or_planning`
- `generate_content`
- `edit_or_refine_content`
- `document_qa_or_generation`
- `identity_question`

Routing uses keyword guards plus an LLM classifier. Memory commands and local user profile questions are handled before normal generation paths.

## LangGraph Blog Agent

```mermaid
flowchart TD
    START([START]) --> ROUTER[Router]
    ROUTER -->|needs research| RESEARCH[Research Node]
    ROUTER -->|closed book| ORCH[Orchestrator]
    RESEARCH --> ORCH
    ORCH --> FANOUT[Fan out section tasks]
    FANOUT --> W1[Worker 1]
    FANOUT --> W2[Worker 2]
    FANOUT --> WN[Worker N]
    W1 --> REDUCER[Reducer Subgraph]
    W2 --> REDUCER
    WN --> REDUCER
    REDUCER --> MERGE[Merge Markdown]
    MERGE --> DECIDE[Decide Images]
    DECIDE --> IMAGE[Generate and Place Images]
    IMAGE --> END([END])
```

Important design rules:

- Current user instructions override semantic memory.
- Memory is style/personalization context only.
- Web research sources are returned as `web_reference` metadata.
- Generated image failures are logged and omitted from final Markdown.
- Final output is cleaned for mojibake, provider errors, duplicate source sections, generic source placeholders, and placeholder reference language.

## PDF RAG System

```mermaid
flowchart LR
    PDF[Uploaded PDF] --> SAVE[Save to storage/uploads]
    SAVE --> EXTRACT[PyMuPDF Text Extraction]
    EXTRACT --> CHUNK[Page-aware Chunking]
    CHUNK --> EMBED[OpenAI Embeddings]
    EMBED --> FAISS[FAISS Index]
    CHUNK --> JSON[documents.json]
    FAISS --> IDX[faiss.index + chunk_map.json]
    QUERY[User PDF Question] --> RETRIEVE[Retrieve Relevant Chunks]
    RETRIEVE --> ANSWER[Grounded Answer]
    ANSWER --> SOURCES[pdf_chunk Sources]
    SOURCES --> DRAWER[Source Drawer]
```

Document persistence layout:

```text
backend/storage/
  uploads/
  documents/documents.json
  indexes/faiss.index
  indexes/chunk_map.json
```

On startup, the document store loads metadata and FAISS. If the FAISS files are missing or inconsistent, the index is rebuilt from persisted chunks.

## Semantic Memory Architecture

```mermaid
flowchart TD
    CMD[Remember/List/Forget Command] --> STORE[Memory Store]
    STORE --> MEMJSON[memories.json]
    STORE --> MEMFAISS[memory_faiss.index]
    NORMAL[Normal Prompt] --> SEARCH[Search Relevant Memories]
    SEARCH --> CONTEXT[Memory Context]
    CONTEXT --> PROMPT[Prompt Injection]
    PDF[PDF RAG Context] --> ANSWER[Answer Generation]
    CONTEXT -. style only .-> ANSWER
```

Memory is deliberately separate from PDF RAG:

- It uses a separate FAISS index.
- It is never used as source evidence.
- It is never shown as a source chip.
- It cannot override explicit user instructions.

Storage layout:

```text
backend/storage/memory/
  memories.json
  memory_faiss.index
  memory_map.json
```

## Observability

LangSmith tracing is optional and controlled by environment variables. Trace names use the `projectx.*` namespace.

Examples:

- `projectx.chat.stream`
- `projectx.intent.resolve`
- `projectx.memory.search`
- `projectx.rag.retrieve`
- `projectx.rag.answer`
- `projectx.blog.router`
- `projectx.blog.research`
- `projectx.blog.orchestrator`
- `projectx.blog.worker`
- `projectx.blog.reducer`
- `projectx.blog.generate_images`
- `projectx.evaluate.output`
- `projectx.export.create`

Trace metadata avoids full uploaded documents, full memory text, API keys, and full generated blogs.

## Evaluation Layer

The evaluator is optional and non-blocking. It evaluates:

- Blog/research generation.
- PDF RAG answers.
- Refinement outputs.

It skips:

- Casual chat.
- Greetings.
- Memory confirmations.
- Very short utility responses.

Scores cover instruction following, grounding, structure, citation quality, completeness, conciseness, and overall quality. Results are saved under:

```text
backend/storage/evaluations/evaluations.json
```

## Export System

```mermaid
flowchart LR
    MSG[Assistant Markdown] --> API[POST /api/exports]
    API --> CLEAN[Clean Export Copy]
    CLEAN --> MD[Markdown File]
    CLEAN --> PDF[PDF via ReportLab]
    CLEAN --> DOCX[DOCX via python-docx]
    MD --> REC[export_records.json]
    PDF --> REC
    DOCX --> REC
    REC --> DL[GET /api/exports/id/download]
```

Exports are saved under:

```text
backend/storage/exports/
  markdown/
  pdf/
  docx/
  export_records.json
```

Downloads are resolved by export ID, not direct user file paths.

## Docker Architecture

```mermaid
flowchart TD
    BROWSER[Browser] --> FE[projectx-frontend :5173]
    BROWSER --> API[projectx-backend :8000]
    FE --> API
    API --> STORAGE[backend/storage bind mount]
    API --> IMAGES[backend/images bind mount]
```

Docker Compose services:

- `backend`: FastAPI/Uvicorn on port `8000`.
- `frontend`: Vite dev server on port `5173`.

The browser-facing API URL is `http://localhost:8000`, not `http://backend:8000`.

## Design Tradeoffs

- Local JSON and FAISS files are easy to inspect and explain, but not suitable for multi-user production scale.
- The frontend persists chat state in localStorage, while backend document/memory state is global local storage.
- The evaluator is non-blocking to avoid harming user experience.
- ReportLab and python-docx are reliable for exports, but not full Markdown publishing engines.
- Docker uses Vite dev server for local Compose simplicity. A production deployment should serve a built frontend with nginx or an equivalent static server.

## Future Production Migration

Likely next architecture steps:

- Move documents, memory, evaluations, exports, and chat history to a database.
- Use Postgres/pgvector or Qdrant for vector persistence.
- Add authentication and per-user storage boundaries.
- Add a production frontend build served through nginx.
- Add export templates and stronger document rendering.
- Add human feedback and auto-revision loops.
- Add CI checks for prompts, RAG retrieval, and evaluator regressions.
