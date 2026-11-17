const test = require('node:test');
const assert = require('node:assert/strict');
const core = require('../search/collection-core.js');

const NOW = '2026-11-16T19:00:00.000Z';
const LATER = '2026-11-17T08:00:00.000Z';
const IMG = 'https://assets.tcgdex.net/en/base/base2/12/low.webp';

// Jungle Vaporeon as the catalog files it: 1st Edition, Unlimited and the
// "No Symbol" misprint share TCGplayer product 45123.
function jungle() {
  const base = { name: 'Vaporeon', lang: 'ENG', set: 'Jungle · 12/64', setName: 'Jungle', cardNumber: '12/64',
    released: '1999-06-15', image: IMG, imageLarge: IMG.replace('low', 'high'), productId: '45123' };
  return {
    key: '134-vaporeon',
    cards: [
      { ...base, id: '134-base2-12-firstEdition', variant: '1st Edition', rarity: '1st Edition' },
      { ...base, id: '134-base2-12-holo', variant: 'Holo', rarity: 'Holo' },
      { ...base, id: '134-base2-12-firstEditiondmisprint', variant: 'No Symbol', rarity: 'No Symbol' },
      { ...base, id: '134-jpn_b02-23-holo', lang: 'JP', set: 'Pokémon Jungle · 023/048', setName: 'Pokémon Jungle', cardNumber: '023/048', variant: 'Holo', rarity: 'Holo', productId: '576650' },
      { ...base, id: '134-cn-1-normal', lang: 'CN', set: 'Gem Pack · 001', setName: 'Gem Pack', cardNumber: '001', variant: 'Standard', rarity: 'Standard', productId: '' }
    ]
  };
}

function copyOf(card, extra) {
  const data = jungle();
  return Object.assign({ card: card.id, species: data.key, snap: core.snapOf(card, core.pidCounts(data.cards)) }, extra || {});
}

test('a snapshot keeps what pricing and display need, and whether the product is shared', () => {
  const data = jungle();
  const snap = core.snapOf(data.cards[0], core.pidCounts(data.cards));
  assert.deepEqual(snap, {
    name: 'Vaporeon', lang: 'ENG', set: 'Jungle', no: '12/64', variant: '1st Edition', rarity: '1st Edition',
    released: '1999-06-15', pid: '45123', pidUnique: false, img: IMG, imgL: IMG.replace('low', 'high')
  });
  assert.equal(core.snapOf(data.cards[3], core.pidCounts(data.cards)).pidUnique, true);
  assert.equal(core.snapOf(data.cards[4], core.pidCounts(data.cards)).pid, '');
});

test('saved pictures are kept from PokéCottage, TCGplayer and TCGdex, and dropped from anywhere else', () => {
  const data = jungle();
  const counts = core.pidCounts(data.cards);
  for (const url of ['https://pokecottagecdn.com/mastersets/images/cards/vaporeon__thumb.webp',
                     'https://tcgplayer-cdn.tcgplayer.com/product/45123_in_400x400.jpg',
                     'https://assets.tcgdex.net/en/base/base2/12/low.webp']) {
    assert.equal(core.snapOf(Object.assign({}, data.cards[0], { image: url }), counts).img, url);
  }
  const other = 'https://example.org/vaporeon.webp';
  const gone = core.snapOf(Object.assign({}, data.cards[0], { image: other, imageLarge: other }), counts);
  assert.equal(gone.img, '');
  assert.equal(gone.imgL, '');
});

test('a copy is cleaned: quantity clamped, unknown grades and currencies fixed, foreign images dropped', () => {
  const card = jungle().cards[0];
  const copy = core.cleanCopy(copyOf(card, {
    qty: 5000, cond: { kind: 'graded', by: 'Nobody', grade: '11', cert: '12 34<b>' },
    paid: { amount: '250', cur: 'GBP' }, bought: '2026-02-30', value: -3, note: 'x'.repeat(900),
    evil: '<script>', snap: { ...core.snapOf(card), img: 'https://evil.example/a.png', name: 'Va\u0000poreon' }
  }), NOW);
  assert.equal(copy.qty, 999);
  assert.deepEqual(copy.cond, { kind: 'graded', by: 'Other', grade: '10', cert: '1234b' });
  assert.deepEqual(copy.paid, { amount: 250, cur: 'USD', usd: 250, try: null, rateDate: '' });
  assert.equal(copy.bought, '');
  assert.equal(copy.value, null);
  assert.equal(copy.note.length, 500);
  assert.equal(copy.evil, undefined);
  assert.equal(copy.snap.img, '');
  assert.equal(copy.snap.name, 'Va poreon');
  assert.match(copy.uid, /^c_[a-z0-9]{10}$/);
  assert.equal(core.cleanCopy({ card: 'x', species: '../../etc' }), null);
  assert.equal(core.cleanCopy({ card: '', species: '134-vaporeon' }), null);
  assert.equal(core.cleanCopy(copyOf(card, { qty: 0 })).qty, 1);
});

