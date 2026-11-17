# Outside sources and commercial use (2026-11-17)

**This is research, not legal advice.** It records what each source's own
pages said when we read them on 2026-11-17, and our reading of the risk. Terms
change. Before the site takes money, a lawyer should confirm the points in
[What a lawyer should confirm](#what-a-lawyer-should-confirm). The owner is in
Turkey, so that should be a Turkish IP lawyer who can also speak to EU and US
law, because the site's users and data sources sit in all three.

It assumes PokéCottage is removed completely, as decided. "Risk" means the
risk for a **small paid service**, not for today's free site.

## Summary

| Source | What we use it for | Commercial use OK? | Risk if paid | What to do |
|---|---|---|---|---|
| **TCGdex data** (GitHub zip, `api.tcgdex.net`) | Card list, sets, Dex numbers, Cardmarket ids | **Yes.** MIT licence | Low | Keep. Keep the MIT notice. Credit them. Consider sponsoring. |
| **TCGdex pictures** (`assets.tcgdex.net`) | English pictures | **Not granted.** The art is The Pokémon Company's | Medium | Keep for identifying cards only (see the Pokémon section). Cache, don't hammer. |
| **TCGCSV** (TCGplayer prices, ids, history) | Product ids, market prices, price history, Japanese picture URLs | **No licence.** "Permission is implicit"; TCGplayer's own terms point the other way | **High** | Keep while free. Before charging, license prices elsewhere or get TCGplayer's written OK. |
| **TCGplayer image CDN** | Japanese pictures, fallback | **Not addressed.** TCGplayer terms restrict copying and display | Medium | Ask TCGplayer, or switch to a source that allows images in apps (Scrydex). |
| **TCGplayer product links** | Links to buy | Yes (linking) | Low | Join the affiliate programme (Impact). Disclose it. |
| **PokeAPI sprites** (`raw.githubusercontent.com`) | Binder cover print, info card sprite and official artwork | **No.** Repo is CC0 but the images are The Pokémon Company's | **High** | Replace with our own pixel art before charging. |
| **PokeAPI species list** (`pokeapi.co`, build time) | Names and Dex numbers | Yes (facts; fair use policy) | Low | Keep, cached. Or use TCGdex `dexId` only. |
| **Bulbagarden card-back scans** | Back shown while a picture loads | **No.** Pokémon's art and trademark; Bulbagarden hosts it as fair use | Medium–high | Draw our own neutral back. |
| **eBay** | Sold-listing search links, eBay logo tile | Links yes. **Logo needs a licence** | Low (links) / Medium (logo) | Join eBay Partner Network; use text or EPN's approved badge. |
| **PriceCharting** | Weekly HTML scrape to find product pages; links | Links yes. Price data needs a paid commercial licence | Medium | Stop the scraper before charging. Keep plain search links, or buy the API plus a commercial licence. |
| **Cardmarket** | `idProduct` links (ids from TCGdex), search links | Yes. Cardmarket says anyone may use these links | Low | Keep. Use a text label, not their logo. |
| **Collectr** | Product links | Links yes. API needs approval | Low | Keep links. Text label, not logo. |
| **Company logos** (`assets/markets/`) | Link tiles | Trademarks; eBay says a licence is needed | Medium | Replace with text names, or partner badges where we join. |
| **Bricolage Grotesque via Google Fonts** | Site font, logo outlines | **Yes.** SIL OFL 1.1 | Low | Self-host the font files (privacy); keep the OFL notice. |
| **ExchangeRate-API** (`open.er-api.com`) | USD→TRY | Yes, **with attribution** (missing today) | Low | Add "Rates By Exchange Rate API", or drop it for Frankfurter. |
| **Frankfurter** (`api.frankfurter.dev`) | USD→TRY/EUR | Yes, free | Low | Keep. |
| **Higgsfield AI textures** | Binder fabric and page textures | Yes. Higgsfield claims no ownership of outputs | Low | Keep the job records already in `PULLFOLIO.md`. |
| **GitHub Pages / API** | Hosting, binder sync | Pages is **not for commercial SaaS** | Medium | Move to Cloudflare Pages before charging (already planned). |
| **PokéCottage** | Being removed | No. Personal, non-commercial only | High | Finish removing it: catalog, details, price worker, pictures, links. |

**Top three actions before charging money**

1. **Prices:** replace TCGCSV-derived TCGplayer prices with a feed whose
   terms allow commercial use (JustTCG from $19/month, PokemonPriceTracker
   Business $99/month, Scrydex from $29/month), or get TCGplayer's written
   permission. Add TCGplayer's non-endorsement line either way.
2. **Pokémon art used as decoration:** replace PokeAPI sprites and official
   artwork, the Bulbagarden card backs and the unused `pokeball.svg` with our
   own art. Keep Pokémon material to card pictures and names that identify
   cards.
3. **Scraping and small breaches:** stop the PriceCharting scraper, swap
   company logos for text, add the ExchangeRate-API credit, self-host the
   font, and move off GitHub Pages. Then have a lawyer review.

## 1. TCGdex

**What we use:** the `tcgdex/cards-database` zip from GitHub (weekly), the
live API for new sets and for the browser's Cardmarket look-ups
(`cardmarket-resolver.js`), and `assets.tcgdex.net` pictures for English
cards.

**Data licence**
- The repo says: "The Database is licensed under the MIT License."
- MIT allows commercial use. It asks only that the copyright and licence
  notice stay with copies. `THIRD_PARTY_NOTICES.txt` already carries it.
- The README adds that the database is "not produced, endorsed, supported or
  affiliated with Nintendo or The Pokémon Company".
- The tcgdex.net website text is CC BY-SA 4.0 (its terms, effective
  2024-07-15). We don't copy website text, so that doesn't reach us.

**Pictures**
- tcgdex.net's terms say: "Pokémon card information and images are licensed by
  The Pokémon Company." In plain words: the pictures belong to Pokémon, not
  to TCGdex, and TCGdex can't give us rights to them.
- The asset docs give URL formats and sizes, and nothing on hotlinking.

**Limits:** no API key; "no published hard rate limits, but please be
considerate". The FAQ asks big users to cache. The project asks for
sponsorship because the API "is costly to run".

**Risk:** low for the data. Medium for the pictures, for the same reason as
every card picture (see the Pokémon section).

**What to do**
- Keep the MIT notice and a visible credit.
- For a paid site, move the browser's live TCGdex look-ups to the weekly build
  (the static links already cover most cards), so paying users don't load
  TCGdex's servers.
- Consider sponsoring TCGdex once there is income.

## 2. TCGCSV (TCGplayer data)

**What we use:** TCGplayer product ids, groups, market prices (daily and
weekly), the daily price archives since 2024-02-08 (price history), and the
`imageUrl` it lists.

**Terms**
- FAQ: "Permission is implicit." Attribution: "Nope. A link thanking TCGCSV is
  always appreciated."
- The data is "sourced directly from TCGplayer's API". TCGCSV doesn't say
  TCGplayer approved this republishing. It calls itself "just a hobby and a
  one-man show".
- There is no licence for the data.
- On images and money, the FAQ says: "You must be very careful in this space
  if you are seeking to profit." It also says the most it has seen tolerated
  is "digital binder applications with a free tier, and a pro tier".

**Usage rules** (tcgcsv.com/docs)
- Sync once every 24 hours, only when `last-updated.txt` changes.
- Custom User-Agent; about 100 ms between requests; over 10,000 requests a day
  may be banned.
- "Don't make requests to TCGCSV directly from user-facing applications."
- Archives: "Please do not download an archive again once you have it."
  Repeated archive downloads may be banned.

**What TCGplayer's own terms say** (they bind TCGplayer's users and API
partners, not us directly, but they show TCGplayer's position)
- API Terms (updated 8 June 2022) forbid partners to collect pricing by
  automated means, or to obtain from a third party pricing that was collected
  that way.
- They also forbid partners to "Combine TCGplayer's pricing data with your own
  or a third party's pricing data."
- They forbid building a product "similar to or that competes with" TCGplayer.
  TCGplayer's own app has a collection tracker.
- They require this notice: "This product uses TCGplayer data but is not
  endorsed or certified by TCGplayer."
- The site Terms of Service (help-center copy, as quoted in search results;
  the page refused our reader) ask users "not to crawl, scrape or spider any
  of our websites without express permission".

**Risk: high for a paid service.** Prices are facts, which US copyright
doesn't protect, but TCGplayer can still object on contract or database
grounds, and it can cut off TCGCSV at any time. A paid product built on its
prices without consent is the case its terms are written against. For the
free site the risk is lower; TCGCSV's FAQ treats free informational sites as
fine.

**Compliance note for today:** the weekly job keeps archive extracts in the
GitHub Actions cache. GitHub drops cache entries unused for 7 days, and the
job runs every 7 days. If the cache is lost, the job re-downloads about 450 MB
of archives, which TCGCSV asks us not to do. Keep the extracts somewhere
lasting (R2 or a release asset).

**Alternatives** (prices as listed on 2026-11-17)

| Option | Cost | Commercial use | Notes |
|---|---|---|---|
| TCGplayer API | — | — | "We are no longer granting new API access at this time." |
| TCGplayer affiliate (Impact) | Free | Links only | Earns commission on referred sales (48-hour first click). Rate not published; third-party sites say 3.5%. Gives no data rights. Contact: affiliates@tcgplayer.com. |
| JustTCG | Free (non-commercial); $19 / $49 / $149 a month | "Every paid tier comes with a commercial license written directly into our Terms." | All TCGs incl. Pokémon; price history; no resale of the raw feed. Japanese coverage not stated. |
| PokemonPriceTracker | $9.99 (no commercial); **Business $99**; Enterprise $300 a month | Business and up. Ads, affiliate links and subscriptions all count as revenue | TCGplayer and Cardmarket prices, Japanese cards. It won't say how data is collected. |
| Scrydex (successor of pokemontcg.io) | $29 / $99 / $399 a month | Not stated on the pricing page; ask | Images included and allowed in apps (§3). |
| PriceCharting API | Paid subscription; commercial licence by request | Only with "a commercial license and express written permission" | Data must be purged when the subscription ends. |
| Cardmarket | — | Unclear | API: "Currently, we are not accepting applications". It has offered a price guide and product list download to its users since October 2024; reuse terms not stated. EUR prices suit a Turkish audience. Ask in writing. |
| eBay Marketplace Insights (sold prices) | — | Approved developers only | "Limited Release" API for sold items, 90 days of history. |

A caveat on resellers: a vendor's licence covers our contract with the vendor.
It doesn't prove the vendor has rights to TCGplayer's data. Pick one that
states its sources or its rights, and keep its terms on file.

## 3. TCGplayer image CDN and links

**What we use:** `tcgplayer-cdn.tcgplayer.com/product/<id>_in_1000x1000.jpg`
for Japanese cards and as a fallback; links to TCGplayer product pages and
search.

**Terms**
- No TCGplayer page we could read mentions hotlinking its CDN.
- The API Terms forbid partners to "Copy, reproduce, distribute, republish,
  download, display" any part of the Site. Those terms don't bind us, but they
  show TCGplayer treats its content as its own.
- The picture shows Pokémon's card art. TCGplayer's rights in its own scans
  are a further layer.

**Risk: medium.** Many binder sites hotlink this CDN (pullfolio.app does), and
it works today. But nothing permits it, it can be blocked by one setting, and
it puts our traffic on TCGplayer's servers.

**Alternatives**
- Ask TCGplayer (affiliates@tcgplayer.com) whether affiliates may show product
  images with affiliate links.
- **Scrydex:** "you are free to include the provided card images in your
  applications", and it suggests hosting them on your own CDN. It also says
  "All images belong to their respective copyright holders." So Scrydex gives
  permission for its scans, not Pokémon's art.
- TCGdex for Japanese cards where it has a picture (it often doesn't).
- Our own scans: avoids anyone else's photo rights, not Pokémon's.

**Links:** linking is fine. Join the affiliate programme (Impact) to earn
from them, and label affiliate links clearly.

## 4. PokeAPI sprites and species list

**What we use**
- `raw.githubusercontent.com/PokeAPI/sprites`: Gen VII box icons printed on
  the binder cover, Black/White animated sprites and default front sprites on
  the info card, and **official artwork** (`speciesArt()` in `app.js`).
- `pokeapi.co/api/v2/pokemon-species` at build time, for names and numbers.

**Licence**
- The sprites repo's `LICENCE.txt`: "All image contents within are Copyright
  The Pokémon Company." The repo itself is CC0, but CC0 can't give away rights
  PokeAPI doesn't hold.
- Sprites above #650 in some folders are custom work by the Smogon community.
  The README thanks Smogon for "allowing us to use and serve" them. That
  permission is PokeAPI's, not ours.
- PokeAPI's fair use policy: free, "primarily an educational tool",
  "Locally cache resources whenever you request them."

**Hotlinking:** GitHub tightened rate limits for unauthenticated requests,
including `raw.githubusercontent.com`, in May 2025. It is not an image CDN for
a busy site.

**Risk: high for the sprites and artwork in a paid product.** They aren't
needed to identify a card. They decorate our product with Pokémon's game art,
which is the use rights holders object to most. Low for the species list:
names and numbers are facts, used to describe cards.

**What to do**
- Before charging, replace the cover print and info-card sprite with our own
  pixel art (shapes, patterns, our mascot), and drop the official artwork.
- Keep the species list cached, or take names and numbers from TCGdex's
  `dexId` and our own list.

## 5. Card backs (Bulbagarden Archives)

**What we use:** three scans in `search/assets/backs/`, made from Bulbagarden
Archives files.

**Terms**
- The Archives say its files are "generally copyrighted works used under the
  fair use doctrine". It is "not an image hosting service" and images "should
  not be direct-linked from other sites". (Its copyright page refused our
  reader; these lines are from its policy pages via search.)
- We copied, not hotlinked, so the hotlink rule isn't broken. But Bulbagarden
  has no rights to give: the backs are Pokémon's art, and the English back
  carries the Pokémon logo and Poké Ball, which are trademarks.

**Risk: medium–high.** Same as the sprites: decoration, not identification.

**What to do:** draw our own neutral back (our colours and logo, not a copy of
the Pokémon back). The drawn blue-and-gold back already under the scans should
also be checked so it doesn't imitate the real one. Also delete the unused
`assets/pokeball.svg` (a Poké Ball) from the build list.

## 6. eBay

**What we use:** search links to eBay sold listings and to current listings;
eBay's favicon on the link tile.

**Terms**
- Linking to eBay search is ordinary use.
- eBay's IP policy says its name and logo may be used only with "a written
  license agreement with eBay", and its brand rules bar the logo on website
  links. The approved route is the eBay Partner Network (EPN) banner.

**Risk:** low for links, medium for the logo.

**Alternatives**
- **EPN (affiliate):** free. Percent of sale; EPN's blog gives 1%, 3% or 4% for
  collectibles by subcategory (undated, check the rate card). Partners outside
  the US file a W-8BEN. Check that a Turkey-based partner is accepted.
- **Sold-price data:** the Marketplace Insights API is "Limited Release",
  for approved developers only. Not a realistic option for us now.

## 7. PriceCharting

**What we use**
- `search/build_market_links.py` (weekly in `catalog.yml`) and
  `market_links.py` download PriceCharting's category, set and search pages
  as HTML and match products. Only product URLs are saved, not prices.
- The scraper sends `User-Agent: Mozilla/5.0`, which looks like a browser.
- Search links on the card sheet.

**Terms**
- Terms of service: "All Price Data on the site is sole property of
  PriceCharting." Price data "cannot be used in any software, application, or
  system" that third parties can reach, without written permission.
- Referencing their prices elsewhere is allowed with a credit and a visible
  link.
- The terms have no scraping clause, and `robots.txt` doesn't block these
  pages. Governing law: Colorado.
- API: paid subscription only; "The API and CSV data are licensed for internal
  use only." Showing it to others needs a commercial licence. 1 call a second.

**Risk: medium.** We don't republish prices, so the price-data clause mostly
doesn't bite. But a paid service running a weekly scraper with a disguised
User-Agent is easy to object to.

**What to do**
- Before charging: stop the scraper. Keep the plain search link
  (`pcSearch`), which needs no fetching.
- If exact links matter: buy the API and ask for a commercial licence in
  writing.
- Until then, send our own User-Agent, as the other builders do.

## 8. Cardmarket

**What we use:** exact links built from TCGdex's Cardmarket ids
(`/Pokemon/Products?idProduct=…`) and search links. We never fetch Cardmarket.

**Terms**
- Cardmarket's own article describes `idProduct` redirects as "an optional
  link that anyone can use".
- API: "Currently, we are not accepting applications for access to the
  Cardmarket API." Existing keys may not be shared with third-party apps.
- No public affiliate programme found.

**Risk:** low. Use a text label instead of the logo.

## 9. Collectr

**What we use:** product links (`app.getcollectr.com/explore/product/<id>`).

**Terms:** linking is ordinary use. The API terms (19 March 2024) give access
at Collectr's "sole discretion", require the notice "Powered by Collectr.",
and forbid implying endorsement with its name or logo.

**Risk:** low for links. Text label, not logo.

## 10. Company logos on the link tiles

`search/assets/markets/` holds the favicons of TCGplayer, eBay, PriceCharting,
Cardmarket and Collectr. Using a company's name to say where a link goes is
normally fine. Using its logo is weaker ground, and eBay says outright that it
needs a licence. **Risk: medium.** Replace the icons with text, or with the
official badge of each affiliate programme we join.

## 11. Fonts

- **Bricolage Grotesque:** "This Font Software is licensed under the SIL Open
  Font License, Version 1.1." OFL allows commercial use, embedding and logos
  made from outlines. Don't sell the font itself; keep the licence with any
  copy of the font files.
- **Google Fonts hosting:** loading from `fonts.googleapis.com` sends each
  visitor's IP address to Google. A Munich court (LG München I, 3 O 17493/20,
  20 January 2022) awarded €100 under the GDPR for exactly that, because
  self-hosting was possible. Turkish (KVKK) and EU users make this worth
  avoiding. **Self-host the WOFF2 files.** Risk: low.

