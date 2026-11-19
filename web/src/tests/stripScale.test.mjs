// T802: the scale of one strip of measured values (`utils/stripScale.ts`), the rule of Deep-PK's "measured values" panel. Hand-written strips (the break, the lanes, the logarithmic case, one compound,
// equal values), the 24 real regression endpoints of the approved page f2 and 13 hand-written strips against what the mock-up tool's own function drew (`stripScale.oracle.json`, made by
// `tests/fixtures/web/starship_dashboard/make_strip_oracle.py`), a brute-force check of the lane rule over random strips, and mutants of the module's source.
import { describe, it } from 'node:test';
import assert from 'node:assert';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

import * as scale from '../utils/stripScale.ts';

const here = path.dirname(fileURLToPath(import.meta.url));
const ORACLE = JSON.parse(fs.readFileSync(path.join(here, 'stripScale.oracle.json'), 'utf-8'));
const pairs = (...values) => values.map((value, index) => ({ index, value }));
const close = (a, b, message) => assert.ok(Math.abs(a - b) < 0.06, `${message}: ${a} against ${b}`);

describe('the strip scale of a few compounds (T802)', () => {
  it('a strip with no finite value has no scale', () => {
    assert.strictEqual(scale.stripScale([]), null);
    assert.strictEqual(scale.stripScale(pairs(Number.NaN, Number.POSITIVE_INFINITY)), null);
  });

  it('one compound stands at the left end and so do equal values, each in a lane of its own', () => {
    const one = scale.stripScale(pairs(3.5));
    assert.deepStrictEqual([one.low, one.high, one.log, one.beyond.length, one.lanes], [3.5, 3.5, false, 0, 1]);
    assert.deepStrictEqual(one.marks.map((m) => [m.index, m.left, m.lane]), [[0, 0, 0]]);
    const equal = scale.stripScale(pairs(2, 2, 2));
    assert.deepStrictEqual(equal.marks.map((m) => [m.left, m.lane]), [[0, 0], [0, 1], [0, 2]], 'three marks on one place take three lanes');
    assert.strictEqual(equal.lanes, 3);
  });

  it('two compounds stand at the two ends, the lowest first', () => {
    const two = scale.stripScale(pairs(4, 1));
    assert.deepStrictEqual(two.marks.map((m) => [m.index, m.value, m.left]), [[1, 1, 0], [0, 4, 100]]);
  });

  it('marks closer than 4.5 percent take the next free lane, and a lane is free again once the strip has moved on', () => {
    const s = scale.stripScale(pairs(1, 1.2, 1.3, 5, 5.1, 9));
    assert.deepStrictEqual(s.marks.map((m) => [m.index, m.lane]), [[0, 0], [1, 1], [2, 2], [3, 0], [4, 1], [5, 0]]);
    assert.strictEqual(s.lanes, 3);
    for (const lane of new Set(s.marks.map((m) => m.lane))) {
      const here = s.marks.filter((m) => m.lane === lane).map((m) => m.left);
      for (let i = 1; i < here.length; i += 1) assert.ok(here[i] - here[i - 1] >= scale.LANE_GAP, `lane ${lane}: ${here[i - 1]} to ${here[i]}`);
    }
  });

  it('is logarithmic when the strip spans more than a thousand times its middle absolute value (at least 1), and only then', () => {
    assert.strictEqual(scale.stripScale(pairs(0.5, 2, 90000)).log, true);
    assert.strictEqual(scale.stripScale(pairs(0.5, 120, 90000)).log, false, 'a middle value of 120 keeps 90000 under a thousand times it');
    assert.strictEqual(scale.stripScale(pairs(0.2, 0.9, 3, 7000)).log, true, 'four compounds are never broken, only logarithmic');
    const negative = scale.stripScale(pairs(-50000, 3, 2));
    assert.strictEqual(negative.log, true);
    assert.ok(negative.marks[0].left === 0 && negative.marks[negative.marks.length - 1].left === 100, 'the order and the ends survive the logarithm, the sign too');
    assert.deepStrictEqual(negative.marks.map((m) => m.index), [0, 2, 1]);
    // a middle of 0 or under 1 counts as 1: 5000 against a middle of 0.3 is a spread of 5000 times 1
    assert.strictEqual(scale.stripScale(pairs(0.1, 0.3, 5000)).log, true);
    assert.strictEqual(scale.stripScale(pairs(0, 0, 900)).log, false, 'under a thousand times 1');
    assert.strictEqual(scale.stripScale(pairs(0, 0, 1001)).log, true);
  });
});

