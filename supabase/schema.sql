-- Pullfolio accounts: one binder per person, in Supabase's Postgres.
-- docs/SITE-PLAN.md §2.3 (storage), §6 (security), Phase B.
--
-- Run all of it in the dashboard's SQL Editor (supabase/README.md). It is
-- safe to run again after a change: the table is made only if it's missing,
-- and the checks, the rule, the functions and the rights are replaced.
-- (Running it again does not change the columns of a table that already
-- exists. A column change needs its own ALTER TABLE.)
--
-- The page talks to this through Supabase's REST API with the public (anon)
-- key and the signed-in person's access token
-- (search/collection-supabase.js). Anyone can read that key in the page, so
-- what it can do is decided entirely here.


-- ---------------------------------------------------------------------------
-- 1. The table: one row per person.
--
--    user_id     the person's sign-in. Deleting the sign-in deletes the
--                binder with it (on delete cascade).
--    doc         the binder file: the same one the GitHub sync writes and a
--                backup holds (format "pullfolio-collection"). After
--                "Delete my data", a mark with no cards instead (part 5).
--    version     goes up by one with every save. It plays the part of
--                GitHub's file sha: a save names the version it started from.
--    updated_at  when it was last saved.
-- ---------------------------------------------------------------------------
create table if not exists public.binders (
  user_id    uuid primary key references auth.users (id) on delete cascade,
  doc        jsonb not null,
  version    bigint not null default 1,
  updated_at timestamptz not null default now()
);

-- The database checks what it's sent, however it arrives (plan §6): a binder
-- file, at most 10 MB as text, and a version from 1 up. save_binder() checks
-- the first two itself with clearer errors; these also catch a client that
-- writes to the table directly. coalesce() matters: a check that comes out
-- null counts as passed, and a doc with no "format" would give null.
alter table public.binders drop constraint if exists binders_doc_is_binder;
alter table public.binders add constraint binders_doc_is_binder
  check (coalesce(doc ->> 'format', '') = 'pullfolio-collection');

alter table public.binders drop constraint if exists binders_doc_size;
alter table public.binders add constraint binders_doc_size
  check (octet_length(doc::text) <= 10485760);  -- 10 MB

alter table public.binders drop constraint if exists binders_version_from_1;
alter table public.binders add constraint binders_version_from_1
  check (version >= 1);

comment on table public.binders is
  'Pullfolio: one binder file per person. Saved through save_binder(); see supabase/schema.sql.';


-- ---------------------------------------------------------------------------
-- 2. Row-level security: a signed-in person reaches only their own row, for
--    reading, adding, changing and deleting alike. "using" filters the rows
--    they can see or touch; "with check" stops them writing a row with
--    someone else's user_id. auth.uid() is the user id in their access
--    token. Writing it as (select auth.uid()) lets Postgres work it out once
--    per query instead of once per row, as Supabase advises.
-- ---------------------------------------------------------------------------
alter table public.binders enable row level security;

drop policy if exists "own binder" on public.binders;
create policy "own binder" on public.binders
  for all
  to authenticated
  using ((select auth.uid()) = user_id)
  with check ((select auth.uid()) = user_id);


-- ---------------------------------------------------------------------------
-- 3. Who may touch the table at all. By default Supabase lets the anon and
--    authenticated roles do anything to a new table and leaves the rest to
--    row rules. Narrower is safer: visitors who aren't signed in get nothing,
--    and signed-in people get the four everyday operations, which the rule
--    above still limits to their own row. TRUNCATE in particular ignores row
--    rules, so only the owner keeps it.
-- ---------------------------------------------------------------------------
revoke all on table public.binders from public, anon, authenticated;
grant select, insert, update, delete on table public.binders to authenticated;


-- ---------------------------------------------------------------------------
-- 4. save_binder(doc, expected_version): the one way the site saves.
--
--    expected_version is the version this device last read, or 0 if it found
--    no row.
--      0, and no row yet            adds the row, at version 1
--      the row is at that version   replaces doc; version goes up by 1
--      anything else                changes nothing (another device saved
--                                   first, or the row was deleted)
--    Returns the new version, or null on a conflict. The page then reads the
--    row again, merges and calls this once more (Sync.run in
--    search/collection-sync.js).
--
--    Two saves at the same moment can't both win. Two inserts: the second
--    finds the first one's row and does nothing (on conflict do nothing).
--    Two updates: the second waits for the first, then no longer matches the
--    version.
--
--    SECURITY INVOKER: it runs with the caller's own rights, so the row rule
--    above applies inside it too. Not STRICT, because a null result must
--    only ever mean "conflict". The search_path is empty so nothing can be
--    slipped in ahead of the real tables; every name is written out in full.
--
--    A doc that isn't a binder, or is over 10 MB as text, is refused with
--    SQLSTATE 22023. The REST API answers that with HTTP 400 and
--    { "code": "22023" }, which the page reads as the sync error "format".
-- ---------------------------------------------------------------------------
create or replace function public.save_binder(doc jsonb, expected_version bigint)
returns bigint
language plpgsql
security invoker
set search_path = ''
as $$
declare
  me    uuid := auth.uid();
  saved bigint;
