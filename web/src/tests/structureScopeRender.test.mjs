// T454 (board decision 56 Q9.2): a structure without tailoring is labelled a "core scaffold" wherever the structure, its classes or its properties are shown, and a record with
// no scope (a report written before T454) draws nothing of the kind. This test RENDERS the real components (Vite's `ssrLoadModule`, `react-dom/server`, as
// `resultStates.test.mjs` does) over the real BGC_008 of Af293 chromosome 6 in `structureScope.records.json` (see `structureScope.test.mjs`): `scoped` is the record as a run
// since T454 writes it, `older` the report on disk before. Data first (decision 73): the chip is the label and its tooltip the sentence, no paragraph. Only the BgcDataContext
// is stood in for.
import { after, before, describe, it } from 'node:test';
import assert from 'node:assert';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

import { createServer } from 'vite';
import React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { emptyComponents, fullText, parseHtml } from './htmlReader.mjs';

const here = path.dirname(fileURLToPath(import.meta.url));
const webRoot = path.resolve(here, '..', '..');
const records = JSON.parse(fs.readFileSync(path.join(here, 'structureScope.records.json'), 'utf-8'));
const clone = (value) => JSON.parse(JSON.stringify(value));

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
  globalThis.__bgcTestContext = { report: { sample_id: 'NC_007199.1', organism: 'Aspergillus fumigatus Af293', taxonomy: [], bgcs: [], tools_detected: [] }, availableSamples: [], isLoading: false, setSelectedBgcId: () => {}, loadSampleById: () => {} };
  return renderToStaticMarkup(React.createElement(mod[name], props));
};
const chips = (html) => {
  const found = [];
  const walk = (node) => {
    if (node.attrs?.['data-testid'] === 'structure-scope-chip') found.push(node);
    (node.children ?? []).forEach(walk);
  };
  walk(parseHtml(html));
  return found;
};

const VIEWER = 'components/structure/ChemicalStructureViewer.tsx';
const CLASSES = 'components/classification/CompoundClassesTable.tsx';
const PROPERTIES = 'components/bioactivity/CompoundPropertiesTable.tsx';
const DEEPPK = 'components/bioactivity/DeepPkProfileCard.tsx';
// the views the tab hands its tables (T770): the one reader of each record
const classesView = async (record) => (await load('utils/curatedClassification.ts')).classificationTableView(record);
const profileView = async (record) => (await load('utils/curatedProfile.ts')).profileTableView(record);
const GALLERY = 'components/discovery/MoleculeGallery.tsx';
const SCAFFOLD = 'no tailoring reaction is modelled, so it is not the final metabolite';

