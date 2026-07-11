# Phase 13: Human Feedback Loop

## Goal

Phase 13 adds a lightweight human feedback loop under eligible assistant responses. Users can mark outputs as helpful or needing improvement, optionally choose a reason, add a short note, and persist that feedback locally.

This closes a basic quality cycle:

assistant response -> sources/evaluation/export -> human feedback -> local feedback storage

## What Was Implemented

- Backend feedback storage service at `backend/app/services/feedback_service.py`.
- Feedback API routes in `backend/app/api/feedback.py`.
- `POST /api/feedback` for saving user ratings.
- `GET /api/feedback/recent` for reading recent feedback summaries.
- Frontend API client helpers in `frontEnd/src/services/api.js`.
- Reusable `FeedbackControls` component under assistant responses.
- Feedback records persisted to `backend/storage/feedback/feedback.json`.

## Feedback UX

Eligible assistant messages show a compact prompt:

`Was this helpful? Helpful / Needs improvement`

Behavior:

- `Helpful` submits a positive rating immediately.
- `Needs improvement` opens reason chips and an optional comment box.
- Negative reasons include incorrect, not grounded, missing detail, too verbose, poor structure, bad citations, and other.
- After submission, the message shows `Feedback saved. Thank you.`

The control is hidden for user messages, upload success cards, streaming messages, errors, and most short/status responses.

## Stored Fields

Each record includes:

- `feedback_id`
- `message_id`
- `request_id`
- `conversation_id`
- `route_type`
- `intent`
- `rating`
- `reason`
- `comment`
- `message_preview`
- `evaluation_id`
- `evaluation_overall`
- `evaluation_passed`
- `sources_count`
- `created_at`

`message_preview` is capped and source text is not stored.

## Evaluation Linkage

When an assistant message has evaluator metadata, the feedback payload includes:

- evaluation ID
- overall score
- pass/fail status

This makes it possible to compare model-side evaluation with user-side judgment later.

## Source Linkage

Feedback records include source count only. Full PDF chunks, source drawer text, and source excerpts are not copied into feedback storage.

## Storage

Feedback is stored locally:

```text
backend/storage/feedback/feedback.json
```

The service creates the folder/file when needed, appends records safely for a local MVP, and backs up corrupted JSON before starting a fresh store.

## Files Changed

- `backend/app/main.py`
- `backend/app/api/feedback.py`
- `backend/app/services/feedback_service.py`
- `frontEnd/src/services/api.js`
- `frontEnd/src/components/Chat/FeedbackControls.jsx`
- `frontEnd/src/components/Chat/MessageBubble.jsx`
- `frontEnd/src/components/Chat/ChatWindow.jsx`
- `frontEnd/src/pages/Home.jsx`
- `README.md`
- `NEXT_PHASES.md`

## Manual Test Checklist

- Ask `hi` and verify normal chat works without unnecessary feedback clutter.
- Generate a blog and verify feedback controls appear under the response.
- Click `Helpful` and verify the saved confirmation appears.
- Ask a PDF RAG question and verify source chips, evaluation badge, and feedback controls all coexist.
- Click `Needs improvement`, select a reason, add a note, and submit.
- Confirm `backend/storage/feedback/feedback.json` contains valid JSON records.
- Confirm records include evaluation summary fields when available and do not include full source chunks.
- Confirm export buttons, source drawer, memory, and evaluation badge still work.

## Validation Performed

- Backend compile check passed with `python -m compileall app`.
- Host `npm` was unavailable in this shell, so frontend build was validated through `docker build -f frontEnd/Dockerfile.prod ...`; Vite build passed with the existing large bundle warning.
- `docker compose up -d --build` rebuilt and started backend and frontend containers.
- `GET /api/health` returned `status: ok`.
- `POST /api/feedback` saved a validation feedback record.
- `GET /api/feedback/recent` returned recent local feedback.
- `backend/storage/feedback/feedback.json` was confirmed as valid JSON with compact metadata fields.

## Known Limitations

- Feedback is local JSON storage, not an analytics dashboard.
- There is no authentication or user-specific feedback isolation yet.
- Feedback is not used for automatic prompt improvement, fine-tuning, or auto-revision yet.
- Multiple submissions from different sessions may create multiple records for the same message.
- Human feedback and evaluator scores may disagree; that is expected and useful.

## Status

Phase 13 is implemented as a local-first human feedback loop. ProjectX is ready for Phase 14: auto-revision from evaluator and feedback signals.
