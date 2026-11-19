// T807: the view `Compounds` of a genome, RENDERED (Vite's `ssrLoadModule`, `react-dom/server`, as `clustersView.test.mjs` does; a server render runs no click and no effect, so what is read is the first frame
// an address gives, and a choice is the select's own `value`): the heading and its facts, the filters' panel, the cards, the chemical-space column beside them and the status lines after them, drawn from the
// REAL cut-down dataset of GCA_012959155.1 (`genomeDashboard.records.json.gz`: 81 clusters, twelve compounds). DERIVED by editing a record: the same dataset with no molecular weight (one column), with a
// filter that leaves nothing, with no structure, still loading, with no dataset.
import { after, before, describe, it } from 'node:test';
import assert from 'node:assert';
import fs from 'node:fs';
import path from 'node:path';
import zlib from 'node:zlib';
import { fileURLToPath } from 'node:url';

import { createServer } from 'vite';
import React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { emptyComponents, fullText, parseHtml } from './htmlReader.mjs';
import { routeWithQuery } from '../utils/viewRoute.ts';

const here = path.dirname(fileURLToPath(import.meta.url));
const webRoot = path.resolve(here, '..', '..');
const RECORD = JSON.parse(zlib.gunzipSync(fs.readFileSync(path.join(here, 'genomeDashboard.records.json.gz'))).toString('utf-8')).records.fusarium;
const clone = (value) => JSON.parse(JSON.stringify(value));
const SAMPLE = 'GCA_012959155.1';
const ROUTE = `#/s/${SAMPLE}/all/compounds`;
const everyNode = (node) => [node, ...(node.children ?? []).flatMap(everyNode)];
const find = (html, predicate) => everyNode(parseHtml(html)).filter(predicate);
const byTestId = (html, id) => find(html, (n) => n.attrs?.['data-testid'] === id);
const text = (html) => fullText(parseHtml(html)).replace(/\s+/g, ' ');
const hrefOf = (a) => a.attrs.href.replace(/&amp;/g, '&');

