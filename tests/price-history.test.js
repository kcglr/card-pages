const test = require('node:test');
const assert = require('node:assert/strict');
const ph = require('../search/price-history.js');
const core = require('../search/collection-core.js');

// Weeks from 2024-02-12: week 0 is that Monday, week 2 is 2024-02-26.
const RAW = {
  v: 1, start: '2024-02-12', step: 7, n: 5,
  s: {
    '610377|Holofoil': [1, 30, null, 32, 40],
    '610377|Reverse Holofoil': [2, 50, 55, 60],
    '610378|Normal': [4, 900],
    'bad|Normal': [0, 1],
    '1|Too long': [3, 1, 2, 3, 4],
  },
};

test('a file is checked as it loads', () => {
  const f = ph.parse(RAW);
  assert.deepEqual(Object.keys(f.series).sort(), ['610377|Holofoil', '610377|Reverse Holofoil', '610378|Normal']);
  assert.equal(ph.lastDate(f), '2024-03-11');
  for (const bad of [null, {}, { v: 2, start: '2024-02-12', step: 7, n: 1, s: {} }, { v: 1, start: 'x', step: 7, n: 1, s: {} }]) {
    assert.equal(ph.parse(bad), null);
  }
});

test('points are dated by week, and weeks without a price are left out', () => {
  const f = ph.parse(RAW);
  assert.deepEqual(ph.points(f, '610377', 'Holofoil'), [
    { date: '2024-02-19', usd: 0.3 },
    { date: '2024-03-04', usd: 0.32 },
    { date: '2024-03-11', usd: 0.4 },
  ]);
  assert.deepEqual(ph.points(f, '610377', 'Unlimited'), []);
  assert.deepEqual(ph.subtypes(f, '610377').sort(), ['Holofoil', 'Reverse Holofoil']);
});

test('the subtype is the one the card is priced with today, else the price rule picks', () => {
  const f = ph.parse(RAW);
  const reverse = { productId: '610377', variant: 'Reverse Holo', rarity: 'Rare', name: 'Vaporeon' };
  const holo = { productId: '610377', variant: 'Holo', rarity: 'Rare', name: 'Vaporeon' };
  assert.equal(ph.subtypeFor(reverse, f, false), 'Reverse Holofoil');
  assert.equal(ph.subtypeFor(holo, f, false), 'Holofoil');
  assert.equal(ph.subtypeFor(Object.assign({}, holo, { price: { subtype: 'Reverse Holofoil' } }), f, false), 'Reverse Holofoil',
    "today's row wins");
  assert.equal(ph.subtypeFor(Object.assign({}, holo, { price: { subtype: 'Gone' } }), f, false), 'Holofoil');
  assert.equal(ph.subtypeFor({ productId: '999' }, f, true), null);
  assert.equal(ph.subtypeFor({ productId: '' }, f, true), null);
  assert.deepEqual(ph.cardPoints(reverse, f, false).map(p => p.usd), [0.5, 0.55, 0.6]);
});

test("the binder's charts read it like saved prices", () => {
  const f = ph.parse(RAW);
  const hist = ph.toHistory([
    { id: 'a', points: ph.points(f, '610377', 'Holofoil') },
    { id: 'b', points: ph.points(f, '610378', 'Normal') },
  ]);
  assert.deepEqual(hist.days.map(d => d.date), ['2024-02-19', '2024-03-04', '2024-03-11']);
  assert.deepEqual(core.pricesOn(hist, '2024-02-26'), { a: 0.3 }, 'a missing week keeps the last price');
  assert.deepEqual(core.pricesOn(hist, '2024-03-11'), { a: 0.4, b: 9 });
  // This browser's own saved day wins on a day both have.
  const mine = core.recordDay(null, '2024-03-11', { a: 0.45 });
  assert.deepEqual(core.pricesOn(core.mergeHistory(mine, hist), '2024-03-11'), { a: 0.45, b: 9 });
});

test('files load once, a missing one is null, and a failed one is tried again', async () => {
  const calls = [];
  const ok = { ok: true, status: 200, json: () => Promise.resolve(RAW) };
  const fetchFn = url => { calls.push(url); return Promise.resolve(url.includes('134-') ? ok : { ok: false, status: 404 }); };
  const a = await ph.load('134-vaporeon', fetchFn);
  const b = await ph.load('134-vaporeon', fetchFn);
  assert.equal(a, b);
  assert.equal(calls.filter(u => u === 'history/134-vaporeon.json').length, 1);
  assert.equal(await ph.load('133-eevee', fetchFn), null);
  assert.equal(await ph.load('../x', fetchFn), null);
  let fail = true;
  const flaky = () => Promise.resolve(fail ? { ok: false, status: 503 } : ok);
  assert.equal(await ph.load('6-charizard', flaky), null);
  fail = false;
  assert.ok(await ph.load('6-charizard', flaky), 'tried again after a failure');
});
