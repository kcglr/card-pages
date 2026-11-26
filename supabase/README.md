# Pullfolio accounts on Supabase

This folder holds the database side of accounts (docs/SITE-PLAN.md §2, §6,
Phase B). Each person's binder is one row in a `binders` table, holding the
same file that GitHub sync writes today. The page talks to it straight from
the browser with `search/collection-supabase.js`. There is no server of ours.

**Status (2026-11-17):** the project exists
(`https://jdorbiqrfeuoeaekowkw.supabase.co`, Free plan). Its URL and
publishable key are in `search/account.js`. The page side is built: sign-in,
the account panel in My binder and "Delete my data". Since r21
(2026-11-26) it shows on every device. Still to do in the dashboard: parts 2, 3 and 5
below. **Run `schema.sql` again after every change to it.** The latest change
added the deletion mark and `ping()`.

**Decided (2026-11-17):**

- Supabase holds the accounts, on the Free plan (friends and family, no
  subscription).
- Google is the only way to sign in for now, left in Testing.
- Signing in is only for saving. Searching and flipping through binders
  never needs it.
- "Delete my data" stops every device.
- GitHub sync stays, under "Advanced".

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

A free project **pauses after a week without use**. While paused, saving
shows a server error. Open the project in the dashboard and click Restore.
A daily GitHub Action keeps it awake (see "Staying awake" below).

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
- **`delete_my_binder()`:** "Delete my data". It replaces your binder with a
  mark that holds no cards (see "How Delete my data stops every device").
- **`ping()`:** answers "pong" and touches nothing. It's the one thing
  visitors who aren't signed in may call, for the daily keep-alive.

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
     `http://localhost:8000/**`. After Google, the page asks to come back
     to its own address without the query, for example
     `https://kcglr.github.io/card-pages/`. Supabase sends people only to
     addresses on this list. For any other, it falls back to the Site URL.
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

**Where the sign-in is kept.** The page keeps the session (an access token
good for an hour, and a refresh token) in the browser's localStorage, as
supabase-js does. All of kcglr.github.io shares that storage: every Pages
site of the account could read it. They are all yours, so that's fine as
long as none of them runs someone else's scripts.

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
  -- B's "Delete my data" marks only B's own row (B had no binder: false).
  if public.delete_my_binder() then raise exception 'FAILED: B deleted a binder'; end if;

  -- A visitor who isn't signed in can't even look, and may only ping.
  reset role;
  perform set_config('request.jwt.claims', '', true);
  set local role anon;
  begin
    select count(*) into n from public.binders;
    raise exception 'FAILED: visitors can read the binders table';
  exception when insufficient_privilege then
    null;  -- no rights at all, as it should be
  end;
  begin
    perform public.delete_my_binder();
    raise exception 'FAILED: visitors can call delete_my_binder()';
  exception when insufficient_privilege then
    null;
  end;
  if public.ping() is distinct from 'pong' then raise exception 'FAILED: ping() didn''t answer'; end if;

  -- A's binder is still there and unchanged.
  reset role;
  select version into v from public.binders where user_id = alice;
  if v is distinct from 1 then raise exception 'FAILED: A''s binder changed (version %)', v; end if;

  -- A deletes their data: a mark with no cards, one version up.
  perform set_config('request.jwt.claims', json_build_object('sub', alice, 'role', 'authenticated')::text, true);
  set local role authenticated;
  if not public.delete_my_binder() then raise exception 'FAILED: A''s delete found no binder'; end if;
  reset role;
  select version into v from public.binders where user_id = alice and not (doc ? 'copies') and (doc ->> 'cleared')::bigint = 2;
  if v is distinct from 2 then raise exception 'FAILED: A''s binder wasn''t replaced by the mark'; end if;

  -- Clean up.
  delete from public.binders where user_id in (alice, bora);
end $$;

select 'two-account test passed' as result;
```

Once Google sign-in is on, repeat it the real way: two Google accounts in
two browsers. B's binder must never show A's cards.

## Signing in (`search/account.js`)

- **Only to save.** Searching and flipping through binders never needs an
  account. My binder works without one, as before, kept in this browser.
  Accounts show on every device (since r21; until then only after
  `?accounts=1` was opened once on a device). `?accounts=0` hides them on
  that device, remembered, and the page is then exactly as before;
  `?accounts=1` shows them again. While signed in they always show.
- **Where it is.** A "Sign in" button in the top bar, between My binder and
  EN/TR. Once signed in, it shows your Google picture (or your initial) with
  a dot for how saving is going: green saved, amber saving, red not saved,
  grey offline. It opens a dropdown under it; nothing about the account is
  in the page itself.
  - Signed out: "Save your binder", a line, "Continue with Google" and the
    privacy note.
  - Signed in: your name and email, how saving is going ("Saved · 2 min
    ago"; "Couldn't save · Try again" is the only "Save now" left), Sign out
    and Delete my data. Their questions show inside the dropdown.
  - "Advanced: sync with GitHub" at its foot opens the GitHub panel in My
    binder.
- **The picture.** Only an address on Google's own picture host
  (`https://lh3.googleusercontent.com/…`) is kept, from the session's
  `avatar_url` or `picture`, and it's shown with
  `referrerpolicy="no-referrer"`. Anything else falls back to the initial.
