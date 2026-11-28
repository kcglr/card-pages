const test = require('node:test');
const assert = require('node:assert/strict');
const scan = require('../search/scan-core.js');

const SPECIES = [
  { key: '25-pikachu', name: 'Pikachu', number: 25 },
  { key: '26-raichu', name: 'Raichu', number: 26 },
  { key: '172-pichu', name: 'Pichu', number: 172 },
  { key: '6-charizard', name: 'Charizard', number: 6 },
  { key: '150-mewtwo', name: 'Mewtwo', number: 150 },
  { key: '151-mew', name: 'Mew', number: 151 },
  { key: '122-mr-mime', name: 'Mr. Mime', number: 122 },
  { key: '439-mime-jr', name: 'Mime Jr.', number: 439 },
  { key: '29-nidoran-f', name: 'Nidoran♀', number: 29 },
  { key: '32-nidoran-m', name: 'Nidoran♂', number: 32 },
  { key: '669-flabebe', name: 'Flabébé', number: 669 },
  { key: '250-ho-oh', name: 'Ho-Oh', number: 250 },
];

// A line of words, each [text, height]; lines stack down the picture.
function lines(...rows) {
  let y = 0;
  return rows.map(row => {
    const words = row.map(([text, h], i) => ({ text, conf: 90, x0: i * 100, x1: i * 100 + 90, y0: y, y1: y + h }));
    const tall = Math.max(...row.map(([, h]) => h));
    const line = { text: row.map(([t]) => t).join(' '), words, y0: y, y1: y + tall };
    y += tall + 4;
    return line;
  });
}
function names(found) { return found.map(f => f.item.key); }

test('names fold to letters and digits', () => {
  assert.equal(scan.fold('Mr. Mime'), 'mrmime');
  assert.equal(scan.fold('Flabébé'), 'flabebe');
  assert.equal(scan.fold('Nidoran♀'), 'nidoran');
  assert.equal(scan.fold('Ho-Oh'), 'hooh');
  assert.equal(scan.fold(null), '');
});

test('the name is the big word at the top, not the small one after "Evolves from"', () => {
  const top = lines([['BASIC', 14], ['Pikachu', 48], ['HP', 14], ['60', 30]]);
  assert.equal(names(scan.readName(top, SPECIES))[0], '25-pikachu');
  const raichu = lines([['STAGE1', 14], ['Evolves', 10], ['from', 10], ['Pikachu', 10]], [['Raichu', 46], ['HP', 14], ['120', 30]]);
  assert.equal(names(scan.readName(raichu, SPECIES))[0], '26-raichu');
  // Even with the evolution line in the same big type, "from" gives it away.
  const same = lines([['Evolves', 40], ['from', 40], ['Pichu', 40], ['Pikachu', 40]]);
  assert.equal(names(scan.readName(same, SPECIES))[0], '25-pikachu');
});

test('a letter or two misread, a suffix stuck on, or a name in two words still finds the Pokémon', () => {
  assert.equal(names(scan.readName(lines([['Charlzard', 40]]), SPECIES))[0], '6-charizard');
  assert.equal(names(scan.readName(lines([['Pikachuex', 40]]), SPECIES))[0], '25-pikachu');
  assert.equal(names(scan.readName(lines([['Charizard-GX', 40]]), SPECIES))[0], '6-charizard');
  assert.equal(names(scan.readName(lines([['Pikachv', 40], ['ex', 30]]), SPECIES))[0], '25-pikachu');
  assert.equal(names(scan.readName(lines([['Mr.', 40], ['Mime', 40]]), SPECIES))[0], '122-mr-mime');
  assert.equal(names(scan.readName(lines([['Mime', 40], ['Jr.', 40]]), SPECIES))[0], '439-mime-jr');
  assert.equal(names(scan.readName(lines([['FLABEBE', 40]]), SPECIES))[0], '669-flabebe');
  assert.equal(names(scan.readName(lines([['Ho-Oh', 40], ['ex', 30]]), SPECIES))[0], '250-ho-oh');
  // A speck before the name, and the "V" stuck on after it.
  assert.equal(names(scan.readName(lines([['fPikachuV___4', 40]]), SPECIES))[0], '25-pikachu');
  assert.equal(names(scan.readName(lines([['"Charizard', 40]]), SPECIES))[0], '6-charizard');
});

