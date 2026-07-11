-- ProjectX AI Studio core Supabase schema draft.
-- Phase 16.1 planning artifact only. Do not apply automatically from app code.
-- Assumes Supabase Postgres with pgvector available.

create extension if not exists vector;
create extension if not exists pgcrypto;

create or replace function public.set_updated_at()
returns trigger
language plpgsql
as $$
begin
  new.updated_at = now();
  return new;
end;
$$;

create table if not exists public.profiles (
  id uuid primary key references auth.users(id) on delete cascade,
  email text,
  full_name text,
  avatar_url text,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

create or replace function public.handle_new_user()
returns trigger
language plpgsql
security definer
set search_path = public
as $$
begin
  insert into public.profiles (id, email, full_name, avatar_url)
  values (
    new.id,
    new.email,
    coalesce(new.raw_user_meta_data->>'full_name', new.raw_user_meta_data->>'name'),
    new.raw_user_meta_data->>'avatar_url'
  )
  on conflict (id) do update
  set
    email = excluded.email,
    full_name = coalesce(excluded.full_name, public.profiles.full_name),
    avatar_url = coalesce(excluded.avatar_url, public.profiles.avatar_url),
    updated_at = now();
  return new;
end;
$$;

drop trigger if exists on_auth_user_created on auth.users;
create trigger on_auth_user_created
after insert on auth.users
for each row execute function public.handle_new_user();

create table if not exists public.conversations (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references auth.users(id) on delete cascade,
  title text not null default 'New Chat',
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  archived boolean not null default false,
  metadata jsonb not null default '{}'::jsonb
);

create table if not exists public.messages (
  id uuid primary key default gen_random_uuid(),
  conversation_id uuid not null references public.conversations(id) on delete cascade,
  user_id uuid not null references auth.users(id) on delete cascade,
  role text not null check (role in ('user', 'assistant', 'system', 'status')),
  content text not null default '',
  route_type text,
  intent text,
  request_id text,
  sources jsonb not null default '[]'::jsonb,
  evaluation_id uuid,
  feedback_summary jsonb,
  export_ids uuid[] not null default '{}'::uuid[],
  created_at timestamptz not null default now(),
  metadata jsonb not null default '{}'::jsonb
);

create table if not exists public.documents (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references auth.users(id) on delete cascade,
  filename text not null,
  original_filename text,
  mime_type text not null default 'application/pdf',
  size_bytes bigint,
  page_count integer,
  chunk_count integer,
  storage_bucket text,
  storage_path text,
  status text not null default 'uploaded' check (status in ('uploaded', 'indexing', 'ready', 'failed', 'deleted')),
  uploaded_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  metadata jsonb not null default '{}'::jsonb
);

create table if not exists public.document_chunks (
  id uuid primary key default gen_random_uuid(),
  document_id uuid not null references public.documents(id) on delete cascade,
  user_id uuid not null references auth.users(id) on delete cascade,
  chunk_index integer not null,
  page_number integer,
  content text not null,
  token_count integer,
  embedding vector(1536),
  metadata jsonb not null default '{}'::jsonb,
  created_at timestamptz not null default now(),
  unique (document_id, chunk_index)
);

create table if not exists public.semantic_memories (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references auth.users(id) on delete cascade,
  category text not null,
  content text not null,
  normalized_content text,
  embedding vector(1536),
  source text,
  importance integer,
  is_active boolean not null default true,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  metadata jsonb not null default '{}'::jsonb
);

create table if not exists public.evaluations (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references auth.users(id) on delete cascade,
  conversation_id uuid references public.conversations(id) on delete set null,
  message_id uuid references public.messages(id) on delete set null,
  request_id text,
  route_type text,
  intent text,
  model text,
  scores jsonb not null default '{}'::jsonb,
  flags jsonb not null default '[]'::jsonb,
  summary text,
  recommendations jsonb not null default '[]'::jsonb,
  passed boolean,
  revision jsonb,
  created_at timestamptz not null default now(),
  metadata jsonb not null default '{}'::jsonb
);

alter table public.messages
  drop constraint if exists messages_evaluation_id_fkey;
alter table public.messages
  add constraint messages_evaluation_id_fkey
  foreign key (evaluation_id) references public.evaluations(id) on delete set null;

create table if not exists public.feedback (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references auth.users(id) on delete cascade,
  conversation_id uuid references public.conversations(id) on delete set null,
  message_id uuid references public.messages(id) on delete set null,
  evaluation_id uuid references public.evaluations(id) on delete set null,
  request_id text,
  route_type text,
  rating text not null check (rating in ('positive', 'negative')),
  reason text,
  comment text,
  message_preview text,
  evaluation_overall numeric,
  evaluation_passed boolean,
  sources_count integer,
  created_at timestamptz not null default now(),
  metadata jsonb not null default '{}'::jsonb
);

create table if not exists public.exports (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references auth.users(id) on delete cascade,
  conversation_id uuid references public.conversations(id) on delete set null,
  message_id uuid references public.messages(id) on delete set null,
  format text not null check (format in ('markdown', 'md', 'pdf', 'docx')),
  filename text not null,
  storage_bucket text,
  storage_path text,
  size_bytes bigint,
  created_at timestamptz not null default now(),
  metadata jsonb not null default '{}'::jsonb
);

create table if not exists public.generated_images (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references auth.users(id) on delete cascade,
  conversation_id uuid references public.conversations(id) on delete set null,
  message_id uuid references public.messages(id) on delete set null,
  filename text,
  storage_bucket text,
  storage_path text,
  prompt text,
  alt_text text,
  created_at timestamptz not null default now(),
  metadata jsonb not null default '{}'::jsonb
);

create table if not exists public.agent_runs (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references auth.users(id) on delete cascade,
  conversation_id uuid references public.conversations(id) on delete set null,
  message_id uuid references public.messages(id) on delete set null,
  request_id text,
  route_type text,
  model text,
  started_at timestamptz not null default now(),
  completed_at timestamptz,
  status text,
  langsmith_run_id text,
  metadata jsonb not null default '{}'::jsonb
);

create index if not exists conversations_user_id_idx on public.conversations(user_id);
create index if not exists conversations_updated_at_idx on public.conversations(updated_at desc);

create index if not exists messages_conversation_id_idx on public.messages(conversation_id);
create index if not exists messages_user_id_idx on public.messages(user_id);
create index if not exists messages_request_id_idx on public.messages(request_id);
create index if not exists messages_created_at_idx on public.messages(created_at desc);

create index if not exists documents_user_id_idx on public.documents(user_id);
create index if not exists documents_status_idx on public.documents(status);
create index if not exists documents_uploaded_at_idx on public.documents(uploaded_at desc);

create index if not exists document_chunks_document_id_idx on public.document_chunks(document_id);
create index if not exists document_chunks_user_id_idx on public.document_chunks(user_id);
create index if not exists document_chunks_page_number_idx on public.document_chunks(page_number);
create index if not exists document_chunks_chunk_index_idx on public.document_chunks(chunk_index);

-- Supabase pgvector support varies by project/version. If HNSW is not available,
-- switch these vector indexes to IVFFLAT, for example:
-- using ivfflat (embedding vector_cosine_ops) with (lists = 100)
create index if not exists document_chunks_embedding_hnsw_idx
  on public.document_chunks using hnsw (embedding vector_cosine_ops);

create index if not exists semantic_memories_user_id_idx on public.semantic_memories(user_id);
create index if not exists semantic_memories_category_idx on public.semantic_memories(category);
create index if not exists semantic_memories_is_active_idx on public.semantic_memories(is_active);
create index if not exists semantic_memories_embedding_hnsw_idx
  on public.semantic_memories using hnsw (embedding vector_cosine_ops);

create index if not exists evaluations_user_id_idx on public.evaluations(user_id);
create index if not exists evaluations_request_id_idx on public.evaluations(request_id);
create index if not exists evaluations_route_type_idx on public.evaluations(route_type);
create index if not exists evaluations_created_at_idx on public.evaluations(created_at desc);
create index if not exists evaluations_passed_idx on public.evaluations(passed);

create index if not exists feedback_user_id_idx on public.feedback(user_id);
create index if not exists feedback_rating_idx on public.feedback(rating);
create index if not exists feedback_route_type_idx on public.feedback(route_type);
create index if not exists feedback_created_at_idx on public.feedback(created_at desc);

create index if not exists exports_user_id_idx on public.exports(user_id);
create index if not exists exports_message_id_idx on public.exports(message_id);
create index if not exists exports_format_idx on public.exports(format);
create index if not exists exports_created_at_idx on public.exports(created_at desc);

create index if not exists generated_images_user_id_idx on public.generated_images(user_id);
create index if not exists generated_images_message_id_idx on public.generated_images(message_id);
create index if not exists generated_images_created_at_idx on public.generated_images(created_at desc);

create index if not exists agent_runs_user_id_idx on public.agent_runs(user_id);
create index if not exists agent_runs_request_id_idx on public.agent_runs(request_id);
create index if not exists agent_runs_started_at_idx on public.agent_runs(started_at desc);

drop trigger if exists profiles_set_updated_at on public.profiles;
create trigger profiles_set_updated_at
before update on public.profiles
for each row execute function public.set_updated_at();

drop trigger if exists conversations_set_updated_at on public.conversations;
create trigger conversations_set_updated_at
before update on public.conversations
for each row execute function public.set_updated_at();

drop trigger if exists documents_set_updated_at on public.documents;
create trigger documents_set_updated_at
before update on public.documents
for each row execute function public.set_updated_at();

drop trigger if exists semantic_memories_set_updated_at on public.semantic_memories;
create trigger semantic_memories_set_updated_at
before update on public.semantic_memories
for each row execute function public.set_updated_at();

alter table public.profiles enable row level security;
alter table public.conversations enable row level security;
alter table public.messages enable row level security;
alter table public.documents enable row level security;
alter table public.document_chunks enable row level security;
alter table public.semantic_memories enable row level security;
alter table public.evaluations enable row level security;
alter table public.feedback enable row level security;
alter table public.exports enable row level security;
alter table public.generated_images enable row level security;
alter table public.agent_runs enable row level security;

DROP POLICY IF EXISTS profiles_select_own ON public.profiles;
create policy profiles_select_own on public.profiles for select using (id = auth.uid());
DROP POLICY IF EXISTS profiles_insert_own ON public.profiles;
create policy profiles_insert_own on public.profiles for insert with check (id = auth.uid());
DROP POLICY IF EXISTS profiles_update_own ON public.profiles;
create policy profiles_update_own on public.profiles for update using (id = auth.uid()) with check (id = auth.uid());

DROP POLICY IF EXISTS conversations_select_own ON public.conversations;
create policy conversations_select_own on public.conversations for select using (user_id = auth.uid());
DROP POLICY IF EXISTS conversations_insert_own ON public.conversations;
create policy conversations_insert_own on public.conversations for insert with check (user_id = auth.uid());
DROP POLICY IF EXISTS conversations_update_own ON public.conversations;
create policy conversations_update_own on public.conversations for update using (user_id = auth.uid()) with check (user_id = auth.uid());
DROP POLICY IF EXISTS conversations_delete_own ON public.conversations;
create policy conversations_delete_own on public.conversations for delete using (user_id = auth.uid());

DROP POLICY IF EXISTS messages_select_own ON public.messages;
create policy messages_select_own on public.messages for select using (user_id = auth.uid());
DROP POLICY IF EXISTS messages_insert_own ON public.messages;
create policy messages_insert_own on public.messages for insert with check (user_id = auth.uid());
DROP POLICY IF EXISTS messages_update_own ON public.messages;
create policy messages_update_own on public.messages for update using (user_id = auth.uid()) with check (user_id = auth.uid());
DROP POLICY IF EXISTS messages_delete_own ON public.messages;
create policy messages_delete_own on public.messages for delete using (user_id = auth.uid());

DROP POLICY IF EXISTS documents_select_own ON public.documents;
create policy documents_select_own on public.documents for select using (user_id = auth.uid());
DROP POLICY IF EXISTS documents_insert_own ON public.documents;
create policy documents_insert_own on public.documents for insert with check (user_id = auth.uid());
DROP POLICY IF EXISTS documents_update_own ON public.documents;
create policy documents_update_own on public.documents for update using (user_id = auth.uid()) with check (user_id = auth.uid());
DROP POLICY IF EXISTS documents_delete_own ON public.documents;
create policy documents_delete_own on public.documents for delete using (user_id = auth.uid());

DROP POLICY IF EXISTS document_chunks_select_own ON public.document_chunks;
create policy document_chunks_select_own on public.document_chunks for select using (user_id = auth.uid());
DROP POLICY IF EXISTS document_chunks_insert_own ON public.document_chunks;
create policy document_chunks_insert_own on public.document_chunks for insert with check (user_id = auth.uid());
DROP POLICY IF EXISTS document_chunks_update_own ON public.document_chunks;
create policy document_chunks_update_own on public.document_chunks for update using (user_id = auth.uid()) with check (user_id = auth.uid());
DROP POLICY IF EXISTS document_chunks_delete_own ON public.document_chunks;
create policy document_chunks_delete_own on public.document_chunks for delete using (user_id = auth.uid());

DROP POLICY IF EXISTS semantic_memories_select_own ON public.semantic_memories;
create policy semantic_memories_select_own on public.semantic_memories for select using (user_id = auth.uid());
DROP POLICY IF EXISTS semantic_memories_insert_own ON public.semantic_memories;
create policy semantic_memories_insert_own on public.semantic_memories for insert with check (user_id = auth.uid());
DROP POLICY IF EXISTS semantic_memories_update_own ON public.semantic_memories;
create policy semantic_memories_update_own on public.semantic_memories for update using (user_id = auth.uid()) with check (user_id = auth.uid());
DROP POLICY IF EXISTS semantic_memories_delete_own ON public.semantic_memories;
create policy semantic_memories_delete_own on public.semantic_memories for delete using (user_id = auth.uid());

DROP POLICY IF EXISTS evaluations_select_own ON public.evaluations;
create policy evaluations_select_own on public.evaluations for select using (user_id = auth.uid());
DROP POLICY IF EXISTS evaluations_insert_own ON public.evaluations;
create policy evaluations_insert_own on public.evaluations for insert with check (user_id = auth.uid());
DROP POLICY IF EXISTS evaluations_update_own ON public.evaluations;
create policy evaluations_update_own on public.evaluations for update using (user_id = auth.uid()) with check (user_id = auth.uid());
DROP POLICY IF EXISTS evaluations_delete_own ON public.evaluations;
create policy evaluations_delete_own on public.evaluations for delete using (user_id = auth.uid());

DROP POLICY IF EXISTS feedback_select_own ON public.feedback;
create policy feedback_select_own on public.feedback for select using (user_id = auth.uid());
DROP POLICY IF EXISTS feedback_insert_own ON public.feedback;
create policy feedback_insert_own on public.feedback for insert with check (user_id = auth.uid());
DROP POLICY IF EXISTS feedback_update_own ON public.feedback;
create policy feedback_update_own on public.feedback for update using (user_id = auth.uid()) with check (user_id = auth.uid());
DROP POLICY IF EXISTS feedback_delete_own ON public.feedback;
create policy feedback_delete_own on public.feedback for delete using (user_id = auth.uid());

DROP POLICY IF EXISTS exports_select_own ON public.exports;
create policy exports_select_own on public.exports for select using (user_id = auth.uid());
DROP POLICY IF EXISTS exports_insert_own ON public.exports;
create policy exports_insert_own on public.exports for insert with check (user_id = auth.uid());
DROP POLICY IF EXISTS exports_update_own ON public.exports;
create policy exports_update_own on public.exports for update using (user_id = auth.uid()) with check (user_id = auth.uid());
DROP POLICY IF EXISTS exports_delete_own ON public.exports;
create policy exports_delete_own on public.exports for delete using (user_id = auth.uid());

DROP POLICY IF EXISTS generated_images_select_own ON public.generated_images;
create policy generated_images_select_own on public.generated_images for select using (user_id = auth.uid());
DROP POLICY IF EXISTS generated_images_insert_own ON public.generated_images;
create policy generated_images_insert_own on public.generated_images for insert with check (user_id = auth.uid());
DROP POLICY IF EXISTS generated_images_update_own ON public.generated_images;
create policy generated_images_update_own on public.generated_images for update using (user_id = auth.uid()) with check (user_id = auth.uid());
DROP POLICY IF EXISTS generated_images_delete_own ON public.generated_images;
create policy generated_images_delete_own on public.generated_images for delete using (user_id = auth.uid());

DROP POLICY IF EXISTS agent_runs_select_own ON public.agent_runs;
create policy agent_runs_select_own on public.agent_runs for select using (user_id = auth.uid());
DROP POLICY IF EXISTS agent_runs_insert_own ON public.agent_runs;
create policy agent_runs_insert_own on public.agent_runs for insert with check (user_id = auth.uid());
DROP POLICY IF EXISTS agent_runs_update_own ON public.agent_runs;
create policy agent_runs_update_own on public.agent_runs for update using (user_id = auth.uid()) with check (user_id = auth.uid());
DROP POLICY IF EXISTS agent_runs_delete_own ON public.agent_runs;
create policy agent_runs_delete_own on public.agent_runs for delete using (user_id = auth.uid());

insert into storage.buckets (id, name, public)
values
  ('projectx-uploads', 'projectx-uploads', false),
  ('projectx-exports', 'projectx-exports', false),
  ('projectx-images', 'projectx-images', false)
on conflict (id) do update set public = excluded.public;

DROP POLICY IF EXISTS storage_projectx_uploads_select_own ON storage.objects;
create policy storage_projectx_uploads_select_own
on storage.objects for select
using (
  bucket_id = 'projectx-uploads'
  and (storage.foldername(name))[1] = 'users'
  and (storage.foldername(name))[2] = auth.uid()::text
);

DROP POLICY IF EXISTS storage_projectx_uploads_insert_own ON storage.objects;
create policy storage_projectx_uploads_insert_own
on storage.objects for insert
with check (
  bucket_id = 'projectx-uploads'
  and (storage.foldername(name))[1] = 'users'
  and (storage.foldername(name))[2] = auth.uid()::text
);

DROP POLICY IF EXISTS storage_projectx_uploads_update_own ON storage.objects;
create policy storage_projectx_uploads_update_own
on storage.objects for update
using (
  bucket_id = 'projectx-uploads'
  and (storage.foldername(name))[1] = 'users'
  and (storage.foldername(name))[2] = auth.uid()::text
)
with check (
  bucket_id = 'projectx-uploads'
  and (storage.foldername(name))[1] = 'users'
  and (storage.foldername(name))[2] = auth.uid()::text
);

DROP POLICY IF EXISTS storage_projectx_uploads_delete_own ON storage.objects;
create policy storage_projectx_uploads_delete_own
on storage.objects for delete
using (
  bucket_id = 'projectx-uploads'
  and (storage.foldername(name))[1] = 'users'
  and (storage.foldername(name))[2] = auth.uid()::text
);

DROP POLICY IF EXISTS storage_projectx_exports_select_own ON storage.objects;
create policy storage_projectx_exports_select_own
on storage.objects for select
using (
  bucket_id = 'projectx-exports'
  and (storage.foldername(name))[1] = 'users'
  and (storage.foldername(name))[2] = auth.uid()::text
);

DROP POLICY IF EXISTS storage_projectx_exports_insert_own ON storage.objects;
create policy storage_projectx_exports_insert_own
on storage.objects for insert
with check (
  bucket_id = 'projectx-exports'
  and (storage.foldername(name))[1] = 'users'
  and (storage.foldername(name))[2] = auth.uid()::text
);

DROP POLICY IF EXISTS storage_projectx_exports_update_own ON storage.objects;
create policy storage_projectx_exports_update_own
on storage.objects for update
using (
  bucket_id = 'projectx-exports'
  and (storage.foldername(name))[1] = 'users'
  and (storage.foldername(name))[2] = auth.uid()::text
)
with check (
  bucket_id = 'projectx-exports'
  and (storage.foldername(name))[1] = 'users'
  and (storage.foldername(name))[2] = auth.uid()::text
);

DROP POLICY IF EXISTS storage_projectx_exports_delete_own ON storage.objects;
create policy storage_projectx_exports_delete_own
on storage.objects for delete
using (
  bucket_id = 'projectx-exports'
  and (storage.foldername(name))[1] = 'users'
  and (storage.foldername(name))[2] = auth.uid()::text
);

DROP POLICY IF EXISTS storage_projectx_images_select_own ON storage.objects;
create policy storage_projectx_images_select_own
on storage.objects for select
using (
  bucket_id = 'projectx-images'
  and (storage.foldername(name))[1] = 'users'
  and (storage.foldername(name))[2] = auth.uid()::text
);

DROP POLICY IF EXISTS storage_projectx_images_insert_own ON storage.objects;
create policy storage_projectx_images_insert_own
on storage.objects for insert
with check (
  bucket_id = 'projectx-images'
  and (storage.foldername(name))[1] = 'users'
  and (storage.foldername(name))[2] = auth.uid()::text
);

DROP POLICY IF EXISTS storage_projectx_images_update_own ON storage.objects;
create policy storage_projectx_images_update_own
on storage.objects for update
using (
  bucket_id = 'projectx-images'
  and (storage.foldername(name))[1] = 'users'
  and (storage.foldername(name))[2] = auth.uid()::text
)
with check (
  bucket_id = 'projectx-images'
  and (storage.foldername(name))[1] = 'users'
  and (storage.foldername(name))[2] = auth.uid()::text
);

DROP POLICY IF EXISTS storage_projectx_images_delete_own ON storage.objects;
create policy storage_projectx_images_delete_own
on storage.objects for delete
using (
  bucket_id = 'projectx-images'
  and (storage.foldername(name))[1] = 'users'
  and (storage.foldername(name))[2] = auth.uid()::text
);

create or replace function public.match_document_chunks(
  query_embedding vector(1536),
  match_user_id uuid,
  match_document_ids uuid[] default null,
  match_count int default 6
)
returns table (
  chunk_id uuid,
  document_id uuid,
  filename text,
  content text,
  page_number int,
  chunk_index int,
  similarity float,
  metadata jsonb
)
language sql
stable
as $$
  select
    dc.id as chunk_id,
    dc.document_id,
    d.filename,
    dc.content,
    dc.page_number,
    dc.chunk_index,
    1 - (dc.embedding <=> query_embedding) as similarity,
    dc.metadata
  from public.document_chunks dc
  join public.documents d on d.id = dc.document_id
  where dc.user_id = match_user_id
    and d.user_id = match_user_id
    and dc.embedding is not null
    and d.status = 'ready'
    and (match_document_ids is null or dc.document_id = any(match_document_ids))
  order by dc.embedding <=> query_embedding
  limit least(greatest(match_count, 1), 20);
$$;

create or replace function public.match_semantic_memories(
  query_embedding vector(1536),
  match_user_id uuid,
  match_count int default 5
)
returns table (
  memory_id uuid,
  content text,
  category text,
  similarity float,
  metadata jsonb
)
language sql
stable
as $$
  select
    sm.id as memory_id,
    sm.content,
    sm.category,
    1 - (sm.embedding <=> query_embedding) as similarity,
    sm.metadata
  from public.semantic_memories sm
  where sm.user_id = match_user_id
    and sm.is_active = true
    and sm.embedding is not null
  order by sm.embedding <=> query_embedding
  limit least(greatest(match_count, 1), 20);
$$;
