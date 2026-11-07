import { describe, it, after } from 'node:test';
import assert from 'node:assert';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

import * as summary from '../utils/completionSummary.ts';
import { ANALYSIS_STEPS, STEPS } from '../utils/steps.ts';

// T304: `utils/completionSummary.ts` words what a finished job produced from the job record and the tool cards the server sent, and
// from nothing else. Until T304 the completion dialog said, for every completed job, that RAIChU structures were synthesized and
// molecular weights computed; T266's live job (one BGC, route Class only) completed with no structure, no SMILES and no molecular
// weight. This file checks the helper three ways, as `steps.test.mjs` checks the step map:
//   1. against the server: the ids of the cards it always prints exist in `job_manager.py` in the stage it expects, the card
//      lines of the fixtures are shaped as `pipeline_runner.py` writes them, and the stages are the five of the step map;
//   2. against hand-written job records: the T266 job (a card that produced nothing says so, as a count the card gave, not a
//      claim), a job with structures, a card that did not run / failed / was stopped / never started, opt-in cards, the server's
//      order, a step a web job does not run, a cancelled and a failed job;
//   3. against mutants: every rule is changed in a copy of the module, and the battery must notice.
// T415 adds three things to the module and to the battery: the headings of a completed job worded from its cards too (a card the runner
// set `failed` under a job that completed is never worded under a success heading), the count of failed cards (from the cards'
// statuses, never from text), and the heading of the status panel of a cancelled or failed job.

const here = path.dirname(fileURLToPath(import.meta.url));
const webDir = path.resolve(here, '..', '..');
const repoRoot = path.resolve(webDir, '..');
const read = (...parts) => fs.readFileSync(path.join(repoRoot, ...parts), 'utf-8');
const jobManager = read('src', 'funsuite_bgc_np', 'server', 'job_manager.py');
const runner = read('src', 'funsuite_bgc_np', 'server', 'pipeline_runner.py');

const STAGE_OF = {
  _GENE_PREDICTION: 'gene-prediction',
  _MINING: 'bgc-mining',
  _ANNOTATE: 'bgc-annotate',
  _STRUCTURE: 'chemical-structure',
  _CLASSIFICATION: 'chemical-classification',
  _BIOACTIVITY: 'bioactivity-properties',
};

/** The cards of `ALL_PIPELINE_TOOLS`, parsed from the Python source in the server's order: [{ id, name, stage, optIn }]. */
function serverCards() {
  const block = jobManager.slice(jobManager.indexOf('ALL_PIPELINE_TOOLS = ['), jobManager.indexOf('\n]\n', jobManager.indexOf('ALL_PIPELINE_TOOLS = [')));
  const cards = [...block.matchAll(/\{"id": "([a-z_]+)", "name": "([^"]+)", "stage": (_[A-Z_]+)(, "optIn": True)?\}/g)].map((m) => ({
    id: m[1],
    name: m[2],
    stage: STAGE_OF[m[3]],
    optIn: Boolean(m[4]),
  }));
  assert.ok(cards.length >= 20, `job_manager.py: ALL_PIPELINE_TOOLS is not in the expected shape (${cards.length} cards parsed)`);
  return cards;
}

/** The stages as `GET /api/pipeline/tools` sends them (`PIPELINE_STAGES`): the step map, plus what a stage runs without a card. */
const stageOf = (step) => ({
  id: step.id,
  order: step.order,
  badge: `Step ${step.order}`,
  title: step.title,
  after: [...step.after],
  alsoRuns: step.id === 'chemical-classification' ? ['MIBiG-hit class', 'FunSuite rule class'] : [],
  optIn: step.id === 'gene-prediction',
});
/** The five analysis stages every job runs (most checks below). */
const STAGES = ANALYSIS_STEPS.map(stageOf);
/** The six stages the server sends since T553: opt-in Gene Prediction first. */
const STAGES_WITH_STEP_ZERO = STEPS.map(stageOf);

/**
 * A job record's cards: every card of the server with `over` ({ id: [status, snippet] }) applied, the others `pending`; an opt-in
 * card is `bypassed` ("Not requested") from the job's start, as the runner sets it (`pipeline_runner.py`: `PARAS_NOT_REQUESTED`...).
 */
function tools(over = {}) {
  return serverCards().map((card) => {
    const [status, logSnippet] = over[card.id] ?? (card.optIn ? ['bypassed', 'Not requested'] : ['pending', '']);
    return { id: card.id, name: card.name, stage: card.stage, status, logSnippet, optIn: card.optIn };
  });
}

const ALL_STAGES = STAGES.map((stage) => stage.id);
/** The record of a job that ended: every stage in `ended` has a time; `running` are the stages still listed as running. */
const job = (status, ended = ALL_STAGES, running = []) => ({
  status,
  running_stages: running,
  stage_durations: Object.fromEntries(ended.map((stage) => [stage, '4s'])),
});

/** The snippet `_report_paras_status` writes (pipeline_runner.py) for a job that asked PARAS. */
const PARAS_SNIPPET = 'PARAS (paras, vote_fraction): 0 A-domain record(s) carry its call; 0 protein(s) asked in 1 driver run(s), 0 A domain(s) found';

/** What `_report_npclassifier_status` and `_report_classyfire_status` write when no whole predicted SMILES reached them. */
const NO_SMILES_TO_CLASSIFY = 'No predicted SMILES to classify';
/** The snippets the same two functions write for one classified BGC (pipeline_runner.py). */
const NPCLASSIFIER_SNIPPET = '1 BGC(s) classified, 0 SMILES failed';
const CLASSYFIRE_SNIPPET = '1 BGC(s) classified, 0 SMILES unclassified/failed, 1 quer(y/ies) submitted, 0 cache hit(s)';

