const test = require('node:test');
const assert = require('node:assert/strict');
const core = require('../search/collection-core.js');
const sync = require('../search/collection-sync.js');
const supa = require('../search/collection-supabase.js');

const PROJECT = 'https://abcdefghijklmnop.supabase.co';
const IMG = 'https://assets.tcgdex.net/en/base/base2/12/low.webp';
const ALICE = '0b6f2f4e-5a43-4d8a-9c3e-1f0a2b3c4d5e';
const BORA = '7c1d9e2a-3b4f-4e6a-8d0c-9f8e7d6c5b4a';

// JWTs as Supabase hands them out. The stand-in trusts the signature
// "signed"; anything else is a forged or broken token.
function b64url(obj) {
  return sync.toBase64(JSON.stringify(obj)).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '');
}
function jwt(claims, signature) {
  return b64url({ alg: 'HS256', typ: 'JWT' }) + '.' + b64url(claims) + '.' + (signature || 'signed');
}
const ANON = jwt({ iss: 'supabase', ref: 'abcdefghijklmnop', role: 'anon' });
const SERVICE = jwt({ iss: 'supabase', ref: 'abcdefghijklmnop', role: 'service_role' });
function tokenFor(uid, extra) {
  return jwt(Object.assign({ sub: uid, role: 'authenticated', exp: 2000000000, user_metadata: { full_name: 'Kadir Çağlar 🎴' } }, extra));
}
function claimsOf(token) {
  const part = String(token).split('.')[1] || '';
  try { return JSON.parse(sync.fromBase64(part.replace(/-/g, '+').replace(/_/g, '/') + '==='.slice((part.length + 3) % 4))); } catch (e) { return null; }
}

function card(n) {
  return { id: '134-test-' + n, name: 'Vaporeon', lang: 'ENG', setName: 'Test', cardNumber: String(n), variant: 'Holo', image: IMG, productId: String(1000 + n) };
}
function copyOf(n, extra) {
  return Object.assign({ card: card(n).id, species: '134-vaporeon', qty: 1, cond: { kind: 'raw', grade: 'NM' }, snap: core.snapOf(card(n)) }, extra || {});
}

// Postgres's jsonb keeps object keys shorter first, then byte by byte.
const utf8 = new TextEncoder();
function keyOrder(a, b) {
  const x = utf8.encode(a), y = utf8.encode(b);
  if (x.length !== y.length) return x.length - y.length;
  for (let i = 0; i < x.length; i++) if (x[i] !== y[i]) return x[i] - y[i];
  return 0;
}
function jsonb(v) {
  if (Array.isArray(v)) return v.map(jsonb);
  if (!v || typeof v !== 'object') return v;
  const out = {};
  Object.keys(v).sort(keyOrder).forEach(k => { out[k] = jsonb(v[k]); });
  return out;
}

