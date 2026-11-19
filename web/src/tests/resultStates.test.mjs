// T429 (decision 52): a result component is never drawn empty, and a tool that gave nothing is named with its state and the reason the
// producer recorded. This is the first test of the frontend that RENDERS the real components: they are loaded through Vite's own pipeline
// (`ssrLoadModule`, the declared dev dependency; nothing is added), rendered to HTML with `react-dom/server`, and the HTML is read for
// what a person would see. The records are the real ones of `toolStates.scenarios.json` (see `toolStates.test.mjs`). The one thing
// stood in for is the BgcDataContext (the page reads the open dataset from it; the fetching provider does not run on a server).
import { after, before, describe, it } from 'node:test';
import assert from 'node:assert';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

import { createServer } from 'vite';
import { BGC_MAP_TRAINING_CAVEAT } from '../utils/bgcMapCaveat.ts';
import { ANNOTATE_STATES_NOT_RECORDED_VIEW, secretionRecord } from '../utils/annotationRecord.ts';
import { coreEvidence } from '../utils/structureRoute.ts';
import { emptyComponents, fullText, parseHtml } from './htmlReader.mjs';
import React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';

const here = path.dirname(fileURLToPath(import.meta.url));
const webRoot = path.resolve(here, '..', '..');
const scenarios = JSON.parse(fs.readFileSync(path.join(here, 'toolStates.scenarios.json'), 'utf-8'));
const GLIOTOXIN_LIKE = 'BGC_008_NC_007199.1';
const CLASS_ONLY = 'BGC_001_NC_007199.1';

// ------------------------------------------------------------------------------------------------------------------------------
// The real components, loaded through Vite
// ------------------------------------------------------------------------------------------------------------------------------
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

const contextOf = (scenario) => ({
  report: { sample_id: scenarios[scenario].sample_id, organism: 'Aspergillus fumigatus Af293', taxonomy: [], bgcs: scenarios[scenario].bgcs, tools_detected: [] },
  availableSamples: [],
  isLoading: false,
  setSelectedBgcId: () => {},
  loadSampleById: () => {},
});
const bgcOf = (scenario, id) => scenarios[scenario].bgcs.find((b) => b.consolidated_id === id);

describe('a result component with nothing to show is not drawn at all (T429)', () => {
  const NONE = {
    'components/classification/CompoundClassesTable.tsx': ['CompoundClassesTable', { view: null }],
    'components/classification/ClassificationFacts.tsx': ['ClassificationFacts', { classification: null }],
    'components/classification/ChamoisClassesCard.tsx': ['ChamoisClassesCard', { classification: null }],
    'components/bioactivity/BioactivityRadar.tsx': ['BioactivityRadar', { bioactivity: null, bgcId: 'B' }],
    'components/bioactivity/CompoundPropertiesTable.tsx': ['CompoundPropertiesTable', { view: null, bgcId: 'B' }],
    'components/bioactivity/MechanismTargetChips.tsx': ['MechanismTargetChips', { bioactivity: null }],
    'components/bioactivity/DeepPkProfileCard.tsx': ['DeepPkProfileCard', { view: null }],
  };
  for (const [file, [name, props]] of Object.entries(NONE)) {
    it(`${name} draws nothing for a cluster with no record`, async () => {
      assert.strictEqual(await render(file, name, props, null), '');
    });
  }

  it('draws nothing for the records of a cluster whose tools gave it nothing (the class-only route, ClassyFire down)', async () => {
    const b = bgcOf('cfdown', CLASS_ONLY);
    const cc = b.chemical_classification;
    const bp = b.bioactivity_properties;
    const { classificationTableView } = await load('utils/curatedClassification.ts');
    const { profileTableView } = await load('utils/curatedProfile.ts');
    for (const [file, name, props] of [
      ['components/classification/CompoundClassesTable.tsx', 'CompoundClassesTable', { view: classificationTableView(cc) }],
      ['components/classification/ChamoisClassesCard.tsx', 'ChamoisClassesCard', { classification: cc }],
      ['components/bioactivity/BioactivityRadar.tsx', 'BioactivityRadar', { bioactivity: bp, bgcId: b.consolidated_id }],
      ['components/bioactivity/CompoundPropertiesTable.tsx', 'CompoundPropertiesTable', { view: profileTableView(bp), bgcId: b.consolidated_id }],
      ['components/bioactivity/MechanismTargetChips.tsx', 'MechanismTargetChips', { bioactivity: bp }],
      ['components/bioactivity/DeepPkProfileCard.tsx', 'DeepPkProfileCard', { view: profileTableView(bp) }],
    ]) {
      assert.strictEqual(await render(file, name, props, null), '', `${name} must draw nothing for ${b.consolidated_id}`);
    }
  });

  it('draws the sample-level charts only when some cluster has a value', async () => {
    const empty = contextOf('cfdown');
    assert.strictEqual(await render('components/discovery/GenomeBioactivityRadar.tsx', 'GenomeBioactivityRadar', { bgcs: scenarios.cfdown.bgcs }, empty), '');
    assert.strictEqual(await render('components/discovery/ChemicalSpaceScatter.tsx', 'ChemicalSpaceScatter', { bgcs: scenarios.skipall.bgcs.map((b) => ({ ...b, bioactivity_properties: { ...b.bioactivity_properties, qed: null } })), onInspectBgc: () => {} }, empty), '');
  });
});

describe('the Chemical Classification and Bioactivity & Properties tabs name every tool that gave a cluster nothing (T429)', () => {
  const tab = (step) => (step === 'classification' ? ['components/classification/ClassificationTab.tsx', 'ClassificationTab'] : ['components/bioactivity/BioactivityTab.tsx', 'BioactivityTab']);
  const renderTab = (step, scenario, id) => render(...tab(step), { bgc: bgcOf(scenario, id) }, null);

  it('lists ClassyFire as Failed with the recorded HTTP 500 message, beside NP-Classifier\'s answer', async () => {
    const html = await renderTab('classification', 'cfdown', GLIOTOXIN_LIKE);
    const text = fullText(parseHtml(html));
    assert.match(html, /data-tool="classyfire" data-state="failed"/);
    assert.match(text, /ClassyFire\s+Failed/);
    const recorded = bgcOf('cfdown', GLIOTOXIN_LIKE).chemical_classification.metadata.classyfire_error;
    assert.ok(text.includes(recorded), 'the producer\'s own message, verbatim');
    assert.match(text, /\(HTTP 500\)/);
    assert.match(text, /Amino acids and Peptides \/ Oligopeptides \/ Cyclic peptides/, 'the answered service keeps its column');
    assert.doesNotMatch(html, /BGC-?MAC/i, 'BGC-MAC is retired from the web (decision 55): its reason, recorded in this dataset, is not shown');
    assert.deepStrictEqual(emptyComponents(html), []);
  });

  it('draws only the answer when every tool answered, and says nothing of the opt-in tool (T629)', async () => {
    const html = await renderTab('classification', 'cfok', GLIOTOXIN_LIKE);
    const text = fullText(parseHtml(html));
    assert.match(text, /Organic acids and derivatives \/ Carboxylic acids and derivatives/);
    assert.match(html, /data-testid="compound-classes"/);
    assert.doesNotMatch(html, /data-tool="classyfire"/, 'an answered tool is not listed as missing');
    assert.doesNotMatch(text, /Not requested|opt-in|CHAMOIS/);
    assert.doesNotMatch(html, /data-testid="tool-states-list"/);
    assert.deepStrictEqual(emptyComponents(html), []);
  });

  it('says one line of a class-only cluster whose two compound tools were not asked, and lists no tool that was not asked (T629)', async () => {
    const html = await renderTab('classification', 'cfdown', CLASS_ONLY);
    const text = fullText(parseHtml(html));
    assert.doesNotMatch(text, /Not asked|NP-Classifier|ClassyFire/);
    assert.ok(!text.includes(bgcOf('cfdown', CLASS_ONLY).chemical_classification.metadata.withheld.classyfire), 'the route\'s reason is not said');
    // T770: the cluster's own class is data and is drawn once; nothing else is
    assert.strictEqual(text.trim(), 'Rule-based class Terpene');
    assert.doesNotMatch(html, /data-testid="tool-states-list"|data-testid="compound-classes"|classification-nothing/, 'no box and no table for a tool that gave nothing');
    assert.deepStrictEqual(emptyComponents(html), []);
  });

  it('shows nothing of BGC-MAC for a dataset that carries its values, its failures or its skip (decision 55, T455)', async () => {
    // three REAL datasets written by runs that ran BGC-MAC: 6 of 9 clusters scored (`mac`), every one failed (`cfdown_macfail`), every one skipped
    // (`skipall`). The records load unchanged and the tab says nothing about BGC-MAC: no card, no state row, no word.
    for (const scenario of ['mac', 'cfdown_macfail', 'skipall']) {
      const scored = scenarios[scenario].bgcs.filter((b) => b.chemical_classification?.bgc_mac_prediction || 'bgc_mac_error' in (b.chemical_classification?.metadata ?? {}));
      assert.ok(scored.length > 0, `${scenario} carries BGC-MAC values or reasons`);
      for (const b of scenarios[scenario].bgcs) {
        const html = await renderTab('classification', scenario, b.consolidated_id);
        assert.doesNotMatch(html, /BGC-?MAC/i, `${scenario} ${b.consolidated_id}`);
        assert.deepStrictEqual(emptyComponents(html), [], `${scenario} ${b.consolidated_id}`);
      }
    }
  });

  it('says one line of a cluster with no structure, lists no skipped ADMET-AI, no unwired score and no opt-in tool, and keeps what answered (T629)', async () => {
    const none = fullText(parseHtml(await renderTab('bioactivity', 'cfdown', CLASS_ONLY)));
    assert.strictEqual(none.trim(), 'No Bioactivity & Properties result for this cluster.');
    assert.doesNotMatch(none, /Not asked|Not computed|Not requested|opt-in|Deep-PK/);
    const skipped = await renderTab('bioactivity', 'skipall', GLIOTOXIN_LIKE);
    assert.doesNotMatch(fullText(parseHtml(skipped)), /Skipped|skipped \(--skip-admet-ai/);
    assert.match(skipped, /data-testid="compound-properties"/);
    assert.match(skipped, /MW \(Da\)/, 'PIKAChU\'s mass still has its column');
    assert.doesNotMatch(skipped, /QED|Lipinski|LogP|TPSA/, 'no column for what ADMET-AI did not compute');
    for (const html of [skipped, await renderTab('bioactivity', 'cfdown', CLASS_ONLY), await renderTab('bioactivity', 'cfdown', GLIOTOXIN_LIKE)]) {
      assert.deepStrictEqual(emptyComponents(html), []);
    }
  });

  it('says one line of a cluster with no record of the step, and draws no card and no tool (T629)', async () => {
    for (const [step, line] of [['classification', 'No Chemical Classification result for this cluster.'], ['bioactivity', 'No Bioactivity & Properties result for this cluster.']]) {
      const html = await renderTab(step, 'notrun', GLIOTOXIN_LIKE);
      const text = fullText(parseHtml(html));
      assert.strictEqual(text.trim(), line, step);
      assert.doesNotMatch(text, /Not run|The step wrote no record/, step);
      assert.deepStrictEqual(emptyComponents(html), [], step);
    }
  });
});

describe('a BGC antiSMASH did not predict is Skipped for CHAMOIS, never Failed (T631)', () => {
  // The producer's own text, read from its source. The dataset is the REAL `cfok` one with the record fields the producer writes for a
  // run that asked for CHAMOIS and found no antiSMASH region (`chamois_requested` true, `chamois_error` the skip, no block).
  const python = fs.readFileSync(path.join(here, '..', '..', '..', 'src', 'funsuite_bgc_np', 'chemical_classification.py'), 'utf-8');
  const reason = python.match(/^CHAMOIS_NO_ANTISMASH_REGION_REASON = "([^"]+)"$/m)[1];
  const skippedScenario = () => {
    const bgcs = JSON.parse(JSON.stringify(scenarios.cfok.bgcs));
    for (const b of bgcs) {
      b.chemical_classification.chamois = null;
      b.chemical_classification.metadata.chamois_requested = true;
      b.chemical_classification.metadata.chamois_error = reason;
    }
    return bgcs;
  };

  it('says nothing of a CHAMOIS that was skipped on the tab of a cluster (T629: a skip is no failure, so it has no line), and draws no CHAMOIS card or failure', async () => {
    for (const id of [CLASS_ONLY, GLIOTOXIN_LIKE]) {
      const [b] = skippedScenario().filter((x) => x.consolidated_id === id);
      const html = await render('components/classification/ClassificationTab.tsx', 'ClassificationTab', { bgc: b }, null);
      const text = fullText(parseHtml(html));
      assert.doesNotMatch(html, /data-tool="chamois"/, id);
      assert.doesNotMatch(text, /CHAMOIS|Skipped/, id);
      assert.ok(!text.includes(reason), `${id}: the skip's reason is not said on the tab`);
      assert.deepStrictEqual(emptyComponents(html), [], id);
    }
    const [answered] = skippedScenario().filter((x) => x.consolidated_id === GLIOTOXIN_LIKE);
    assert.match(fullText(parseHtml(await render('components/classification/ClassificationTab.tsx', 'ClassificationTab', { bgc: answered }, null))), /Carboxylic acids and derivatives/, 'what answered is still drawn');
  });

  it('says nothing of a skipped CHAMOIS on the page either: a skip is no failure (T630, board decision 73)', async () => {
    const bgcs = skippedScenario();
    const context = { ...contextOf('cfok'), report: { ...contextOf('cfok').report, bgcs } };
    const html = await render('pages/DiscoveryPage.tsx', 'DiscoveryPage', { navigate: () => {}, stageFocus: 'chemical-classification' }, context);
    const text = fullText(parseHtml(html));
    assert.doesNotMatch(text, /CHAMOIS/);
    assert.ok(!text.includes(reason), 'the skip\'s reason is not said');
    assert.doesNotMatch(html, /data-tool="chamois"/);
    assert.deepStrictEqual(emptyComponents(html), []);
  });
});

