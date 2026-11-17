const test = require('node:test');
const assert = require('node:assert/strict');

const PC = 'https://pokecottagecdn.com/mastersets/images/cards/vaporeon-master-set__2019-08-23__sm115__18__Vaporeon__Reverse_Holo__';
const THUMB = PC + 'thumb.webp';
const LARGE = PC + 'large.webp';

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

test('a TCGplayer picture by product id: 1000 px for a large scan, 400 wide for a thumbnail', () => {
  const f = require('../search/image-fallback.js');
  assert.equal(f.tcgplayer('197662'), 'https://tcgplayer-cdn.tcgplayer.com/product/197662_400w.jpg');
  assert.equal(f.tcgplayer(197662, true), 'https://tcgplayer-cdn.tcgplayer.com/product/197662_in_1000x1000.jpg');
  for (const bad of ['', null, 'abc', '12x', '1234567890123']) assert.equal(f.tcgplayer(bad), '');
});

test('a failed PokéCottage picture of a known card turns into TCGplayer\'s, once', () => {
  const f = require('../search/image-fallback.js');
  f.remember([{ image: THUMB, imageLarge: LARGE, productId: '197662' }]);
  const img = fakeImg(THUMB);
  img.style.visibility = 'hidden';
  const e = fail(img);
  f._onError(e);
  assert.equal(img.src, 'https://tcgplayer-cdn.tcgplayer.com/product/197662_400w.jpg');
  assert.ok(e.stopped, 'the page\'s own onerror must not hide or remove it');
  assert.equal(img.style.visibility, '');
  assert.equal(img.getAttribute('data-fallback'), 'tcgplayer');

  const big = fakeImg(LARGE);
  f._onError(fail(big));
  assert.equal(big.src, 'https://tcgplayer-cdn.tcgplayer.com/product/197662_in_1000x1000.jpg');

  // If TCGplayer's picture fails too, the page's handler runs as before.
  const again = fail(img);
  f._onError(again);
  assert.ok(!again.stopped);
});

test('pictures it can\'t stand in for are left to the page', () => {
  const f = require('../search/image-fallback.js');
  f.remember([{ image: PC + 'other__thumb.webp', productId: '' }, { image: 'https://example.org/x.webp', productId: '5' }, null]);
  for (const src of [PC + 'unknown__thumb.webp', PC + 'other__thumb.webp', 'https://example.org/x.webp', 'assets/pokeball.svg']) {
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

test('a PokéCottage picture with no stand-in is hidden, not shown broken, until a load works', () => {
  const f = require('../search/image-fallback.js');
  const img = fakeImg(PC + 'nothing__thumb.webp');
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

test('after three PokéCottage failures in a row, src() goes straight to TCGplayer, until one loads', () => {
  const f = require('../search/image-fallback.js');
  f.remember([{ image: THUMB, imageLarge: LARGE, productId: '197662' }]);
  f._onLoad({ target: fakeImg(THUMB) });
  assert.ok(!f.down());
  assert.equal(f.src(LARGE), LARGE);
  for (let i = 0; i < 3; i++) f._onError(fail(fakeImg(PC + 'gone' + i + '__thumb.webp')));
  assert.ok(f.down());
  assert.equal(f.src(LARGE), 'https://tcgplayer-cdn.tcgplayer.com/product/197662_in_1000x1000.jpg');
  assert.equal(f.src('https://example.org/x.webp'), 'https://example.org/x.webp');
  assert.equal(f.src(PC + 'unknown__large.webp'), PC + 'unknown__large.webp');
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
