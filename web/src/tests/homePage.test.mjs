// T630 (board decision 73): the home page is six step cards of one size and a list of runs of whole one-line rows. The page is rendered through Vite's own pipeline (the declared dev dependency, as `resultStates.test.mjs`
// does) over six REAL sample names and organisms of the user's host (the screenshot that asked for it: six datasets), and its source is read for the classes that
// make the layout hold. The fit to one screen that T630 measured (`scrollHeight <= innerHeight` at 1440 x 900 and 1920 x 1080, with 1 and 6 runs) is not a requirement any more (the user's answer of
// 2026-11-10): with the box that opens a results folder the document is 1,055 px high at 1440 x 900 and 1,080 px, the window's, at 1920 x 1080 (headless Chrome 157, 1 run, light).
// This file pins the layout that was built for it, and none of its assertions is about the page's height: the six step cards have one size and one short line each,
// the runs list is made of whole one-line rows and takes the height the left column gives it (never stretching the page), and it scrolls inside only when the runs do
// not fit.
import { after, before, describe, it } from 'node:test';
import assert from 'node:assert';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

import { createServer } from 'vite';
import React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { emptyComponents, fullText, parseHtml } from './htmlReader.mjs';
import { STEPS } from '../utils/steps.ts';

const here = path.dirname(fileURLToPath(import.meta.url));
const webRoot = path.resolve(here, '..', '..');
const homeSource = fs.readFileSync(path.join(webRoot, 'src', 'pages', 'HomePage.tsx'), 'utf-8');
// the row of the runs list is its own component since T759 (the server's own runs and the runs of an opened results folder share it)
const runRowSource = fs.readFileSync(path.join(webRoot, 'src', 'components', 'common', 'RunRow.tsx'), 'utf-8');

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

// the six datasets of the user's screenshot (names and organisms as the server lists them from `results/`)
const SIX = [
  { id: 'SSB000352.1', organism: 'Neurospora crassa', strain: 'OR74A' },
  { id: 'SSB000082.1', organism: 'Fusarium graminearum', strain: 'PH-1' },
  { id: 'SSB000034.1', organism: 'Aspergillus nidulans', strain: 'FGSC A4' },
  { id: 'SSB000029.1', organism: 'Penicillium rubens', strain: 'Wisconsin 54-1255' },
  { id: 'SSB000756.1', organism: 'Aspergillus fumigatus', strain: 'A-fum-AFUG-100413-0667' },
  { id: 'NC_007199.1', organism: 'Aspergillus fumigatus', strain: 'Af293' },
].map((sample) => ({ ...sample, name: sample.id, path: `/x/${sample.id}`, is_bundled: false, unreadable: false, error: null }));

const contextOf = (availableSamples) => ({
  report: { sample_id: '', bgcs: [], taxonomy: [], tools_detected: [] },
  availableSamples,
  isLoading: false,
  servedSampleId: null,
  loadSampleById: async () => {},
  setSelectedBgcId: () => {},
});
const home = (availableSamples) => render('pages/HomePage.tsx', 'HomePage', { navigate: () => {} }, contextOf(availableSamples));

