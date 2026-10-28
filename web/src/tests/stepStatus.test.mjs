// T452 (audit C19, Claude Science Q9.4): the status level each step records (`complete`, `degraded` or `failed`), read by ONE module
// (utils/stepStatus.ts) from REAL records. `stepStatus.records.json` holds the `step_status` the real steps wrote for the Af293 tree of the audit
// (53 BGCs, 4 SMILES, ClassyFire classifying none): the real `funsuite consolidate`, `bgc-annotate`, `chemical-structure`,
// `chemical-classification` (ClassyFire's real server) and `bioactivity-properties` (Deep-PK pointed at a closed local port) on a copy of the tree.
// `stepStatus.golden.json` holds the per-tool counts the web's own per-cluster states (`utils/toolStates.ts`, decision 52) give over the real
// records of the T429 and T430 scenario trees; this file pins it to the web helper and `tests/test_step_status.py` pins `step_status.py` to it, so the
// level a step writes and the states the page draws cannot drift.
import { after, describe, it } from 'node:test';
import assert from 'node:assert';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

import {
  NO_REASON_RECORDED_TEXT,
  REST_NOT_REPRODUCIBLE_TEXT,
  STEP_LEVEL_MEANINGS,
  STEP_LEVEL_WORDS,
  STEP_STATUS_NOT_RECORDED,
  STEP_TOOL_WORDS,
  answeredLabels,
  degradedStageCount,
  missingToolLines,
  notRequestedLines,
  readStepStatus,
  restLines,
  restResponseWords,
  snakeStepId,
  stageStatusOf,
  stepStatusOf,
} from '../utils/stepStatus.ts';
import { summarizeStep } from '../utils/toolStates.ts';

const here = path.dirname(fileURLToPath(import.meta.url));
const repoRoot = path.resolve(here, '..', '..', '..');
const records = JSON.parse(fs.readFileSync(path.join(here, 'stepStatus.records.json'), 'utf-8'));
const golden = JSON.parse(fs.readFileSync(path.join(here, 'stepStatus.golden.json'), 'utf-8'));
const toolScenarios = JSON.parse(fs.readFileSync(path.join(here, 'toolStates.scenarios.json'), 'utf-8'));
const structureScenarios = JSON.parse(fs.readFileSync(path.join(here, 'chemicalStructure.scenarios.json'), 'utf-8'));

const clone = (value) => JSON.parse(JSON.stringify(value));
const DEGRADED = records.af293_degraded_chemical_classification;
const COMPLETE = records.af293_complete_chemical_classification;

describe('The golden counts equal what the web states say over the real records (T452)', () => {
  // BGC-MAC is not compared: the web keeps no state of it since decision 55 (T455); step_status.py's own tests cover it.
  // The same function that wrote the golden: the counts the per-cluster states give, per tool, over each scenario of the T429 and T430 trees.
  const counts = () => {
    const out = {};
    const take = (set, name, step, tools) => {
      for (const s of summarizeStep(set.bgcs, step)) {
        if (!tools.includes(s.tool)) continue;
        const c = s.counts;
        out[name] ??= {};
        out[name][step] ??= {};
        out[name][step][s.tool] = {
          answered: c.answered,
          failed: c.failed,
          no_answer: c.no_answer,
          skipped: c.skipped,
          not_requested: c.not_requested,
          withheld: c.withheld,
          no_input: c.no_input,
        };
      }
    };
    for (const [name, set] of Object.entries(toolScenarios)) {
      take(set, `toolStates/${name}`, 'chemical_classification', ['npclassifier', 'classyfire', 'chamois']);
      take(set, `toolStates/${name}`, 'bioactivity_properties', ['pikachu', 'admet_ai', 'deeppk']);
    }
    for (const [name, set] of Object.entries(structureScenarios)) {
      if (name === '_files') continue;
      take(set, `chemicalStructure/${name}`, 'chemical_structure', ['structure_routing', 'raichu', 'bgc_map', 'paras']);
    }
    return out;
  };

  it('is the golden file', () => {
    assert.deepStrictEqual(counts(), golden);
  });

  it('covers the three per-cluster steps over 14 real scenarios', () => {
    assert.strictEqual(Object.keys(golden).length, 14);
    const steps = new Set(Object.values(golden).flatMap((byStep) => Object.keys(byStep)));
    assert.deepStrictEqual([...steps].sort(), ['bioactivity_properties', 'chemical_classification', 'chemical_structure']);
  });
});

