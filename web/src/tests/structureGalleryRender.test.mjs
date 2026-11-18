// T768 (the user's review of 2026-11-08): the three step pages, RENDERED (Vite's `ssrLoadModule` and `react-dom/server`, as `resultStates.test.mjs` does) over the real, cut-down records
// of `structureGallery.records.json` (SSB001884.1's BGC_001, whose structure of record is curated, and one cluster of each structure route of Af293). Only the BgcDataContext is stood
// in for. Nothing is clicked (a server render runs no event): a chosen route reaches the gallery through its `bgcs` and `listWithoutStructure` props, which the page computes from
// `activeStage` with `matchesRouteFilter` and `listsClustersWithoutStructure` (the pure tests of `structureGallery.test.mjs` and `structureRoute.test.mjs`).
import { after, before, describe, it } from 'node:test';
import assert from 'node:assert';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

import { createServer } from 'vite';
import React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { emptyComponents, fullText, parseHtml } from './htmlReader.mjs';
import { clusterRoute } from '../utils/viewRoute.ts';

// the sample the links of this file are built for
const SAMPLE = 'NC_007199.1';

const here = path.dirname(fileURLToPath(import.meta.url));
const webRoot = path.resolve(here, '..', '..');
const fixture = JSON.parse(fs.readFileSync(path.join(here, 'structureGallery.records.json'), 'utf-8'));
const clone = (value) => JSON.parse(JSON.stringify(value));
const ssb = () => clone(fixture.ssb001884);
const af = (route) => clone(fixture.af293.find((b) => b.structure_prediction.structure_route === route));
const ALL_AF = () => fixture.af293.map(clone);

let vite;
let load;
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
  // the links a component builds are built for the sample the page shows (T795, `utils/openBgc.ts`)
  (await load('utils/openBgc.ts')).setLinkedSample(SAMPLE);
});
after(async () => {
  await vite?.close();
});

