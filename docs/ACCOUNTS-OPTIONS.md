# Accounts and storage: is Supabase the right choice?

**Checked on 17 November 2026**, against each provider's own pricing and
documentation pages unless a line says otherwise. Prices and limits change
often, so check again on the day you sign up.

> This is a technical comparison, not legal or tax advice. The KVKK, GDPR
> and tax points need a lawyer's and an accountant's (mali müşavir) view
> before public sign-ups or the first sale.

What we need (docs/SITE-PLAN.md §2, §9; supabase/README.md):

- Google sign-in, used only to save a binder, never to browse.
- One binder per person: a JSON file of a few KB to a few MB.
- Only that person can read or write it.
- No server of our own. The site stays static, plain JavaScript, no build
  step.
- "Delete my data" stops every device.
- EU data location, GDPR and KVKK.
- Later: a paid plan, sold by a seller based in Turkey.

---

## Short version

**Recommendation: stay with Supabase.** Keep the free plan while testing
with friends. Move to Pro ($25 a month) before sign-ups open to everyone.
Sell the paid plan later through a merchant of record that pays out to
Turkey: **Paddle** or **Polar**. Keep **Neon** in mind as the way out if
Supabase ever stops fitting.

The facts that decide it:

1. **Supabase is the only option that fits the design as it stands.** The
   page talks straight to Postgres. A row rule keeps each person to their own
   row. Google sign-in works from a static page. The schema, the save
   function and the client (`supabase/schema.sql`,
   `search/collection-supabase.js`, with tests) are already written. Every
   other option means rewriting that, and most mean writing server code.
2. **The free plan is fine for testing, not for the public.** It pauses after
   a week without use and has no backups. Pro removes the pause, keeps 7 days
   of daily backups, and covers 100,000 signed-in people a month. Browsing
   visitors never count, because only saving needs a sign-in.
3. **The EU side is covered.** The database, sign-ins and backups stay in
   the region we pick (Frankfurt). Supabase publishes a data processing
   agreement with the EU standard clauses. For KVKK, no provider I checked
   offers the Turkish standard contract. That step is the same work whichever
   platform we pick.
4. **It's easy to leave.** Supabase is open source (Apache-2.0) and the data
   is plain Postgres. Neon now has a REST API in the same style, with the
   same kind of row rules, so our client would move with modest changes.
5. **Payments don't decide the platform.** Stripe doesn't take businesses
   based in Turkey, and Lemon Squeezy is closing. Paddle and Polar both pay
   out to Turkey. Either one tells the site about a subscription through a
   webhook. On Supabase that's a small Edge Function, which writes a "plan"
   the row rules can check.

**What would change the answer:**

- Wanting everything with one company, at the lowest cost, and being willing
  to write and secure our own small sign-in API → Cloudflare Workers + D1 +
  Better Auth.
- Supabase raising prices sharply, or changing its free plan or Pro terms →
  Neon.
- A lawyer saying the data must stay in Turkey → PocketBase on a server in
  Turkey. That means running our own server.

---

## Comparison

"MAU" is a monthly active user: someone who signs in, or whose sign-in
renews, in that month.

| Option | Free tier | Paid, as it grows | Static page, no server of ours | EU data | Backups | Way out | Verdict |
|---|---|---|---|---|---|---|---|
| **Supabase** | 50k MAU, 500 MB database, 5 GB egress. **Pauses after 1 week idle.** No backups | Pro $25/mo: 100k MAU, 8 GB, 250 GB egress, then $0.00325/MAU | **Yes.** Row rules in Postgres; Google sign-in in the page | Frankfurt, Ireland, Paris, Stockholm | Pro: daily, 7 days. PITR $100/mo | Open source; plain Postgres | **Pick** |
| **Firebase** (Auth + Firestore) | No pausing. Firestore 1 GiB and daily read/write quotas; Auth 50k MAU (third-party figures) | Blaze, pay as you go. About $0.0055/MAU over 50k (third-party) | Yes for data. Server code (Functions) needs Blaze | Firestore can be EU. Sign-in data appears to be US-only | Export needs Blaze | Closed; no self-host | Weaker fit: 1 MiB per document |
| **Cloudflare** Workers + D1 + Better Auth | 100k requests/day, D1 5M rows read and 100k written a day, 5 GB. Queries stop at the cap | $5/mo: 10M requests, 25B rows read, 50M written. No per-user fee | **No.** We write and run the sign-in API in a Worker | D1 `eu` jurisdiction guarantees EU | Time Travel, 7 days free, 30 paid | Better Auth is open source; data is SQLite | Runner-up |
| **Neon** + Managed Better Auth + Data API | 60k MAU, 1 GB/project, 100 CU-hours. Sleeps after 5 min, wakes on request | Launch, usage-based, no minimum; up to 1M MAU | **Yes.** REST API with row rules, like Supabase | Frankfurt | Free: 6 h history. Launch: up to 7 days | Plain Postgres; sign-ins live in our own database | Best way out; young |
| **Appwrite Cloud** | 75k MAU, 2 GB storage, 500k reads and 250k writes a month. **Pauses after 1 week idle; deleted after 90 days paused** | Pro $25/mo: 200k MAU, then $3 per 1,000 | Yes. Per-document rules. Sign-in cookies need a custom domain for Safari | Frankfurt | Pro: daily, 7 days | Open source (BSD-3) | Fine, but less fit |
| **PocketBase** (our own server) | Free software; the server costs money | One server; we scale it | **No.** It is a server we run | Wherever we put it, even Turkey | Ours to run | Open source (MIT); one file of SQLite | Only if data must stay in Turkey |
| **Convex** | 1M function calls/month, 0.5 GB, 1 GB egress | Starter pay-as-you-go; Pro $25 per developer | Partly. Server functions in TypeScript, deployed with its command-line tool | Dublin | Free: none. Pro: daily | Self-host under FSL (Apache-2.0 after 2 years) | Not a fit |

