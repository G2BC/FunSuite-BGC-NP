// T599, T771: the Synteny tab draws a FunBGCs ladder with the MIBiG figure's geometry, a source switch when both references exist, the position basis in the
// caption and the curated gene names on the reference boxes. This test RENDERS the real tab (Vite's `ssrLoadModule`, `react-dom/server`, as `resultStates.test.mjs`
// does) over the real records of Af293 chromosome 6 (`curatedSynteny.records.json`, built by `tests/fixtures/curated_synteny/build_web_records.py` from the
// NC_007199.1 tree re-derived on this branch: BGC_007a gliotoxin with a KnownClusterBlast hit and FunBGCs entries, BGC_003, BGC_007b) and over two derived cases no real
// tree holds: an entry with no GenBank record (gene order only) and a row in T598's draft shape. The FunBGCs rows are read from the dataset itself (the inline
// `context_rows` of a dataset written before T350, which the same reader serves) because a server-side render runs no effect; the fetch is tested on the reader
// (`funbgcsMatchesFromResponse`) with the body the endpoint serves. Only the BgcDataContext is stood in for.
import { after, before, describe, it } from 'node:test';
import assert from 'node:assert';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

import { createServer } from 'vite';
import React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { parseHtml, fullText } from './htmlReader.mjs';
import {
  FUNBGCS_ROWS_FAILED,
  FUNBGCS_ROWS_LOADING,
  FUNBGCS_ROWS_NONE,
  funbgcsMatchesFromResponse,
  funbgcsNotAnnotated,
  funbgcsRowsFailed,
  inlineFunbgcsMatches,
  inlineMibigEntryMatches,
  mibigEntryMatchesFromResponse,
} from '../utils/annotationRecord.ts';

const here = path.dirname(fileURLToPath(import.meta.url));
const webRoot = path.resolve(here, '..', '..');
const records = JSON.parse(fs.readFileSync(path.join(here, 'curatedSynteny.records.json'), 'utf-8')).records;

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

const report = { sample_id: 'NC_007199.1', organism: 'Aspergillus fumigatus Af293', taxonomy: [], bgcs: [], tools_detected: [], metadata: {} };
const contextOf = (servedSampleId = 'NC_007199.1') => ({ report, servedSampleId, availableSamples: [], isLoading: false, setSelectedBgcId: () => {}, loadSampleById: () => {} });

/** The BGC as the dataset holds it: with its BGC-level rows inline (a dataset opened from a file) unless `withRows` is false (then the page asks the server). */
const bgcOf = (name, { withRows = true, mutate } = {}) => {
  const r = records[name];
  const bgc = {
    consolidated_id: r.consolidated_id,
    consensus_class: r.consensus_class,
    genes: r.genes.map((g) => ({ ...g, function: g.function ?? 'other', is_core: g.is_core ?? false })),
    mibig_top_hit: r.mibig_top_hit,
    funbgcs_similar_bgc: r.funbgcs_similar_bgc,
    annotation: { ...structuredClone(r.annotation), ...(withRows ? { context_rows: structuredClone(r.context_rows_response.context_rows) } : {}) },
  };
  if (mutate) mutate(bgc);
  return bgc;
};
const rowsOf = (bgc) => Object.values(bgc.annotation.context_rows);

// The reference the figure compares the cluster with is the address's `ref` (T799): `initialReference` renders the tab at `...?ref=<reference>`.
const renderTab = async (bgc, context = contextOf(), { initialReference, entry, ...props } = {}) => {
  const mod = await load('components/inspector/SyntenyTab.tsx');
  const { setRenderedRoute } = await load('utils/hashRoute.ts');
  const query = [initialReference ? `ref=${initialReference}` : null, entry ? `entry=${entry}` : null].filter(Boolean).join('&');
  setRenderedRoute(`#/s/NC_007199.1/${bgc.consolidated_id}/synteny${query ? `?${query}` : ''}`);
  globalThis.__bgcTestContext = context;
  return renderToStaticMarkup(React.createElement(mod.SyntenyTab, { bgc, ...props }));
};
const find = (node, predicate, found = []) => {
  if (predicate(node)) found.push(node);
  for (const child of node.children ?? []) find(child, predicate, found);
  return found;
};
const byTestId = (root, id) => find(root, (n) => n.attrs?.['data-testid'] === id);
/** A row of the record block (T771): `<div data-row="collinearity">` with the label and the recorded value. */
const rowOf = (root, id) => find(root, (n) => n.attrs?.['data-row'] === id);
const recordOf = (root) => byTestId(root, 'synteny-record')[0];
const polygons = (root) => find(root, (n) => n.tag === 'polygon');
const svgTexts = (root) => find(root, (n) => n.tag === 'text').map((n) => fullText(n).trim());