// An in-memory stand-in for the parts of Supabase the client uses: the REST
// API (PostgREST) in front of the binders table with its row rule, and
// save_binder() and delete_my_binder() as supabase/schema.sql writes them.
//   opts.offline: every request fails to connect
//   opts.status: every request with the right key gets this HTTP status
//   opts.rls === false: the row rule is off, so everyone sees every row
function fakeSupabase(opts) {
  opts = opts || {};
  const sb = { rows: {}, calls: [], writes: 0, conflicts: 0, expired: new Set(), together: 0, held: [] };
  function answer(status, data) {
    const text = data === undefined ? '' : JSON.stringify(data);
    return Promise.resolve({
      ok: status >= 200 && status < 300,
      status,
      json: () => text ? Promise.resolve(JSON.parse(text)) : Promise.reject(new SyntaxError('Unexpected end of JSON input'))
    });
  }
  // sb.together = n holds reads until n of them have arrived, so n devices
  // all see the same row before any of them saves.
  function hold(response) {
    if (!sb.together) return response;
    return new Promise(resolve => {
      sb.held.push(() => resolve(response));
      if (sb.held.length >= sb.together) {
        sb.together = 0;
        sb.held.splice(0).forEach(go => go());
      }
    });
  }
  sb.fetch = (url, init) => {
    sb.calls.push({ method: init.method, url, headers: Object.assign({}, init.headers), cache: init.cache, body: init.body });
    if (opts.offline) return Promise.reject(new TypeError('Failed to fetch'));
    assert.ok(url.startsWith(PROJECT + '/rest/v1/'), 'only the project\'s REST API is called: ' + url);
    if (init.headers.apikey !== ANON) return answer(401, { message: 'Invalid API key' });
    if (opts.status) return answer(opts.status, { code: 'XX000', message: 'stand-in trouble' });
    // No token, or a bad one, and the request runs as the anon role.
    const bearer = /^Bearer (.+)$/.exec(init.headers.Authorization || '');
    let uid = null;
    if (bearer) {
      const token = bearer[1];
      const c = claimsOf(token);
      if (!c || !token.endsWith('.signed') || sb.expired.has(token)) return answer(401, { code: 'PGRST303', message: 'JWT expired' });
      if (c.role === 'authenticated') uid = c.sub;
    }
    const [route, query] = url.slice(PROJECT.length).split('?');
    if (init.method === 'GET' && route === '/rest/v1/binders') {
      if (!uid) return answer(401, { code: '42501', message: 'permission denied for table binders' });
      const q = new URLSearchParams(query || '');
      const cols = (q.get('select') || 'user_id,doc,version,updated_at').split(',');
      let rows = Object.keys(sb.rows).filter(id => opts.rls === false || id === uid).map(id => Object.assign({ user_id: id }, sb.rows[id]));
      if (q.has('limit')) rows = rows.slice(0, Number(q.get('limit')));
      return hold(answer(200, rows.map(r => { const o = {}; cols.forEach(c => { o[c] = r[c]; }); return o; })));
    }
    if (init.method === 'POST' && route === '/rest/v1/rpc/save_binder') {
      if (!uid) return answer(401, { code: '42501', message: 'permission denied for function save_binder' });
      const args = JSON.parse(init.body);
      assert.deepEqual(Object.keys(args).sort(), ['doc', 'expected_version'], 'named like the function\'s arguments');
      const doc = args.doc;
      if (!doc || typeof doc !== 'object' || doc.format !== 'pullfolio-collection') return answer(400, { code: '22023', message: 'not a pullfolio binder' });
      if (utf8.encode(JSON.stringify(doc)).length > 10 * 1024 * 1024) return answer(400, { code: '22023', message: 'binder over 10 MB' });
      const expected = args.expected_version == null ? 0 : args.expected_version;
      const row = sb.rows[uid];
      if (expected === 0 ? row : !row || row.version !== expected) { sb.conflicts++; return answer(200, null); }
      sb.rows[uid] = { doc: jsonb(doc), version: row ? row.version + 1 : 1, updated_at: new Date().toISOString() };
      sb.writes++;
      return answer(200, sb.rows[uid].version);
    }
    if (init.method === 'POST' && route === '/rest/v1/rpc/delete_my_binder') {
      if (!uid) return answer(401, { code: '42501', message: 'permission denied for function delete_my_binder' });
      // As in schema.sql: the binder becomes a mark with no cards, one version up.
      const row = sb.rows[uid];
      const had = !!row && Array.isArray(row.doc.copies);
      const version = row ? row.version + 1 : 1;
      sb.rows[uid] = { doc: jsonb({ format: 'pullfolio-collection', version: 1, deletedAt: '2026-11-17T18:00:00.000000+00:00', cleared: version }), version, updated_at: new Date().toISOString() };
      return answer(200, had);
    }
    return answer(404, { code: 'PGRST202', message: 'Could not find the function' });
  };
  sb.cards = uid => sb.rows[uid].doc.copies.map(c => c.card).sort();
  return sb;
}

// One browser of one person: their binder, saved prices, sign-in and sync.
// Like the page, it remembers the version it last synced at (seen).
function device(sb, uid) {
  const d = { model: new core.Model(), history: null, takes: 0, token: tokenFor(uid), asked: [], seen: 0 };
  d.client = new supa.Client({ url: PROJECT, anonKey: ANON }, refused => { d.asked.push(refused); return d.token; }, (url, init) => sb.fetch(url, init));
  d.client.seen = () => d.seen;
  d.local = () => ({ doc: d.model.doc, history: d.history });
  d.take = (doc, history) => {
    d.takes++;
    if (sync.changes(d.model.doc, doc)) d.model.mergeIn(doc);
    if (history) d.history = core.mergeHistory(d.history, history);
  };
  d.sync = () => sync.run(d.client, d.local, d.take).then(r => { d.seen = Number(r.sha); return r; });
  d.cards = () => d.model.doc.copies.map(c => c.card).sort();
  return d;
}

