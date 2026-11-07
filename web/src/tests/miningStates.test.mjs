// T431 (decision 52): what a loaded DATASET says about each BGC Mining tool (`utils/toolStates.ts`, the mining section), read from REAL datasets.
// `miningStates.scenarios.json` holds eight datasets of the 9 BGCs of NC_007199.1 (Aspergillus fumigatus Af293, chromosome 6), each written by the
// real consolidation of this branch (`funsuite consolidate`, the BiG-SCAPE run and the MIBiG DIAMOND search really run) over copies of the
// real Step 1 output of the demo (antiSMASH, FunBGCeX, f-BGM, icsBGC, starfish): `full` (every tool, the MIBiG search and BiG-SCAPE), `nomibig`
// (`--skip-mibig-blast`), `nobigscape` (`--skip-bigscape`), `minimal` (antiSMASH only, both skipped), `twotools` (antiSMASH and FunBGCeX),
// `zerobgc` (starfish only: no BGC), `old` (a report written before T431: the T327 run, with CoreFinder completed, no MIBiG record) and
// `corefinder_failed` (the consolidation's own `_record_corefinder_failure`, with CoreFinder itself stood in for by a call that raises).
// `job_parameters` are what the real web runner (`pipeline_runner.job_parameters`) writes for three jobs; they are written over `twotools` and
// `nomibig` here (the web jobs of the tests), exactly as `record_job_parameters` does. Genes are cut to the first three of each BGC, the
// `all_genes` list of each tool record is dropped, and the scratch path of the trees reads `results/NC_007199.1`. Nothing else is edited.
import { after, describe, it } from 'node:test';
import assert from 'node:assert';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

import {
  MINING_CHIP_TONE,
  MINING_NOT_FOUND_TEXT,
  MINING_NOT_IN_REPORT_TEXT,
  MINING_NOT_REQUESTED_TEXT,
  MINING_PRODUCERS,
  MINING_STATE_ORDER,
  MINING_STATE_WORDS,
  MINING_TOOLS,
  MINING_TOOL_LABELS,
  NO_REASON_RECORDED,
  STARFISH_CELL_WORDS,
  STARFISH_RUN_STATE_TEXT,
  miningNotInReport,
  miningNotRequested,
  miningRowId,
  miningRows,
  miningStates,
  miningToolState,
  mibigSearchContext,
  noGcfWords,
  starfishRan,
  starfishRunState,
  toolsWithoutCallHere,
} from '../utils/toolStates.ts';

const here = path.dirname(fileURLToPath(import.meta.url));
import { scenarios } from './miningScenarios.mjs';
import { knownCluster } from '../utils/knownCluster.ts';
const kinds = (name) => Object.fromEntries(miningStates(scenarios[name]).map((s) => [s.tool, s.kind]));
const kinds_of = (report) => Object.fromEntries(miningStates(report).map((s) => [s.tool, s.kind]));
const cliRecords = JSON.parse(fs.readFileSync(path.join(here, 'miningStates.cli.records.json'), 'utf-8'));
const state = (name, tool) => miningToolState(scenarios[name], tool);

