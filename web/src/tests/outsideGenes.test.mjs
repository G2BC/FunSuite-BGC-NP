import { describe, it } from 'node:test';
import assert from 'node:assert';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

import * as record from '../utils/annotationRecord.ts';
import { BOUNDARY_SCOPE_WORDS, COREFINDER_WHOLE_SEQUENCE_SCOPE, COREFINDER_WINDOW_SCOPE, OWN_SPAN_WORDS, boundaryProvenance, boundarySentence, classKeptAsEvidence } from '../utils/boundaryProvenance.ts';
import { COREFINDER_WITH_STEP_0_NOTE } from '../utils/genePredictionLauncher.ts';
import { readsStepZeroOutput } from '../utils/genePrediction.ts';

// T614: with Gene Prediction BGC Annotate annotates every protein Gene Prediction kept, the genes of the BGCs and the genes no BGC lists, and CoreFinder always runs
// over the whole sequence. `utils/annotationRecord.ts` `outsideBgcGenes` is the one reader of the second kind of gene (`genes_outside_bgcs`) and of CoreFinder's record of
// the sequence (`metadata.corefinder.sequences`): this file checks its states, the scope the gene table reads and the words, against records whose gene summaries are
// REAL summaries of the Af293 tree of `annotationRecord.records.json` (re-labelled with no BGC, as the producer writes them for such a gene).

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
    annotations: index === 0 ? { corefinder_role: 'biosynthetic', corefinder_function: 'biosynthetic' } : { corefinder_function: 'other' },
    annotation: { ...clone(gene.annotation), locus_tag: `SSB_g${String(index + 1).padStart(5, '0')}0`, bgc_ids: [] },
  }));
}

const ran = {
  status: 'completed',
  scope: 'sequence',
  reused: false,
  bgcs_enriched: 1,
  sequences: [
    { sequence_id: 'SSB000352.1', cds_count: 69, cap: 127, status: 'ran', raw_class: 'Alkaloid', mapped_class: 'Alkaloid', genes_labelled: 69, genes_labelled_in_bgcs: 1, genes_labelled_outside_bgcs: 68, method: 'upstream:bgc-finder@873bd128' },
  ],
};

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
    const view = record.outsideBgcGenes({ genes_outside_bgcs: [], metadata: { corefinder: ran, input_from_step: 'gene_prediction' } }, true);
    assert.strictEqual(view.state, 'none');
    assert.strictEqual(view.note, record.OUTSIDE_GENES_NONE);
    assert.strictEqual(view.corefinder.state, 'ran');
  });

  it('gives the genes as the scope the gene table reads: summaries listed, the annotators that searched them, and the reserved key of the rows request', () => {
    const genes = outsideGenes(3);
    genes[2].annotation = null; // a gene with no summary of its own
    const view = record.outsideBgcGenes({ genes_outside_bgcs: genes, metadata: { corefinder: ran, input_from_step: 'gene_prediction' } }, true);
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

  it('words CoreFinder\'s run over the sequence from the record: ran, skipped with the reason, failed with the error, or not recorded', () => {
    const one = (corefinder) => record.outsideBgcGenes({ genes_outside_bgcs: [], metadata: { corefinder } }, true).corefinder;
    const done = one(ran);
    assert.strictEqual(done.state, 'ran');
    assert.deepStrictEqual([done.labelled, done.inBgcs, done.outside], [69, 1, 68]);
    assert.match(done.words, /labelled 69 genes \(1 in BGCs, 68 outside every BGC\)/);
    assert.match(done.words, /its product class of the sequence: Alkaloid$/, 'the class is the record\'s word: whether it names a BGC\'s class is each BGC\'s own record (T642)');
    // T637: a sequence of more than 127 CDS is read in windows (the real shape: run-level scope `sequence`, `windows` a list, no class for the sequence); never "the whole sequence"
    const windows = [1, 2, 3].map((index) => ({ index, input: `S.window${index}.gbk`, first_locus_tag: `S_g${index}0`, last_locus_tag: `S_g${index}9`, start: 1, end: 100, cds_count: 100, raw_class: 'Other', mapped_class: 'Other' }));
    const windowed = one({
      status: 'completed',
      scope: 'sequence',
      sequences: [{ sequence_id: 'S', cds_count: 300, cap: 127, status: 'ran', raw_class: null, mapped_class: null, genes_labelled: 300, genes_labelled_in_bgcs: 10, genes_labelled_outside_bgcs: 290, window_cds_max: 127, window_rule: 'funsuite-heuristic:corefinder-windows', window_rule_version: '1', windows }],
    });
    assert.strictEqual(windowed.state, 'ran');
    assert.strictEqual(windowed.words, 'CoreFinder ran in 3 windows over the sequence (every CDS) and labelled 300 genes (10 in BGCs, 290 outside every BGC)');
    const nullWindows = one({ ...ran, sequences: [{ ...ran.sequences[0], windows: null }] });
    assert.match(nullWindows.words, /^CoreFinder read the whole sequence \(every CDS\)/, 'windows null: a sequence read as one input');
    const reason = 'CoreFinder was not run on sequence S: it has 130 CDS, above the 127-CDS cap';
    assert.deepStrictEqual(one({ status: 'skipped', scope: 'sequence', reason, sequences: [] }), { state: 'skipped', reason });
    assert.deepStrictEqual(one({ status: 'failed', scope: 'sequence', error: 'exit 1' }), { state: 'failed', reason: 'exit 1' });
    assert.deepStrictEqual(one({ status: 'skipped', scope: 'sequence' }), { state: 'skipped', reason: record.ANNOTATOR_NO_REASON_RECORDED });
    // a cluster-scope run (a genome input, or a report before T614) is not a run over the sequence
    assert.deepStrictEqual(one({ status: 'completed', bgcs_enriched: 3 }), { state: 'not_recorded' });
    assert.deepStrictEqual(one(undefined), { state: 'not_recorded' });
  });

  it('reads CoreFinder\'s label of a gene from its annotations, and nothing when it labelled none', () => {
    const [first, second] = outsideGenes(2);
    assert.strictEqual(record.geneCorefinderLabel(first), 'biosynthetic');
    assert.strictEqual(record.geneCorefinderLabel(second), 'other');
    assert.strictEqual(record.geneCorefinderLabel({ annotations: {} }), null);
    assert.strictEqual(record.geneCorefinderLabel({}), null);
  });
});

