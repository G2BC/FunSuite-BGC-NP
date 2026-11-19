// T772b (follow-up of 2026-11-10, the user's answer "yes"): a page that shows the data a business rule governs links that rule by its id, beside the data and nowhere else.
// This test RENDERS the components (Vite's `ssrLoadModule` and `react-dom/server`, as `curatedChemistryRender.test.mjs` does; only the BgcDataContext is stood in for) over the
// real, cut-down records already kept for the other render tests (`syntenyRecord.records.json`: the S1 curated match of BGC_001_SSB001884.1; `curatedChemistry.records.json`:
// six clusters of Af293 chromosome 6) and over records derived from them, and reads which `#/rules?rule=<ID>` links each draws:
//   CS-5  the route's rule, beside the route badge of the Chemical Structure card (a record that carries a route)
//   CS-9  the closest characterised cluster and antiSMASH's hint
//   BA-32 the own-strain label basis (BGC Annotate card line; Synteny record row)
//   BA-33 a supercluster source (the card's entry line; Synteny record row)
//   BA-34 the entries of one record of the locus (BGC Annotate card)
//   BA-35 the BGC's known-cluster status chip, which follows the label (BGC Annotate card)
//   BA-36 the curated compounds of an S1 or S2 match (Chemical Structure tab, curated pane)
//   BA-37 a product name from the syntenic ortholog's curated name (gene panel and evidence drawer, rung N1b only)
// `rulesDocument.test.mjs` checks every id written in the source against `docs/features_and_rules.md`.
import { after, before, describe, it } from 'node:test';
import assert from 'node:assert';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

import { createServer } from 'vite';
import React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { fullText, parseHtml } from './htmlReader.mjs';
import { curatedMatch, geneProduct, mibigAnalogue, PRODUCT_RUNG_SYNTENIC } from '../utils/annotationRecord.ts';
import { knownCluster } from '../utils/knownCluster.ts';
import { mibigCollinearity, syntenyPlaces } from '../utils/syntenyPairs.ts';
import { mibigHitRecord } from '../utils/syntenyRecord.ts';

const here = path.dirname(fileURLToPath(import.meta.url));
const webRoot = path.resolve(here, '..', '..');
const clone = (value) => JSON.parse(JSON.stringify(value));
const synteny = JSON.parse(fs.readFileSync(path.join(here, 'syntenyRecord.records.json'), 'utf-8'));
const chemistry = JSON.parse(fs.readFileSync(path.join(here, 'curatedChemistry.records.json'), 'utf-8')).records;
const GLIOTOXIN = 'BGC_007a_NC_007199.1'; // A_ASSEMBLE, S1 from two databases: the curated pane first
const TERPENE_S3 = 'BGC_007b_NC_007199.1'; // B_CLASS, S3: the predicted chemistry is the tab; an analog hit and two hints
const NO_ROUTE_HINTS = 'BGC_001_NC_007199.1'; // B_CLASS, no analog hit, no hint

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
});

const render = async (file, name, props) => {
  const mod = await load(file);
  globalThis.__bgcTestContext = null;
  return renderToStaticMarkup(React.createElement(mod[name], props));
};
/** The rule ids a rendered fragment links, in order (`Rule BA-34` is `<a href="#/rules?rule=BA-34">`). */
const links = (html) => [...html.matchAll(/href="#\/rules\?rule=([A-Z]{1,3}-\d+)"/g)].map((m) => m[1]);
const count = (html, needle) => html.split(needle).length - 1;

// ------------------------------------------------------------------------------------------------------------------------------------------------------------
// BGC Annotate card: the curated match of the cluster (BA-32 to BA-35)
// ------------------------------------------------------------------------------------------------------------------------------------------------------------

const matchBgc = (mutate) => {
  const bgc = clone(synteny.bgc);
  if (mutate) mutate(bgc.annotation.curated_match);
  return bgc;
};
const block = (mutate) => render('components/annotation/BgcAnnotationCard.tsx', 'CuratedMatchBlock', { view: curatedMatch(matchBgc(mutate)) });

