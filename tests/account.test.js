const test = require('node:test');
const assert = require('node:assert/strict');
const sync = require('../search/collection-sync.js');
const Acc = require('../search/account.js');

const PROJECT = { url: 'https://abcdefghijklmnop.supabase.co', anonKey: 'sb_publishable_test_key_123456' };
const UID = '0b6f2f4e-5a43-4d8a-9c3e-1f0a2b3c4d5e';
const T0 = Date.UTC(2026, 10, 17, 12, 0, 0);

function b64url(obj) {
  return sync.toBase64(JSON.stringify(obj)).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '');
}
function jwt(claims) {
  return b64url({ alg: 'HS256', typ: 'JWT' }) + '.' + b64url(claims) + '.signed';
}

// Storage like localStorage; `broken` throws like a locked-down private window.
function storage(broken) {
  const m = new Map();
  return {
    m,
    getItem(k) { if (broken) throw new Error('SecurityError'); return m.has(k) ? m.get(k) : null; },
    setItem(k, v) { if (broken) throw new Error('QuotaExceededError'); m.set(k, String(v)); },
    removeItem(k) { if (broken) throw new Error('SecurityError'); m.delete(k); }
  };
}

// A stand-in for Supabase's sign-in API: PKCE codes, refresh tokens that
// are used up once used, and sign-out.
function fakeAuth() {
  const a = { calls: [], codes: {}, refresh: {}, n: 0, now: T0, offline: false, logouts: [] };
  a.issue = () => {
    a.n++;
    const exp = Math.floor(a.now / 1000) + 3600;
    const refresh = 'r' + a.n + 'abcdefgh';
    a.refresh[refresh] = true;
    return {
      access_token: jwt({ sub: UID, role: 'authenticated', exp, email: 'kadir@example.com', n: a.n }),
      token_type: 'bearer', expires_in: 3600, expires_at: exp, refresh_token: refresh,
      user: { id: UID, email: 'kadir@example.com', user_metadata: { full_name: 'Kadir Çağlar' } }
    };
  };
  function answer(status, body) {
    return Promise.resolve({ status, ok: status >= 200 && status < 300, json: () => body === undefined ? Promise.reject(new SyntaxError('empty')) : Promise.resolve(body) });
  }
  a.fetch = async (url, init) => {
    a.calls.push({ url, method: init.method, headers: Object.assign({}, init.headers), body: init.body });
    if (a.offline) throw new TypeError('Failed to fetch');
    assert.ok(url.startsWith(PROJECT.url + '/auth/v1/'), 'only the sign-in API: ' + url);
    assert.equal(init.headers.apikey, PROJECT.anonKey);
    const body = init.body ? JSON.parse(init.body) : null;
    if (url.endsWith('/auth/v1/token?grant_type=pkce')) {
      const challenge = a.codes[body.auth_code];
      if (!challenge) return answer(400, { error: 'invalid_grant', error_description: 'unknown code' });
      delete a.codes[body.auth_code];
      const want = await Acc.challengeFor(globalThis.crypto, body.code_verifier);
      if (want !== challenge) return answer(400, { error: 'invalid_grant', error_description: 'code challenge does not match' });
      return answer(200, a.issue());
    }
    if (url.endsWith('/auth/v1/token?grant_type=refresh_token')) {
      if (a.status) return answer(a.status, { error: 'trouble' });
      if (!a.refresh[body.refresh_token]) return answer(400, { error: 'invalid_grant', error_description: 'Invalid Refresh Token: Already Used' });
      delete a.refresh[body.refresh_token];
      return answer(200, a.issue());
    }
    const out = /\/auth\/v1\/logout\?scope=(global|local)$/.exec(url);
    if (out) {
      a.logouts.push({ scope: out[1], auth: init.headers.Authorization });
      if (out[1] === 'global') a.refresh = {};
      return answer(204);
    }
    return answer(404, { error: 'not found' });
  };
  // What Google and Supabase do between signIn() and the page coming back.
  a.consent = (authorizeUrl, code) => {
    const q = new URL(authorizeUrl).searchParams;
    a.codes[code] = q.get('code_challenge');
    return q.get('redirect_to') + '?code=' + code;
  };
  return a;
}