## 12. Exchange rates

- **ExchangeRate-API open access** (`open.er-api.com`, first choice in
  `app.js`): free for commercial use and may be cached, but "We require
  attribution on the pages you're using these rates", with the link text
  "Rates By Exchange Rate API". You're "not allowed to re-distribute it".
  **We don't show that credit today.** Add it, or drop this source.
- **Frankfurter** (`api.frankfurter.dev`, fallback and `collection.js`): free,
  no key, open source; "Blended rates are Frankfurter's own calculation and
  free to use." Provider-specific endpoints follow the provider's terms. It
  can be self-hosted.
- Risk: low for both.

## 13. Our own generated art (Higgsfield)

The binder textures (and the unused `pokemon-hero.webp`) were made with
Higgsfield. Its help centre says it doesn't claim ownership of outputs and
doesn't restrict commercial use; its terms changed on 27 August 2026. Outputs
may not be used to train AI models. AI-made images may have weak copyright
protection, so others could copy them; that's a business point, not a risk to
us. Risk: low. Rename or delete `pokemon-hero.webp` (it has no Pokémon in it,
only the name).

## 14. Hosting and accounts

- **GitHub Pages** is not for a site "primarily directed at either
  facilitating commercial transactions or providing commercial software as a
  service". Move before charging; Cloudflare Pages is already the plan
  (`SITE-PLAN.md` §3). Read Cloudflare's and Supabase's plan terms at launch.