// The cards of T266's live job (120 kb of NC_007199.1: one BGC, route Class only), in the words the runner writes them.
const CLASS_ONLY = {
  consensus: ['completed', 'Merged candidate clusters into consensus dataset'],
  bgc_annotate: ['completed', 'No annotator ran (status complete); no gene or BGC summary (reconciliation did not run)'],
  tractability: ['completed', '1 BGC(s) routed: 1 Class only; 0 of 1 carry a structure'],
  stachelhaus_nn: ['bypassed', 'No A domain kept in the report'],
  raichu: ['completed', '0 SMILES and 0 product SVG(s) for 0 Assembled BGC(s)'],
  bgcmap: ['bypassed', 'No RAIChU SMILES to score'],
  pikachu: ['completed', '0 molecular weight(s) from predicted SMILES'],
  // Chemical Classification (T466, board decision 84: one line for each tool): no predicted SMILES, so neither tool had anything to classify
  npclassifier: ['bypassed', NO_SMILES_TO_CLASSIFY],
  classyfire: ['bypassed', NO_SMILES_TO_CLASSIFY],
  antismash: ['completed', 'antismash mining execution finished'],
  // PARAS is on by default since T453 (board decision 56): its card is a result card, filled from the report's `metadata.paras`
  paras: ['completed', PARAS_SNIPPET],
  chamois: ['bypassed', 'Not requested'],
  deeppk: ['bypassed', 'Not requested'],
};

// A job with a structure: the same cards, with the counts the runner writes for one Assembled BGC.
const WITH_STRUCTURE = {
  ...CLASS_ONLY,
  tractability: ['completed', '3 BGC(s) routed: 1 Assembled, 2 Class only; 1 of 3 carry a structure'],
  raichu: ['completed', '1 SMILES and 1 product SVG(s) for 1 Assembled BGC(s)'],
  bgcmap: ['completed', '1 of 1 structure(s) scored'],
  pikachu: ['completed', '1 molecular weight(s) from predicted SMILES'],
  npclassifier: ['completed', NPCLASSIFIER_SNIPPET],
  classyfire: ['completed', CLASSYFIRE_SNIPPET],
};

const line = (stage, card, status, tone, words) => ({ stageId: stage, cardId: card, status, tone, words });
/** The fields of a `ResultLine` the oracles pin (the title and the short name are checked on their own). */
const brief = (lines) => lines.map(({ stageId, cardId, status, tone, words }) => ({ stageId, cardId, status, tone, words }));

