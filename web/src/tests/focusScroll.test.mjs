import { describe, it, after } from 'node:test';
import assert from 'node:assert';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

import * as focus from '../utils/focusScroll.ts';

// T351: with the fifth step tab the navigation strip scrolls sideways at every desktop width, and Chrome does not scroll the tab a
// page makes current into view by itself. `stripScrollFor` is the pure rule (the scroll that puts a tab wholly inside the strip, with
// the 6 px of `scroll-m-1.5`, by the least), `revealInStrip` reads the boxes and moves the strip's own `scrollLeft`. This file checks
// them against hand-written cases, a random property (inside, minimal, idempotent), fake boxes for the DOM function, and mutants.

const here = path.dirname(fileURLToPath(import.meta.url));
const source = fs.readFileSync(path.join(here, '..', 'utils', 'focusScroll.ts'), 'utf-8');

// A strip whose visible span is [100, 400) (300 px) and an item given in viewport px.
const STRIP = (scrollLeft) => ({ left: 100, width: 300, scrollLeft });

/** What is wrong with a copy of the module (the real one, or a mutant): empty when nothing is. */
function findings(mod) {
  const found = [];
  const check = (what, actual, expected) => {
    if (JSON.stringify(actual) !== JSON.stringify(expected)) found.push(`${what}: ${JSON.stringify(actual)}, expected ${JSON.stringify(expected)}`);
  };
  if (mod.STRIP_REVEAL_MARGIN_PX !== 6) found.push(`the margin is ${mod.STRIP_REVEAL_MARGIN_PX}, scroll-m-1.5 is 6 px`);
  const at = (scrollLeft, left, right, margin) => mod.stripScrollFor(STRIP(scrollLeft), { left, right }, margin);
  // inside, with the margin: the scroll stays
  check('an item inside', at(40, 120, 200), 40);
  check('an item exactly 6 px inside both edges', at(40, 106, 394), 40);
  // past the right edge: the item's right edge ends 6 px inside the strip's
  check('an item past the right edge', at(0, 380, 480), 86);
  check('an item 1 px short of its margin on the right', at(0, 300, 395), 1);
  // past the left edge: its left edge ends 6 px inside
  check('an item past the left edge', at(80, 50, 130), 24);
  check('an item 1 px short of its margin on the left', at(80, 105, 160), 79);
  check('an item left of the first pixel is never a negative scroll', at(10, -300, -200), 0);
  // wider than the strip's room (300 - 12 = 288): aligned to the left edge
  check('an item wider than the strip', at(40, 90, 500), 24);
  check('an item exactly as wide as the room fits', at(0, 106, 394), 0);
  check('an item 1 px wider than the room', at(0, 200, 489), 94);
  // another margin
  check('a margin of 0', at(0, 380, 480, 0), 80);
  check('a margin of 20', at(0, 120, 200, 20), 0);
  check('a margin of 20 moves a tab that is only 10 px inside', at(30, 110, 180, 20), 20);

  // property: for a tab that fits, the result puts it inside with its margin; one already inside is not moved; a second call changes nothing;
  // and the move is the least one (the tab ends on an edge's margin, or the scroll did not change)
  let seed = 351;
  const next = () => {
    seed = (seed * 1103515245 + 12345) % 2147483648;
    return seed / 2147483648;
  };
  for (let i = 0; i < 400; i += 1) {
    const width = 100 + Math.floor(next() * 400);
    const strip = { left: Math.floor(next() * 200), width, scrollLeft: Math.floor(next() * 600) };
    const w = 20 + Math.floor(next() * 220);
    const itemLeft = strip.left - 300 + Math.floor(next() * (width + 600));
    const item = { left: itemLeft, right: itemLeft + w };
    const out = mod.stripScrollFor(strip, item);
    const shift = out - strip.scrollLeft; // the item moves by -shift in the viewport
    const left = item.left - shift;
    const right = item.right - shift;
    const fits = w <= width - 12;
    const wasInside = item.left >= strip.left + 6 && item.right <= strip.left + width - 6;
    if (out < 0) found.push(`negative scroll ${out} for ${JSON.stringify({ strip, item })}`);
    if (wasInside && out !== strip.scrollLeft) found.push(`a tab already inside was moved: ${JSON.stringify({ strip, item, out })}`);
    // (a scroll that would go below 0 is clamped, so the left edge can then stay right of its margin)
    if (fits && out > 0 && (left < strip.left + 6 - 1e-9 || right > strip.left + width - 6 + 1e-9)) found.push(`the tab is not inside: ${JSON.stringify({ strip, item, out })}`);
    if (fits && !wasInside && out > 0 && Math.abs(left - (strip.left + 6)) > 1e-9 && Math.abs(right - (strip.left + width - 6)) > 1e-9) found.push(`the move is not the least: ${JSON.stringify({ strip, item, out })}`);
    const again = mod.stripScrollFor({ ...strip, scrollLeft: out }, { left, right });
    if (again !== out) found.push(`a second call moves again: ${JSON.stringify({ strip, item, out, again })}`);
  }

  // the DOM function, on fake boxes: it reads the strip's border (clientLeft), its client width and the tab's rect, and sets scrollLeft
  // only when it changes
  const fakeStrip = (scrollLeft) => {
    const writes = [];
    let value = scrollLeft;
    return {
      writes,
      clientLeft: 1,
      clientWidth: 300,
      getBoundingClientRect: () => ({ left: 99 }),
      get scrollLeft() {
        return value;
      },
      set scrollLeft(v) {
        writes.push(v);
        value = v;
      },
    };
  };
  const fakeItem = (left, right) => ({ getBoundingClientRect: () => ({ left, right }) });
  const moved = fakeStrip(0);
  mod.revealInStrip(moved, fakeItem(380, 480));
  check('revealInStrip scrolls a tab past the right edge', moved.writes, [86]);
  const still = fakeStrip(40);
  mod.revealInStrip(still, fakeItem(120, 200));
  check('revealInStrip leaves a tab that is inside alone (no write at all)', still.writes, []);
  const back = fakeStrip(80);
  mod.revealInStrip(back, fakeItem(50, 130));
  check('revealInStrip scrolls a tab past the left edge', back.writes, [24]);
  return found;
}