test('the model finds copies by card id, or by product for a card filed under two Pokémon', () => {
  const data = jungle();
  const m = new core.Model();
  m.add(copyOf(data.cards[0], { qty: 2 }), NOW);
  assert.equal(m.qtyFor(data.cards[0]), 2);
  assert.equal(m.qtyFor(data.cards[1]), 0, 'another variant of the same product is another card');
  // The same physical card in another Pokémon's file has another id.
  const twin = { ...data.cards[0], id: '135-base2-12-firstEdition' };
  assert.equal(m.qtyFor(twin), 2);
  // A card without a product has no signature to match on.
  m.add(copyOf(data.cards[4]), NOW);
  assert.equal(m.qtyFor({ ...data.cards[4], id: 'other' }), 0);
  assert.equal(m.count(), 3);
});

test('edit, remove and undo', () => {
  const card = jungle().cards[1];
  const m = new core.Model();
  const a = m.add(copyOf(card), NOW);
  const edited = m.update(a.uid, { qty: 3, cond: { kind: 'raw', grade: 'LP' } }, LATER);
  assert.equal(edited.qty, 3);
  assert.equal(edited.added, a.added);
  assert.equal(edited.updated, LATER);
  const gone = m.remove(a.uid, LATER);
  assert.equal(m.qtyFor(card), 0);
  assert.deepEqual(m.doc.removed.map(r => r.uid), [a.uid]);
  m.restore(gone, '2026-11-17T08:00:05.000Z');
  assert.equal(m.qtyFor(card), 3);
  assert.equal(m.doc.removed.length, 0);
  assert.equal(m.doc.local.changes, 4);
});

test('merging two copies of a collection: newer edits win and removals stick', () => {
  const card = jungle().cards[1];
  const m = new core.Model();
  const kept = m.add(copyOf(card), NOW);
  const dropped = m.add(copyOf(card, { qty: 2 }), NOW);
  const other = core.cleanDoc(JSON.parse(JSON.stringify(m.doc)));
  m.update(kept.uid, { qty: 4 }, LATER); // edited here later
  m.remove(dropped.uid, LATER); // removed here
  other.copies[0].qty = 9; other.copies[0].updated = NOW; // older edit elsewhere
  const merged = core.merge(other, m.doc);
  assert.deepEqual(merged.copies.map(c => [c.uid, c.qty]), [[kept.uid, 4]]);
  assert.deepEqual(merged.removed.map(r => r.uid), [dropped.uid]);
  // Edited after the removal on the other device: it comes back.
  other.copies[1].updated = '2026-11-18T00:00:00.000Z';
  assert.equal(core.merge(other, m.doc).copies.length, 2);
});

test('reconciling with a rebuilt catalog: refresh, move, mark unmatched, never delete', () => {
  const data = jungle();
  const copies = [
    core.cleanCopy(copyOf(data.cards[0]), NOW), // id unchanged, image changes
    core.cleanCopy(copyOf(data.cards[1]), NOW), // id renamed upstream
    core.cleanCopy(copyOf(data.cards[3]), NOW), // set renamed and id changed
    core.cleanCopy(copyOf(data.cards[4]), NOW) // gone from the catalog
  ];
  const next = jungle();
  next.cards[0].image = IMG.replace('/12/', '/13/');
  next.cards[1].id = '134-base2-12-unlimitedHolo';
  next.cards[3].id = '134-jpn_b02-023-holo';
  next.cards[3].setName = 'Pokemon Jungle (Expansion Pack)';
  next.cards.splice(4, 1);
  const patches = core.reconcile(copies, next);
  const byUid = Object.fromEntries(patches.map(p => [p.uid, p]));
  assert.equal(byUid[copies[0].uid].kind, 'refresh');
  assert.equal(byUid[copies[0].uid].fields.snap.img, next.cards[0].image);
  assert.deepEqual([byUid[copies[1].uid].kind, byUid[copies[1].uid].rule, byUid[copies[1].uid].fields.card], ['moved', 'set', '134-base2-12-unlimitedHolo']);
  assert.deepEqual(byUid[copies[1].uid].fields.moved, ['134-base2-12-holo']);
  assert.deepEqual([byUid[copies[2].uid].kind, byUid[copies[2].uid].rule], ['moved', 'name']);
  assert.deepEqual(byUid[copies[3].uid], { uid: copies[3].uid, fields: { unmatched: true }, kind: 'unmatched' });
  assert.equal(core.reconcile([copies[0]], jungle()).length, 0, 'nothing to do when nothing changed');
});