describe('the curated match line of the BGC Annotate card links the rules of the facts it draws (BA-32 to BA-35)', () => {
  it('a plain S1 match links the one record of the locus (BA-34) and its status that follows the label (BA-35), and nothing else', async () => {
    const html = await block();
    assert.deepStrictEqual(links(html), ['BA-35', 'BA-34']);
    assert.match(html, /data-testid="known-cluster-chip" data-status="curated_match"[^>]*>Curated match</);
    assert.match(html, /data-testid="curated-match-entries"/);
    assert.doesNotMatch(html, /curated-match-own-strain|curated-match-supercluster/);
  });

  it('BA-35 is beside a status that is recorded, whatever the status is, and absent where the record has none', async () => {
    const weak = await block((m) => {
      m.known_cluster = 'weak_similarity';
    });
    assert.deepStrictEqual(links(weak), ['BA-35', 'BA-34']);
    assert.match(weak, /data-status="weak_similarity"[^>]*>Weak similarity</);
    const none = await block((m) => {
      delete m.known_cluster;
    });
    assert.deepStrictEqual(links(none), ['BA-34'], 'a record with no known_cluster draws no status chip and so no link to the rule that gives it');
    assert.doesNotMatch(none, /known-cluster-chip/);
  });

  it('BA-32 is beside the own-strain basis only, as the record says it', async () => {
    const own = await block((m) => {
      m.best.label_basis = 'own_strain_near_identical';
    });
    assert.deepStrictEqual(links(own), ['BA-32', 'BA-35', 'BA-34']);
    assert.match(fullText(parseHtml(own)), /Own strain, near-identical genes/);
    // a basis the reader does not know is the thresholds, never the own-strain rule
    const other = await block((m) => {
      m.best.label_basis = 'something_else';
    });
    assert.ok(!links(other).includes('BA-32'));
  });

  it('BA-33 is beside each source that is a supercluster, with its kind, and not beside the others', async () => {
    const html = await block((m) => {
      m.best.source_records[1].supercluster = { reason: 'crosswalk_overlaps_several_mibig_entries', mibig_entries: ['BGC0000001', 'BGC0000002'], split: { state: 'part', mibig_entry: 'BGC0000001' } };
    });
    assert.deepStrictEqual(links(html), ['BA-35', 'BA-33', 'BA-34']);
    assert.strictEqual(count(html, 'data-testid="curated-match-supercluster"'), 1);
    assert.match(html, /data-testid="curated-match-supercluster" data-kind="part"/);
    assert.match(fullText(parseHtml(html)), /part of a supercluster/);
    const both = await block((m) => {
      m.best.source_records[0].supercluster = { reason: 'name_joins_compounds', mibig_entries: [] };
      m.best.source_records[1].supercluster = { reason: 'name_joins_compounds', mibig_entries: [], split: { state: 'remainder' } };
    });
    assert.deepStrictEqual(links(both), ['BA-35', 'BA-33', 'BA-33', 'BA-34']);
    assert.match(both, /data-kind="capped"/);
    assert.match(both, /data-kind="remainder"/);
  });

  it('draws no link where there is no curated match to draw', async () => {
    const bgc = matchBgc();
    bgc.annotation.curated_match_lookup = { state: 'not_searched', reason: 'no reference homology' };
    assert.strictEqual(await render('components/annotation/BgcAnnotationCard.tsx', 'CuratedMatchBlock', { view: curatedMatch(bgc) }), '');
  });
});

// ------------------------------------------------------------------------------------------------------------------------------------------------------------
// The Synteny tab's record (BA-32, BA-33 as rows, beside BM-11, BA-30 and BA-31)
// ------------------------------------------------------------------------------------------------------------------------------------------------------------

const CONTEXT = { search: 'completed', reason: null, release: '5.0rc1 (pre-release)' };
const figure = { places: syntenyPlaces({ mode: 'scale', basis: 'kcb_data', positioned: 4, recorded: 4 }), basis: 'kcb_data' };
const recordBlock = async (mutate) => {
  const bgc = clone(synteny.bgc);
  bgc.annotation.context_rows = clone(synteny.context_rows);
  if (mutate) mutate(bgc.annotation.curated_match);
  const analogue = mibigAnalogue(bgc);
  const view = mibigHitRecord({
    accession: bgc.mibig_top_hit.accession,
    known: knownCluster(bgc, CONTEXT),
    releaseWords: 'MIBiG 5.0rc1 (pre-release)',
    similarity: { value: 100, label: 'KnownClusterBlast similarity' },
    curated: curatedMatch(bgc),
    isAnalogue: analogue?.state === 'chosen' && analogue.analogue.source === 'knownclusterblast',
    collinearityState: mibigCollinearity(bgc.mibig_top_hit),
    figure,
  });
  return { view, html: await render('components/inspector/SyntenySourceParts.tsx', 'SyntenyRecordBlock', { view }) };
};