describe('the strip scale of five compounds or more: a value far from the others is set past a break (T802)', () => {
  it('a value more than ten median absolute deviations from the median goes past the break of its end, and the strip is scaled to the others', () => {
    const s = scale.stripScale(pairs(1, 1.2, 1.4, 1.6, 800));
    assert.deepStrictEqual(s.beyond.map((b) => [b.index, b.value, b.side]), [[4, 800, 'r']]);
    assert.deepStrictEqual([s.low, s.high], [1, 1.6]);
    assert.strictEqual(s.log, false, 'a break is set instead of the logarithm');
    assert.deepStrictEqual(s.marks.map((m) => m.index), [0, 1, 2, 3]);
    assert.ok(s.marks.every((m) => m.left >= 0 && m.left <= 100));
  });

  it('breaks at both ends when both lie far outside, each with its own side, in the order the compounds were given', () => {
    const s = scale.stripScale(pairs(-900, 4, 4.4, 4.8, 5, 5200));
    assert.deepStrictEqual(s.beyond.map((b) => [b.index, b.side]), [[0, 'l'], [5, 'r']]);
    assert.deepStrictEqual([s.low, s.high], [4, 5]);
  });

  it('breaks nothing when the median absolute deviation is 0 (no spread to measure from), and is then logarithmic when the spread is a thousand-fold', () => {
    const s = scale.stripScale(pairs(2, 2, 2, 2, 8e6));
    assert.strictEqual(s.beyond.length, 0);
    assert.strictEqual(s.log, true);
    assert.deepStrictEqual([s.low, s.high], [2, 8e6]);
  });

  it('breaks nothing for values that lie together, and four compounds are never broken however far one lies', () => {
    assert.strictEqual(scale.stripScale(pairs(1, 1.1, 1.2, 1.3, 1.4)).beyond.length, 0);
    assert.strictEqual(scale.stripScale(pairs(1, 1.2, 1.4, 800)).beyond.length, 0);
  });

  it('a value exactly ten deviations away is kept; one more is not', () => {
    // median 3, deviations [2,1,0,1,2.. ] -> build a strip with median 3 and deviation median 1: 1,2,3,4,5 has |x-3| = 2,1,0,1,2, median 1
    const kept = scale.stripScale(pairs(1, 2, 3, 4, 13));
    assert.strictEqual(kept.beyond.length, 0, '13 is 10 away from 3 and the deviation is 1: not past');
    const gone = scale.stripScale(pairs(1, 2, 3, 4, 13.5));
    assert.strictEqual(gone.beyond.length, 1);
  });
});

describe('the strip scale equals the mock-up tool (T802)', () => {
  const same = (name, expected) => {
    const s = scale.stripScale(expected.pairs.map(([index, value]) => ({ index, value })));
    assert.strictEqual(scale.shortNumber(s.low), expected.low, `${name}: the low end`);
    assert.strictEqual(scale.shortNumber(s.high), expected.high, `${name}: the high end`);
    assert.strictEqual(s.beyond.length > 0, expected.beyond, `${name}: a break`);
    assert.strictEqual(s.log, expected.log, `${name}: the logarithm`);
    assert.strictEqual(s.lanes, expected.lanes, `${name}: the lanes`);
    assert.deepStrictEqual(s.marks.map((m) => [m.index, m.lane]), expected.marks.map((m) => [m.index, m.lane]), `${name}: the marks and their lanes`);
    s.marks.forEach((m, i) => close(m.left, expected.marks[i].left, `${name}: the place of compound ${m.index}`));
    assert.deepStrictEqual(s.beyond.map((b) => [b.index, b.side]), expected.past.map((p) => [p.index, p.side]), `${name}: the values past a break`);
  };
  for (const [name, expected] of Object.entries(ORACLE.cases)) it(`the hand-written strip "${name}"`, () => same(name, expected));
  it('every regression endpoint of the approved page (3 compounds, 24 strips)', () => {
    assert.strictEqual(Object.keys(ORACLE.real).length, 24);
    for (const [name, expected] of Object.entries(ORACLE.real)) same(name, expected);
  });
  it('the numbers at the ends of a strip are written as the mock-up writes them', () => {
    for (const [x, words] of Object.entries(ORACLE.short_numbers)) assert.strictEqual(scale.shortNumber(Number(x)), words, `shortNumber(${x})`);
  });
});

