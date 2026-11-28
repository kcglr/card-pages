# Pullfolio as a site of its own: plan

Status (2026-11-17): a plan. Nothing here is built. The decisions in §9 are
open.

Today Pullfolio is a test site on GitHub Pages. To sync My binder you make a
private GitHub repo and a token, which is fine for you and too much for anyone
else. This plan turns it into a site people can just use: **sign in with
Google or an email link, and your binder is there on every device.** Searching
and browsing stay a fast static site, and the binder still works without an
account.

The prices and limits below were checked on 2026-11-17 (sources at the end).
They change, so check them again before paying for anything.

---

## 0. What depends on GitHub or someone else today

| Piece | Today | Why it matters for a public site |
|---|---|---|
| Hosting | GitHub Pages at `kcglr.github.io/card-pages` | GitHub says Pages isn't for running a business or SaaS. Every page under `kcglr.github.io` shares one origin, so any of them could read a token stored by this one. Soft limit of 100 GB of traffic a month, 1 GB per site. |
| Sync | Your own private repo and a fine-grained token (r12) | Most people won't make a repo and a token. |
| Catalog | PokéCottage's master-set files, rebuilt weekly by `catalog.yml` | Someone else's data, used without an agreement. |
| Card images | Linked straight from `pokecottagecdn.com` | Every visitor's images cost PokéCottage bandwidth. |
| Today's prices | PokéCottage's price worker (`pokecottage-prices.hello-cfb.workers.dev`) | All price traffic from a public site would land on their worker. |
| Price history | TCGCSV's daily archives (being built now) | Fine: TCGCSV says permission is implicit. |
| Market links | PriceCharting, Cardmarket, Collectr, eBay | Links only. Fine. |
| Your binder | IndexedDB in the browser, plus backups | Fine, and it stays. |

**Switch built 2026-11-17, not live yet:** the card list comes from TCGdex and
TCGCSV, pictures from TCGdex and TCGplayer, and prices from our own daily files
built from TCGCSV. Nothing comes from PokéCottage, and Chinese cards go. The
table above is the live site until the switch goes out
(docs/OWN-CATALOG-SWITCH.md).

The site today is 3,117 files and 81 MB: `data/` 51 MB, `links/` 10 MB,
`details/` 8 MB, plus the app. The price history adds one file per Pokémon,
26 MB in all (built 2026-11-17: 145 weeks for all 1,025 Pokémon).

## 1. What "a site of its own" means

**Goals**
- Sign in with Google or an email link. Your binder is on every device you
  sign in on. No repo, no token, no password to remember.
- Without an account it works as it does today: the binder lives in the
  browser, and backups move it.
- Its own address, which also gives it its own origin.
- Free while testing; a small, fixed monthly cost once it's public.
- Search and the binders stay static files, so a visit costs nothing.

**Not now:** payments, a marketplace, social features beyond a read-only link
to your binder, and phone apps.

## 2. Accounts and storage

### 2.1 Options compared

| Option | Sign-in | Storage | Server code we write | Cost | The catch |
|---|---|---|---|---|---|
| **A. Supabase** | Google, Apple and email link built in | Postgres, with row-level rules so each person can reach only their own row | None: the page talks to it directly | Free: 2 active projects, 500 MB each. **Pro $25/month**: 8 GB, no pausing, daily backups | Free projects **pause after a week without use**. The built-in email sender is for testing only (2 emails an hour for the whole project), so email links need our own sender. |
| **B. Cloudflare Workers + D1** | Not included: we build it or add a provider | SQLite, 5 GB free | A small API in a Worker | Free: 5 million rows read and 100,000 written a day (queries stop when a limit is hit). Paid from $5/month | The most code to write and keep up, and sign-in is ours to get right. |
| **C. Firebase** | Google, Apple, email link | Firestore documents | None | Free tier with daily quotas; no pausing | **A document holds at most 1 MiB.** A binder of about 1,300 cards wouldn't fit in one (fewer with saved daily prices), so the sync would have to change. |
| **D. GitHub sync only** | Your own token | Your own repo | None | Free | Only for people who'd make a repo and a token. |

