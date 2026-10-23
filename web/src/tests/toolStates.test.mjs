// T429 (decision 52): what a record and a sample say about each TOOL of the Chemical Classification and Bioactivity & Properties steps
// (utils/toolStates.ts), read from REAL records. `toolStates.scenarios.json` holds the Chemical Classification and Bioactivity &
// Properties records the two steps wrote for the 9 BGCs of NC_007199.1 in five situations, each made by running the real producers
// on a copy of one results tree (docs/remediation/tasks/T429-*.md says how): ClassyFire answering (`cfok`), ClassyFire's server answering
// HTTP 500 (`cfdown`), every tool skipped (`skipall`), BGC-MAC run for real with no region file to read (`cfdown_macfail`), and a report
// written before BGC-MAC recorded its reasons, with BGC-MAC run for 6 BGCs (`mac`). `notrun` is the same sample with the two steps' records
// absent. The only edit of a record is the scratch path of the tree, which reads `results/NC_007199.1`.
import { after, describe, it } from 'node:test';
import assert from 'node:assert';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

import {
  BIOACTIVITY_TOOLS,
  CLASSIFICATION_TOOLS,
  NOT_RUN_TEXT,
  NO_REASON_RECORDED,
  TOOL_STATE_KINDS,
  TOOL_STATE_WORDS,
  bgcToolStates,
  bioactivityToolState,
  classificationToolState,
  notRequestedOptIns,
  stateText,
  stepNotRun,
  summarizeStep,
  summarizeTool,
  summaryWord,
  toolRowId,
  unansweredStates,
} from '../utils/toolStates.ts';
import { SKIPPED_PREFIX, isSkippedReason, serviceReason } from '../utils/serviceReasons.ts';

const here = path.dirname(fileURLToPath(import.meta.url));
const scenarios = JSON.parse(fs.readFileSync(path.join(here, 'toolStates.scenarios.json'), 'utf-8'));
const bgc = (scenario, id) => scenarios[scenario].bgcs.find((b) => b.consolidated_id === id);
const GLIOTOXIN_LIKE = 'BGC_008_NC_007199.1'; // the one cluster of the sample with a predicted structure (route A_ASSEMBLE)
const CLASS_ONLY = 'BGC_001_NC_007199.1'; // route B_CLASS: no structure, so no compound-level tool was asked
const states = (scenario, id, step) => Object.fromEntries(bgcToolStates(bgc(scenario, id), step).map((s) => [s.tool, s]));
const summaries = (scenario, step) => Object.fromEntries(summarizeStep(scenarios[scenario].bgcs, step).map((s) => [s.tool, s]));

