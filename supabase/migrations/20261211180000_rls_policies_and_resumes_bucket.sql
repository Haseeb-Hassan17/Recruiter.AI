-- =============================================================================
-- Migration: rls_policies_and_resumes_bucket  (Phase 0)
-- Single organization, single role (HR) => every authenticated user is HR.
-- RLS was already enabled on all tables in init_core_schema; here we add explicit
-- policies for the `authenticated` role and a private Storage bucket for resumes.
-- The FastAPI backend connects as table owner and bypasses RLS; these policies
-- only govern direct access with a Supabase anon/authenticated key.
-- `anon` gets no policies => no access.
-- =============================================================================

-- ---------------------------------------------------------------------------
-- users: HR can read all profiles and update only their own.
-- (Inserts happen via the handle_new_auth_user trigger; deletes cascade from auth.)
-- ---------------------------------------------------------------------------
create policy users_select_authenticated on public.users
  for select to authenticated using (true);

create policy users_update_own on public.users
  for update to authenticated
  using ((select auth.uid()) = id)
  with check ((select auth.uid()) = id);

-- ---------------------------------------------------------------------------
-- jobs / candidates / resumes / applications: full CRUD for HR.
-- ---------------------------------------------------------------------------
create policy jobs_all_authenticated on public.jobs
  for all to authenticated using (true) with check (true);

create policy candidates_all_authenticated on public.candidates
  for all to authenticated using (true) with check (true);

create policy resumes_all_authenticated on public.resumes
  for all to authenticated using (true) with check (true);

create policy applications_all_authenticated on public.applications
  for all to authenticated using (true) with check (true);

-- ---------------------------------------------------------------------------
-- Private Storage bucket for resumes (PDF/DOCX, max 10 MB).
-- Downloads go through signed URLs created by the backend.
-- ---------------------------------------------------------------------------
insert into storage.buckets (id, name, public, file_size_limit, allowed_mime_types)
values (
  'resumes',
  'resumes',
  false,
  10485760,
  array[
    'application/pdf',
    'application/vnd.openxmlformats-officedocument.wordprocessingml.document'
  ]
)
on conflict (id) do update
  set public = false,
      file_size_limit = excluded.file_size_limit,
      allowed_mime_types = excluded.allowed_mime_types;

create policy resumes_bucket_select on storage.objects
  for select to authenticated using (bucket_id = 'resumes');

create policy resumes_bucket_insert on storage.objects
  for insert to authenticated with check (bucket_id = 'resumes');

create policy resumes_bucket_update on storage.objects
  for update to authenticated
  using (bucket_id = 'resumes') with check (bucket_id = 'resumes');

create policy resumes_bucket_delete on storage.objects
  for delete to authenticated using (bucket_id = 'resumes');