### 2.2 Recommendation

**Supabase for accounts, Cloudflare for the site (§3) and our own data (§4).**

- One binder per person fits one row. Row-level rules let the page read and
  write it directly, with no server of our own to run or secure.
- Sign-in is done for us, including Google and email links.
- The free plan's pause doesn't matter while testing. Once the site is public
  it moves to Pro, which also brings daily backups.
- Cloudflare is the better home for the static site and the price files, and
  could later take over accounts too (option B) if Supabase stops fitting.

### 2.3 How it fits the code we have

Most of the sync is already built for r12, and it carries over:

- **What's stored is the binder file we already use** (collection plan §2.4),
  one row per person:

  ```sql
  create table binders (
    user_id    uuid primary key references auth.users on delete cascade,
    doc        jsonb not null,
    version    bigint not null default 1,
    updated_at timestamptz not null default now()
  );
  alter table binders enable row level security;
  create policy "own binder" on binders for all
    using (auth.uid() = user_id) with check (auth.uid() = user_id);
  ```

- **Saving checks a version, the way GitHub checks a file's `sha`.** A small
  SQL function `save_binder(doc, expected_version)` saves only if nobody
  saved in between and returns the new version. Otherwise it reports a
  conflict, and the sync reads again, merges and saves. `Sync.run()` already
  does exactly this.
- **`collection-sync.js` gets a second client** with the same three calls:
  `check()`, `read()` and `write()`. The merge (newest edit wins per card,
  removals stick), the 5-second save, the save when you leave the tab,
  retries and the status line all stay as they are.
- **The library:** `@supabase/supabase-js` from jsDelivr at a pinned version,
  or plain `fetch` to its REST endpoints. The site keeps having no build step.
- **First sign-in merges** this browser's binder into the account, just like
  the first GitHub sync. Someone using GitHub sync can sign in and their
  binder comes along.
- **Size:**
  - A copy is about 770 bytes in the file, most of it the two image links.
    So 5,000 cards is about 4 MB.
  - The prices the browser saves each day travel too, at about 34 bytes per
    card per day. For 500 cards that's about 6 MB a year, more than the cards
    themselves.
  - Once the market history files exist, the chart doesn't need those saved
    prices. So **stop syncing them before accounts open**, and a binder stays
    a few MB at most.

### 2.4 Signing in

- **Only to save.** Searching and flipping through binders never asks for an
  account. The sign-in button appears where saving starts (My binder).
- **Google** first: most people have an account, and it's free.
- **Email link:** you type your email and click the link it sends.
  - This needs our own email sender, such as Resend or Brevo, on a free plan.
  - It needs the domain (§3) for the sender records (SPF, DKIM).
- **Apple** later, if iPhone users ask. It needs an Apple Developer account at
  $99 a year.
- **No passwords** are ever stored.
- **On our own domain no other site shares the origin**, which fixes today's
  `kcglr.github.io` weakness.
- **An account panel**, where the sync panel is today:
  - "Signed in as …";
  - Sign out;
  - Download my data (the backup file);
  - Delete my account, which removes the row and the sign-in.

## 3. The address and hosting

**The name: Pullfolio is already taken in our own niche**
- **pullfolio.app** is a live trading-card binder site:
  - Its terms are dated 27 October 2026, three weeks before our name went
    live on 16 November.
  - It covers Pokémon (English and Japanese), One Piece, Lorcana and
    Riftbound.
  - It has paid plans, and its terms are governed by New York law.
- **The logos differ.** Theirs is a pink dotted binder with a cherry charm;
  ours is a card going into a red pocket. But the name and the idea are the
  same. Using a name someone already uses for the same kind of product
  invites confusion and trademark trouble, even without a registration.
