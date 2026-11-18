// T639 and T640: the sequence's genes on BGC Mining's step page (`SequenceGenesSection`: the whole-sequence track and the table) and on BGC Annotate's (the count line, the
// "All genes" table with CoreFinder's label under each gene), RENDERED the way `outsideGenesRender.test.mjs` renders them: the real components through Vite's `ssrLoadModule`, read as HTML
// for what a person sees; only the BgcDataContext is stood in for. The records are the REAL ones of SSB000756.1 (`sequenceGenes.records.json`); the whole-sequence BGC, the report that
// predates the genes outside the BGCs, the genome and the shortfall are DERIVED from it, and the 400-gene sequence is SYNTHETIC (`sequenceGenes.test.mjs` builds all of them).
import { after, before, describe, it } from 'node:test';
import assert from 'node:assert';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

import { createServer } from 'vite';
import React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { emptyComponents, fullText, parseHtml } from './htmlReader.mjs';
import { syntheticSequence, wholeSequenceReport } from './sequenceGenesFixtures.mjs';
import { OUTSIDE_GENES_NOT_RECORDED } from '../utils/annotationRecord.ts';
import { scenarios as miningScenarios } from './miningScenarios.mjs';
import { clusterRoute } from '../utils/viewRoute.ts';

// the sample the links of this file are built for
const SAMPLE = 'NC_007199.1';

const here = path.dirname(fileURLToPath(import.meta.url));
const webRoot = path.resolve(here, '..', '..');
const REAL = JSON.parse(fs.readFileSync(path.join(here, 'sequenceGenes.records.json'), 'utf-8'));
const clone = (value) => JSON.parse(JSON.stringify(value));
const edit = (fn) => {
  const r = clone(REAL);
  fn(r);
  return r;
};

const scenarios = {
  real: clone(REAL),
  whole: wholeSequenceReport(),
  not_recorded: edit((r) => delete r.genes_outside_bgcs),
  genome: edit((r) => {
    delete r.genes_outside_bgcs;
    delete r.metadata.input_from_step;
    delete r.metadata.corefinder;
  }),
  skipped: edit((r) => {
    r.metadata.corefinder = { status: 'skipped', scope: 'sequence', reason: 'CoreFinder was not run on sequence S: it has 130 CDS, above the 127-CDS cap', sequences: [] };
    for (const g of [...r.genes_outside_bgcs, ...r.bgcs[0].genes]) delete g.annotations.corefinder_function;
  }),
  shortfall: edit((r) => {
    delete r.genes_outside_bgcs[3].annotation;
    delete r.genes_outside_bgcs[4].annotations.corefinder_function;
  }),
  // DERIVED: a sequence of more than 127 CDS read by CoreFinder in windows (T637: the run-level scope stays `sequence`, the run lists its `windows`, has no class of its own and each gene
  // a window labelled has `annotations.corefinder_window`; the field names are the producer's, `models.py` `CorefinderWindow`)
  windowed: edit((r) => {
    const run = r.metadata.corefinder.sequences[0];
    run.raw_class = null;
    run.mapped_class = null;
    run.window_cds_max = 127;
    run.window_rule = 'funsuite-heuristic:corefinder-windows';
    run.window_rule_version = '1';
    run.windows = [1, 2, 3].map((index) => ({ index, input: `SSB000756.1.window${index}.gbk`, first_locus_tag: 'a', last_locus_tag: 'b', start: 1, end: 100, cds_count: 12, raw_class: 'Other', mapped_class: 'Other' }));
    [...r.bgcs[0].genes, ...r.genes_outside_bgcs].forEach((g, i) => {
      g.annotations.corefinder_window = 1 + (i % 3);
    });
  }),
  no_bgc: edit((r) => {
    r.genes_outside_bgcs.push(...r.bgcs[0].genes.map((g) => ({ ...g, scaffold: 'SSB000756.1' })));
    r.bgcs = [];
  }),
  long: syntheticSequence(),
};

