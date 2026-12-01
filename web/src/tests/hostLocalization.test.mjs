import { describe, it, after } from 'node:test';
import assert from 'node:assert';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

import * as annotation from '../utils/annotationRecord.ts';
import * as dashboard from '../utils/bgcAnnotationDashboard.ts';
import { ASKED_NONE_CALLED, BLOCK_METHOD, CHLOROPLAST_AND_NUCLEUS, CLUSTER_BLOCK, MITOCHONDRION, NOT_ASKED, clusterOf } from './hostLocalization.records.mjs';

// T831: where a secreted protein would go once it is INSIDE A PLANT CELL (the LOCALIZER annotator `host_localization`).
// `utils/annotationRecord.ts` is the ONE reader (`geneHostLocalization`, `bgcHostLocalization`); the T281 scan of
// `frontendGuidelines.test.mjs` fails a read of `host_localization` anywhere else.
//
// THE RECORDS BELOW ARE BUILT BY HAND from the data contract (`HostLocalizationAnnotation`, `HostLocalizationCall`,
// `BgcHostLocalization` and `HostLocalizationGene` of `models.py`): no kept results tree carries this field yet, because
// LOCALIZER runs only under a declared plant host and the kept runs declared none. Every value is what the producer writes
// (`bgc_annotate/host_localization_block.py`): the two summaries below, the sorted `evidence_ids`, the window 62-130 in the
// full protein against LOCALIZER's own 42-110 in the mature sequence, and the nucleus with NO probability and NO window are
// the module's own output for one chloroplast-and-nucleus gene, one gene asked about and called nothing for, and one gene it
// was not asked about.
//
// This file checks the reader four ways:
//   1. against the producer: the field names, the states, the compartments and the two sentences the block module writes;
//   2. against the records: the three states of the data, told apart, with the nucleus's `null` probability never read as 0;
//   3. against hand-written cases: a block with no status, an unknown compartment, a probability of 0, an empty cluster block;
//   4. against mutants: every rule is changed in a copy of the reader, and the battery must notice.

const here = path.dirname(fileURLToPath(import.meta.url));
const repoRoot = path.resolve(here, '..', '..', '..');
const read = (...parts) => fs.readFileSync(path.join(repoRoot, ...parts), 'utf-8');
const models = read('src', 'funsuite_bgc_np', 'consolidation', 'models.py');
const types = read('web', 'src', 'types', 'bgc.ts');
const blockPy = read('src', 'funsuite_bgc_np', 'bgc_annotate', 'host_localization_block.py');
const annotatorPy = read('src', 'funsuite_bgc_np', 'bgc_annotate', 'host_localization.py');
const vocab = read('src', 'funsuite_bgc_np', 'annotation_vocab.yaml');
const readerSource = fs.readFileSync(path.join(here, '..', 'utils', 'annotationRecord.ts'), 'utf-8');

/** The gene summary as a page reads it (through the cluster that lists it). */
function geneView(tag, cluster = clusterOf()) {
  const gene = cluster.genes.find((g) => g.locus_tag === tag);
  assert.ok(gene, `the records hold ${tag}`);
  const found = annotation.geneAnnotation(gene, cluster);
  assert.strictEqual(found.state, 'annotated');
  return found.gene;
}

