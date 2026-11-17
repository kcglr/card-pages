# Pullfolio accounts on Supabase

This folder holds the database side of accounts (docs/SITE-PLAN.md §2, §6,
Phase B). Each person's binder is one row in a `binders` table, holding the
same file that GitHub sync writes today. The page talks to it straight from
the browser with `search/collection-supabase.js`. There is no server of ours.

**Status (2026-11-17): nothing is set up yet.** These are the steps for you,
the owner. Nothing here has been created, and no account exists.

**Assumed, not yet decided.** This follows the plan's recommendations, which
you haven't confirmed yet (§9, decisions 1–3):

- Supabase holds the accounts.
- Google is the first way to sign in. Email links come later, with our own
  email sender.
- GitHub sync stays, moved under "Advanced".

If any of these changes, this folder changes with it.

---

## 1. Make the project

1. Go to supabase.com and sign up. Signing up with GitHub is fine.
2. Click **New project**.
   - **Organization:** your personal one, on the **Free** plan.
   - **Name:** `pullfolio`, or the new name once there is one (§3).
   - **Database password:** click Generate and keep it in your password
     manager. The site never needs it.
   - **Region:** **Central EU (Frankfurt)**. It can't be changed later, and
     the privacy plan (§5) assumes the EU. If the form only offers broad
     areas, open the full list and pick Frankfurt (`eu-central-1`).
   - **Security options**, if asked: leave the Data API on, using the
     `public` schema. That's the default.
3. Wait a minute or two while it starts.

A free project **pauses after a week without use**. While paused, sync
shows a server error. Open the project in the dashboard and click Restore.
Pro ($25 a month) doesn't pause. The plan moves there before going public.

## 2. Make the table: run `schema.sql`

1. In the project, open **SQL Editor** and start a **New query**.
2. Paste the whole of `supabase/schema.sql` and click **Run**. It should say
   "Success. No rows returned".