test('short names must be exact, and Mewtwo is not Mew', () => {
  assert.equal(names(scan.readName(lines([['Mewtwo', 40]]), SPECIES))[0], '150-mewtwo');
  assert.deepEqual(names(scan.readName(lines([['Mewtwo', 40]]), SPECIES)), ['150-mewtwo']);
  assert.equal(names(scan.readName(lines([['Mew', 40], ['ex', 30]]), SPECIES))[0], '151-mew');
  assert.deepEqual(names(scan.readName(lines([['Mow', 40]]), SPECIES)), []);
  // Pichu is not a misread Pikachu.
  assert.deepEqual(names(scan.readName(lines([['Pichu', 40]]), SPECIES)), ['172-pichu']);
});

test('both Nidoran come back when the symbol is lost', () => {
  assert.deepEqual(names(scan.readName(lines([['Nidoran', 40]]), SPECIES)).sort(), ['29-nidoran-f', '32-nidoran-m']);
});

test('nothing on the card that looks like a name gives nothing', () => {
  assert.deepEqual(scan.readName(lines([['Basic', 30], ['HP', 30], ['70', 30]]), SPECIES), []);
  assert.deepEqual(scan.readName([], SPECIES), []);
  assert.deepEqual(scan.readName(lines([['Pikachu', 30]]), []), []);
});

test('the number is read the way the card prints it', () => {
  assert.equal(scan.readNumber(['Illus. 5ban Graphics', 'G MEW EN 025/165 ★']), '025/165');
  assert.equal(scan.readNumber(['Illus. Mitsuhiro Arita  58/102 ●']), '58/102');
  assert.equal(scan.readNumber(['O25/l65']), '025/165');
  assert.equal(scan.readNumber(['025 / 165']), '025/165');
  assert.equal(scan.readNumber(['TG12/TG30']), 'TG12/TG30');
  assert.equal(scan.readNumber(['GG01/GG70']), 'GG01/GG70');
  assert.equal(scan.readNumber(['SV13/SV94']), 'SV13/SV94');
  assert.equal(scan.readNumber(['H10/H32']), 'H10/H32');
  assert.equal(scan.readNumber(['124/BW-P']), '124/BW-P');
  assert.equal(scan.readNumber(['SWSH231']), 'SWSH231');
  assert.equal(scan.readNumber(['SVP EN 046']), 'SVP046');
  assert.equal(scan.readNumber(['201/165']), '201/165');
});

test('copyright years, words and impossible numbers are not card numbers', () => {
  assert.equal(scan.readNumber(['©2023 Pokémon / Nintendo / Creatures / GAME FREAK']), '');
  assert.equal(scan.readNumber(['©1995, 96, 98 Nintendo 1999-2000 Wizards']), '');
  assert.equal(scan.readNumber(['Sol/Bos']), '');
  assert.equal(scan.readNumber(['900/12']), '');
  assert.equal(scan.readNumber(['TG12/GG30']), '');
  assert.equal(scan.readNumber([]), '');
});

test('of two numbers, the one that reads most like a number wins', () => {
  assert.equal(scan.readNumber(['5/9', '058/102']), '058/102');
  assert.equal(scan.readNumber(['O58/1O2', '058/102']), '058/102');
});

