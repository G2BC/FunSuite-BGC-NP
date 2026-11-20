// T795: the app reads the sample, the cluster and the view from the address. This test RENDERS the real `App` (Vite's `ssrLoadModule`, `react-dom/server`, as
// `resultStates.test.mjs` does; a server-side render runs no effect, so what is read is the first frame an address gives) over a real Starship (`sequenceGenes.records.json`, SSB000756.1:
// a Gene Prediction input with one cluster an f-BGM call made) and a real genome (six clusters of Af293, `structureGallery.records.json`): the page an address shows, the one top
// heading, the title words, the view menu's addresses and its current item (T797: one menu for the sample's views and the cluster's), the screens an address that names no sample gets,
// and the loading frame of a sample the app does not hold. Only the BgcDataContext is stood in for.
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
import { sampleFacts } from '../utils/sampleViews.ts';
import { viewMenuItems } from '../utils/viewMenu.ts';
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
  routeFilter: 'All',
  setRouteFilter: () => {},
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
  it('a Starship\'s dashboard: the page of BGC Mining, one top heading with the element\'s id, the view menu\'s links to the sample\'s own addresses', async () => {
    const html = await renderApp(wholeSampleRoute(STARSHIP_KEY, 'dashboard'), contextOf(STARSHIP_REPORT, STARSHIP_KEY));
    assert.match(html, /<h1 id="place-heading" tabindex="-1" class="sr-only">SSB000756\.1<\/h1>/);
    assert.strictEqual((html.match(/<h1/g) ?? []).length, 1, 'one top heading');
    assert.match(html, /<p role="status" aria-live="polite" class="sr-only" data-testid="place-announcement"><\/p>/);
    const menu = everyNode(parseHtml(html)).find((n) => n.tag === 'nav' && n.attrs?.['aria-label'] === 'Views of the whole Starship');
    assert.ok(menu, 'the header holds the menu of the whole Starship');
    const hrefs = everyNode(menu).filter((n) => n.tag === 'a').map((a) => a.attrs.href);
    const offered = viewMenuItems(null, sampleFacts(STARSHIP_REPORT)).map((item) => item.view);
    assert.deepStrictEqual(offered.slice(0, 3), ['dashboard', 'genes', 'gene-prediction'], 'a Starship\'s three views come first');
    assert.deepStrictEqual(hrefs, offered.map((view) => wholeSampleRoute(STARSHIP_KEY, view)), 'the links are the offered views, in order');
    for (const view of ['clusters', 'gcf-network', 'compounds', 'bgc-annotate']) assert.ok(!hrefs.includes(wholeSampleRoute(STARSHIP_KEY, view)), `a Starship has no ${view} view`);
    const current = everyNode(menu).filter((n) => n.tag === 'a' && n.attrs?.['aria-current'] === 'page');
    assert.deepStrictEqual(current.map((a) => a.attrs.href), [wholeSampleRoute(STARSHIP_KEY, 'dashboard')], 'one current item: the dashboard');
    assert.doesNotMatch(html, /Main Pipeline Navigation|BGC Visualizer|BGC Explorer/, 'no strip of pages of today');
    assert.doesNotMatch(html, /Loading Consolidated Fungal BGC Dataset/);
    assert.doesNotMatch(html, /data-testid="route-notice"/);
  });

  it('a genome\'s dashboard names its organism and strain', async () => {
    const html = await renderApp(wholeSampleRoute(GENOME_KEY, 'dashboard'), contextOf(GENOME_REPORT, GENOME_KEY));
    assert.match(html, /<h1 id="place-heading" tabindex="-1" class="sr-only">Aspergillus fumigatus Af293<\/h1>/);
  });

  it('each view of the whole sample is drawn by the page that held its content, and its menu item is the current one', async () => {
    const offered = viewMenuItems(null, sampleFacts(GENOME_REPORT)).map((item) => item.view);
    assert.ok(offered.length >= 2 && offered.includes('dashboard') && offered.includes('clusters') && !offered.includes('bgc-annotate'), `the genome offers ${offered}`);
    for (const view of offered) {
      const html = await renderApp(wholeSampleRoute(GENOME_KEY, view), contextOf(GENOME_REPORT, GENOME_KEY));
      const menu = everyNode(parseHtml(html)).find((n) => n.tag === 'nav' && n.attrs?.['aria-label'] === 'Views of the whole genome');
      const current = everyNode(menu).filter((n) => n.tag === 'a' && n.attrs?.['aria-current'] === 'page').map((a) => a.attrs.href);
      assert.deepStrictEqual(current, [wholeSampleRoute(GENOME_KEY, view)], `${view}: its item is the current one`);
      assert.match(html, new RegExp(`id="place-heading"[^>]*>[^<]+</h1>`), `${view}: one top heading`);
    }
  });

  it('a view the sample does not offer is the frame before the redirect, and the menu is not drawn for it as if it were the current one (T797)', async () => {
    // and the step pages of the whole sample that the menu listed from T795 to T807 (retired by T808) are replaced by the view that holds what they held
    for (const view of ['genes', 'gene-prediction', 'bgc-annotate', 'chemical-structure', 'chemical-classification', 'bioactivity-properties']) {
      const html = await renderApp(wholeSampleRoute(GENOME_KEY, view), contextOf(GENOME_REPORT, GENOME_KEY));
      assert.match(html, /Loading Consolidated Fungal BGC Dataset/, `${view} of a genome is replaced by another place`);
      const menu = everyNode(parseHtml(html)).find((n) => n.tag === 'nav' && n.attrs?.['aria-label'] === 'Views of the whole genome');
      assert.ok(menu, 'the menu is drawn');
      assert.deepStrictEqual(everyNode(menu).filter((n) => n.attrs?.['aria-current'] === 'page'), [], 'no item is current');
    }
  });

  it('a cluster\'s page: its views are links to their own addresses, the shown one is current, the heading is the cluster\'s id', async () => {
    const html = await renderApp(clusterRoute(GENOME_KEY, GENOME_CLUSTER, 'synteny'), contextOf(GENOME_REPORT, GENOME_KEY));
    assert.match(html, new RegExp(`id="place-heading"[^>]*>${GENOME_CLUSTER}</h1>`));
    const tree = parseHtml(html);
    const nav = everyNode(tree).find((n) => n.tag === 'nav' && n.attrs?.['aria-label'] === `Views of ${GENOME_CLUSTER}`);
    assert.ok(nav, 'the cluster\'s views are the header\'s menu, named by the cluster');
    assert.doesNotMatch(html, /Views of this cluster/, 'the page has no strip of its own');
    const header = everyNode(tree).find((n) => n.tag === 'header');
    assert.ok(everyNode(header).includes(nav), 'the menu is in the header');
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