describe('a record says, tool by tool, what happened, in the words the producer recorded (T429)', () => {
  it('names a ClassyFire server that answered HTTP 500 as Failed, with the recorded message and status', () => {
    const s = states('cfdown', GLIOTOXIN_LIKE, 'chemical_classification');
    assert.strictEqual(s.classyfire.kind, 'failed');
    assert.strictEqual(s.classyfire.word, 'Failed');
    assert.strictEqual(s.classyfire.httpStatus, 500);
    const recorded = bgc('cfdown', GLIOTOXIN_LIKE).chemical_classification.metadata.classyfire_error;
    assert.ok(recorded.includes('HTTP 500'), 'the producer recorded the HTTP 500 itself');
    assert.strictEqual(s.classyfire.reason, recorded, 'the reason is the record\'s text, verbatim');
    assert.strictEqual(stateText(s.classyfire), recorded);
    // the structure was asked of NP-Classifier, which answered: one tool failing does not touch the other
    assert.strictEqual(s.npclassifier.kind, 'answered');
    assert.strictEqual(s.npclassifier.reason, null);
  });

  it('names the same service answering as Answered, with nothing to say', () => {
    const s = states('cfok', GLIOTOXIN_LIKE, 'chemical_classification');
    assert.strictEqual(s.classyfire.kind, 'answered');
    assert.strictEqual(stateText(s.classyfire), null);
  });

  it('says a cluster whose route holds no structure was not asked, with the recorded route reason, and that is not a failure', () => {
    for (const scenario of ['cfdown', 'cfok']) {
      const s = states(scenario, CLASS_ONLY, 'chemical_classification');
      for (const tool of ['classyfire', 'npclassifier']) {
        assert.strictEqual(s[tool].kind, 'withheld', `${scenario} ${tool}`);
        assert.strictEqual(s[tool].word, 'Not asked');
        assert.strictEqual(s[tool].reason, bgc(scenario, CLASS_ONLY).chemical_classification.metadata.withheld[tool]);
      }
    }
    const b = states('cfdown', CLASS_ONLY, 'bioactivity_properties');
    for (const tool of ['pikachu', 'admet_ai']) assert.strictEqual(b[tool].kind, 'withheld', tool);
    assert.strictEqual(b.pikachu.reason, bgc('cfdown', CLASS_ONLY).bioactivity_properties.metadata.withheld.molecular_weight);
  });

  it('names a service the run was told to skip as Skipped, from the producer\'s own "skipped (" wording', () => {
    const s = states('skipall', GLIOTOXIN_LIKE, 'chemical_classification');
    for (const tool of ['classyfire', 'npclassifier', 'bgc_mac']) {
      assert.strictEqual(s[tool].kind, 'skipped', tool);
      assert.ok(s[tool].reason.startsWith(SKIPPED_PREFIX));
    }
    assert.match(s.classyfire.reason, /^skipped \(--skip-classyfire/);
    assert.strictEqual(s.bgc_mac.reason, 'skipped (--skip-bgc-mac)');
    const b = states('skipall', GLIOTOXIN_LIKE, 'bioactivity_properties');
    assert.strictEqual(b.admet_ai.kind, 'skipped');
    assert.match(b.admet_ai.reason, /^skipped \(--skip-admet-ai/);
    assert.strictEqual(b.pikachu.kind, 'answered', 'PIKAChU still computed the mass');
    assert.strictEqual(isSkippedReason('HTTP 500 from ClassyFire'), false);
  });

  it('names BGC-MAC that could not run as Failed, with the producer\'s own warning for the BGC', () => {
    const s = states('cfdown_macfail', GLIOTOXIN_LIKE, 'chemical_classification');
    assert.strictEqual(s.bgc_mac.kind, 'failed');
    assert.match(s.bgc_mac.reason, /^no region GenBank file located by its coordinates/);
    assert.strictEqual(s.bgc_mac.reason, bgc('cfdown_macfail', GLIOTOXIN_LIKE).chemical_classification.metadata.bgc_mac_error);
  });

  it('says a record from before the reason was recorded gives none, and invents none', () => {
    const old = scenarios.mac.bgcs.filter((b) => !b.chemical_classification.bgc_mac_prediction);
    assert.ok(old.length >= 3, 'three of the nine BGCs got no BGC-MAC prediction in that older report');
    for (const b of old) {
      assert.strictEqual('bgc_mac_error' in b.chemical_classification.metadata, false);
      const s = classificationToolState(b.chemical_classification, 'bgc_mac');
      assert.strictEqual(s.kind, 'no_answer');
      assert.strictEqual(s.reason, null);
      assert.strictEqual(stateText(s), NO_REASON_RECORDED);
    }
    const answered = scenarios.mac.bgcs.filter((b) => b.chemical_classification.bgc_mac_prediction);
    assert.strictEqual(answered.length, 6);
    for (const b of answered) assert.strictEqual(classificationToolState(b.chemical_classification, 'bgc_mac').kind, 'answered');
  });

  it('keeps an opt-in tool the run did not ask for apart from a failure: Not requested, and no reason', () => {
    const c = states('cfdown', GLIOTOXIN_LIKE, 'chemical_classification');
    assert.strictEqual(c.chamois.kind, 'not_requested');
    const b = states('cfdown', GLIOTOXIN_LIKE, 'bioactivity_properties');
    assert.strictEqual(b.deeppk.kind, 'not_requested');
    assert.deepStrictEqual(notRequestedOptIns(Object.values(c)).map((s) => s.tool), ['chamois']);
    assert.deepStrictEqual(notRequestedOptIns(Object.values(b)).map((s) => s.tool), ['deeppk']);
    // the list of what gave nothing leaves the opt-ins out: they get one plain line, never a row
    assert.ok(!unansweredStates(Object.values(c)).some((s) => s.tool === 'chamois'));
    assert.ok(!unansweredStates(Object.values(b)).some((s) => s.tool === 'deeppk'));
  });

  it('puts what failed first in the list of what gave nothing', () => {
    const order = unansweredStates(Object.values(states('cfdown', GLIOTOXIN_LIKE, 'chemical_classification'))).map((s) => s.kind);
    assert.strictEqual(order[0], 'failed');
    assert.deepStrictEqual(order, [...order].sort((a, b) => TOOL_STATE_KINDS.indexOf(a) - TOOL_STATE_KINDS.indexOf(b)));
  });

  it('says a cluster with no record of the step was Not run, in one sentence of the helper', () => {
    for (const tool of CLASSIFICATION_TOOLS) assert.strictEqual(classificationToolState(undefined, tool).kind, 'not_run', tool);
    for (const tool of BIOACTIVITY_TOOLS) assert.strictEqual(bioactivityToolState(null, tool).kind, 'not_run', tool);
    assert.strictEqual(stateText(classificationToolState(null, 'classyfire')), NOT_RUN_TEXT);
  });

  it('says the two never-computed values are Not computed, with their fixed reason', () => {
    const c = states('cfok', GLIOTOXIN_LIKE, 'chemical_classification');
    assert.strictEqual(c.scaffold.kind, 'not_computed');
    assert.strictEqual(c.scaffold.reason, 'no tool produces a scaffold family');
    const b = states('cfok', GLIOTOXIN_LIKE, 'bioactivity_properties');
    assert.strictEqual(b.bioactivity_scores.kind, 'not_computed');
    assert.strictEqual(b.bioactivity_scores.reason, 'no bioactivity predictor is wired');
  });

  it('reads the MIBiG class as a recorded reason when the cluster has none, and as no answer when the record names none', () => {
    const noHit = states('cfdown', CLASS_ONLY, 'chemical_classification').mibig_class;
    assert.strictEqual(noHit.kind, 'no_input');
    assert.strictEqual(noHit.reason, bgc('cfdown', CLASS_ONLY).chemical_classification.metadata.mibig_chemical_class_reason);
    assert.strictEqual(classificationToolState({ bgc_id: 'B', metadata: {} }, 'mibig_class').kind, 'no_answer');
    assert.strictEqual(classificationToolState({ bgc_id: 'B', mibig_chemical_class: 'PKS' }, 'mibig_class').kind, 'answered');
  });

  it('reads the keys through the one reader of every <tool>_error, and nothing else of the record', () => {
    const record = { metadata: { admet_ai_error: ' skipped (--skip-admet-ai) ', admet_ai_http_status: 503, bgc_mac_error: '   ' } };
    assert.deepStrictEqual(serviceReason(record, 'admet_ai'), { message: 'skipped (--skip-admet-ai)', httpStatus: 503 });
    assert.strictEqual(serviceReason(record, 'bgc_mac'), null, 'a blank error is no reason');
    assert.strictEqual(serviceReason({ metadata: null }, 'deeppk'), null);
    assert.strictEqual(serviceReason(undefined, 'chamois'), null);
  });
});

describe('a sample says each tool\'s state ONCE, with the recorded reasons grouped (T429)', () => {
  it('summarises ClassyFire down as Failed for the structure it was asked, with its 500, and the rest as not asked', () => {
    const cf = summaries('cfdown', 'chemical_classification').classyfire;
    assert.strictEqual(cf.total, 9);
    assert.strictEqual(cf.overall, 'failed');
    assert.strictEqual(summaryWord(cf), 'Failed');
    assert.strictEqual(cf.asked, 1);
    assert.deepStrictEqual([cf.counts.failed, cf.counts.withheld, cf.counts.answered], [1, 8, 0]);
    const failed = cf.groups.find((g) => g.kind === 'failed');
    assert.strictEqual(failed.reasons.length, 1);
    assert.strictEqual(failed.reasons[0].httpStatus, 500);
    assert.deepStrictEqual(failed.bgcIds, [GLIOTOXIN_LIKE]);
    // failures are listed before the states that are not a problem
    assert.strictEqual(cf.groups[0].kind, 'failed');
    // the eight not-asked clusters are ONE group; their different route reasons are folded inside it
    const withheld = cf.groups.filter((g) => g.kind === 'withheld');
    assert.strictEqual(withheld.length, 1);
    assert.strictEqual(withheld[0].bgcIds.length, 8);
    assert.ok(withheld[0].reasons.length > 1, 'the recorded reasons differ by route');
    assert.strictEqual(withheld[0].reasons.reduce((n, r) => n + r.bgcIds.length, 0), 8);
    // the other service of the same step is not affected
    assert.strictEqual(summaries('cfdown', 'chemical_classification').npclassifier.overall, 'answered');
  });

  it('summarises a tool that answered for every cluster it was asked as Answered, however many it was not asked', () => {
    const np = summaries('cfok', 'chemical_classification').npclassifier;
    assert.strictEqual(np.overall, 'answered');
    assert.strictEqual(np.asked, 1);
    assert.strictEqual(np.counts.answered, 1);
    assert.strictEqual(summaries('cfok', 'chemical_classification').classyfire.overall, 'answered');
  });

  it('summarises BGC-MAC run for 6 of 9 as Partly answered, and the three it could not score as no answer with no reason', () => {
    const mac = summaries('mac', 'chemical_classification').bgc_mac;
    assert.strictEqual(mac.overall, 'partial');
    assert.strictEqual(summaryWord(mac), 'Partly answered');
    assert.deepStrictEqual([mac.counts.answered, mac.counts.no_answer], [6, 3]);
    const none = mac.groups.find((g) => g.kind === 'no_answer');
    assert.strictEqual(none.reasons[0].reason, null);
    assert.strictEqual(stateText({ kind: none.kind, reason: none.reasons[0].reason }), NO_REASON_RECORDED);
  });

  it('summarises a skipped tool as Skipped for every cluster, once', () => {
    const mac = summaries('skipall', 'chemical_classification').bgc_mac;
    assert.strictEqual(mac.overall, 'skipped');
    assert.strictEqual(mac.groups.length, 1);
    assert.strictEqual(mac.groups[0].bgcIds.length, 9);
    assert.strictEqual(mac.groups[0].reasons.length, 1);
    assert.strictEqual(summaries('skipall', 'bioactivity_properties').admet_ai.overall, 'skipped');
  });

  it('keeps each distinct reason of a failure apart (one per message), and folds the by-design states', () => {
    const mk = (kind, reason) => ({ tool: 'classyfire', label: 'ClassyFire', kind, word: TOOL_STATE_WORDS[kind], reason, httpStatus: null });
    const s = summarizeTool('classyfire', [mk('failed', 'a'), mk('failed', 'b'), mk('failed', 'a'), mk('withheld', 'x'), mk('withheld', 'y')], ['1', '2', '3', '4', '5']);
    const failed = s.groups.filter((g) => g.kind === 'failed');
    assert.strictEqual(failed.length, 2, 'two failure messages are two groups');
    assert.deepStrictEqual(failed.map((g) => g.bgcIds), [['1', '3'], ['2']]);
    const withheld = s.groups.filter((g) => g.kind === 'withheld');
    assert.strictEqual(withheld.length, 1);
    assert.deepStrictEqual(withheld[0].reasons.map((r) => r.reason), ['x', 'y']);
  });

  it('says a step with no record for any cluster has no results, and one with a record for some does not', () => {
    assert.strictEqual(stepNotRun(summarizeStep(scenarios.notrun.bgcs, 'chemical_classification')), true);
    assert.strictEqual(stepNotRun(summarizeStep(scenarios.notrun.bgcs, 'bioactivity_properties')), true);
    assert.strictEqual(stepNotRun(summarizeStep(scenarios.cfdown.bgcs, 'chemical_classification')), false);
    assert.strictEqual(stepNotRun([]), false, 'no clusters at all is another message (NoBgcNotice)');
    const mixed = [...scenarios.notrun.bgcs.slice(0, 3), ...scenarios.cfdown.bgcs.slice(3)];
    assert.strictEqual(stepNotRun(summarizeStep(mixed, 'chemical_classification')), false);
  });

  it('gives each tool row of a step a distinct anchor the table cells can point at', () => {
    const ids = [...CLASSIFICATION_TOOLS.map((t) => toolRowId('chemical_classification', t)), ...BIOACTIVITY_TOOLS.map((t) => toolRowId('bioactivity_properties', t))];
    assert.strictEqual(new Set(ids).size, ids.length);
    assert.ok(ids.every((id) => /^tool-state-[a-z-]+$/.test(id)));
  });
});

describe('The states can fail: mutated copies of utils/toolStates.ts disagree with them (T429)', () => {
  const utils = path.join(here, '..', 'utils');
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'funsuite-toolstates-'));
  after(() => fs.rmSync(dir, { recursive: true, force: true }));
  // The module and every `./x.ts` it imports, transitively (T431: the BGC Mining section reads more helpers than the first version did,
  // so the copied set follows the imports instead of a list that has to be kept up to date).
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
    const file = path.join(dir, `mutant-${n++}.ts`);
    fs.writeFileSync(file, source.replace(from, to));
    return import(pathToFileURL(file).href);
  };
  // what the unmutated module answers, written down above; a mutant must disagree with at least one of these
  const checks = (m) => {
    const wrong = [];
    const cfdown = states2(m, 'cfdown', GLIOTOXIN_LIKE);
    if (cfdown.classyfire.kind !== 'failed' || cfdown.classyfire.httpStatus !== 500) wrong.push('ClassyFire HTTP 500 is Failed');
    if (cfdown.npclassifier.kind !== 'answered') wrong.push('NP-Classifier answered');
    if (states2(m, 'cfdown', CLASS_ONLY).classyfire.kind !== 'withheld') wrong.push('a route with no structure is Not asked');
    if (states2(m, 'skipall', GLIOTOXIN_LIKE).bgc_mac.kind !== 'skipped') wrong.push('--skip-bgc-mac is Skipped');
    if (m.classificationToolState(bgc('mac', 'BGC_002_NC_007199.1').chemical_classification, 'bgc_mac').reason !== null) wrong.push('an older record gives no reason');
    if (m.classificationToolState(null, 'classyfire').kind !== 'not_run') wrong.push('no record is Not run');
    if (states2(m, 'cfdown', GLIOTOXIN_LIKE).chamois.kind !== 'not_requested') wrong.push('CHAMOIS is Not requested');
    const sum = m.summarizeStep(scenarios.cfdown.bgcs, 'chemical_classification').find((s) => s.tool === 'classyfire');
    if (sum.overall !== 'failed' || sum.groups[0].kind !== 'failed') wrong.push('the summary of ClassyFire down is Failed first');
    if (sum.groups.filter((g) => g.kind === 'withheld').length !== 1) wrong.push('the by-design states fold into one group');
    const mac = m.summarizeStep(scenarios.mac.bgcs, 'chemical_classification').find((s) => s.tool === 'bgc_mac');
    if (mac.overall !== 'partial') wrong.push('6 of 9 is Partly answered');
    if (!m.stepNotRun(m.summarizeStep(scenarios.notrun.bgcs, 'chemical_classification'))) wrong.push('no record anywhere is a step with no results');
    const mixed = [...scenarios.notrun.bgcs.slice(0, 3), ...scenarios.cfdown.bgcs.slice(3)];
    if (m.stepNotRun(m.summarizeStep(mixed, 'chemical_classification'))) wrong.push('a record for some clusters is not a step with no results');
    return wrong;
  };
  const states2 = (m, scenario, id) => Object.fromEntries(m.bgcToolStates(bgc(scenario, id), 'chemical_classification').map((s) => [s.tool, s]));

  it('is clean when unmutated', async () => {
    assert.deepStrictEqual(checks(await import(pathToFileURL(path.join(dir, 'toolStates.ts')).href)), []);
  });

  const MUTANTS = [
    ['a recorded failure is read as skipped', "if (isSkippedReason(reason.message)) return state(tool, 'skipped', reason.message);", "return state(tool, 'skipped', reason.message);"],
    ['a skip is read as a failure', "if (isSkippedReason(reason.message)) return state(tool, 'skipped', reason.message);", ''],
    ['the HTTP status is dropped', "return state(tool, 'failed', reason.message, reason.httpStatus);", "return state(tool, 'failed', reason.message, null);"],
    ['a withheld structure is read as a failure of the tool', 'if (withheld) return state(tool, \'withheld\', withheld);', 'if (withheld) return state(tool, \'failed\', withheld);'],
    ['the withheld reason is ignored', "const withheld = withheldKey ? withheldReason(record, withheldKey) : null;", "const withheld = null;"],
    ['a record with no reason is given one', "return state(tool, 'no_answer');\n}", "return state(tool, 'no_answer', 'it failed');\n}"],
    ['no record is read as an answer', "if (!cc) return state(tool, 'not_run');", "if (!cc) return state(tool, 'answered');"],
    ['an opt-in tool left out is a failure', "return state(tool, 'not_requested');\n    }\n    case 'mibig_class'", "return state(tool, 'failed');\n    }\n    case 'mibig_class'"],
    ['the by-design states are not folded', "const folded = BY_DESIGN.has(kind) ? groups.find((g) => g.kind === kind) : undefined;", "const folded = undefined;"],
    ['the failures are not listed first', 'groups.sort((a, b) => TOOL_STATE_KINDS.indexOf(a.kind) - TOOL_STATE_KINDS.indexOf(b.kind));', 'groups.sort((a, b) => TOOL_STATE_KINDS.indexOf(b.kind) - TOOL_STATE_KINDS.indexOf(a.kind));'],
    ['a partly answered tool is called answered', "else if (counts.answered > 0) overall = 'partial';", "else if (counts.answered > 0) overall = 'answered';"],
    ['the failed state is not the worst of a tool that answered nothing', "else overall = TOOL_STATE_KINDS.find((kind) => counts[kind] > 0) ?? 'not_run';", "else overall = 'withheld';"],
    ['a step is "not run" when only some clusters have no record', 'summaries.every((s) => s.total > 0 && s.counts.not_run === s.total)', 'summaries.some((s) => s.total > 0 && s.counts.not_run > 0)'],
  ];
  for (const [name, from, to] of MUTANTS) {
    it(`fails when ${name}`, async () => {
      const mutant = await load(from, to);
      assert.ok(checks(mutant).length > 0, `no check noticed: ${name}`);
    });
  }
});