test('an ambiguous match is not guessed', () => {
  const data = jungle();
  const copy = core.cleanCopy(copyOf(data.cards[1]), NOW);
  const next = jungle();
  next.cards[1].id = 'renamed-a';
  next.cards.push({ ...next.cards[1], id: 'renamed-b' });
  assert.equal(core.reconcile([copy], next)[0].kind, 'unmatched');
});

test('a renamed Pokémon slug is found by its Dex number', () => {
  const index = { species: [{ key: '29-nidoran-female', number: 29 }, { key: '134-vaporeon', number: 134 }] };
  assert.equal(core.speciesFor('134-vaporeon', index).key, '134-vaporeon');
  assert.equal(core.speciesFor('29-nidoran-f', index).key, '29-nidoran-female');
  assert.equal(core.speciesFor('9999-missingno', index), null);
});

test('totals: value × quantity, my value first, unpriced not counted, gain only where both are known', () => {
  const data = jungle();
  const copies = [
    core.cleanCopy(copyOf(data.cards[0], { qty: 2, paid: { amount: 200, cur: 'USD' } }), NOW),
    core.cleanCopy(copyOf(data.cards[1], { paid: { amount: 1500, cur: 'TRY', usd: 50, try: 1500 } }), NOW),
    core.cleanCopy(copyOf(data.cards[3], { cond: { kind: 'graded', by: 'PSA', grade: '9' } }), NOW),
    core.cleanCopy(copyOf(data.cards[4], { value: 12 }), NOW),
    core.cleanCopy(copyOf(data.cards[2], { paid: { amount: 30, cur: 'USD' } }), NOW)
  ];
  const prices = { '134-base2-12-firstEdition': 312.49, '134-base2-12-holo': 51.86, '134-jpn_b02-23-holo': 57.74 };
  const t = core.totals(copies, c => prices[c.card] ? { value: prices[c.card], kind: 'market' } : null);
  assert.equal(t.cards, 6);
  assert.equal(t.printings, 5);
  assert.equal(t.species, 1);
  assert.equal(t.value, 312.49 * 2 + 51.86 + 57.74 + 12);
  assert.equal(t.unpriced, 1);
  assert.equal(t.gradedRaw, 1);
  assert.equal(t.mine, 1);
  assert.equal(t.cost, 400 + 50 + 30);
  assert.equal(t.gainCards, 3);
  assert.equal(t.gain, Math.round((312.49 * 2 + 51.86 - 450) * 100) / 100);
  assert.ok(Math.abs(t.gainPct - t.gain / 450) < 1e-9);
  assert.equal(core.totals([], () => null).gainPct, null);
});

test('typed amounts in English and Turkish', () => {
  assert.equal(core.parseAmount('1,250.50', 'en'), 1250.5);
  assert.equal(core.parseAmount('1.250,50', 'tr'), 1250.5);
  assert.equal(core.parseAmount('1.250,50', 'en'), 1250.5);
  assert.equal(core.parseAmount('1,250', 'en'), 1250);
  assert.equal(core.parseAmount('1.250', 'tr'), 1250);
  assert.equal(core.parseAmount('1.250', 'en'), 1.25);
  assert.equal(core.parseAmount('12,5', 'tr'), 12.5);
  assert.equal(core.parseAmount('12,5', 'en'), 12.5);
  assert.equal(core.parseAmount('₺ 10.300', 'tr'), 10300);
  assert.equal(core.parseAmount('$312.49', 'en'), 312.49);
  assert.equal(core.parseAmount('1.250.000', 'tr'), 1250000);
  assert.equal(core.parseAmount('1,2,3.4.5', 'en'), null);
  assert.equal(core.parseAmount('abc', 'en'), null);
  assert.equal(core.parseAmount('0', 'en'), null);
  assert.equal(core.parseAmount('', 'en'), null);
});

