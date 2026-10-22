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
    'components/classification/ChemotaxonomyTree.tsx': ['ChemotaxonomyTree', { classification: null, consensusClass: 'NRPS' }],
    'components/classification/BgcMacProbabilityBar.tsx': ['BgcMacProbabilityBar', { classification: null, consensusClass: 'NRPS' }],
    'components/classification/ChamoisClassesCard.tsx': ['ChamoisClassesCard', { classification: null }],
    'components/bioactivity/BioactivityRadar.tsx': ['BioactivityRadar', { bioactivity: null, bgcId: 'B' }],
    'components/bioactivity/PhysicochemicalMetrics.tsx': ['PhysicochemicalMetrics', { bioactivity: null }],
    'components/bioactivity/LipinskiAuditCard.tsx': ['LipinskiAuditCard', { bioactivity: null }],
    'components/bioactivity/MechanismTargetChips.tsx': ['MechanismTargetChips', { bioactivity: null }],
    'components/bioactivity/DeepPkProfileCard.tsx': ['DeepPkProfileCard', { bioactivity: null }],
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
    for (const [file, name, props] of [
      ['components/classification/ChemotaxonomyTree.tsx', 'ChemotaxonomyTree', { classification: cc, consensusClass: b.consensus_class }],
      ['components/classification/BgcMacProbabilityBar.tsx', 'BgcMacProbabilityBar', { classification: cc, consensusClass: b.consensus_class }],
      ['components/classification/ChamoisClassesCard.tsx', 'ChamoisClassesCard', { classification: cc }],
      ['components/bioactivity/BioactivityRadar.tsx', 'BioactivityRadar', { bioactivity: bp, bgcId: b.consolidated_id }],
      ['components/bioactivity/PhysicochemicalMetrics.tsx', 'PhysicochemicalMetrics', { bioactivity: bp }],
      ['components/bioactivity/LipinskiAuditCard.tsx', 'LipinskiAuditCard', { bioactivity: bp }],
      ['components/bioactivity/MechanismTargetChips.tsx', 'MechanismTargetChips', { bioactivity: bp }],
      ['components/bioactivity/DeepPkProfileCard.tsx', 'DeepPkProfileCard', { bioactivity: bp }],
    ]) {
      assert.strictEqual(await render(file, name, props, null), '', `${name} must draw nothing for ${b.consolidated_id}`);
    }
  });

  it('draws the sample-level charts only when some cluster has a value', async () => {
    const empty = contextOf('cfdown');
    assert.strictEqual(await render('components/discovery/BgcMacEnsembleChart.tsx', 'BgcMacEnsembleChart', { bgcs: scenarios.skipall.bgcs }, empty), '');
    assert.strictEqual(await render('components/discovery/GenomeBioactivityRadar.tsx', 'GenomeBioactivityRadar', { bgcs: scenarios.cfdown.bgcs }, empty), '');
    assert.strictEqual(await render('components/discovery/ChemicalSpaceScatter.tsx', 'ChemicalSpaceScatter', { bgcs: scenarios.skipall.bgcs.map((b) => ({ ...b, bioactivity_properties: { ...b.bioactivity_properties, qed: null } })), onInspectBgc: () => {} }, empty), '');
    // and draws one when BGC-MAC scored clusters (the older report that ran it for 6 of 9)
    const chart = await render('components/discovery/BgcMacEnsembleChart.tsx', 'BgcMacEnsembleChart', { bgcs: scenarios.mac.bgcs }, empty);
    assert.match(chart, /6 Clusters/);
    assert.deepStrictEqual(emptyComponents(chart), []);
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
    assert.match(text, /NPClassifier Ontology/, 'the answered service keeps its card');
    assert.match(text, /BGC-MAC\s+Skipped/);
    assert.match(text, /skipped \(--skip-bgc-mac\)/);
    assert.deepStrictEqual(emptyComponents(html), []);
  });

  it('draws only the answer when every tool answered, and one plain line for the opt-in tool', async () => {
    const html = await renderTab('classification', 'cfok', GLIOTOXIN_LIKE);
    const text = fullText(parseHtml(html));
    assert.match(text, /ClassyFire Taxonomy/);
    assert.match(text, /Carboxylic acids and derivatives/);
    assert.doesNotMatch(html, /data-tool="classyfire"/, 'an answered tool is not listed as missing');
    assert.match(text, /Not requested \(opt-in\): CHAMOIS/);
    assert.deepStrictEqual(emptyComponents(html), []);
  });

  it('says a class-only cluster\'s two compound tools were not asked, with the route reason, in one box instead of five cards', async () => {
    const html = await renderTab('classification', 'cfdown', CLASS_ONLY);
    const text = fullText(parseHtml(html));
    assert.match(text, /NP-Classifier\s+Not asked/);
    assert.match(text, /ClassyFire\s+Not asked/);
    assert.ok(text.includes(bgcOf('cfdown', CLASS_ONLY).chemical_classification.metadata.withheld.classyfire));
    assert.strictEqual((html.match(/data-testid="tool-states-list"/g) || []).length, 1, 'one box');
    assert.doesNotMatch(html, /Hierarchical Natural Product Chemotaxonomy|BGC-MAC Deep Learning Attention Ensemble/, 'no card for a tool that gave nothing');
    assert.deepStrictEqual(emptyComponents(html), []);
  });

  it('says BGC-MAC could not run for a cluster, with the producer\'s warning, and an older report\'s missing reason as such', async () => {
    const failed = fullText(parseHtml(await renderTab('classification', 'cfdown_macfail', GLIOTOXIN_LIKE)));
    assert.match(failed, /BGC-MAC\s+Failed/);
    assert.match(failed, /no region GenBank file located by its coordinates/);
    const older = await renderTab('classification', 'mac', 'BGC_002_NC_007199.1');
    assert.match(fullText(parseHtml(older)), /BGC-MAC\s+No answer\s+The record gives no reason\./);
    const scored = await renderTab('classification', 'mac', 'BGC_003_NC_007199.1');
    assert.match(scored, /BGC-MAC Deep Learning Attention Ensemble/);
  });

  it('lists the Bioactivity & Properties tools of a cluster with no structure, skipped ADMET-AI, and the unwired scores', async () => {
    const none = fullText(parseHtml(await renderTab('bioactivity', 'cfdown', CLASS_ONLY)));
    for (const [tool, word] of [['PIKAChU \\(molecular weight\\)', 'Not asked'], ['ADMET-AI', 'Not asked'], ['Bioactivity propensity scores and predicted targets', 'Not computed']]) {
      assert.match(none, new RegExp(`${tool}\\s+${word}`), tool);
    }
    assert.match(none, /Not requested \(opt-in\): Deep-PK/);
    const skipped = await renderTab('bioactivity', 'skipall', GLIOTOXIN_LIKE);
    assert.match(fullText(parseHtml(skipped)), /ADMET-AI\s+Skipped\s+skipped \(--skip-admet-ai/);
    assert.match(skipped, /Physicochemical &amp; ADMET Properties/, 'PIKAChU\'s mass still has its tile');
    assert.doesNotMatch(skipped, /Drug-Likeness &amp; Lipinski/, 'no card for what ADMET-AI did not compute');
    for (const html of [skipped, await renderTab('bioactivity', 'cfdown', CLASS_ONLY), await renderTab('bioactivity', 'cfdown', GLIOTOXIN_LIKE)]) {
      assert.deepStrictEqual(emptyComponents(html), []);
    }
  });

  it('says a cluster with no record of the step was not run, for every tool, and draws no card', async () => {
    for (const step of ['classification', 'bioactivity']) {
      const html = await renderTab(step, 'notrun', GLIOTOXIN_LIKE);
      const text = fullText(parseHtml(html));
      assert.match(text, /Not run/);
      assert.ok(text.includes('The step wrote no record for this cluster'), step);
      assert.deepStrictEqual(emptyComponents(html), [], step);
    }
  });
});

