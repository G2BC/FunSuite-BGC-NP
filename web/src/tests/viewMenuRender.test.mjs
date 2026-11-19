// T797: the view menu RENDERED (Vite's `ssrLoadModule` and `react-dom/server`, as `contextBarRender.test.mjs` and `resultsPlaceRender.test.mjs` do: a server-side render runs no effect, so what
// is read is the first frame an address gives, with every item in the row and no `More`). The real `App` is drawn over a real genome (nine clusters of `miningScenarios.mjs`, with gene
// cluster families), a real Starship with one cluster (`sequenceGenes.records.json`, SSB000756.1) and a Starship no detector called a cluster on (DERIVED from the real whole-sequence BGC of
// `wholeSequence.records.json`); the `More` list is drawn open from the fit that `fitViews` makes over the widths the approved mock-ups measured (`view_widths.json`), through the
// `moreInitiallyOpen` prop the render tests use. Only the BgcDataContext is stood in for.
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
import { fitViews, viewMenuItems } from '../utils/viewMenu.ts';
import { scenarios } from './miningScenarios.mjs';

const here = path.dirname(fileURLToPath(import.meta.url));
const webRoot = path.resolve(here, '..', '..');
const json = (name) => JSON.parse(fs.readFileSync(path.join(here, name), 'utf-8'));
const SEQUENCE = json('sequenceGenes.records.json');
const WHOLE = json('wholeSequence.records.json');
const WIDTHS = JSON.parse(fs.readFileSync(path.resolve(webRoot, '..', 'docs', 'redesign', 'mockups', 'data', 'view_widths.json'), 'utf-8'));

const GENOME_KEY = scenarios.full.sample_id;
const STARSHIP_KEY = 'ab5f1d891200/SSB000756.1';
const GENOME_REPORT = { ...scenarios.full, organism: 'Aspergillus fumigatus', strain: 'Af293', species: 'Aspergillus fumigatus' };
const STARSHIP_REPORT = { ...SEQUENCE, sample_id: 'SSB000756.1' };
const NO_CLUSTER_REPORT = { ...STARSHIP_REPORT, bgcs: [WHOLE.whole] }; // DERIVED: the real whole-sequence BGC as the only BGC of a Starship
const GENOME_CLUSTER = GENOME_REPORT.bgcs[1].consolidated_id;
const STARSHIP_CLUSTER = SEQUENCE.bgcs[0].consolidated_id;

