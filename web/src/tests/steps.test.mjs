import { describe, it, after } from 'node:test';
import assert from 'node:assert';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

import * as steps from '../utils/steps.ts';

// T253 (decision 30, `docs/pipeline_five_steps.md` §1, §3.7, §3.8): `utils/steps.ts` is the one place the web spells a step
// number and a step's title. This file checks it three ways, as the T231 helper is checked against its Python twin:
//   1. against its sources of truth: `src/funsuite_bgc_np/pipeline_steps.py` (the step map: ids, numbers, titles, what each
//      waits for) and `server/job_manager.py` (the stage catalogue `GET /api/pipeline/tools` sends and the layout of a job), so
//      the badges and titles of the navigation, the tabs and the pages are the ones the progress page receives from the server;
//   2. against hand-written cases: the routes of the step pages, the server's stages read and refused, the one message for a job
//      written before the five-step layout, the columns of the stages that start together;
//   3. against mutants: every rule is changed in a copy of the module, and the battery must notice.

const here = path.dirname(fileURLToPath(import.meta.url));
const webDir = path.resolve(here, '..', '..');
const repoRoot = path.resolve(webDir, '..');
const read = (...parts) => fs.readFileSync(path.join(repoRoot, ...parts), 'utf-8');
const pythonSteps = read('src', 'funsuite_bgc_np', 'pipeline_steps.py');
const jobManager = read('src', 'funsuite_bgc_np', 'server', 'job_manager.py');

/**
 * The steps of `pipeline_steps`, parsed from the Python source: [{ id, kebab, number, title, after }]. Since T553 the web catalogue holds opt-in Gene Prediction,
 * Gene Prediction (T546, number 0) beside the five analysis steps, so it is compared with all of `STEPS`; `ANALYSIS_STEPS` (the steps numbered 1 or more)
 * is pinned below, and `steps.ts` exports it too.
 */
