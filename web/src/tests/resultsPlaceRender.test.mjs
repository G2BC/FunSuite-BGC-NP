// T795: the app reads the sample, the cluster and the view from the address. This test RENDERS the real `App` (Vite's `ssrLoadModule`, `react-dom/server`, as
// `resultStates.test.mjs` does; a server-side render runs no effect, so what is read is the first frame an address gives) over a real Starship (`sequenceGenes.records.json`, SSB000756.1:
// a Gene Prediction input with one cluster an f-BGM call made) and a real genome (six clusters of Af293, `structureGallery.records.json`): the page an address shows, the one top
// heading, the title words, the navigation strip's addresses and its current tab, the cluster page's views as links, the screens an address that names no sample gets, and the loading
// frame of a sample the app does not hold. Only the BgcDataContext is stood in for.
import { after, before, describe, it } from 'node:test';
import assert from 'node:assert';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

import { createServer } from 'vite';
import React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { fullText, parseHtml } from './htmlReader.mjs';
import { clusterRoute, wholeSampleRoute } from '../utils/viewRoute.ts';
import { scenarios } from './miningScenarios.mjs';

const here = path.dirname(fileURLToPath(import.meta.url));
const webRoot = path.resolve(here, '..', '..');
const json = (name) => JSON.parse(fs.readFileSync(path.join(here, name), 'utf-8'));
const SEQUENCE = json('sequenceGenes.records.json');
const GENOME_SCENARIO = scenarios.full;

const STARSHIP_KEY = 'ab5f1d891200/SSB000756.1';
const GENOME_KEY = GENOME_SCENARIO.sample_id;
const STARSHIP_CLUSTER = SEQUENCE.bgcs[0].consolidated_id;
const GENOME_CLUSTER = GENOME_SCENARIO.bgcs[0].consolidated_id;

const contextOf = (report, served, extra = {}) => ({
  report,
  servedSampleId: served,
  selectedBgcId: report.bgcs[0]?.consolidated_id ?? null,
  selectedBgc: report.bgcs[0] ?? null,
  availableSamples: [
    { id: GENOME_KEY, name: GENOME_KEY, organism: 'Aspergillus fumigatus', strain: 'Af293', isReal: true },
    { id: STARSHIP_KEY, name: STARSHIP_KEY, organism: 'Aspergillus fumigatus', strain: 'A-fum', isReal: true, folder: 'ab5f1d891200' },
  ],
  isLoading: false,
  error: null,
  loadSampleById: () => Promise.resolve(),
  setSelectedBgcId: () => {},
  // the filters of the shared context (the Explorer reads them)
  searchQuery: '',
  setSearchQuery: () => {},
  scaffoldFilter: 'All',
  setScaffoldFilter: () => {},
  classFilter: 'All',
  setClassFilter: () => {},
  tierFilter: 'All',
  setTierFilter: () => {},
  curatedLabelFilter: 'All',
  setCuratedLabelFilter: () => {},
  curatedSourceFilter: 'All',
  setCuratedSourceFilter: () => {},
  structureBasisFilter: 'All',
  setStructureBasisFilter: () => {},
  minSimilarity: 0,
  setMinSimilarity: () => {},
  resetFilters: () => {},
  filteredBgcs: report.bgcs,
  ...extra,
});
const STARSHIP_REPORT = { ...SEQUENCE, sample_id: 'SSB000756.1' };
const GENOME_REPORT = { ...GENOME_SCENARIO, organism: 'Aspergillus fumigatus', strain: 'Af293', species: 'Aspergillus fumigatus' };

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
});
after(async () => {
  await vite?.close();
  delete globalThis.window;
  delete globalThis.sessionStorage;
  delete globalThis.localStorage;
});

/** Renders the whole app at `hash`, with the data context `context`. */
async function renderApp(hash, context, stored = {}) {
  const store = new Map(Object.entries(stored));
  const storage = { getItem: (k) => (store.has(k) ? store.get(k) : null), setItem: (k, v) => store.set(k, String(v)), removeItem: (k) => store.delete(k) };
  globalThis.window = { location: { hash }, history: { replaceState: () => {} }, addEventListener: () => {}, removeEventListener: () => {}, matchMedia: () => ({ matches: false }) };
  globalThis.sessionStorage = storage;
  globalThis.localStorage = storage;
  globalThis.__bgcTestContext = context;
  const { App } = await load('App.tsx');
  return renderToStaticMarkup(React.createElement(App));
}

const everyNode = (node) => [node, ...(node.children ?? []).flatMap(everyNode)];
const links = (html) => everyNode(parseHtml(html)).filter((n) => n.tag === 'a');

