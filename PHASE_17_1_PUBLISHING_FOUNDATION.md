# Phase 17.1: Approval-Gated Publishing Foundation + DEV.to MVP

## Goal

Add a user-approved publishing workflow so generated ProjectX content can be posted to external platforms only after explicit user approval.

Initial platform:

- DEV.to / Forem API

## Approval-Gated Flow

1. Assistant generates blog/content.
2. User clicks `Publish`.
3. Publish modal opens.
4. User reviews title, content, tags, canonical URL, cover image URL, and publish mode.
5. User clicks `Approve & Publish`.
6. Backend creates a publishing job.
7. Backend calls DEV.to server-side.
8. Backend saves job status, events, and external URL when available.
9. Frontend shows success/failure under the assistant message.

Creating a job does not publish. Chat generation and export never publish.

## Database Tables

Migration:

- `supabase/migrations/0002_publishing_foundation.sql`

Tables:

- `public.publishing_accounts`
- `public.publishing_jobs`
- `public.publishing_events`

All tables have RLS enabled with user-owned policies. The migration is rerunnable for policies/triggers with `drop policy if exists` and `drop trigger if exists`.

## Backend

Files:

- `backend/app/schemas/publishing.py`
- `backend/app/services/publishing_service.py`
- `backend/app/services/publishers/devto_publisher.py`
- `backend/app/api/publishing.py`

Routes:

- `GET /api/publishing/config`
- `GET /api/publishing/jobs`
- `POST /api/publishing/jobs`
- `GET /api/publishing/jobs/{job_id}`
- `POST /api/publishing/jobs/{job_id}/approve`
- `POST /api/publishing/approve-and-publish`

The publish routes require auth and use `current_user.user_id`. Frontend-provided `user_id` is never trusted.

## DEV.to Behavior

DEV.to article creation uses the backend API key:

- `title`
- `body_markdown`
- `tags`
- `published=false` for draft mode
- `published=true` for publish-now mode
- optional `canonical_url`
- optional `main_image`

External API errors are sanitized before returning to the frontend.

DEV.to draft posts may return an external URL but are not publicly viewable until published. ProjectX links draft users to the DEV.to dashboard instead.

## Env Variables

Backend-only:

```env
PUBLISHING_ENABLED=false
PUBLISHING_REQUIRE_APPROVAL=true
DEVTO_PUBLISHING_ENABLED=false
DEVTO_API_KEY=
DEVTO_DEFAULT_PUBLISH_MODE=draft
```

Defaults are safe:

- publishing disabled
- approval required
- DEV.to disabled
- default publish mode is draft

Never put `DEVTO_API_KEY` in frontend env.

## Frontend

Files:

- `frontEnd/src/components/Chat/PublishModal.jsx`
- `frontEnd/src/components/Chat/MessageBubble.jsx`
- `frontEnd/src/services/api.js`

The Publish button appears near export controls on eligible assistant messages. The modal defaults to draft mode and requires an explicit `Approve & Publish` click.

## Readiness

`/api/health/readiness` reports publishing config:

- disabled when `PUBLISHING_ENABLED=false`
- ok when DEV.to publishing is enabled and `DEVTO_API_KEY` is configured
- not ready when publishing is enabled but required DEV.to config is missing

No API key value is returned.

## Tests Run

- `cd backend; .\.venv\Scripts\python.exe -m compileall app`

Frontend build was not run if `node`/`npm` are unavailable on PATH.

## Known Limitations

- Only DEV.to is supported in this phase.
- DEV.to uses one backend API key; per-user platform account connection is not fully implemented yet.
- `publishing_accounts.encrypted_access_token` is schema-ready, but token encryption is not implemented in app code yet.
- Medium and LinkedIn are not implemented.
- Scheduling and queues are not implemented.
- Analytics are not implemented.
- Draft mode is recommended for demos.
