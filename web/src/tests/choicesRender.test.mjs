// T799: the choices inside a view are the address's, RENDERED (Vite's `ssrLoadModule`, `react-dom/server`, as `resultStates.test.mjs` does; a server render runs no click and no effect, so what is
// read is the first frame an address gives, and a click is the link's own `href`, which is what a click follows). Three groups:
//   1. `SegmentedControl`, the one switch of the app: a labelled group of links, the shown option `aria-current`, the project's ring pair, 24 px, a dark pair for every colour;
//   2. what the address chooses in the places that had a switch or a filter: the genes of a Gene Prediction sequence (`genes`, `gene`), the page of the cluster table (`page`) with its
//      links, and the filters the REAL `BgcDataProvider` reads from the address (`class`, `tier`, `q` ...);
//   3. an address the page does not know: every name falls to its default, nothing throws.
// Records are real and cut down: the Gene Prediction sample of `outsideGenes.records.json` (SSB000082.1), the three clusters of `annotateStates.scenarios.json` (Af293) made into 35 for the
// pager, the six clusters of `curatedChemistry.records.json` for the filters.
import { after, before, describe, it } from 'node:test';
import assert from 'node:assert';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

import { createServer } from 'vite';
import React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { emptyComponents, fullText, parseHtml } from './htmlReader.mjs';
import { routeWithQuery } from '../utils/viewRoute.ts';
import { scenarios as miningScenarios } from './miningScenarios.mjs';

const here = path.dirname(fileURLToPath(import.meta.url));
const webRoot = path.resolve(here, '..', '..');
const json = (name) => JSON.parse(fs.readFileSync(path.join(here, name), 'utf-8'));
const clone = (value) => JSON.parse(JSON.stringify(value));
const GENES = json('outsideGenes.records.json');
const SCENARIO = json('annotateStates.scenarios.json').normal;
const CURATED = Object.values(json('curatedChemistry.records.json').records);

const SAMPLE = 'SSB000082.1';
const GENOME = 'NC_007199.1';
const everyNode = (node) => [node, ...(node.children ?? []).flatMap(everyNode)];
const find = (html, predicate) => everyNode(parseHtml(html)).filter(predicate);
const hrefOf = (a) => a.attrs.href.replace(/&amp;/g, '&');

