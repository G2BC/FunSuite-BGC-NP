import { describe, it } from 'node:test';
import assert from 'node:assert';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

import * as record from '../utils/annotationRecord.ts';
import { boundaryProvenance, boundarySentence } from '../utils/boundaryProvenance.ts';
import { readsStepZeroOutput } from '../utils/genePrediction.ts';

// T614: with Gene Prediction BGC Annotate annotates every protein Gene Prediction kept, the genes of the BGCs and the genes no BGC lists. `utils/annotationRecord.ts` `outsideBgcGenes`
// is the one reader of the second kind of gene (`genes_outside_bgcs`): this file checks its states, the scope the gene table reads and the words, against records whose gene summaries are
// REAL summaries of the Af293 tree of `annotationRecord.records.json` (re-labelled with no BGC, as the producer writes them for such a gene). CoreFinder reads the cluster GenBank of a BGC a
// detector called and never a whole sequence (T823): a gene outside every BGC has no CoreFinder label, and a CoreFinder tool prediction is a BGC's own, with no scope of its own.

const here = path.dirname(fileURLToPath(import.meta.url));
const webDir = path.resolve(here, '..', '..');
const repoRoot = path.resolve(webDir, '..');
const FIXTURE = JSON.parse(fs.readFileSync(path.join(here, 'annotationRecord.records.json'), 'utf-8'));
const clone = (value) => JSON.parse(JSON.stringify(value));

/** Real gene summaries of the fixture, as the producer writes the summary of a gene no BGC lists (`bgc_ids` `[]`), on genes that sit outside every BGC. */
function outsideGenes(count = 3) {
  const pool = FIXTURE.bgcs.flatMap((bgc) => bgc.genes).filter((gene) => gene.annotation && gene.annotation.tools_run.length > 0);
  assert.ok(pool.length >= count, 'the fixture holds annotated genes');
  return pool.slice(0, count).map((gene, index) => ({
    ...clone(gene),
    locus_tag: `SSB_g${String(index + 1).padStart(5, '0')}0`,
    scaffold: 'SSB000352.1',
    start: 1000 * (index + 1),
    end: 1000 * (index + 1) + 600,
    strand: index % 2 === 0 ? 1 : -1,
    annotations: {},
    annotation: { ...clone(gene.annotation), locus_tag: `SSB_g${String(index + 1).padStart(5, '0')}0`, bgc_ids: [] },
  }));
}

describe('The genes no BGC lists are read in one place (T614)', () => {
  it('says nothing for a dataset whose input did not come from Gene Prediction, and "not recorded" for a Gene Prediction one that predates the record', () => {
    assert.deepStrictEqual(record.outsideBgcGenes({ metadata: {} }, false), { state: 'not_applicable' });
    assert.deepStrictEqual(record.outsideBgcGenes({ genes_outside_bgcs: null, metadata: {} }, false), { state: 'not_applicable' });
    const view = record.outsideBgcGenes({ metadata: { input_from_step: 'gene_prediction' } }, true);
    assert.strictEqual(view.state, 'not_recorded');
    assert.strictEqual(view.note, record.OUTSIDE_GENES_NOT_RECORDED);
    assert.match(view.note, /funsuite bgc-mining --from-gene-prediction/);
    assert.strictEqual(readsStepZeroOutput({ metadata: { input_from_step: 'gene_prediction' } }), true);
    assert.strictEqual(readsStepZeroOutput({ metadata: { input_from_step: 'other' } }), false);
    assert.strictEqual(readsStepZeroOutput({}), false);
    assert.strictEqual(readsStepZeroOutput(null), false);
  });

  it('tells "every gene is in a BGC" from "not recorded"', () => {
    const view = record.outsideBgcGenes({ genes_outside_bgcs: [], metadata: { input_from_step: 'gene_prediction' } }, true);
    assert.strictEqual(view.state, 'none');
    assert.strictEqual(view.note, record.OUTSIDE_GENES_NONE);
  });

  it('gives the genes as the scope the gene table reads: summaries listed, the annotators that searched them, and the reserved key of the rows request', () => {
    const genes = outsideGenes(3);
    genes[2].annotation = null; // a gene with no summary of its own
    const view = record.outsideBgcGenes({ genes_outside_bgcs: genes, metadata: { input_from_step: 'gene_prediction' } }, true);
    assert.strictEqual(view.state, 'genes');
    assert.strictEqual(view.count, 3);
    assert.strictEqual(view.scope.consolidated_id, record.OUTSIDE_BGCS_ID);
    assert.deepStrictEqual(view.scope.annotation.locus_tags, [genes[0].locus_tag, genes[1].locus_tag]);
    const searched = new Set([...genes[0].annotation.tools_run, ...genes[1].annotation.tools_run]);
    assert.deepStrictEqual(view.scope.annotation.tools_run, [...searched].sort());
    // the table's own helpers read the scope like a BGC: a summarised gene is annotated, one without a summary says so
    const first = record.geneAnnotation(view.scope.genes[0], view.scope);
    assert.strictEqual(first.state, 'annotated');
    assert.strictEqual(first.gene.locusTag, genes[0].locus_tag);
    assert.strictEqual(record.geneAnnotation(view.scope.genes[2], view.scope).state, 'not_in_summary');
    const columns = record.geneColumns(view.scope);
    // T629: the table has no Flags column (the flags are in the gene's drawer)
    assert.ok(['proteinClass', 'integrity', 'localization', 'secretion'].every((name) => name in columns));
    assert.ok(!('flags' in columns), 'no Flags column');
  });

  it('a scope no annotator searched is the "no annotator" state of a BGC, not a finding', () => {
    const genes = outsideGenes(1);
    genes[0].annotation.tools_run = [];
    const view = record.outsideBgcGenes({ genes_outside_bgcs: genes, metadata: { input_from_step: 'gene_prediction' } }, true);
    assert.strictEqual(view.state, 'genes');
    assert.strictEqual(record.geneAnnotation(view.scope.genes[0], view.scope).state, 'no_annotator');
  });

  it('reads CoreFinder\'s label of a gene from its annotations, and nothing when it labelled none', () => {
    assert.strictEqual(record.geneCorefinderLabel({ annotations: { corefinder_function: 'biosynthetic' } }), 'biosynthetic');
    assert.strictEqual(record.geneCorefinderLabel({ annotations: { corefinder_function: 'other' } }), 'other');
    assert.strictEqual(record.geneCorefinderLabel(outsideGenes(1)[0]), null, 'a gene outside every BGC has no label: CoreFinder reads the cluster GenBank of a BGC a detector called');
    assert.strictEqual(record.geneCorefinderLabel({ annotations: {} }), null);
    assert.strictEqual(record.geneCorefinderLabel({}), null);
  });
});

