import { describe, it, after } from 'node:test';
import assert from 'node:assert';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

import * as gp from '../utils/genePrediction.ts';

// T553 (board decision 65): `utils/genePrediction.ts` is the ONE reader of `metadata.gene_prediction`, `metadata.parameters.gene_prediction` and the Gene
// Prediction page's words. This file checks it four ways, as `toolStates.test.mjs` checks the tool states:
//   1. against the producer: the vocabularies it words are the ones of `models.py`, the network note is the server's own sentence;
//   2. against REAL records: `genePrediction.real.json` holds the metadata of two web jobs on the Starship SSB000004.1 made through the launcher
//      (one ticked the box, one did not), and `genePrediction.summary.json` the summaries of the four reports of `tests/gene_prediction_testkit.py`
//      (invented values, built by the real models: tests only);
//   3. against hand-written cases: a summary written before T553, no host record, a host that is not used, nothing recorded at all;
//   4. against mutants: every rule is changed in a copy of the module, and the battery must notice.

const here = path.dirname(fileURLToPath(import.meta.url));
const repoRoot = path.resolve(here, '..', '..', '..');
const read = (...parts) => fs.readFileSync(path.join(repoRoot, ...parts), 'utf-8');
const models = read('src', 'funsuite_bgc_np', 'consolidation', 'models.py');
const jobModule = read('src', 'funsuite_bgc_np', 'server', 'gene_prediction_job.py');
const genesPerTool = read('src', 'funsuite_bgc_np', 'gene_prediction', 'genes_per_tool.py');
const real = JSON.parse(fs.readFileSync(path.join(here, 'genePrediction.real.json'), 'utf-8'));
const golden = JSON.parse(fs.readFileSync(path.join(here, 'genePrediction.summary.json'), 'utf-8'));
// T766: the summary of the REAL report of the Starship SSB000429.1 (strategy combined, EBC workstation, 2026-11-07), made by tests/fixtures/gene_prediction/make_tool_genes_fixture.py
const ssb = JSON.parse(fs.readFileSync(path.join(here, 'genePrediction.ssb000429.summary.json'), 'utf-8'));
// T790: the summaries of two REAL Starships of the kept 368-Starship batch (SSB002279.1 and SSB000683.1; reports of policy 1.18.0, written before the flag `weak_gene_model`, so the support is
// derived), cut down by tests/fixtures/gene_prediction/make_gene_support_fixture.py to what the support figure and the tools table read.
const support = JSON.parse(fs.readFileSync(path.join(here, 'genePrediction.support.json'), 'utf-8'));

const pyWords = (name) => {
  const match = models.match(new RegExp(`\\n${name} = Literal\\[([^\\]]*)\\]`));
  assert.ok(match, `models.py must define ${name}`);
  return [...match[1].matchAll(/"([^"]+)"/g)].map((m) => m[1]);
};
const reportOf = (summary, extra = {}) => ({ metadata: { gene_prediction: summary, ...extra } });
const withoutNew = (summary) => {
  const old = { ...summary };
  for (const key of ['input_format', 'input_organism', 'input_strain', 'non_acgt_bp', 'locus_tag_scheme', 'gene_flags', 'rejected_count', 'rejected_by_rule', 'deferred_lesion_loci', 'unsupported_candidates', 'host_models', 'curation_by_kind', 'read_by_bgc_mining']) delete old[key];
  old.predictors = old.predictors.map(({ genes_called, genes_kept, genes_supported, evidence_models, evidence_loci, method, note, ...rest }) => rest);
  delete old.gene_support;
  delete old.weak_flag_source;
  delete old.genes_by_stage;
  return old;
};