- **GitHub API** (binder sync) uses the user's own token for the user's own
  repo. Fine.

## 15. Pokémon: names, card pictures and card text

**Who owns what**
- **Copyright:** card art, card designs, card backs, card text, sprites and
  official artwork belong to The Pokémon Company, Nintendo, Creatures and
  GAME FREAK (artists are credited on each card). The notice they use:
  "© 2026 Pokémon. © 1995–2026 Nintendo/Creatures Inc./GAME FREAK inc."
- **Trademarks:** "Pokémon", many Pokémon names, the logo, the Poké Ball and
  the card back.
- **Facts:** set names, card numbers, rarities, release dates and prices are
  facts. We show these plus pictures; we don't show attack text.

**There is no licence to get, as far as we found.** Pokémon has no public
fan-content or app policy, and pokemon.com's legal page offers no permission
process. Its licensing is run for merchandise and media partners; we found no
route for a small app.

**How commercial card services handle it**

| Service | Paid? | What it does |
|---|---|---|
| TCGplayer (owned by eBay) | Marketplace | Shows card pictures to sell cards. |
| PriceCharting | Paid subscriptions | Price guide with product pictures. Its terms (read) say nothing about Pokémon. |
| Collectr | Company app | Collection app with card pictures. Its site terms refused our reader. |
| TCG Collector | Premium $3.99/month or $40/year | Footer and terms: "not produced by, endorsed by, supported by, or affiliated with any of these companies". |
| pullfolio.app | Paid "Pullfolio+" | Terms (27 October 2026): "not affiliated with The Pokémon Company, Bandai, Disney or any other game publisher". Names and images shown only to identify cards. Takedown requests by email. |
| PokemonPriceTracker | Paid API | "No plan grants any right in the images or the artwork they show." |
| Scrydex | Paid API | "All images belong to their respective copyright holders." |

