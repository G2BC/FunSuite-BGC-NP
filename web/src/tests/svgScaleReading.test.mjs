import { describe, it, after } from 'node:test';
import assert from 'node:assert';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

import * as scale from '../utils/svgScaleReading.ts';
import { svgTextMetrics } from '../utils/svgText.ts';
import { canvasWidthFor, dataAreaRect, toolDataStart } from '../utils/trackLayout.ts';

// T518: at 320 px the genomic track logged `<rect> attribute width: A negative value is not valid.` (the clip path of Track 3's data area).
// The render that has the canvas's new width committed it with the scale measured for the previous viewBox: the first render draws a
// 980-unit viewBox in a 244 px card (a reading of 0.249), the layout effect sets the canvas to 244 units, and that render, which the
// browser never paints, still read 0.249, so a tool name was 32 units a character in a canvas of 244 and the data area had a width of -67.18.
// `scaleUnder` is the rule that fixes it: a reading belongs to the dependencies it was taken under. This file checks it against
// hand-written cases, the sequence of renders of the track (the real numbers of the bug), a random property, and mutants.

const here = path.dirname(fileURLToPath(import.meta.url));
const source = fs.readFileSync(path.join(here, '..', 'utils', 'svgScaleReading.ts'), 'utf-8');

/** What is wrong with a copy of the module (the real one, or a mutant): empty when nothing is. */
function findings(mod) {
  const found = [];
  const check = (what, actual, expected) => {
    if (JSON.stringify(actual) !== JSON.stringify(expected)) found.push(`${what}: ${JSON.stringify(actual)}, expected ${JSON.stringify(expected)}`);
  };
  // no reading yet: 1
  check('no reading', mod.scaleUnder(null, [980]), 1);
  check('no reading, no deps', mod.scaleUnder(null, []), 1);
  // the dependencies the reading was taken under: the reading
  check('same deps', mod.scaleUnder({ scale: 0.25, deps: [980] }, [980]), 0.25);
  check('same deps, several', mod.scaleUnder({ scale: 0.5, deps: [true, false, 2] }, [true, false, 2]), 0.5);
  check('no deps at all', mod.scaleUnder({ scale: 0.7, deps: [] }, []), 0.7);
  // other dependencies: 1, not the previous viewBox's scale
  check('another canvas', mod.scaleUnder({ scale: 0.25, deps: [980] }, [244]), 1);
  check('another flag', mod.scaleUnder({ scale: 0.25, deps: [true, false, 1] }, [true, true, 1]), 1);
  check('another zoom', mod.scaleUnder({ scale: 0.25, deps: [true, false, 1] }, [true, false, 2]), 1);
  check('a longer list', mod.scaleUnder({ scale: 0.25, deps: [980] }, [980, 1]), 1);
  check('a shorter list', mod.scaleUnder({ scale: 0.25, deps: [980, 1] }, [980]), 1);
  check('an empty list against one', mod.scaleUnder({ scale: 0.25, deps: [] }, [980]), 1);
  // Object.is, as React compares a hook's dependencies
  check('NaN is NaN', mod.scaleUnder({ scale: 0.4, deps: [Number.NaN] }, [Number.NaN]), 0.4);
  check('0 is not -0', mod.scaleUnder({ scale: 0.4, deps: [0] }, [-0]), 1);
  check('1 is not "1"', mod.scaleUnder({ scale: 0.4, deps: [1] }, ['1']), 1);
  const shared = {};
  check('the same object', mod.scaleUnder({ scale: 0.4, deps: [shared] }, [shared]), 0.4);
  check('an equal object is another', mod.scaleUnder({ scale: 0.4, deps: [{}] }, [{}]), 1);
  // a reading that is no scale is no reading
  for (const bad of [0, -1, Number.NaN, Number.POSITIVE_INFINITY]) check(`scale ${bad}`, mod.scaleUnder({ scale: bad, deps: [1] }, [1]), 1);
  // sameDeps
  check('sameDeps equal', mod.sameDeps([1, 2], [1, 2]), true);
  check('sameDeps differ', mod.sameDeps([1, 2], [1, 3]), false);
  check('sameDeps length', mod.sameDeps([1], [1, 2]), false);
  check('sameDeps empty', mod.sameDeps([], []), true);
  return found;
}