/** Everything the battery expects of a copy of the module; returns the list of what it got wrong (empty for the real one). */
function battery(mod) {
  const wrong = [];
  const check = (name, fn) => {
    try {
      fn();
    } catch (error) {
      wrong.push(`${name}: ${String(error.message).split('\n')[0]}`);
    }
  };

  check('the network note is the server\'s sentence', () => {
    const match = jobModule.match(/NETWORK_NOTE = \(([\s\S]*?)\n\)/);
    assert.ok(match);
    const joined = [...match[1].matchAll(/"((?:[^"\\]|\\.)*)"/g)].map((m) => m[1]).join('');
    assert.strictEqual(mod.NETWORK_NOTE, joined);
    for (const phrase of ['while it runs', 'the one place FunSuite downloads at run time', 'cached on the server', 'never hidden', 'Choose offline']) assert.ok(mod.NETWORK_NOTE.includes(phrase), phrase);
  });

  check('every vocabulary word has its words, and no other', () => {
    const same = (table, words, what) => assert.deepStrictEqual(Object.keys(table).sort(), [...words].sort(), what);
    same(mod.HOST_STATUS_WORDS, pyWords('HostModelsStatus'), 'HostModelsStatus');
    same(mod.HOST_STATUS_MEANINGS, pyWords('HostModelsStatus'), 'HostModelsStatus meanings');
    same(mod.ROLE_WORDS, pyWords('GenePredictionRole'), 'GenePredictionRole');
    same(mod.PREDICTOR_STATE_WORDS, pyWords('GenePredictorState'), 'GenePredictorState');
    same(mod.CURATION_WORDS, pyWords('CurationKind'), 'CurationKind');
    same(mod.GENE_FLAG_WORDS, pyWords('GenePredictionGeneFlag'), 'GenePredictionGeneFlag');
    same(mod.HOST_NAMED_BY, pyWords('HostLookupSource'), 'HostLookupSource');
    same(mod.ANNOTATION_SOURCE_WORDS, pyWords('HostAnnotationSource'), 'HostAnnotationSource');
  });

  check('a summary is read only when it has the shape every summary has', () => {
    assert.ok(mod.genePredictionSummary(reportOf(golden.complete)));
    assert.strictEqual(mod.genePredictionSummary(reportOf({ ...golden.complete, strategy: '' })), null);
    assert.strictEqual(mod.genePredictionSummary(reportOf({ ...golden.complete, predictors: 'x' })), null);
    assert.strictEqual(mod.genePredictionSummary(reportOf({ ...golden.complete, gene_count: -1 })), null);
    assert.strictEqual(mod.genePredictionSummary(reportOf('a string')), null);
    assert.strictEqual(mod.genePredictionSummary({ metadata: {} }), null);
    assert.strictEqual(mod.genePredictionSummary(null), null);
    assert.strictEqual(mod.hasGenePrediction(reportOf(golden.zero_genes)), true);
    assert.strictEqual(mod.hasGenePrediction({ metadata: {} }), false);
  });

  check('the real ticked job: the record, the facts and the words of the producer', () => {
    const view = mod.stepZeroView(real.ticked);
    assert.strictEqual(view.state, 'recorded');
    assert.strictEqual(view.statusLevel, 'complete');
    assert.strictEqual(view.readByBgcMining, true);
    assert.strictEqual(view.readNote, mod.READ_BY_YES);
    assert.strictEqual(view.geneWords, '7 intact gene models kept.');
    const facts = Object.fromEntries(view.facts.map((f) => [f.label, f.value]));
    assert.deepStrictEqual(facts, {
      Strategy: 'geneML alone',
      'Policy version': '1.4.0',
      'Size limit applied': '1,192,580 bp',
      'Input record': 'SSB000004.1, 19,953 bp',
      'Input format': 'GenBank',
      Organism: 'Penicillium roqueforti · CBS 147310',
      'N and ambiguity-code bases': '0 bp',
      'Locus tags': 'SSB000004.1_g<NNNNN>',
    });
    assert.deepStrictEqual(view.geneFlags, []);
    assert.deepStrictEqual(view.setAside, []);
  });

  check('the real ticked job: the tools, the rejections, the host and what the network did', () => {
    const view = mod.stepZeroView(real.ticked);
    assert.deepStrictEqual(view.predictors.map((p) => [p.tool, p.role, p.state, p.genesCalled, p.genesKept]), [
      ['geneml', 'Gene predictor', 'Answered', '7', 'not recorded'],
      ['host_models', 'Host-genome models', 'Answered', '2', 'not recorded'], // a summary written before T766 holds no count of the kept genes
    ]);
    assert.strictEqual(view.rejections.state, 'rows');
    assert.deepStrictEqual(view.rejections.rows.map((r) => [r.rule, r.count]), [['non_representative_transcript', 1]]);
    assert.ok(view.rejections.rows[0].reason.startsWith('Another transcript of gene GML000004'));
    assert.strictEqual(view.host.state, 'recorded');
    assert.strictEqual(view.host.status, 'used');
    assert.strictEqual(view.host.statusWord, 'Used');
    const host = Object.fromEntries(view.host.lines.map((l) => [l.label, l.value]));
    assert.strictEqual(host['Host assembly'], 'GCA_023141305.1 · ASM2314130v1 · Penicillium roqueforti · CBS 147310');
    assert.strictEqual(host.Annotation, 'GenBank: Annotation submitted by Utrecht University; provider Utrecht University; released 2022-04-26');
    assert.strictEqual(host['Host named by'], "the GenBank record's DBLINK Assembly line (GCA_023141305.1)");
    assert.strictEqual(host.Placement, "the assembly's genome package; JAKIKJ010000022.1:3,609-23,568 (plus strand); full-length identity 0.9991");
    assert.strictEqual(host['Host models'], '2 host transcripts in the placed span, 2 lifted onto the sequence, 1 intact');
    assert.deepStrictEqual(view.host.defects, [{ reason: 'lift_indel', count: 1 }]);
    assert.strictEqual(view.host.network, "Offline: no request was made to NCBI; 3 answers were read from the server's cache.");
    assert.strictEqual(view.curation.state, 'none');
    assert.strictEqual(view.curation.note, mod.CURATION_NONE);
  });

  check('a run that went to the network says how many requests and how many answers the cache gave', () => {
    const view = mod.stepZeroView(reportOf(golden.complete));
    assert.strictEqual(view.host.network, "Online: 1 request was made to NCBI and 1 answer was read from the server's cache.");
    const none = { ...golden.complete, host_models: { ...golden.complete.host_models, requests_made: 0, answered_from_cache: 0 } };
    assert.strictEqual(mod.stepZeroView(reportOf(none)).host.network, 'Online: the report records no fetch from NCBI.');
    const many = { ...golden.complete, host_models: { ...golden.complete.host_models, requests_made: 3, answered_from_cache: 2 } };
    assert.strictEqual(mod.stepZeroView(reportOf(many)).host.network, "Online: 3 requests were made to NCBI and 2 answers were read from the server's cache.");
    const file = { ...golden.complete, host_models: { ...golden.complete.host_models, source: 'file' } };
    assert.strictEqual(mod.stepZeroView(reportOf(file)).host.network, 'Read from a file the user supplied: no request was made to NCBI.');
  });

  check('the complete scenario: flags, set-aside loci, curation by kind and the rejected rule', () => {
    const view = mod.stepZeroView(reportOf(golden.complete));
    assert.deepStrictEqual(view.geneFlags, ['2 genes cut by the end of the sequence (partial)', '1 gene holds a codon with an ambiguity code', '1 gene weakly supported (one predictor, no intact protein alignment, no host-genome model)']); // T790: the flag is derived for a report written before it
    assert.strictEqual(view.setAside.length, 2);
    assert.ok(view.setAside[0].startsWith('1 locus with a lesion') && view.setAside[1] === '1 candidate passed the gate and was not kept.');
    assert.deepStrictEqual(view.curation, { state: 'lines', lines: [{ kind: 'host_recovered', words: 'Host model adopted where the consensus had none', count: 1 }, { kind: 'homology_projected', words: 'Intact projection from a related species', count: 1 }] });
    assert.deepStrictEqual(view.rejections.rows.map((r) => [r.rule, r.count, r.reason]), [['internal_stop', 1, 'an internal stop codon in the reading frame']]);
    assert.strictEqual(view.facts[0].value, 'Combined (the decided default)');
  });

  check('a tool that failed is a row that says Failed; a summary never states a count a tool did not give', () => {
    const view = mod.stepZeroView(reportOf(golden.degraded));
    assert.strictEqual(view.statusLevel, 'degraded');
    const failed = view.predictors.find((p) => p.stateKey === 'failed');
    assert.ok(failed && failed.state === 'Failed');
    const noCount = { ...golden.complete, predictors: golden.complete.predictors.map((p) => ({ ...p, genes_called: null })) };
    assert.strictEqual(mod.stepZeroView(reportOf(noCount)).predictors[0].genesCalled, 'not recorded');
  });

  check('zero kept genes is a result, worded as one', () => {
    const view = mod.stepZeroView(reportOf(golden.zero_genes));
    assert.strictEqual(view.noGene, true);
    assert.strictEqual(view.geneWords, 'No gene was predicted (the report is flagged no_gene_predicted).');
    assert.strictEqual(mod.stepZeroView(reportOf(golden.complete)).noGene, false);
    assert.strictEqual(mod.stepZeroView(reportOf({ ...golden.complete, gene_count: 1 })).geneWords, '1 intact gene model kept.');
  });

  check('a failed step keeps its words and its level', () => {
    const view = mod.stepZeroView(reportOf(golden.failed));
    assert.strictEqual(view.statusLevel, 'failed');
    assert.strictEqual(view.host.state, 'not_asked');
    assert.strictEqual(view.host.note, mod.HOST_NOT_ASKED);
  });

  check('a summary written before T553 says "not recorded" for what it lacks, and nothing else', () => {
    const view = mod.stepZeroView(reportOf(withoutNew(golden.complete)));
    assert.strictEqual(view.state, 'recorded');
    assert.deepStrictEqual([view.rejections.state, view.host.state, view.curation.state], ['not_recorded', 'not_recorded', 'not_recorded']);
    assert.strictEqual(view.rejections.note, mod.REJECTIONS_NOT_RECORDED);
    assert.strictEqual(view.host.note, mod.HOST_NOT_RECORDED);
    assert.strictEqual(view.curation.note, mod.CURATION_NOT_RECORDED);
    assert.strictEqual(view.readByBgcMining, null);
    assert.strictEqual(view.readNote, mod.READ_NOT_COMPARED);
    assert.deepStrictEqual(view.facts.map((f) => f.label), ['Strategy', 'Policy version', 'Size limit applied', 'Input record']);
    assert.deepStrictEqual(view.predictors.map((p) => p.genesCalled), ['not recorded', 'not recorded', 'evidence only', 'evidence only', 'not recorded', 'not recorded', 'evidence only', 'evidence only']);
    assert.deepStrictEqual(view.predictors.map((p) => p.genesKept), ['not recorded', 'not recorded', 'evidence for miniprot', 'not recorded', 'not recorded', 'not recorded', 'family-locus evidence', 'family-locus evidence']);
    assert.deepStrictEqual(view.geneFlags, []);
  });

  check('the tools table says how many genes each tool gave, in the words of its role, and "not recorded" where the summary holds none (T766)', () => {
    const rows = (summary) => Object.fromEntries(mod.stepZeroView(reportOf(summary)).predictors.map((p) => [p.tool, [p.genesCalled, p.genesKept]]));
    // the testkit's complete combined run: every role but the host-genome models
    assert.deepStrictEqual(rows(golden.complete), {
      geneml: ['4', '3'],
      tiberius: ['3', '3'],
      metaeuk: ['evidence only', 'evidence for miniprot'],
      miniprot: ['evidence only', '3 supported'],
      tsebra: ['not recorded', '4'],
      projection: ['1', '1'],
      starfish: ['evidence only', 'family-locus evidence'],
      pfam: ['evidence only', 'family-locus evidence'],
    });
    // the real report of SSB000429.1: no tool has "not applicable"; the consensus, the projection and miniprot say what they gave or support; the host run failed
    assert.deepStrictEqual(rows(ssb), {
      geneml: ['42', '34'],
      tiberius: ['38', '23'],
      vipsania: ['43', '25'],
      helixer: ['62', '37'],
      annevo: ['39', '23'],
      metaeuk: ['evidence only', 'evidence for miniprot'],
      miniprot: ['evidence only', '55 supported'],
      tsebra: ['58', '39'],
      projection: ['16', '16'],
      host_models: ['no output', 'host run failed'],
      starfish: ['evidence only', 'family-locus evidence'],
      pfam: ['evidence only', 'family-locus evidence'],
    });
    assert.ok(!JSON.stringify(mod.stepZeroView(reportOf(ssb)).predictors).includes('not applicable'));
    // a zero is a count; a thousand has its separator; a tool that failed or was not asked has no count
    const geneml = (fields) => rows({ ...golden.complete, predictors: [{ ...golden.complete.predictors[0], ...fields }] }).geneml;
    assert.deepStrictEqual(geneml({ genes_kept: 0 }), ['4', '0']);
    assert.deepStrictEqual(geneml({ genes_called: 12345, genes_kept: 1234 }), ['12,345', '1,234']);
    assert.deepStrictEqual(geneml({ state: 'failed', genes_called: null, genes_kept: null }), ['no output', 'no output']);
    assert.deepStrictEqual(geneml({ state: 'not_requested', genes_called: null, genes_kept: null }), ['not asked', 'not asked']);
    assert.deepStrictEqual(geneml({ genes_kept: null }), ['4', 'not recorded']);
    const miniprot = (fields) => rows({ ...golden.complete, predictors: [{ ...golden.complete.predictors.find((p) => p.tool === 'miniprot'), ...fields }] }).miniprot;
    assert.deepStrictEqual(miniprot({ genes_supported: 0 }), ['evidence only', '0 supported']);
    assert.deepStrictEqual(miniprot({ genes_supported: null }), ['evidence only', 'not recorded']);
    // the host-genome models: two counts when a host was used, two or three words for the reason when there is no count
    const host = (run, hostRecord) => {
      const summary = { ...ssb, predictors: ssb.predictors.map((p) => (p.tool === 'host_models' ? { ...p, ...run } : p)) };
      if (hostRecord === 'absent') delete summary.host_models;
      else summary.host_models = hostRecord === null ? null : { ...ssb.host_models, ...hostRecord };
      return rows(summary).host_models;
    };
    const used = { status: 'used' };
    assert.deepStrictEqual(host({ state: 'answered', genes_called: 20, genes_kept: 2, genes_supported: 1 }, used), ['20', '2 from the host, 1 supported']);
    assert.deepStrictEqual(host({ state: 'answered', genes_called: 20, genes_kept: 0, genes_supported: 0 }, used), ['20', '0 from the host, 0 supported']);
    assert.deepStrictEqual(host({ state: 'answered', genes_called: 20, genes_kept: null, genes_supported: null }, used), ['20', 'not recorded']);
    const none = { state: 'answered', genes_called: 0, genes_kept: null, genes_supported: null };
    assert.deepStrictEqual(host(none, { status: 'placement_failed' }), ['0', 'no sequenced host']);
    assert.deepStrictEqual(host(none, { status: 'no_host' }), ['0', 'no host found']);
    assert.deepStrictEqual(host(none, { status: 'no_annotation' }), ['0', 'host has no annotation']);
    assert.deepStrictEqual(host(none, { status: 'unavailable' }), ['0', 'host unavailable']);
    assert.deepStrictEqual(host(none, { status: 'not_requested' }), ['0', 'not asked']);
    assert.deepStrictEqual(host(none, null), ['0', 'not asked']);
    assert.deepStrictEqual(host(none, 'absent'), ['0', 'not recorded']);
    assert.deepStrictEqual(host({ state: 'not_requested', genes_called: null }, null), ['not asked', 'not asked']);
    assert.deepStrictEqual(host({ state: 'failed', genes_called: null }, { status: 'placement_failed' }), ['no output', 'host run failed']);
  });

  check('a summary written before T766 holds no kept-gene count: the genes proposed stay, the kept ones are "not recorded", nothing is a zero', () => {
    const before = { ...ssb, predictors: ssb.predictors.map(({ genes_kept, genes_supported, ...rest }) => rest) };
    const rows = mod.stepZeroView(reportOf(before)).predictors;
    assert.deepStrictEqual(rows.map((p) => [p.tool, p.genesCalled, p.genesKept]), [
      ['geneml', '42', 'not recorded'],
      ['tiberius', '38', 'not recorded'],
      ['vipsania', '43', 'not recorded'],
      ['helixer', '62', 'not recorded'],
      ['annevo', '39', 'not recorded'],
      ['metaeuk', 'evidence only', 'evidence for miniprot'],
      ['miniprot', 'evidence only', 'not recorded'],
      ['tsebra', '58', 'not recorded'],
      ['projection', '16', 'not recorded'],
      ['host_models', 'no output', 'host run failed'],
      ['starfish', 'evidence only', 'family-locus evidence'],
      ['pfam', 'evidence only', 'family-locus evidence'],
    ]);
  });

  check('no rejection is "none", an empty list of rules is never "rows"', () => {
    const view = mod.stepZeroView(reportOf({ ...golden.complete, rejected_count: 0, rejected_by_rule: [] }));
    assert.deepStrictEqual([view.rejections.state, view.rejections.note], ['none', mod.REJECTIONS_NONE]);
    const some = mod.stepZeroView(reportOf({ ...golden.complete, rejected_count: 3, rejected_by_rule: [{ rule: 'a', count: 2, reason: null }, { rule: 'b', count: 1, reason: 'x' }] }));
    assert.strictEqual(some.rejections.state, 'rows');
    assert.strictEqual(some.rejections.total, 3);
    assert.strictEqual(some.rejections.rows[0].reason, null);
  });

  check('a host that was not used says why, in the report\'s words, and lists no host line', () => {
    const host = { ...golden.complete.host_models, status: 'unavailable', reason: 'could not reach api.ncbi.nlm.nih.gov: connection refused', models_lifted: null, models_intact: null, models_in_span: null, annotation_source: null, assembly_accession: null };
    const view = mod.stepZeroView(reportOf({ ...golden.complete, host_models: host }));
    assert.strictEqual(view.host.status, 'unavailable');
    assert.strictEqual(view.host.statusWord, 'Unavailable');
    assert.strictEqual(view.host.reason, 'could not reach api.ncbi.nlm.nih.gov: connection refused');
    assert.deepStrictEqual(view.host.lines, []);
    assert.ok(view.host.meaning.includes('step is degraded'));
    const failedPlacement = mod.stepZeroView(reportOf({ ...golden.complete, host_models: { ...host, status: 'placement_failed', reason: 'identity 0.91' } }));
    assert.strictEqual(failedPlacement.host.statusWord, 'The sequence did not place on the host');
  });

  check('BGC Mining that did not read this output is said, never worded as the genes it mined', () => {
    const view = mod.stepZeroView(reportOf({ ...golden.complete, read_by_bgc_mining: false }));
    assert.strictEqual(view.readByBgcMining, false);
    assert.strictEqual(view.readNote, mod.READ_BY_NO);
    assert.ok(mod.READ_BY_NO.includes('did not read') && !mod.READ_BY_NO.includes('the genes below are the ones it mined'));
    assert.strictEqual(mod.stepZeroView(reportOf({ ...golden.complete, read_by_bgc_mining: true })).readNote, mod.READ_BY_YES);
  });

  check('a dataset with no record has no view: the Gene Prediction view is not offered for it (T808), and nothing is invented', () => {
    assert.strictEqual(mod.stepZeroView(real.unticked), null);
    assert.strictEqual(mod.stepZeroView({ metadata: {} }), null);
    assert.strictEqual(mod.stepZeroView({ metadata: { parameters: { gene_prediction: { requested: true, strategy: 'geneml', host_models: 'ncbi', offline: false, host_models_file: null, max_sequence_bp: 1192580 } } } }), null);
    assert.strictEqual(mod.stepZeroView(null), null);
    assert.strictEqual(mod.hasGenePrediction(real.unticked), false);
    assert.strictEqual(mod.stepZeroView(real.ticked).state, 'recorded');
  });

  check('the Starship components (T628) are handed to their own reader: recorded, none or not recorded, with the producer\'s error said verbatim', () => {
    assert.strictEqual(mod.stepZeroView(reportOf(golden.complete)).components.state, 'not_recorded');
    assert.strictEqual(mod.stepZeroView(reportOf({ ...golden.complete, starship_components: [] })).components.state, 'none');
    const failed = mod.stepZeroView(reportOf({ ...golden.complete, starship_components: null, starship_components_error: 'no answer' }));
    assert.ok(failed.components.note.endsWith('Reason recorded: no answer'));
    assert.strictEqual(mod.GENE_FLAG_WORDS.lesion_in_intron, 'a called lesion lies in one of its introns');
  });

  // T790: how the kept gene models are supported. The figures, the order and the grid are read from the producer's per-gene facts and verdicts (`gene_support`).
  const supportOf = (tag, patch = {}) => ({ ...support[tag], ...patch });
  const entry = (tag, agreeing, intact, weak, extra = {}) => ({
    locus_tag: tag, start: 100, end: 400, sources: ['geneml'], predictors_agreeing: agreeing, protein_alignments_intact: intact, curation: null, host_supported: false, projected: false, flags: [], weak, ...extra,
  });

  check('the support of the two real Starships: the three figures are the approved mock-ups\' numbers', () => {
    const example = mod.geneSupportView(supportOf('SSB002279.1'));
    const typical = mod.geneSupportView(supportOf('SSB000683.1'));
    assert.deepStrictEqual([example.state, example.total, example.weak, example.notWeak, example.notAssessed], ['recorded', 46, 8, 36, 2]);
    assert.deepStrictEqual([typical.state, typical.total, typical.weak, typical.notWeak, typical.notAssessed], ['recorded', 58, 12, 42, 4]);
    assert.strictEqual(example.flagSource, 'derived');
    assert.deepStrictEqual(example.predictors.map((p) => p.tool), ['geneml', 'tiberius', 'vipsania', 'helixer', 'annevo']);
    assert.strictEqual(example.genes.length, 46);
  });

  check('the genes are weakest first: weak, then the fewest predictors agreeing, then the fewest intact alignments (a count not recorded first), then the start', () => {
    for (const tag of Object.keys(support)) {
      const view = mod.geneSupportView(supportOf(tag));
      const weak = view.genes.filter((g) => g.verdict === 'weak').length;
      assert.ok(view.genes.slice(0, weak).every((g) => g.verdict === 'weak') && view.genes.slice(weak).every((g) => g.verdict !== 'weak'), `${tag}: weak genes come first`);
      const key = (g) => [g.verdict === 'weak' ? 0 : 1, g.predictorsAgreeing ?? 99, g.alignmentsIntact ?? -1, g.start];
      for (let i = 1; i < view.genes.length; i += 1) {
        const a = key(view.genes[i - 1]);
        const b = key(view.genes[i]);
        const first = a.findIndex((v, k) => v !== b[k]);
        assert.ok(first === -1 || a[first] < b[first], `${tag}: gene ${i} is not before gene ${i - 1}`);
      }
      assert.deepStrictEqual([...view.genes.map((g) => g.locusTag)].sort(), support[tag].gene_support.map((g) => g.locus_tag).sort(), `${tag}: every gene once`);
    }
  });

  check('the order breaks a tie by the predictors agreeing (a count not recorded last), the alignments (a count not recorded first) and then the start', () => {
    const order = (entries) => mod.geneSupportView({ ...support['SSB002279.1'], gene_count: entries.length, gene_support: entries }).genes.map((g) => g.locusTag);
    // not weak, one rank: 3 predictors before a count not recorded; weak before both
    assert.deepStrictEqual(order([entry('none', null, 0, null), entry('three', 3, 0, false), entry('weak', 1, 0, true)]), ['weak', 'three', 'none']);
    // not weak, the same predictors: a count of alignments not recorded before a recorded zero before more
    assert.deepStrictEqual(order([entry('two', 2, 2, false), entry('zero', 2, 0, false), entry('unknown', 2, null, null)]), ['unknown', 'zero', 'two']);
    // everything equal: by start, whatever the order they were given in
    assert.deepStrictEqual(order([entry('late', 2, 1, false, { start: 900 }), entry('early', 2, 1, false, { start: 100 }), entry('middle', 2, 1, false, { start: 500 })]), ['early', 'middle', 'late']);
  });

  check('the order and the grid of the two real Starships are those of the snapshots kept with the tests (the server\'s older answers read with the same functions)', () => {
    for (const [tag, name] of [['SSB002279.1', 'example'], ['SSB000683.1', 'typical']]) {
      const snapshot = JSON.parse(fs.readFileSync(path.join(here, 'fixtures', 'snapshots', `support_starship_${name}.json`), 'utf-8'));
      const view = mod.geneSupportView(supportOf(tag));
      const key = (g) => [g.weak ? 0 : 1, g.predictors_agreeing ?? 99, g.protein_alignments_intact ?? -1, g.start];
      const sorted = [...snapshot.genes].sort((a, b) => {
        const left = key(a);
        const right = key(b);
        const at = left.findIndex((v, i) => v !== right[i]);
        return at === -1 ? 0 : left[at] - right[at];
      });
      assert.deepStrictEqual(view.genes.map((g) => g.locusTag), sorted.map((g) => g.locus_tag), `${tag}: the mock-up's order`);
      const top = Math.max(snapshot.predictors.length, ...snapshot.genes.map((g) => g.predictors_agreeing ?? 0));
      assert.strictEqual(view.grid.rows[0].predictorsAgreeing, top, `${tag}: the grid starts at the most predictors`);
      const cell = (k, test) => { const here = snapshot.genes.filter((g) => g.predictors_agreeing === k && test(g)); return { genes: here.length, weak: here.filter((g) => g.weak).length }; };
      const tests = { none: (g) => g.protein_alignments_intact === 0, some: (g) => (g.protein_alignments_intact ?? 0) > 0, not_recorded: (g) => g.protein_alignments_intact === null };
      for (const row of view.grid.rows) view.grid.columns.forEach((column, i) => assert.deepStrictEqual(row.cells[i], cell(row.predictorsAgreeing, tests[column]), `${tag}: row ${row.predictorsAgreeing}, ${column}`));
    }
  });

  check('a gene is the producer\'s facts and verdict, renamed and not judged: a host-supported or projected gene keeps its marks, a count not recorded stays null', () => {
    const view = mod.geneSupportView({ ...support['SSB002279.1'], gene_count: 4, gene_support: [
      entry('a', 1, 0, true), entry('b', 1, null, null), entry('c', 0, 2, false, { projected: true, sources: ['homology_projected'], curation: 'homology_projected' }),
      entry('d', 1, 0, false, { host_supported: true, curation: 'host_confirmed', flags: ['single_source'] }),
    ] });
    const byTag = Object.fromEntries(view.genes.map((g) => [g.locusTag, g]));
    assert.deepStrictEqual([byTag.a.verdict, byTag.b.verdict, byTag.c.verdict, byTag.d.verdict], ['weak', 'not_assessed', 'not_weak', 'not_weak']);
    assert.deepStrictEqual([byTag.b.alignmentsIntact, byTag.b.predictorsAgreeing], [null, 1]);
    assert.deepStrictEqual([byTag.c.projected, byTag.c.curation, byTag.c.sources], [true, 'homology_projected', ['homology_projected']]);
    assert.deepStrictEqual([byTag.d.hostSupported, byTag.d.flags], [true, ['single_source']]);
    assert.deepStrictEqual([view.weak, view.notWeak, view.notAssessed, view.total], [1, 2, 1, 4]);
  });

  check('the grid tallies the same genes: predictors agreeing against intact alignments, a count not recorded in its own column and row, weak apart', () => {
    const view = mod.geneSupportView({ ...support['SSB002279.1'], gene_count: 6, gene_support: [
      entry('a', 1, 0, true), entry('b', 1, 0, true), entry('c', 1, 0, false, { host_supported: true }), entry('d', 2, 4, false), entry('e', 1, null, null), entry('f', null, 0, null),
    ] });
    assert.deepStrictEqual(view.grid.columns, ['none', 'some', 'not_recorded']);
    const rows = Object.fromEntries(view.grid.rows.map((r) => [String(r.predictorsAgreeing), r.cells]));
    assert.deepStrictEqual(view.grid.rows.map((r) => r.predictorsAgreeing), [5, 4, 3, 2, 1, 0, null], 'the most first (the answered predictors of the run), a count not recorded last');
    assert.deepStrictEqual(rows['1'], [{ genes: 3, weak: 2 }, { genes: 0, weak: 0 }, { genes: 1, weak: 0 }]);
    assert.deepStrictEqual(rows['2'], [{ genes: 0, weak: 0 }, { genes: 1, weak: 0 }, { genes: 0, weak: 0 }]);
    assert.deepStrictEqual(rows.null, [{ genes: 1, weak: 0 }, { genes: 0, weak: 0 }, { genes: 0, weak: 0 }]);
    assert.strictEqual(view.grid.largestCell, 3);
    const complete = mod.geneSupportView(supportOf('SSB000683.1'));
    assert.strictEqual(complete.grid.rows.flatMap((r) => r.cells).reduce((n, c) => n + c.genes, 0), 58, 'every gene is in one cell');
    assert.strictEqual(complete.grid.rows.flatMap((r) => r.cells).reduce((n, c) => n + c.weak, 0), 12);
    const noMissing = mod.geneSupportView({ ...support['SSB002279.1'], gene_count: 1, gene_support: [entry('a', 1, 0, true)] });
    assert.deepStrictEqual(noMissing.grid.columns, ['none', 'some']);
    assert.ok(!noMissing.grid.rows.some((r) => r.predictorsAgreeing === null), 'no row for a count nobody lacks');
  });

  check('only a predictor that answered sets the rows of the grid', () => {
    const failed = { ...support['SSB002279.1'], gene_count: 1, gene_support: [entry('a', 1, 0, true)], predictors: support['SSB002279.1'].predictors.map((p) => (p.tool === 'annevo' ? { ...p, state: 'failed' } : p)) };
    const view = mod.geneSupportView(failed);
    assert.deepStrictEqual(view.predictors.map((p) => p.tool), ['geneml', 'tiberius', 'vipsania', 'helixer']);
    assert.strictEqual(view.grid.rows[0].predictorsAgreeing, 4);
  });

  check('no list is "not recorded" for a summary that holds genes and "none" for one that holds none; a list that breaks the contract is not read', () => {
    assert.deepStrictEqual(mod.geneSupportView(withoutNew(support['SSB002279.1'])), { state: 'not_recorded', geneCount: 46 });
    assert.deepStrictEqual(mod.geneSupportView({ ...support['SSB002279.1'], gene_count: 0, gene_support: null }), { state: 'none' });
    assert.deepStrictEqual(mod.geneSupportView({ ...support['SSB002279.1'], gene_support: 'x' }), { state: 'not_recorded', geneCount: 46 });
    const broken = [entry('a', 1, 0, true), { ...entry('b', 1, 0, false), weak: 'yes' }];
    assert.deepStrictEqual(mod.geneSupportView({ ...support['SSB002279.1'], gene_count: 2, gene_support: broken }), { state: 'not_recorded', geneCount: 2 });
    assert.deepStrictEqual(mod.geneSupportView({ ...support['SSB002279.1'], gene_count: 1, gene_support: [{ ...entry('a', 1, 0, true), predictors_agreeing: -1 }] }), { state: 'not_recorded', geneCount: 1 });
    assert.deepStrictEqual(mod.geneSupportView(null), { state: 'not_recorded', geneCount: null });
    assert.strictEqual(mod.geneSupportView({ ...support['SSB002279.1'], weak_flag_source: undefined }).flagSource, null);
    assert.strictEqual(mod.geneSupportView({ ...support['SSB002279.1'], weak_flag_source: 'recorded' }).flagSource, 'recorded');
  });

  check('the models of the evidence tools are the run record\'s counts, never genes, and "not recorded" is null', () => {
    const rows = Object.fromEntries(mod.stepZeroView(reportOf(support['SSB002279.1'])).predictors.map((p) => [p.tool, p.evidenceModels]));
    assert.strictEqual(rows.metaeuk, 68);
    assert.strictEqual(rows.miniprot, 79);
    assert.ok(Object.entries(rows).filter(([tool]) => !['metaeuk', 'miniprot'].includes(tool)).every(([, n]) => n === null));
    const typical = Object.fromEntries(mod.stepZeroView(reportOf(support['SSB000683.1'])).predictors.map((p) => [p.tool, p.evidenceModels]));
    assert.deepStrictEqual([typical.metaeuk, typical.miniprot], [61, 41]);
    const older = Object.fromEntries(mod.stepZeroView(reportOf(withoutNew(support['SSB002279.1']))).predictors.map((p) => [p.tool, p.evidenceModels]));
    assert.ok(Object.values(older).every((n) => n === null), 'a summary written before T790 records none');
    const zero = mod.stepZeroView(reportOf({ ...support['SSB002279.1'], predictors: support['SSB002279.1'].predictors.map((p) => (p.tool === 'metaeuk' ? { ...p, evidence_models: 0 } : p)) })).predictors.find((p) => p.tool === 'metaeuk');
    assert.strictEqual(zero.evidenceModels, 0, 'a recorded zero is a zero');
  });

  check('the golden summaries carry the support the producer derived (the complete report: one weak gene, one not assessed, one proposed by no predictor)', () => {
    const view = mod.geneSupportView(golden.complete);
    assert.deepStrictEqual([view.state, view.total, view.weak, view.notWeak, view.notAssessed, view.flagSource], ['recorded', 5, 1, 3, 1, 'derived']);
    assert.deepStrictEqual(mod.geneSupportView(golden.zero_genes), { state: 'none' });
    assert.deepStrictEqual(Object.fromEntries(mod.stepZeroView(reportOf(golden.complete)).predictors.map((p) => [p.tool, p.evidenceModels])).metaeuk, 12);
  });

  check('a curation kind the page has no words for is printed as recorded', () => {
    const view = mod.stepZeroView(reportOf({ ...golden.complete, curation_by_kind: { future_kind: 2 } }));
    assert.deepStrictEqual(view.curation, { state: 'lines', lines: [{ kind: 'future_kind', words: 'future_kind', count: 2 }] });
  });

  check('a strategy and a role the page has no name for are printed as recorded', () => {
    assert.strictEqual(mod.strategyName('geneml'), 'geneML alone');
    assert.strictEqual(mod.strategyName('vipsania'), 'vipsania');
    const odd = { ...golden.complete, strategy: 'vipsania', predictors: [{ ...golden.complete.predictors[0], role: 'new_role', state: 'new_state' }] };
    const row = mod.stepZeroView(reportOf(odd)).predictors[0];
    assert.deepStrictEqual([row.role, row.state], ['new_role', 'new_state']);
  });

  // T815: every source of a kept gene and the final gene set, in the figure of the Starship dashboard
  check('the stages of the strategy are the producer\'s, in its order', () => {
    const match = genesPerTool.match(/GENE_STAGES: tuple\[str, \.\.\.\] = \(([^)]*)\)/);
    assert.ok(match, 'genes_per_tool.GENE_STAGES');
    assert.deepStrictEqual([...mod.GENE_STAGES], [...match[1].matchAll(/"([a-z_]+)"/g)].map((m) => m[1]));
  });
  check('the figure has the four parts, the evidence loci and the final gene set of SSB002279.1', () => {
    const view = mod.toolBars(support['SSB002279.1']);
    const of = (label) => view.groups.find((g) => g.label === label)?.bars.map((b) => [b.kind, b.value]);
    assert.deepStrictEqual(of('starfish'), [['evidence', 3]]);
    assert.deepStrictEqual(of('Pfam'), [['evidence', 31]]);
    assert.deepStrictEqual(of('Rescue'), [['kept', 13]]);
    assert.deepStrictEqual(of('Family domains'), [['kept', 2]]);
    assert.deepStrictEqual(of('Kept genes'), [['final', 46]]);
    assert.deepStrictEqual([...new Set(view.groups.map((g) => g.section))], ['predictors', 'evidence', 'combination', 'final']);
    assert.deepStrictEqual(view.groups.filter((g) => g.sectionFirst).map((g) => g.section), ['predictors', 'evidence', 'combination', 'final']);
  });
  check('the kept genes of the combination add up to the final gene set, in the order the strategy runs it', () => {
    for (const tag of ['SSB002279.1', 'SSB000683.1']) {
      const view = mod.toolBars(support[tag]);
      const kept = view.groups.filter((g) => g.section === 'combination').flatMap((g) => g.bars.filter((b) => b.kind === 'kept').map((b) => b.value));
      assert.strictEqual(kept.reduce((a, b) => a + b, 0), support[tag].gene_count, tag);
      assert.strictEqual(view.groups.at(-1).bars[0].value, support[tag].gene_count, tag);
    }
    assert.deepStrictEqual(mod.toolBars(support['SSB000683.1']).groups.filter((g) => g.section === 'combination').map((g) => g.label), ['TSEBRA', 'Host models', 'Rescue', 'Projection', 'Family domains']);
  });
  check('the final bar names the stages that gave genes, and a summary with no stage names none', () => {
    assert.strictEqual(
      mod.toolBars(support['SSB000683.1']).groups.at(-1).bars[0].title,
      "Final gene set: 58 kept genes: 31 from TSEBRA's consensus, 10 from the host-genome models, 12 from the rescue, 1 from the related-species projection, 4 from the family-domain choice",
    );
    assert.strictEqual(
      mod.toolBars(support['SSB002279.1']).groups.at(-1).bars[0].title,
      "Final gene set: 46 kept genes: 29 from TSEBRA's consensus, 13 from the rescue, 2 from the related-species projection, 2 from the family-domain choice",
      'a stage that gave no gene (the host-genome models of SSB002279.1, which failed) is not named',
    );
    const older = { ...support['SSB002279.1'], genes_by_stage: undefined, predictors: support['SSB002279.1'].predictors.map(({ evidence_loci, ...rest }) => rest) };
    const view = mod.toolBars(older);
    assert.strictEqual(view.groups.at(-1).bars[0].title, 'Final gene set: 46 kept genes');
    assert.deepStrictEqual(view.groups.map((g) => g.label).filter((l) => ['Rescue', 'Family domains', 'starfish', 'Pfam'].includes(l)), [], 'no bar for a count not recorded');
    assert.deepStrictEqual(view.groups.find((g) => g.label === 'TSEBRA').bars.map((b) => [b.kind, b.value]), [['proposed', 41], ['kept', 29]], 'the consensus keeps its own genes_kept');
  });
  check('a recorded stage count is the kept bar of its stage, not the tool\'s own count', () => {
    const moved = { ...support['SSB002279.1'], genes_by_stage: { ...support['SSB002279.1'].genes_by_stage, consensus: 28, rescue: 14 } };
    assert.deepStrictEqual(mod.toolBars(moved).groups.find((g) => g.label === 'TSEBRA').bars.map((b) => [b.kind, b.value]), [['proposed', 41], ['kept', 28]]);
  });
  check('a stage count that is no whole number is not recorded', () => {
    const broken = { ...support['SSB002279.1'], genes_by_stage: { ...support['SSB002279.1'].genes_by_stage, rescue: -1, family_domain_choice: 2.5 } };
    const labels = mod.toolBars(broken).groups.map((g) => g.label);
    assert.ok(!labels.includes('Rescue') && !labels.includes('Family domains'));
  });

  return wrong;
}