test('a price paid in lira or euros is converted at its date’s rate', () => {
  const rates = { TRY: 41.2, EUR: 0.86 };
  assert.deepEqual(core.convertPaid({ amount: 10300, cur: 'TRY' }, rates, '2026-10-03'),
    { amount: 10300, cur: 'TRY', usd: 250, try: 10300, rateDate: '2026-10-03' });
  assert.deepEqual(core.convertPaid({ amount: 100, cur: 'EUR' }, rates, '2026-10-03'),
    { amount: 100, cur: 'EUR', usd: 116.28, try: 4790.74, rateDate: '2026-10-03' });
  assert.deepEqual(core.convertPaid({ amount: 20, cur: 'USD' }, null, ''), { amount: 20, cur: 'USD', usd: 20, try: null, rateDate: '' });
  assert.equal(core.needsRate({ amount: 20, cur: 'USD', usd: 20, try: null }), true);
  assert.equal(core.needsRate(null), false);
});

test('backups: a round trip keeps everything, and bad files are refused', () => {
  const data = jungle();
  const m = new core.Model();
  m.add(copyOf(data.cards[0], { qty: 2, note: 'from a binder at a flea market' }), NOW);
  m.remove(m.add(copyOf(data.cards[1]), NOW).uid, LATER);
  const text = JSON.stringify(core.exportDoc(m.doc, LATER));
  const back = core.parseFile(text);
  assert.equal(back.ok, true);
  assert.deepEqual(back.summary, { cards: 2, entries: 1, species: 1, saved: LATER });
  assert.deepEqual(back.doc.copies, m.doc.copies);
  assert.equal(back.doc.removed.length, 1);
  assert.equal(back.doc.local, undefined, 'device-only state is not exported');
  assert.equal(core.parseFile('{').error, 'json');
  assert.equal(core.parseFile('{"format":"other","version":1}').error, 'format');
  assert.equal(core.parseFile(JSON.stringify({ format: core.FORMAT, version: 99 })).error, 'newer');
  assert.equal(core.parseFile(42).error, 'size');
  const hostile = core.parseFile(JSON.stringify({ format: core.FORMAT, version: 1, copies: [
    { card: '<img src=x onerror=alert(1)>', species: '134-vaporeon', snap: { img: 'javascript:alert(1)' } }, 'nope', null] }));
  assert.equal(hostile.doc.copies.length, 1);
  assert.equal(hostile.doc.copies[0].snap.img, '');
});

test('the CSV has one row per entry and defuses formulas', () => {
  const data = jungle();
  const m = new core.Model();
  m.add(copyOf(data.cards[0], { qty: 2, note: '=HYPERLINK("x")', paid: { amount: 10, cur: 'USD' } }), NOW);
  const lines = core.toCsv(m.doc).trim().split('\r\n');
  assert.equal(lines.length, 2);
  assert.match(lines[0], /^card,pokemon,name,language,set,number,variant,quantity/);
  assert.match(lines[1], /^134-base2-12-firstEdition,134-vaporeon,Vaporeon,ENG,Jungle,12\/64,1st Edition,2,NM,/);
  assert.match(lines[1], /"'=HYPERLINK\(""x""\)"/);
});

// Collect mode (§1.3 of the plan): what one tap on a pocket does.
function tap(m, card, species, now) {
  const step = core.tapAction(m.copiesFor(card));
  if (step.action === 'add') return { step, copy: m.add(core.quickCopy(card, species, core.pidCounts(jungle().cards)), now) };
  if (step.action === 'remove') return { step, copy: m.remove(step.uid, now) };
  return { step };
}

test('collect mode: a tap adds one plain copy, a second tap takes it back, and both undo', () => {
  const data = jungle();
  const m = new core.Model();
  const first = tap(m, data.cards[0], data.key, NOW);
  assert.equal(first.step.action, 'add');
  assert.equal(m.qtyFor(data.cards[0]), 1);
  assert.deepEqual(first.copy.cond, { kind: 'raw', grade: 'NM' });
  assert.equal(first.copy.paid, null);
  assert.equal(first.copy.species, '134-vaporeon');
  assert.equal(first.copy.snap.variant, '1st Edition');
  assert.equal(first.copy.snap.pidUnique, false);
  // Undo of the add: the copy goes, leaving a tombstone for a sync.
  m.remove(first.copy.uid, LATER);
  assert.equal(m.qtyFor(data.cards[0]), 0);
  assert.deepEqual(m.doc.removed.map(r => r.uid), [first.copy.uid]);
  // Tap, then tap again: the second takes the mark back.
  tap(m, data.cards[1], data.key, NOW);
  const second = tap(m, data.cards[1], data.key, LATER);
  assert.equal(second.step.action, 'remove');
  assert.equal(m.qtyFor(data.cards[1]), 0);
  // Undo of that removal brings back the same entry.
  m.restore(second.copy, LATER);
  assert.equal(m.qtyFor(data.cards[1]), 1);
  assert.equal(m.all()[0].uid, second.copy.uid);
  assert.equal(m.doc.removed.some(r => r.uid === second.copy.uid), false);
});