describe('the Core scaffold chip sits on the structure, its classes and its properties (T454)', () => {
  const { scoped } = records;

  it('the structure card says Core scaffold beside the route, with the sentence as its tooltip and its screen-reader text', async () => {
    const html = await render(VIEWER, 'ChemicalStructureViewer', { prediction: scoped.structure_prediction, bgcId: scoped.consolidated_id });
    const [chip, ...rest] = chips(html);
    assert.ok(chip && rest.length === 0, 'one chip');
    assert.strictEqual(chip.attrs.title, `This structure is the predicted core scaffold: ${SCAFFOLD}.`);
    assert.strictEqual(fullText(chip), 'Core scaffold', 'the chip is its label');
    assert.match(html, /<span class="sr-only">: This structure is the predicted core scaffold: no tailoring reaction is modelled/, 'the sentence is also read by a screen reader');
    assert.match(html, /data-testid="structure-route-badge"/);
    assert.deepStrictEqual(emptyComponents(html), []);
  });

  it('the classes table says it is the classes of the core scaffold', async () => {
    const html = await render(CLASSES, 'CompoundClassesTable', { view: await classesView(scoped.chemical_classification) });
    const [chip] = chips(html);
    assert.ok(chip, 'a chip on the classes table');
    assert.strictEqual(chip.attrs.title, `These classes are of the predicted core scaffold: ${SCAFFOLD}.`);
    assert.match(html, /Cyclic peptides/, 'the class itself is unchanged');
    assert.deepStrictEqual(emptyComponents(html), []);
  });

  it('the properties table says they are the properties of the core scaffold, and the values are unchanged', async () => {
    const view = await profileView(scoped.bioactivity_properties);
    const properties = await render(PROPERTIES, 'CompoundPropertiesTable', { view, bgcId: scoped.consolidated_id });
    const [chip] = chips(properties);
    assert.ok(chip);
    assert.strictEqual(chip.attrs.title, `These properties are of the predicted core scaffold: ${SCAFFOLD}.`);
    assert.match(properties, /399\.45/);
    assert.match(properties, /QED/);
    assert.deepStrictEqual(emptyComponents(properties), []);
    if (view.deeppk) {
      const deeppk = await render(DEEPPK, 'DeepPkProfileCard', { view });
      assert.strictEqual(chips(deeppk).length, 1, 'the Deep-PK predictions are of the same scaffold');
    }
  });

  it('the molecule gallery says it once, for the structures it holds', async () => {
    const html = await render(GALLERY, 'MoleculeGallery', { bgcs: [scoped, { ...clone(scoped), consolidated_id: 'BGC_X' }], onInspectBgc: () => {} });
    const found = chips(html);
    assert.strictEqual(found.length, 1, 'one chip for one scope, not one for each card');
    assert.strictEqual(found[0].attrs.title, `These structures are the predicted core scaffold: ${SCAFFOLD}.`);
    assert.deepStrictEqual(emptyComponents(html), []);
  });
});

describe('a report written before T454 draws no chip and no sentence about its absence (T454, decision 73)', () => {
  const { older } = records;

  it('none of the cards says anything, and what they showed before is unchanged', async () => {
    for (const [file, name, props] of [
      [VIEWER, 'ChemicalStructureViewer', { prediction: older.structure_prediction, bgcId: older.consolidated_id }],
      [CLASSES, 'CompoundClassesTable', { view: await classesView(older.chemical_classification) }],
      [PROPERTIES, 'CompoundPropertiesTable', { view: await profileView(older.bioactivity_properties), bgcId: older.consolidated_id }],
      [DEEPPK, 'DeepPkProfileCard', { view: await profileView(older.bioactivity_properties) }],
      [GALLERY, 'MoleculeGallery', { bgcs: [older], onInspectBgc: () => {} }],
    ]) {
      const html = await render(file, name, props);
      assert.strictEqual(chips(html).length, 0, name);
      assert.doesNotMatch(html, /core scaffold|Core scaffold|structure-scope|[^a-z]scope[^=]/i, name);
      assert.deepStrictEqual(emptyComponents(html), [], name);
    }
  });

  it('a cluster without a SMILES (no scope) draws no chip either', async () => {
    const noStructure = clone(records.scoped);
    noStructure.structure_prediction.predicted_structure_smiles = null;
    noStructure.structure_prediction.structure_scope = null;
    noStructure.chemical_classification.structure_scope = null;
    assert.strictEqual(chips(await render(VIEWER, 'ChemicalStructureViewer', { prediction: noStructure.structure_prediction, bgcId: 'BGC_X' })).length, 0);
  });
});

describe('the chip carries no state that colour alone shows, and survives both themes (T454)', () => {
  it('the chip has an outline pair, text pair and is not interactive', async () => {
    const html = await render(VIEWER, 'ChemicalStructureViewer', { prediction: records.scoped.structure_prediction, bgcId: 'BGC_008' });
    const [chip] = chips(html);
    const classes = chip.attrs.class.split(/\s+/);
    for (const needed of ['border-slate-500', 'dark:border-slate-400', 'text-slate-800', 'dark:text-slate-200', 'text-caption', 'whitespace-nowrap']) assert.ok(classes.includes(needed), needed);
    assert.strictEqual(chip.tag, 'span');
    assert.strictEqual(chip.attrs.tabindex, undefined, 'not a tab stop: it operates nothing');
  });
});
