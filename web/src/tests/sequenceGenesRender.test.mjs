// T637, T640 and T642, as T823 left them (CoreFinder's labels on a cluster's page of a Gene Prediction sequence: only a gene of a BGC a detector called has one) RENDERED the way `starshipGenesRender.test.mjs` renders its page: the real components through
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
import { syntheticSequence } from './sequenceGenesFixtures.mjs';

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
  not_recorded: edit((r) => delete r.genes_outside_bgcs),
  genome: edit((r) => {
    delete r.genes_outside_bgcs;
    delete r.metadata.input_from_step;
    delete r.metadata.corefinder;
  }),
  shortfall: edit((r) => {
    delete r.genes_outside_bgcs[3].annotation;
  }),
  no_bgc: edit((r) => {
    r.genes_outside_bgcs.push(...r.bgcs[0].genes.map((g) => ({ ...g, scaffold: 'SSB000756.1' })));
    r.bgcs = [];
  }),
  long: syntheticSequence(),
};

describe('The BGC page of a Gene Prediction sequence: CoreFinder\'s labels (T640, T823)', () => {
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

  it('the BGC page\'s tool predictions: a CoreFinder answer is the BGC\'s own prediction, with no scope word and no line about a class kept as evidence (T823; DERIVED)', async () => {
    const bgc = clone(scenarios.real.bgcs[0]);
    bgc.tool_predictions = [
      ...bgc.tool_predictions,
      { tool_name: 'CoreFinder', original_id: 'BGC_001_SSB000756.1', raw_class: 'Terpene', start: bgc.max_start, end: bgc.max_end, score: null, method: 'upstream:bgc-finder@873bd128', metadata: {} },
    ];
    const context = { ...contextOf('real'), report: { ...scenarios.real, taxonomy: [], bgcs: [bgc] } };
    const html = await render('components/inspector/ToolConsensusMatrix.tsx', 'ToolConsensusMatrix', { bgc }, context);
    const t = text(html);
    assert.strictEqual(count(html, 'class-kept-as-evidence'), 0);
    assert.ok(!t.includes('Window of the sequence') && !t.includes('Whole sequence'));
    assert.strictEqual((t.match(/Tool's own span/g) ?? []).length, 0, 'T772b: a tool\'s own span says nothing in every row');
    assert.deepStrictEqual(emptyComponents(html), []);
  });

  it('the BGC page\'s tab shows CoreFinder\'s label under the gene of the BGC, and a genome\'s tab shows none (T640)', async () => {
    const bgc = scenarios.real.bgcs[0];
    const html = await tab('real', bgc);
    assert.match(text(html), /CoreFinder/);
    assert.match(html, /data-testid="gene-corefinder"[^>]*>other</);
    assert.strictEqual(count(html, 'gene-corefinder'), 1);
    assert.doesNotMatch(html, /data-testid="gene-bgc"/, 'a cluster\'s own table has no BGC column');
    const genome = await tab('genome', scenarios.genome.bgcs[0]);
    assert.doesNotMatch(text(genome), /CoreFinder/, 'a genome keeps its table as it was, though the gene carries a label');
  });
});