describe('the scale a render may use (T518)', () => {
  it('passes every check', () => {
    assert.deepStrictEqual(findings(scale), []);
  });

  it('is the reading of the same dependencies, else 1, over random lists', () => {
    let state = 518;
    const next = () => {
      state = (state * 1664525 + 1013904223) % 4294967296;
      return state / 4294967296;
    };
    for (let trial = 0; trial < 500; trial += 1) {
      const length = Math.floor(next() * 4);
      const deps = Array.from({ length }, () => Math.floor(next() * 3));
      const reading = { scale: 0.1 + next(), deps };
      assert.strictEqual(scale.scaleUnder(reading, [...deps]), reading.scale, 'its own dependencies');
      const other = deps.length === 0 ? [0] : deps.map((value, index) => (index === 0 ? value + 1 : value));
      assert.strictEqual(scale.scaleUnder(reading, other), 1, 'any other dependencies');
    }
  });
});

describe('the sequence of renders of the genomic track at 320 px (T518)', () => {
  // The numbers of the bug: a 244 px card (the 320 px window, 16 px gutters and the card's padding), a longest tool name of 9
  // characters (antiSMASH), the track's name margin 14 and name gap 8, a 13.33 px face (8 units a character at scale 1).
  const NAMES = ['antiSMASH', 'FunBGCeX', 'f-BGM'];
  const NAME_METRICS = (charWidth) => ({ nameX: 14, charWidth, gap: 8 });
  const BOX = 244.4;
  const FACE_PX = 12 + 4 / 3;

  /** What the track computes in one commit: the canvas, the scale it reads, Track 3's data area. */
  function commit(boxWidth, reading, usedScale) {
    const canvasWidth = canvasWidthFor(boxWidth);
    const pxPerUnit = usedScale(reading, [canvasWidth]);
    const text = svgTextMetrics(pxPerUnit, FACE_PX);
    const toolDataMinX = toolDataStart(NAMES, NAME_METRICS(text.charWidth));
    return { canvasWidth, pxPerUnit, charWidth: text.charWidth, toolDataMinX, naive: canvasWidth - toolDataMinX, area: dataAreaRect(canvasWidth, toolDataMinX) };
  }

  /** The viewBox of the first render is 980 units in a box BOX px wide (the height limits nothing there): the scale of that reading. */
  const FIRST_READING = { scale: BOX / 980, deps: [980] };
  const rawReading = (reading) => (reading === null ? 1 : reading.scale); // what the hook returned before T518: the held scale, whatever it was for

  it('the render that has the new canvas and the old reading is the one that drew a negative width (the numbers of the bug)', () => {
    const before = commit(BOX, FIRST_READING, rawReading);
    assert.strictEqual(before.canvasWidth, 244);
    assert.ok(Math.abs(before.charWidth - 8 * 980 / BOX) < 1e-9, 'a name character is 32 units wide');
    assert.ok(before.naive < -60 && before.naive > -75, `canvas minus tool data start is ${before.naive}`);
    assert.strictEqual(before.area.width, 0, 'dataAreaRect never gives a negative width');
  });

  it('with the reading read under its dependencies the same render uses the scale 1 it will measure, and the data area has room', () => {
    const after = commit(BOX, FIRST_READING, scale.scaleUnder);
    assert.strictEqual(after.pxPerUnit, 1);
    assert.ok(Math.abs(after.charWidth - 8) < 1e-9);
    assert.strictEqual(after.toolDataMinX, 14 + 9 * 8 + 8);
    assert.strictEqual(after.naive, 244 - 94);
    assert.ok(after.area.width > 0 && after.area.width === after.naive);
  });

  it('every render of the sequence has a canvas wider than the tool names, at every window width from 280 to 1280 px', () => {
    for (let window = 280; window <= 1280; window += 4) {
      const box = Math.max(160, window - 76.6);
      // render 1: nothing measured, the 980-unit viewBox; the layout effect reads the scale of that viewBox in the box
      const first = commit(null, null, scale.scaleUnder);
      assert.strictEqual(first.canvasWidth, 980);
      assert.ok(first.naive > 0, `render 1 at ${window}`);
      const reading = { scale: Math.min(box / 980, 1), deps: [980] };
      // render 2: the canvas takes the box's width, the reading belongs to the 980-unit viewBox
      const second = commit(box, reading, scale.scaleUnder);
      assert.strictEqual(second.pxPerUnit, second.canvasWidth === 980 ? reading.scale : 1, `render 2 at ${window}`);
      assert.ok(second.naive > 0, `render 2 at ${window}: canvas ${second.canvasWidth} minus ${second.toolDataMinX}`);
      // render 3: the layout effect has read the new viewBox (scale 1: the card's width rounded down is the canvas)
      const third = commit(box, { scale: 1, deps: [second.canvasWidth] }, scale.scaleUnder);
      assert.strictEqual(third.pxPerUnit, 1);
      assert.ok(third.area.width > 0, `render 3 at ${window}`);
    }
  });

  it('the old reading drew a negative width at 320 px and does not at 1280 px: the bug is a narrow window\'s', () => {
    assert.ok(commit(BOX, FIRST_READING, rawReading).naive < 0);
    assert.ok(commit(1166, { scale: 1, deps: [980] }, rawReading).naive > 0);
  });
});

