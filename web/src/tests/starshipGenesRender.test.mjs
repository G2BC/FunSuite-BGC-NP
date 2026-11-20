// T803: the Starship's `Genes` view, RENDERED (the real page and table through Vite's `ssrLoadModule` and `react-dom/server`, read as HTML for what a person sees; only the BgcDataContext is stood in for,
// as `sequenceGenesRender.test.mjs` does). One table lists every gene Gene Prediction kept, in place of the two gene tables the sequence had; what the address chooses (`genes`, `gene`, `q`, `page`) is
// the first frame an address gives, and a click is the link's own `href`.
// Records: REAL, cut down: the Gene Prediction sample SSB000756.1 of `sequenceGenes.records.json` (35 genes: one in the BGC f-BGM called, 34 outside it; two captains and a myb component) and the sample
// SSB000082.1 of `outsideGenes.records.json` (8 genes, 3 outside its BGC). DERIVED from them by editing the record: no detected cluster (the whole-sequence BGC, as on 344 of the 368 Starships of the
// batch), a report that predates the genes outside the BGCs, a genome, a skipped CoreFinder, a shortfall, a sequence read in windows and a weak gene model. The 400-gene sequence is SYNTHETIC
// (`sequenceGenesFixtures.mjs`).
import { after, before, describe, it } from 'node:test';
import assert from 'node:assert';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

import { createServer } from 'vite';
import React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { emptyComponents, fullText, parseHtml } from './htmlReader.mjs';
import { clone, report, syntheticSequence, wholeSequenceReport } from './sequenceGenesFixtures.mjs';
import { OUTSIDE_GENES_NOT_RECORDED } from '../utils/annotationRecord.ts';
import { routeWithQuery } from '../utils/viewRoute.ts';

const here = path.dirname(fileURLToPath(import.meta.url));
const webRoot = path.resolve(here, '..', '..');
const SMALL = JSON.parse(fs.readFileSync(path.join(here, 'outsideGenes.records.json'), 'utf-8'));