describe('the nine BGC Mining tools of a dataset, each in one of seven states (T431)', () => {
  it('lists the tools in the order of the launcher, then CoreFinder, the MIBiG search and BiG-SCAPE, each with the words a page prints', () => {
    assert.deepStrictEqual(MINING_PRODUCERS, ['antismash', 'funbgcex', 'fbgm', 'cassis', 'icsbgc', 'starfish']);
    assert.deepStrictEqual(MINING_TOOLS, [...MINING_PRODUCERS, 'corefinder', 'mibig_blast', 'bigscape']);
    assert.deepStrictEqual(Object.keys(MINING_TOOL_LABELS), [...MINING_TOOLS]);
    assert.deepStrictEqual(Object.keys(MINING_STATE_WORDS).sort(), [...MINING_STATE_ORDER].sort());
    assert.deepStrictEqual(Object.keys(MINING_CHIP_TONE).sort(), [...MINING_STATE_ORDER].sort());
    assert.strictEqual(MINING_STATE_WORDS.ran_empty, 'Ran, called nothing');
    assert.strictEqual(MINING_STATE_WORDS.not_in_report, 'Not in this report');
    // the labels of the producers are the ones the rest of the app gives the parser's tool_name
    assert.deepStrictEqual(MINING_PRODUCERS.map((t) => MINING_TOOL_LABELS[t]), ['antiSMASH', 'FunBGCeX', 'f-BGM', 'CASSIS', 'ICSBGC', 'starfish']);
  });

  it('reads a real run with every tool: what each caller produced, the notes it recorded, and the consolidation\'s own records', () => {
    assert.deepStrictEqual(kinds('full'), {
      antismash: 'ran', funbgcex: 'ran', fbgm: 'ran', cassis: 'not_in_report', icsbgc: 'ran_empty', starfish: 'ran', corefinder: 'not_in_report', mibig_blast: 'ran', bigscape: 'ran',
    });
    assert.strictEqual(state('full', 'antismash').produced, '6 predictions');
    assert.strictEqual(state('full', 'funbgcex').produced, '10 predictions');
    assert.strictEqual(state('full', 'fbgm').produced, '3 predictions');
    assert.strictEqual(state('full', 'starfish').produced, '3 candidate captains');
    // icsBGC ran and found no anchor gene: the producer's own note says why, verbatim
    const ics = state('full', 'icsbgc');
    assert.strictEqual(ics.produced, '0 predictions');
    assert.deepStrictEqual(ics.notes, scenarios.full.metadata.tool_runs.icsbgc.notes);
    assert.match(ics.notes[0], /PF05141 anchor scan found no anchor gene/);
    // the MIBiG search says itself what it did (the sentence the run log prints), BiG-SCAPE how many families it made
    assert.strictEqual(state('full', 'mibig_blast').reason, scenarios.full.metadata.mibig_blast.summary);
    assert.match(state('full', 'mibig_blast').reason, /^MIBiG search: 8 BGC\(s\) ranked, 15 searched \(107 protein\(s\)\), 4 skipped because a parser had already set a MIBiG hit/);
    assert.strictEqual(state('full', 'bigscape').produced, '2 families, cutoff 0.3');
  });

  it('says a skipped search or BiG-SCAPE with the reason the consolidation recorded, and the other one still ran', () => {
    const noMibig = state('nomibig', 'mibig_blast');
    assert.deepStrictEqual([noMibig.kind, noMibig.word, noMibig.reason], ['skipped', 'Skipped', 'the MIBiG search was skipped on request (--skip-mibig-blast)']);
    assert.strictEqual(state('nomibig', 'bigscape').kind, 'ran');
    const noBigscape = state('nobigscape', 'bigscape');
    assert.deepStrictEqual([noBigscape.kind, noBigscape.reason], ['skipped', 'BiG-SCAPE was skipped on request (--skip-bigscape)']);
    assert.strictEqual(state('nobigscape', 'mibig_blast').kind, 'ran');
    // both reasons are the producer's: the Python constants and the record agree
    assert.strictEqual(scenarios.nomibig.metadata.mibig_blast.reason, noMibig.reason);
    assert.strictEqual(scenarios.nobigscape.metadata.bigscape.reason, noBigscape.reason);
  });

  it('says a failed CoreFinder with the error the consolidation recorded, and a completed one with what it labelled', () => {
    const failed = state('corefinder_failed', 'corefinder');
    assert.deepStrictEqual([failed.kind, failed.word], ['failed', 'Failed']);
    assert.strictEqual(failed.reason, scenarios.corefinder_failed.metadata.corefinder.error);
    assert.match(failed.reason, /exited with status 1/);
    const done = state('old', 'corefinder');
    assert.deepStrictEqual([done.kind, done.produced], ['ran', '9 BGCs labelled']);
    assert.strictEqual(done.reason, 'Reused a completed run that records the same input.');
  });

  it('never reads a tool that is not in the report as "not run": a CLI report cannot say whether the run asked for it', () => {
    for (const name of ['full', 'minimal', 'twotools', 'old']) {
      for (const tool of ['cassis', 'corefinder']) {
        if (name === 'old' && tool === 'corefinder') continue;
        const s = state(name, tool);
        assert.deepStrictEqual([s.kind, s.word, s.reason], ['not_in_report', 'Not in this report', MINING_NOT_IN_REPORT_TEXT], `${name} ${tool}`);
      }
    }
    assert.strictEqual(state('minimal', 'starfish').kind, 'not_in_report');
    assert.strictEqual(state('minimal', 'funbgcex').kind, 'not_in_report');
  });

  it('tells "not requested" from "asked for and absent" only where the report holds the job\'s parameters (a web job)', () => {
    assert.deepStrictEqual(kinds('webjob'), {
      antismash: 'ran', funbgcex: 'ran', fbgm: 'not_requested', cassis: 'not_requested', icsbgc: 'not_requested', starfish: 'not_requested', corefinder: 'not_requested', mibig_blast: 'ran', bigscape: 'ran',
    });
    assert.strictEqual(state('webjob', 'fbgm').reason, MINING_NOT_REQUESTED_TEXT);
    // a job that asked for f-BGM, starfish and CoreFinder, whose dataset holds nothing of them
    const lost = kinds('webjob_notfound');
    assert.deepStrictEqual([lost.fbgm, lost.starfish, lost.corefinder, lost.cassis, lost.icsbgc], ['not_found', 'not_found', 'not_found', 'not_requested', 'not_requested']);
    assert.strictEqual(state('webjob_notfound', 'fbgm').reason, MINING_NOT_FOUND_TEXT);
    assert.strictEqual(state('webjob_notfound', 'fbgm').word, 'No output');
    // the parameters are only read for what the report records nothing of: a tool that ran is `ran` whatever they say
    const ran = structuredClone(scenarios.webjob);
    ran.metadata.parameters.bgc_mining.mining_tools = ['antismash'];
    assert.strictEqual(miningToolState(ran, 'funbgcex').kind, 'ran');
  });

  // T448: a CLI or Snakemake consolidation records the tools it was told were asked for and its search / BiG-SCAPE / CoreFinder flags in the web job's shape, so the same reader
  // gives "not requested" and "no output" for its report. `miningStates.cli.records.json` holds the records the real `funsuite consolidate` writes (kept equal by
  // `tests/test_run_record.py`); they are laid over the twotools dataset (antiSMASH and FunBGCeX ran), the way the web job's are.
  it('reads the parameters a CLI or Snakemake run records like a web job\'s, and says "cannot tell" for a command that was not told its tools', () => {
    for (const source of ['cli', 'snakemake']) {
      const report = structuredClone(scenarios.twotools);
      report.metadata.parameters = cliRecords[source];
      const asked = kinds_of(report);
      // the command was told f-BGM and starfish: absent from the dataset, they are asked for and missing; antiSMASH and FunBGCeX ran and were not in the list
      assert.deepStrictEqual([asked.fbgm, asked.starfish, asked.antismash, asked.funbgcex], ['not_found', 'not_found', 'ran', 'ran'], source);
      assert.deepStrictEqual([asked.cassis, asked.icsbgc], ['not_requested', 'not_requested'], source);
      assert.strictEqual(miningToolState(report, 'fbgm').reason, MINING_NOT_FOUND_TEXT);
      assert.strictEqual(miningToolState(report, 'cassis').reason, MINING_NOT_REQUESTED_TEXT);
    }
    const untold = structuredClone(scenarios.minimal);
    untold.metadata.parameters = cliRecords.untold;
    assert.strictEqual(miningToolState(untold, 'starfish').kind, 'not_in_report');
    assert.strictEqual(miningToolState(untold, 'cassis').reason, MINING_NOT_IN_REPORT_TEXT);
    assert.strictEqual(cliRecords.untold.bgc_mining.mining_tools, undefined);
    assert.deepStrictEqual([cliRecords.cli.source, cliRecords.snakemake.source], ['funsuite-cli', 'funsuite-snakemake']);
  });

  it('reads the search and BiG-SCAPE of a job whose report holds no record of them from the job\'s parameters', () => {
    const search = state('webjob_nomibig_noparams', 'mibig_blast');
    assert.deepStrictEqual([search.kind, search.reason], ['skipped', "This job's parameters record the MIBiG search as not run (bgc_mining.mibig_blast.run is false)."]);
    const bigscape = state('webjob_nomibig_noparams', 'bigscape');
    assert.deepStrictEqual([bigscape.kind, bigscape.reason], ['not_found', 'The job asked for BiG-SCAPE, but the report holds no record of its run.']);
    const ran = structuredClone(scenarios.webjob_nomibig_noparams);
    ran.metadata.parameters.bgc_mining.mibig_blast.run = true;
    assert.strictEqual(miningToolState(ran, 'mibig_blast').kind, 'ran');
    // a report with no search record and no job cannot say
    const old = state('old', 'mibig_blast');
    assert.strictEqual(old.kind, 'not_in_report');
    assert.match(old.reason, /records neither a MIBiG search nor whether one was asked for/);
    assert.strictEqual(state('webjob_nomibig_noparams', 'mibig_blast').word, 'Skipped');
  });

  it('lists the rows a page draws, the failures and gaps first, and keeps the tools it holds nothing of out of them', () => {
    const rows = (name) => miningRows(miningStates(scenarios[name])).map((s) => `${s.tool}:${s.kind}`);
    assert.deepStrictEqual(rows('full'), ['icsbgc:ran_empty', 'antismash:ran', 'funbgcex:ran', 'fbgm:ran', 'starfish:ran', 'mibig_blast:ran', 'bigscape:ran']);
    assert.deepStrictEqual(rows('nomibig').slice(0, 2), ['mibig_blast:skipped', 'icsbgc:ran_empty']);
    assert.deepStrictEqual(rows('corefinder_failed').slice(0, 1), ['corefinder:failed']);
    assert.deepStrictEqual(rows('webjob_notfound').slice(0, 3), ['fbgm:not_found', 'starfish:not_found', 'corefinder:not_found']);
    const states = miningStates(scenarios.webjob);
    assert.deepStrictEqual(miningNotRequested(states).map((s) => s.tool), ['fbgm', 'cassis', 'icsbgc', 'starfish', 'corefinder']);
    assert.deepStrictEqual(miningNotInReport(states).map((s) => s.tool), []);
    assert.deepStrictEqual(miningNotInReport(miningStates(scenarios.minimal)).map((s) => s.tool), ['funbgcex', 'fbgm', 'cassis', 'icsbgc', 'starfish', 'corefinder']);
    assert.ok(!miningRows(states).some((s) => s.kind === 'not_requested' || s.kind === 'not_in_report'));
    assert.strictEqual(miningRowId('mibig_blast'), 'mining-state-mibig-blast');
  });
});