test('collect mode: a copy with details, or more than one copy, is never removed by a tap', () => {
  const data = jungle();
  const card = data.cards[0];
  const details = [
    { paid: { amount: 40, cur: 'USD' } },
    { bought: '2026-01-02' },
    { cond: { kind: 'graded', by: 'PSA', grade: '9' } },
    { cond: { kind: 'raw', grade: 'LP' } },
    { value: 80 },
    { note: 'from my first pack' }
  ];
  details.forEach(extra => {
    const m = new core.Model();
    m.add(copyOf(card, extra), NOW);
    const result = tap(m, card, data.key, LATER);
    assert.deepEqual(result.step, { action: 'keep', why: 'details', qty: 1 }, JSON.stringify(extra));
    assert.equal(m.qtyFor(card), 1);
  });
  const many = new core.Model();
  many.add(copyOf(card, { qty: 3 }), NOW);
  assert.deepEqual(tap(many, card, data.key, LATER).step, { action: 'keep', why: 'many', qty: 3 });
  const two = new core.Model();
  two.add(copyOf(card), NOW);
  two.add(copyOf(card), NOW);
  assert.deepEqual(tap(two, card, data.key, LATER).step, { action: 'keep', why: 'many', qty: 2 });
  assert.equal(two.qtyFor(card), 2);
});

test('progress counts the printings shown, so a language filter gives that master set', () => {
  const data = jungle();
  const m = new core.Model();
  assert.deepEqual(core.progress(data.cards, m), { owned: 0, total: 5, pct: 0 });
  m.add(copyOf(data.cards[0]), NOW);
  m.add(copyOf(data.cards[3]), NOW);
  assert.deepEqual(core.progress(data.cards, m), { owned: 2, total: 5, pct: 40 });
  const eng = data.cards.filter(c => c.lang === 'ENG');
  assert.deepEqual(core.progress(eng, m), { owned: 1, total: 3, pct: 33 });
  const jp = data.cards.filter(c => c.lang === 'JP');
  assert.deepEqual(core.progress(jp, m), { owned: 1, total: 1, pct: 100 });
  assert.deepEqual(core.progress([], m), { owned: 0, total: 0, pct: 0 });
  // Owning any shows at least 1%; only a full set shows 100%.
  const big = Array.from({ length: 300 }, (_, i) => ({ ...data.cards[1], id: 'big-' + i, cardNumber: String(i), productId: '' }));
  const one = new core.Model();
  one.add(copyOf(big[0]), NOW);
  assert.equal(core.progress(big, one).pct, 1);
  big.slice(1).forEach(c => one.add(copyOf(c), NOW));
  assert.equal(core.progress(big.slice(0, 299).concat([{ ...big[0], id: 'missing' , cardNumber: 'x' }]), one).pct, 99);
  assert.equal(core.progress(big, one).pct, 100);
});

test('a tag-team card marked in one binder shows as owned in the other', () => {
  // Rowlet & Alolan Exeggutor-GX is filed under both Pokémon, with two ids.
  const base = { name: 'Rowlet & Alolan Exeggutor-GX', lang: 'ENG', set: 'Unified Minds · 214/236', setName: 'Unified Minds',
    cardNumber: '214/236', variant: 'Holo', rarity: 'Holo', released: '2019-08-02', image: IMG, productId: '196930' };
  const rowlet = { ...base, id: '722-sm11-214-holo', species: '722-rowlet' };
  const exeggutor = { ...base, id: '103-sm11-214-holo', species: '103-exeggutor' };
  const m = new core.Model();
  const marked = tap(m, rowlet, '722-rowlet', NOW);
  assert.equal(marked.step.action, 'add');
  assert.equal(m.qtyFor(exeggutor), 1);
  assert.deepEqual(core.progress([exeggutor], m), { owned: 1, total: 1, pct: 100 });
  assert.equal(m.count(), 1, 'counted once');
  // A tap in Exeggutor's binder sees the same copy and takes it back.
  const back = tap(m, exeggutor, '103-exeggutor', LATER);
  assert.equal(back.step.action, 'remove');
  assert.equal(back.copy.uid, marked.copy.uid);
  assert.equal(m.qtyFor(rowlet), 0);
});

