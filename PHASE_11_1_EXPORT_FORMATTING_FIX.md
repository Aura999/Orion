# Phase 11.1: Export Formatting Fix

## Issue Observed

PDF and DOCX exports had two visible formatting problems:

- The export title could appear once as the document title and then repeat as the first body paragraph.
- Numbered Markdown lists such as `1. A`, `1. B`, `1. C` rendered in exported PDF/DOCX as repeated `1` items instead of sequential numbering.

## Root Cause

The export service resolved a document title from the frontend-supplied title or first content line, then rendered the full cleaned Markdown body unchanged. When the first body line matched the resolved title, the PDF/DOCX showed duplicate title text.

For ordered lists, the export Markdown parser treated each ordered item as a generic numbered item and delegated numbering to PDF/DOCX rendering. In practice, this produced repeated `1` labels in PDF output for common Markdown that intentionally uses repeated `1.` markers.

## Title/Body Deduplication Approach

The export service now separates:

- `resolved_title`: the visible document title/header.
- `body`: the export body rendered under that title.

For PDF and DOCX exports only, the body is preprocessed to remove the first meaningful line when it exactly or near-matches the resolved title.

Comparison is conservative:

- lowercases text,
- strips Markdown heading/bold/code markers,
- strips trailing punctuation,
- collapses whitespace,
- removes only if normalized text matches or has high similarity.

This handles both plain first-line titles and Markdown headings such as `# AI in Urban India`.

List items are not treated as export titles. If content begins directly with `1. Alpha`, the title falls back to `ProjectX Export` instead of dropping the first list item.

## Ordered List Normalization

The export service now normalizes ordered lists before PDF/DOCX rendering.

Example:

```markdown
1. Alpha
1. Beta
1. Gamma
```

becomes:

```markdown
1. Alpha
2. Beta
3. Gamma
```

The normalizer:

- supports `1.` and `1)` markers,
- tracks indentation levels,
- preserves top-level counters across explanatory paragraphs between numbered section headings,
- resets numbering only at strong section boundaries such as Markdown headings or horizontal rules,
- preserves bullet lists,
- does not alter source citations such as `[Source 1, 5]`.

PDF and DOCX ordered list items are rendered with explicit text such as `2. Common Security Threats and Attacks`, which avoids renderer-specific numbering bugs.

## Markdown Export Behavior

Markdown export remains conservative. It preserves the original cleaned assistant content and only adds the existing metadata header. The title/body deduplication is applied to PDF and DOCX rendering, where a separate visible title is inserted.

## Files Changed

- `backend/app/services/export_service.py`
- `NEXT_PHASES.md`
- `PHASE_11_1_EXPORT_FORMATTING_FIX.md`

## Tests Run

- Export preprocessing examples for:
  - duplicate plain first line,
  - duplicate Markdown heading,
  - non-duplicate first paragraph,
  - repeated ordered list markers,
  - source citation preservation.
- `cd backend && .\.venv\Scripts\python.exe -m compileall app`
- Generated sample PDF, DOCX, and Markdown exports through `export_service`.
- Extracted generated PDF text with PyMuPDF and DOCX text with `python-docx` to verify:
  - title appears once,
  - numbering is sequential,
  - source citation `[Source 1, 5]` is preserved.
- Re-tested the paragraph-between-numbered-headings pattern:
  - `1. Fundamental...`
  - paragraph
  - `1. Common...`
  - paragraph
  - `1. Cryptographic...`
  and confirmed PDF/DOCX export text becomes `1`, `2`, `3`.

## Known Limitations

- PDF/DOCX formatting remains practical and clean, not publication-grade.
- Nested ordered lists are handled by indentation counters, but complex Markdown nesting may still be basic.
- Markdown export intentionally preserves content rather than removing title-like body lines.

## Phase Status

Phase 11.1 is complete as an export fidelity patch. Phase 12 remains Export Polish / Branded Templates.
