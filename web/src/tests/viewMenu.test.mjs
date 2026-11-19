import { describe, it, after } from 'node:test';
import assert from 'node:assert';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

import * as menu from '../utils/viewMenu.ts';
import { sampleFacts } from '../utils/sampleViews.ts';
import { stepLabel } from '../utils/steps.ts';
import { CLUSTER_VIEWS, TAB_OF_CLUSTER_VIEW } from '../utils/viewRoute.ts';
import { scenarios } from './miningScenarios.mjs';

// T797: `utils/viewMenu.ts` decides which views a place offers (the rule "a view is offered when" of `docs/redesign/proposal.md` §6.1), the items of the menu in order, and what goes into
// `More` when they do not fit (§6.7). It is checked over real records, cut down, and against hand-written numbers:
//   - the genomes of `miningScenarios.mjs` (real consolidations: nine clusters with gene cluster families, six with none, no cluster at all) and six clusters of Af293 with the structures
//     the tree holds (`structureGallery.records.json`): a genome with compounds, one with none, one with families, one with no cluster;
//   - SSB000756.1, a Starship of Gene Prediction with one cluster an f-BGM call made (`sequenceGenes.records.json`), and the real whole-sequence BGC of SSB000029.1
//     (`wholeSequence.records.json`) as the only BGC of a Starship no detector called a cluster on (DERIVED: the dataset of the first with the BGC of the second);
//   - the widths of the menus the approved mock-ups measured in a real browser (`docs/redesign/mockups/data/view_widths.json`: the item widths in px, the `More` button, the gap), with the
//     counts of items the proposal states for each window (§6.7);
// and against mutants: every rule of a copy of the module is changed, and the battery must notice.

const here = path.dirname(fileURLToPath(import.meta.url));
const src = path.resolve(here, '..');
const read = (...parts) => fs.readFileSync(path.join(src, ...parts), 'utf-8');
const json = (name) => JSON.parse(read('tests', name));
const clone = (value) => JSON.parse(JSON.stringify(value));

const SEQUENCE = json('sequenceGenes.records.json'); // a Starship with one detected cluster, and a Gene Prediction record
const WHOLE_BGC = json('wholeSequence.records.json').whole;
const GALLERY = json('structureGallery.records.json');
const WIDTHS = JSON.parse(fs.readFileSync(path.resolve(src, '..', '..', 'docs', 'redesign', 'mockups', 'data', 'view_widths.json'), 'utf-8'));

const REPORTS = {
  genomeCompounds: { metadata: {}, bgcs: GALLERY.af293 },
  genomeFamilies: scenarios.full, // nine clusters, gene cluster families, no structure
  genomeBare: scenarios.minimal, // six clusters, no structure and no family
  genomeNoCluster: scenarios.zerobgc,
  starshipCluster: { metadata: clone(SEQUENCE.metadata), bgcs: SEQUENCE.bgcs },
  starshipNoCluster: { metadata: clone(SEQUENCE.metadata), bgcs: [WHOLE_BGC] }, // keeps its Gene Prediction record
  starshipNothing: { metadata: { input_from_step: 'gene_prediction' }, bgcs: [WHOLE_BGC] }, // and one that has none
  // DERIVED from the real records above, to ask the rule what no real dataset here shows: a genome that holds a Gene Prediction record, and Starships whose clusters hold compounds or a family
  genomeGenePrediction: { metadata: { gene_prediction: clone(SEQUENCE.metadata.gene_prediction) }, bgcs: GALLERY.af293 },
  starshipCompounds: { metadata: { input_from_step: 'gene_prediction' }, bgcs: GALLERY.af293 },
  starshipFamilies: { metadata: { input_from_step: 'gene_prediction' }, bgcs: scenarios.full.bgcs },
};
const factsOf = (mod) => Object.fromEntries(Object.entries(REPORTS).map(([name, report]) => [name, sampleFacts(report)]));
const FACTS = factsOf(menu);

const STEPS_AFTER_MINING = ['bgc-annotate', 'chemical-structure', 'chemical-classification', 'bioactivity-properties'];