- **There's also an Android app called "TCG Card Scanner: Pullfolio".** It's
  unclear whether it's the same team.
- **pullfolio.com is taken too.** It was a photo-sharing site for artists
  from 2009 to 2024. It now shows a closing notice, and the domain is still
  held, renewed to 2027.
- **Names with the .com and .app still unregistered on 2026-11-17:**
  - Binderden;
  - Pixbinder (a Mac photo-album app has that name);
  - Binderkin;
  - Sleevegrid;
  - Chasepocket ("Pocket" echoes Pokémon TCG Pocket).

  Avoid names with "-folio", "Holo-", "-dex", "Poké" or "Pocket", which
  rivals or Pokémon already use.
- **So: pick a new name before going public.** Before using one, check it:
  - in the trademark registers: TÜRKPATENT, EUIPO and USPTO;
  - in the app stores;
  - as a domain.

**Hosting: Cloudflare Pages at launch**
- Static hosting on the free plan, with a custom domain and Cloudflare's
  network in front.
- A site can have 20,000 files of up to 25 MiB each. Ours would be about
  4,150 with the price history (3,117 today plus one per Pokémon).
- Before launch, read Cloudflare's current plan terms on traffic and use.
- The weekly catalog job would deploy straight to Cloudflare instead of
  pushing to the `card-pages` repo.
- Until launch, GitHub Pages can stay as it is.

**Moving from the old address**
- `kcglr.github.io/card-pages` becomes a page that forwards to the new
  address, keeping `#my-binder` and the Pokémon in the link.
- **Browser storage doesn't move with it.** IndexedDB belongs to its origin,
  so a binder saved at `kcglr.github.io` won't be there on the new domain.
  The order that avoids losing anything:
  1. turn on accounts on the old address first;
  2. people sign in, and their binder goes to their account;
  3. then switch addresses, and they sign in again.

  For anyone who doesn't sign in, the forwarding page offers **Download
  backup** before it moves on.

## 4. The data we borrow

**Changed on 2026-11-17:** nothing from PokéCottage, since a paid service may
come later. The switch is built locally (docs/OWN-CATALOG-SWITCH.md). The
PokéCottage notes below are kept as the reasons.

- **Catalog (PokéCottage):** ask them before going public, and offer credit
  and a link.
  - **Their terms (no date given)** grant a revocable licence for personal,
    non-commercial use only. Copying, storing or redistributing their
    content needs their written consent. Our weekly copy of their card
    lists, published on our site, goes beyond that already.
  - **Their site lives on ads and affiliate links** (TCGplayer, eBay,
    Amazon). Our site shows their work without visitors reaching theirs. We
    do link each Pokémon's card list back to them, but credit isn't
    permission.
  - **Their image server and price worker are open to any site today.** The
    worker answers with `Access-Control-Allow-Origin: *`, and images load
    with any referrer. Either could be switched off by one Cloudflare
    setting.
  - If they say no, card data can come from TCGdex or TCGplayer's product
    data (via TCGCSV), with less detail on variants.
- **Safety net (built 2026-11-17, not published yet):** if PokéCottage stops
  answering, the site keeps working.
  - **Pictures:** `search/image-fallback.js` swaps a picture that fails to
    load for TCGplayer's picture of the same product.
  - **Prices:** `search/price-fallback.js` fills prices the service didn't
    answer with the latest weekly market price from `history/<key>.json`.
    The status line names that week's date, and those prices aren't saved
    as the day's prices.
  - **Catalog:** the weekly catalog job already keeps the last good files
    when downloads fail, and won't publish a catalog that shrank by more
    than 5%.
  - **What it can't cover:**
    - the 16,602 Chinese cards and the ~4% of other cards without a
      TCGplayer id keep a broken picture;
    - variants show the plain card.
