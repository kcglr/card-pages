const test = require('node:test');
const assert = require('node:assert/strict');
const tilt = require('../search/card-tilt.js');

function fixture() {
  const events = {}, windowEvents = {}, properties = new Map(), classes = new Set();
  const motion = { matches: false, addEventListener(name, fn) { this.change = fn; } };
  let pending;
  const art = {
    classList: { add: x => classes.add(x), remove: x => classes.delete(x) },
    style: { setProperty: (k, v) => properties.set(k, v), removeProperty: k => properties.delete(k) },
    getBoundingClientRect: () => ({ left: 100, top: 100, width: 200, height: 280 }),
    querySelector: () => ({})
  };
  const tile = { closest: () => tile, matches: () => false, querySelector: () => art, contains: node => node === tile };
  const doc = { addEventListener: (name, fn) => { events[name] = fn; } };
  const win = { matchMedia: () => motion, addEventListener: (name, fn) => { windowEvents[name] = fn; },
    requestAnimationFrame: fn => { pending = fn; return 1; }, cancelAnimationFrame: () => { pending = null; } };
  tilt.install(doc, win);
  function send(type, extra = {}) {
    const event = { type, target: tile, pointerId: 1, pointerType: 'mouse', clientX: 280, clientY: 340, isPrimary: true, ...extra };
    events[type](event);
    if (pending) { const fn = pending; pending = null; fn(); }
    return event;
  }
  return { send, art, tile, events, properties, classes, motion, windowEvents };
}

test('pressing right and bottom edges rotates them away; movement is bounded', () => {
  const right = tilt.position(290, 370, { left: 100, top: 100, width: 200, height: 280 });
  assert.ok(right.x < 0 && right.y > 0);
  const left = tilt.position(110, 110, { left: 100, top: 100, width: 200, height: 280 });
  assert.ok(left.x > 0 && left.y < 0);
  const outside = tilt.position(9999, -9999, { left: 100, top: 100, width: 200, height: 280 });
  assert.equal(Math.abs(outside.x), 13);
  assert.equal(Math.abs(outside.y), 13);
});

test('mouse movement updates artwork and leaving restores its flat state', () => {
  const f = fixture();
  f.send('pointerover');
  assert.equal(f.classes.has('is-tilting'), true);
  const before = f.properties.get('--tilt-y');
  f.send('pointermove', { clientX: 120 });
  assert.notEqual(f.properties.get('--tilt-y'), before);
  f.send('pointerout', { relatedTarget: null });
  assert.equal(f.classes.size, 0);
  assert.equal(f.properties.size, 0);
});

test('touch drags tilt without accidentally opening the card, while taps still open it', () => {
  const f = fixture();
  f.send('pointerdown', { pointerType: 'touch' });
  f.send('pointermove', { pointerType: 'touch', clientX: 190 });
  assert.equal(f.classes.has('is-tilting'), true);
  f.send('pointerup', { pointerType: 'touch' });
  let prevented = false;
  f.send('click', { detail: 1, preventDefault: () => { prevented = true; }, stopImmediatePropagation() {} });
  assert.equal(prevented, true);
  f.send('pointerdown', { pointerType: 'touch' });
  f.send('pointerup', { pointerType: 'touch' });
  prevented = false;
  f.send('click', { detail: 1, preventDefault: () => { prevented = true; }, stopImmediatePropagation() {} });
  assert.equal(prevented, false);
});

test('native scrolling, pointer cancellation, and window blur clear the effect', () => {
  const f = fixture();
  for (const type of ['scroll', 'pointercancel']) {
    f.send('pointerdown', { pointerType: 'touch' });
    f.send(type);
    assert.equal(f.properties.size, 0);
  }
  f.send('pointerover');
  f.windowEvents.blur();
  assert.equal(f.properties.size, 0);
});

test('reduced motion disables rotation and keyboard activation remains available', () => {
  const f = fixture();
  f.send('pointerover');
  f.motion.matches = true;
  f.motion.change();
  f.send('pointermove');
  assert.equal(f.properties.size, 0);
  f.send('click', { detail: 0, preventDefault: () => assert.fail('Keyboard click was blocked') });
});
