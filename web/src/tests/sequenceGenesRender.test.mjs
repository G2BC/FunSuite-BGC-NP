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
  // DERIVED: a sequence of more than 127 CDS read by CoreFinder in windows (T637: the record's scope is `window` and the run lists its windows; the shape is the one the reader accepts)
  windowed: edit((r) => {
    r.metadata.corefinder.scope = 'window';
    r.metadata.corefinder.sequences[0].scope = 'window';
    r.metadata.corefinder.sequences[0].windows = [{ index: 1 }, { index: 2 }, { index: 3 }];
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
    assert.strictEqual((html.match(/sequence scope/g) ?? []).length, 35, 'each with the scope of the run');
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
});