test('a promo code in its little box, and a number whose slash was lost', () => {
  assert.equal(scan.readNumber(['G [SVPen] 052 *']), 'SVP052');
  assert.equal(scan.readNumber(['SVP|EN| 052']), 'SVP052');
  assert.deepEqual(scan.readNumbers(['(g] 0234 165']), ['023/165']);
  assert.deepEqual(scan.readNumbers(['MEW EN 025 165']), ['025/165']);
  // A year, or a number with its slash, isn't taken for one.
  assert.deepEqual(scan.readNumbers(['©2021 Pokémon', '1999-2000']), []);
  assert.deepEqual(scan.readNumbers(['025/165']), ['025/165']);
});

test('a short number whose slash was read as a 1 is offered, after real ones', () => {
  assert.deepEqual(scan.readNumbers(['GAMEFREAK ~~" 41102 *']), ['4/102']);
  // Where it could be either, both are offered; the catalog settles it.
  assert.deepEqual(scan.readNumbers(['17130']), ['1/130', '17/30']);
  assert.deepEqual(scan.readNumbers(['41102', '58/102']), ['58/102', '4/102']);
  // Not a year, a Pokédex number or a run with no slash place in it.
  assert.deepEqual(scan.readNumbers(['NO. 0197', '©1995, 96, 98', '2023', '0025']), []);
  // Nor a two-digit total with a nought first, which no card prints.
  assert.deepEqual(scan.readNumbers(['B (val 2|07 #5']), []);
  assert.deepEqual(scan.readNumbers(['001/078']), ['001/078']);
});

test('every number the lines could be comes back once, likeliest first', () => {
  assert.deepEqual(scan.readNumbers(['5/9', '058/102', '58/102']), ['058/102', '5/9']);
  assert.deepEqual(scan.readNumbers(['023 /165', 'SVP 046']), ['023/165', 'SVP046']);
  assert.deepEqual(scan.readNumbers(['nothing here']), []);
});

test('lines come out of tesseract blocks with their places', () => {
  const data = { blocks: [{ paragraphs: [{ lines: [{ bbox: { y0: 5, y1: 25 }, words: [
    { text: 'Pikachu', confidence: 91, bbox: { x0: 1, y0: 5, x1: 60, y1: 25 } },
    { text: ' ', confidence: 10, bbox: { x0: 61, y0: 5, x1: 62, y1: 25 } },
    { text: 'HP60', confidence: 80, bbox: { x0: 70, y0: 8, x1: 99, y1: 22 } },
  ] }] }] }] };
  const out = scan.linesOf(data);
  assert.equal(out.length, 1);
  assert.equal(out[0].text, 'Pikachu HP60');
  assert.deepEqual(out[0].words[0], { text: 'Pikachu', conf: 91, x0: 1, y0: 5, x1: 60, y1: 25 });
  assert.deepEqual(scan.linesOf(null), []);
  assert.equal(scan.linesOf('Pikachu\n\n025/165')[1].text, '025/165');
});

test('numbers compare without zeros, spaces or "EN"', () => {
  assert.equal(scan.normNumber('025/165'), '25/165');
  assert.equal(scan.normNumber(' svp 046 '), 'SVP46');
  assert.equal(scan.normNumber('SVP EN 046'), 'SVP46');
  assert.equal(scan.normNumber('TG01/TG30'), 'TG1/TG30');
  assert.equal(scan.normNumber('DPBP#157'), 'DPBP157');
  assert.equal(scan.normNumber(null), '');
});