None of the terms we read claims a licence from Pokémon. They rely on three
things: showing pictures and names **only to identify cards**, a clear
"not affiliated" line, and taking material down quickly when asked.

**What enforcement looks like**
- 2011: Pokédex apps were pulled from the Android Market after The Pokémon
  Company's DMCA notices; Google offered reinstatement once the material was
  removed.
- 2015: The Pokémon Company sued a fan over a fan party advertised with
  Pokémon art, asking for $4,000.
- 2017: Pokémap got a cease-and-desist and removed Pokémon's images.
- TCGCSV's FAQ: "Pack opening simulators get shut down frequently".
- We found no report of action against a price or binder site that shows
  cards to identify them.

**Realistic risk for a small paid service**
- **Low–medium:** card pictures and names used to identify cards, with a
  disclaimer and a takedown contact. This is what the whole market does.
  The likely worst case is a takedown notice or a cease-and-desist, plus
  refunds to paying users if a feature has to go.
- **Higher:** Pokémon art as decoration (sprites, official artwork, card
  backs, Poké Ball); "Pokémon", "Poké" or a Pokémon in the product name,
  domain or logo; anything game-like (digital packs, opening simulators);
  merchandise; ads that use Pokémon art.
- **Paid users raise the stakes:** a charge makes "fan project" harder to
  claim, and in the EU, linking to unlicensed material for profit is judged
  more strictly (the GS Media case).