// Phase 4: breakdowns, the price history, the chart's lines and top movers.
const D = n => core.shiftDay('2026-11-01', n);

test('breakdowns by set, language and Pokémon add up to the total, with unpriced cards counted', () => {
  const data = jungle();
  const m = new core.Model();
  m.add(copyOf(data.cards[0], { qty: 2 }), NOW);             // ENG Jungle, $100 each
  m.add(copyOf(data.cards[1]), NOW);                         // ENG Jungle, $30
  m.add(copyOf(data.cards[3], { value: 55 }), NOW);          // JP, my value
  m.add(copyOf(data.cards[4], { qty: 3 }), NOW);             // CN, no price
  const prices = { '134-base2-12-firstEdition': 100, '134-base2-12-holo': 30 };
  const priceOf = c => prices[c.card] ? { value: prices[c.card] } : null;
  const total = core.totals(m.all(), priceOf).value;
  for (const by of ['set', 'lang', 'pokemon']) {
    const b = core.breakdown(m.all(), priceOf, by);
    assert.equal(b.total, total, by);
    assert.equal(Math.round(b.rows.reduce((s, r) => s + r.value, 0) * 100) / 100, total, by + ' rows add up');
    assert.equal(b.rows.reduce((s, r) => s + r.cards, 0), 7, by + ' cards');
    assert.equal(b.unpriced, 3);
  }
  const sets = core.breakdown(m.all(), priceOf, 'set');
  assert.deepEqual(sets.rows.map(r => [r.key, r.cards, r.value, r.unpriced]),
    [['ENG|Jungle', 3, 230, 0], ['JP|Pokémon Jungle', 1, 55, 0], ['CN|Gem Pack', 3, 0, 3]]);
  assert.deepEqual(core.breakdown(m.all(), priceOf, 'lang').rows.map(r => r.key), ['ENG', 'JP', 'CN']);
  assert.deepEqual(core.breakdown(m.all(), priceOf, 'pokemon').rows.map(r => [r.key, r.value]), [['134-vaporeon', 285]]);
});

test('price history: one record per day, only changed prices, and a second visit updates the day', () => {
  let h = core.recordDay(null, D(0), { a: 10, b: 5 }, 34.2);
  h = core.recordDay(h, D(1), { a: 10, b: 6 }, 34.3);
  assert.deepEqual(h.days.map(d => [d.date, d.prices]), [[D(0), { a: 10, b: 5 }], [D(1), { b: 6 }]]);
  // Same day again: b back to yesterday's price is dropped, a new price kept.
  h = core.recordDay(h, D(1), { a: 11, b: 5 }, null);
  assert.equal(h.days.length, 2);
  assert.deepEqual(h.days[1], { date: D(1), usdTry: 34.3, prices: { a: 11 } });
  // A partial visit (b missing) keeps what the first visit saw.
  h = core.recordDay(h, D(2), { a: 12, b: 7 }, 34.4);
  h = core.recordDay(h, D(2), { a: 12 }, 34.4);
  assert.deepEqual(h.days[2].prices, { a: 12, b: 7 });
  assert.deepEqual(core.pricesOn(h, D(1)), { a: 11, b: 5 });
  assert.deepEqual(core.pricesOn(h, D(5)), { a: 12, b: 7 });
  assert.deepEqual(core.pricesOn(h, '2026-10-01'), {});
  // Bad input is dropped, never stored.
  const bad = core.cleanHistory({ days: [{ date: '2026-13-40', prices: { a: 1 } }, { date: D(0), prices: { a: -4, b: 'x', ['__proto__']: 3, c: 2 } }, { date: D(0), prices: { d: 1 } }] });
  assert.deepEqual(bad, { days: [{ date: D(0), usdTry: null, prices: { c: 2 } }] });
});