const kind = p => Promise.resolve().then(p).then(() => 'ok', e => e.kind || String(e));
const ids = (...ns) => ns.map(n => card(n).id).sort();

test('the project settings: only the public key and a signed-in token are used', async () => {
  assert.equal(supa.cleanUrl(' ' + PROJECT + '/ '), PROJECT);
  assert.equal(supa.cleanUrl('http://localhost:54321'), 'http://localhost:54321');
  for (const bad of ['', 'abcdefghijklmnop', 'http://abcdefghijklmnop.supabase.co', PROJECT + '/rest/v1', PROJECT + '?apikey=x', 'javascript:alert(1)']) {
    assert.equal(supa.cleanUrl(bad), '', bad);
  }
  assert.equal(supa.cleanKey(ANON), ANON);
  assert.equal(supa.cleanKey('sb_publishable_AbC123_def456'), 'sb_publishable_AbC123_def456');
  for (const secret of [SERVICE, 'sb_secret_AbC123_def456', 'nonsense', '']) assert.equal(supa.cleanKey(secret), '', secret);
  assert.equal(supa.cleanAccess(tokenFor(ALICE)), tokenFor(ALICE), 'a name with Turkish letters in the token is fine');
  for (const bad of [SERVICE, ANON, 'Bearer x', tokenFor(ALICE) + '\nX-Evil: 1']) assert.equal(supa.cleanAccess(bad), '', bad);
  // A service key in the page, or in place of a sign-in, is never sent.
  const sb = fakeSupabase();
  const withService = new supa.Client({ url: PROJECT, anonKey: SERVICE }, () => tokenFor(ALICE), sb.fetch);
  assert.equal(await kind(() => withService.read()), 'token');
  const asService = new supa.Client({ url: PROJECT, anonKey: ANON }, () => SERVICE, sb.fetch);
  assert.equal(await kind(() => asService.write(sync.fileText(core.emptyDoc(), null), '')), 'token');
  assert.equal(sb.calls.length, 0);
});

test('a missing row reads as empty, and nobody sees another person\'s row', async () => {
  const sb = fakeSupabase();
  const alice = device(sb, ALICE);
  assert.deepEqual(await alice.client.check(), { version: '' });
  assert.deepEqual(await alice.client.read(), { sha: '', text: '' });
  const bora = device(sb, BORA);
  bora.model.add(copyOf(7), '2026-11-17T08:00:00.000Z');
  await bora.sync();
  assert.deepEqual(await alice.client.read(), { sha: '', text: '' }, 'Bora\'s row stays out of sight');
  assert.deepEqual(await bora.client.check(), { version: '1' });
});

test('the first save inserts; a sync with nothing new writes nothing; a change saves the next version', async () => {
  const sb = fakeSupabase();
  const a = device(sb, ALICE);
  a.model.add(copyOf(1), '2026-11-17T08:00:00.000Z');
  const first = await a.sync();
  assert.deepEqual([first.wrote, first.read, first.sha], [true, false, '1']);
  const save = sb.calls.find(c => c.url === PROJECT + '/rest/v1/rpc/save_binder');
  assert.equal(JSON.parse(save.body).expected_version, 0, 'no row yet: version 0');
  assert.deepEqual([sb.rows[ALICE].version, sb.rows[ALICE].doc.format], [1, 'pullfolio-collection']);
  assert.deepEqual(sb.cards(ALICE), ids(1));
  const again = await a.sync();
  assert.deepEqual([again.wrote, again.sha, sb.writes], [false, '1', 1]);
  a.model.add(copyOf(2), '2026-11-17T09:00:00.000Z');
  const next = await a.sync();
  assert.deepEqual([next.wrote, next.sha, sb.rows[ALICE].version], [true, '2', 2]);
  assert.equal(JSON.parse(sb.calls.filter(c => c.url.endsWith('/rpc/save_binder')).pop().body).expected_version, 1);
});