describe('the real records of Af293 chromosome 6 carry the schema and the collinearity (the card\'s acceptance 1)', () => {
  it('BGC_007a has a KnownClusterBlast hit and a FunBGCs entry, 12 pairs each, |tau| 1.0 for both', () => {
    const bgc = bgcOf('gliotoxin_both_sources');
    const hit = bgc.mibig_top_hit;
    assert.strictEqual(hit.accession, 'BGC0003307.1');
    assert.strictEqual(hit.synteny_genes.length, 12);
    assert.strictEqual(hit.collinearity.kendall_tau_abs, 1);
    assert.strictEqual(hit.collinearity.pairs, 12);
    const view = inlineFunbgcsMatches(bgc);
    assert.strictEqual(view.state, 'matches');
    const first = view.matches[0];
    assert.strictEqual(first.accession, 'FBGC00058');
    assert.strictEqual(first.pairs.state, 'pairs');
    assert.strictEqual(first.pairs.pairs.length, 12);
    assert.strictEqual(first.collinearityState.view.absTau, 1);
    assert.strictEqual(first.positionBasis, 'genbank');
    assert.strictEqual(first.mayName, true);
    assert.strictEqual(first.funbgcexCallIsThisEntry, true);
  });
});

describe('the Synteny tab with a MIBiG hit and a FunBGCs entry (T599)', () => {
  it('shows the MIBiG ladder first, with a switch between the two references and the collinearity of the hit', async () => {
    const html = await renderTab(bgcOf('gliotoxin_both_sources'));
    const root = parseHtml(html);
    const [switcher] = byTestId(root, 'synteny-source-switch');
    assert.ok(switcher, 'a source switch when both references exist');
    const buttons = find(switcher, (n) => n.tag === 'a');
    assert.deepStrictEqual(buttons.map((b) => b.attrs['aria-current']), ['true', undefined]);
    // every option is a real link to the address of the cluster's synteny view with the choice made: the reference the cluster opens on leaves `ref` out
    assert.deepStrictEqual(buttons.map((b) => b.attrs.href), ['#/s/NC_007199.1/BGC_007a_NC_007199.1/synteny', '#/s/NC_007199.1/BGC_007a_NC_007199.1/synteny?ref=funbgcs']);
    assert.match(fullText(buttons[0]), /MIBiG/);
    assert.match(fullText(buttons[1]), /FunBGCs/);
    assert.strictEqual(recordOf(root).attrs['data-source'], 'mibig');
    assert.match(fullText(recordOf(root)), /MIBiG record/);
    assert.doesNotMatch(html, /FunBGCs record/, 'one reference at a time');
    const [collinearity] = rowOf(root, 'collinearity');
    assert.match(fullText(collinearity), /\|τ\| 1\.00 \(the whole reference lies the other way round\) · 1 collinear block of 12 pairs · 0 inversions · 0 BGC genes inside the matched span with no pair · Rule BA-30/);
    assert.strictEqual(find(collinearity, (n) => n.tag === 'dd')[0].attrs.title, 'FunSuite heuristic: curated collinearity', 'the rule that made it is the tooltip');
    assert.strictEqual(polygons(root).filter((p) => p.attrs.fill === '#8b5cf6').length, 12, 'twelve reference genes drawn at their recorded places');
    const [places] = rowOf(root, 'places');
    assert.strictEqual(places.attrs['data-basis'], 'kcb_data');
    assert.match(fullText(places), /positions in the reference cluster's own frame/);
  });

  it('draws the FunBGCs entry with the same geometry once it is chosen (the switch\'s second button pressed): 12 reference genes at the GenBank record\'s places, the entry\'s own gene names', async () => {
    const html = await renderTab(bgcOf('gliotoxin_both_sources'), contextOf(), { initialReference: 'funbgcs' });
    const root = parseHtml(html);
    const [switcher] = byTestId(root, 'synteny-source-switch');
    assert.deepStrictEqual(find(switcher, (n) => n.tag === 'a').map((b) => b.attrs['aria-current']), [undefined, 'true']);
    assert.doesNotMatch(html, /MIBiG record/, 'one reference at a time');
    assert.doesNotMatch(html, /No MIBiG hit is recorded/, 'the MIBiG hit exists: nothing is said of its absence');
    assert.strictEqual(recordOf(root).attrs['data-source'], 'funbgcs');
    assert.match(fullText(recordOf(root)), /FunBGCs record/);
    assert.match(html, /FBGC00058/);
    const chip = byTestId(recordOf(root), 'known-cluster-chip')[0];
    assert.strictEqual(chip.attrs['data-status'], 'curated_match');
    assert.strictEqual(fullText(chip).trim(), 'Curated match');
    assert.match(chip.attrs.title, /Curated match: this entry may name the cluster/, 'the recorded sentence is the tooltip');
    assert.strictEqual(polygons(root).filter((p) => p.attrs.fill === '#8b5cf6').length, 12);
    const [places] = rowOf(root, 'places');
    assert.strictEqual(places.attrs['data-basis'], 'genbank');
    assert.match(fullText(places), /positions in the entry's own GenBank record/);
    assert.doesNotMatch(fullText(recordOf(root)), /KnownClusterBlast/);
    // the record's rows, as recorded: the entry's compound, organism, release, genes matched and FunBGCeX's own score
    assert.match(fullText(rowOf(root, 'compounds')[0]), /gliotoxin/i);
    assert.match(fullText(rowOf(root, 'release')[0]), /FunBGCs 2026-10-02\+654b43f/);
    assert.match(fullText(rowOf(root, 'genes-matched')[0]), /12 of 12 genes of the entry \(100 % one-to-one\)/);
    assert.match(fullText(rowOf(root, 'funbgcex-score')[0]), /FunBGCeX similarity score/);
    const link = find(recordOf(root), (n) => n.tag === 'a')[0];
    assert.match(link.attrs.href, /^http:\/\/staffweb1\.cityu\.edu\.hk\/ymatsuda\/funbgcs\/funbgcs\/FBGC00058\.html$/);
    // the curated gene names are on the figure, in the entry's order of the BGC
    const texts = svgTexts(root);
    const names = records.gliotoxin_both_sources.context_rows_response.context_rows;
    const first = Object.values(names).find((row) => row.qualifiers.funbgcs_accession === 'FBGC00058').qualifiers.pairs;
    for (const pair of first) assert.ok(texts.includes(pair.target_gene ?? pair.target_name ?? pair.target_locus), `the reference gene ${pair.target_locus} is named ${pair.target_gene ?? pair.target_name}`);
    const [collinearity] = rowOf(root, 'collinearity');
    assert.match(fullText(collinearity), /\|τ\| 1\.00/);
  });

  it('draws the FunBGCs ladder alone, and says the MIBiG hit is absent, when the BGC has no hit', async () => {
    const bgc = bgcOf('gliotoxin_both_sources', { mutate: (b) => { b.mibig_top_hit = null; } });
    const html = await renderTab(bgc);
    const root = parseHtml(html);
    assert.strictEqual(byTestId(root, 'synteny-source-switch').length, 0, 'no switch with one reference');
    assert.match(fullText(recordOf(root)), /FunBGCs record/);
    assert.strictEqual(polygons(root).filter((p) => p.attrs.fill === '#8b5cf6').length, 12);
    // T629 (board decision 73): the sentence that explained the figure is gone; the FunBGCs figure and the source line say what is drawn
    assert.strictEqual(byTestId(root, 'synteny-no-hit-note').length, 0, 'no explanatory paragraph under the figure');
  });

  it('says the other entries of the BGC are a choice, the best first (BGC_007a matches 22 entries: three are kept in the record)', async () => {
    const root = parseHtml(await renderTab(bgcOf('gliotoxin_both_sources'), contextOf(), { initialReference: 'funbgcs' }));
    const select = find(root, (n) => n.tag === 'select')[0];
    assert.ok(select, 'an entry chooser when the BGC matches several entries');
    assert.strictEqual(select.attrs.id, 'synteny-funbgcs-entry');
    const label = find(root, (n) => n.tag === 'label' && n.attrs.for === 'synteny-funbgcs-entry');
    assert.strictEqual(label.length, 1, 'the chooser has its label');
    const options = find(select, (n) => n.tag === 'option').map((o) => fullText(o));
    assert.strictEqual(options.length, 3);
    assert.match(options[0], /^FBGC00058 · .+ · 12 of 12 genes$/);
    assert.match(fullText(label[0]), /^FunBGCs entry \(3\)$/, 'the count is in the label, not in a sentence');
    assert.doesNotMatch(fullText(root), /entries matched, best first/);
  });
});

describe('an entry with no GenBank record is a ladder of gene order and says so (the card\'s acceptance 2)', () => {
  /** A real row made order-only the way the producer writes one for FBGC00801 onward: no place, the basis `proteins_csv_order`, the gene's order in the entry. */
  const orderOnly = (bgc) => {
    for (const row of rowsOf(bgc)) {
      const q = row.qualifiers;
      if (q.funbgcs_accession !== 'FBGC00058') continue;
      q.entry_position_basis = 'proteins_csv_order';
      q.pairs = q.pairs.map((p) => ({ ...p, target_start: null, target_end: null, target_strand: null, position_basis: 'proteins_csv_order' }));
    }
  };

  it('draws no reference position, prints the entry\'s gene order and the words "gene order only"', async () => {
    const bgc = bgcOf('gliotoxin_both_sources', { mutate: (b) => { b.mibig_top_hit = null; orderOnly(b); } });
    const html = await renderTab(bgc);
    const root = parseHtml(html);
    const [places] = rowOf(root, 'places');
    assert.strictEqual(places.attrs['data-basis'], 'proteins_csv_order');
    assert.strictEqual(fullText(find(places, (n) => n.tag === 'dd')[0]).trim(), 'gene order only');
    assert.match(find(places, (n) => n.tag === 'dd')[0].attrs.title, /no position: this FunBGCs entry has no GenBank record/, 'what it means is the tooltip');
    assert.strictEqual(byTestId(root, 'synteny-caption').length, 0, 'no paragraph under the figure');
    // a ladder: boxes (rects), no reference lane, no ruler
    assert.strictEqual(polygons(root).filter((p) => p.attrs.fill === '#8b5cf6').length, 0, 'no reference arrow: nothing has a position to draw it at');
    const rects = find(root, (n) => n.tag === 'rect' && n.attrs.fill === '#8b5cf6');
    assert.strictEqual(rects.length, 12);
    const texts = svgTexts(root);
    const pairs = Object.values(records.gliotoxin_both_sources.context_rows_response.context_rows).find((row) => row.qualifiers.funbgcs_accession === 'FBGC00058').qualifiers.pairs;
    for (const pair of pairs) assert.ok(texts.includes(`${pair.target_order}. ${pair.target_gene ?? pair.target_name ?? pair.target_locus}`), `box of ${pair.target_locus} says its place in the entry`);
    assert.strictEqual(find(root, (n) => n.tag === 'g' && n.attrs['aria-hidden'] === 'true').length, 0, 'no ruler: there is no reference position to put a tick at');
    assert.strictEqual(find(root, (n) => n.tag === 'line' && 'stroke-dasharray' in n.attrs).length, 0, 'no connector to a position on a reference lane');
    // the collinearity still reads the order
    assert.match(fullText(rowOf(root, 'collinearity')[0]), /\|τ\| 1\.00/);
    const [chip] = byTestId(root, 'synteny-source-switch');
    assert.strictEqual(chip, undefined);
  });
});

describe('a match the report does not let the tab draw says why (T599)', () => {
  it('draws a two-gene match with no order metric and says the order was not measured', async () => {
    const html = await renderTab(bgcOf('terpene_part_two_genes'));
    const root = parseHtml(html);
    assert.match(fullText(rowOf(root, 'collinearity')[0]), /order not measured: 2 of the 2 pairs have a place in the BGC and a place in the reference; the order metrics need at least 3 · 0 BGC genes inside the matched span with no pair/);
    assert.match(fullText(recordOf(root)), /FunBGCs record/);
    const chip = byTestId(recordOf(root), 'known-cluster-chip')[0];
    assert.strictEqual(chip.attrs['data-status'], 'weak_similarity');
    assert.strictEqual(fullText(chip).trim(), 'Weak similarity');
    assert.match(chip.attrs.title, /Weak similarity: this entry may not name the cluster \(evidence only\)/);
  });

  it('draws nothing from pairs in T598\'s draft shape, and names the shape', async () => {
    const bgc = bgcOf('gliotoxin_both_sources', {
      mutate: (b) => {
        b.mibig_top_hit = null;
        for (const row of rowsOf(b)) {
          row.qualifiers.pairs_schema = 'funsuite-curated-synteny-pair/0-t598-draft';
          row.qualifiers.pairs = row.qualifiers.pairs.map((p) => ({ locus_tag: p.source_locus, reference: p.target_id }));
        }
      },
    });
    const html = await renderTab(bgc);
    const root = parseHtml(html);
    assert.match(fullText(byTestId(root, 'synteny-no-pairs')[0]), /^FBGC00058: pairs recorded in a shape this page does not read \(funsuite-curated-synteny-pair\/0-t598-draft\)\.$/);
    assert.doesNotMatch(html, /No Gene Pairs Recorded|Run BGC Annotate again/, 'one short line, no instruction');
    assert.doesNotMatch(html, /<polygon[^>]*fill="#8b5cf6"/);
    assert.strictEqual(find(root, (n) => n.attrs?.role === 'img').length, 0, 'no figure');
  });

  it('draws no collinearity line for a match whose collinearity the report does not record (T630)', async () => {
    const bgc = bgcOf('gliotoxin_both_sources', { mutate: (b) => { delete b.mibig_top_hit.collinearity; } });
    const html = await renderTab(bgc);
    const root = parseHtml(html);
    // board decision 73: what the record does not hold is not announced; the figure is drawn and says nothing of its order
    assert.strictEqual(rowOf(root, 'collinearity').length, 0);
    assert.doesNotMatch(html, /records no collinearity/);
    assert.strictEqual(recordOf(root).attrs['data-source'], 'mibig');
  });

  it('says nothing of curated references for a locus no reference may name: no "judged N references" and no "recorded no match to an entry of FunBGCs" (T630, the user\'s rule of 2026-11-01)', async () => {
    // the real record of a gliotoxin cluster, DERIVED: no KnownClusterBlast hit, and BGC Annotate's analogue says it judged references and none may name the cluster
    const none = (b) => {
      b.mibig_top_hit = null;
      b.funbgcs_similar_bgc = null;
      b.annotation.mibig_analogue = { status: 'none_eligible', judged: { funbgcs_entry: 22, knownclusterblast: 2, reference_homology: 21 }, judged_below_floor: { funbgcs_entry: 82 }, sources: { funbgcs_entry: true, knownclusterblast: true, reference_homology: true }, method: 'funsuite-heuristic:mibig-analogue' };
    };
    const html = await renderTab(bgcOf('gliotoxin_both_sources', { withRows: false, mutate: none }), contextOf(null));
    const text = fullText(parseHtml(html));
    assert.match(text, /No MIBiG hit is recorded for this locus\./, 'the one line stays');
    assert.doesNotMatch(text, /BGC Annotate judged|none may name it|Curated entries:|recorded no match to an entry of FunBGCs|reference size, matched core gene/);
    assert.strictEqual(byTestId(parseHtml(html), 'mibig-analogue-note').length, 0);
    assert.strictEqual(byTestId(parseHtml(html), 'funbgcs-rows-note').length, 0);
    // the same for a served dataset whose rows hold no FunBGCs match: the rows were fetched and none qualified
    const served = await renderTab(bgcOf('gliotoxin_both_sources', { withRows: true, mutate: (b) => { none(b); b.annotation.context_rows = {}; } }));
    assert.doesNotMatch(fullText(parseHtml(served)), /BGC Annotate judged|Curated entries:|recorded no match to an entry of FunBGCs/);
    // a REAL match stays as data: the record of the reference BGC Annotate names says so in one row, not in a sentence
    const chosen = parseHtml(await renderTab(bgcOf('gliotoxin_both_sources')));
    assert.strictEqual(byTestId(chosen, 'mibig-analogue-note').length, 0);
    assert.match(fullText(rowOf(chosen, 'analogue')[0]), /analogue for this cluster/);
    assert.doesNotMatch(fullText(chosen), /BGC Annotate names|This is similarity of gene content/);
  });

  it('draws FunBGCeX\'s own call as a record of the FunBGCs source, not as a card, where BGC Annotate holds no row for it (T771, the user\'s review of 2026-11-08)', async () => {
    const bgc = bgcOf('gliotoxin_both_sources', { withRows: false, mutate: (b) => { b.mibig_top_hit = null; } });
    const root = parseHtml(await renderTab(bgc, contextOf(null)));
    assert.match(fullText(root), /No MIBiG hit is recorded for this locus\./);
    const record = recordOf(root);
    assert.strictEqual(record.attrs['data-source'], 'funbgcs');
    assert.match(fullText(record), /FunBGCs record/);
    assert.deepStrictEqual(rowOf(root, 'compounds').map((n) => fullText(find(n, (d) => d.tag === 'dd')[0]).trim()), ['gliotoxin']);
    assert.match(fullText(rowOf(root, 'funbgcex-score')[0]), /FunBGCeX similarity score/);
    assert.doesNotMatch(fullText(root), /FunBGCeX Similar BGC|FunBGCeX compares each BGC|not a MIBiG hit/, 'no card, no sentence about what FunBGCeX does');
    assert.strictEqual(find(root, (n) => n.tag === 'svg' && n.attrs?.role === 'img').length, 0, 'no figure: there is no pair');
  });

  it('keeps the one line and the retry of a refusal of the server, the one state of the curated-entries note besides loading (T630)', async () => {
    const mod = await load('components/inspector/SyntenySourceParts.tsx');
    const note = (view) => renderToStaticMarkup(React.createElement(mod.FunbgcsRowsNote, { view, onRetry: () => {} }));
    const refused = note(funbgcsRowsFailed('HTTP 404'));
    assert.match(refused, /data-state="error"/);
    assert.ok(fullText(parseHtml(refused)).includes(`${FUNBGCS_ROWS_FAILED} HTTP 404`));
    assert.match(refused, /role="alert"/);
    assert.match(refused, /Ask the server again/);
    const loading = note({ state: 'loading', note: FUNBGCS_ROWS_LOADING });
    assert.match(loading, /data-state="loading"/);
    for (const silent of [{ state: 'none', note: 'x' }, { state: 'not_served', note: 'x' }, { state: 'not_annotated' }, { state: 'matches', matches: [] }]) assert.strictEqual(note(silent), '', silent.state);
  });

  it('asks the server for the FunBGCs rows of a served dataset, and says so while they are on their way', async () => {
    const bgc = bgcOf('gliotoxin_both_sources', { withRows: false });
    const html = await renderTab(bgc);
    const root = parseHtml(html);
    const [note] = byTestId(root, 'funbgcs-rows-note');
    assert.strictEqual(note.attrs['data-state'], 'loading');
    assert.match(fullText(note), new RegExp(FUNBGCS_ROWS_LOADING.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')));
    assert.strictEqual(byTestId(root, 'synteny-source-switch').length, 0, 'no switch before the second reference is known');
    assert.strictEqual(recordOf(root).attrs['data-source'], 'mibig', 'the MIBiG figure and record are drawn meanwhile');
  });

  it('says nothing of curated entries for a dataset opened from a file, and a cluster with no summary asks for nothing (T630)', async () => {
    const bgc = bgcOf('gliotoxin_both_sources', { withRows: false });
    const fromFile = await renderTab(bgc, contextOf(null));
    assert.strictEqual(byTestId(parseHtml(fromFile), 'funbgcs-rows-note').length, 0, 'a dataset opened from a file draws no sentence about rows it cannot ask for (board decision 73)');
    const noSummary = bgcOf('gliotoxin_both_sources', { withRows: false, mutate: (b) => { b.annotation = null; } });
    const html = await renderTab(noSummary);
    assert.strictEqual(byTestId(parseHtml(html), 'funbgcs-rows-note').length, 0, 'no FunBGCs line for a cluster BGC Annotate did not summarise');
    assert.strictEqual(funbgcsNotAnnotated(noSummary).state, 'not_annotated');
  });
});

describe('the FunBGCs matches from the server\'s answer (T599)', () => {
  const answer = (name) => records[name].context_rows_response;

  it('reads the body of GET /api/results/annotation-context as the same matches the dataset would carry', () => {
    const bgc = bgcOf('gliotoxin_both_sources', { withRows: false });
    const fetched = funbgcsMatchesFromResponse(answer('gliotoxin_both_sources'), 'BGC_007a_NC_007199.1', bgc);
    const inline = inlineFunbgcsMatches(bgcOf('gliotoxin_both_sources'));
    assert.deepStrictEqual(fetched, inline);
    assert.deepStrictEqual(fetched.matches.map((m) => [m.accession, m.rank, m.pairs.pairs.length]), [['FBGC00058', 1, 12], ['FBGC00592', 2, 9], ['FBGC00398', 3, 10]]);
  });

  it('says an eligible entry whose genes keep no order is not collinear: FBGC00592, |tau| 0.17 in 5 blocks (the case the collinearity is for)', () => {
    const bgc = bgcOf('gliotoxin_both_sources');
    const scattered = inlineFunbgcsMatches(bgc).matches.find((m) => m.accession === 'FBGC00592');
    assert.strictEqual(scattered.mayName, true);
    assert.ok(scattered.collinearityState.view.absTau < 0.2 && scattered.collinearityState.view.blocks >= 4);
    assert.strictEqual(scattered.collinearityState.view.summary, '|τ| 0.17 · 5 collinear blocks (2, 2, 1, 3, 1 pairs) · 15 inversions · 2 BGC genes inside the matched span with no pair');
    assert.strictEqual(scattered.collinearityState.view.reversed, true);
    assert.doesNotMatch(scattered.collinearityState.view.summary, /other way round/, 'the sign of a tau near zero is not said as a direction');
  });

  it('refuses an answer for another BGC or that is not the body, with the server\'s words', () => {
    const bgc = bgcOf('gliotoxin_both_sources', { withRows: false });
    assert.strictEqual(funbgcsMatchesFromResponse(answer('gliotoxin_both_sources'), 'BGC_999', bgc).state, 'error');
    assert.match(funbgcsMatchesFromResponse(answer('gliotoxin_both_sources'), 'BGC_999', bgc).note, /is for BGC BGC_007a_NC_007199\.1, not BGC_999/);
    assert.match(funbgcsMatchesFromResponse({ nothing: true }, 'x', bgc).note, /its answer holds no object of evidence rows/);
    assert.strictEqual(funbgcsRowsFailed('HTTP 404').note, `${FUNBGCS_ROWS_FAILED} HTTP 404`);
    assert.strictEqual(funbgcsRowsFailed('').note, FUNBGCS_ROWS_FAILED.replace(/:$/, '.'));
  });

  it('says none for a cluster whose rows hold no FunBGCs entry, and never a row of another feature type', () => {
    const bgc = bgcOf('gliotoxin_both_sources');
    for (const row of rowsOf(bgc)) row.feature_type = 'mibig_hit';
    const view = inlineFunbgcsMatches(bgc);
    assert.deepStrictEqual(view, { state: 'none', note: FUNBGCS_ROWS_NONE });
  });
});

// T615: the MIBiG 5.0rc1 entry as the third reference (the real rows of BGC_007a: the gliotoxin entry BGC0003307, 12 of 12 genes, and BGC0000372)
const entryRows = JSON.parse(fs.readFileSync(path.join(here, 'curatedSynteny.mibigentry.records.json'), 'utf-8')).rows;
const withEntries = (shape = 'current') => bgcOf('gliotoxin_both_sources', {
  mutate: (b) => {
    const rows = structuredClone(entryRows);
    if (shape === 'old') {
      for (const row of Object.values(rows)) {
        const q = row.qualifiers;
        delete q.pairs_schema;
        delete q.collinearity;
        q.pairs = q.pairs.map((p) => ({ locus_tag: p.source_locus, reference: p.target_id, identity: p.identity / 100 }));
      }
    }
    Object.assign(b.annotation.context_rows, rows);
  },
});

describe('the Synteny tab draws a MIBiG 5.0rc1 entry as a third reference (T615)', () => {
  it('reads the entries best first, with the analogue flag, the order basis and the collinearity', () => {
    const view = inlineMibigEntryMatches(withEntries());
    assert.strictEqual(view.state, 'matches');
    const gliotoxin = view.matches.find((m) => m.accession === 'BGC0003307');
    assert.strictEqual(gliotoxin.positionBasis, 'mibig_protein_order');
    assert.strictEqual(gliotoxin.pairs.state, 'pairs');
    assert.strictEqual(gliotoxin.pairs.pairs.length, 12);
    assert.ok(gliotoxin.pairs.pairs.every((p) => p.target_start === null && p.target_order >= 1));
    assert.strictEqual(gliotoxin.collinearityState.view.absTau, 1);
    assert.strictEqual(gliotoxin.mayName, true);
    assert.match(gliotoxin.releaseWords, /5\.0rc1 \(pre-release\)/);
    assert.strictEqual(gliotoxin.isAnalogue, false, 'the analogue of this BGC is the KnownClusterBlast hit');
  });

  it('shows a three-way switch and draws the entry as a ladder of gene order with the entry numbers on the boxes', async () => {
    const html = await renderTab(withEntries(), contextOf(), { initialReference: 'mibig_entry' });
    const root = parseHtml(html);
    const [switcher] = byTestId(root, 'synteny-source-switch');
    const buttons = find(switcher, (n) => n.tag === 'a');
    assert.deepStrictEqual(buttons.map((b) => b.attrs['aria-current']), [undefined, 'true', undefined]);
    assert.match(fullText(recordOf(root)), /MIBiG entry record/);
    assert.doesNotMatch(html, /MIBiG record|FunBGCs record/, 'one reference at a time');
    assert.strictEqual(polygons(root).filter((p) => p.attrs.fill === '#8b5cf6').length, 0, 'no reference gene is drawn at a position: there is none');
    const texts = svgTexts(root);
    assert.ok(texts.some((t) => /^12\. /.test(t)) && texts.some((t) => /^1\. /.test(t)), 'the entry order is on the boxes');
    const [places] = rowOf(root, 'places');
    assert.strictEqual(places.attrs['data-basis'], 'mibig_protein_order');
    assert.strictEqual(fullText(find(places, (n) => n.tag === 'dd')[0]).trim(), 'gene order only');
    assert.match(find(places, (n) => n.tag === 'dd')[0].attrs.title, /the curated MIBiG table holds no gene position/);
    assert.match(fullText(rowOf(root, 'collinearity')[0]), /\|τ\| 1\.00/);
    assert.strictEqual(byTestId(recordOf(root), 'known-cluster-chip')[0].attrs['data-status'], 'curated_match');
    assert.match(html, /href="https:\/\/mibig\.secondarymetabolites\.org\/repository\/BGC0003307"/);
  });

  it('says T480\'s own pair shape is one it does not read, and draws nothing from it', async () => {
    const html = await renderTab(withEntries('old'), contextOf(), { initialReference: 'mibig_entry' });
    const root = parseHtml(html);
    assert.match(fullText(byTestId(root, 'synteny-no-pairs')[0]), /^BGC0003307: pairs recorded in a shape this page does not read \(no schema named\)\.$/);
    assert.strictEqual(find(root, (n) => n.tag === 'svg' && n.attrs?.role === 'img').length, 0);
    assert.strictEqual(rowOf(root, 'collinearity').length, 0, 'no collinearity row for a match with none recorded (T630)');
  });

  it('is not in the switch when the report holds no such row, and the fetched answer reads the same as the inline rows', () => {
    const plain = bgcOf('gliotoxin_both_sources');
    assert.strictEqual(inlineMibigEntryMatches(plain).state, 'none');
    const bgc = withEntries();
    const body = { bgc_id: bgc.consolidated_id, context_rows: bgc.annotation.context_rows };
    assert.deepStrictEqual(mibigEntryMatchesFromResponse(body, bgc.consolidated_id, bgc), inlineMibigEntryMatches(bgc));
    assert.strictEqual(mibigEntryMatchesFromResponse(body, 'BGC_999', bgc).state, 'error');
  });
});