describe('a brute-force check of the strip scale over random strips (T802)', () => {
  it('every mark lies on the strip, no two marks of one lane are closer than the gap, and the compounds are accounted for once', () => {
    let seed = 20261119;
    const next = () => {
      seed = (seed * 1664525 + 1013904223) % 4294967296;
      return seed / 4294967296;
    };
    for (let run = 0; run < 400; run += 1) {
      const n = 1 + Math.floor(next() * 9);
      const values = Array.from({ length: n }, () => (next() < 0.15 ? (next() - 0.5) * 1e5 : Math.round((next() * 20 - 5) * 100) / 100));
      const s = scale.stripScale(values.map((value, index) => ({ index, value })));
      assert.ok(s !== null);
      assert.strictEqual(s.marks.length + s.beyond.length, n);
      assert.deepStrictEqual([...s.marks.map((m) => m.index), ...s.beyond.map((b) => b.index)].sort((a, b) => a - b), values.map((_, i) => i));
      if (n < scale.MIN_FOR_BREAK) assert.strictEqual(s.beyond.length, 0);
      for (const m of s.marks) assert.ok(m.left >= -1e-9 && m.left <= 100 + 1e-9, `a mark at ${m.left}`);
      for (const lane of new Set(s.marks.map((m) => m.lane))) {
        const lefts = s.marks.filter((m) => m.lane === lane).map((m) => m.left);
        for (let i = 1; i < lefts.length; i += 1) assert.ok(lefts[i] - lefts[i - 1] >= scale.LANE_GAP - 1e-9);
      }
      assert.ok(s.lanes === Math.max(1, new Set(s.marks.map((m) => m.lane)).size));
      assert.deepStrictEqual(s.marks.map((m) => m.value), [...s.marks.map((m) => m.value)].sort((a, b) => a - b), 'the marks run from the lowest value');
    }
  });
});

describe('mutants of utils/stripScale.ts are caught (T802)', () => {
  const source = fs.readFileSync(path.join(here, '..', 'utils', 'stripScale.ts'), 'utf-8');
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'strip-mutants-'));
  let n = 0;
  const load = async (code) => {
    const file = path.join(dir, `m${(n += 1)}.ts`);
    fs.writeFileSync(file, code);
    return import(pathToFileURL(file).href);
  };
  const MUTANTS = [
    ['the break needs only four compounds', 'export const MIN_FOR_BREAK = 5;', 'export const MIN_FOR_BREAK = 4;'],
    ['the break is at five deviations', 'export const BREAK_MADS = 10;', 'export const BREAK_MADS = 5;'],
    ['the logarithm is at a hundredfold', 'export const LOG_RATIO = 1000;', 'export const LOG_RATIO = 100;'],
    ['the lanes are a pixel apart', 'export const LANE_GAP = 4.5;', 'export const LANE_GAP = 0.5;'],
    ['a zero spread breaks everything', 'spread > 0 ? values.filter', 'true ? values.filter'],
    ['the logarithm forgets the sign', 'Math.sign(x) * Math.log10(1 + Math.abs(x))', 'Math.log10(1 + Math.abs(x))'],
    ['the middle value is the lowest', 'absolute[Math.floor(absolute.length / 2)]', 'absolute[0]'],
    ['a width of 0 is divided by', 'at(high) - at(low) || 1', 'at(high) - at(low)'],
    ['a mark takes lane 0 always', 'let lane = lanes.findIndex((last) => left - last >= LANE_GAP);', 'let lane = 0;'],
    ['the side of a break is always the high end', "pair.value < low ? 'l' : 'r'", "'r'"],
    ['a non-finite value is a mark', 'pairs.filter((pair) => Number.isFinite(pair.value))', 'pairs.slice()'],
  ];
  for (const [name, from, to] of MUTANTS) {
    it(`fails when ${name}`, async () => {
      assert.ok(source.includes(from), `mutation anchor missing: ${from}`);
      const mutant = await load(source.replace(from, to));
      let caught = false;
      try {
        for (const [caseName, expected] of Object.entries({ ...ORACLE.cases, ...ORACLE.real })) {
          const s = mutant.stripScale(expected.pairs.map(([index, value]) => ({ index, value })));
          if (s === null) {
            caught = true;
            break;
          }
          const key = JSON.stringify([s.beyond.map((b) => [b.index, b.side]), s.log, s.lanes, s.marks.map((m) => [m.index, m.lane, Math.round(m.left * 10)])]);
          const want = JSON.stringify([expected.past.map((p) => [p.index, p.side]), expected.log, expected.lanes, expected.marks.map((m) => [m.index, m.lane, Math.round(m.left * 10)])]);
          if (key !== want) {
            caught = true;
            break;
          }
          void caseName;
        }
        if (!caught) {
          // the case the oracle does not hold: one far value among four near ones
          const s = mutant.stripScale(pairs(1, 2, 3, 4, 13.5));
          caught = s === null || s.beyond.length !== 1;
          if (!caught) caught = mutant.stripScale(pairs(1, 2, 3, 4, 13)).beyond.length !== 0;
          // a value that is not a number has no place on a scale
          if (!caught) {
            const odd = mutant.stripScale(pairs(1, Number.NaN, 4));
            caught = odd === null || odd.marks.length !== 2 || odd.marks.some((m) => !Number.isFinite(m.left));
          }
        }
      } catch {
        caught = true;
      }
      assert.ok(caught, `${name}: no test notices`);
    });
  }
});
