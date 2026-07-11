# Phase 4 LangSmith Observability

## 1. What Was Implemented

ProjectX now has optional LangSmith observability for backend execution.

Tracing covers:

- chat request lifecycle
- intent routing
- semantic memory commands and retrieval
- PDF document upload, indexing, FAISS rebuild, and search
- RAG retrieval and answer generation
- LangGraph blog generation
- research, orchestration, worker, reducer, image decision, image generation, and output cleanup nodes
- major fallback/error paths

The app still runs normally when LangSmith is not configured.

## 2. Required Environment Variables

Add these to `backend/.env` to enable LangSmith:

```env
LANGCHAIN_TRACING_V2=true
LANGCHAIN_API_KEY=your_langsmith_api_key_here
LANGCHAIN_PROJECT=projectx-ai-content-studio
LANGCHAIN_ENDPOINT=https://api.smith.langchain.com
```

Provider keys remain separate:

```env
OPENAI_API_KEY=your_openai_api_key_here
TAVILY_API_KEY=your_tavily_api_key_here
GOOGLE_API_KEY=your_google_api_key_here
```

`backend/.env.example` documents these values.

## 3. How To Enable Or Disable Tracing

Enable:

- set `LANGCHAIN_TRACING_V2=true`
- set `LANGCHAIN_API_KEY`
- optionally set `LANGCHAIN_PROJECT`

Disable:

- unset `LANGCHAIN_TRACING_V2`
- or set `LANGCHAIN_TRACING_V2=false`
- or omit `LANGCHAIN_API_KEY`

The helper in `backend/app/utils/observability.py` checks configuration before tracing. Missing LangSmith credentials do not crash the backend.

## 4. Traced Flows

Chat:

- `projectx.chat.stream`
- `projectx.chat.non_stream`
- `projectx.chat.conversational`
- `projectx.chat.refine`
- `projectx.intent.resolve`

Memory:

- `projectx.memory.command`
- `projectx.memory.retrieve`
- `projectx.memory.add`
- `projectx.memory.list`
- `projectx.memory.search`
- `projectx.memory.forget`
- `projectx.memory.rebuild_index`

Document/RAG:

- `projectx.documents.upload_batch`
- `projectx.documents.upload`
- `projectx.documents.index`
- `projectx.documents.search`
- `projectx.documents.rebuild_index`
- `projectx.rag.retrieve`
- `projectx.rag.answer`

Blog agent:

- `projectx.blog.generate`
- `projectx.blog.langgraph`
- `projectx.blog.router`
- `projectx.blog.research`
- `projectx.blog.orchestrator`
- `projectx.blog.worker`
- `projectx.blog.reducer`
- `projectx.blog.decide_images`
- `projectx.blog.generate_images`
- `projectx.blog.cleanup_output`

## 5. Metadata Captured

Chat metadata:

- `request_id`
- `intent`
- `route_type`
- `streaming`
- `has_document_ids`
- `document_count`
- output length and source count

RAG/document metadata:

- selected document ID count
- retrieved chunk count
- top page numbers
- filenames
- answer length
- indexed chunk count
- FAISS rebuild counts

Memory metadata:

- memory count
- retrieved memory count
- categories
- command type
- memory IDs where useful

Blog metadata:

- route mode
- research source count
- task/worker count
- section output length
- merged/final output length
- image count requested/generated
- image failure count

## 6. Privacy And Safety Rules

Trace metadata avoids:

- API keys
- full uploaded PDF text
- full source chunks
- full semantic memory text
- full generated blogs
- raw provider stack traces in user-facing responses

Counts, IDs, filenames, page numbers, categories, and lengths are used instead.

## 7. Request ID

Each chat request gets a UUID-style `request_id`.

The request ID is:

- written to backend logs
- attached to LangSmith trace metadata
- included in JSON responses
- included in SSE `metadata` events
- stored by the frontend chat store when present

## 8. Manual Test Checklist

Setup:

- Add `LANGCHAIN_API_KEY` to `backend/.env`.
- Set `LANGCHAIN_TRACING_V2=true`.
- Set `LANGCHAIN_PROJECT=projectx-ai-content-studio`.
- Start backend.

Chat:

- Send a normal conversational message.
- Verify a `projectx.chat.stream` or `projectx.chat.non_stream` trace appears in LangSmith.

Memory:

- Ask: `Remember that I prefer concise executive summaries.`
- Ask: `What do you remember about my writing style?`
- Verify memory command/list/search traces appear.

Blog:

- Ask: `Write a short consulting-style blog about AI in rural India.`
- Verify blog generation trace appears.
- Verify router/research/orchestrator/worker/reducer/image nodes are visible or traceable.

PDF RAG:

- Upload PDF.
- Ask a factual PDF question.
- Verify document upload/index, RAG retrieval, and RAG answer traces appear.
- Verify PDF source chips still open `SourceDrawer`.

Error path:

- Trigger a harmless stale-document or missing-document case if easy.
- Verify the error is logged/traced safely.

## 9. Known Limitations

- LangSmith traces require outbound network access and a valid API key.
- Streaming chat still emits long blog output as one token event after LangGraph completes.
- Native LangGraph/LangChain tracing can add low-level model spans in addition to the explicit ProjectX spans.
- There is no evaluator or scoring layer yet.
- No user/project/auth scope is attached beyond the current `default_user` memory model.

## 10. Phase 5 Readiness

The app is ready for Phase 5 evaluation and quality scoring.

Recommended next traces to use as eval inputs:

- intent decisions
- retrieved PDF chunk counts and pages
- memory retrieval counts
- blog research source counts
- final output lengths
- image failure counts
