# Phase 17.4: Content Calendar and Publishing Queue

## Goal

Phase 17.4 adds scheduled publishing and a content calendar for ProjectX publishing jobs. Users can schedule DEV.to jobs after explicit approval, view planned content by date, inspect due jobs, cancel scheduled jobs, and manually publish scheduled jobs.

This phase keeps publishing approval-gated. Scheduling never happens silently, and queue processing only publishes jobs that were already explicitly approved and scheduled.

## Database Migration

New migration:

- `supabase/migrations/0004_publishing_schedule_queue.sql`

Added `publishing_jobs` columns:

- `scheduled_for`
- `timezone`
- `schedule_status`
- `queued_at`
- `processing_started_at`
- `cancelled_at`
- `cancellation_reason`

Schedule statuses:

- `unscheduled`
- `scheduled`
- `due`
- `processing`
- `completed`
- `cancelled`
- `failed`

## Backend APIs

New or extended endpoints:

- `POST /api/publishing/schedule`
- `PATCH /api/publishing/jobs/{job_id}/schedule`
- `POST /api/publishing/jobs/{job_id}/cancel`
- `GET /api/publishing/calendar`
- `GET /api/publishing/queue/due`
- `POST /api/publishing/jobs/{job_id}/publish-now`
- `POST /api/publishing/queue/process-due`

Immediate DEV.to publishing through `POST /api/publishing/approve-and-publish` remains unchanged.

## Queue Behavior

The queue is MVP/manual by default:

- Scheduled jobs are stored with `status=approved` and `schedule_status=scheduled`.
- `Publish now` manually publishes an approved scheduled job.
- `Process due` publishes only current-user jobs whose scheduled time is due and whose status is already approved.
- Jobs with `external_post_id` or `status=published` are not published again.

## Frontend

The Publishing dashboard now has tabs:

- `History`
- `Calendar`
- `Queue`

The Publish modal now supports:

- Create draft now.
- Publish now.
- Schedule.

Scheduling shows a local datetime picker and submits the browser timezone. The button changes to `Approve & Schedule`.

## Safety Model

- No publishing during chat generation.
- No publishing during export.
- Scheduling requires explicit user approval.
- Queue processing does not publish unapproved jobs.
- DEV.to API calls remain backend-only.
- Frontend user IDs are ignored; backend uses `current_user.user_id`.
- Scheduled jobs are user-scoped.

## Tests Run

- `cd backend && .\.venv\Scripts\python.exe -m compileall app`
- `cd frontEnd && npm run build` was attempted, but `npm` is not available in the current shell.

## Known Limitations

- Background cron/worker deployment is not included.
- Queue processing is manual/MVP.
- Only DEV.to supports direct publishing.
- LinkedIn/X outputs remain drafts from the rewrite pack.
- Timezone handling stores the submitted timezone but relies on UTC timestamps for scheduling.
- No recurring posts.
- No publishing analytics yet.
