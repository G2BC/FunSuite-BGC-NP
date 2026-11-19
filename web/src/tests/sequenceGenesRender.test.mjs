// T637, T640 and T642 (CoreFinder's windows and labels on a cluster's page of a Gene Prediction sequence) RENDERED the way `starshipGenesRender.test.mjs` renders its page: the real components through
// Vite's `ssrLoadModule`, read as HTML for what a person sees; only the BgcDataContext is stood in for. Until T808 this file also rendered the dashboard's whole-sequence track and BGC Annotate's step page
// of the sequence; both are retired (the Starship's element map and `Genes` view replace them). The records are the REAL ones of SSB000756.1 (`sequenceGenes.records.json`) and a genome's; the
// variants are DERIVED from them (`sequenceGenes.test.mjs` builds all of them).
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

describe('The BGC page of a Gene Prediction sequence: CoreFinder\'s windows and labels (T637, T640, T642)', () => {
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
  const tab = (name, bgc) => render('components/annotation/BgcAnnotationPanel.tsx', 'BgcAnnotationPanel', { bgc, selectedGene: null, onSelectGene: () => {} }, contextOf(name));
  const text = (html) => fullText(parseHtml(html)).replace(/\s+/g, ' ').replace(/ ([:.,;)])/g, '$1').replace(/\( /g, '(');
  const count = (html, testid) => (html.match(new RegExp(`data-testid="${testid}"`, 'g')) ?? []).length;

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
