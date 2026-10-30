import { describe, it, after } from 'node:test';
import assert from 'node:assert';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

import * as cards from '../utils/progressCards.ts';
import { readStages, stageColumns } from '../utils/steps.ts';

// T553: the progress page and opt-in Gene Prediction. The stage is in the server's list (`optIn`), a job says whether it asked for it
// (`requested_stages`), and a stage nobody asked for is "not requested", never "waiting" or "not run": BGC Mining waits for it in the server's
// list, so a job that did not tick the box has no such wait. Checked against the REAL records of two web jobs (`genePrediction.jobs.json`: the job
// that ticked the box and the one that did not, and the real catalogue the server sent), against cases, and against mutants.

const here = path.dirname(fileURLToPath(import.meta.url));
const real = JSON.parse(fs.readFileSync(path.join(here, 'genePrediction.jobs.json'), 'utf-8'));
const stages = readStages(real.catalogue.stages);
const stageOf = (id) => stages.find((s) => s.id === id);

function battery(mod) {
  const wrong = [];
  const check = (name, fn) => {
    try {
      fn();
    } catch (error) {
      wrong.push(`${name}: ${String(error.message).split('\n')[0]}`);
    }
  };
  const ticked = real.ticked;
  const unticked = real.unticked;
  const tools = (job) => job.tools;

  check('the server\'s list holds six stages and only Gene Prediction is opt-in; BGC Mining waits for it there', () => {
    assert.deepStrictEqual(stages.map((s) => [s.id, s.badge, s.optIn]), [
      ['gene-prediction', 'Step 0', true], ['bgc-mining', 'Step 1', false], ['bgc-annotate', 'Step 2', false],
      ['chemical-structure', 'Step 3', false], ['chemical-classification', 'Step 4', false], ['bioactivity-properties', 'Step 5', false],
    ]);
    assert.deepStrictEqual(stageOf('bgc-mining').after, ['gene-prediction']);
    assert.deepStrictEqual(stageColumns(stages).map((c) => c.map((s) => s.id)), [['gene-prediction'], ['bgc-mining'], ['bgc-annotate', 'chemical-structure'], ['chemical-classification'], ['bioactivity-properties']]);
  });

  check('the job that ticked the box requests the stage; the one that did not requests none', () => {
    assert.deepStrictEqual(mod.requestedStages(ticked), ['gene-prediction']);
    assert.deepStrictEqual(mod.requestedStages(unticked), []);
    assert.deepStrictEqual(mod.requestedStages(null), []);
    assert.deepStrictEqual(mod.requestedStages({}), []);
    assert.strictEqual(mod.stageRequested(stageOf('gene-prediction'), ticked), true);
    assert.strictEqual(mod.stageRequested(stageOf('gene-prediction'), unticked), false);
    assert.strictEqual(mod.stageRequested(stageOf('bgc-mining'), unticked), true, 'an analysis step is always asked for');
    assert.strictEqual(mod.stageRequested(stageOf('gene-prediction'), null), false);
  });

  check('a finished job that ticked the box: every stage is finished, Gene Prediction first, with its recorded level', () => {
    const state = (id) => mod.stageState(stageOf(id), ticked, tools(ticked));
    assert.deepStrictEqual(stages.map((s) => state(s.id)), ['finished', 'finished', 'finished', 'finished', 'finished', 'finished']);
    assert.deepStrictEqual(Object.keys(ticked.stage_durations), ['gene-prediction', 'bgc-mining', 'bgc-annotate', 'chemical-structure', 'chemical-classification', 'bioactivity-properties']);
  });

  check('a finished job that did not tick it: the stage is "not-requested", the five others finished', () => {
    const state = (id) => mod.stageState(stageOf(id), unticked, tools(unticked));
    assert.deepStrictEqual(stages.map((s) => state(s.id)), ['not-requested', 'finished', 'finished', 'finished', 'finished', 'finished']);
    assert.strictEqual(mod.stageSummary(stageOf('gene-prediction'), tools(unticked), unticked), mod.STAGE_NOT_REQUESTED_SUMMARY);
    assert.strictEqual(mod.stageSummary(stageOf('gene-prediction'), tools(unticked), unticked), 'Not requested (opt-in)');
    assert.ok(mod.STAGE_NOT_REQUESTED.includes('opt-in') && mod.STAGE_NOT_REQUESTED.includes('not ticked'));
  });

  check('a job running a stage that was not requested never happens, but a running or stopped opt-in stage is running or stopped', () => {
    const running = { status: 'running', running_stages: ['gene-prediction'], stage_durations: {}, requested_stages: ['gene-prediction'] };
    assert.strictEqual(mod.stageState(stageOf('gene-prediction'), running, tools(ticked)), 'running');
    assert.strictEqual(mod.stageState(stageOf('bgc-mining'), running, tools(ticked)), 'waiting');
    // the job record comes first: a stage the record lists as running is running, whatever the list of requested stages says
    assert.strictEqual(mod.stageState(stageOf('gene-prediction'), { ...running, requested_stages: [] }, tools(ticked)), 'running');
    const failed = { ...running, status: 'failed', stage_durations: { 'gene-prediction': '1s' } };
    assert.strictEqual(mod.stageState(stageOf('gene-prediction'), failed, tools(ticked)), 'stopped');
  });

  check('a stage nobody asked for is not waited for: BGC Mining\'s cards do not wait for Gene Prediction in a job that did not tick the box', () => {
    const pendingMining = tools(unticked).map((t) => (t.stage === 'bgc-mining' ? { ...t, status: 'pending', logSnippet: '' } : t));
    const running = { ...unticked, status: 'running', running_stages: [], stage_durations: {} };
    const ctx = mod.cardContext(running, 'running', stages);
    assert.deepStrictEqual(ctx.after['bgc-mining'], []);
    const mining = pendingMining.find((t) => t.stage === 'bgc-mining');
    assert.strictEqual(mod.cardDetail(mining, ctx), 'Waiting for an earlier tool of this stage');
    const askedCtx = mod.cardContext({ ...ticked, status: 'running', running_stages: ['gene-prediction'], stage_durations: {} }, 'running', stages);
    assert.deepStrictEqual(askedCtx.after['bgc-mining'], ['gene-prediction']);
    assert.strictEqual(mod.cardDetail(mining, askedCtx), 'Waiting for an earlier stage');
    assert.deepStrictEqual(mod.cardContext(null, 'idle', stages).after['bgc-mining'], ['gene-prediction'], 'before any job the list is the server\'s own');
  });

  check('the view follows the job: never Gene Prediction in a job that did not ask for it, and not before a job exists', () => {
    assert.strictEqual(mod.followedStage(null, stages), 'bgc-mining');
    assert.strictEqual(mod.followedStage({ running_stages: [], stage_durations: {}, requested_stages: [] }, stages), 'bgc-mining');
    assert.strictEqual(mod.followedStage({ running_stages: ['gene-prediction'], stage_durations: {}, requested_stages: ['gene-prediction'] }, stages), 'gene-prediction');
    assert.strictEqual(mod.followedStage({ running_stages: [], stage_durations: { 'gene-prediction': '3s' }, requested_stages: ['gene-prediction'] }, stages), 'gene-prediction');
    assert.strictEqual(mod.followedStage(ticked, stages), 'bioactivity-properties');
    assert.strictEqual(mod.followedStage(unticked, stages), 'bioactivity-properties');
    assert.strictEqual(mod.followedStage(null, []), null);
  });

  check('the cards of an unticked job say they were not requested; the ticked job\'s two cards say what the report said', () => {
    const byId = (job, id) => job.tools.find((t) => t.id === id);
    assert.deepStrictEqual([byId(unticked, 'gene_prediction').status, byId(unticked, 'host_models').status], ['bypassed', 'bypassed']);
    assert.ok(byId(unticked, 'gene_prediction').logSnippet.startsWith('Not requested: Gene Prediction did not run (opt-in)'));
    assert.strictEqual(byId(ticked, 'gene_prediction').status, 'completed');
    assert.strictEqual(byId(ticked, 'gene_prediction').logSnippet, '7 intact gene model(s) kept by the geneml strategy; 1 candidate(s) rejected by the intact-model gate');
    assert.strictEqual(byId(ticked, 'host_models').logSnippet, "GCA_023141305.1 (genbank): 2 model(s) lifted, 1 intact (offline: read from the server's NCBI cache)");
    assert.deepStrictEqual(mod.stageCards(stageOf('gene-prediction'), tools(ticked)).map((t) => t.id), ['gene_prediction', 'host_models']);
    assert.strictEqual(mod.stageSummary(stageOf('gene-prediction'), tools(ticked), ticked), 'Gene prediction (opt-in), Host-genome models (opt-in)');
  });

  return wrong;
}