/** Everything the battery expects of a copy of the reader; returns what it got wrong (empty for the real one). */
function battery(module) {
  const wrong = [];
  const check = (name, fn) => {
    try {
      fn();
    } catch (error) {
      wrong.push(`${name}: ${error.message.split('\n')[0]}`);
    }
  };
  const gene = (record) => module.geneHostLocalization({ hostLocalizationRecord: module.hostLocalizationRecord(record) });
  const bgc = (block) => module.bgcHostLocalization({ annotation: block === null ? {} : { host_localization: block } });

  check('a called gene is assessed and is in the cell', () => {
    const view = gene(CHLOROPLAST_AND_NUCLEUS);
    assert.strictEqual(view.state, 'assessed');
    assert.strictEqual(view.inCell, true);
    assert.strictEqual(view.inDrawer, true);
  });
  check('the compartments keep the recorded order and are named as the PLANT\'s', () => {
    const view = gene(CHLOROPLAST_AND_NUCLEUS);
    assert.deepStrictEqual(view.calls.map((c) => c.compartment), ['chloroplast', 'nucleus']);
    assert.deepStrictEqual(view.calls.map((c) => c.word), ['Plant chloroplast', 'Plant nucleus']);
    assert.strictEqual(view.words, 'Plant chloroplast, Plant nucleus');
  });
  check('the transit peptide keeps its probability and both windows', () => {
    const [chloroplast] = gene(CHLOROPLAST_AND_NUCLEUS).calls;
    assert.strictEqual(chloroplast.probability, 0.877);
    assert.strictEqual(chloroplast.probabilityWords, 'probability 0.877');
    assert.strictEqual(chloroplast.windowWords, '62–130');
    assert.strictEqual(chloroplast.matureWindowWords, '42–110');
    assert.deepStrictEqual(chloroplast.motifs, []);
  });
  check('the NUCLEUS has no probability and no window, and is never read as zero', () => {
    const nucleus = gene(CHLOROPLAST_AND_NUCLEUS).calls[1];
    assert.strictEqual(nucleus.probability, null);
    assert.strictEqual(nucleus.probabilityWords, null);
    assert.strictEqual(nucleus.windowWords, null);
    assert.strictEqual(nucleus.matureWindowWords, null);
    assert.deepStrictEqual(nucleus.motifs, ['KRKR']);
  });
  check('a probability of 0 is a number, not an absence', () => {
    const zero = { ...CHLOROPLAST_AND_NUCLEUS, calls: [{ ...CHLOROPLAST_AND_NUCLEUS.calls[0], probability: 0 }], compartments: ['chloroplast'] };
    assert.strictEqual(gene(zero).calls[0].probabilityWords, 'probability 0');
  });
  check('the site the mature sequence was cut at and the tool that recorded it', () => {
    assert.strictEqual(gene(CHLOROPLAST_AND_NUCLEUS).signalPeptideWords, 'Mature sequence cut after residue 20 (SignalP 6 (fast))');
    assert.strictEqual(gene(MITOCHONDRION).signalPeptideWords, 'Mature sequence cut after residue 20 (TargetP 2.0)');
    assert.strictEqual(gene({ ...CHLOROPLAST_AND_NUCLEUS, signal_peptide_source: null }).signalPeptideWords, 'Mature sequence cut after residue 20');
  });
  check('asked about and none called is a RESULT, in the cell of no table', () => {
    const view = gene(ASKED_NONE_CALLED);
    assert.strictEqual(view.state, 'assessed');
    assert.strictEqual(view.inCell, false);
    assert.strictEqual(view.inDrawer, true);
    assert.strictEqual(view.words, 'No plant-cell compartment called');
    assert.deepStrictEqual(view.calls, []);
  });
  check('not asked about keeps the producer\'s reason and claims nothing', () => {
    const view = gene(NOT_ASKED);
    assert.strictEqual(view.state, 'not_assessed');
    assert.strictEqual(view.inCell, false);
    assert.strictEqual(view.inDrawer, true);
    assert.strictEqual(view.words, 'Not assessed');
    assert.strictEqual(view.reason, 'no signal peptide is recorded for this protein');
    assert.strictEqual(view.signalPeptideWords, null);
  });
  check('no block at all is NOT RECORDED, and nothing is drawn', () => {
    for (const value of [null, undefined, 'assessed', 7, [], {}]) {
      const view = gene(value);
      assert.strictEqual(view.state, 'not_recorded', JSON.stringify(value));
      assert.strictEqual(view.inCell, false);
      assert.strictEqual(view.inDrawer, false);
    }
  });
  check('a status this build does not know is not read as assessed', () => {
    const view = gene({ ...ASKED_NONE_CALLED, status: 'not_requested' });
    assert.strictEqual(view.state, 'not_assessed');
    assert.strictEqual(view.inCell, false);
  });
  check('a call with no compartment or no evidence id is no call', () => {
    const view = gene({ ...CHLOROPLAST_AND_NUCLEUS, calls: [{ compartment: 'chloroplast' }, { evidence_id: 'x' }, ...CHLOROPLAST_AND_NUCLEUS.calls] });
    assert.deepStrictEqual(view.calls.map((c) => c.compartment), ['chloroplast', 'nucleus']);
  });
  check('a compartment this build does not know is printed as recorded', () => {
    const view = gene({ ...CHLOROPLAST_AND_NUCLEUS, compartments: ['plant_vacuole'], calls: [{ compartment: 'plant_vacuole', probability: 0.5, evidence_id: 'aa11bb22cc33dd44ee55' }] });
    assert.strictEqual(view.calls[0].word, 'plant vacuole');
  });
  check('the evidence ids and the producer\'s sentence are carried unchanged', () => {
    const view = gene(CHLOROPLAST_AND_NUCLEUS);
    assert.deepStrictEqual(view.evidenceIds, ['3ddbf4ede65aff2e11bc', '504bb19065153caa6610']);
    assert.strictEqual(view.summary, CHLOROPLAST_AND_NUCLEUS.summary);
    assert.strictEqual(view.method, BLOCK_METHOD);
    assert.strictEqual(view.ruleVersion, '1');
  });

  check('the cluster\'s block counts the genes per compartment, in the order of the contract', () => {
    const view = bgc(CLUSTER_BLOCK);
    assert.strictEqual(view.state, 'recorded');
    assert.strictEqual(view.hasCalls, true);
    assert.strictEqual(view.assessed, 3);
    assert.strictEqual(view.notAssessed, 1);
    assert.deepStrictEqual(view.byCompartment, [
      { compartment: 'chloroplast', word: 'Plant chloroplast', genes: 1 },
      { compartment: 'mitochondrion', word: 'Plant mitochondrion', genes: 1 },
      { compartment: 'nucleus', word: 'Plant nucleus', genes: 1 },
    ]);
  });
  check('the cluster\'s genes keep their compartments and the probabilities the record holds', () => {
    const view = bgc(CLUSTER_BLOCK);
    assert.deepStrictEqual(view.genes.map((g) => g.locusTag), ['G1', 'G4']);
    assert.strictEqual(view.genes[0].words, 'Plant chloroplast, Plant nucleus');
    assert.deepStrictEqual(view.genes[0].probabilityWords, ['Plant chloroplast 0.877'], 'the nucleus has none and nothing is written');
    assert.deepStrictEqual(view.genes[1].probabilityWords, ['Plant mitochondrion 0.712']);
  });
  check('the cluster\'s tooltip is the producer\'s sentence and the standing clarification', () => {
    const view = bgc(CLUSTER_BLOCK);
    assert.deepStrictEqual(view.titleLines, [CLUSTER_BLOCK.summary, module.HOST_LOCALIZATION_CLARIFICATION]);
  });
  check('a cluster asked about with none called is recorded, with no call', () => {
    const view = bgc({ ...CLUSTER_BLOCK, by_compartment: {}, genes: [] });
    assert.strictEqual(view.state, 'recorded');
    assert.strictEqual(view.hasCalls, false);
    assert.deepStrictEqual(view.byCompartment, []);
  });
  check('a cluster with no block is NOT RECORDED, never nothing targeted', () => {
    for (const value of [null, undefined, {}, 'recorded']) assert.strictEqual(bgc(value).state, 'not_recorded', JSON.stringify(value));
    assert.strictEqual(bgc({ ...CLUSTER_BLOCK, genes_assessed: 'three' }).state, 'not_recorded');
  });
  check('a compartment of 0 genes is no row, and a gene with no locus tag is no gene', () => {
    const view = bgc({ ...CLUSTER_BLOCK, by_compartment: { chloroplast: 1, mitochondrion: 0 }, genes: [...CLUSTER_BLOCK.genes, { compartments: ['nucleus'] }] });
    assert.deepStrictEqual(view.byCompartment.map((e) => e.compartment), ['chloroplast']);
    assert.deepStrictEqual(view.genes.map((g) => g.locusTag), ['G1', 'G4']);
  });
  return wrong;
}