describe('the record block of the Synteny tab links the own-strain basis and the supercluster state as rows (BA-32, BA-33)', () => {
  it('a plain record has neither row; its three rule rows are BM-11, BA-30 and BA-31', async () => {
    const { view, html } = await recordBlock();
    assert.ok(!view.rows.some((row) => row.id === 'label-basis' || row.id === 'supercluster'));
    assert.deepStrictEqual(links(html), ['BM-11', 'BA-30', 'BA-31']);
  });

  it('the own-strain basis of the source this record shows is a row with BA-32, ahead of the numbers it qualifies', async () => {
    const { view, html } = await recordBlock((m) => {
      m.best.source_records[0].label_basis = 'own_strain_near_identical';
    });
    const row = view.rows.find((r) => r.id === 'label-basis');
    assert.deepStrictEqual({ label: row.label, value: row.value, rule: row.rule }, { label: 'Label basis', value: 'Own strain, near-identical genes', rule: 'BA-32' });
    assert.ok(view.rows.findIndex((r) => r.id === 'label-basis') < view.rows.findIndex((r) => r.id === 'mean-identity'));
    assert.deepStrictEqual(links(html), ['BM-11', 'BA-32', 'BA-30', 'BA-31']);
    // the other source (FunBGCs) keeps the thresholds: the row is the shown source's own fact
    const other = await recordBlock((m) => {
      m.best.source_records[1].label_basis = 'own_strain_near_identical';
    });
    assert.ok(!other.view.rows.some((r) => r.id === 'label-basis'));
  });

  it('a supercluster source is a row with BA-33, in a word or two', async () => {
    const { view, html } = await recordBlock((m) => {
      m.best.source_records[0].supercluster = { reason: 'name_joins_compounds', mibig_entries: [] };
    });
    const row = view.rows.find((r) => r.id === 'supercluster');
    assert.deepStrictEqual({ label: row.label, value: row.value, rule: row.rule }, { label: 'Supercluster', value: 'supercluster, not cut', rule: 'BA-33' });
    assert.deepStrictEqual(links(html), ['BM-11', 'BA-33', 'BA-30', 'BA-31']);
  });
});

// ------------------------------------------------------------------------------------------------------------------------------------------------------------
// A gene's product name (BA-37, the syntenic rung only)
// ------------------------------------------------------------------------------------------------------------------------------------------------------------

const gene = (rung, { input = 'putative protein', product, productSource } = {}) => ({
  product: input,
  annotation: {
    product: product ?? 'gliotoxin biosynthesis protein GliT',
    product_source: productSource ?? `funsuite:${rung}`,
    predicted_product: 'gliotoxin biosynthesis protein GliT',
    predicted_product_source: `funsuite:${rung}`,
    predicted_product_rule_version: '2',
    predicted_product_evidence_ids: ['e1'],
  },
});
const details = (g) => render('components/annotation/GeneProductDetails.tsx', 'GeneProductDetails', { view: geneProduct(g), onShowEvidence: () => {} });

describe('a product name from the syntenic ortholog links its rule where the name is drawn (BA-37)', () => {
  it('the rung constant is the key of the label table', async () => {
    assert.strictEqual(PRODUCT_RUNG_SYNTENIC, 'N1b_syntenic_curated_name');
    const { PRODUCT_RUNG_LABELS } = await load('utils/annotationRecord.ts');
    assert.ok(Object.prototype.hasOwnProperty.call(PRODUCT_RUNG_LABELS, PRODUCT_RUNG_SYNTENIC));
  });

  it('a gene FunSuite named by rung N1b has the link beside its source; any other rung has none', async () => {
    assert.deepStrictEqual(links(await details(gene(PRODUCT_RUNG_SYNTENIC))), ['BA-37']);
    assert.deepStrictEqual(links(await details(gene('N4_family_name'))), []);
    assert.deepStrictEqual(links(await details(gene('N1_enzyme_name'))), []);
    assert.deepStrictEqual(links(await details(gene('N3_reference_name'))), []);
  });

  it('beside an input-kept product, the link is on the predicted name\'s line and only for rung N1b', async () => {
    const kept = gene(PRODUCT_RUNG_SYNTENIC, { input: 'MFS transporter', product: 'MFS transporter', productSource: 'input_annotation' });
    const html = await details(kept);
    assert.deepStrictEqual(links(html), ['BA-37']);
    assert.ok(html.indexOf('gene-product-predicted') < html.indexOf('rules?rule=BA-37'), 'the link is on the predicted name\'s line');
    assert.deepStrictEqual(links(await details(gene('N4_family_name', { input: 'MFS transporter', product: 'MFS transporter', productSource: 'input_annotation' }))), []);
  });

  it('a gene with no predicted name has no link', async () => {
    const kept = { product: 'MFS transporter', annotation: { product: 'MFS transporter', product_source: 'input_annotation' } };
    assert.deepStrictEqual(links(await details(kept)), []);
  });
});