- **Card images: we don't have to use PokéCottage's.** I compared the same
  card (Hidden Fates Vaporeon 18/68, reverse holo) in each source on
  2026-11-17:

  | Source | Size | Languages | Each variant its own picture? |
  |---|---|---|---|
  | PokéCottage (today) | 733×1024; thumb 360×503 | EN, JP, CN | **Yes**: reverse holos show the pattern, stamps show |
  | TCGplayer's image server, by product id | 717×1000; also 400 and 200 wide | EN, JP (96% and 94% of ours have an id) | No: one picture per product |
  | TCGdex | 600×825 | EN, JP, Chinese (57 simplified and 98 traditional sets) | No |
  | Pokémon TCG API (pokemontcg.io) | 734×1024 | EN only | No |

  - **TCGplayer's images are as sharp as today's** for about 95% of English
    and Japanese cards. pullfolio.app uses the same server.
  - **What we'd lose: 9,610 printings' own pictures**, which would show the
    plain card instead:
    - 6,575 reverse holos;
    - 380 expansion stamps;
    - print runs and League stamps.

    A CSS foil effect on reverse holos (`card-tilt.css` already does glare)
    and a variant label on the card can stand in.
  - **The 16,602 Chinese cards have no TCGplayer id.** TCGdex covers some of
    their sets. The rest keep PokéCottage's picture or show a card back.
  - **Link to the image source rather than copying the images to our own
    server.** Hosting copies ourselves adds cost and puts more
    responsibility on us. TCGCSV's FAQ notes that marketplaces and binder
    tools generally show card images to identify cards.
- **Today's prices: our own, from TCGCSV.**
  - TCGCSV publishes every TCGplayer price daily, free.
  - A daily job turns that into one small price file per Pokémon.
  - The site then needs no price worker at all, ours or anyone's.
  - **Built 2026-11-17, not live yet:** `.github/workflows/prices.yml` runs
    `search/build_prices.py` daily and commits `prices/` to the site (4.5 MB;
    only changed files). Git grows by about 100–150 MB a year. Moving the
    files to Cloudflare, outside git, stays an option for later.
- **Price history:** the weekly TCGCSV files being built now, from the same
  pipeline.
- **A footer line:** "Prices from TCGplayer via TCGCSV. Card data from
  TCGdex and TCGCSV. Not affiliated with Nintendo, Creatures, GAME FREAK or
  The Pokémon Company."

## 5. Privacy and the law

This is what to plan for, **not legal advice. Get a lawyer's view before
public sign-ups.**

- **With accounts, you are a data controller.** What the site would hold:
  - email address and sign-in provider;
  - the binder: cards, prices paid, notes;
  - sign-in times and IP addresses in Supabase's logs.
- **A privacy notice (aydınlatma metni)** in Turkish and English:
  - what's held, why, where, and for how long;
  - your rights;
  - a contact.
- **Data stored abroad.** Supabase's servers aren't in Turkey (pick its EU
  region, Frankfurt). Since KVKK's change of 1 June 2024, sending personal
  data abroad needs one of three things:
  - an adequacy decision;
  - the Board's standard contract, signed and **notified to the Authority
    within 5 business days**. There's an online module for this, and a 2026
    summary puts the fine for not notifying at 90,308 TL to 1,806,377 TL;
  - a narrow exception.

  Explicit consent no longer works as the basis. **This is the biggest legal
  step.**
- **VERBİS:** check whether registering applies. The thresholds are written
  for businesses, and an individual running a free site may well be exempt.
- **GDPR for visitors from the EU:** the same privacy notice, the rights to
  see, export and delete, and Supabase's data processing agreement.
- **Children:** many Pokémon fans are young. Simplest is a minimum age to
  sign in (13, or 16 where EU law asks for it), stated in the terms.
- **Short terms of use:** prices are a guide with no guarantee, and the
  service may change.
- **No ad trackers.** The site stores only what it needs, so it needs no
  cookie banner. If analytics are ever added, use a cookieless one.
- **Scan a card (r22) keeps the picture on the device.** The camera picture
  is read in the browser and never uploaded. The privacy notice can say the
  camera is used only for this, on the visitor's tap, and nothing is sent.