begin
  if me is null then
    raise exception 'sign in first' using errcode = '42501';
  end if;
  if coalesce(save_binder.doc ->> 'format', '') <> 'pullfolio-collection' then
    raise exception 'not a pullfolio binder' using errcode = '22023';
  end if;
  if octet_length(save_binder.doc::text) > 10485760 then
    raise exception 'binder over 10 MB' using errcode = '22023';
  end if;

  if coalesce(save_binder.expected_version, 0) = 0 then
    insert into public.binders (user_id, doc)
    values (me, save_binder.doc)
    on conflict (user_id) do nothing
    returning version into saved;
  else
    update public.binders as b
       set doc = save_binder.doc,
           version = b.version + 1,
           updated_at = now()
     where b.user_id = me
       and b.version = save_binder.expected_version
    returning b.version into saved;
  end if;

  return saved;  -- null: nothing saved, someone else got there first
end;
$$;

comment on function public.save_binder(jsonb, bigint) is
  'Saves the caller''s binder if it is still at expected_version (0: no row yet). Returns the new version, or null on a conflict.';


-- ---------------------------------------------------------------------------
-- 5. delete_my_binder(): "Delete my data" in the account panel.
--
--    It doesn't remove the row. It replaces the binder with a mark that
--    holds no cards:
--
--      { "format": "pullfolio-collection", "version": 1,
--        "deletedAt": "<when>", "cleared": <the row's new version> }
--
--    and raises the version by one. That is what stops the person's other
--    devices. Each device remembers the version it last synced at. One that
--    synced before the mark finds "cleared" above that, so it clears its own
--    copy and signs out instead of uploading the binder again
--    (search/collection-supabase.js). A device that never synced this
--    account reads the mark as "no binder yet", and its first save replaces
--    the mark, carrying "cleared" along so that older devices still know.
--
--    With no row yet, it adds the mark at version 1. Returns true if there
--    was a binder (not already a mark) to delete.
--
--    The sign-in itself (auth.users) can only be deleted with the service
--    key, so deleting the whole account needs a small server-side function
--    (supabase/README.md, "Still to build"). Deleting the sign-in deletes
--    this row too, through the cascade in part 1.
-- ---------------------------------------------------------------------------
create or replace function public.delete_my_binder()
returns boolean
language plpgsql
security invoker
set search_path = ''
as $$
declare
  me  uuid := auth.uid();
  had boolean;
begin
  if me is null then
    raise exception 'sign in first' using errcode = '42501';
  end if;
  select b.doc ? 'copies' into had
    from public.binders as b
   where b.user_id = me;

  insert into public.binders as b (user_id, doc, version, updated_at)
  values (me,
          jsonb_build_object('format', 'pullfolio-collection', 'version', 1,
                             'deletedAt', to_jsonb(now()), 'cleared', 1),
          1, now())
  on conflict (user_id) do update
     set doc = jsonb_build_object('format', 'pullfolio-collection', 'version', 1,
                                  'deletedAt', to_jsonb(now()), 'cleared', b.version + 1),
         version = b.version + 1,
         updated_at = now();

  return coalesce(had, false);
end;
$$;

comment on function public.delete_my_binder() is
  'Replaces the caller''s binder with a deletion mark (no cards) and raises its version, so other devices stop. Returns true if there was a binder.';


-- ---------------------------------------------------------------------------
-- 5b. ping(): answers "pong" and touches nothing. A free project pauses
--     after a week without use. A daily GitHub Action
--     (.github/workflows/keepalive.yml) calls this with only the public key,
--     so the project stays awake even in a week nobody opens the site.
-- ---------------------------------------------------------------------------
create or replace function public.ping()
returns text
language sql
stable
security invoker
set search_path = ''
as $$
  select 'pong'::text;
$$;

comment on function public.ping() is
  'Keep-alive for the free plan. Touches no table.';


-- ---------------------------------------------------------------------------
-- 6. Only signed-in people may call the two binder functions. Postgres lets
--    everyone (PUBLIC) run a new function, and Supabase adds anon as well.
--    ping() is the one thing visitors (anon) may call.
-- ---------------------------------------------------------------------------
revoke all on function public.save_binder(jsonb, bigint) from public, anon;
grant execute on function public.save_binder(jsonb, bigint) to authenticated;

revoke all on function public.delete_my_binder() from public, anon;
grant execute on function public.delete_my_binder() to authenticated;

revoke all on function public.ping() from public;
grant execute on function public.ping() to anon, authenticated;


-- ---------------------------------------------------------------------------
-- 7. Tell the REST API to pick up the new table and functions now.
-- ---------------------------------------------------------------------------
notify pgrst, 'reload schema';