describe('Where a secreted protein would go inside a PLANT cell is read in one place (T831)', () => {
  it('equals the producer: the fields, the compartments, the statuses and the two sentences', () => {
    // the contract: the models, the TypeScript interfaces and the vocabulary
    assert.match(models, /HostCompartment = Literal\["chloroplast", "mitochondrion", "nucleus"\]/);
    assert.match(types, /export type HostCompartment = 'chloroplast' \| 'mitochondrion' \| 'nucleus';/);
    assert.match(models, /HostLocalizationStatus = Literal\["assessed", "not_assessed"\]/);
    assert.match(types, /export type HostLocalizationStatus = 'assessed' \| 'not_assessed';/);
    assert.match(models, /host_localization: HostLocalizationAnnotation \| None = None/);
    assert.match(models, /host_localization: BgcHostLocalization \| None = None/);
    assert.match(types, /\n {2}host_localization\?: HostLocalizationAnnotation \| null;/);
    assert.match(types, /\n {2}host_localization\?: BgcHostLocalization \| null;/);
    assert.match(vocab, /\n {2}host_localization:\n {4}card: T831\n {4}default: true/);
    assert.match(vocab, /\n {2}host_localization_prediction:\n {4}scope: \[gene\]/);
    // the reader's compartments are the producer's, in the producer's order
    const order = /COMPARTMENT_ORDER: tuple\[str, \.\.\.\] = lz\.COMPARTMENTS/.test(blockPy);
    assert.ok(order, 'the producer orders the compartments by localizer.COMPARTMENTS');
    assert.deepStrictEqual([...annotation.HOST_COMPARTMENTS], ['chloroplast', 'mitochondrion', 'nucleus']);
    assert.match(read('src', 'funsuite_bgc_np', 'localizer.py'), /COMPARTMENTS: tuple\[str, \.\.\.\] = \(CHLOROPLAST, MITOCHONDRION, NUCLEUS\)/);
    // the nucleus has no probability, and the producer refuses one: the reader must never show 0 for it
    assert.match(models, /LOCALIZER prints no probability and no window for the nucleus/);
    assert.match(annotatorPy, /"probability_note"\] = "LOCALIZER prints no probability for the nucleus/);
    // the window the reader prints is the one in the FULL protein, which the producer mapped back
    assert.match(annotatorPy, /return start \+ signal_peptide_end, end \+ signal_peptide_end/);
    assert.strictEqual(annotation.hostCompartmentWords('mitochondrion'), 'Plant mitochondrion');
  });

  it('every word of the reader names the PLANT cell, so no reader takes it for the fungal cell', () => {
    for (const word of Object.values(annotation.HOST_COMPARTMENT_WORDS)) assert.match(word, /^Plant /, word);
    assert.match(annotation.HOST_LOCALIZATION_HEADING, /plant cell/);
    assert.match(annotation.HOST_LOCALIZATION_TITLE, /inside a plant cell/);
    assert.match(annotation.HOST_LOCALIZATION_TITLE, /not where the protein goes in the fungus/);
    assert.match(annotation.HOST_LOCALIZATION_CLARIFICATION, /inside a plant cell, not in the fungus/);
    assert.match(annotation.HOST_LOCALIZATION_NO_CALL_WORDS, /plant-cell compartment/);
    // the two tables of words are the only place a compartment is spelled; the heading of the column is the component's, as `Virulence` and `Resistance` are
    assert.strictEqual(Object.keys(annotation.HOST_COMPARTMENT_WORDS).length, 3);
  });

  it('passes the hand-written battery over the records built from the contract', () => {
    assert.deepStrictEqual(battery(annotation), []);
  });

  it('reads the four genes of the records as the page shows them', () => {
    const cluster = clusterOf();
    const views = cluster.genes.map((g) => annotation.geneHostLocalization(geneView(g.locus_tag, cluster)));
    assert.deepStrictEqual(views.map((v) => v.state), ['assessed', 'assessed', 'not_assessed', 'assessed']);
    assert.deepStrictEqual(views.map((v) => v.inCell), [true, false, false, true]);
    assert.deepStrictEqual(views.map((v) => v.inDrawer), [true, true, true, true]);
  });

  it('draws the column only for a cluster LOCALIZER called a compartment for, and names the annotator where it did not run', () => {
    const states = annotation.bgcAnnotateStates({}, true);
    assert.strictEqual(annotation.geneColumns(clusterOf(), states).hostLocalizationColumn.shown, true);
    // a cluster whose proteins were all asked about and none called: a result, and no column
    const none = clusterOf(CLUSTER_BLOCK, [['G2', ASKED_NONE_CALLED], ['G3', NOT_ASKED]]);
    assert.deepStrictEqual(annotation.geneColumns(none, states).hostLocalizationColumn, { shown: false, why: 'no_value' });
    // a run the host gate stopped, and a result written before the card: no block at all
    const before = clusterOf(null, [['G1', null], ['G2', null]]);
    assert.deepStrictEqual(annotation.geneColumns(before, states).hostLocalizationColumn, { shown: false, why: 'not_run', annotator: 'host_localization' });
  });

  it('puts the cluster\'s block on the summary a page reads, and nothing where the summary has none', () => {
    const found = annotation.bgcAnnotation(clusterOf());
    assert.strictEqual(found.state, 'annotated');
    assert.strictEqual(found.summary.hostLocalization.state, 'recorded');
    const before = annotation.bgcAnnotation(clusterOf(null));
    assert.strictEqual(before.state, 'annotated');
    assert.strictEqual(before.summary.hostLocalization.state, 'not_recorded');
  });

  it('is an annotator of the vocabulary\'s list, after effector_predict and before funvfpred', () => {
    const at = annotation.ANNOTATORS.indexOf('host_localization');
    assert.ok(at > 0, 'the web lists the annotator');
    assert.strictEqual(annotation.ANNOTATORS[at - 1], 'effector_predict');
    assert.strictEqual(annotation.ANNOTATORS[at + 1], 'funvfpred');
  });

  it('counts the genes for a dashboard without naming one, and draws no panel for a run that never asked', () => {
    const row = (host) => ({ locusTag: 'x', hostLocalization: host });
    const panel = dashboard.hostLocalizationPanel([
      row({ status: 'assessed', compartments: ['chloroplast', 'nucleus'] }),
      row({ status: 'assessed', compartments: ['mitochondrion'] }),
      row({ status: 'assessed', compartments: [] }),
      row({ status: 'not_assessed', compartments: [] }),
      row(null),
    ]);
    assert.ok(panel !== null);
    assert.strictEqual(panel.kind, 'hostLocalization');
    assert.strictEqual(panel.rule, 'BA-54');
    assert.match(panel.title, /plant cell/);
    assert.deepStrictEqual(panel.compartments.map((c) => [c.label, c.count]), [['Plant chloroplast', 1], ['Plant mitochondrion', 1], ['Plant nucleus', 1]]);
    assert.deepStrictEqual(panel.assessed.map((p) => [p.key, p.count]), [['called', 2], ['none', 1], ['not_assessed', 1]]);
    assert.deepStrictEqual(panel.figures[0], { value: '2 of 3', label: 'secreted proteins asked about were called' });
    for (const part of [...panel.compartments, ...panel.assessed]) assert.match(part.tone, /^var\(--dv-/, `${part.key} is a token, never a hex`);
    // no gene is named in a panel
    assert.ok(!JSON.stringify(panel).includes('"x"'));
    // a set no gene of which carries the block (the host gate, or a result written before the card) has no panel
    assert.strictEqual(dashboard.hostLocalizationPanel([row(null), row(null)]), null);
    assert.strictEqual(dashboard.hostLocalizationPanel([]), null);
    // a set whose proteins were all asked about and none called keeps the panel: that is a result
    const quiet = dashboard.hostLocalizationPanel([row({ status: 'assessed', compartments: [] })]);
    assert.ok(quiet !== null && quiet.compartments.length === 0 && quiet.assessed.length === 1);
  });
});

describe('The battery can fail: mutated copies of the reader disagree with it (T831)', () => {
  const start = readerSource.indexOf('/** The compartments of the HOST PLANT cell');
  const stop = readerSource.indexOf('// --- the host context of the run');
  assert.ok(start > 0 && stop > start, 'the reader is in utils/annotationRecord.ts');
  // the four one-line helpers the section uses are declared above it in the same file: they come with the slice, never retyped here
  const helpers = ['const isObject =', 'const strings =', 'const text =', 'const count ='].map((name) => {
    const at = readerSource.indexOf(name);
    assert.ok(at > 0, `the reader declares ${name}`);
    return readerSource.slice(at, readerSource.indexOf('\n', at));
  });
  const source = `${helpers.join('\n')}\n${readerSource.slice(start, stop)}`;
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'funsuite-hostlocalization-'));
  after(() => fs.rmSync(dir, { recursive: true, force: true }));
  let n = 0;
  const load = async (from, to) => {
    assert.ok(source.includes(from), `mutation anchor missing: ${from} (the reader no longer has this shape)`);
    const file = path.join(dir, `mutant-${n++}.ts`);
    fs.writeFileSync(file, source.replace(from, to));
    return import(pathToFileURL(file).href);
  };
  it('the copy of the real reader passes the battery', async () => {
    const file = path.join(dir, 'real.ts');
    fs.writeFileSync(file, source);
    assert.deepStrictEqual(battery(await import(pathToFileURL(file).href)), []);
  });
  const MUTANTS = [
    ['a block with no status is read as assessed', "const status = text(raw.status);\n  if (status === null) return null;", 'const status = text(raw.status) ?? "assessed";'],
    ['anything that is no object is a block', 'if (!isObject(raw)) return null;\n  const status = text(raw.status);', 'const status = text(isObject(raw) ? raw.status : "assessed");'],
    ['a status the build does not know is assessed', "if (record.status !== 'assessed') {", 'if (false) {'],
    ['an assessed gene with no call is in the cell', 'inCell: record.calls.length > 0,', 'inCell: true,'],
    ['a gene not asked about is in the cell', "state: 'not_assessed',\n      inCell: false,", "state: 'not_assessed',\n      inCell: true,"],
    ['a null probability is read as zero', 'probabilityWords: probability === null ? null : `probability ${probability}`,', 'probabilityWords: `probability ${probability ?? 0}`,'],
    ['a probability of 0 is read as none', 'probabilityWords: probability === null ? null : `probability ${probability}`,', 'probabilityWords: probability ? `probability ${probability}` : null,'],
    ["the window of the mature sequence is printed as the protein's", '`${start.toLocaleString(\'en-US\')}–${end.toLocaleString(\'en-US\')}`', '`${matureStart.toLocaleString(\'en-US\')}–${matureEnd.toLocaleString(\'en-US\')}`'],
    ['the compartments are sorted instead of kept', 'words: record.calls.length === 0 ? HOST_LOCALIZATION_NO_CALL_WORDS : record.calls.map((call) => call.word).join(\', \')', "words: record.calls.length === 0 ? HOST_LOCALIZATION_NO_CALL_WORDS : record.calls.map((call) => call.word).sort().reverse().join(', ')"],
    ['a compartment loses the word "Plant"', "chloroplast: 'Plant chloroplast',", "chloroplast: 'Chloroplast',"],
    ['a call with no evidence id is a call', 'if (compartment === null || evidenceId === null) return null;', 'if (compartment === null) return null;'],
    ['the signal-peptide site drops the tool that recorded it', 'return record.signalPeptideSource === null ? site : `${site} (${record.signalPeptideSource})`;', 'return site;'],
    ['a cluster with no count is recorded', 'if (assessed === null) return { state: \'not_recorded\' };', 'if (false) return { state: \'not_recorded\' };'],
    ['a cluster with no gene called has calls', 'hasCalls: genes.length > 0,', 'hasCalls: true,'],
    ['a compartment of 0 genes is a row', 'return genes === null || genes <= 0 ? [] : [{ compartment', 'return genes === null ? [] : [{ compartment'],
    ['the compartments of a cluster are not in the order of the contract', '.sort((a, b) => order(a.compartment) - order(b.compartment) || a.compartment.localeCompare(b.compartment));', '.sort((a, b) => b.compartment.localeCompare(a.compartment));'],
    ['a gene of a cluster shows 0 for a probability it has none of', 'if (value !== null) probabilities.push(`${hostCompartmentWords(key)} ${value}`);', 'probabilities.push(`${hostCompartmentWords(key)} ${value ?? 0}`);'],
    ['the cluster\'s tooltip loses the clarification', 'titleLines: [...(summary === \'\' ? [] : [summary]), HOST_LOCALIZATION_CLARIFICATION],', 'titleLines: summary === \'\' ? [] : [summary],'],
  ];
  for (const [name, from, to] of MUTANTS) {
    it(`notices: ${name}`, async () => {
      const wrong = battery(await load(from, to));
      assert.ok(wrong.length > 0, `the battery must fail for "${name}"`);
    });
  }
  it('has at least 15 mutants', () => assert.ok(MUTANTS.length >= 15));
});
