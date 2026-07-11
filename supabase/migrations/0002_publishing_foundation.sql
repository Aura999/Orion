-- ProjectX Phase 17.1: Approval-gated publishing foundation
-- This migration is intended to be applied manually in Supabase.

create table if not exists public.publishing_accounts (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references auth.users(id) on delete cascade,
  platform text not null check (platform in ('devto', 'medium', 'linkedin', 'custom')),
  display_name text,
  account_identifier text,
  encrypted_access_token text,
  token_hint text,
  is_active boolean not null default true,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  metadata jsonb not null default '{}'::jsonb,
  unique (user_id, platform, account_identifier)
);

create table if not exists public.publishing_jobs (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references auth.users(id) on delete cascade,
  conversation_id uuid references public.conversations(id) on delete set null,
  message_id uuid references public.messages(id) on delete set null,
  platform text not null check (platform in ('devto', 'medium', 'linkedin', 'custom')),
  account_id uuid references public.publishing_accounts(id) on delete set null,
  title text not null,
  content_markdown text not null,
  excerpt text,
  tags text[] not null default '{}',
  canonical_url text,
  cover_image_url text,
  publish_mode text not null default 'draft' check (publish_mode in ('draft', 'published')),
  status text not null default 'pending_approval' check (status in ('pending_approval', 'approved', 'publishing', 'published', 'failed', 'cancelled')),
  external_post_id text,
  external_url text,
  approved_at timestamptz,
  published_at timestamptz,
  failed_at timestamptz,
  error_message text,
  request_payload jsonb not null default '{}'::jsonb,
  response_payload jsonb not null default '{}'::jsonb,
  metadata jsonb not null default '{}'::jsonb,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

create table if not exists public.publishing_events (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references auth.users(id) on delete cascade,
  job_id uuid not null references public.publishing_jobs(id) on delete cascade,
  event_type text not null,
  message text,
  metadata jsonb not null default '{}'::jsonb,
  created_at timestamptz not null default now()
);

create index if not exists publishing_accounts_user_id_idx on public.publishing_accounts(user_id);
create index if not exists publishing_accounts_platform_idx on public.publishing_accounts(platform);
create index if not exists publishing_jobs_user_created_idx on public.publishing_jobs(user_id, created_at desc);
create index if not exists publishing_jobs_user_status_idx on public.publishing_jobs(user_id, status);
create index if not exists publishing_jobs_message_id_idx on public.publishing_jobs(message_id);
create index if not exists publishing_events_job_created_idx on public.publishing_events(job_id, created_at desc);

drop trigger if exists publishing_accounts_set_updated_at on public.publishing_accounts;
create trigger publishing_accounts_set_updated_at
before update on public.publishing_accounts
for each row execute function public.set_updated_at();

drop trigger if exists publishing_jobs_set_updated_at on public.publishing_jobs;
create trigger publishing_jobs_set_updated_at
before update on public.publishing_jobs
for each row execute function public.set_updated_at();

alter table public.publishing_accounts enable row level security;
alter table public.publishing_jobs enable row level security;
alter table public.publishing_events enable row level security;

drop policy if exists publishing_accounts_select_own on public.publishing_accounts;
create policy publishing_accounts_select_own
on public.publishing_accounts for select
using (user_id = auth.uid());

drop policy if exists publishing_accounts_insert_own on public.publishing_accounts;
create policy publishing_accounts_insert_own
on public.publishing_accounts for insert
with check (user_id = auth.uid());

drop policy if exists publishing_accounts_update_own on public.publishing_accounts;
create policy publishing_accounts_update_own
on public.publishing_accounts for update
using (user_id = auth.uid())
with check (user_id = auth.uid());

drop policy if exists publishing_accounts_delete_own on public.publishing_accounts;
create policy publishing_accounts_delete_own
on public.publishing_accounts for delete
using (user_id = auth.uid());

drop policy if exists publishing_jobs_select_own on public.publishing_jobs;
create policy publishing_jobs_select_own
on public.publishing_jobs for select
using (user_id = auth.uid());

drop policy if exists publishing_jobs_insert_own on public.publishing_jobs;
create policy publishing_jobs_insert_own
on public.publishing_jobs for insert
with check (user_id = auth.uid());

drop policy if exists publishing_jobs_update_own on public.publishing_jobs;
create policy publishing_jobs_update_own
on public.publishing_jobs for update
using (user_id = auth.uid())
with check (user_id = auth.uid());

drop policy if exists publishing_jobs_delete_own on public.publishing_jobs;
create policy publishing_jobs_delete_own
on public.publishing_jobs for delete
using (user_id = auth.uid());

drop policy if exists publishing_events_select_own on public.publishing_events;
create policy publishing_events_select_own
on public.publishing_events for select
using (user_id = auth.uid());

drop policy if exists publishing_events_insert_own on public.publishing_events;
create policy publishing_events_insert_own
on public.publishing_events for insert
with check (user_id = auth.uid());

drop policy if exists publishing_events_update_own on public.publishing_events;
create policy publishing_events_update_own
on public.publishing_events for update
using (user_id = auth.uid())
with check (user_id = auth.uid());

drop policy if exists publishing_events_delete_own on public.publishing_events;
create policy publishing_events_delete_own
on public.publishing_events for delete
using (user_id = auth.uid());