describe('starfish: the one mining tool four views ask about (T431)', () => {
  it('has captains, none, or is not in the report, with the sentence for each', () => {
    assert.strictEqual(starfishRunState(scenarios.full), 'captains');
    assert.strictEqual(starfishRunState(scenarios.zerobgc), 'captains');
    assert.strictEqual(starfishRunState(scenarios.minimal), 'not_in_report');
    assert.strictEqual(starfishRunState(scenarios.webjob), 'not_requested');
    assert.strictEqual(starfishRunState(scenarios.webjob_notfound), 'not_found');
    const none = { ...scenarios.full, starfish_captains: [] };
    assert.strictEqual(starfishRunState(none), 'no_captains');
    const older = { ...scenarios.full };
    delete older.starfish_captains;
    assert.strictEqual(starfishRunState(older), 'not_recorded');
    assert.deepStrictEqual(Object.keys(STARFISH_RUN_STATE_TEXT).sort(), ['no_captains', 'not_found', 'not_in_report', 'not_recorded', 'not_requested']);
    assert.deepStrictEqual(Object.keys(STARFISH_CELL_WORDS).sort(), Object.keys(STARFISH_RUN_STATE_TEXT).sort());
    assert.strictEqual(STARFISH_RUN_STATE_TEXT.no_captains, 'starfish found no candidate captain in this genome.');
    assert.match(STARFISH_RUN_STATE_TEXT.not_recorded, /consolidated before FunSuite recorded candidate captains/);
    // "not run" is never said: a report with no starfish and no job does not say whether starfish was asked
    for (const text of Object.values(STARFISH_RUN_STATE_TEXT)) assert.doesNotMatch(text, /not run|was not run/i);
  });

  it('is drawn (a tile, a chart, a column, a track) only when it ran', () => {
    const ran = (name) => starfishRan(starfishRunState(scenarios[name]));
    assert.deepStrictEqual(['full', 'zerobgc', 'old'].map(ran), [true, true, true]);
    assert.deepStrictEqual(['minimal', 'twotools', 'webjob', 'webjob_notfound'].map(ran), [false, false, false, false]);
    assert.strictEqual(starfishRan('no_captains'), true);
    assert.strictEqual(starfishRan('not_recorded'), true);
    assert.strictEqual(starfishRan('not_found'), false);
  });
});

