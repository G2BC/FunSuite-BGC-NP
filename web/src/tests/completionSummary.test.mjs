import { describe, it, after } from 'node:test';
import assert from 'node:assert';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

import * as summary from '../utils/completionSummary.ts';
import { STEPS } from '../utils/steps.ts';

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

const here = path.dirname(fileURLToPath(import.meta.url));
const webDir = path.resolve(here, '..', '..');
const repoRoot = path.resolve(webDir, '..');
const read = (...parts) => fs.readFileSync(path.join(repoRoot, ...parts), 'utf-8');
const jobManager = read('src', 'funsuite_bgc_np', 'server', 'job_manager.py');
const runner = read('src', 'funsuite_bgc_np', 'server', 'pipeline_runner.py');

const STAGE_OF = {
  _MINING: 'bgc-mining',
  _ANNOTATE: 'bgc-annotate',
  _STRUCTURE: 'chemical-structure',
  _CLASSIFICATION: 'chemical-classification',
  _BIOACTIVITY: 'bioactivity-properties',
};

/** The cards of `ALL_PIPELINE_TOOLS`, parsed from the Python source in the server's order: [{ id, name, stage, optIn }]. */
function serverCards() {
  const block = jobManager.slice(jobManager.indexOf('ALL_PIPELINE_TOOLS = ['), jobManager.indexOf('\n]\n', jobManager.indexOf('ALL_PIPELINE_TOOLS = [')));
  const cards = [...block.matchAll(/\{"id": "([a-z_]+)", "name": "([^"]+)", "stage": (_[A-Z]+)(, "optIn": True)?\}/g)].map((m) => ({
    id: m[1],
    name: m[2],
    stage: STAGE_OF[m[3]],
    optIn: Boolean(m[4]),
  }));
  assert.ok(cards.length >= 20, `job_manager.py: ALL_PIPELINE_TOOLS is not in the expected shape (${cards.length} cards parsed)`);
  return cards;
}

/** The five stages as `GET /api/pipeline/tools` sends them (`PIPELINE_STAGES`): the step map, plus what a stage runs without a card. */
const STAGES = STEPS.map((step) => ({
  id: step.id,
  order: step.order,
  badge: `Step ${step.order}`,
  title: step.title,
  after: [...step.after],
  alsoRuns: step.id === 'chemical-classification' ? ['MIBiG-hit class', 'FunSuite rule class'] : [],
}));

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

// The cards of T266's live job (120 kb of NC_007199.1: one BGC, route Class only), in the words the runner writes them.
const CLASS_ONLY = {
  consensus: ['completed', 'Merged candidate clusters into consensus dataset'],
  bgc_annotate: ['completed', 'No annotator ran (status complete); no gene or BGC summary (reconciliation did not run)'],
  tractability: ['completed', '1 BGC(s) routed: 1 Class only; 0 of 1 carry a structure'],
  stachelhaus_nn: ['bypassed', 'No A domain kept in the report'],
  raichu: ['completed', '0 SMILES and 0 product SVG(s) for 0 Assembled BGC(s)'],
  bgcmap: ['bypassed', 'No RAIChU SMILES to score'],
  bgcmac: ['completed', '1 BGC-MAC attention scored'],
  pikachu: ['completed', '0 molecular weight(s) from predicted SMILES'],
  antismash: ['completed', 'antismash mining execution finished'],
  paras: ['bypassed', 'Not requested'],
  chamois: ['bypassed', 'Not requested'],
  deeppk: ['bypassed', 'Not requested'],
};