function place(href) {
  const u = new URL(href);
  return {
    origin: u.origin, pathname: u.pathname, search: u.search, hash: u.hash,
    assign(url) { this.assigned = url; }
  };
}

function account(auth, opts) {
  opts = opts || {};
  const loc = opts.location || place('https://kcglr.github.io/card-pages/?lang=tr#134-vaporeon');
  const hist = { replaceState(s, t, url) { this.url = url; } };
  const acc = Acc.create({
    project: PROJECT, storage: opts.storage || storage(), tab: opts.tab || storage(),
    location: loc, history: hist, fetch: auth.fetch, crypto: globalThis.crypto, now: () => auth.now
  });
  const events = [];
  acc.onChange((e, d) => events.push(d ? e + ':' + d : e));
  return { acc, loc, hist, events };
}

test('PKCE: the challenge is the RFC 7636 example\'s, and base64url has no padding', async () => {
  assert.equal(await Acc.challengeFor(globalThis.crypto, 'dBjftJeZ4CVP-mB92K27uhbUJU1p1r_wW1gFWFOEjXk'), 'E9Melhoa2OwvFrEMTJguCHaoeK1t8URWbuGJSstw-cM');
  assert.equal(Acc.base64url(new Uint8Array([251, 255])), '-_8');
  assert.equal(Acc.base64url(new Uint8Array([0, 0, 0])), 'AAAA');
});

test('Sign in goes to Supabase\'s Google sign-in with a challenge; the secret stays in this tab', async () => {
  const auth = fakeAuth();
  const tab = storage();
  const { acc, loc } = account(auth, { tab });
  await acc.signIn();
  const u = new URL(loc.assigned);
  assert.equal(u.origin + u.pathname, PROJECT.url + '/auth/v1/authorize');
  assert.equal(u.searchParams.get('provider'), 'google');
  assert.equal(u.searchParams.get('redirect_to'), 'https://kcglr.github.io/card-pages/', 'back to this page, without its query');
  assert.equal(u.searchParams.get('code_challenge_method'), 's256');
  assert.equal(u.searchParams.get('prompt'), 'select_account', 'Google asks which account, so a second one can sign in');
  const pending = JSON.parse(tab.m.get('pullfolio.account.pending'));
  assert.equal(pending.verifier.length, 43);
  assert.equal(u.searchParams.get('code_challenge'), await Acc.challengeFor(globalThis.crypto, pending.verifier));
  assert.ok(!loc.assigned.includes(pending.verifier), 'the verifier never leaves the page');
  assert.ok(!loc.assigned.includes(PROJECT.anonKey), 'nor the key');
  assert.equal(auth.calls.length, 0, 'nothing is sent yet');
  // Two sign-ins never share a verifier.
  await acc.signIn();
  assert.notEqual(JSON.parse(tab.m.get('pullfolio.account.pending')).verifier, pending.verifier);
});

test('coming back from Google: the code is traded for a session, and the address is put back', async () => {
  const auth = fakeAuth();
  const store = storage();
  const tab = storage();
  const out = account(auth, { storage: store, tab });
  await out.acc.signIn();
  const back = auth.consent(out.loc.assigned, 'code-1');
  assert.equal(back, 'https://kcglr.github.io/card-pages/?code=code-1');
  const page = account(auth, { storage: store, tab, location: place(back) });
  assert.equal(page.acc.signedIn(), false);
  assert.equal(await page.acc.finish(), 'in');
  assert.deepEqual(page.events, ['in']);
  assert.deepEqual(page.acc.user(), { id: UID, email: 'kadir@example.com', name: 'Kadir Çağlar' });
  assert.equal(page.hist.url, '/card-pages/?lang=tr#134-vaporeon');
  assert.equal(tab.m.has('pullfolio.account.pending'), false, 'used once');
  const kept = JSON.parse(store.m.get('pullfolio.account'));
  assert.equal(kept.user.id, UID);
  // The next page load is still signed in, and has nothing to finish.
  const later = account(auth, { storage: store, tab });
  assert.equal(later.acc.signedIn(), true);
  assert.equal(await later.acc.finish(), '');
  // Pressing Back to the ?code= address doesn't try the used code again.
  const replay = account(auth, { storage: store, tab, location: place(back) });
  assert.equal(await replay.acc.finish(), '');
  assert.equal(auth.calls.length, 1);
});

