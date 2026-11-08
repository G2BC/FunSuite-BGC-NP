// T432 (board decision 52, the user's rule of 2026-10-22: "when a tool as classyfire is not able to run. This information must be shown in the
// web interface. do not show empty frontend components."): BGC Annotate's page and tab say which annotator failed, was not requested or ran
// without all its tools, with the reason the report records, and draw no empty component.
//
// The records are REAL. `annotateStates.scenarios.json` holds, for six results trees, the dataset the server serves (`GET /api/results`, the merge
// of this branch, so `metadata.bgc_annotate` is the digest of the real report's tool runs) cut to three clusters (BGC_002, BGC_004, BGC_005):
//   normal            all 13 annotators but the opt-in cupp (a real `funsuite bgc-annotate`, Phobius not installed: the report records it as not requested)
//   noann             a run with an empty --annotators list: no annotator ran
//   mixed             six annotators ran, seven were not listed
//   failed            a real run in which merops FAILED: its DIAMOND database file was zeroed at its recorded size (so the pre-flight passed), the
//                     report records DIAMOND's own error; context_ingest and tcdb ran, the rest were not listed
//   reconcile_failed  DERIVED from `failed` (an edit of the report, validated by `BgcAnnotateReport`): reconciliation's own run failed, so there is
//                     no summary (no real tool breaks it; `runner._reconcile` writes exactly this record when `reconcile` raises)
//   norecord          the same sample with no BGC Annotate report: no tool-run record, no summary
// Like `resultStates.test.mjs` it renders the real components through Vite's `ssrLoadModule` and reads the HTML for what a person would see.
import { after, before, describe, it } from 'node:test';
import assert from 'node:assert';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

import { createServer } from 'vite';
import React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { emptyComponents, fullText, parseHtml } from './htmlReader.mjs';
import {
  ANNOTATORS,
  ANNOTATOR_NO_REASON_RECORDED,
  ANNOTATE_STATES_NOT_RECORDED,
  ANNOTATION_NO_REPORT_FOUND,
  annotateColumnShown,
  annotationCellSays,
  annotationCell,
  hasAnnotatorFailures,
  BGC_LEVEL_ANNOTATORS,
  OPT_IN_ANNOTATORS,
  annotationAbsenceNote,
  annotationShortCause,
  annotatorNotRun,
  annotatorState,
  annotatorStateGroups,
  bgcAnnotateStates,
  bgcLevelStates,
  geneColumns,
  hasAnnotateStatesToSay,
  optInLeftOut,
  splitNotRun,
} from '../utils/annotationRecord.ts';

const here = path.dirname(fileURLToPath(import.meta.url));
const repoRoot = path.resolve(here, '..', '..', '..');
const webRoot = path.resolve(here, '..', '..');
const scenarios = JSON.parse(fs.readFileSync(path.join(here, 'annotateStates.scenarios.json'), 'utf-8'));
const states = (name) => bgcAnnotateStates(scenarios[name].metadata);
const recordedRuns = (name) => scenarios[name].metadata.bgc_annotate?.tool_runs ?? [];
const bgcOf = (name, id) => scenarios[name].bgcs.find((b) => b.consolidated_id.startsWith(id));
const RECORDED_REASONS = (name) => recordedRuns(name).filter((r) => r.status !== 'done').map((r) => r.reason);

