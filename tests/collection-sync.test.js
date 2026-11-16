const test = require('node:test');
const assert = require('node:assert/strict');
const core = require('../search/collection-core.js');
const sync = require('../search/collection-sync.js');

const TOKEN = 'github_pat_TESTONLY0000000000000000';
const IMG = 'https://pokecottagecdn.com/mastersets/images/cards/vaporeon__thumb.webp';
const REPO = sync.parseRepo('kcglr/pullfolio-binder');

function card(n) {
  return { id: '134-test-' + n, name: 'Vaporeon', lang: 'ENG', setName: 'Test', cardNumber: String(n), variant: 'Holo', image: IMG, productId: String(1000 + n) };
}
function copyOf(n, extra) {
  return Object.assign({ card: card(n).id, species: '134-vaporeon', qty: 1, cond: { kind: 'raw', grade: 'NM' }, snap: core.snapOf(card(n)) }, extra || {});
}

// An in-memory stand-in for the parts of GitHub's REST API the sync uses.
function fakeGitHub(opts) {
  opts = opts || {};
  const gh = { file: null, sha: '', n: 0, writes: 0, conflicts: 0, private: opts.private !== false, calls: [], beforeWrite: null };
  function reply(status, data, headers) {
    return Promise.resolve({ ok: status >= 200 && status < 300, status, json: () => Promise.resolve(data),
      headers: { get: name => (headers || {})[name.toLowerCase()] || null } });
  }
  gh.fetch = (url, init) => {
    gh.calls.push(init.method + ' ' + url);
    if (opts.offline) return Promise.reject(new TypeError('Failed to fetch'));
    assert.ok(url.startsWith('https://api.github.com/'), 'only api.github.com is called');
    if (init.headers.Authorization !== 'Bearer ' + TOKEN) return reply(401, { message: 'Bad credentials' });
    if (opts.limited) return reply(403, { message: 'rate limit' }, { 'x-ratelimit-remaining': '0' });
    const path = url.slice('https://api.github.com'.length);
    if (path === '/repos/kcglr/pullfolio-binder' && init.method === 'GET') {
      return reply(200, { full_name: 'kcglr/pullfolio-binder', private: gh.private, permissions: { push: opts.push !== false } });
    }
    if (path === '/repos/kcglr/pullfolio-binder/contents/collection.json') {
      if (init.method === 'GET') {
        if (!gh.file) return reply(404, { message: 'Not Found' });
        return reply(200, { type: 'file', sha: gh.sha, encoding: 'base64', content: gh.file.replace(/(.{60})/g, '$1\n') });
      }
      if (init.method === 'PUT') {
        if (gh.beforeWrite) { const f = gh.beforeWrite; gh.beforeWrite = null; f(); }
        const data = JSON.parse(init.body);
        if (gh.file && data.sha !== gh.sha) { gh.conflicts++; return reply(409, { message: 'does not match' }); }
        if (!gh.file && data.sha) return reply(422, { message: 'sha' });
        assert.match(data.message, /^Pullfolio: \d+ cards?$/);
        gh.file = data.content;
        gh.sha = 'sha' + (++gh.n);
        gh.writes++;
        return reply(gh.n === 1 ? 201 : 200, { content: { sha: gh.sha } });
      }
    }
    return reply(404, { message: 'Not Found' });
  };
  gh.text = () => sync.fromBase64(gh.file);
  return gh;
}

// One browser: its binder, its saved prices, and how a sync merges into them.
function device(gh) {
  const d = { model: new core.Model(), history: null, takes: 0 };
  d.client = new sync.Client(REPO, TOKEN, gh.fetch);
  d.local = () => ({ doc: d.model.doc, history: d.history });
  d.take = (doc, history) => {
    d.takes++;
    if (sync.changes(d.model.doc, doc)) d.model.mergeIn(doc);
    if (history) d.history = core.mergeHistory(d.history, history);
  };
  d.sync = () => sync.run(d.client, d.local, d.take);
  return d;
}

test('what you type: repo names and token shapes', () => {
  assert.equal(sync.parseRepo(' kcglr/pullfolio-binder ').full, 'kcglr/pullfolio-binder');
  assert.equal(sync.parseRepo('https://github.com/kcglr/pullfolio-binder.git').full, 'kcglr/pullfolio-binder');
  for (const bad of ['', 'kcglr', 'kcglr/', '/x', 'a/b/c', 'kcglr/..', '-x/y', 'kc glr/x', 'kcglr/x?y']) {
    assert.equal(sync.parseRepo(bad), null, bad);
  }
  assert.equal(sync.cleanToken('  ' + TOKEN + '\n'), TOKEN);
  assert.equal(sync.cleanToken('ghp_short'), '');
  assert.equal(sync.cleanToken('github_pat_with spaces_000000000000000'), '');
});