/** What is wrong with a copy of the module (the real one, or a mutant): a list of sentences, empty when nothing is. */
function findings(mod) {
  const found = [];
  const check = (what, actual, expected) => {
    if (JSON.stringify(actual) !== JSON.stringify(expected)) found.push(`${what}: ${JSON.stringify(actual)}, expected ${JSON.stringify(expected)}`);
  };
  const facts = factsOf(mod);
  const views = (cluster, name) => mod.viewMenuItems(cluster, facts[name]).map((item) => item.view);

  // 1. the views of the whole sample, by kind and by what the sample has (§6.1)
  check('a genome with compounds', views(null, 'genomeCompounds'), ['dashboard', 'clusters', 'compounds', ...STEPS_AFTER_MINING]);
  check('a genome with gene cluster families', views(null, 'genomeFamilies'), ['dashboard', 'clusters', 'gcf-network', ...STEPS_AFTER_MINING]);
  check('a genome with no structure shows two whole-sample views, then today\'s pages', views(null, 'genomeBare'), ['dashboard', 'clusters', ...STEPS_AFTER_MINING]);
  check('a genome no detector called a cluster on has the two and no page of the steps', views(null, 'genomeNoCluster'), ['dashboard', 'clusters']);
  check('a Starship shows its three, then the pages of the steps that have a cluster to show', views(null, 'starshipCluster'), ['dashboard', 'genes', 'gene-prediction', 'chemical-structure', 'chemical-classification', 'bioactivity-properties']);
  check('a Starship with no detected cluster shows its three and no more', views(null, 'starshipNoCluster'), ['dashboard', 'genes', 'gene-prediction']);
  check('a Starship with no Gene Prediction record has no such view', views(null, 'starshipNothing'), ['dashboard', 'genes']);
  check('a genome that holds a Gene Prediction record has its view (the dataset decides, not the kind)', views(null, 'genomeGenePrediction'), ['dashboard', 'clusters', 'compounds', 'gene-prediction', ...STEPS_AFTER_MINING]);
  check('a Starship whose clusters hold compounds has no Compounds view: that is a genome\'s', views(null, 'starshipCompounds'), ['dashboard', 'genes', 'chemical-structure', 'chemical-classification', 'bioactivity-properties']);
  check('a Starship whose clusters are in a family has no GCF Network: one sequence is no network', views(null, 'starshipFamilies'), ['dashboard', 'genes', 'chemical-structure', 'chemical-classification', 'bioactivity-properties']);

  // 2. the views of one cluster
  const FIVE = ['bgc-mining', 'bgc-annotate', 'chemical-structure', 'chemical-classification', 'bioactivity-properties'];
  check('a genome\'s cluster: the five steps, the machinery and the synteny', views('BGC_001_x', 'genomeCompounds'), [...FIVE, 'starship-machinery', 'synteny']);
  check('a Starship\'s cluster: the five steps and the synteny, no machinery', views('BGC_001_x', 'starshipCluster'), [...FIVE, 'synteny']);
  check('the cluster\'s views do not depend on what the sample has', [views('BGC_001_x', 'genomeNoCluster'), views('BGC_001_x', 'genomeBare')], [[...FIVE, 'starship-machinery', 'synteny'], [...FIVE, 'starship-machinery', 'synteny']]);

  // 3. the words, the number in its box, the accessible name and the break
  const item = (cluster, name, view) => mod.viewMenuItems(cluster, facts[name]).find((entry) => entry.view === view);
  check('a step carries its number and is named in full', item('c', 'genomeBare', 'chemical-structure'), { view: 'chemical-structure', title: 'Chemical Structure', badge: '3', name: 'Step 3: Chemical Structure', startsGroup: false });
  check('BGC Mining is step 1 of a cluster', item('c', 'genomeBare', 'bgc-mining'), { view: 'bgc-mining', title: 'BGC Mining', badge: '1', name: 'Step 1: BGC Mining', startsGroup: false });
  check('Bioactivity & Properties keeps its ampersand', item('c', 'genomeBare', 'bioactivity-properties').name, 'Step 5: Bioactivity & Properties');
  check('the machinery is no step: no number, the break stands before it', item('c', 'genomeBare', 'starship-machinery'), { view: 'starship-machinery', title: 'Starship Machinery', badge: null, name: 'Starship Machinery', startsGroup: true });
  check('the synteny follows the machinery without a second break', item('c', 'genomeBare', 'synteny'), { view: 'synteny', title: 'MIBiG & FunBGCs Synteny', badge: null, name: 'MIBiG & FunBGCs Synteny', startsGroup: false });
  check('on a Starship\'s cluster the break stands before the synteny', item('c', 'starshipCluster', 'synteny').startsGroup, true);
  check('Gene Prediction is a word, not a step of the five', item(null, 'starshipCluster', 'gene-prediction'), { view: 'gene-prediction', title: 'Gene Prediction', badge: null, name: 'Gene Prediction', startsGroup: false });
  check('the dashboard and the genes are words', [item(null, 'starshipCluster', 'dashboard').badge, item(null, 'starshipCluster', 'genes').title], [null, 'Genes']);
  check('today\'s step pages carry their number, and the break stands before the first', ['bgc-annotate', 'chemical-structure'].map((view) => { const entry = item(null, 'genomeBare', view); return [entry.badge, entry.startsGroup]; }), [['2', true], ['3', false]]);
  check('no break in a menu that has no step pages', mod.viewMenuItems(null, facts.genomeNoCluster).map((entry) => entry.startsGroup), [false, false]);
  check('a Starship\'s three have no break', mod.viewMenuItems(null, facts.starshipNoCluster).map((entry) => entry.startsGroup), [false, false, false]);
  check('the name of the menu', [mod.viewMenuLabel('BGC_003_Redu_c0002', 'genome'), mod.viewMenuLabel(null, 'genome'), mod.viewMenuLabel(null, 'starship')], ['Views of BGC_003_Redu_c0002', 'Views of the whole genome', 'Views of the whole Starship']);
  check('the names of the views', ['dashboard', 'gene-prediction', 'chemical-structure', 'synteny', 'constructor', 'nonsense'].map((view) => mod.viewName(view)), ['Dashboard', stepLabel('gene-prediction'), 'Step 3: Chemical Structure', 'MIBiG & FunBGCs Synteny', 'constructor', 'nonsense']);

  // 4. the current item
  const list = mod.viewMenuItems(null, facts.genomeBare);
  check('the current item is the view of the address', [mod.currentItemIndex(list, 'dashboard'), mod.currentItemIndex(list, 'chemical-structure')], [0, 3]);
  check('no view, or one the place does not offer, is no current item', [mod.currentItemIndex(list, null), mod.currentItemIndex(list, 'genes'), mod.currentItemIndex(list, 'synteny')], [null, null, null]);

  // 5. offered, in one function: every item of the menu is offered, every other view is not (also an unknown one)
  const everyView = ['dashboard', 'clusters', 'genes', 'compounds', 'gcf-network', 'gene-prediction', ...STEPS_AFTER_MINING, ...CLUSTER_VIEWS, 'nonsense', 'constructor', '__proto__'];
  for (const name of Object.keys(REPORTS)) {
    for (const cluster of [null, 'BGC_001_x']) {
      const listed = new Set(mod.viewMenuItems(cluster, facts[name]).map((entry) => entry.view));
      const wrong = everyView.filter((view) => mod.isViewOffered(cluster, view, facts[name]) !== listed.has(view));
      if (wrong.length > 0) found.push(`${name}, ${cluster === null ? 'whole sample' : 'cluster'}: isViewOffered disagrees with the menu on ${wrong.join(', ')}`);
    }
  }
  check('a view of the other scope is not offered', [mod.isViewOffered(null, 'synteny', facts.genomeBare), mod.isViewOffered('c', 'dashboard', facts.genomeBare), mod.isViewOffered('c', 'clusters', facts.genomeBare)], [false, false, false]);
  check('the reason a view is not offered is a sentence, and null when it is', [
    mod.wholeSampleViewProblem('genes', facts.genomeBare),
    mod.wholeSampleViewProblem('clusters', facts.starshipCluster),
    mod.wholeSampleViewProblem('compounds', facts.genomeBare),
    mod.wholeSampleViewProblem('compounds', facts.genomeCompounds),
    mod.clusterViewProblem('starship-machinery', 'starship'),
    mod.clusterViewProblem('starship-machinery', 'genome'),
  ], [
    'which only a Starship has',
    'which only a genome has',
    'which this genome has nothing to show for: no cluster holds a compound',
    null,
    "which a Starship's cluster does not have: the machinery belongs to the element and is on its dashboard",
    null,
  ]);
  check('the whole-sequence BGC is no detected cluster', [mod.detectedClusterCount(facts.starshipCluster), mod.detectedClusterCount(facts.starshipNoCluster), mod.detectedClusterCount(facts.genomeBare)], [1, 0, 6]);

  // 6. the More rule over the widths the mock-ups measured (§6.7): a bar padded 24 px a side from 1100 px and 16 px below, with a classic scrollbar, the count of items the proposal states
  const input = (name, available, current = 0) => ({
    widths: WIDTHS[name].widths,
    // the break stands before the item after the five steps: 13 px (1 px and 6 px of margin each side) and the gap beside it
    breaks: WIDTHS[name].widths.map((_, index) => (name.startsWith('cluster') && index === 5 ? 15 : 0)),
    more: WIDTHS[name].more,
    gap: 2,
    available,
    current,
  });
  // the mock-ups reserve a 17 px classic scrollbar (the proposal's §6.7 numbers are for a window that has one), and the app measures the row it really has
  const SCROLLBAR = 17;
  const barOf = (window) => window - SCROLLBAR - 2 * (window >= 1100 ? 24 : 16);
  const rowOf = (name, window, current = 0) => mod.fitViews(input(name, barOf(window), current)).row.length;
  check('a genome\'s cluster (seven items) at 1280, 1152, 1100, 1024, 768, 390 and 320 px', [1280, 1152, 1100, 1024, 768, 390, 320].map((window) => rowOf('cluster', window)), [7, 6, 5, 5, 4, 2, 1]);
  check('a Starship\'s cluster (six items): all six fit down to 1082 px', [1280, 1152, 1100, 1024, 768, 390, 320].map((window) => rowOf('cluster_starship', window)), [6, 6, 6, 5, 4, 2, 1]);
  check('the menus of the whole sample fit down to 320 px, with no More', [320, 390, 768].map((window) => [rowOf('genome', window), rowOf('starship', window)]), [[2, 3], [2, 3], [2, 3]]);
  // the thresholds the mock-ups' own width rules state, read from their pages: a8 (a genome's cluster, BGC Mining current) and a4 (a Starship's cluster, Chemical Structure current, which
  // the rule never hides): at the width N an item is shown, one pixel narrower it is in More
  const rules = (file) => [...fs.readFileSync(path.resolve(src, '..', '..', 'docs', 'redesign', 'mockups', file), 'utf-8').matchAll(/@media \(width < (\d+)px\) \{ \.v-(\d+) \{ display: none; \}/g)].map((m) => [Number(m[1]), Number(m[2])]);
  const shown = (name, window, current) => new Set(mod.fitViews(input(name, barOf(window), current)).row);
  const slack = (width) => (width >= 1100 ? 0 : 16);
  const a8 = rules('a8-more-menu-open.html');
  if (a8.length !== 6) found.push(`a8 states ${a8.length} width rules, not 6`);
  for (const [width, view] of a8) {
    if (!shown('cluster', width, 0).has(view)) found.push(`a8: item ${view} should be in the row at ${width} px`);
    if (shown('cluster', width - 2 - slack(width), 0).has(view)) found.push(`a8: item ${view} should be in More at ${width - 2 - slack(width)} px`);
  }
  const a4 = rules('a4-starship-chemical-structure.html');
  if (a4.length !== 5) found.push(`a4 states ${a4.length} width rules, not 5`);
  for (const [width, view] of a4) {
    if (!shown('cluster_starship', width, 2).has(view)) found.push(`a4: item ${view} should be in the row at ${width} px`);
    if (shown('cluster_starship', width - 2 - slack(width), 2).has(view)) found.push(`a4: item ${view} should be in More at ${width - 2 - slack(width)} px`);
  }
  const at1100 = mod.fitViews(input('cluster', barOf(1100)));
  check('the items that leave are the last ones, in order', [at1100.row, at1100.more], [[0, 1, 2, 3, 4], [5, 6]]);
  const at320 = mod.fitViews(input('cluster', barOf(320)));
  check('the first item stays at 320 px', [at320.row, at320.more], [[0], [1, 2, 3, 4, 5, 6]]);
  // the current view never leaves: the last view of a cluster, in a window that holds five
  const current = mod.fitViews(input('cluster', barOf(1100), 6));
  check('the current view stays in the row when it would have left', [current.row, current.more], [[0, 1, 2, 3, 6], [4, 5]]);
  const middle = mod.fitViews(input('cluster', barOf(1100), 5));
  check('the current view is in the row among the first ones, the others leave from the end', [middle.row, middle.more], [[0, 1, 2, 3, 5], [4, 6]]);
  check('a window that fits everything has no More, whichever view is current', [0, 3, 6].map((i) => mod.fitViews(input('cluster', barOf(1280), i)).more), [[], [], []]);
  check('the row of a window holding only the current view and More', mod.fitViews(input('cluster', 220, 3)), { row: [3], more: [0, 1, 2, 4, 5, 6] });
  check('no current view: nothing is protected', mod.fitViews({ widths: [100, 100, 100], breaks: [0, 0, 0], more: 50, gap: 0, available: 160, current: null }), { row: [0], more: [1, 2] });
  check('nothing fits, not even More: the row is empty', mod.fitViews({ widths: [100, 100], breaks: [0, 0], more: 50, gap: 0, available: 40, current: null }), { row: [], more: [0, 1] });
  check('a break costs its width only when an item stands before it', [
    mod.rowWidth({ widths: [10, 20, 30], breaks: [0, 5, 0], more: 4, gap: 1, available: 0, current: null }, [1, 2], false),
    mod.rowWidth({ widths: [10, 20, 30], breaks: [0, 5, 0], more: 4, gap: 1, available: 0, current: null }, [0, 1], false),
    mod.rowWidth({ widths: [10, 20, 30], breaks: [0, 5, 0], more: 4, gap: 1, available: 0, current: null }, [0], true),
  ], [51, 36, 15]);
  check('half a pixel is rounding', [mod.fitViews({ widths: [100, 100], breaks: [0, 0], more: 50, gap: 0, available: 199.6, current: null }).more, mod.fitViews({ widths: [100, 100], breaks: [0, 0], more: 50, gap: 0, available: 199.4, current: null }).more], [[], [1]]);

  // a property over random rows, against a reference that tries the rows from the longest: current kept, a partition in order, items leave from the end, the row fits
  let seed = 797;
  const next = () => {
    seed = (seed * 1103515245 + 12345) % 2147483648;
    return seed / 2147483648;
  };
  for (let i = 0; i < 300; i += 1) {
    const count = 1 + Math.floor(next() * 8);
    const widths = Array.from({ length: count }, () => 40 + Math.floor(next() * 160));
    const breaks = Array.from({ length: count }, () => (next() < 0.25 ? 15 : 0));
    const sample = { widths, breaks, more: 30 + Math.floor(next() * 50), gap: Math.floor(next() * 4), available: 60 + Math.floor(next() * 900), current: next() < 0.15 ? null : Math.floor(next() * count) };
    const fit = mod.fitViews(sample);
    const all = widths.map((_, index) => index);
    const everything = mod.rowWidth(sample, all, false) <= sample.available + 0.5;
    const merged = [...fit.row, ...fit.more].sort((a, b) => a - b);
    const ascending = (list) => list.every((value, index) => index === 0 || list[index - 1] < value);
    const note = JSON.stringify(sample);
    if (JSON.stringify(merged) !== JSON.stringify(all) || !ascending(fit.row) || !ascending(fit.more)) found.push(`not an ordered partition: ${note}`);
    if (sample.current !== null && !fit.row.includes(sample.current)) found.push(`the current view left: ${note}`);
    if (everything && fit.more.length > 0) found.push(`something left although everything fits: ${note}`);
    if (!everything && fit.more.length === 0 && !(count === 1 && sample.current === 0)) found.push(`nothing left although it does not fit: ${note}`);
    const fitsNow = mod.rowWidth(sample, fit.row, fit.more.length > 0) <= sample.available + 0.5;
    const aloneOrEmpty = fit.row.length === 0 || (fit.row.length === 1 && fit.row[0] === sample.current);
    if (!fitsNow && !aloneOrEmpty) found.push(`the row does not fit: ${note}`);
    // items leave from the end: an item that left has no later item that stayed, except the current one
    for (const left of fit.more) if (fit.row.some((stayed) => stayed > left && stayed !== sample.current)) found.push(`an item left before a later one: ${note}`);
    // and the most that can stay stays: putting back the first item that left makes the row too wide (unless nothing is in More)
    if (fit.more.length > 0) {
      const back = [...fit.row, fit.more[0]].sort((a, b) => a - b);
      if (mod.rowWidth(sample, back, fit.more.length > 1) <= sample.available + 0.5) found.push(`an item that fits was left in More: ${note}`);
    }
  }

  // 7. the keys of the More list
  const key = (name, extra = {}) => ({ key: name, ...extra });
  const BTN = { on: 'button' };
  const ITEM = (index) => ({ on: 'item', index });
  check('Down on the button of a closed list opens it', mod.moreKeyAction(BTN, false, key('ArrowDown'), 3), { type: 'open' });
  check('Down on the button of an open list goes to its first link', mod.moreKeyAction(BTN, true, key('ArrowDown'), 3), { type: 'focusItem', index: 0 });
  check('Down on a link goes to the next one, and stops at the last', [mod.moreKeyAction(ITEM(0), true, key('ArrowDown'), 3), mod.moreKeyAction(ITEM(2), true, key('ArrowDown'), 3)], [{ type: 'focusItem', index: 1 }, null]);
  check('Up goes to the previous link, and from the first back to the button', [mod.moreKeyAction(ITEM(2), true, key('ArrowUp'), 3), mod.moreKeyAction(ITEM(0), true, key('ArrowUp'), 3)], [{ type: 'focusItem', index: 1 }, { type: 'focusButton' }]);
  check('Home and End jump', [mod.moreKeyAction(ITEM(1), true, key('Home'), 3), mod.moreKeyAction(ITEM(1), true, key('End'), 3)], [{ type: 'focusItem', index: 0 }, { type: 'focusItem', index: 2 }]);
  check('Escape closes an open list and does nothing to a closed one', [mod.moreKeyAction(ITEM(1), true, key('Escape'), 3), mod.moreKeyAction(BTN, true, key('Escape'), 3), mod.moreKeyAction(BTN, false, key('Escape'), 3)], [{ type: 'close' }, { type: 'close' }, null]);
  check('Tab, Enter and Space are the browser\'s', ['Tab', 'Enter', ' '].map((k) => mod.moreKeyAction(ITEM(0), true, key(k), 3)), [null, null, null]);
  check('a modified key or a composition is the browser\'s', [{ ctrlKey: true }, { metaKey: true }, { altKey: true }, { isComposing: true }].map((extra) => mod.moreKeyAction(BTN, false, key('ArrowDown', extra), 3)), [null, null, null, null]);
  check('an empty list does nothing', [mod.moreKeyAction(BTN, false, key('ArrowDown'), 0), mod.moreKeyAction(ITEM(0), true, key('End'), 0)], [null, null]);
  return found;
}

describe('Which views a place offers, in what order, and what goes into More (T797)', () => {
  it('holds every check: the views of each scope and kind, the items, the rule in one function, the More rule over measured widths, its properties and the keys', () => {
    assert.deepStrictEqual(findings(menu), []);
  });

  it('lists the views of a cluster in the order of the old tabs: the ids the old addresses read are the menu\'s', () => {
    const items = menu.viewMenuItems('c', FACTS.genomeBare);
    assert.deepStrictEqual(items.map((item) => TAB_OF_CLUSTER_VIEW[item.view]), ['consensus', 'annotate', 'structure', 'classification', 'bioactivity', 'mobilome', 'synteny']);
  });

  it('titles a view\'s page with the words of its menu item, a step\'s without its number (T798)', () => {
    const wanted = { 'bgc-mining': 'BGC Mining', 'bgc-annotate': 'BGC Annotate', 'chemical-structure': 'Chemical Structure', 'chemical-classification': 'Chemical Classification', 'bioactivity-properties': 'Bioactivity & Properties', 'starship-machinery': 'Starship Machinery', synteny: 'MIBiG & FunBGCs Synteny' };
    for (const view of CLUSTER_VIEWS) assert.strictEqual(menu.viewTitle(view), wanted[view], view);
    // the page's title is its menu item's title: one set of words
    for (const item of menu.viewMenuItems('c', FACTS.genomeBare)) assert.strictEqual(menu.viewTitle(item.view), item.title, `${item.view}: the menu and the page say the same`);
    assert.strictEqual(menu.viewTitle('dashboard'), 'Dashboard');
    assert.strictEqual(menu.viewTitle('no-such-view'), 'no-such-view', 'a view the app does not know is printed as it is');
  });

  it('names the step of every view that is a step, from the catalogue (no step number or title is typed here)', () => {
    const code = read('utils', 'viewMenu.ts').replace(/\/\*[\s\S]*?\*\//g, '').replace(/^\s*\/\/.*$/gm, '');
    assert.doesNotMatch(code, /'Step \d|"Step \d|BGC Mining'|'Chemical Structure'|'BGC Annotate'/, 'the titles come from utils/steps.ts');
    assert.match(code, /pipelineStep\(stepId\)/);
  });

  it('measures the widths of the real elements: the file holds no width of a menu', () => {
    const code = read('utils', 'viewMenu.ts').replace(/\/\*[\s\S]*?\*\//g, '').replace(/^\s*\/\/.*$/gm, '');
    const numbers = [...code.matchAll(/\b(\d+(?:\.\d+)?)\b/g)].map((match) => match[1]);
    // 0, 1 and 2 are indices and counts; 0.5 is the rounding of a half pixel; no other number is in the rule
    assert.deepStrictEqual([...new Set(numbers)].sort(), ['0', '0.5', '1', '2', '5'].filter((n) => numbers.includes(n)).sort(), `unexpected numbers: ${numbers}`);
  });
});

describe('The battery can fail: mutated copies of utils/viewMenu.ts disagree with it (T797)', () => {
  const source = read('utils', 'viewMenu.ts');
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'funsuite-viewmenu-'));
  after(() => fs.rmSync(dir, { recursive: true, force: true }));
  for (const name of fs.readdirSync(path.join(src, 'utils'))) if (name.endsWith('.ts')) fs.copyFileSync(path.join(src, 'utils', name), path.join(dir, name));
  let n = 0;
  const load = async (from, to) => {
    assert.ok(source.includes(from), `mutation anchor missing: ${from} (utils/viewMenu.ts no longer has this shape)`);
    const file = path.join(dir, `mutant-${n++}.ts`);
    fs.writeFileSync(file, source.replace(from, to));
    return import(pathToFileURL(file).href);
  };
  const MUTANTS = [
    ['a Starship has the genome\'s clusters', "case 'clusters':\n      return only('genome');", "case 'clusters':\n      return null;"],
    ['a genome has the Starship\'s genes', "case 'genes':\n      return only('starship');", "case 'genes':\n      return null;"],
    ['a genome offers compounds that no cluster holds', "(facts.hasCompounds ? null :", '(true ? null :'],
    ['a Starship offers compounds', "case 'compounds':\n      return only('genome') ??", "case 'compounds':\n      return"],
    ['a genome offers a network of no family', "(facts.hasGcfNetwork ? null :", '(true ? null :'],
    ['a Starship offers the network', "case 'gcf-network':\n      return only('genome') ??", "case 'gcf-network':\n      return"],
    ['Gene Prediction is always offered', "return facts.hasGenePrediction ? null :", 'return null ||'],
    ['Gene Prediction is a Starship\'s alone', "return facts.hasGenePrediction ? null :", "return facts.hasGenePrediction && kind === 'starship' ? null :"],
    ['a Starship lists BGC Annotate beside its genes', "if (kind === 'starship') return 'which a Starship lists as its Genes';", ''],
    ['the whole-sequence BGC is a detected cluster', 'facts.clusterIds.filter((id) => !facts.wholeSequenceIds.includes(id)).length', 'facts.clusterIds.length'],
    ['a step page is offered with no cluster', "      return detectedClusterCount(facts) > 0 ? null : `which has nothing to show for a ${kindWord(kind)} in which no detector called a cluster`;", '      return null;'],
    ['BGC Annotate\'s page is offered with no cluster', "return detectedClusterCount(facts) > 0 ? null : 'which has nothing to show for a genome in which no detector called a cluster';", 'return null;'],
    ['the machinery is a view of a Starship\'s cluster', "if (view === 'starship-machinery' && kind === 'starship') return", "if (false) return"],
    ['the machinery is not a view of a genome\'s cluster', "if (view === 'starship-machinery' && kind === 'starship') return", "if (view === 'starship-machinery') return"],
    ['the dashboard is not always offered', "    case 'dashboard':\n      return null;", "    case 'dashboard':\n      return facts.clusterIds.length > 0 ? null : 'x';"],
    ['today\'s pages come before the design\'s', "return [...design, ...INTERIM_STEP_PAGES]", "return [...INTERIM_STEP_PAGES, ...design]"],
    ['the dashboard is not first', "['dashboard', 'clusters', 'genes', 'compounds', 'gcf-network', 'gene-prediction']", "['clusters', 'dashboard', 'genes', 'compounds', 'gcf-network', 'gene-prediction']"],
    ['the genes come after Gene Prediction', "['dashboard', 'clusters', 'genes', 'compounds', 'gcf-network', 'gene-prediction']", "['dashboard', 'clusters', 'gene-prediction', 'compounds', 'gcf-network', 'genes']"],
    ['a step has no number', "return { view, title: step.title, badge: String(step.order), name: stepLabel(step.id), startsGroup };", "return { view, title: step.title, badge: null, name: stepLabel(step.id), startsGroup };"],
    ['a step is named by its title alone', "name: stepLabel(step.id), startsGroup };", "name: step.title, startsGroup };"],
    ['Gene Prediction carries a number', "if (step !== null && step.order >= 1)", "if (step !== null)"],
    ['the break stands before every item that is no step', 'const startsGroup = !isStep && !seenAfterSteps;', 'const startsGroup = !isStep;'],
    ['no break between the steps and the views after them', 'const startsGroup = !isStep && !seenAfterSteps;', 'const startsGroup = false;'],
    ['the break stands before today\'s pages one by one', 'const startsGroup = interim && !seenInterim;', 'const startsGroup = interim;'],
    ['the menu is named by the sample', 'cluster !== null ? `Views of ${cluster}`', 'cluster !== null ? `Views of the sample`'],
    ['the current item is the first', 'const at = items.findIndex((item) => item.view === view);', 'const at = 0;'],
    ['the current item is never none', 'return at < 0 ? null : at;', 'return Math.max(at, 0);'],
    ['an unknown view is a name of the prototype', 'return own(PLAIN_VIEW_NAMES, view) ? PLAIN_VIEW_NAMES[view] : view;', 'return PLAIN_VIEW_NAMES[view] ?? view;'],
    ['the whole-sample views are offered to a cluster', "if (cluster === null) return (viewsOfWholeSample(facts) as string[]).includes(view);", "if (cluster === null || !(CLUSTER_VIEWS as readonly string[]).includes(view)) return (viewsOfWholeSample(facts) as string[]).includes(view);"],
    ['everything that fits is still moved', 'if (rowWidth(input, everything, false) <= input.available + FIT_TOLERANCE) return { row: everything, more: [] };', 'if (rowWidth(input, everything, false) < 0) return { row: everything, more: [] };'],
    ['the current view may leave', 'if (kept[at] !== input.current) {', 'if (true) {'],
    ['the items leave from the start', 'for (let at = kept.length - 1; at >= 0; at -= 1) {', 'for (let at = 0; at < kept.length; at += 1) {'],
    ['the More button has no width', 'if (withMore) total += input.more;', ''],
    ['the gap is forgotten', 'return total + Math.max(0, elements - 1) * input.gap;', 'return total;'],
    ['the More button has no gap before it', 'const elements = count + (withMore ? 1 : 0);', 'const elements = count;'],
    ['a break always costs its width', 'total += input.widths[index] + (count > 0 ? input.breaks[index] : 0);', 'total += input.widths[index] + input.breaks[index];'],
    ['a break costs nothing', 'total += input.widths[index] + (count > 0 ? input.breaks[index] : 0);', 'total += input.widths[index];'],
    ['the tolerance is three pixels', 'const FIT_TOLERANCE = 0.5;', 'const FIT_TOLERANCE = 3;'],
    ['there is no tolerance', 'const FIT_TOLERANCE = 0.5;', 'const FIT_TOLERANCE = 0;'],
    ['the loop stops one item early', 'while (rowWidth(input, kept, true) > input.available + FIT_TOLERANCE) {', 'while (rowWidth(input, kept, true) > input.available + FIT_TOLERANCE + 1000) {'],
    ['the moved items are in reverse order', 'moved.unshift(kept[leaving]);', 'moved.push(kept[leaving]);'],
    ['Down on the button opens even an open list', "return open ? { type: 'focusItem', index: 0 } : { type: 'open' };", "return { type: 'open' };"],
    ['Escape closes a closed list', "if (key === 'Escape') return open ? { type: 'close' } : null;", "if (key === 'Escape') return { type: 'close' };"],
    ['Up from the first link wraps', "return focus.index > 0 ? { type: 'focusItem', index: focus.index - 1 } : { type: 'focusButton' };", "return { type: 'focusItem', index: focus.index > 0 ? focus.index - 1 : last };"],
    ['Down from the last link wraps', "if (key === 'ArrowDown') return focus.index < last ? { type: 'focusItem', index: focus.index + 1 } : null;", "if (key === 'ArrowDown') return { type: 'focusItem', index: focus.index < last ? focus.index + 1 : 0 };"],
    ['End goes to the first', "if (key === 'End') return count > 0 ? { type: 'focusItem', index: last } : null;", "if (key === 'End') return count > 0 ? { type: 'focusItem', index: 0 } : null;"],
    ['a modified key is taken', 'if (event.ctrlKey === true || event.metaKey === true || event.altKey === true) return null;', ''],
    ['a composition is taken', 'if (event.isComposing === true) return null;', ''],
  ];
  for (const [name, from, to] of MUTANTS) {
    it(`notices: ${name}`, async () => {
      const mod = await load(from, to);
      let found;
      try {
        found = findings(mod);
      } catch (error) {
        found = [`the checks stopped: ${error.message}`];
      }
      assert.ok(found.length > 0, `the mutant "${name}" passed every check`);
    });
  }
});