**What to put on the site**
- Footer: "[Name] is an independent service. Not produced by, endorsed by,
  supported by, or affiliated with Nintendo, The Pokémon Company, Creatures,
  GAME FREAK, TCGplayer, eBay, PriceCharting, Cardmarket or Collectr. Pokémon
  and its trademarks are © their owners. Card pictures are shown only to
  identify cards."
- A takedown contact and a short process on the terms page.
- Sell our own features (binder, sync, history views), not access to
  Pokémon's pictures.

## Before charging money: checklist

- [ ] PokéCottage fully removed: catalog, details, price worker, image
      server, links, footer credit.
- [ ] Prices from a source whose terms allow commercial use, or TCGplayer's
      written permission. Terms saved in the repo.
- [ ] TCGplayer notice shown wherever its data appears: "This product uses
      TCGplayer data but is not endorsed or certified by TCGplayer."
- [ ] Picture source decided (TCGdex / TCGplayer CDN / Scrydex), and TCGplayer
      asked about its CDN.
- [ ] PokeAPI sprites and official artwork replaced with our own art.
- [ ] Bulbagarden card backs replaced with our own back; drawn back checked.
- [ ] `pokeball.svg` and `pokemon-hero.webp` removed from the build list.
- [ ] Company logos replaced with text or approved partner badges.
- [ ] TCGplayer affiliate (Impact) and eBay Partner Network joined; affiliate
      links disclosed.
