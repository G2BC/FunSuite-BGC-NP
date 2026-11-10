// T614: BGC Annotate's step page lists the genes no BGC lists (`OutsideGenesSection`) and draws no empty component. The records are REAL: `outsideGenes.records.json`
// is the dataset the server serves (`load_merged_dataset`, the server's own merge) for a copy of the Gene Prediction sample SSB000082.1 (17 CDS) in which a BGC
// Mining call covered its first five genes (a synthetic f-BGM call written into a scratch copy, so that twelve genes lie in no BGC), after a real
// `funsuite consolidate --from-gene-prediction` (CoreFinder over the whole sequence, a real run) and a real `funsuite bgc-annotate` with every default annotator (served
// from the cache), cut to the BGC and the first three genes outside it. Three scenarios are DERIVED from it by editing the record, as `annotateStates.test.mjs` does:
// `not_recorded` (the BGC Mining report predates the record: no `genes_outside_bgcs`), `none` (`[]`) and `skipped` (CoreFinder skipped the sequence, with a reason).
// Like `resultStates.test.mjs` it renders the real components through Vite's `ssrLoadModule` and reads the HTML for what a person would see.
import { after, before, describe, it } from 'node:test';
import assert from 'node:assert';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

import { createServer } from 'vite';
import React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { emptyComponents, fullText, parseHtml } from './htmlReader.mjs';
import { OUTSIDE_GENES_NOT_RECORDED } from '../utils/annotationRecord.ts';

const here = path.dirname(fileURLToPath(import.meta.url));
const webRoot = path.resolve(here, '..', '..');
const REAL = JSON.parse(fs.readFileSync(path.join(here, 'outsideGenes.records.json'), 'utf-8'));
const clone = (value) => JSON.parse(JSON.stringify(value));

const scenarios = {
  genes: clone(REAL),
  not_recorded: (() => {
    const s = clone(REAL);
    delete s.genes_outside_bgcs;
    return s;
  })(),
  none: (() => {
    const s = clone(REAL);
    s.genes_outside_bgcs = [];
    return s;
  })(),
  skipped: (() => {
    const s = clone(REAL);
    s.metadata.corefinder = { status: 'skipped', scope: 'sequence', reason: 'CoreFinder was not run on sequence S: it has 130 CDS, above the 127-CDS cap', sequences: [] };
    return s;
  })(),
  genome: (() => {
    const s = clone(REAL);
    delete s.genes_outside_bgcs;
    delete s.metadata.input_from_step;
    delete s.metadata.corefinder;
    return s;
  })(),
};

describe('BGC Annotate\'s step page lists the genes no BGC lists, in the record\'s words, and draws no empty component (T614)', () => {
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
    servedSampleId: 'SSB000082.1',
    setSelectedBgcId: () => {},
    loadSampleById: () => {},
  });
  const page = (name) => render('pages/BgcAnnotatePage.tsx', 'BgcAnnotatePage', { navigate: () => {} }, contextOf(name));
  const text = (html) => fullText(parseHtml(html)).replace(/\s+/g, ' ').replace(/ ([:.,;)])/g, '$1').replace(/\( /g, '(');

  it('lists the real genes outside every BGC with their role, level and CoreFinder\'s label in the all-genes table, and says what CoreFinder did', async () => {
    const html = await page('genes');
    const t = text(html);
    assert.match(html, /data-testid="step-zero-genes-section"/);
    // T640: the genes of the BGC and the genes outside it are one table in coordinate order, with the switch to the outside genes alone; the outside table keeps its subject (OUTSIDE_GENES_SUBJECT)
    assert.match(html, /data-testid="all-genes-table"/);
    assert.match(t, /All genes \(8\)/);
    assert.match(t, /Outside every BGC \(3\)/);
    const table = html.slice(html.indexOf('data-testid="all-genes-table"'));
    assert.strictEqual((table.match(/data-testid="gene-role-row"/g) ?? []).length, 8, 'the five genes of the BGC and the three outside it');
    for (const gene of REAL.genes_outside_bgcs) assert.ok(table.includes(gene.locus_tag), `${gene.locus_tag} is listed`);
    // T772b: the label is the cell, the scope of the run is the column heading, said once
    assert.match(t, /CoreFinder \(whole sequence\)/);
    assert.doesNotMatch(t, /sequence scope/);
    assert.match(t, /CoreFinder read the whole sequence \(every CDS\) and labelled 17 genes \(5 in BGCs, 12 outside every BGC\); its product class of the sequence: Alkaloid\./);
    assert.match(t, /All genes/);
    assert.match(html, /Evidence of SSB000082\.1_g00060/, 'a gene with a summary has its Evidence button');
    assert.deepStrictEqual(emptyComponents(html), []);
  });

  it('says "not recorded" for a Gene Prediction dataset whose BGC Mining report predates the record, and draws no table', async () => {
    const html = await page('not_recorded');
    assert.ok(text(html).includes(OUTSIDE_GENES_NOT_RECORDED));
    assert.match(html, /data-testid="outside-genes-note"/);
    assert.doesNotMatch(html, /data-testid="outside-genes-table"/);
    assert.deepStrictEqual(emptyComponents(html), []);
  });

  it('lists the genes of the BGC alone, with CoreFinder\'s words, when none lies outside', async () => {
    const html = await page('none');
    const t = text(html);
    assert.match(html, /data-testid="all-genes-table"/);
    assert.doesNotMatch(html, /data-testid="step-zero-genes-switch"/, 'one list of genes: nothing to switch to');
    assert.match(t, /CoreFinder read the whole sequence/);
    assert.doesNotMatch(html, /data-testid="outside-genes-table"/);
    assert.deepStrictEqual(emptyComponents(html), []);
  });

  it('prints the recorded reason when CoreFinder skipped the sequence, never a label', async () => {
    const html = await page('skipped');
    const t = text(html);
    assert.match(t, /CoreFinder was not run on the sequence: CoreFinder was not run on sequence S: it has 130 CDS, above the 127-CDS cap/);
    assert.doesNotMatch(t, /CoreFinder read the whole sequence/);
    assert.deepStrictEqual(emptyComponents(html), []);
  });

  it('draws nothing for a dataset whose input did not come from Gene Prediction', async () => {
    const html = await page('genome');
    assert.doesNotMatch(html, /outside-genes/);
    assert.doesNotMatch(text(html), /Genes outside every BGC/);
    assert.match(html, /data-testid="bgc-annotate-page"/, 'the page is what it was');
  });
});