test('a ?code= this tab didn\'t ask for is left alone: no request, no change to the address', async () => {
  const auth = fakeAuth();
  const { acc, hist } = account(auth, { location: place('https://kcglr.github.io/card-pages/?code=planted') });
  assert.equal(await acc.finish(), '');
  assert.equal(auth.calls.length, 0);
  assert.equal(hist.url, undefined);
  assert.equal(acc.signedIn(), false);
});

test('a planted code fails the verifier check, and a sign-in Google turned down says why', async () => {
  const auth = fakeAuth();
  const tab = storage();
  const first = account(auth, { tab });
  await first.acc.signIn();
  // Someone else's code, from their own sign-in.
  auth.codes.theirs = 'some-other-challenge';
  const planted = account(auth, { tab, location: place('https://kcglr.github.io/card-pages/?code=theirs') });
  assert.equal(await planted.acc.finish(), 'error');
  assert.equal(planted.acc.signedIn(), false);
  assert.deepEqual(planted.events, ['error:code challenge does not match']);

  await first.acc.signIn();
  const denied = account(auth, { tab, location: place('https://kcglr.github.io/card-pages/?error=access_denied&error_description=The+user+said+no') });
  assert.equal(await denied.acc.finish(), 'error');
  assert.deepEqual(denied.events, ['error:The user said no']);
  assert.equal(denied.hist.url, '/card-pages/?lang=tr#134-vaporeon');

  await first.acc.signIn();
  auth.now += 20 * 60 * 1000;
  const slow = account(auth, { tab, location: place(auth.consent(first.loc.assigned, 'late')) });
  assert.equal(await slow.acc.finish(), 'error');
  assert.deepEqual(slow.events, ['error:expired'], 'a sign-in left for over 15 minutes starts again');
});

async function ready(auth) {
  const store = storage();
  const tab = storage();
  const out = account(auth, { storage: store, tab });
  await out.acc.signIn();
  const page = account(auth, { storage: store, tab, location: place(auth.consent(out.loc.assigned, 'code-x')) });
  await page.acc.finish();
  auth.calls.length = 0;
  return Object.assign(page, { store, tab });
}

test('the access token is handed out as it is, and refreshed once when it is about to run out', async () => {
  const auth = fakeAuth();
  const { acc, store } = await ready(auth);
  const first = await acc.accessToken(false);
  assert.equal(first, acc.session.access_token);
  assert.equal(auth.calls.length, 0);
  auth.now += 3570 * 1000; // 30 s left
  const [x, y] = await Promise.all([acc.accessToken(false), acc.accessToken(false)]);
  assert.equal(x, y);
  assert.notEqual(x, first);
  assert.equal(auth.calls.length, 1, 'one refresh for both');
  assert.equal(JSON.parse(store.m.get('pullfolio.account')).access_token, x, 'kept for the next page');
  // Refused by Supabase although it hadn't run out: refreshed again.
  const z = await acc.accessToken(true);
  assert.notEqual(z, x);
  assert.equal(auth.calls.length, 2);
});

test('a refresh Supabase refuses (signed out everywhere) signs this device out; a network failure doesn\'t', async () => {
  const auth = fakeAuth();
  const { acc, events } = await ready(auth);
  acc.markSeen(UID, 7);
  auth.offline = true;
  const err = await acc.accessToken(true).then(() => null, e => e);
  assert.ok(err instanceof sync.SyncError);
  assert.equal(err.kind, 'offline');
  assert.equal(acc.signedIn(), true, 'kept for the next try');
  auth.offline = false;
  auth.status = 503;
  assert.equal((await acc.accessToken(true).then(() => null, e => e)).kind, 'server');
  auth.status = 0;
  auth.refresh = {}; // "Delete my data" on another device signed out everywhere
  assert.equal(await acc.accessToken(true), '');
  assert.equal(acc.signedIn(), false);
  assert.deepEqual(events.slice(-1), ['out:expired']);
  assert.equal(acc.seen(UID), 7, 'what this device last synced is kept');
});