## 6. Security

- **A two-account test:** one account can't read or write another's binder.
  Run it before every release that touches accounts.
- **Only Supabase's public key** goes in the page. The service key never
  leaves the database settings.
- **The database checks what it's sent:** a size cap and the file format, so
  a bad client can't store garbage. 10 MB fits 10,000 cards once the saved
  daily prices stop syncing (§2.3).
- **Backups:** Pro keeps daily backups. While testing, a weekly export is
  enough.
- **A Content Security Policy** on the new domain: scripts only from the site
  and the pinned CDN. Scan a card's reader (search/vendor/tesseract) also
  needs `worker-src 'self'` and `'wasm-unsafe-eval'` in script-src.

## 7. Phases

**A. Keep testing on GitHub (now).** GitHub sync stays for you, and the price
history is finished first.

**B. Accounts, behind a switch (about 2–3 days)**
- A free Supabase project in the EU region: the table, the rules and
  `save_binder()`.
- The Supabase client in `collection-sync.js`, and Google sign-in.
- Stop syncing the saved daily prices, once the market price chart is live.
- The account panel: at first shown only with `?accounts=1` on the current
  site, on every device since r21.
- Tests against a stand-in, like the GitHub sync tests, plus the two-account
  check against the real project.

**C. Its own address (about 1 day, plus waiting on others)**
- A new name, its checks, and the domain.
- Cloudflare Pages, and the forwarding page on the old address.
- The email sender and email-link sign-in.
- Privacy notice, terms and disclaimer pages in Turkish and English.
- The KVKK standard contract and its notification.

**D. Our own data (about 2–3 days)**
- Daily price files from TCGCSV, replacing the borrowed price worker
  (built 2026-11-17, not live yet).
- Our own card list and pictures instead of PokéCottage's (built 2026-11-17,
  not live yet; docs/OWN-CATALOG-SWITCH.md).
- The footer credits (done in the switch).

**E. Open it**
- Supabase Pro.
- Sign-in on for everyone, and the GitHub panel moved under "Advanced".
- Error reporting.

**F. Later**
- **A read-only link to your binder** (`/b/<name>`). With accounts this is
  small, and it's often what makes people sign up.
- A wishlist.
- CSV import.
- Apple sign-in.

## 8. Costs

| | While testing | Public |
|---|---|---|
| Domain | – | About $10–20 a year, depending on the ending |
| Hosting (Cloudflare Pages) | Free | Free |
| Accounts and storage (Supabase) | Free | $25 a month (Pro) |
| Email sender | Free plan | Free plan to start |
| Apple sign-in | – | $99 a year, only if wanted |
| **In all** | **$0** | **About $25–30 a month, plus the domain** |

## 9. Decisions for you

| # | Decision | Options | Recommendation |
|---|---|---|---|
| 1 | Where accounts live | Supabase, Cloudflare, Firebase | **Supabase** (§2.2) |
| 2 | How people sign in | Google, email link, Apple | **Google and email link**; Apple later |
| 3 | GitHub sync once accounts exist | Keep, retire | **Keep it under "Advanced"** for people who want their own copy |
| 4 | Name and address | Keep Pullfolio, rename | **Rename before going public**: pullfolio.app is a live binder site with the same name (§3) |
| 5 | Hosting at launch | Cloudflare Pages, GitHub Pages with a domain | **Cloudflare Pages** |
| 6 | Borrowed data | Ask PokéCottage, replace it | **Ask first**; build our own prices from TCGCSV either way |
| 7 | KVKK before public sign-ups | Lawyer, do it ourselves | **A lawyer's look** at the transfer abroad and the privacy notice |
| 8 | Who it's for first | Friends by invitation, everyone | **Friends first**, then everyone |

**Decided on 2026-11-17:**