describe('BGC Mining and BGC Annotate list every gene of the Gene Prediction sequence (T639, T640)', () => {
  let vite;
  let load;
  const render = async (file, name, props, context) => {
    const mod = await load(file);
    globalThis.__bgcTestContext = context;
    return renderToStaticMarkup(React.createElement(mod[name], props));
  };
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
  const section = (name) => render('components/dashboard/SequenceGenesSection.tsx', 'SequenceGenesSection', { onInspectBgc: () => {} }, contextOf(name));
  const page = (name) => render('pages/BgcAnnotatePage.tsx', 'BgcAnnotatePage', { navigate: () => {} }, contextOf(name));
  const tab = (name, bgc) => render('components/annotation/BgcAnnotationPanel.tsx', 'BgcAnnotationPanel', { bgc, selectedGene: null, onSelectGene: () => {} }, contextOf(name));
  const text = (html) => fullText(parseHtml(html)).replace(/\s+/g, ' ').replace(/ ([:.,;)])/g, '$1').replace(/\( /g, '(');
  /** The opening tag of the button named `label`. */
  const button = (html, label) => (html.match(new RegExp(`<button[^>]*aria-label="${label}"[^>]*>`)) ?? [''])[0];
  const isDisabled = (tag) => /\sdisabled(="")?[\s>]/.test(tag);
  const count = (html, testid) => (html.match(new RegExp(`data-testid="${testid}"`, 'g')) ?? []).length;

  it('Step 1: draws the 35 genes of SSB000756.1 on the track and in the table, the BGC as a band, the two captains and the myb component, a CoreFinder label on all 35', async () => {
    const html = await section('real');
    const t = text(html);
    assert.match(t, /The sequence: 35 genes \(1 in BGCs, 34 outside every BGC\)/);
    assert.match(t, /SSB000756\.1, 62,273 bp/);
    assert.strictEqual(count(html, 'sequence-gene-row'), 35, 'the table lists all 35 genes (one page)');
    assert.strictEqual(count(html, 'sequence-track-gene'), 35, 'the track draws all 35 genes');
    assert.strictEqual(count(html, 'sequence-track-band'), 1);
    assert.strictEqual(count(html, 'sequence-track-mark'), 3);
    assert.strictEqual(count(html, 'sequence-gene-corefinder'), 35, 'a CoreFinder cell on every row');
    assert.strictEqual((html.match(/sequence scope/g) ?? []).length, 0, 'T772b: the scope of the run is the column heading, not repeated in a row');
    assert.match(t, /CoreFinder \(whole sequence\)/);
    assert.strictEqual(count(html, 'sequence-gene-mark'), 3, 'the captains g00010 and g00210 and the myb component');
    for (const word of ['Captain prometheusFam', 'myb component', 'Intact', 'Disrupted', 'f-BGM', 'SSB000756.1_g00090', 'BGC_001_SSB000756.1']) assert.ok(t.includes(word), `the page says ${word}`);
    assert.strictEqual((html.match(/aria-label="Open BGC_001_SSB000756\.1 on its BGC page"/g) ?? []).length, 1, 'the BGC id is a link button to its BGC page');
    assert.strictEqual((html.match(/<td[^>]*>\s*<div class="flex flex-col[^>]*>/g) ?? []).length, 1);
    assert.doesNotMatch(html, /data-testid="sequence-genes-pager"/, 'one page: no pager');
    assert.doesNotMatch(html, /data-testid="sequence-genes-no-bgc"/, 'a detector called BGC_001');
    assert.deepStrictEqual(emptyComponents(html), []);
  });

  it('Step 1: the figure and the table are accessible: a named figure, a focusable scroll region, a captioned table with column scopes, real buttons', async () => {
    const html = await section('real');
    assert.match(html, /<svg role="img" aria-label="SSB000756\.1, 62,273 bp: 35 genes \(1 in BGCs, 34 outside every BGC\)"/);
    assert.match(html, /role="region" aria-label="Track of SSB000756\.1[^"]*" tabindex="0"/);
    assert.match(html, /role="region" aria-label="Genes of the sequence in coordinate order[^"]*" tabindex="0"/);
    assert.match(html, /<caption class="sr-only">/);
    assert.ok(!/<th(?=[\s>])(?![^>]*scope="(?:col|row)")/.test(html), 'every header cell declares its scope');
    assert.ok(button(html, 'Zoom in') !== '' && !isDisabled(button(html, 'Zoom in')), 'zoom in is offered');
    assert.ok(isDisabled(button(html, 'Zoom out')), 'at x1 nothing zooms out');
    assert.ok(isDisabled(button(html, 'Fit the whole sequence')));
    assert.match(html, /<input type="text" aria-label="Search locus tag or BGC id"/);
    assert.ok(!/<button(?![^>]*type="button")/.test(html), 'every button has a type');
    // every text of the figure is at least the 12.33 px floor, in user units of one px
    const sizes = [...html.matchAll(/<text [^>]*font-size="([\d.]+)"/g)].map((m) => Number(m[1]));
    assert.ok(sizes.length > 0 && sizes.every((size) => size >= 12.33), `SVG text sizes ${sizes}`);
    assert.match(html, /viewBox="0 0 980 /, 'unmeasured, the drawing is 980 px wide, one unit a px');
  });

  it('Step 1: a whole-sequence BGC is a dashed band worded as a unit of analysis, with "No BGC detected" as one line (DERIVED)', async () => {
    const html = await section('whole');
    const t = text(html);
    assert.match(t, /The sequence: 35 genes \(35 in the whole-sequence BGC, which no detector called\)/);
    assert.match(t, /No BGC detected: 0 of 35 genes in a detected BGC/);
    assert.match(html, /data-testid="sequence-track-band" data-whole="true"/);
    assert.match(html, /stroke-dasharray="6 4"/);
    assert.ok(t.includes('Whole sequence, no detector called it'));
    assert.strictEqual(count(html, 'sequence-track-gene'), 35);
    assert.strictEqual(count(html, 'sequence-gene-row'), 35);
    assert.doesNotMatch(t, /\bdetected\b.*\btier\b/i);
    assert.deepStrictEqual(emptyComponents(html), []);
  });

  it('Step 1: a sequence with no BGC at all says "No BGC detected" and draws no band (DERIVED)', async () => {
    const html = await section('no_bgc');
    assert.match(text(html), /No BGC detected: 0 of 35 genes in a detected BGC/);
    assert.strictEqual(count(html, 'sequence-track-band'), 0);
    assert.strictEqual(count(html, 'sequence-gene-row'), 35);
    assert.deepStrictEqual(emptyComponents(html), []);
  });

  it('Step 1: says CoreFinder skipped the sequence, with the recorded reason, and gives a gene no label (DERIVED)', async () => {
    const html = await section('skipped');
    assert.match(text(html), /CoreFinder was not run on the sequence: CoreFinder was not run on sequence S: it has 130 CDS, above the 127-CDS cap/);
    assert.strictEqual(count(html, 'sequence-gene-corefinder'), 0, 'no column of empty cells');
  });

  it('Step 1: a report that predates the genes outside the BGCs says so in the existing words and lists no gene (DERIVED)', async () => {
    const html = await section('not_recorded');
    assert.ok(text(html).includes(OUTSIDE_GENES_NOT_RECORDED));
    assert.match(html, /data-testid="sequence-genes-note"/);
    assert.strictEqual(count(html, 'sequence-gene-row'), 0);
    assert.strictEqual(count(html, 'sequence-track-gene'), 0);
    assert.deepStrictEqual(emptyComponents(html), []);
  });

  it('Step 1: draws nothing new for a genome (DERIVED)', async () => {
    assert.strictEqual(await section('genome'), '');
  });

  it('Step 1 and Step 2: the real consolidation of the genome NC_007199.1 draws nothing new on either page', async () => {
    const genome = { ...miningScenarios.full, taxonomy: miningScenarios.full.taxonomy ?? [] };
    const context = { report: genome, availableSamples: [], isLoading: false, servedSampleId: null, setSelectedBgcId: () => {}, loadSampleById: () => {} };
    assert.strictEqual(await render('components/dashboard/SequenceGenesSection.tsx', 'SequenceGenesSection', { onInspectBgc: () => {} }, context), '');
    const html = await render('pages/BgcAnnotatePage.tsx', 'BgcAnnotatePage', { navigate: () => {} }, context);
    assert.doesNotMatch(html, /gene-count|all-genes-table|step-zero-genes|outside-genes/);
  });

  it('Step 1, the BGC page\'s tool predictions: a CoreFinder answer for a window is the window\'s, not the BGC\'s own span, and the recorded reason its class did not name the BGC\'s class is one line (T637, T642; DERIVED)', async () => {
    const reason = 'CoreFinder labelled no gene of this BGC biosynthetic';
    const bgc = clone(scenarios.real.bgcs[0]);
    bgc.tool_predictions = [
      ...bgc.tool_predictions,
      { tool_name: 'CoreFinder', original_id: 'SSB000756.1', raw_class: 'Terpene, Other', start: 1, end: 40_000, score: null, method: 'upstream:bgc-finder@873bd128', metadata: { scope: 'window', sequence_id: 'SSB000756.1', sequence_length: 62_273, class_replaced: false, windows: [1, 2], window_count: 2, class_kept_as_evidence: reason } },
      { tool_name: 'CoreFinder', original_id: 'SSB000756.1', raw_class: 'Terpene', start: 1, end: 62_273, score: null, method: 'upstream:bgc-finder@873bd128', metadata: { scope: 'whole_sequence', sequence_id: 'SSB000756.1', class_replaced: true } },
    ];
    const context = { ...contextOf('real'), report: { ...scenarios.real, taxonomy: [], bgcs: [bgc] } };
    const html = await render('components/inspector/ToolConsensusMatrix.tsx', 'ToolConsensusMatrix', { bgc }, context);
    const t = text(html);
    assert.strictEqual(count(html, 'class-kept-as-evidence'), 1, 'only the entry that records a reason says one');
    assert.ok(t.includes(`Class kept as evidence: ${reason}`));
    assert.ok(t.includes('Window of the sequence'), 'the window is not "Tool\'s own span"');
    assert.ok(t.includes('Whole sequence'));
    assert.strictEqual((t.match(/Tool's own span/g) ?? []).length, 0, 'T772b: a tool\'s own span says nothing in every row; only a window and the whole sequence are worded');
    assert.deepStrictEqual(emptyComponents(html), []);
  });

  it('Step 1: a 400-gene sequence draws all 400 genes on the track and pages the table by 50 (SYNTHETIC)', async () => {
    const html = await section('long');
    const t = text(html);
    assert.match(t, /The sequence: 400 genes \(10 in BGCs, 390 outside every BGC\)/);
    assert.strictEqual(count(html, 'sequence-track-gene'), 400);
    assert.strictEqual(count(html, 'sequence-gene-row'), 50);
    assert.match(t, /Genes 1–50 of 400/);
    assert.match(t, /Page 1 of 8/);
    assert.ok(isDisabled(button(html, 'Previous page of genes')));
    assert.ok(!isDisabled(button(html, 'Next page of genes')));
    assert.strictEqual(count(html, 'sequence-track-mark'), 2);
    assert.deepStrictEqual(emptyComponents(html), []);
  });

  it('Step 2: the count line reads 35 / 35 / 35 and the all-genes table lists the 35 genes, one with BGC_001 and 34 with none, a CoreFinder line on every row', async () => {
    const html = await page('real');
    const t = text(html);
    assert.match(t, /Gene Prediction kept 35 genes; BGC Annotate annotated 35 \(1 in BGCs, 34 outside every BGC\); CoreFinder labelled 35\./);
    assert.doesNotMatch(html, /data-testid="gene-count-shortfall"/);
    const table = html.slice(html.indexOf('data-testid="all-genes-table"'));
    assert.ok(table.length < html.length, 'the all-genes table is on the page');
    const rows = table.split('data-testid="gene-role-row"').slice(1);
    assert.strictEqual(rows.length, 35);
    const bgcCells = rows.map((row) => (row.match(/data-testid="gene-bgc"[^>]*>(.*?)<\/td>/s) ?? [])[1] ?? '');
    assert.strictEqual(bgcCells.filter((cell) => cell.includes('BGC_001_SSB000756.1')).length, 1);
    assert.strictEqual(bgcCells.filter((cell) => cell === '<span>none</span>').length, 34);
    assert.strictEqual(rows.filter((row) => /data-testid="gene-corefinder"[^>]*>(other|biosynthetic-additional)</.test(row)).length, 35, 'T772b: the label alone, its scope is the heading');
    assert.match(t, /CoreFinder \(whole sequence\)/);
    assert.match(t, /All genes \(35\)/);
    assert.match(t, /Outside every BGC \(34\)/);
    assert.match(html, new RegExp(`<a href="${clusterRoute(SAMPLE, 'BGC_001_SSB000756.1', 'bgc-annotate').replace(/[.*+?^${}()|[\]\\]/g, '\\$&')}" aria-label="Open BGC_001_SSB000756\\.1 on its BGC Annotate tab"[^>]*>BGC_001_SSB000756\\.1<\\/a><\\/div><\\/td>`), 'the BGC of a gene is a real link to its BGC Annotate tab (T794)');
    assert.match(html, /Evidence of SSB000756\.1_g00090/, 'a gene of the BGC has its Evidence button');
    assert.match(html, /Evidence of SSB000756\.1_g00010/, 'and so does a gene outside it');
    assert.deepStrictEqual(emptyComponents(html), []);
  });

  it('Step 2: says CoreFinder ran in windows, with their number, and words every gene a window labelled with the scope "window" (DERIVED)', async () => {
    const html = await page('windowed');
    const t = text(html);
    assert.match(t, /CoreFinder ran in 3 windows over the sequence \(every CDS\) and labelled 35 genes/);
    assert.doesNotMatch(t, /read the whole sequence/);
    assert.strictEqual((html.match(/data-testid="gene-corefinder"[^>]*>(other|biosynthetic-additional) \(window\)</g) ?? []).length, 35, 'T772b: a gene a window labelled says window in its cell');
  });

  it('Step 2: a shortfall is one amber line naming the locus tags (DERIVED)', async () => {
    const html = await page('shortfall');
    const t = text(html);
    assert.match(t, /BGC Annotate annotated 34 \(1 in BGCs, 33 outside every BGC\); CoreFinder labelled 34\./);
    assert.strictEqual(count(html, 'gene-count-shortfall'), 2);
    assert.match(t, new RegExp(`BGC Annotate has no summary of 1 gene: ${scenarios.shortfall.genes_outside_bgcs[3].locus_tag}\\.`));
    assert.match(t, new RegExp(`CoreFinder gave no label to 1 gene: ${scenarios.shortfall.genes_outside_bgcs[4].locus_tag}\\.`));
    assert.match(html, /text-amber-900 dark:text-amber-200/, 'a degraded line, not a failure');
  });

  it('Step 2: a genome\'s page is what it was: no count line, no all-genes table (DERIVED)', async () => {
    const html = await page('genome');
    assert.match(html, /data-testid="bgc-annotate-page"/);
    assert.doesNotMatch(html, /gene-count|all-genes-table|step-zero-genes|outside-genes/);
    assert.doesNotMatch(text(html), /CoreFinder:/);
  });

  it('Step 2: a report that predates the genes outside the BGCs keeps its note and lists no all-genes table (DERIVED)', async () => {
    const html = await page('not_recorded');
    assert.ok(text(html).includes(OUTSIDE_GENES_NOT_RECORDED));
    assert.doesNotMatch(html, /all-genes-table/);
    assert.doesNotMatch(html, /data-testid="gene-count"/, 'no count line: only the genes of the BGCs were annotated');
  });

  it('the BGC page\'s tab shows CoreFinder\'s label and scope under the gene of the BGC, and a genome\'s tab shows none (T640)', async () => {
    const bgc = scenarios.real.bgcs[0];
    const html = await tab('real', bgc);
    assert.match(text(html), /CoreFinder \(whole sequence\)/);
    assert.match(html, /data-testid="gene-corefinder"[^>]*>other</);
    assert.strictEqual(count(html, 'gene-corefinder'), 1);
    assert.doesNotMatch(html, /data-testid="gene-bgc"/, 'a cluster\'s own table has no BGC column');
    const genome = await tab('genome', scenarios.genome.bgcs[0]);
    assert.doesNotMatch(text(genome), /CoreFinder/, 'a genome keeps its table as it was, though the gene carries a label');
  });
});