// ------------------------------------------------------------------------------------------------------------------------------
// The reader: utils/annotationRecord.ts `bgcAnnotateStates` (pure)
// ------------------------------------------------------------------------------------------------------------------------------
describe('The dataset records how BGC Annotate\'s run ended and the reader words it without inferring anything (T432)', () => {
  it('reads a real failed annotator with DIAMOND\'s own error, once, first', () => {
    const view = states('failed');
    assert.strictEqual(view.state, 'recorded');
    const merops = annotatorState(view, 'merops');
    assert.strictEqual(merops.kind, 'failed');
    assert.strictEqual(merops.word, 'Failed');
    assert.match(merops.notRun[0].reason, /DIAMOND blastp on MEROPS failed \(exit 1\)/);
    const groups = annotatorStateGroups(view);
    assert.strictEqual(groups[0].kind, 'failed', 'failures come first');
    assert.deepStrictEqual(groups[0].members.map((m) => m.annotator), ['merops']);
    assert.strictEqual(groups[0].reason, recordedRuns('failed').find((r) => r.annotator === 'merops').reason, 'the report\'s text, unchanged');
    assert.strictEqual(annotatorState(view, 'context_ingest').kind, 'ran');
    assert.strictEqual(annotatorState(view, 'tcdb').kind, 'ran');
  });

  it('puts the annotators the run did not list in ONE group with the one reason, and leaves the opt-in cupp out of the rows', () => {
    const groups = annotatorStateGroups(states('failed'));
    assert.strictEqual(groups.length, 2);
    assert.strictEqual(groups[1].kind, 'not_requested');
    assert.deepStrictEqual(groups[1].members.map((m) => m.annotator), ['antismash_harvest', 'interproscan_ingest', 'reference_homology', 'eggnog_mapper', 'dbcan', 'localization', 'transcription_factors', 'catalytic_integrity', 'p450'], 'the vocabulary\'s order');
    assert.match(groups[1].reason, /^not in this run's annotator list \(/);
    assert.ok(!groups.some((g) => g.members.some((m) => m.annotator === 'cupp')), 'cupp is no row');
    const optIn = optInLeftOut(states('failed'));
    assert.deepStrictEqual(optIn.map((o) => [o.annotator, o.tool]), [['cupp', 'CUPP']]);
    assert.match(optIn[0].reason, /^opt-in, not asked for: funsuite bgc-annotate --cupp/);
  });

  it('hands on the producer\'s own reason of a default annotator with a switch of its own, and of one whose BGC Mining input is missing, unchanged (T527, T436 item 2)', () => {
    // `annotateStates.switchReasons.json` is what `runner.not_requested_reason` writes (tests/test_not_requested_reason.py keeps it equal); the web adds no word of its own
    const reasons = JSON.parse(fs.readFileSync(path.join(here, 'annotateStates.switchReasons.json'), 'utf-8'));
    assert.match(reasons.ec_predictor_hitec, /--no-hitec, bgc_annotate\.hitec\.enabled: false in the config, or a web job's hitec: false \(the launcher's "Predict EC numbers with HIT-EC" box\)$/);
    assert.match(reasons.contp, /--no-contp, bgc_annotate\.contp\.enabled: false in the config, or a web job's contp: false \(the launcher's "Vote for transporters with ConTP" box\)$/);
    assert.match(reasons.antismash_harvest_without_antismash, /BGC Mining's antismash, which is not among this job's BGC Mining tools \(fbgm, funbgcex\)/);
    const metadata = structuredClone(scenarios.failed.metadata);
    const runs = metadata.bgc_annotate.tool_runs;
    const generic = runs.find((r) => r.annotator === 'antismash_harvest').reason;
    runs.find((r) => r.annotator === 'antismash_harvest').reason = reasons.antismash_harvest_without_antismash;
    runs.push({ annotator: 'ec_predictor_hitec', tool: 'HIT-EC', status: 'not_requested', reason: reasons.ec_predictor_hitec, tool_version: null, keys_searched: null, keys_with_rows: null });
    runs.push({ annotator: 'contp', tool: 'ConTP', status: 'not_requested', reason: reasons.contp, tool_version: null, keys_searched: null, keys_with_rows: null });
    const groups = annotatorStateGroups(bgcAnnotateStates(metadata));
    const byReason = new Map(groups.map((g) => [g.reason, g.members.map((m) => m.annotator)]));
    assert.deepStrictEqual(byReason.get(reasons.ec_predictor_hitec), ['ec_predictor_hitec'], 'HIT-EC is told apart by the switch the producer names');
    assert.deepStrictEqual(byReason.get(reasons.contp), ['contp']);
    assert.deepStrictEqual(byReason.get(reasons.antismash_harvest_without_antismash), ['antismash_harvest']);
    assert.ok(byReason.get(generic).length >= 8 && !byReason.get(generic).includes('antismash_harvest'), 'the other unlisted annotators keep the generic sentence, byte for byte');
    assert.strictEqual(groups.filter((g) => g.kind === 'not_requested').length, 4, 'one group a distinct recorded reason: the web groups, it never rewrites');
  });

  it('names the tool of an annotator that ran without it (Phobius is not installed on this host: the report records it as not requested)', () => {
    const view = states('normal');
    const localization = annotatorState(view, 'localization');
    assert.strictEqual(localization.kind, 'partial');
    assert.strictEqual(localization.word, 'Partly ran');
    assert.deepStrictEqual(localization.notRun.map((t) => t.tool), ['Phobius']);
    const groups = annotatorStateGroups(view);
    assert.strictEqual(groups.length, 1);
    assert.deepStrictEqual(groups[0].members, [{ annotator: 'localization', tool: 'Phobius', label: 'localization / Phobius', partial: true }]);
    assert.match(groups[0].reason, /Phobius: not installed/);
    assert.strictEqual(annotatorState(view, 'eggnog_mapper').kind, 'ran');
  });

  it('says a run that ran no annotator, annotator by annotator, and groups the twelve reasons into one', () => {
    const view = states('noann');
    assert.strictEqual(view.reportStatus, 'no_annotator_run');
    assert.strictEqual(view.annotators.filter((a) => a.kind === 'not_requested').length, 12);
    const groups = annotatorStateGroups(view);
    assert.strictEqual(groups.length, 1);
    assert.strictEqual(groups[0].members.length, 12);
    assert.strictEqual(hasAnnotateStatesToSay(view), true);
  });

  it('reads reconciliation\'s failure with its reason: the dataset then has no summary', () => {
    const view = states('reconcile_failed');
    assert.strictEqual(view.reconciliation.state, 'failed');
    assert.strictEqual(view.reconciliation.reason, recordedRuns('reconcile_failed').find((r) => r.annotator === 'annotation_reconcile').reason);
    assert.match(annotationAbsenceNote(view, 'not_in_dataset', 'FALLBACK'), /reconciliation, which writes them, failed\. Reason recorded: reconciliation failed: ValueError/);
    assert.match(annotationShortCause(view, 'not_in_dataset'), /reconciliation failed/);
    assert.strictEqual(states('failed').reconciliation.state, 'done');
  });

  it('names no cause where the dataset records none (no report, or a file written before the record)', () => {
    const none = states('norecord');
    assert.strictEqual(none.state, 'not_recorded');
    assert.strictEqual(none.note, ANNOTATE_STATES_NOT_RECORDED);
    assert.strictEqual(none.served, false);
    assert.strictEqual(annotationAbsenceNote(none, 'not_in_dataset', 'FALLBACK'), 'FALLBACK', 'a dataset opened from a file keeps the fixed sentence');
    // the server's answer for a sample with no report: the merge writes the record whenever a report exists, so there is none
    const served = bgcAnnotateStates(scenarios.norecord.metadata, true);
    assert.strictEqual(served.state, 'not_recorded');
    assert.strictEqual(served.served, true);
    assert.strictEqual(annotationAbsenceNote(served, 'not_in_dataset', 'FALLBACK'), ANNOTATION_NO_REPORT_FOUND);
    assert.strictEqual(annotationAbsenceNote(served, 'no_annotator', 'FALLBACK'), 'FALLBACK');
    assert.strictEqual(annotationShortCause(served, 'not_in_dataset'), 'the server found no BGC Annotate report for this sample');
    assert.strictEqual(bgcAnnotateStates(scenarios.failed.metadata, true).state, 'recorded', 'a recorded run is said whatever the source');
    assert.deepStrictEqual(annotatorStateGroups(none), []);
    assert.deepStrictEqual(optInLeftOut(none), []);
    assert.strictEqual(hasAnnotateStatesToSay(none), false);
    assert.deepStrictEqual(annotatorNotRun(none, 'catalytic_integrity'), { state: 'not_recorded' });
    for (const raw of [undefined, null, {}, { bgc_annotate: null }, { bgc_annotate: {} }, { bgc_annotate: { tool_runs: 'x' } }, 'text', 3]) {
      assert.strictEqual(bgcAnnotateStates(raw).state, 'not_recorded', JSON.stringify(raw));
    }
    // an annotator the record does not list is not "failed": it has no state
    assert.strictEqual(annotatorState(states('mixed'), 'cupp'), null);
    assert.deepStrictEqual(annotatorNotRun(states('mixed'), 'cupp'), { state: 'not_recorded' });
  });

  it('drops an entry that is not what the server writes, and a reason the record leaves out is said so', () => {
    const view = bgcAnnotateStates({
      bgc_annotate: {
        status: 'annotated',
        tool_runs: [
          { annotator: 'dbcan', tool: 'run_dbcan', status: 'failed' },
          { annotator: 'merops', tool: 'DIAMOND', status: 'exploded', reason: 'x' },
          { tool: 'DIAMOND', status: 'done' },
          { annotator: 'tcdb', status: 'done' },
          'junk',
        ],
      },
    });
    assert.deepStrictEqual(view.annotators.map((a) => a.annotator), ['dbcan']);
    assert.strictEqual(view.annotators[0].notRun[0].reason, ANNOTATOR_NO_REASON_RECORDED);
    assert.strictEqual(ANNOTATOR_NO_REASON_RECORDED, 'The record gives no reason.');
  });

  it('says the summaries the merge could not place, with the first and the counts', () => {
    const view = bgcAnnotateStates({ bgc_annotate: { status: 'annotated', tool_runs: [], not_placed: { bgcs: 1, genes: 2, first: 'BGC_009_X' } } });
    assert.strictEqual(view.notPlaced.words, "BGC Annotate's report names 1 BGC and 2 genes the loaded dataset does not hold (first: BGC_009_X), so those summaries were not placed. Re-run BGC Annotate on this BGC Mining result.");
    assert.strictEqual(annotationAbsenceNote(view, 'not_in_dataset', 'FALLBACK'), view.notPlaced.words);
    assert.strictEqual(annotationAbsenceNote(view, 'no_annotator', 'FALLBACK'), 'FALLBACK', 'a run that ran no annotator keeps its own sentence');
  });

  it('lists the annotators the cluster\'s summary does not list, by recorded state, and the ones that write BGC-level rows', () => {
    const split = splitNotRun(states('failed'), ['cupp', 'merops', 'dbcan', 'tcdb', 'unlisted_one']);
    assert.deepStrictEqual(split, { failed: ['merops'], notRequested: ['dbcan'], optIn: ['cupp'], notSearched: ['tcdb'], unlisted: ['unlisted_one'] });
    const level = bgcLevelStates(states('failed'));
    assert.deepStrictEqual(level.map((e) => [e.annotator, e.word]), [['antismash_harvest', 'Not requested'], ['context_ingest', 'Ran'], ['reference_homology', 'Not requested']]);
    assert.strictEqual(bgcLevelStates(states('norecord')), null);
  });

  it('keeps the orders and the mirrors of the producer: the vocabulary\'s annotators, cupp the only opt-in one, three annotators with BGC rows (T480: reference_homology derives some)', () => {
    const vocab = fs.readFileSync(path.join(repoRoot, 'src', 'funsuite_bgc_np', 'annotation_vocab.yaml'), 'utf-8');
    const block = vocab.slice(vocab.indexOf('\nannotators:'), vocab.indexOf('\nfeature_types:'));
    const entries = [...block.matchAll(/^  (\w+):\n(?:    [^\n]*\n)+/gm)].map((m) => ({ name: m[1], optIn: /default: false/.test(m[0]), reconcile: /reconciliation: true/.test(m[0]), unbuilt: /built: false/.test(m[0]) }));
    assert.deepStrictEqual(entries.filter((e) => !e.reconcile && !e.unbuilt).map((e) => e.name), [...ANNOTATORS]); // T677: not an annotator declared before it is built
    assert.deepStrictEqual(entries.filter((e) => e.optIn).map((e) => e.name), [...OPT_IN_ANNOTATORS]);
    // the feature types of BGC scope belong to the annotators that write BGC-level rows
    const bgcScope = new Set();
    for (const m of vocab.slice(vocab.indexOf('\nfeature_types:')).matchAll(/^  (\w+):\n    scope: \[([^\]]*)\]\n(?:    [^\n]*\n)*?    emitters:\n((?:      - [^\n]*\n)+)/gm)) {
      if (!/bgc/.test(m[2])) continue;
      for (const e of m[3].matchAll(/annotator: (\w+)/g)) if (e[1] !== 'null') bgcScope.add(e[1]);
    }
    assert.deepStrictEqual([...bgcScope].sort(), [...BGC_LEVEL_ANNOTATORS].sort());
  });

  it('chooses the gene table\'s columns from the values the genes hold', () => {
    // T629: integrity is a value whenever a residue check assessed it; BGC_002 has competent genes, BGC_004 only not assessed and not applicable ones
    const normal = geneColumns(bgcOf('normal', 'BGC_002'));
    assert.strictEqual(normal.integrity.shown, true);
    assert.deepStrictEqual(geneColumns(bgcOf('normal', 'BGC_004')).integrity, { shown: false, why: 'no_value' }, 'not assessed and not applicable are no value to show');
    const failed = geneColumns(bgcOf('failed', 'BGC_004'));
    assert.deepStrictEqual(failed.integrity, { shown: false, why: 'not_run', annotator: 'catalytic_integrity' });
    assert.deepStrictEqual(failed.localization, { shown: false, why: 'not_run', annotator: 'localization' });
    assert.strictEqual(failed.proteinClass.shown, true);
    const none = geneColumns(bgcOf('norecord', 'BGC_004'));
    assert.deepStrictEqual([none.proteinClass.shown, none.integrity.shown, none.localization.shown], [false, false, false]);
    assert.ok(!('flags' in none), 'the table has no Flags column (T629)');
  });
});