describe('the words of a cell whose tool gave no value (T431)', () => {
  it('says "no reference match" only for a search the REPORT records as completed, and what the search did when it was not (T503)', () => {
    const cell = (name) => knownCluster({ mibig_top_hit: null }, mibigSearchContext(scenarios[name]));
    for (const name of ['full', 'nobigscape', 'twotools', 'webjob', 'webjob_notfound', 'corefinder_failed']) {
      assert.strictEqual(mibigSearchContext(scenarios[name]).search, 'completed', name);
      assert.deepStrictEqual([cell(name).status, cell(name).cause], ['no_reference_match', null], name);
      assert.match(cell(name).wording, /^No qualifying match in MIBiG 4\.0 or FunBGCs\. Absence of a match is not evidence of novelty/, name);
    }
    for (const name of ['nomibig', 'minimal', 'zerobgc', 'webjob_nomibig_noparams']) {
      assert.strictEqual(mibigSearchContext(scenarios[name]).search, 'skipped', name);
      assert.deepStrictEqual([cell(name).status, cell(name).cause], ['not_assessed', 'MIBiG search skipped'], name);
      assert.match(cell(name).wording, /^The MIBiG search was skipped: /);
    }
    assert.match(cell('nomibig').wording, /--skip-mibig-blast/);
    // a report that cannot say (written before the search was recorded) is not told "no reference match" either
    assert.strictEqual(miningToolState(scenarios.old, 'mibig_blast').kind, 'not_in_report');
    assert.deepStrictEqual([cell('old').status, cell('old').cause], ['not_assessed', 'no MIBiG search recorded']);
    // the release is the first hit's, and a report with no hit names none
    assert.strictEqual(mibigSearchContext(scenarios.full).release, '4.0');
    assert.strictEqual(mibigSearchContext(scenarios.zerobgc).release, null);
    assert.match(knownCluster({ mibig_top_hit: null }, { search: 'completed', reason: null, release: null }).wording, /^No qualifying match in MIBiG \(release not recorded\) or FunBGCs\./);
  });

  it('says "Unclustered" only when BiG-SCAPE ran, and its state otherwise', () => {
    for (const name of ['full', 'nomibig', 'old', 'twotools']) assert.deepStrictEqual([noGcfWords(scenarios[name]).word, noGcfWords(scenarios[name]).ran], ['Unclustered', true], name);
    assert.deepStrictEqual([noGcfWords(scenarios.nobigscape).word, noGcfWords(scenarios.nobigscape).ran], ['BiG-SCAPE skipped', false]);
    assert.match(noGcfWords(scenarios.nobigscape).title, /--skip-bigscape/);
    assert.strictEqual(noGcfWords(scenarios.webjob_nomibig_noparams).word, 'No BiG-SCAPE record');
  });

  it('lists the callers that ran on the sample and have no prediction on a cluster, never a tool that did not run', () => {
    const bgc = (name, id) => scenarios[name].bgcs.find((b) => b.consolidated_id === id);
    // BGC_002 is called by FunBGCeX alone: antiSMASH ran (6 predictions elsewhere) and f-BGM ran (3), icsBGC ran and called nothing
    const silent = toolsWithoutCallHere(scenarios.full, bgc('full', 'BGC_002_NC_007199.1'));
    assert.deepStrictEqual(silent.map((s) => [s.tool, s.kind]), [['antismash', 'ran'], ['fbgm', 'ran'], ['icsbgc', 'ran_empty']]);
    assert.ok(!silent.some((s) => s.tool === 'starfish'), 'starfish calls no BGC');
    // a tool the report holds nothing of is not "silent here"
    assert.deepStrictEqual(toolsWithoutCallHere(scenarios.twotools, bgc('twotools', 'BGC_002_NC_007199.1')).map((s) => s.tool), ['antismash']);
    // BGC_007 is called by antiSMASH, FunBGCeX and f-BGM
    assert.deepStrictEqual(toolsWithoutCallHere(scenarios.full, bgc('full', 'BGC_007_NC_007199.1')).map((s) => s.tool), ['icsbgc']);
  });

  it('does not list CoreFinder as silent on a cluster that keeps its answer as evidence only (T611)', () => {
    // `old` holds a completed CoreFinder run: its state is `ran`. A BGC no detector called has no CoreFinder tool prediction, only the record.
    assert.strictEqual(state('old', 'corefinder').kind, 'ran');
    const bgc = structuredClone(scenarios.old.bgcs[0]);
    bgc.tool_predictions = bgc.tool_predictions.filter((p) => p.tool_name !== 'CoreFinder');
    assert.ok(toolsWithoutCallHere(scenarios.old, bgc).some((s) => s.tool === 'corefinder'), 'with no prediction and no record the run gave the cluster nothing');
    bgc.metadata = { ...bgc.metadata, corefinder_evidence: { tool_name: 'CoreFinder', role: 'evidence_only', raw_class: 'Alkaloid' } };
    assert.ok(!toolsWithoutCallHere(scenarios.old, bgc).some((s) => s.tool === 'corefinder'), 'its labels of the genes are evidence on the cluster');
    // only CoreFinder is spared: the callers that ran and gave the cluster nothing are still listed
    assert.deepStrictEqual(toolsWithoutCallHere(scenarios.old, bgc).map((s) => s.tool), toolsWithoutCallHere(scenarios.old, { ...bgc, metadata: {} }).map((s) => s.tool).filter((t) => t !== 'corefinder'));
  });

  it('uses the sentence "the record gives no reason" for a recorded status that carries none', () => {
    const blank = structuredClone(scenarios.nomibig);
    blank.metadata.mibig_blast = { status: 'skipped', reason: '  ' };
    blank.metadata.bigscape = { status: 'skipped', reason: '' };
    assert.strictEqual(miningToolState(blank, 'mibig_blast').reason, NO_REASON_RECORDED);
    assert.strictEqual(miningToolState(blank, 'bigscape').reason, NO_REASON_RECORDED);
    const cf = structuredClone(scenarios.corefinder_failed);
    cf.metadata.corefinder = { status: 'failed' };
    assert.strictEqual(miningToolState(cf, 'corefinder').reason, NO_REASON_RECORDED);
  });
});

