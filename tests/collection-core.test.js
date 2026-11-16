const test = require('node:test');
const assert = require('node:assert/strict');
const core = require('../search/collection-core.js');

const NOW = '2026-11-16T19:00:00.000Z';
const LATER = '2026-11-17T08:00:00.000Z';
const IMG = 'https://pokecottagecdn.com/mastersets/images/cards/vaporeon__thumb.webp';

// Jungle Vaporeon as the catalog files it: 1st Edition, Unlimited and the
// "No Symbol" misprint share TCGplayer product 45123.
function jungle() {
  const base = { name: 'Vaporeon', lang: 'ENG', set: 'Jungle · 12/64', setName: 'Jungle', cardNumber: '12/64',
    released: '1999-06-15', image: IMG, imageLarge: IMG.replace('thumb', 'large'), productId: '45123' };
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
    released: '1999-06-15', pid: '45123', pidUnique: false, img: IMG, imgL: IMG.replace('thumb', 'large')
  });
  assert.equal(core.snapOf(data.cards[3], core.pidCounts(data.cards)).pidUnique, true);
  assert.equal(core.snapOf(data.cards[4], core.pidCounts(data.cards)).pid, '');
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
  next.cards[0].image = IMG.replace('vaporeon', 'vaporeon2');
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