/** Everything the battery expects of a copy of the module; returns the list of what it got wrong (empty for the real one). */
function battery(mod) {
  const wrong = [];
  const check = (name, fn) => {
    try {
      fn();
    } catch (error) {
      wrong.push(`${name}: ${String(error.message).split('\n').slice(0, process.env.T304_VERBOSE ? 40 : 1).join('\n')}`);
    }
  };
  const lines = (over, jobStages = STAGES) => mod.completionLines(jobStages, tools(over));

  check('the result cards are the five that carry what a step produced (BGC-MAC left them: decision 55), PARAS (on by default since T453) and the two classifiers, one line each (T466), in the order of the steps', () => {
    assert.deepStrictEqual([...mod.RESULT_CARD_IDS], ['consensus', 'bgc_annotate', 'tractability', 'raichu', 'paras', 'npclassifier', 'classyfire', 'pikachu']);
  });

  check('a job with no structure (T266): each card says what it recorded, and none claims a structure', () => {
    assert.deepStrictEqual(brief(lines(CLASS_ONLY)), [
      line('bgc-mining', 'consensus', 'completed', 'produced', 'Merged candidate clusters into consensus dataset'),
      line('bgc-annotate', 'bgc_annotate', 'completed', 'produced', 'No annotator ran (status complete); no gene or BGC summary (reconciliation did not run)'),
      line('chemical-structure', 'tractability', 'completed', 'produced', '1 BGC(s) routed: 1 Class only; 0 of 1 carry a structure'),
      line('chemical-structure', 'raichu', 'completed', 'produced', '0 SMILES and 0 product SVG(s) for 0 Assembled BGC(s)'),
      line('chemical-structure', 'paras', 'completed', 'produced', PARAS_SNIPPET),
      line('chemical-classification', 'npclassifier', 'bypassed', 'none', `did not run: ${NO_SMILES_TO_CLASSIFY}`),
      line('chemical-classification', 'classyfire', 'bypassed', 'none', `did not run: ${NO_SMILES_TO_CLASSIFY}`),
      line('bioactivity-properties', 'pikachu', 'completed', 'produced', '0 molecular weight(s) from predicted SMILES'),
    ]);
    const text = lines(CLASS_ONLY).map((l) => `${l.stageTitle} ${l.cardName} ${l.words}`).join('\n');
    assert.doesNotMatch(text, /synthesi[sz]ed|computed|predicted\b.*classes/i);
  });

  check('a job with a structure says its counts in the cards\' words', () => {
    const got = lines(WITH_STRUCTURE).map((l) => l.words);
    assert.ok(got.includes('1 SMILES and 1 product SVG(s) for 1 Assembled BGC(s)'));
    assert.ok(got.includes('1 molecular weight(s) from predicted SMILES'));
    assert.ok(got.includes('3 BGC(s) routed: 1 Assembled, 2 Class only; 1 of 3 carry a structure'));
  });

  check('Chemical Classification has one line for each of its two tools again (T466): the cards\' own counts, never parsed, and a tool that failed says so', () => {
    const got = brief(lines(WITH_STRUCTURE)).filter((l) => l.stageId === 'chemical-classification');
    assert.deepStrictEqual(got, [
      line('chemical-classification', 'npclassifier', 'completed', 'produced', NPCLASSIFIER_SNIPPET),
      line('chemical-classification', 'classyfire', 'completed', 'produced', CLASSYFIRE_SNIPPET),
    ]);
    const names = lines(WITH_STRUCTURE).filter((l) => l.stageId === 'chemical-classification').map((l) => l.cardName);
    assert.deepStrictEqual(names, ['NPClassifier', 'ClassyFire']);
    // ClassyFire's server answered HTTP 500 (T429's job): NP-Classifier's line is its own count, ClassyFire's is a failure under no success heading
    const down = brief(lines({ ...WITH_STRUCTURE, classyfire: ['failed', 'All 1 SMILES unclassified or failed at https://example.org (HTTP 500)'] })).filter((l) => l.stageId === 'chemical-classification');
    assert.deepStrictEqual(down, [
      line('chemical-classification', 'npclassifier', 'completed', 'produced', NPCLASSIFIER_SNIPPET),
      line('chemical-classification', 'classyfire', 'failed', 'problem', 'failed: All 1 SMILES unclassified or failed at https://example.org (HTTP 500)'),
    ]);
    // a step the server lists no tool for has no line, and the line of a tool whose card the record lacks is not invented
    assert.deepStrictEqual(mod.completionLines(STAGES, tools(WITH_STRUCTURE).filter((t) => t.id !== 'classyfire')).filter((l) => l.stageId === 'chemical-classification').map((l) => l.cardId), ['npclassifier']);
  });

  check('a line names its step by the server\'s title and its card without the parenthesis', () => {
    const raichu = lines(CLASS_ONLY).find((l) => l.cardId === 'raichu');
    assert.strictEqual(raichu.stageTitle, 'Chemical Structure');
    assert.strictEqual(raichu.cardName, 'RAIChU Enzymatic Synthesis');
    const pikachu = lines(CLASS_ONLY).find((l) => l.cardId === 'pikachu');
    assert.strictEqual(pikachu.cardName, 'PIKAChU');
    assert.strictEqual(pikachu.stageTitle, 'Bioactivity & Properties');
    const annotate = lines(CLASS_ONLY).find((l) => l.cardId === 'bgc_annotate');
    assert.strictEqual(annotate.cardName, 'Annotation runner');
  });

  check('a result card that produced nothing says so in a word of its status, with the reason it gave', () => {
    const got = brief(
      lines({
        consensus: ['bypassed', 'Consolidation skipped'],
        tractability: ['failed', 'Structure routing failed; see the log'],
        raichu: ['stopped', 'Stopped: the job was cancelled'],
        pikachu: ['pending', ''],
        bgc_annotate: ['running', ''],
      })
    );
    assert.deepStrictEqual(got, [
      line('bgc-mining', 'consensus', 'bypassed', 'none', 'did not run: Consolidation skipped'),
      line('bgc-annotate', 'bgc_annotate', 'running', 'none', 'no result recorded (the card is still running): the card records no reason'),
      line('chemical-structure', 'tractability', 'failed', 'problem', 'failed: Structure routing failed; see the log'),
      line('chemical-structure', 'raichu', 'stopped', 'problem', 'stopped: Stopped: the job was cancelled'),
      line('chemical-structure', 'paras', 'pending', 'none', 'no result recorded (the card never started): the card records no reason'),
      line('chemical-classification', 'npclassifier', 'pending', 'none', 'no result recorded (the card never started): the card records no reason'),
      line('chemical-classification', 'classyfire', 'pending', 'none', 'no result recorded (the card never started): the card records no reason'),
      line('bioactivity-properties', 'pikachu', 'pending', 'none', 'no result recorded (the card never started): the card records no reason'),
    ]);
    // a card that did not run and gave no reason says so, never an invented one
    const bare = lines({ bgc_annotate: ['bypassed', ''] }).find((l) => l.cardId === 'bgc_annotate');
    assert.strictEqual(bare.words, 'did not run: the card records no reason');
  });

  check('a finished card with no summary line says only that it finished, never a count', () => {
    const l = lines({ raichu: ['completed', '   '] }).find((x) => x.cardId === 'raichu');
    assert.strictEqual(l.words, 'finished; the card records no summary line');
    assert.strictEqual(l.tone, 'produced');
  });

  check('a snippet is printed as the server wrote it, trimmed, never parsed', () => {
    const l = lines({ pikachu: ['completed', '  0 molecular weight(s) from predicted SMILES; 2 partial structure(s) withheld (wildcard atom: a fragment has no molecular weight)\n'] }).find((x) => x.cardId === 'pikachu');
    assert.strictEqual(l.words, '0 molecular weight(s) from predicted SMILES; 2 partial structure(s) withheld (wildcard atom: a fragment has no molecular weight)');
  });

  check('an unknown card status is worded as what it is, never as undefined', () => {
    const l = lines({ raichu: ['paused', 'x'] }).find((v) => v.cardId === 'raichu');
    assert.ok(l && !/undefined/.test(l.words) && l.tone === 'none' && l.words.includes('paused') && l.words.endsWith(': x'), JSON.stringify(l));
  });

  check('PARAS is a result card (on by default since T453) and says it did not run when turned off; an opt-in card the job asked for is printed from the card, one it did not ask for is not', () => {
    const asked = lines({ ...CLASS_ONLY, paras: ['completed', 'PARAS (standard): 4 A-domain record(s) carry its call'] });
    const paras = asked.find((l) => l.cardId === 'paras');
    assert.deepStrictEqual(paras && brief([paras])[0], line('chemical-structure', 'paras', 'completed', 'produced', 'PARAS (standard): 4 A-domain record(s) carry its call'));
    assert.strictEqual(paras.cardName, 'PARAS');
    const placed = asked.map((l) => l.cardId);
    assert.ok(placed.indexOf('paras') > placed.indexOf('raichu'), 'the PARAS card keeps the server\'s place in its step');
    const off = lines({ ...CLASS_ONLY, paras: ['bypassed', 'Not requested: PARAS did not run (turned off with the launcher\'s box; predictor_calls hold the other predictors only)'] });
    assert.deepStrictEqual(
      brief(off.filter((l) => l.cardId === 'paras')),
      [line('chemical-structure', 'paras', 'bypassed', 'none', 'did not run: Not requested: PARAS did not run (turned off with the launcher\'s box; predictor_calls hold the other predictors only)')]
    );
    assert.ok(!lines(CLASS_ONLY).some((l) => ['chamois', 'deeppk'].includes(l.cardId)), 'tools that were not requested are not "produced nothing"');
    const chamois = lines({ ...CLASS_ONLY, chamois: ['completed', '2 BGC(s) classified'], deeppk: ['failed', 'The Deep-PK server did not answer'] });
    assert.deepStrictEqual(
      chamois.filter((l) => ['chamois', 'deeppk'].includes(l.cardId)).map((l) => [l.cardId, l.tone, l.words]),
      [
        ['chamois', 'produced', '2 BGC(s) classified'],
        ['deeppk', 'problem', 'failed: The Deep-PK server did not answer'],
      ]
    );
  });

  check('a card that failed or was stopped is printed whatever it is, and a card that merely finished is not', () => {
    const l = lines({ ...CLASS_ONLY, bigscape: ['failed', 'BiG-SCAPE produced no result; see the BGC Mining log'], mibig_blast: ['stopped', 'Stopped: the job was cancelled'], fbgm: ['completed', 'fbgm mining execution finished'] });
    const ids = l.map((x) => x.cardId);
    assert.ok(ids.includes('bigscape') && ids.includes('mibig_blast'));
    assert.ok(!ids.includes('fbgm') && !ids.includes('antismash'));
    assert.strictEqual(l.find((x) => x.cardId === 'bigscape').words, 'failed: BiG-SCAPE produced no result; see the BGC Mining log');
  });

  check('the lines follow the order of the steps, then the order of the cards in the record (the server\'s)', () => {
    const reversed = [...tools(WITH_STRUCTURE)].reverse();
    const got = mod.completionLines(STAGES, reversed).map((l) => l.cardId);
    assert.deepStrictEqual(got, ['consensus', 'bgc_annotate', 'paras', 'raichu', 'tractability', 'classyfire', 'npclassifier', 'pikachu']);
    const shuffledStages = [...STAGES].reverse();
    assert.deepStrictEqual(mod.completionLines(shuffledStages, tools(WITH_STRUCTURE)).map((l) => l.cardId), ['pikachu', 'npclassifier', 'classyfire', 'tractability', 'raichu', 'paras', 'bgc_annotate', 'consensus']);
  });

  check('a card the server did not send is not invented', () => {
    const fewer = tools(CLASS_ONLY).filter((t) => t.id !== 'raichu' && t.id !== 'pikachu');
    assert.deepStrictEqual(mod.completionLines(STAGES, fewer).map((l) => l.cardId), ['consensus', 'bgc_annotate', 'tractability', 'paras', 'npclassifier', 'classyfire']);
    assert.deepStrictEqual(mod.completionLines(STAGES, []), []);
    assert.deepStrictEqual(mod.completionLines([], tools(CLASS_ONLY)), []);
  });

  check('a step the server lists no tool for has no lines and is named as not run', () => {
    const noClassification = tools(CLASS_ONLY).filter((t) => t.stage !== 'chemical-classification');
    const stagesWithout = STAGES.map((s) => (s.id === 'chemical-classification' ? { ...s, alsoRuns: [] } : s));
    assert.ok(!mod.completionLines(stagesWithout, noClassification).some((l) => l.stageId === 'chemical-classification'));
    const account = mod.stepAccount(stagesWithout, job('completed'), noClassification);
    assert.deepStrictEqual(account.notRun, ['Chemical Classification']);
    assert.ok(!account.finished.includes('Chemical Classification') && !account.unfinished.includes('Chemical Classification'));
    assert.deepStrictEqual(mod.stepSentences(account).slice(-1), ['Not run in a web job: Chemical Classification.']);
  });

  check('opt-in Gene Prediction (T553): a job that did not tick its box names it as not requested, never as unfinished or not run', () => {
    const unticked = { ...job('completed'), requested_stages: [] };
    const account = mod.stepAccount(STAGES_WITH_STEP_ZERO, unticked, tools(CLASS_ONLY));
    assert.deepStrictEqual(account, {
      finished: ['BGC Mining', 'BGC Annotate', 'Chemical Structure', 'Chemical Classification', 'Bioactivity & Properties'],
      unfinished: [],
      notRun: [],
      notRequested: ['Gene Prediction'],
    });
    assert.deepStrictEqual(mod.stepSentences(account).slice(-1), ['Not requested (opt-in): Gene Prediction.']);
  });

  check('opt-in Gene Prediction (T553): a job that ticked it finishes it first, and its card prints a line when it finished', () => {
    const ticked = { ...job('completed', ['gene-prediction', ...ALL_STAGES]), requested_stages: ['gene-prediction'] };
    const account = mod.stepAccount(STAGES_WITH_STEP_ZERO, ticked, tools({ ...CLASS_ONLY, gene_prediction: ['completed', '7 intact gene model(s) kept by the geneml strategy; 1 candidate(s) rejected by the intact-model gate'] }));
    assert.deepStrictEqual(account.finished, ['Gene Prediction', 'BGC Mining', 'BGC Annotate', 'Chemical Structure', 'Chemical Classification', 'Bioactivity & Properties']);
    assert.deepStrictEqual(account.notRequested, []);
    const l = mod.completionLines(STAGES_WITH_STEP_ZERO, tools({ ...CLASS_ONLY, gene_prediction: ['completed', '7 intact gene model(s) kept'] }));
    assert.deepStrictEqual(l[0] && [l[0].stageId, l[0].cardId, l[0].tone, l[0].words], ['gene-prediction', 'gene_prediction', 'produced', '7 intact gene model(s) kept']);
    // the unticked job's two cards are bypassed and print nothing
    assert.ok(!mod.completionLines(STAGES_WITH_STEP_ZERO, tools(CLASS_ONLY)).some((x) => x.stageId === 'gene-prediction'));
  });

  check('a completed job: every step the record gives a time is finished, in the server\'s order', () => {
    const account = mod.stepAccount(STAGES, job('completed'), tools(CLASS_ONLY));
    assert.deepStrictEqual(account, {
      finished: ['BGC Mining', 'BGC Annotate', 'Chemical Structure', 'Chemical Classification', 'Bioactivity & Properties'],
      unfinished: [],
      notRun: [],
      notRequested: [],
    });
    assert.deepStrictEqual(mod.stepSentences(account), ['Steps finished: BGC Mining, BGC Annotate, Chemical Structure, Chemical Classification, Bioactivity & Properties.']);
  });

  check('a step the record does not show as finished is said, not counted among the finished', () => {
    const account = mod.stepAccount(STAGES, job('completed', ['bgc-mining', 'bgc-annotate', 'chemical-structure']), tools(CLASS_ONLY));
    assert.deepStrictEqual(account.finished, ['BGC Mining', 'BGC Annotate', 'Chemical Structure']);
    assert.deepStrictEqual(account.unfinished, ['Chemical Classification', 'Bioactivity & Properties']);
    assert.deepStrictEqual(mod.stepSentences(account), [
      'Steps finished: BGC Mining, BGC Annotate, Chemical Structure.',
      'Steps with no recorded end: Chemical Classification, Bioactivity & Properties.',
    ]);
  });

  check('a cancelled job: the step it stopped in is not finished and its stopped cards say so', () => {
    const cancelled = job('cancelled', ['bgc-mining', 'bgc-annotate', 'chemical-structure'], ['chemical-structure']);
    const account = mod.stepAccount(STAGES, cancelled, tools({ consensus: CLASS_ONLY.consensus, raichu: ['stopped', 'Stopped: the job was cancelled'] }));
    assert.deepStrictEqual(account.finished, ['BGC Mining', 'BGC Annotate']);
    assert.deepStrictEqual(account.unfinished, ['Chemical Structure', 'Chemical Classification', 'Bioactivity & Properties']);
    const l = mod.completionLines(STAGES, tools({ consensus: CLASS_ONLY.consensus, raichu: ['stopped', 'Stopped: the job was cancelled'] }));
    assert.deepStrictEqual(l.map((x) => [x.cardId, x.tone]), [
      ['consensus', 'produced'],
      ['bgc_annotate', 'none'],
      ['tractability', 'none'],
      ['raichu', 'problem'],
      ['paras', 'none'],
      ['npclassifier', 'none'],
      ['classyfire', 'none'],
      ['pikachu', 'none'],
    ]);
  });

  check('a failed job: the step that failed and the later ones are not finished', () => {
    const failed = job('failed', ['bgc-mining', 'bgc-annotate'], ['chemical-structure']);
    const account = mod.stepAccount(STAGES, failed, tools({ bgc_annotate: ['failed', 'funsuite bgc-annotate failed; see the BGC Annotate log'] }));
    assert.deepStrictEqual(account.finished, ['BGC Mining', 'BGC Annotate']);
    assert.deepStrictEqual(account.unfinished, ['Chemical Structure', 'Chemical Classification', 'Bioactivity & Properties']);
  });

  check('no job record: no step is finished', () => {
    assert.deepStrictEqual(mod.stepAccount(STAGES, null, tools()).finished, []);
  });

  check('the failed cards are counted from the cards\' statuses, and from nothing else (T415)', () => {
    assert.strictEqual(mod.failedCardCount([]), 0);
    assert.strictEqual(mod.failedCardCount(tools(CLASS_ONLY)), 0);
    assert.strictEqual(mod.failedCardCount(tools({ ...CLASS_ONLY, raichu: ['failed', '0 SMILES'] })), 1);
    assert.strictEqual(mod.failedCardCount(tools({ ...CLASS_ONLY, raichu: ['failed', ''], bigscape: ['failed', 'x'], deeppk: ['failed', 'y'] })), 3);
    // a stopped card, a card that did not run and a snippet that says "failed" are no failed card
    assert.strictEqual(mod.failedCardCount(tools({ ...CLASS_ONLY, raichu: ['stopped', 'Stopped: the job was cancelled'], bigscape: ['bypassed', 'failed to start'], pikachu: ['completed', 'failed 0 times'] })), 0);
  });

  check('a job with no failed card and no warning keeps the success headings (T415)', () => {
    assert.deepStrictEqual(mod.completionHeading(0, 0), {
      tone: 'success',
      badge: 'Pipeline Complete',
      dialog: 'Execution Finished Successfully!',
      banner: 'All Steps of This Job Completed Successfully!',
    });
  });

  check('a failed card heads a completed job "Execution Finished, N tool(s) failed", amber, never a success heading (T415)', () => {
    assert.deepStrictEqual(mod.completionHeading(0, 1), {
      tone: 'attention',
      badge: 'Pipeline Complete With Failures',
      dialog: 'Execution Finished, 1 tool failed',
      banner: 'Execution Finished, 1 tool failed',
    });
    assert.strictEqual(mod.completionHeading(0, 2).dialog, 'Execution Finished, 2 tools failed');
    assert.strictEqual(mod.completionHeading(0, 12).banner, 'Execution Finished, 12 tools failed');
    for (const failed of [1, 2, 5]) {
      const heading = mod.completionHeading(0, failed);
      assert.doesNotMatch(`${heading.dialog} ${heading.banner} ${heading.badge}`, /Successfully|Completed|Ran,/, 'a failed card is never under a success heading');
    }
  });

  check('warnings alone keep their headings (T116) and the tone is amber (T415)', () => {
    assert.deepStrictEqual(mod.completionHeading(1, 0), {
      tone: 'attention',
      badge: 'Pipeline Complete With Warnings',
      dialog: 'Execution Finished With 1 warning',
      banner: 'All Steps of This Job Ran, With 1 warning',
    });
    assert.strictEqual(mod.completionHeading(2, 0).dialog, 'Execution Finished With 2 warnings');
    assert.strictEqual(mod.completionHeading(3, 0).banner, 'All Steps of This Job Ran, With 3 warnings');
  });

  check('failed cards and warnings together say both, with the failure first (T415)', () => {
    assert.deepStrictEqual(mod.completionHeading(1, 1), {
      tone: 'attention',
      badge: 'Pipeline Complete With Failures',
      dialog: 'Execution Finished, 1 tool failed, With 1 warning',
      banner: 'Execution Finished, 1 tool failed, With 1 warning',
    });
    assert.strictEqual(mod.completionHeading(2, 3).dialog, 'Execution Finished, 3 tools failed, With 2 warnings');
  });

  check('a step that recorded the level degraded or failed is never under a success heading, though no card failed (T452)', () => {
    assert.deepStrictEqual(mod.completionHeading(0, 0, 1), {
      tone: 'attention',
      badge: 'Pipeline Complete With Degraded Steps',
      dialog: 'Execution Finished, 1 step degraded',
      banner: 'Execution Finished, 1 step degraded',
    });
    assert.strictEqual(mod.completionHeading(0, 0, 3).dialog, 'Execution Finished, 3 steps degraded');
    assert.strictEqual(mod.completionHeading(2, 0, 2).banner, 'Execution Finished, 2 steps degraded, With 2 warnings');
    // with a failed card the failure comes first, the degraded steps and the warnings follow
    assert.strictEqual(mod.completionHeading(1, 2, 1).dialog, 'Execution Finished, 2 tools failed, 1 step degraded, With 1 warning');
    for (const degraded of [1, 2, 3]) {
      const heading = mod.completionHeading(0, 0, degraded);
      assert.doesNotMatch(`${heading.dialog} ${heading.banner} ${heading.badge}`, /Successfully|Completed|Ran,/);
    }
    // no degraded step: the headings of before, byte for byte
    assert.deepStrictEqual(mod.completionHeading(0, 0, 0), mod.completionHeading(0, 0));
    assert.strictEqual(mod.completionHeading(0, 0, -1).tone, 'success');
  });

  check('a count that is not positive is no count (T415)', () => {
    assert.strictEqual(mod.completionHeading(-1, -2).tone, 'success');
    assert.strictEqual(mod.completionHeading(0, -1).dialog, 'Execution Finished Successfully!');
    assert.strictEqual(mod.completionHeading(-4, 1).dialog, 'Execution Finished, 1 tool failed');
  });

  check('the heading of the status panel of a cancelled or failed job is its status word (T415)', () => {
    assert.strictEqual(mod.endedHeading('cancelled'), 'Job cancelled');
    assert.strictEqual(mod.endedHeading('failed'), 'Job failed');
    assert.strictEqual(mod.isEndedStatus('cancelled'), true);
    assert.strictEqual(mod.isEndedStatus('failed'), true);
    for (const other of ['completed', 'running', 'pending', 'idle', '', null, undefined]) assert.strictEqual(mod.isEndedStatus(other), false, `${String(other)} is no ended status`);
  });

  check('a cancelled or failed job is summarised from the same helpers as a completed one (T415)', () => {
    // the panel prints the lines and the steps of the record (cancelled: `stopped` cards say so, failed: the failed card says so)
    const cancelled = mod.completionLines(STAGES, tools({ consensus: CLASS_ONLY.consensus, raichu: ['stopped', 'Stopped: the job was cancelled'] }));
    assert.strictEqual(cancelled.find((l) => l.cardId === 'raichu').words, 'stopped: Stopped: the job was cancelled');
    const failedJob = mod.completionLines(STAGES, tools({ consensus: CLASS_ONLY.consensus, bgc_annotate: ['failed', 'funsuite bgc-annotate failed; see the BGC Annotate log'] }));
    assert.strictEqual(failedJob.find((l) => l.cardId === 'bgc_annotate').tone, 'problem');
    assert.strictEqual(mod.failedCardCount(tools({ bgc_annotate: ['failed', 'x'] })), 1);
  });

  check('the fixed sentences', () => {
    assert.strictEqual(mod.RESULTS_INTRO, 'What the tool cards recorded:');
    assert.strictEqual(mod.NO_RESULT_CARDS, 'No tool card recorded a result.');
    assert.strictEqual(mod.FINISHED_NO_SUMMARY, 'finished; the card records no summary line');
    assert.strictEqual(mod.NO_REASON_RECORDED, 'the card records no reason');
    assert.deepStrictEqual(mod.stepSentences({ finished: [], unfinished: [], notRun: [], notRequested: [] }), []);
  });
  return wrong;
}