describe('Gene Prediction in the web: one reader, the producer\'s words, the real records (T553)', () => {
  it('holds on the real module', () => {
    assert.deepStrictEqual(battery(gp), []);
  });

  it('is built from real records: the ticked job\'s dataset records the hand-off, the unticked one has no Gene Prediction record at all', () => {
    assert.strictEqual(real.ticked.metadata.input_from_step, 'gene_prediction');
    assert.strictEqual(real.ticked.metadata.gene_prediction.read_by_bgc_mining, true);
    assert.strictEqual(real.ticked.metadata.step_status.gene_prediction.level, 'complete');
    assert.deepStrictEqual(real.unticked.metadata.parameters.gene_prediction, { requested: false });
    assert.strictEqual(real.unticked.metadata.gene_prediction, undefined);
    assert.ok(!JSON.stringify(real).includes('/private/') && !JSON.stringify(real).includes('/Users/'), 'no path of this machine');
  });

  it('keeps no sentence of the producer that the dictionary or the guide does not hold', () => {
    const dictionary = read('docs', 'data_dictionary.md');
    for (const word of Object.keys(gp.HOST_STATUS_WORDS)) assert.ok(dictionary.includes(`\`${word}\``), `data dictionary §14 names the host status ${word}`);
    const guide = read('docs', 'gene_prediction.md');
    assert.ok(guide.includes(gp.NETWORK_NOTE), 'docs/gene_prediction.md quotes the network note');
  });
});