describe('The address decides what the app shows (T795)', () => {
  it('a Starship\'s dashboard: the page of BGC Mining, one top heading with the element\'s id, strip links to the sample\'s own addresses', async () => {
    const html = await renderApp(wholeSampleRoute(STARSHIP_KEY, 'dashboard'), contextOf(STARSHIP_REPORT, STARSHIP_KEY));
    assert.match(html, /<h1 id="place-heading" tabindex="-1" class="sr-only">SSB000756\.1<\/h1>/);
    assert.strictEqual((html.match(/<h1/g) ?? []).length, 1, 'one top heading');
    assert.match(html, /<p role="status" aria-live="polite" class="sr-only" data-testid="place-announcement"><\/p>/);
    const hrefs = links(html).map((a) => a.attrs?.href).filter(Boolean);
    for (const view of ['dashboard', 'clusters', 'bgc-annotate', 'chemical-structure', 'chemical-classification', 'bioactivity-properties', 'gcf-network', 'gene-prediction']) {
      assert.ok(hrefs.includes(wholeSampleRoute(STARSHIP_KEY, view)), `the strip links to ${view} of the sample`);
    }
    assert.ok(hrefs.includes(clusterRoute(STARSHIP_KEY, STARSHIP_CLUSTER, 'bgc-mining')), 'the BGC Visualizer tab opens the selected cluster on BGC Mining');
    const current = links(html).filter((a) => a.attrs?.['aria-current'] === 'page');
    assert.deepStrictEqual(current.map((a) => a.attrs.href), [wholeSampleRoute(STARSHIP_KEY, 'dashboard')], 'one current tab: the BGC Mining one');
    assert.doesNotMatch(html, /Loading Consolidated Fungal BGC Dataset/);
    assert.doesNotMatch(html, /data-testid="route-notice"/);
  });

  it('a genome\'s dashboard names its organism and strain', async () => {
    const html = await renderApp(wholeSampleRoute(GENOME_KEY, 'dashboard'), contextOf(GENOME_REPORT, GENOME_KEY));
    assert.match(html, /<h1 id="place-heading" tabindex="-1" class="sr-only">Aspergillus fumigatus Af293<\/h1>/);
  });

  it('each view of the whole sample is drawn by the page that held its content, and its strip tab is the current one', async () => {
    const CASES = [
      ['clusters', 'BGC Explorer', null],
      ['bgc-annotate', 'Step 2: BGC Annotate', null],
      ['chemical-structure', 'Step 3: Chemical Structure', null],
      ['chemical-classification', 'Step 4: Chemical Classification', null],
      ['bioactivity-properties', 'Step 5: Bioactivity & Properties', null],
      ['gcf-network', 'GCF Network', null],
    ];
    for (const [view] of CASES) {
      const html = await renderApp(wholeSampleRoute(GENOME_KEY, view), contextOf(GENOME_REPORT, GENOME_KEY));
      const current = links(html).filter((a) => a.attrs?.['aria-current'] === 'page').map((a) => a.attrs.href);
      assert.deepStrictEqual(current, [wholeSampleRoute(GENOME_KEY, view)], `${view}: its tab is the current one`);
      assert.match(html, new RegExp(`id="place-heading"[^>]*>[^<]+</h1>`), `${view}: one top heading`);
    }
  });

  it('a cluster\'s page: its views are links to their own addresses, the shown one is current, the heading is the cluster\'s id', async () => {
    const html = await renderApp(clusterRoute(GENOME_KEY, GENOME_CLUSTER, 'synteny'), contextOf(GENOME_REPORT, GENOME_KEY));
    assert.match(html, new RegExp(`id="place-heading"[^>]*>${GENOME_CLUSTER}</h1>`));
    assert.match(html, /<nav aria-label="Views of this cluster"/);
    const nav = everyNode(parseHtml(html)).find((n) => n.tag === 'nav' && n.attrs?.['aria-label'] === 'Views of this cluster');
    assert.ok(nav, 'the cluster\'s views are a nav');
    const viewLinks = everyNode(nav).filter((n) => n.tag === 'a');
    const views = ['bgc-mining', 'bgc-annotate', 'chemical-structure', 'chemical-classification', 'bioactivity-properties', 'starship-machinery', 'synteny'];
    for (const view of views) {
      assert.ok(viewLinks.some((a) => a.attrs.href === clusterRoute(GENOME_KEY, GENOME_CLUSTER, view)), `a link to ${view}`);
    }
    const currentViews = viewLinks.filter((a) => a.attrs['aria-current'] === 'page').map((a) => a.attrs.href);
    assert.deepStrictEqual(currentViews, [clusterRoute(GENOME_KEY, GENOME_CLUSTER, 'synteny')], 'one current view of the cluster');
    assert.doesNotMatch(html, /role="tablist"|role="tab"/, 'the views are links, not tabs');
    // T796: Prev and Next of the clusters are the context bar's (the page has none of its own) and keep the view
    const bar = everyNode(parseHtml(html)).find((n) => n.tag === 'nav' && n.attrs?.['aria-label'] === 'Sample and cluster');
    assert.ok(bar, 'the bar names the path: the sample and the cluster');
    const prevNext = everyNode(bar).filter((n) => n.tag === 'a' && /^(Previous|Next) cluster: /.test(n.attrs?.['aria-label'] ?? '') && n.attrs.href);
    for (const a of prevNext) assert.ok(a.attrs.href.endsWith('/synteny'), 'Prev and Next keep the view');
    assert.ok(prevNext.length >= 1);
    assert.doesNotMatch(html, /Prev BGC|Next BGC|Back to BGC Explorer/, 'the page keeps no Prev / Next / Back control of its own');
  });

  it('a sample the app does not hold shows the loading frame, and nothing of the other sample', async () => {
    const html = await renderApp(wholeSampleRoute('SSB999999.1', 'dashboard'), contextOf(GENOME_REPORT, GENOME_KEY));
    assert.match(html, /Loading Consolidated Fungal BGC Dataset/);
    assert.doesNotMatch(html, /id="place-heading"/);
    assert.doesNotMatch(html, /Aspergillus fumigatus Af293/);
  });

  it('an old address with the sample held is the frame before the redirect, and one with no sample at all is the no-sample page', async () => {
    const redirecting = await renderApp(`#/bgcs/${GENOME_CLUSTER}`, contextOf(GENOME_REPORT, GENOME_KEY));
    assert.match(redirecting, /Loading Consolidated Fungal BGC Dataset/);
    // a tab that stored a sample (a started job, the last load) but showed no place yet: the old address waits for that sample, it does not say it names none
    const stored = await renderApp('#/dashboard', contextOf(GENOME_REPORT, null), { funsuite_active_sample: GENOME_KEY });
    assert.match(stored, /Loading Consolidated Fungal BGC Dataset/);
    assert.doesNotMatch(stored, /data-testid="no-sample-page"/);
    const none = await renderApp('#/bgcs', contextOf(GENOME_REPORT, null));
    assert.match(none, /data-testid="no-sample-page"/);
    assert.match(none, /The address names no sample\./);
  });

  it('the pages that name no sample are unchanged: Home keeps the launcher, and the strip of a loaded run links back to its own addresses', async () => {
    const home = await renderApp('#/', contextOf(GENOME_REPORT, GENOME_KEY));
    assert.match(home, /data-testid="completed-runs"/);
    const hrefs = links(home).map((a) => a.attrs?.href);
    assert.ok(hrefs.includes(wholeSampleRoute(GENOME_KEY, 'dashboard')), 'the strip and the runs link to the sample\'s dashboard');
    const rows = links(home).filter((a) => /^Load completed run for sample /.test(a.attrs?.['aria-label'] ?? ''));
    assert.deepStrictEqual(rows.map((a) => a.attrs.href), [wholeSampleRoute(GENOME_KEY, 'dashboard'), wholeSampleRoute(STARSHIP_KEY, 'dashboard')], 'a run row is a link to its sample\'s dashboard, a folder sample by its key');
    assert.ok(links(home).every((a) => a.tag === 'a'), 'links are links');
  });

  it('the No-sample page says why in the server\'s words and lists the samples as links', async () => {
    const { NoSamplePage } = await load('components/common/NoSamplePage.tsx');
    globalThis.__bgcTestContext = contextOf(GENOME_REPORT, null);
    const html = renderToStaticMarkup(React.createElement(NoSamplePage, { asked: 'SSB999999.1', reason: 'No consolidated results exist for sample "SSB999999.1". Run the pipeline on this genome or pick a completed run.' }));
    const text = fullText(parseHtml(html));
    assert.match(text, /No results at this address/);
    assert.match(text, /The address asks for the sample SSB999999\.1/);
    assert.match(text, /No consolidated results exist for sample/);
    const rows = links(html).filter((a) => /^Load completed run for sample /.test(a.attrs?.['aria-label'] ?? ''));
    assert.deepStrictEqual(rows.map((a) => a.attrs.href), [wholeSampleRoute(GENOME_KEY, 'dashboard'), wholeSampleRoute(STARSHIP_KEY, 'dashboard')]);
    assert.ok(links(html).some((a) => a.attrs?.href === '#/'), 'a link to Home');
    assert.match(html, /role="region" aria-label="Samples this server has \(scrolls when long\)" tabindex="0"/);
  });

  it('the notice line is one polite status, in both themes', async () => {
    const { RouteNotice } = await load('components/common/RouteNotice.tsx');
    const html = renderToStaticMarkup(React.createElement(RouteNotice, { text: 'The address asked for the cluster "x". This is its dashboard.' }));
    assert.match(html, /role="status"/);
    assert.match(html, /text-slate-800 dark:text-slate-200/);
    assert.match(html, /bg-slate-100 dark:bg-dark-900/);
  });
});