const contextOf = (report, served, extra = {}) => ({
  report,
  servedSampleId: served,
  selectedBgcId: report.bgcs[0]?.consolidated_id ?? null,
  selectedBgc: report.bgcs[0] ?? null,
  availableSamples: [
    { id: GENOME_KEY, name: GENOME_KEY, organism: 'Aspergillus fumigatus', strain: 'Af293', isReal: true },
    { id: STARSHIP_KEY, name: STARSHIP_KEY, organism: 'Aspergillus fumigatus', strain: 'A-fum', isReal: true, folder: 'ab5f1d891200' },
  ],
  resultsFolders: null,
  isLoading: false,
  error: null,
  loadSampleById: () => Promise.resolve(),
  setSelectedBgcId: () => {},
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
const find = (root, pred) => everyNode(root).find(pred);
const menuOf = (tree) => everyNode(tree).find((n) => n.tag === 'nav' && /^Views of /.test(n.attrs?.['aria-label'] ?? ''));
const layerOf = (menu) => everyNode(menu).find((n) => n.attrs?.['data-view-menu-layer'] !== undefined);
/** The links of the row: the menu's own, not the hidden layer's copies (those are spans, `aria-hidden`, and never links). */
const rowLinks = (menu) => (menu.children ?? []).filter((n) => n.tag === 'a');
const hasClass = (node, name) => (node.attrs?.class ?? '').split(/\s+/).includes(name);
/** The accessible name of a link: its `aria-label` (the reader leaves attribute entities as written), else its words. */
const nameOf = (a) => (a.attrs['aria-label'] ?? fullText(a).trim()).replace(/&amp;/g, '&');

describe('The view menu is the second row of the header (T797, mock-ups a1, a3 and a8)', () => {
  it('a genome\'s whole-sample page: its views as links in order, the current one marked, no More, named by its scope', async () => {
    const tree = parseHtml(await renderApp(wholeSampleRoute(GENOME_KEY, 'clusters'), contextOf(GENOME_REPORT, GENOME_KEY)));
    const menu = menuOf(tree);
    assert.ok(menu, 'the menu is drawn');
    assert.strictEqual(menu.attrs['aria-label'], 'Views of the whole genome');
    const header = find(tree, (n) => n.tag === 'header');
    assert.ok(everyNode(header).includes(menu), 'the menu is in the header');
    const offered = viewMenuItems(null, sampleFacts(GENOME_REPORT));
    assert.deepStrictEqual(offered.slice(0, 3).map((item) => item.view), ['dashboard', 'clusters', 'gcf-network'], 'this genome has gene cluster families and no compound');
    const links = rowLinks(menu);
    assert.deepStrictEqual(links.map((a) => a.attrs.href), offered.map((item) => wholeSampleRoute(GENOME_KEY, item.view)));
    assert.deepStrictEqual(links.filter((a) => a.attrs['aria-current'] === 'page').map((a) => a.attrs.href), [wholeSampleRoute(GENOME_KEY, 'clusters')], 'one current item');
    assert.ok(!find(menu, (n) => n.tag === 'button'), 'everything fits: no More');
    assert.ok(links.every((a) => hasClass(a, 'focus-visible:ring-2')), 'every link has its focus ring');
    assert.match(fullText(links[0]), /^Dashboard$/);
    assert.ok(!links.slice(0, 3).some((a) => find(a, (n) => n.tag === 'span' && n.attrs?.['aria-hidden'] === 'true')), 'a view that is no step has no number in a box');
  });

  it('the menu replaces the strip: no Home, BGC Explorer or BGC Visualizer item, no scrolling strip, no tab strip on the page', async () => {
    for (const hash of [wholeSampleRoute(GENOME_KEY, 'dashboard'), clusterRoute(GENOME_KEY, GENOME_CLUSTER, 'bgc-mining')]) {
      const html = await renderApp(hash, contextOf(GENOME_REPORT, GENOME_KEY));
      assert.doesNotMatch(html, /Main Pipeline Navigation|Views of this cluster/);
      const tree = parseHtml(html);
      const texts = everyNode(tree).filter((n) => n.tag === 'a').map((a) => fullText(a).trim());
      assert.ok(!texts.includes('BGC Explorer') && !texts.includes('BGC Visualizer'), 'the Explorer and the visualizer are no tabs any more');
      assert.ok(!texts.includes('Home'), 'the wordmark goes Home');
      assert.ok(!everyNode(tree).some((n) => n.tag === 'nav' && /overflow-x-auto/.test(n.attrs?.class ?? '')), 'no nav that scrolls sideways');
    }
  });

  it('a genome\'s cluster: the five steps with their number in a box and their full names, a break, the machinery and the synteny', async () => {
    const tree = parseHtml(await renderApp(clusterRoute(GENOME_KEY, GENOME_CLUSTER, 'chemical-structure'), contextOf(GENOME_REPORT, GENOME_KEY)));
    const menu = menuOf(tree);
    assert.strictEqual(menu.attrs['aria-label'], `Views of ${GENOME_CLUSTER}`);
    const links = rowLinks(menu);
    const views = ['bgc-mining', 'bgc-annotate', 'chemical-structure', 'chemical-classification', 'bioactivity-properties', 'starship-machinery', 'synteny'];
    assert.deepStrictEqual(links.map((a) => a.attrs.href), views.map((view) => clusterRoute(GENOME_KEY, GENOME_CLUSTER, view)));
    assert.deepStrictEqual(
      links.map(nameOf),
      ['Step 1: BGC Mining', 'Step 2: BGC Annotate', 'Step 3: Chemical Structure', 'Step 4: Chemical Classification', 'Step 5: Bioactivity & Properties', 'Starship Machinery', 'MIBiG & FunBGCs Synteny'],
    );
    assert.deepStrictEqual(links.map((a) => fullText(a).trim()), ['1 BGC Mining', '2 BGC Annotate', '3 Chemical Structure', '4 Chemical Classification', '5 Bioactivity & Properties', 'Starship Machinery', 'MIBiG & FunBGCs Synteny']);
    for (const a of links.slice(0, 5)) {
      const box = find(a, (n) => n.tag === 'span' && n.attrs?.['aria-hidden'] === 'true');
      assert.ok(box && /^[1-5]$/.test(fullText(box)), 'the number is a decorative box: the link is named in full');
    }
    assert.ok(links.slice(5).every((a) => a.attrs['aria-label'] === undefined), 'a view that is no step has no name but its words');
    assert.deepStrictEqual(links.filter((a) => a.attrs['aria-current'] === 'page').map((a) => a.attrs.href), [clusterRoute(GENOME_KEY, GENOME_CLUSTER, 'chemical-structure')]);
    // the break is a decorative element between the fifth step and the machinery, in the row and nowhere else
    const row = menu.children.filter((n) => n !== layerOf(menu));
    const at = row.findIndex((n) => n.tag === 'span' && n.attrs?.['aria-hidden'] === 'true' && hasClass(n, 'w-px'));
    assert.strictEqual(at, 5, 'the break stands after the five steps');
    assert.strictEqual(row.filter((n) => n.tag === 'span' && hasClass(n, 'w-px')).length, 1);
    // a bold title does not move the others: the width is reserved by an `::after` of the same words, and no text is read twice
    assert.ok(links.every((a) => find(a, (n) => n.attrs?.['data-t'] !== undefined && /after:content-\[attr\(data-t\)\]/.test(n.attrs.class))));
  });

  it('a Starship\'s cluster has no Starship Machinery item; the break stands before its synteny', async () => {
    const tree = parseHtml(await renderApp(clusterRoute(STARSHIP_KEY, STARSHIP_CLUSTER, 'bgc-mining'), contextOf(STARSHIP_REPORT, STARSHIP_KEY)));
    const menu = menuOf(tree);
    const links = rowLinks(menu);
    assert.deepStrictEqual(links.map((a) => a.attrs.href.split('/').pop()), ['bgc-mining', 'bgc-annotate', 'chemical-structure', 'chemical-classification', 'bioactivity-properties', 'synteny']);
    assert.ok(!links.some((a) => /Starship Machinery/.test(fullText(a))));
    const row = menu.children.filter((n) => n !== layerOf(menu));
    assert.strictEqual(row.findIndex((n) => n.tag === 'span' && hasClass(n, 'w-px')), 5);
  });

  it('a Starship\'s whole-sample page: its three views, no break, nothing of a genome; with no detected cluster nothing of the steps either (the mock-up a7 and d2)', async () => {
    const tree = parseHtml(await renderApp(wholeSampleRoute(STARSHIP_KEY, 'dashboard'), contextOf(NO_CLUSTER_REPORT, STARSHIP_KEY)));
    const menu = menuOf(tree);
    assert.strictEqual(menu.attrs['aria-label'], 'Views of the whole Starship');
    const links = rowLinks(menu);
    assert.deepStrictEqual(links.map((a) => fullText(a).trim()), ['Dashboard', 'Genes', 'Gene Prediction']);
    assert.deepStrictEqual(links.map((a) => a.attrs.href), ['dashboard', 'genes', 'gene-prediction'].map((view) => wholeSampleRoute(STARSHIP_KEY, view)));
    assert.deepStrictEqual(links.map((a) => a.attrs['aria-current']), ['page', undefined, undefined]);
    assert.ok(!menu.children.filter((n) => n !== layerOf(menu)).some((n) => n.tag === 'span' && hasClass(n, 'w-px')), 'no break in a menu of three');
  });

  it('a genome with no structure shows two whole-sample views, then today\'s step pages after a break (T808 retires them)', async () => {
    const tree = parseHtml(await renderApp(wholeSampleRoute(GENOME_KEY, 'dashboard'), contextOf({ ...scenarios.minimal, sample_id: GENOME_KEY }, GENOME_KEY)));
    const menu = menuOf(tree);
    const links = rowLinks(menu);
    assert.deepStrictEqual(links.map(nameOf), ['Dashboard', 'Clusters', 'Step 2: BGC Annotate', 'Step 3: Chemical Structure', 'Step 4: Chemical Classification', 'Step 5: Bioactivity & Properties']);
    const row = menu.children.filter((n) => n !== layerOf(menu));
    assert.strictEqual(row.findIndex((n) => n.tag === 'span' && hasClass(n, 'w-px')), 2, 'the break stands before the step pages');
  });

  it('the hidden copy the widths are measured on is aria-hidden, holds no link, and is not in the way of the row', async () => {
    const tree = parseHtml(await renderApp(clusterRoute(GENOME_KEY, GENOME_CLUSTER, 'bgc-mining'), contextOf(GENOME_REPORT, GENOME_KEY)));
    const menu = menuOf(tree);
    const layer = layerOf(menu);
    assert.strictEqual(layer.attrs['aria-hidden'], 'true');
    for (const cls of ['invisible', 'absolute', 'pointer-events-none', 'h-0', 'overflow-hidden']) assert.ok(hasClass(layer, cls), `the layer is ${cls}`);
    assert.ok(!find(layer, (n) => n.tag === 'a' || n.tag === 'button' || n.attrs?.href !== undefined || n.attrs?.tabindex !== undefined), 'nothing in it can take the focus');
    const items = everyNode(layer).filter((n) => n.attrs?.['data-vm-item'] !== undefined);
    assert.strictEqual(items.length, 7, 'one copy of each item');
    assert.strictEqual(everyNode(layer).filter((n) => n.attrs?.['data-vm-more'] !== undefined).length, 1, 'and of the More button');
    assert.strictEqual(everyNode(layer).filter((n) => n.attrs?.['data-vm-break'] !== undefined).length, 1, 'and of the break');
  });

  it('a page that names no sample has the bar alone, and a sample the app is still loading has no menu yet', async () => {
    for (const hash of ['#/', '#/pipeline', '#/help']) {
      const tree = parseHtml(await renderApp(hash, contextOf(GENOME_REPORT, GENOME_KEY)));
      assert.strictEqual(menuOf(tree), undefined, `${hash} has no view menu`);
    }
    const loading = parseHtml(await renderApp(wholeSampleRoute('SSB999999.1', 'dashboard'), contextOf(GENOME_REPORT, GENOME_KEY)));
    assert.strictEqual(menuOf(loading), undefined, 'the kind of the sample is not known before its dataset: nothing is drawn');
  });
});

describe('What does not fit is in a More button that opens the same links (T797, mock-up a8)', () => {
  const FACTS = sampleFacts(GENOME_REPORT);
  const ITEMS = viewMenuItems(GENOME_CLUSTER, FACTS);
  const widthsOf = (name, available, current) =>
    fitViews({ widths: WIDTHS[name].widths, breaks: WIDTHS[name].widths.map((_, i) => (i === 5 ? 15 : 0)), more: WIDTHS[name].more, gap: 2, available, current });
  const bar = async (props) => {
    const { ViewMenuBar } = await load('components/layout/ViewMenu.tsx');
    return parseHtml(renderToStaticMarkup(React.createElement(ViewMenuBar, { sample: GENOME_KEY, cluster: GENOME_CLUSTER, label: `Views of ${GENOME_CLUSTER}`, items: ITEMS, ...props })));
  };

  it('at 1100 px five items stay and the last two are in the opened list, in order, with the same addresses and names', async () => {
    const fit = widthsOf('cluster', 1100 - 17 - 48, 0);
    assert.deepStrictEqual([fit.row, fit.more], [[0, 1, 2, 3, 4], [5, 6]]);
    const tree = await bar({ current: 0, fit, moreInitiallyOpen: true });
    const menu = find(tree, (n) => n.tag === 'nav');
    assert.deepStrictEqual(rowLinks(menu).map((a) => a.attrs.href), ITEMS.slice(0, 5).map((item) => clusterRoute(GENOME_KEY, GENOME_CLUSTER, item.view)));
    const button = find(menu, (n) => n.tag === 'button');
    assert.deepStrictEqual([button.attrs.type, button.attrs['aria-expanded'], button.attrs['aria-haspopup']], ['button', 'true', 'true']);
    assert.match(fullText(button), /^More$/);
    const panel = find(menu, (n) => n.attrs?.id === button.attrs['aria-controls']);
    assert.ok(panel, 'the button names its panel');
    assert.deepStrictEqual([panel.attrs.role, panel.attrs['aria-label'], panel.attrs.tabindex], ['group', 'More views', '-1']);
    const links = everyNode(panel).filter((n) => n.tag === 'a');
    assert.deepStrictEqual(links.map((a) => a.attrs.href), [clusterRoute(GENOME_KEY, GENOME_CLUSTER, 'starship-machinery'), clusterRoute(GENOME_KEY, GENOME_CLUSTER, 'synteny')]);
    assert.deepStrictEqual(links.map((a) => fullText(a).trim()), ['Starship Machinery', 'MIBiG & FunBGCs Synteny']);
    assert.ok(links.every((a) => a.attrs['aria-current'] === undefined), 'the current view is never in More');
    assert.ok(!menu.children.filter((n) => !n.attrs?.['data-view-menu-layer'] && n.tag === 'span' && hasClass(n, 'w-px')).length, 'no break in a row that ends at the fifth step');
  });

  it('a closed More is a button and no panel; the current view stays in the row when it would have left (mock-up a8, the last view current)', async () => {
    const fit = widthsOf('cluster', 1100 - 17 - 48, 6);
    assert.deepStrictEqual([fit.row, fit.more], [[0, 1, 2, 3, 6], [4, 5]]);
    const tree = await bar({ current: 6, fit });
    const menu = find(tree, (n) => n.tag === 'nav');
    const button = find(menu, (n) => n.tag === 'button');
    assert.strictEqual(button.attrs['aria-expanded'], 'false');
    assert.ok(!find(menu, (n) => n.attrs?.role === 'group'), 'no panel while closed');
    const links = rowLinks(menu);
    assert.deepStrictEqual(links.map((a) => a.attrs['aria-current']), [undefined, undefined, undefined, undefined, 'page']);
    // the break is drawn only when an item stands before it: here the machinery is in More and the synteny follows the fourth step
    assert.ok(links.at(-1).attrs.href.endsWith('/synteny'));
  });

  it('at 320 px one item and More hold the seven views of a cluster: nothing is dropped', async () => {
    const fit = widthsOf('cluster', 320 - 17 - 32, 0);
    const tree = await bar({ current: 0, fit, moreInitiallyOpen: true });
    const menu = find(tree, (n) => n.tag === 'nav');
    const panel = find(menu, (n) => n.attrs?.role === 'group');
    const shown = rowLinks(menu).length + everyNode(panel).filter((n) => n.tag === 'a').length;
    assert.strictEqual(shown, 7);
  });

  it('the More panel hangs from its button and spans the window below 1100 px, inside the bar', async () => {
    const fit = widthsOf('cluster', 1100 - 17 - 48, 0);
    const tree = await bar({ current: 0, fit, moreInitiallyOpen: true });
    const button = find(tree, (n) => n.tag === 'button');
    const panel = find(tree, (n) => n.attrs?.id === button.attrs['aria-controls']);
    const wrapper = find(tree, (n) => n.tag === 'div' && everyNode(n).includes(button) && hasClass(n, 'relative'));
    assert.ok(wrapper && hasClass(wrapper, 'max-[1099px]:static'), 'the wrapper is positioned from 1100 px and static below it');
    for (const cls of ['absolute', 'right-0', 'z-30', 'max-[1099px]:left-0', 'max-[1099px]:right-0', 'max-[1099px]:w-auto', 'max-[1099px]:max-w-none']) assert.ok(hasClass(panel, cls), `the panel is ${cls}`);
    assert.ok(hasClass(find(tree, (n) => n.tag === 'nav'), 'relative'), 'the row is the panel\'s bar below 1100 px');
  });
});