test('the value line counts each copy from its date at that day’s prices; the cost line steps on purchases', () => {
  const data = jungle();
  const m = new core.Model();
  m.add(copyOf(data.cards[0], { bought: D(0), paid: { amount: 80, cur: 'USD' } }), NOW);
  m.add(copyOf(data.cards[1], { qty: 2, bought: D(4), paid: { amount: 20, cur: 'USD' } }), NOW);
  m.add(copyOf(data.cards[3], { value: 50 }), '2026-11-06T10:00:00.000Z');   // no price paid; counts from D(5)
  let h = core.recordDay(null, D(1), { '134-base2-12-firstEdition': 100, '134-base2-12-holo': 25 });
  h = core.recordDay(h, D(5), { '134-base2-12-firstEdition': 110, '134-base2-12-holo': 25 });
  const s = core.valueSeries(h, m.all(), D(0), D(9));
  assert.deepEqual(s.value, [{ date: D(1), value: 100 }, { date: D(5), value: 110 + 50 + 50 }]);
  assert.deepEqual(s.cost, [{ date: D(0), value: 80 }, { date: D(4), value: 120 }]);
  // A range that starts after the first record starts at its left edge.
  const later = core.valueSeries(h, m.all(), D(3), D(9));
  assert.deepEqual(later.value, [{ date: D(3), value: 100 }, { date: D(5), value: 210 }]);
  assert.deepEqual(later.cost, [{ date: D(3), value: 80 }, { date: D(4), value: 120 }]);
  assert.equal(core.firstDay(h, m.all()), D(0));
  assert.deepEqual(core.valueSeries(null, [], D(0), D(1)), { value: [], cost: [{ date: D(0), value: 0 }] });
});

test('top movers wait for a week of prices, then rank by change × quantity', () => {
  let h = core.recordDay(null, D(0), { a: 10, b: 10, c: 10, d: 4 });
  const now = [{ id: 'a', now: 12, qty: 1 }, { id: 'b', now: 11, qty: 5 }, { id: 'c', now: 7, qty: 1 }, { id: 'd', now: 0, qty: 1 }, { id: 'e', now: 9, qty: 1 }];
  assert.deepEqual(core.movers(h, now, D(6), 7), { ready: false, first: D(0) });
  const week = core.movers(h, now, D(7), 7);
  assert.equal(week.ready, true);
  assert.equal(week.since, D(0));
  assert.deepEqual(week.up.map(x => [x.id, x.change]), [['b', 5], ['a', 2]]);
  assert.deepEqual(week.down.map(x => [x.id, x.change, Math.round(x.pct * 100)]), [['c', -3, -30]]);
  // The nearest saved day at least a week old is the one compared with.
  h = core.recordDay(h, D(3), { a: 11 });
  h = core.recordDay(h, D(9), { a: 30 });
  assert.equal(core.movers(h, now, D(10), 7).since, D(3));
  assert.deepEqual(core.movers(h, now, D(10), 7).up.map(x => [x.id, x.change]), [['b', 5], ['a', 1]]);
  assert.equal(core.movers(h, now, D(10), 30).ready, false);
  assert.equal(core.movers(h, now, D(40), 30).since, D(9));
  assert.equal(core.movers(h, now, D(7), 7, 1).up.length, 1);
});

test('the price history goes into backups and merges back', () => {
  const data = jungle();
  const m = new core.Model();
  m.add(copyOf(data.cards[0]), NOW);
  let mine = core.recordDay(null, D(0), { x: 1, y: 2 });
  mine = core.recordDay(mine, D(2), { x: 3, y: 2 });
  const file = JSON.stringify(core.exportDoc(m.doc, LATER, mine));
  const back = core.parseFile(file);
  assert.equal(back.ok, true);
  assert.deepEqual(back.history, mine);
  assert.equal(core.parseFile(JSON.stringify(core.exportDoc(m.doc, LATER))).history, null);
  // Another device saw day 1 and day 2; on day 2 this browser's price wins.
  let theirs = core.recordDay(null, D(1), { x: 5, z: 9 });
  theirs = core.recordDay(theirs, D(2), { x: 4 });
  const merged = core.mergeHistory(mine, theirs);
  assert.deepEqual(merged.days.map(d => d.date), [D(0), D(1), D(2)]);
  assert.deepEqual(core.pricesOn(merged, D(0)), { x: 1, y: 2 });
  assert.deepEqual(core.pricesOn(merged, D(1)), { x: 5, z: 9, y: 2 });
  assert.deepEqual(core.pricesOn(merged, D(2)), { x: 3, z: 9, y: 2 });
});

