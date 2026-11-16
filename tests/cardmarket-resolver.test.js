const test = require("node:test");
const assert = require("node:assert/strict");
const { createResolver, selectProduct, variantMatches } = require("../search/cardmarket-resolver.js");

const card = { id: "151-eng_sv03.5-205-holo", name: "Mew ex", set: "151 · 205/165", lang: "ENG", variant: "Holo" };
const candidate = { id: "sv03.5-205", name: "Mew ex", localId: "205", set: { name: "151" }, variants_detailed: [
  { type: "holo", thirdParty: { cardmarket: 720951 } },
  { type: "metal", thirdParty: { cardmarket: 720951 } },
  { type: "holo", foil: "gold", thirdParty: { cardmarket: 733800 } },
  { type: "holo", size: "jumbo", thirdParty: { cardmarket: 814545 } }
] };
function fixtureFetch(values, calls = []) {
  return async (url) => {
    calls.push(url);
    const value = values[url.replace("https://api.tcgdex.net/v2/", "")];
    return { ok: value !== undefined, status: value === undefined ? 404 : 200, json: async () => value };
  };
}

test("paper, metal and jumbo use distinct actual product IDs", () => {
  assert.equal(selectProduct(card, candidate), "733800");
  assert.equal(selectProduct({ ...card, variant: "Metal Card" }, candidate), "720951");
  assert.equal(selectProduct({ ...card, variant: "Jumbo" }, candidate), "814545");
});
test("number, name and set must all agree", () => {
  for (const change of [{ localId: "151" }, { name: "Mewtwo ex" }, { set: { name: "Paldean Fates" } }]) {
    assert.equal(selectProduct(card, { ...candidate, ...change }), "");
  }
});
test("RGB identifiers, spaced promos and known set aliases resolve consistently", () => {
  assert.equal(selectProduct({ ...card, name: "Mew", set: "30th Celebration · B/RGB" }, { ...candidate, name: "Mew", localId: "B", set: { name: "30th Celebration" } }), "733800");
  assert.equal(selectProduct({ ...card, set: "Sword & Shield Promos · SWSH 001" }, { ...candidate, localId: "SWSH001", set: { name: "SWSH Black Star Promos" } }), "733800");
  assert.equal(variantMatches("Expansion Stamp", { type: "holo", stamp: ["set-logo"] }), true);
  assert.equal(variantMatches("Holo", { type: "holo", stamp: ["set-logo"] }), false);
});
test("ambiguous IDs and incompatible variant languages are rejected", () => {
  assert.equal(selectProduct(card, { ...candidate, variants_detailed: [
    { type: "holo", thirdParty: { cardmarket: 1 } }, { type: "holo", thirdParty: { cardmarket: 2 } }
  ] }), "");
  assert.equal(selectProduct(card, { ...candidate, variants_detailed: [
    { type: "holo", languages: ["ja"], thirdParty: { cardmarket: 1 } }
  ] }), "");
});
test("rare finishes never become a base holo", () => {
  assert.equal(variantMatches("Holo", { type: "holo", stamp: ["1st-edition"] }), false);
  assert.equal(variantMatches("Holo", { type: "holo", subtype: "missing-expansion-symbol" }), false);
  assert.equal(variantMatches("Reverse Holo", { type: "reverse", foil: "masterball" }), false);
  assert.equal(variantMatches("Master Ball Holo", { type: "reverse", foil: "masterball" }), true);
});
test("Pages resolves English product IDs and caches catalog requests", async () => {
  const calls = [];
  const resolve = createResolver(fixtureFetch({
    "en/cards?name=Mew%20ex": [{ id: "sv03.5-205", name: "Mew ex", localId: "205" }],
    "en/cards/sv03.5-205": candidate
  }, calls));
  const result = await resolve(card);
  assert.equal(result.status, "matched");
  assert.equal(result.url, "https://www.cardmarket.com/en/Pokemon/Products?idProduct=733800&language=1");
  assert.match((await resolve({ ...card, variant: "Metal Card" })).url, /idProduct=720951/);
  assert.equal(calls.length, 2);
});
test("Japanese set code and species identity are required", async () => {
  const japanese = { ...card, id: "151-jpn_sv2a-151-holo", lang: "JP", set: "Pokémon Card 151 · 151/165" };
  const catalog = { "ja/cards/sv2a-151": { localId: "151", set: { id: "SV2a" }, dexId: [151],
    variants_detailed: [{ type: "holo", thirdParty: { cardmarket: 719604 } }] } };
  const result = await createResolver(fixtureFetch(catalog))(japanese);
  assert.match(result.url, /idProduct=719604&language=7/);
  catalog["ja/cards/sv2a-151"].dexId = [150];
  assert.equal((await createResolver(fixtureFetch(catalog))(japanese)).status, "not_found");
});
test("first edition and reverse holo offer filters survive direct linking", async () => {
  for (const [variant, metadata, parameter] of [
    ["1st Edition Holo", { type: "holo", stamp: ["1st-edition"] }, "isFirstEd"],
    ["Reverse Holo", { type: "reverse" }, "isReverseHolo"]
  ]) {
    const resolve = createResolver(fixtureFetch({ "en/cards?name=Mew%20ex": [candidate],
      "en/cards/sv03.5-205": { ...candidate, variants_detailed: [{ ...metadata, thirdParty: { cardmarket: 123 } }] } }));
    assert.equal(new URL((await resolve({ ...card, variant })).url).searchParams.get(parameter), "Y");
  }
});
test("unsupported languages use an honest fallback without a network request", async () => {
  const resolve = createResolver(async () => { throw new Error("must not fetch"); });
  const result = await resolve({ ...card, lang: "CN" });
  assert.equal(result.status, "not_found");
  assert.equal(result.url, "");
  assert.match(result.searchUrl, /Products\/Search/);
});
test("network failures can be retried", async () => {
  let attempts = 0;
  const resolve = createResolver(async () => {
    attempts++;
    if (attempts <= 2) throw new Error("offline");
    return { ok: true, json: async () => [] };
  });
  assert.equal((await resolve(card)).status, "unavailable");
  assert.equal((await resolve(card)).status, "not_found");
  assert.equal(attempts, 3);
});

test("a transient failure is retried automatically, but rate limits are not", async () => {
  let calls = 0;
  const resolve = createResolver(async () => {
    if (++calls === 1) throw new TypeError("Failed to fetch");
    return { ok: true, json: async () => [] };
  });
  assert.equal((await resolve(card)).status, "not_found");
  assert.equal(calls, 2);
  calls = 0;
  const limited = createResolver(async () => { calls++; return { ok: false, status: 429 }; });
  assert.equal((await limited(card)).status, "unavailable");
  assert.equal(calls, 1);
});
