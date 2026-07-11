# Phase 10.3: RAG Source Deduplication and Boundary Cleanup

## Issue Observed

PDF RAG source chips sometimes showed duplicate or near-duplicate chunks, such as `Source 1` and `Source 2` opening nearly identical drawer content. Some drawer excerpts also began or ended abruptly in the middle of words or sentences, for example `ing, smart grids...` or `lar AI Models: Develop AI solutions...`.

## Root Cause

The RAG pipeline was returning retrieved FAISS chunks directly as sources. Existing duplicate filtering only removed the same `(document_id, chunk_index)` pair. Because PDFs were split by fixed character windows with overlap, adjacent chunks could contain repeated text and both could be returned by vector search.

The source drawer also displayed the retrieved chunk itself or a simple cleaned excerpt. If the persisted chunk began at a fixed character boundary, the displayed evidence could start mid-word or mid-sentence.

## What Changed

- Added backend source deduplication before source payloads are returned to the frontend.
- Added exact and near-duplicate detection using normalized text, token overlap, and `difflib.SequenceMatcher`.
- Kept original FAISS retrieval ranking, then filtered duplicate sources while preserving order.
- Limited returned source chips to unique sources instead of showing overlapping duplicates.
- Improved display-only source excerpts using neighboring chunk context where available.
- Added repeated sentence/paragraph cleanup inside the drawer excerpt.
- Improved start/end boundary repair so excerpts prefer sentence, paragraph, bullet, or heading boundaries.
- Improved chunking for newly uploaded PDFs by preserving line breaks, using natural separators, and reducing overlap from `200` to `120` characters.

## Source Deduplication Strategy

The backend now compares candidate sources before formatting `[Source N]` labels:

- Normalize text by lowercasing, collapsing whitespace, and removing punctuation.
- Drop exact normalized duplicates.
- Drop near duplicates when similarity is high.
- Apply a slightly lower threshold for adjacent chunks from the same document and page.
- Keep the first/highest-ranked retrieved source.
- Use the deduped source list for both LLM context and frontend source chips so labels stay aligned.

## Display Text Strategy

`display_text` remains display-only. It is not used for embeddings, retrieval ranking, or persisted chunk mutation.

When possible, the drawer excerpt is built from:

- the tail of previous chunk context,
- the retrieved chunk,
- the head of next chunk context.

The display cleaner then:

- removes obvious presentation artifacts,
- trims before reference-list tails,
- removes repeated paragraphs/sentences caused by overlap,
- repairs broken starts like `lar AI Models:`,
- trims broken endings at sentence boundaries,
- falls back to less aggressive text if cleanup becomes too short.

## Old vs New PDFs

- Source deduplication applies immediately to old and new documents.
- Display boundary repair applies immediately to old and new documents.
- Improved chunk boundaries apply only to newly uploaded PDFs.
- Existing persisted chunks are not modified and FAISS indexes are not rebuilt automatically.
- To fully benefit from improved chunking, re-upload or re-index the PDF if a re-index feature is later added.

## Files Changed

- `backend/app/services/rag_service.py`
- `backend/app/services/pdf_loader.py`
- `backend/app/utils/source_context.py`
- `backend/app/api/documents.py`
- `frontEnd/src/components/Chat/SourceDrawer.jsx`
- `NEXT_PHASES.md`

## Tests Run

- `cd backend && .\.venv\Scripts\python.exe -m compileall app`
- Backend utility examples for:
  - `lar AI Models:` start repair,
  - `tion...` start repair,
  - mid-sentence ending trim,
  - repeated segment removal.
- Backend source dedupe smoke test with exact/near duplicate chunks and one distinct chunk.

## Manual Test Checklist

- Use an existing PDF and ask: `summarise the uploaded pdf in 10 bullet points`.
- Confirm source chips no longer show obvious duplicate pairs.
- Open several source chips and confirm drawer excerpts do not start with fragments like `ing,`, `tion`, or `lar AI Models`.
- Confirm drawer excerpts do not contain repeated paragraphs from overlapping chunks.
- Upload a fresh PDF and confirm future chunking produces cleaner sources.
- Confirm PDF RAG answers still cite source chips.
- Confirm source drawer metadata still shows filename, page, and chunk.
- Confirm normal chat, memory, blog generation, export, and Docker still work.

## Known Limitations

- Existing persisted chunks may still contain old fixed-boundary text, so display repair is heuristic.
- Near-duplicate detection is conservative and may keep similar but distinct sources.
- The system does not automatically rebuild or re-chunk existing PDFs.
- Display excerpts are cleaned for readability but remain excerpts, not summaries.

## Phase Status

Phase 10.3 is complete as a source-quality refinement. Phase 11 remains Evaluation Score Badge / Quality UI.