describe('The progress page names an opt-in stage nobody asked for, and follows the stage a job asked for (T553)', () => {
  it('holds on the real module, against two real jobs', () => {
    assert.deepStrictEqual(battery(cards), []);
  });

  it('keeps the real jobs\' own facts: the request, the levels, and no path of this machine', () => {
    assert.deepStrictEqual(real.ticked.gene_prediction, { requested: true, strategy: 'geneml', host_models: 'offline', offline: true, host_models_file: null, max_sequence_bp: 1192580, policy_version: '1.4.0' });
    assert.strictEqual(real.unticked.gene_prediction, null);
    assert.strictEqual(real.ticked.stage_status['gene-prediction'].level, 'complete');
    assert.strictEqual(real.unticked.stage_status['gene-prediction'], undefined);
    assert.strictEqual(real.ticked.pipeline_layout, 5);
    assert.ok(!JSON.stringify(real).includes('/private/') && !JSON.stringify(real).includes('/Users/'));
  });
});

describe('The battery can fail: mutated copies of utils/progressCards.ts disagree with it (T553)', () => {
  const source = fs.readFileSync(path.join(here, '..', 'utils', 'progressCards.ts'), 'utf-8');
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'funsuite-progresscards-'));
  fs.copyFileSync(path.join(here, '..', 'utils', 'steps.ts'), path.join(dir, 'steps.ts'));
  after(() => fs.rmSync(dir, { recursive: true, force: true }));
  let n = 0;
  const load = async (from, to) => {
    assert.ok(source.includes(from), `mutation anchor missing: ${from} (utils/progressCards.ts no longer has this shape)`);
    const file = path.join(dir, `mutant-${n++}.ts`);
    fs.writeFileSync(file, source.replace(from, to));
    return import(pathToFileURL(file).href);
  };
  const MUTANTS = [
    ['every stage is requested', "!stage.optIn || requestedStages(job).includes(stage.id)", 'true'],
    ['no stage is requested', "!stage.optIn || requestedStages(job).includes(stage.id)", 'false'],
    ['a requested list is read from nowhere', "job?.requested_stages ?? []", '[]'],
    ['the not-requested state is dropped', "if (!stageRequested(stage, job)) return 'not-requested';", ''],
    ['not-requested comes before running', "    const inRunning = (job.running_stages ?? []).includes(stage.id);\n", "    if (!stageRequested(stage, job)) return 'not-requested';\n    const inRunning = (job.running_stages ?? []).includes(stage.id);\n"],
    ['an unrequested stage is waited for', "after: Object.fromEntries(stages.map((stage) => [stage.id, stage.after.filter((prior) => !notRequested.has(prior))])),", "after: Object.fromEntries(stages.map((stage) => [stage.id, stage.after])),"],
    ['the summary says nothing of a stage nobody asked for', "if (job && !stageRequested(stage, job)) return STAGE_NOT_REQUESTED_SUMMARY;", ''],
    ['the view follows an opt-in stage nobody asked for', "const asked = stages.filter((stage) => (job ? stageRequested(stage, job) : !stage.optIn));", "const asked = stages;"],
    ['the view starts on the opt-in stage before a job exists', "(job ? stageRequested(stage, job) : !stage.optIn)", "(job ? stageRequested(stage, job) : true)"],
    ['the sentence claims the stage ran', "export const STAGE_NOT_REQUESTED_SUMMARY = 'Not requested (opt-in)';", "export const STAGE_NOT_REQUESTED_SUMMARY = 'Not run in a web job';"],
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
