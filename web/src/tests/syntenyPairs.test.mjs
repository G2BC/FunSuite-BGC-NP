// T159: the MIBiG synteny tab ties each KnownClusterBlast pair to a gene of the BGC by locus tag, or says it cannot.
// The fixtures here are synthetic and live only in this test: nothing of them is bundled in the app.
import { describe, it } from 'node:test';
import assert from 'node:assert';

import { identityLabel, syntenyLadder } from '../utils/syntenyPairs.ts';

const gene = (locus_tag, start, end, strand = 1) => ({
  locus_tag,
  start,
  end,
  strand,
  function: 'other',
  is_core: false,
});
const pair = (source_locus, target_locus, identity = 90) => ({ source_locus, target_locus, identity });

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
