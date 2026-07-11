# Phase 3.2 Source UX Fix

## 1. Root Cause

Inline blog citations such as `[Source 2]` were rendered by the same frontend path as PDF RAG source chunks.

PDF sources can open `SourceDrawer` because they include `document_id`, `chunk_index`, page, filename, and retrievable chunk text. Blog/research citations often only point to web evidence with a title and URL. When no PDF chunk metadata existed, the frontend rendered disabled chips with a prohibited cursor and the tooltip `Source not available`.

## 2. Source Type Model

The `sources` payload now supports simple source types:

- `pdf_chunk`: uploaded PDF chunk with enough metadata to open `SourceDrawer`
- `web_reference`: blog/research reference with a trusted URL
- `unavailable`: citation label without backing metadata

Semantic memory is still excluded from `sources`.

## 3. PDF Source Behavior

PDF RAG sources include:

- `type: "pdf_chunk"`
- `label`
- `source_id`
- `chunk_id`
- `document_id`
- `filename`
- `page`
- `chunk_index`
- `snippet`

Frontend behavior:

- renders as a clickable source chip
- uses pointer cursor
- calls `getDocumentChunk(document_id, chunk_index)`
- opens `SourceDrawer`

## 4. Web Reference Behavior

Blog/research references include:

- `type: "web_reference"`
- `label`
- `title`
- `url`
- `source_index`

Frontend behavior:

- renders as a clickable citation badge/link
- uses pointer cursor
- opens the URL with `target="_blank"` and `rel="noopener noreferrer"`
- does not open `SourceDrawer`

## 5. Unavailable Citation Behavior

If inline markdown contains a citation label without matching source metadata, the frontend renders it as a neutral badge.

Behavior:

- no click handler
- default cursor
- no prohibited cursor
- no `Source not available` tooltip

## 6. Inline Citation Formatting

Backend markdown polish and frontend render sanitization normalize citation-like text:

- `Source 2` -> `[Source 2]`
- `Source 9Source 10` -> `[Source 9, Source 10]`
- `Source 15 Source 17` -> `[Source 15, Source 17]`
- already bracketed citations are preserved
- fenced code blocks are skipped

This is conservative and does not create fake URLs or references.

The markdown renderer also understands grouped citations such as `[Source 6, Source 10]` and renders each source as its own inline badge/link.

## 7. Duplicate Source List Handling

Blog/research web references are passed through the structured `sources` payload for inline citation linking, but they are not rendered as a second visible source list below the assistant message.

User-facing blog output should contain one clean `## References` section. Plain duplicate mapping blocks such as `Source 1 - Title` after References are removed during markdown polish when they do not include URLs.

## 8. Memory Priority Fix

Semantic memory is treated as a default preference only. Current user instructions now explicitly override memory in:

- conversational prompts
- refinement prompts
- document RAG style context
- blog router/orchestrator prompts
- blog worker prompts
- image decision prompts

The blog planner also detects explicit current-request constraints such as:

- short, brief, concise
- detailed, comprehensive, long-form
- bullet points
- table
- consulting-style

When a request explicitly asks for short/brief/concise output, the generated plan is clamped to 2-3 compact sections even if memory says the user usually prefers detailed blogs.

## 9. Files Changed

- `backend/app/agents/blog_agent.py`
- `backend/app/api/routes/chat.py`
- `backend/app/services/rag_service.py`
- `backend/app/services/memory_store.py`
- `backend/app/schemas/chat.py`
- `backend/app/utils/text_cleanup.py`
- `frontEnd/src/components/Chat/MessageBubble.jsx`
- `frontEnd/src/pages/Home.jsx`
- `frontEnd/src/utils/markdown.js`
- `PROJECT_AUDIT.md`
- `NEXT_PHASES.md`
- `PHASE_3_2_SOURCE_UX_FIX.md`

## 10. Manual Test Checklist

Blog/research source UX:

- Ask: `Write a short consulting-style blog about AI in healthcare.`
- Verify output is short, consulting-style, and not expanded into a detailed long-form blog by memory.
- Verify no `Source 6Source 10` or similar adjacent citation text appears.
- Verify there is only one visible References section and no duplicate bottom web-source list.
- Ask: `Write a detailed consulting-style blog about AI in healthcare.`
- Hover over inline source badges.
- Verify no prohibited/cross cursor appears.
- Verify no `Source not available` tooltip appears for normal references.
- If a URL exists, verify click opens the URL in a new tab.
- If a URL does not exist, verify the citation is neutral and non-clickable.
- Verify adjacent citations do not render as `Source 9Source 10`.

PDF RAG source UX:

- Upload a PDF.
- Ask: `Summarize this PDF in 5 bullet points.`
- Verify PDF source chips appear.
- Click a source chip.
- Verify `SourceDrawer` opens with filename, page, chunk index, and chunk text.

Memory separation:

- Ask: `What do you remember about my writing style?`
- Verify the answer appears as normal assistant text.
- Verify memory is not shown as a PDF or web source chip.

## 11. Known Limitations

- Blog citation numbering still depends on the model using the provided `[Source N]` labels correctly.
- Web references open the original URL but do not show an in-app source drawer preview.
- Unavailable citations are intentionally neutral; they do not prove that a citation was grounded.
- The frontend build was not run in this shell because Node/npm were not available.

## 12. Phase 4 Readiness

Phase 3.2 is complete and the app is ready for Phase 4 LangSmith observability.

Recommended Phase 4 traces should include:

- typed source payloads
- document retrieval source mapping
- blog research evidence mapping
- missing/unavailable citation counts
- final markdown citation cleanup
