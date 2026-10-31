// T159: the MIBiG synteny tab ties each KnownClusterBlast pair to a gene of the BGC by locus tag, or says it cannot.
// T164: and draws the reference gene only where the report records its position, to a scale of its own.
// T599: and reads the pairs of FunBGCs entries (the one pair schema, with a position basis), their collinearity and the words under the figure.
// The fixtures here are synthetic and live only in this test: nothing of them is bundled in the app.
import { describe, it } from 'node:test';
import assert from 'node:assert';

import {
  COLLINEARITY_NOT_RECORDED,
  CURATED_PAIR_SCHEMA,
  POSITION_BASIS_WORDS,
  arrowPoints,
  collinearityView,
  curatedPairs,
  identityLabel,
  isOrderOnlyBasis,
  mibigPairs,
  noPairsWords,
  pickReference,
  referenceBoxLabel,
  referenceDescription,
  referenceLabel,
  referencePosition,
  referenceTicks,
  referenceView,
  referenceX,
  sharedPositionBasis,
  syntenyCaption,
  syntenyExportSubtitle,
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
    assert.deepStrictEqual(referenceView(pairs, syntenyLadder(GENES, pairs).placed), { mode: 'ladder', recorded: 2, positioned: 0, basis: null });
  });

  it('keeps the whole hit as a ladder when only some pairs have a position, never a half-placed figure', () => {
    const pairs = [located('G1', 'R1', 1, 100), pair('G2', 'R2'), located('G3', 'R3', 300, 400)];
    const view = referenceView(pairs, syntenyLadder(GENES, pairs).placed);
    assert.deepStrictEqual(view, { mode: 'ladder', recorded: 3, positioned: 2, basis: null });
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

// ---------------------------------------------------------------------------------------------------------------------
// T599: one pair schema for MIBiG and FunBGCs
// ---------------------------------------------------------------------------------------------------------------------

// A pair of a FunBGCs row (`funsuite-curated-synteny-pair/1`), the shape `CuratedSyntenyPair.model_dump()` writes: the curated symbol and name, the place in the entry's own GenBank record.
const funbgcsPair = (source_locus, order, start, end, strand, extra = {}) => ({
  source_locus,
  target_locus: `XP_${order}.1`,
  target_name: `curated protein ${order}`,
  identity: 97.5,
  target_start: start,
  target_end: end,
  target_strand: strand,
  position_basis: start === null ? 'proteins_csv_order' : 'genbank',
  target_order: order,
  target_gene: `gli${order}`,
  target_id: `PROT00000${order}`,
  target_ncbi_protein_id: `XP_${order}.1`,
  query_index: order,
  q_coverage: 99,
  t_coverage: 98,
  bitscore: 500,
  ...extra,
});
const GENES5 = ['A', 'B', 'C', 'D', 'E'].map((tag, i) => gene(tag, i * 1000 + 1, i * 1000 + 900));

describe('a KnownClusterBlast pair is read as a pair of the one schema (T599)', () => {
  it('adds the position basis `kcb_data` to a copy and leaves the stored pair as it was', () => {
    const stored = [located('G1', 'R1', 1, 1802, -1, 99), pair('G2', 'R2')];
    const before = JSON.stringify(stored);
    const view = mibigPairs({ synteny_genes: stored });
    assert.strictEqual(JSON.stringify(stored), before, 'the report\'s pairs are not changed');
    assert.deepStrictEqual(view.map((p) => p.position_basis), ['kcb_data', 'kcb_data']);
    assert.deepStrictEqual([view[0].source_locus, view[0].target_locus, view[0].identity, view[0].target_start, view[0].target_end, view[0].target_strand], ['G1', 'R1', 99, 1, 1802, -1]);
    assert.notStrictEqual(view[0], stored[0], 'a new object');
    assert.deepStrictEqual(mibigPairs(null), []);
    assert.deepStrictEqual(mibigPairs({}), []);
  });

  it('draws a MIBiG hit and a FunBGCs entry with the same reader: the same positions give the same scale', () => {
    const kcb = mibigPairs({ synteny_genes: [located('A', 'R1', 100, 400, 1), located('B', 'R2', 600, 900, -1)] });
    const funbgcs = [funbgcsPair('A', 1, 100, 400, 1), funbgcsPair('B', 2, 600, 900, -1)];
    const a = referenceView(kcb, syntenyLadder(GENES5, kcb).placed);
    const b = referenceView(funbgcs, syntenyLadder(GENES5, funbgcs).placed);
    assert.deepStrictEqual([a.mode, b.mode], ['scale', 'scale']);
    assert.deepStrictEqual(a.scale, b.scale);
    assert.deepStrictEqual([a.basis, b.basis], ['kcb_data', 'genbank']);
  });
});

describe('the pairs of a FunBGCs row (T599)', () => {
  it('reads every field of a pair of the schema and nothing else', () => {
    const raw = [funbgcsPair('A', 1, 101, 500, 1), funbgcsPair('C', 3, 900, 1500, -1)];
    const view = curatedPairs(CURATED_PAIR_SCHEMA, raw);
    assert.strictEqual(view.state, 'pairs');
    assert.strictEqual(view.skipped, 0);
    assert.deepStrictEqual(view.pairs.map((p) => [p.source_locus, p.target_locus, p.target_gene, p.target_order, p.target_start, p.target_end, p.target_strand, p.position_basis, p.query_index]), [
      ['A', 'XP_1.1', 'gli1', 1, 101, 500, 1, 'genbank', 1],
      ['C', 'XP_3.1', 'gli3', 3, 900, 1500, -1, 'genbank', 3],
    ]);
    assert.strictEqual(view.pairs[0].target_name, 'curated protein 1');
    assert.strictEqual(view.pairs[0].target_id, 'PROT000001');
  });

  it('draws a FunBGCs entry with a GenBank record to scale, the reference genes at their recorded places', () => {
    const view = curatedPairs(CURATED_PAIR_SCHEMA, [funbgcsPair('A', 1, 1, 400, 1), funbgcsPair('B', 2, 601, 1000, 1), funbgcsPair('C', 3, 1201, 2000, -1)]);
    const reference = referenceView(view.pairs, syntenyLadder(GENES5, view.pairs).placed);
    assert.strictEqual(reference.mode, 'scale');
    assert.deepStrictEqual(reference.scale, { lo: 1, hi: 2000, span: 2000 });
  });

  it('keeps the ladder, never a position, for an entry with no GenBank record (gene order only)', () => {
    const raw = [funbgcsPair('A', 5, null, null, null), funbgcsPair('B', 6, null, null, null), funbgcsPair('C', 8, null, null, null)];
    const view = curatedPairs(CURATED_PAIR_SCHEMA, raw);
    assert.strictEqual(view.state, 'pairs');
    assert.ok(view.pairs.every((p) => referencePosition(p) === null), 'no position is derived from the order');
    const reference = referenceView(view.pairs, syntenyLadder(GENES5, view.pairs).placed);
    assert.deepStrictEqual(reference, { mode: 'ladder', recorded: 3, positioned: 0, basis: 'proteins_csv_order' });
    assert.deepStrictEqual(view.pairs.map(referenceBoxLabel), ['5. gli5', '6. gli6', '8. gli8'], 'the box says the order it rests on');
  });

  it('refuses a shape it does not know, and says which', () => {
    const draft = curatedPairs('funsuite-curated-synteny-pair/0-t598-draft', [{ locus_tag: 'A', reference: 'PROT1' }]);
    assert.deepStrictEqual(draft, { state: 'unknown_schema', schema: 'funsuite-curated-synteny-pair/0-t598-draft' });
    assert.deepStrictEqual(curatedPairs(undefined, []), { state: 'unknown_schema', schema: 'not recorded' });
    assert.match(noPairsWords(draft, 'FBGC00058'), /0-t598-draft.*it reads funsuite-curated-synteny-pair\/1/);
  });

  it('reads no pair out of a recorded entry that is not one, and counts it', () => {
    const view = curatedPairs(CURATED_PAIR_SCHEMA, [funbgcsPair('A', 1, 1, 100, 1), null, 7, { source_locus: 'B' }, { target_locus: 'x' }, { source_locus: '', target_locus: 'y' }]);
    assert.strictEqual(view.state, 'pairs');
    assert.strictEqual(view.pairs.length, 1);
    assert.strictEqual(view.skipped, 5);
    assert.deepStrictEqual(curatedPairs(CURATED_PAIR_SCHEMA, []), { state: 'none' });
    assert.deepStrictEqual(curatedPairs(CURATED_PAIR_SCHEMA, 'not a list'), { state: 'none' });
    assert.match(noPairsWords({ state: 'none' }, 'FBGC00058'), /holds no gene pairs for FBGC00058/);
  });

  it('never defaults a field that is not what the schema says: a bad number, strand or basis is null', () => {
    const [p] = curatedPairs(CURATED_PAIR_SCHEMA, [
      { source_locus: 'A', target_locus: 'x', identity: 140, target_start: 0, target_end: 2.5, target_strand: 0, position_basis: 'somewhere', target_order: -1, query_index: 'a' },
    ]).pairs;
    assert.deepStrictEqual([p.identity, p.target_start, p.target_end, p.target_strand, p.position_basis, p.target_order, p.query_index], [null, null, null, null, null, null, null]);
    assert.strictEqual(referencePosition(p), null);
  });

  it('names the reference gene by its curated symbol, else its curated name, else its locus tag', () => {
    const base = { source_locus: 'A', target_locus: 'AAW03310.1' };
    assert.strictEqual(referenceLabel(base), 'AAW03310.1', 'a KnownClusterBlast pair has only the locus tag');
    assert.strictEqual(referenceLabel({ ...base, target_name: 'NRPS GliP' }), 'NRPS GliP');
    assert.strictEqual(referenceLabel({ ...base, target_name: 'NRPS GliP', target_gene: 'gliP' }), 'gliP');
    assert.strictEqual(referenceBoxLabel({ ...base, target_gene: 'gliP', target_order: 4, position_basis: 'genbank' }), 'gliP', 'the order is shown only where it is all there is');
    assert.strictEqual(referenceDescription({ ...base, target_gene: 'gliP', target_name: 'NRPS GliP', target_id: 'PROT000123' }), 'gliP, NRPS GliP (AAW03310.1, PROT000123)');
    assert.strictEqual(referenceDescription(base), 'AAW03310.1');
    assert.strictEqual(referenceDescription({ ...base, target_name: 'gliP', target_gene: 'gliP' }), 'gliP (AAW03310.1)', 'a name equal to the symbol is said once');
  });

  it('names the basis the pairs share, and none when they mix', () => {
    assert.strictEqual(sharedPositionBasis([funbgcsPair('A', 1, 1, 9, 1), funbgcsPair('B', 2, 20, 29, 1)]), 'genbank');
    assert.strictEqual(sharedPositionBasis([funbgcsPair('A', 1, 1, 9, 1), funbgcsPair('B', 2, null, null, null)]), null);
    assert.strictEqual(sharedPositionBasis([]), null);
    assert.strictEqual(sharedPositionBasis([pair('A', 'x')]), null, 'a pair that names no basis names none');
    assert.deepStrictEqual(Object.keys(POSITION_BASIS_WORDS).sort(), ['genbank', 'kcb_data', 'mibig_protein_order', 'proteins_csv_order']);
  });
});

describe('the collinearity of a match, in the record\'s words (T599)', () => {
  const record = (extra = {}) => ({
    method: 'funsuite-heuristic:curated-collinearity',
    rule_version: '1',
    min_pairs: 3,
    pairs: 12,
    pairs_positioned: 12,
    reference_order_basis: 'target_start',
    kendall_tau: -1,
    kendall_tau_abs: 1,
    reference_direction: 'reverse',
    inversions: 0,
    collinear_blocks: 1,
    largest_block_pairs: 12,
    block_sizes: [12],
    query_extra_genes: 0,
    query_span_genes: 12,
    reason: null,
    ...extra,
  });

  it('words the gliotoxin cluster of NC_007199.1: |tau| 1.00, the reference the other way round, one block of 12, no inversion, no extra gene', () => {
    const state = collinearityView(record());
    assert.strictEqual(state.state, 'recorded');
    assert.strictEqual(
      state.view.summary,
      '|τ| 1.00 (the whole reference lies the other way round) · 1 collinear block of 12 pairs · 0 inversions · 0 BGC genes inside the matched span with no pair',
    );
    assert.strictEqual(state.view.methodWords, 'FunSuite heuristic: curated collinearity');
    assert.deepStrictEqual([state.view.absTau, state.view.tau, state.view.reversed, state.view.largestBlock], [1, -1, true, 12]);
  });

  it('words scattered hits with several blocks and singular nouns', () => {
    const state = collinearityView(record({ kendall_tau: 0.2, kendall_tau_abs: 0.2, reference_direction: 'same', inversions: 1, collinear_blocks: 3, block_sizes: [2, 2, 1], query_extra_genes: 1 }));
    assert.strictEqual(state.view.summary, '|τ| 0.20 · 3 collinear blocks (2, 2, 1 pairs) · 1 inversion · 1 BGC gene inside the matched span with no pair');
    assert.strictEqual(state.view.reversed, false);
  });

  it('says the order was not measured, with the record\'s reason, and still gives the genes with no pair', () => {
    const reason = '2 of the 2 pairs have a place in the BGC and a place in the reference; the order metrics need at least 3';
    const state = collinearityView(record({ pairs: 2, pairs_positioned: 2, kendall_tau: null, kendall_tau_abs: null, reference_direction: null, inversions: null, collinear_blocks: null, largest_block_pairs: null, block_sizes: null, reason, query_extra_genes: 0 }));
    assert.strictEqual(state.state, 'recorded');
    assert.strictEqual(state.view.absTau, null);
    assert.strictEqual(state.view.summary, `order not measured: ${reason} · 0 BGC genes inside the matched span with no pair`);
    const noExtra = collinearityView(record({ kendall_tau: null, kendall_tau_abs: null, reason: null, query_extra_genes: null }));
    assert.strictEqual(noExtra.view.summary, 'order not measured');
  });

  it('is not recorded when the report holds none, or holds something that is not the record', () => {
    for (const raw of [undefined, null, 'x', 3, [], {}, { pairs: 'a', pairs_positioned: 1 }, { pairs: 1 }]) {
      assert.deepStrictEqual(collinearityView(raw), { state: 'not_recorded', note: COLLINEARITY_NOT_RECORDED }, JSON.stringify(raw));
    }
    assert.match(COLLINEARITY_NOT_RECORDED, /records no collinearity for this match/);
  });

  it('prints a rule it does not know as recorded and a bad number as none', () => {
    const state = collinearityView(record({ method: 'upstream:somebody@1', kendall_tau_abs: 'high', block_sizes: ['a'], inversions: -1 }));
    assert.strictEqual(state.view.methodWords, 'upstream:somebody@1');
    assert.strictEqual(state.view.absTau, null);
    assert.strictEqual(state.view.blockSizes, null);
    assert.strictEqual(state.view.inversions, null);
  });
});

describe('the words under the figure say which frame the positions are in (T599)', () => {
  const input = (extra) => ({ reference: 'mibig', mode: 'scale', basis: 'kcb_data', totalPairs: 12, positioned: 12, recorded: 12, ...extra });

  it('keeps T164\'s words for a KnownClusterBlast hit', () => {
    const scale = syntenyCaption(input());
    assert.match(scale, /^12 KnownClusterBlast gene pairs, listed in scoring order \(the numbers\)\./);
    assert.match(scale, /in bases of the reference cluster itself \(counted from its first gene; not coordinates of the MIBiG record\)/);
    assert.match(scale, /on a scale of their own: only the reference genes that matched a query gene are drawn, not the rest of the reference cluster/);
    assert.match(scale, /a different scale, so distances cannot be compared between the two sides/);
    assert.match(syntenyCaption(input({ mode: 'ladder', positioned: 0 })), /listed in scoring order \(the numbers\) and not to scale: reference positions are not recorded\./);
    assert.match(syntenyCaption(input({ mode: 'ladder', positioned: 2, recorded: 3, totalPairs: 3 })), /reference positions are recorded for only 2 of the 3 pairs, so no reference gene is placed/);
    assert.match(syntenyCaption(input({ totalPairs: 1 })), /^1 KnownClusterBlast gene pair,/);
  });

  it('says a FunBGCs entry with a record is in the entry\'s own GenBank record, on a scale of its own', () => {
    const text = syntenyCaption(input({ reference: 'funbgcs', basis: 'genbank' }));
    assert.match(text, /^12 FunBGCs gene pairs, listed in the order of this BGC's genes \(the numbers\)\./);
    assert.match(text, /in bases of the entry's own GenBank record in FunBGCs \(1-based; the record of the entry, not a genome\), on a scale of their own/);
    assert.match(text, /not the rest of the entry/);
    assert.doesNotMatch(text, /MIBiG|KnownClusterBlast/);
  });

  it('says "gene order only" for an entry with no GenBank record, and draws nothing to scale', () => {
    const text = syntenyCaption(input({ reference: 'funbgcs', mode: 'ladder', basis: 'proteins_csv_order', positioned: 0, totalPairs: 3, recorded: 3 }));
    assert.match(text, /gene order only: this FunBGCs entry has no GenBank record, so its genes have an order in the entry and no position, and nothing is drawn to scale/);
    assert.match(text, /The number before each reference gene is its place in the entry/);
    assert.doesNotMatch(text, /scoring order|MIBiG|reference positions are not recorded/);
    assert.match(POSITION_BASIS_WORDS.proteins_csv_order.short, /^gene order only$/);
  });

  it('says why a FunBGCs ladder is one when the basis is a record with some positions missing', () => {
    assert.match(syntenyCaption(input({ reference: 'funbgcs', mode: 'ladder', basis: null, positioned: 1, recorded: 3, totalPairs: 3 })), /recorded for only 1 of the 3 pairs, so no reference gene is placed/);
  });

  it('words the export\'s subtitle by what is drawn', () => {
    assert.strictEqual(syntenyExportSubtitle('mibig', 'scale', 'kcb_data', 'KnownClusterBlast similarity: 100%'), 'KnownClusterBlast similarity: 100% • reference genes at recorded positions, own scale, matched genes only; query scale differs');
    assert.strictEqual(syntenyExportSubtitle('mibig', 'ladder', null, 'KnownClusterBlast similarity: 100%'), 'KnownClusterBlast similarity: 100% • reference positions not recorded: pairs in KnownClusterBlast scoring order, not to scale');
    assert.match(syntenyExportSubtitle('funbgcs', 'ladder', 'proteins_csv_order', 'One-to-one similarity: 50%'), /gene order only: this entry has no GenBank record, pairs in the order of the BGC's genes, not to scale/);
    assert.match(syntenyExportSubtitle('funbgcs', 'ladder', null, 'x'), /pairs in the order of the BGC's genes, not to scale/);
    assert.match(syntenyExportSubtitle('funbgcs', 'scale', 'genbank', 'x'), /own scale, matched genes only; query scale differs/);
  });
});

describe('which reference the figure draws (T599)', () => {
  it('follows the person\'s choice where the report holds that reference, else the MIBiG hit, else the FunBGCs entry', () => {
    assert.strictEqual(pickReference(null, true, true), 'mibig');
    assert.strictEqual(pickReference('funbgcs', true, true), 'funbgcs');
    assert.strictEqual(pickReference('mibig', true, true), 'mibig');
    assert.strictEqual(pickReference(null, false, true), 'funbgcs');
    assert.strictEqual(pickReference(null, true, false), 'mibig');
    assert.strictEqual(pickReference(null, false, false), null);
  });

  it('does not follow a choice for a reference the report does not hold', () => {
    assert.strictEqual(pickReference('funbgcs', true, false), 'mibig');
    assert.strictEqual(pickReference('mibig', false, true), 'funbgcs');
    assert.strictEqual(pickReference('funbgcs', false, false), null);
  });
});

describe('the MIBiG entry as a reference (T615)', () => {
  const order = (tag, n) => ({ source_locus: tag, target_locus: `P${n}`, target_name: null, identity: 50, target_start: null, target_end: null, target_strand: null, position_basis: 'mibig_protein_order', target_order: n, target_gene: `g${n}` });
  it('has an order and no position: the order is a label on the box and nothing is placed', () => {
    assert.strictEqual(isOrderOnlyBasis('mibig_protein_order'), true);
    assert.strictEqual(isOrderOnlyBasis('proteins_csv_order'), true);
    assert.strictEqual(isOrderOnlyBasis('genbank'), false);
    assert.strictEqual(isOrderOnlyBasis(null), false);
    assert.strictEqual(referenceBoxLabel(order('a', 3)), '3. g3');
    assert.strictEqual(referencePosition(order('a', 3)), null);
    assert.strictEqual(sharedPositionBasis([order('a', 1), order('b', 2)]), 'mibig_protein_order');
  });
  it('is picked by choice, and after the KnownClusterBlast hit by default, before FunBGCs', () => {
    assert.strictEqual(pickReference('mibig_entry', true, true, true), 'mibig_entry');
    assert.strictEqual(pickReference('mibig_entry', true, true, false), 'mibig', 'a choice for a reference the report does not hold is not followed');
    assert.strictEqual(pickReference(null, false, true, true), 'mibig_entry');
    assert.strictEqual(pickReference(null, false, true), 'funbgcs');
    assert.strictEqual(pickReference(null, false, false, false), null);
  });
  it('says gene order only in the caption and the export subtitle, and never to scale', () => {
    const caption = syntenyCaption({ reference: 'mibig_entry', mode: 'ladder', basis: 'mibig_protein_order', totalPairs: 2, positioned: 0, recorded: 2 });
    assert.match(caption, /^2 MIBiG entry gene pairs, listed in the order of this BGC's genes \(the numbers\), gene order only: the curated MIBiG table holds no gene position/);
    assert.match(syntenyExportSubtitle('mibig_entry', 'ladder', 'mibig_protein_order', 'x'), /gene order only: the curated MIBiG table holds no gene position/);
    assert.match(syntenyCaption({ reference: 'mibig_entry', mode: 'ladder', basis: null, totalPairs: 1, positioned: 0, recorded: 1 }), /order of the entry's genes is not recorded/);
  });
  it('T625: the real pairs of BGC_007a to BGC0003307 (KnownClusterBlast 5.0rc1 positions, kcb_data) are drawn to scale, in the entry\'s cluster frame', () => {
    // three of the 12 real pairs written by `funsuite bgc-annotate` on NC_007199.1 once the curated table holds the entry's positions (the entry lists them in the reverse of cluster order)
    const raw = [
      { source_locus: 'g19', target_locus: 'AAW03310.1', target_id: 'BGC0003307:AAW03310.1', target_gene: 'GliZ', identity: 100, position_basis: 'kcb_data', target_start: 25058, target_end: 26470, target_strand: -1, target_order: 12, query_index: 19 },
      { source_locus: 'g20', target_locus: 'AAW03309.1', target_id: 'BGC0003307:AAW03309.1', target_gene: 'GliI', identity: 99, position_basis: 'kcb_data', target_start: 22911, target_end: 24338, target_strand: 1, target_order: 11, query_index: 20 },
      { source_locus: 'g21', target_locus: 'AAW03308.1', target_id: 'BGC0003307:AAW03308.1', target_gene: 'GliJ', identity: 98, position_basis: 'kcb_data', target_start: 21248, target_end: 22568, target_strand: -1, target_order: 10, query_index: 21 },
    ];
    const view = curatedPairs(CURATED_PAIR_SCHEMA, raw);
    assert.strictEqual(view.state, 'pairs');
    const genes = raw.map((p, i) => ({ locus_tag: p.source_locus, start: 1000 * (i + 1), end: 1000 * (i + 1) + 900, strand: 1 }));
    const reference = referenceView(view.pairs, syntenyLadder(genes, view.pairs).placed);
    assert.strictEqual(reference.mode, 'scale');
    assert.deepStrictEqual([reference.scale.lo, reference.scale.hi, reference.basis], [21248, 26470, 'kcb_data']);
    assert.match(syntenyCaption({ reference: 'mibig_entry', mode: 'scale', basis: 'kcb_data', totalPairs: 3, positioned: 3, recorded: 3 }), /in bases of the reference cluster itself \(counted from the start of its locus in the KnownClusterBlast data of MIBiG 5\.0rc1, a pre-release; not coordinates of the MIBiG record\)/);
  });
  it('names an older pair shape as one with no schema', () => {
    assert.match(noPairsWords({ state: 'unknown_schema', schema: 'not recorded' }, 'BGC1'), /an older shape that names no schema/);
  });
});