describe('The mining states can fail: mutated copies of utils/toolStates.ts disagree with them (T431)', () => {
  const utils = path.join(here, '..', 'utils');
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'funsuite-miningstates-'));
  after(() => fs.rmSync(dir, { recursive: true, force: true }));
  const pending = ['toolStates.ts'];
  const copied = new Set();
  while (pending.length > 0) {
    const file = pending.pop();
    if (copied.has(file)) continue;
    copied.add(file);
    fs.copyFileSync(path.join(utils, file), path.join(dir, file));
    for (const m of fs.readFileSync(path.join(utils, file), 'utf-8').matchAll(/from '\.\/([\w-]+\.ts)'/g)) pending.push(m[1]);
  }
  const source = fs.readFileSync(path.join(utils, 'toolStates.ts'), 'utf-8');
  let n = 0;
  const load = async (from, to) => {
    assert.ok(source.includes(from), `mutation anchor missing: ${from} (utils/toolStates.ts no longer has this shape)`);
    const file = path.join(dir, `mining-mutant-${n++}.ts`);
    fs.writeFileSync(file, source.replace(from, to));
    return import(pathToFileURL(file).href);
  };
  // what the unmutated module answers, written down above; a mutant must disagree with at least one of these
  const checks = (m) => {
    const wrong = [];
    const k = (name, tool) => m.miningToolState(scenarios[name], tool).kind;
    const expect = (label, got, want) => {
      if (JSON.stringify(got) !== JSON.stringify(want)) wrong.push(`${label}: ${JSON.stringify(got)} instead of ${JSON.stringify(want)}`);
    };
    expect('a skipped search', k('nomibig', 'mibig_blast'), 'skipped');
    expect('a skipped BiG-SCAPE', k('nobigscape', 'bigscape'), 'skipped');
    expect('a failed CoreFinder', k('corefinder_failed', 'corefinder'), 'failed');
    expect('a tool absent from a CLI report', k('minimal', 'starfish'), 'not_in_report');
    expect('a tool a job did not ask for', k('webjob', 'fbgm'), 'not_requested');
    expect('a tool a job asked for and the report lacks', k('webjob_notfound', 'fbgm'), 'not_found');
    expect('a caller that called nothing', k('full', 'icsbgc'), 'ran_empty');
    expect('a caller that predicted', k('full', 'antismash'), 'ran');
    expect('the notes of a run', m.miningToolState(scenarios.full, 'icsbgc').notes, scenarios.full.metadata.tool_runs.icsbgc.notes);
    expect('the failure reason', m.miningToolState(scenarios.corefinder_failed, 'corefinder').reason, scenarios.corefinder_failed.metadata.corefinder.error);
    expect('the skip reason', m.miningToolState(scenarios.nomibig, 'mibig_blast').reason, scenarios.nomibig.metadata.mibig_blast.reason);
    expect('the search sentence', m.miningToolState(scenarios.full, 'mibig_blast').reason, scenarios.full.metadata.mibig_blast.summary);
    expect('a search known only from the job', k('webjob_nomibig_noparams', 'mibig_blast'), 'skipped');
    expect('starfish in a report with captains', m.starfishRunState(scenarios.full), 'captains');
    expect('starfish absent', m.starfishRunState(scenarios.minimal), 'not_in_report');
    expect('starfish not asked', m.starfishRunState(scenarios.webjob), 'not_requested');
    expect('the search of a skipped run', m.mibigSearchContext(scenarios.nomibig).search, 'skipped');
    expect('the search of a run that ran', m.mibigSearchContext(scenarios.full).search, 'completed');
    expect('the search of a report that cannot say', m.mibigSearchContext(scenarios.old).search, 'unrecorded');
    expect('the search a job asked for and the report does not record', m.mibigSearchContext(scenarios.webjob_nomibig_noparams).search, 'skipped');
    expect('the cell of a skipped BiG-SCAPE', m.noGcfWords(scenarios.nobigscape).word, 'BiG-SCAPE skipped');
    expect('the cell of a singleton', m.noGcfWords(scenarios.full).word, 'Unclustered');
    expect('the silent callers of a cluster', m.toolsWithoutCallHere(scenarios.full, scenarios.full.bgcs[1]).map((s) => s.tool), ['antismash', 'fbgm', 'icsbgc']);
    const evidenceOnly = structuredClone(scenarios.old.bgcs[0]);
    evidenceOnly.tool_predictions = evidenceOnly.tool_predictions.filter((p) => p.tool_name !== 'CoreFinder');
    evidenceOnly.metadata = { ...evidenceOnly.metadata, corefinder_evidence: { tool_name: 'CoreFinder', role: 'evidence_only' } };
    expect('CoreFinder with an evidence-only answer is not silent', m.toolsWithoutCallHere(scenarios.old, evidenceOnly).some((s) => s.tool === 'corefinder'), false);
    expect('the rows', m.miningRows(m.miningStates(scenarios.webjob)).map((s) => s.tool), ['antismash', 'funbgcex', 'mibig_blast', 'bigscape']);
    return wrong;
  };
  it('is clean when unmutated', async () => {
    assert.deepStrictEqual(checks(await load('export const MINING_NOT_FOUND_TEXT', 'export const MINING_NOT_FOUND_TEXT')), []);
  });
  const MUTANTS = [
    ['a tool absent from a CLI report is "not run"', "if (requested === null) return mining(tool, 'not_in_report', { reason: MINING_NOT_IN_REPORT_TEXT });", "if (requested === null) return mining(tool, 'not_requested', { reason: MINING_NOT_IN_REPORT_TEXT });"],
    ['a tool a job asked for is "not requested"', "? mining(tool, 'not_found', { reason: MINING_NOT_FOUND_TEXT })\n    : mining(tool, 'not_requested', { reason: MINING_NOT_REQUESTED_TEXT });", "? mining(tool, 'not_requested', { reason: MINING_NOT_FOUND_TEXT })\n    : mining(tool, 'not_requested', { reason: MINING_NOT_REQUESTED_TEXT });"],
    ['a caller with 0 predictions "ran"', "return predictions === 0\n    ? mining(tool, 'ran_empty'", "return predictions === -1\n    ? mining(tool, 'ran_empty'"],
    ['a failed CoreFinder is "skipped"', "if (record?.status === 'failed') return mining('corefinder', 'failed'", "if (record?.status === 'failed') return mining('corefinder', 'skipped'"],
    ['a failed CoreFinder has no reason', "return mining('corefinder', 'failed', { reason: trimmed(record.error) ?? NO_REASON_RECORDED });", "return mining('corefinder', 'failed', { reason: null });"],
    ['a skipped search has no reason', "return mining('mibig_blast', 'skipped', { reason: trimmed(record.reason) ?? NO_REASON_RECORDED });", "return mining('mibig_blast', 'skipped', { reason: null });"],
    ['a completed search says nothing of itself', "if (record?.status === 'completed') return mining('mibig_blast', 'ran', { reason: trimmed(record.summary) });", "if (record?.status === 'completed') return mining('mibig_blast', 'ran', { reason: null });"],
    ['the job\'s parameters are not read for the search', "if (asked === false) return mining('mibig_blast', 'skipped'", "if (asked === null) return mining('mibig_blast', 'skipped'"],
    ['a skipped search is "completed" for the known-cluster reader', "if (state.kind === 'skipped') return { search: 'skipped', reason: state.reason ?? NO_REASON_RECORDED, release };", "if (state.kind === 'skipped') return { search: 'completed', reason: null, release };"],
    ['a completed search is not read from the report', "  if (report.metadata?.mibig_blast?.status === 'completed') return { search: 'completed', reason: null, release };\n", ""],
    ['a report that cannot say is told the search ran', "return { search: 'unrecorded', reason: state.reason, release };", "return { search: 'completed', reason: null, release };"],
    ['a singleton is said when BiG-SCAPE was skipped', "if (state.kind === 'ran') return { word: 'Unclustered'", "if (state.kind !== 'ran_never') return { word: 'Unclustered'"],
    ['starfish with captains is "no captains"', "} else if (report.starfish_captains.length > 0) {\n    return 'captains';", "} else if (report.starfish_captains.length > 99) {\n    return 'captains';"],
    ['starfish absent is "not requested"', "if (requested === null) return 'not_in_report';\n  return requested.has", "if (requested === null) return 'not_requested';\n  return requested.has"],
    ['starfish not requested is "not found"', "return requested.has(MINING_TOOL_LABELS.starfish) ? 'not_found' : 'not_requested';", "return requested.has(MINING_TOOL_LABELS.starfish) ? 'not_found' : 'not_found';"],
    ['the notes of a run are dropped', "const notes = key ? runs[key].notes : [];", "const notes: string[] = [];"],
    ['a tool that ran is silent on a cluster it called', "(s.kind === 'ran' || s.kind === 'ran_empty') && !called.has(s.label)", "(s.kind === 'ran' || s.kind === 'ran_empty') && called.has(s.label)"],
    ['CoreFinder with an evidence-only answer is silent on its cluster', "if (bgc.metadata?.corefinder_evidence) called.add(MINING_TOOL_LABELS.corefinder);", "if (bgc.metadata?.corefinder_evidence_never) called.add(MINING_TOOL_LABELS.corefinder);"],
    ['the rows keep the tools the report holds nothing of', "states.filter((s) => s.kind !== 'not_requested' && s.kind !== 'not_in_report')", "states.filter((s) => s.kind !== 'ran_never')"],
  ];
  for (const [name, from, to] of MUTANTS) {
    it(`fails when ${name}`, async () => {
      assert.notDeepStrictEqual(checks(await load(from, to)), [], 'the checks must disagree with this mutant');
    });
  }
});

