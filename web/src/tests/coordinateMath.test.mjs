// T178: the ruler's tick positions and labels (utils/coordinateMath.ts), as pure functions checked against independent
// integer-arithmetic oracles. The numbers are the ones the demo sample NC_007199.1 had in the genomic track when the card was
// written; the random cases use a seeded generator so they repeat.
import { describe, it } from 'node:test';
import assert from 'node:assert';

import { formatBp, formatCoords, niceTickStep, nextTickStep, tickLabels, tickPositions } from '../utils/coordinateMath.ts';

function generator(seed) {
  let state = seed;
  return () => {
    state = (state * 1664525 + 1013904223) % 4294967296;
    return state / 4294967296;
  };
}

// The step rule the ruler always had (calculateTicks before T178), kept here as the oracle for "the same step as before".
function oldStep(roughStep) {
  const power = Math.pow(10, Math.floor(Math.log10(roughStep)));
  const ratio = roughStep / power;
  return ratio >= 5 ? power * 5 : ratio >= 2 ? power * 2 : power;
}

describe('formatBp keeps the text every other view prints (T178)', () => {
  it('prints two decimals of Mb, one of kb, and bases below that, as before', () => {
    assert.strictEqual(formatBp(0), '0 bp');
    assert.strictEqual(formatBp(999), '999 bp');
    assert.strictEqual(formatBp(1000), '1.0 kb');
    assert.strictEqual(formatBp(102000), '102.0 kb');
    assert.strictEqual(formatBp(1_000_000), '1.00 Mb');
    assert.strictEqual(formatBp(2_325_000), '2.33 Mb', 'the two-decimal text that made three ticks of a ruler read the same');
    assert.strictEqual(formatBp(17_800), '17.8 kb');
  });

  it('adds decimals only when asked, to the Mb and the kb form', () => {
    assert.strictEqual(formatBp(2_325_000, 1), '2.325 Mb');
    assert.strictEqual(formatBp(2_325_100, 3), '2.32510 Mb');
    assert.strictEqual(formatBp(102_050, 1), '102.05 kb');
    assert.strictEqual(formatBp(700, 2), '700 bp');
  });

  it('is what the coordinate caption uses', () => {
    assert.strictEqual(formatCoords(100, 17_899), '100 – 17,899 bp (17.8 kb)');
  });
});

describe('the tick step (T178)', () => {
  it('is 1, 2 or 5 times a power of ten, and the same one the ruler always started from', () => {
    for (const [rough, step] of [[122.5, 100], [1_890, 1_000], [2_000, 2_000], [4_700, 2_000], [5_000, 5_000], [9_999, 5_000], [10_000, 10_000], [0.3, 0.2]]) {
      assert.strictEqual(niceTickStep(rough), step, `rough ${rough}`);
    }
    const random = generator(20261011);
    for (let round = 0; round < 2000; round++) {
      const rough = Math.pow(10, random() * 8 - 1);
      assert.strictEqual(niceTickStep(rough), oldStep(rough), `rough ${rough}`);
    }
  });

  it('goes 1 -> 2 -> 5 -> 10 times a power of ten, whatever the power', () => {
    assert.strictEqual(nextTickStep(1000), 2000);
    assert.strictEqual(nextTickStep(2000), 5000);
    assert.strictEqual(nextTickStep(5000), 10000);
    assert.strictEqual(nextTickStep(100), 200);
    assert.strictEqual(nextTickStep(0.2), 0.5);
    assert.strictEqual(nextTickStep(0.5), 1);
    assert.strictEqual(nextTickStep(5_000_000), 10_000_000);
    // Always a nice number above the one before it, so repeated steps climb through every nice number.
    let step = 1;
    const seen = [];
    for (let i = 0; i < 9; i++) {
      seen.push(step);
      const next = nextTickStep(step);
      assert.ok(next > step);
      assert.strictEqual(niceTickStep(next), next, `${next} is a nice step`);
      step = next;
    }
    assert.deepStrictEqual(seen, [1, 2, 5, 10, 20, 50, 100, 200, 500]);
  });
});