test('saved daily prices stay on the device: never sent to the account, never taken from it', async () => {
  const sb = fakeSupabase();
  const a = device(sb, ALICE);
  a.model.add(copyOf(22), '2026-11-16T08:00:00.000Z');
  a.model.add(copyOf(3), '2026-11-17T08:00:00.000Z');
  a.history = core.recordDay(null, '2026-11-16', { [card(22).id]: 5 }, 34.1);
  a.history = core.recordDay(a.history, '2026-11-17', { [card(22).id]: 6, [card(3).id]: 2 }, 34.2);
  await a.sync();
  assert.ok(!('history' in sb.rows[ALICE].doc), 'no prices in the row');
  assert.deepEqual(sb.cards(ALICE), ids(3, 22));
  // The page syncs an account with history: null (collection.js).
  a.local = () => ({ doc: a.model.doc, history: null });
  assert.equal((await a.sync()).wrote, false, 'and the prices alone are no reason to save again');
  // A row that has prices in it (written some other way) doesn't hand them out.
  sb.rows[ALICE].doc.history = jsonb(a.history);
  const b = device(sb, ALICE);
  const took = await b.sync();
  assert.deepEqual([took.read, took.wrote], [true, false]);
  assert.equal(b.history, null);
  assert.deepEqual(b.cards(), ids(3, 22));
  assert.equal(sb.writes, 1);
  assert.equal(core.pricesOn(a.history, '2026-11-17')[card(3).id], 2, 'this device keeps its own');
});

test('two devices saving at once: the second gets a conflict, then reads, merges and saves', async () => {
  const sb = fakeSupabase();
  const a = device(sb, ALICE);
  const b = device(sb, ALICE);
  // No row yet: both try to add it.
  a.model.add(copyOf(1), '2026-11-17T08:00:00.000Z');
  b.model.add(copyOf(2), '2026-11-17T08:01:00.000Z');
  sb.together = 2;
  const [ra, rb] = await Promise.all([a.sync(), b.sync()]);
  assert.deepEqual([sb.conflicts, sb.writes, sb.rows[ALICE].version], [1, 2, 2]);
  assert.deepEqual(sb.cards(ALICE), ids(1, 2), 'nothing lost');
  assert.equal(a.takes + b.takes, 1, 'the one that lost read the row again');
  assert.deepEqual([ra.read, rb.read].sort(), [false, true]);
  // Both at the same version now: both change and save at once again.
  await a.sync();
  a.model.add(copyOf(3), '2026-11-17T09:00:00.000Z');
  b.model.add(copyOf(4), '2026-11-17T09:00:30.000Z');
  sb.together = 2;
  await Promise.all([a.sync(), b.sync()]);
  assert.deepEqual([sb.conflicts, sb.rows[ALICE].version], [2, 4]);
  assert.deepEqual(sb.cards(ALICE), ids(1, 2, 3, 4));
  // Each catches up, and then there's nothing left to save.
  await a.sync();
  await b.sync();
  assert.deepEqual(a.cards(), ids(1, 2, 3, 4));
  assert.deepEqual(b.cards(), ids(1, 2, 3, 4));
  const writes = sb.writes;
  assert.deepEqual([(await a.sync()).wrote, (await b.sync()).wrote, sb.writes], [false, false, writes]);
});

test('a save from an old version is a conflict and changes nothing', async () => {
  const sb = fakeSupabase();
  const a = device(sb, ALICE);
  const b = device(sb, ALICE);
  a.model.add(copyOf(1), '2026-11-17T08:00:00.000Z');
  await a.sync();
  b.model.add(copyOf(2), '2026-11-17T09:00:00.000Z');
  await b.sync();
  const before = JSON.stringify(sb.rows[ALICE]);
  const stale = sync.fileText(a.model.doc, null);
  assert.equal(await kind(() => a.client.write(stale, '1')), 'conflict');
  assert.equal(await kind(() => a.client.write(stale, '')), 'conflict', 'a row exists: no second insert');
  assert.equal(JSON.stringify(sb.rows[ALICE]), before);
});