test('tabs share one sign-in: another tab\'s refresh is used, and its sign-out is heard', async () => {
  const auth = fakeAuth();
  const one = await ready(auth);
  const two = account(auth, { storage: one.store, tab: storage() });
  assert.equal(two.acc.signedIn(), true);
  auth.now += 3570 * 1000;
  const fresh = await one.acc.accessToken(false);
  assert.equal(auth.calls.length, 1);
  // Tab two would have refreshed with a used-up token; it takes tab one's instead.
  assert.equal(await two.acc.accessToken(true), fresh);
  assert.equal(auth.calls.length, 1);
  await one.acc.signOut('local');
  assert.equal(await two.acc.accessToken(false), '');
  assert.deepEqual(two.events, ['out:other-tab']);
  // And reload() (the "storage" event) hears a sign-in.
  const three = account(auth, { storage: one.store, tab: storage() });
  one.store.m.set('pullfolio.account', JSON.stringify(Acc.cleanSession(auth.issue(), auth.now / 1000)));
  three.acc.reload();
  assert.deepEqual(three.events, ['in']);
});

test('Sign out ends the session here; signing out everywhere ends every device\'s', async () => {
  const auth = fakeAuth();
  const a = await ready(auth);
  const token = a.acc.session.access_token;
  assert.equal(await a.acc.signOut('global', 'deleted'), true);
  assert.deepEqual(auth.logouts, [{ scope: 'global', auth: 'Bearer ' + token }]);
  assert.equal(a.acc.signedIn(), false);
  assert.equal(a.store.m.has('pullfolio.account'), false);
  assert.deepEqual(a.events.slice(-1), ['out:deleted']);
  assert.equal(await a.acc.signOut('global'), false, 'already out');
  // Offline: this device still forgets the session.
  const b = await ready(auth);
  auth.offline = true;
  assert.equal(await b.acc.signOut('local'), false);
  assert.equal(b.acc.signedIn(), false);
});

test('accounts show on every device, until ?accounts=0 hides them there, and ?accounts=1 shows them again', () => {
  const auth = fakeAuth();
  const store = storage();
  const at = q => account(auth, { storage: store, location: place('https://kcglr.github.io/card-pages/' + q) }).acc.enabled();
  assert.equal(at(''), true, 'a device that never opened either');
  assert.equal(at('?accounts=0'), false);
  assert.equal(at('?lang=tr'), false, 'remembered');
  assert.equal(at('?accounts=1'), true);
  assert.equal(at(''), true);
  assert.equal(store.m.has('pullfolio.accounts'), false, '?accounts=1 leaves nothing behind');
  // A device that opened ?accounts=1 while they were hidden by default kept a 1.
  store.m.set('pullfolio.accounts', '1');
  assert.equal(at(''), true);
});

test('hidden with ?accounts=0, they still show while signed in', async () => {
  const auth = fakeAuth();
  const store = storage();
  const tab = storage();
  const out = account(auth, { storage: store, tab, location: place('https://kcglr.github.io/card-pages/?accounts=0') });
  assert.equal(out.acc.enabled(), false);
  await out.acc.signIn();
  const page = account(auth, { storage: store, tab, location: place(auth.consent(out.loc.assigned, 'c')) });
  assert.equal(await page.acc.finish(), 'in');
  assert.equal(page.acc.enabled(), true);
});

test('?accounts=0 typed after the "#" counts too, and moves in front of it', () => {
  const auth = fakeAuth();
  const store = storage();
  const open = q => account(auth, { storage: store, location: place('https://kcglr.github.io/card-pages/' + q) });
  let a = open('#my-binder?accounts=0');
  assert.equal(a.acc.enabled(), false);
  assert.equal(a.hist.url, '/card-pages/?accounts=0#my-binder', 'the page still finds #my-binder');
  a = open('?lang=tr#my-binder');
  assert.equal(a.acc.enabled(), false, 'remembered');
  assert.equal(a.hist.url, undefined, 'an address without it is left alone');
  a = open('?lang=tr&accounts=0#134-vaporeon?x=2&accounts=1');
  assert.equal(a.acc.enabled(), true, 'the one after the "#" was typed last');
  assert.equal(a.hist.url, '/card-pages/?lang=tr&accounts=1#134-vaporeon?x=2');
  a = open('#my-binder?accounts=0');
  assert.equal(a.acc.enabled(), false);
});