describe('The view Compounds is the genome\'s structures of record with their plot, filters and classes (T807)', () => {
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

  const contextOf = (report, extra = {}) => ({ report, availableSamples: [], isLoading: false, servedSampleId: SAMPLE, setSelectedBgcId: () => {}, loadSampleById: () => {}, ...extra });
  const page = async (query, context = contextOf(RECORD)) => {
    const { setRenderedRoute } = await load('utils/hashRoute.ts');
    const { setLinkedSample } = await load('utils/openBgc.ts');
    setRenderedRoute(routeWithQuery(ROUTE, query));
    setLinkedSample(SAMPLE);
    globalThis.__bgcTestContext = context;
    const mod = await load('pages/CompoundsPage.tsx');
    return renderToStaticMarkup(React.createElement(mod.CompoundsPage, { headingId: 'place-heading' }));
  };
  const cardsOf = (html) => byTestId(html, 'compound-card');
  const headingOf = (card) => fullText(everyNode(card).find((n) => n.tag === 'h4')).trim();

  it('has one top heading, `Compounds`, the app\'s focus target, with the sample, its organism and strain and the numbers', async () => {
    const html = await page({});
    const h1 = find(html, (n) => n.tag === 'h1');
    assert.strictEqual(h1.length, 1);
    assert.strictEqual(fullText(h1[0]).trim(), 'Compounds');
    assert.strictEqual(h1[0].attrs.id, 'place-heading');
    assert.strictEqual(h1[0].attrs.tabindex, '-1');
    const [head] = byTestId(html, 'compounds-head');
    assert.strictEqual(fullText(head).replace(/\s+/g, ' '), 'Compounds GCA_012959155.1 Fusarium avenaceum KA13 12 compounds 6 curated compounds 6 predicted scaffolds 12 clusters');
  });

  it('draws a card for each of the twelve compounds, in the dashboard\'s order, each named by its own heading', async () => {
    const html = await page({});
    const cards = cardsOf(html);
    assert.strictEqual(cards.length, 12);
    assert.deepStrictEqual(cards.map(headingOf), ['cosmosporaside C', 'BGC_007a scaffold', 'gibberellin', 'BGC_031 scaffold', 'fosfonochlorin', 'BGC_044 scaffold', 'BGC_062 scaffold', 'aurofusarin', 'fungerin', 'BGC_067a scaffold', 'BGC_068 scaffold', 'oxyjavanicin']);
    for (const card of cards) {
      const heading = everyNode(card).find((n) => n.tag === 'h4');
      assert.strictEqual(card.attrs['aria-labelledby'], heading.attrs.id, 'the card is named by its heading');
    }
    assert.deepStrictEqual(cards.map((c) => c.attrs['data-kind']), ['curated', 'predicted', 'curated', 'predicted', 'curated', 'predicted', 'predicted', 'curated', 'curated', 'predicted', 'predicted', 'curated']);
    const [grid] = byTestId(html, 'compound-grid');
    assert.strictEqual(grid.attrs['aria-label'], 'Compounds');
    assert.strictEqual(grid.tag, 'ul');
  });

  it('draws the pipeline\'s drawing of each as an image with a name, never as markup, and the card has one link: its cluster\'s Chemical Structure view', async () => {
    const html = await page({});
    for (const card of cardsOf(html)) {
      const images = everyNode(card).filter((n) => n.tag === 'img');
      assert.strictEqual(images.length, 1, headingOf(card));
      assert.match(images[0].attrs.src, /^data:image\/svg\+xml;charset=utf-8,/);
      assert.ok((images[0].attrs.alt ?? '') !== '', 'the drawing has a name');
      assert.strictEqual(images[0].attrs.draggable, 'false');
      assert.match(images[0].attrs.class, /dark:invert/);
      const links = everyNode(card).filter((n) => n.tag === 'a');
      assert.strictEqual(links.length, 1, 'one control, the cluster\'s id');
      assert.match(hrefOf(links[0]), new RegExp(`^#/s/${SAMPLE}/BGC_\\d+[a-z]?_[^/]+/chemical-structure$`));
      assert.match(links[0].attrs['aria-label'], /^Open cluster BGC_\d+[a-z]?_\S+, its Chemical Structure view$/);
    }
    assert.ok(!/dangerouslySetInnerHTML|<svg[^>]*viewBox="0 0 [0-9]+ [0-9]+"[^>]*>\s*<path/.test(html.replace(/<svg[\s\S]*?<\/svg>/g, '')), 'no injected structure markup outside the plots');
  });

  it('says what each structure is: a curated structure by its basis, a predicted one as the core scaffold, a wildcard fragment as partial; and the mark beside every name', async () => {
    const html = await page({});
    const cards = cardsOf(html);
    const curated = cards.filter((c) => c.attrs['data-kind'] === 'curated');
    const predicted = cards.filter((c) => c.attrs['data-kind'] === 'predicted');
    for (const card of curated) {
      assert.strictEqual(everyNode(card).filter((n) => n.attrs?.['data-testid'] === 'compound-basis').map(fullText)[0], 'Curated analogue (S2)', headingOf(card));
      assert.strictEqual(everyNode(card).filter((n) => n.attrs?.['data-testid'] === 'structure-scope-chip').length, 0);
    }
    for (const card of predicted) {
      assert.strictEqual(everyNode(card).filter((n) => n.attrs?.['data-testid'] === 'compound-basis').length, 0);
      assert.match(fullText(everyNode(card).find((n) => n.attrs?.['data-testid'] === 'structure-scope-chip')), /^Core scaffold/, headingOf(card));
    }
    assert.deepStrictEqual(predicted.filter((c) => everyNode(c).some((n) => n.attrs?.['data-testid'] === 'compound-partial')).map(headingOf), ['BGC_067a scaffold']);
    for (const card of cards) {
      const mark = everyNode(card).find((n) => n.tag === 'i' && /\bdv-mk\b/.test(n.attrs.class ?? ''));
      assert.ok(mark, `${headingOf(card)} has its mark`);
      assert.strictEqual(mark.attrs['aria-hidden'], 'true', 'it stands beside the name, so it is decorative');
    }
  });

  it('gives each compound the classes each classifier answered and the properties a tool computed, and a missing value is no line', async () => {
    const html = await page({});
    const card = (name) => cardsOf(html).find((c) => headingOf(c) === name);
    const cosmo = card('cosmosporaside C');
    assert.match(fullText(cosmo), /NP-Classifier Terpenoids \/ Sesquiterpenoids \/ Farnesane sesquiterpenoids/);
    assert.match(fullText(cosmo), /ClassyFire Lipids and lipid-like molecules \/ Prenol lipids \/ Terpene glycosides/);
    assert.match(fullText(cosmo), /QED 0\.04 LogP -0\.62 TPSA 245\.3 Å² 3 Violations/);
    // a predicted scaffold: only the classifier that answered has a line (ClassyFire gave BGC_031 none)
    const s031 = card('BGC_031 scaffold');
    assert.strictEqual(everyNode(s031).filter((n) => n.attrs?.['data-testid'] === 'compound-classyfire').length, 0);
    assert.match(fullText(s031), /NP-Classifier Amino acids and Peptides \/ Oligopeptides \/ Cyclic peptides/);
    // the partial scaffold has no property: no line, no dash, no 0
    const partial = card('BGC_067a scaffold');
    assert.strictEqual(everyNode(partial).filter((n) => n.attrs?.['data-testid'] === 'compound-properties').length, 0);
    assert.doesNotMatch(fullText(partial), /\bQED\b|\bLogP\b|TPSA|Violation/);
  });

  it('names the structure route of each cluster, and where the curated compound\'s cluster was routed it is the Chemical Structure step\'s word, not a claim about the compound', async () => {
    const html = await page({});
    const routes = cardsOf(html).map((c) => fullText(c).match(/Structure route (Needs review|Assembled|Class only|Homology analog)/)[1]);
    assert.deepStrictEqual(routes, ['Needs review', 'Assembled', 'Class only', 'Assembled', 'Class only', 'Assembled', 'Assembled', 'Homology analog', 'Needs review', 'Assembled', 'Assembled', 'Homology analog']);
  });

  it('puts the plots in their own column beside the cards, sticky in the window the stylesheet names, and the cards in the other', async () => {
    const html = await page({});
    const [layout] = byTestId(html, 'compounds-layout');
    assert.strictEqual(layout.attrs['data-columns'], 'two');
    assert.match(layout.attrs.class, /min-\[1100px\]:grid-cols-\[minmax\(0,30rem\)_minmax\(0,1fr\)\]/);
    const [space] = byTestId(html, 'compounds-space');
    assert.match(space.attrs.class, /\bcompounds-space\b/);
    assert.strictEqual(space.attrs['data-sticky'], 'true', 'the scatter alone is short enough to stay in view');
    assert.strictEqual(everyNode(space).filter((n) => n.tag === 'svg' && n.attrs.viewBox !== undefined).length >= 1, true, 'the scatter is a figure');
    assert.match(text(html), /Chemical Space: QED Drug-Likeness vs\. MW/);
    assert.doesNotMatch(text(html), /Genome Therapeutic Profile/, 'no predictor scored a bioactivity here, so no radar');
    // the DOM order is the visual order: the plots, then the cards
    const order = (id) => html.indexOf(`data-testid="${id}"`);
    assert.ok(order('compounds-space') > 0 && order('compounds-space') < order('compounds-gallery'));
  });

  it('keeps the scatter\'s own rules: the legend of its colours, the BGC-MAP caveat where a point is sized by it, and the export', async () => {
    const html = await page({});
    const [legend] = byTestId(html, 'scatter-legend');
    assert.ok(legend, 'the legend of the pathway colours');
    assert.match(text(html), /BGC-MAP is trained on MIBiG 4\.0/);
    assert.ok(find(html, (n) => n.tag === 'button' && /Export/.test(fullText(n))).length >= 1);
    assert.match(text(html), /1 partial structure is not plotted/);
  });

  it('says the kind of each colour once, for more than six compounds, and a dagger on a ClassyFire class of a compound without stereochemistry, with its footnote', async () => {
    const html = await page({});
    const keys = find(html, (n) => n.tag === 'ul' && n.attrs?.['aria-label'] === 'What the colour of a card says');
    assert.strictEqual(keys.length, 1);
    assert.match(fullText(keys[0]).replace(/\s+/g, ' '), /^Curated compound 6 Predicted core scaffold 6 the shape of a mark says which$/);
    const [note] = byTestId(html, 'compounds-stereo-free-note');
    assert.ok(note, 'BGC_044\'s ClassyFire class is of the compound without stereochemistry');
    assert.match(fullText(note), /^† ClassyFire's class of the compound without stereochemistry/);
    assert.ok(find(html, (n) => n.tag === 'span' && (n.attrs?.title ?? '').includes('class of the compound without stereochemistry')).length >= 1);
  });

  it('cites the rule of the structure of record by its id and explains none', async () => {
    const html = await page({});
    const links = find(html, (n) => n.tag === 'a' && /^Rule /.test(fullText(n)));
    assert.ok(links.some((a) => fullText(a) === 'Rule CJ-1' && a.attrs.href === '#/rules?rule=CJ-1'));
  });

  describe('the filters', () => {
    it('are a panel of lists, one for each facet that can change the list, named, each with `All` and its values with their counts', async () => {
      const html = await page({});
      const [panel] = byTestId(html, 'compound-filters');
      assert.strictEqual(panel.attrs['aria-label'], 'Filters of the compounds');
      const selects = byTestId(html, 'compound-facet');
      assert.deepStrictEqual(selects.map((s) => s.attrs['data-facet']), ['class', 'basis', 'route', 'label', 'source']);
      assert.deepStrictEqual(selects.map((s) => s.attrs['aria-label']), [
        'Filter compounds by biosynthetic class',
        'Filter compounds by structure basis',
        'Filter compounds by structure route',
        'Filter compounds by curated match label',
        'Filter compounds by curated match source',
      ]);
      const options = (select) => select.children.filter((c) => c.tag === 'option').map((o) => fullText(o).trim());
      assert.deepStrictEqual(options(selects[0]), ['All Biosynthetic Classes', 'Alkaloid (2)', 'NRPS (6)', 'Other (1)', 'PKS (2)', 'Terpene (1)']);
      assert.deepStrictEqual(options(selects[2]), ['All structure routes', 'Assembled (6)', 'Homology analog (2)', 'Class only (2)', 'Needs review (2)']);
      assert.deepStrictEqual(options(selects[4]), ['All curated sources', 'MIBiG (1)', 'FunBGCs (7)', 'Both agree (4)']);
      assert.strictEqual(byTestId(html, 'compound-count')[0].attrs.role, 'status');
      assert.strictEqual(fullText(byTestId(html, 'compound-count')[0]), 'Showing 12 of 12 compounds');
      assert.strictEqual(find(html, (n) => n.tag === 'button' && /Reset Filters/.test(fullText(n))).length, 0, 'nothing to reset while no filter is on');
    });

    it('show the choice the address holds, narrow the cards and the plots to the clusters that pass, and offer Reset', async () => {
      const html = await page({ route: 'B_CLASS' });
      assert.deepStrictEqual(cardsOf(html).map(headingOf), ['gibberellin', 'fosfonochlorin']);
      const select = byTestId(html, 'compound-facet').find((s) => s.attrs['data-facet'] === 'route');
      const selected = select.children.filter((c) => c.tag === 'option' && c.attrs.selected !== undefined).map((o) => o.attrs.value);
      assert.deepStrictEqual(selected, ['B_CLASS']);
      assert.strictEqual(fullText(byTestId(html, 'compound-count')[0]), 'Showing 2 of 12 compounds');
      const reset = find(html, (n) => n.tag === 'button' && /Reset Filters/.test(fullText(n)));
      assert.strictEqual(reset.length, 1);
      assert.strictEqual(reset[0].attrs.type, 'button');
      // the key of the colours says how many compounds there are of each kind, over the whole sample
      assert.match(text(html), /Curated compound 6 Predicted core scaffold 6/);
      // the scatter follows the filter: two points
      const circles = find(html, (n) => n.tag === 'a' && /^BGC BGC_/.test(n.attrs?.['aria-label'] ?? ''));
      assert.deepStrictEqual(circles.map((a) => a.attrs['aria-label'].match(/^BGC (\S+?_\S+?),/)[1]).map((id) => id.replace(/_JAB.*/, '')), ['BGC_030b', 'BGC_039']);
    });

    it('say so, with a way back, when a filter leaves nothing, and draw no plot and no card', async () => {
      const html = await page({ class: 'Alkaloid', basis: 'predicted' });
      assert.strictEqual(cardsOf(html).length, 0);
      assert.match(text(html), /No compound matches the filters\./);
      assert.strictEqual(find(html, (n) => n.tag === 'button' && /Reset Filters/.test(fullText(n))).length, 2, 'the panel\'s and the line\'s');
      assert.strictEqual(byTestId(html, 'compounds-layout').length, 0);
      assert.strictEqual(byTestId(html, 'scatter-legend').length, 0);
      assert.strictEqual(fullText(byTestId(html, 'compound-count')[0]), 'Showing 0 of 12 compounds');
    });

    it('draw no panel where no facet can change the list, and no stale filter hides a compound', async () => {
      const one = clone(RECORD);
      one.bgcs = one.bgcs.filter((b) => b.consolidated_id.startsWith('BGC_031'));
      const html = await page({ class: 'NRPS', route: 'A_ASSEMBLE' }, contextOf(one));
      assert.strictEqual(byTestId(html, 'compound-filters').length, 0);
      assert.strictEqual(cardsOf(html).length, 1);
    });
  });

  describe('the page has less to show', () => {
    it('has one column, the cards across the whole width, when nothing is plotted (no molecular weight or QED anywhere)', async () => {
      const noProps = clone(RECORD);
      for (const b of noProps.bgcs) {
        if (b.bioactivity_properties) b.bioactivity_properties = { ...b.bioactivity_properties, molecular_weight: null, qed: null, curated_compounds: (b.bioactivity_properties.curated_compounds ?? []).map((c) => ({ ...c, molecular_weight: null, qed: null })) };
      }
      const html = await page({}, contextOf(noProps));
      const [layout] = byTestId(html, 'compounds-layout');
      assert.strictEqual(layout.attrs['data-columns'], 'one');
      assert.doesNotMatch(layout.attrs.class, /grid-cols-\[/);
      assert.strictEqual(byTestId(html, 'compounds-space').length, 0);
      assert.strictEqual(cardsOf(html).length, 12);
      assert.doesNotMatch(text(html), /QED \d/);
    });

    it('says one line for a dataset whose clusters hold no compound (the menu does not offer the view, but an address can name it)', async () => {
      const bare = clone(RECORD);
      for (const b of bare.bgcs) {
        b.structure_prediction = null;
        b.bioactivity_properties = null;
      }
      const html = await page({}, contextOf(bare));
      assert.match(text(html), /No cluster of this dataset holds a compound with a structure to draw\./);
      assert.strictEqual(cardsOf(html).length, 0);
    });

    it('is the loading screen while the dataset loads, the zero-cluster notice for a dataset with none, and the no-dataset screen for none', async () => {
      const loading = await page({}, contextOf(RECORD, { isLoading: true }));
      assert.match(text(loading), /Loading Consolidated Dataset/);
      assert.strictEqual(find(loading, (n) => n.tag === 'h1').length, 0);
      const zero = await page({}, contextOf({ ...clone(RECORD), bgcs: [] }));
      assert.match(text(zero), /No consolidated BGCs in GCA_012959155\.1/);
      const none = await page({}, contextOf({ bgcs: [], sample_id: '' }));
      assert.match(text(none), /No Consolidated Dataset Loaded/);
    });

    it('draws a step that ended degraded as one note AFTER the data, and nothing for a step that completed', async () => {
      const html = await page({});
      const statuses = byTestId(html, 'step-status');
      assert.ok(statuses.length >= 1, 'the dataset records degraded steps');
      const at = (needle) => html.indexOf(needle);
      assert.ok(at('data-testid="step-status"') > at('data-testid="compounds-gallery"'), 'the data comes first');
      assert.deepStrictEqual(statuses.map((s) => s.attrs['data-level']), statuses.map(() => 'degraded'));
    });
  });

  it('draws no empty component, and no text that says a value that is not there', async () => {
    for (const query of [{}, { route: 'B_CLASS' }, { class: 'NRPS' }, { class: 'Alkaloid', basis: 'predicted' }]) {
      const html = await page(query);
      assert.deepStrictEqual(emptyComponents(html), [], JSON.stringify(query));
      assert.doesNotMatch(html, /NaN|undefined|\[object Object\]|>null</, JSON.stringify(query));
    }
  });
});