const render = async (file, name, props, context) => {
  const mod = await load(file);
  globalThis.__bgcTestContext = context;
  return renderToStaticMarkup(React.createElement(mod[name], props));
};
const contextOf = (sample, bgcs) => ({
  report: { sample_id: sample, organism: 'Aspergillus fumigatus', taxonomy: [], bgcs, tools_detected: [] },
  availableSamples: [],
  isLoading: false,
  setSelectedBgcId: () => {},
  loadSampleById: () => {},
});
const gallery = (bgcs, props = {}) => render('components/discovery/MoleculeGallery.tsx', 'MoleculeGallery', { bgcs, onInspectBgc: () => {}, ...props }, null);
const page = (focus, sample, bgcs) => render('pages/DiscoveryPage.tsx', 'DiscoveryPage', { navigate: () => {}, stageFocus: focus }, contextOf(sample, bgcs));
const textOf = (html) => fullText(parseHtml(html));
const count = (html, needle) => html.split(needle).length - 1;
const rowsOf = (html, testId) => {
  const table = html.match(new RegExp(`<table[^>]*data-testid="${testId}"[\\s\\S]*?</table>`))?.[0] ?? '';
  return [...table.matchAll(/<tr[^>]*>([\s\S]*?)<\/tr>/g)].map((row) => [...row[1].matchAll(/<t[hd][^>]*>([\s\S]*?)<\/t[hd]>/g)].map((cell) => cell[1].replace(/<[^>]+>/g, '').trim()));
};
const clean = (html) => {
  assert.deepStrictEqual(emptyComponents(html), []);
  assert.doesNotMatch(html, /undefined|NaN|\[object|null</);
};

describe('the Chemical Structure page draws a curated structure of record and lists what a chosen route holds (T768)', () => {
  it('the review\'s cluster: the gallery, with "Class only" chosen, draws its three curated compounds, not "holds no structure"', async () => {
    const html = await gallery([ssb()], { listWithoutStructure: true, emptyReason: null });
    const text = textOf(html);
    assert.strictEqual(count(html, 'data-testid="gallery-curated-card"'), 1);
    assert.strictEqual(count(html, 'data-testid="gallery-curated-compound"'), 3);
    assert.match(text, /BGC_001_SSB001884\.1/);
    assert.match(text, /Curated \(S1\)/);
    assert.match(text, /3 Structures/);
    for (const name of ['21-β-H-hopane-3beta, 22-diol', 'compound 3', 'fumihopaside A']) assert.ok(text.includes(name), name);
    for (const formula of ['C30H52O2', 'C31H52O4', 'C36H60O10']) assert.ok(text.includes(formula), formula);
    assert.doesNotMatch(text, /holds no structure|hold no structure|No cluster chosen/);
    assert.ok(!html.includes('data-testid="gallery-empty-reason"'));
    assert.ok(!html.includes('data-testid="gallery-no-structure"'), 'no row for a cluster that has a structure');
    // the first compound is PIKAChU's real drawing as an image; the second (a join made before drawings) shows its SMILES text and no sentence (T769), the third says the file was not found
    assert.strictEqual(count(html, 'src="data:image/svg+xml;charset=utf-8,'), 1);
    assert.match(html, /alt="Structure of 21-β-H-hopane-3beta, 22-diol drawn from its curated SMILES /);
    assert.strictEqual(count(html, 'data-testid="gallery-diagram-missing"'), 2);
    assert.doesNotMatch(text, /No drawing is recorded|the join was made before curated structures were drawn/);
    assert.match(text, /No drawing: the server did not find e_step3_chemical_structure\/curated_structures\/[0-9a-f]+\.svg in this results tree\./);
    assert.match(html, /data-testid="gallery-diagram-missing"[^>]*>(<!-- -->)?<span class="font-mono">[^<]+<\/span>/, 'the tile of a compound with no recorded drawing keeps its SMILES text');
    // the cluster id is a real link to the cluster's page (T794)
    assert.match(html, new RegExp(`<a href="${clusterRoute(SAMPLE, 'BGC_001_SSB001884.1', 'bgc-mining').replace(/[.*+?^${}()|[\]\\]/g, '\\$&')}" aria-label="Inspect cluster BGC_001_SSB001884\\.1"`));
    clean(html);
  });

  it('the page draws the gallery of that dataset with no filter chosen (a structure of record is a structure), and its funnel says nothing false', async () => {
    const html = await page('chemical-structure', 'SSB001884.1', [ssb()]);
    assert.strictEqual(count(html, 'data-testid="gallery-curated-card"'), 1);
    assert.match(textOf(html), /Natural Product Chemical Library & 2D Scaffolds/);
    assert.match(html, /aria-label="Filter by Class only: 1 cluster \(100%\)"/);
    assert.doesNotMatch(textOf(html), /holds no structure|hold no structure/);
    clean(html);
  });

  it('a chosen route that holds clusters with no structure lists each one: its id, class, the route\'s word and the producer\'s reason, and a button to its page', async () => {
    const chosen = ALL_AF().filter((b) => b.structure_prediction.structure_route !== 'A_ASSEMBLE');
    const html = await gallery(chosen, { listWithoutStructure: true });
    const text = textOf(html);
    assert.match(text, /Clusters without a structure/);
    assert.doesNotMatch(text, /Natural Product Chemical Library/);
    const rows = rowsOf(html, 'gallery-no-structure');
    assert.deepStrictEqual(rows[0], ['Cluster', 'Class', 'Route', 'Reason']);
    assert.deepStrictEqual(rows.slice(1).map((r) => [r[0], r[2], r[3]]).filter((r) => r[1] !== 'Needs review'), [
      ['BGC_024_NC_007197.1', 'Partial', 'building blocks only, no SMILES'],
      ['BGC_001_NC_007194.1', 'Homology analog', 'iterative or hybrid core, no assembly'],
      ['BGC_002_NC_007194.1', 'Class only', 'class recorded, no structure'],
      ['BGC_003_NC_007194.1', 'Skipped', 'no scaffold-forming core enzyme'],
    ]);
    const review = rows.find((r) => r[2] === 'Needs review');
    assert.strictEqual(review[0], 'BGC_004_NC_007194.1');
    assert.ok(review[3].length > 0, "Needs review gives the record's deciding reason");
    assert.strictEqual(rows.length, 6);
    assert.strictEqual(count(html, 'aria-label="Inspect cluster '), 5);
    assert.match(html, /<th scope="col"/);
    assert.match(html, /role="region" aria-label="Clusters without a structure \(scrolls sideways on a narrow screen\)" tabindex="0"/);
    assert.ok(!html.includes('data-testid="gallery-empty-reason"'));
    clean(html);
  });

  it('"all clusters" lists the structures drawn and the others as rows, with both counts; with nothing chosen only the structures are drawn', async () => {
    const bgcs = [...ALL_AF(), ssb()];
    const all = await gallery(bgcs, { listWithoutStructure: true });
    assert.match(textOf(all), /4 Structures/, 'one predicted structure and the three curated compounds');
    assert.match(textOf(all), /5 without a structure/);
    assert.strictEqual(count(all, 'data-testid="gallery-curated-card"'), 1);
    assert.strictEqual(count(all, 'aria-label="Inspect molecule for cluster '), 1);
    assert.strictEqual(rowsOf(all, 'gallery-no-structure').length, 6);
    clean(all);
    const library = await gallery(bgcs, { listWithoutStructure: false });
    assert.ok(!library.includes('data-testid="gallery-no-structure"') && !textOf(library).includes('without a structure'));
    assert.strictEqual(count(library, 'data-testid="gallery-curated-card"'), 1);
    assert.strictEqual(count(library, 'aria-label="Inspect molecule for cluster '), 1);
    clean(library);
  });

  it('a route that no cluster took says so in one sentence, and a filter that chooses nothing does too', async () => {
    const html = await gallery([], { listWithoutStructure: true, emptyReason: 'No cluster of this dataset is Class only.' });
    assert.match(textOf(html), /^No cluster of this dataset is Class only\.$/);
    assert.match(textOf(await gallery([], { listWithoutStructure: true })), /^No cluster is chosen by the filter\.$/);
  });

  it('an Assembled cluster is drawn as before (its own prediction, with the "Benchmark prediction" badge only when a curated structure supersedes it)', async () => {
    const html = await gallery([af('A_ASSEMBLE')], { listWithoutStructure: true });
    assert.strictEqual(count(html, 'aria-label="Inspect molecule for cluster '), 1);
    assert.ok(!html.includes('data-testid="gallery-benchmark-badge"'));
    assert.ok(!html.includes('data-testid="gallery-curated-card"'));
    assert.match(textOf(html), /1 Structure/);
  });
});

describe('the Bioactivity & Properties page profiles the structure of record (T768)', () => {
  const columns = (html) => (html.match(/<thead>[\s\S]*?<\/thead>/)?.[0].match(/<th[^>]*>([\s\S]*?)<\/th>/g) ?? []).map((th) => th.replace(/<[^>]+>/g, '').trim());

  it('the review\'s cluster: one row for each curated compound with its mass, logP, TPSA, QED and Lipinski count, and the cluster counted as profiled', async () => {
    const html = await page('bioactivity-properties', 'SSB001884.1', [ssb()]);
    const text = textOf(html);
    assert.deepStrictEqual(columns(html).slice(0, 8), ['BGC ID', 'Class', 'Compound', 'MW (Da)', 'LogP', 'TPSA (Å²)', 'QED', 'Lipinski']);
    assert.strictEqual(count(html, 'data-testid="curated-property-row"'), 3);
    // by hand from the record (PIKAChU's mass, ADMET-AI's logP, TPSA, QED and Lipinski count of each compound)
    const rows = [...html.matchAll(/<tr[^>]*data-testid="curated-property-row"[^>]*>([\s\S]*?)<\/tr>/g)].map((r) => [...r[1].matchAll(/<t[hd][^>]*>([\s\S]*?)<\/t[hd]>/g)].map((c) => c[1].replace(/<[^>]+>/g, '').trim()));
    assert.deepStrictEqual(rows[0].slice(0, 2), ['BGC_001_SSB001884.1', 'Terpene']);
    assert.deepStrictEqual(rows[0].slice(2, 8), ['21-β-H-hopane-3beta, 22-diol', '444.7', '7.22', '40.5', '0.45', '1 Violation']);
    assert.deepStrictEqual(rows[1], ['compound 3', '488.8', '6.53', '77.8', '0.42', '1 Violation']);
    assert.deepStrictEqual(rows[2], ['fumihopaside A', '652.9', '3.08', '177.1', '0.23', '2 Violations']);
    assert.match(text, /1 of 1 Profiled/);
    assert.doesNotMatch(text, /Not asked|0 of 1 Profiled/, 'the columns are not empty any more');
    assert.match(html, /<td rowspan="3"[^>]*>BGC_001_SSB001884\.1<\/td>/, 'the cluster\'s cells span its compounds');
    clean(html);
  });

  it('a whole-genome dataset has no Compound column and prints each cluster\'s own values as before', async () => {
    const html = await page('bioactivity-properties', 'GCF_000002655.1', ALL_AF());
    assert.ok(!columns(html).includes('Compound'));
    assert.strictEqual(count(html, 'data-testid="curated-property-row"'), 0);
    assert.doesNotMatch(textOf(html), /Predicted structure/);
    clean(html);
  });

  it('a dataset with both has the column; a cluster\'s own prediction is said to be the prediction, and a cluster with neither keeps its state in one cell', async () => {
    const html = await page('bioactivity-properties', 'mixed', [ssb(), af('A_ASSEMBLE'), af('SKIP')]);
    assert.ok(columns(html).includes('Compound'));
    assert.strictEqual(count(html, 'data-testid="curated-property-row"'), 3);
    assert.strictEqual(count(html, '>Predicted structure<'), 1, 'only the Assembled cluster has a prediction of its own');
    clean(html);
  });

  it('a curated compound with no value says which tool gave none and why, in one cell', async () => {
    const bgc = ssb();
    const compound = bgc.bioactivity_properties.curated_compounds[1];
    for (const key of ['molecular_weight', 'logp', 'tpsa', 'hbd', 'hba', 'qed', 'lipinski_violations']) compound[key] = null;
    compound.metadata = { molecular_weight_error: 'PIKAChU could not read the structure', admet_ai_error: 'ADMET-AI failed on this molecule' };
    const html = await page('bioactivity-properties', 'SSB001884.1', [bgc]);
    const text = textOf(html);
    assert.match(text, /compound 3\s+PIKAChU: PIKAChU could not read the structure; ADMET-AI: ADMET-AI failed on this molecule/);
    assert.match(html, /<td colSpan="5"[^>]*>PIKAChU: PIKAChU could not read the structure; /);
    assert.match(text, /1 of 1 Profiled/, 'the other two compounds still have values');
  });

  it('the Deep-PK line of the review is one short plain line: "online service", all answers hashed, the server header in the tooltip alone', async () => {
    // the record of the review's page (3 answers, 3 with a response hash, Server header nginx/1.31.0)
    const status = {
      level: 'complete',
      method: 'funsuite-heuristic:step-status',
      unit: 'bgc',
      summary: 'Answered every eligible item: Deep-PK.',
      tools: [
        {
          tool: 'deeppk', label: 'Deep-PK', state: 'answered', required: false, supporting: false, eligible: 3, answered: 3, missing: 0, reasons: [], note: null, caveat: null,
          rest: { reproducible: false, service: 'Deep-PK', answers: 3, answers_with_hash: 3, service_versions: [], server_headers: ['nginx/1.31.0'], sources: ['https://deeppk.ai'], note: 'REST service: the answer depends on the server\'s data at the time of the request.' },
        },
      ],
    };
    const html = await render('components/common/StepStatusNote.tsx', 'StepStatusPanel', { report: { metadata: { step_status: { bioactivity_properties: status } } }, step: 'bioactivity-properties' }, null);
    assert.strictEqual(textOf(html), 'Deep-PK: online service, not reproducible (3 answers, all with a response hash)');
    assert.doesNotMatch(textOf(html), /REST|Server header|nginx/);
    assert.match(html, /title="REST service: the answer depends on the server&#x27;s data at the time of the request\. Server header: nginx\/1\.31\.0\."/);
  });
});