test('errors say what went wrong', async () => {
  const doc = sync.fileText(core.emptyDoc(), null);
  // offline
  assert.equal(await kind(() => device(fakeSupabase({ offline: true }), ALICE).sync()), 'offline');
  // token: refused, missing, expired for good, a sign-in that failed, the wrong project key, 403
  const sb = fakeSupabase();
  const forged = new supa.Client({ url: PROJECT, anonKey: ANON }, () => tokenFor(ALICE).replace(/signed$/, 'forged'), sb.fetch);
  assert.equal(await kind(() => forged.read()), 'token');
  const calls = sb.calls.length;
  assert.equal(await kind(() => new supa.Client({ url: PROJECT, anonKey: ANON }, () => '', sb.fetch).read()), 'token');
  assert.equal(await kind(() => new supa.Client({ url: PROJECT, anonKey: ANON }, null, sb.fetch).check()), 'token');
  assert.equal(await kind(() => new supa.Client({ url: PROJECT, anonKey: ANON }, () => { throw new Error('popup closed'); }, sb.fetch).read()), 'token');
  assert.equal(await kind(() => new supa.Client({ url: PROJECT, anonKey: ANON }, () => Promise.reject(new sync.SyncError('offline')), sb.fetch).read()), 'offline');
  assert.equal(sb.calls.length, calls, 'nothing sent without a token');
  const otherKey = jwt({ iss: 'supabase', ref: 'someoneelse00000', role: 'anon' });
  assert.equal(await kind(() => new supa.Client({ url: PROJECT, anonKey: otherKey }, () => tokenFor(ALICE), sb.fetch).read()), 'token');
  assert.equal(await kind(() => device(fakeSupabase({ status: 403 }), ALICE).sync()), 'token');
  // rate
  assert.equal(await kind(() => device(fakeSupabase({ status: 429 }), ALICE).sync()), 'rate');
  // server: the database is down, paused, or schema.sql wasn't run
  assert.equal(await kind(() => device(fakeSupabase({ status: 500 }), ALICE).sync()), 'server');
  assert.equal(await kind(() => device(fakeSupabase({ status: 503 }), ALICE).client.write(doc, '')), 'server');
  assert.equal(await kind(() => device(fakeSupabase({ status: 404 }), ALICE).client.check()), 'server');
  // format: not a binder (never sent), a binder the database won't keep, a row that isn't one
  const fmt = fakeSupabase();
  const a = device(fmt, ALICE);
  for (const bad of ['{"not": "a binder"}', '[]', 'not json', '']) assert.equal(await kind(() => a.client.write(bad, '')), 'format', bad);
  assert.equal(fmt.calls.length, 0);
  const huge = JSON.stringify(Object.assign(core.emptyDoc(), { pad: 'x'.repeat(10 * 1024 * 1024) }));
  assert.equal(await kind(() => a.client.write(huge, '')), 'format', 'over 10 MB');
  assert.equal(fmt.rows[ALICE], undefined);
  fmt.rows[ALICE] = { doc: { not: 'a binder' }, version: 3 };
  a.model.add(copyOf(1));
  assert.equal(await kind(() => a.sync()), 'format');
  assert.deepEqual([a.takes, fmt.writes, a.model.doc.copies.length], [0, 0, 1], 'a bad row changes nothing here');
  // public: the row rule is off, so other people's rows show up
  const open = fakeSupabase({ rls: false });
  await device(open, BORA).sync();
  const alice = device(open, ALICE);
  await alice.client.write(doc, '');
  assert.equal(await kind(() => alice.client.check()), 'public');
  assert.equal(await kind(() => alice.sync()), 'public');
  assert.ok(open.calls.filter(c => c.method === 'GET').every(c => /[?&]limit=2(&|$)/.test(c.url)), 'never more than two rows asked for');
  // conflict: covered above. Without a fetch of its own, the client uses the page's.
  const pageFetch = globalThis.fetch;
  globalThis.fetch = fakeSupabase().fetch;
  try {
    assert.equal(await kind(() => new supa.Client({ url: PROJECT, anonKey: ANON }, () => tokenFor(ALICE)).check()), 'ok');
  } finally {
    globalThis.fetch = pageFetch;
  }
});

test('an expired token is asked for again once, and a fresh one carries on', async () => {
  const sb = fakeSupabase();
  const a = device(sb, ALICE);
  const fresh = tokenFor(ALICE, { exp: 2000003600 });
  sb.expired.add(a.token);
  // What the sign-in module will do: refresh when told the token was refused.
  a.client.accessToken = refused => {
    a.asked.push(refused);
    if (refused) a.token = fresh;
    return a.token;
  };
  a.model.add(copyOf(1), '2026-11-17T08:00:00.000Z');
  assert.equal((await a.sync()).wrote, true);
  assert.deepEqual(a.asked, [false, true, false], 'read, read again with a fresh token, save');
  assert.deepEqual(sb.calls.map(c => c.headers.Authorization === 'Bearer ' + fresh), [false, true, true]);
  // Still refused after asking again: the person has to sign in.
  const b = device(sb, ALICE);
  sb.expired.add(b.token);
  const before = sb.calls.length;
  assert.equal(await kind(() => b.sync()), 'token');
  assert.deepEqual([b.asked, sb.calls.length - before], [[false, true], 2]);
});