describe('The battery can fail: mutated copies of utils/genePrediction.ts disagree with it (T553)', () => {
  const source = fs.readFileSync(path.join(here, '..', 'utils', 'genePrediction.ts'), 'utf-8');
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'funsuite-geneprediction-'));
  // the copy imports its sibling by a relative path: put the step catalogue beside it
  fs.copyFileSync(path.join(here, '..', 'utils', 'steps.ts'), path.join(dir, 'steps.ts'));
  fs.copyFileSync(path.join(here, '..', 'utils', 'sampleKind.ts'), path.join(dir, 'sampleKind.ts'));
  after(() => fs.rmSync(dir, { recursive: true, force: true }));
  let n = 0;
  const load = async (from, to) => {
    assert.ok(source.includes(from), `mutation anchor missing: ${from} (utils/genePrediction.ts no longer has this shape)`);
    const file = path.join(dir, `mutant-${n++}.ts`);
    // T628: the reader hands the Starship components to its sibling `starshipComponents.ts`, which the copy names by its absolute address
    const sibling = pathToFileURL(path.join(here, '..', 'utils', 'starshipComponents.ts')).href;
    fs.writeFileSync(file, source.replace(from, to).replace("from './starshipComponents.ts'", `from '${sibling}'`));
    return import(pathToFileURL(file).href);
  };
  const MUTANTS = [
    ['a summary with no strategy is read', "text(raw.strategy) === null ||\n", ''],
    ['a summary whose tools are no list is read', '!Array.isArray(raw.predictors)', 'false'],
    ['the network note is shortened', "'This is the one place FunSuite downloads at run time. Each answer", "'Each answer"],
    ['a status gets another word', "  unavailable: 'Unavailable',", "  unavailable: 'Offline',"],
    ['an absent rejection count is "none"', "if (summary.rejected_count === undefined || summary.rejected_by_rule === undefined) return { state: 'not_recorded', note: REJECTIONS_NOT_RECORDED };", "if (summary.rejected_count === undefined || summary.rejected_by_rule === undefined) return { state: 'none', note: REJECTIONS_NONE };"],
    ['no rejection is a table with no row', "if (summary.rejected_count === 0) return { state: 'none', note: REJECTIONS_NONE };", ''],
    ['a summary with no host field is "not asked"', "if (summary.host_models === undefined) return { state: 'not_recorded', note: HOST_NOT_RECORDED };", "if (summary.host_models === undefined) return { state: 'not_asked', note: HOST_NOT_ASKED };"],
    ['a null host record is "not recorded"', "if (summary.host_models === null) return { state: 'not_asked', note: HOST_NOT_ASKED };", "if (summary.host_models === null) return { state: 'not_recorded', note: HOST_NOT_RECORDED };"],
    ['an offline run is worded as online', 'if (host.offline) {', 'if (false) {'],
    ['the requests of an online run are not counted', "return `Online: ${plural(made, 'request was', 'requests were')} made to NCBI and ${plural(cached, 'answer was', 'answers were')} read from the server's cache.`;", "return 'Online.';"],
    ['an unavailable host lists host lines', "if (host.status === 'used') {", "if (true) {"],
    ['the reason is dropped', "    reason: host.reason,\n    lines,", "    reason: null,\n    lines,"],
    ['BGC Mining is said to have read an output it did not', "const readNote = summary.read_by_bgc_mining === true ? READ_BY_YES : summary.read_by_bgc_mining === false ? READ_BY_NO : READ_NOT_COMPARED;", "const readNote = summary.read_by_bgc_mining === false ? READ_BY_YES : summary.read_by_bgc_mining === true ? READ_BY_YES : READ_NOT_COMPARED;"],
    ['a comparison that was not made is "no"', "readByBgcMining: summary.read_by_bgc_mining ?? null,", "readByBgcMining: summary.read_by_bgc_mining ?? false,"],
    ['zero genes is not a result', "const noGene = summary.flags.includes('no_gene_predicted');", "const noGene = false;"],
    ['a tool with no count shows a zero', "  if (isCount(run.genes_called)) return thousands(run.genes_called);\n  return EVIDENCE_ROLES.has(run.role) ? EVIDENCE_ONLY_WORDS : NOT_RECORDED_WORDS;", "  if (isCount(run.genes_called)) return thousands(run.genes_called);\n  return '0';"],
    ['a role with no model to count is "not applicable"', "  return EVIDENCE_ROLES.has(run.role) ? EVIDENCE_ONLY_WORDS : NOT_RECORDED_WORDS;\n}\n\n/** What the host", "  return 'not applicable';\n}\n\n/** What the host"],
    ['the models of every role but a predictor are not shown', "  if (isCount(run.genes_called)) return thousands(run.genes_called);", "  if (run.role === 'predictor' && isCount(run.genes_called)) return thousands(run.genes_called);"],
    ['the genes kept are the genes proposed', "  if (isCount(kept)) return thousands(kept);\n  if (run.tool === 'metaeuk')", "  if (isCount(run.genes_called)) return thousands(run.genes_called);\n  if (run.tool === 'metaeuk')"],
    ['a kept-gene count that is not recorded shows a zero', "  if (run.tool === 'metaeuk') return METAEUK_KEPT_WORDS;\n  if (FAMILY_ROLES.has(run.role)) return FAMILY_KEPT_WORDS;\n  return EVIDENCE_ROLES.has(run.role) ? EVIDENCE_ONLY_WORDS : NOT_RECORDED_WORDS;", "  if (run.tool === 'metaeuk') return METAEUK_KEPT_WORDS;\n  if (FAMILY_ROLES.has(run.role)) return FAMILY_KEPT_WORDS;\n  return '0';"],
    ['miniprot prints the genes kept, not the genes supported', "if (run.tool === 'miniprot') return isCount(supported) ? `${thousands(supported)} supported` : NOT_RECORDED_WORDS;", "if (run.tool === 'miniprot') return isCount(kept) ? `${thousands(kept)} supported` : NOT_RECORDED_WORDS;"],
    ['miniprot supports nothing it does not record', "isCount(supported) ? `${thousands(supported)} supported` : NOT_RECORDED_WORDS;", "isCount(supported) ? `${thousands(supported)} supported` : '0 supported';"],
    ['MetaEuk is said to give genes', "export const METAEUK_KEPT_WORDS = 'evidence for miniprot';", "export const METAEUK_KEPT_WORDS = 'no gene';"],
    ['the family finder and the domain scan are said to give genes', "export const FAMILY_KEPT_WORDS = 'family-locus evidence';", "export const FAMILY_KEPT_WORDS = 'family genes';"],
    ['the Pfam scan has no words of its own', "  if (FAMILY_ROLES.has(run.role)) return FAMILY_KEPT_WORDS;\n", ""],
    ['the host count is one number', "`${thousands(kept)} from the host, ${thousands(supported)} supported`", "`${thousands(kept)} from the host`"],
    ['a failed host run is "no output"', "run.role === 'host_curation' ? HOST_RUN_FAILED_WORDS : NO_OUTPUT_WORDS", "NO_OUTPUT_WORDS"],
    ['a host that was not found is a zero', "    return host?.status === 'used' ? NOT_RECORDED_WORDS : noHostGenesWords(host);", "    return host?.status === 'used' ? NOT_RECORDED_WORDS : '0 from the host, 0 supported';"],
    ['a host with no sequence is a failure', "    case 'placement_failed':\n      return 'no sequenced host';", "    case 'placement_failed':\n      return HOST_RUN_FAILED_WORDS;"],
    ['a tool that was not asked has a count', "  if (run.state === 'not_requested') return NOT_ASKED_WORDS;\n  const kept = run.genes_kept;", "  const kept = run.genes_kept;"],
    ['a tool that failed has a count', "  if (run.state === 'failed') return run.role === 'host_curation' ? HOST_RUN_FAILED_WORDS : NO_OUTPUT_WORDS;\n  if (run.state === 'not_requested') return NOT_ASKED_WORDS;\n  const kept", "  const kept"],
    ['the table is built without the kept genes', "    genesKept: genesKeptWords(run, summary.host_models),", "    genesKept: '',"],
    ['an unknown strategy gets a made-up name', 'export const strategyName = (strategy: string): string => STRATEGY_NAMES[strategy] ?? strategy;', "export const strategyName = (strategy: string): string => STRATEGY_NAMES[strategy] ?? 'Combined';"],
    ['the Starship components of the summary are not handed over', 'components: starshipComponentsView(summary.starship_components, summary.starship_components_error),', 'components: starshipComponentsView(undefined, null),'],
    ['the producer\'s reason for no components is not handed over', 'components: starshipComponentsView(summary.starship_components, summary.starship_components_error),', 'components: starshipComponentsView(summary.starship_components, null),'],
    ['the intron lesion flag is worded as the single-source one', "  lesion_in_intron: 'a called lesion lies in one of its introns',", "  lesion_in_intron: 'the only predictor with a model here',"],
    ['a curation event the page has no words for is dropped', "words: CURATION_WORDS[kind] ?? kind", "words: CURATION_WORDS[kind] ?? ''"],
    // T790: the support figure
    ['a weak gene is not put first', "row.verdict === 'weak' ? 0 : 1, row.predictorsAgreeing", "1, row.predictorsAgreeing"],
    ['a count not recorded sorts as the most predictors', "row.predictorsAgreeing ?? 99", "row.predictorsAgreeing ?? -1"],
    ['a count of alignments not recorded sorts last', "row.alignmentsIntact ?? -1", "row.alignmentsIntact ?? 99"],
    ['genes of one rank are not ordered by their start', "row.alignmentsIntact ?? -1, row.start]", "row.alignmentsIntact ?? -1, 0]"],
    ['a gene not assessed is weak', "weak === true ? 'weak' : weak === false ? 'not_weak' : 'not_assessed'", "weak === false ? 'not_weak' : 'weak'"],
    ['a gene not assessed is not weak', "weak === true ? 'weak' : weak === false ? 'not_weak' : 'not_assessed'", "weak === true ? 'weak' : 'not_weak'"],
    ['the genes not assessed are counted as not weak', "notWeak: genes.length - weak - notAssessed,", "notWeak: genes.length - weak,"],
    ['the figures count the verdicts the wrong way', "const weak = genes.filter((gene) => gene.verdict === 'weak').length;", "const weak = genes.filter((gene) => gene.verdict !== 'not_weak').length;"],
    ['a predictor that failed sets the rows of the grid', "run.role === 'predictor' && run.state === 'answered'", "run.role === 'predictor'"],
    ['the grid has no column for a count not recorded', "genes.some((gene) => gene.alignmentsIntact === null) ? ['none', 'some', 'not_recorded'] : ['none', 'some']", "['none', 'some']"],
    ['the grid has a column nobody needs', "genes.some((gene) => gene.alignmentsIntact === null) ? ['none', 'some', 'not_recorded'] : ['none', 'some']", "['none', 'some', 'not_recorded']"],
    ['a count not recorded is a zero in the grid', "column === 'none' ? gene.alignmentsIntact === 0 :", "column === 'none' ? (gene.alignmentsIntact ?? 0) === 0 :"],
    ['the grid has no row for a count not recorded', "if (genes.some((gene) => gene.predictorsAgreeing === null)) levels.push(null);", ""],
    ['the grid starts below the most predictors', "Array.from({ length: top + 1 }, (_, i) => top - i)", "Array.from({ length: top }, (_, i) => top - 1 - i)"],
    ['a cell counts the weak genes wrong', "weak: here.filter((gene) => gene.verdict === 'weak').length }", "weak: here.length }"],
    ['a summary with no list is read as no gene', "return summary.gene_count === 0 ? { state: 'none' } : { state: 'not_recorded', geneCount: summary.gene_count };", "return { state: 'none' };"],
    ['a summary with no gene is "not recorded"', "return summary.gene_count === 0 ? { state: 'none' } : { state: 'not_recorded', geneCount: summary.gene_count };", "return { state: 'not_recorded', geneCount: summary.gene_count };"],
    ['a list with a broken entry is read', "entries.some((entry) => entry === null)", "false"],
    ['a count not recorded makes the whole list unreadable', "const optionalCount = (value: unknown): number | null | undefined => (value === null ? null : count(value) ?? undefined);", "const optionalCount = (value: unknown): number | null | undefined => count(value) ?? undefined;"],
    ['the source of the flag is not handed over', "flagSource: summary.weak_flag_source ?? null,", "flagSource: null,"],
    ['the models of an evidence tool are read as genes kept', "evidenceModels: isCount(run.evidence_models) ? run.evidence_models : null,", "evidenceModels: isCount(run.genes_kept) ? run.genes_kept : null,"],
    ['a model count not recorded is a zero', "evidenceModels: isCount(run.evidence_models) ? run.evidence_models : null,", "evidenceModels: isCount(run.evidence_models) ? run.evidence_models : 0,"],
    ['T815: a stage count not recorded is a zero', "const value = summary.genes_by_stage?.[stage];\n  return isCount(value) ? value : null;", "const value = summary.genes_by_stage?.[stage];\n  return isCount(value) ? value : 0;"],
    ['T815: the rescue is left out of the figure', "if (consensus !== null && rescued !== null) {", "if (false) {"],
    ['T815: the family-domain choice is left out of the figure', "if (consensus !== null && chosen !== null) {", "if (false) {"],
    ['T815: the stage counts are not read for the consensus', "=> stageCount(summary, stage) ?? (", "=> null ?? ("],
    ['T815: the final gene set is the consensus count', "bars: [{ value: total, kind: 'final',", "bars: [{ value: stageCount(summary, 'consensus') ?? total, kind: 'final',"],
    ['T815: the loci of starfish are not drawn', "['family_finder', 'starfish', 'family loci of the six Starship families'],", ""],
    ['T815: a stage with no gene is named in the final bar', "return n !== null && n > 0 ? [", "return n !== null ? ["],
    ['T815: no part but the first starts a section', "sectionFirst: i === 0 || groups[i - 1].section !== group.section", "sectionFirst: i === 0"],
    ['T815: the host models come after the rescue', "export const GENE_STAGES: readonly GeneStage[] = ['consensus', 'host_model', 'rescue',", "export const GENE_STAGES: readonly GeneStage[] = ['consensus', 'rescue', 'host_model',"],
  ];
  for (const [name, from, to] of MUTANTS) {
    it(`notices: ${name}`, async () => {
      const mod = await load(from, to);
      let found;
      try {
        found = battery(mod);
      } catch (error) {
        found = [`the checks stopped: ${error.message}`];
      }
      assert.ok(found.length > 0, `the mutant "${name}" passed every check`);
    });
  }
});
