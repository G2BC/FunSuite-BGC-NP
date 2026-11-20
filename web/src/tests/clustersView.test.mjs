// T806: the view `Clusters` of a genome, RENDERED (Vite's `ssrLoadModule`, `react-dom/server`, as `choicesRender.test.mjs` does; a server render runs no click and no effect, so what is read is the first
// frame an address gives, and a click is the link's own `href`): the page's heading and facts, the filters' panel with the switch between the three sets of columns, and the table of each set,
// drawn from the REAL records of the six clusters of NC_007199.1 of `curatedChemistry.records.json` (a curated compound set of one and of three, two clusters with no structure) and of the three
// clusters of `resistance.records.json` (Af293 with its BGC Annotate run). DERIVED by editing a record: a cluster with no summary, a dataset with none, a predicted structure, a stress list.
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

const here = path.dirname(fileURLToPath(import.meta.url));
const webRoot = path.resolve(here, '..', '..');
const json = (name) => JSON.parse(fs.readFileSync(path.join(here, name), 'utf-8'));
const clone = (value) => JSON.parse(JSON.stringify(value));
// the cut-down records hold the facts under test and no coordinates: each cluster is placed on its scaffold here, as the consolidation would have (a span, no tool prediction)
const placed = (bgcs) => bgcs.map((b, i) => ({ max_start: 1000 * (i + 1), max_end: 1000 * (i + 1) + 30000, tool_predictions: [], ...clone(b) }));
const SIX = placed(Object.values(json('curatedChemistry.records.json').records));
const RES = (({ bgcs, ...rest }) => ({ ...rest, bgcs: placed(bgcs) }))(json('resistance.records.json').samples.af293_with_interpro);
const GENOME = 'NC_007199.1';
const everyNode = (node) => [node, ...(node.children ?? []).flatMap(everyNode)];
const find = (html, predicate) => everyNode(parseHtml(html)).filter(predicate);
const hrefOf = (a) => a.attrs.href.replace(/&amp;/g, '&');
const text = (html) => fullText(parseHtml(html)).replace(/\s+/g, ' ');
const idOf = (node) => fullText(node).replace(/\s+/g, '');
// React writes `colSpan` as spelt and `rowSpan` in lower case: a read of either
const spanOf = (node, name) => Number(node.attrs?.[name] ?? node.attrs?.[name.toLowerCase()] ?? 1);