function pythonStepMap() {
  const constants = new Map([...pythonSteps.matchAll(/^([A-Z_]+) = "([a-z_]+)"$/gm)].map((m) => [m[1], m[2]]));
  const block = pythonSteps.slice(pythonSteps.indexOf('STEPS: tuple[PipelineStep, ...] = ('));
  const rows = [...block.matchAll(/PipelineStep\(\s*([A-Z_]+),\s*"([a-z-]+)",\s*(\d+),\s*"([^"]+)",\s*\(([^)]*)\)\s*\)/g)];
  assert.ok(rows.length > 0, 'pipeline_steps.py: STEPS is not in the expected shape');
  assert.ok(
    pythonSteps.includes('ANALYSIS_STEPS: tuple[PipelineStep, ...] = tuple(step for step in STEPS if step.number >= 1)'),
    'pipeline_steps.py: ANALYSIS_STEPS is no longer "the steps numbered 1 or more"; the web catalogue is compared with it',
  );
  return rows.map((m) => ({
    id: constants.get(m[1]),
    kebab: m[2],
    number: Number(m[3]),
    title: m[4],
    after: m[5].split(',').map((name) => name.trim()).filter(Boolean).map((name) => constants.get(name)),
  }));
}

/** Checks of a copy of the module (the real one, or a mutant): the list of what is wrong, empty when nothing is. */
function findings(mod) {
  const found = [];
  const python = pythonStepMap();
  const kebabOf = new Map(python.map((step) => [step.id, step.kebab]));
  // 1. the step map, entry for entry
  const web = mod.STEPS.map((step) => ({ id: step.id, order: step.order, title: step.title, after: [...step.after] }));
  const expected = python.map((step) => ({ id: step.kebab, order: step.number, title: step.title, after: step.after.map((id) => kebabOf.get(id)) }));
  try {
    assert.deepStrictEqual(web, expected);
  } catch {
    found.push(`STEPS differs from pipeline_steps.py: ${JSON.stringify(web)} vs ${JSON.stringify(expected)}`);
  }
  // the badge and the label: "Step <number>" (the one place a number is spelled), the title as recorded
  for (const step of python) {
    if (mod.stepBadge(step.kebab) !== `Step ${step.number}`) found.push(`the badge of ${step.kebab} is ${mod.stepBadge(step.kebab)}`);
    if (mod.stepTitle(step.kebab) !== step.title) found.push(`the title of ${step.kebab} is ${mod.stepTitle(step.kebab)}`);
    if (mod.stepLabel(step.kebab) !== `Step ${step.number}: ${step.title}`) found.push(`the label of ${step.kebab} is ${mod.stepLabel(step.kebab)}`);
  }
  try {
    mod.pipelineStep('step2');
    found.push('an unknown step id is accepted');
  } catch {
    /* refused, as it must be */
  }
  // 2. the routes of the step pages (§3.8): the kebab id, `#/dashboard` kept for BGC Mining, and BGC Annotate's own page (T351)
  const routes = Object.fromEntries(python.map((step) => [step.kebab, mod.STEP_ROUTES[step.kebab] ?? null]));
  const wantRoutes = {
    'gene-prediction': '#/gene-prediction',
    'bgc-mining': '#/bgc-mining',
    'bgc-annotate': '#/bgc-annotate',
    'chemical-structure': '#/chemical-structure',
    'chemical-classification': '#/chemical-classification',
    'bioactivity-properties': '#/bioactivity-properties',
  };
  if (JSON.stringify(routes) !== JSON.stringify(wantRoutes)) found.push(`the step routes are ${JSON.stringify(routes)}`);
  if (mod.stepOfRoute('#/dashboard') !== 'bgc-mining') found.push('#/dashboard is no longer the BGC Mining page');
  for (const old of ['#/step1', '#/step2', '#/step3', '#/step4', '#/structures', '#/classification', '#/bioactivity']) {
    if (mod.stepOfRoute(old) !== null) found.push(`the removed route ${old} still opens a step page`);
  }
  for (const [id, route] of Object.entries(wantRoutes)) if (route && mod.stepOfRoute(route) !== id) found.push(`${route} does not open ${id}`);
  // every step has an old address (T351, T553), read by the redirect; the view menu lists the views of a sample (utils/viewMenu.ts, T797)
  if (mod.STEP_ROUTES['gene-prediction'] !== '#/gene-prediction' || mod.stepOfRoute('#/gene-prediction') !== 'gene-prediction') found.push('Gene Prediction has no page at #/gene-prediction');
  for (const other of ['#/gene-prediction/', '#/step0', '#/gene-prediction?x=1']) {
    if (mod.stepOfRoute(other) !== null) found.push(`${other} opens a step page`);
  }
  // the five analysis steps are the steps numbered 1 or more, as ANALYSIS_STEPS of pipeline_steps.py: Gene Prediction is not one of them
  if (mod.ANALYSIS_STEPS.map((step) => step.id).join(',') !== 'bgc-mining,bgc-annotate,chemical-structure,chemical-classification,bioactivity-properties') found.push('ANALYSIS_STEPS is not the five steps numbered 1 to 5');
  if (mod.STEP_ROUTES['bgc-annotate'] !== '#/bgc-annotate' || mod.stepOfRoute('#/bgc-annotate') !== 'bgc-annotate') found.push('BGC Annotate has no page at #/bgc-annotate');
  // the BGC page's tab address is not a step page: `?tab=annotate` and the bare BGC route open no step
  for (const other of ['#/bgc-annotate?tab=annotate', '#/bgcs/BGC_001?tab=annotate', '#/bgc-annotate/', '#/bgc-annotate ']) {
    if (mod.stepOfRoute(other) !== null) found.push(`${other} opens a step page`);
  }
  // the server's stages: opt-in Gene Prediction and the five, with their badges and titles, are read as sent (BGC Mining waits for Gene Prediction there, and only Gene Prediction
  // is `optIn`); any other shape is refused
  const sent = python.map((step) => ({
    id: step.kebab,
    order: step.number,
    badge: `Step ${step.number}`,
    title: step.title,
    after: step.id === 'bgc_mining' ? ['gene-prediction'] : step.after.map((id) => kebabOf.get(id)),
    alsoRuns: step.id === 'chemical_classification' ? ['MIBiG-hit class', 'FunSuite rule class'] : [],
    optIn: step.id === 'gene_prediction',
  }));
  try {
    assert.deepStrictEqual(mod.readStages(sent), sent);
  } catch {
    found.push('readStages does not keep the server\'s stages as sent');
  }
  // a server that predates T553 sends no `optIn`: every stage is then one a job runs
  const older = sent.map(({ optIn, ...rest }) => rest);
  try {
    assert.deepStrictEqual(mod.readStages(older), older.map((stage) => ({ ...stage, optIn: false })));
  } catch {
    found.push('readStages does not read a stage with no optIn as not opt-in');
  }
  for (const [what, bad] of [
    ['an opt-in flag that is no boolean', [{ ...sent[0], optIn: 'yes' }]],
    ['an old numbered stage', [{ step: 2, title: 'Chemical Structure Prediction', badge: 'Step 2', alsoRuns: [] }]],
    ['an unknown id', [{ ...sent[0], id: 'chemical-structures' }]],
    ['a stage without its after list', [{ ...sent[0], after: undefined }]],
    ['an after list that names no step', [{ ...sent[2], after: ['structure'] }]],
    ['no list', { stages: sent }],
  ]) {
    try {
      mod.readStages(bad);
      found.push(`readStages accepts ${what}`);
    } catch {
      /* refused */
    }
  }
  // the layout of a job record: 5 is the five-step layout, anything else (absent, 4) predates it; no record is not a record
  if (mod.PIPELINE_LAYOUT !== 5) found.push(`PIPELINE_LAYOUT is ${mod.PIPELINE_LAYOUT}`);
  const layout = [mod.predatesFiveSteps({ pipeline_layout: 5 }), mod.predatesFiveSteps({}), mod.predatesFiveSteps({ pipeline_layout: 4 }), mod.predatesFiveSteps(null)];
  if (JSON.stringify(layout) !== JSON.stringify([false, true, true, false])) found.push(`predatesFiveSteps reads ${JSON.stringify(layout)}`);
  if (mod.PREDATES_FIVE_STEPS !== 'This job predates the five-step layout; re-run the pipeline on this sample.') found.push('the predates message changed');
  // the columns: a stage stands one column after the latest stage it starts after; the two that start together share one
  const columns = mod.stageColumns(sent).map((column) => column.map((stage) => stage.id));
  const wantColumns = [['gene-prediction'], ['bgc-mining'], ['bgc-annotate', 'chemical-structure'], ['chemical-classification'], ['bioactivity-properties']];
  if (JSON.stringify(columns) !== JSON.stringify(wantColumns)) found.push(`the stage columns are ${JSON.stringify(columns)}`);
  const chain = mod.stageColumns([{ id: 'c', after: ['b'] }, { id: 'a', after: [] }, { id: 'b', after: ['a'] }]).map((column) => column.map((s) => s.id));
  if (JSON.stringify(chain) !== JSON.stringify([['a'], ['b'], ['c']])) found.push(`a stage listed before the one it waits for is placed at ${JSON.stringify(chain)}`);
  try {
    mod.stageColumns([{ id: 'a', after: ['b'] }, { id: 'b', after: ['a'] }]);
    found.push('a cycle of stages is accepted');
  } catch {
    /* refused */
  }
  return found;
}

describe('The five steps in the web: one catalogue, the same as the Python step map and the server\'s stages (T253)', () => {
  it('holds on the real module: steps, badges, titles, routes, the server\'s stages, the layout and the columns', () => {
    assert.deepStrictEqual(findings(steps), []);
  });

  it('sends the same stages from the server: job_manager builds them from pipeline_steps.STEPS, with the badge of step_badge', () => {
    // The catalogue is built from the step map, never a list of its own, and the badge's words are the web's. BGC Mining waits for Gene Prediction in it (the
    // page drops the edge for a job that did not request the step), and only the opt-in stage says so.
    assert.match(jobManager, /^PIPELINE_STAGES: list\[dict\[str, Any\]\] = \[\n\s+\{\n\s+"id": step\.kebab,\n\s+"order": step\.number,\n\s+"badge": step_badge\(step\.id\),\n\s+"title": step\.title,\n\s+"after": \[stage_of\(prior\) for prior in _WEB_AFTER\.get\(step\.id, step\.after\)\],/m);
    assert.match(jobManager, /"optIn": step\.kebab in OPT_IN_STAGES,/);
    assert.match(jobManager, /_WEB_AFTER: dict\[str, tuple\[str, \.\.\.\]\] = \{BGC_MINING: \(GENE_PREDICTION,\)\}/);
    // all the steps: opt-in Gene Prediction (T546) has a web stage since T553
    assert.match(jobManager, /\n {4}for step in STEPS\n\]/);
    assert.match(pythonSteps, /def step_badge\(step_id: str\) -> str:[\s\S]{0,300}return f"Step \{pipeline_step\(step_id\)\.number\}"/);
    // The layout is the web's: every job and the catalogue carry it.
    assert.match(jobManager, /^PIPELINE_LAYOUT = 5$/m);
    assert.match(jobManager, /"pipeline_layout": PIPELINE_LAYOUT,\n\s+"tools":/);
    assert.match(jobManager, /"pipeline_layout": self\.pipeline_layout,/);
    // A card names its stage by id and carries no title of its own.
    assert.doesNotMatch(jobManager, /stageName|"step": \d/);
  });

  it('names the steps by function: no route, label or badge of the old numbering is left in the pages', () => {
    const app = fs.readFileSync(path.join(webDir, 'src', 'App.tsx'), 'utf-8');
    const navbar = fs.readFileSync(path.join(webDir, 'src', 'components', 'layout', 'Navbar.tsx'), 'utf-8');
    assert.doesNotMatch(app, /#\/step\d|#\/structures|#\/classification'|#\/bioactivity'/);
    // T795: the old routes of the step pages are read by `utils/steps.ts` (`stepOfRoute`) for `utils/sampleViews.ts`'s redirect alone; App draws a step's page by the view the address names
    assert.doesNotMatch(app, /stepOfRoute|STEP_ROUTES|stepRoute\(/);
    // T808: the whole-sample step pages are retired, a step's old address goes to the view that holds what it held (`utils/sampleViews.ts`), and a view of the whole sample has one page
    assert.doesNotMatch(app, /BgcAnnotatePage|DiscoveryPage|(?<![A-Za-z])DashboardPage|case 'bgc-annotate'|case 'chemical-structure'|case 'chemical-classification'|case 'bioactivity-properties'/);
    assert.match(app, /case 'clusters':\s*return <ExplorerPage navigate=\{navigate\} headingId=\{PLACE_HEADING_ID\} \/>;/);
    assert.match(app, /case 'gene-prediction':\s*return <GenePredictionPage navigate=\{navigate\} \/>;/);
    // T553, T797: opt-in Gene Prediction has a view only for a dataset that records it, and the steps' views are the view menu's, from the catalogue (utils/viewMenu.ts); the header lists no step of its own
    assert.doesNotMatch(navbar, /stepsWithPages|wholeSampleViewOfStep|dashboardItems/);
    assert.match(navbar, /import \{ currentItemIndex, viewMenuItems, viewMenuLabel \} from '..\/..\/utils\/viewMenu';/);
    assert.doesNotMatch(navbar, /id: 'step\d'/);
  });
});

describe('The battery can fail: mutated copies of utils/steps.ts disagree with it (T253)', () => {
  const source = fs.readFileSync(path.join(here, '..', 'utils', 'steps.ts'), 'utf-8');
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'funsuite-steps-'));
  after(() => fs.rmSync(dir, { recursive: true, force: true }));
  let n = 0;
  const load = async (from, to) => {
    assert.ok(source.includes(from), `mutation anchor missing: ${from} (utils/steps.ts no longer has this shape)`);
    const file = path.join(dir, `mutant-${n++}.ts`);
    fs.writeFileSync(file, source.replace(from, to));
    return import(pathToFileURL(file).href);
  };
  const MUTANTS = [
    ['a title drifts from the Python map', "title: 'Chemical Structure', after: [BGC_MINING]", "title: 'Chemical Structures', after: [BGC_MINING]"],
    ['two steps swap their numbers', "{ id: BGC_ANNOTATE, order: 2,", "{ id: BGC_ANNOTATE, order: 3,"],
    ['Chemical Structure waits for BGC Annotate', "{ id: CHEMICAL_STRUCTURE, order: 3, title: 'Chemical Structure', after: [BGC_MINING] }", "{ id: CHEMICAL_STRUCTURE, order: 3, title: 'Chemical Structure', after: [BGC_ANNOTATE] }"],
    ['BGC Annotate is left out', "  { id: BGC_ANNOTATE, order: 2, title: 'BGC Annotate', after: [BGC_MINING] },\n", ''],
    ['the badge says the position of five', 'return `Step ${pipelineStep(id).order}`;', 'return `Step ${pipelineStep(id).order}/5`;'],
    ['the label drops the badge', 'return `${stepBadge(id)}: ${stepTitle(id)}`;', 'return stepTitle(id);'],
    ['an unknown id is an empty badge', "if (!step) throw new Error(", "if (!step) return { id, order: 0, title: '', after: [] } as PipelineStep;\n  if (!step) throw new Error("],
    ['the old route stays', "const ROUTE_ALIASES: Readonly<Record<string, StepId>> = { '#/dashboard': BGC_MINING };", "const ROUTE_ALIASES: Readonly<Record<string, StepId>> = { '#/dashboard': BGC_MINING, '#/step2': CHEMICAL_STRUCTURE };"],
    ['BGC Annotate loses its page', "  [BGC_ANNOTATE]: '#/bgc-annotate',\n", ''],
    ['Gene Prediction is left out of the steps', "  { id: GENE_PREDICTION, order: 0, title: 'Gene Prediction', after: [] },\n", ''],
    ['Gene Prediction gets the number 1', "{ id: GENE_PREDICTION, order: 0,", "{ id: GENE_PREDICTION, order: 1,"],
    ['Gene Prediction loses its page', "  [GENE_PREDICTION]: '#/gene-prediction',\n", ''],
    ['Gene Prediction shares the BGC Mining address', "[GENE_PREDICTION]: '#/gene-prediction',", "[GENE_PREDICTION]: '#/bgc-mining',"],
    ['a stage is opt-in whatever the server says', "optIn: stage.optIn === true,", "optIn: true,"],
    ['an opt-in flag that is no boolean is read', "(stage.optIn !== undefined && typeof stage.optIn !== 'boolean')", "false"],
    ['the analysis steps include Gene Prediction', "STEPS.filter((step) => step.order >= 1)", "STEPS.filter((step) => step.order >= 0)"],
    ['BGC Annotate gets another address', "[BGC_ANNOTATE]: '#/bgc-annotate',", "[BGC_ANNOTATE]: '#/bgc-annotate/',"],
    ['BGC Annotate shares the Chemical Structure address', "[BGC_ANNOTATE]: '#/bgc-annotate',", "[BGC_ANNOTATE]: '#/chemical-structure',"],
    ['the dashboard alias opens BGC Annotate', "{ '#/dashboard': BGC_MINING }", "{ '#/dashboard': BGC_MINING, '#/bgc-annotate?tab=annotate': BGC_ANNOTATE }"],
    ['#/dashboard is dropped', "const ROUTE_ALIASES: Readonly<Record<string, StepId>> = { '#/dashboard': BGC_MINING };", "const ROUTE_ALIASES: Readonly<Record<string, StepId>> = {};"],
    ['the layout is 4', 'export const PIPELINE_LAYOUT = 5;', 'export const PIPELINE_LAYOUT = 4;'],
    ['a record without a layout is read', 'return !!record && record.pipeline_layout !== PIPELINE_LAYOUT;', 'return !!record && record.pipeline_layout !== undefined && record.pipeline_layout !== PIPELINE_LAYOUT;'],
    ['no record predates the layout', 'return !!record && record.pipeline_layout !== PIPELINE_LAYOUT;', 'return !record || record.pipeline_layout !== PIPELINE_LAYOUT;'],
    ['an unknown stage id is read', '      !isStepId(stage.id) ||\n', ''],
    ['an after list that names no step is read', '      !stage.after.every(isStepId) ||\n', ''],
    ['a stage list that is no list is read', "if (!Array.isArray(value)) throw new Error(\"The server's list of stages is not a list.\");", 'if (!Array.isArray(value)) return [];'],
    ['every stage is one column', 'if (before) value = Math.max(value, depthOf(before, seen) + 1);', 'if (before) value = 0;'],
    ['a cycle loops for ever', "if (seen.has(stage.id)) throw new Error(`the stages wait for each other in a cycle through ${stage.id}`);", 'if (seen.has(stage.id)) return 0;'],
  ];
  for (const [name, from, to] of MUTANTS) {
    it(`notices: ${name}`, async () => {
      const mod = await load(from, to);
      let found;
      try {
        found = findings(mod);
      } catch (error) {
        found = [`the checks stopped: ${error.message}`];
      }
      assert.ok(found.length > 0, `the mutant "${name}" passed every check`);
    });
  }
});