// ------------------------------------------------------------------------------------------------------------------------------
// The reader can fail: mutated copies of utils/annotationRecord.ts disagree with the real records
// ------------------------------------------------------------------------------------------------------------------------------
describe('The reader can fail: mutated copies of utils/annotationRecord.ts disagree with the real records (T432)', () => {
  const utils = path.join(here, '..', 'utils');
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'funsuite-annotatestates-'));
  after(() => fs.rmSync(dir, { recursive: true, force: true }));
  for (const file of ['annotationRecord.ts', 'steps.ts', 'geneProduct.ts', 'syntenyPairs.ts', 'firstDrawableCall.ts', 'hostContext.ts']) fs.copyFileSync(path.join(utils, file), path.join(dir, file));
  const source = fs.readFileSync(path.join(utils, 'annotationRecord.ts'), 'utf-8');
  let n = 0;
  const load = async (from, to) => {
    assert.ok(source.includes(from), `mutation anchor missing: ${from} (utils/annotationRecord.ts no longer has this shape)`);
    const file = path.join(dir, `mutant-${n++}.ts`);
    fs.writeFileSync(file, source.replace(from, to));
    return import(pathToFileURL(file).href);
  };
  const checks = (m) => {
    const wrong = [];
    const meta = (name) => scenarios[name].metadata;
    const failed = m.bgcAnnotateStates(meta('failed'));
    if (m.annotatorState(failed, 'merops')?.kind !== 'failed') wrong.push('a failed annotator is Failed');
    if (m.annotatorStateGroups(failed)[0]?.kind !== 'failed') wrong.push('failures first');
    if (m.annotatorStateGroups(failed)[1]?.members.length !== 9) wrong.push('the same reason is one group');
    if (m.annotatorStateGroups(failed)[0]?.reason !== recordedRuns('failed').find((r) => r.annotator === 'merops').reason) wrong.push('the reason is the report\'s, unchanged');
    if (m.optInLeftOut(failed).length !== 1) wrong.push('cupp left out is the opt-in line');
    if (m.annotatorStateGroups(failed).some((g) => g.members.some((x) => x.annotator === 'cupp'))) wrong.push('cupp is never a row');
    if (m.annotatorState(m.bgcAnnotateStates(meta('normal')), 'localization')?.kind !== 'partial') wrong.push('Phobius not requested makes localization Partly ran');
    if (m.annotatorState(m.bgcAnnotateStates(meta('normal')), 'eggnog_mapper')?.kind !== 'ran') wrong.push('a done annotator Ran');
    if (m.bgcAnnotateStates(meta('reconcile_failed')).reconciliation.state !== 'failed') wrong.push('a failed reconciliation is Failed');
    if (m.bgcAnnotateStates(meta('failed')).reconciliation.state !== 'done') wrong.push('a done reconciliation is done');
    if (m.bgcAnnotateStates(meta('norecord')).state !== 'not_recorded') wrong.push('no record names no state');
    if (m.annotatorState(m.bgcAnnotateStates(meta('mixed')), 'cupp') !== null) wrong.push('an unlisted annotator has no state');
    if (m.annotatorNotRun(m.bgcAnnotateStates(meta('mixed')), 'cupp').state !== 'not_recorded') wrong.push('an unlisted annotator is not recorded');
    if (m.annotatorNotRun(failed, 'merops').word !== 'Failed' || m.annotatorNotRun(failed, 'dbcan').word !== 'Not requested' || m.annotatorNotRun(failed, 'tcdb').word !== 'Not searched') wrong.push('the cell words');
    const noann = m.bgcAnnotateStates(meta('noann'));
    if (noann.annotators.length !== 12 || m.annotatorStateGroups(noann).length !== 1) wrong.push('twelve left out, one reason');
    if (m.geneColumns(bgcOf('failed', 'BGC_004')).integrity.shown !== false) wrong.push('a column no gene has a value for is left out');
    if (m.geneColumns(bgcOf('normal', 'BGC_002')).integrity.shown !== true) wrong.push('a column some gene has a value for is drawn');
    if (m.geneColumns(bgcOf('normal', 'BGC_004')).integrity.shown !== false) wrong.push('an integrity that was not assessed is no value');
    if (!/reconciliation, which writes them, failed/.test(m.annotationAbsenceNote(m.bgcAnnotateStates(meta('reconcile_failed')), 'not_in_dataset', 'x'))) wrong.push('the absence says the recorded cause');
    if (m.annotationAbsenceNote(m.bgcAnnotateStates(meta('norecord')), 'not_in_dataset', 'FALLBACK') !== 'FALLBACK') wrong.push('with no record in a file the fixed sentence stays');
    if (m.annotationAbsenceNote(m.bgcAnnotateStates(meta('norecord'), true), 'not_in_dataset', 'FALLBACK') !== ANNOTATION_NO_REPORT_FOUND) wrong.push('with no record in a served sample the server found no report');
    return wrong;
  };
  it('is clean when unmutated', async () => {
    assert.deepStrictEqual(checks(await import(pathToFileURL(path.join(dir, 'annotationRecord.ts')).href)), []);
  });
  const MUTANTS = [
    ['a failed run is read as not requested', "return tools.some((tool) => tool.status === 'failed') ? 'failed' : 'not_requested';", "return 'not_requested';"],
    ['a partly run annotator is called ran', 'if (done > 0) return \'partial\';', "if (done > 0) return 'ran';"],
    ['every tool done is not required for ran', 'if (done === tools.length) return \'ran\';', "if (done > 0) return 'ran';"],
    ['the reason is invented', "reason: run === 'done' ? null : (text(entry.reason) ?? ANNOTATOR_NO_REASON_RECORDED),", "reason: run === 'done' ? null : 'it failed',"],
    ['the failures are not first', 'const rank = (kind: AnnotatorStateGroup[\'kind\']) => (kind === \'failed\' ? 0 : 1);', 'const rank = (kind: AnnotatorStateGroup[\'kind\']) => (kind === \'failed\' ? 1 : 0);'],
    ['the reasons are not grouped', 'const key = `${kind}\\u0000${reason}`;', 'const key = `${kind}\\u0000${reason}\\u0000${annotator.annotator}`;'],
    ['the opt-in left out is a row', "if (annotator.optIn && annotator.kind === 'not_requested') continue;", ''],
    ['the opt-in line is empty', ".filter((entry) => entry.optIn && entry.kind === 'not_requested')", '.filter(() => false)'],
    ['a failed reconciliation is read as done', "reconciliation = view.status === 'done' ? { state: 'done' } : { state: 'failed', reason: view.reason ?? ANNOTATOR_NO_REASON_RECORDED };", "reconciliation = { state: 'done' };"],
    ['a dataset with no record names a state', "if (!isObject(raw) || !Array.isArray(raw.tool_runs)) return served ?", "if (!isObject(raw) || !Array.isArray(raw.tool_runs)) return { state: 'recorded', reportStatus: '', annotators: [], reconciliation: { state: 'done' }, notPlaced: null }; if (false) return served ?"],
    ['an unlisted annotator is Not run', 'if (entry === null) return { state: \'not_recorded\' };', "if (entry === null) return { state: 'recorded', kind: 'not_requested', word: 'Not requested', reasons: [] };"],
    ['an annotator that ran is Not requested in a cell', "const word = entry.kind === 'failed' ? TOOL_RUN_WORDS.failed : entry.kind === 'not_requested' ? TOOL_RUN_WORDS.not_requested : NOT_SEARCHED_WORD;", 'const word = TOOL_RUN_WORDS.not_requested;'],
    ['a column with no value is drawn', 'if (views.some(has)) return { shown: true };', 'return { shown: true };'],
    ['the absence ignores the recorded cause', "if (view.reconciliation.state === 'failed') return `The loaded dataset holds no ${STEP} summary: reconciliation, which writes them, failed. Reason recorded: ${view.reconciliation.reason}`;", ''],
    ['the absence names a cause with no record', "if (view.state !== 'recorded') return view.served ? ANNOTATION_NO_REPORT_FOUND : fallback;", 'if (view.state !== \'recorded\') return ANNOTATION_NO_REPORT_FOUND;'],
    ['a dataset from a file is told the server found no report', "if (view.state !== 'recorded') return view.served ? ANNOTATION_NO_REPORT_FOUND : fallback;", "if (view.state !== 'recorded') return fallback;"],
  ];
  for (const [name, from, to] of MUTANTS) {
    it(`fails when ${name}`, async () => {
      const mutant = await load(from, to);
      let wrong;
      try {
        wrong = checks(mutant);
      } catch (error) {
        wrong = [`a check threw: ${error.message}`]; // a mutant that breaks a caller is noticed too
      }
      assert.ok(wrong.length > 0, `no check noticed: ${name}`);
    });
  }
});

