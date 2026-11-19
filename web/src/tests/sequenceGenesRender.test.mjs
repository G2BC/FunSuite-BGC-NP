// T639 and, since T803, only the sequence's TRACK: the dashboard's `SequenceGenesSection` (the whole-sequence track, with the BGCs as bands and the Starship machinery under the genes, and the link to the
// Starship's `Genes` view) RENDERED the way `starshipGenesRender.test.mjs` renders its page: the real components through Vite's `ssrLoadModule`, read as HTML for what a person sees; only the
// BgcDataContext is stood in for. The table of every gene is the `Genes` view's (that file); this one keeps what the dashboard still draws, and that BGC Annotate's step page and a cluster's tab
// draw no table of the sequence's genes. The records are the REAL ones of SSB000756.1 (`sequenceGenes.records.json`); the whole-sequence BGC, the report that predates the genes outside the BGCs,
// the genome and the shortfall are DERIVED from it, and the 400-gene sequence is SYNTHETIC (`sequenceGenes.test.mjs` builds all of them).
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

describe('The dashboard draws the Gene Prediction sequence as a track and links to the one table of its genes (T639, T803)', () => {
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

  it('draws the 35 genes of SSB000756.1 on the track, the BGC as a band, the two captains and the myb component, and a link to the one table of the genes', async () => {
    const html = await section('real');
    const t = text(html);
    assert.match(t, /The sequence: 35 genes \(1 in BGCs, 34 outside every BGC\)/);
    assert.match(t, /SSB000756\.1, 62,273 bp/);
    assert.strictEqual(count(html, 'sequence-track-gene'), 35, 'the track draws all 35 genes');
    assert.strictEqual(count(html, 'sequence-track-band'), 1);
    assert.strictEqual(count(html, 'sequence-track-mark'), 3);
    assert.strictEqual(count(html, 'sequence-gene-row'), 0, 'T803: the table of the genes is the Genes view\'s, not this section\'s');
    assert.doesNotMatch(html, /<table|data-testid="sequence-genes-pager"|type="text" aria-label="Search locus tag or BGC id"/);
    const link = html.match(/<a href="([^"]*)"[^>]*data-testid="sequence-genes-link"[^>]*>(.*?)<\/a>/s);
    assert.ok(link, 'the section links to the Genes view');
    assert.strictEqual(link[1], `#/s/${SAMPLE}/all/genes`);
    assert.strictEqual(link[2], 'All 35 genes in one table');
    for (const word of ['BGC_001_SSB000756.1']) assert.ok(t.includes(word) || html.includes(word), `the page says ${word}`);
    assert.doesNotMatch(html, /data-testid="sequence-genes-no-bgc"/, 'a detector called BGC_001');
    assert.deepStrictEqual(emptyComponents(html), []);
  });

  it('the figure is accessible: a named figure, a focusable scroll region, every text at the 12.33 px floor, real buttons for the zoom', async () => {
    const html = await section('real');
    assert.match(html, /<svg role="img" aria-label="SSB000756\.1, 62,273 bp: 35 genes \(1 in BGCs, 34 outside every BGC\)"/);
    assert.match(html, /role="region" aria-label="Track of SSB000756\.1[^"]*" tabindex="0"/);
    assert.ok(button(html, 'Zoom in') !== '' && !isDisabled(button(html, 'Zoom in')), 'zoom in is offered');
    assert.ok(isDisabled(button(html, 'Zoom out')), 'at x1 nothing zooms out');
    assert.ok(isDisabled(button(html, 'Fit the whole sequence')));
    assert.ok(!/<button(?![^>]*type="button")/.test(html), 'every button has a type');
    // every text of the figure is at least the 12.33 px floor, in user units of one px
    const sizes = [...html.matchAll(/<text [^>]*font-size="([\d.]+)"/g)].map((m) => Number(m[1]));
    assert.ok(sizes.length > 0 && sizes.every((size) => size >= 12.33), `SVG text sizes ${sizes}`);
    assert.match(html, /viewBox="0 0 980 /, 'unmeasured, the drawing is 980 px wide, one unit a px');
  });

  it('a whole-sequence BGC is a dashed band worded as a unit of analysis, with "No BGC detected" as one line (DERIVED)', async () => {
    const html = await section('whole');
    const t = text(html);
    assert.match(t, /The sequence: 35 genes \(35 in the whole-sequence BGC, which no detector called\)/);
    assert.match(t, /No BGC detected: 0 of 35 genes in a detected BGC/);
    assert.match(html, /data-testid="sequence-track-band" data-whole="true"/);
    assert.match(html, /stroke-dasharray="6 4"/);
    assert.ok(html.includes('Whole sequence, no detector called it'), 'the dashed band says what it is, in the figure (its words are SVG text)');
    assert.strictEqual(count(html, 'sequence-track-gene'), 35);
    assert.doesNotMatch(t, /\bdetected\b.*\btier\b/i);
    assert.deepStrictEqual(emptyComponents(html), []);
  });

  it('a sequence with no BGC at all says "No BGC detected" and draws no band (DERIVED)', async () => {
    const html = await section('no_bgc');
    assert.match(text(html), /No BGC detected: 0 of 35 genes in a detected BGC/);
    assert.strictEqual(count(html, 'sequence-track-band'), 0);
    assert.strictEqual(count(html, 'sequence-track-gene'), 35);
    assert.deepStrictEqual(emptyComponents(html), []);
  });

  it('says CoreFinder skipped the sequence, with the recorded reason (DERIVED), and says nothing of a run that went well', async () => {
    const html = await section('skipped');
    assert.match(text(html), /CoreFinder was not run on the sequence: CoreFinder was not run on sequence S: it has 130 CDS, above the 127-CDS cap/);
    assert.doesNotMatch(text(await section('real')), /CoreFinder/);
  });

  it('a report that predates the genes outside the BGCs says so in the existing words and draws no track (DERIVED)', async () => {
    const html = await section('not_recorded');
    assert.ok(text(html).includes(OUTSIDE_GENES_NOT_RECORDED));
    assert.match(html, /data-testid="sequence-genes-note"/);
    assert.strictEqual(count(html, 'sequence-track-gene'), 0);
    assert.strictEqual(count(html, 'sequence-genes-link'), 0, 'no gene to list: no link to the list');
    assert.deepStrictEqual(emptyComponents(html), []);
  });

  it('draws nothing new for a genome (DERIVED)', async () => {
    assert.strictEqual(await section('genome'), '');
  });

  it('the real consolidation of the genome NC_007199.1 draws nothing new on either page', async () => {
    const genome = { ...miningScenarios.full, taxonomy: miningScenarios.full.taxonomy ?? [] };
    const context = { report: genome, availableSamples: [], isLoading: false, servedSampleId: null, setSelectedBgcId: () => {}, loadSampleById: () => {} };
    assert.strictEqual(await render('components/dashboard/SequenceGenesSection.tsx', 'SequenceGenesSection', { onInspectBgc: () => {} }, context), '');
    const html = await render('pages/BgcAnnotatePage.tsx', 'BgcAnnotatePage', { navigate: () => {} }, context);
    assert.doesNotMatch(html, /gene-count|all-genes-table|step-zero-genes|outside-genes/);
  });

  it('the BGC page\'s tool predictions: a CoreFinder answer for a window is the window\'s, not the BGC\'s own span, and the recorded reason its class did not name the BGC\'s class is one line (T637, T642; DERIVED)', async () => {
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

  it('a 400-gene sequence draws all 400 genes on the track and links to the table of all 400, which pages them (SYNTHETIC)', async () => {
    const html = await section('long');
    const t = text(html);
    assert.match(t, /The sequence: 400 genes \(10 in BGCs, 390 outside every BGC\)/);
    assert.strictEqual(count(html, 'sequence-track-gene'), 400);
    assert.strictEqual(count(html, 'sequence-track-mark'), 2);
    assert.match(t, /All 400 genes in one table/);
    assert.doesNotMatch(html, /Genes 1–50 of 400|Page 1 of 8/, 'no table of its own, so no pager of its own');
    assert.deepStrictEqual(emptyComponents(html), []);
  });

  it('BGC Annotate\'s step page draws no table of the sequence\'s genes, no count line and no switch: they are the Genes view\'s (T803)', async () => {
    for (const name of ['real', 'whole', 'not_recorded', 'genome']) {
      const html = await page(name);
      assert.doesNotMatch(html, /gene-count|all-genes-table|step-zero-genes|outside-genes|gene-role-row/, name);
    }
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