describe('The view Clusters is one table of the genome\'s clusters with three sets of columns (T806)', () => {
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

  const contextOf = (bgcs, extra = {}, metadata = {}) => ({
    report: { sample_id: GENOME, organism: 'Aspergillus fumigatus Af293', strain: 'Af293', taxonomy: [], tools_detected: [], metadata, bgcs },
    availableSamples: [],
    isLoading: false,
    servedSampleId: GENOME,
    setSelectedBgcId: () => {},
    loadSampleById: () => {},
    searchQuery: '', setSearchQuery: () => {},
    scaffoldFilter: 'All', setScaffoldFilter: () => {},
    classFilter: 'All', setClassFilter: () => {},
    tierFilter: 'All', setTierFilter: () => {},
    curatedLabelFilter: 'All', setCuratedLabelFilter: () => {},
    curatedSourceFilter: 'All', setCuratedSourceFilter: () => {},
    structureBasisFilter: 'All', setStructureBasisFilter: () => {},
    routeFilter: 'All', setRouteFilter: () => {},
    minSimilarity: 0, setMinSimilarity: () => {},
    resetFilters: () => {},
    filteredBgcs: bgcs,
    ...extra,
  });
  const render = async (route, file, name, props, context) => {
    const { setRenderedRoute } = await load('utils/hashRoute.ts');
    const { setLinkedSample } = await load('utils/openBgc.ts');
    setRenderedRoute(route);
    setLinkedSample(GENOME);
    globalThis.__bgcTestContext = context;
    const mod = await load(file);
    return renderToStaticMarkup(React.createElement(mod[name], props));
  };
  const ROUTE = `#/s/${GENOME}/all/clusters`;
  const page = (query, context = contextOf(SIX)) => render(routeWithQuery(ROUTE, query), 'pages/ExplorerPage.tsx', 'ExplorerPage', { navigate: () => {}, headingId: 'place-heading' }, context);
  const grid = (query, context = contextOf(SIX)) => render(routeWithQuery(ROUTE, query), 'components/explorer/BgcDataGrid.tsx', 'BgcDataGrid', { onInspectBgc: () => {} }, context);
  // the heads with a name: the last head of the Overview is the Export button's column, named for a screen reader only (a head the page reader leaves empty)
  const headsOf = (html) => find(html, (n) => n.tag === 'th' && n.attrs?.scope === 'col').map((th) => fullText(th).trim()).filter((head) => head !== '');
  const rowsOf = (html) => find(html, (n) => n.attrs?.['data-testid'] === 'cluster-row');

  // -- the page: the heading, the facts, the panel with the switch
  it('has one top heading, `Clusters`, with the sample, its organism and strain and how many clusters and scaffolds', async () => {
    const html = await page({});
    const [h1] = find(html, (n) => n.tag === 'h1');
    assert.strictEqual(fullText(h1).trim(), 'Clusters');
    assert.strictEqual(h1.attrs.id, 'place-heading', 'the app names the heading it moves the focus to');
    assert.strictEqual(h1.attrs.tabindex, '-1');
    assert.strictEqual(find(html, (n) => n.tag === 'h1').length, 1);
    const [head] = find(html, (n) => n.attrs?.['data-testid'] === 'clusters-head');
    assert.match(fullText(head).replace(/\s+/g, ' '), /^Clusters NC_007199\.1 Aspergillus fumigatus Af293 Af293 6 BGCs 1 scaffold$/);
  });

  it('draws the three sets as a labelled group of links, the one shown current, and keeps every filter when a set is chosen', async () => {
    const html = await page({ class: 'NRPS', q: 'gli' }, contextOf(SIX, { classFilter: 'NRPS', searchQuery: 'gli' }));
    const [group] = find(html, (n) => n.attrs?.['data-testid'] === 'cluster-columns-switch');
    assert.strictEqual(group.attrs.role, 'group');
    assert.strictEqual(group.attrs['aria-label'], 'Columns of the cluster table');
    const links = everyNode(group).filter((n) => n.tag === 'a');
    assert.deepStrictEqual(links.map((a) => fullText(a).trim()), ['Overview', 'Annotation', 'Chemistry']);
    assert.deepStrictEqual(links.map((a) => a.attrs['aria-current']), ['true', undefined, undefined]);
    assert.deepStrictEqual(links.map(hrefOf), [`${ROUTE}?q=gli&class=NRPS`, `${ROUTE}?columns=annotation&q=gli&class=NRPS`, `${ROUTE}?columns=chemistry&q=gli&class=NRPS`]);
    assert.strictEqual(find(html, (n) => n.tag === 'button' && /Annotation|Chemistry|Overview/.test(fullText(n))).length, 0, 'a choice of set is an address, not a button');
  });

  it('drops the page when a set is chosen: the rows of the page the person was on are not the rows of the other set', async () => {
    const many = Array.from({ length: 125 }, (_, i) => ({ ...clone(SIX[i % SIX.length]), consolidated_id: `BGC_${String(i + 1).padStart(3, '0')}_${GENOME}` }));
    const html = await page({ page: 3 }, contextOf(many));
    const links = everyNode(find(html, (n) => n.attrs?.['data-testid'] === 'cluster-columns-switch')[0]).filter((n) => n.tag === 'a');
    assert.deepStrictEqual(links.map(hrefOf), [ROUTE, `${ROUTE}?columns=annotation`, `${ROUTE}?columns=chemistry`], 'the page is in no link of the switch');
    const pager = find(html, (n) => n.tag === 'a' && /page/i.test(n.attrs?.['aria-label'] ?? ''));
    assert.ok(pager.some((a) => hrefOf(a) === `${ROUTE}?page=2`), 'the pager keeps the page in the address');
  });

  it('keeps the page in range when a filter narrows the list: a page 3 over 24 clusters is the one page, over 60 it is the second (the pager fix of the proposal)', async () => {
    const many = Array.from({ length: 125 }, (_, i) => ({ ...clone(SIX[i % SIX.length]), consolidated_id: `BGC_${String(i + 1).padStart(3, '0')}_${GENOME}` }));
    const empties = await grid({ page: 3 }, contextOf(many, { filteredBgcs: many.slice(0, 24) }));
    assert.strictEqual(rowsOf(empties).length, 24, 'the rows of page 3 are gone with the filter: the first page shows what is left');
    assert.strictEqual(find(empties, (n) => n.attrs?.['data-testid'] === 'cluster-pager').length, 0, 'no pager for one page');
    const sixty = await grid({ page: 9 }, contextOf(many, { filteredBgcs: many.slice(0, 60) }));
    assert.strictEqual(rowsOf(sixty).length, 10, 'the last page of 60 clusters holds the ten past the fiftieth');
    assert.match(fullText(find(sixty, (n) => n.attrs?.['data-testid'] === 'cluster-pager')[0]).replace(/\s+/g, ' '), /Rows 51 to 60 of 60.*Page 2 of 2/);
    const none = await grid({ page: 2 }, contextOf(many, { filteredBgcs: [] }));
    assert.strictEqual(rowsOf(none).length, 0);
    assert.match(text(none), /No biosynthetic gene clusters match the active filters\./);
  });

  it('says the count the filters leave, and offers Reset only when a filter is set', async () => {
    const html = await page({});
    assert.strictEqual(fullText(find(html, (n) => n.attrs?.['data-testid'] === 'cluster-count')[0]).trim(), 'Showing 6 of 6 BGCs');
    assert.doesNotMatch(html, /Reset Filters/);
    const filtered = await page({ class: 'NRPS' }, contextOf(SIX, { classFilter: 'NRPS', filteredBgcs: SIX.slice(0, 3) }));
    assert.strictEqual(fullText(find(filtered, (n) => n.attrs?.['data-testid'] === 'cluster-count')[0]).trim(), 'Showing 3 of 6 BGCs');
    assert.match(filtered, /Reset Filters/);
  });

  // -- the structure route (T812): a list in the panel of every set, each route with its clusters, the choice the address's `route`
  const routeSelect = (html) => find(html, (n) => n.tag === 'select' && n.attrs?.['aria-label'] === 'Filter by structure route')[0];
  const optionsOf = (select) => everyNode(select).filter((n) => n.tag === 'option').map((n) => [n.attrs.value, fullText(n).trim()]);
  const selectedOf = (select) => everyNode(select).filter((n) => n.tag === 'option' && n.attrs.selected !== undefined).map((n) => n.attrs.value);

  it('has a list of the structure routes in the panel of every set, each route with the clusters that have it, in the strip\'s order and the Compounds view\'s words', async () => {
    for (const columns of ['overview', 'annotation', 'chemistry']) {
      const select = routeSelect(await page({ columns }));
      assert.ok(select, `the list is drawn in the ${columns} set: the choice is the table's`);
      assert.strictEqual(select.attrs['data-testid'], 'route-facet');
      assert.deepStrictEqual(optionsOf(select), [['All', 'All structure routes'], ['A_ASSEMBLE', 'Assembled (2)'], ['A_PARTIAL', 'Partial (1)'], ['B_CLASS', 'Class only (3)']], columns);
      assert.deepStrictEqual(selectedOf(select), ['All'], columns);
    }
  });

  it('shows the route the address chose, writes no word of a route no cluster has and counts the clusters whatever the other filters say', async () => {
    const chosen = await page({ route: 'B_CLASS' }, contextOf(SIX, { routeFilter: 'B_CLASS', filteredBgcs: SIX.filter((b) => b.structure_prediction.structure_route === 'B_CLASS') }));
    assert.deepStrictEqual(selectedOf(routeSelect(chosen)), ['B_CLASS']);
    assert.strictEqual(fullText(find(chosen, (n) => n.attrs?.['data-testid'] === 'cluster-count')[0]).trim(), 'Showing 3 of 6 BGCs');
    assert.match(chosen, /Reset Filters/, 'a route is a filter: Reset clears it');
    // the counts are the dataset's: a class filter that narrows the list does not change them
    const narrowed = await page({ class: 'Terpene' }, contextOf(SIX, { classFilter: 'Terpene', filteredBgcs: SIX.slice(0, 1) }));
    assert.deepStrictEqual(optionsOf(routeSelect(narrowed)).map(([, words]) => words), ['All structure routes', 'Assembled (2)', 'Partial (1)', 'Class only (3)']);
    const none = await page({});
    assert.doesNotMatch(none, /Reset Filters/);
  });

  it('keeps the route in the links of the switch and the pager, and drops the page: a set of columns is the same filter on other columns', async () => {
    const many = Array.from({ length: 125 }, (_, i) => ({ ...clone(SIX[i % SIX.length]), consolidated_id: `BGC_${String(i + 1).padStart(3, '0')}_${GENOME}` }));
    const html = await page({ route: 'B_CLASS', page: 2 }, contextOf(many, { routeFilter: 'B_CLASS' }));
    const links = everyNode(find(html, (n) => n.attrs?.['data-testid'] === 'cluster-columns-switch')[0]).filter((n) => n.tag === 'a');
    assert.deepStrictEqual(links.map(hrefOf), [`${ROUTE}?route=B_CLASS`, `${ROUTE}?columns=annotation&route=B_CLASS`, `${ROUTE}?columns=chemistry&route=B_CLASS`]);
  });

  it('names a cluster with no Chemical Structure record as a route only beside a cluster that has one, and draws no list where none has (DERIVED)', async () => {
    const withNone = SIX.map((b, i) => (i === 0 ? { ...clone(b), structure_prediction: null } : b));
    const select = routeSelect(await page({}, contextOf(withNone)));
    assert.deepStrictEqual(optionsOf(select).slice(-1), [['NO_CHEMICAL_STRUCTURE_RECORD', 'No Chemical Structure record (1)']]);
    assert.deepStrictEqual(optionsOf(select).map(([value]) => value), ['All', 'A_ASSEMBLE', 'A_PARTIAL', 'B_CLASS', 'NO_CHEMICAL_STRUCTURE_RECORD']);
    const bare = SIX.map((b) => ({ ...clone(b), structure_prediction: null }));
    assert.strictEqual(routeSelect(await page({}, contextOf(bare))), undefined, 'a facet no cluster records a value for is not drawn');
    assert.strictEqual(routeSelect(await page({}, contextOf([]))), undefined);
  });

  it('is a form control with a name, the project\'s ring pair and a dark pair for every colour', async () => {
    const html = await page({});
    const select = routeSelect(html);
    assert.match(select.attrs.class, /focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400/);
    assert.match(select.attrs.class, /bg-white dark:bg-dark-950/);
    assert.match(select.attrs.class, /text-slate-900 dark:text-slate-100/);
    assert.deepStrictEqual(find(html, (n) => n.tag === 'select').filter((n) => !n.attrs?.['aria-label']), [], 'every list has its accessible name');
  });

  // -- the Overview set
  it('draws the Overview: the fields of the Explorer in the columns of the mock-up, the cluster id the one link of its row', async () => {
    const html = await grid({});
    assert.deepStrictEqual(headsOf(html), ['Cluster ID', 'Biosynthetic class', 'Coordinates (bp)', 'Length', 'Consensus tier', 'BGC Annotate', 'Curated reference match']);
    assert.strictEqual(rowsOf(html).length, 6);
    const links = find(html, (n) => n.tag === 'a' && /^Inspect BGC /.test(n.attrs?.['aria-label'] ?? ''));
    assert.strictEqual(links.length, 6, 'one link for each row');
    assert.strictEqual(hrefOf(links[0]), `#/s/${GENOME}/${SIX[0].consolidated_id}/bgc-mining`);
    assert.strictEqual(links[0].attrs['aria-label'], `Inspect BGC ${SIX[0].consolidated_id}, ${SIX[0].consensus_class}`);
    assert.strictEqual(idOf(links[0]), SIX[0].consolidated_id, 'the id is written whole; a break after an underscore is a word break, not a space');
    assert.match(html, /<th scope="col"[^>]*><span class="sr-only">Export<\/span><\/th>/, 'the last column is the Export button\'s, named for a screen reader');
    assert.match(links[0].attrs.class, /focus-visible:-outline-offset-2/);
    assert.strictEqual(find(html, (n) => n.tag === 'tr' && n.attrs?.tabindex !== undefined).length, 0, 'a row is no tab stop');
    // the Export button is the only other control of a row
    assert.strictEqual(find(html, (n) => n.tag === 'button' && /^Export /.test(n.attrs?.['aria-label'] ?? '')).length, 6);
  });

  it('writes the class as a swatch and its word, the tier as its recorded word and how it was counted', async () => {
    const html = await grid({});
    const classes = find(html, (n) => n.attrs?.['data-testid'] === 'cluster-class');
    assert.deepStrictEqual(classes.map((c) => fullText(c).trim()), SIX.map((b) => b.consensus_class));
    assert.match(html, /aria-hidden="true" class="mt-\[3px\] inline-block h-2\.5 w-2\.5 shrink-0 rounded-sm/, 'the swatch is a second cue, hidden from a screen reader');
    const tiers = find(html, (n) => n.attrs?.['data-testid'] === 'cluster-tier');
    assert.strictEqual(tiers.length, 6);
    assert.ok(tiers.every((tier) => /^(?:multi_evidence|single_evidence|anchor_only|High|Medium|Low|tier not recorded)/.test(fullText(tier).trim())), tiers.map((t) => fullText(t)).join(' | '));
  });

  it('has no column the user removed (a captain, a structure route, a structure, BGC-MAP) and no QED: those are the Chemistry set\'s or another page\'s', async () => {
    const heads = headsOf(await grid({}));
    assert.ok(!heads.some((h) => /Nearest|Structure|BGC-MAP|QED|Bioactivity|Actions/.test(h)), heads.join(' | '));
    assert.doesNotMatch(await grid({}), /BGC-MAP|Nearest captain/);
  });

  it('draws the BGC Annotate column only when a cluster has a summary, and an empty table says so in one row that spans the columns', async () => {
    const bare = SIX.map((b) => ({ ...clone(b), annotation: null }));
    const none = await grid({}, contextOf(bare));
    assert.ok(!headsOf(none).includes('BGC Annotate'));
    const empty = await grid({}, contextOf(SIX, { filteredBgcs: [] }));
    const row = find(empty, (n) => n.tag === 'td' && (n.attrs?.colSpan ?? n.attrs?.colspan) !== undefined)[0];
    assert.strictEqual(spanOf(row, 'colSpan'), find(empty, (n) => n.tag === 'th' && n.attrs?.scope === 'col').length, 'the empty row spans every column drawn');
    assert.match(fullText(row), /No biosynthetic gene clusters match the active filters\./);
    assert.deepStrictEqual(emptyComponents(empty).filter((e) => !/table/i.test(String(e))), []);
  });

  // -- the Annotation set
  it('draws the Annotation set: the genes per role and per evidence level, the shares and the families, from the summary of each cluster', async () => {
    const context = contextOf(RES.bgcs, {}, RES.metadata);
    const html = await grid({ columns: 'annotation' }, context);
    // the run of the fixture made no residue check and no list of families: those columns are not drawn, whatever the cells would say
    assert.deepStrictEqual(headsOf(html), ['Cluster ID', 'Biosynthetic class', 'Genes per role', 'Genes per evidence level', 'Genes of unknown role']);
    assert.strictEqual(rowsOf(html).length, 3);
    // a residue check and a family name give their columns (DERIVED)
    const richer = clone(RES);
    Object.assign(richer.bgcs[0].annotation, { tools_run: [...richer.bgcs[0].annotation.tools_run, 'catalytic_integrity', 'transcription_factors', 'tcdb'], integrity_fraction: 0.75, tf_families: ['Zn2Cys6'], tc_families: ['2.A.1'] });
    const rich = await grid({ columns: 'annotation' }, contextOf(richer.bgcs, {}, richer.metadata));
    assert.deepStrictEqual(headsOf(rich), ['Cluster ID', 'Biosynthetic class', 'Genes per role', 'Genes per evidence level', 'Catalytic integrity', 'Genes of unknown role', 'Transcription-factor families', 'Transporter families (TCDB)']);
    assert.match(text(rich), /Zn2Cys6/);
    assert.match(text(rich), /2\.A\.1/);
    assert.ok(find(html, (n) => n.attrs?.['data-testid'] === 'bgc-annotate-roles').length === 3);
    assert.ok(find(html, (n) => n.attrs?.['data-testid'] === 'annotation-role-swatch').length > 3, 'a role is a swatch and its words');
    assert.ok(find(html, (n) => n.attrs?.['data-testid'] === 'evidence-level-badge').length > 0);
    assert.strictEqual(find(html, (n) => n.attrs?.['data-testid'] === 'annotation-role-chip').length, 0, 'the chips are the dashboard\'s; the table has no room for them');
    assert.deepStrictEqual(emptyComponents(html), []);
  });

  it('says in the row of a cluster with no summary that it has none, and shows no role, level or count for it (DERIVED)', async () => {
    const mixed = clone(RES);
    mixed.bgcs[1].annotation = null;
    const html = await grid({ columns: 'annotation' }, contextOf(mixed.bgcs, {}, mixed.metadata));
    const notes = find(html, (n) => n.attrs?.['data-testid'] === 'bgc-annotate-row-note');
    assert.strictEqual(notes.length, 1);
    assert.match(fullText(notes[0]), /^Not computed: /);
    assert.strictEqual(find(html, (n) => n.attrs?.['data-testid'] === 'bgc-annotate-roles').length, 2);
    const [row] = find(html, (n) => n.attrs?.['data-testid'] === 'cluster-row' && idOf(n).includes('BGC_006'));
    assert.strictEqual(everyNode(row).filter((n) => n.tag === 'td').length, 2, 'the class and the note: no empty cell for a role, a level or a count');
  });

  it('draws the resistance candidates only while the release gate is open, and the failed annotators only when one failed', async () => {
    const html = await grid({ columns: 'annotation' }, contextOf(RES.bgcs, {}, RES.metadata));
    assert.ok(!headsOf(html).includes('Resistance candidates'), 'the fixture\'s gate is closed: no column, whatever the clusters hold');
    assert.ok(!headsOf(html).includes('Failed annotators'));
  });

  it('says once, instead of the table, that no cluster has a summary, and offers the annotated exports in this set only', async () => {
    const bare = SIX.map((b) => ({ ...clone(b), annotation: null }));
    const annotation = await page({ columns: 'annotation' }, contextOf(bare));
    assert.strictEqual(find(annotation, (n) => n.tag === 'table').length, 0, 'a table of rows that all say "not computed" is not drawn');
    assert.match(text(annotation), /BGC Annotate/);
    const withSummaries = await page({ columns: 'annotation' }, contextOf(RES.bgcs, {}, RES.metadata));
    assert.strictEqual(find(withSummaries, (n) => n.tag === 'table').length, 1);
    assert.match(text(withSummaries), /Annotated|annotated/, 'the exports card names the annotated files');
    assert.doesNotMatch(text(await page({})), /annotated TSV|GenBank/i, 'the Overview has no strip of exports');
  });

  // -- the Chemistry set
  it('draws the Chemistry set: the structure, the cluster\'s classes, each compound with its classes and properties, a group of rows for a cluster of several compounds', async () => {
    const html = await grid({ columns: 'chemistry' });
    assert.deepStrictEqual(headsOf(html), ['Cluster ID', 'Biosynthetic class', 'Structure', 'Cluster classes', 'Compound', 'Compound classes', 'MW (Da)', 'LogP', 'TPSA (Å²)', 'QED', 'Lipinski']);
    // the six clusters hold 1 + 1 + 1 + 3 + 1 curated compounds and two clusters with no structure: 8 rows
    assert.strictEqual(rowsOf(html).length, 8);
    const [idCell] = find(html, (n) => n.tag === 'th' && n.attrs?.scope === 'row' && idOf(n).includes('BGC_008'));
    assert.strictEqual(spanOf(idCell, 'rowSpan'), 3, 'the cluster of three compounds is one group of three rows');
    assert.deepStrictEqual(find(html, (n) => n.attrs?.['data-testid'] === 'chemistry-compound').map((n) => fullText(n).trim()).slice(2, 5), ['fumiquinazoline A', 'fumiquinazoline C', 'fumiquinazoline D']);
    assert.strictEqual(find(html, (n) => n.tag === 'th' && n.attrs?.scope === 'row').length, 6, 'one row header for each cluster, whatever its compounds');
    assert.deepStrictEqual(find(html, (n) => n.tag === 'td' && n.attrs?.['data-property'] === 'mw').map((n) => fullText(n).trim()), ['290.2', '326.4', '445.5', '443.5', '443.5', '583.6']);
    assert.doesNotMatch(text(html), /BGC Annotate/, 'the Chemistry set has no BGC Annotate column (the user\'s request of 2026-11-08)');
    assert.deepStrictEqual(emptyComponents(html), []);
  });

  it('says why a cluster has no structure in its structure cell, and leaves its compound cells empty', async () => {
    const html = await grid({ columns: 'chemistry' });
    const none = find(html, (n) => n.attrs?.['data-testid'] === 'chemistry-no-structure');
    assert.deepStrictEqual(none.map((n) => fullText(n).trim()), ['class recorded, no structure', 'class recorded, no structure']);
    const badge = find(html, (n) => n.attrs?.['data-testid'] === 'structure-route-badge').map((n) => fullText(n).trim());
    assert.deepStrictEqual(badge, ['Class only', 'Partial', 'Assembled', 'Class only', 'Assembled', 'Class only']);
  });

  it('marks the class of a compound without stereochemistry with a dagger of the page\'s size, once footnoted (DERIVED)', async () => {
    const stereo = clone(SIX);
    const compound = stereo[2].chemical_classification.curated_compounds[0];
    Object.assign(compound, { classyfire_superclass: 'Organoheterocyclic compounds', classyfire_class: 'Diazines', classyfire_subclass: 'Piperazines' });
    compound.metadata = { ...compound.metadata, classyfire: { ...(compound.metadata?.classyfire ?? {}), matched_on: 'stereo_free_inchikey', inchikey: 'AAAAAAAAAAAAAA-AAAAAAAAAA-N', entity_inchikey: 'AAAAAAAAAAAAAA-UHFFFAOYSA-N' } };
    const html = await grid({ columns: 'chemistry' }, contextOf(stereo));
    assert.match(html, /<span title="ClassyFire&#x27;s class of the compound without stereochemistry[^"]*" class="ml-0\.5 align-super text-caption/);
    assert.strictEqual(find(html, (n) => n.attrs?.['data-testid'] === 'classyfire-stereo-free-note').length, 1);
  });

  it('draws the Core scaffold chip on a predicted structure and the number the cluster holds for it (DERIVED)', async () => {
    const b = clone(SIX[2]);
    b.structure_prediction.structure_of_record = { basis: 'predicted', reason: 'no curated match: the structure of record is the structure Chemical Structure predicted', compound_names: [] };
    b.structure_prediction.curated_structures = [];
    Object.assign(b.chemical_classification, { curated_compounds: [], npclassifier_pathway: 'Alkaloids', structure_scope: 'core_scaffold' });
    Object.assign(b.bioactivity_properties, { curated_compounds: [], molecular_weight: 396.5, logp: 1.25, tpsa: 90.1, qed: 0.31, lipinski_violations: 1, structure_scope: 'core_scaffold' });
    const html = await grid({ columns: 'chemistry' }, contextOf([b]));
    assert.match(text(html), /Predicted structure Core scaffold/);
    assert.deepStrictEqual(find(html, (n) => n.tag === 'td' && n.attrs?.['data-property'] === 'mw').map((n) => fullText(n).trim()), ['396.5']);
    assert.match(text(html), /1 Violation\b/);
  });

  it('draws no property column for a dataset whose properties were never computed', async () => {
    const bare = SIX.map((b) => ({ ...clone(b), bioactivity_properties: null }));
    const html = await grid({ columns: 'chemistry' }, contextOf(bare));
    const heads = headsOf(html);
    assert.ok(!heads.some((h) => /MW|LogP|TPSA|QED|Lipinski/.test(h)), heads.join(' | '));
    assert.ok(heads.includes('Structure') && heads.includes('Compound classes'));
  });

  // -- the page keeps what is wrong, for the set shown, and nothing else
  it('says nothing about a tool that was not asked for, whatever the set (a failed tool is the only line)', async () => {
    for (const columns of [undefined, 'annotation', 'chemistry']) {
      const html = await page({ columns }, contextOf(SIX));
      assert.doesNotMatch(text(html), /not requested|Not requested|not installed|Not computed/);
    }
  });

  // -- every set: the table is a labelled region with its caption and heads, in both themes
  it('names the table of each set, with its caption, its heads with a scope and a dark pair for each colour', async () => {
    for (const columns of [undefined, 'annotation', 'chemistry']) {
      const html = await grid({ columns }, contextOf(columns === 'annotation' ? RES.bgcs : SIX, {}, columns === 'annotation' ? RES.metadata : {}));
      const [region] = find(html, (n) => n.attrs?.['data-testid'] === 'cluster-table-region');
      assert.strictEqual(region.attrs.role, 'region');
      assert.match(region.attrs['aria-label'], new RegExp(`Cluster table, ${columns ? columns[0].toUpperCase() + columns.slice(1) : 'Overview'} columns`));
      assert.match(region.attrs.class, /clusters-region/);
      assert.match(region.attrs.class, /focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400/);
      const [table] = find(html, (n) => n.tag === 'table');
      assert.strictEqual(table.attrs['data-columns'], columns ?? 'overview');
      assert.strictEqual(find(html, (n) => n.tag === 'th' && n.attrs?.scope === undefined).length, 0, 'every header cell has a scope');
      assert.ok(find(html, (n) => n.tag === 'caption' && /sr-only/.test(n.attrs?.class ?? '')).length === 1);
      for (const th of find(html, (n) => n.tag === 'th' && n.attrs?.scope === 'col')) assert.match(th.attrs.class, /bg-white dark:bg-dark-900/, 'the sticky head is opaque in both themes');
    }
  });
});
