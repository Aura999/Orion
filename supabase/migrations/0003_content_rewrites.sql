-- Phase 17.3: content rewrite packs for platform-specific repurposing.
-- This migration is safe to rerun during development.

create table if not exists public.content_rewrites (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references auth.users(id) on delete cascade,
  conversation_id uuid references public.conversations(id) on delete set null,
  source_message_id uuid references public.messages(id) on delete set null,
  targets text[] not null default '{}',
  outputs jsonb not null default '{}'::jsonb,
  tone text,
  created_at timestamptz not null default now(),
  metadata jsonb not null default '{}'::jsonb
);

create index if not exists content_rewrites_user_created_idx
on public.content_rewrites (user_id, created_at desc);

create index if not exists content_rewrites_source_message_idx
on public.content_rewrites (source_message_id);

alter table public.content_rewrites enable row level security;

drop policy if exists content_rewrites_select_own on public.content_rewrites;
create policy content_rewrites_select_own
on public.content_rewrites
for select
using (user_id = auth.uid());

drop policy if exists content_rewrites_insert_own on public.content_rewrites;
create policy content_rewrites_insert_own
on public.content_rewrites
for insert
with check (user_id = auth.uid());

drop policy if exists content_rewrites_update_own on public.content_rewrites;
create policy content_rewrites_update_own
on public.content_rewrites
for update
using (user_id = auth.uid())
with check (user_id = auth.uid());

drop policy if exists content_rewrites_delete_own on public.content_rewrites;
create policy content_rewrites_delete_own
on public.content_rewrites
for delete
using (user_id = auth.uid());
