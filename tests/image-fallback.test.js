const test = require('node:test');
const assert = require('node:assert/strict');

const DEX = 'https://assets.tcgdex.net/en/sm/sm115/18/';
const THUMB = DEX + 'low.webp';
const LARGE = DEX + 'high.webp';
const TP = 'https://tcgplayer-cdn.tcgplayer.com/product/';

// The module keeps the ids it was told and the failure streak across tests,
// so each test sets up what it relies on.
function fakeImg(src, extra) {
  const attrs = Object.assign({ src }, extra || {});
  return {
    tagName: 'IMG', style: {},
    get src() { return attrs.src; },
    set src(v) { attrs.src = v; },
    getAttribute(k) { return k in attrs ? attrs[k] : null; },
    setAttribute(k, v) { attrs[k] = String(v); },
    removeAttribute(k) { delete attrs[k]; },
  };
}
function fail(img) {
  let stopped = false;
  return { target: img, stopPropagation() { stopped = true; }, get stopped() { return stopped; } };
}

test('a TCGplayer picture by product id: 1000 px for a large scan, 400 for a thumbnail', () => {
  const f = require('../search/image-fallback.js');
  assert.equal(f.tcgplayer('197662'), TP + '197662_in_400x400.jpg');
  assert.equal(f.tcgplayer(197662, true), TP + '197662_in_1000x1000.jpg');
  for (const bad of ['', null, 'abc', '12x', '1234567890123']) assert.equal(f.tcgplayer(bad), '');
});

test('a failed TCGdex picture of a known card turns into TCGplayer\'s, once', () => {
  const f = require('../search/image-fallback.js');
  f.remember([{ image: THUMB, imageLarge: LARGE, productId: '197662' }]);
  const img = fakeImg(THUMB);
  img.style.visibility = 'hidden';
  const e = fail(img);
  f._onError(e);
  assert.equal(img.src, TP + '197662_in_400x400.jpg');
  assert.ok(e.stopped, 'the page\'s own onerror must not hide or remove it');
  assert.equal(img.style.visibility, '');
  assert.equal(img.getAttribute('data-fallback'), 'tcgplayer');

  const big = fakeImg(LARGE);
  f._onError(fail(big));
  assert.equal(big.src, TP + '197662_in_1000x1000.jpg');

  // If TCGplayer's picture fails too, it is hidden over the card back and
  // the page's handler runs as before.
  const again = fail(img);
  f._onError(again);
  assert.ok(!again.stopped);
  assert.equal(img.style.visibility, 'hidden');
});

test('a failed TCGplayer picture (Japanese cards use it first) is hidden over the card back', () => {
  const f = require('../search/image-fallback.js');
  f.remember([{ image: TP + '444_in_400x400.jpg', productId: '444' }]);
  const img = fakeImg(TP + '444_in_400x400.jpg');
  const e = fail(img);
  f._onError(e);
  assert.equal(img.src, TP + '444_in_400x400.jpg');
  assert.ok(!e.stopped);
  assert.equal(img.getAttribute('data-broken'), '1');
});

test('pictures it can\'t stand in for are left to the page', () => {
  const f = require('../search/image-fallback.js');
  f.remember([{ image: DEX + 'other/low.webp', productId: '' }, { image: 'https://example.org/x.webp', productId: '5' }, null]);
  for (const src of [DEX + 'unknown/low.webp', DEX + 'other/low.webp', 'https://example.org/x.webp', 'assets/pokeball.svg']) {
    const img = fakeImg(src);
    const e = fail(img);
    f._onError(e);
    assert.equal(img.src, src);
    assert.ok(!e.stopped, src);
  }
  const div = fail({ tagName: 'DIV' });
  f._onError(div);
  assert.ok(!div.stopped);
  assert.equal(f.fallbackFor('https://example.org/x.webp'), '');
});

test('a TCGdex picture with no stand-in is hidden, not shown broken, until a load works', () => {
  const f = require('../search/image-fallback.js');
  const img = fakeImg(DEX + 'nothing/low.webp');
  f._onError(fail(img));
  assert.equal(img.style.visibility, 'hidden', 'no broken-image icon over the card back');
  assert.equal(img.getAttribute('data-broken'), '1');
  f._onLoad({ target: img });
  assert.equal(img.style.visibility, '');
  assert.equal(img.getAttribute('data-broken'), null);
  // Other sites' pictures are still left alone.
  const other = fakeImg('https://example.org/y.webp');
  f._onError(fail(other));
  assert.equal(other.style.visibility, undefined);
});

test('after three TCGdex failures in a row, src() goes straight to TCGplayer, until one loads', () => {
  const f = require('../search/image-fallback.js');
  f.remember([{ image: THUMB, imageLarge: LARGE, productId: '197662' }]);
  f._onLoad({ target: fakeImg(THUMB) });
  assert.ok(!f.down());
  assert.equal(f.src(LARGE), LARGE);
  for (let i = 0; i < 3; i++) f._onError(fail(fakeImg(DEX + 'gone' + i + '/low.webp')));
  assert.ok(f.down());
  assert.equal(f.src(LARGE), TP + '197662_in_1000x1000.jpg');
  assert.equal(f.src('https://example.org/x.webp'), 'https://example.org/x.webp');
  assert.equal(f.src(DEX + 'unknown/high.webp'), DEX + 'unknown/high.webp');
  f._onLoad({ target: fakeImg(THUMB) });
  assert.ok(!f.down());
  assert.equal(f.src(LARGE), LARGE);
});

test('install listens in the capture phase, once', () => {
  const f = require('../search/image-fallback.js');
  const calls = [];
  const doc = { addEventListener(type, fn, capture) { calls.push([type, capture]); } };
  f.install(doc);
  f.install(doc);
  f.install(null);
  assert.deepEqual(calls, [['error', true], ['load', true]]);
});
