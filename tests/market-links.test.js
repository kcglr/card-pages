const test = require("node:test");
const assert = require("node:assert/strict");
const links = require("../search/market-links.js");
const card = { name: "Mew ex", set: "151 · 151/165", lang: "ENG", variant: "Holo", productId: "516566" };

test("PriceCharting remains unavailable until an actual product URL is known", () => {
  const result = links.build(card);
  assert.equal(result.pc, "");
  assert.equal(new URL(result.pcSearch).searchParams.get("q"), "Mew ex 151");
});
test("a resolved exact card URL is used without rewriting it", () => {
  const url = "https://www.pricecharting.com/game/pokemon-scarlet-&-violet-151/mew-ex-151";
  assert.equal(links.build({ ...card, pcResolution: { status: "matched", url } }).pc, url);
});
test("TCGplayer uses the priced product ID, not a stale or generic URL", () => {
  const result = links.build({ ...card, tcgUrl: "https://www.tcgplayer.com/search/pokemon/product?q=Mew" });
  assert.equal(result.tcg, "https://www.tcgplayer.com/product/516566");
  assert.equal(result.tcgDirect, true);
});
test("a missing TCGplayer ID has a clearly distinguishable search fallback", () => {
  const result = links.build({ ...card, productId: "" });
  assert.equal(result.tcgDirect, false);
  assert.match(result.tcg, /search\/pokemon/);
});
test("sold and active eBay searches have distinct filters and full identity", () => {
  const result = links.build({ ...card, lang: "JP", variant: "Reverse Holo" });
  const sold = new URL(result.ebaySold), active = new URL(result.ebay);
  assert.equal(sold.searchParams.get("LH_Sold"), "1");
  assert.equal(sold.searchParams.get("LH_Complete"), "1");
  assert.equal(active.searchParams.has("LH_Sold"), false);
  assert.match(sold.searchParams.get("_nkw"), /Reverse Holo Japanese/);
  assert.equal(sold.searchParams.get("_nkw"), active.searchParams.get("_nkw"));
});
test("Cardmarket receives a catalog query, without seller-only language and finish text", () => {
  const result = links.build(card);
  assert.equal(result.cmDirect, false);
  assert.equal(result.cm, "");
  assert.equal(new URL(result.cmSearch).searchParams.get("searchString"), "Mew ex 151");
});
test("explicit Cardmarket product URLs are preserved", () => {
  const url = "https://www.cardmarket.com/en/Pokemon/Products/Singles/Pokemon-Card-151/Mew-ex-V1-sv2a151";
  assert.equal(links.build({ ...card, cardmarketUrl: url }).cm, url);
  assert.equal(links.build({ ...card, cardmarketUrl: url }).cmDirect, true);
});

test("Cardmarket product-ID redirects are exact links, preserving language and finish filters", () => {
  const url = "https://www.cardmarket.com/en/Pokemon/Products?idProduct=733746&language=1&isReverseHolo=Y";
  assert.equal(links.build({ ...card, cmResolution: { status: "matched", url } }).cm, url);
  assert.equal(links.productUrl("https://www.cardmarket.com/en/Pokemon/Products?idProduct=nope", "cm"), "");
  assert.equal(links.productUrl("https://www.cardmarket.com.evil.test/en/Pokemon/Products?idProduct=1", "cm"), "");
});
test("search URLs and unrelated domains cannot be labeled as exact products", () => {
  assert.equal(links.productUrl("https://www.pricecharting.com/search-products?q=Mew", "pc"), "");
  assert.equal(links.productUrl("https://www.pricecharting.com.evil.test/game/a/b", "pc"), "");
  assert.equal(links.productUrl("javascript:alert(1)", "pc"), "");
});

test("PriceCharting searches use only words its titles contain (no set or printing words)", () => {
  const rgb = { ...card, name: "Mew", set: "30th Celebration · B/RGB" };
  assert.equal(new URL(links.build(rgb).pcSearch).searchParams.get("q"), "Mew B/RGB");
  assert.equal(links.pricechartingQuery({ ...card, set: "Scarlet & Violet Promos · SVP 053" }), "Mew ex 53");
  assert.equal(links.pricechartingQuery({ ...card, name: "Charizard", set: "FireRed & LeafGreen · 4/112" }), "Charizard 4");
  assert.equal(links.pricechartingQuery({ ...card, name: "Bulbasaur", lang: "JP", variant: "Poké Ball Holo", set: "Pokémon Card 151 · 001/165" }), "Bulbasaur 1 Japanese");
  assert.equal(links.pricechartingQuery({ ...card, name: "Vaporeon", set: "Brilliant Stars: Trainer Gallery · TG02/TG30" }), "Vaporeon TG02");
  assert.equal(links.pricechartingQuery({ ...card, lang: "JP", set: "Scarlet & Violet Promos · 098/SV-P" }), "Mew ex 98 Japanese");
});

test("Collectr uses the exact public product route without inventing a price", () => {
  assert.equal(links.build(card).collectr, "https://app.getcollectr.com/explore/product/516566");
  assert.equal(links.build({ ...card, productId: "" }).collectr, "");
  assert.equal(links.build({ ...card, productId: "0" }).collectr, "");
  assert.equal(links.build({ ...card, productId: "", tcgUrl: "https://www.tcgplayer.com/product/717609" }).collectr, "https://app.getcollectr.com/explore/product/717609");
  assert.equal(links.productUrl("https://app.getcollectr.com/explore/product/717609/pokemon-30th-celebration-mew-b-rgb", "collectr"), "https://app.getcollectr.com/explore/product/717609/pokemon-30th-celebration-mew-b-rgb");
  assert.equal(links.productUrl("https://app.getcollectr.com.evil.test/explore/product/717609", "collectr"), "");
  assert.equal(links.productUrl("https://app.getcollectr.com/?search=Mew", "collectr"), "");
});
