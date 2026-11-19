// T798: the page of a cluster, RENDERED (Vite's `ssrLoadModule`, `react-dom/server`, as `resultsPlaceRender.test.mjs` does; a server-side render runs no effect and no click, so what is read is the
// first frame an address gives): its heading said once, the one-row gene strip with its legend and its `Show the full track` button, the title of the view, the CASSIS card in BGC Mining's view and
// in no other, a Starship's cluster with no Starship Machinery view, the full track's card without a heading of its own, and the width of the page column. The records are real: the cut-down BGC_044
// of Af293 NC_007199.1 with its BGC Annotate roles (`localizationSecretion.records.json`), BGC_003 of Af293 with the CASSIS boundaries (`cassisBoundaries.records.json`) and the whole-sequence BGC
// of a Starship (`sequenceGenes.records.json`). Only the BgcDataContext is stood in for. The report each cluster sits in is DERIVED (the scenario `full` of `miningScenarios.mjs` with these BGCs).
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
const clone = (value) => JSON.parse(JSON.stringify(value));
const SEQUENCE = json('sequenceGenes.records.json');
const ANNOTATED = json('localizationSecretion.records.json').bgcs.find((b) => b.consolidated_id === 'BGC_044_NC_007199.1');
const CASSIS = json('cassisBoundaries.records.json').bgcs.chr6_BGC_003;

const GENOME_KEY = scenarios.full.sample_id;
const STARSHIP_KEY = 'ab5f1d891200/SSB000756.1';
// DERIVED: the annotated cluster takes the tool predictions of a cluster of the scenario, so BGC Mining's view has its table; a second cluster has the same genes and the real CASSIS boundaries of
// BGC_003 (the cut-down record holds the boundaries but only the locus tags of its genes); a third has no BGC Annotate summary, so the BGC Mining tools give every role
const annotated = { ...clone(ANNOTATED), tool_predictions: clone(scenarios.full.bgcs[0].tool_predictions) };
const withCassis = { ...clone(annotated), consolidated_id: CASSIS.consolidated_id, cassis_boundary_evidence: clone(CASSIS.cassis_boundary_evidence), cassis_boundaries: clone(CASSIS.cassis_boundaries) };
const unsummarised = { ...clone(annotated), consolidated_id: 'BGC_900_NC_007199.1', annotation: null, genes: annotated.genes.map((g) => ({ ...g, annotation: null })) };
const GENOME_REPORT = { ...scenarios.full, organism: 'Aspergillus fumigatus', strain: 'Af293', species: 'Aspergillus fumigatus', bgcs: [annotated, withCassis, unsummarised] };
const STARSHIP_REPORT = { ...SEQUENCE, sample_id: 'SSB000756.1' };
const WHOLE_BGC = json('wholeSequence.records.json').whole;
const WHOLE_REPORT = { ...SEQUENCE, sample_id: 'SSB000384.1', bgcs: [WHOLE_BGC] };
const ANNOTATED_ID = annotated.consolidated_id;
const CASSIS_ID = withCassis.consolidated_id;
const UNSUMMARISED_ID = unsummarised.consolidated_id;
const STARSHIP_CLUSTER = SEQUENCE.bgcs[0].consolidated_id;