describe('the reason an anchor-only span records is read once and verbatim (T431)', async () => {
  const { anchorOnlyNotes } = await import('../utils/boundaryProvenance.ts');
  // evidence rows of the shape the icsBGC parser writes (`metadata.boundary_method` / `boundary_note`); the real datasets above hold none anchor-only
  const evidence = (metadata) => ({ method: 'funsuite-heuristic:icsbgc-anchor', metadata });
  const NOTE = 'cassis.pl was skipped (--skip-cassis), so the locus is the anchor gene alone';

  it('lists each recorded note of an anchor-only evidence once, and nothing for a span that was computed or gave no note', () => {
    const rows = [
      evidence({ boundary_method: 'not_computed', boundary_note: NOTE }),
      evidence({ boundary_method: 'not_computed', boundary_note: NOTE }),
      evidence({ boundary_method: 'not_computed', boundary_note: 'a second reason' }),
      evidence({ boundary_method: 'not_computed' }),
      evidence({ boundary_method: 'upstream:cassis@aacb854', boundary_note: 'delimited: not an anchor-only span' }),
      evidence({}),
    ];
    assert.deepStrictEqual(anchorOnlyNotes(rows), [NOTE, 'a second reason']);
    assert.deepStrictEqual(anchorOnlyNotes([]), []);
    assert.deepStrictEqual(anchorOnlyNotes(null), []);
    assert.deepStrictEqual(anchorOnlyNotes(scenarios.full.bgcs[0].tool_predictions), [], 'the real tool records of the datasets are all delimited or tool spans');
  });
});