3. Check it worked:
   - **Table Editor** lists `binders`, and it doesn't say "RLS disabled".
   - The **Policies** page (under Authentication or Database, depending on
     the dashboard's version) shows one rule, "own binder", on `binders`.

What it makes:

- **The `binders` table:** one row per person. The binder file goes in
  `doc`, and a `version` number goes up by one with every save.
- **A row rule (row-level security):** a signed-in person can read, add,
  change or delete only their own row. Visitors who aren't signed in can't
  touch the table at all.
- **Checks:** the database refuses anything that isn't a Pullfolio binder,
  and anything over 10 MB.
- **`save_binder(doc, expected_version)`:** the one way the site saves (see
  "How saving works" below).
- **`delete_my_binder()`:** deletes your own row, for "Delete my data".

It's safe to run again whenever the file changes. One limit: running it
again doesn't change the columns of a table that already exists.

## 3. Turn on Google sign-in

This takes two websites: Google's, to make a sign-in "client", and
Supabase's, to use it.

**In Google Cloud** (console.cloud.google.com):

1. Make a new project, named `Pullfolio`.
2. Open **Google Auth Platform**. Older screens call it "OAuth consent
   screen".
   - **Branding:** app name `Pullfolio`, your email as the support and
     contact address.
   - **Audience:** External. Leave it in **Testing** for now. In Testing,
     only the Google accounts you add as test users (up to 100) can sign in.
     That fits "friends first" (§9, decision 8).
   - **Data access:** only the basic `openid`, `email` and `profile`. These
     need no review from Google.
3. Open **Clients**, then **Create client**, and choose **Web application**.
   - **Authorized JavaScript origins:** `https://kcglr.github.io` and
     `http://localhost:8000`.
   - **Authorized redirect URIs:** the callback address Supabase shows on its
     Google page (next part). It looks like
     `https://<your-project-ref>.supabase.co/auth/v1/callback`.
4. Copy the **Client ID** and **Client secret**.

**In Supabase:**

1. Go to **Authentication → Sign In / Providers → Google**. Turn it on,
   paste the Client ID and Client secret, and save. The client secret lives
   only here. It never goes in the repo or the page.
2. Go to **Authentication → URL Configuration**.
   - **Site URL:** `https://kcglr.github.io/card-pages/`
   - **Redirect URLs:** add `https://kcglr.github.io/card-pages/**` and
     `http://localhost:8000/**`.
3. Other ways to sign in stay off for now:
   - **Email** (password sign-in) off. The plan has no passwords, and email
     links wait for our own email sender (§2.4, Phase C). Do the two-account
     test in part 5 first, in case the dashboard needs Email on to add test
     users.
   - **Anonymous sign-ins** off. That's the default.

When the site moves to its own address (§3), add that address in all three
places: the Google origins, the Site URL and the Redirect URLs.

## 4. The keys: which one is safe in the page

Find them under **Project Settings → API Keys**. Older screens put them under
"API". Newer projects show "Publishable" and "Secret" keys, and keep the old
ones under "Legacy API keys". Either kind works.

| Key | Where it may go |
|---|---|
| **Project URL** (`https://<ref>.supabase.co`) | Anywhere. It's an address. |
| **anon public** key, or the newer **publishable** key (`sb_publishable_…`) | **Safe in the page and the repo.** On its own it can do nothing to binders. Every request also needs a person's sign-in, and the row rule then limits them to their own row. |
| **service_role** key, or the newer **secret** key (`sb_secret_…`) | **Never leaves the dashboard.** It skips every row rule: anyone holding it can read or delete every binder. Not in the page, the repo, a chat, a screenshot or a GitHub Action. |
| Database password, Google client secret | Never leave your password manager and the dashboard. |

`collection-supabase.js` refuses any key that isn't the public one, so a
service key pasted by mistake is never sent. If a secret key does leak,
make a new one on the same settings page and delete the old one.

## 5. The two-account test

This checks that one person can't read or change another's binder. Run it
now, and again before every release that touches accounts (§6). It runs
entirely in the SQL Editor and leaves nothing behind.

1. Go to **Authentication → Users → Add user → Create new user**. Make two
   test users, for example `pullfolio-test-a@example.com` and
   `pullfolio-test-b@example.com`, with any password, and tick **Auto
   Confirm User**. Copy each one's **User UID**.
2. Open a new query in the **SQL Editor** and paste the script below. Put
   the two UIDs in place of the `PASTE-…` text, then click **Run**.
3. It should end with **two-account test passed**. If it stops with
   `FAILED: …`, don't open accounts to anyone until that's fixed.
4. Delete the two test users afterwards, from the same Users page.

```sql
-- Pullfolio two-account test (supabase/README.md, part 5).
-- It acts as user A, then as user B, then as a visitor who isn't signed in.
-- It only touches these two users' rows, and removes them at the end.
do $$
declare
  alice  uuid := 'PASTE-USER-A-UID-HERE';
  bora   uuid := 'PASTE-USER-B-UID-HERE';
  binder jsonb := '{"format": "pullfolio-collection", "version": 1, "copies": [], "removed": [], "settings": {}}';
  n      bigint;
  v      bigint;
begin
  delete from public.binders where user_id in (alice, bora);

  -- A signs in and saves a binder.
  perform set_config('request.jwt.claims', json_build_object('sub', alice, 'role', 'authenticated')::text, true);
  set local role authenticated;
  v := public.save_binder(binder, 0);
  if v is distinct from 1 then raise exception 'FAILED: A could not save (got %)', v; end if;

  -- B signs in and tries to read, change, delete and overwrite A's binder.
  reset role;
  perform set_config('request.jwt.claims', json_build_object('sub', bora, 'role', 'authenticated')::text, true);
  set local role authenticated;
  select count(*) into n from public.binders;
  if n <> 0 then raise exception 'FAILED: B can see % binder(s)', n; end if;
  update public.binders set version = version + 1 where user_id = alice;
  get diagnostics n = row_count;
  if n <> 0 then raise exception 'FAILED: B changed A''s binder'; end if;
  delete from public.binders where user_id = alice;
  get diagnostics n = row_count;
  if n <> 0 then raise exception 'FAILED: B deleted A''s binder'; end if;
  begin
    insert into public.binders (user_id, doc) values (alice, binder);
    raise exception 'FAILED: B wrote a binder in A''s name';
  exception
    when insufficient_privilege then
      null;  -- refused by the row rule, as it should be
    when unique_violation then
      raise exception 'FAILED: B got as far as writing a binder in A''s name';
  end;
  if public.save_binder(binder, 1) is not null then raise exception 'FAILED: B''s save reached A''s binder'; end if;
  if public.delete_my_binder() then raise exception 'FAILED: B deleted a binder'; end if;

  -- A visitor who isn't signed in can't even look.
  reset role;
  perform set_config('request.jwt.claims', '', true);
  set local role anon;
  begin
    select count(*) into n from public.binders;
    raise exception 'FAILED: visitors can read the binders table';
  exception when insufficient_privilege then
    null;  -- no rights at all, as it should be
  end;

  -- A's binder is still there and unchanged. Then clean up.
  reset role;
  select version into v from public.binders where user_id = alice;
  if v is distinct from 1 then raise exception 'FAILED: A''s binder changed (version %)', v; end if;
  delete from public.binders where user_id in (alice, bora);
end $$;

select 'two-account test passed' as result;
```

Once the sign-in module exists, repeat it the real way: two Google accounts
in two browsers. B's binder must never show A's cards.

## How saving works

- **The version number is GitHub's `sha` by another name.** When the page
  reads the row, it notes the version, say 7. When it saves, it calls
  `save_binder(doc, 7)`.
  - If the row is still at 7, the binder is saved and becomes version 8.
  - If another device saved in between, the row is already at 8. Nothing is
    saved, and the answer is `null`: a conflict.
  - The very first save sends 0. It adds the row only if there isn't one
    yet.
- **On a conflict, the page reads again, merges and saves.** The merge is
  the one GitHub sync already uses: the newest edit wins for each card, and
  removals stick. `Sync.run()` in `collection-sync.js` does the retrying.
  `collection-supabase.js` only has to answer `check()`, `read()` and
  `write()`, as the GitHub client does.
- **Two saves at the same moment can't both win.** The database handles them
  one after the other, so the second one sees the new version and gets the
  conflict.

Errors reach the page as the same kinds GitHub sync uses:

| What happened | Kind |
|---|---|
| No network | `offline` |
| Not signed in, sign-in expired or refused (401, 403) | `token` |
| Too many requests (429) | `rate` |
| Another device saved first (`save_binder` returned null) | `conflict` |
| Not a binder, or over 10 MB | `format` |
| More than one row came back: the row rule is off | `public` |
| Anything else, including a paused project | `server` |

The sign-in token and the key travel only in request headers, never in an
address. When Supabase refuses an expired token, the client asks the
sign-in module for a fresh one and tries once more.

## Still to build

- **The sign-in module** (a new file in `search/`). It handles Google sign-in
  through Supabase's sign-in API, keeps the session, refreshes the token, and
  hands `collection-supabase.js` the function that gives the current token.
  It also needs `index.html` to load `collection-supabase.js` after
  `collection-sync.js`.
- **The account panel in `collection.js`**, shown only with `?accounts=1`
  (§7 Phase B):
  - "Signed in as …";
  - Sign out;
  - Download my data (the backup file);
  - Delete my account.

  The GitHub panel moves under "Advanced". New text goes in `i18n.js`.
- **"Delete my data" must stop every device** (decided 2026-11-17). Today
  another signed-in device would upload its copy again on its next sync.
  The plan:
  - `delete_my_binder()` leaves a mark instead of removing the row: no binder
    data, just "deleted at", with the version raised;
  - a device whose sync finds that mark clears its own copy instead of
    merging, and signs out;
  - the page also calls Supabase's sign-out for all devices.

  This changes `schema.sql` (the row may hold the mark instead of a binder)
  and the client's `read()`.
- **Signing in only to save** (decided 2026-11-17): searching and flipping
  through binders never needs an account.
- **Deleting the sign-in itself.** That needs the service key, so it can't
  run in the page. It needs a small server-side function (for example a
  Supabase Edge Function) that checks the caller's token and deletes their
  sign-in. The cascade then deletes the binder row. Until that exists:
  - "Delete my data" can call `delete_my_binder()`;
  - you delete the sign-in by hand under **Authentication → Users**.
- **Stop syncing the saved daily prices** before accounts open (§2.3), so a
  binder stays far below the 10 MB limit.
- **The two-account test against the real project**, part 5 above.

## Using the client (for the sign-in module)

```js
var client = new PullfolioSupabase.Client(
  { url: "https://<ref>.supabase.co", anonKey: "<anon or publishable key>" },
  function (refused) { return signIn.accessToken(refused); } // a token, or a promise of one; "" if signed out
);
PullfolioSync.run(client, local, take); // the same call GitHub sync makes
client.remove();                         // delete_my_binder()
```
