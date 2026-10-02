// T159: the MIBiG synteny tab ties each KnownClusterBlast pair to a gene of the BGC by locus tag, or says it cannot.
// T164: and draws the reference gene only where the report records its position, to a scale of its own.
// The fixtures here are synthetic and live only in this test: nothing of them is bundled in the app.
import { describe, it } from 'node:test';
import assert from 'node:assert';

import {
  arrowPoints,
  identityLabel,
  referencePosition,
  referenceTicks,
  referenceView,
  referenceX,
  syntenyLadder,
} from '../utils/syntenyPairs.ts';

const gene = (locus_tag, start, end, strand = 1) => ({
  locus_tag,
  start,
  end,
  strand,
  function: 'other',
  is_core: false,
});
const pair = (source_locus, target_locus, identity = 90) => ({ source_locus, target_locus, identity });
// A pair as a report written since T164 holds it: the reference gene's 1-based inclusive position in its reference
// cluster and its strand as 1 / -1.
const located = (source_locus, target_locus, start, end, strand = 1, identity = 90) => ({
  ...pair(source_locus, target_locus, identity),
  target_start: start,
  target_end: end,
  target_strand: strand,
});

const GENES = [gene('G1', 1, 100), gene('G2', 200, 300, -1), gene('G3', 400, 500)];

describe('the pairs of the MIBiG synteny tab (T159)', () => {
  it('ties each pair to the gene whose locus tag is its source_locus, keeping the report order', () => {
    const { placed, unplaced } = syntenyLadder(GENES, [pair('G3', 'R1'), pair('G1', 'R2'), pair('G2', 'R3')]);
    assert.deepStrictEqual(unplaced, []);
    assert.deepStrictEqual(placed.map((p) => [p.order, p.gene.locus_tag, p.pair.target_locus]), [
      [1, 'G3', 'R1'],
      [2, 'G1', 'R2'],
      [3, 'G2', 'R3'],
    ]);
    assert.strictEqual(placed[0].gene, GENES[2], 'the gene itself, with its own coordinates and strand');
  });

  it('never matches a pair whose query gene is not in the BGC to another gene (no idx-th-gene fallback)', () => {
    // Pair 1 sits at index 0 and pair 3 at index 2: the retired `|| bgc.genes[idx]` would have drawn them
    // against G1 and G3.
    const { placed, unplaced } = syntenyLadder(GENES, [pair('NOT_HERE', 'R1', 77), pair('G2', 'R2'), pair('ALSO_NOT', 'R3')]);
    assert.deepStrictEqual(placed.map((p) => p.gene.locus_tag), ['G2']);
    assert.strictEqual(placed[0].order, 2, 'the order is the pair\'s place in the report, not in the drawn list');
    assert.deepStrictEqual(unplaced.map((u) => [u.order, u.pair.source_locus, u.pair.target_locus, u.pair.identity]), [
      [1, 'NOT_HERE', 'R1', 77],
      [3, 'ALSO_NOT', 'R3', 90],
    ]);
  });

  it('draws nothing when no pair names a gene of the BGC, and when the BGC has no genes', () => {
    const none = syntenyLadder(GENES, [pair('X', 'R1'), pair('Y', 'R2')]);
    assert.deepStrictEqual(none.placed, []);
    assert.strictEqual(none.unplaced.length, 2);
    const noGenes = syntenyLadder([], [pair('G1', 'R1')]);
    assert.deepStrictEqual(noGenes.placed, []);
    assert.strictEqual(noGenes.unplaced.length, 1);
  });

  it('keeps every recorded pair exactly once: placed plus unplaced is the report\'s list', () => {
    const pairs = [pair('G1', 'R1'), pair('Z', 'R2'), pair('G1', 'R3'), pair('G3', 'R4'), pair('', 'R5')];
    const { placed, unplaced } = syntenyLadder(GENES, pairs);
    assert.strictEqual(placed.length + unplaced.length, pairs.length);
    assert.deepStrictEqual([...placed, ...unplaced].map((p) => p.order).sort(), [1, 2, 3, 4, 5]);
    // two pairs of one query gene are two rows of the ladder
    assert.deepStrictEqual(placed.filter((p) => p.gene.locus_tag === 'G1').map((p) => p.pair.target_locus), ['R1', 'R3']);
  });

  it('matches the locus tag exactly: not the product, the gene name, another case or a partial tag', () => {
    const named = [{ ...gene('AFUA_1G00010', 1, 9), gene_name: 'pksA', product: 'polyketide synthase' }];
    const { placed, unplaced } = syntenyLadder(named, [pair('pksA', 'R1'), pair('afua_1g00010', 'R2'), pair('AFUA_1G0001', 'R3')]);
    assert.deepStrictEqual(placed, []);
    assert.strictEqual(unplaced.length, 3);
  });

  it('reads a missing, null or empty list as no pairs, and a gene with an empty locus tag as nothing to match', () => {
    for (const none of [undefined, null, []]) {
      assert.deepStrictEqual(syntenyLadder(GENES, none), { placed: [], unplaced: [] });
    }
    const blank = syntenyLadder([gene('', 1, 2)], [pair('', 'R1')]);
    assert.deepStrictEqual(blank.placed, [], 'an empty tag is not a gene to pair with');
    assert.strictEqual(blank.unplaced.length, 1);
  });

  it('prints the identity as a whole percentage, and n/a when the report holds no number', () => {
    assert.strictEqual(identityLabel(99), '99%');
    assert.strictEqual(identityLabel(76.4), '76%');
    assert.strictEqual(identityLabel(undefined), 'n/a');
    assert.strictEqual(identityLabel(null), 'n/a');
    assert.strictEqual(identityLabel(Number.NaN), 'n/a');
  });
});