- **Google, through Supabase, with PKCE.** "Sign in with Google" sends the
  page to Supabase, which passes the person on to Google. Supabase then sends
  them back to the page with a one-time code. Only the tab that started the
  sign-in holds the secret needed to trade that code for a session, so a
  code in someone else's link is useless.
- **The session stays.** The access token lasts an hour. The page refreshes
  it before it runs out, and when Supabase refuses it. Tabs share one
  sign-in.
- **Signing out empties this device.** Sign out first saves anything the
  account hasn't got yet, then clears My binder here (its cards and saved
  daily prices; the weekly market history still draws the charts) and ends
  the sign-in on this device. Every open tab shows the empty binder.
  Signing in again brings the binder back from the account. GitHub sync,
  if it was on here, is turned off too, or it would bring the cards back.
  - If that save can't finish (offline, an error), nothing is cleared. The
    card says "Your latest changes aren't in your account yet" and offers
    Download a backup, Sign out anyway (the changes are lost on this device)
    and Stay signed in.
  - Signed out by Supabase (the sign-in ran out, or signed out everywhere):
    the binder here is cleared only if everything in it was saved. If not,
    it stays, with "You were signed out. Sign in again to save your
    changes, or download a backup."
  - How it knows: after each good save, this device keeps a fingerprint of
    the binder it sent (`pullfolio.account.at`, `sig`). A binder that
    differs from it has unsaved changes.
  - Without an account (never signed in), nothing changes: My binder lives
    in this browser, as before. Cards added while signed out stay, and go
    into the account on the next sign-in.
- **Saved daily prices stay on each device.** They never go to the account,
  so a binder stays far below the 10 MB limit (plan §2.3). Backups still
  include them.

## How "Delete my data" stops every device

1. On the device where you click it:
   - `delete_my_binder()` replaces the binder with a mark that holds no
     cards, `{ format, version, deletedAt, cleared }`, and raises the version
     by one;
   - the binder on this device is cleared, with its saved prices;
   - GitHub sync is turned off here, because it would bring every card back.
     The file in your GitHub repo isn't touched;
   - the sign-in ends on every device (Supabase's global sign-out).
2. Every device remembers the version it last synced at. Another device that
   synced before the deletion is still signed in for up to an hour. If it
   reads the mark in that time, it finds `cleared` above its own version.
   It clears its copy instead of uploading it again, and signs out. If it was
   signed out first, the same happens the next time anyone signs in to that
   account there.
3. A device that never synced this account reads the mark as "no binder
   yet". Its first save replaces the mark and carries `cleared` along. So if
   someone starts a new binder on a new device, an old device still knows
   its cards were deleted. It clears them and takes the new binder.

What it doesn't do:

- **It doesn't delete the sign-in itself.** That needs the service key, so it
  can't run in the page. It would take a small server-side function, for
  example a Supabase Edge Function. Until then, delete a person's sign-in by
  hand under **Authentication → Users** if they ask. The cascade then removes
  their row too.
- **It doesn't reach a device that is offline for good.** That device's copy
  stays in its browser until it next syncs this account.

## Staying awake (free plan)

`.github/workflows/keepalive.yml` runs once a day. It calls `ping()` with
only the publishable key, the same one that is in the page. No secret is
stored in GitHub, and none may be: the secret key skips every row rule.

Until `schema.sql` (with `ping()`) has been run, the Action only warns: the
project answers "no such function", which still shows it's up. It fails,
and GitHub emails you, when the project doesn't answer at all, for example
because it's already paused. Restore it in the dashboard, and the next day's
run passes again.

There's no automatic backup of the database here. A backup job would need
the secret key in GitHub. Instead, every device keeps its own copy of the
binder, and **Download my data** saves a backup file.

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
| The binder was deleted after this device last synced | `deleted` |
| Anything else, including a paused project | `server` |

The sign-in token and the key travel only in request headers, never in an
address. When Supabase refuses an expired token, the client asks the
sign-in module for a fresh one and tries once more.

## Still to do

- **In the dashboard:** run `schema.sql` (part 2), turn on Google (part 3)
  and run the two-account test (part 5).
- **The two-account test the real way**, with two Google accounts in two
  browsers.
- **Deleting the sign-in itself:** a small server-side function, as above.
- **Move Google out of Testing.** The `?accounts=1` gate is gone (r21), so
  everyone sees Sign in, but while Google is in Testing only the test users
  (part 3) can sign in; anyone else gets Google's "Access blocked" page.
  Either add each person as a test user (up to 100) or publish the app on
  Google's OAuth consent screen (Audience, Publish app). The console says
  whether publishing needs a review; asking only for email and profile
  usually doesn't.

## Using the client

```js
var account = PullfolioAccount.create();      // search/account.js
var client = new PullfolioSupabase.Client(
  PullfolioAccount.PROJECT,                    // { url, anonKey }
  function (refused) { return account.accessToken(refused); } // a token, or a promise of one; "" if signed out
);
client.seen = function () { return account.seen(userId); };   // the version this device last synced at
PullfolioSync.run(client, local, take);       // as GitHub sync does; local() gives history: null
client.remove();                               // delete_my_binder(): the mark
```