test('the token and the key travel only in headers, never in a URL', async () => {
  const sb = fakeSupabase();
  const a = device(sb, ALICE);
  a.model.add(copyOf(1, { note: 'ilk kutu' }), '2026-11-17T08:00:00.000Z');
  await a.client.check();
  await a.sync();
  await a.client.read();
  await a.client.remove();
  assert.deepEqual(sb.calls.map(c => c.method + ' ' + c.url.slice(PROJECT.length)), [
    'GET /rest/v1/binders?select=version&limit=2',
    'GET /rest/v1/binders?select=doc,version&limit=2',
    'POST /rest/v1/rpc/save_binder',
    'GET /rest/v1/binders?select=doc,version&limit=2',
    'POST /rest/v1/rpc/delete_my_binder'
  ]);
  for (const c of sb.calls) {
    assert.ok(!c.url.includes(a.token) && !c.url.includes(ANON), 'no secret in ' + c.url);
    assert.ok(!/token|apikey|key=|access/i.test(c.url), c.url);
    assert.deepEqual([c.headers.apikey, c.headers.Authorization, c.cache], [ANON, 'Bearer ' + a.token, 'no-store']);
    assert.ok(!String(c.body || '').includes(a.token), 'or in what is saved');
  }
});

test('deleting my binder leaves a mark with no cards, one version up, and only in my row', async () => {
  const sb = fakeSupabase();
  const a = device(sb, ALICE);
  const bora = device(sb, BORA);
  a.model.add(copyOf(1), '2026-11-17T08:00:00.000Z');
  bora.model.add(copyOf(2), '2026-11-17T08:00:00.000Z');
  await a.sync();
  await bora.sync();
  assert.deepEqual(await a.client.remove(), { removed: true });
  const row = sb.rows[ALICE];
  assert.deepEqual([row.version, row.doc.cleared, 'copies' in row.doc], [2, 2, false]);
  assert.deepEqual(sb.cards(BORA), ids(2));
  assert.deepEqual(await a.client.remove(), { removed: false }, 'a mark is not a binder');
  // Nobody saved before deleting: a mark at version 1.
  const someone = '5d2a9c1e-0f3b-4c6d-8e7f-a1b2c3d4e5f6';
  const c = device(sb, someone);
  assert.deepEqual(await c.client.remove(), { removed: false });
  assert.deepEqual([sb.rows[someone].version, sb.rows[someone].doc.cleared], [1, 1]);
});

test('a device that synced before the deletion is told so, and does not upload its cards again', async () => {
  const sb = fakeSupabase();
  const phone = device(sb, ALICE);
  const laptop = device(sb, ALICE);
  phone.model.add(copyOf(1), '2026-11-17T08:00:00.000Z');
  await phone.sync();
  await laptop.sync();
  assert.deepEqual(laptop.cards(), ids(1));
  // "Delete my data" on the phone.
  await phone.client.remove();
  const writes = sb.writes;
  // The laptop is still signed in for a while, and even has a new card.
  laptop.model.add(copyOf(2), '2026-11-17T09:00:00.000Z');
  const takes = laptop.takes;
  const err = await laptop.sync().then(() => null, e => e);
  assert.equal(err && err.kind, 'deleted');
  assert.equal(err.mark, true, 'just the mark: the page signs this device out');
  assert.equal(sb.writes, writes, 'nothing was written');
  assert.equal(laptop.takes, takes, 'and nothing merged in');
  assert.equal(sb.rows[ALICE].doc.cleared, 2);
});

test('a save that was on its way when the binder was deleted ends as "deleted" too', async () => {
  const sb = fakeSupabase();
  const phone = device(sb, ALICE);
  const laptop = device(sb, ALICE);
  phone.model.add(copyOf(1), '2026-11-17T08:00:00.000Z');
  await phone.sync();
  await laptop.sync();
  laptop.model.add(copyOf(2), '2026-11-17T09:00:00.000Z');
  // The laptop reads; the phone deletes before the laptop's save lands.
  const realFetch = sb.fetch;
  sb.fetch = (url, init) => {
    if (url.endsWith('/rpc/save_binder')) { sb.fetch = realFetch; return phone.client.remove().then(() => realFetch(url, init)); }
    return realFetch(url, init);
  };
  const err = await laptop.sync().then(() => null, e => e);
  assert.equal(err && err.kind, 'deleted', 'the conflict read again and found the mark');
  assert.ok(!Array.isArray(sb.rows[ALICE].doc.copies), 'the mark is still there');
});