const PIKACHU = [
  { id: 'en-151-25', lang: 'ENG', variant: 'Normal', setName: '151', cardNumber: '025/165', released: '2023-09-22' },
  { id: 'en-151-25-rh', lang: 'ENG', variant: 'Reverse Holo', setName: '151', cardNumber: '025/165', released: '2023-09-22' },
  { id: 'jp-sv2a-25', lang: 'JP', variant: 'Normal', setName: 'Pokémon Card 151', cardNumber: '025/165', released: '2023-06-16' },
  { id: 'cn-25', lang: 'CN', variant: 'Normal', setName: 'Gem Pack', cardNumber: '25', released: '2024-01-01' },
  { id: 'en-old-25', lang: 'ENG', variant: 'Holo', setName: 'Some Set', cardNumber: '25/102', released: '2000-01-01' },
  { id: 'en-promo', lang: 'ENG', variant: 'Holo', setName: 'Mega Evolution Promos', cardNumber: '037', released: '2025-10-01' },
  { id: 'en-swsh', lang: 'ENG', variant: 'Holo', setName: 'Sword & Shield Promos', cardNumber: 'SWSH020', released: '2020-05-01' },
  { id: 'none', lang: 'ENG', variant: 'Holo', setName: 'No number', cardNumber: '' },
];
function ids(found) { return found.map(f => f.card.id); }

test('the same number and total comes first, English first when asked, Normal before Reverse Holo', () => {
  const found = scan.matchCards([{ key: '25-pikachu', cards: PIKACHU }], '025/165', { lang: 'ENG' });
  assert.deepEqual(found.map(f => [f.card.id, f.rank]), [['en-151-25', 0], ['en-151-25-rh', 0], ['jp-sv2a-25', 0]]);
  assert.equal(found[0].key, '25-pikachu');
  // A Chinese card filed as just "25" only when nothing fits better.
  assert.deepEqual(scan.matchCards([{ key: 'k', cards: PIKACHU.filter(c => c.id === 'cn-25') }], '025/165').map(f => f.rank), [3]);
  // Typed without a total: that number in every set.
  assert.deepEqual(ids(scan.matchCards([{ key: 'k', cards: PIKACHU }], '25', { lang: 'ENG' })).sort(), ['cn-25', 'en-151-25', 'en-151-25-rh', 'en-old-25', 'jp-sv2a-25']);
  // Without a language, the newest set first.
  assert.equal(ids(scan.matchCards([{ key: '25-pikachu', cards: PIKACHU }], '25/165'))[0], 'en-151-25');
  // The old 25/102 only shows when nothing fits better.
  assert.ok(!ids(found).includes('en-old-25'));
  assert.deepEqual(scan.matchCards([{ key: '25-pikachu', cards: PIKACHU.filter(c => c.id === 'en-old-25') }], '025/165').map(f => [f.card.id, f.rank]), [['en-old-25', 4]]);
});

test('a digit misread: the same total with one digit off comes before the same number in another set', () => {
  const found = scan.matchCards([{ key: '25-pikachu', cards: PIKACHU }], '023/165', { lang: 'ENG' });
  assert.deepEqual(found.map(f => [f.card.id, f.rank]), [['en-151-25', 2], ['en-151-25-rh', 2], ['jp-sv2a-25', 2]]);
  const both = scan.matchCards([{ key: '25-pikachu', cards: PIKACHU }], '025/102');
  assert.deepEqual(both.map(f => [f.card.id, f.rank]), [['en-old-25', 0]]);
  // Two digits off is too far.
  assert.deepEqual(scan.matchCards([{ key: '25-pikachu', cards: PIKACHU }], '033/165'), []);
});

test('promos match with or without their letters, and nothing matches nothing', () => {
  assert.deepEqual(ids(scan.matchCards([{ key: 'k', cards: PIKACHU }], 'MEP 037')), ['en-promo']);
  assert.deepEqual(ids(scan.matchCards([{ key: 'k', cards: PIKACHU }], 'SWSH20')), ['en-swsh']);
  assert.deepEqual(scan.matchCards([{ key: 'k', cards: PIKACHU }], ''), []);
  assert.deepEqual(scan.matchCards([{ key: 'k', cards: PIKACHU }], 'abc'), []);
  assert.deepEqual(scan.matchCards([{ key: 'k', cards: PIKACHU }], '999/999'), []);
});

