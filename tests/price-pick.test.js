const test = require('node:test');
const assert = require('node:assert/strict');
const pick = require('../search/price-pick.js');
// TCGplayer rows for Jungle Vaporeon (45123: 1st Edition, Unlimited and the
// "No Symbol" misprint share it) and Japanese Jungle Vaporeon (576650), as the
// price service sent them on 2026-11-16.
const sample = require('./fixtures/prices-sample.json').prices;

const jungle = { name: 'Vaporeon', lang: 'ENG', productId: '45123' };

test('a 1st Edition card takes the 1st Edition holo row', () => {
  const card = { ...jungle, variant: '1st Edition', rarity: '1st Edition' };
  const price = pick.price(card, sample['45123'], false);
  assert.deepEqual(price, { headline: '$312.49', value: 312.49, subtype: '1st Edition Holofoil', kind: 'market', direct: '' });
});

test('an Unlimited holo takes the Unlimited Holofoil row', () => {
  const card = { ...jungle, variant: 'Holo', rarity: 'Holo' };
  assert.equal(pick.price(card, sample['45123'], false).value, 51.86);
  assert.equal(pick.price(card, sample['45123'], false).direct, '$40', 'the cheapest TCGplayer Direct listing beside it');
  assert.equal(pick.pickPriceRow(card, sample['45123'], false).subTypeName, 'Unlimited Holofoil');
});

test('a printing with no row of its own gets no price when the product is shared', () => {
  const card = { ...jungle, variant: 'No Symbol', rarity: 'No Symbol' };
  assert.equal(pick.price(card, sample['45123'], false), null);
});

test('a holo skips the empty Unlimited Holofoil row for the plain Holofoil one', () => {
  const card = { name: 'Vaporeon', lang: 'JP', variant: 'Holo', rarity: 'Holo', productId: '576650' };
  assert.equal(pick.price(card, sample['576650'], true).headline, '$57.74');
});

test('a reverse holo without a reverse row is unpriced unless the product is its own', () => {
  const card = { name: 'Vaporeon', variant: 'Reverse Holo', rarity: 'Reverse Holo' };
  assert.equal(pick.price(card, sample['576650'], false), null);
  assert.equal(pick.price(card, sample['576650'], true).value, 57.74);
});

// Base Set Shadowless Charizard (106999), as the price service sent it on
// 2026-11-17: one $100,000 "1st Edition Holofoil" listing, which is also the
// payload's `preferred` row, beside the card's real "Unlimited Holofoil" price.
const zero = { lowPrice: 0, midPrice: 0, highPrice: 0, marketPrice: 0, directLowPrice: 0 };
const charizardFirst = { productId: 106999, subTypeName: '1st Edition Holofoil', lowPrice: 100000, midPrice: 100000, highPrice: 100000, marketPrice: 0, directLowPrice: 0 };
const charizardRows = [
  { productId: 106999, subTypeName: 'Normal', ...zero },
  { productId: 106999, subTypeName: 'Holofoil', ...zero },
  { productId: 106999, subTypeName: 'Reverse Holofoil', ...zero },
  { productId: 106999, subTypeName: '1st Edition', ...zero },
  charizardFirst,
  { productId: 106999, subTypeName: 'Unlimited Holofoil', lowPrice: 3187, midPrice: 5750, highPrice: 10000, marketPrice: 2172.24, directLowPrice: 0 },
  { productId: 106999, subTypeName: 'Unlimited', ...zero }
];
const charizard = { productId: 106999, prices: charizardRows, preferred: charizardFirst };
const shadowless = { id: '6-base1-4-shadowless', name: 'Charizard', lang: 'ENG', variant: '2nd Print (Shadowless)', rarity: '2nd Print (Shadowless)', productId: '106999' };