describe('the home page has six step cards of one size with one short line each (T630)', () => {
  it('draws one card for each step of the catalogue, in its order, in a grid whose rows have one height', async () => {
    const html = await home(SIX);
    const cards = [...html.matchAll(/<div data-step-card="([^"]+)" class="([^"]*)"/g)];
    assert.deepStrictEqual(cards.map((m) => m[1]), STEPS.map((step) => step.id));
    assert.strictEqual(cards.length, 6);
    for (const [, id, classes] of cards) assert.match(classes, /\bh-full\b/, `${id}: the card fills its grid row`);
    assert.match(html, /<div class="grid grid-cols-2 auto-rows-fr gap-2" data-testid="step-cards">/, 'every row of the grid is as high as the highest');
  });

  it('gives each card a line of at most 100 characters, all of similar length, and none of the paragraphs the cards used to carry', async () => {
    const html = await home(SIX);
    const root = parseHtml(html);
    const lines = [];
    const walk = (node) => {
      if (node.attrs?.['data-step-card']) lines.push([...(node.children ?? [])].filter((c) => c.tag === 'p').map((p) => fullText(p)).join(' '));
      for (const child of node.children ?? []) walk(child);
    };
    walk(root);
    assert.strictEqual(lines.length, 6);
    for (const line of lines) assert.ok(line.length > 0 && line.length <= 100, `a short line (${line.length}): ${line}`);
    assert.ok(Math.max(...lines.map((l) => l.length)) <= 1.4 * Math.min(...lines.map((l) => l.length)), `similar lengths: ${lines.map((l) => l.length).join(', ')}`);
    const text = fullText(root);
    for (const gone of [
      "Needs the server's container engine",
      'InterProScan 6 (every member installed on this server',
      'Off unless its box is ticked',
      'Bioactivity scores are not computed',
      'End-to-End Fungal Biosynthetic Discovery Suite',
    ]) {
      assert.ok(!text.includes(gone), `the card no longer says: ${gone}`);
    }
    // the same lines are the source's: one table, one short line per step id, nothing typed twice
    const overview = homeSource.slice(homeSource.indexOf('const STEP_OVERVIEW'), homeSource.indexOf('interface BgcMiningToolDef'));
    assert.strictEqual((overview.match(/desc: '/g) ?? []).length, 6);
    for (const line of lines) assert.ok(overview.includes(`desc: '${line.replace(/'/g, "\\'")}'`), line);
  });

  it('keeps the hero to the name and one line, with no second tagline (the navigation bar has it)', async () => {
    const text = fullText(parseHtml(await home(SIX)));
    assert.match(text, /Upload a fungal genome to run BGC mining, annotation, structure prediction, chemical classification and bioactivity scoring in one pipeline\./);
    assert.doesNotMatch(text, /Upload a raw fungal genome to launch automated multi-model BGC mining/);
  });
});

describe('the completed runs list fills its box in whole rows and scrolls inside only when the runs do not fit (T630)', () => {
  it('draws one whole link for each run in one line, with the organism and strain after the id and an arrow at the end', async () => {
    const html = await home(SIX);
    const root = parseHtml(html);
    const rows = [];
    const walk = (node) => {
      if (node.tag === 'a' && /^Load completed run for sample /.test(node.attrs?.['aria-label'] ?? '')) rows.push(node);
      for (const child of node.children ?? []) walk(child);
    };
    walk(root);
    assert.strictEqual(rows.length, 6, 'every run is a row: none is left out of the list');
    for (const [index, row] of rows.entries()) {
      const text = fullText(row);
      assert.ok(text.startsWith(SIX[index].id), `${SIX[index].id} leads its row: ${text}`);
      assert.ok(text.includes(SIX[index].organism) && text.includes(SIX[index].strain));
      assert.match(text, /Load →$/);
      assert.match(row.attrs.class, /\bmin-h-8\b/, 'a row is at least 32 px high: never a 24 px sliver, never cut by a fixed box');
      assert.match(row.attrs.class, /\bw-full\b/);
      assert.strictEqual(row.attrs.href, `#/s/${encodeURIComponent(SIX[index].id)}/all/dashboard`, 'a run is a link to its sample\'s dashboard (T795)');
    }
    assert.ok(html.includes('6 datasets'));
    assert.deepStrictEqual(emptyComponents(html), []);
  });

  it('takes the height the left column gives its row from lg up, so its rows never stretch the page, and caps its own height below lg', async () => {
    const html = await home(SIX);
    const box = html.match(/<div data-testid="completed-runs" class="([^"]*)"/)?.[1] ?? '';
    // basis 0 and min-height 0: the box's own content adds nothing to the grid row; the left column (the six cards) decides it
    assert.match(box, /\blg:grow\b/);
    assert.match(box, /\blg:basis-0\b/);
    assert.match(box, /\blg:min-h-0\b/);
    assert.match(box, /\bflex flex-col\b/);
    const list = html.match(/<div data-testid="completed-runs-list" role="group" aria-label="Completed runs" class="([^"]*)"/)?.[1] ?? '';
    assert.ok(list, 'the list is a labelled group');
    assert.match(list, /\boverflow-y-auto\b/, 'it scrolls inside only when the runs do not fit');
    assert.match(list, /\blg:max-h-none\b/);
    assert.match(list, /\blg:grow\b/);
    assert.match(list, /\blg:basis-0\b/);
    assert.match(list, /\blg:min-h-0\b/);
    assert.match(list, /\bmax-h-72\b/, 'below lg the page is one column and the list is capped at 18 rem (about eight rows)');
    // the old fixed box that cut the third run in half is gone
    assert.doesNotMatch(html, /max-h-32|sm:max-h-36/);
    // the drop zone is a sibling of the box, never inside the list
    assert.ok(html.indexOf('data-testid="completed-runs"') > html.indexOf('Drag &amp; drop or browse'));
  });

  it('says one line when there is no run, draws no list and no empty box content', async () => {
    const html = await home([]);
    assert.match(fullText(parseHtml(html)), /No processed runs yet — upload a genome above\./);
    assert.ok(!html.includes('data-testid="completed-runs-list"'));
    assert.ok(html.includes('0 datasets'));
    assert.deepStrictEqual(emptyComponents(html), []);
  });

  it('names an unreadable run by its id and the producer\'s reason, broken anywhere, with the way to its details', async () => {
    const reason = 'JSONDecodeError: Expecting value: line 1 column 1 (char 0) in /very/long/path/that/must/not/widen/the/page/fungi_bgc_consolidated.json';
    const html = await home([{ ...SIX[0], organism: '', strain: '', unreadable: true, error: reason }]);
    const text = fullText(parseHtml(html));
    assert.ok(text.includes(SIX[0].id) && text.includes(reason) && text.includes('Details →'));
    assert.match(html, /aria-label="Sample SSB000352\.1 cannot be read: /);
    assert.match(html, /text-rose-800 dark:text-rose-300 break-words \[overflow-wrap:anywhere\]/);
  });
});

describe('the home page source keeps what the measurement rests on (T630)', () => {
  it('has no vertical scroller of a fixed height and no card taller than its text', () => {
    assert.doesNotMatch(homeSource, /max-h-32|sm:max-h-36/);
    assert.match(homeSource, /className="grid grid-cols-2 auto-rows-fr gap-2" data-testid="step-cards"/);
    assert.match(homeSource, /data-step-card=\{st\.id\}/);
    assert.match(homeSource, /className=\{`h-full rounded-xl border bg-slate-50 dark:bg-dark-950\/60 p-2\.5 space-y-1 \$\{color\}`\}/);
  });

  it('keeps the dual-theme pairs of the new row and the focus ring inside its scroller', () => {
    const block = homeSource.slice(homeSource.indexOf('data-testid="completed-runs-list"'), homeSource.indexOf('WHOLE CANVAS VIEW')) + runRowSource;
    assert.match(homeSource, /<RunRow /, 'the list draws its rows with the row component');
    assert.match(block, /bg-white dark:bg-dark-900 border border-slate-200 dark:border-slate-800/);
    assert.match(block, /text-slate-800 dark:text-slate-200/);
    assert.match(block, /text-slate-600 dark:text-slate-400/);
    assert.match(block, /text-cyan-700 dark:text-cyan-400/);
    assert.match(block, /<a\s+\{\.\.\.pageLinkProps\(wholeSampleRoute\(s\.id, 'dashboard'\)\)\}/, 'a run is a real link to its sample\'s dashboard (T795)');
    assert.doesNotMatch(block, /<button\s+type="button"\s+onClick=\{onOpen\}/);
    assert.match(block, /focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:outline-none focus-visible:-outline-offset-2/);
  });

  it('can fail: a fixed-height scroller, a card that does not fill its row and a grid with unequal rows are each seen by a pin above', () => {
    const fixedBox = (source) => /max-h-32|sm:max-h-36/.test(source);
    const cardsFill = (source) => source.includes('className={`h-full rounded-xl border');
    const equalRows = (source) => source.includes('grid grid-cols-2 auto-rows-fr gap-2');
    assert.ok(!fixedBox(homeSource) && cardsFill(homeSource) && equalRows(homeSource));
    assert.ok(fixedBox(homeSource.replace('max-h-72 lg:max-h-none', 'max-h-32 sm:max-h-36 lg:max-h-none')), 'the fixed box is seen');
    assert.ok(!cardsFill(homeSource.replace('className={`h-full rounded-xl border', 'className={`rounded-xl border')), 'a card that stops filling its row is seen');
    assert.ok(!equalRows(homeSource.replace('grid grid-cols-2 auto-rows-fr gap-2', 'grid grid-cols-2 gap-2')), 'a grid with unequal rows is seen');
  });
});
