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

  it('names a skipped BGC-MAP once, with the producer\'s own text, and its tile in the gallery points at that row', async () => {
    const html = await page('skipmap');
    assert.strictEqual((html.match(/data-testid="tool-states-panel"/g) || []).length, 1);
    const text = panelText(html);
    assert.match(text, /BGC-MAP \(structure-to-BGC match\)\s+Skipped/);
    assert.ok(text.includes('skipped (--skip-bgc-map)'), 'the recorded reason');
    assert.strictEqual((fullText(parseHtml(html)).match(/skipped \(--skip-bgc-map\)/g) || []).length >= 1, true);
    // the gallery card of the one structure: BGC-MAP says Skipped in a word, pointing at the panel's row; the row exists
    assert.match(html, /data-state-cell="skipped"/);
    assert.match(html, /aria-describedby="tool-state-chemical-structure-bgc-map"/);
    assert.match(html, /id="tool-state-chemical-structure-bgc-map"/);
    assert.match(text, /Not requested \(opt-in\): PARAS/);
    assert.strictEqual(sBgc('skipmap', ASSEMBLED).structure_prediction.metadata.bgc_map_error, 'skipped (--skip-bgc-map)');
  });

  it('says a BGC-MAP that could not run with the whole of the producer\'s text, once, and the older report\'s missing reason as such', async () => {
    const html = await page('mapnotready');
    const text = fullText(parseHtml(html));
    const recorded = sBgc('mapnotready', ASSEMBLED).structure_prediction.metadata.bgc_map_error;
    assert.match(panelText(html), /BGC-MAP \(structure-to-BGC match\)\s+Failed/);
    assert.strictEqual(text.split(recorded).length - 1, 1, 'the long text is said once on the page');
    assert.deepStrictEqual(emptyComponents(html), []);
    const older = panelText(await page('older'));
    assert.match(older, /BGC-MAP \(structure-to-BGC match\)\s+No answer/);
    assert.ok(older.includes('The record gives no reason.'));
  });

  it('says RAIChU and the precursor hunter were skipped, and the stage of the funnel says Skipped instead of "0 of 9"', async () => {
    const html = await page('skipall');
    const text = fullText(parseHtml(html));
    assert.match(panelText(html), /RAIChU \(structure assembly\)\s+Skipped/);
    assert.match(panelText(html), /RiPP precursor hunter\s+Skipped/);
    assert.ok(text.includes('skipped (--skip-raichu)') && text.includes('skipped (--skip-ripp)'));
    assert.match(html, /data-testid="stage-tool-state" data-tool="raichu" data-state="skipped"/, 'the Synthesized Structures stage is a statement, not a count');
    assert.doesNotMatch(html, /Filter by Synthesized Structures/, 'no button to filter to nothing');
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

  it('says in one line which opt-in tool was not requested, and shows PARAS as a row when it was', async () => {
    assert.match(panelText(await page('older')), /Not requested \(opt-in\): PARAS \(A-domain predictor\)\. The run did not ask for it/);
    const html = await page('paras');
    assert.match(panelText(html), /PARAS \(A-domain predictor\)\s+Answered\s+answered for 3 of 3 clusters it was asked about/);
    assert.doesNotMatch(panelText(html), /Not requested \(opt-in\): PARAS/);
  });

  it('draws the gallery card with BGC-MAP\'s score when it scored, and says nothing of QED or a bioactivity it does not hold', async () => {
    const html = await page('mapok');
    assert.match(fullText(parseHtml(html)), /BGC-MAP\s+30%/);
    assert.doesNotMatch(html, /data-state-cell="no_answer"/);
    // a card holds a tile for a value: the sample\'s ADMET-AI answered for this cluster, so its QED tile is there; a BGC without a value has no tile
    assert.deepStrictEqual(emptyComponents(html), []);
  });

  it('says the step has no results when no cluster has a Chemical Structure record, and draws no gallery', async () => {
    const html = await page('notrun');
    const text = fullText(parseHtml(html));
    assert.match(text, /Chemical Structure has no results for this sample/);
    assert.doesNotMatch(html, /Natural Product Chemical Library/);
    assert.deepStrictEqual(emptyComponents(html), []);
  });
});