test('a new device reads the mark as no binder; its first save replaces it and keeps "cleared"', async () => {
  const sb = fakeSupabase();
  const phone = device(sb, ALICE);
  phone.model.add(copyOf(1), '2026-11-17T08:00:00.000Z');
  await phone.sync();
  await phone.client.remove();
  const tablet = device(sb, ALICE);
  assert.deepEqual(await tablet.client.read(), { sha: '2', text: '' });
  tablet.model.add(copyOf(5), '2026-11-17T10:00:00.000Z');
  const r = await tablet.sync();
  assert.deepEqual([r.wrote, r.sha], [true, '3']);
  assert.deepEqual(sb.cards(ALICE), ids(5));
  assert.equal(sb.rows[ALICE].doc.cleared, 2);
  assert.ok(!('deletedAt' in sb.rows[ALICE].doc));
  assert.equal((await tablet.sync()).wrote, false, '"cleared" alone is no reason to save again');
});

test('an old device finds the new binder started after the deletion: told "deleted", not a mark', async () => {
  const sb = fakeSupabase();
  const phone = device(sb, ALICE);
  const old = device(sb, ALICE);
  phone.model.add(copyOf(1), '2026-11-17T08:00:00.000Z');
  await phone.sync();
  await old.sync();
  await phone.client.remove();
  const tablet = device(sb, ALICE);
  tablet.model.add(copyOf(5), '2026-11-17T10:00:00.000Z');
  await tablet.sync();
  const err = await old.sync().then(() => null, e => e);
  assert.deepEqual([err && err.kind, err && err.mark], ['deleted', false]);
  assert.deepEqual(sb.cards(ALICE), ids(5), 'card 1 did not come back');
  // Cleared and forgotten, the old device is a new one: it takes the new binder.
  old.model = new core.Model();
  old.seen = 0;
  const r = await old.sync();
  assert.deepEqual([r.read, r.wrote], [true, false]);
  assert.deepEqual(old.cards(), ids(5));
  // And a device that synced after the deletion carries on as usual.
  tablet.model.add(copyOf(6), '2026-11-17T11:00:00.000Z');
  assert.equal((await tablet.sync()).wrote, true);
});

/* ---- signing out empties the device (collection.js) ---- */

test('the fingerprint follows what the account holds: cards, removals, settings; not when it was written', () => {
  const a = new core.Model();
  a.add(copyOf(1), '2026-11-17T10:00:00.000Z');
  const sig = supa.docSig(a.doc);
  assert.equal(supa.docSig(JSON.parse(JSON.stringify(a.doc))), sig, 'the same binder, the same fingerprint');
  assert.equal(supa.docSig(Object.assign({}, a.doc, { updated: '2030-01-01T00:00:00.000Z' })), sig, 'when it was written does not count');
  assert.equal(supa.docSig(Object.assign({}, a.doc, { local: { backupAt: '2026-11-17T12:00:00.000Z', changes: 0 } })), sig, 'a backup download is not a change for the account');
  const b = new core.Model(JSON.parse(JSON.stringify(a.doc)));
  b.add(copyOf(2), '2026-11-17T10:01:00.000Z');
  assert.notEqual(supa.docSig(b.doc), sig, 'a new card');
  const c = new core.Model(JSON.parse(JSON.stringify(a.doc)));
  c.remove(c.doc.copies[0].uid, '2026-11-17T10:02:00.000Z');
  assert.notEqual(supa.docSig(c.doc), sig, 'a removal');
  const d = new core.Model(JSON.parse(JSON.stringify(a.doc)));
  d.update(d.doc.copies[0].uid, { qty: 2 }, '2026-11-17T10:03:00.000Z');
  assert.notEqual(supa.docSig(d.doc), sig, 'an edit');
});

test('unsaved: changes since the last save to the account; never saved from here, any card counts', () => {
  const m = new core.Model();
  assert.equal(supa.unsaved(m.doc, ''), false, 'an empty binder that was never saved has nothing to lose');
  m.add(copyOf(1), '2026-11-17T10:00:00.000Z');
  assert.equal(supa.unsaved(m.doc, ''), true, 'cards, and no save from this device: unsaved');
  const saved = supa.docSig(m.doc);
  assert.equal(supa.unsaved(m.doc, saved), false, 'just saved');
  m.add(copyOf(2), '2026-11-17T10:05:00.000Z');
  assert.equal(supa.unsaved(m.doc, saved), true, 'a card added after the save');
});