describe('the Chemical Classification and Bioactivity & Properties pages say each tool\'s state once, and draw no empty component (T429)', () => {
  const page = (scenario, focus) => render('pages/DiscoveryPage.tsx', 'DiscoveryPage', { navigate: () => {}, stageFocus: focus }, contextOf(scenario));
  const CC = 'chemical-classification';
  const BIO = 'bioactivity-properties';

  it('names the failed ClassyFire once at page level with its reason', async () => {
    const html = await page('cfdown', CC);
    const text = fullText(parseHtml(html));
    assert.strictEqual((html.match(/data-testid="tool-states-panel"/g) || []).length, 1);
    assert.match(text, /ClassyFire\s+Failed/);
    assert.ok(text.includes(bgcOf('cfdown', GLIOTOXIN_LIKE).chemical_classification.metadata.classyfire_error));
    assert.doesNotMatch(html, /BGC-?MAC/i, 'BGC-MAC is retired from the web (decision 55)');
    assert.doesNotMatch(text, /Not requested|CHAMOIS/, 'the opt-in tool the run left out is not said (T630)');
    assert.strictEqual((text.match(/GUSRNCDVNLCVEM-CENBSLRLSA-N/g) || []).length, 2, 'the long message is said once (it names its InChIKey twice), not in every row');
    assert.deepStrictEqual(emptyComponents(html), []);
  });

  it('draws no BGC Annotate column in the Chemical Classification and Bioactivity & Properties tables, whatever the clusters hold (T772b, the user\'s requests of 2026-11-08)', async () => {
    // the REAL summary of a cluster of the Af293 tree (annotateStates.scenarios.json); the dataset `cfok` carries no BGC Annotate record, so its clusters have none
    const summary = JSON.parse(fs.readFileSync(path.join(here, 'annotateStates.scenarios.json'), 'utf-8')).normal.bgcs[0].annotation;
    for (const focus of [CC, BIO]) {
      const none = await page('cfok', focus);
      assert.match(none, /<table/, `${focus}: the table is drawn`);
      assert.doesNotMatch(none, /BGC Annotate</, focus);
      assert.deepStrictEqual(emptyComponents(none), [], focus);
      // DERIVED: the same dataset with a summary on each cluster: still no column and no cell (the BGC Explorer and the dashboard's top hits keep theirs)
      const context = contextOf('cfok');
      context.report.bgcs = context.report.bgcs.map((b) => ({ ...b, annotation: summary }));
      const withSummary = await render('pages/DiscoveryPage.tsx', 'DiscoveryPage', { navigate: () => {}, stageFocus: focus }, context);
      assert.doesNotMatch(withSummary, /<th scope="col"[^>]*>BGC Annotate<\/th>/, `${focus}: no column header`);
      assert.doesNotMatch(withSummary, /data-testid="bgc-annotate-cell"/, `${focus}: no cell`);
      const head = withSummary.slice(withSummary.indexOf('<thead>'), withSummary.indexOf('</thead>'));
      assert.ok(/<th scope="col" class="py-2\.5 px-3 text-right">Action/.test(head), `${focus}: the table still ends with its Action column`);
    }
  });

  it('draws no BGC-MAC chart, column, state row or word for a dataset where BGC-MAC scored some clusters (decision 55, T455)', async () => {
    for (const scenario of ['mac', 'cfdown_macfail', 'skipall']) {
      for (const focus of [CC, BIO, 'all']) {
        const html = await page(scenario, focus);
        assert.doesNotMatch(html, /BGC-?MAC/i, `${scenario} ${focus}`);
        assert.doesNotMatch(html, /tool-state-chemical-classification-bgc-mac|data-tool="bgc_mac"/, `${scenario} ${focus}`);
        assert.deepStrictEqual(emptyComponents(html), [], `${scenario} ${focus}`);
      }
    }
  });

  it('says nothing of tools that were skipped, even when the run skipped them all (T630: a skip is no failure)', async () => {
    const text = fullText(parseHtml(await page('skipall', CC)));
    for (const tool of ['NP-Classifier', 'ClassyFire']) assert.doesNotMatch(text, new RegExp(`${tool}\\s+Skipped`), tool);
    assert.doesNotMatch(text, /skipped \(/, 'no recorded skip reason is said');
    const bio = fullText(parseHtml(await page('skipall', BIO)));
    assert.doesNotMatch(bio, /ADMET-AI\s+Skipped|skipped \(/);
    assert.deepStrictEqual(emptyComponents(await page('skipall', CC)), []);
  });

  it('says in one line that no cluster has a record when the records are absent, and draws no table of dashes', async () => {
    for (const focus of [CC, BIO]) {
      const html = await page('notrun', focus);
      assert.match(fullText(parseHtml(html)), /(Chemical Classification|Bioactivity & Properties): no cluster of this sample has a record\./);
      assert.doesNotMatch(fullText(parseHtml(html)), /has no results for this sample|has not run on this sample, or it did not finish/);
      assert.doesNotMatch(html, /<table/);
      assert.deepStrictEqual(emptyComponents(html), [], focus);
    }
  });

  it('draws the Bioactivity & Properties page from the scenarios without an empty plot, radar, column or cell of dashes', async () => {
    for (const scenario of ['cfok', 'cfdown', 'skipall', 'cfdown_macfail', 'mac']) {
      const html = await page(scenario, BIO);
      assert.deepStrictEqual(emptyComponents(html), [], scenario);
      assert.doesNotMatch(html, /Top Predicted Bioactivity/, `${scenario}: no column nobody can fill`);
      assert.doesNotMatch(html, /Genome Therapeutic Profile/, `${scenario}: no radar of scores that are not computed`);
    }
    // T630 (board decision 73): the tools that answered, and a predictor that is not computed, are not listed
    const text = fullText(parseHtml(await page('cfok', BIO)));
    assert.doesNotMatch(text, /PIKAChU \(molecular weight\)\s+Answered|Bioactivity propensity scores and predicted targets\s+Not computed|no bioactivity predictor is wired/);
  });

  it('draws every page and tab of every scenario with no empty component', async () => {
    for (const scenario of Object.keys(scenarios)) {
      for (const focus of [CC, BIO]) assert.deepStrictEqual(emptyComponents(await page(scenario, focus)), [], `${scenario} ${focus}`);
      if (scenario === 'notrun') continue;
      for (const b of scenarios[scenario].bgcs) {
        for (const step of ['classification', 'bioactivity']) {
          const [file, name] = step === 'classification' ? ['components/classification/ClassificationTab.tsx', 'ClassificationTab'] : ['components/bioactivity/BioactivityTab.tsx', 'BioactivityTab'];
          const html = await render(file, name, { bgc: b }, null);
          assert.deepStrictEqual(emptyComponents(html), [], `${scenario} ${b.consolidated_id} ${step}`);
          // and a tab with nothing to draw still says every tool that gave nothing (a non-empty tab: a tool list or a card)
          assert.ok(html.length > 0, `${scenario} ${b.consolidated_id} ${step}`);
        }
      }
    }
  });
});

describe('The detector can fail: it names each kind of empty component (T429)', () => {
  const card = (inner) => `<div class="rounded-2xl border border-slate-200 p-5">${inner}</div>`;
  const CASES = [
    ['an empty table body', '<table><thead><tr><th scope="col">A</th></tr></thead><tbody></tbody></table>', 'a table with only its header'],
    ['a list with no item', '<ul class="space-y-2"></ul>', 'empty <ul>'],
    ['an empty row of chips', '<div class="flex flex-wrap gap-2"></div>', 'an empty row of chips'],
    ['a card with only its title', card('<h4>Class Distribution</h4>'), 'a card with only its title'],
    ['a card with a title and an icon', card('<h4>Radar</h4><svg><path d="M0"></path></svg>'), 'a card with only its title'],
    ['a chart of 0 clusters', card('<h4>Class chart</h4><span>0 Clusters</span>'), 'a card whose only content is a placeholder'],
    ['six tiles of N/A', card('<h4>Physicochemical</h4><div>—</div><div>N/A</div><div>N/A</div>'), 'a card whose only content is a placeholder'],
    ['the old BGC-MAC sentence', '<p>No BGC-MAC attention predictions recorded for this dataset.</p>', 'the empty-state sentence of a replaced component'],
    ['an N/A tile', '<div>MW N/A</div>', 'the empty-state sentence of a replaced component'],
  ];
  for (const [name, html, expected] of CASES) {
    it(`finds ${name}`, () => {
      assert.ok(emptyComponents(html).some((f) => f.includes(expected)), `expected "${expected}", got ${JSON.stringify(emptyComponents(html))}`);
    });
  }
  it('does not flag a card with a note, a table with a row, or a list with an item', () => {
    assert.deepStrictEqual(emptyComponents(card('<h4>Tools</h4><p>Skipped: skipped (--skip-classyfire)</p>')), []);
    assert.deepStrictEqual(emptyComponents('<table><thead><tr><th scope="col">A</th></tr></thead><tbody><tr><td>1</td></tr></tbody></table>'), []);
    assert.deepStrictEqual(emptyComponents('<ul><li>ClassyFire Failed</li></ul>'), []);
  });
  it('is not fooled by text that only an icon, a heading, a button or sr-only text holds', () => {
    assert.ok(emptyComponents(card('<h4>T</h4><button type="button">Export</button><span class="sr-only">hidden</span>')).length > 0);
  });
});

// ------------------------------------------------------------------------------------------------------------------------------
// T430 (decision 52): the Chemical Structure page and tab. The records are the real ones of `chemicalStructure.scenarios.json` (see
// `toolStates.test.mjs` for how they were made): `older` (T429's tree, code that predates T430), `skipmap`, `skipall`, `paras`, `mapnotready`,
// `routefail`, `mapok` and `notrun`.
// ------------------------------------------------------------------------------------------------------------------------------
const structureScenarios = (() => {
  const raw = JSON.parse(fs.readFileSync(path.join(here, 'chemicalStructure.scenarios.json'), 'utf-8'));
  const files = raw._files;
  delete raw._files;
  const put = (o) => {
    if (Array.isArray(o)) return o.map(put);
    if (o && typeof o === 'object') return Object.fromEntries(Object.entries(o).map(([k, v]) => [k, put(v)]));
    return typeof o === 'string' && o.startsWith('@file:') ? files[o.slice(6)] : o;
  };
  return put(raw);
})();
// T765: the REAL records of `redulis`: `funsuite chemical-structure --skip-bgc-map` over three clusters of the *Rickiella edulis* tree (BGC_040 and BGC_046,
// RiPPs no antiSMASH prediction covers; BGC_042, an NRPS-like core whose one A domain is f-BGM's, with no sequence), run with the code of this card. The text of
// the skip is the producer's, read from its source.
const RIPP_SKIP_REASON = fs
  .readFileSync(path.join(here, '..', '..', '..', 'src', 'funsuite_bgc_np', 'chemical_structure.py'), 'utf-8')
  .match(/^RIPP_HUNTER_NO_ANTISMASH_REGION_REASON = "([^"]+)"$/m)[1];
const SINGLE_A_DOMAIN_JOIN = 'funsuite-heuristic:paras-single-a-domain-join';
const REDULIS_RIPPS = ['BGC_040_Redu_c0032', 'BGC_046_Redu_c0025'];
const REDULIS_NRPS = 'BGC_042_Redu_c0043';
const sContext = (scenario) => ({
  report: { sample_id: structureScenarios[scenario].sample_id, organism: 'Aspergillus fumigatus Af293', taxonomy: [], bgcs: structureScenarios[scenario].bgcs, tools_detected: [] },
  availableSamples: [],
  isLoading: false,
  setSelectedBgcId: () => {},
  loadSampleById: () => {},
});
const sBgc = (scenario, id) => structureScenarios[scenario].bgcs.find((b) => b.consolidated_id === id);
const ASSEMBLED = 'BGC_008_NC_007199.1';
const RIPP_BGC = 'BGC_002_NC_007199.1';
const PARTIAL = 'BGC_003_NC_007199.1';
const CLASS_ONLY_ID = 'BGC_001_NC_007199.1';
const CS = 'chemical-structure';

describe('the Chemical Structure page says each tool\'s state once and draws no empty component (T430)', () => {
  const page = (scenario, filterPage = CS) => render('pages/DiscoveryPage.tsx', 'DiscoveryPage', { navigate: () => {}, stageFocus: filterPage }, sContext(scenario));
  const panelText = (html) => fullText(parseHtml(html.slice(html.indexOf('data-testid="tool-states-panel"'))));

  it('draws every situation with no empty component', async () => {
    for (const scenario of Object.keys(structureScenarios)) {
      const html = await page(scenario);
      assert.deepStrictEqual(emptyComponents(html), [], scenario);
      assert.doesNotMatch(html, /Synthesized Natural Product/, `${scenario}: no invented label`);
    }
  });

  it('says a skipped BGC-MAP in a word on its gallery tile only: no panel row, no reason, no opt-in line (T630)', async () => {
    const html = await page('skipmap');
    assert.doesNotMatch(panelText(html), /BGC-MAP \(structure-to-BGC match\)|Turned off \(on by default\): PARAS/);
    // the gallery card of the one structure: BGC-MAP says Skipped in a word; the page has no row to point at, so the word points nowhere
    assert.match(html, /data-state-cell="skipped"/);
    assert.doesNotMatch(html, /aria-describedby="tool-state-chemical-structure-bgc-map"/);
    assert.doesNotMatch(html, /id="tool-state-chemical-structure-bgc-map"/);
    assert.strictEqual(sBgc('skipmap', ASSEMBLED).structure_prediction.metadata.bgc_map_error, 'skipped (--skip-bgc-map)');
  });

  it('says a BGC-MAP that could not run with the whole of the producer\'s text, once, and the older report\'s missing reason as such', async () => {
    const html = await page('mapnotready');
    const text = fullText(parseHtml(html));
    const recorded = sBgc('mapnotready', ASSEMBLED).structure_prediction.metadata.bgc_map_error;
    assert.match(panelText(html), /BGC-MAP \(structure-to-BGC match\)\s+Failed/);
    assert.strictEqual(text.split(recorded).length - 1, 1, 'the long text is said once on the page');
    assert.deepStrictEqual(emptyComponents(html), []);
    // a BGC-MAP of an older report that gave no answer and no reason is no failure: the page says nothing of it (T630)
    const olderHtml = await page('older');
    assert.doesNotMatch(panelText(olderHtml), /BGC-MAP \(structure-to-BGC match\)|The record gives no reason\./);
  });

  it('says nothing of RAIChU and the precursor hunter being skipped, and the funnel has no stage for a tool that gave nothing and did not fail (T630)', async () => {
    const html = await page('skipall');
    const text = fullText(parseHtml(html));
    assert.doesNotMatch(panelText(html), /RAIChU \(structure assembly\)\s+Skipped|RiPP precursor hunter\s+Skipped/);
    assert.ok(!text.includes('skipped (--skip-ripp)'), 'a skip\'s reason is said by no panel (T630)');
    // board decision 73: no stage with "Skipped" or "0 of 9" in it: the funnel is the stages that have a count; only a tool that FAILED keeps its stage with the recorded reason
    assert.doesNotMatch(html, /data-testid="stage-tool-state"/);
    assert.doesNotMatch(html, /Synthesized Structures/);
    assert.doesNotMatch(html, /Filter by Synthesized Structures/, 'no button to filter to nothing');
    assert.match(html, /Filter by Consolidated BGCs/, 'the stage that has a count stays');
    assert.doesNotMatch(html, /data-testid="gallery-empty-reason"|Natural Product Chemical Library/, 'no gallery for no structure');
  });

  it('counts a routing that failed as such in the funnel and the panel, never as an older report', async () => {
    const html = await page('routefail');
    const text = fullText(parseHtml(html));
    assert.match(html, /aria-label="Filter by Routing failed: 9 clusters/);
    assert.doesNotMatch(text, /Bypassed \(route not recorded\)|Route not recorded/);
    assert.match(panelText(html), /Structure routing\s+Failed/);
    assert.ok(text.includes('was not computed (RuntimeError: '), 'the producer\'s routing warning');
    assert.deepStrictEqual(emptyComponents(html), []);
  });

  it('draws a route button only for a route some cluster took, and keeps a chosen one so it can be left', async () => {
    const html = await page('older');
    const buttons = [...html.matchAll(/aria-label="Filter by ([^:]+): (\d+) clusters?/g)].map((m) => [m[1], Number(m[2])]);
    assert.deepStrictEqual(buttons.filter(([word]) => !/Consolidated|Synthesized|Drug-Like|High Bio/.test(word)), [['Assembled', 1], ['Partial', 3], ['Class only', 4], ['Needs review', 1]]);
    assert.doesNotMatch(html, /Filter by (Homology analog|Skipped):/, 'a route no cluster took is not a button with a 0 in it');
  });

  it('lists no tool for a Redulis run whose hunter was skipped and whose PARAS answered every domain (T765)', async () => {
    const html = await page('redulis');
    assert.doesNotMatch(panelText(html), /RiPP precursor hunter|PARAS \(A-domain predictor\)|Failed|Skipped/);
    assert.deepStrictEqual(emptyComponents(html), []);
  });

  it('says nothing of a tool the run did not ask for, and no row for PARAS when it answered (T630: failures only)', async () => {
    assert.doesNotMatch(panelText(await page('older')), /Turned off \(on by default\)|Not requested/);
    const html = await page('paras');
    assert.doesNotMatch(panelText(html), /PARAS \(A-domain predictor\)\s+Answered|answered for 3 of 3 clusters it was asked about|Turned off \(on by default\): PARAS/);
  });

  it('draws the gallery card with BGC-MAP\'s score when it scored, and says nothing of QED or a bioactivity it does not hold', async () => {
    const html = await page('mapok');
    assert.match(fullText(parseHtml(html)), /BGC-MAP\s+30%/);
    assert.doesNotMatch(html, /data-state-cell="no_answer"/);
    // a card holds a tile for a value: the sample\'s ADMET-AI answered for this cluster, so its QED tile is there; a BGC without a value has no tile
    assert.deepStrictEqual(emptyComponents(html), []);
  });

  it('states the BGC-MAP training caveat wherever a score is drawn and nowhere else (the user\'s decision of 2026-10-28, T455)', async () => {
    const caveat = (html) => (html.match(/data-testid="bgc-map-caveat"/g) || []).length;
    const scored = await page('mapok');
    assert.strictEqual(caveat(scored), 1, 'the gallery says it once, not on every card');
    assert.ok(fullText(parseHtml(scored)).includes(BGC_MAP_TRAINING_CAVEAT), 'the one sentence, verbatim');
    // the chart that sizes its points by a score carries it too; the Explorer's table draws no BGC-MAP column any more (T772b), so no score and no caveat
    const withSpan = (scenario) => structureScenarios[scenario].bgcs.map((b) => ({ scaffold: 'NC_007199.1', max_start: 1, max_end: 2000, tool_predictions: [], ...b })); // the scenarios hold the step records only
    const grid = await render('components/explorer/BgcDataGrid.tsx', 'BgcDataGrid', { bgcs: withSpan('mapok'), onInspectBgc: () => {} }, sContext('mapok'));
    assert.strictEqual(caveat(grid), 0);
    assert.doesNotMatch(fullText(parseHtml(grid)), /BGC-MAP/);
    const scatter = await render('components/discovery/ChemicalSpaceScatter.tsx', 'ChemicalSpaceScatter', { bgcs: structureScenarios.mapok.bgcs, onInspectBgc: () => {} }, sContext('mapok'));
    assert.strictEqual(caveat(scatter), 1);
    // no score in the dataset: no caveat, and no empty note in its place
    for (const scenario of ['skipmap', 'skipall', 'mapnotready', 'older', 'notrun']) {
      assert.strictEqual(caveat(await page(scenario)), 0, scenario);
      const none = await render('components/explorer/BgcDataGrid.tsx', 'BgcDataGrid', { bgcs: withSpan(scenario), onInspectBgc: () => {} }, sContext(scenario));
      assert.strictEqual(caveat(none), 0, `${scenario} explorer`);
    }
  });

  it('says the step has no results when no cluster has a Chemical Structure record, and draws no gallery', async () => {
    const html = await page('notrun');
    const text = fullText(parseHtml(html));
    assert.match(text, /Chemical Structure: no cluster of this sample has a record\./);
    assert.doesNotMatch(text, /has no results for this sample/);
    assert.doesNotMatch(html, /Natural Product Chemical Library/);
    assert.deepStrictEqual(emptyComponents(html), []);
  });
});

describe('the Chemical Structure tab draws a card for a result and names a tool that failed in one line, and no other (T430, T629)', () => {
  const tabOf = (scenario, id, selected = null) =>
    render('components/structure/ChemicalStructureTab.tsx', 'ChemicalStructureTab', { bgc: sBgc(scenario, id), selectedDomainId: selected, onSelectDomain: () => {} }, null);
  const listOf = (html) => {
    const at = html.indexOf('data-testid="tool-states-list"');
    return at < 0 ? '' : fullText(parseHtml(html.slice(at)));
  };

  it('draws every cluster of every situation with no empty component', async () => {
    for (const scenario of Object.keys(structureScenarios)) {
      for (const b of structureScenarios[scenario].bgcs) {
        const html = await tabOf(scenario, b.consolidated_id);
        assert.ok(html.length > 0, `${scenario} ${b.consolidated_id}`);
        assert.deepStrictEqual(emptyComponents(html), [], `${scenario} ${b.consolidated_id}`);
      }
    }
  });

  it('lists no tool of a Class only cluster (they were not asked: T629), and draws no gauge, ribbon or table', async () => {
    const html = await tabOf('skipmap', CLASS_ONLY_ID);
    assert.strictEqual((html.match(/data-testid="tool-states-list"/g) || []).length, 0, 'no box: nothing failed');
    assert.doesNotMatch(fullText(parseHtml(html)), /Not asked|Turned off|Not requested/);
    assert.doesNotMatch(html, /BGC-MAP Cross-Modal Match|Collinear Assembly-Line Ribbon|Catalytic Specificity|Synthesis Metadata|Monomers/);
    assert.doesNotMatch(html, /data-testid="diagram-missing"/);
    // T630 (board decision 73): the route's word is the badge and the recorded reason is said once; no subtitle, no sentence that repeats the route
    const text = fullText(parseHtml(html));
    assert.doesNotMatch(text, /No structure: the Class only route runs no structure engine\./);
    assert.match(html, /data-testid="structure-route-badge"[^>]*>Class only</);
    assert.strictEqual((text.split('Core enzymes and the route of each')[0].match(/Class only/g) || []).length, 1, 'the route is said once in the card (the core table says each core\'s own)');
    assert.match(html, /data-testid="bypassed-notice"/);
    assert.match(text, /Reason: /);
  });

  it('says the route of a cluster with no structure ONCE and its recorded reason ONCE, in the card, with no core table when no core was named (T630, a Skipped record)', async () => {
    // DERIVED from the real Class only record of BGC_001: the route is Skipped and the producer's reason is the one a cluster with no core enzyme records
    const reason = 'no core enzyme was named by antiSMASH, FunBGCeX or f-BGM (CoreFinder and icsbgc route nothing)';
    const b = structuredClone(sBgc('skipmap', CLASS_ONLY_ID));
    const sp = b.structure_prediction;
    sp.structure_route = 'SKIP';
    sp.tractability_tier = 'Bypassed';
    sp.metadata = { ...sp.metadata, reason };
    sp.cores = [];
    sp.route_reasons = [{ code: 'no_core_enzyme', message: reason, gate: null, core: null }];
    const html = await render('components/structure/ChemicalStructureTab.tsx', 'ChemicalStructureTab', { bgc: b, selectedDomainId: null, onSelectDomain: () => {} }, null);
    const text = fullText(parseHtml(html));
    assert.strictEqual((text.match(/Skipped/g) || []).length, 1, 'the route word is the badge, said once');
    assert.strictEqual((text.match(/no core enzyme was named by antiSMASH/g) || []).length, 1, 'the recorded reason is said once');
    assert.match(text, /Reason: no core enzyme was named by antiSMASH, FunBGCeX or f-BGM \(CoreFinder and icsbgc route nothing\)\./);
    for (const gone of ['No structure: ', 'runs no structure engine', 'Skipped: no scaffold-forming core enzyme', 'did not predict a structure for this cluster', 'Its consolidated class is', 'Decided by:', 'No routing tool', 'Core enzymes and the route of each']) {
      assert.ok(!text.includes(gone), `the card no longer says: ${gone}`);
    }
    assert.doesNotMatch(html, /data-testid="chemical-structure-routing-panel"|data-testid="core-route-table"/);
    assert.deepStrictEqual(emptyComponents(html), []);
  });

  it('draws the cores of a cluster that named some with the route of each, and says the recorded reason once beside the badge (T630)', async () => {
    const html = await tabOf('skipmap', CLASS_ONLY_ID);
    const text = fullText(parseHtml(html));
    assert.match(html, /data-testid="core-route-table"/);
    const reason = sBgc('skipmap', CLASS_ONLY_ID).structure_prediction.metadata.reason;
    assert.strictEqual((text.match(new RegExp(reason.replace(/[.*+?^${}()|[\]\\]/g, '\\$&').slice(0, 40), 'g')) || []).length >= 1, true);
    assert.doesNotMatch(text, /Decided by:/, 'the reason of a cluster with no engine is the card\'s note, not a second line in the core table');
    // T769: the reason that decided the route is said ONCE: in the reason column, on the row that decided it ("(decided the route)"), when the table has the column; the "Decided by" line
    // is drawn only where the table does not say it (one core whose reason is the cluster's)
    const assembled = fullText(parseHtml(await tabOf('skipmap', ASSEMBLED)));
    assert.match(assembled, /\(decided the route\)/);
    assert.doesNotMatch(assembled, /Decided by:/);
    const oneCore = structuredClone(sBgc('skipmap', ASSEMBLED));
    const deciding = oneCore.structure_prediction.cores.findIndex((core) => core.structure_route === 'A_ASSEMBLE');
    oneCore.structure_prediction.cores = [oneCore.structure_prediction.cores[deciding]];
    const single = fullText(parseHtml(await render('components/structure/ChemicalStructureTab.tsx', 'ChemicalStructureTab', { bgc: oneCore, selectedDomainId: null, onSelectDomain: () => {} }, null)));
    assert.match(single, /Decided by:/);
    assert.doesNotMatch(single, /\(decided the route\)/);
    assert.strictEqual((single.match(/class_route/g) || []).length >= 1, true);
    assert.doesNotMatch(assembled.split('Core enzymes and the route of each')[0], /Reason recorded by the Chemical Structure step/, 'the card\'s header carries no second copy of the reason');
    assert.doesNotMatch(assembled, /Structure assembled by /, 'no subtitle that says how the structure was made');
  });

  it('says nothing of a skipped BGC-MAP beside the structure it did not score, and draws the gauge only for a score', async () => {
    const skipped = await tabOf('skipmap', ASSEMBLED);
    assert.doesNotMatch(listOf(skipped), /BGC-MAP|Skipped/);
    assert.doesNotMatch(fullText(parseHtml(skipped)), /skipped \(--skip-bgc-map\)/);
    assert.doesNotMatch(skipped, /BGC-MAP Cross-Modal Match/);
    assert.match(skipped, /Collinear Assembly-Line Ribbon/);
    assert.match(skipped, /Catalytic Specificity/);
    assert.match(skipped, /Release: /, 'the end of the chain is RAIChU\'s own release word, not a constant');
    const scored = await tabOf('mapok', ASSEMBLED);
    assert.match(scored, /BGC-MAP Cross-Modal Match/);
    assert.match(fullText(parseHtml(scored)), /30%/);
    assert.doesNotMatch(listOf(scored), /BGC-MAP \(structure-to-BGC match\)/);
    // the user's decision of 2026-10-28 (T455): the score is shown with its training-set caveat; T769: it is drawn once (the gauge), not also as a tile of the structure card
    assert.strictEqual((scored.match(/data-testid="bgc-map-caveat"/g) || []).length, 1, 'the gauge alone');
    assert.doesNotMatch(fullText(parseHtml(scored)), /BGC-MAP Match\b/, 'no tile repeats the score');
    assert.doesNotMatch(fullText(parseHtml(scored)), /Putative Alignment|Cross-Modal Alignment|Multi-attention ensemble/, 'T769: no verdict word by threshold, no description of the model');
    assert.ok(fullText(parseHtml(scored)).includes(BGC_MAP_TRAINING_CAVEAT));
    assert.doesNotMatch(skipped, /bgc-map-caveat/, 'no score, no caveat');
  });

  it('says the whole of a BGC-MAP failure, verbatim, and nothing of a report written before T430 that gave no answer and no reason', async () => {
    const failed = listOf(await tabOf('mapnotready', ASSEMBLED));
    assert.match(failed, /BGC-MAP \(structure-to-BGC match\)\s+Failed/);
    assert.ok(failed.includes(sBgc('mapnotready', ASSEMBLED).structure_prediction.metadata.bgc_map_error));
    const older = listOf(await tabOf('older', ASSEMBLED));
    assert.strictEqual(older, '', 'a tool that gave no answer and records no failure is not listed');
  });

  it('lists no RAIChU, BGC-MAP or hunter of a run that skipped them, and shows the A-domain calls it kept', async () => {
    const html = await tabOf('skipall', ASSEMBLED);
    const list = listOf(html);
    assert.strictEqual(list, '');
    assert.match(html, /Catalytic Specificity/);
    assert.doesNotMatch(html, /Synthesized SMILES Representation|data-testid="diagram-missing"/, 'no structure, no canvas');
    const ripp = await tabOf('skipall', RIPP_BGC);
    assert.strictEqual(listOf(ripp), '');
    // the card that remains is FunBGCeX's own call (the record carries it where the hunter had no region): no hypothesis, no family, no cleavage
    assert.match(ripp, /FunBGCeX&#x27;s own RiPP precursor call/);
    assert.doesNotMatch(ripp, /Cleavage Hypothesis|Cleavage hypothesis|Family not determined|No structure is assembled from the core peptide/, 'the hunter did not run: no hypothesis of its is drawn');
  });

  it('draws nothing for a hunter skipped where antiSMASH predicted no BGC: no row, no word, no reason (T765, decision 73)', async () => {
    for (const id of REDULIS_RIPPS) {
      assert.strictEqual(sBgc('redulis', id).structure_prediction.metadata.ripp_hunter_error, RIPP_SKIP_REASON, 'the record the producer writes');
      const html = await tabOf('redulis', id);
      const text = fullText(parseHtml(html));
      assert.strictEqual(listOf(html), '', `${id}: nothing failed, so no box`);
      assert.doesNotMatch(text, /RiPP precursor hunter|RiPP precursor search not run|no antiSMASH region|Failed/);
      assert.ok(!text.includes(RIPP_SKIP_REASON), 'a skip\'s reason is said by no tab');
      assert.match(html, /FunBGCeX&#x27;s own RiPP precursor call/, 'the card that remains is FunBGCeX\'s call, as for a hunter that failed');
      assert.deepStrictEqual(emptyComponents(html), []);
    }
    // and the failure the same kind of record had before stays a failure on its tab
    assert.match(listOf(await tabOf('skipmap', RIPP_BGC)), /RiPP precursor hunter\s+Failed/);
  });

  it('answers PARAS for the A domain f-BGM named, joined as the protein\'s only A domain, and says nothing of it on the page (T765)', async () => {
    const html = await tabOf('redulis', REDULIS_NRPS);
    assert.strictEqual(listOf(html), '', 'PARAS answered: nothing to say on the page');
    assert.match(fullText(parseHtml(html)), /2-aminoadipic acid/, 'the call is in the domain table');
    assert.deepStrictEqual(emptyComponents(html), []);
    // the core table keeps the calls behind its Details button (not in a server render): the view it prints from carries the join as recorded
    const calls = (scenario, id) => coreEvidence(sBgc(scenario, id).structure_prediction).rows[0].domains[0].calls.filter((c) => c.tool === 'PARAS');
    assert.deepStrictEqual(calls('redulis', REDULIS_NRPS).map((c) => c.joinMethod), [SINGLE_A_DOMAIN_JOIN]);
    assert.deepStrictEqual(calls('paras', PARTIAL).map((c) => c.joinMethod), [undefined], 'a call joined by its residues says nothing of its join');
    assert.match(fs.readFileSync(path.join(here, '..', 'components', 'structure', 'CoreRouteTable.tsx'), 'utf-8'), /\{call\.joinMethod && \([\s\S]*?joined by \{call\.joinMethod\}/);
  });

  it('says a hunter with no region to read as Failed with the producer\'s text, and draws no RiPP card for it', async () => {
    const html = await tabOf('skipmap', RIPP_BGC);
    const list = listOf(html);
    assert.match(list, /RiPP precursor hunter\s+Failed\s+RiPP precursor search not run, no antiSMASH region GenBank to read: /);
    assert.doesNotMatch(html, /Family not determined|No motif supported|Cleavage hypothesis|Hypothesised core/, 'no placeholder for a hypothesis the hunter did not make');
    assert.match(html, /FunBGCeX&#x27;s own RiPP precursor call/, 'the card that is drawn holds FunBGCeX\'s call, the one result the record has');
    // and the evidence the record holds none of is one plain line, not three frames
    assert.doesNotMatch(html, /data-testid="analog-hit"|data-testid="hint-smiles"/);
  });

  it('says a failed structure routing apart from an older report, with the producer\'s own words', async () => {
    const html = await tabOf('routefail', ASSEMBLED);
    const text = fullText(parseHtml(html));
    assert.match(html, /data-testid="structure-route-badge"[^>]*>Routing failed</);
    assert.match(text, /Reason: The structure route could not be computed, so no engine ran for this cluster\./);
    assert.doesNotMatch(text, /No structure: /, 'no subtitle repeats it (T630)');
    assert.match(text, /1 problem recorded/);
    assert.doesNotMatch(text, /The Chemical Structure step recorded 1 problem/);
    assert.match(text, /Structure routing: the structure route of BGC_008_NC_007199\.1 was not computed \(RuntimeError: /, 'the routing warning, once, in the problems notice');
    assert.match(listOf(html), /Structure routing\s+Failed/);
    assert.doesNotMatch(text, /Route not recorded|Tractability Gate|bypassed/);
  });

  it('says one line of a cluster with no Chemical Structure record, lists no tool and draws nothing else', async () => {
    const html = await tabOf('notrun', ASSEMBLED);
    assert.strictEqual(listOf(html), '');
    assert.strictEqual(fullText(parseHtml(html)).trim(), 'No Chemical Structure result for this cluster.');
    assert.doesNotMatch(html, /Predicted 2D Chemical Structure|No Chemical Structure Prediction Available/);
  });

  it('shows the Partial cluster\'s calls and lists no RAIChU or BGC-MAP that was not asked', async () => {
    const html = await tabOf('skipmap', PARTIAL);
    assert.strictEqual(listOf(html), '');
    assert.match(html, /Catalytic Specificity/);
    assert.doesNotMatch(html, /0 units|Monomers/);
  });

  it('draws a PARAS call in the domain table and no PARAS row, whether it answered or the run turned it off (T629)', async () => {
    const html = await tabOf('paras', PARTIAL);
    assert.doesNotMatch(listOf(html), /PARAS/);
    assert.doesNotMatch(listOf(html), /Turned off \(on by default\): PARAS/);
    const without = listOf(await tabOf('older', PARTIAL));
    assert.doesNotMatch(without, /Turned off|PARAS/);
  });

  it('prints a domain no predictor called as "No call" with the record\'s reason, and a missing confidence as a dash that is read out', async () => {
    const record = structuredClone(sBgc('older', PARTIAL));
    const domain = record.structure_prediction.a_domains[0];
    domain.predicted_substrate = null;
    domain.confidence = null;
    domain.signature_code = null;
    domain.metadata = { ...domain.metadata, sequence_note: 'no protein sequence to match' };
    const html = await render('components/structure/CatalyticDomainTable.tsx', 'CatalyticDomainTable', { domains: [domain], selectedDomainId: null, onSelectDomain: () => {}, firstDrawable: new Map() }, null);
    const text = fullText(parseHtml(html));
    assert.match(text, /No call\s+—\s+—/);
    assert.match(html, /title="no protein sequence to match"/, 'the reason is the tooltip');
    assert.match(html, /<span class="sr-only">: no protein sequence to match<\/span>/, 'and text for a screen reader');
    assert.match(html, /<span class="sr-only">no confidence recorded<\/span>/);
    assert.match(html, /<span class="sr-only">no signature code recorded<\/span>/);
    assert.deepStrictEqual(emptyComponents(html), []);
  });

  it('prints the placeholder the producer writes for a domain with no Stachelhaus code as a dash, never as "N/A" (T765, the f-BGM domain of the Redulis run)', async () => {
    const domain = sBgc('redulis', REDULIS_NRPS).structure_prediction.a_domains[0];
    assert.strictEqual(domain.signature_code, 'N/A', 'the real record carries the producer\'s placeholder');
    const html = await render('components/structure/CatalyticDomainTable.tsx', 'CatalyticDomainTable', { domains: [domain], selectedDomainId: null, onSelectDomain: () => {}, firstDrawable: new Map() }, null);
    assert.match(html, /<span class="sr-only">no signature code recorded<\/span>/);
    assert.doesNotMatch(fullText(parseHtml(html)), /N\/A/);
    assert.deepStrictEqual(emptyComponents(html), []);
    // a real code is still printed
    const coded = await render('components/structure/CatalyticDomainTable.tsx', 'CatalyticDomainTable', { domains: [{ ...domain, signature_code: 'DVWHVSLIDK' }], selectedDomainId: null, onSelectDomain: () => {}, firstDrawable: new Map() }, null);
    assert.match(fullText(parseHtml(coded)), /DVWHVSLIDK/);
  });
});

// ------------------------------------------------------------------------------------------------------------------------------
// T431 (decision 52): the BGC Mining pages and tabs. The records are the real datasets of `miningStates.scenarios.json` (`miningScenarios.mjs`).
// ------------------------------------------------------------------------------------------------------------------------------
import { scenarios as miningScenarios } from './miningScenarios.mjs';

describe('the BGC Mining pages and tabs name every tool that did not run, and draw no empty component (T431)', () => {
  const ID = (n) => `BGC_00${n}_NC_007199.1`;
  const bgcIn = (name, n) => miningScenarios[name].bgcs.find((b) => b.consolidated_id === ID(n));
  /** The dataset of a scenario as the app holds it; `bioactivity` grafts the real Bioactivity & Properties records of a T429 scenario onto the BGCs (same ids). */
  const dataset = (name, bioactivity = null) => {
    const report = structuredClone(miningScenarios[name]);
    if (bioactivity) {
      for (const b of report.bgcs) b.bioactivity_properties = scenarios[bioactivity].bgcs.find((x) => x.consolidated_id === b.consolidated_id)?.bioactivity_properties ?? null;
    }
    return report;
  };
  const contextOf = (report) => ({
    report,
    filteredBgcs: report.bgcs,
    selectedBgc: report.bgcs[0],
    availableSamples: [],
    isLoading: false,
    searchQuery: '',
    scaffoldFilter: 'All',
    classFilter: 'All',
    tierFilter: 'All',
    minSimilarity: 0,
    setSearchQuery: () => {},
    setScaffoldFilter: () => {},
    setClassFilter: () => {},
    setTierFilter: () => {},
    setMinSimilarity: () => {},
    resetFilters: () => {},
    setSelectedBgcId: () => {},
    loadSampleById: () => {},
  });
  /** A rendered component that gave a person nothing: what `emptyComponents` finds, minus the sentences of the Chemical Classification components. */
  const empties = (html) => emptyComponents(html);
  const MINING_LEGACY = [
    /No multi-tool prediction overlaps/,
    /No BiG-SCAPE run recorded in this dataset/,
    /No MIBiG reference cluster passed the DIAMOND search for this locus/,
    /starfish was not run for this sample/,
    /Tool runs/,
    /GCFs: 0 Families/,
  ];
  const noLegacy = (html, where) => {
    const text = fullText(parseHtml(html));
    for (const re of MINING_LEGACY) assert.doesNotMatch(text, re, `${where}: the empty-state sentence ${re.source} is gone`);
  };
  const page = (file, name, report, props = {}) => render(`pages/${file}`, name, { navigate: () => {}, ...props }, contextOf(report));
  const dashboard = (report) => page('DashboardPage.tsx', 'DashboardPage', report);
  const explorer = (report) => page('ExplorerPage.tsx', 'ExplorerPage', report);
  const network = (report) => page('NetworkPage.tsx', 'NetworkPage', report);
  const tab = (file, name, report, bgc) => render(`components/inspector/${file}`, name, { bgc }, contextOf(report));
  const textOf = (html) => fullText(parseHtml(html));
  const byId = (node, id) => {
    if (node.attrs?.id === id) return node;
    for (const child of node.children ?? []) {
      const found = byId(child, id);
      if (found) return found;
    }
    return null;
  };
  /** The text of the row a tool has on the page (`id="mining-state-<tool>"`), or null when the page has none. */
  const rowText = (html, tool) => {
    const row = byId(parseHtml(html), `mining-state-${tool.replace(/_/g, '-')}`);
    return row ? fullText(row) : null;
  };

  it('says nothing of the mining tools that ran when none failed: no statement, no list of what each one did (T630)', async () => {
    const html = await dashboard(dataset('full'));
    // board decision 73: data first; the tools that ran are in the tool-consensus matrix and the tables, and a tool that failed keeps one line
    assert.strictEqual((html.match(/data-testid="mining-states-panel"/g) || []).length, 0, 'no statement when no tool failed');
    assert.strictEqual(rowText(html, 'antismash'), null);
    assert.strictEqual(rowText(html, 'icsbgc'), null);
    assert.doesNotMatch(textOf(html), /Not in this report|Not requested|BGC Mining tools: what each one did|PF05141 anchor scan found no anchor gene/);
    assert.match(html, /Candidate captains by family/, 'the captain chart is drawn when starfish gave captains');
    assert.strictEqual((html.match(/Candidate captain \(starfish Gene Finder\)/g) || []).length >= 1, true);
    assert.deepStrictEqual(empties(html), []);
    noLegacy(html, 'full dashboard');
  });

  it('words the cells without a hit by a skipped MIBiG search, says no reason of the skip on the Dashboard and claims no novelty from it (T503, T630)', async () => {
    const html = await dashboard(dataset('nomibig'));
    const text = textOf(html);
    assert.strictEqual(rowText(html, 'mibig_blast'), null, 'a skip is no failure: no row on the Dashboard');
    assert.ok(!text.includes('the MIBiG search was skipped on request (--skip-mibig-blast)'));
    assert.doesNotMatch(text, /% Novel|Novel candidate|Novelty/, 'no novelty rate or label is drawn');
    assert.match(text, /Curated Matches & GCFs/);
    // no BGC without a hit is told "no reference match" when the search was not made
    assert.doesNotMatch(html, /data-status="no_reference_match"/);
    assert.match(html, /data-status="not_assessed"/);
    assert.match(html, /MIBiG search skipped/);
    assert.doesNotMatch(html, /Search skipped</, 'the old cell word is gone');
    assert.deepStrictEqual(empties(html), []);
    // the same dataset with the search made: a BGC with no hit is "no reference match", never novel; the tile no longer carries the sentence that denies novelty (board decision 73)
    const ran = await dashboard(dataset('full'));
    assert.doesNotMatch(textOf(ran), /% Novel/);
    assert.doesNotMatch(ran, /Novel candidate/);
    assert.match(textOf(ran), /\d+ of 9 curated/);
    assert.doesNotMatch(textOf(ran), /Absence of a match is not evidence of novelty/);
    assert.match(ran, /data-status="no_reference_match"/);
  });

  it('says a skipped BiG-SCAPE in the tile alone, in two words, with no panel row and no reason (T630)', async () => {
    const html = await dashboard(dataset('nobigscape'));
    assert.strictEqual(rowText(html, 'bigscape'), null, 'a skip is no failure: no row on the Dashboard');
    assert.match(textOf(html), /BiG-SCAPE skipped/);
    assert.strictEqual((textOf(html).match(/BiG-SCAPE skipped/g) || []).length >= 1, true);
    assert.doesNotMatch(textOf(html), /BiG-SCAPE was skipped on request \(--skip-bigscape\)|BiG-SCAPE not run|No BiG-SCAPE run recorded/);
    assert.deepStrictEqual(empties(html), []);
  });

  it('draws no starfish tile, chart or column for a run that holds no starfish, and says nothing about it (T630)', async () => {
    const html = await dashboard(dataset('minimal'));
    const text = textOf(html);
    assert.doesNotMatch(html, /Candidate captains by family/);
    assert.doesNotMatch(text, /Candidate captain \(starfish Gene Finder\)/, 'no tile');
    assert.doesNotMatch(html, /Nearest candidate captain/, 'no column');
    assert.doesNotMatch(text, /Not in this report/, 'no line names the tools the report does not hold');
    assert.match(text, /1 tool gave predictions \(antiSMASH\)/, 'the agreement tile names the tools it could count');
    assert.doesNotMatch(text, /three cannot be reached/);
    assert.ok(html.includes('lg:col-span-12'), 'the class chart takes the row the captain chart does not');
    assert.strictEqual(rowText(html, 'bigscape'), null);
    assert.strictEqual(rowText(html, 'mibig_blast'), null);
    assert.deepStrictEqual(empties(html), []);
    noLegacy(html, 'minimal dashboard');
  });

  it('says nothing of a tool the job did not ask for, and one line for a tool it asked for and the report lacks, in a web job (T630)', async () => {
    const asked = textOf(await dashboard(dataset('webjob')));
    assert.doesNotMatch(asked, /Not requested|Not in this report|This job's parameters do not ask for them/);
    const lost = await dashboard(dataset('webjob_notfound'));
    for (const tool of ['fbgm', 'starfish', 'corefinder']) assert.match(rowText(lost, tool), /No output\s+The job asked for it, but the report holds no output of it\./, tool);
    assert.doesNotMatch(textOf(lost), /Not requested: CASSIS, ICSBGC\./);
    assert.deepStrictEqual(empties(lost), []);
  });

  it('says a failed CoreFinder with the error the consolidation recorded', async () => {
    const html = await dashboard(dataset('corefinder_failed'));
    const row = rowText(html, 'corefinder');
    assert.match(row, /CoreFinder\s+Failed/);
    assert.ok(row.includes(miningScenarios.corefinder_failed.metadata.corefinder.error));
    assert.deepStrictEqual(empties(html), []);
  });

  it('says on a dataset with no BGC which tools reported, and no line for the tools that were skipped or are not in the report (T630)', async () => {
    const html = await dashboard(dataset('zerobgc'));
    const text = textOf(html);
    assert.match(text, /No consolidated BGCs in NC_007199\.1/);
    assert.doesNotMatch(text, /MIBiG search\s+Skipped|BiG-SCAPE\s+Skipped|Not in this report/);
    assert.doesNotMatch(html, /mining-state-starfish/, 'starfish ran: it is in the list of the tools that reported, not in this one');
    assert.deepStrictEqual(empties(html), []);
  });

  it('draws the Explorer\'s optional columns only when their tool gave a value, and says nothing for the others unless their tool failed (T630)', async () => {
    const full = await explorer(dataset('full', 'cfok'));
    const heads = (html) => [...html.matchAll(/<th scope="col"[^>]*>([^<]*)<\/th>/g)].map((m) => m[1].trim());
    // T806: QED and the top bioactivity are the Chemistry set's columns (`clusterChemistry.test.mjs`, `clustersView.test.mjs`), not the Overview's
    assert.ok(heads(full).includes('GCF ID') && !heads(full).includes('QED'));
    // T772b (the user's request of 2026-11-08): the table has no captain, route, structure or BGC-MAP column
    assert.ok(!heads(full).some((h) => /Nearest|Structure|BGC-MAP/.test(h)), `no column of the four: ${heads(full).join(' | ')}`);
    assert.ok(!heads(full).includes('Top Bioactivity'), 'no score exists for any cluster: the column is not drawn');
    const text = textOf(full);
    assert.doesNotMatch(text, /Top Bioactivity \(Bioactivity propensity scores|no bioactivity predictor is wired|QED \(ADMET-AI\)\s+Value for 1 of 9 clusters/);
    assert.doesNotMatch(full, /data-testid="explorer-states-note"/, 'no tool of a column failed: no note');
    assert.deepStrictEqual(empties(full), []);

    const noBigscape = await explorer(dataset('nobigscape', 'cfok'));
    assert.ok(!heads(noBigscape).includes('GCF ID'), 'no GCF column when BiG-SCAPE gave none');
    assert.doesNotMatch(textOf(noBigscape), /GCF ID \(BiG-SCAPE\)\s+Skipped|BiG-SCAPE was skipped on request/);
    assert.deepStrictEqual(empties(noBigscape), []);

    const minimal = await explorer(dataset('minimal'));
    assert.ok(!heads(minimal).includes('Nearest candidate captain'), 'no captain column without starfish');
    assert.doesNotMatch(textOf(minimal), /Nearest candidate captain \(starfish\)|MIBiG reference match \(MIBiG search\)\s+Skipped|QED \(ADMET-AI\)\s+Not run/);
    assert.match(minimal, /MIBiG search skipped/);
    assert.match(textOf(minimal), /Not assessed/);
    // no Bioactivity & Properties record at all: no QED and no score column
    assert.ok(!heads(minimal).includes('QED') && !heads(minimal).includes('Top Bioactivity'));
    assert.deepStrictEqual(empties(minimal), []);

    // ADMET-AI skipped on request: the column is not drawn (no value in it) and nothing is said of the skip
    const skipped = await explorer(dataset('full', 'skipall'));
    assert.ok(!heads(skipped).includes('QED'));
    assert.doesNotMatch(textOf(skipped), /QED \(ADMET-AI\)\s+Skipped|skipped \(--skip-admet-ai/);
    assert.deepStrictEqual(empties(skipped), []);
  });

  it('carries no explanation on the Dashboard, the Explorer and the network: the numbers, and a line only for a tool that failed (T630, board decision 73)', async () => {
    const dash = textOf(await dashboard(dataset('full', 'cfok')));
    for (const gone of [
      'Consolidated product classification breakdown',
      'Ensemble prediction intersections across',
      'Absence of a match is not evidence of novelty',
      'the reference sets hold only the clusters curated so far',
      'Decided by reconciliation',
      'Annotators that did not run, or ran without all their tools',
      'The deliverables of the sample are in',
      'three cannot be reached',
      'no GCFs for one genome',
      'Starship elements and the BGCs inside them',
      'BGC Mining tools: what each one did in this run',
    ]) assert.ok(!dash.includes(gone), `the Dashboard no longer says: ${gone}`);
    const grid = textOf(await explorer(dataset('full', 'cfok')));
    for (const gone of ['Columns of this table whose tool gave no value, and why', 'was not asked for: this job', 'is not an identification']) assert.ok(!grid.includes(gone), `the Explorer no longer says: ${gone}`);
    const net = textOf(await network(dataset('full')));
    assert.ok(!net.includes('Keyboard: Tab focuses a node'), 'the keyboard help is for a screen reader only (sr-only), not a paragraph of the page');
  });

  it('keeps the keyboard help of the GCF network for a screen reader: sr-only, and still the description of the canvas', async () => {
    const html = await network(dataset('full'));
    assert.match(html, /<p id="gcf-network-keyboard-help" class="sr-only">Keyboard: Tab focuses a node/);
    assert.match(html, /aria-describedby="gcf-network-keyboard-help"/);
  });

  it('names a starfish YR call a captain on a Starship sequence and a candidate captain on a whole genome, on the Dashboard and the Explorer (T634, T630)', async () => {
    const genome = dataset('full');
    const sequence = dataset('full');
    sequence.metadata = { ...sequence.metadata, input_from_step: 'gene_prediction' };
    const wordsOf = async (report) => ({ dash: textOf(await dashboard(report)), grid: textOf(await explorer(report)) });
    const g = await wordsOf(genome);
    assert.match(g.dash, /Candidate captain \(starfish Gene Finder\)/);
    assert.match(g.dash, /Candidate captains by family/);
    assert.doesNotMatch(g.grid, /Nearest/, 'T772b: the Explorer has no captain column');
    assert.match(g.dash, /Nearest candidate captain/, 'the dashboard\'s top hits keep theirs');
    const q = await wordsOf(sequence);
    assert.match(q.dash, /Captain \(starfish Gene Finder\)/);
    assert.match(q.dash, /Captains by family/);
    assert.match(q.dash, /Nearest captain/);
    for (const text of [q.dash, q.grid]) assert.doesNotMatch(text, /[Cc]andidate captain/, 'a Starship sequence has no candidate captain');
    // the state of a starfish that found none says it in the same noun
    sequence.starfish_captains = [];
    genome.starfish_captains = [];
    assert.match(textOf(await dashboard(sequence)), /starfish found no captain in this sequence\./);
    assert.match(textOf(await dashboard(genome)), /starfish found no candidate captain in this genome\./);
    assert.deepStrictEqual(empties(await dashboard(sequence)), []);
    assert.deepStrictEqual(empties(await dashboard(genome)), []);
  });

  it('draws the MIBiG score slider only when a BGC carries a hit score', async () => {
    const withHits = await explorer(dataset('full'));
    assert.match(withHits, /aria-label="Minimum MIBiG hit score percentage"/);
    const none = dataset('full');
    for (const b of none.bgcs) b.mibig_top_hit = null;
    const html = await explorer(none);
    assert.doesNotMatch(html, /Minimum MIBiG hit score percentage/);
    assert.doesNotMatch(textOf(html), /No MIBiG hit score is recorded/, 'T806: no sentence explains the missing slider (decision 73)');
    assert.deepStrictEqual(empties(html), []);
  });

  it('words the GCF network of a dataset without BiG-SCAPE families by its heading alone, and keeps the sentence of a BiG-SCAPE the job asked for and the report lacks (T630)', async () => {
    const skipped = await network(dataset('nobigscape'));
    const text = textOf(skipped);
    assert.match(text, /No Gene Cluster Families/);
    assert.doesNotMatch(text, /BiG-SCAPE was skipped for this dataset|so no BGC has a GCF ID/, 'a skip is no failure: no sentence');
    assert.match(text, /BiG-SCAPE skipped\./, 'one short line of the state');
    assert.doesNotMatch(text, /GCFs: 0|Clustered: 0/);
    assert.match(skipped, /data-testid="gcf-no-families"/);
    assert.doesNotMatch(skipped, /Network Visual Legend|Nodes as a list|aria-label="Search BGC or GCF"/, 'no canvas, search box or legend with nothing in them');
    const noRecord = textOf(await network(dataset('webjob_nomibig_noparams')));
    assert.match(noRecord, /The job asked for BiG-SCAPE, but the report holds no record of its run\./);
    assert.doesNotMatch(noRecord, /it was consolidated with --skip-bigscape, or before/, 'the two guessed causes are gone');
    const ran = await network(dataset('full'));
    assert.match(textOf(ran), /GCFs: 2 Families/);
    for (const html of [skipped, ran]) assert.deepStrictEqual(empties(html), []);
  });

  it('says nothing of the rule that skips BiG-SCAPE for a Gene Prediction input on the network, the Dashboard and the Explorer, apart from two words in the tile (T616, T630)', async () => {
    // the REAL record of a consolidation of a Gene Prediction input (`bigscapeStep0.records.json`, kept equal to the code by tests/test_step0_skips_bigscape.py) in place of the `--skip-bigscape` one
    const step0 = JSON.parse(fs.readFileSync(path.join(here, 'bigscapeStep0.records.json'), 'utf-8')).metadata_bigscape;
    const withRule = () => {
      const report = dataset('nobigscape');
      report.metadata.bigscape = structuredClone(step0);
      return report;
    };
    const net = await network(withRule());
    const text = textOf(net);
    assert.ok(!text.includes(step0.reason), 'board decision 73: the rule is not recited on the page (the report records it)');
    assert.match(text, /No Gene Cluster Families/);
    assert.match(text, /BiG-SCAPE skipped\./);
    assert.match(net, /data-testid="gcf-no-families"/);
    assert.doesNotMatch(text, /--skip-bigscape/);
    const home = await dashboard(withRule());
    assert.strictEqual(rowText(home, 'bigscape'), null, 'a skip is no failure: no row');
    assert.match(textOf(home), /BiG-SCAPE skipped/);
    assert.ok(!textOf(home).includes(step0.reason));
    const grid = await explorer(withRule());
    assert.doesNotMatch(textOf(grid), /GCF ID \(BiG-SCAPE\)\s+Skipped|BiG-SCAPE is not run on a Gene Prediction input/);
    for (const html of [net, home, grid]) assert.deepStrictEqual(empties(html), []);
  });

  it('says one line on the Starship Machinery tab when starfish gave no captain, keeps the line of an asked-for starfish that left no output, and draws the captains when it did (T629)', async () => {
    const starship = (name, n = 1) => tab('StarshipMachineryTab.tsx', 'StarshipMachineryTab', dataset(name), bgcIn(name, n));
    const minimal = await starship('minimal');
    assert.match(minimal, /data-testid="starship-machinery-line"/);
    assert.strictEqual(textOf(minimal).trim(), 'No Starship machinery recorded for this cluster.');
    assert.doesNotMatch(minimal, /<table|starfish-state-statement|Nearest candidate captain/);
    assert.doesNotMatch(textOf(minimal), /Starship element context|Not computed\. starfish delimits|starfish: starfish is not in this report/, 'no explanation of what starfish is or is not');
    // a job that did not ask for starfish says the same one line, never "was not asked for"
    const web = textOf(await starship('webjob'));
    assert.strictEqual(web.trim(), 'No Starship machinery recorded for this cluster.');
    assert.doesNotMatch(web, /was not asked for/);
    // a job that asked for starfish and holds no output of it keeps one short line (a tool that failed is named)
    const notFound = textOf(await starship('webjob_notfound'));
    assert.strictEqual(notFound.trim(), 'starfish was asked for, and the report holds no output of it.');
    const full = await starship('full');
    const captains = (dataset('full').starfish_captains ?? []).filter((c) => c.contig === bgcIn('full', 1).scaffold);
    assert.ok(captains.length > 0, 'the real dataset has captains on this contig');
    assert.match(full, /<table/);
    assert.strictEqual((full.match(/data-testid="starship-captain-row"/g) || []).length, captains.length, 'every captain of the contig is a row');
    const fullText = textOf(full);
    for (const captain of captains) assert.ok(fullText.includes(captain.gene_id), `${captain.gene_id} is listed`);
    assert.doesNotMatch(fullText, /Nearest candidate captain|FunSuite measures the gap|Captain family: best|Not computed\. starfish delimits/, 'no paragraph of method or explanation');
    for (const html of [minimal, full]) assert.deepStrictEqual(empties(html), []);
  });

  it('lists on the Step 1 tab no tool that gave the cluster no prediction and no tool the dataset holds nothing of, and keeps one line for a tool that left no output (T629)', async () => {
    const html = await tab('ToolConsensusMatrix.tsx', 'ToolConsensusMatrix', dataset('full'), bgcIn('full', 2));
    const text = textOf(html);
    assert.doesNotMatch(text, /Mining tools that gave this cluster no prediction|No prediction here|Not in this report|It ran on this sample/);
    assert.doesNotMatch(html, /data-testid="mining-calls-note"/);
    assert.doesNotMatch(text, /A tool score is the number that tool itself recorded/, 'no paragraph under the table');
    assert.deepStrictEqual(empties(html), []);
    const notFound = await tab('ToolConsensusMatrix.tsx', 'ToolConsensusMatrix', dataset('webjob_notfound'), bgcIn('webjob_notfound', 1));
    assert.match(notFound, /data-testid="mining-calls-note"/);
    assert.match(notFound, /data-state="not_found"/);
    assert.deepStrictEqual(empties(notFound), []);
  });

  it('says one line on the synteny tab of a locus with no MIBiG hit, whatever the search\'s state, and carries the state as an attribute (T629)', async () => {
    const line = 'No MIBiG hit is recorded for this locus.';
    const made = await tab('SyntenyTab.tsx', 'SyntenyTab', dataset('full'), bgcIn('full', 1));
    assert.strictEqual(textOf(made).trim(), line);
    assert.match(made, /data-search-state="ran"/);
    const skipped = await tab('SyntenyTab.tsx', 'SyntenyTab', dataset('nomibig'), bgcIn('nomibig', 1));
    assert.strictEqual(textOf(skipped).trim(), line);
    assert.match(skipped, /data-search-state="skipped"/);
    assert.doesNotMatch(textOf(skipped), /MIBiG Search Skipped|was not made|skipped on request/);
    const old = await tab('SyntenyTab.tsx', 'SyntenyTab', dataset('old'), bgcIn('old', 1));
    assert.strictEqual(textOf(old).trim(), line);
    for (const html of [made, skipped, old]) assert.deepStrictEqual(empties(html), []);
  });

  it('says one line for a cluster with no gene record and draws no table, and a search that matched nothing says so (T629: the gene table is BGC Annotate\'s)', async () => {
    const report = dataset('full');
    const bgc = { ...bgcIn('full', 1), genes: [] };
    const props = { bgc, states: ANNOTATE_STATES_NOT_RECORDED_VIEW, secretion: secretionRecord({}), servedSampleId: null, selectedGene: null, onSelectGene: () => {} };
    const html = await render('components/annotation/GeneRoleTable.tsx', 'GeneRoleTable', props, contextOf(report));
    assert.match(html, /data-testid="no-genes"/);
    assert.match(textOf(html), /No gene records for /);
    assert.doesNotMatch(html, /<table/);
    assert.deepStrictEqual(empties(html), []);
  });

  it('draws every page and tab of every dataset with no empty component and none of the sentences it replaced', async () => {
    for (const name of Object.keys(miningScenarios).concat(['webjob', 'webjob_notfound', 'webjob_nomibig_noparams'])) {
      const report = dataset(name, name === 'full' ? 'cfok' : null);
      for (const [label, html] of [
        ['dashboard', await dashboard(report)],
        ['explorer', await explorer(report)],
        ['network', await network(report)],
      ]) {
        assert.deepStrictEqual(empties(html), [], `${name} ${label}`);
        noLegacy(html, `${name} ${label}`);
      }
      for (const b of report.bgcs) {
        for (const [file, comp] of [['StarshipMachineryTab.tsx', 'StarshipMachineryTab'], ['ToolConsensusMatrix.tsx', 'ToolConsensusMatrix'], ['SyntenyTab.tsx', 'SyntenyTab']]) {
          const html = await tab(file, comp, report, b);
          assert.deepStrictEqual(empties(html), [], `${name} ${b.consolidated_id} ${comp}`);
          noLegacy(html, `${name} ${b.consolidated_id} ${comp}`);
        }
      }
    }
  });
});

describe('The detector of the BGC Mining states can fail: the sentences and the empty shapes it names (T431)', () => {
  it('finds a matrix card with only its sentence, a header-only table, and a bare dash standing for a tool\'s state', () => {
    const card = (inner) => `<div class="rounded-2xl border border-slate-200 p-5">${inner}</div>`;
    assert.ok(emptyComponents(card('<h3>Multi-Tool Consensus Overlap Matrix</h3>')).length > 0);
    assert.ok(emptyComponents('<table><thead><tr><th scope="col">GCF ID</th></tr></thead><tbody></tbody></table>').length > 0);
    assert.ok(emptyComponents('<ul class="space-y-2"></ul>').length > 0);
    assert.deepStrictEqual(emptyComponents(card('<h3>BGC Mining tools</h3><p>MIBiG search: Skipped</p>')), []);
  });
});

// T452 (audit C19, Q9.4): each step says its recorded status level. The records are the real `step_status` the real steps wrote for the Af293 tree of the audit
// (`stepStatus.records.json`, see `stepStatus.test.mjs`); the components are rendered through Vite and read for what a person sees.
describe('each step page and the Progress page say the recorded status level, a REST result is labelled, and nothing is drawn empty (T452)', () => {
  const statusRecords = JSON.parse(fs.readFileSync(path.join(here, 'stepStatus.records.json'), 'utf-8'));
  const NOTE = 'components/common/StepStatusNote.tsx';
  const panel = (statusByStep, step) => render(NOTE, 'StepStatusPanel', { report: { metadata: { step_status: statusByStep } }, step }, null);
  const textOf = (html) => fullText(parseHtml(html)).replace(/\s+/g, ' ');

  it('says Degraded for the audit\'s ClassyFire case: the tool, how many BGCs it answered and the recorded reasons, and nothing about who answered or what was not requested (T630)', async () => {
    const html = await panel({ chemical_classification: statusRecords.af293_degraded_chemical_classification }, 'chemical-classification');
    const text = textOf(html);
    assert.match(html, /data-testid="step-status" data-level="degraded"/);
    assert.match(text, /Chemical Classification status\s*Degraded/);
    assert.match(text, /ClassyFire\s*Failed\s*answered 0 of 4 BGCs/);
    for (const reason of statusRecords.af293_degraded_chemical_classification.tools.find((t) => t.tool === 'classyfire').reasons) {
      assert.ok(text.includes(reason.reason), 'the reason the step recorded, verbatim');
    }
    assert.doesNotMatch(text, /Answered every eligible item|Not requested: BGC-MAC, CHAMOIS|The run did not ask for/);
    assert.deepStrictEqual(emptyComponents(html), []);
    // a page that says the failures itself (the Discovery page's tool panel) asks for the line without the reasons
    const brief = await render(NOTE, 'StepStatusPanel', { report: { metadata: { step_status: { chemical_classification: statusRecords.af293_degraded_chemical_classification } } }, step: 'chemical-classification', reasons: false }, null);
    assert.match(textOf(brief), /ClassyFire\s*Failed\s*answered 0 of 4 BGCs/);
    assert.ok(!textOf(brief).includes(statusRecords.af293_degraded_chemical_classification.tools.find((t) => t.tool === 'classyfire').reasons[0].reason));
  });

  it('says Degraded for the real Chemical Structure and Bioactivity & Properties runs, with their own tools and reasons', async () => {
    const structure = textOf(await panel({ chemical_structure: statusRecords.af293_degraded_chemical_structure }, 'chemical-structure'));
    assert.match(structure, /Chemical Structure status\s*Degraded/);
    assert.match(structure, /RiPP precursor hunter\s*Failed\s*answered 0 of 2 BGCs/);
    assert.match(structure, /RiPP precursor search not run, no antiSMASH region GenBank to read/);
    assert.doesNotMatch(structure, /Answered every eligible item/);
    const bio = textOf(await panel({ bioactivity_properties: statusRecords.af293_degraded_bioactivity_properties }, 'bioactivity-properties'));
    assert.match(bio, /Bioactivity & Properties status\s*Degraded/);
    assert.match(bio, /Deep-PK\s*Failed\s*answered 0 of 4 BGCs/);
    assert.match(bio, /Connection refused/);
  });

  it('draws nothing for a step whose every asked tool answered: no chip, no sentence, no list of the tools that answered (T630, board decision 73)', async () => {
    for (const [key, step] of [
      ['af293_complete_chemical_classification', 'chemical-classification'],
      ['af293_complete_bgc_annotate', 'bgc-annotate'],
      ['af293_complete_bgc_mining', 'bgc-mining'],
    ]) {
      const snake = step.replace(/-/g, '_');
      const html = await panel({ [snake]: statusRecords[key] }, step);
      assert.strictEqual(html, '', `${key}: a step that completed says nothing`);
    }
  });

  it('says nothing for a step the dataset holds no level of, and never makes one up (T630)', async () => {
    const html = await panel({ chemical_classification: statusRecords.af293_degraded_chemical_classification }, 'bgc-annotate');
    assert.strictEqual(html, '');
    const none = await render(NOTE, 'StepStatusPanel', { report: { metadata: {} }, step: 'chemical-structure' }, null);
    assert.strictEqual(none, '');
  });

  it('labels a REST service\'s result non-reproducible in one short plain line with its answers, hashes and version, the full note and the Server header being its tooltip', async () => {
    const status = JSON.parse(JSON.stringify(statusRecords.af293_degraded_chemical_classification));
    const classyfire = status.tools.find((t) => t.tool === 'classyfire');
    const note = "REST service: the answer depends on the server's data at the time of the request and cannot be reproduced; response_sha256 identifies the response FunSuite received.";
    classyfire.rest = {
      reproducible: false,
      service: 'ClassyFire',
      answers: 3,
      answers_with_hash: 2,
      service_versions: ['2.1'],
      server_headers: ['waitress'],
      sources: ['https://cfb.fiehnlab.ucdavis.edu'],
      note,
    };
    const html = await panel({ chemical_classification: status }, 'chemical-classification');
    const text = textOf(html);
    assert.match(html, /data-testid="rest-label"/);
    assert.match(text, /ClassyFire: online service, not reproducible \(3 answers, 2 with a response hash; service version 2\.1\)/);
    assert.ok(!text.includes('Server header'), 'the server\'s own header is not in the line (T768)');
    assert.ok(html.includes(`title="${`${note} Server header: waitress.`.replace(/&/g, '&amp;').replace(/'/g, '&#x27;')}"`), 'the whole note and the Server header are the tooltip');
    assert.ok(!text.includes('response_sha256 identifies the response FunSuite received'), 'not a sentence of the page (board decision 73)');
    // a step that completed still labels the REST service it used, in the same line and nothing else
    const complete = JSON.parse(JSON.stringify(statusRecords.af293_complete_chemical_classification));
    complete.tools.find((t) => t.tool === 'classyfire').rest = classyfire.rest;
    const only = await panel({ chemical_classification: complete }, 'chemical-classification');
    assert.match(textOf(only), /^ClassyFire: online service, not reproducible \(3 answers, 2 with a response hash; service version 2\.1\)$/);
    // every answer carries a hash: "all", not "3 answers, 3" (T768, the review of 2026-11-08, Deep-PK)
    complete.tools.find((t) => t.tool === 'classyfire').rest = { ...classyfire.rest, answers_with_hash: 3, service_versions: [], server_headers: ['nginx/1.31.0'] };
    assert.match(textOf(await panel({ chemical_classification: complete }, 'chemical-classification')), /^ClassyFire: online service, not reproducible \(3 answers, all with a response hash\)$/);
    assert.doesNotMatch(only, /data-testid="step-status"/);
  });

  it('draws the Progress stage line: the level chip and the sentence, one plain line for a stage that ended with no recorded level, and nothing before it ends', async () => {
    const line = (status, finished) => render(NOTE, 'StageStatusLine', { title: 'Chemical Classification', status, finished }, null);
    const degraded = await line(statusRecords.af293_degraded_chemical_classification, true);
    assert.match(degraded, /data-testid="stage-status" data-level="degraded"/);
    assert.match(textOf(degraded), /Chemical Classification status\s*Degraded\s*ClassyFire answered 0 of 4 BGCs/);
    assert.deepStrictEqual(emptyComponents(degraded), []);
    assert.match(await line(null, true), /data-testid="stage-status-not-recorded"/);
    assert.strictEqual(await line(null, false), '');
    const chip = await render(NOTE, 'StepStatusChip', { level: 'failed', compact: true }, null);
    assert.match(chip, />Failed<\/span>/);
    assert.doesNotMatch(chip, /<svg/, 'a compact chip has no icon');
    assert.match(await render(NOTE, 'StepStatusChip', { level: 'complete' }, null), /<svg[^>]*aria-hidden="true"/);
  });
});

// T462 (board decision 57): a ClassyFire class that is of the compound without stereochemistry says so, wherever a ClassyFire class is shown. The records are the real
// `ChemicalClassification` records of `classyfireMatch.records.json` (see `classyfireMatch.test.mjs`); the components are rendered through Vite and read for what a person sees.
describe('a ClassyFire class of the compound without stereochemistry says so where it is shown, and nothing is drawn empty (T462)', () => {
  const matchRecords = JSON.parse(fs.readFileSync(path.join(here, 'classyfireMatch.records.json'), 'utf-8'));
  const TREE = 'components/classification/CompoundClassesTable.tsx';
  const TAB = 'components/classification/ClassificationTab.tsx';
  const GALLERY = 'components/discovery/MoleculeGallery.tsx';
  const STATUS = 'components/common/StepStatusNote.tsx';
  const SENTENCE = "ClassyFire's class of the compound without stereochemistry (the service has no entry for this stereoisomer)";
  const textOf = (html) => fullText(parseHtml(html)).replace(/\s+/g, ' ');
  const clone = (value) => JSON.parse(JSON.stringify(value));
  const tree = async (classification) => {
    const { classificationTableView } = await load('utils/curatedClassification.ts');
    return render(TREE, 'CompoundClassesTable', { view: classificationTableView(classification) }, null);
  };
  /** The assembled BGC of the T430 tree (a real Chemical Structure record with its SMILES), carrying the real Chemical Classification record under test. */
  const bgcWith = (classification) => ({ ...sBgc('mapok', ASSEMBLED), chemical_classification: classification });

  it('the table marks a class of the compound without stereochemistry with a dagger, says the sentence once under it and keeps both InChIKeys, beside the labels exactly as ClassyFire returned them', async () => {
    for (const name of ['stereo_free', 'stereo_free_second']) {
      const rec = matchRecords[name];
      const html = await tree(rec);
      const text = textOf(html);
      assert.match(html, /data-testid="classyfire-stereo-free-note"/, name);
      assert.strictEqual(text.split(SENTENCE).length - 1, 1, `${name}: the one sentence, once under the table`);
      assert.ok(html.includes(`<sup title="${SENTENCE.replace("'", '&#x27;')}. `), `${name}: and in the dagger's title`);
      assert.ok(html.includes(`Asked for ${rec.metadata.classyfire.inchikey}; ClassyFire answered ${rec.metadata.classyfire.entity_inchikey}.`), `${name}: both keys, in the dagger's title`);
      assert.ok(text.includes([rec.classyfire_superclass, rec.classyfire_class, rec.classyfire_subclass].join(' / ')), `${name}: the labels as returned`);
      assert.deepStrictEqual(emptyComponents(html), [], name);
    }
  });

  it('an exact answer is not flagged and a report written before T462 says nothing of the match; no answer draws no ClassyFire label (T629, decision 73)', async () => {
    for (const name of ['exact', 'before_t462']) {
      const html = await tree(matchRecords[name]);
      assert.doesNotMatch(html, /classyfire-stereo-free-note|classyfire-match-|<sup/, name);
      assert.ok(!textOf(html).includes('stereochemistry'), name);
      assert.ok(!textOf(html).includes('does not record how ClassyFire matched'), name);
      assert.ok(!textOf(html).includes('exact InChIKey'), name);
      assert.deepStrictEqual(emptyComponents(html), [], name);
    }
    const none = await tree(matchRecords.no_answer);
    assert.doesNotMatch(none, /classyfire-stereo-free-note/);
    assert.match(textOf(none), /Cyclic peptides\s+—/, 'the NP-Classifier answer is the row, ClassyFire\'s cell is a dash');
    assert.match(none, /<span class="sr-only">no label<\/span>/, 'with its words for a screen reader');
    assert.deepStrictEqual(emptyComponents(none), []);
  });

  it('the Chemical Classification tab of the BGC draws the same footnote under its table', async () => {
    const html = await render(TAB, 'ClassificationTab', { bgc: bgcWith(matchRecords.stereo_free) }, null);
    assert.match(html, /data-testid="classyfire-stereo-free-note"/);
    assert.ok(textOf(html).includes(SENTENCE));
    assert.deepStrictEqual(emptyComponents(html), []);
    const exact = await render(TAB, 'ClassificationTab', { bgc: bgcWith(matchRecords.exact) }, null);
    assert.doesNotMatch(exact, /classyfire-stereo-free-note/);
  });

  it('the molecule gallery says it only under a class that is ClassyFire\'s and of the compound without stereochemistry', async () => {
    const gallery = (classification) => render(GALLERY, 'MoleculeGallery', { bgcs: [bgcWith(classification)], onInspectBgc: () => {} }, null);
    const onlyClassyFire = clone(matchRecords.stereo_free);
    onlyClassyFire.npclassifier_class = null;
    const flagged = await gallery(onlyClassyFire);
    assert.match(flagged, /data-testid="gallery-stereo-free-class"/);
    assert.ok(textOf(flagged).includes(SENTENCE));
    assert.deepStrictEqual(emptyComponents(flagged), []);
    // NP-Classifier's class is the one the tile prints: the sentence is not about it
    assert.doesNotMatch(await gallery(matchRecords.stereo_free), /gallery-stereo-free-class/);
    const exact = clone(matchRecords.exact);
    exact.npclassifier_class = null;
    assert.doesNotMatch(await gallery(exact), /gallery-stereo-free-class/);
    const older = clone(matchRecords.before_t462);
    older.npclassifier_class = null;
    assert.doesNotMatch(await gallery(older), /gallery-stereo-free-class/);
  });

  it('the step status counts the answers as answered and prints the caveat under the level, in the words the step recorded', async () => {
    const status = matchRecords.step_status_flat;
    const cf = status.tools.find((t) => t.tool === 'classyfire');
    assert.strictEqual(cf.state, 'degraded');
    assert.strictEqual(cf.answered, 2);
    assert.strictEqual(cf.caveat, `${SENTENCE}: 2 of 2 BGCs with a ClassyFire answer.`);
    assert.ok(status.summary.includes(cf.caveat), 'the step\'s own sentence says it');
    const html = await render(STATUS, 'StepStatusPanel', { report: { metadata: { step_status: { chemical_classification: status } } }, step: 'chemical-classification' }, null);
    assert.match(html, /data-testid="step-status-caveat"/);
    assert.ok(textOf(html).includes(cf.caveat));
    assert.deepStrictEqual(emptyComponents(html), []);
    // a status with no caveat (the live run: the origin held the exact entities) draws none
    const live = await render(STATUS, 'StepStatusPanel', { report: { metadata: { step_status: { chemical_classification: matchRecords.step_status_live } } }, step: 'chemical-classification' }, null);
    assert.doesNotMatch(live, /step-status-caveat/);
  });
});

// T451 (audit C12, decision 56): one genome reports MIBiG reference families, never GCFs. The record is the REAL consolidation of this branch over the
// real Af293 Step 1 output (`funsuite consolidate` with BiG-SCAPE 2.0.3 and the pinned antiSMASH-processed MIBiG 4.0 set really run: 123 staged records,
// 2,632 MIBiG entries, 835 s), its nine BGCs of NC_007199.1, genes cut to the first three of each BGC, the `all_genes` lists dropped and the scratch path of
// the tree read `results/NC_007199.1`; nothing else is edited (`bigscapeReference.records.json`). The older report is the `full` scenario of T431: a real
// consolidation of one genome made before T451, which holds `gcf_id` families and none of the new fields.
import { scenarios as bigscapeScenarios } from './miningScenarios.mjs';
import {
  bgcsWithReferenceFamily,
  noReferenceFamilyWords,
  readBigscapeMetadata,
  referenceFamilyView,
  referenceRun,
  referenceRunSummary,
  singleGenomeRun,
} from '../utils/bigscapeNetwork.ts';
import { miningToolState, noGcfWords } from '../utils/toolStates.ts';

describe('one genome shows the MIBiG reference families in place of GCFs, and an older report is drawn as recorded (T451)', () => {
  const one = () => structuredClone(JSON.parse(fs.readFileSync(path.join(here, 'bigscapeReference.records.json'), 'utf-8')));
  const older = () => structuredClone(bigscapeScenarios.full);
  const contextOf = (report) => ({
    report, filteredBgcs: report.bgcs, selectedBgc: report.bgcs[0], availableSamples: [], isLoading: false, searchQuery: '', scaffoldFilter: 'All', classFilter: 'All', tierFilter: 'All',
    minSimilarity: 0, setSearchQuery: () => {}, setScaffoldFilter: () => {}, setClassFilter: () => {}, setTierFilter: () => {}, setMinSimilarity: () => {}, resetFilters: () => {}, setSelectedBgcId: () => {}, loadSampleById: () => {},
  });
  const page = (file, name, report) => render(`pages/${file}`, name, { navigate: () => {} }, contextOf(report));
  const text = (html) => fullText(parseHtml(html));

  it('reads the run: one genome, no gcf_id, the MIBiG release and the BGCs that have a reference family', () => {
    const report = one();
    const run = readBigscapeMetadata(report);
    assert.deepStrictEqual(singleGenomeRun(run), { reason: run.gcf_reason });
    assert.match(singleGenomeRun(run).reason, /one genome/);
    const ref = referenceRun(run);
    assert.deepStrictEqual([ref.version, ref.cutoff, ref.bgcsWithFamily, ref.entries], ['4.0', 0.3, 15, 16]);
    assert.match(referenceRunSummary(run), /^15 BGCs with a MIBiG 4\.0 reference family \(cutoff 0\.3\)$/);
    const withFamily = bgcsWithReferenceFamily(report.bgcs);
    assert.deepStrictEqual(withFamily.map((r) => r.bgcId), ['BGC_045_NC_007199.1', 'BGC_046_NC_007199.1']);
    const gt = withFamily[0].family;
    assert.strictEqual(gt.mibigVersion, '4.0');
    assert.strictEqual(gt.method, 'upstream:big-scape@2.0.3');
    assert.deepStrictEqual(gt.entries.map((e) => [e.accession, e.distance, e.viaTools]), [['BGC0000355', 0.01, ['antiSMASH_8']]]);
    assert.strictEqual(referenceFamilyView(report.bgcs[0]), null);
    assert.ok(report.bgcs.every((b) => !b.gcf_id), 'no BGC of one genome carries a gcf_id');
    assert.deepStrictEqual(noReferenceFamilyWords(run).word, 'None');
    assert.match(noReferenceFamilyWords(run).title, /compared with MIBiG 4\.0 and no entry shares a family with this BGC at cutoff 0\.3/);
    assert.deepStrictEqual(noReferenceFamilyWords(null), { word: 'Not recorded', title: 'This dataset does not record that BiG-SCAPE compared with MIBiG references.' });
  });

  it('reads an older report as recorded: its gcf_id families stand, and nothing of the new record is inferred', () => {
    const report = older();
    const run = readBigscapeMetadata(report);
    assert.strictEqual(singleGenomeRun(run), null);
    assert.strictEqual(referenceRun(run), null);
    assert.strictEqual(referenceRunSummary(run), null);
    assert.deepStrictEqual(bgcsWithReferenceFamily(report.bgcs), []);
    assert.ok(report.bgcs.some((b) => b.gcf_id), 'the older report holds gcf_id families');
    assert.strictEqual(noGcfWords(report).word, 'Unclustered', 'a singleton of an older report keeps its word');
  });

  it('says the single-genome BiG-SCAPE row in the dataset\'s own terms and never as a family count', () => {
    const state = miningToolState(one(), 'bigscape');
    assert.strictEqual(state.kind, 'ran');
    assert.match(state.produced, /15 BGCs with a MIBiG 4\.0 reference family \(cutoff 0\.3\), one genome: no GCFs reported/);
    assert.doesNotMatch(state.produced, /famil(?:y|ies), cutoff/);
    const words = noGcfWords(one());
    assert.strictEqual(words.word, 'One genome');
    assert.strictEqual(words.title, readBigscapeMetadata(one()).gcf_reason);
  });

  it('draws the network page of one genome as its heading plus the reference families, with no canvas, no explanation and no empty table (T630)', async () => {
    const report = one();
    const html = await page('NetworkPage.tsx', 'NetworkPage', report);
    assert.match(html, /data-testid="gcf-no-families"/);
    assert.ok(!text(html).includes(readBigscapeMetadata(report).gcf_reason), 'board decision 73: the producer\'s explanation is not recited on the page');
    assert.doesNotMatch(text(html), /A shared family is BiG-SCAPE's similarity of domain content/);
    assert.match(html, /data-testid="reference-family-table"/);
    assert.match(text(html), /MIBiG 4\.0 reference families at cutoff 0\.3: 2 BGCs/);
    assert.match(text(html), /BGC0000355/);
    assert.match(text(html), /BGC0000129/);
    assert.doesNotMatch(html, /aria-label="GCF network:/, 'no network canvas for no family');
    assert.doesNotMatch(text(html), /every BGC is a singleton/);
    assert.deepStrictEqual(emptyComponents(html), []);
    // a run that compared with references and found none says it in one sentence, never an empty table
    const none = one();
    for (const b of none.bgcs) b.reference_family = null;
    const noneHtml = await page('NetworkPage.tsx', 'NetworkPage', none);
    assert.match(noneHtml, /data-testid="reference-family-none"/);
    assert.doesNotMatch(noneHtml, /<table/);
    assert.deepStrictEqual(emptyComponents(noneHtml), []);
  });

  it('replaces the GCF ID column of the Explorer by the MIBiG reference family column, and keeps an older report\'s GCF ID column', async () => {
    const html = await page('ExplorerPage.tsx', 'ExplorerPage', one());
    const heads = [...html.matchAll(/<th scope="col"[^>]*>([^<]*)<\/th>/g)].map((m) => m[1].trim());
    assert.ok(heads.includes('MIBiG reference family') && !heads.includes('GCF ID'), JSON.stringify(heads));
    assert.match(html, /data-testid="reference-family-cell"/);
    assert.match(text(html), /BGC0000355 distance 0\.01 · FAM_/);
    assert.match(text(html), /None/, 'a BGC with no reference family says None');
    assert.ok(!text(html).includes(readBigscapeMetadata(one()).gcf_reason), 'no note above the table explains why the GCF ID column is not drawn (T630)');
    assert.doesNotMatch(html, /data-testid="explorer-states-note"/);
    assert.deepStrictEqual(emptyComponents(html), []);
    const old = await page('ExplorerPage.tsx', 'ExplorerPage', older());
    const oldHeads = [...old.matchAll(/<th scope="col"[^>]*>([^<]*)<\/th>/g)].map((m) => m[1].trim());
    assert.ok(oldHeads.includes('GCF ID') && !oldHeads.includes('MIBiG reference family'), JSON.stringify(oldHeads));
  });

  it('counts the reference families on the Dashboard instead of GCFs for one genome, and draws an older report as it always did', async () => {
    const html = await page('DashboardPage.tsx', 'DashboardPage', one());
    assert.match(text(html), /15 BGCs with a MIBiG 4\.0 reference family \(cutoff 0\.3\)/);
    assert.doesNotMatch(text(html), /no GCFs for one genome/, 'the tile says what it counted, not why there are no GCFs (T630)');
    assert.doesNotMatch(text(html), /BiG-SCAPE GCFs? \(cutoff/);
    const old = await page('DashboardPage.tsx', 'DashboardPage', older());
    assert.match(text(old), /BiG-SCAPE GCFs? \(cutoff 0\.3\)/);
    assert.deepStrictEqual(emptyComponents(html), []);
  });
});

describe('the BGC Annotate tab, the evidence drawer and the gene panel show the localization set, the partial-sequence flag and the secretion class (T505)', () => {
  // T505 (spec §14.10): the real components, rendered over the real dataset of Af293 (`localizationSecretion.records.json`: BGC_038, BGC_043 and BGC_044
  // of chromosome 6 and the one ER-retention gene of chromosome 1, with the run's own `metadata`) and over the real report of vocabulary 1.5.0 (the
  // `normal` scenario of `annotateStates.scenarios.json`). A state no real tree holds (SignalP not requested, a Plastid-only call) is DERIVED from a
  // real record, and says so. Decision 52: no component is drawn empty, and a value that is not recorded says so.
  const LOC = JSON.parse(fs.readFileSync(path.join(here, 'localizationSecretion.records.json'), 'utf-8'));
  const OLD = JSON.parse(fs.readFileSync(path.join(here, 'annotateStates.scenarios.json'), 'utf-8')).normal;
  const copy = (value) => JSON.parse(JSON.stringify(value));
  const bgcOf = (id) => copy(LOC.bgcs.find((b) => b.consolidated_id.startsWith(id)));
  const contextFor = (metadata, bgcs) => ({
    report: { sample_id: 'GCF_000002655.1', organism: 'Aspergillus fumigatus Af293', taxonomy: [], bgcs, tools_detected: [], metadata },
    availableSamples: [],
    isLoading: false,
    servedSampleId: 'GCF_000002655.1',
    setSelectedBgcId: () => {},
    loadSampleById: () => {},
  });
  const flat = (html) => fullText(parseHtml(html)).replace(/\s+/g, ' ').replace(/ ([:.,;)])/g, '$1').replace(/\( /g, '(');
  const tab = (bgc, metadata = LOC.metadata, selected = null) =>
    render('components/annotation/BgcAnnotationPanel.tsx', 'BgcAnnotationPanel', { bgc, selectedGene: selected, onSelectGene: () => {} }, contextFor(metadata, [bgc]));
  /** The text of one gene's row of the BGC Annotate tab's table. */
  const rowOf = (html, tag) => {
    const chunk = html.split('<tr data-testid="gene-role-row">').find((part, at) => at > 0 && part.slice(0, 400).includes(`>${tag}<`));
    assert.ok(chunk, `the table has a row for ${tag}`);
    return flat(chunk.slice(0, chunk.indexOf('</tr>')));
  };
  const geneOf = (bgc, tag) => bgc.genes.find((g) => g.locus_tag === tag);

  it('the table says the top label and the set, "From N% of the sequence" for a call from under half, and the class with its reason, over the real genes of BGC_043', async () => {
    const bgc = bgcOf('BGC_043');
    const html = await tab(bgc);
    // T629: localization and secretion are one cell; the secretion class is its chip, the reasons are in the evidence drawer
    assert.match(html, /<th scope="col" class="py-2">Localization and secretion<\/th>/);
    assert.doesNotMatch(html, />Secretion<\/th>/);
    const partial = rowOf(html, 'AFUA_6G08420');
    assert.match(partial, /Nucleus Called: Cytoplasm; Nucleus From 48% of the sequence 0 TM segments Not secreted/);
    assert.match(rowOf(html, 'AFUA_6G08520'), /Cytoplasm From 47% of the sequence/);
    assert.doesNotMatch(rowOf(html, 'AFUA_6G08430'), /From \d+%|Partial/, 'a call from the whole protein says nothing of a share in the table');
    assert.strictEqual([...html.matchAll(/data-testid="localization-partial"/g)].length, 2, 'two genes of the cluster are partial');
    const helix = rowOf(html, 'AFUA_6G08630');
    assert.match(helix, /Mitochondrion/);
    assert.match(helix, /Signal peptide retained/);
    assert.doesNotMatch(helix, /a transmembrane helix starts after the signal peptide/, 'the reasons are the drawer\'s (T629)');
    const gpi = rowOf(html, 'AFUA_6G08510');
    assert.match(gpi, /Extracellular .*Signal peptide retained/, 'Extracellular is no secretion call: the class beside it says what it is');
    assert.deepStrictEqual(emptyComponents(html), []);
    // the cell says the class in words, never colour alone: the chip is its words
    assert.match(html, /data-testid="secretion-class" data-class="sp_retained"[^>]*>Signal peptide retained<\/span>/);
  });

  it('says DeepLoc Extracellular apart from the classical class, and the several labels of a call with their alphabetical set (BGC_044)', async () => {
    const html = await tab(bgcOf('BGC_044'));
    assert.match(rowOf(html, 'AFUA_6G09470'), /Nucleus Called: Cytoplasm; Extracellular; Nucleus .*DeepLoc Extracellular only/);
    assert.match(rowOf(html, 'AFUA_6G09540'), /Extracellular .*Classical secretion/);
    assert.doesNotMatch(rowOf(html, 'AFUA_6G09470'), /reported apart/, 'the explanation is the drawer\'s');
    assert.deepStrictEqual(emptyComponents(html), []);
  });

  it('the table of the BGC Annotate tab has the five columns of T629 over the real genes of BGC_044: the product, the role and the level in one cell, the class and the integrity in one, and no Flags column', async () => {
    const bgc = bgcOf('BGC_044');
    const html = await tab(bgc);
    const heads = [...html.matchAll(/<th scope="col"[^>]*>([^<]*)<\/th>/g)].map((m) => m[1]);
    assert.deepStrictEqual(heads, ['Gene', 'Product', 'Role and level', 'Protein class and integrity', 'Localization and secretion']);
    assert.strictEqual([...html.matchAll(/data-testid="gene-role-row"/g)].length, bgc.genes.length);
    assert.strictEqual([...html.matchAll(/data-testid="gene-product-name"/g)].length, bgc.genes.length, 'every gene has a product cell');
    // role and level share one cell: the first row's third cell holds the role chip and the level badge and nothing else
    const first = html.split('<tr data-testid="gene-role-row">')[1];
    const cells = first.slice(0, first.indexOf('</tr>')).split(/<td /).slice(1);
    assert.match(cells[1], /data-testid="annotation-role-chip"[^]*data-testid="evidence-level-badge"/);
    assert.doesNotMatch(cells[1], /Integrity|TM segments|secretion/i);
    // the integrity is written whenever a residue check assessed it (competent, truncated model, degraded) and for no other gene
    const assessed = bgc.genes.filter((g) => ['competent', 'degraded', 'truncated_model'].includes(g.annotation.integrity));
    assert.ok(assessed.length > 0, 'the real cluster has genes whose integrity was assessed');
    assert.strictEqual([...html.matchAll(/data-testid="gene-integrity"/g)].length, assessed.length);
    for (const gene of assessed) assert.match(rowOf(html, gene.locus_tag), /Integrity: /);
    const notAssessed = bgc.genes.find((g) => g.annotation.integrity === 'not_assessed');
    assert.doesNotMatch(rowOf(html, notAssessed.locus_tag), /Integrity/);
    assert.doesNotMatch(html, />Flags<\/th>|data-testid="gene-flags"/);
    assert.deepStrictEqual(emptyComponents(html), []);
  });

  it('the drawer of a GPI-anchored gene says the proxy\'s reading and use, and how it was measured behind a disclosure', async () => {
    const bgc = bgcOf('BGC_043');
    const html = await tab(bgc, LOC.metadata, geneOf(bgc, 'AFUA_6G08510'));
    const t = flat(html);
    assert.match(t, /Localization and transmembrane segments Top label: Extracellular Read by DeepLoc: 100% of the sequence 0 transmembrane segments/);
    assert.match(t, /Classical secretion Rule BA-25 Signal peptide retained gpi_anchor_proxy: the GPI proxy is positive: a signal peptide and DeepLoc's membrane type Lipid anchor GPI proxy: positive/);
    // T769 (board review of 2026-11-08): the class's meaning, the run's record of the proxy, how it was measured, the optimism caveat and the hint note are the rules document's (rule BA-25), not the drawer's
    assert.doesNotMatch(t, /a signal peptide and a reason|The run recorded|How the GPI proxy was measured|optimistic|A hint from a FunSuite rule|The proxy is a SignalP|Measured: PPV/);
    assert.doesNotMatch(html, /<details/);
    assert.deepStrictEqual(emptyComponents(html), []);
  });

  it('the drawer of a partial call says the share, the Fast model\'s reach and the run\'s own number; of an ER-retention gene says the reason; of several labels says the set', async () => {
    const bgc = bgcOf('BGC_043');
    const partial = flat(await tab(bgc, LOC.metadata, geneOf(bgc, 'AFUA_6G08520')));
    assert.match(partial, /Top label: Cytoplasm Read by DeepLoc: 47% of the sequence Partial sequence/);
    assert.doesNotMatch(partial, /Fast model reads at most|A call is partial when/, 'T769: the Fast model\'s reach and the rule of a partial call are not drawn');
    assert.match(partial, /Classical secretion Rule BA-25 Not secreted/);
    assert.doesNotMatch(partial, /no SignalP signal peptide and no DeepLoc Extracellular call/, 'T769: the class\'s meaning is not drawn');
    const er = bgcOf('BGC_004');
    const erText = flat(await tab(er, LOC.metadata, geneOf(er, 'AFUA_1G15050')));
    assert.match(erText, /Top label: Endoplasmic reticulum/);
    assert.match(erText, /er_retention_signal: the protein ends in an ER-retention signal, \[HKR\]DEL/);
    const many = bgcOf('BGC_044');
    const manyText = flat(await tab(many, LOC.metadata, geneOf(many, 'AFUA_6G09470')));
    assert.match(manyText, /Top label: Nucleus Called: Cytoplasm; Extracellular; Nucleus Read by DeepLoc: 80% of the sequence/);
    assert.doesNotMatch(manyText, /most probable first|Label set, alphabetical|is reported apart from the classical class/, 'T769: the set is said once, and the note on the apart class is not drawn');
    assert.match(manyText, /DeepLoc Extracellular only/);
  });

  it('a report written before the values keeps its localization cell, draws no secretion chip, and says "Not recorded" with its vocabulary in the drawer alone (T629)', async () => {
    const bgc = copy(OLD.bgcs.find((b) => b.consolidated_id.startsWith('BGC_004')));
    const html = await tab(bgc, OLD.metadata);
    assert.doesNotMatch(html, />Secretion<\/th>|data-testid="secretion-class"/);
    const note = 'Not recorded: this report was written under vocabulary 1.5.0, before 1.9.0 added the top label, the label set, the share of the sequence read and the secretion class.';
    assert.ok(!flat(html).includes(note), 'the table says nothing of a value it does not have');
    assert.doesNotMatch(html, /Called:|From \d+%|data-testid="localization-partial"/);
    const first = bgc.genes[0];
    assert.match(rowOf(html, first.locus_tag), new RegExp(first.annotation.localization.replace(/[()]/g, '\\$&')), 'the call the page always showed is still there');
    const openHtml = await tab(bgc, OLD.metadata, first);
    const open = flat(openHtml.slice(openHtml.indexOf('data-testid="annotation-evidence-drawer"')));
    // T769: a value the report did not record is not written anywhere, the drawer included: no "Not recorded", no localization or secretion block without its values
    assert.strictEqual(open.split(note).length, 1, 'the drawer says nothing of the vocabulary');
    assert.doesNotMatch(open, /Not recorded|Classical secretion|Top label|Read by DeepLoc/);
    assert.deepStrictEqual(emptyComponents(html), []);
    assert.deepStrictEqual(emptyComponents(await tab(bgc, OLD.metadata, first)), []);
    // the same report as the server dumps it through the current model: every key present as null, and still "Not recorded", not "SignalP did not run"
    const dumped = copy(bgc);
    for (const g of dumped.genes) Object.assign(g.annotation, { localization_top: null, localization_set: null, localization_fraction_read: null, localization_partial_sequence: null, gpi_proxy: null, secretion_class: null, secretion_reasons: [] });
    const dumpedHtml = await tab(dumped, OLD.metadata);
    assert.doesNotMatch(dumpedHtml, /SignalP did not run|did not run on this gene/);
    const dumpedOpen = await tab(dumped, OLD.metadata, dumped.genes[0]);
    assert.ok(!flat(dumpedOpen.slice(dumpedOpen.indexOf('data-testid="annotation-evidence-drawer"'))).includes(note), 'the drawer says nothing of it');
  });

  it('names SignalP\'s recorded state where it did not run (derived: the real run with SignalP not requested), in the note, and for a gene in the drawer', async () => {
    const metadata = copy(LOC.metadata);
    const run = metadata.bgc_annotate.tool_runs.find((r) => r.annotator === 'localization' && r.tool === 'SignalP');
    Object.assign(run, { status: 'not_requested', reason: 'a reason the report records', tool_version: null, keys_searched: null, keys_with_rows: null });
    const bgc = bgcOf('BGC_043');
    for (const g of bgc.genes) Object.assign(g.annotation, { secretion_class: null, secretion_reasons: [], gpi_proxy: null });
    const html = await tab(bgc, metadata);
    assert.doesNotMatch(html, /data-testid="secretion-class"/);
    assert.doesNotMatch(flat(html), /Secretion: no gene of this cluster has a class|Not requested localization \/ SignalP|a reason the report records/, 'the table and the card say nothing of a tool that was not requested (T629)');
    const open = flat(await tab(bgc, metadata, geneOf(bgc, 'AFUA_6G08510')));
    assert.doesNotMatch(open, /Not requested: SignalP|a reason the report records|Classical secretion/, 'T769: a gene with no class says nothing in the drawer, and the failure of a tool is the panel\'s one line');
    assert.deepStrictEqual(emptyComponents(html), []);
  });

  it('keeps the recorded words of a call that applies to no fungal cell and says no label is recorded (derived: no real tree holds one)', async () => {
    const bgc = bgcOf('BGC_038');
    const gene = geneOf(bgc, 'AFUA_6G00270');
    Object.assign(gene.annotation, { localization: 'none applicable (Plastid only)', localization_top: null, localization_set: null });
    const html = await tab(bgc, LOC.metadata, gene);
    assert.match(rowOf(html, 'AFUA_6G00270'), /none applicable \(Plastid only\) DeepLoc called only a localization that does not apply to a fungal cell/);
    assert.match(flat(html), /none applicable \(Plastid only\) DeepLoc called only a localization that does not apply to a fungal cell \(a Plastid row, hint E5\), so no top label or label set is recorded\. Read by DeepLoc/);
    assert.deepStrictEqual(emptyComponents(html), []);
  });

  it('draws no calibration sentence on a gene, whether the dataset has a record or not, and a proxy never measured is only the reason of the gene (T769)', async () => {
    const bgc = bgcOf('BGC_043');
    const metadata = copy(LOC.metadata);
    delete metadata.reconciliation;
    const t = flat(await tab(bgc, metadata, geneOf(bgc, 'AFUA_6G08510')));
    assert.match(t, /GPI proxy: positive/);
    assert.doesNotMatch(t, /carries no record of the run's secretion calibration|metadata\.reconciliation\.secretion/, 'T769: the dataset\'s lack of a calibration record is not drawn on every gene');
    const never = copy(LOC.metadata);
    never.reconciliation.secretion.gpi_proxy.calibration = null;
    never.reconciliation.secretion.gpi_proxy.genes_by_usability = { 'not used: the proxy was never measured': 92 };
    const neverText = flat(await tab(bgc, never, geneOf(bgc, 'AFUA_6G08510')));
    assert.doesNotMatch(neverText, /records no calibration of the GPI proxy|The run recorded|never measured, so it decides nothing/);
  });

  it('words "GPI anchor not assessed" with the run\'s own sentence for the proxy not being used (derived: the real run with a proxy that was never measured)', async () => {
    const bgc = bgcOf('BGC_043');
    const gene = geneOf(bgc, 'AFUA_6G08510');
    Object.assign(gene.annotation, { secretion_class: 'gpi_not_assessed', secretion_reasons: ['gpi_proxy_not_used'], gpi_proxy: 'positive' });
    const metadata = copy(LOC.metadata);
    const sentence = 'the proxy was never measured against a reference set (no calibration record)';
    metadata.reconciliation.secretion.gpi_proxy.calibration = null;
    metadata.reconciliation.secretion.gpi_proxy.genes_by_usability = { [`not used: ${sentence}`]: 92 };
    const html = await tab(bgc, metadata, gene);
    assert.match(rowOf(html, 'AFUA_6G08510'), /GPI anchor not assessed/);
    const t = flat(html);
    assert.match(t, new RegExp(`the GPI proxy is not used: ${sentence.replace(/[()]/g, '\\$&')}`), 'the reason is said in the drawer');
    assert.match(t, /GPI proxy: positive/);
    assert.doesNotMatch(t, /records no calibration of the GPI proxy|The run recorded|never measured, so it decides nothing/);
    assert.deepStrictEqual(emptyComponents(html), []);
  });

  it('draws every gene of every real cluster with no empty component and no value invented', async () => {
    for (const bgc of LOC.bgcs) {
      const html = await tab(copy(bgc));
      assert.deepStrictEqual(emptyComponents(html), [], bgc.consolidated_id);
      const raw = bgc.genes.filter((g) => g.annotation.secretion_class !== 'not_secreted').length;
      const named = [...html.matchAll(/data-testid="secretion-class" data-class="(\w+)"/g)].filter((m) => m[1] !== 'not_secreted').length;
      assert.strictEqual(named, raw, `${bgc.consolidated_id}: a chip for each gene with a class that is not "not secreted"`);
      for (const g of bgc.genes) assert.doesNotMatch(html, /undefined|NaN|\[object/, g.locus_tag);
    }
  });
});

describe('the Chemical Structure tab says what the structure of record is (T602)', () => {
  const tab = (bgc) => render('components/structure/ChemicalStructureTab.tsx', 'ChemicalStructureTab', { bgc, selectedDomainId: null, onSelectDomain: () => {} }, null);
  const joined = (bgc, structure_of_record, extra = {}) => ({ ...bgc, structure_prediction: { ...bgc.structure_prediction, structure_of_record, ...extra } });
  const CURATED = {
    basis: 'curated',
    reason: 'The best curated match is S1 (same_cluster): the structure of record is the curated compound set of the same cluster (D-C1); Chemical Structure\'s prediction is kept as a benchmark.',
    compound_names: ['gliotoxin'],
    compound_keys: ['gliotoxin'],
    structure_origins: ['curated:mibig:BGC0003307'],
    method: 'funsuite-heuristic:structure-of-record',
  };
  const GLIOTOXIN = { key: 'gliotoxin', name: 'gliotoxin', smiles: 'CN1C(=O)[C@]23CC4=CC=C[C@H](O)[C@@H]4N2C(=O)[C@@]1(CO)SS3', formula: 'C13H14N2O4S2', structure_source: 'mibig', structure_origin: 'curated:mibig:BGC0003307', record_id: 'BGC0003307+FBGC00058', label: 'S1', claim: 'curated_compound_set' };

  it('draws nothing of it for a record with no join, exactly as before', async () => {
    const html = await tab(sBgc('mapok', GLIOTOXIN_LIKE));
    assert.doesNotMatch(html, /structure-of-record/);
    assert.deepStrictEqual(emptyComponents(html), []);
  });

  it('says the structure of record once, and where the curated structure comes from, when it is curated (T769: no benchmark sentence)', async () => {
    const html = await tab(joined(sBgc('mapok', GLIOTOXIN_LIKE), CURATED, { curated_structures: [GLIOTOXIN], superseded_by_curated: true }));
    const text = fullText(parseHtml(html));
    assert.match(text, /Structure of record: Curated compound set of the same cluster \(S1\)/);
    // T769 (board review of 2026-11-08): the join's reason, the benchmark sentence and the explanation of a structure source are the rules document's (CJ-1, CJ-2, BA-34); the tab says the basis once
    assert.ok(!text.includes(CURATED.reason), 'the reason is not drawn');
    assert.doesNotMatch(text, /not the chemistry of this cluster|kept as a benchmark|not sent to an external service/);
    assert.match(text, /gliotoxin \(C13H14N2O4S2\)/);
    assert.match(text, /Source: curated:mibig:BGC0003307/); // the compound set is the curated-chemistry panel's (T606)
    assert.doesNotMatch(text, /the structure of the compound in its active MIBiG entry/);
    assert.strictEqual((html.match(/data-testid="structure-of-record"/g) || []).length, 1, 'said once');
    assert.ok(html.indexOf('data-testid="structure-of-record"') < html.indexOf('chemical-structure-viewer') || !html.includes('chemical-structure-viewer'), 'said above the structure card');
    assert.deepStrictEqual(emptyComponents(html), []);
  });

  it('says nothing of the structure of record when it is the prediction (T629: no curated match, no sentence about it)', async () => {
    const predicted = { basis: 'predicted', reason: 'The curated match found no reference that pairs two genes of this BGC. The structure of record is Chemical Structure\'s prediction.', method: CURATED.method };
    const html = await tab(joined(sBgc('mapok', GLIOTOXIN_LIKE), predicted, { curated_structures: [], superseded_by_curated: false }));
    const text = fullText(parseHtml(html));
    assert.doesNotMatch(html, /data-testid="structure-of-record"/);
    assert.doesNotMatch(text, /Structure of record|not the chemistry of this cluster|found no reference that pairs/);
    assert.match(text, /Predicted 2D Chemical Structure/, 'the predicted structure is the tab');
  });
});