describe('the tick positions (T178)', () => {
  it('are the multiples of the step inside the view, ends included', () => {
    assert.deepStrictEqual(tickPositions(98_569, 136_782, 10_000), [100_000, 110_000, 120_000, 130_000]);
    assert.deepStrictEqual(tickPositions(100_000, 120_000, 10_000), [100_000, 110_000, 120_000]);
    assert.deepStrictEqual(tickPositions(100_001, 119_999, 10_000), [110_000]);
    assert.deepStrictEqual(tickPositions(1, 5, 10), []);
  });

  it('match a brute-force enumeration, with no rounding error built up', () => {
    const random = generator(20261012);
    for (let round = 0; round < 1000; round++) {
      const start = Math.floor(random() * 5_000_000);
      const end = start + 1 + Math.floor(random() * 400_000);
      const step = Math.max([1, 2, 5][Math.floor(random() * 3)] * Math.pow(10, Math.floor(random() * 5)), niceTickStep((end - start) / 300));
      const expected = [];
      for (let p = Math.floor(start / step) * step; p <= end; p += step) if (p >= start) expected.push(p);
      assert.deepStrictEqual(tickPositions(start, end, step), expected, `round ${round}: ${start}..${end} by ${step}`);
    }
    // A fractional step lands on exact decimals: ten steps of 0.1 are 1, not 0.9999999999999999.
    assert.deepStrictEqual(tickPositions(0, 1, 0.1), [0, 0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 1]);
  });
});

describe('the tick labels (T178)', () => {
  it('are formatBp\'s text when that text is already different and exact for every tick', () => {
    assert.deepStrictEqual(tickLabels([100_000, 105_000, 110_000]), ['100.0 kb', '105.0 kb', '110.0 kb']);
    assert.deepStrictEqual(tickLabels([2_260_000, 2_280_000, 2_300_000]), ['2.26 Mb', '2.28 Mb', '2.30 Mb']);
    assert.deepStrictEqual(tickLabels([300, 400]), ['300 bp', '400 bp']);
    assert.deepStrictEqual(tickLabels([]), []);
  });

  it('name 2,325,000 bases 2.325 Mb, never 2.33 Mb, and never repeat within one ruler', () => {
    // Zoomed in 4 times on BGC_007: ticks every 5 kb read 2.32 2.33 2.33 2.33 2.34 ... with two decimals.
    const ticks = tickPositions(2_312_000, 2_366_000, 5_000);
    assert.deepStrictEqual(tickLabels(ticks), ['2.315 Mb', '2.320 Mb', '2.325 Mb', '2.330 Mb', '2.335 Mb', '2.340 Mb', '2.345 Mb', '2.350 Mb', '2.355 Mb', '2.360 Mb', '2.365 Mb']);
    assert.deepStrictEqual(tickLabels([2_325_000]), ['2.325 Mb'], 'one tick alone must not misname its position either');
  });

  it('stay different for ticks closer than a thousandth of a base (a view the app never makes, but the rule holds)', () => {
    const labels = tickLabels([0, 0.0005, 0.001]);
    assert.strictEqual(new Set(labels).size, 3, labels.join(' | '));
  });

  it('give each unit the decimals it needs, so a ruler across 1 Mb keeps its kb labels short', () => {
    assert.deepStrictEqual(tickLabels([995_000, 1_000_000, 1_005_000]), ['995.0 kb', '1.000 Mb', '1.005 Mb']);
    assert.deepStrictEqual(tickLabels([1_000_000, 1_005_000]), ['1.000 Mb', '1.005 Mb'], '1.005.toFixed(2) is 1.00: the label is checked, not trusted');
  });

  it('are the shortest exact labels, distinct in every ruler (random rulers, integer-arithmetic oracle)', () => {
    const random = generator(20261013);
    let widened = 0;
    for (let round = 0; round < 3000; round++) {
      const start = Math.floor(random() * 6_000_000);
      const span = Math.round(Math.pow(10, 3.2 + random() * 3.3)); // 1.6 kb .. 3.2 Mb
      const step = niceTickStep(span / 8) * [1, 1, 2, 5][Math.floor(random() * 4)];
      const positions = tickPositions(start, start + span, step);
      const labels = tickLabels(positions);
      assert.strictEqual(new Set(labels).size, labels.length, `round ${round}: a label repeats in ${labels.join(' ')}`);
      for (const unit of [{ name: 'Mb', size: 1_000_000, base: 2 }, { name: 'kb', size: 1_000, base: 1 }]) {
        const group = positions.map((pos, i) => ({ pos, label: labels[i] })).filter(({ pos }) => (unit.name === 'Mb' ? pos >= 1_000_000 : pos >= 1_000 && pos < 1_000_000));
        if (group.length === 0) continue;
        // The oracle: the fewest decimals D (at least the base) at which every position is a multiple of size / 10^D bases.
        let decimals = unit.base;
        while (group.some(({ pos }) => pos % (unit.size / Math.pow(10, decimals)) !== 0)) decimals += 1;
        for (const { pos, label } of group) {
          assert.strictEqual(label, `${(pos / unit.size).toFixed(decimals)} ${unit.name}`, `round ${round}: ${pos} read ${label}, the oracle says ${decimals} decimals`);
        }
        if (decimals > unit.base) widened++;
      }
    }
    assert.ok(widened > 300, `${widened} rulers needed more decimals than formatBp prints: that outcome must be exercised`);
  });
});