- **Order:** finish the site first, so everything works properly. Accounts
  (Phase B) and the name (#4) come after that.
- **#1 and #2:** Supabase, with Google sign-in.
- **Signing in is optional.** It's only needed to save a binder. Anyone can
  look up a Pokémon and flip through its binder without an account.
- **"Delete my data" stops every device**, not just the one it's pressed on.
  The other devices must not upload their copy again
  (supabase/README.md, "Still to build").
- **#4:** still open. Bindr was checked and ruled out (docs/NAME-OPTIONS.md);
  Kartoda is the top pick.
- **#6:** build our own card list (docs/CARD-LIST-OPTIONS.md) so nothing
  depends on PokéCottage in the end. No contact with PokéCottage.
  **Changed later the same day:** remove everything from PokéCottage now,
  because a paid service may come later. Chinese goes with it. Built locally
  and waiting for your yes (docs/OWN-CATALOG-SWITCH.md).

## 10. Files this will touch

- `search/collection-sync.js`: the Supabase client beside the GitHub one.
  The saved daily prices stop going into the synced file.
- `search/collection-core.js`: `IMAGE_HOST` keeps a copy's image links only
  from TCGdex and TCGplayer (since the switch). Any new image source has to
  be added there.
- `search/app.js`: prices come from our own files, `prices/<key>.json` (§4).
- `search/collection.js`: the account panel. The GitHub panel moves under
  "Advanced".
- `search/i18n.js`, `search/theme.css`, `search/index.html`: the account
  panel, and links to the privacy and terms pages.
- New `search/privacy.html` and `search/terms.html`, in Turkish and English.
- New `supabase/`: the schema, the rules and `save_binder()` as SQL files, so
  the database can be rebuilt from the repo.
- `.github/workflows/`: deploy to Cloudflare, and the daily price files.
- `local_server.py`: a stand-in backend for local testing.

---

## Sources (checked 2026-11-17)

- Supabase: [pricing](https://supabase.com/pricing),
  [auth rate limits](https://supabase.com/docs/guides/auth/rate-limits),
  [production checklist](https://supabase.com/docs/guides/platform/going-into-prod),
  [summary of the free plan's pause and Pro](https://www.jetadmin.io/blog/supabase-pricing-2026-guide-to-plans-limits-and-real-world-costs/).
- Cloudflare D1: [pricing](https://developers.cloudflare.com/d1/platform/pricing/),
  [free plan limits enforced from 1 Sep 2026](https://developers.cloudflare.com/changelog/post/2026-09-01-d1-free-tier-limit-enforcement/).
- Cloudflare Pages: [limits](https://developers.cloudflare.com/pages/platform/limits/)
  (20,000 files on the free plan, 25 MiB a file).
- GitHub Pages: [limits and permitted use](https://docs.github.com/en/pages/getting-started-with-github-pages/github-pages-limits).
- KVKK: [transfer abroad](https://www.kvkk.gov.tr/Icerik/2053/Yurtdisina-Aktarim),
  [standard contract notification module](https://www.kvkk.gov.tr/Icerik/8043/Standart-Sozlesme-Bildirim-Modulu-Hakkinda-Kamuoyu-Duyurusu),
  [standard contract documents](https://www.kvkk.gov.tr/Icerik/7938/Standart-Sozlesmeler-ve-Baglayici-Sirket-Kurallarina-Iliskin-Dokumanlar-Hakkinda-Kamuoyu-Duyurusu),
  [fines for 2026 (law firm summary)](https://www.cottgroup.com/en/legislation/item/standart-sozlesme-bildirim-yukumlulugu-ve-yaptirimlari).
- TCGCSV: [FAQ](https://tcgcsv.com/faq) (price archive since 2024-02-08,
  permission and attribution).
- pullfolio.com: the site's closing notice, and the domain's registration
  record at Verisign's RDAP service.
- pullfolio.app: [home](https://pullfolio.app/),
  [terms](https://pullfolio.app/terms) and
  [privacy](https://pullfolio.app/privacy), both effective 27 October 2026.