describe('The current tab is brought into the navigation strip: the rule and the DOM function (T351)', () => {
  it('holds on the real module', () => {
    assert.deepStrictEqual(findings(focus), []);
  });

  it('keeps revealFocused as it was: keyboard focus only, nearest, both axes', () => {
    assert.match(source, /if \(el\.matches\(':focus-visible'\)\) el\.scrollIntoView\(\{ block: 'nearest', inline: 'nearest' \}\);/);
  });

  it('moves the strip\'s own scrollLeft and never scrolls the page (no scrollIntoView, no scrollTo, in revealInStrip)', () => {
    const body = source.slice(source.indexOf('export function revealInStrip'));
    assert.match(body, /strip\.scrollLeft = next;/);
    assert.doesNotMatch(body, /scrollIntoView|scrollTo|behavior/);
  });
});

describe('The battery can fail: mutated copies of utils/focusScroll.ts disagree with it (T351)', () => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'funsuite-focusscroll-'));
  after(() => fs.rmSync(dir, { recursive: true, force: true }));
  let n = 0;
  const load = async (from, to) => {
    assert.ok(source.includes(from), `mutation anchor missing: ${from} (utils/focusScroll.ts no longer has this shape)`);
    const file = path.join(dir, `mutant-${n++}.ts`);
    fs.writeFileSync(file, source.replace(from, to));
    return import(pathToFileURL(file).href);
  };
  const MUTANTS = [
    ['the margin is 8', 'export const STRIP_REVEAL_MARGIN_PX = 6;', 'export const STRIP_REVEAL_MARGIN_PX = 8;'],
    ['the margin is 0', 'export const STRIP_REVEAL_MARGIN_PX = 6;', 'export const STRIP_REVEAL_MARGIN_PX = 0;'],
    ['the room ignores the margin', 'const room = strip.width - 2 * margin;', 'const room = strip.width;'],
    ['the room takes one margin', 'const room = strip.width - 2 * margin;', 'const room = strip.width - margin;'],
    ['the left rule ignores the margin', 'const toLeft = item.left - (strip.left + margin);', 'const toLeft = item.left - strip.left;'],
    ['the right rule ignores the margin', 'const toRight = item.right - (strip.left + strip.width - margin);', 'const toRight = item.right - (strip.left + strip.width);'],
    ['the right rule reads the left edge of the tab', 'const toRight = item.right - (strip.left + strip.width - margin);', 'const toRight = item.left - (strip.left + strip.width - margin);'],
    ['a tab past the left edge is not moved', 'if (toLeft < 0) return Math.max(0, strip.scrollLeft + toLeft);', 'if (toLeft < -1e9) return strip.scrollLeft;'],
    ['a tab past the right edge is not moved', 'if (toRight > 0) return strip.scrollLeft + toRight;', 'if (toRight > 1e9) return strip.scrollLeft;'],
    ['a tab inside is moved anyway', 'return strip.scrollLeft;\n}', 'return strip.scrollLeft + 1;\n}'],
    ['the move goes the wrong way on the right', 'if (toRight > 0) return strip.scrollLeft + toRight;', 'if (toRight > 0) return strip.scrollLeft - toRight;'],
    ['the scroll can go negative', 'if (toLeft < 0) return Math.max(0, strip.scrollLeft + toLeft);', 'if (toLeft < 0) return strip.scrollLeft + toLeft;'],
    ['a tab wider than the strip is aligned to its right edge', 'if (item.right - item.left > room) return Math.max(0, strip.scrollLeft + toLeft);', 'if (item.right - item.left > room) return strip.scrollLeft + toRight;'],
    ['the strip border is forgotten', 'left: box.left + strip.clientLeft,', 'left: box.left,'],
    ['the whole width is used, scrollbar and all', 'width: strip.clientWidth,', 'width: box.width,'],
    ['the scroll is written even when it does not change', 'if (next !== strip.scrollLeft) strip.scrollLeft = next;', 'strip.scrollLeft = next;'],
    ['the strip is not scrolled at all', 'if (next !== strip.scrollLeft) strip.scrollLeft = next;', ''],
  ];
  for (const [name, from, to] of MUTANTS) {
    it(`notices: ${name}`, async () => {
      const mod = await load(from, to);
      let found;
      try {
        found = findings(mod);
      } catch (error) {
        found = [`the checks stopped: ${error.message}`];
      }
      assert.ok(found.length > 0, `the mutant "${name}" passed every check`);
    });
  }
});