test('what a sign-out does to this device\'s binder', () => {
  assert.equal(supa.afterSignOut('signout', false), 'clear', 'Sign out: cleared');
  assert.equal(supa.afterSignOut('signout', true), 'clear', 'Sign out anyway: cleared (the person chose)');
  assert.equal(supa.afterSignOut('expired', false), 'clear', 'signed out by Supabase, all saved: cleared');
  assert.equal(supa.afterSignOut('expired', true), 'keep', 'signed out by Supabase with unsaved changes: never wiped without asking');
  assert.equal(supa.afterSignOut('other-tab', false), 'reload', 'another tab signed out: read the binder again');
  assert.equal(supa.afterSignOut('other-tab', true), 'reload');
  assert.equal(supa.afterSignOut('deleted', false), 'none', '"Delete my data" clears on its own');
  assert.equal(supa.afterSignOut('deleted-elsewhere', true), 'none');
});

function flowWith(states) {
  // states: what unsaved() answers after each save; the first entry is before any save.
  const log = [];
  let saves = 0;
  const o = {
    unsaved: () => states[Math.min(saves, states.length - 1)],
    save: () => { saves++; log.push('save'); return Promise.resolve(); },
    leave: () => { log.push('leave'); return Promise.resolve(); }
  };
  return { o, log };
}

test('Sign out with everything saved: no save, cleared and signed out', async () => {
  const { o, log } = flowWith([false]);
  assert.equal(await supa.signOutFlow(o), 'out');
  assert.deepEqual(log, ['leave']);
});

test('Sign out with unsaved changes: they are saved first, then cleared and signed out', async () => {
  const { o, log } = flowWith([true, false]);
  assert.equal(await supa.signOutFlow(o), 'out');
  assert.deepEqual(log, ['save', 'leave']);
});

test('Sign out while a save is under way: that one finishes, the next carries the rest, then out', async () => {
  const { o, log } = flowWith([true, true, false]);
  assert.equal(await supa.signOutFlow(o), 'out');
  assert.deepEqual(log, ['save', 'save', 'leave']);
});

test('a save that can\'t finish blocks the wipe: nothing is cleared, the person is asked', async () => {
  const { o, log } = flowWith([true]); // offline: still unsaved after every save
  assert.equal(await supa.signOutFlow(o), 'ask');
  assert.ok(!log.includes('leave'), 'not cleared, not signed out');
  assert.ok(log.filter(x => x === 'save').length <= 2, 'gives up after two saves');
  // A save that throws is the same.
  const thrown = { unsaved: () => true, save: () => Promise.reject(new Error('offline')), leave: () => { throw new Error('must not clear'); } };
  assert.equal(await supa.signOutFlow(thrown), 'ask');
});

test('"Sign out anyway" clears without saving', async () => {
  const { o, log } = flowWith([true]);
  o.force = true;
  assert.equal(await supa.signOutFlow(o), 'out');
  assert.deepEqual(log, ['leave']);
});

test('against the account: the fingerprint of what a save sent; a card added during the save stays unsaved', async () => {
  const sb = fakeSupabase();
  const phone = device(sb, ALICE);
  phone.model.add(copyOf(1), '2026-11-17T10:00:00.000Z');
  let sent = '';
  let late = false;
  // What a save sends is the binder as it is at that moment (collection.js
  // fingerprints it there); a card can come in right after.
  const local = () => {
    const doc = JSON.parse(JSON.stringify(phone.model.doc));
    sent = supa.docSig(doc);
    if (late) { late = false; phone.model.add(copyOf(2), '2026-11-17T10:01:00.000Z'); }
    return { doc, history: null };
  };
  await sync.run(phone.client, local, phone.take);
  assert.equal(supa.unsaved(phone.model.doc, sent), false, 'all saved');
  late = true;
  await sync.run(phone.client, local, phone.take);
  assert.equal(supa.unsaved(phone.model.doc, sent), true, 'the card added during the save is still unsaved');
  await sync.run(phone.client, local, phone.take);
  assert.equal(supa.unsaved(phone.model.doc, sent), false);
  // Signing out cleared the phone; signing in again brings the binder back.
  const again = device(sb, ALICE);
  await again.sync();
  assert.deepEqual(again.cards(), ids(1, 2));
});