describe('Reads the recorded status through the contract and never infers one (T452)', () => {
  it('reads every real record unchanged, with the level word and its meaning', () => {
    for (const [name, status] of Object.entries(records)) {
      const read = readStepStatus(status);
      assert.ok(read, name);
      assert.strictEqual(read.level, status.level);
      assert.strictEqual(read.summary, status.summary);
      assert.strictEqual(read.tools.length, status.tools.length);
      for (const [index, tool] of read.tools.entries()) {
        assert.strictEqual(tool.tool, status.tools[index].tool);
        assert.strictEqual(tool.state, status.tools[index].state);
        assert.deepStrictEqual(tool.reasons, status.tools[index].reasons);
      }
    }
    assert.deepStrictEqual(Object.values(STEP_LEVEL_WORDS), ['Complete', 'Degraded', 'Failed']);
  });

  it('is `not recorded` for a report without the field, an unknown level or a tool with no state: nothing is repaired or inferred', () => {
    const bad = (mutate) => {
      const status = clone(DEGRADED);
      mutate(status);
      return readStepStatus(status);
    };
    assert.strictEqual(readStepStatus(undefined), null);
    assert.strictEqual(readStepStatus(null), null);
    assert.strictEqual(readStepStatus('degraded'), null);
    assert.strictEqual(bad((s) => (s.level = 'partial')), null);
    assert.strictEqual(bad((s) => (s.summary = '  ')), null);
    assert.strictEqual(bad((s) => (s.tools = 'none')), null);
    assert.strictEqual(bad((s) => (s.tools[0].state = 'maybe')), null);
    assert.strictEqual(bad((s) => (s.tools[0].label = '')), null);
    assert.strictEqual(bad((s) => (s.tools[0].reasons = [{ reason: 'x', http_status: null, count: 0 }])), null);
    assert.ok(bad((s) => (s.tools[0].eligible = null)), 'a tool with no counts is still a tool');
  });

  it('finds a step in `metadata.step_status` by its snake_case id and says "not recorded" for a step the dataset holds none for', () => {
    const report = { metadata: { step_status: { chemical_classification: DEGRADED } } };
    const view = stepStatusOf(report, 'chemical-classification');
    assert.strictEqual(view.state, 'recorded');
    assert.strictEqual(view.status.level, 'degraded');
    assert.strictEqual(view.word, 'Degraded');
    assert.strictEqual(view.meaning, STEP_LEVEL_MEANINGS.degraded);
    for (const other of ['bgc-mining', 'bgc-annotate', 'chemical-structure', 'bioactivity-properties']) {
      const none = stepStatusOf(report, other);
      assert.deepStrictEqual(none, { state: 'not_recorded', text: STEP_STATUS_NOT_RECORDED }, other);
    }
    assert.strictEqual(stepStatusOf(null, 'bgc-mining').state, 'not_recorded');
    assert.strictEqual(stepStatusOf({}, 'bgc-mining').state, 'not_recorded');
    assert.strictEqual(snakeStepId('bioactivity-properties'), 'bioactivity_properties');
  });

  it("reads BGC Mining's own status from a consolidated report that was never merged, and the merged key first", () => {
    const mining = records.af293_complete_bgc_mining;
    assert.strictEqual(stepStatusOf({ step_status: mining }, 'bgc-mining').state, 'recorded');
    assert.strictEqual(stepStatusOf({ step_status: mining }, 'chemical-structure').state, 'not_recorded', 'only BGC Mining has a top-level status');
    const merged = { step_status: mining, metadata: { step_status: { bgc_mining: { ...mining, level: 'failed', summary: 'the merged one wins' } } } };
    assert.strictEqual(stepStatusOf(merged, 'bgc-mining').status.summary, 'the merged one wins');
    // a malformed merged entry is not repaired from the other source
    const broken = { step_status: mining, metadata: { step_status: { bgc_mining: { level: 'x' } } } };
    assert.strictEqual(stepStatusOf(broken, 'bgc-mining').state, 'recorded', 'the consolidated report still holds a valid one');
  });

  it("reads a web job's stage record, and counts the stages that ended degraded or failed", () => {
    const job = { stage_status: { 'chemical-classification': DEGRADED, 'bgc-mining': COMPLETE, 'bioactivity-properties': { level: 'zzz' } } };
    assert.strictEqual(stageStatusOf(job, 'chemical-classification').level, 'degraded');
    assert.strictEqual(stageStatusOf(job, 'bioactivity-properties'), null, 'an unreadable record is none');
    assert.strictEqual(stageStatusOf(job, 'bgc-annotate'), null);
    assert.strictEqual(stageStatusOf({}, 'bgc-annotate'), null);
    assert.strictEqual(stageStatusOf(null, 'bgc-annotate'), null);
    assert.strictEqual(degradedStageCount(job), 1);
    assert.strictEqual(degradedStageCount({ stage_status: { a: records.af293_degraded_chemical_structure, b: DEGRADED } }), 2);
    assert.strictEqual(degradedStageCount({}), 0);
    assert.strictEqual(degradedStageCount(null), 0);
  });
});

