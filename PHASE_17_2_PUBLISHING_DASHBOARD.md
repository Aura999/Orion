# Phase 17.2: Publishing Dashboard + Job History

## Goal

Make publishing traceable and demo-ready by adding a user-facing dashboard for publishing jobs and events.

This phase does not add new publishing platforms and does not change DEV.to publishing behavior.

## Backend Endpoints

Existing and updated routes:

- `GET /api/publishing/jobs`
  - supports `limit`, `status`, and `platform` query params
  - returns user-owned jobs as `items`
- `GET /api/publishing/jobs/{job_id}`
  - returns one user-owned job
- `GET /api/publishing/jobs/{job_id}/events`
  - returns timeline events for one user-owned job
- `POST /api/publishing/jobs/{job_id}/cancel`
  - cancels only `pending_approval` jobs

All routes use `current_user.user_id`. Frontend `user_id` is never trusted.

## Frontend UI

New dashboard:

- `frontEnd/src/components/Publishing/PublishingDashboard.jsx`

Navigation:

- Sidebar now includes a `Publishing` item below recent chats.
- The main panel switches between Chat and Publishing without redesigning the app shell.

Dashboard behavior:

- Header: `Publishing`
- Empty state for no jobs
- Disabled state when `PUBLISHING_ENABLED=false`
- Refresh button
- Filters: All, Draft, Published, Failed, Pending
- Job cards with title, platform, mode, status, date, and action link
- Details modal with timestamps and event timeline

## Link Behavior

Draft DEV.to jobs:

- status: `Draft created`
- action: `Open Dashboard`
- URL: `https://dev.to/dashboard`

Published DEV.to jobs:

- status: `Published`
- action: `View Post`
- URL: `external_url`

Failed jobs:

- show sanitized error message
- no external action link

## Statuses

Dashboard maps job state into user-friendly labels:

- `pending_approval` -> Pending approval
- `publishing` -> Publishing
- `published` + draft mode -> Draft created
- `published` + published mode -> Published
- `failed` -> Failed
- `cancelled` -> Cancelled

## Tests Run

- `cd backend; .\.venv\Scripts\python.exe -m compileall app`
- backend publishing route smoke check

Frontend build was not run if `node`/`npm` are unavailable on PATH.

## Known Limitations

- Only DEV.to jobs are shown.
- Draft posts open DEV.to dashboard, not a public URL.
- Retry is not implemented yet.
- Scheduling is not implemented.
- Analytics are not implemented.
- Per-user platform account connection UI is not implemented.