describe('The battery can fail: mutated copies of utils/svgScaleReading.ts disagree with it (T518)', () => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'funsuite-svgscale-'));
  after(() => fs.rmSync(dir, { recursive: true, force: true }));
  let n = 0;
  const load = async (from, to) => {
    assert.ok(source.includes(from), `mutation anchor missing: ${from} (utils/svgScaleReading.ts no longer has this shape)`);
    const file = path.join(dir, `mutant-${n++}.ts`);
    fs.writeFileSync(file, source.replace(from, to));
    return import(pathToFileURL(file).href);
  };
  const MUTANTS = [
    ['a reading of other dependencies is used', 'return sameDeps(reading.deps, deps) ? reading.scale : 1;', 'return reading.scale;'],
    ['a reading of the same dependencies is dropped', 'return sameDeps(reading.deps, deps) ? reading.scale : 1;', 'return 1;'],
    ['the test is inverted', 'return sameDeps(reading.deps, deps) ? reading.scale : 1;', 'return sameDeps(reading.deps, deps) ? 1 : reading.scale;'],
    ['the fallback is 0', 'return sameDeps(reading.deps, deps) ? reading.scale : 1;', 'return sameDeps(reading.deps, deps) ? reading.scale : 0;'],
    ['no reading is read as 0', 'if (reading === null || !Number.isFinite(reading.scale) || reading.scale <= 0) return 1;', 'if (reading === null) return 0;'],
    ['a scale of 0 is believed', 'if (reading === null || !Number.isFinite(reading.scale) || reading.scale <= 0) return 1;', 'if (reading === null || !Number.isFinite(reading.scale)) return 1;'],
    ['a negative scale is believed', 'if (reading === null || !Number.isFinite(reading.scale) || reading.scale <= 0) return 1;', 'if (reading === null || !Number.isFinite(reading.scale) || reading.scale === 0) return 1;'],
    ['an infinite scale is believed', 'if (reading === null || !Number.isFinite(reading.scale) || reading.scale <= 0) return 1;', 'if (reading === null || Number.isNaN(reading.scale) || reading.scale <= 0) return 1;'],
    ['lists of other lengths are the same', 'return a.length === b.length && a.every(', 'return a.every('],
    ['the lists are compared by length alone', 'return a.length === b.length && a.every((value, index) => Object.is(value, b[index]));', 'return a.length === b.length;'],
    ['the lists are compared with ==', 'Object.is(value, b[index])', 'value == b[index]'],
    ['the lists are compared with ===', 'Object.is(value, b[index])', 'value === b[index]'],
    ['only the first dependency is compared', 'a.every((value, index) => Object.is(value, b[index]))', 'Object.is(a[0], b[0])'],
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