// ---------------------------------------------------------------------------------------------
// 1. the one switch
// ---------------------------------------------------------------------------------------------
describe('SegmentedControl is one labelled group of links, the shown option current, with the project\'s ring and 24 px (T799)', () => {
  let vite;
  let load;
  before(async () => {
    vite = await createServer({
      root: webRoot,
      configFile: false,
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
  const control = async (props) => {
    const { SegmentedControl } = await load('components/common/SegmentedControl.tsx');
    return renderToStaticMarkup(React.createElement(SegmentedControl, props));
  };
  const BASE = { label: 'Chemistry shown', caption: 'Show', testId: 'switch', value: 'b', options: [{ id: 'a', label: 'Alpha (2)', href: '#/s/x/c/v' }, { id: 'b', label: 'Beta', href: '#/s/x/c/v?show=b', title: 'The second' }, { id: 'c', label: 'Gamma', href: '#/s/x/c/v?show=c', ariaLabel: 'Gamma, with a longer name' }] };

  it('is a group named by its label, with its caption, and one link for each option', async () => {
    const html = await control(BASE);
    const [group] = find(html, (n) => n.attrs?.['data-testid'] === 'switch');
    assert.strictEqual(group.tag, 'div');
    assert.strictEqual(group.attrs.role, 'group');
    assert.strictEqual(group.attrs['aria-label'], 'Chemistry shown');
    assert.strictEqual(fullText(find(html, (n) => n.tag === 'span')[0]).trim(), 'Show');
    const links = find(html, (n) => n.tag === 'a');
    assert.deepStrictEqual(links.map((a) => fullText(a).trim()), ['Alpha (2)', 'Beta', 'Gamma']);
    assert.deepStrictEqual(links.map(hrefOf), ['#/s/x/c/v', '#/s/x/c/v?show=b', '#/s/x/c/v?show=c']);
    assert.strictEqual(find(html, (n) => n.tag === 'button').length, 0, 'no button: a choice is an address');
    assert.doesNotMatch(html, /aria-pressed/);
  });

  it('marks the option shown `aria-current` and no other, with a border and a ring, never colour alone', async () => {
    const links = find(await control(BASE), (n) => n.tag === 'a');
    assert.deepStrictEqual(links.map((a) => a.attrs['aria-current']), [undefined, 'true', undefined]);
    assert.match(links[1].attrs.class, /border-cyan-700 dark:border-cyan-500 ring-2 ring-cyan-700 dark:ring-cyan-500/);
    assert.doesNotMatch(links[0].attrs.class, /ring-2 ring-cyan-700/);
    assert.match(links[0].attrs.class, /border-slate-500 dark:border-slate-500/, 'the others have a plain border at 3:1 in both themes');
  });

  it('gives each option its tooltip and accessible name when it has them, and every one 24 px, the ring pair and a dark pair for each colour', async () => {
    const links = find(await control(BASE), (n) => n.tag === 'a');
    assert.strictEqual(links[1].attrs.title, 'The second');
    assert.strictEqual(links[2].attrs['aria-label'], 'Gamma, with a longer name');
    for (const link of links) {
      assert.match(link.attrs.class, /\bmin-h-6\b/);
      assert.match(link.attrs.class, /focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:outline-none/);
      assert.match(link.attrs.class, /\bbg-(?:white|cyan-50) dark:bg-/);
      assert.match(link.attrs.class, /text-slate-900 dark:text-slate-100/);
      assert.doesNotMatch(link.attrs.class, /\bopacity-/);
    }
  });

  it('has no caption element when none is given, and leaves every option unmarked when the value is none of them', async () => {
    const html = await control({ ...BASE, caption: undefined, value: 'z' });
    assert.strictEqual(find(html, (n) => n.tag === 'span').length, 0);
    assert.deepStrictEqual(find(html, (n) => n.tag === 'a').map((a) => a.attrs['aria-current']), [undefined, undefined, undefined]);
  });
});

// ---------------------------------------------------------------------------------------------
// 2. what the address chooses
// ---------------------------------------------------------------------------------------------
describe('The genes, the page and the filters are read from the address (T799)', () => {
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
    const { setRenderedRoute } = await load('utils/hashRoute.ts');
    setRenderedRoute('#/');
    await vite?.close();
  });

  const render = async (route, file, name, props, context) => {
    const { setRenderedRoute } = await load('utils/hashRoute.ts');
    setRenderedRoute(route);
    globalThis.__bgcTestContext = context;
    const mod = await load(file);
    return renderToStaticMarkup(React.createElement(mod[name], props));
  };

  // -- the genes of a Gene Prediction sequence: `genes` and `gene` (the Starship's Genes view, T803: its own render test, `starshipGenesRender.test.mjs`, holds the table, the filter and the page)
  const genesContext = () => ({ report: { ...clone(GENES), taxonomy: GENES.taxonomy ?? [] }, availableSamples: [], isLoading: false, servedSampleId: SAMPLE, setSelectedBgcId: () => {}, loadSampleById: () => {} });
  const genesPage = (query) => render(routeWithQuery(`#/s/${SAMPLE}/all/genes`, query), 'pages/StarshipGenesPage.tsx', 'StarshipGenesPage', { headingId: 'place-heading' }, genesContext());
  const OUTSIDE = GENES.genes_outside_bgcs.map((g) => g.locus_tag);
  const rowsOf = (html) => html.split('data-testid="starship-gene-row"').slice(1);
  const opened = (html) => find(html, (n) => n.tag === 'a' && n.attrs?.['aria-expanded'] === 'true' && / the evidence its summary rests on$/.test(n.attrs['aria-label'] ?? ''));

  it('shows the table of every gene by default, its switch linking to the plain address and to `genes=outside`', async () => {
    const html = await genesPage({});
    assert.strictEqual(rowsOf(html).length, 8);
    const switchNode = find(html, (n) => n.attrs?.['data-testid'] === 'starship-genes-switch')[0];
    const links = everyNode(switchNode).filter((n) => n.tag === 'a');
    assert.deepStrictEqual(links.map((a) => fullText(a).trim()), ['All genes (8)', 'Outside every cluster (3)']);
    assert.deepStrictEqual(links.map((a) => a.attrs['aria-current']), ['true', undefined]);
    assert.deepStrictEqual(links.map(hrefOf), [`#/s/${SAMPLE}/all/genes`, `#/s/${SAMPLE}/all/genes?genes=outside`]);
  });

  it('shows the genes outside every cluster when the address says `genes=outside`, with the other option current and linking back to the plain address', async () => {
    const html = await genesPage({ genes: 'outside' });
    const t = fullText(parseHtml(html));
    assert.strictEqual(rowsOf(html).length, 3);
    for (const tag of OUTSIDE) assert.ok(t.includes(tag), `${tag} is listed`);
    const links = everyNode(find(html, (n) => n.attrs?.['data-testid'] === 'starship-genes-switch')[0]).filter((n) => n.tag === 'a');
    assert.deepStrictEqual(links.map((a) => a.attrs['aria-current']), [undefined, 'true']);
  });

  it('opens the gene the address names in the table it names, and a gene of the other table opens nothing', async () => {
    const [outsideTag] = OUTSIDE;
    const open = await genesPage({ genes: 'outside', gene: outsideTag });
    const expanded = opened(open);
    assert.strictEqual(expanded.length, 1);
    assert.match(expanded[0].attrs['aria-label'], new RegExp(`^${outsideTag}: close the evidence`));
    assert.match(open, /id="annotation-evidence-drawer"/);
    // the same tag in the table of every gene (the default): it is one of them, so it opens there too
    assert.strictEqual(opened(await genesPage({ gene: outsideTag })).length, 1);
    const none = await genesPage({ genes: 'outside', gene: 'NOT_A_GENE' });
    assert.doesNotMatch(none, /id="annotation-evidence-drawer"/);
  });

  it('the links of the switch drop the open gene: it belongs to the table it was opened in', async () => {
    const html = await genesPage({ genes: 'outside', gene: OUTSIDE[0] });
    const links = everyNode(find(html, (n) => n.attrs?.['data-testid'] === 'starship-genes-switch')[0]).filter((n) => n.tag === 'a');
    assert.deepStrictEqual(links.map(hrefOf), [`#/s/${SAMPLE}/all/genes`, `#/s/${SAMPLE}/all/genes?genes=outside`]);
  });

  it('draws nothing empty for any address of the genes, and falls to the default for a word it does not know', async () => {
    for (const query of [{}, { genes: 'outside' }, { genes: 'outside', gene: OUTSIDE[1] }, { gene: 'NOT_A_GENE' }]) assert.deepStrictEqual(emptyComponents(await genesPage(query)), []);
    const unknown = await render(`#/s/${SAMPLE}/all/genes?genes=everything&gene=%E0%A4%A`, 'pages/StarshipGenesPage.tsx', 'StarshipGenesPage', { headingId: 'place-heading' }, genesContext());
    assert.strictEqual(rowsOf(unknown).length, 8, 'an unknown table is the default one');
  });

  // -- the gene cluster family network: `layout`, `class` and `q` (the report `full` of the mining scenarios holds two BGCs in a family each)
  const networkReport = () => structuredClone(miningScenarios.full);
  const networkContext = (report) => ({ report, filteredBgcs: report.bgcs, selectedBgc: report.bgcs[0], availableSamples: [], isLoading: false, servedSampleId: report.sample_id, setSelectedBgcId: () => {}, loadSampleById: () => {} });
  const network = (query) => {
    const report = networkReport();
    return render(routeWithQuery(`#/s/${report.sample_id}/all/gcf-network`, query), 'components/network/GcfNetworkGraph.tsx', 'GcfNetworkGraph', {}, networkContext(report));
  };

  it('opens the network in the orbit layout and links the grid to `layout=grid`; the address `layout=grid` shows the grid and links back to the plain address', async () => {
    const report = networkReport();
    const base = `#/s/${report.sample_id}/all/gcf-network`;
    const orbits = await network({});
    const links = everyNode(find(orbits, (n) => n.attrs?.['data-testid'] === 'gcf-layout-switch')[0]).filter((n) => n.tag === 'a');
    assert.deepStrictEqual(links.map((a) => a.attrs['aria-label']), ['Orbits: concentric orbit layout', 'Grid matrix layout']);
    assert.deepStrictEqual(links.map((a) => a.attrs['aria-current']), ['true', undefined]);
    assert.deepStrictEqual(links.map(hrefOf), [base, `${base}?layout=grid`]);
    const grid = await network({ layout: 'grid' });
    const gridLinks = everyNode(find(grid, (n) => n.attrs?.['data-testid'] === 'gcf-layout-switch')[0]).filter((n) => n.tag === 'a');
    assert.deepStrictEqual(gridLinks.map((a) => a.attrs['aria-current']), [undefined, 'true']);
    assert.deepStrictEqual(gridLinks.map(hrefOf), [base, `${base}?layout=grid`]);
    assert.doesNotMatch(grid, /aria-pressed/);
  });

  it('reads the class filter and the search words from the address: a class no BGC has is `All`, a class one has narrows the list', async () => {
    const report = networkReport();
    const withFamily = report.bgcs.filter((b) => b.gcf_id);
    const klass = withFamily[0].consensus_class;
    const select = (html) => find(html, (n) => n.tag === 'select' && n.attrs?.['aria-label'] === 'Filter by biosynthetic class')[0];
    const selected = (html) => everyNode(select(html)).filter((n) => n.tag === 'option' && n.attrs.selected !== undefined).map((n) => n.attrs.value);
    assert.deepStrictEqual(selected(await network({ class: klass })), [klass]);
    assert.deepStrictEqual(selected(await network({ class: 'Nonsense' })), ['All']);
    const search = (html) => find(html, (n) => n.tag === 'input' && n.attrs?.['aria-label'] === 'Search BGC or GCF')[0];
    assert.strictEqual(search(await network({ q: 'BGC_00' })).attrs.value, 'BGC_00');
    assert.strictEqual(search(await network({})).attrs.value, '');
  });

  // -- the page of the cluster table
  const bgcs125 = Array.from({ length: 125 }, (_, i) => {
    const source = SCENARIO.bgcs[i % SCENARIO.bgcs.length];
    return { ...clone(source), consolidated_id: `BGC_${String(i + 1).padStart(3, '0')}_${GENOME}` };
  });
  const gridContext = (list = bgcs125) => ({
    report: { sample_id: GENOME, organism: 'Aspergillus fumigatus Af293', taxonomy: [], bgcs: bgcs125, tools_detected: [], metadata: SCENARIO.metadata },
    availableSamples: [],
    isLoading: false,
    servedSampleId: GENOME,
    setSelectedBgcId: () => {},
    loadSampleById: () => {},
    filteredBgcs: list,
  });
  const grid = (query, list) => render(routeWithQuery(`#/s/${GENOME}/all/clusters`, query), 'components/explorer/BgcDataGrid.tsx', 'BgcDataGrid', { onInspectBgc: () => {} }, gridContext(list));
  // the id is drawn in parts with a word break after each underscore (`Breakable`): the text, read whole, is the id
  const rowIds = (html) => find(html, (n) => n.tag === 'a' && /^Inspect BGC /.test(n.attrs?.['aria-label'] ?? '')).map((a) => fullText(a).replace(/\s+/g, ''));
  const pager = (html) => find(html, (n) => /^(?:No )?(?:previous|next) page$/i.test(n.attrs?.['aria-label'] ?? ''));
  const pageWords = (html) => fullText(parseHtml(html)).replace(/\s+/g, ' ').match(/Page \d+ of \d+/)?.[0] ?? null;

  it('lists 50 clusters of the page the address names, with the pager as links to the pages next to it', async () => {
    const first = await grid({});
    assert.strictEqual(pageWords(first), 'Page 1 of 3');
    assert.deepStrictEqual(rowIds(first), bgcs125.slice(0, 50).map((b) => b.consolidated_id));
    const [previous, next] = pager(first);
    assert.strictEqual(previous.tag, 'span', 'no page before the first: the control stays, dashed and aria-disabled, no link');
    assert.strictEqual(previous.attrs['aria-disabled'], 'true');
    assert.strictEqual(previous.attrs['aria-label'], 'No previous page');
    assert.strictEqual(next.tag, 'a');
    assert.strictEqual(hrefOf(next), `#/s/${GENOME}/all/clusters?page=2`);
    const second = await grid({ page: 2 });
    assert.strictEqual(pageWords(second), 'Page 2 of 3');
    assert.deepStrictEqual(rowIds(second), bgcs125.slice(50, 100).map((b) => b.consolidated_id));
    const [back, forth] = pager(second);
    assert.strictEqual(hrefOf(back), `#/s/${GENOME}/all/clusters`, 'page 1 is the default: it has no `page` in its address');
    assert.strictEqual(hrefOf(forth), `#/s/${GENOME}/all/clusters?page=3`);
    const last = await grid({ page: 3 });
    assert.deepStrictEqual(rowIds(last), bgcs125.slice(100).map((b) => b.consolidated_id));
    assert.strictEqual(pager(last)[1].tag, 'span', 'no page after the last');
    assert.strictEqual(pager(last)[1].attrs['aria-disabled'], 'true');
  });

  it('keeps the page the address names inside the pages there are, and the pager follows the page shown', async () => {
    const past = await grid({ page: 99 });
    assert.strictEqual(pageWords(past), 'Page 3 of 3');
    assert.deepStrictEqual(rowIds(past), bgcs125.slice(100).map((b) => b.consolidated_id));
    assert.strictEqual(hrefOf(pager(past)[0]), `#/s/${GENOME}/all/clusters?page=2`, 'Previous goes to the page before the one SHOWN, not before the one asked for');
    // a filter that shortens the list to one page: the page the address names is past its end, the one page is shown
    const short = await grid({ page: 3 }, bgcs125.slice(0, 4));
    assert.deepStrictEqual(rowIds(short), bgcs125.slice(0, 4).map((b) => b.consolidated_id));
    assert.strictEqual(pager(short).length, 0, 'one page needs no pager');
    assert.doesNotMatch(short, /No biosynthetic gene clusters match the active filters/);
  });

  it('reads a page that is no number as the first, and says so for a list with no cluster', async () => {
    for (const page of ['abc', '-2', '0', '2.5']) {
      const html = await render(`#/s/${GENOME}/all/clusters?page=${page}`, 'components/explorer/BgcDataGrid.tsx', 'BgcDataGrid', { onInspectBgc: () => {} }, gridContext());
      assert.strictEqual(pageWords(html), 'Page 1 of 3', `page=${page}`);
    }
    const none = await grid({}, []);
    assert.match(fullText(parseHtml(none)), /No biosynthetic gene clusters match the active filters/);
    assert.strictEqual(pager(none).length, 0);
    assert.deepStrictEqual(emptyComponents(none).filter((e) => !/table/i.test(String(e))), []);
  });

  it('the pager\'s controls are 24 px, ringed and have a dark pair; the control that cannot be followed is dashed, not dimmed', async () => {
    const [previous, next] = pager(await grid({}));
    assert.match(next.attrs.class, /\bh-6 w-6\b/);
    assert.match(next.attrs.class, /focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400/);
    assert.match(next.attrs.class, /bg-white dark:bg-dark-800/);
    assert.match(previous.attrs.class, /border-dashed/);
    assert.doesNotMatch(previous.attrs.class, /\bopacity-/);
    assert.match(previous.attrs.class, /text-slate-600 dark:text-slate-400/);
  });
});

// ---------------------------------------------------------------------------------------------
// the filters: the REAL provider reads them from the address
// ---------------------------------------------------------------------------------------------
describe('The real BgcDataProvider filters the clusters by the address of the cluster table, and only there (T799)', () => {
  let vite;
  let load;
  before(async () => {
    vite = await createServer({
      root: webRoot,
      configFile: false,
      appType: 'custom',
      logLevel: 'silent',
      server: { middlewareMode: true, hmr: false, watch: null },
      optimizeDeps: { noDiscovery: true },
      esbuild: { jsx: 'automatic' },
      css: { postcss: { plugins: [] } },
    });
    load = (file) => vite.ssrLoadModule(`/src/${file}`);
    const store = new Map();
    const storage = { getItem: (k) => (store.has(k) ? store.get(k) : null), setItem: (k, v) => store.set(k, String(v)), removeItem: (k) => store.delete(k) };
    globalThis.sessionStorage = storage;
    globalThis.localStorage = storage;
  });
  after(async () => {
    delete globalThis.sessionStorage;
    delete globalThis.localStorage;
    const { setRenderedRoute } = await load('utils/hashRoute.ts');
    setRenderedRoute('#/');
    await vite?.close();
  });

  /** What the provider holds at an address. A server render has no dataset (it is asked for in an effect), so the filters that need the dataset's own values are `All`; the words and the score are free. */
  async function held(route) {
    const { setRenderedRoute } = await load('utils/hashRoute.ts');
    setRenderedRoute(route);
    const { BgcDataProvider, useBgcData } = await load('context/BgcDataContext.tsx');
    let seen = null;
    const Probe = () => {
      const ctx = useBgcData();
      seen = { listed: ctx.filteredBgcs.length, searchQuery: ctx.searchQuery, classFilter: ctx.classFilter, tierFilter: ctx.tierFilter, routeFilter: ctx.routeFilter, minSimilarity: ctx.minSimilarity };
      return null;
    };
    renderToStaticMarkup(React.createElement(BgcDataProvider, null, React.createElement(Probe)));
    return seen;
  }

  it('is a provider that holds no filter of its own: its filters are the address\'s (the sources, not a render)', () => {
    const source = fs.readFileSync(path.join(webRoot, 'src', 'context', 'BgcDataContext.tsx'), 'utf-8');
    assert.doesNotMatch(source, /useState\((?:''|'All'|0)\)/);
    assert.match(source, /useSyncExternalStore\(subscribeToHash, currentHash, currentHash\)/);
  });

  it('reads the words and the score of the cluster table\'s address, and a facet the dataset does not have as `All`', async () => {
    assert.deepStrictEqual(await held(`#/s/${GENOME}/all/clusters`), { listed: 0, searchQuery: '', classFilter: 'All', tierFilter: 'All', routeFilter: 'All', minSimilarity: 0 });
    assert.deepStrictEqual(await held(`#/s/${GENOME}/all/clusters?q=terpene%20synthase&class=NRPS&tier=Medium&route=A_ASSEMBLE&score=25&page=2`), { listed: 0, searchQuery: 'terpene synthase', classFilter: 'All', tierFilter: 'All', routeFilter: 'All', minSimilarity: 25 });
  });

  it('reads no filter anywhere but the cluster table of the whole sample: a cluster\'s view, the dashboard and a page with no sample are never filtered by a `q` or a `score`', async () => {
    for (const route of [`#/s/${GENOME}/BGC_001_${GENOME}/synteny?q=x&score=30&route=B_CLASS`, `#/s/${GENOME}/all/dashboard?q=x&score=30&route=B_CLASS`, '#/', '#/progress', `#/s/${GENOME}/all/gcf-network?q=x`, `#/s/${GENOME}/all/compounds?route=B_CLASS`]) {
      assert.deepStrictEqual(await held(route), { listed: 0, searchQuery: '', classFilter: 'All', tierFilter: 'All', routeFilter: 'All', minSimilarity: 0 }, route);
    }
  });
});

// the filters over real clusters: the helper the provider calls, at the addresses it reads
describe('The clusters the filters leave, over the six real clusters of Af293 chromosome 6 (T799)', () => {
  let filter;
  before(async () => {
    const { explorerFilters } = await import('../utils/explorerFilters.ts');
    const { parseViewRoute } = await import('../utils/viewRoute.ts');
    const { passesCuratedFacets } = await import('../utils/curatedChemistry.ts');
    const { tierCode } = await import('../utils/evidenceTier.ts');
    const { passesRouteFilter } = await import('../utils/explorerFilters.ts');
    filter = (query) => {
      const f = explorerFilters(parseViewRoute(`#/s/${GENOME}/all/clusters${query}`).query, CURATED);
      return CURATED.filter(
        (b) =>
          (f.classFilter === 'All' || b.consensus_class === f.classFilter) &&
          (f.tierFilter === 'All' || tierCode(b) === f.tierFilter) &&
          passesCuratedFacets(b, f.curatedLabelFilter, f.curatedSourceFilter, f.structureBasisFilter) &&
          passesRouteFilter(b, f.routeFilter),
      ).map((b) => b.consolidated_id);
    };
  });
  it('lists every cluster for no filter and for a filter the dataset does not know, and the ones a facet names', () => {
    assert.strictEqual(filter('').length, 6);
    assert.strictEqual(filter('?class=Nonsense&tier=zzz&label=S9').length, 6, 'a value the dataset does not have filters nothing');
    assert.deepStrictEqual(filter('?class=NRPS'), ['BGC_003_NC_007199.1', 'BGC_007a_NC_007199.1', 'BGC_007b_NC_007199.1', 'BGC_008_NC_007199.1']);
    assert.deepStrictEqual(filter('?class=NRPS&label=S1'), ['BGC_003_NC_007199.1', 'BGC_007a_NC_007199.1', 'BGC_008_NC_007199.1']);
    assert.deepStrictEqual(filter('?class=Terpene&label=S1'), [], 'two facets that no cluster has together list none');
  });
  it('lists the clusters of the structure route the address names (T812), with the other filters, and every cluster for a route the dataset does not have', () => {
    assert.deepStrictEqual(filter('?route=A_ASSEMBLE'), ['BGC_007a_NC_007199.1', 'BGC_008_NC_007199.1']);
    assert.deepStrictEqual(filter('?route=A_PARTIAL'), ['BGC_003_NC_007199.1']);
    assert.deepStrictEqual(filter('?route=B_CLASS'), ['BGC_001_NC_007199.1', 'BGC_007b_NC_007199.1', 'BGC_009_NC_007199.1']);
    assert.deepStrictEqual(filter('?route=B_CLASS&class=NRPS'), ['BGC_007b_NC_007199.1']);
    assert.deepStrictEqual(filter('?route=A_ASSEMBLE&label=S1'), ['BGC_007a_NC_007199.1', 'BGC_008_NC_007199.1']);
    assert.deepStrictEqual(filter('?route=A_ASSEMBLE&class=Terpene'), [], 'a route and a class that no cluster has together list none');
    assert.strictEqual(filter('?route=SKIP').length, 6, 'a route no cluster has is no filter');
    assert.strictEqual(filter('?route=Assembled').length, 6, 'the words of a route are not its address value');
  });
});
