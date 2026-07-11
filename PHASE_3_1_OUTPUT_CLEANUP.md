# Phase 3.1 Output Quality Cleanup

## 1. What Was Fixed

This phase cleans visible generated output before Phase 4 observability.

Fixes:

- common corrupted encoding sequences in generated text
- raw image-generation provider errors leaking into final markdown
- generic source placeholders such as `(Source)` or `Source.`
- dangling image placeholders
- noisy blank lines and simple markdown spacing issues
- last-resort frontend hiding of known internal image/error blocks

No core architecture changes were made.

## 2. Encoding Cleanup Strategy

Added `backend/app/utils/text_cleanup.py`.

The cleanup utility:

- normalizes generated text with Unicode NFC
- maps common mojibake and smart punctuation to readable ASCII
- removes replacement characters
- preserves fenced code blocks where possible
- avoids modifying persisted PDF chunk text

Examples handled:

- `AI�99s` -> `AI's`
- `�91flow�92` -> `"flow"`
- `K�936` -> `K-6`
- `�94` -> `-`
- `�` -> removed

Applied to generated/displayed output only:

- conversational/refinement responses
- RAG answers
- blog worker output
- final blog markdown

## 3. Image Failure Handling Strategy

`backend/app/agents/blog_agent.py` no longer inserts raw image API errors into final markdown.

Behavior:

- failed image generation logs a server-side warning
- the failed image placeholder is removed from the markdown
- the blog generation continues
- stack traces, provider names, and `500 INTERNAL` messages are not exposed to users

Valid generated images still render normally as markdown images.

## 4. Citation Rendering Strategy

Research evidence is passed to blog workers with explicit labels:

```text
[Source 1] Title | URL | date
```

Workers are instructed to cite real evidence as `[Source N]` and avoid generic placeholders.

Final blog markdown appends a `## References` section only when evidence URLs are available. It does not create fake references when evidence is missing.

PDF RAG source chips are unchanged.

## 5. Markdown Polish Strategy

Final blog markdown is polished conservatively:

- remove raw provider error blocks
- remove empty image markdown
- remove leftover `[[IMAGE_N]]` placeholders
- remove generic source placeholders
- collapse excessive blank lines
- keep valid code fences and valid image markdown

The frontend also includes a minimal defensive render guard that hides known raw image/internal error blocks if one ever reaches the UI.

## 6. Files Changed

- `backend/app/utils/text_cleanup.py`
- `backend/app/utils/__init__.py`
- `backend/app/agents/blog_agent.py`
- `backend/app/api/routes/chat.py`
- `backend/app/services/rag_service.py`
- `frontEnd/src/utils/markdown.js`
- `frontEnd/src/components/Chat/MessageBubble.jsx`
- `PROJECT_AUDIT.md`
- `NEXT_PHASES.md`
- `PHASE_3_1_OUTPUT_CLEANUP.md`

## 7. Manual Test Checklist

- Ask the app to write a blog about AI in education.
- Verify no corrupted characters like `�` appear.
- Verify smart quotes/dashes are readable.
- Verify no raw image provider error appears in final markdown.
- Verify if image generation fails, output stays clean.
- Verify generic `(Source)` placeholders are removed or replaced with meaningful references.
- Upload a PDF.
- Ask a PDF question.
- Verify PDF source chips still work.
- Verify source drawer still works.
- Verify memory still influences blog generation.
- Verify memory does not appear as source chip.

## 8. Known Limitations

- Cleanup is pragmatic, not a full encoding-repair engine.
- Streaming token cleanup may not catch every corruption if a mojibake sequence is split across chunks.
- Citation mapping depends on the model following `[Source N]` instructions.
- The References section lists available research evidence; it does not prove every inline claim is perfectly cited.
- Frontend guardrails are intentionally minimal and not a replacement for backend cleanup.

## 9. Phase 4 Readiness

The app is ready for Phase 4 LangSmith observability.

Recommended Phase 4 traces:

- intent classification
- memory retrieval
- document retrieval
- blog graph nodes
- image decision and image generation failures
- final markdown cleanup step