test('the versions a device last synced are kept per account, a few accounts at most', () => {
  const auth = fakeAuth();
  const { acc } = account(auth);
  assert.equal(acc.seen(UID), 0);
  acc.markSeen(UID, 3);
  acc.markSeen(UID, '4');
  assert.equal(acc.seen(UID), 4);
  acc.markSeen(UID, 0);
  acc.markSeen('', 9);
  assert.equal(acc.seen(UID), 4);
  for (let i = 0; i < 10; i++) acc.markSeen('u' + i, i + 1);
  assert.equal(acc.seen(UID), 0, 'the oldest was let go');
  assert.equal(acc.seen('u9'), 10);
  acc.forget('u9');
  assert.equal(acc.seen('u9'), 0);
});

test('only a real signed-in session is taken from storage', () => {
  const auth = fakeAuth();
  const s = Acc.cleanSession(auth.issue(), T0 / 1000);
  assert.equal(s.user.name, 'Kadir Çağlar');
  for (const bad of [null, 'x', {}, Object.assign({}, auth.issue(), { refresh_token: '' }),
    Object.assign({}, auth.issue(), { access_token: jwt({ sub: UID, role: 'anon' }) }),
    Object.assign({}, auth.issue(), { access_token: 'not.a-jwt' })]) {
    assert.equal(Acc.cleanSession(bad, T0 / 1000), null, JSON.stringify(bad));
  }
  const store = storage();
  store.m.set('pullfolio.account', '{"access_token": "nope"');
  assert.equal(account(auth, { storage: store }).acc.signedIn(), false);
});

test('the Google picture is kept only from Google\'s picture host', () => {
  const auth = fakeAuth();
  const withMeta = (meta) => {
    const raw = auth.issue();
    raw.user = Object.assign({}, raw.user, { user_metadata: Object.assign({ full_name: 'Kadir Çağlar' }, meta) });
    return Acc.cleanSession(raw, T0 / 1000).user;
  };
  const good = 'https://lh3.googleusercontent.com/a/ACg8ocJ-x_Yz1=s96-c';
  assert.equal(withMeta({ avatar_url: good }).avatar, good);
  assert.equal(withMeta({ picture: good }).avatar, good, 'picture counts too');
  assert.equal(withMeta({ avatar_url: 'nope', picture: good }).avatar, good, 'the first good one');
  for (const bad of ['http://lh3.googleusercontent.com/a/x', 'https://lh3.googleusercontent.com.evil.example/a',
    'https://evil.example/https://lh3.googleusercontent.com/a', 'https://lh3.googleusercontent.com/a"><script>',
    'https://lh3.googleusercontent.com/a b', 'javascript:alert(1)', 'https://lh3.googleusercontent.com/' + 'a'.repeat(2100), 42, null]) {
    assert.equal('avatar' in withMeta({ avatar_url: bad }), false, String(bad).slice(0, 80));
  }
  assert.equal('avatar' in withMeta({}), false, 'no picture: no avatar');
  assert.equal(Acc.avatarUrl(good), good);
});

test('in a private window that refuses storage, signing in still works for this page', async () => {
  const auth = fakeAuth();
  const tab = storage();
  const out = account(auth, { storage: storage(true), tab });
  assert.equal(out.acc.enabled(), true, 'nothing remembered: accounts show');
  await out.acc.signIn();
  const page = account(auth, { storage: storage(true), tab, location: place(auth.consent(out.loc.assigned, 'c')) });
  assert.equal(await page.acc.finish(), 'in');
  assert.equal(page.acc.signedIn(), true);
  assert.ok(await page.acc.accessToken(false), 'not mistaken for another tab signing out');
});

test('the address keeps its own query, without what Supabase added', () => {
  assert.equal(Acc.withoutReturn('?code=1&lang=tr&error=x&accounts=1'), '?lang=tr&accounts=1');
  assert.equal(Acc.withoutReturn('?code=1'), '');
  assert.equal(Acc.withoutReturn(''), '');
});
