-- =============================================================================
-- Migration: init_core_schema  (Phase 1 – MVC Core)
-- Blueprint: single organization, single application role (HR).
-- No company_id / tenant_id / memberships / multi-tenant logic.
--
-- Tables: users, jobs, candidates, resumes, applications
-- Later phases add: ai_tasks, job_requirements, candidate_skills,
-- resume_chunks (pgvector), evaluations, review_records, interviews, audit_logs.
-- =============================================================================


-- -----------------------------------------------------------------------------
-- Shared helper: keep updated_at current on every UPDATE
-- -----------------------------------------------------------------------------
create or replace function public.set_updated_at()
returns trigger
language plpgsql
set search_path = ''
as $$
begin
  new.updated_at = now();
  return new;
end;
$$;


-- -----------------------------------------------------------------------------
-- users: one HR profile per Supabase Auth identity. No password column.
-- -----------------------------------------------------------------------------
create table public.users (
  id          uuid primary key references auth.users (id) on delete cascade,
  email       text not null unique,
  full_name   text,
  created_at  timestamptz not null default now(),
  updated_at  timestamptz not null default now()
);

comment on table public.users is 'HR user profile; id matches auth.users.id.';

create trigger users_set_updated_at
  before update on public.users
  for each row execute function public.set_updated_at();

-- Automatically create a profile row when a new Supabase Auth user is created.
create or replace function public.handle_new_auth_user()
returns trigger
language plpgsql
security definer
set search_path = ''
as $$
begin
  -- HR accounts sign in with email; skip identities without one (e.g. phone-only).
  if new.email is null then
    return new;
  end if;

  insert into public.users (id, email, full_name)
  values (new.id, new.email, new.raw_user_meta_data ->> 'full_name')
  on conflict (id) do nothing;
  return new;
end;
$$;

create trigger on_auth_user_created
  after insert on auth.users
  for each row execute function public.handle_new_auth_user();

-- Backfill profiles for any auth users that already exist.
insert into public.users (id, email, full_name)
select id, email, raw_user_meta_data ->> 'full_name'
from auth.users
where email is not null
on conflict (id) do nothing;


-- -----------------------------------------------------------------------------
-- jobs
-- -----------------------------------------------------------------------------
create table public.jobs (
  id               uuid primary key default gen_random_uuid(),
  created_by       uuid not null references public.users (id),
  title            text not null check (length(trim(title)) > 0),
  description      text,
  department       text,
  location         text,
  employment_type  text check (employment_type in
                     ('full_time', 'part_time', 'contract', 'internship', 'temporary')),
  experience_min   smallint check (experience_min >= 0),
  experience_max   smallint check (experience_max >= 0),
  status           text not null default 'draft' check (status in
                     ('draft', 'published', 'paused', 'closed', 'archived')),
  created_at       timestamptz not null default now(),
  updated_at       timestamptz not null default now(),

  constraint jobs_experience_range_chk
    check (experience_min is null or experience_max is null or experience_min <= experience_max)
);

create index jobs_created_by_idx on public.jobs (created_by);
create index jobs_status_idx     on public.jobs (status);
create index jobs_created_at_idx on public.jobs (created_at desc);

create trigger jobs_set_updated_at
  before update on public.jobs
  for each row execute function public.set_updated_at();


-- -----------------------------------------------------------------------------
-- candidates (collect only what recruitment needs)
-- -----------------------------------------------------------------------------
create table public.candidates (
  id             uuid primary key default gen_random_uuid(),
  full_name      text not null check (length(trim(full_name)) > 0),
  email          text,
  phone          text,
  location       text,
  profile_notes  text,
  created_at     timestamptz not null default now(),
  updated_at     timestamptz not null default now()
);

-- One candidate record per email (case-insensitive); email is optional.
create unique index candidates_email_unique_idx
  on public.candidates (lower(email))
  where email is not null;

create index candidates_created_at_idx on public.candidates (created_at desc);

create trigger candidates_set_updated_at
  before update on public.candidates
  for each row execute function public.set_updated_at();


-- -----------------------------------------------------------------------------
-- resumes: file lives in private Supabase Storage; only metadata + path here.
-- -----------------------------------------------------------------------------
create table public.resumes (
  id                 uuid primary key default gen_random_uuid(),
  candidate_id       uuid not null references public.candidates (id) on delete cascade,
  storage_path       text not null unique,
  original_filename  text not null,
  mime_type          text not null check (mime_type in (
                       'application/pdf',
                       'application/vnd.openxmlformats-officedocument.wordprocessingml.document')),
  file_size_bytes    bigint check (file_size_bytes > 0),
  checksum           text,
  version            integer not null default 1 check (version > 0),
  extracted_text     text,
  parsed_data        jsonb,
  processing_status  text not null default 'uploaded' check (processing_status in
                       ('uploaded', 'queued', 'extracting', 'parsing', 'indexing',
                        'completed', 'failed', 'needs_review')),
  created_at         timestamptz not null default now(),
  updated_at         timestamptz not null default now(),

  constraint resumes_candidate_version_key unique (candidate_id, version),
  -- Lets applications verify the resume belongs to the same candidate.
  constraint resumes_id_candidate_key unique (id, candidate_id)
);

create index resumes_candidate_id_idx       on public.resumes (candidate_id);
create index resumes_processing_status_idx  on public.resumes (processing_status);

create trigger resumes_set_updated_at
  before update on public.resumes
  for each row execute function public.set_updated_at();


-- -----------------------------------------------------------------------------
-- applications: one candidate applying to one job with a specific resume.
-- -----------------------------------------------------------------------------
create table public.applications (
  id            uuid primary key default gen_random_uuid(),
  job_id        uuid not null references public.jobs (id),
  candidate_id  uuid not null references public.candidates (id) on delete cascade,
  resume_id     uuid,
  status        text not null default 'submitted' check (status in
                  ('submitted', 'screening', 'hr_review', 'shortlisted', 'interview',
                   'offer', 'hired', 'rejected', 'withdrawn')),
  applied_at    timestamptz not null default now(),
  reviewed_at   timestamptz,
  reviewed_by   uuid references public.users (id) on delete set null,
  created_at    timestamptz not null default now(),
  updated_at    timestamptz not null default now(),

  constraint applications_job_candidate_key unique (job_id, candidate_id),
  -- The submitted resume must belong to the applying candidate.
  constraint applications_resume_candidate_fkey
    foreign key (resume_id, candidate_id) references public.resumes (id, candidate_id)
);

create index applications_job_id_idx        on public.applications (job_id);
create index applications_candidate_id_idx  on public.applications (candidate_id);
create index applications_resume_id_idx     on public.applications (resume_id);
create index applications_reviewed_by_idx   on public.applications (reviewed_by);
create index applications_status_idx        on public.applications (status);
create index applications_applied_at_idx    on public.applications (applied_at desc);

create trigger applications_set_updated_at
  before update on public.applications
  for each row execute function public.set_updated_at();


-- -----------------------------------------------------------------------------
-- Lock down the public Data API.
-- The FastAPI backend connects directly to Postgres (table owner) and is not
-- affected. RLS with NO policies means the anon/authenticated keys cannot read
-- or write these tables through Supabase's auto-generated REST/GraphQL API.
-- This is NOT multi-tenant isolation.
-- -----------------------------------------------------------------------------
alter table public.users        enable row level security;
alter table public.jobs         enable row level security;
alter table public.candidates   enable row level security;
alter table public.resumes      enable row level security;
alter table public.applications enable row level security;