// A job with a structure: the same cards, with the counts the runner writes for one Assembled BGC.
const WITH_STRUCTURE = {
  ...CLASS_ONLY,
  tractability: ['completed', '3 BGC(s) routed: 1 Assembled, 2 Class only; 1 of 3 carry a structure'],
  raichu: ['completed', '1 SMILES and 1 product SVG(s) for 1 Assembled BGC(s)'],
  bgcmap: ['completed', '1 of 1 structure(s) scored'],
  bgcmac: ['completed', '3 BGC-MAC attention scored'],
  pikachu: ['completed', '1 molecular weight(s) from predicted SMILES'],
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

  check('the result cards are the six the old sentence claimed, in the order of the steps', () => {
    assert.deepStrictEqual([...mod.RESULT_CARD_IDS], ['consensus', 'bgc_annotate', 'tractability', 'raichu', 'bgcmac', 'pikachu']);
  });

  check('a job with no structure (T266): each card says what it recorded, and none claims a structure', () => {
    assert.deepStrictEqual(brief(lines(CLASS_ONLY)), [
      line('bgc-mining', 'consensus', 'completed', 'produced', 'Merged candidate clusters into consensus dataset'),
      line('bgc-annotate', 'bgc_annotate', 'completed', 'produced', 'No annotator ran (status complete); no gene or BGC summary (reconciliation did not run)'),
      line('chemical-structure', 'tractability', 'completed', 'produced', '1 BGC(s) routed: 1 Class only; 0 of 1 carry a structure'),
      line('chemical-structure', 'raichu', 'completed', 'produced', '0 SMILES and 0 product SVG(s) for 0 Assembled BGC(s)'),
      line('chemical-classification', 'bgcmac', 'completed', 'produced', '1 BGC-MAC attention scored'),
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

  check('a line names its step by the server\'s title and its card without the parenthesis', () => {
    const raichu = lines(CLASS_ONLY).find((l) => l.cardId === 'raichu');
    assert.strictEqual(raichu.stageTitle, 'Chemical Structure');
    assert.strictEqual(raichu.cardName, 'RAIChU Enzymatic Synthesis');
    const mac = lines(CLASS_ONLY).find((l) => l.cardId === 'bgcmac');
    assert.strictEqual(mac.cardName, 'BGC-MAC');
    assert.strictEqual(mac.stageTitle, 'Chemical Classification');
    const annotate = lines(CLASS_ONLY).find((l) => l.cardId === 'bgc_annotate');
    assert.strictEqual(annotate.cardName, 'Annotation runner');
  });

  check('a result card that produced nothing says so in a word of its status, with the reason it gave', () => {
    const got = brief(
      lines({
        consensus: ['bypassed', 'Consolidation skipped'],
        tractability: ['failed', 'Structure routing failed; see the log'],
        raichu: ['stopped', 'Stopped: the job was cancelled'],
        bgcmac: ['pending', ''],
        pikachu: ['running', ''],
        bgc_annotate: ['bypassed', ''],
      })
    );
    assert.deepStrictEqual(got, [
      line('bgc-mining', 'consensus', 'bypassed', 'none', 'did not run: Consolidation skipped'),
      line('bgc-annotate', 'bgc_annotate', 'bypassed', 'none', 'did not run: the card records no reason'),
      line('chemical-structure', 'tractability', 'failed', 'problem', 'failed: Structure routing failed; see the log'),
      line('chemical-structure', 'raichu', 'stopped', 'problem', 'stopped: Stopped: the job was cancelled'),
      line('chemical-classification', 'bgcmac', 'pending', 'none', 'no result recorded (the card never started): the card records no reason'),
      line('bioactivity-properties', 'pikachu', 'running', 'none', 'no result recorded (the card is still running): the card records no reason'),
    ]);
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

  check('an opt-in card the job asked for is printed from the card, one it did not ask for is not', () => {
    const asked = lines({ ...CLASS_ONLY, paras: ['completed', 'PARAS (standard): 4 A-domain record(s) carry its call'] });
    const paras = asked.find((l) => l.cardId === 'paras');
    assert.deepStrictEqual(paras && brief([paras])[0], line('chemical-structure', 'paras', 'completed', 'produced', 'PARAS (standard): 4 A-domain record(s) carry its call'));
    assert.strictEqual(paras.cardName, 'PARAS');
    const placed = asked.map((l) => l.cardId);
    assert.ok(placed.indexOf('paras') > placed.indexOf('raichu'), 'the opt-in card keeps the server\'s place in its step');
    assert.ok(!lines(CLASS_ONLY).some((l) => ['paras', 'chamois', 'deeppk'].includes(l.cardId)), 'tools that were not requested are not "produced nothing"');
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
    assert.deepStrictEqual(got, ['consensus', 'bgc_annotate', 'raichu', 'tractability', 'bgcmac', 'pikachu']);
    const shuffledStages = [...STAGES].reverse();
    assert.deepStrictEqual(mod.completionLines(shuffledStages, tools(WITH_STRUCTURE)).map((l) => l.cardId), ['pikachu', 'bgcmac', 'tractability', 'raichu', 'bgc_annotate', 'consensus']);
  });

  check('a card the server did not send is not invented', () => {
    const fewer = tools(CLASS_ONLY).filter((t) => t.id !== 'raichu' && t.id !== 'pikachu');
    assert.deepStrictEqual(mod.completionLines(STAGES, fewer).map((l) => l.cardId), ['consensus', 'bgc_annotate', 'tractability', 'bgcmac']);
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

  check('a completed job: every step the record gives a time is finished, in the server\'s order', () => {
    const account = mod.stepAccount(STAGES, job('completed'), tools(CLASS_ONLY));
    assert.deepStrictEqual(account, {
      finished: ['BGC Mining', 'BGC Annotate', 'Chemical Structure', 'Chemical Classification', 'Bioactivity & Properties'],
      unfinished: [],
      notRun: [],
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
      ['bgcmac', 'none'],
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

  check('the fixed sentences', () => {
    assert.strictEqual(mod.RESULTS_INTRO, 'What the tool cards recorded:');
    assert.strictEqual(mod.NO_RESULT_CARDS, 'No tool card recorded a result.');
    assert.strictEqual(mod.FINISHED_NO_SUMMARY, 'finished; the card records no summary line');
    assert.strictEqual(mod.NO_REASON_RECORDED, 'the card records no reason');
    assert.deepStrictEqual(mod.stepSentences({ finished: [], unfinished: [], notRun: [] }), []);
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
      bgcmac: 'chemical-classification',
      pikachu: 'bioactivity-properties',
    };
    assert.deepStrictEqual([...summary.RESULT_CARD_IDS].sort(), Object.keys(expected).sort());
    for (const id of summary.RESULT_CARD_IDS) assert.strictEqual(cards.get(id), expected[id], `${id} is a card of ${expected[id]} in job_manager.py`);
  });

  it('prints the opt-in cards the server marks, and only those', () => {
    const optIn = serverCards().filter((card) => card.optIn).map((card) => card.id).sort();
    assert.deepStrictEqual(optIn, ['chamois', 'deeppk', 'paras']);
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
      'BGC-MAC attention scored',
      'molecular weight(s) from predicted SMILES',
      'No annotator ran',
      '"No A domain kept in the report"',
      '"No RAIChU SMILES to score"',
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
    ['RAIChU is left out of the result cards', "'raichu', 'bgcmac'", "'bgcmac'"],
    ['BGC-MAC is left out of the result cards', "'tractability', 'raichu', 'bgcmac', 'pikachu'", "'tractability', 'raichu', 'pikachu'"],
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
    ['the intro claims a result', "export const RESULTS_INTRO = 'What the tool cards recorded:';", "export const RESULTS_INTRO = 'What the job produced:';"],
    ['an empty list says nothing', "export const NO_RESULT_CARDS = 'No tool card recorded a result.';", "export const NO_RESULT_CARDS = '';"],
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
