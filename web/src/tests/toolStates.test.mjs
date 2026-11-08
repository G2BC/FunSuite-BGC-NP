// T429 (decision 52): what a record and a sample say about each TOOL of the Chemical Classification and Bioactivity & Properties steps
// (utils/toolStates.ts), read from REAL records. `toolStates.scenarios.json` holds the Chemical Classification and Bioactivity &
// Properties records the two steps wrote for the 9 BGCs of NC_007199.1 in five situations, each made by running the real producers
// on a copy of one results tree (docs/remediation/tasks/T429-*.md says how): ClassyFire answering (`cfok`), ClassyFire's server answering
// HTTP 500 (`cfdown`), every tool skipped (`skipall`), BGC-MAC run for real with no region file to read (`cfdown_macfail`), and a report
// written before BGC-MAC recorded its reasons, with BGC-MAC run for 6 BGCs (`mac`). `notrun` is the same sample with the two steps' records
// absent. The only edit of a record is the scratch path of the tree, which reads `results/NC_007199.1`. BGC-MAC is retired from the web
// (decision 55, T455): the web lists no BGC-MAC tool, but the datasets that carry its values (`mac`, `cfdown_macfail`, `skipall`) are kept
// as real records of an older run, to prove they load and state the same tools with or without those values.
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
    for (const tool of ['classyfire', 'npclassifier']) {
      assert.strictEqual(s[tool].kind, 'skipped', tool);
      assert.ok(s[tool].reason.startsWith(SKIPPED_PREFIX));
    }
    assert.match(s.classyfire.reason, /^skipped \(--skip-classyfire/);
    const b = states('skipall', GLIOTOXIN_LIKE, 'bioactivity_properties');
    assert.strictEqual(b.admet_ai.kind, 'skipped');
    assert.match(b.admet_ai.reason, /^skipped \(--skip-admet-ai/);
    assert.strictEqual(b.pikachu.kind, 'answered', 'PIKAChU still computed the mass');
    assert.strictEqual(isSkippedReason('HTTP 500 from ClassyFire'), false);
  });

  it('lists no BGC-MAC tool, and a dataset that carries BGC-MAC values states the same tools with or without them (decision 55)', () => {
    assert.deepStrictEqual([...CLASSIFICATION_TOOLS], ['npclassifier', 'classyfire', 'chamois', 'mibig_class', 'scaffold']);
    // three real datasets written by runs that ran BGC-MAC (6 of 9 scored, every one failed, every one skipped): the tools listed and each
    // state are what they are with the `bgc_mac_*` fields and the `bgc_mac_*` metadata taken out of every record
    for (const scenario of ['mac', 'cfdown_macfail', 'skipall']) {
      const carries = scenarios[scenario].bgcs.filter((b) => b.chemical_classification.bgc_mac_prediction || 'bgc_mac_error' in b.chemical_classification.metadata);
      assert.ok(carries.length > 0, `${scenario} is a dataset that carries BGC-MAC values or reasons`);
      for (const b of scenarios[scenario].bgcs) {
        const stripped = JSON.parse(JSON.stringify(b));
        const cc = stripped.chemical_classification;
        for (const key of Object.keys(cc)) if (key.startsWith('bgc_mac')) delete cc[key];
        for (const key of Object.keys(cc.metadata)) if (key.startsWith('bgc_mac')) delete cc.metadata[key];
        const withValues = bgcToolStates(b, 'chemical_classification');
        assert.deepStrictEqual(withValues, bgcToolStates(stripped, 'chemical_classification'), `${scenario} ${b.consolidated_id}`);
        assert.deepStrictEqual(withValues.map((t) => t.tool), [...CLASSIFICATION_TOOLS]);
      }
      assert.deepStrictEqual(summarizeStep(scenarios[scenario].bgcs, 'chemical_classification').map((t) => t.tool), [...CLASSIFICATION_TOOLS]);
    }
  });

  it('says a record that gives no reason has none, and invents none', () => {
    const old = scenarios.mac.bgcs.filter((b) => !b.chemical_classification.npclassifier_pathway && !('npclassifier_error' in b.chemical_classification.metadata));
    assert.ok(old.length > 0, 'a record of that older report names no reason for a tool that gave it nothing');
    for (const b of old) {
      const s = classificationToolState(b.chemical_classification, 'npclassifier');
      if (s.kind !== 'no_answer') continue;
      assert.strictEqual(s.reason, null);
      assert.strictEqual(stateText(s), NO_REASON_RECORDED);
    }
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

  it('says a BGC antiSMASH did not predict is Skipped for CHAMOIS, in the producer\'s words, and never Failed (T631)', () => {
    // the producer's own text, read from its source so the two cannot drift
    const python = fs.readFileSync(path.join(here, '..', '..', '..', 'src', 'funsuite_bgc_np', 'chemical_classification.py'), 'utf-8');
    const reason = python.match(/^CHAMOIS_NO_ANTISMASH_REGION_REASON = "([^"]+)"$/m)[1];
    assert.ok(isSkippedReason(reason), 'it starts with the producer\'s word for a tool that was not run');
    const asked = (error) => {
      const record = JSON.parse(JSON.stringify(bgc('cfdown', CLASS_ONLY).chemical_classification));
      record.chamois = null;
      record.metadata.chamois_requested = true;
      if (error) record.metadata.chamois_error = error;
      else delete record.metadata.chamois_error;
      return classificationToolState(record, 'chamois');
    };
    const skipped = asked(reason);
    assert.strictEqual(skipped.kind, 'skipped');
    assert.strictEqual(skipped.word, 'Skipped');
    assert.strictEqual(skipped.reason, reason, 'the reason is the record\'s text, verbatim');
    // any other recorded error of a requested run is still a failure, and a requested run with no reason is still No answer
    assert.strictEqual(asked('no region GenBank file located by its coordinates: x').kind, 'failed');
    assert.strictEqual(asked(null).kind, 'no_answer');
    // a sample where every BGC is skipped is one statement: Skipped, with that reason and every cluster
    const all = summarizeTool('chamois', [skipped, skipped], ['BGC_A', 'BGC_B']);
    assert.strictEqual(all.overall, 'skipped');
    assert.deepStrictEqual(all.groups.map((g) => [g.kind, g.reasons.map((r) => r.reason), g.bgcIds]), [['skipped', [reason], ['BGC_A', 'BGC_B']]]);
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
    const record = { metadata: { admet_ai_error: ' skipped (--skip-admet-ai) ', admet_ai_http_status: 503, classyfire_error: '   ' } };
    assert.deepStrictEqual(serviceReason(record, 'admet_ai'), { message: 'skipped (--skip-admet-ai)', httpStatus: 503 });
    assert.strictEqual(serviceReason(record, 'classyfire'), null, 'a blank error is no reason');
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

  it('summarises a tool that answered for some clusters as Partly answered, and the rest as no answer with no reason', () => {
    // the same sample as Chemical Classification of an older report (`mac`): NP-Classifier answered for the one structure and was asked of no other
    const partial = summarizeTool('classyfire', [
      { tool: 'classyfire', label: 'ClassyFire', kind: 'answered', word: 'Answered', reason: null, httpStatus: null },
      { tool: 'classyfire', label: 'ClassyFire', kind: 'no_answer', word: 'No answer', reason: null, httpStatus: null },
    ], ['A', 'B']);
    assert.strictEqual(partial.overall, 'partial');
    assert.strictEqual(summaryWord(partial), 'Partly answered');
    const none = partial.groups.find((g) => g.kind === 'no_answer');
    assert.strictEqual(none.reasons[0].reason, null);
    assert.strictEqual(stateText({ kind: none.kind, reason: none.reasons[0].reason }), NO_REASON_RECORDED);
  });

  it('summarises a skipped tool as Skipped for every cluster, once', () => {
    const mac = summaries('skipall', 'chemical_classification').classyfire;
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
  // T430: the module also reads the Chemical Structure helpers
  for (const file of ['chemicalStructureProblems.ts', 'chemicalStructureRecord.ts', 'structureRoute.ts', 'bypassReason.ts', 'funbgcexRippCall.ts', 'substrateSelection.ts', 'firstDrawableCall.ts']) {
    fs.copyFileSync(path.join(utils, file), path.join(dir, file));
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
    if (states2(m, 'skipall', GLIOTOXIN_LIKE).classyfire.kind !== 'skipped') wrong.push('--skip-classyfire is Skipped');
    if (m.classificationToolState({ bgc_id: 'B', metadata: {} }, 'npclassifier').reason !== null) wrong.push('a record with no reason gives none');
    if (m.classificationToolState(null, 'classyfire').kind !== 'not_run') wrong.push('no record is Not run');
    if (states2(m, 'cfdown', GLIOTOXIN_LIKE).chamois.kind !== 'not_requested') wrong.push('CHAMOIS is Not requested');
    const sum = m.summarizeStep(scenarios.cfdown.bgcs, 'chemical_classification').find((s) => s.tool === 'classyfire');
    if (sum.overall !== 'failed' || sum.groups[0].kind !== 'failed') wrong.push('the summary of ClassyFire down is Failed first');
    if (sum.groups.filter((g) => g.kind === 'withheld').length !== 1) wrong.push('the by-design states fold into one group');
    const one = (kind) => ({ tool: 'classyfire', label: 'ClassyFire', kind, word: m.TOOL_STATE_WORDS[kind], reason: null, httpStatus: null });
    if (m.summarizeTool('classyfire', [one('answered'), one('no_answer')], ['A', 'B']).overall !== 'partial') wrong.push('some answered and some not is Partly answered');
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

// ---------------------------------------------------------------------------------------------------------------------
// T430 (decision 52): the Chemical Structure step. `chemicalStructure.scenarios.json` holds the Chemical Structure records of the 9 BGCs of
// NC_007199.1 as the real `funsuite chemical-structure` wrote them in seven situations (docs/remediation/tasks/T430-*.md says how), merged
// into the dataset by the server's own `merge_step_reports`: `older` (T429's tree, written by code that predates T430: BGC-MAP skipped with
// no reason on the record), `skipmap` (--skip-bgc-map), `skipall` (--skip-raichu --skip-bgc-map --skip-ripp), `paras` (--paras), `mapnotready`
// (BGC-MAP asked while its asset directory is empty: the real pre-flight text, 1,749 characters), `routefail` (the structure route of every
// cluster raises: the real routing-failed record), `mapok` (BGC_008 scored by a real BGC-MAP run, 0.3018) and `notrun` (no record).
// ---------------------------------------------------------------------------------------------------------------------
import {
  NO_DOMAINS_RECORDED,
  PARAS_HOW_TO_ENABLE,
  RIPP_NO_CANDIDATE,
  STRUCTURE_TOOLS,
  TOOL_LABELS,
  chemicalStructureToolStates,
  groupSameStates,
  structureToolState,
} from '../utils/toolStates.ts';

const structureScenarios = JSON.parse(fs.readFileSync(path.join(here, 'chemicalStructure.scenarios.json'), 'utf-8'));
const sbgc = (scenario, id) => structureScenarios[scenario].bgcs.find((b) => b.consolidated_id === id);
const ASSEMBLED = 'BGC_008_NC_007199.1'; // A_ASSEMBLE: four A domains, one SMILES
const RIPP_BGC = 'BGC_002_NC_007199.1'; // A_PARTIAL, a fungal RiPP: the precursor hunter is planned
const PARTIAL = 'BGC_003_NC_007199.1'; // A_PARTIAL, NRPS-like: A-domain calls, no structure
const CLASS_ONLY_BGC = 'BGC_001_NC_007199.1'; // B_CLASS
const REVIEW_BGC = 'BGC_005_NC_007199.1'; // REVIEW
const sstates = (scenario, id) => Object.fromEntries(chemicalStructureToolStates(sbgc(scenario, id).structure_prediction).map((s) => [s.tool, s]));
const ssummaries = (scenario) => Object.fromEntries(summarizeStep(structureScenarios[scenario].bgcs, 'chemical_structure').map((s) => [s.tool, s]));

describe('a Chemical Structure record says, tool by tool, what happened, in the words the producer recorded (T430)', () => {
  it('lists the tools in order and labels each of them', () => {
    assert.deepStrictEqual([...STRUCTURE_TOOLS], ['structure_routing', 'a_domain_calls', 'raichu', 'bgc_map', 'ripp_hunter', 'paras']);
    for (const tool of STRUCTURE_TOOLS) assert.ok(TOOL_LABELS[tool], tool);
    assert.deepStrictEqual(Object.keys(sstates('older', CLASS_ONLY_BGC)), ['structure_routing', 'a_domain_calls', 'raichu', 'bgc_map', 'paras'], 'a tool that does not apply is not listed (no RiPP hunter on a Class only cluster)');
  });

  it('names a skipped BGC-MAP, a failed one and a scored one, each with the producer\'s own text', () => {
    const skipped = sstates('skipmap', ASSEMBLED).bgc_map;
    assert.strictEqual(skipped.kind, 'skipped');
    assert.strictEqual(skipped.reason, 'skipped (--skip-bgc-map)');
    assert.strictEqual(skipped.reason, sbgc('skipmap', ASSEMBLED).structure_prediction.metadata.bgc_map_error);
    const failed = sstates('mapnotready', ASSEMBLED).bgc_map;
    assert.strictEqual(failed.kind, 'failed');
    assert.strictEqual(failed.reason, sbgc('mapnotready', ASSEMBLED).structure_prediction.metadata.bgc_map_error, 'verbatim, all of it');
    assert.ok(failed.reason.length > 1500 && failed.reason.startsWith('BGC-MAP not run: '), 'the real pre-flight text');
    assert.strictEqual(sstates('mapok', ASSEMBLED).bgc_map.kind, 'answered');
    assert.strictEqual(sbgc('mapok', ASSEMBLED).structure_prediction.bgc_map_match_score, 0.3018);
  });

  it('gives a report written before T430 no reason for a BGC-MAP that did not score, and says so', () => {
    const older = sstates('older', ASSEMBLED).bgc_map;
    assert.strictEqual(older.kind, 'no_answer');
    assert.strictEqual(older.reason, null);
    assert.strictEqual(stateText(older), NO_REASON_RECORDED);
    assert.strictEqual('bgc_map_error' in sbgc('older', ASSEMBLED).structure_prediction.metadata, false);
  });

  it('says a route that holds no structure did not ask RAIChU, BGC-MAP or the A-domain predictors, in the route\'s own words', () => {
    for (const scenario of ['older', 'skipmap', 'paras']) {
      const s = sstates(scenario, CLASS_ONLY_BGC);
      for (const tool of ['a_domain_calls', 'raichu', 'bgc_map']) {
        assert.strictEqual(s[tool].kind, 'withheld', `${scenario} ${tool}`);
        assert.strictEqual(s[tool].reason, 'The Class only route runs no structure engine.');
      }
      assert.strictEqual(sstates(scenario, REVIEW_BGC).raichu.reason, 'The Needs review route runs no structure engine.');
      const partial = sstates(scenario, PARTIAL);
      assert.strictEqual(partial.raichu.reason, 'The Partial route holds no structure (building blocks only, no SMILES).');
      assert.strictEqual(partial.bgc_map.reason, partial.raichu.reason);
      assert.strictEqual(partial.a_domain_calls.kind, 'answered', 'the NRPS-like core\'s calls are an answer');
    }
  });

  it('names a RAIChU and a precursor hunter that were skipped, with the flag, and a hunter that had no region to read', () => {
    const all = sstates('skipall', ASSEMBLED);
    assert.deepStrictEqual([all.raichu.kind, all.raichu.reason], ['skipped', 'skipped (--skip-raichu)']);
    assert.strictEqual(all.bgc_map.kind, 'no_input', 'BGC-MAP had no structure to score');
    assert.deepStrictEqual([sstates('skipall', RIPP_BGC).ripp_hunter.kind, sstates('skipall', RIPP_BGC).ripp_hunter.reason], ['skipped', 'skipped (--skip-ripp)']);
    const noRegion = sstates('skipmap', RIPP_BGC).ripp_hunter;
    assert.strictEqual(noRegion.kind, 'failed');
    assert.strictEqual(noRegion.reason, sbgc('skipmap', RIPP_BGC).structure_prediction.metadata.ripp_hunter_error);
    assert.match(noRegion.reason, /^RiPP precursor search not run, no antiSMASH region GenBank to read: no antiSMASH region of scaffold NC_007199\.1 overlaps the BGC's span /);
    // a report written before T430 gives the hunter that did not run no reason
    assert.deepStrictEqual([sstates('older', RIPP_BGC).ripp_hunter.kind, sstates('older', RIPP_BGC).ripp_hunter.reason], ['no_answer', null]);
  });

  it('reads a hunter skipped where antiSMASH predicted nothing as Skipped, never Failed, in the producer\'s words (T765)', () => {
    // the REAL records of the `redulis` run (two RiPPs no antiSMASH prediction covers): the text is read from the producer's source
    const python = fs.readFileSync(path.join(here, '..', '..', '..', 'src', 'funsuite_bgc_np', 'chemical_structure.py'), 'utf-8');
    const reason = python.match(/^RIPP_HUNTER_NO_ANTISMASH_REGION_REASON = "([^"]+)"$/m)[1];
    assert.ok(isSkippedReason(reason), 'it starts with the producer\'s word for a tool that was not run');
    const chamois = fs.readFileSync(path.join(here, '..', '..', '..', 'src', 'funsuite_bgc_np', 'chemical_classification.py'), 'utf-8');
    assert.strictEqual(reason, chamois.match(/^CHAMOIS_NO_ANTISMASH_REGION_REASON = "([^"]+)"$/m)[1], 'one proof, one text: CHAMOIS says the same');
    for (const id of ['BGC_040_Redu_c0032', 'BGC_046_Redu_c0025']) {
      const state = sstates('redulis', id).ripp_hunter;
      assert.deepStrictEqual([state.kind, state.reason], ['skipped', reason], id);
    }
    // the sample's statement over such BGCs is Skipped too: nothing failed, so no page draws a row for it (decision 73)
    assert.notStrictEqual(ssummaries('redulis').ripp_hunter.overall, 'failed');
    // the producer's other recorded reason, a hunter that FAILED (no region file the BGC's evidence names), stays a failure
    assert.strictEqual(sstates('skipmap', RIPP_BGC).ripp_hunter.kind, 'failed');
  });

  it('reads a PARAS call joined by the single-A-domain rule as Answered, and a protein it could not join as Failed with the counts (T765)', () => {
    // the REAL record of `redulis`: the one A domain f-BGM named has no sequence and PARAS's call says how it was joined
    const record = structuredClone(sbgc('redulis', 'BGC_042_Redu_c0043').structure_prediction);
    const [domain] = record.a_domains;
    assert.strictEqual(domain.sequence, null);
    assert.strictEqual(domain.predictor_calls[0].join_method, 'funsuite-heuristic:paras-single-a-domain-join');
    assert.strictEqual(structureToolState(record, 'paras').kind, 'answered');
    assert.strictEqual(sstates('redulis', 'BGC_042_Redu_c0043').paras.kind, 'answered');
    // DERIVED: the same protein with two A domains for PARAS: no call, and the producer's warning (with both counts) is the reason
    domain.predictor_calls = [];
    delete domain.metadata.paras_domain;
    const why = `the A domain ${domain.domain_id} has no sequence of its own, so it cannot be placed in the protein of ${domain.locus_tag}; PARAS found 2 A domain(s) in it and Chemical Structure isolated 1, and a domain with no sequence is joined only when each count is exactly one (its domains are never paired by order): no PARAS call is recorded for this protein`;
    domain.metadata.paras_note = why;
    record.metadata.chemical_structure_warnings = [{ stage: 'paras', bgc_id: record.bgc_id, message: why }];
    const failed = structureToolState(record, 'paras');
    assert.deepStrictEqual([failed.kind, failed.reason], ['failed', why]);
  });

  it('names a failed structure routing apart from a report written before the routing', () => {
    const s = sstates('routefail', ASSEMBLED);
    assert.strictEqual(s.structure_routing.kind, 'failed');
    assert.match(s.structure_routing.reason, /^the structure route of BGC_008_NC_007199\.1 was not computed \(RuntimeError: /);
    for (const tool of ['a_domain_calls', 'raichu', 'bgc_map']) {
      assert.strictEqual(s[tool].kind, 'withheld');
      assert.strictEqual(s[tool].reason, 'The structure route could not be computed, so no engine ran for this cluster.', 'the producer\'s metadata.reason');
    }
    assert.strictEqual('ripp_hunter' in sstates('routefail', RIPP_BGC), false, 'a route that was not computed planned no hunter, whatever the class says');
    // no route and no routing warning is a report written before the routing: it is not blamed on the routing
    const old = structuredClone(sbgc('routefail', ASSEMBLED).structure_prediction);
    delete old.metadata.chemical_structure_warnings;
    const oldStates = Object.fromEntries(chemicalStructureToolStates(old).map((x) => [x.tool, x]));
    assert.deepStrictEqual([oldStates.structure_routing.kind, oldStates.structure_routing.reason?.startsWith('Route not recorded')], ['no_answer', true]);
  });

  it('asks PARAS only when the run did, and says what it called', () => {
    assert.strictEqual(sstates('older', PARTIAL).paras.kind, 'not_requested');
    assert.strictEqual(sstates('paras', PARTIAL).paras.kind, 'answered');
    assert.strictEqual('paras' in sstates('paras', CLASS_ONLY_BGC), false, 'no A domain was read for a Class only cluster: nothing to ask PARAS');
    // asked, and no call came of it
    const asked = structuredClone(sbgc('paras', PARTIAL).structure_prediction);
    for (const d of asked.a_domains) d.predictor_calls = d.predictor_calls.filter((c) => c.tool !== 'PARAS');
    assert.deepStrictEqual([structureToolState(asked, 'paras').kind, structureToolState(asked, 'paras').reason], ['no_answer', null]);
    asked.metadata.chemical_structure_warnings = [{ stage: 'paras', bgc_id: asked.bgc_id, message: 'PARAS gave no answer for L1_A1' }];
    assert.deepStrictEqual([structureToolState(asked, 'paras').kind, structureToolState(asked, 'paras').reason], ['failed', 'PARAS gave no answer for L1_A1']);
    assert.match(PARAS_HOW_TO_ENABLE, /--no-paras/); // T453: PARAS is on by default; the sentence says how a run turned it off
  });

  it('says a cluster with no record of the step was not run, for the four tools that apply to every cluster', () => {
    const s = Object.fromEntries(chemicalStructureToolStates(null).map((x) => [x.tool, x]));
    assert.deepStrictEqual(Object.keys(s), ['structure_routing', 'a_domain_calls', 'raichu', 'bgc_map']);
    for (const state of Object.values(s)) assert.strictEqual(state.kind, 'not_run');
    assert.strictEqual(structureToolState(undefined, 'ripp_hunter'), null);
    assert.strictEqual(structureToolState(undefined, 'paras'), null);
  });

  it('keeps a record with an A domain and no call, and a hunter that ran and found nothing, as findings with the record\'s own sentence', () => {
    const noDomains = structuredClone(sbgc('older', PARTIAL).structure_prediction);
    noDomains.a_domains = [];
    assert.deepStrictEqual([structureToolState(noDomains, 'a_domain_calls').kind, structureToolState(noDomains, 'a_domain_calls').reason], ['no_answer', NO_DOMAINS_RECORDED]);
    const ran = structuredClone(sbgc('older', RIPP_BGC).structure_prediction);
    ran.metadata.ripp_hunter_method = 'funsuite-heuristic:ripp-hunter';
    ran.raichu_details = { source_mode: 'fungal_ripp_hunter' };
    assert.deepStrictEqual([structureToolState(ran, 'ripp_hunter').kind, structureToolState(ran, 'ripp_hunter').reason], ['no_answer', RIPP_NO_CANDIDATE]);
    ran.raichu_details = { source_mode: 'none', error: 'cannot read the GenBank' };
    assert.deepStrictEqual([structureToolState(ran, 'ripp_hunter').kind, structureToolState(ran, 'ripp_hunter').reason], ['failed', 'cannot read the GenBank']);
  });
});

describe('a sample says, once per Chemical Structure tool, what it did over the clusters (T430)', () => {
  it('says BGC-MAP was skipped for the one cluster it was asked about and not asked for the eight whose route holds no structure', () => {
    const s = ssummaries('skipmap');
    assert.strictEqual(s.bgc_map.overall, 'skipped');
    assert.deepStrictEqual(s.bgc_map.groups.map((g) => [g.kind, g.bgcIds.length]), [['skipped', 1], ['withheld', 8]]);
    assert.strictEqual(s.bgc_map.groups[0].reasons[0].reason, 'skipped (--skip-bgc-map)');
    assert.strictEqual(s.raichu.overall, 'answered');
    assert.strictEqual(s.paras.overall, 'not_requested');
    assert.deepStrictEqual(notRequestedOptIns([]).length, 0);
  });

  it('keeps the failure first and folds the route reasons into one group per state', () => {
    const raichu = ssummaries('skipall').raichu;
    assert.strictEqual(raichu.overall, 'skipped');
    assert.deepStrictEqual(raichu.groups.map((g) => g.kind), ['skipped', 'withheld']);
    assert.strictEqual(raichu.groups[1].reasons.length, 3, 'the Partial, Class only and Needs review reasons, folded into one group');
    const failed = ssummaries('routefail').structure_routing;
    assert.deepStrictEqual([failed.overall, failed.counts.failed], ['failed', 9]);
    assert.strictEqual(failed.groups.length, 9, 'a failure keeps each of its reasons, and each cluster\'s routing warning names the cluster: nine groups');
  });

  it('lists a tool that applies to no cluster nowhere, and says the step has no results when no cluster has a record', () => {
    assert.strictEqual('ripp_hunter' in ssummaries('mapok'), false);
    assert.strictEqual('ripp_hunter' in ssummaries('routefail') && ssummaries('routefail').ripp_hunter.total > 0, false);
    const notrun = summarizeStep(structureScenarios.notrun.bgcs, 'chemical_structure');
    assert.deepStrictEqual(notrun.map((x) => x.tool), ['structure_routing', 'a_domain_calls', 'raichu', 'bgc_map']);
    assert.strictEqual(stepNotRun(notrun), true);
    assert.strictEqual(stepNotRun(summarizeStep(structureScenarios.older.bgcs, 'chemical_structure')), false);
  });

  it('groups the tools of a tab\'s list that share a state and a reason, and no others', () => {
    const rows = unansweredStates(chemicalStructureToolStates(sbgc('older', CLASS_ONLY_BGC).structure_prediction));
    const grouped = groupSameStates(rows);
    assert.strictEqual(grouped.length, 1);
    assert.deepStrictEqual(grouped[0].tools, ['a_domain_calls', 'raichu', 'bgc_map']);
    assert.strictEqual(grouped[0].label, 'A-domain substrate predictors, RAIChU (structure assembly), BGC-MAP (structure-to-BGC match)');
    assert.strictEqual(grouped[0].reason, 'The Class only route runs no structure engine.');
    // a different state or a different reason is a row of its own
    const mixed = unansweredStates(chemicalStructureToolStates(sbgc('skipall', ASSEMBLED).structure_prediction));
    assert.deepStrictEqual(groupSameStates(mixed).map((g) => g.tools), [['raichu'], ['bgc_map']]);
    assert.deepStrictEqual(groupSameStates(unansweredStates(chemicalStructureToolStates(sbgc('older', PARTIAL).structure_prediction))).map((g) => g.tools), [['raichu', 'bgc_map']]);
  });
});

describe('The Chemical Structure states can fail: mutated copies of utils/toolStates.ts disagree with them (T430)', () => {
  const utils = path.join(here, '..', 'utils');
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'funsuite-toolstates-cs-'));
  after(() => fs.rmSync(dir, { recursive: true, force: true }));
  // The module and every `./x.ts` it imports, transitively, as the T429 block above copies them (a fixed list missed the helpers T431's
  // BGC Mining section imports once the two cards were merged).
  const pending = ['toolStates.ts'];
  const copied = new Set();
  while (pending.length > 0) {
    const file = pending.pop();
    if (copied.has(file)) continue;
    copied.add(file);
    fs.copyFileSync(path.join(utils, file), path.join(dir, file));
    for (const m of fs.readFileSync(path.join(utils, file), 'utf-8').matchAll(/from '\.\/([\w-]+\.ts)'/g)) pending.push(m[1]);
  }
  for (const file of ['chemicalStructureProblems.ts', 'chemicalStructureRecord.ts', 'structureRoute.ts', 'bypassReason.ts', 'funbgcexRippCall.ts', 'substrateSelection.ts', 'firstDrawableCall.ts']) {
    fs.copyFileSync(path.join(utils, file), path.join(dir, file));
  }
  const source = fs.readFileSync(path.join(utils, 'toolStates.ts'), 'utf-8');
  let n = 0;
  const load = async (from, to) => {
    assert.ok(source.includes(from), `mutation anchor missing: ${from} (utils/toolStates.ts no longer has this shape)`);
    const file = path.join(dir, `mutant-${n++}.ts`);
    fs.writeFileSync(file, source.replace(from, to));
    return import(pathToFileURL(file).href);
  };
  const st = (m, scenario, id) => Object.fromEntries(m.chemicalStructureToolStates(sbgc(scenario, id).structure_prediction).map((x) => [x.tool, x]));
  // what the unmutated module answers, written down above; a mutant must disagree with at least one of these
  const checks = (m) => {
    try {
      return checksOf(m);
    } catch (error) {
      return [`threw: ${error.message}`]; // a function that throws on a record disagrees too
    }
  };
  const checksOf = (m) => {
    const wrong = [];
    if (st(m, 'older', ASSEMBLED).raichu.kind !== 'answered') wrong.push('a SMILES is an answer of RAIChU');
    if (!/^the structure route of BGC_008_NC_007199\.1 was not computed/.test(st(m, 'routefail', ASSEMBLED).structure_routing.reason ?? '')) wrong.push('the routing warning is the reason of a failed routing');
    const samePartial = structuredClone(sbgc('older', PARTIAL).structure_prediction);
    samePartial.metadata.withheld = { bgc_map: 'a different recorded reason' };
    if (m.groupSameStates(m.unansweredStates(m.chemicalStructureToolStates(samePartial))).length !== 2) wrong.push('the same state with another reason is another row');
    if (st(m, 'skipmap', ASSEMBLED).bgc_map.kind !== 'skipped') wrong.push('--skip-bgc-map is Skipped');
    if (st(m, 'mapnotready', ASSEMBLED).bgc_map.kind !== 'failed') wrong.push('a BGC-MAP that could not run is Failed');
    if (st(m, 'mapnotready', ASSEMBLED).bgc_map.reason !== sbgc('mapnotready', ASSEMBLED).structure_prediction.metadata.bgc_map_error) wrong.push('the failure is said verbatim');
    if (st(m, 'older', ASSEMBLED).bgc_map.reason !== null) wrong.push('a report without the key gives no reason');
    if (st(m, 'mapok', ASSEMBLED).bgc_map.kind !== 'answered') wrong.push('a score is an answer');
    if (st(m, 'older', CLASS_ONLY_BGC).raichu.reason !== 'The Class only route runs no structure engine.') wrong.push('a Class only route holds no engine');
    if (st(m, 'older', CLASS_ONLY_BGC).bgc_map.kind !== 'withheld') wrong.push('BGC-MAP is not asked on a route that holds no structure');
    if (st(m, 'older', PARTIAL).raichu.reason !== 'The Partial route holds no structure (building blocks only, no SMILES).') wrong.push('a Partial route builds no structure');
    if (st(m, 'older', PARTIAL).a_domain_calls.kind !== 'answered') wrong.push('the Partial calls are an answer');
    if (st(m, 'skipall', ASSEMBLED).raichu.kind !== 'skipped') wrong.push('--skip-raichu is Skipped');
    if (st(m, 'skipall', ASSEMBLED).bgc_map.kind !== 'no_input') wrong.push('BGC-MAP with no structure has no input');
    if (st(m, 'skipall', RIPP_BGC).ripp_hunter.kind !== 'skipped') wrong.push('--skip-ripp is Skipped');
    if (st(m, 'skipmap', RIPP_BGC).ripp_hunter.kind !== 'failed') wrong.push('a hunter with no region is Failed');
    if ('ripp_hunter' in st(m, 'older', CLASS_ONLY_BGC)) wrong.push('no hunter on a Class only cluster');
    if (st(m, 'routefail', ASSEMBLED).structure_routing.kind !== 'failed') wrong.push('a routing that failed is Failed');
    if ('ripp_hunter' in st(m, 'routefail', RIPP_BGC)) wrong.push('no hunter where no route was computed');
    if (st(m, 'older', PARTIAL).paras.kind !== 'not_requested') wrong.push('PARAS is Not requested');
    if (st(m, 'paras', PARTIAL).paras.kind !== 'answered') wrong.push('a PARAS call is an answer');
    if ('paras' in st(m, 'paras', CLASS_ONLY_BGC)) wrong.push('PARAS is not asked where no A domain was read');
    if (m.chemicalStructureToolStates(null).length !== 4) wrong.push('no record: four tools, all Not run');
    if (m.chemicalStructureToolStates(null).some((x) => x.kind !== 'not_run')) wrong.push('no record is Not run');
    const sum = m.summarizeStep(structureScenarios.skipmap.bgcs, 'chemical_structure');
    if (sum.some((x) => x.tool === 'ripp_hunter' && x.total !== 1)) wrong.push('the hunter is counted only where it applies');
    if (m.summarizeStep(structureScenarios.mapok.bgcs, 'chemical_structure').some((x) => x.tool === 'ripp_hunter')) wrong.push('a tool that applies to no cluster is not listed');
    const g = m.groupSameStates(m.unansweredStates(m.chemicalStructureToolStates(sbgc('older', CLASS_ONLY_BGC).structure_prediction)));
    if (g.length !== 1 || g[0].tools.length !== 3) wrong.push('the tools that share a reason are one row');
    const apart = m.groupSameStates(m.unansweredStates(m.chemicalStructureToolStates(sbgc('skipall', ASSEMBLED).structure_prediction)));
    if (apart.length !== 2) wrong.push('tools that differ are apart');
    return wrong;
  };

  it('is clean when unmutated', async () => {
    assert.deepStrictEqual(checks(await import(pathToFileURL(path.join(dir, 'toolStates.ts')).href)), []);
  });

  const MUTANTS = [
    ['a skipped BGC-MAP is a failure', "const miss = recordedMiss(tool, sp, 'bgc_map');\n      if (miss && miss.kind === 'skipped') return miss;", "const miss = recordedMiss(tool, sp, 'bgc_map');\n      if (miss && miss.kind === 'skipped') return state(tool, 'failed', miss.reason);"],
    ['a recorded failure is a skip', "return isSkippedReason(reason.message) ? state(tool, 'skipped', reason.message) : state(tool, 'failed', reason.message, reason.httpStatus);", "return state(tool, 'skipped', reason.message);"],
    ['a skip is a failure', "return isSkippedReason(reason.message) ? state(tool, 'skipped', reason.message) : state(tool, 'failed', reason.message, reason.httpStatus);", "return state(tool, 'failed', reason.message, reason.httpStatus);"],
    ['a BGC-MAP failure is not read', "return miss ?? state(tool, 'no_answer');", "return state(tool, 'no_answer');"],
    ['a score is no answer', "if (typeof sp.bgc_map_match_score === 'number' && Number.isFinite(sp.bgc_map_match_score)) return state(tool, 'answered');", ''],
    ['a record with no reason is given one', "return miss ?? state(tool, 'no_answer');", "return miss ?? state(tool, 'no_answer', 'BGC-MAP failed');"],
    ['a route that holds no structure is not read for BGC-MAP', "const why = engineReason(sp);\n      if (why !== null) return state(tool, 'withheld', why);\n      // A run told", "// A run told"],
    ['a Partial route builds a structure', "return noEngine ? noEngine.engines : partialRouteReason(sp);", "return noEngine ? noEngine.engines : null;"],
    ['the no-engine sentence is the route code', "return noEngine ? noEngine.engines : partialRouteReason(sp);", "return noEngine ? String(recordedRoute(sp)) : partialRouteReason(sp);"],
    ['RAIChU is answered without a SMILES', "if (hasSmiles(sp)) return state(tool, 'answered');\n      const why = engineReason(sp);", "const why = engineReason(sp);"],
    ['a skipped RAIChU is not read', "recordedMiss(tool, sp, 'raichu') ??", ''],
    ['BGC-MAP with no structure is a failure', "if (!hasSmiles(sp)) return state(tool, 'no_input');", "if (!hasSmiles(sp)) return state(tool, 'failed');"],
    ['the hunter is planned for any cluster', "if (routingFailed(sp) || !isRippRecord(sp)) return null;", 'if (false) return null;'],
    ['the hunter is planned where no route was computed', "if (routingFailed(sp) || !isRippRecord(sp)) return null;", 'if (!isRippRecord(sp)) return null;'],
    ['a skipped hunter is not read', "const miss = recordedMiss(tool, sp, 'ripp_hunter');\n      if (miss) return miss;", ''],
    ['PARAS is always requested', "if (sp.metadata?.paras_requested !== true) return state(tool, 'not_requested');", ''],
    ['PARAS is never requested', "if (sp.metadata?.paras_requested !== true) return state(tool, 'not_requested');", "return state(tool, 'not_requested');"],
    ['PARAS is asked where no A domain was read', "if (!(sp.a_domains ?? []).some((domain) => domain.domain_type === 'A')) return null;", ''],
    ['a PARAS call is not found', "if (parasCalled(sp)) return state(tool, 'answered');", ''],
    ['a failed routing is an answer', "if (route !== null) return state(tool, 'answered');", "return state(tool, 'answered');"],
    ['a failed routing has no reason', "return failure !== null ? state(tool, 'failed', failure) : state(tool, 'no_answer', ROUTE_NOT_RECORDED_NOTE);", "return state(tool, 'failed');"],
    ['no record applies the hunter', "return tool === 'ripp_hunter' || tool === 'paras' ? null : state(tool, 'not_run');", "return state(tool, 'not_run');"],
    ['no record is an answer', "return tool === 'ripp_hunter' || tool === 'paras' ? null : state(tool, 'not_run');", "return tool === 'ripp_hunter' || tool === 'paras' ? null : state(tool, 'answered');"],
    ['a tool that applies to no cluster is listed', "return states.length > 0 ? [summarizeTool(tool, states, ids)] : [];", 'return [summarizeTool(tool, states, ids)];'],
    ['every tool is counted for every cluster', "if (s === null) continue;", ''],
    ['tools that differ share a row', "g.kind === row.kind && g.reason === row.reason && g.httpStatus === row.httpStatus", 'g.kind === row.kind'],
    ['tools that agree are apart', "g.kind === row.kind && g.reason === row.reason && g.httpStatus === row.httpStatus", 'false'],
  ];
  for (const [name, from, to] of MUTANTS) {
    it(`fails when ${name}`, async () => {
      const mutant = await load(from, to);
      assert.ok(checks(mutant).length > 0, `no check noticed: ${name}`);
    });
  }
});