describe("CoreFinder's answer for a whole sequence says so wherever a BGC's tool prediction is worded (T614, the user's decision of 2026-10-31)", () => {
  it('keeps the scope string the consolidation writes', () => {
    const models = fs.readFileSync(path.join(repoRoot, 'src', 'funsuite_bgc_np', 'consolidation', 'models.py'), 'utf-8');
    assert.match(models, new RegExp(`^COREFINDER_WHOLE_SEQUENCE_SCOPE = "${COREFINDER_WHOLE_SEQUENCE_SCOPE}"$`, 'm'));
    assert.match(models, new RegExp(`^COREFINDER_WINDOW_SCOPE = "${COREFINDER_WINDOW_SCOPE}"$`, 'm'));
  });

  it('words a window-scope prediction (T637) as the window\'s, like the whole sequence\'s: not the BGC\'s own span', () => {
    const window = boundaryProvenance({ method: 'upstream:bgc-finder@873bd128', metadata: { scope: 'window', sequence_id: 'S', windows: [1, 2], window_count: 2 } });
    assert.deepStrictEqual(window, { kind: 'tool_span', method: 'upstream:bgc-finder@873bd128', note: null, scope: 'window' });
    assert.strictEqual(boundarySentence(window, 'CoreFinder'), "CoreFinder's answer for a window of the sequence, not for this BGC alone (upstream:bgc-finder@873bd128)");
    assert.strictEqual(BOUNDARY_SCOPE_WORDS[window.scope], 'Window of the sequence');
    assert.strictEqual(BOUNDARY_SCOPE_WORDS.whole_sequence, 'Whole sequence');
    assert.strictEqual(OWN_SPAN_WORDS, "Tool's own span");
    assert.notStrictEqual(boundarySentence(window, 'CoreFinder'), "CoreFinder's own predicted span (upstream:bgc-finder@873bd128)");
    // a delimited or anchor-only span is never reworded by a window scope either
    assert.strictEqual(boundaryProvenance({ metadata: { boundary_method: 'not_computed', scope: 'window' } }).kind, 'not_computed');
    assert.strictEqual(boundaryProvenance({ metadata: { boundary_method: 'upstream:cassis@aacb854', scope: 'window' } }).scope, undefined);
  });

  it('says the recorded reason CoreFinder\'s class did not name the BGC\'s class, in one line, and nothing else (T642)', () => {
    const reason = 'CoreFinder labelled no gene of this BGC biosynthetic';
    assert.strictEqual(classKeptAsEvidence({ metadata: { scope: 'window', class_replaced: false, class_kept_as_evidence: reason } }), `Class kept as evidence: ${reason}`);
    for (const metadata of [{}, { scope: 'window', class_replaced: true }, { class_kept_as_evidence: '' }, { class_kept_as_evidence: '  ' }, { class_kept_as_evidence: 3 }, undefined]) {
      assert.strictEqual(classKeptAsEvidence({ metadata }), null, JSON.stringify(metadata));
    }
  });

  it('words a whole-sequence prediction as the sequence\'s, not the BGC\'s, and every other span as before', () => {
    const whole = boundaryProvenance({ method: 'upstream:bgc-finder@873bd128', metadata: { scope: 'whole_sequence', sequence_id: 'SSB000082.1' } });
    assert.deepStrictEqual(whole, { kind: 'tool_span', method: 'upstream:bgc-finder@873bd128', note: null, scope: 'whole_sequence' });
    assert.strictEqual(
      boundarySentence(whole, 'CoreFinder'),
      "CoreFinder's answer for the whole sequence, not for this BGC alone (upstream:bgc-finder@873bd128)",
    );
    // a genome input's CoreFinder entry (one cluster, one answer) and an unknown scope keep today's words and shape
    for (const metadata of [{}, { scope: 'cluster' }, { scope: '' }]) {
      const own = boundaryProvenance({ method: 'upstream:bgc-finder@873bd128', metadata });
      assert.deepStrictEqual(own, { kind: 'tool_span', method: 'upstream:bgc-finder@873bd128', note: null });
      assert.strictEqual(boundarySentence(own, 'CoreFinder'), "CoreFinder's own predicted span (upstream:bgc-finder@873bd128)");
    }
    // a delimited or anchor-only span is never reworded by a scope
    assert.strictEqual(boundaryProvenance({ metadata: { boundary_method: 'not_computed', scope: 'whole_sequence' } }).kind, 'not_computed');
    assert.strictEqual(boundaryProvenance({ metadata: { boundary_method: 'upstream:cassis@aacb854', scope: 'whole_sequence' } }).scope, undefined);
  });

  it('draws it in the consensus matrix as a whole-sequence span with its own sentence', () => {
    const matrix = fs.readFileSync(path.join(webDir, 'src', 'components', 'inspector', 'ToolConsensusMatrix.tsx'), 'utf-8');
    // T772b: the scope is worded only where the span is not the tool's own (the whole sequence, a window); a tool's own span says nothing in every row
    assert.match(matrix, /\{boundary\.scope !== undefined && <span className="text-slate-700 dark:text-slate-300">\{BOUNDARY_SCOPE_WORDS\[boundary\.scope\]\}<\/span>\}/);
    assert.match(matrix, /classKeptAsEvidence\(p\) !== null && \(\s*<p data-testid="class-kept-as-evidence"/, 'the recorded reason is one line under the class');
    const track = fs.readFileSync(path.join(webDir, 'src', 'components', 'visualizer', 'GenomicTrackCanvas.tsx'), 'utf-8');
    assert.match(track, /classKeptAsEvidence\(p\),\s*`\$\{p\.start\.toLocaleString\(\)\} to/, 'and part of the track bar\'s accessible description');
    // T629 (board decision 73): the paragraph under the badge is gone; the words "Whole sequence" and the tool's method are the cell
    assert.doesNotMatch(matrix, /The tool read the whole sequence: its answer is not a call about this BGC alone\./);
  });
});

describe('The words and keys the page and the server share (T614)', () => {
  it('asks the server for the genes no BGC lists with the key the server reserves', () => {
    const models = fs.readFileSync(path.join(repoRoot, 'src', 'funsuite_bgc_np', 'consolidation', 'models.py'), 'utf-8');
    assert.match(models, new RegExp(`^OUTSIDE_BGCS_KEY = "${record.OUTSIDE_BGCS_ID}"$`, 'm'));
  });

  it('says the CoreFinder cap the producer applies', () => {
    const corefinder = fs.readFileSync(path.join(repoRoot, 'src', 'funsuite_bgc_np', 'corefinder.py'), 'utf-8');
    const cap = /^MAX_CDS_PER_INPUT = (\d+)$/m.exec(corefinder);
    assert.ok(cap, 'corefinder.py names the cap');
    assert.ok(COREFINDER_WITH_STEP_0_NOTE.includes(`at most ${cap[1]} CDS`) && COREFINDER_WITH_STEP_0_NOTE.includes('non-overlapping windows'), `the launcher's note names the cap (${cap[1]}) and the windows a longer sequence is read in (T637)`);
    assert.doesNotMatch(COREFINDER_WITH_STEP_0_NOTE, /skipped|never split/, 'a long sequence is no longer skipped');
    assert.match(COREFINDER_WITH_STEP_0_NOTE, /Always on with Gene Prediction/);
    assert.ok(!/Step \d/.test(COREFINDER_WITH_STEP_0_NOTE), 'a step is named by its function in the web');
  });

  it('keeps the reserved key out of the id space of a BGC', () => {
    // a consolidated id is `BGC_<number>[<letter>]_<scaffold>`; the key cannot be one
    assert.ok(!/^BGC_/.test(record.OUTSIDE_BGCS_ID));
  });
});