describe('Says what the step recorded: the tools that lack a result, their counts and reasons, verbatim (T452)', () => {
  it('names ClassyFire answering 0 of 4 BGCs with the reasons of the real run, and NP-Classifier as the tool that answered', () => {
    const status = readStepStatus(DEGRADED);
    const lines = missingToolLines(status);
    assert.deepStrictEqual(lines.map((l) => [l.label, l.state, l.counts]), [['ClassyFire', 'failed', 'answered 0 of 4 BGCs']]);
    assert.strictEqual(lines[0].word, STEP_TOOL_WORDS.failed);
    assert.deepStrictEqual(
      lines[0].reasons.map((r) => r.text),
      DEGRADED.tools.find((t) => t.tool === 'classyfire').reasons.map((r) => r.reason),
      'the reasons are the recorded ones, unchanged'
    );
    assert.strictEqual(lines[0].reasons.reduce((n, r) => n + r.count, 0), 4);
    assert.deepStrictEqual(answeredLabels(status), ['NP-Classifier']);
    assert.deepStrictEqual(notRequestedLines(status).map((l) => l.label), ['BGC-MAC', 'CHAMOIS']);
  });

  it('says "The record gives no reason." for a reason the producer left out, and fails first', () => {
    const status = clone(DEGRADED);
    status.tools.unshift({ ...clone(status.tools[0]), tool: 'x', label: 'X', state: 'degraded', eligible: 4, answered: 3, missing: 1, reasons: [{ reason: null, http_status: null, count: 1 }] });
    const lines = missingToolLines(readStepStatus(status));
    assert.deepStrictEqual(lines.map((l) => l.state), ['failed', 'degraded']);
    assert.strictEqual(lines[1].reasons[0].text, NO_REASON_RECORDED_TEXT);
    assert.strictEqual(lines[1].counts, 'answered 3 of 4 BGCs');
  });

  it('counts a tool run, not a BGC, for BGC Annotate and BGC Mining, and shows the recorded note', () => {
    const annotate = readStepStatus(records.af293_complete_bgc_annotate);
    assert.strictEqual(annotate.unit, 'tool_run');
    assert.strictEqual(annotate.level, 'complete');
    assert.ok(annotate.tools.some((t) => t.note && /protein\(s\) with a row/.test(t.note)));
    assert.deepStrictEqual(missingToolLines(annotate), []);
    assert.ok(!answeredLabels(annotate).includes('Reconciliation'), 'a supporting tool is not listed as having made something');
  });

  it("labels a REST service's result non-reproducible, with the answers, the response hashes and the versions the service stated", () => {
    const status = readStepStatus(DEGRADED);
    assert.deepStrictEqual(restLines(status), [], 'ClassyFire answered nothing in this real run: there is no answer to label');
    const answered = clone(DEGRADED);
    const cf = answered.tools.find((t) => t.tool === 'classyfire');
    cf.rest = { reproducible: false, service: 'ClassyFire', answers: 3, answers_with_hash: 2, service_versions: ['2.1'], server_headers: ['waitress'], sources: ['https://cfb.fiehnlab.ucdavis.edu'], note: REST_NOT_REPRODUCIBLE_TEXT };
    const [line] = restLines(readStepStatus(answered));
    assert.deepStrictEqual([line.service, line.answers, line.versions, line.servers], ['ClassyFire', '3 answers, 2 with a response hash', '2.1', 'waitress']);
    assert.strictEqual(line.note, REST_NOT_REPRODUCIBLE_TEXT);
    // an answer record: the hash is said (shortened for a cell, whole in the title), its absence is said with the producer's note
    const hash = 'a'.repeat(64);
    assert.deepStrictEqual(restResponseWords({ response_sha256: hash, note: null }), { short: `sha256 ${'a'.repeat(12)}`, title: `SHA-256 of the response as received: ${hash}` });
    assert.deepStrictEqual(restResponseWords({ response_sha256: null, note: 'answered from a cache entry written before FunSuite recorded the response hash' }), {
      short: 'no response hash',
      title: 'answered from a cache entry written before FunSuite recorded the response hash',
    });
    assert.strictEqual(restResponseWords(null), null);
  });
});

