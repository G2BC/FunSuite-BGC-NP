// T796: the context bar RENDERED (Vite's `ssrLoadModule` and `react-dom/server`, as `resultsPlaceRender.test.mjs` does; a server-side render runs no effect, so this is the first frame an
// address gives). The real `App` is drawn over a real genome (six clusters of Af293, `miningScenarios.mjs`), a real Starship (`sequenceGenes.records.json`, SSB000756.1: one cluster) and
// the real sample list (`contextBar.records.json`: 369 samples); the picker panels are drawn open through the `initiallyOpen` prop the render tests use. A Starship with no detected
// cluster is DERIVED from the real whole-sequence BGC of `wholeSequence.records.json`. Only the BgcDataContext is stood in for.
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
import { availableSamplesOf } from '../utils/resultsFolders.ts';
import * as bar from '../utils/contextBar.ts';
import { scenarios } from './miningScenarios.mjs';

const here = path.dirname(fileURLToPath(import.meta.url));
const webRoot = path.resolve(here, '..', '..');
const json = (name) => JSON.parse(fs.readFileSync(path.join(here, name), 'utf-8'));
const SEQUENCE = json('sequenceGenes.records.json');
const WHOLE = json('wholeSequence.records.json');
const SAMPLES = json('contextBar.records.json').samples;
const GENOME_SCENARIO = scenarios.full;

const GENOME_KEY = GENOME_SCENARIO.sample_id;
const STARSHIP_KEY = 'ab5f1d891200/SSB001884.1';
const GENOME_REPORT = { ...GENOME_SCENARIO, organism: 'Aspergillus fumigatus', strain: 'Af293', species: 'Aspergillus fumigatus' };
const STARSHIP_REPORT = { ...SEQUENCE, sample_id: 'SSB001884.1' }; // the real dataset of a Starship with one cluster, keyed as a sample of the real folder list
// DERIVED: the real whole-sequence BGC (SSB000029.1) as the only BGC of a Starship no detector called a cluster on
const NO_CLUSTER_REPORT = { ...STARSHIP_REPORT, bgcs: [WHOLE.whole] };
const GENOME_CLUSTERS = GENOME_REPORT.bgcs.map((b) => b.consolidated_id);
const STARSHIP_CLUSTER = SEQUENCE.bgcs[0].consolidated_id;

const AVAILABLE = [
  { id: GENOME_KEY, name: GENOME_KEY, organism: 'Aspergillus fumigatus', strain: 'Af293', isReal: true },
  ...availableSamplesOf({ samples: SAMPLES }).filter((s) => s.folder),
];