describe('the Chemical Classification and Bioactivity & Properties pages say each tool\'s state once, and draw no empty component (T429)', () => {
  const page = (scenario, focus) => render('pages/DiscoveryPage.tsx', 'DiscoveryPage', { navigate: () => {}, stageFocus: focus }, contextOf(scenario));
  const CC = 'chemical-classification';
  const BIO = 'bioactivity-properties';

  it('names the failed ClassyFire once at page level with its reason, and leaves BGC-MAC\'s empty chart out', async () => {
    const html = await page('cfdown', CC);
    const text = fullText(parseHtml(html));
    assert.strictEqual((html.match(/data-testid="tool-states-panel"/g) || []).length, 1);
    assert.match(text, /ClassyFire\s+Failed/);
    assert.ok(text.includes(bgcOf('cfdown', GLIOTOXIN_LIKE).chemical_classification.metadata.classyfire_error));
    assert.match(text, /BGC-MAC\s+Skipped/);
    assert.match(text, /Not requested \(opt-in\): CHAMOIS/);
    assert.strictEqual((text.match(/GUSRNCDVNLCVEM-CENBSLRLSA-N/g) || []).length, 2, 'the long message is said once (it names its InChIKey twice), not in every row');
    assert.doesNotMatch(html, /BGC-MAC Deep Learning Distribution/);
    assert.doesNotMatch(text, /BGC-MAC Prediction/, 'a column nobody filled is not drawn');
    assert.deepStrictEqual(emptyComponents(html), []);
  });

  it('draws the BGC-MAC chart and column when BGC-MAC scored some clusters, with a state word in the cells of the others', async () => {
    const html = await page('mac', CC);
    assert.match(html, /BGC-MAC Deep Learning Distribution/);
    assert.match(html, /BGC-MAC Prediction/);
    assert.match(html, /data-state-cell="no_answer"/);
    assert.match(html, /aria-describedby="tool-state-chemical-classification-bgc-mac"/);
    assert.match(html, /id="tool-state-chemical-classification-bgc-mac"/, 'the cell points at a row that exists');
    assert.deepStrictEqual(emptyComponents(html), []);
  });

  it('says every tool was skipped, once each, when the run skipped them all', async () => {
    const text = fullText(parseHtml(await page('skipall', CC)));
    for (const tool of ['NP-Classifier', 'ClassyFire', 'BGC-MAC']) assert.match(text, new RegExp(`${tool}\\s+Skipped`), tool);
    const bio = fullText(parseHtml(await page('skipall', BIO)));
    assert.match(bio, /ADMET-AI\s+Skipped/);
  });

  it('says the step has no results when its records are absent, and draws no table of dashes', async () => {
    for (const focus of [CC, BIO]) {
      const html = await page('notrun', focus);
      assert.match(fullText(parseHtml(html)), /has no results for this sample/);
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
    const text = fullText(parseHtml(await page('cfok', BIO)));
    assert.match(text, /PIKAChU \(molecular weight\)\s+Answered\s+answered for 1 of 1 cluster/);
    assert.match(text, /Bioactivity propensity scores and predicted targets\s+Not computed/);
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
    ['a card with only its title', card('<h4>BGC-MAC Deep Learning Distribution</h4>'), 'a card with only its title'],
    ['a card with a title and an icon', card('<h4>Radar</h4><svg><path d="M0"></path></svg>'), 'a card with only its title'],
    ['a chart of 0 clusters', card('<h4>BGC-MAC</h4><span>0 Clusters</span>'), 'a card whose only content is a placeholder'],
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
    assert.deepStrictEqual(emptyComponents(card('<h4>Tools</h4><p>Skipped: skipped (--skip-bgc-mac)</p>')), []);
    assert.deepStrictEqual(emptyComponents('<table><thead><tr><th scope="col">A</th></tr></thead><tbody><tr><td>1</td></tr></tbody></table>'), []);
    assert.deepStrictEqual(emptyComponents('<ul><li>ClassyFire Failed</li></ul>'), []);
  });
  it('is not fooled by text that only an icon, a heading, a button or sr-only text holds', () => {
    assert.ok(emptyComponents(card('<h4>T</h4><button type="button">Export</button><span class="sr-only">hidden</span>')).length > 0);
  });
});