const SAMPLE = 'SSB000756.1';
const everyNode = (node) => [node, ...(node.children ?? []).flatMap(everyNode)];
const find = (html, predicate) => everyNode(parseHtml(html)).filter(predicate);
const hrefOf = (a) => a.attrs.href.replace(/&amp;/g, '&');
const count = (html, testid) => (html.match(new RegExp(`data-testid="${testid}"`, 'g')) ?? []).length;
const text = (html) => fullText(parseHtml(html)).replace(/\s+/g, ' ').replace(/ ([:.,;)])/g, '$1').replace(/\( /g, '(');

const scenarios = {
  real: report(),
  small: clone(SMALL),
  whole: wholeSequenceReport(),
  not_recorded: report((r) => delete r.genes_outside_bgcs),
  genome: report((r) => {
    delete r.genes_outside_bgcs;
    delete r.metadata.input_from_step;
    delete r.metadata.corefinder;
  }),
  skipped: report((r) => {
    r.metadata.corefinder = { status: 'skipped', scope: 'sequence', reason: 'CoreFinder was not run on sequence S: it has 130 CDS, above the 127-CDS cap', sequences: [] };
    for (const g of [...r.genes_outside_bgcs, ...r.bgcs[0].genes]) delete g.annotations.corefinder_function;
  }),
  shortfall: report((r) => {
    delete r.genes_outside_bgcs[3].annotation;
    delete r.genes_outside_bgcs[4].annotations.corefinder_function;
  }),
  windowed: report((r) => {
    const run = r.metadata.corefinder.sequences[0];
    run.raw_class = null;
    run.mapped_class = null;
    run.windows = [1, 2, 3].map((index) => ({ index, input: `SSB000756.1.window${index}.gbk`, first_locus_tag: 'a', last_locus_tag: 'b', start: 1, end: 100, cds_count: 12, raw_class: 'Other', mapped_class: 'Other' }));
    [...r.bgcs[0].genes, ...r.genes_outside_bgcs].forEach((g, i) => {
      g.annotations.corefinder_window = 1 + (i % 3);
    });
  }),
  weak: report((r) => {
    r.genes_outside_bgcs[2].gene_prediction_flags = ['weak_gene_model'];
    r.genes_outside_bgcs[5].gene_prediction_flags = [];
  }),
  long: syntheticSequence(),
};
const WEAK_TAG = scenarios.weak.genes_outside_bgcs[2].locus_tag;

describe('The Starship\'s Genes view lists every gene Gene Prediction kept in ONE table, drawn from the address (T803)', () => {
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
    const { setRenderedRoute } = await load('utils/hashRoute.ts');
    setRenderedRoute('#/');
    await vite?.close();
  });

  const contextOf = (name) => ({
    report: { ...scenarios[name], taxonomy: scenarios[name].taxonomy ?? [] },
    availableSamples: [],
    isLoading: false,
    servedSampleId: scenarios[name].sample_id,
    setSelectedBgcId: () => {},
    loadSampleById: () => {},
  });
  /** The page at the address `query` of the sample's `genes` view. */
  const page = async (name, query = {}) => {
    const { setRenderedRoute } = await load('utils/hashRoute.ts');
    const key = scenarios[name].sample_id;
    setRenderedRoute(routeWithQuery(`#/s/${encodeURIComponent(key)}/all/genes`, query));
    globalThis.__bgcTestContext = contextOf(name);
    const mod = await load('pages/StarshipGenesPage.tsx');
    return renderToStaticMarkup(React.createElement(mod.StarshipGenesPage, { headingId: 'place-heading' }));
  };
  const rows = (html) => html.split('data-testid="starship-gene-row"').slice(1);
  const heads = (html) => find(html, (n) => n.tag === 'th' && n.attrs?.scope === 'col').map((n) => fullText(n).trim());
  const base = (name) => `#/s/${scenarios[name].sample_id}/all/genes`;

  it('draws the 35 genes of SSB000756.1 once each, in coordinate order, under one top heading with the sequence, the organism, the length and the count', async () => {
    const html = await page('real');
    const t = text(html);
    assert.strictEqual(count(html, 'starship-genes-page'), 1);
    const [h1] = find(html, (n) => n.tag === 'h1');
    assert.strictEqual(h1.attrs.id, 'place-heading');
    assert.strictEqual(fullText(h1).trim(), 'Genes');
    assert.strictEqual(find(html, (n) => n.tag === 'h1').length, 1, 'one top heading');
    const head = fullText(find(html, (n) => n.attrs?.['data-testid'] === 'starship-genes-head')[0]);
    assert.match(head, /Genes SSB000756\.1 Aspergillus fumigatus A-fum-AFUG-100413-0667 62,273 bp 35 genes/);
    assert.match(html, /data-testid="starship-genes-organism"[^>]*><i>Aspergillus fumigatus<\/i> A-fum-AFUG-100413-0667</, 'the organism is in italics, the strain beside it');
    const tags = rows(html).map((row) => (row.match(/>(SSB000756\.1_g\d{5})</) ?? [])[1]);
    assert.strictEqual(tags.length, 35);
    assert.strictEqual(new Set(tags).size, 35, 'each gene once');
    assert.deepStrictEqual(tags, [...tags].sort(), 'coordinate order (the locus tags run in steps of ten along the sequence)');
    assert.match(t, /Showing 35 of 35 genes/);
    assert.deepStrictEqual(emptyComponents(html), []);
  });

  it('is ONE table with the columns of the two it replaces: gene, product, role and level, class, localization, the cluster and its detectors, CoreFinder, the Starship machinery', async () => {
    const html = await page('real');
    assert.strictEqual(find(html, (n) => n.tag === 'table').length, 1, 'one table of genes on the page');
    const columns = heads(html);
    assert.strictEqual(columns[0], 'Gene');
    assert.strictEqual(columns[1], 'Product');
    assert.strictEqual(columns[2], 'Role and level');
    assert.ok(columns.includes('Cluster and detectors') && columns.includes('CoreFinder (whole sequence)') && columns.includes('Starship'), columns.join('|'));
    assert.strictEqual(columns.at(-2), 'CoreFinder (whole sequence)');
    assert.strictEqual(columns.at(-1), 'Starship');
    assert.strictEqual(count(html, 'gene-corefinder'), 35, 'a CoreFinder cell on every row: the label alone, the scope of the run is the heading');
    assert.strictEqual((html.match(/sequence scope/g) ?? []).length, 0);
    // the cluster cell: the one gene of the BGC f-BGM called names it (a link to its BGC Annotate view, by its counter) and the detector under it; the 34 others have an empty cell
    const clusters = rows(html).map((row) => (row.match(/data-testid="gene-cluster"[^>]*>(.*?)<\/td>/s) ?? [])[1] ?? '');
    assert.strictEqual(clusters.filter((cell) => cell.includes('>BGC_001<')).length, 1);
    assert.strictEqual(clusters.filter((cell) => cell === '').length, 34, 'a gene outside every cluster has nothing in the cell, never "none"');
    assert.match(html, /<a href="#\/s\/SSB000756\.1\/BGC_001_SSB000756\.1\/bgc-annotate" title="BGC_001_SSB000756\.1" aria-label="Open BGC_001_SSB000756\.1 on its BGC Annotate view"[^>]*>BGC_001<\/a>/);
    assert.strictEqual(count(html, 'gene-detectors'), 1);
    assert.match(text(html), /f-BGM/);
    // the Starship column: the two captains and the myb component, each with its state
    assert.strictEqual(count(html, 'gene-starship-mark'), 3);
    for (const word of ['Captain prometheusFam', 'myb component', 'Intact', 'Disrupted']) assert.ok(text(html).includes(word), `the page says ${word}`);
  });

  it('draws no cluster column and never "Whole sequence, no detector called it" for a Starship no detector called a cluster on (DERIVED, as on 344 of the 368)', async () => {
    const html = await page('whole');
    const columns = heads(html);
    assert.ok(!columns.includes('Cluster and detectors'), columns.join('|'));
    assert.strictEqual(count(html, 'gene-cluster'), 0);
    assert.ok(!text(html).includes('Whole sequence, no detector called it'));
    assert.ok(!text(html).includes('No BGC detected'), 'the dashboard says it; a view of genes does not');
    assert.strictEqual(rows(html).length, 35);
    assert.strictEqual(count(html, 'starship-genes-switch'), 0, 'every gene is in the unit of analysis: no table of the genes outside it to switch to');
    assert.deepStrictEqual(emptyComponents(html), []);
  });

  it('links each gene to the address with the gene in it, and the shown table\'s switch to the plain address and to genes=outside', async () => {
    const html = await page('real');
    const links = find(html, (n) => n.tag === 'a' && /^SSB000756\.1_g\d{5}: open the evidence/.test(n.attrs?.['aria-label'] ?? ''));
    assert.strictEqual(links.length, 35);
    assert.strictEqual(hrefOf(links[0]), `${base('real')}?gene=SSB000756.1_g00010`);
    assert.ok(links.every((a) => a.attrs['aria-expanded'] === 'false' && a.attrs['aria-current'] === undefined));
    const switchLinks = everyNode(find(html, (n) => n.attrs?.['data-testid'] === 'starship-genes-switch')[0]).filter((n) => n.tag === 'a');
    assert.deepStrictEqual(switchLinks.map((a) => fullText(a).trim()), ['All genes (35)', 'Outside every cluster (34)']);
    assert.deepStrictEqual(switchLinks.map((a) => a.attrs['aria-current']), ['true', undefined]);
    assert.deepStrictEqual(switchLinks.map(hrefOf), [base('real'), `${base('real')}?genes=outside`]);
    assert.strictEqual(find(html, (n) => n.tag === 'button').length, 0, 'a choice is an address: no button of the page but the search box\'s clear');
  });

  it('shows the genes outside every cluster when the address says genes=outside, the other option current, and drops the open gene and the page from the switch\'s links', async () => {
    const html = await page('small', { genes: 'outside' });
    assert.strictEqual(rows(html).length, 3);
    for (const gene of SMALL.genes_outside_bgcs) assert.ok(html.includes(`>${gene.locus_tag}<`), `${gene.locus_tag} is listed`);
    assert.match(text(html), /Showing 3 of 3 genes/);
    const key = SMALL.sample_id;
    const open = await page('small', { genes: 'outside', gene: SMALL.genes_outside_bgcs[0].locus_tag, page: 1 });
    const switchLinks = everyNode(find(open, (n) => n.attrs?.['data-testid'] === 'starship-genes-switch')[0]).filter((n) => n.tag === 'a');
    assert.deepStrictEqual(switchLinks.map((a) => a.attrs['aria-current']), [undefined, 'true']);
    assert.deepStrictEqual(switchLinks.map(hrefOf), [`#/s/${key}/all/genes`, `#/s/${key}/all/genes?genes=outside`], 'the gene belongs to the table it was opened in');
  });

  it('opens the gene the address names (its evidence above the table, its row marked, its link closing it), whichever page or table it is on, and opens nothing for a tag that is no gene', async () => {
    const tag = 'SSB000756.1_g00090';
    const html = await page('real', { gene: tag });
    assert.match(html, /id="annotation-evidence-drawer"/);
    assert.ok(html.indexOf('id="annotation-evidence-drawer"') < html.indexOf('data-testid="starship-genes-table"'), 'the evidence opens above the table, where a long table keeps it in view');
    const open = find(html, (n) => n.tag === 'a' && n.attrs?.['aria-expanded'] === 'true');
    assert.strictEqual(open.length, 1);
    assert.match(open[0].attrs['aria-label'], new RegExp(`^${tag}: close the evidence`));
    assert.strictEqual(open[0].attrs['aria-current'], 'true');
    assert.strictEqual(hrefOf(open[0]), base('real'), 'the open gene\'s link closes it: the address without the gene');
    assert.ok(html.includes('shadow-[inset_4px_0_0_0_theme(colors.cyan.700)]') || html.includes('inset_4px_0_0_0'), 'the open row is marked');
    // a gene outside every cluster opens in the table of every gene too
    const outside = await page('real', { gene: 'SSB000756.1_g00010' });
    assert.match(outside, /id="annotation-evidence-drawer"/);
    assert.doesNotMatch(await page('real', { gene: 'NOT_A_GENE' }), /id="annotation-evidence-drawer"/);
    assert.deepStrictEqual(emptyComponents(html), []);
  });

  it('filters by the address\'s q: locus tag, product, cluster and Starship mark, case aside, and says how many genes match', async () => {
    const byTag = await page('real', { q: 'g00090' });
    assert.strictEqual(rows(byTag).length, 1);
    assert.match(text(byTag), /Showing 1 of 35 genes/);
    assert.strictEqual(find(byTag, (n) => n.tag === 'input' && n.attrs?.type === 'search')[0].attrs.value, 'g00090', 'the search box shows the address\'s words');
    assert.strictEqual(rows(await page('real', { q: 'CAPTAIN' })).length, 2, 'a Starship mark: the two captains');
    assert.strictEqual(rows(await page('real', { q: 'bgc_001' })).length, 1, 'a cluster');
    const none = await page('real', { q: 'no such gene anywhere' });
    assert.strictEqual(rows(none).length, 0);
    assert.match(text(none), /No gene matches/);
    assert.deepStrictEqual(emptyComponents(none), [], 'a filter that matches nothing is a line in the table, not an empty component');
  });

  it('pages a long sequence by 100 genes, the pager a pair of links to the address of the other page; a gene named with no page opens on the page that holds it (SYNTHETIC, 400 genes)', async () => {
    const html = await page('long');
    assert.strictEqual(rows(html).length, 100);
    assert.match(text(html), /Showing 1–100 of 400 genes/);
    assert.match(text(html), /Page 1 of 4/);
    assert.strictEqual(count(html, 'starship-genes-pager'), 2, 'above and below the table');
    const nextLinks = find(html, (n) => n.tag === 'a' && n.attrs?.['aria-label'] === 'Next page of genes');
    assert.deepStrictEqual(nextLinks.map(hrefOf), [`${base('long')}?page=2`, `${base('long')}?page=2`]);
    const previous = find(html, (n) => n.attrs?.['aria-label'] === 'Previous page of genes');
    assert.ok(previous.every((n) => n.tag === 'span' && n.attrs['aria-disabled'] === 'true'), 'nothing before the first page');
    const third = await page('long', { page: 3 });
    assert.match(text(third), /Showing 201–300 of 400 genes/);
    assert.strictEqual(hrefOf(find(third, (n) => n.attrs?.['aria-label'] === 'Previous page of genes' && n.tag === 'a')[0]), `${base('long')}?page=2`);
    // a gene the address names, on a page it names none of
    assert.match(text(await page('long', { gene: 'SYN_g03500' })), /Showing 301–400 of 400 genes/, 'gene 350 is on the fourth page');
    assert.match(text(await page('long', { gene: 'SYN_g03500', page: 2 })), /Showing 101–200 of 400 genes/, 'a page the address names is respected');
    // opening a gene keeps the page shown in the address (a closed address names no page, and the gene's page is where it opens), closing it keeps the page, a page link closes the evidence
    const onFourth = await page('long', { gene: 'SYN_g03500' });
    const opener = find(onFourth, (n) => n.tag === 'a' && /^SYN_g03500: close/.test(n.attrs?.['aria-label'] ?? ''))[0];
    assert.strictEqual(hrefOf(opener), `${base('long')}?page=4`, 'closing the gene leaves the table on the page it was on');
    const other = find(onFourth, (n) => n.tag === 'a' && /^SYN_g03510: open/.test(n.attrs?.['aria-label'] ?? ''))[0];
    assert.strictEqual(hrefOf(other), `${base('long')}?gene=SYN_g03510&page=4`);
    const fourthPrevious = find(onFourth, (n) => n.tag === 'a' && n.attrs?.['aria-label'] === 'Previous page of genes')[0];
    assert.strictEqual(hrefOf(fourthPrevious), `${base('long')}?page=3`, 'a change of page closes the evidence');
    const second = await page('long', { page: 2 });
    assert.strictEqual(hrefOf(find(second, (n) => n.tag === 'a' && n.attrs?.['aria-label'] === 'Previous page of genes')[0]), base('long'), 'page 1 is the plain address');
    // a page past the end is the last page
    assert.match(text(await page('long', { page: 99 })), /Showing 301–400 of 400 genes/);
    assert.deepStrictEqual(emptyComponents(html), []);
  });

  it('is a real table in a labelled scroll region: a caption, scoped headers, the gene a row header, a named link for each gene, no untyped button', async () => {
    const html = await page('real');
    assert.match(html, /<caption class="sr-only">Every gene Gene Prediction kept/);
    assert.ok(!/<th(?=[\s>])(?![^>]*scope="(?:col|row)")/.test(html), 'every header cell declares its scope');
    assert.strictEqual(find(html, (n) => n.tag === 'th' && n.attrs?.scope === 'row').length, 35);
    const [region] = find(html, (n) => n.attrs?.['data-testid'] === 'starship-genes-region');
    assert.strictEqual(region.attrs.role, 'region');
    assert.match(region.attrs['aria-label'], /Gene table/);
    assert.strictEqual(region.attrs.tabindex, '0', 'with no window to measure, the region is the scrolling one (a tab stop where it can scroll sideways)');
    assert.match(region.attrs.class, /\bgenes-region\b/, 'the stylesheet\'s rules for the sticky header and the sideways scroll');
    assert.ok(!/<button(?![^>]*type="button")/.test(html), 'every button has a type');
    assert.match(find(html, (n) => n.tag === 'input')[0].attrs['aria-label'], /Search locus tag, gene name, product/);
    for (const a of find(html, (n) => n.tag === 'a')) assert.match(a.attrs.class, /focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400/, `a link has the project's ring: ${a.attrs.href}`);
  });

  it('marks a weak gene model in its row with the flag\'s words, for the flagged gene alone, and names no column of it', async () => {
    const html = await page('weak');
    assert.strictEqual(count(html, 'gene-weak-model'), 1);
    const row = rows(html).find((r) => r.includes(`>${WEAK_TAG}<`));
    assert.match(row, /data-testid="gene-weak-model" title="weak_gene_model"[^>]*>Weak model<\/span><span class="sr-only"> \(weak_gene_model\)<\/span>/);
    assert.ok(!heads(html).some((column) => /weak/i.test(column)), 'the flag is on the gene, not a column');
    assert.strictEqual(count(await page('real'), 'gene-weak-model'), 0, 'nothing for a gene that is not flagged or whose flags are not recorded');
  });

  it('says CoreFinder ran in windows with the scope "window" on each gene a window labelled (DERIVED), and its reason when it skipped the sequence, with no label and no column', async () => {
    const windowed = await page('windowed');
    assert.strictEqual((windowed.match(/data-testid="gene-corefinder"[^>]*>(other|biosynthetic-additional) \(window\)</g) ?? []).length, 35);
    const html = await page('skipped');
    assert.match(text(html), /CoreFinder was not run on the sequence: CoreFinder was not run on sequence S: it has 130 CDS, above the 127-CDS cap/);
    assert.strictEqual(count(html, 'gene-corefinder'), 0, 'no column of empty cells');
    assert.ok(!heads(html).some((column) => /CoreFinder/.test(column)));
    assert.doesNotMatch(text(await page('real')), /CoreFinder read the whole sequence/, 'a run that went well says nothing');
  });

  it('says a shortfall in the amber lines it always had, naming the locus tags, and nothing when every gene is accounted for (DERIVED)', async () => {
    const html = await page('shortfall');
    const t = text(html);
    assert.strictEqual(count(html, 'gene-count-shortfall'), 2);
    assert.match(t, new RegExp(`BGC Annotate has no summary of 1 gene: ${scenarios.shortfall.genes_outside_bgcs[3].locus_tag}\\.`));
    assert.match(t, new RegExp(`CoreFinder gave no label to 1 gene: ${scenarios.shortfall.genes_outside_bgcs[4].locus_tag}\\.`));
    assert.match(html, /role="alert"[^>]*text-amber-900 dark:text-amber-200|text-amber-900 dark:text-amber-200[^>]*role="alert"/, 'a degraded line, not a failure');
    assert.strictEqual(count(await page('real'), 'gene-count-shortfalls'), 0);
    assert.match(html, /title="Gene Prediction kept 35 genes; BGC Annotate annotated 34/, 'the reconciling sentence is the count\'s tooltip');
  });

  it('says in the report\'s words that the genes outside the clusters were not recorded, and lists no table; a genome has no Genes view', async () => {
    const html = await page('not_recorded');
    assert.ok(text(html).includes(OUTSIDE_GENES_NOT_RECORDED));
    assert.match(html, /data-testid="starship-genes-note"/);
    assert.strictEqual(count(html, 'starship-genes-table'), 0);
    assert.deepStrictEqual(emptyComponents(html), []);
    const genome = await page('genome');
    assert.match(text(genome), /lists no genes of a Gene Prediction sequence/);
    assert.strictEqual(count(genome, 'starship-genes-table'), 0);
  });

  it('ends with the annotated TSV, GFF3 and GenBank of BGC Annotate, after the table and its pager, only for a sequence that lists genes (T808: the strip of the retired BGC Annotate page, proposal 6.5)', async () => {
    const html = await page('real');
    assert.strictEqual(count(html, 'annotation-exports'), 1);
    assert.ok(html.indexOf('data-testid="annotation-exports"') > html.lastIndexOf('data-testid="starship-gene-row"'), 'the strip follows the table');
    assert.ok(html.indexOf('data-testid="annotation-exports"') > html.indexOf('Pages of genes, below the table'), 'and its pager');
    assert.deepStrictEqual(emptyComponents(html), []);
    // a sequence that records no genes outside its clusters lists no table and offers no strip
    assert.strictEqual(count(await page('not_recorded'), 'annotation-exports'), 0);
    assert.strictEqual(count(await page('genome'), 'annotation-exports'), 0);
  });

  it('draws the same table for the other real Starship, with the BGC Annotate columns each gene has a value for and no empty component', async () => {
    const html = await page('small');
    assert.strictEqual(rows(html).length, 8);
    assert.match(text(html), /All genes \(8\)/);
    assert.match(text(html), /Outside every cluster \(3\)/);
    assert.deepStrictEqual(emptyComponents(html), []);
  });
});