test('Shadowless Charizard takes Unlimited Holofoil, not the $100,000 1st Edition listing', () => {
  assert.deepEqual(pick.price(shadowless, charizard, true), { headline: '$2,172.24', value: 2172.24, subtype: 'Unlimited Holofoil', kind: 'market', direct: '' });
  // price-history.js passes today's rows without a `preferred` row.
  assert.equal(pick.pickPriceRow(shadowless, { prices: charizardRows }, true).subTypeName, 'Unlimited Holofoil');
});

test('a card that asks for 1st Edition still takes the 1st Edition row', () => {
  const card = { ...shadowless, variant: '1st Edition (Shadowless)', rarity: '1st Edition (Shadowless)' };
  assert.equal(pick.pickPriceRow(card, charizard, true).subTypeName, '1st Edition Holofoil');
  // Its only figure is a $100,000 listing with no sales: no price is shown.
  assert.equal(pick.price(card, charizard, true), null);
});

test('a 1st Edition or reverse row stands in only when no other row has a price', () => {
  const firstOnly = { prices: charizardRows.map((r) => (r.subTypeName === 'Unlimited Holofoil' ? { ...r, ...zero } : r)), preferred: charizardFirst };
  assert.equal(pick.pickPriceRow(shadowless, firstOnly, true).subTypeName, '1st Edition Holofoil');
  assert.equal(pick.price(shadowless, firstOnly, false), null);

  const reverse = { subTypeName: 'Reverse Holofoil', marketPrice: 9 };
  const holo = { subTypeName: 'Holofoil', marketPrice: 4 };
  const plain = { name: 'X', variant: 'Standard', rarity: 'Common' };
  assert.equal(pick.price(plain, { prices: [reverse, holo], preferred: reverse }, true).subtype, 'Holofoil');
  assert.equal(pick.price(plain, { prices: [reverse], preferred: reverse }, true).subtype, 'Reverse Holofoil');
});

test('a reverse holo with no priced reverse row skips a 1st Edition row', () => {
  const card = { name: 'X', variant: 'Reverse Holo', rarity: 'Reverse Holo' };
  const rows = [{ subTypeName: 'Reverse Holofoil' }, { subTypeName: '1st Edition Holofoil', marketPrice: 80 }, { subTypeName: 'Holofoil', marketPrice: 5 }];
  assert.equal(pick.price(card, { prices: rows }, true).subtype, 'Holofoil');
});

test('the market price, else the cheapest TCGplayer Direct listing, never the low or mid', () => {
  const rows = (row) => ({ prices: [Object.assign({ subTypeName: 'Normal' }, row)] });
  const card = { name: 'X', variant: 'Standard' };
  assert.deepEqual(pick.price(card, rows({ marketPrice: 2, midPrice: 3, lowPrice: 1, directLowPrice: 2.5 }), false),
    { headline: '$2.00', value: 2, subtype: 'Normal', kind: 'market', direct: '$2.50' });
  assert.deepEqual(pick.price(card, rows({ marketPrice: 0, midPrice: 3, lowPrice: 1, directLowPrice: 3.9 }), false),
    { headline: '$3.90', value: 3.9, subtype: 'Normal', kind: 'direct', direct: '' });
  assert.equal(pick.price(card, rows({ marketPrice: 0, midPrice: 3, lowPrice: 1 }), false), null, 'no sales, no Direct listing');
  // The low and mid still help choose the printing's row.
  assert.deepEqual(pick.bestAmount({ lowPrice: 1 }), { kind: 'low', value: 1 });
  assert.equal(pick.price(card, rows({}), false), null);
  assert.equal(pick.price(card, null, true), null);
});

test('dollar amounts read like the price stickers', () => {
  assert.equal(pick.formatUsd(312.49), '$312.49');
  assert.equal(pick.formatUsd(20), '$20');
  assert.equal(pick.formatUsd(5), '$5.00');
  assert.equal(pick.formatUsd(1234.5), '$1,234.50');
  assert.equal(pick.formatUsd(NaN), '');
});