**Cost as it grows**, for sign-in and the base plan only. Storage stays small
next to this: a few GB at most.

| Signed-in people a month | Supabase | Appwrite | Firebase | Cloudflare + Better Auth | Neon | Clerk (sign-in only) |
|---|---|---|---|---|---|---|
| 1,000 | $0 (no backups, idle pause) or $25 | $0 (no backups, idle pause) or $25 | $0 | $0 | $0 | $0 |
| 50,000 | $25 | $25 | about $0, plus Firestore use | $0–5 | usage | $0–25 |
| 150,000 | about $188 ($25 + 50k × $0.00325) | $25 | about $550, plus Firestore use | $5 + usage | usage | about $1,925 |

**Dropped, in a line each:**

- **Clerk + a database:** sign-in only, so it adds a second company. Its data
  is US-hosted with no EU region. Its billing runs only on Stripe, which
  doesn't serve Turkey. Past 50,000 people it costs $0.02 each.
- **Turso + Better Auth:** a database with no per-person rules, so it needs a
  server of ours anyway. Supabase is buying Turso (announced 2 October 2026).
- **InstantDB:** Instant Cloud closed sign-ups and shuts down on
  31 August 2027.
- **Auth0, WorkOS, Kinde:** sign-in only, like Clerk; we'd still need
  storage.
- **AWS Amplify / Cognito:** far more setup than one person needs here.
- **GitHub sync only:** stays as an option under "Advanced", as already
  decided.

---

## Supabase