- [ ] PriceCharting scraper off (or paid API + written commercial licence).
- [ ] ExchangeRate-API credit added, or that source dropped.
- [ ] Bricolage Grotesque self-hosted; OFL text in the notices.
- [ ] Browser look-ups to TCGdex moved to the weekly build.
- [ ] TCGCSV archive extracts stored somewhere lasting.
- [ ] Off GitHub Pages; Cloudflare and Supabase plan terms read.
- [ ] Credits page: TCGdex (MIT notice), TCGCSV thanks, TCGplayer notice,
      exchange-rate credit, OFL, Pokémon disclaimer.
- [ ] Terms page with "identify cards only", takedown contact, price
      disclaimer.
- [ ] New name chosen, with no Poké/Pokémon/-dex in it (`SITE-PLAN.md` §3).
- [ ] Lawyer review (below).

## What a lawyer should confirm

1. Whether showing Pokémon card pictures and names to identify cards in a
   **paid** service is defensible under Turkish law (FSEK copyright, SMK
   trademark), EU law if we serve EU users, and US law (fair use, nominative
   use).
2. Whether hotlinking the pictures, copying them to our own server, or using a
   licensed vendor's copies changes that answer.
3. Whether using TCGplayer prices from TCGCSV, or from a reseller, in a paid
   product exposes us to contract or database claims, and whether Turkish
   database protection applies to a US company's price data.