describe("CoreFinder's answer for a BGC is the BGC's own prediction (T823)", () => {
  it('words a CoreFinder tool prediction like any other: its own span, whatever scope a report written before T823 records on it', () => {
    for (const metadata of [{}, { scope: 'cluster' }, { scope: 'whole_sequence' }, { scope: 'window', windows: [1, 2] }]) {
      const own = boundaryProvenance({ method: 'upstream:bgc-finder@873bd128', metadata });
      assert.deepStrictEqual(own, { kind: 'tool_span', method: 'upstream:bgc-finder@873bd128', note: null });
      assert.strictEqual(boundarySentence(own, 'CoreFinder'), "CoreFinder's own predicted span (upstream:bgc-finder@873bd128)");
    }
    // a delimited or anchor-only span is told as before
    assert.strictEqual(boundaryProvenance({ metadata: { boundary_method: 'not_computed' } }).kind, 'not_computed');
    assert.strictEqual(boundaryProvenance({ metadata: { boundary_method: 'upstream:cassis@aacb854' } }).kind, 'delimited');
  });

  it('draws the consensus matrix with no scope word and no line about a class kept as evidence', () => {
    const matrix = fs.readFileSync(path.join(webDir, 'src', 'components', 'inspector', 'ToolConsensusMatrix.tsx'), 'utf-8');
    assert.doesNotMatch(matrix, /BOUNDARY_SCOPE_WORDS|classKeptAsEvidence|class-kept-as-evidence/);
    const track = fs.readFileSync(path.join(webDir, 'src', 'components', 'visualizer', 'GenomicTrackCanvas.tsx'), 'utf-8');
    assert.doesNotMatch(track, /classKeptAsEvidence/);
  });
});

describe('The words and keys the page and the server share (T614)', () => {
  it('asks the server for the genes no BGC lists with the key the server reserves', () => {
    const models = fs.readFileSync(path.join(repoRoot, 'src', 'funsuite_bgc_np', 'consolidation', 'models.py'), 'utf-8');
    assert.match(models, new RegExp(`^OUTSIDE_BGCS_KEY = "${record.OUTSIDE_BGCS_ID}"$`, 'm'));
  });

  it('has no launcher note that CoreFinder always runs with Gene Prediction: it is switched as for a genome (T823)', () => {
    const launcher = fs.readFileSync(path.join(webDir, 'src', 'utils', 'genePredictionLauncher.ts'), 'utf-8');
    assert.doesNotMatch(launcher, /COREFINDER_WITH_STEP_0_NOTE|Always on with Gene Prediction/);
  });

  it('keeps the reserved key out of the id space of a BGC', () => {
    // a consolidated id is `BGC_<number>[<letter>]_<scaffold>`; the key cannot be one
    assert.ok(!/^BGC_/.test(record.OUTSIDE_BGCS_ID));
  });
});
