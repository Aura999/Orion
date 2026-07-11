# Phase 6: Export System

## 1. What Was Implemented

Phase 6 adds a local export system for generated long-form ProjectX outputs.

Supported formats:

- Markdown (`.md`)
- PDF (`.pdf`)
- Word document (`.docx`)

The implementation is intentionally local-first and does not require a database, authentication, paid export service, or frontend redesign.

## 2. Export Formats Supported

- Markdown export preserves the generated Markdown content with a small metadata header.
- PDF export renders common Markdown into a readable document using ReportLab.
- DOCX export converts common Markdown into a Word document using `python-docx`.

Export is designed for blogs, reports, and refined long-form assistant outputs. It is not shown for short casual chat messages.

## 3. Backend Storage Layout

```text
backend/storage/exports/
  markdown/
    <export_id>.md
  pdf/
    <export_id>.pdf
  docx/
    <export_id>.docx
  export_records.json
```

`export_records.json` stores safe metadata for each export:

- `export_id`
- `format`
- `filename`
- `file_path`
- `title`
- `created_at`
- `content_length`
- `source_message_id`
- `route_type`
- `status`
- `error`

Downloads are resolved by `export_id`, not by arbitrary user-provided paths.

## 4. Export API Endpoints

### `POST /api/exports`

Creates an export file.

Request:

```json
{
  "content": "# Blog title\n\nMarkdown content...",
  "format": "pdf",
  "title": "Optional title",
  "metadata": {
    "message_id": "...",
    "route_type": "blog",
    "conversation_title": "..."
  }
}
```

Response:

```json
{
  "export_id": "exp_...",
  "format": "pdf",
  "filename": "blog_title_20260707_2315.pdf",
  "download_url": "/api/exports/exp_.../download",
  "created_at": "..."
}
```

### `GET /api/exports/{export_id}/download`

Returns the export as an attachment with the correct media type.

### `GET /api/exports`

Returns recent export records for debugging.

## 5. Frontend Export UI Behavior

`MessageBubble.jsx` shows compact export controls only when:

- the message is an assistant message,
- the message is not an error,
- the message is not still streaming,
- and the message is either longer than 800 characters or has a generation/refinement intent.

The UI sends the assistant Markdown to the backend, then triggers the returned download URL.

## 6. Markdown Export Behavior

Markdown export:

- preserves headings,
- preserves bullets and numbered lists,
- preserves tables,
- preserves inline citations and references,
- preserves Markdown image links,
- adds a small metadata header.

The original chat message is not mutated; cleanup is applied only to the exported copy.

The main generation/refinement pipeline also removes low-quality placeholder reference language before content reaches the frontend. Export cleanup is a backup pass so downloaded files do not preserve phrases such as `Full reference list available upon request` or `References omitted for brevity`.

## 7. PDF Export Behavior

PDF export uses ReportLab and supports:

- title,
- headings,
- paragraphs,
- bullet lists,
- numbered lists,
- simple tables,
- references,
- image Markdown as readable captions.

This is a reliable demo-grade PDF export, not a publication-grade layout engine.

## 8. DOCX Export Behavior

DOCX export uses `python-docx` and supports:

- title,
- headings,
- paragraphs,
- bullet lists,
- numbered lists,
- simple tables,
- references,
- image Markdown as readable captions.

The converter intentionally handles common Markdown only.

## 9. Filename Strategy

The backend:

- infers a title from the request title or first Markdown H1,
- sanitizes the title before using it in a download filename,
- appends a UTC timestamp,
- stores the actual file as `<export_id>.<ext>`.

Example download filenames:

- `ai_in_rural_india_20260707_2315.pdf`
- `projectx_export_20260707_2315.docx`
- `ai_healthcare_report_20260707_2315.md`

## 10. Error Handling

- Empty content is rejected.
- Unsupported formats are rejected.
- Oversized content is rejected.
- Missing export files return `404`.
- File downloads are checked against the export storage directory.
- Export failures return safe messages to the frontend.
- Full exported content is not logged.
- Export operations are not evaluated by the Phase 5 evaluator.

## 11. Manual Test Checklist

### A. Markdown Export

- Generate a blog.
- Click Export -> Markdown.
- Verify `.md` downloads.
- Open file.
- Verify headings, citations, references, and image links are preserved.

### B. PDF Export

- Generate a blog.
- Click Export -> PDF.
- Verify `.pdf` downloads.
- Open file.
- Verify readable formatting, headings, bullets, tables, and references.

### C. DOCX Export

- Generate a blog.
- Click Export -> DOCX.
- Verify `.docx` downloads.
- Open in Word or LibreOffice.
- Verify headings, paragraphs, bullets, numbered lists, tables, and references.

### D. Refined Content Export

- Refine a blog.
- Export refined output.
- Verify exported file contains the refined version, not the original.
- Verify placeholder reference lines such as `Full reference list available upon request` do not appear.

### E. Short Chat Skip

- Send `hi`.
- Verify no export button appears.

### F. PDF RAG Answer

- Ask a PDF question.
- If answer is short, export button should not appear.
- If answer is long, export may appear and should work.
- Verify PDF source chips still open `SourceDrawer`.

### G. Image Handling

- Generate content with images.
- Export Markdown.
- Verify image links are preserved.
- Export PDF/DOCX.
- Verify missing images do not crash export.

### H. Error Safety

- Try exporting empty content through the API.
- Verify safe error message.
- Verify the app does not crash.

## 12. Known Limitations

- PDF styling is basic, not publication-grade.
- DOCX Markdown conversion supports common Markdown only.
- Image embedding in PDF/DOCX is not implemented; images are rendered as captions/links.
- Export files are stored locally.
- No export management UI yet.
- No authentication or user-specific export isolation yet.
- No automatic cleanup policy yet.

## 13. Future Improvements

- Export history UI.
- Branded templates.
- Custom cover pages.
- Citation formatting styles.
- PDF theme customization.
- DOCX corporate template support.
- Export with evaluation report.
- Batch export conversations.
- Shareable public links.

## 14. Phase Status

Phase 6 is implemented as a minimal, local-first export layer. The app is ready to move toward Phase 7 UI/UX polish after manual export testing with installed backend dependencies.