describe('the recorded position of a reference gene (T164)', () => {
  it('reads a complete 1-based position and strand, and nothing else', () => {
    assert.deepStrictEqual(referencePosition(located('G1', 'R1', 2042, 9433, -1)), { start: 2042, end: 9433, strand: -1 });
    assert.deepStrictEqual(referencePosition(located('G1', 'R1', 1, 1, 1)), { start: 1, end: 1, strand: 1 });
  });

  it('has no position for a pair written before T164 (no field), or with a null, partial or impossible one', () => {
    assert.strictEqual(referencePosition(pair('G1', 'R1')), null, 'an older report');
    const bad = [
      { target_start: null, target_end: null, target_strand: null },
      { target_start: 10, target_end: 20 },
      { target_start: 10, target_end: 20, target_strand: null },
      { target_start: 10, target_end: 20, target_strand: 0 },
      { target_start: 10, target_end: 20, target_strand: '+' },
      { target_start: 0, target_end: 20, target_strand: 1 },
      { target_start: -5, target_end: 20, target_strand: 1 },
      { target_start: 30, target_end: 20, target_strand: 1 },
      { target_start: 10.5, target_end: 20, target_strand: 1 },
      { target_start: '10', target_end: 20, target_strand: 1 },
      { target_start: 10, target_end: Number.NaN, target_strand: 1 },
    ];
    for (const fields of bad) {
      assert.strictEqual(referencePosition({ ...pair('G1', 'R1'), ...fields }), null, JSON.stringify(fields));
    }
  });
});