**Limits and price** ([pricing](https://supabase.com/pricing))

- **Free:** 2 active projects, 50,000 MAU, 500 MB database, 1 GB files,
  5 GB egress plus 5 GB cached, 500,000 Edge Function calls. Logs kept 1 day.
  No backups.
- **The pause:** "Free projects are paused after 1 week of inactivity." The
  dashboard can restore it. The docs say there's a 1-year window to restore,
  but a screenshot on the same page shows "90 Days Remaining". After the
  window you can still download the backup file
  ([upgrading](https://supabase.com/docs/guides/platform/upgrading)).
- **Going over on Free:** first a grace period, then restrictions. That can
  mean a paused project, a read-only database, or HTTP 402 answers
  ([billing FAQ](https://supabase.com/docs/guides/platform/billing-faq)).
- **Pro, $25 a month:** 100,000 MAU, 8 GB disk, 250 GB egress, 100 GB files,
  2 million Edge Function calls. Includes $10 of compute, enough for the
  smallest instance. No pausing. Daily backups kept 7 days. Logs kept 7 days.
- **Past Pro's quotas:** $0.00325 per MAU, $0.125 per GB of disk, $0.09 per
  GB of egress. A **spend cap is on by default**, so there are no surprise
  bills.
- **Extras:** point-in-time recovery is $100 a month per 7 days. A custom
  domain is $10 a month
  ([price](https://supabase.com/docs/guides/platform/manage-your-usage/custom-domains)).
  Team is $599 a month and not needed.
- **What runs out first on Free is egress, not storage.** Each full read sends
  the whole binder. 5 GB is about 17,000 reads of a 300 KB binder. `check()`
  only reads the version number, so it costs almost nothing.

**Sign-in**

- **Google from a static page works.** Use the redirect
  (`signInWithOAuth`) or Google's own button with `signInWithIdToken`
  ([Google guide](https://supabase.com/docs/guides/auth/social-login/auth-google)).
- **Google's consent screen shows `<ref>.supabase.co`** unless you add the
  $10 custom domain. Branding the app in Google's console also helps.
- **Apple** works too, but needs the $99-a-year Apple Developer account.
- **Email links** need our own email sender. The built-in one sends 2 emails
  an hour for the whole project
  ([rate limits](https://supabase.com/docs/guides/auth/rate-limits)).

**Per-person data**

- **Row-level security in Postgres**, as `schema.sql` already does. The
  two-account test in `supabase/README.md` checks it.
- **"Delete my data" on every device:**
  - `signOut({ scope: 'global' })` ends every session.
  - Access tokens already handed out still work until they expire, 1 hour by
    default ([sign-out](https://supabase.com/docs/guides/auth/signout),
    [sessions](https://supabase.com/docs/guides/auth/sessions)).
  - The planned "deleted" mark covers that hour: a device that finds it
    clears its copy instead of uploading.
  - Deleting the sign-in itself needs the secret key. That means a small
    Edge Function, as the README says.

**Backups, export, leaving**

- Pro keeps daily backups for 7 days. They can't be downloaded directly
  ([backups](https://supabase.com/docs/guides/platform/backups)).
- On Free, Supabase recommends regular exports with the CLI's `db dump`.
  - Do that from your own computer. The database password must not go into a
    GitHub Action.
  - Each person can also always "Download my data".
- **Open source, Apache-2.0** ([GitHub](https://github.com/supabase/supabase)).
  It can run on your own server with Docker. That self-hosted copy has no
  managed backups or multiple projects
  ([self-hosting](https://supabase.com/docs/guides/self-hosting)).
- **Sign-ins are rows in our own database** (`auth.users`), so they leave
  with a database dump.

**EU, GDPR, KVKK**

- **EU regions:** Frankfurt `eu-central-1`, Ireland, Paris, Stockholm.
  - Pick the exact region, not "Europe".
  - The broad "Europe" choice can land in London or Zurich, which aren't in
    the EU ([regions](https://supabase.com/docs/guides/platform/regions)).
- **What stays in the region:** the database, sign-in data, files and
  backups.
- **What may be handled outside it:** account and billing data, support
  access, and telemetry. Logs are kept in the EU.
- **Who you contract with:** Supabase Pte. Ltd. (Singapore), with
  Supabase, Inc. (US) for support. Transfers use the EU standard clauses
  ([data residency FAQ](https://supabase.com/legal/privacy-resources/data-residency-and-transfers-faq)).
- **DPA:** published at [supabase.com/legal/dpa](https://supabase.com/legal/dpa).
  I couldn't confirm whether it's accepted with the terms or must be signed
  and sent back. Ask privacy@supabase.com.
- **Nothing about Turkey or KVKK** on Supabase's pages.

**Work and reliability**

- **Our work is mostly done:** schema, rule, save function and REST client,
  with tests. Still to build: the sign-in module and the account panel.
  Later, two small Edge Functions: delete the sign-in, and take payment
  webhooks.
- **Running it:** nothing to patch or keep up. Watch the free pause while
  testing.
- **The company:** in October 2026 it raised $150 million and agreed to buy
  Turso ([announcement](https://supabase.com/blog/supabase-is-acquiring-turso)).
  It isn't going away soon.

**Paid tier fit**

- A payment webhook goes to an Edge Function. It checks the signature and
  writes `plan` and `paid_until` to a table.
- People can read their own row there but never write it. The row rules and
  the page read it.
- Polar lists a Supabase helper package (`@polar-sh/supabase`). I didn't
  open its docs.

---

## Firebase (Auth + Firestore)

Firebase's own pages refused to load from here (HTTP 403 for every Google
page), so most numbers below come from third-party summaries and search
snippets of Google's docs. **Check them on firebase.google.com before
relying on them.**

**Limits and price**

- **Spark (free):** Firestore 1 GiB stored, 50,000 reads, 20,000 writes and
  20,000 deletes a day ([summary](https://www.activepieces.com/blog/firebase-pricing-2026-plans-costs-and-free-limits.md)).
  Over the quota, that product stops answering until the daily reset. Nothing
  pauses for being idle.
- **Sign-in:** 50,000 MAU free, then a tiered rate from about $0.0055 per
  MAU ([summary](https://blog.logto.io/firebase-authentication-pricing)).
- **Blaze (pay as you go)** keeps the free quotas and bills beyond them.
  Reported Firestore rates: $0.06 per 100k reads and $0.18 per 100k writes.
- **Server code (Cloud Functions) needs Blaze**, and so does file storage
  since February 2026
  ([storage FAQ](https://firebase.google.com/docs/storage/faqs-storage-changes-announced-sept-2024)).
  Payment webhooks would need Blaze.

**Fit**

- **Google sign-in from a static page:** yes, with the JS SDK from Google's
  CDN.
- **Per-person data:** Security Rules (`request.auth.uid == userId`).
- **A Firestore document holds at most 1 MiB** (already noted in SITE-PLAN
  §2.1). A big binder must be split across documents, so the sync changes.
- **Revoking every session needs the Admin SDK**, which runs on a server
  ([manage sessions](https://firebase.google.com/docs/auth/admin/manage-sessions)).

**EU, GDPR, KVKK**

- **Firestore** can live in the EU (`eur3`, or one European region). The
  location can't change later
  ([locations](https://firebase.google.com/docs/firestore/enterprise/locations)).
- **Sign-in data appears to have no region choice and to sit in the US.**
  That rests on older answers and a
  [feature request](https://firebase.uservoice.com/forums/948424-general/suggestions/46591651-firebase-authentication-for-eu);
  I couldn't confirm it on a current official page.
- **Google is a processor under the Cloud Data Processing Addendum**
  ([Firebase privacy](https://firebase.google.com/support/privacy)).

**Leaving:** closed source, no self-host. A managed export needs Blaze.
Lock-in is the highest of all the options.

**Verdict:** cheap and reliable, but it means rewriting the sync around
small documents, and sign-in data probably sits in the US. Not better than
Supabase for us.

---

## Cloudflare: Workers + D1 + Better Auth

The site is already meant to move to Cloudflare (SITE-PLAN §3). This would
put accounts there too.

**Limits and price**

- **Workers Free:** 100,000 requests a day, 10 ms of CPU each
  ([Workers pricing](https://developers.cloudflare.com/workers/platform/pricing/)).
- **D1 Free:** 5 million rows read and 100,000 written a day, 5 GB in all,
  500 MB per database
  ([D1 pricing](https://developers.cloudflare.com/d1/platform/pricing/),
  [limits](https://developers.cloudflare.com/d1/platform/limits/)).
  - Since 1 September 2026, **queries fail once a daily cap is hit**, until
    00:00 UTC
    ([changelog](https://developers.cloudflare.com/changelog/post/2026-09-01-d1-free-tier-limit-enforcement/)).
- **Workers Paid, $5 a month:** 10 million requests, then $0.30 per million.
  D1 includes 25 billion rows read and 50 million written a month, and 5 GB,
  then $0.75 per GB-month. 10 GB per database.
- **No per-user fee at all.** At large numbers it is the cheapest by far.

**Fit**

- **Not "no server of ours".** Better Auth is a library that runs inside our
  Worker. We'd write that Worker and keep it up:
  - the Google sign-in;
  - sessions;
  - CORS;
  - the save-with-version check;
  - delete;
  - rate limits.
- **The per-person rule** would be our own code (`WHERE user_id = ?`), not
  something the database enforces. A bug there exposes binders.
- **A D1 row holds at most 2 MB, and one SQL statement at most 100 KB.** A
  binder bigger than that must be split, or kept in KV or R2.
- **Better Auth:** open source (MIT), with Google, Apple and email-link
  sign-in. I couldn't open its official Cloudflare page (404). Third-party
  guides show it working with D1 ([example](https://flaviocopes.com/better-auth-astro-cloudflare/)).
- **Needs a build step** for the Worker: npm and Wrangler. Not for the site
  itself.

**Backups, EU, leaving**

- **Time Travel** restores to any point in the last 7 days (Free) or 30 days
  (Paid), with nothing to set up
  ([Time Travel](https://developers.cloudflare.com/d1/reference/time-travel/)).
- **EU:** a database made with the `eu` jurisdiction runs and stores data
  only in the EU. A location hint like `weur` is only a wish
  ([data location](https://developers.cloudflare.com/d1/configuration/data-location/)).
- **DPA:** applies to self-serve accounts. The EU page shows version 6.4, from
  3 April 2026 ([DPA](https://www.cloudflare.com/cloudflare-customer-dpa/)).
- **Leaving:** the data is SQLite and Better Auth is open source. Low
  lock-in, apart from the Workers code.

**Paid tier fit:** easy. The webhook is one more route in the same Worker.

**Verdict:** the runner-up. Cheapest, one company, great network. But it
costs the most of our own code, and the security of every binder rests on
that code.

---

## Neon + Managed Better Auth + Data API

In 2026 Neon grew from a Postgres host into something close to Supabase:
sign-in, a REST "Data API", file storage and functions. Databricks bought
Neon in 2025
([report](https://siliconangle.com/2025/05/14/databricks-buys-serverless-database-startup-neon-reported-1b/)).

**Limits and price** ([pricing](https://neon.com/pricing))

- **Free:**
  - 1 GB per project, 100 CU-hours of compute, 5 GB egress;
  - sign-in for up to 60,000 MAU;
  - 6 hours of history to restore from.
- **Running out:** running out of compute or egress stops the database until
  next month. Running out of storage blocks writes. "None of these limits
  delete your data."
- **No week-long pause.** The database sleeps after 5 minutes idle and wakes
  on the next request, a short delay.
- **Launch:** pay for what you use, no monthly minimum. Neon gives about $15
  a month as typical for a small database. Up to 1 million MAU, history up to
  7 days.

**Fit**

- **Data API:** REST calls at `/rest/v1/…` in PostgREST style
  ([Data API](https://neon.com/docs/data-api/get-started)).
  - The browser sends the person's token.
  - Postgres row rules decide what they reach. The API "has no permission
    layer of its own".
  - **This is the same shape as our Supabase client.** `auth.uid()` becomes
    `auth.user_id()`, and the tokens last about 15 minutes.
- **Sign-in:** Managed Better Auth, with Google
  ([overview](https://neon.com/docs/auth/overview)).
  - **Sign-ins live in our own database** (the `neon_auth` schema), so they
    move with it.
  - The quick starts are React and Next.js. I found no plain-JavaScript guide,
    so loading its client without a build step is unverified.
- **Frankfurt** has Postgres, sign-in and the newer products
  ([regions](https://neon.com/docs/introduction/regions)).
- **Young:** storage, functions and the AI gateway were in beta from July
  2026 and reached general availability in September
  ([post](https://neon.com/blog/neon-backend-is-beta)). Pages disagree on
  whether sign-in is still "beta".
- **DPA:** Neon says it is GDPR compliant, ISO 27001 and SOC 2. I didn't find
  the DPA page.

**Verdict:** the best escape hatch. Not the first choice yet: it's months
old, and the no-build-step client is unproven.

---

## Appwrite Cloud

**Limits and price** ([pricing](https://appwrite.io/pricing))

- **Free:**
  - 2 projects, 75,000 MAU;
  - 500,000 reads and 250,000 writes a month;
  - 2 GB storage, 5 GB bandwidth;
  - no backups; logs kept 1 hour.
- **Hitting a limit** freezes the project: the console goes read-only.
- **The pause:** free projects pause after 1 week without use. Since
  29 June 2026, a project left paused for 90 days is deleted with everything
  in it ([changelog](https://appwrite.io/changelog/entry/2026-06-29)).
- **Pro, $25 a month:**
  - 200,000 MAU, then $3 per 1,000;
  - 150 GB storage, 2 TB bandwidth;
  - daily backups kept 7 days;
  - no pausing;
  - a budget cap is available.

**Fit**

- **Per-document permissions;** the web SDK works from a page.
- **Safari blocks Appwrite's sign-in cookie** unless the API sits on our own
  domain. The other fix is its token-based sign-in
  ([OAuth fixes](https://appwrite.io/blog/post/fixing-oauth2-issues-in-appwrite-cloud)).
- **Frankfurt** is one of six regions
  ([regions](https://appwrite.io/blog/post/native-databases-all-appwrite-cloud-regions)).
- **Open source** (BSD-3) and self-hostable with Docker
  ([GitHub](https://github.com/appwrite/appwrite)).
- **DPA:** not on the pricing page; not checked further.

**Verdict:**

- More free sign-ins, and a cheaper bill past 100,000 people.
- But it means a full rewrite of our client.
- Its free pause can now delete a project.
- Its documents aren't plain Postgres.

---

## PocketBase (self-hosted)

- **What it is:** one Go program with SQLite inside ([site](https://pocketbase.io/)).
  - Sign-in by email or OAuth2, including Google.
  - Rules per record, live updates, files.
- **Open source (MIT).** Version 0.42.3. The README warns: "full backward
  compatibility is not guaranteed before reaching v1.0.0"
  ([GitHub](https://github.com/pocketbase/pocketbase)).
- **The catch:** it's a server we rent and run. We'd handle updates, TLS,
  backups, monitoring and outages ourselves.
- **The one strong point:** it can run on a server **in Turkey**. Stored data
  then never leaves the country, which could remove the KVKK transfer step
  for the database. EU visitors' data would then go to Turkey, which has no
  EU adequacy decision; that's a GDPR question for the lawyer.

**Verdict:** only if a lawyer says the data should stay in Turkey.

---

## Convex

- **Free:** 1 million function calls a month, 0.5 GB of database, 1 GB
  egress, no backups ([pricing](https://www.convex.dev/pricing)).
  - Over the limits, deployments can be disabled until the next window.
- **Pro:** $25 per developer a month, with daily backups.
- **EU region** in Dublin since 6 February 2026, on all plans
  ([changelog](https://ship.convex.dev/changelog/eu-region-hosting-dublin)).
- **The catch:** everything is written as Convex functions in TypeScript,
  deployed with its command-line tool.
  - Sign-in is Convex Auth or a third party
    ([auth](https://docs.convex.dev/auth)).
  - Its live-sync model is more than we need for one file per person.
- **Self-host:** under FSL-1.1, which becomes Apache-2.0 two years after
  each release
  ([licence](https://github.com/get-convex/convex-backend)).

**Verdict:** not a fit for a no-build, one-file-per-person site.

---

## KVKK and GDPR: the same for every option

- **Every hosted option stores data outside Turkey**, so KVKK's rules on
  sending data abroad apply (SITE-PLAN §5).
  - Turkey's standard contract has its own fixed text, separate from the EU
    clauses.
  - It must be signed and reported to the Authority within 5 business days
    ([KVKK standard contracts](https://kvkk.gov.tr/Icerik/7991/Standard-Contracts)).
- **None of the providers checked publishes a KVKK standard contract.**
  Google Cloud and Cloudflare publish EU clauses only. Supabase, Neon and
  Appwrite mention nothing for Turkey.
  - So: **ask Supabase before going public** whether they'll sign the KVKK
    contract (privacy@supabase.com).
  - The same question goes to the payment provider and the email sender.
- **The EU side** is covered by each provider's DPA with the EU standard
  clauses, plus the EU region.

---

## Payments for a seller in Turkey

| Provider | Works for a seller in Turkey? | Fee per sale | Notes |
|---|---|---|---|
| **Stripe** (direct) | **No.** Turkey isn't on Stripe's country list ([global](https://stripe.com/global)) | – | Only through a company abroad, such as a US LLC via Stripe Atlas. Costs and US tax filings not checked |
| **Stripe Managed Payments** (merchant of record) | **No.** Turkey isn't a supported business location ([eligibility](https://docs.stripe.com/payments/managed-payments/eligibility)) | – | |
| **Lemon Squeezy** | **No.** No new sign-ups; it stops processing on 31 March 2027 ([home](https://www.lemonsqueezy.com/)) | – | It sends sellers to Stripe Managed Payments, which doesn't take Turkey |
| **Paddle** (merchant of record) | **Yes.** Turkey isn't on the unsupported list ([countries](https://www.paddle.com/help/start/intro-to-paddle/which-countries-are-supported-by-paddle)) | 5% + 50¢ ([pricing](https://www.paddle.com/pricing)) | Sole traders skip business checks. A domain review of the live site comes first. Prices under $10 need a custom deal |
| **Polar** (merchant of record) | **Yes.** Turkey is listed for payouts through Stripe Connect Express ([countries](https://polar.sh/docs/merchant-of-record/supported-countries)) | 5% + 50¢, **+1.5% for non-US cards** ([fees](https://polar.sh/docs/merchant-of-record/fees)) | Payouts carry Stripe's fees: $2 a month, 0.25% + $0.25 each, 0.25–1% to change currency. Individuals only if Stripe Connect Express offers "individual" in Turkey: check |
| **Dodo Payments** (merchant of record) | **Yes.** Türkiye is listed for sign-up and payouts, individuals included ([countries](https://docs.dodopayments.com/miscellaneous/accepted-countries-and-territories)) | 4% + 40¢, +1.5% international, +0.5% subscriptions ([pricing](https://dodopayments.com/pricing)) | Its own page contradicts itself on small-payout fees. A SWIFT payout is $25 |
| **Creem** (merchant of record) | **Yes.** Turkey is listed with no restriction ([countries](https://docs.creem.io/merchant-of-record/supported-countries)) | 3.9% + 40¢, no international-card fee ([pricing](https://www.creem.io/pricing)) | Bank payouts cost 7 EUR/USD or 1%. A newer, smaller company |
| **iyzico** (Turkish payment provider) | **Yes, but you are the seller.** It needs a company: the tax plate (vergi levhası) must match the payout account | Not confirmed | Subscriptions are an add-on: free for 3 months, then 199 TL ([docs](https://docs.iyzico.com/en/products/subscription)). Foreign cards and currencies not confirmed. You handle VAT and invoices for every buyer |

**What this means**

- **A merchant of record is the right tool here.** It is the legal seller to
  each buyer, and it handles VAT in every country, refunds and chargebacks.
  You deal with one company, not with each buyer's tax office.
- **Paddle** is the most established. Its 50¢ per sale is heavy on a small
  monthly price.
- **Polar** costs about the same once its non-US card fee is added.
- **iyzico** suits only buyers in Turkey paying in TL.
- **Before the first sale, ask a mali müşavir:**
  - whether you need a şahıs şirketi to receive this income;
  - how payouts from abroad are taxed.

**How a subscription unlocks features (any platform)**

1. **Checkout runs on the provider's page or pop-up.** Paddle.js and Polar
   checkout links both work from a static site.
2. **The provider sends a signed webhook** to server code:
   - a Supabase Edge Function;
   - a Cloudflare Worker route;
   - Firebase Functions, which need Blaze;
   - Appwrite Functions;
   - Convex HTTP actions.
3. **That code checks the signature** and writes `plan` and `paid_until`
   for that person. Only that code can write those fields.
4. **The row rules and the page read `plan`.** For example, a larger size
   limit, or the share link, for paying members.
5. **Polar:** listen for `customer.state_changed`. It carries the full set of
   active subscriptions, and migrated subscriptions don't send
   `subscription.active`
   ([events](https://polar.sh/docs/integrate/webhooks/events)).

---

## What I couldn't verify

- **Firebase:** every Google page answered 403 from here. Its free quotas,
  sign-in prices, sign-in data location and DPA scope come from third-party
  summaries and search snippets.
- **Supabase restore window:** the docs text says 1 year, a screenshot on
  the same page says 90 days. Also unconfirmed: whether the DPA is accepted
  with the terms or must be signed.
- **Better Auth on Cloudflare:** the official page returned 404. The setup
  comes from third-party guides.
- **Neon:**
  - whether sign-in is still beta;
  - whether its client loads without a build step;
  - its DPA.
- **Appwrite's DPA.**
- **Paddle:** how it pays out to Turkey (bank wire, currency).
- **Polar:** whether Stripe Connect Express takes individuals in Turkey.
- **iyzico:**
  - foreign cards;
  - currencies;
  - whether a şahıs şirketi qualifies;
  - fees.
- **KVKK:** whether any provider will sign the Turkish standard contract.
  Nothing was found published.
- **Stripe Atlas:** costs not checked.

---

## Sources (checked 2026-11-17)

**Supabase:**
[pricing](https://supabase.com/pricing),
[billing FAQ](https://supabase.com/docs/guides/platform/billing-faq),
[paused projects](https://supabase.com/docs/guides/platform/upgrading),
[backups](https://supabase.com/docs/guides/platform/backups),
[regions](https://supabase.com/docs/guides/platform/regions),
[data residency and transfers FAQ](https://supabase.com/legal/privacy-resources/data-residency-and-transfers-faq),
[DPA](https://supabase.com/legal/dpa),
[GDPR guide](https://supabase.com/docs/guides/security/gdpr-compliance),
[Google sign-in](https://supabase.com/docs/guides/auth/social-login/auth-google),
[auth rate limits](https://supabase.com/docs/guides/auth/rate-limits),
[sessions](https://supabase.com/docs/guides/auth/sessions),
[sign-out](https://supabase.com/docs/guides/auth/signout),
[custom domains](https://supabase.com/docs/guides/platform/custom-domains) and
[their price](https://supabase.com/docs/guides/platform/manage-your-usage/custom-domains),
[self-hosting](https://supabase.com/docs/guides/self-hosting),
[GitHub (licence)](https://github.com/supabase/supabase),
[Turso acquisition](https://supabase.com/blog/supabase-is-acquiring-turso).

**Firebase:**
[pricing](https://firebase.google.com/pricing) (refused, 403),
[2026 pricing summary (third party)](https://www.activepieces.com/blog/firebase-pricing-2026-plans-costs-and-free-limits.md),
[Auth pricing summary (third party)](https://blog.logto.io/firebase-authentication-pricing),
[Storage needs Blaze](https://firebase.google.com/docs/storage/faqs-storage-changes-announced-sept-2024),
[manage sessions](https://firebase.google.com/docs/auth/admin/manage-sessions),
[Firestore locations](https://firebase.google.com/docs/firestore/enterprise/locations),
[privacy and DPA](https://firebase.google.com/support/privacy),
[EU sign-in data request](https://firebase.uservoice.com/forums/948424-general/suggestions/46591651-firebase-authentication-for-eu).

**Cloudflare:**
[Workers pricing](https://developers.cloudflare.com/workers/platform/pricing/),
[D1 pricing](https://developers.cloudflare.com/d1/platform/pricing/),
[D1 limits](https://developers.cloudflare.com/d1/platform/limits/),
[D1 data location](https://developers.cloudflare.com/d1/configuration/data-location/),
[D1 Time Travel](https://developers.cloudflare.com/d1/reference/time-travel/),
[D1 free limits enforced](https://developers.cloudflare.com/changelog/post/2026-09-01-d1-free-tier-limit-enforcement/),
[DPA](https://www.cloudflare.com/cloudflare-customer-dpa/),
[Pages to Workers](https://developers.cloudflare.com/workers/static-assets/migrate-from-pages/),
[Better Auth on Workers (third party)](https://flaviocopes.com/better-auth-astro-cloudflare/).

**Neon:**
[pricing](https://neon.com/pricing),
[Managed Better Auth](https://neon.com/docs/auth/overview),
[Data API](https://neon.com/docs/data-api/get-started),
[regions](https://neon.com/docs/introduction/regions),
[backend beta and GA](https://neon.com/blog/neon-backend-is-beta),
[Databricks deal (news)](https://siliconangle.com/2025/05/14/databricks-buys-serverless-database-startup-neon-reported-1b/).

**Appwrite:**
[pricing](https://appwrite.io/pricing),
[paused projects deleted after 90 days](https://appwrite.io/changelog/entry/2026-06-29),
[regions](https://appwrite.io/blog/post/native-databases-all-appwrite-cloud-regions),
[OAuth and cookies](https://appwrite.io/blog/post/fixing-oauth2-issues-in-appwrite-cloud),
[GitHub (licence)](https://github.com/appwrite/appwrite).

**Others:**
[PocketBase](https://pocketbase.io/) and
[its GitHub](https://github.com/pocketbase/pocketbase);
[Convex pricing](https://www.convex.dev/pricing),
[Convex EU region](https://ship.convex.dev/changelog/eu-region-hosting-dublin),
[Convex auth](https://docs.convex.dev/auth),
[Convex licence](https://github.com/get-convex/convex-backend);
[Clerk pricing](https://clerk.com/pricing),
[Clerk security (no EU region)](https://clerk.com/security);
[Turso pricing](https://turso.tech/pricing);
[InstantDB shutdown](https://www.instantdb.com/pricing).

**Payments:**
[Stripe countries](https://stripe.com/global),
[Stripe Managed Payments eligibility](https://docs.stripe.com/payments/managed-payments/eligibility),
[Lemon Squeezy shutdown](https://www.lemonsqueezy.com/),
[Lemon Squeezy countries](https://docs.lemonsqueezy.com/help/getting-started/supported-countries),
[Paddle countries](https://www.paddle.com/help/start/intro-to-paddle/which-countries-are-supported-by-paddle),
[Paddle pricing](https://www.paddle.com/pricing),
[Paddle business verification](https://www.paddle.com/help/start/account-verification/what-is-business-verification),
[Paddle domain approval](https://www.paddle.com/help/start/account-verification/what-is-domain-approval),
[Polar countries](https://polar.sh/docs/merchant-of-record/supported-countries),
[Polar fees](https://polar.sh/docs/merchant-of-record/fees),
[Polar webhook events](https://polar.sh/docs/integrate/webhooks/events),
[Dodo countries](https://docs.dodopayments.com/miscellaneous/accepted-countries-and-territories),
[Dodo pricing](https://dodopayments.com/pricing),
[Creem countries](https://docs.creem.io/merchant-of-record/supported-countries),
[Creem pricing](https://www.creem.io/pricing),
[iyzico subscriptions](https://docs.iyzico.com/en/products/subscription),
[iyzico Start](https://www.iyzico.com/en/iyzico-start).

**KVKK:**
[transfer abroad](https://www.kvkk.gov.tr/Icerik/2053/Yurtdisina-Aktarim),
[standard contracts](https://kvkk.gov.tr/Icerik/7991/Standard-Contracts).