test('a card in two Pokémon files is offered once', () => {
  const tagTeam = { id: 'tt', lang: 'ENG', variant: 'Holo', setName: 'Team Up', cardNumber: '33/181', released: '2019-02-01' };
  const found = scan.matchCards([{ key: 'a', cards: [tagTeam] }, { key: 'b', cards: [tagTeam] }], '033/181');
  assert.deepEqual(ids(found), ['tt']);
});

test('the name field suggests names that start with what was typed, then ones that contain it', () => {
  assert.deepEqual(scan.suggest(SPECIES, 'pi').map(s => s.key), ['25-pikachu', '172-pichu']);
  assert.deepEqual(scan.suggest(SPECIES, 'mime').map(s => s.key), ['439-mime-jr', '122-mr-mime']);
  assert.deepEqual(scan.suggest(SPECIES, ''), []);
});

test('the plain printing comes first, other variants by name', () => {
  const cards = [
    { id: 'a', lang: 'ENG', variant: 'Reverse Holo', setName: '151', cardNumber: '025/165', released: '2023-09-22' },
    { id: 'b', lang: 'ENG', variant: 'Standard', setName: '151', cardNumber: '025/165', released: '2023-09-22' },
    { id: 'c', lang: 'ENG', variant: '4th Print (1999-2000)', setName: 'Base Set', cardNumber: '4/102', released: '1999-01-09' },
    { id: 'd', lang: 'ENG', variant: '1st Edition (Shadowless)', setName: 'Base Set', cardNumber: '4/102', released: '1999-01-09' },
    { id: 'e', lang: 'ENG', variant: '2nd Print (Shadowless)', setName: 'Base Set', cardNumber: '4/102', released: '1999-01-09' }
  ];
  assert.deepEqual(scan.matchCards([{ key: 'k', cards }], '025/165', {}).map((m) => m.card.id), ['b', 'a']);
  assert.deepEqual(scan.matchCards([{ key: 'k', cards }], '4/102', {}).map((m) => m.card.id), ['d', 'e', 'c']);
});

test('the number the catalog has wins; a short unknown one is dropped', () => {
  const groups = [{ key: '6-charizard', cards: [
    { id: 'base-4', lang: 'ENG', variant: 'Holo', setName: 'Base Set', cardNumber: '4/102', released: '1999-01-09' },
    { id: 'obf-125', lang: 'ENG', variant: 'Holo', setName: 'Obsidian Flames', cardNumber: '125/197', released: '2023-08-11' },
    { id: 'promo-3', lang: 'ENG', variant: 'Standard', setName: 'Wizards Promos', cardNumber: '3', released: '1999-07-01' }
  ] }];
  // A misread first, the catalog's own second: the catalog's wins.
  assert.equal(scan.pickNumber(groups, ['1/95', '4/102']), '4/102');
  // Nothing the catalog has: a short reading is no help ...
  assert.equal(scan.pickNumber(groups, ['1/95']), '');
  assert.equal(scan.pickNumber(groups, ['3/8']), '');
  // ... a whole one is shown, the closest first, for the person to check.
  assert.equal(scan.pickNumber(groups, ['1/95', '123/197']), '123/197');
  assert.equal(scan.pickNumber(groups, ['TG05/TG30']), 'TG05/TG30');
  // No Pokémon read: the likeliest, whatever it is.
  assert.equal(scan.pickNumber([], ['1/95']), '1/95');
  assert.equal(scan.pickNumber(groups, []), '');
});

test('two letters off in a long name only keeps its first letter', () => {
  const species = [{ key: '801-magearna', name: 'Magearna' }, { key: '6-charizard', name: 'Charizard' }];
  assert.deepEqual(scan.readName(lines([['[J', 20], ['Ricix', 20], ['LEE', 20], ['Lag', 20], ['Erna.', 20]]), species, 3), []);
  assert.equal(scan.readName(lines([['Charizzrd', 40]]), species, 3)[0].item.name, 'Charizard');
  assert.equal(scan.readName(lines([['Shariz4rd', 40]]), species, 3).length, 0);
});