// ------------------------------------------------------------------------------------------------------------------------------
// The real components, rendered through Vite
// ------------------------------------------------------------------------------------------------------------------------------
describe('BGC Annotate\'s page and tab name every annotator that did not run and draw no empty component (T432)', () => {
  let vite;
  let load;
  const render = async (file, name, props, context) => {
    const mod = await load(file);
    globalThis.__bgcTestContext = context;
    return renderToStaticMarkup(React.createElement(mod[name], props));
  };
  before(async () => {
    const stub = {
      name: 'bgc-context-stub',
      enforce: 'pre',
      resolveId(source) {
        if (/\/context\/BgcDataContext$/.test(source)) return '\0bgc-context-stub';
        return null;
      },
      load(id) {
        if (id !== '\0bgc-context-stub') return null;
        return `export const useBgcData = () => globalThis.__bgcTestContext;
export const EMPTY_REPORT = {};
export const BgcDataProvider = ({ children }) => children;`;
      },
    };
    vite = await createServer({
      root: webRoot,
      configFile: false,
      plugins: [stub],
      appType: 'custom',
      logLevel: 'silent',
      server: { middlewareMode: true, hmr: false, watch: null },
      optimizeDeps: { noDiscovery: true },
      esbuild: { jsx: 'automatic' },
      css: { postcss: { plugins: [] } },
    });
    load = (file) => vite.ssrLoadModule(`/src/${file}`);
  });
  after(async () => {
    await vite?.close();
  });

  const contextOf = (name) => ({
    report: { sample_id: scenarios[name].sample_id, organism: 'Aspergillus fumigatus Af293', taxonomy: [], bgcs: scenarios[name].bgcs, tools_detected: [], metadata: scenarios[name].metadata },
    availableSamples: [],
    isLoading: false,
    servedSampleId: name,
    setSelectedBgcId: () => {},
    loadSampleById: () => {},
  });
  const page = (name) => render('pages/BgcAnnotatePage.tsx', 'BgcAnnotatePage', { navigate: () => {} }, contextOf(name));
  const tab = (name, id, selectedGene = null) =>
    render('components/annotation/BgcAnnotationPanel.tsx', 'BgcAnnotationPanel', { bgc: bgcOf(name, id), selectedGene, onSelectGene: () => {} }, contextOf(name));
  // the text a person reads: React puts each text node of a sentence apart, and the reader joins them with a space
  const text = (html) => fullText(parseHtml(html)).replace(/\s+/g, ' ').replace(/ ([:.,;)])/g, '$1').replace(/\( /g, '(');

  it('names the failed annotator on the step page with the reason the report records, and nothing else (T630: no annotator that was not requested, no opt-in line)', async () => {
    const html = await page('failed');
    const t = text(html);
    assert.match(html, /data-testid="annotator-states"/);
    assert.match(html, /data-state="failed" data-annotators="merops"/);
    assert.match(t, /Failed merops/);
    const [merops] = recordedRuns('failed').filter((r) => r.annotator === 'merops');
    assert.ok(t.includes(merops.reason), 'DIAMOND\'s own error, verbatim');
    // board decision 73: the annotators the run did not list, the generic reason, the opt-in cupp and the box's old heading are not said
    assert.doesNotMatch(t, /Not requested/);
    assert.ok(!t.includes("not in this run's annotator list"), 'the generic reason of the unlisted annotators is not said');
    assert.doesNotMatch(t, /Not requested \(opt-in\)|funsuite bgc-annotate --cupp|Annotators that did not run, or ran without all their tools/);
    assert.doesNotMatch(html, /data-testid="annotator-opt-in-line"/);
    assert.deepStrictEqual(emptyComponents(html), []);
  });

  it('names the run that ran no annotator, and does not list the twelve annotators that were left out (T630)', async () => {
    const html = await page('noann');
    const t = text(html);
    assert.match(t, /BGC Annotate ran no annotator on this sample, so nothing was annotated/);
    assert.doesNotMatch(t, /Not requested|not in this run's annotator list/);
    assert.doesNotMatch(html, /<table/, 'a run with no annotator lists no cluster');
    assert.deepStrictEqual(emptyComponents(html), []);
  });

  it('says reconciliation failed, with its recorded reason, where there is no summary to show', async () => {
    const html = await page('reconcile_failed');
    const t = text(html);
    const reason = recordedRuns('reconcile_failed').find((r) => r.annotator === 'annotation_reconcile').reason;
    assert.match(t, /The loaded dataset holds no BGC Annotate summary: reconciliation, which writes them, failed\. Reason recorded: /);
    assert.ok(t.includes(reason));
    assert.match(html, /data-annotators="annotation_reconcile"/);
    assert.match(t, /Failed merops/, 'the annotators that failed are named beside it');
    assert.doesNotMatch(html, /has not run on this sample/, 'no fixed alternative of causes where the report says which');
    assert.deepStrictEqual(emptyComponents(html), []);
  });

  it('says the server found no report for a sample with no tool-run record, and keeps the fixed sentence for a file', async () => {
    const html = await page('norecord');
    const t = text(html);
    assert.match(t, /The server found no BGC Annotate report for this sample: BGC Annotate has not run on it \(it runs beside Chemical Structure, so it may still be running\)\./);
    assert.doesNotMatch(t, /its run made no summary|written for another BGC Mining result/, 'no alternative that the record rules out');
    assert.doesNotMatch(html, /data-testid="annotator-states"/);
    assert.doesNotMatch(t, /Failed|Not requested/);
    assert.deepStrictEqual(emptyComponents(html), []);
    // a dataset opened from a file cannot say which of the three it is
    const file = await render('pages/BgcAnnotatePage.tsx', 'BgcAnnotatePage', { navigate: () => {} }, { ...contextOf('norecord'), servedSampleId: null });
    assert.match(text(file), /BGC Annotate has not run on this sample \(it runs beside Chemical Structure, so it may still be running\), its run made no summary, or its report was written for another BGC Mining result and was not merged\./);
    assert.deepStrictEqual(emptyComponents(file), []);
  });

  it('draws no line about Phobius or the cupp opt-in on the step page of a run in which every annotator ran (T630: the step page shows data)', async () => {
    const html = await page('normal');
    const t = text(html);
    assert.doesNotMatch(t, /Not requested|Phobius|cupp/);
    assert.doesNotMatch(html, /data-testid="annotator-states"/, 'nothing failed, so no statement');
    assert.doesNotMatch(t, /Failed/);
    assert.match(html, /data-testid="bgc-annotate-row"/, 'the table of clusters is there');
    assert.deepStrictEqual(emptyComponents(html), []);
  });

  it('the table has a Failed annotators column only when an annotator failed, and its integrity and family cells say nothing for an annotator that was not requested (T630)', async () => {
    const html = await page('failed');
    assert.match(html, /<th scope="col" class="py-2">Failed annotators<\/th>/);
    assert.match(html, /data-testid="bgc-annotate-not-run" data-word="Failed"[^>]*><span class="font-mono">merops<\/span>/);
    const t = text(html);
    assert.doesNotMatch(html, /data-word="Not requested"|data-word="Not searched"|data-word="Not run"/);
    assert.doesNotMatch(t, /Not requested: catalytic_integrity|Not requested: transcription_factors|did not run on this cluster/);
    // the six trees of the scenarios were made before T471, T492 and T540: the three annotators "not recorded" are not announced either
    assert.doesNotMatch(t, /Not run:/);
    // a run in which nothing failed has no such column and lists no annotator of any cluster
    const normal = await page('normal');
    assert.doesNotMatch(normal, /Failed annotators|data-testid="bgc-annotate-annotators"|Ran: /);
  });

  it('says nothing of an annotator the dataset records no state for, nor of one that did not run (T629): the card draws data only', async () => {
    const html = await page('norecord');
    assert.doesNotMatch(html, /<table/);
    const tabHtml = await render('components/annotation/BgcAnnotationCard.tsx', 'BgcAnnotationCard', {
      summary: { bgcId: 'B', genes: 1, roles: [], levels: [], tailoring: [], tfFamilies: { state: 'not_run', annotator: 'transcription_factors' }, tcFamilies: { state: 'none' }, integrity: { state: 'not_run' }, unknown: null, annotatorsRun: ['dbcan'], annotatorsNotRun: ['tcdb', 'cupp'], method: 'm', inlineContextRows: null, mibigAnalogue: { state: 'not_recorded', note: 'no analogue recorded' }, curatedMatch: { state: 'not_recorded', note: 'no curated match recorded' }, starshipCargo: { state: 'not_recorded' }, resistanceBlock: { state: 'not_recorded' } },
    }, null);
    const t = text(tabHtml);
    assert.doesNotMatch(t, /Not run|did not run|tcdb, cupp|no analogue recorded|no curated match recorded|Decided by reconciliation/);
    assert.doesNotMatch(tabHtml, /bgc-annotation-integrity|bgc-annotation-tf|bgc-annotation-tc|bgc-annotation-curated-match|bgc-annotation-mibig-analogue/);
    // T769: the annotators that ran are not listed on the card either
    assert.doesNotMatch(t, /Ran on this cluster|dbcan/);
    assert.doesNotMatch(tabHtml, /bgc-annotation-annotators/);
  });

  it('names, on the tab of a cluster, the annotator that failed in one line; the ones that ran, not requested and not run annotators are not said (T629, T769)', async () => {
    const html = await tab('failed', 'BGC_004');
    const t = text(html);
    assert.doesNotMatch(html, /data-testid="bgc-annotation-annotators"/);
    assert.doesNotMatch(t, /Ran on this cluster/, 'T769: the annotators that ran are not listed');
    assert.match(html, /data-testid="annotator-failures"[^]*?data-annotators="merops"/);
    assert.match(t, /Failed: merops /);
    assert.doesNotMatch(t, /Not requested|Not run|did not run|Not searched/);
    assert.doesNotMatch(html, /data-testid="annotator-states"|data-testid="annotator-opt-in-line"|bgc-annotation-integrity/);
    assert.deepStrictEqual(emptyComponents(html), []);
  });

  it('leaves out the gene table\'s columns no gene has a value for, and says nothing about them (T629)', async () => {
    const failed = await tab('failed', 'BGC_004');
    assert.doesNotMatch(failed, /data-testid="gene-role-hidden-columns"/);
    const t = text(failed);
    assert.doesNotMatch(t, /was searched by catalytic_integrity|was searched by localization|no gene of this cluster/i);
    assert.doesNotMatch(failed, /Localization and secretion<\/th>/);
    assert.match(failed, /<th scope="col" class="py-2 pr-3">Protein class and integrity<\/th>/, 'a column some gene has a value for stays');
    assert.match(failed, /<th scope="col" class="py-2 pr-3">Role and level<\/th>/);
    assert.doesNotMatch(failed, />Flags<\/th>/, 'no Flags column');
    const normal = await tab('normal', 'BGC_004');
    assert.match(normal, /<th scope="col" class="py-2 pr-3">Protein class and integrity<\/th>/);
    assert.match(normal, /<th scope="col" class="py-2">Localization and secretion<\/th>/);
    // a gene with none in a drawn column writes nothing: no "None recorded", no "Not run", no bare dash
    assert.doesNotMatch(text(normal), /None recorded|Not run/);
    assert.doesNotMatch(normal, /<span aria-hidden="true">—<\/span>/);
    assert.deepStrictEqual(emptyComponents(failed), []);
    assert.deepStrictEqual(emptyComponents(normal), []);
  });

  it('says nothing of an annotator or a tool in the open gene\'s evidence where it has no value to show (T769)', async () => {
    const bgc = bgcOf('failed', 'BGC_004');
    const gene = bgc.genes[0];
    const html = await tab('failed', 'BGC_004', gene);
    const t = text(html);
    assert.match(html, /data-testid="annotation-evidence-drawer"/);
    // T769: the drawer says nothing of an annotator that did not run or ran: the failure is the panel's one line above the card, and a value the gene has none of is not written
    assert.doesNotMatch(t, /Not requested: catalytic_integrity|Not run on this cluster|Searched this gene|Ran on this cluster/);
    assert.doesNotMatch(html, /data-testid="annotation-gene-annotators"|data-testid="annotation-gene-not-run"/);
    assert.match(t, /Failed: merops/);
    assert.doesNotMatch(t, /DeepLoc 2\.1 did not run \(it needs its licensed copy\)/);
    assert.deepStrictEqual(emptyComponents(html), []);

    // the localization block of a gene the annotator searched and recorded none for names each tool. Every gene of the real runs has a localization
    // (DeepLoc called all 177), so this one record is DERIVED: `normal`'s first gene of BGC_004 with its localization and TM count set to null.
    const normal = structuredClone(bgcOf('normal', 'BGC_004'));
    normal.genes[0].annotation.localization = null;
    normal.genes[0].annotation.tm_count = null;
    const open = await render('components/annotation/BgcAnnotationPanel.tsx', 'BgcAnnotationPanel', { bgc: normal, selectedGene: normal.genes[0], onSelectGene: () => {} }, contextOf('normal'));
    const o = text(open);
    // T769: a gene the annotator recorded no value for says nothing: no "No localization recorded", no "Not assessed" for a count nobody flagged, no state of each tool
    assert.doesNotMatch(o, /No localization recorded|Not assessed: no transmembrane count|No transmembrane count recorded|0 transmembrane segments/);
    assert.doesNotMatch(open, /data-testid="annotator-tool-states"|data-testid="annotation-tm-count"/);
    assert.doesNotMatch(o, /Phobius Not requested|DeepLoc Ran: 177 of 177|neither DeepTMHMM2 nor Phobius ran on this gene/);
    assert.deepStrictEqual(emptyComponents(open), []);
  });

  it('words a transmembrane count that was never made as not assessed, in the flag\'s reason, and never as zero segments (T501)', async () => {
    // DERIVED: `normal`'s first gene of BGC_004 with its count set to null and the flag reconciliation sets, as no real run of the tree
    // has a protein DeepTMHMM2 gave no full-length topology (Af293's cached tree has none)
    const reason = 'DeepTMHMM2 gave the protein no full-length topology (its segments cover 12 of 400 residues) and no other transmembrane source answered, so its transmembrane segments are not assessed (P7)';
    const flagged = structuredClone(bgcOf('normal', 'BGC_004'));
    const annotation = flagged.genes[0].annotation;
    annotation.tm_count = null;
    annotation.flags = [{ flag: 'tm_topology_not_assessed', reason, evidence_ids: [] }];
    const open = await render('components/annotation/BgcAnnotationPanel.tsx', 'BgcAnnotationPanel', { bgc: flagged, selectedGene: flagged.genes[0], onSelectGene: () => {} }, contextOf('normal'));
    const drawer = text(open);
    assert.match(open, /data-testid="annotation-tm-count"/);
    assert.ok(drawer.includes(reason), 'the drawer prints the flag\'s recorded reason');
    assert.doesNotMatch(drawer, /0 transmembrane segments|No transmembrane count recorded/);
    assert.doesNotMatch(open, /data-testid="annotator-tool-states"/, 'the tool ran: the protein is named by the flag, not by an unrun tool');
    // the gene table says it under the localization, as a caption
    const table = await tab('normal', 'BGC_004', null);
    assert.doesNotMatch(text(table), /TM segments: not assessed/, 'a gene with a count says no such thing');
    const row = await render('components/annotation/GeneRoleTable.tsx', 'GeneRoleTable', { bgc: flagged, states: states('normal'), servedSampleId: null, selectedGene: null, onSelectGene: () => {} }, contextOf('normal'));
    const caption = text(row).match(/TM segments: not assessed/g) ?? [];
    assert.strictEqual(caption.length, 1, 'one gene, one caption');
    assert.deepStrictEqual(emptyComponents(open), []);
    assert.deepStrictEqual(emptyComponents(row), []);
    // a gene with a count of zero says so
    const zero = structuredClone(flagged);
    zero.genes[0].annotation.tm_count = 0;
    zero.genes[0].annotation.flags = [];
    const zeroOpen = await render('components/annotation/BgcAnnotationPanel.tsx', 'BgcAnnotationPanel', { bgc: zero, selectedGene: zero.genes[0], onSelectGene: () => {} }, contextOf('normal'));
    assert.match(text(zeroOpen), /0 transmembrane segments/);
    assert.doesNotMatch(text(zeroOpen), /Not assessed|TM segments: not assessed/);
  });

  it('says the lower level a gene has without the hits to references of its own strain or species, and nothing where it is not assessed (T437)', async () => {
    // DERIVED: `normal`'s first gene of BGC_004 with the two values reconciliation records since T437 (the real tree is from before them)
    const lowered = structuredClone(bgcOf('normal', 'BGC_004'));
    lowered.genes[0].annotation.level = 'E1';
    lowered.genes[0].annotation.level_independent = 'E3';
    const table = text(await render('components/annotation/GeneRoleTable.tsx', 'GeneRoleTable', { bgc: lowered, states: states('normal'), servedSampleId: null, selectedGene: null, onSelectGene: () => {} }, contextOf('normal')));
    // T629: the gene table's cell is the role and the level alone; the lower level is said in the evidence drawer
    assert.ok(!table.includes('Without hits to references of the same strain or species'), 'the gene table does not repeat it');
    const drawer = text(await render('components/annotation/BgcAnnotationPanel.tsx', 'BgcAnnotationPanel', { bgc: lowered, selectedGene: lowered.genes[0], onSelectGene: () => {} }, contextOf('normal')));
    assert.ok(drawer.includes('Without hits to references of the same strain or species: E3'), 'the drawer says it too');
    // a gene whose level does not move says so in the drawer only; a report that records none (the real tree) says nothing
    const same = structuredClone(lowered);
    same.genes[0].annotation.level_independent = 'E1';
    const sameDrawer = text(await render('components/annotation/BgcAnnotationPanel.tsx', 'BgcAnnotationPanel', { bgc: same, selectedGene: same.genes[0], onSelectGene: () => {} }, contextOf('normal')));
    assert.doesNotMatch(sameDrawer, /Without hits to references of the same strain or species: E1/);
    const none = text(await render('components/annotation/GeneRoleTable.tsx', 'GeneRoleTable', { bgc: bgcOf('normal', 'BGC_004'), states: states('normal'), servedSampleId: null, selectedGene: null, onSelectGene: () => {} }, contextOf('normal')));
    assert.doesNotMatch(none, /without hits to references/i);
  });

  it('says a cluster\'s BGC-level rows are none in the server\'s note, and does not list the annotators that write them (T629)', async () => {
    const mod = 'components/annotation/BgcEvidenceRows.tsx';
    const html = await render(mod, 'BgcEvidenceRows', { rows: { state: 'none', note: 'BGC Annotate recorded no BGC-level evidence row for this cluster.' }, states: states('failed'), onRetry: () => {} }, null);
    const t = text(html);
    assert.match(t, /BGC Annotate recorded no BGC-level evidence row for this cluster\./);
    assert.doesNotMatch(html, /data-testid="bgc-level-annotators"/);
    assert.doesNotMatch(t, /Not requested|not in this run's annotator list|BGC-level rows: what the annotators recorded/);
  });

  it('says the cause on the tab of a cluster with no summary, and the annotators beside it, or the fixed sentence', async () => {
    const reconcile = await tab('reconcile_failed', 'BGC_004');
    const t = text(reconcile);
    assert.match(t, /Not computed: The loaded dataset holds no BGC Annotate summary: reconciliation, which writes them, failed\. Reason recorded: /);
    assert.doesNotMatch(reconcile, /data-testid="annotator-states"|data-annotators="annotation_reconcile"/, 'the cause is the note\'s: the failed reconciliation is not said twice');
    assert.deepStrictEqual(emptyComponents(reconcile), []);
    const served = await tab('norecord', 'BGC_004');
    assert.match(text(served), /The server found no BGC Annotate report for this sample/);
    assert.doesNotMatch(served, /data-testid="annotator-states"/);
    const file = await render('components/annotation/BgcAnnotationPanel.tsx', 'BgcAnnotationPanel', { bgc: bgcOf('norecord', 'BGC_004'), selectedGene: null, onSelectGene: () => {} }, { ...contextOf('norecord'), servedSampleId: null });
    assert.match(text(file), /BGC Annotate has not run on this sample/);
  });

  it('the cell of a listing page says a failed reconciliation\'s short cause and otherwise nothing: no "Not computed" sentence (T436 item 1, board decision 84)', async () => {
    const cell = (name, id) => render('components/annotation/BgcAnnotateCell.tsx', 'BgcAnnotateCell', { bgc: bgcOf(name, id) }, contextOf(name));
    const line = (name, id) => render('components/annotation/BgcAnnotateCell.tsx', 'BgcAnnotateLine', { bgc: bgcOf(name, id) }, contextOf(name));
    const row = (name, id) => render('components/annotation/BgcAnnotateCell.tsx', 'BgcAnnotateRow', { bgc: bgcOf(name, id) }, contextOf(name));
    // a real cluster with a summary: the genes and the role chips, as before (the failed annotator of `failed` does not touch its cluster)
    for (const name of ['normal', 'failed']) {
      const html = await cell(name, 'BGC_004');
      assert.match(html, /data-testid="bgc-annotate-cell" data-state="annotated"/, name);
      assert.match(text(html), /\d+ genes?/);
      assert.deepStrictEqual(emptyComponents(html), []);
    }
    // a failed reconciliation (DERIVED from a real report): the one short line a failure keeps, in the cell, in the drawer line and in the drawer's row
    const failedCause = 'Its reconciliation failed, so the dataset holds no summary';
    const failedCell = await cell('reconcile_failed', 'BGC_004');
    assert.match(failedCell, /data-testid="bgc-annotate-cell" data-state="reconciliation_failed" class="inline-block min-w-\[12rem\] max-w-\[16rem\] text-caption font-semibold text-rose-900 dark:text-rose-200 \[overflow-wrap:anywhere\] whitespace-normal">Its reconciliation failed, so the dataset holds no summary<\/span>/);
    assert.strictEqual(text(failedCell), failedCause);
    assert.strictEqual(annotationShortCause(states('reconcile_failed'), 'not_in_dataset'), failedCause.charAt(0).toLowerCase() + failedCause.slice(1), 'the cell is annotationShortCause, capitalised');
    assert.strictEqual(text(await line('reconcile_failed', 'BGC_004')), failedCause);
    const failedRow = await row('reconcile_failed', 'BGC_004');
    assert.match(failedRow, /data-testid="gcf-drawer-annotate"/);
    assert.match(text(failedRow), /^BGC Annotate: Its reconciliation failed, so the dataset holds no summary$/);
    // no summary and no failure (no report found, a run that ran no annotator): nothing is drawn: no cell, no line, no row, no "Not computed"
    for (const name of ['norecord', 'noann']) {
      assert.ok(bgcOf(name, 'BGC_004'), `${name} has the cluster`);
      for (const html of [await cell(name, 'BGC_004'), await line(name, 'BGC_004'), await row(name, 'BGC_004')]) {
        assert.strictEqual(html, '', `${name}: nothing at all is drawn`);
      }
    }
    // a failed ANNOTATOR is the step page's line, not the listing's: its clusters still have a summary
    assert.doesNotMatch(await cell('failed', 'BGC_004'), /failed/i);
  });

  it('a cluster with no summary still lists its genes, with the BGC Mining tools\' role and its source, and says the cause once (T629: the Genes tab is merged into this tab)', async () => {
    const bgc = bgcOf('reconcile_failed', 'BGC_004');
    const html = await tab('reconcile_failed', 'BGC_004');
    const t = text(html);
    assert.strictEqual((html.match(/data-testid="gene-role-row"/g) ?? []).length, bgc.genes.length, 'every gene of the cluster is a row');
    assert.strictEqual((html.match(/data-testid="gene-role-source"/g) ?? []).length, bgc.genes.length, 'each role names its source');
    assert.match(t, /BGC Mining tools/);
    assert.doesNotMatch(t, /Not in the summary|BGC Annotate's role and level are not computed/);
    assert.doesNotMatch(html, /aria-label="Evidence of /, 'a gene with no summary has no evidence to open');
    assert.strictEqual((t.match(/reconciliation, which writes them, failed/g) ?? []).length, 1, 'the cause is said once');
    assert.deepStrictEqual(emptyComponents(html), []);
    const ok = await tab('normal', 'BGC_004');
    assert.match(ok, /Role and level<\/th>/);
  });

  it('the dashboard card names the failed annotator too', async () => {
    const html = await render('components/dashboard/BgcAnnotateCard.tsx', 'BgcAnnotateCard', { onOpenStep: () => {} }, contextOf('failed'));
    assert.match(text(html), /Failed merops/);
    assert.deepStrictEqual(emptyComponents(html), []);
  });

  it('the dashboard card draws nothing for a sample with no summary and no failure, and only the failure when there is one (T755, board decisions 73 and 84)', async () => {
    const card = (name) => render('components/dashboard/BgcAnnotateCard.tsx', 'BgcAnnotateCard', { onOpenStep: () => {} }, contextOf(name));
    // a run that ran no annotator (its summaries say `tools_run []`) and a sample with no BGC Annotate report: no "Not computed" sentence, no counts line, no card
    for (const name of ['noann', 'norecord']) {
      assert.strictEqual(await card(name), '', `${name}: no card at all`);
    }
    // DERIVED: a run whose annotators all ran and whose dataset holds no summary (not placed, nothing failed): the same
    const unsummarised = { ...contextOf('normal'), report: { ...contextOf('normal').report, bgcs: scenarios.normal.bgcs.map((b) => ({ ...b, annotation: null })) } };
    assert.strictEqual(await render('components/dashboard/BgcAnnotateCard.tsx', 'BgcAnnotateCard', { onOpenStep: () => {} }, unsummarised), '');
    // a failed reconciliation (DERIVED from a real report) leaves no summary: the card holds the heading, the way to the step page and the one failure row
    const failed = await card('reconcile_failed');
    const t = text(failed);
    assert.match(failed, /data-testid="dashboard-annotate"/);
    assert.match(failed, /data-testid="annotator-states"[^]*?data-annotators="annotation_reconcile"/);
    assert.match(t, /annotation_reconcile/);
    assert.ok(t.includes(states('reconcile_failed').reconciliation.reason), 'the recorded reason, unchanged');
    assert.doesNotMatch(t, /Not computed|has not run on this sample|ran no annotator|with no summary|dashboard-annotate-counts/);
    assert.doesNotMatch(failed, /data-testid="dashboard-annotate-counts"|data-testid="annotation-not-computed"/);
    assert.match(t, /Open BGC Annotate/);
    assert.deepStrictEqual(emptyComponents(failed), []);
    // a sample with summaries keeps its counts, totals and a failed annotator's line; one without a failure has no statement
    const normal = await card('normal');
    assert.match(normal, /data-testid="dashboard-annotate-counts"/);
    assert.doesNotMatch(normal, /data-testid="annotator-states"/);
    const failedAnnotator = await card('failed');
    assert.match(failedAnnotator, /data-testid="dashboard-annotate-counts"/);
    assert.match(failedAnnotator, /data-testid="annotator-states"[^]*?data-annotators="merops"/);
  });

  it('hasAnnotatorFailures is true for a failed annotator, a failed reconciliation or unplaced summaries, and for nothing else (T755)', () => {
    assert.strictEqual(hasAnnotatorFailures(states('failed')), true);
    assert.strictEqual(hasAnnotatorFailures(states('reconcile_failed')), true);
    for (const name of ['normal', 'noann', 'mixed']) assert.strictEqual(hasAnnotatorFailures(states(name)), false, `${name}: only a not-requested or partly run annotator`);
    assert.strictEqual(hasAnnotatorFailures(states('norecord')), false, 'no record');
    assert.strictEqual(hasAnnotatorFailures(bgcAnnotateStates(undefined)), false);
    const unplaced = structuredClone(scenarios.normal.metadata);
    unplaced.bgc_annotate.not_placed = { count: 2, words: '2 summaries could not be placed' };
    if (bgcAnnotateStates(unplaced).notPlaced !== null) assert.strictEqual(hasAnnotatorFailures(bgcAnnotateStates(unplaced)), true);
  });

  it('a table draws the BGC Annotate column only when some row has something to say: the helper over the real scenarios (T755)', () => {
    for (const name of ['normal', 'failed', 'mixed']) assert.strictEqual(annotateColumnShown(scenarios[name].bgcs, scenarios[name].metadata), true, `${name}: its clusters have a summary`);
    // the summary of a run that ran no annotator says nothing in a cell (`tools_run []`: the absence of an annotation is no finding)
    assert.strictEqual(annotateColumnShown(scenarios.noann.bgcs, scenarios.noann.metadata), false, 'noann');
    // the failed reconciliation is DERIVED: its clusters have no summary, and the cell names the recorded cause, so the column has a row to say it in
    assert.strictEqual(annotateColumnShown(scenarios.reconcile_failed.bgcs, scenarios.reconcile_failed.metadata), true);
    // a sample the server found no report for: every cell is empty
    assert.strictEqual(annotateColumnShown(scenarios.norecord.bgcs, scenarios.norecord.metadata), false);
    // DERIVED: the summaries of a run whose annotators all ran are stripped
    const stripped = scenarios.normal.bgcs.map((b) => ({ ...b, annotation: null }));
    assert.strictEqual(annotateColumnShown(stripped, scenarios.normal.metadata), false, 'no summary and no failure: no column');
    assert.strictEqual(annotateColumnShown(stripped, scenarios.reconcile_failed.metadata), true, 'no summary but a failed reconciliation: the column names the cause');
    assert.strictEqual(annotateColumnShown([stripped[0], scenarios.normal.bgcs[0]], scenarios.normal.metadata), true, 'one row with a summary is enough');
    assert.strictEqual(annotateColumnShown([], scenarios.normal.metadata), false, 'a table with no row has no column');
    assert.strictEqual(annotateColumnShown(stripped, undefined), false, 'a dataset that records nothing');
    // the helper is exactly "some cell draws something"
    for (const name of ['normal', 'reconcile_failed', 'norecord', 'failed']) {
      const view = states(name);
      assert.strictEqual(annotateColumnShown(scenarios[name].bgcs, scenarios[name].metadata), scenarios[name].bgcs.some((b) => annotationCellSays(annotationCell(b, view))), name);
    }
  });

  it('the Explorer and the dashboard\'s top hits draw the BGC Annotate column only when a row has something to say, and the empty row spans the columns drawn (T755)', async () => {
    const explorer = (name, ctx = contextOf(name)) => render('components/explorer/BgcDataGrid.tsx', 'BgcDataGrid', { bgcs: ctx.report.bgcs, onInspectBgc: () => {} }, { ...ctx, filteredBgcs: ctx.report.bgcs });
    const topHits = (name, ctx = contextOf(name)) => render('components/dashboard/TopHitsTable.tsx', 'TopHitsTable', { bgcs: ctx.report.bgcs, onInspectBgc: () => {} }, ctx);
    const heads = (html) => [...html.slice(html.indexOf('<thead>'), html.indexOf('</thead>')).matchAll(/<th scope="col"[^>]*>([^<]*)<\/th>/g)].map((m) => m[1].trim());
    const cells = (html) => (html.match(/data-testid="bgc-annotate-cell"/g) ?? []).length;
    const stripped = (name) => ({ ...contextOf(name), report: { ...contextOf(name).report, bgcs: scenarios[name].bgcs.map((b) => ({ ...b, annotation: null })) } });
    for (const [label, render_] of [['Explorer', explorer], ['top hits', topHits]]) {
      const withSummary = await render_('normal');
      assert.ok(heads(withSummary).includes('BGC Annotate'), `${label}: a summary is a row with something to say`);
      assert.strictEqual(cells(withSummary), 3, `${label}: one cell for each of the three clusters`);
      for (const [name, ctx] of [['noann', contextOf('noann')], ['norecord', contextOf('norecord')], ['normal without a summary', stripped('normal')]]) {
        const none = await render_(name, ctx);
        assert.ok(!heads(none).includes('BGC Annotate'), `${label} ${name}: every cell is empty, so there is no column`);
        assert.strictEqual(cells(none), 0, `${label} ${name}`);
        assert.doesNotMatch(none, /BGC Annotate</, `${label} ${name}: nothing of the step is said`);
        assert.deepStrictEqual(emptyComponents(none), [], `${label} ${name}`);
      }
      // the failure keeps its column and its short line (DERIVED reconciliation failure: no summary, a recorded cause)
      const failed = await render_('reconcile_failed');
      assert.ok(heads(failed).includes('BGC Annotate'), `${label}: a failed reconciliation names its cause in the column`);
      assert.match(text(failed), /Its reconciliation failed, so the dataset holds no summary/);
    }
    // the head and the rows agree: as many header cells as cells of the first row
    for (const [label, render_] of [['Explorer', explorer], ['top hits', topHits]]) {
      for (const [name, ctx] of [['normal', contextOf('normal')], ['noann', contextOf('noann')]]) {
        const html = await render_(name, ctx);
        const firstRow = html.slice(html.indexOf('<tbody'), html.indexOf('</tr>', html.indexOf('<tbody')));
        assert.strictEqual((firstRow.match(/<td[ >]/g) ?? []).length, heads(html).length, `${label} ${name}: the head and the row have the same columns`);
      }
    }
    // the empty row spans the columns drawn: the top hits with no row at all (a table with no row has no BGC Annotate column)
    const noRow = await render('components/dashboard/TopHitsTable.tsx', 'TopHitsTable', { bgcs: [], onInspectBgc: () => {} }, { ...contextOf('normal'), report: { ...contextOf('normal').report, bgcs: [] } });
    assert.deepStrictEqual(heads(noRow).includes('BGC Annotate'), false);
    assert.match(noRow, new RegExp(`<td colSpan="${heads(noRow).length}" class="py-8`));
    const noRowExplorer = await render('components/explorer/BgcDataGrid.tsx', 'BgcDataGrid', { bgcs: [], onInspectBgc: () => {} }, { ...contextOf('normal'), report: { ...contextOf('normal').report, bgcs: [] }, filteredBgcs: [] });
    assert.match(noRowExplorer, new RegExp(`<td colSpan="${heads(noRowExplorer).length}" class="py-12`));
  });

  it('every recorded reason of a FAILED tool is printed on the page, verbatim, and the reasons of the tools that were not requested are not (T630)', async () => {
    for (const name of ['failed', 'noann', 'mixed', 'normal']) {
      const t = text(await page(name));
      const runs = recordedRuns(name).filter((r) => r.status !== 'done');
      for (const reason of new Set(runs.filter((r) => r.status === 'failed').map((r) => r.reason))) assert.ok(t.includes(reason), `${name}: the recorded reason is on the page: ${reason.slice(0, 60)}`);
      for (const reason of new Set(runs.filter((r) => r.status !== 'failed').map((r) => r.reason))) assert.ok(!t.includes(reason), `${name}: a reason of a tool that did not fail is not on the page: ${reason.slice(0, 60)}`);
    }
  });
});