const contextOf = (report, served, extra = {}) => ({
  report,
  servedSampleId: served,
  selectedBgcId: report.bgcs[0]?.consolidated_id ?? null,
  selectedBgc: report.bgcs[0] ?? null,
  availableSamples: AVAILABLE,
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
const barOf = (html) => find(parseHtml(html), (n) => n.tag === 'div' && (n.attrs.class ?? '').split(/\s+/).includes('ctx-bar'));
const trailOf = (html) => find(barOf(html), (n) => n.tag === 'nav' && /^Sample and /.test(n.attrs['aria-label'] ?? ''));
const hasClassName = (node, name) => (node.attrs?.class ?? '').split(/\s+/).includes(name);
const labels = (root, tag) => everyNode(root).filter((n) => n.tag === tag).map((n) => n.attrs['aria-label']).filter(Boolean);

describe('The context bar is the first row of the header on every page (T796)', () => {
  it('a genome\'s cluster page: wordmark, then the sample, the whole genome (a link), the cluster picker with Prev and Next, then About, How to Use and the theme', async () => {
    const view = 'chemical-structure';
    const html = await renderApp(clusterRoute(GENOME_KEY, GENOME_CLUSTERS[1], view), contextOf(GENOME_REPORT, GENOME_KEY));
    const barNode = barOf(html);
    assert.ok(barNode, 'the bar is drawn');
    const header = find(parseHtml(html), (n) => n.tag === 'header');
    assert.strictEqual(find(header, (n) => n.tag === 'div' && (n.attrs.class ?? '').includes('border-b'))?.children[0] === undefined, false);
    // the order of the bar's controls is the order of the keyboard
    const order = [];
    for (const n of everyNode(barNode)) {
      const label = n.attrs?.['aria-label'];
      if ((n.tag === 'a' || n.tag === 'button') && label) order.push(label);
      else if (n.tag === 'a' && n.attrs.href && fullText(n).trim() !== '') order.push(fullText(n).trim());
    }
    assert.match(order[order.length - 1], /^Switch to (Dark|Light) Mode$/, 'the theme switch is a button with a name');
    order[order.length - 1] = 'THEME';
    assert.deepStrictEqual(order, [
      'FunSuite-BGC-NP: Home, start a job or open results',
      'Sample: Aspergillus fumigatus-sample'.replace('Aspergillus fumigatus-sample', `${GENOME_KEY}, Aspergillus fumigatus Af293`),
      'Whole genome',
      `Cluster: ${GENOME_CLUSTERS[1]}, 2 of ${GENOME_CLUSTERS.length}, ${GENOME_REPORT.bgcs[1].consensus_class}`,
      `Previous cluster: ${GENOME_CLUSTERS[0]}`,
      `Next cluster: ${GENOME_CLUSTERS[2]}`,
      'About FunSuite-BGC-NP',
      'How to Use',
      'THEME',
    ].map((label) => label));
    const hrefs = Object.fromEntries(everyNode(barNode).filter((n) => n.tag === 'a' && n.attrs.href).map((n) => [n.attrs['aria-label'] ?? fullText(n).trim(), n.attrs.href]));
    assert.strictEqual(hrefs['Whole genome'], wholeSampleRoute(GENOME_KEY, 'dashboard'), 'from a cluster the scope is the way back to the dashboard');
    assert.strictEqual(hrefs[`Previous cluster: ${GENOME_CLUSTERS[0]}`], clusterRoute(GENOME_KEY, GENOME_CLUSTERS[0], view), 'Prev and Next keep the view');
    assert.strictEqual(hrefs[`Next cluster: ${GENOME_CLUSTERS[2]}`], clusterRoute(GENOME_KEY, GENOME_CLUSTERS[2], view));
    assert.strictEqual(hrefs['About FunSuite-BGC-NP'], '#/pipeline');
    assert.strictEqual(hrefs['How to Use'], '#/help');
    assert.strictEqual(hrefs['FunSuite-BGC-NP: Home, start a job or open results'], '#/');
    assert.match(html, /<nav class="ctx-trail" aria-label="Sample and cluster">/);
    assert.match(html, /<span class="2xl:hidden">About<\/span><span class="hidden 2xl:inline">About FunSuite-BGC-NP<\/span>/, '"About" below 1536 px, the whole name from it');
    assert.doesNotMatch(html, /Prev BGC|Next BGC|Back to BGC Explorer|BGC Explorer<\/span><span class="text-slate-500/, 'the page keeps no breadcrumb, Back or Prev / Next of its own');
    assert.doesNotMatch(html, /Cluster 2 of \d+ in /, 'nor the "Cluster N of M in <sample>" line');
    assert.doesNotMatch(html, /NCBI:/, 'nor the organism card');
    assert.doesNotMatch(fullText(header), /Fungal Genome Mining/, 'nor the tagline in the header (the footer keeps its own line)');
    assert.doesNotMatch(fullText(find(parseHtml(html), (n) => n.tag === 'footer')), /\d steps/, 'nor a list of steps in the footer');
    assert.match(fullText(find(parseHtml(html), (n) => n.tag === 'footer')), /FunSuite-BGC-NP/, 'the footer stays');
  });

  it('draws the first cluster\'s Prev as a dashed, disabled link that stays in the keyboard order (no wrap-around)', async () => {
    const html = await renderApp(clusterRoute(GENOME_KEY, GENOME_CLUSTERS[0], 'bgc-mining'), contextOf(GENOME_REPORT, GENOME_KEY));
    const prev = find(barOf(html), (n) => n.tag === 'a' && n.attrs['aria-label'] === 'No previous cluster');
    assert.ok(prev, 'the stand-in is named');
    assert.strictEqual(prev.attrs.href, undefined, 'no address');
    assert.deepStrictEqual([prev.attrs.role, prev.attrs.tabindex, prev.attrs['aria-disabled']], ['link', '0', 'true']);
    assert.match(prev.attrs.class, /border-dashed/);
    const next = find(barOf(html), (n) => n.tag === 'a' && /^Next cluster: /.test(n.attrs['aria-label'] ?? ''));
    assert.ok(next.attrs.href, 'Next is a link');
  });

  it('a genome\'s whole-sample page: "Whole genome" is the path\'s current level, plain text, and the picker says how many clusters there are', async () => {
    const html = await renderApp(wholeSampleRoute(GENOME_KEY, 'clusters'), contextOf(GENOME_REPORT, GENOME_KEY));
    const trail = trailOf(html);
    const scope = find(trail, (n) => n.tag === 'span' && n.attrs['aria-current'] === 'true');
    assert.strictEqual(fullText(scope).trim(), 'Whole genome');
    assert.ok(!find(trail, (n) => n.tag === 'a' && fullText(n).trim() === 'Whole genome'), 'no link to the page the person is on');
    const picker = find(trail, (n) => n.tag === 'button' && /^Cluster: /.test(n.attrs['aria-label'] ?? ''));
    assert.strictEqual(picker.attrs['aria-label'], `Cluster: none chosen, ${GENOME_CLUSTERS.length} clusters in this sample`);
    assert.match(fullText(picker), new RegExp(`${GENOME_CLUSTERS.length} clusters\\s*Choose a cluster`));
    assert.strictEqual(labels(trail, 'a').filter((l) => /cluster:/.test(l)).length, 0, 'no Prev and Next with no cluster chosen');
  });

  it('a Starship of an opened folder: Prev and Next for the sample in the folder\'s order, "Whole Starship", a picker for its one cluster and no Prev and Next for it', async () => {
    const html = await renderApp(wholeSampleRoute(STARSHIP_KEY, 'dashboard'), contextOf(STARSHIP_REPORT, STARSHIP_KEY));
    const trail = trailOf(html);
    const names = labels(trail, 'a');
    const at = AVAILABLE.filter((s) => s.folder).findIndex((s) => s.id === STARSHIP_KEY);
    const folder = AVAILABLE.filter((s) => s.folder);
    assert.ok(names.includes(`Previous sample: ${folder[at - 1].name}`) && names.includes(`Next sample: ${folder[at + 1].name}`), `the neighbours in the folder's order: ${names}`);
    const hrefs = everyNodeHrefs(trail);
    assert.ok(hrefs.includes(wholeSampleRoute(folder[at + 1].id, 'dashboard')), 'a neighbour opens on its dashboard, its folder key one part of the address');
    assert.match(fullText(trail), /Whole Starship/);
    const picker = find(trail, (n) => n.tag === 'button' && /^Cluster: /.test(n.attrs['aria-label'] ?? ''));
    assert.strictEqual(picker.attrs['aria-label'], 'Cluster: none chosen, 1 cluster in this sample');
    assert.strictEqual(names.filter((l) => /cluster:/.test(l)).length, 0, 'a sample with one cluster has no Prev and Next for clusters');
    assert.match(html, /<nav class="ctx-trail" aria-label="Sample and cluster">/);
  });

  it('a Starship with no detected cluster (DERIVED from the real whole-sequence BGC): the path ends at the whole Starship, no cluster picker', async () => {
    const html = await renderApp(wholeSampleRoute(STARSHIP_KEY, 'dashboard'), contextOf(NO_CLUSTER_REPORT, STARSHIP_KEY));
    const trail = trailOf(html);
    assert.match(html, /<nav class="ctx-trail" aria-label="Sample and scope">/);
    assert.ok(!find(trail, (n) => n.tag === 'button' && /^Cluster: /.test(n.attrs['aria-label'] ?? '')), 'no picker that would open an empty list');
    assert.match(fullText(trail), /Whole Starship/);
  });

  it('the whole-sequence BGC of a Starship, named by an address, is the path\'s current level and no choice', async () => {
    const html = await renderApp(clusterRoute(STARSHIP_KEY, WHOLE.whole.consolidated_id, 'bgc-mining'), contextOf(NO_CLUSTER_REPORT, STARSHIP_KEY));
    const trail = trailOf(html);
    const current = everyNode(trail).filter((n) => n.attrs?.['aria-current'] === 'true').map((n) => fullText(n).trim());
    assert.deepStrictEqual(current, [WHOLE.whole.consolidated_id]);
    assert.ok(!find(trail, (n) => n.tag === 'button' && /^Cluster: /.test(n.attrs['aria-label'] ?? '')));
  });

  it('a sample the app does not hold yet: the sample picker alone, named by the sample', async () => {
    const html = await renderApp(wholeSampleRoute('SSB999999.1', 'dashboard'), contextOf(GENOME_REPORT, GENOME_KEY));
    const trail = trailOf(html);
    assert.ok(trail, 'the picker is there while the sample loads');
    assert.strictEqual(labels(trail, 'button').join('|'), 'Sample: SSB999999.1');
    assert.ok(!find(trail, (n) => n.attrs?.['aria-current'] === 'true'), 'no scope before the dataset');
  });

  it('a page that names no sample has the bar alone, and a link back to the results this tab had open (proposal §6.9)', async () => {
    const stored = { funsuite_last_results_route: clusterRoute(GENOME_KEY, GENOME_CLUSTERS[2], 'synteny') };
    const about = await renderApp('#/pipeline', contextOf(GENOME_REPORT, GENOME_KEY), stored);
    assert.ok(!trailOf(about), 'no pickers on a page that names no sample');
    const back = find(barOf(about), (n) => n.tag === 'a' && /^Back to /.test(n.attrs['aria-label'] ?? ''));
    assert.strictEqual(back.attrs['aria-label'].replace(/&amp;/g, '&'), `Back to ${GENOME_CLUSTERS[2]} · MIBiG & FunBGCs Synteny in ${GENOME_KEY}`);
    assert.strictEqual(back.attrs.href, clusterRoute(GENOME_KEY, GENOME_CLUSTERS[2], 'synteny'));
    const current = find(barOf(about), (n) => n.tag === 'a' && n.attrs['aria-label'] === 'About FunSuite-BGC-NP');
    assert.strictEqual(current.attrs['aria-current'], 'page', 'the current page of the application is marked');
    const home = await renderApp('#/', contextOf(GENOME_REPORT, GENOME_KEY), stored);
    assert.ok(find(barOf(home), (n) => n.tag === 'a' && /^Back to /.test(n.attrs['aria-label'] ?? '')), 'Home has the same bar');
    const nothing = await renderApp('#/help', contextOf(GENOME_REPORT, GENOME_KEY));
    assert.ok(!find(barOf(nothing), (n) => n.tag === 'a' && /^Back to /.test(n.attrs['aria-label'] ?? '')), 'a tab that showed no results has no link back');
    assert.strictEqual(find(barOf(nothing), (n) => n.tag === 'a' && n.attrs['aria-label'] === 'About FunSuite-BGC-NP').attrs['aria-current'], undefined);
    assert.strictEqual(find(barOf(nothing), (n) => n.tag === 'a' && fullText(n).trim() === 'How to Use').attrs['aria-current'], 'page');
  });

  it('has the view menu under the bar (T797), and no About or How to Use among its views: the application pages are the bar\'s, at every width', async () => {
    const html = await renderApp(wholeSampleRoute(GENOME_KEY, 'dashboard'), contextOf(GENOME_REPORT, GENOME_KEY));
    const tree = parseHtml(html);
    assert.ok(!find(tree, (n) => n.tag === 'nav' && n.attrs['aria-label'] === 'Main Pipeline Navigation'), 'the strip is gone');
    const header = find(tree, (n) => n.tag === 'header');
    const menu = find(header, (n) => n.tag === 'nav' && n.attrs['aria-label'] === 'Views of the whole genome');
    assert.ok(menu, 'the view menu is the second row of the header');
    const rows = header.children.filter((n) => n.tag === 'div');
    assert.strictEqual(rows.length, 2, 'two rows: the bar, then the menu');
    assert.ok(find(rows[0], (n) => hasClassName(n, 'ctx-bar')), 'the first row is the context bar');
    assert.ok(everyNode(rows[1]).some((n) => n.attrs?.['aria-label'] === 'Views of the whole genome'), 'the second row is the view menu');
    assert.ok(!everyNode(menu).some((n) => n.tag === 'a' && ['#/pipeline', '#/help'].includes(n.attrs.href)), 'the application pages are the bar\'s, at every width');
  });
});

/** The addresses of the links under `node`. */
function everyNodeHrefs(node) {
  return everyNode(node).filter((n) => n.tag === 'a' && n.attrs.href).map((n) => n.attrs.href);
}

describe('The two pickers\' panels, drawn open (T796, mock-ups a2 and a5)', () => {
  const renderPanel = async (file, name, props) => {
    const module = await load(file);
    return parseHtml(renderToStaticMarkup(React.createElement(module[name], { ...props, initiallyOpen: true })));
  };
  const groups = () => bar.sampleGroups(AVAILABLE, null);

  it('the sample picker opens a labelled group with a filter field, a status line and 369 links grouped by folder', async () => {
    const all = bar.sampleGroups(availableSamplesOf({ samples: SAMPLES }), null);
    const current = all[1].samples[0];
    const root = await renderPanel('components/layout/SamplePicker.tsx', 'SamplePicker', { current, groups: all });
    const button = find(root, (n) => n.tag === 'button');
    assert.strictEqual(button.attrs['aria-expanded'], 'true');
    assert.ok(button.attrs['aria-controls'], 'the button names its panel');
    const panel = find(root, (n) => n.attrs?.id === button.attrs['aria-controls']);
    assert.deepStrictEqual([panel.attrs.role, panel.attrs['aria-label'], panel.attrs.tabindex], ['group', 'Samples', '-1']);
    const field = find(panel, (n) => n.tag === 'input');
    assert.deepStrictEqual([field.attrs.type, field.attrs['aria-label'], field.attrs.placeholder], ['search', 'Filter the samples', 'Filter 369 samples by id, organism or strain']);
    assert.strictEqual(fullText(find(panel, (n) => n.attrs?.role === 'status')), '369 of 369 samples');
    const lists = everyNode(panel).filter((n) => n.tag === 'ul');
    assert.deepStrictEqual(lists.map((l) => l.attrs['aria-label']), ['Results folder of this server', '/Users/alexandre/funsuite-batch/starbase-curated-ebc-v0.2/results']);
    const items = everyNode(panel).filter((n) => n.attrs?.['data-picker-item'] !== undefined);
    assert.strictEqual(items.length, 369);
    assert.ok(items.every((a) => a.tag === 'a' && a.attrs.tabindex === '-1' && a.attrs.href.startsWith('#/s/') && a.attrs.href.endsWith('/all/dashboard')), 'every sample is a link to its dashboard, never a tab stop of its own');
    assert.strictEqual(items.filter((a) => a.attrs['aria-current'] === 'true').length, 1);
    assert.strictEqual(items.find((a) => a.attrs['aria-current'] === 'true').attrs.href, wholeSampleRoute(current.key, 'dashboard'));
    assert.ok(items.some((a) => a.attrs.href === '#/s/ab5f1d891200%2FSSB000003.1/all/dashboard'), 'the folder key is one part of the address');
    const home = find(panel, (n) => n.tag === 'a' && n.attrs.href === '#/');
    assert.match(fullText(home), /Open another results folder, or start a job \(Home\)/);
    assert.ok(everyNode(root).filter((n) => n.tag === 'button').every((b) => b.attrs.type === 'button'));
  });

  it('the cluster picker opens the real clusters of the genome with their position, class, span and genes, the current one marked, every link on the view kept', async () => {
    const entries = bar.clusterEntries(GENOME_REPORT.bgcs);
    const root = await renderPanel('components/layout/ClusterPicker.tsx', 'ClusterPicker', { sample: GENOME_KEY, entries, current: entries[2], view: 'synteny' });
    const button = find(root, (n) => n.tag === 'button');
    assert.strictEqual(button.attrs['aria-label'], `Cluster: ${entries[2].id}, 3 of ${entries.length}, ${entries[2].className}`);
    const panel = find(root, (n) => n.attrs?.id === button.attrs['aria-controls']);
    assert.strictEqual(panel.attrs['aria-label'], `Clusters of ${GENOME_KEY}`);
    assert.strictEqual(find(panel, (n) => n.tag === 'input').attrs.placeholder, `Filter ${entries.length} clusters by id, class or scaffold`);
    assert.strictEqual(fullText(find(panel, (n) => n.attrs?.role === 'status')), `${entries.length} of ${entries.length} clusters`);
    const items = everyNode(panel).filter((n) => n.attrs?.['data-picker-item'] !== undefined);
    assert.deepStrictEqual(items.map((a) => a.attrs.href), entries.map((e) => clusterRoute(GENOME_KEY, e.id, 'synteny')));
    assert.deepStrictEqual(items.map((a) => a.attrs['aria-current']), entries.map((e, i) => (i === 2 ? 'true' : undefined)));
    const words = fullText(items[2]);
    assert.ok(words.includes(entries[2].id) && words.includes(entries[2].className) && words.includes(entries[2].length) && words.includes(entries[2].genes));
    assert.ok(find(panel, (n) => n.tag === 'ol'), 'a numbered list');
  });

  it('a picker with no cluster chosen says how many there are, and a closed picker draws no panel', async () => {
    const entries = bar.clusterEntries(GENOME_REPORT.bgcs);
    const closed = parseHtml(renderToStaticMarkup(React.createElement((await load('components/layout/ClusterPicker.tsx')).ClusterPicker, { sample: GENOME_KEY, entries, current: null, view: 'bgc-mining' })));
    assert.ok(!find(closed, (n) => n.attrs?.role === 'group'), 'no panel while closed');
    const button = find(closed, (n) => n.tag === 'button');
    assert.strictEqual(button.attrs['aria-expanded'], 'false');
    assert.match(fullText(button), new RegExp(`${entries.length} clusters\\s*Choose a cluster`));
  });

  it('draws the long id of a sample with its head cut and its last 9 characters kept, whole in the name', async () => {
    const long = 'Redulis_v2.2.1_nuclear_v6_final_polished_round3_masked_contigs_min1kb';
    const current = { key: long, name: long, organism: 'Rickiella edulis Unclassified.', strain: 'NMJ514', folder: null };
    const root = await renderPanel('components/layout/SamplePicker.tsx', 'SamplePicker', { current, groups: [{ id: null, label: bar.OWN_GROUP_LABEL, samples: [current] }] });
    const button = find(root, (n) => n.tag === 'button');
    assert.strictEqual(button.attrs['aria-label'], `Sample: ${long}, Rickiella edulis Unclassified. NMJ514`);
    const spans = everyNode(button).filter((n) => n.tag === 'span');
    const head = spans.find((n) => (n.attrs.class ?? '').includes('truncate') && fullText(n).startsWith('Redulis_v2'));
    const tail = spans.find((n) => (n.attrs.class ?? '').includes('shrink-0') && fullText(n) === long.slice(-9));
    assert.ok(head && tail && fullText(head) + fullText(tail) === long, 'head and tail are the id');
    assert.strictEqual(button.attrs.style === undefined, true, 'the length is on the picker\'s box');
    const box = find(root, (n) => (n.attrs?.class ?? '').includes('ctx-pick-sample'));
    assert.match(box.attrs.style, new RegExp(`--id-ch:${long.length}`));
    assert.deepStrictEqual(groups().length > 0, true);
  });
});