test('the file is a backup, readable as one, and survives base64 with any text', () => {
  const m = new core.Model();
  m.add(copyOf(1, { note: 'İstanbul’dan, ilk kutu 🎴' }), '2026-11-17T08:00:00.000Z');
  const history = core.recordDay(null, '2026-11-17', { [card(1).id]: 12.5 }, 34.2);
  const text = sync.fileText(m.doc, history);
  assert.equal(sync.fromBase64(sync.toBase64(text)), text);
  const back = core.parseFile(text);
  assert.equal(back.ok, true);
  assert.equal(back.doc.copies[0].note, 'İstanbul’dan, ilk kutu 🎴');
  assert.deepEqual(back.history, history);
  assert.equal(text.split('\n').filter(l => l.startsWith(' {"uid"')).length, 1, 'one card per line');
});

test('the first sync fills an empty repo; a second one with nothing new writes nothing', async () => {
  const gh = fakeGitHub();
  const a = device(gh);
  a.model.add(copyOf(1), '2026-11-17T08:00:00.000Z');
  await a.client.check();
  const first = await a.sync();
  assert.deepEqual([first.wrote, first.read, gh.writes], [true, false, 1]);
  assert.equal(core.parseFile(gh.text()).doc.copies[0].card, card(1).id);
  const again = await a.sync();
  assert.deepEqual([again.wrote, gh.writes], [false, 1]);
});

test('two devices end up with the same binder, removals included', async () => {
  const gh = fakeGitHub();
  const a = device(gh);
  const b = device(gh);
  const one = a.model.add(copyOf(1), '2026-11-17T08:00:00.000Z');
  await a.sync();
  b.model.add(copyOf(2), '2026-11-17T09:00:00.000Z');
  b.history = core.recordDay(null, '2026-11-17', { [card(2).id]: 3 });
  await b.sync();
  assert.deepEqual(b.model.doc.copies.map(c => c.card).sort(), [card(1).id, card(2).id]);
  await a.sync();
  assert.deepEqual(a.model.doc.copies.map(c => c.card).sort(), [card(1).id, card(2).id]);
  assert.deepEqual(core.pricesOn(a.history, '2026-11-17'), { [card(2).id]: 3 }, 'saved prices travel too');
  a.model.remove(one.uid, '2026-11-17T10:00:00.000Z');
  await a.sync();
  await b.sync();
  assert.deepEqual(b.model.doc.copies.map(c => c.card), [card(2).id]);
  assert.ok(gh.calls.length > 0 && gh.calls.every(c => !c.includes(TOKEN)), 'the token is never in a URL');
  assert.ok(!gh.text().includes(TOKEN), 'or in the file');
});

test('when another device saves in between, the sync reads again and keeps both', async () => {
  const gh = fakeGitHub();
  const a = device(gh);
  const b = device(gh);
  a.model.add(copyOf(1), '2026-11-17T08:00:00.000Z');
  await a.sync();
  b.model.add(copyOf(2), '2026-11-17T09:00:00.000Z');
  a.model.add(copyOf(3), '2026-11-17T09:30:00.000Z');
  await b.sync();
  // A third device's save lands just as A writes.
  gh.beforeWrite = () => {
    const other = device(gh);
    other.model.add(copyOf(4), '2026-11-17T09:40:00.000Z');
    const doc = core.merge(core.parseFile(gh.text()).doc, other.model.doc);
    gh.file = sync.toBase64(sync.fileText(doc, null));
    gh.sha = 'sha' + (++gh.n);
  };
  const r = await a.sync();
  assert.equal(r.wrote, true);
  assert.deepEqual(core.parseFile(gh.text()).doc.copies.map(c => c.card).sort(), [1, 2, 3, 4].map(n => card(n).id));
  assert.equal(gh.conflicts, 1);
  assert.equal(a.takes, 2, 'read again after the conflict');
});

test('errors say what went wrong, and a bad file changes nothing here', async () => {
  const kind = p => p.then(() => 'ok', e => e.kind);
  assert.equal(await kind(new sync.Client(REPO, 'github_pat_WRONG0000000000000000000', fakeGitHub().fetch).read()), 'token');
  assert.equal(await kind(device(fakeGitHub({ private: false })).client.check()), 'public');
  assert.equal(await kind(device(fakeGitHub({ push: false })).client.check()), 'access');
  assert.equal(await kind(device(fakeGitHub({ offline: true })).sync()), 'offline');
  assert.equal(await kind(device(fakeGitHub({ limited: true })).sync()), 'rate');
  assert.equal(await kind(new sync.Client(sync.parseRepo('kcglr/other'), TOKEN, fakeGitHub().fetch).check()), 'access');
  // Without a fetch of its own, the client uses the page's.
  const pageFetch = globalThis.fetch;
  globalThis.fetch = fakeGitHub().fetch;
  try { assert.equal(await kind(new sync.Client(REPO, TOKEN).check()), 'ok'); } finally { globalThis.fetch = pageFetch; }
  const gh = fakeGitHub();
  gh.file = sync.toBase64('{"not": "a binder"}');
  gh.sha = 'x';
  const d = device(gh);
  d.model.add(copyOf(1));
  assert.equal(await kind(d.sync()), 'format');
  assert.deepEqual([d.takes, gh.writes, d.model.doc.copies.length], [0, 0, 1]);
});
