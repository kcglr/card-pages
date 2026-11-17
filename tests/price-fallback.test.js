const test = require('node:test');
const assert = require('node:assert/strict');
const ph = require('../search/price-history.js');
const pf = require('../search/price-fallback.js');
const pick = require('../search/price-pick.js');

// Weeks from 2024-02-12; n: 10 makes the last week 2024-04-15.
const FILE = ph.parse({
  v: 1, start: '2024-02-12', step: 7, n: 10,
  s: {
    '197662|Holofoil': [6, 150, null, 154, null],   // last price week 8: 2024-04-08
    '197662|Reverse Holofoil': [8, 280, 283],         // last price week 9: 2024-04-15
    '42387|Normal': [0, 900, 950],                    // last price week 1: ten weeks old
    '575571|Normal': [9, 1234],
  },
});
const OTHER = ph.parse({ v: 1, start: '2024-02-12', step: 7, n: 10, s: { '999|Holofoil': [9, 500] } });

test('the stand-in has the service\'s shape, with each subtype\'s latest price', () => {
  const got = pf.payloads(FILE, ['197662', 575571, 'x', '']);
  assert.deepEqual(Object.keys(got).sort(), ['197662', '575571']);
  assert.equal(got['197662'].asOf, '2024-04-15');
  assert.deepEqual(got['197662'].prices.map(r => [r.subTypeName, r.marketPrice]).sort(), [['Holofoil', 1.54], ['Reverse Holofoil', 2.83]]);
  assert.equal(got['197662'].prices[0].productId, 197662);
  // PricePick reads it like the service's answer.
  const row = pick.pickPriceRow({ productId: '197662', variant: 'Reverse Holo', name: 'Vaporeon' }, got['197662'], true);
  assert.equal(row.subTypeName, 'Reverse Holofoil');
});

test('a price more than four weeks older than the file\'s last week isn\'t used', () => {
  assert.deepEqual(pf.payloads(FILE, ['42387']), {});
  assert.deepEqual(pf.payloads(null, ['197662']), {});
});

test('fill: only what the service didn\'t answer, and its date when the service gave nothing', async () => {
  const loads = [];
  const load = key => { loads.push(key); return Promise.resolve(key === '134-vaporeon' ? FILE : key === '1-bulbasaur' ? OTHER : null); };

  const none = await pf.fill({ prices: {}, updatedAt: '', failed: 3 }, ['197662', '575571', '999', '575571', '777'], ['134-vaporeon', '1-bulbasaur', '134-vaporeon', ''], load);
  assert.deepEqual(loads, ['134-vaporeon', '1-bulbasaur']);
  assert.deepEqual(Object.keys(none.prices).sort(), ['197662', '575571', '999']);
  assert.equal(none.fallback, 3);
  assert.equal(none.failed, 0);
  assert.equal(none.updatedAt, '2024-04-15T00:00:00Z');

  const live = { productId: 197662, prices: [{ subTypeName: 'Holofoil', marketPrice: 2 }] };
  const some = await pf.fill({ prices: { '197662': live }, updatedAt: '2026-11-17T07:00:00Z', failed: 1 }, ['197662', '575571'], ['134-vaporeon'], load);
  assert.equal(some.prices['197662'], live, 'the service\'s own prices stay');
  assert.equal(some.prices['575571'].prices[0].marketPrice, 12.34);
  assert.equal(some.updatedAt, '2026-11-17T07:00:00Z');
  assert.equal(some.fallback, 1);
});

test('fill does nothing when nothing is missing, or when the files can\'t be had', async () => {
  let called = 0;
  const load = () => { called++; return Promise.reject(new Error('offline')); };
  const full = await pf.fill({ prices: { '1': {} }, updatedAt: 'u', failed: 0 }, ['1'], ['1-bulbasaur'], load);
  assert.equal(called, 0);
  assert.equal(full.fallback, 0);
  assert.equal(full.updatedAt, 'u');
  const off = await pf.fill({ prices: {}, updatedAt: '', failed: 2 }, ['1', '2'], ['1-bulbasaur'], load);
  assert.equal(off.fallback, 0);
  assert.equal(off.failed, 2);
  assert.deepEqual(off.prices, {});
});
