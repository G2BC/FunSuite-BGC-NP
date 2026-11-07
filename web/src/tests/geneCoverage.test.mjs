// T638 / T640: `utils/geneCoverage.ts` reads `final_report.gene_coverage` of the final output's JSON (written by `funsuite export` for a Gene Prediction input, data dictionary §16). The
// records are DERIVED from the exporter's own sentences (`final_genes.py` `gene_coverage`: "Gene coverage complete: all N gene(s) Gene Prediction kept have a BGC Annotate summary and a CoreFinder
// label and are in genes.tsv, the GenBank and the GFF3." and "Gene coverage incomplete: of the N gene(s) Gene Prediction kept, ... Missing: <locus tags>."), because the reference tree's final
// JSON was written before T638 and records none (the first case below).
import { describe, it } from 'node:test';
import assert from 'node:assert';

import { coverageShortfall, geneCoverageOf } from '../utils/geneCoverage.ts';

const json = (coverage) => JSON.stringify({ sample_id: 'SSB000756.1', final_report: { files: [], ...(coverage === undefined ? {} : { gene_coverage: coverage }) }, bgcs: [] });
const COMPLETE = {
  method: 'funsuite-heuristic:gene-coverage',
  rule_version: '1',
  step0_kept: 35,
  complete: true,
  status: 'complete',
  summary: 'Gene coverage complete: all 35 gene(s) Gene Prediction kept have a BGC Annotate summary and a CoreFinder label and are in genes.tsv, the GenBank and the GFF3.',
};
const SHORT = {
  ...COMPLETE,
  complete: false,
  status: 'degraded',
  summary: 'Gene coverage incomplete: of the 35 gene(s) Gene Prediction kept, 1 is in genes.tsv. Missing: SSB000756.1_g00010, SSB000756.1_g00020.',
};

describe('the gene coverage of the final output is read from its JSON, and a shortfall is one degraded line (T638, T640)', () => {
  it('reads a complete check and says nothing more than the count line does', () => {
    const view = geneCoverageOf(json(COMPLETE));
    assert.deepStrictEqual(view, { status: 'complete', summary: COMPLETE.summary });
    assert.strictEqual(coverageShortfall(view), null);
  });

  it('words a shortfall as the exporter\'s own sentence, one line, after "Final output:"', () => {
    const view = geneCoverageOf(json(SHORT));
    assert.strictEqual(view.status, 'degraded');
    assert.strictEqual(coverageShortfall(view), `Final output: ${SHORT.summary}`);
  });

  it('is not recorded, never inferred, for a final JSON written before T638, a genome, a file that is not JSON or a record that is not one', () => {
    assert.strictEqual(geneCoverageOf(json(undefined)), null);
    assert.strictEqual(geneCoverageOf('not json'), null);
    assert.strictEqual(geneCoverageOf('[]'), null);
    assert.strictEqual(geneCoverageOf(json({ ...COMPLETE, status: 'fine' })), null);
    assert.strictEqual(geneCoverageOf(json({ ...COMPLETE, summary: '  ' })), null);
    assert.strictEqual(geneCoverageOf(json({ status: 'complete' })), null);
    assert.strictEqual(coverageShortfall(null), null);
  });

  it('keeps a failed status as recorded (the user decided a shortfall is degraded, but the file is the record)', () => {
    assert.strictEqual(geneCoverageOf(json({ ...SHORT, status: 'failed' })).status, 'failed');
    assert.ok(coverageShortfall(geneCoverageOf(json({ ...SHORT, status: 'failed' }))).startsWith('Final output: '));
  });
});