describe('Its words are the producer\'s and the decision\'s (T452)', () => {
  const models = fs.readFileSync(path.join(repoRoot, 'src', 'funsuite_bgc_np', 'consolidation', 'models.py'), 'utf-8');
  const guide = fs.readFileSync(path.join(repoRoot, 'docs', 'pipeline_five_steps.md'), 'utf-8');

  it('prints the label models.py puts on a REST answer', () => {
    const match = models.match(/REST_NOT_REPRODUCIBLE_NOTE = \(\s*"([^"]+)"\s*"([^"]+)"\s*\)/);
    assert.ok(match, 'models.py defines REST_NOT_REPRODUCIBLE_NOTE');
    assert.strictEqual(REST_NOT_REPRODUCIBLE_TEXT, `${match[1]}${match[2]}`);
  });

  it('states each level as the decision (Q9.4) and the guide do', () => {
    for (const level of ['complete', 'degraded', 'failed']) {
      assert.ok(guide.includes(STEP_LEVEL_MEANINGS[level]), `docs/pipeline_five_steps.md must say: ${STEP_LEVEL_MEANINGS[level]}`);
    }
  });
});

describe('Mutants of the reader are noticed (T452)', () => {
  const utils = path.join(here, '..', 'utils');
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'stepstatus-'));
  after(() => fs.rmSync(dir, { recursive: true, force: true }));
  fs.copyFileSync(path.join(utils, 'stepStatus.ts'), path.join(dir, 'stepStatus.ts'));
  const source = fs.readFileSync(path.join(utils, 'stepStatus.ts'), 'utf-8');
  let n = 0;
  const load = async (from, to) => {
    assert.ok(source.includes(from), `mutation anchor missing: ${from} (utils/stepStatus.ts no longer has this shape)`);
    const file = path.join(dir, `mutant-${n++}.ts`);
    fs.writeFileSync(file, source.replace(from, to));
    return import(pathToFileURL(file).href);
  };
  const checks = (m) => {
    const wrong = [];
    if (m.readStepStatus({ ...clone(DEGRADED), level: 'partial' }) !== null) wrong.push('an unknown level is not recorded');
    if (m.readStepStatus({ ...clone(DEGRADED), summary: '' }) !== null) wrong.push('a status with no sentence is not recorded');
    if (m.stepStatusOf({ metadata: { step_status: { chemical_classification: DEGRADED } } }, 'chemical-structure').state !== 'not_recorded') wrong.push('another step has no status');
    if (m.stepStatusOf({}, 'chemical-classification').state !== 'not_recorded') wrong.push('no field is not recorded');
    if (m.stepStatusOf({ metadata: { step_status: { chemical_classification: DEGRADED } } }, 'chemical-classification').state !== 'recorded') wrong.push('a recorded level is read');
    if (m.missingToolLines(m.readStepStatus(DEGRADED)).length !== 1) wrong.push('ClassyFire is the one tool that lacks a result');
    if (m.missingToolLines(m.readStepStatus(DEGRADED))[0]?.counts !== 'answered 0 of 4 BGCs') wrong.push('the counts are said');
    if (m.answeredLabels(m.readStepStatus(DEGRADED)).join() !== 'NP-Classifier') wrong.push('the tools that answered');
    if (m.notRequestedLines(m.readStepStatus(DEGRADED)).length !== 2) wrong.push('the tools not requested');
    if (m.degradedStageCount({ stage_status: { a: DEGRADED, b: COMPLETE } }) !== 1) wrong.push('a degraded stage is counted, a complete one is not');
    if (m.snakeStepId('chemical-structure') !== 'chemical_structure') wrong.push('the dataset keys steps in snake_case');
    const noReason = clone(DEGRADED);
    noReason.tools.find((t) => t.tool === 'classyfire').reasons = [{ reason: null, http_status: null, count: 4 }];
    if (m.missingToolLines(m.readStepStatus(noReason))[0]?.reasons[0]?.text !== 'The record gives no reason.') wrong.push('a missing reason is said');
    return wrong;
  };

  it('is clean when unmutated', async () => {
    assert.deepStrictEqual(checks(await import(pathToFileURL(path.join(dir, 'stepStatus.ts')).href)), []);
  });

  const MUTANTS = [
    ['an unknown level is accepted', 'if (level === undefined || summary === null || !Array.isArray(raw.tools)) return null;', 'if (summary === null || !Array.isArray(raw.tools)) return null;'],
    ['a status with no sentence is accepted', 'if (level === undefined || summary === null || !Array.isArray(raw.tools)) return null;', 'if (level === undefined || !Array.isArray(raw.tools)) return null;'],
    ['a step reads another step\'s status', 'readStepStatus(byStep[snakeStepId(step)])', 'readStepStatus(Object.values(byStep)[0])'],
    ['a missing field is read as complete', 'return own ? recorded(own) : notRecorded;', "return own ? recorded(own) : recorded({ level: 'complete', method: 'x', unit: 'bgc', summary: 'x', tools: [] });"],
    ['a tool that answered is listed as missing', "t.state === 'failed' || t.state === 'degraded'", "t.state === 'failed' || t.state === 'degraded' || t.state === 'answered'"],
    ['the counts are left out', 'return `answered ${tool.answered} of ${plural(', 'return `x ${tool.answered} of ${plural('],
    ['a tool not asked for is listed as answered', "t.state === 'answered' && !t.supporting", "t.state !== 'failed' && !t.supporting"],
    ['a complete stage is counted as degraded', "return status !== null && status.level !== 'complete';", 'return status !== null;'],
    ['the dataset keys steps with a hyphen', "id.replace(/-/g, '_')", 'id'],
    ['a missing reason is given one', 'text: r.reason ?? NO_REASON_RECORDED_TEXT', "text: r.reason ?? 'unknown'"],
    ['a reason is cut', 'text: r.reason ?? NO_REASON_RECORDED_TEXT', 'text: (r.reason ?? NO_REASON_RECORDED_TEXT).slice(0, 10)'],
  ];
  for (const [name, from, to] of MUTANTS) {
    it(`fails when ${name}`, async () => {
      const mutant = await load(from, to);
      assert.ok(checks(mutant).length > 0, `no check noticed: ${name}`);
    });
  }
});