describe('the reference side is drawn to scale only when every pair has a position (T164)', () => {
  const GENES = [gene('G1', 100, 200), gene('G2', 300, 400, -1), gene('G3', 500, 600)];

  it('draws to scale when every recorded pair has a position, over the span of the drawn genes', () => {
    const pairs = [located('G1', 'R1', 1, 1802, -1), located('G2', 'R2', 2042, 9433, -1), located('G3', 'R3', 9927, 11819, 1)];
    const { placed } = syntenyLadder(GENES, pairs);
    const view = referenceView(pairs, placed);
    assert.strictEqual(view.mode, 'scale');
    assert.deepStrictEqual(view.scale, { lo: 1, hi: 11819, span: 11819 });
    assert.deepStrictEqual([view.recorded, view.positioned], [3, 3]);
  });

  it('keeps the ladder for a report with no position at all (every report written before T164)', () => {
    const pairs = [pair('G1', 'R1'), pair('G2', 'R2')];
    assert.deepStrictEqual(referenceView(pairs, syntenyLadder(GENES, pairs).placed), { mode: 'ladder', recorded: 2, positioned: 0 });
  });

  it('keeps the whole hit as a ladder when only some pairs have a position, never a half-placed figure', () => {
    const pairs = [located('G1', 'R1', 1, 100), pair('G2', 'R2'), located('G3', 'R3', 300, 400)];
    const view = referenceView(pairs, syntenyLadder(GENES, pairs).placed);
    assert.deepStrictEqual(view, { mode: 'ladder', recorded: 3, positioned: 2 });
    // an unplaced pair without a position (its query gene is not in the BGC) also keeps the ladder: the hit is one figure
    const partial = [located('G1', 'R1', 1, 100), pair('NOT_HERE', 'R2')];
    assert.strictEqual(referenceView(partial, syntenyLadder(GENES, partial).placed).mode, 'ladder');
  });

  it('draws nothing to scale with no pair, none drawn, or an empty or missing list', () => {
    assert.strictEqual(referenceView(undefined, []).mode, 'ladder');
    assert.strictEqual(referenceView(null, []).mode, 'ladder');
    assert.strictEqual(referenceView([], []).mode, 'ladder');
    const unknown = [located('NOT_HERE', 'R1', 1, 100)];
    assert.strictEqual(referenceView(unknown, syntenyLadder(GENES, unknown).placed).mode, 'ladder', 'no row to draw');
  });

  it('spans only the drawn genes: the reference gene of an unplaced pair does not stretch the scale', () => {
    const pairs = [located('G1', 'R1', 1000, 1999), located('GONE', 'R2', 90000, 99999), located('G2', 'R3', 3000, 3999)];
    const view = referenceView(pairs, syntenyLadder(GENES, pairs).placed);
    assert.strictEqual(view.mode, 'scale');
    assert.deepStrictEqual(view.scale, { lo: 1000, hi: 3999, span: 3000 });
  });

  it('places a gene by its recorded start and end only: the same gene lands on the same x in every row, and order does not matter', () => {
    const scale = { lo: 1, hi: 1000, span: 1000 };
    assert.deepStrictEqual(referenceX({ start: 1, end: 250 }, scale, 400), { x1: 0, x2: 100 });
    assert.deepStrictEqual(referenceX({ start: 501, end: 1000 }, scale, 400), { x1: 200, x2: 400 });
    assert.deepStrictEqual(referenceX({ start: 251, end: 500 }, scale, 400), { x1: 100, x2: 200 });
    // the helper takes a position, not a pair: a row's number, index or query gene cannot reach it
    assert.strictEqual(referenceX.length, 3);
    const pairs = [located('G3', 'R', 501, 1000), located('G1', 'R', 1, 250)];
    const a = syntenyLadder(GENES, pairs).placed.map(({ pair: p }) => referenceX(referencePosition(p), scale, 400));
    const b = [...pairs].reverse().map((p) => referenceX(referencePosition(p), scale, 400)).reverse();
    assert.deepStrictEqual(a, b);
  });

  it('keeps the lengths in proportion: two genes of equal length have equal width, a gene twice as long is twice as wide', () => {
    const scale = { lo: 1, hi: 12000, span: 12000 };
    const width = (start, end) => {
      const { x1, x2 } = referenceX({ start, end }, scale, 300);
      return x2 - x1;
    };
    assert.strictEqual(width(1, 1000), width(5001, 6000));
    assert.ok(Math.abs(width(1, 2000) - 2 * width(3001, 4000)) < 1e-9);
  });
});

describe('the ruler of the reference lane (T164)', () => {
  it('puts ticks at round positions inside the scale, spaced at least the minimum gap apart', () => {
    const scale = { lo: 1, hi: 23079, span: 23079 };
    const ticks = referenceTicks(scale, 340, 70);
    assert.deepStrictEqual(ticks.map((t) => t.position), [5000, 10000, 15000, 20000]);
    for (const [i, tick] of ticks.entries()) {
      assert.ok(tick.x >= 0 && tick.x <= 340, 'inside the lane');
      if (i > 0) assert.ok(tick.x - ticks[i - 1].x >= 70, 'no two labels closer than the gap');
    }
    assert.strictEqual(ticks[0].x, ((5000 - 1) / 23079) * 340);
  });

  it('adapts to a short span and to a one-gene scale', () => {
    assert.deepStrictEqual(referenceTicks({ lo: 1, hi: 1829, span: 1829 }, 340, 70).map((t) => t.position), [500, 1000, 1500]);
    assert.deepStrictEqual(referenceTicks({ lo: 1, hi: 1, span: 1 }, 340, 70).map((t) => t.position), [1]);
    assert.ok(referenceTicks({ lo: 7, hi: 9_999_999, span: 9_999_993 }, 340, 70).length <= 6);
  });
});

describe('the gene arrow polygon (T164)', () => {
  it('points the head the way the strand says, and draws a plain box for no strand', () => {
    assert.strictEqual(arrowPoints(0, 100, 0, 20, 1, 9), '0,0 91,0 100,10 91,20 0,20');
    assert.strictEqual(arrowPoints(0, 100, 0, 20, -1, 9), '9,0 100,0 100,20 9,20 0,10');
    assert.strictEqual(arrowPoints(0, 100, 0, 20, 0, 9), '0,0 100,0 100,20 0,20');
  });

  it('keeps a short gene an arrow: the head is never more than 60 % of it', () => {
    assert.strictEqual(arrowPoints(10, 15, 0, 20, 1, 9), '10,0 12,0 15,10 12,20 10,20');
  });
});