describe('the Chemical Structure tab draws a card for a result and lists every tool that gave the cluster nothing (T430)', () => {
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

  it('says a Class only cluster\'s three tools were not asked in one row, with the route, and draws no gauge, ribbon or table', async () => {
    const html = await tabOf('skipmap', CLASS_ONLY_ID);
    const list = listOf(html);
    assert.strictEqual((html.match(/data-testid="tool-states-list"/g) || []).length, 1);
    assert.match(list, /A-domain substrate predictors, RAIChU \(structure assembly\), BGC-MAP \(structure-to-BGC match\)\s+Not asked\s+The Class only route runs no structure engine\./);
    assert.match(list, /Not requested \(opt-in\): PARAS/);
    assert.doesNotMatch(html, /BGC-MAP Cross-Modal Match|Collinear Assembly-Line Ribbon|Catalytic Specificity|Synthesis Metadata|Monomers/);
    assert.doesNotMatch(html, /data-testid="diagram-missing"/);
    assert.match(fullText(parseHtml(html)), /No structure: the Class only route runs no structure engine\./);
  });

  it('says a skipped BGC-MAP beside the structure it did not score, and draws the gauge only for a score', async () => {
    const skipped = await tabOf('skipmap', ASSEMBLED);
    assert.match(listOf(skipped), /BGC-MAP \(structure-to-BGC match\)\s+Skipped\s+skipped \(--skip-bgc-map\)/);
    assert.doesNotMatch(skipped, /BGC-MAP Cross-Modal Match/);
    assert.match(skipped, /Collinear Assembly-Line Ribbon/);
    assert.match(skipped, /Catalytic Specificity/);
    assert.match(skipped, /Release: /, 'the end of the chain is RAIChU\'s own release word, not a constant');
    const scored = await tabOf('mapok', ASSEMBLED);
    assert.match(scored, /BGC-MAP Cross-Modal Match/);
    assert.match(fullText(parseHtml(scored)), /30%/);
    assert.doesNotMatch(listOf(scored), /BGC-MAP \(structure-to-BGC match\)/);
  });

  it('says the whole of a BGC-MAP failure, verbatim, and a report written before T430 without a reason', async () => {
    const failed = listOf(await tabOf('mapnotready', ASSEMBLED));
    assert.match(failed, /BGC-MAP \(structure-to-BGC match\)\s+Failed/);
    assert.ok(failed.includes(sBgc('mapnotready', ASSEMBLED).structure_prediction.metadata.bgc_map_error));
    const older = listOf(await tabOf('older', ASSEMBLED));
    assert.match(older, /BGC-MAP \(structure-to-BGC match\)\s+No answer\s+The record gives no reason\./);
  });

  it('says RAIChU, BGC-MAP and the hunter of a run that skipped them, and shows the A-domain calls it kept', async () => {
    const html = await tabOf('skipall', ASSEMBLED);
    const list = listOf(html);
    assert.match(list, /RAIChU \(structure assembly\)\s+Skipped\s+skipped \(--skip-raichu\)/);
    assert.match(list, /BGC-MAP \(structure-to-BGC match\)\s+No input/);
    assert.match(html, /Catalytic Specificity/);
    assert.doesNotMatch(html, /Synthesized SMILES Representation|data-testid="diagram-missing"/, 'no structure, no canvas');
    const ripp = await tabOf('skipall', RIPP_BGC);
    assert.match(listOf(ripp), /RiPP precursor hunter\s+Skipped\s+skipped \(--skip-ripp\)/);
    // the card that remains is FunBGCeX's own call (the record carries it where the hunter had no region): no hypothesis, no family, no cleavage
    assert.match(ripp, /FunBGCeX&#x27;s own RiPP precursor call/);
    assert.doesNotMatch(ripp, /Cleavage Hypothesis|Cleavage hypothesis|Family not determined|No structure is assembled from the core peptide/, 'the hunter did not run: no hypothesis of its is drawn');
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
    assert.match(text, /No structure: The structure route could not be computed, so no engine ran for this cluster\./);
    assert.match(text, /The Chemical Structure step recorded 1 problem for this cluster\./);
    assert.match(text, /Structure routing: the structure route of BGC_008_NC_007199\.1 was not computed \(RuntimeError: /, 'the routing warning, once, in the problems notice');
    assert.match(listOf(html), /Structure routing\s+Failed/);
    assert.doesNotMatch(text, /Route not recorded|Tractability Gate|bypassed/);
  });

  it('lists a cluster with no Chemical Structure record as not run, and draws nothing else', async () => {
    const html = await tabOf('notrun', ASSEMBLED);
    const list = listOf(html);
    for (const tool of ['Structure routing', 'A-domain substrate predictors', 'RAIChU \\(structure assembly\\)', 'BGC-MAP \\(structure-to-BGC match\\)']) assert.match(list, new RegExp(`${tool}`));
    assert.match(list, /Not run/);
    assert.ok(list.includes('The step wrote no record for this cluster'));
    assert.doesNotMatch(html, /Predicted 2D Chemical Structure|No Chemical Structure Prediction Available/);
  });

  it('shows the Partial cluster\'s calls and says RAIChU and BGC-MAP were not asked, with the route\'s words', async () => {
    const html = await tabOf('skipmap', PARTIAL);
    assert.match(listOf(html), /RAIChU \(structure assembly\), BGC-MAP \(structure-to-BGC match\)\s+Not asked\s+The Partial route holds no structure \(building blocks only, no SMILES\)\./);
    assert.match(html, /Catalytic Specificity/);
    assert.doesNotMatch(html, /0 units|Monomers/);
  });

  it('draws a PARAS call in the domain table and no PARAS row when it answered', async () => {
    const html = await tabOf('paras', PARTIAL);
    assert.doesNotMatch(listOf(html), /PARAS/);
    assert.doesNotMatch(listOf(html), /Not requested \(opt-in\): PARAS/);
    const without = listOf(await tabOf('older', PARTIAL));
    assert.match(without, /Not requested \(opt-in\): PARAS/);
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
});