const contextOf = (report, served) => ({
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

function install(hash, context) {
  const store = new Map();
  const storage = { getItem: (k) => (store.has(k) ? store.get(k) : null), setItem: (k, v) => store.set(k, String(v)), removeItem: (k) => store.delete(k) };
  globalThis.window = { location: { hash }, history: { replaceState: () => {} }, addEventListener: () => {}, removeEventListener: () => {}, matchMedia: () => ({ matches: false }) };
  globalThis.sessionStorage = storage;
  globalThis.localStorage = storage;
  globalThis.__bgcTestContext = context;
}
async function renderApp(hash, context) {
  install(hash, context);
  const { App } = await load('App.tsx');
  return renderToStaticMarkup(React.createElement(App));
}
const everyNode = (node) => [node, ...(node.children ?? []).flatMap(everyNode)];
const find = (html, predicate) => everyNode(parseHtml(html)).filter(predicate);
const byTestId = (html, id) => find(html, (n) => n.attrs?.['data-testid'] === id);

describe('The page of a cluster says the cluster once, opens on a one-row gene strip and draws the view under its own title (T798)', () => {
  it('has one top heading, visible, the cluster\'s id, and the facts of the cluster on its line', async () => {
    const html = await renderApp(clusterRoute(GENOME_KEY, ANNOTATED_ID, 'bgc-mining'), contextOf(GENOME_REPORT, GENOME_KEY));
    const h1 = find(html, (n) => n.tag === 'h1');
    assert.strictEqual(h1.length, 1, 'one top heading: the app\'s screen-reader one is not drawn over the page\'s own');
    assert.strictEqual(fullText(h1[0]).trim(), ANNOTATED_ID);
    assert.strictEqual(h1[0].attrs.id, 'place-heading', 'it is the heading a script can focus');
    assert.strictEqual(h1[0].attrs.tabindex, '-1');
    assert.doesNotMatch(h1[0].attrs.class ?? '', /sr-only/, 'it is a visible heading');
    assert.strictEqual(fullText(byTestId(html, 'cluster-heading-class')[0]).trim(), 'NRPS');
    assert.match(fullText(byTestId(html, 'cluster-heading-tier')[0]), /^Consensus tier\s+Medium$|^Consensus tier\s+Medium\s+\(\d+ tools?\)$/, 'an older report\'s tier is its word, counted in tools');
    assert.strictEqual(fullText(byTestId(html, 'cluster-heading-location')[0]).trim(), 'NC_007199.1:2,273,973-2,410,042 (136.1 kb)');
    assert.strictEqual(fullText(byTestId(html, 'cluster-heading-genes')[0]).trim(), '37 genes');
    // said once: the track's card (shown only on request) and the strip repeat none of it
    assert.strictEqual(find(html, (n) => n.tag === 'span' && fullText(n).trim() === ANNOTATED_ID && n.attrs?.class?.includes('font-mono') && n.attrs.class.includes('font-bold')).length, 0, 'no second heading of the id in a card');
  });

  it('opens on the strip: 37 shapes, the legend with its counts, the caption, the figure named by its counts, and the button that opens the full track', async () => {
    const html = await renderApp(clusterRoute(GENOME_KEY, ANNOTATED_ID, 'bgc-mining'), contextOf(GENOME_REPORT, GENOME_KEY));
    const strip = byTestId(html, 'cluster-gene-strip');
    assert.strictEqual(strip.length, 1);
    const polygons = everyNode(strip[0]).filter((n) => n.tag === 'polygon');
    assert.strictEqual(polygons.length, 37, 'one shape for each gene');
    assert.ok(polygons.every((p) => p.attrs['vector-effect'] === 'non-scaling-stroke' && (p.children ?? []).some((c) => c.tag === 'title')), 'every shape has its words in a title');
    assert.strictEqual(polygons.filter((p) => /stroke-dasharray|3 2/.test(JSON.stringify(p.attrs))).length, 2, 'the two genes of the role Unknown are dashed outlines');
    assert.match(fullText(byTestId(html, 'cluster-gene-strip-caption')[0]), /^NC_007199\.1, 37 genes by role \(BGC Annotate\)$/);
    const legend = fullText(byTestId(html, 'cluster-gene-strip-legend')[0]);
    assert.match(legend, /Scaffold biosynthesis 3/);
    assert.match(legend, /Unknown, conserved 12/);
    assert.match(legend, /Unknown 2/);
    const svg = byTestId(html, 'cluster-gene-strip-svg')[0];
    assert.strictEqual(svg.attrs.role, 'img');
    assert.match(svg.attrs['aria-label'], /^Gene map of BGC_044_NC_007199\.1: 37 genes\. Scaffold biosynthesis 3, /);
    assert.strictEqual(svg.attrs.width, '100%');
    assert.strictEqual(svg.attrs.height, '56');
    const button = byTestId(html, 'show-full-track');
    assert.strictEqual(button.length, 1);
    assert.strictEqual(button[0].tag, 'button');
    assert.strictEqual(button[0].attrs.type, 'button');
    assert.strictEqual(button[0].attrs['aria-expanded'], 'false');
    assert.strictEqual(fullText(button[0]).trim(), 'Show the full track');
    // the full track is not mounted: none of its tracks, its mini-map or its shortcuts are in the page
    assert.doesNotMatch(html, /Track 1: Consolidated|Mini-Map|Shortcuts:|data-testid="show-strip"/);
  });

  it('draws the view under its own title, a step\'s without its number, and the CASSIS card in BGC Mining\'s view alone', async () => {
    const context = contextOf(GENOME_REPORT, GENOME_KEY);
    const titles = { 'bgc-mining': 'BGC Mining', 'bgc-annotate': 'BGC Annotate', 'chemical-structure': 'Chemical Structure', 'chemical-classification': 'Chemical Classification', 'bioactivity-properties': 'Bioactivity & Properties', 'starship-machinery': 'Starship Machinery', synteny: 'MIBiG & FunBGCs Synteny' };
    for (const [view, title] of Object.entries(titles)) {
      const html = await renderApp(clusterRoute(GENOME_KEY, CASSIS_ID, view), contextOf(GENOME_REPORT, GENOME_KEY));
      const h2 = find(html, (n) => n.tag === 'h2' && n.attrs?.id === 'cluster-view-title');
      assert.strictEqual(h2.length, 1, `${view}: one view title`);
      assert.strictEqual(fullText(h2[0]).trim().replace(/&amp;/g, '&'), title, `${view}: the title is the step's own words`);
      assert.strictEqual(byTestId(html, 'cluster-gene-strip').length, 1, `${view}: the strip is on every view of the cluster`);
      assert.strictEqual(byTestId(html, 'cassis-boundaries-card').length, view === 'bgc-mining' ? 1 : 0, `${view}: the CASSIS card belongs to BGC Mining's view alone`);
    }
    void context;
  });

  it('puts the CASSIS card under the tool predictions, and draws none for a cluster with no list', async () => {
    const withList = await renderApp(clusterRoute(GENOME_KEY, CASSIS_ID, 'bgc-mining'), contextOf(GENOME_REPORT, GENOME_KEY));
    assert.ok(withList.indexOf('Tool predictions') > 0 && withList.indexOf('Tool predictions') < withList.indexOf('data-testid="cassis-boundaries-card"'), 'the card follows the table it compares');
    const without = await renderApp(clusterRoute(GENOME_KEY, ANNOTATED_ID, 'bgc-mining'), contextOf(GENOME_REPORT, GENOME_KEY));
    assert.strictEqual(byTestId(without, 'cassis-boundaries-card').length, 0);
  });

  it('colours a cluster BGC Annotate has no summary of by the BGC Mining tools, and says so in the caption', async () => {
    const html = await renderApp(clusterRoute(GENOME_KEY, UNSUMMARISED_ID, 'bgc-mining'), contextOf(GENOME_REPORT, GENOME_KEY));
    assert.match(fullText(byTestId(html, 'cluster-gene-strip-caption')[0]), /by role \(BGC Mining tools\)$/);
    assert.match(fullText(byTestId(html, 'cluster-gene-strip-legend')[0]), /Unknown \d+|Core Biosynthetic \d+|Additional \/ Tailoring \d+/);
    assert.strictEqual(find(html, (n) => n.tag === 'polygon').length, 37);
  });

  it('a Starship\'s cluster: one heading, the strip, and no Starship Machinery view in the menu', async () => {
    const html = await renderApp(clusterRoute(STARSHIP_KEY, STARSHIP_CLUSTER, 'bgc-mining'), contextOf(STARSHIP_REPORT, STARSHIP_KEY));
    assert.strictEqual(find(html, (n) => n.tag === 'h1').length, 1);
    assert.strictEqual(byTestId(html, 'cluster-heading-whole-sequence').length, 0, 'a cluster a detector called is no whole-sequence BGC');
    assert.strictEqual(byTestId(html, 'cluster-gene-strip').length, 1);
    const menu = find(html, (n) => n.tag === 'nav' && n.attrs?.['aria-label'] === `Views of ${STARSHIP_CLUSTER}`)[0];
    const hrefs = everyNode(menu).filter((n) => n.tag === 'a').map((a) => a.attrs.href);
    assert.ok(!hrefs.includes(clusterRoute(STARSHIP_KEY, STARSHIP_CLUSTER, 'starship-machinery')), 'a Starship\'s machinery is on its dashboard, not a view of its cluster');
    assert.strictEqual(hrefs.length, 6);
  });

  it('the whole-sequence BGC of a Starship has no tier: its tag stands in the heading\'s place', async () => {
    const html = await renderApp(clusterRoute('ab5f1d891200/SSB000384.1', WHOLE_BGC.consolidated_id, 'bgc-mining'), contextOf(WHOLE_REPORT, 'ab5f1d891200/SSB000384.1'));
    assert.strictEqual(find(html, (n) => n.tag === 'h1').length, 1);
    assert.strictEqual(byTestId(html, 'cluster-heading-tier').length, 0, 'nothing predicted it, so it has no tier');
    assert.match(fullText(byTestId(html, 'cluster-heading-whole-sequence')[0]), /^Whole sequence, no detector called it$/);
    assert.strictEqual(byTestId(html, 'whole-sequence-note').length, 1, 'the page\'s note says what the rule is, once');
  });

  it('a cluster with no gene record says so in one line and keeps the button that opens the full track (its tool evidence)', async () => {
    const empty = { ...clone(annotated), genes: [] };
    const html = await renderApp(clusterRoute(GENOME_KEY, empty.consolidated_id, 'bgc-mining'), contextOf({ ...GENOME_REPORT, bgcs: [empty] }, GENOME_KEY));
    assert.strictEqual(fullText(byTestId(html, 'cluster-gene-strip-none')[0]).trim(), 'No gene records for this BGC');
    assert.strictEqual(byTestId(html, 'cluster-gene-strip-svg').length, 0, 'nothing is drawn over nothing');
    assert.strictEqual(byTestId(html, 'show-full-track').length, 1);
    assert.strictEqual(fullText(byTestId(html, 'cluster-heading-genes')[0]).trim(), '0 genes');
  });
});

describe('The full track keeps its card, without a heading of its own, and the way back to the strip (T798)', () => {
  it('draws the card with `Show the one-row strip` (expanded) and the controls, and no cluster id, class or coordinates line', async () => {
    install(clusterRoute(GENOME_KEY, ANNOTATED_ID), contextOf(GENOME_REPORT, GENOME_KEY));
    const { GenomicTrackCanvas } = await load('components/visualizer/GenomicTrackCanvas.tsx');
    const html = renderToStaticMarkup(React.createElement(GenomicTrackCanvas, { bgc: annotated, selectedGene: null, onSelectGene: () => {}, onShowStrip: () => {}, focusOnMount: false }));
    const toggle = byTestId(html, 'show-strip');
    assert.strictEqual(toggle.length, 1);
    assert.strictEqual(toggle[0].attrs['aria-expanded'], 'true');
    assert.strictEqual(fullText(toggle[0]).trim(), 'Show the one-row strip');
    assert.match(html, /aria-label="Zoom in genomic track"/);
    assert.match(html, /Export/);
    assert.doesNotMatch(html, new RegExp(`>${ANNOTATED_ID}<`), 'the card does not say the cluster again');
    assert.doesNotMatch(html, /NC_007199\.1:2,273,973/, 'nor its place');
    assert.match(html, /Active only while the focus is in this track/, 'its keys stay scoped to its card');
    const bare = renderToStaticMarkup(React.createElement(GenomicTrackCanvas, { bgc: annotated, selectedGene: null, onSelectGene: () => {} }));
    assert.strictEqual(byTestId(bare, 'show-strip').length, 0, 'a track given no way back draws none');
  });
});

describe('The page column is wide on a page of the results and narrow on a page of prose (T798)', () => {
  it('marks the app\'s root `data` for a place of the results, `prose` for Home, About, How to Use and the rules (Progress shares the rule: a page that is no place of the results)', async () => {
    const context = contextOf(GENOME_REPORT, GENOME_KEY);
    const data = await renderApp(clusterRoute(GENOME_KEY, ANNOTATED_ID, 'bgc-mining'), context);
    assert.match(data, /<div data-page-width="data" class="min-h-screen/);
    assert.match(await renderApp(wholeSampleRoute(GENOME_KEY, 'dashboard'), context), /<div data-page-width="data" /);
    for (const route of ['#/', '#/pipeline', '#/help', '#/rules']) {
      assert.match(await renderApp(route, context), /<div data-page-width="prose" /, `${route} is prose`);
    }
    // the bars, the page and the footer read the one variable
    const html = data;
    assert.strictEqual((html.match(/max-w-\[var\(--page-max\)\]/g) ?? []).length, 4, 'the context bar, the view menu row, the page and the footer');
    assert.doesNotMatch(html, /max-w-7xl/);
  });
});
