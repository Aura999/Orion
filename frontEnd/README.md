# ProjectX AI Studio UI

React + Vite frontend for ProjectX AI Studio: Research. Write. Ground. Export.

ProjectX is an AI research and content-generation workspace with streaming chat, persistent PDF RAG, semantic memory, source inspection, evaluation metadata, and Markdown/PDF/DOCX exports.

## Tech Stack

- React + Vite
- Tailwind CSS
- React Router
- Zustand
- Axios
- Framer Motion
- Lucide React
- React Markdown + Syntax Highlighter

## Environment

Create a `.env` file in `frontEnd/` with:

```text
VITE_API_BASE_URL=http://localhost:8000
```

## Scripts

- npm run dev
- npm run build
- npm run preview

## Notes

- Chat history is persisted in localStorage.
- Streaming chat uses `POST /api/chat/stream`.
- PDF upload uses `POST /api/documents/upload`.
- Exports use `POST /api/exports` and `GET /api/exports/{export_id}/download`.
