# Phase 10.1: RAG Source Drawer + Upload UX Polish

## Problem Observed

The PDF source drawer was technically functional but could display noisy retrieved chunks with generated-report artifacts, image captions, reference fragments, Markdown image syntax, separators, and repeated whitespace.

PDF upload confirmations were also plain assistant text, which made successful indexing feel less polished than the rest of ProjectX AI Studio.

## Files Changed

- `backend/app/api/documents.py`
- `backend/app/services/rag_service.py`
- `backend/app/utils/source_context.py`
- `frontEnd/src/store/chatStore.js`
- `frontEnd/src/components/Chat/MessageBubble.jsx`
- `frontEnd/src/components/Chat/SourceDrawer.jsx`
- `NEXT_PHASES.md`

## Upload Card Improvement

The upload endpoint now returns additive metadata for indexed PDFs:

- `page_count`
- `chunk_count`
- `chunks_indexed`
- `ready`
- `message`

Existing fields such as `document_id`, `filename`, `pages`, `characters`, and `status` remain available for backward compatibility.

The frontend now renders successful uploads as a compact status card showing:

- PDF ready state
- filename
- page/chunk count when available
- ready status
- suggested next prompts

Failed files are still shown safely in the same upload status area.

## Source Drawer Improvement

The drawer layout now emphasizes:

- `PDF Source`
- clean truncated filename
- page and chunk metadata chips
- `Retrieved Context`
- readable context box
- copy displayed context button

Long content remains scrollable, and long filenames are truncated.

## Display-Only Source Cleaning

`backend/app/utils/source_context.py` adds `clean_source_context_for_display()`.

This is display-only cleanup. It does not mutate persisted chunks, embeddings, FAISS state, or retrieval input.

The cleaner:

- normalizes whitespace
- removes Markdown image syntax
- removes lines starting with `Image:` or `Figure:`
- removes standalone separators
- truncates before obvious references tails when enough useful content exists before them
- removes common source-list fragments
- limits display excerpts to a readable length
- falls back to raw text if cleanup becomes too aggressive

The drawer uses:

```text
display_text || cleaned raw text || raw text
```

Raw source text is still returned as `text` and `raw_text`.

## Tests Run

- Backend compile:

```bash
python -m compileall app
```

- Frontend/Docker validation:

```bash
docker compose build
docker compose up -d
```

Host `npm run build` may depend on Node/npm being available on the local PATH. Docker build remains the reliable validation path in this workspace.

## Manual Test Checklist

- Upload a PDF and verify the polished upload card appears.
- Confirm filename, page count, and chunk count appear when available.
- Ask `summarise the uploaded pdf in 10 bullet points`.
- Verify PDF source chips appear.
- Open the source drawer.
- Verify page/chunk metadata is visible.
- Verify retrieved context is readable and does not show obvious presentation/reference tails unless the chunk itself is a reference section.
- Copy displayed context.
- Ask `hi` and verify normal chat still works.
- Ask `What do you remember about me?` and verify memory still works.
- Generate a blog and verify web references still behave normally.
- Export a generated blog and verify export still works.

## Known Limitations

- Display cleanup is heuristic and intentionally conservative.
- Raw source evidence is preserved, but the drawer prioritizes readable excerpts.
- If a PDF genuinely contains a references section as the relevant chunk, some reference text may still appear.
- Suggested upload prompts are visual chips only; they are not clickable actions yet.

## Status

Phase 10.1 is complete as a UX refinement patch. Core RAG retrieval, persistence, source chips, memory, blog generation, evaluation, export, and Docker architecture remain unchanged.
