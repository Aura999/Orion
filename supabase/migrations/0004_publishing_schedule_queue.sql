-- Phase 17.4: content calendar and publishing queue fields.
-- Safe to rerun during development.

alter table public.publishing_jobs
  add column if not exists scheduled_for timestamptz,
  add column if not exists timezone text,
  add column if not exists schedule_status text not null default 'unscheduled',
  add column if not exists queued_at timestamptz,
  add column if not exists processing_started_at timestamptz,
  add column if not exists cancelled_at timestamptz,
  add column if not exists cancellation_reason text;

do $$
begin
  if not exists (
    select 1
    from pg_constraint
    where conname = 'publishing_jobs_schedule_status_check'
      and conrelid = 'public.publishing_jobs'::regclass
  ) then
    alter table public.publishing_jobs
      add constraint publishing_jobs_schedule_status_check
      check (schedule_status in ('unscheduled', 'scheduled', 'due', 'processing', 'completed', 'cancelled', 'failed'));
  end if;
end $$;

create index if not exists publishing_jobs_user_scheduled_for_idx
on public.publishing_jobs (user_id, scheduled_for);

create index if not exists publishing_jobs_schedule_status_scheduled_for_idx
on public.publishing_jobs (schedule_status, scheduled_for);

create index if not exists publishing_jobs_user_schedule_status_idx
on public.publishing_jobs (user_id, schedule_status);