test('find its printing: an unmatched copy points at the card picked, and undo puts it back', () => {
  const data = jungle();
  const m = new core.Model();
  const copy = m.add(Object.assign(copyOf(data.cards[4], { qty: 2, note: 'from a pack' }), { unmatched: true }), NOW);
  const pick = data.cards[3];
  const r = core.relink(copy, pick, '134-vaporeon', core.pidCounts(data.cards));
  const moved = m.update(copy.uid, r.fields, LATER);
  assert.equal(moved.card, pick.id);
  assert.equal(moved.unmatched, undefined, 'no longer unmatched');
  assert.deepEqual(moved.moved, [data.cards[4].id]);
  assert.equal(moved.snap.set, 'Pokémon Jungle');
  assert.deepEqual([moved.qty, moved.note, moved.added], [2, 'from a pack', copy.added], 'what you typed is kept');
  const back = m.update(copy.uid, r.undo, LATER);
  assert.deepEqual([back.card, back.unmatched, back.moved, back.snap], [copy.card, true, undefined, copy.snap]);
  // Picking the same card it already was adds nothing to `moved`.
  assert.equal(core.relink(copy, data.cards[4], '', null).fields.moved, undefined);
});

test('replacing the binder with a backup counts the cards it drops as removed, so a sync keeps them gone', () => {
  const data = jungle();
  const m = new core.Model();
  const old = m.add(copyOf(data.cards[0]), NOW);
  const both = m.add(copyOf(data.cards[1]), NOW);
  const file = { copies: [Object.assign({}, both)], removed: [] };
  m.replace(file, LATER);
  assert.deepEqual(m.doc.copies.map(c => c.uid), [both.uid]);
  assert.deepEqual(m.doc.removed, [{ uid: old.uid, at: LATER }]);
  // Another device (or the sync repo) still has the old card: it stays gone.
  const elsewhere = { copies: [old, both], removed: [] };
  assert.deepEqual(core.merge(m.doc, elsewhere).copies.map(c => c.uid), [both.uid]);
});

test('a copy without a uid gets the same one every time the file is read', () => {
  const row = { card: '134-test-1', species: '134-vaporeon', qty: 1, added: '2026-11-17T08:00:00.000Z', updated: '2026-11-17T08:00:00.000Z' };
  const text = JSON.stringify({ format: 'pullfolio-collection', version: 1, copies: [row, row, Object.assign({ uid: 'not-a-uid' }, row)] });
  const one = core.parseFile(text);
  const two = core.parseFile(text);
  assert.equal(one.ok, true);
  const uids = one.doc.copies.map(c => c.uid);
  assert.equal(uids.length, 3, 'identical rows stay separate copies');
  assert.equal(new Set(uids).size, 3);
  assert.deepEqual(two.doc.copies.map(c => c.uid), uids);
  uids.forEach(u => assert.match(u, /^c_[a-z0-9]{10}$/));
  const m = new core.Model();
  m.mergeIn(one.doc);
  m.mergeIn(two.doc);
  assert.equal(m.count(), 3, 'reading it twice adds nothing');
});

test('with allAlong, the chart counts the cards you have now on every day', () => {
  const copies = [
    { uid: 'c_aaaaaa1', card: 'a', qty: 2, cond: { kind: 'raw', grade: 'NM' }, bought: '2026-11-01', added: '2026-11-01T00:00:00.000Z', paid: { usd: 3 } },
    { uid: 'c_aaaaaa2', card: 'b', qty: 1, cond: { kind: 'raw', grade: 'NM' }, added: '2026-11-17T00:00:00.000Z' },
  ];
  const history = { days: [
    { date: '2024-02-19', prices: { a: 1 } },
    { date: '2025-06-02', prices: { a: 2, b: 10 } },
    { date: '2026-11-16', prices: { b: 12 } },
  ] };
  const along = core.valueSeries(history, copies, '2024-02-19', '2026-11-17', { allAlong: true });
  assert.deepEqual(along.value.map(p => p.value), [2, 14, 16]);
  const owned = core.valueSeries(history, copies, '2024-02-19', '2026-11-17');
  assert.deepEqual(owned.value.map(p => p.value), [0, 0, 4], 'without it, only from the day each was bought');
  assert.deepEqual(along.cost, [{ date: '2024-02-19', value: 6 }], 'all you paid, as one flat line');
  assert.deepEqual(owned.cost, [{ date: '2024-02-19', value: 0 }, { date: '2026-11-01', value: 6 }]);
  assert.equal(core.firstDay(history, copies, { allAlong: true }), '2024-02-19');
  assert.equal(core.firstDay({ days: [] }, copies, { allAlong: true }), '2026-11-01');
});