// ------------------------------------------------------------------------------------------------------------------------------------------------------------
// The Chemical Structure tab (CS-5, CS-9, BA-36)
// ------------------------------------------------------------------------------------------------------------------------------------------------------------

const tab = (b) => render('components/structure/ChemicalStructureTab.tsx', 'ChemicalStructureTab', { bgc: b, selectedDomainId: null, onSelectDomain: () => {} });
const panelPredicted = async (b) => {
  const { curatedChemistryView } = await load('utils/curatedChemistry.ts');
  const { structureOfRecordView } = await load('utils/structureOfRecord.ts');
  // the pane shown is the address's `show` (T799)
  const { setRenderedRoute } = await load('utils/hashRoute.ts');
  setRenderedRoute('#/s/NC_007199.1/BGC_007a_NC_007199.1/chemical-structure?show=predicted');
  try {
    return await render('components/structure/CuratedChemistryPanel.tsx', 'CuratedChemistryPanel', {
      view: curatedChemistryView(b),
      record: structureOfRecordView(b.structure_prediction),
      predicted: React.createElement('div', { 'data-testid': 'predicted-stub' }),
    });
  } finally {
    setRenderedRoute('#/');
  }
};

describe('the Chemical Structure tab links the route, the closest characterised cluster, the hint and the curated compounds (CS-5, CS-9, BA-36)', () => {
  it('a predicted structure with a route, an analog hit and two hints: CS-5 beside the route badge, CS-9 beside the line and the hint block, no BA-36', async () => {
    const b = clone(chemistry[TERPENE_S3]);
    const html = await tab(b);
    const ids = links(html);
    assert.strictEqual(ids.filter((id) => id === 'CS-5').length, 1, 'the route rule is linked once');
    assert.strictEqual(ids.filter((id) => id === 'CS-9').length, 2, 'once beside the closest characterised cluster, once beside the hint block');
    assert.ok(!ids.includes('BA-36'), 'a match that is not S1 or S2 has no curated compounds');
    // placed beside the data: the route rule right after the badge, the analog rule inside the analog line, the hint rule in the hint block
    assert.ok(html.indexOf('data-testid="structure-route-badge"') < html.indexOf('rule=CS-5'));
    const analog = html.slice(html.indexOf('data-testid="analog-hit"'), html.indexOf('</p>', html.indexOf('data-testid="analog-hit"')));
    assert.deepStrictEqual(links(analog), ['CS-9']);
    const hint = html.slice(html.indexOf('data-testid="hint-smiles"'));
    assert.ok(links(hint).includes('CS-9'));
  });

  it('a record without a route has no CS-5, one without an analog hit or a hint has no CS-9', async () => {
    const noRoute = clone(chemistry[TERPENE_S3]);
    delete noRoute.structure_prediction.structure_route;
    assert.ok(!links(await tab(noRoute)).includes('CS-5'), 'an older report: nothing is said of a route it does not hold');
    const plain = clone(chemistry[NO_ROUTE_HINTS]);
    const ids = links(await tab(plain));
    assert.deepStrictEqual(ids, ['CS-5'], 'a routed record with neither an analog hit nor a hint links the route rule alone');
  });

  it('a curated structure of record: BA-36 beside the compounds, and no route rule until the predicted pane is open', async () => {
    const b = clone(chemistry[GLIOTOXIN]);
    const html = await tab(b);
    assert.deepStrictEqual(links(html).filter((id) => id === 'BA-36'), ['BA-36']);
    assert.ok(links(html).includes('CJ-1') && links(html).includes('CJ-2'), 'the heading and the switch keep their rules');
    assert.ok(!links(html).includes('CS-5'), 'the predicted chemistry waits behind its switch');
    assert.ok(html.indexOf('data-testid="curated-compound-card"') < html.indexOf('rule=BA-36'), 'the link follows the compounds it governs');
    const predicted = await panelPredicted(b);
    assert.ok(!links(predicted).includes('BA-36'), 'with the predicted pane open no compound is drawn, so the rule is not linked');
  });
});