describe('The completion text of a finished job comes from its record and its tool cards (T304)', () => {
  it('passes every check of the battery', () => {
    assert.deepStrictEqual(battery(summary), []);
  });

  it('lists only cards the server has, each in the step it expects', () => {
    const cards = new Map(serverCards().map((card) => [card.id, card.stage]));
    const expected = {
      consensus: 'bgc-mining',
      bgc_annotate: 'bgc-annotate',
      tractability: 'chemical-structure',
      raichu: 'chemical-structure',
      paras: 'chemical-structure',
      npclassifier: 'chemical-classification',
      classyfire: 'chemical-classification',
      pikachu: 'bioactivity-properties',
    };
    assert.deepStrictEqual([...summary.RESULT_CARD_IDS].sort(), Object.keys(expected).sort());
    assert.ok(!cards.has('bgcmac'), 'BGC-MAC has no card: it is retired from the web (decision 55, T455)');
    for (const id of summary.RESULT_CARD_IDS) assert.strictEqual(cards.get(id), expected[id], `${id} is a card of ${expected[id]} in job_manager.py`);
  });

  it('prints the opt-in cards the server marks, and only those', () => {
    const optIn = serverCards().filter((card) => card.optIn).map((card) => card.id).sort();
    assert.deepStrictEqual(optIn, ['chamois', 'deeppk', 'gene_prediction', 'host_models']); // opt-in Gene Prediction's two cards (T553)
    for (const id of optIn) assert.strictEqual(summary.isShown({ id, status: 'bypassed', optIn: true }), false, `${id}: not requested`);
    for (const id of optIn) assert.strictEqual(summary.isShown({ id, status: 'completed', optIn: true }), true, `${id}: requested`);
    assert.strictEqual(summary.isShown({ id: 'fbgm', status: 'completed', optIn: false }), false);
  });

  it('writes its fixtures the way the runner writes the cards\' lines', () => {
    // The snippets of the fixtures are the shapes of `pipeline_runner.py`: a runner that changes one fails here, so the oracles
    // above are never about a sentence the server no longer writes.
    for (const fragment of [
      'Merged candidate clusters into consensus dataset',
      'BGC(s) routed: ',
      'carry a structure',
      'SMILES and {svgs} product SVG(s) for {assembled} ',
      '"Assembled BGC(s)"',
      'molecular weight(s) from predicted SMILES',
      'No annotator ran',
      '"No A domain kept in the report"',
      '"No RAIChU SMILES to score"',
      // T466: the two classifiers' lines, as `_report_npclassifier_status` and `_report_classyfire_status` write them
      '"No predicted SMILES to classify"',
      '{classified} BGC(s) classified, {failed} SMILES failed{held}',
      '{classified} BGC(s) classified{flat}, {failed} SMILES unclassified/failed, ',
      "{meta.get('classyfire_queries_submitted', 0)} quer(y/ies) submitted, ",
      "{meta.get('classyfire_cache_hits', 0)} cache hit(s){held}",
    ]) {
      assert.ok(runner.includes(fragment), `pipeline_runner.py no longer writes ${JSON.stringify(fragment)}`);
    }
    assert.match(jobManager, /CANCELLED_SNIPPET = "Stopped: the job was cancelled"/);
  });

  it('keeps no claim of a result in its own words', () => {
    const code = fs.readFileSync(path.join(here, '..', 'utils', 'completionSummary.ts'), 'utf-8').replace(/\/\*[\s\S]*?\*\//g, '').replace(/^\s*\/\/.*$/gm, '');
    assert.doesNotMatch(code, /synthesi[sz]ed|computed|predicted|consolidated|generated|written/i, 'a sentence of the helper names a result: only the cards may');
    assert.doesNotMatch(code, /parseInt|Number\(|\.match\(|RegExp|\\d/, 'the helper counts nothing and reads no number out of a snippet');
  });
});

describe('The battery can fail: mutated copies of utils/completionSummary.ts disagree with it (T304)', () => {
  const source = fs.readFileSync(path.join(here, '..', 'utils', 'completionSummary.ts'), 'utf-8');
  const cards = fs.readFileSync(path.join(here, '..', 'utils', 'progressCards.ts'), 'utf-8');
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'funsuite-completion-'));
  after(() => fs.rmSync(dir, { recursive: true, force: true }));
  let n = 0;
  const load = async (from, to) => {
    assert.ok(source.includes(from), `mutation anchor missing: ${from} (utils/completionSummary.ts no longer has this shape)`);
    const folder = path.join(dir, `m${n++}`);
    fs.mkdirSync(folder);
    fs.writeFileSync(path.join(folder, 'progressCards.ts'), cards);
    fs.writeFileSync(path.join(folder, 'completionSummary.ts'), source.replace(from, to));
    return import(pathToFileURL(path.join(folder, 'completionSummary.ts')).href);
  };
  const MUTANTS = [
    ['RAIChU is left out of the result cards', "'raichu', 'paras', 'npclassifier'", "'paras', 'npclassifier'"],
    ['PIKAChU is left out of the result cards', "'classyfire', 'pikachu'", "'classyfire'"],
    ['NP-Classifier is left out of the result cards (Chemical Classification has no line again, T466)', "'paras', 'npclassifier', 'classyfire'", "'paras', 'classyfire'"],
    ['ClassyFire is left out of the result cards', "'npclassifier', 'classyfire', 'pikachu'", "'npclassifier', 'pikachu'"],
    ['both classifiers are left out of the result cards', "'paras', 'npclassifier', 'classyfire', 'pikachu'", "'paras', 'pikachu'"],
    ['the routing card is left out (it carries the count of BGCs)', "'bgc_annotate', 'tractability', 'raichu'", "'bgc_annotate', 'raichu'"],
    ['a card that did not run is worded as finished', "bypassed: 'did not run',", "bypassed: 'finished',"],
    ['a failed card is worded as did not run', "failed: 'failed',", "failed: 'did not run',"],
    ['a stopped card is worded as failed', "stopped: 'stopped',", "stopped: 'failed',"],
    ['a card that never started is worded as having run', "pending: 'no result recorded (the card never started)',", "pending: 'finished',"],
    ['a finished card without a summary line gets an invented one', "return said || FINISHED_NO_SUMMARY;", "return said || 'structures predicted';"],
    ['the reason is dropped', "return `${word}: ${said || NO_REASON_RECORDED}`;", "return word;"],
    ['a missing reason is a made-up one', "said || NO_REASON_RECORDED", "said || 'not requested'"],
    ['the snippet is not trimmed', "(tool.logSnippet ?? '').trim()", "(tool.logSnippet ?? '')"],
    ['an unknown status prints undefined', "NOT_PRODUCED_WORDS[tool.status] ?? `no result recorded (the card's status is ${String(tool.status)})`", "NOT_PRODUCED_WORDS[tool.status]"],
    ['an opt-in card that was not asked for is printed', "return tool.optIn === true && tool.status !== 'bypassed';", "return tool.optIn === true;"],
    ['an opt-in card that was asked for is left out', "return tool.optIn === true && tool.status !== 'bypassed';", "return false;"],
    ['a failed card outside the result cards is left out', "if (tool.status === 'failed' || tool.status === 'stopped') return true;", ''],
    ['every card is printed', "if (!isShown(tool)) continue;", ''],
    ['the lines follow the record\'s order of cards across steps, not the order of the steps', "for (const stage of stages) {\n    for (const tool of stageCards(stage, tools)) {", "for (const tool of tools) {\n    const stage = stages.find((s) => s.id === tool.stage);\n    if (!stage) continue;\n    {"],
    ['a problem is drawn as produced', "tone: tool.status === 'completed' ? 'produced' : tool.status === 'failed' || tool.status === 'stopped' ? 'problem' : 'none',", "tone: tool.status === 'completed' ? 'produced' : 'none',"],
    ['a bypassed card is drawn as produced', "tone: tool.status === 'completed' ? 'produced' :", "tone: tool.status === 'completed' || tool.status === 'bypassed' ? 'produced' :"],
    ['the card name keeps its parenthesis', "cardName: shortToolName(tool.name),", "cardName: tool.name,"],
    ['the step is named by its id', "stageTitle: stage.title,", "stageTitle: stage.id,"],
    ['an unfinished step counts as finished', "else if (stageState(stage, job, tools) === 'finished') account.finished.push(stage.title);\n    else account.unfinished.push(stage.title);", "else account.finished.push(stage.title);"],
    ['a step a web job does not run counts as finished', "if (!stageRuns(stage, tools)) account.notRun.push(stage.title);\n    else if", "if (false) account.notRun.push(stage.title);\n    else if"],
    ['the finished sentence is dropped', "if (account.finished.length > 0) sentences.push(`Steps finished: ${account.finished.join(', ')}.`);", ''],
    ['the unfinished sentence is dropped', "if (account.unfinished.length > 0) sentences.push(`Steps with no recorded end: ${account.unfinished.join(', ')}.`);", ''],
    ['the not-run sentence is dropped', "if (account.notRun.length > 0) sentences.push(`Not run in a web job: ${account.notRun.join(', ')}.`);", ''],
    ['the not-requested sentence is dropped', "if (account.notRequested.length > 0) sentences.push(`Not requested (opt-in): ${account.notRequested.join(', ')}.`);", ''],
    ['a step nobody asked for counts as unfinished', "if (stageState(stage, job, tools) === 'not-requested') account.notRequested.push(stage.title);\n    else if", "if (false) account.notRequested.push(stage.title);\n    else if"],
    ['the intro claims a result', "export const RESULTS_INTRO = 'What the tool cards recorded:';", "export const RESULTS_INTRO = 'What the job produced:';"],
    ['an empty list says nothing', "export const NO_RESULT_CARDS = 'No tool card recorded a result.';", "export const NO_RESULT_CARDS = '';"],
    ['a stopped card counts as failed', "tools.filter((tool) => tool.status === 'failed').length", "tools.filter((tool) => tool.status === 'failed' || tool.status === 'stopped').length"],
    ['a card that did not run counts as failed', "tools.filter((tool) => tool.status === 'failed').length", "tools.filter((tool) => tool.status !== 'completed').length"],
    ['no card counts as failed', "tools.filter((tool) => tool.status === 'failed').length", "0"],
    ['a failed card is not enough to leave the success headings', "if (failedCards > 0) {", "if (failedCards > 1) {"],
    ['a failed card is a success heading', "tone: 'attention', badge: 'Pipeline Complete With Failures', dialog: heading, banner: heading", "tone: 'success', badge: 'Pipeline Complete With Failures', dialog: heading, banner: heading"],
    ['the failed heading says successfully', "const heading = `Execution Finished, ${counted(failedCards, 'tool', 'tools')} failed", "const heading = `Execution Finished Successfully, ${counted(failedCards, 'tool', 'tools')} failed"],
    ['the failed heading does not count', "${counted(failedCards, 'tool', 'tools')} failed", "some tools failed"],
    ['one tool is plural', "counted(failedCards, 'tool', 'tools')", "`${failedCards} tools`"],
    ['the failed badge is the warnings badge', "badge: 'Pipeline Complete With Failures'", "badge: 'Pipeline Complete With Warnings'"],
    ['the warnings are dropped from a heading that has both', "${hasWarnings ? `, With ${warningCount}` : ''}", ''],
    ['warnings alone are a success', "if (hasWarnings) {", "if (warnings > 99) {"],
    ['a negative warning count is a warning', "const hasWarnings = warnings > 0;", "const hasWarnings = warnings !== 0;"],
    ['no warning count is a warning', "const hasWarnings = warnings > 0;", "const hasWarnings = warnings >= 0;"],
    ['the warnings heading of the dialog changed', "dialog: `Execution Finished With ${warningCount}`,", "dialog: `Execution Finished With warnings`,"],
    ['the warnings heading of the banner changed', "banner: `All Steps of This Job Ran, With ${warningCount}`,", "banner: `All Steps of This Job Completed Successfully!`,"],
    ['the success heading of the dialog changed', "dialog: 'Execution Finished Successfully!',", "dialog: 'Execution Finished',"],
    ['the success heading of the banner changed', "banner: 'All Steps of This Job Completed Successfully!',", "banner: 'All Steps of This Job Ran',"],
    ['a negative failed count is a failure', "if (failedCards > 0) {", "if (failedCards !== 0) {"],
    ['a warning count of one is plural', "const counted = (n: number, one: string, many: string): string => `${n} ${n === 1 ? one : many}`;", "const counted = (n: number, one: string, many: string): string => `${n} ${many}`;"],
    ['the cancelled panel is headed by another word', "return `Job ${status}`;", "return 'Job ended';"],
    ['a completed job is an ended one', "return status === 'cancelled' || status === 'failed';", "return status === 'cancelled' || status === 'failed' || status === 'completed';"],
    ['a failed job is not an ended one', "return status === 'cancelled' || status === 'failed';", "return status === 'cancelled';"],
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