4. Whether a reseller's "commercial licence" actually covers TCGplayer-derived
   prices.
5. That the disclaimer, terms and takedown process are enough, and which law
   our terms should name.
6. Whether a Turkey-based business can join Impact and EPN, and the tax forms.
7. Turkish consumer rules for subscriptions (distance sales, cancellation),
   which this note doesn't cover.

## Links (all read 2026-11-17)

- TCGdex: [cards-database](https://github.com/tcgdex/cards-database) ·
  [FAQ](https://tcgdex.dev/faq) · [assets](https://tcgdex.dev/assets) ·
  [terms](https://www.tcgdex.net/terms-and-conditions)
- TCGCSV: [FAQ](https://tcgcsv.com/faq) · [docs](https://tcgcsv.com/docs)
- TCGplayer: [API terms](https://help.tcgplayer.com/hc/en-us/articles/360061115874-TCGplayer-API-Terms-Conditions) ·
  [terms of service](https://help.tcgplayer.com/hc/en-us/articles/205004918) ·
  [API getting started](https://docs.tcgplayer.com/docs/getting-started) ·
  [affiliate programme](https://docs.tcgplayer.com/docs/tcgplayer-affiliate-program)
- PokeAPI: [sprites repo](https://github.com/PokeAPI/sprites) ·
  [LICENCE.txt](https://raw.githubusercontent.com/PokeAPI/sprites/master/LICENCE.txt) ·
  [fair use policy](https://pokeapi.co/docs/v2) ·
  [GitHub rate limits, May 2025](https://github.blog/changelog/2025-05-08-updated-rate-limits-for-unauthenticated-requests/)
- Bulbagarden: [Archives policy](https://archives.bulbagarden.net/wiki/Archives:Policy)
- eBay: [IP policy](https://www.ebay.com/help/policies/member-behavior-policies/ebays-intellectual-property-policy?id=4261) ·
  [brand guidelines](https://brandpermission.ebay.com/guidelines) ·
  [EPN](https://partnernetwork.ebay.com/resources/our-partnership) ·
  [Marketplace Insights API](https://developer.ebay.com/api-docs/buy/marketplace-insights/overview.html)
- PriceCharting: [terms](https://www.pricecharting.com/page/terms-of-service) ·
  [API](https://www.pricecharting.com/api-documentation)
- Cardmarket: [API help](https://help.cardmarket.com/en/cardmarket-api) ·
  [idProduct links](https://insight.cardmarket.com/en/Articles/scryfall-x-cardmarket) ·
  [price guide news](https://news.cardmarket.com/en/FoW/adding-non-singles-and-accessories-to-the-price-guide)
- Collectr: [API terms](https://getcollectr.com/api-terms-and-conditions.html)
- Price data vendors: [JustTCG](https://justtcg.com/pricing) ·
  [PokemonPriceTracker pricing](https://www.pokemonpricetracker.com/pricing) and
  [licensing](https://www.pokemonpricetracker.com/licensing) ·
  [Scrydex pricing](https://scrydex.com/pricing) and
  [image rules](https://scrydex.com/docs/getting-started/best-practices) ·
  [pokemontcg.io](https://pokemontcg.io/)
- Fonts: [Bricolage Grotesque](https://github.com/ateliertriay/bricolage) ·
  [Google Fonts ruling summary](https://www.activemind.legal/guides/ruling-google-fonts/)
- Exchange rates: [ExchangeRate-API open access](https://www.exchangerate-api.com/docs/free) ·
  [Frankfurter](https://frankfurter.dev/)
- Higgsfield: [who owns my generations](https://higgsfield.ai/creator-hub/help-center/account-and-privacy/who-owns-my-generations-and-can-i-use-them-commercially)
- GitHub Pages: [limits](https://docs.github.com/en/pages/getting-started-with-github-pages/github-pages-limits)
- Pokémon and other services: [pokemon.com legal](https://www.pokemon.com/us/legal/) ·
  [pullfolio.app terms](https://pullfolio.app/terms) ·
  [TCG Collector terms](https://www.tcgcollector.com/legal/terms-of-service) ·
  [TCG Collector premium](https://www.tcgcollector.com/premium)
- Enforcement: [Pokédroid removal (2011)](https://nolanlawson.com/2011/05/26/on-pokedroids-removal/) ·
  [fan lawsuit (2015)](https://www.nintendolife.com/news/2015/10/the_pokemon_company_sues_fan_for_copyright_infringement_demands_usd4000_in_damages) ·
  [Pokémap and PokéAlert (2017)](https://pokemongohub.net/post/news/pokealert-shuts-cease-desist-letter-niantic/)

**How this was checked:** pages were read on 2026-11-17 with a web reader.
Some pages refused it (TCGplayer help centre, Bulbagarden copyright page,
Collectr site terms, TCG Collector, Cardmarket price guide); for those, the
wording comes from search-engine copies and is marked. Nothing was signed up
for, downloaded or sent.
