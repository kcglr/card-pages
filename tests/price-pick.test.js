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
  assert.deepEqual(price, { headline: '$312.49', value: 312.49, subtype: '1st Edition Holofoil', kind: 'market', range: '$169.99–$239.99' });
});

test('an Unlimited holo takes the Unlimited Holofoil row', () => {
  const card = { ...jungle, variant: 'Holo', rarity: 'Holo' };
  assert.equal(pick.price(card, sample['45123'], false).value, 51.86);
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

test('market price first, then mid, then the lowest listing', () => {
  const rows = (row) => ({ prices: [Object.assign({ subTypeName: 'Normal' }, row)] });
  const card = { name: 'X', variant: 'Standard' };
  assert.equal(pick.price(card, rows({ marketPrice: 2, midPrice: 3, lowPrice: 1 }), false).kind, 'market');
  assert.equal(pick.price(card, rows({ marketPrice: 0, midPrice: 3, lowPrice: 1 }), false).kind, 'mid');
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
