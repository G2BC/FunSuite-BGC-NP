// T759: the Home page opens a folder of results that is already on the server's machine.
//
// What the page is tested against is the server's own answer, recorded by `tests/test_results_folders.py` (`resultsFolders.records.json`: a batch
// folder with a Starship, a lettered whole genome, a tree from before the five steps and a tree whose report breaks the contract; a whole-genome tree
// opened as a folder of its own; the refusal of a folder that holds only an old tree; and the sample list that holds all of them). The pure helpers
// (`utils/resultsFolders.ts`) are run on those answers and on mutants; the API client and the Home page run through Vite's own pipeline, as
// `homePage.test.mjs` does.
import { after, before, describe, it } from 'node:test';
import assert from 'node:assert';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

import { createServer } from 'vite';
import React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { emptyComponents, fullText, parseHtml } from './htmlReader.mjs';
import {
  availableSamplesOf,
  belongsToFolder,
  folderCountWords,
  folderLabel,
  folderPathToOpen,
  folderSampleKey,
  groupRuns,
  parseOpenedFolder,
  parseResultsFolder,
  parseResultsFolders,
  sampleNameOfKey,
  splitSampleKey,
  submitFolderPath,
} from '../utils/resultsFolders.ts';

const here = path.dirname(fileURLToPath(import.meta.url));
const webRoot = path.resolve(here, '..', '..');
const records = JSON.parse(fs.readFileSync(path.join(here, 'resultsFolders.records.json'), 'utf-8'));
const BATCH = records.folders.folders[0];
const GENOME = records.folders.folders[1];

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

// ----- the key of a sample ----------------------------------------------------------------------------------------------------------------

describe('a sample of an opened folder is named <folder id>/<name> (T759)', () => {
  const ID = 'b47c4a1e0001';

  it('joins and splits at the first slash, and a plain name is the server\'s own sample', () => {
    assert.strictEqual(folderSampleKey(ID, 'SSB000001.1'), `${ID}/SSB000001.1`);
    assert.deepStrictEqual(splitSampleKey(`${ID}/SSB000001.1`), { folder: ID, name: 'SSB000001.1' });
    assert.deepStrictEqual(splitSampleKey('SSB000001.1'), { folder: null, name: 'SSB000001.1' });
    assert.deepStrictEqual(splitSampleKey(''), { folder: null, name: '' });
    assert.strictEqual(sampleNameOfKey(`${ID}/SSB000001.1`), 'SSB000001.1');
    assert.strictEqual(sampleNameOfKey('SSB000001.1'), 'SSB000001.1');
    assert.strictEqual(sampleNameOfKey(''), '');
  });

  it('knows which folder a served sample belongs to, and none for the server\'s own samples or no sample', () => {
    assert.ok(belongsToFolder(`${ID}/S`, ID));
    assert.ok(!belongsToFolder(`${ID}/S`, 'b47c4a1e0002'));
    assert.ok(!belongsToFolder('S', ID));
    assert.ok(!belongsToFolder(null, ID));
    assert.ok(!belongsToFolder(`${ID}x/S`, ID), 'a folder id that only starts like it');
  });

  it('can fail: three wrong readers of the key are each seen by the oracle', () => {
    const oracle = (split, name, belongs) =>
      split(`${ID}/A`).folder === ID &&
      split(`${ID}/A`).name === 'A' &&
      split('A').folder === null &&
      split('A').name === 'A' &&
      name(`${ID}/A`) === 'A' &&
      belongs(`${ID}/A`, ID) &&
      !belongs('A', ID) &&
      !belongs(`${ID}x/A`, ID);
    assert.ok(oracle(splitSampleKey, sampleNameOfKey, belongsToFolder));
    const lastSlash = (key) => {
      const slash = key.lastIndexOf('/');
      return slash < 0 ? { folder: null, name: key } : { folder: key.slice(0, slash), name: key.slice(slash + 1) };
    };
    assert.ok(oracle(lastSlash, sampleNameOfKey, belongsToFolder), 'a name with no slash in it cannot tell the first slash from the last (plain names have none)');
    const keepsFolder = (key) => ({ folder: splitSampleKey(key).folder, name: key });
    assert.ok(!oracle(keepsFolder, sampleNameOfKey, belongsToFolder), 'a name that keeps the folder id is seen');
    const startsWith = (key, id) => key !== null && key.startsWith(id);
    assert.ok(!oracle(splitSampleKey, sampleNameOfKey, startsWith), 'a folder id that only starts like another is seen');
    const wholeKey = (key) => key;
    assert.ok(!oracle(splitSampleKey, wholeKey, belongsToFolder), 'a page that prints the key is seen');
  });
});

// ----- the server's answers ---------------------------------------------------------------------------------------------------------------

describe("the server's answers about opened folders are read as recorded (T759)", () => {
  it('reads the folder list: states, counts, the note, and the reason of each sample this version does not load', () => {
    const folders = parseResultsFolders(records.folders);
    assert.strictEqual(folders.length, 2);
    const [batch, genome] = folders;
    assert.deepStrictEqual(
      { id: batch.id, path: batch.path, state: batch.state, sampleCount: batch.sampleCount, loadableCount: batch.loadableCount, message: batch.message, note: batch.note },
      { id: BATCH.id, path: '/data/batch', state: 'ok', sampleCount: 4, loadableCount: 2, message: null, note: null },
    );
    assert.deepStrictEqual(batch.unloaded.map((u) => [u.name, u.relative]), [['BROKEN_GENOME', 'results/BROKEN_GENOME'], ['OLD_GENOME', 'results/OLD_GENOME']]);
    // the reason is the server's sentence, unchanged
    const serverReason = (name) => BATCH.samples.find((s) => s.name === name).error;
    for (const u of batch.unloaded) assert.strictEqual(u.message, serverReason(u.name));
    assert.match(batch.unloaded[1].message, /^Written by an older FunSuite-BGC-NP: this results tree predates the five-step layout; re-run the pipeline on this sample\.$/);
    assert.deepStrictEqual({ state: genome.state, sampleCount: genome.sampleCount, unloaded: genome.unloaded }, { state: 'ok', sampleCount: 1, unloaded: [] });
  });

  it('reads the answer to opening a folder, and what the server said about not remembering it', () => {
    const opened = parseOpenedFolder(records.opened);
    assert.strictEqual(opened.folder.id, BATCH.id);
    assert.strictEqual(opened.refreshed, false);
    assert.strictEqual(opened.warning, null);
    const warned = parseOpenedFolder({ ...records.opened, refreshed: true, warning: 'The folder is open but could not be remembered: Read-only file system.' });
    assert.strictEqual(warned.refreshed, true);
    assert.strictEqual(warned.warning, 'The folder is open but could not be remembered: Read-only file system.');
  });

  it('reads nothing from an answer that is not the shape the server writes (nothing is made up)', () => {
    for (const bad of [null, undefined, 3, 'text', [], {}, { folders: 3 }, { folders: [null] }, { folders: [{}] }, { folders: [{ ...BATCH, id: '' }] }, { folders: [{ ...BATCH, path: 4 }] }, { folders: [{ ...BATCH, state: 'open' }] }]) {
      assert.strictEqual(parseResultsFolders(bad), null, JSON.stringify(bad));
    }
    assert.strictEqual(parseResultsFolder({ ...BATCH, samples: [{ loadable: false }] }), null, 'an unloaded sample with no name is not a sample');
    for (const bad of [null, {}, { folder: 3 }, { refreshed: true }]) assert.strictEqual(parseOpenedFolder(bad), null, JSON.stringify(bad));
    assert.deepStrictEqual(parseResultsFolder({ ...BATCH, sample_count: undefined, loadable_count: 'x', samples: undefined }).unloaded, []);
  });

  it('reads the sample list: the runs this version loads, with the folder each came from, and the server\'s own runs as before', () => {
    const own = { id: 'OWN', name: 'OWN', organism: 'Aspergillus fumigatus', strain: 'Af293', path: '/results/OWN/consolidated/x.json', is_bundled: false, unreadable: false, error: null };
    const cut = { id: 'CUT', name: 'CUT', organism: '', strain: '', path: '/results/CUT/x.json', is_bundled: false, unreadable: true, error: 'JSONDecodeError: cut' };
    const list = availableSamplesOf({ samples: [own, cut, ...records.samples.samples] });
    assert.deepStrictEqual(list.map((s) => s.id), ['OWN', 'CUT', `${BATCH.id}/SSB000001.1`, `${BATCH.id}/SSB000002.1`, `${GENOME.id}/GCF_000002655.1`], 'the samples this version will not load are not runs');
    assert.deepStrictEqual(list[0], { id: 'OWN', name: 'OWN', organism: 'Aspergillus fumigatus', strain: 'Af293', isReal: true });
    assert.deepStrictEqual(list[1], { id: 'CUT', name: 'CUT', organism: '', strain: '', isReal: true, unreadable: true, error: 'JSONDecodeError: cut' });
    assert.deepStrictEqual(list[2], {
      id: `${BATCH.id}/SSB000001.1`,
      name: 'SSB000001.1',
      organism: 'Fusarium synthetic',
      strain: 'S1',
      isReal: true,
      folder: BATCH.id,
      folderPath: '/data/batch',
      relative: 'results/SSB000001.1',
    });
    assert.deepStrictEqual(availableSamplesOf(null), []);
    assert.deepStrictEqual(availableSamplesOf({ samples: 3 }), []);
    assert.deepStrictEqual(availableSamplesOf({ samples: [null, 3, { id: 1 }, { name: 'x' }] }), []);
    assert.strictEqual(availableSamplesOf({ samples: [{ ...cut, unreadable: true, error: null }] })[0].error, 'The dataset cannot be read.');
  });

  it('groups the runs by the folder they came from, in the order of the folder list, and drops no run', () => {
    const list = availableSamplesOf({ samples: [{ id: 'OWN', name: 'OWN' }, ...records.samples.samples] });
    const folders = parseResultsFolders(records.folders);
    const grouped = groupRuns(list, folders);
    assert.deepStrictEqual(grouped.own.map((s) => s.id), ['OWN']);
    assert.deepStrictEqual(grouped.groups.map((g) => [g.folder.id, g.samples.map((s) => sampleNameOfKey(s.id))]), [
      [BATCH.id, ['SSB000001.1', 'SSB000002.1']],
      [GENOME.id, ['GCF_000002655.1']],
    ]);
    // a folder with no sample this version loads still has its group (it says why)
    const missing = { ...folders[1], id: 'b47c4a1e0009', state: 'missing', message: '/data/gone is not a folder any more; it is not loaded.', sampleCount: 0, loadableCount: 0 };
    assert.deepStrictEqual(groupRuns(list, [...folders, missing]).groups.at(-1), { folder: missing, samples: [] });
    // a sample whose folder the folder list lacks (the two answers were read apart) is not dropped
    const orphan = groupRuns(list, [folders[0]]);
    assert.deepStrictEqual(orphan.groups.map((g) => g.folder.id), [BATCH.id, GENOME.id]);
    assert.strictEqual(orphan.groups[1].folder.path, '/data/GCF_000002655.1', 'its path is the one the sample records');
    assert.strictEqual(orphan.groups[1].samples.length, 1);
    // no folder list at all: the runs of folders are still grouped
    assert.strictEqual(groupRuns(list, null).groups.length, 2);
    assert.strictEqual(groupRuns(list.filter((s) => !s.folder), null).groups.length, 0);
  });

  it('words a folder briefly: the end of its path, its count and what it will not load', () => {
    assert.strictEqual(folderLabel('/data/batch'), '/data/batch');
    assert.strictEqual(folderLabel('/Users/alexandre/funsuite-batch/starbase-curated-mac-partial'), '…/funsuite-batch/starbase-curated-mac-partial');
    assert.strictEqual(folderLabel('/a'), '/a');
    assert.strictEqual(folderLabel('/'), '/');
    assert.strictEqual(folderCountWords({ sampleCount: 138, loadableCount: 138 }), '138 samples');
    assert.strictEqual(folderCountWords({ sampleCount: 1, loadableCount: 1 }), '1 sample');
    assert.strictEqual(folderCountWords({ sampleCount: 4, loadableCount: 2 }), '4 samples, 2 not loaded');
    assert.strictEqual(folderCountWords({ sampleCount: 2, loadableCount: 1 }), '2 samples, 1 not loaded');
    assert.strictEqual(folderPathToOpen('  /data/batch  '), '/data/batch');
    assert.strictEqual(folderPathToOpen('   '), null);
    assert.strictEqual(folderPathToOpen(''), null);
  });
});

describe('the form asks the server for what was typed and keeps the server\'s sentence when it refuses (T759)', () => {
  const opened = parseOpenedFolder(records.opened);

  it('asks nothing for an empty field, passes the trimmed path, and returns the warning or the refusal', async () => {
    const asked = [];
    const open = async (p) => {
      asked.push(p);
      return opened;
    };
    assert.deepStrictEqual(await submitFolderPath('   ', open), { kind: 'nothing' });
    assert.deepStrictEqual(asked, []);
    assert.deepStrictEqual(await submitFolderPath('  ~/results  ', open), { kind: 'opened', warning: null });
    assert.deepStrictEqual(asked, ['~/results']);
    assert.deepStrictEqual(await submitFolderPath('/x', async () => ({ ...opened, warning: 'The folder is open but could not be remembered: nope.' })), {
      kind: 'opened',
      warning: 'The folder is open but could not be remembered: nope.',
    });
    const refusal = records.refused.error;
    assert.deepStrictEqual(await submitFolderPath('/data/old', async () => Promise.reject(new Error(refusal))), { kind: 'refused', problem: refusal });
    assert.deepStrictEqual(await submitFolderPath('/data/old', async () => Promise.reject('text')), { kind: 'refused', problem: 'The folder could not be opened.' });
    assert.deepStrictEqual(await submitFolderPath('/data/old', async () => Promise.reject(new Error(''))), { kind: 'refused', problem: 'The folder could not be opened.' });
  });

  it('can fail: a form that opens an empty field, trims nothing or drops the sentence is seen', async () => {
    const check = async (submit) => {
      const asked = [];
      const open = async (p) => {
        asked.push(p);
        return opened;
      };
      const none = await submit('  ', open);
      const refused = await submit(' /x ', async () => Promise.reject(new Error('Because.')));
      await submit(' /y ', open);
      return none.kind === 'nothing' && asked.length === 1 && asked[0] === '/y' && refused.kind === 'refused' && refused.problem === 'Because.';
    };
    assert.ok(await check(submitFolderPath));
    assert.ok(!(await check(async (typed, open) => submitFolderPath(typed === '  ' ? 'x' : typed, open))), 'an empty field is asked about');
    assert.ok(!(await check(async (typed, open) => submitFolderPath(typed, (p) => open(` ${p} `)))), 'a path that is not trimmed is seen');
    assert.ok(!(await check(async (typed, open) => {
      const r = await submitFolderPath(typed, open);
      return r.kind === 'refused' ? { kind: 'refused', problem: 'The folder could not be opened.' } : r;
    })), 'the server\'s sentence replaced by a generic one is seen');
  });
});

// ----- the API client ---------------------------------------------------------------------------------------------------------------------

describe('the API client for opened folders (T759)', () => {
  const realFetch = globalThis.fetch;
  const answer = (status, body) => ({ ok: status >= 200 && status < 300, status, json: async () => body });
  const calls = [];
  const stub = (handler) => {
    calls.length = 0;
    globalThis.fetch = async (url, init) => {
      calls.push({ url, init });
      return handler(url, init);
    };
  };
  after(() => {
    globalThis.fetch = realFetch;
  });

  it('lists the folders, and offers none when the server refuses (it listens on a non-loopback address), fails or answers something else', async () => {
    const api = await load('services/api.ts');
    stub(() => answer(200, records.folders));
    const folders = await api.fetchResultsFolders();
    assert.deepStrictEqual(folders.map((f) => f.id), [BATCH.id, GENOME.id]);
    assert.strictEqual(calls[0].url, '/api/results/folders');
    assert.strictEqual(calls[0].init, undefined, 'a plain GET');
    stub(() => answer(403, { error: 'Opening a results folder is available only when this server listens on this machine', status: 403 }));
    assert.strictEqual(await api.fetchResultsFolders(), null);
    stub(() => Promise.reject(new Error('offline')));
    assert.strictEqual(await api.fetchResultsFolders(), null);
    stub(() => answer(200, { folders: 'x' }));
    assert.strictEqual(await api.fetchResultsFolders(), null);
  });

  it('opens a folder with a JSON POST of the path and returns what the server answered', async () => {
    const api = await load('services/api.ts');
    stub(() => answer(200, records.opened));
    const result = await api.openResultsFolder('/data/batch');
    assert.strictEqual(result.folder.id, BATCH.id);
    assert.strictEqual(calls[0].url, '/api/results/folders');
    assert.strictEqual(calls[0].init.method, 'POST');
    assert.strictEqual(calls[0].init.headers['Content-Type'], 'application/json');
    assert.deepStrictEqual(JSON.parse(calls[0].init.body), { path: '/data/batch' });
  });

  it('throws the server\'s sentence when it refuses, and says it when it gives none or answers something else', async () => {
    const api = await load('services/api.ts');
    stub(() => answer(422, records.refused));
    await assert.rejects(() => api.openResultsFolder('/data/old'), { message: records.refused.error });
    stub(() => ({ ok: false, status: 502, json: async () => Promise.reject(new Error('html')) }));
    await assert.rejects(() => api.openResultsFolder('/x'), { message: 'HTTP 502 from the server while opening the folder.' });
    stub(() => answer(200, { folder: 3 }));
    await assert.rejects(() => api.openResultsFolder('/x'), { message: 'The server replied with something that is not an opened folder.' });
  });

  it('removes a folder with a JSON POST of its id and throws the refusal', async () => {
    const api = await load('services/api.ts');
    stub(() => answer(200, { removed: true, id: BATCH.id }));
    await api.removeResultsFolder(BATCH.id);
    assert.strictEqual(calls[0].url, '/api/results/folders/remove');
    assert.strictEqual(calls[0].init.method, 'POST');
    assert.deepStrictEqual(JSON.parse(calls[0].init.body), { id: BATCH.id });
    stub(() => answer(404, { error: 'No such opened folder', status: 404 }));
    await assert.rejects(() => api.removeResultsFolder('nope'), { message: 'No such opened folder' });
  });
});

// ----- the Home page ----------------------------------------------------------------------------------------------------------------------

const OWN = { id: 'NC_007199.1', name: 'NC_007199.1', organism: 'Aspergillus fumigatus', strain: 'Af293', path: '/x/NC_007199.1', is_bundled: false, unreadable: false, error: null };

const contextOf = ({ samples, folders }) => ({
  report: { sample_id: '', bgcs: [], taxonomy: [], tools_detected: [] },
  availableSamples: availableSamplesOf({ samples }),
  resultsFolders: folders,
  openResultsFolder: async () => parseOpenedFolder(records.opened),
  removeResultsFolder: async () => {},
  isLoading: false,
  servedSampleId: null,
  loadSampleById: async () => {},
  setSelectedBgcId: () => {},
});
const home = (context) => render('pages/HomePage.tsx', 'HomePage', { navigate: () => {} }, context);
const everyNode = (root) => {
  const all = [];
  const walk = (node) => {
    all.push(node);
    for (const child of node.children ?? []) walk(child);
  };
  walk(root);
  return all;
};

describe('the Home page lists the opened folders among the runs and keeps its box as organised as it was (T759)', () => {
  const withFolders = () => contextOf({ samples: [OWN, ...records.samples.samples], folders: parseResultsFolders(records.folders) });

  it('draws the field labelled "Open a results folder" with its button above the list, and nothing of it when the server does not offer folders', async () => {
    const html = await home(withFolders());
    const nodes = everyNode(parseHtml(html));
    const label = nodes.find((n) => n.tag === 'label' && fullText(n) === 'Open a results folder');
    assert.ok(label, 'a visible label');
    const input = nodes.find((n) => n.tag === 'input' && n.attrs?.id === label.attrs.for);
    assert.ok(input, 'the label is the input\'s: its for names the input id');
    assert.strictEqual(input.attrs.type, 'text');
    const submit = nodes.find((n) => n.tag === 'button' && n.attrs?.type === 'submit');
    assert.strictEqual(fullText(submit), 'Open');
    assert.ok(html.indexOf('data-testid="open-results-folder"') < html.indexOf('data-testid="completed-runs-list"'), 'the field is above the list, outside the scroller');
    const without = await home(contextOf({ samples: [OWN], folders: null }));
    assert.ok(!without.includes('open-results-folder') && !without.includes('results-folder"') && !without.includes('Open a results folder'));
  });

  it('puts the server\'s own runs first and each opened folder after them, headed by where it is, how many samples it holds and its Remove button', async () => {
    const html = await home(withFolders());
    const nodes = everyNode(parseHtml(html));
    const list = nodes.find((n) => n.attrs?.['data-testid'] === 'completed-runs-list');
    const groups = nodes.filter((n) => n.attrs?.['data-testid'] === 'results-folder');
    assert.deepStrictEqual(groups.map((g) => g.attrs['aria-label']), ['Results folder /data/batch', 'Results folder /data/GCF_000002655.1']);
    assert.ok(groups.every((g) => everyNode(list).includes(g)), 'the folders scroll with the runs: they never add to the page\'s height');
    const text = groups.map((g) => fullText(g));
    assert.match(text[0], /^\/data\/batch 4 samples, 2 not loaded Remove/);
    assert.match(text[1], /^\/data\/GCF_000002655\.1 1 sample Remove/);
    const remove = nodes.filter((n) => n.tag === 'button' && /^Remove the folder /.test(n.attrs?.['aria-label'] ?? ''));
    assert.deepStrictEqual(remove.map((b) => b.attrs['aria-label']), ['Remove the folder /data/batch from the list', 'Remove the folder /data/GCF_000002655.1 from the list']);
    assert.ok(remove.every((b) => b.attrs.type === 'button' && fullText(b) === 'Remove'));
    // own first
    assert.ok(html.indexOf('Load completed run for sample NC_007199.1') < html.indexOf('data-testid="results-folder"'));
    assert.ok(html.includes('4 datasets'), 'the count is of the runs that can be opened (the server\'s own and the folders\')');
  });

  it('shows a run of a folder by its name, never by the folder id in its key, and says which folder it came from', async () => {
    const html = await home(withFolders());
    const nodes = everyNode(parseHtml(html));
    const rows = nodes.filter((n) => n.tag === 'button' && /^Load completed run for sample /.test(n.attrs?.['aria-label'] ?? ''));
    assert.deepStrictEqual(
      rows.map((r) => r.attrs['aria-label']),
      [
        'Load completed run for sample NC_007199.1',
        'Load completed run for sample SSB000001.1 from /data/batch',
        'Load completed run for sample SSB000002.1 from /data/batch',
        'Load completed run for sample GCF_000002655.1 from /data/GCF_000002655.1',
      ],
    );
    assert.ok(rows.every((r) => /Load →$/.test(fullText(r))));
    assert.ok(fullText(rows[1]).startsWith('SSB000001.1') && fullText(rows[1]).includes('Fusarium synthetic') && fullText(rows[1]).includes('S1'), fullText(rows[1]));
    assert.ok(!fullText(parseHtml(html)).includes(BATCH.id) && !html.includes(`aria-label="Load completed run for sample ${BATCH.id}`), 'the folder id is a key, not something to read');
  });

  it('lists a sample this version does not load with the server\'s reason, as text and not as a button', async () => {
    const html = await home(withFolders());
    const nodes = everyNode(parseHtml(html));
    const unloaded = nodes.filter((n) => n.attrs?.['data-testid'] === 'unloaded-sample');
    assert.deepStrictEqual(unloaded.map((n) => fullText(n).split(' Not loaded:')[0]), ['BROKEN_GENOME', 'OLD_GENOME']);
    const old = fullText(unloaded[1]);
    assert.ok(old.endsWith(`Not loaded: ${BATCH.samples.find((s) => s.name === 'OLD_GENOME').error}`), old);
    assert.match(old, /Written by an older FunSuite-BGC-NP/);
    assert.ok(unloaded.every((n) => n.tag === 'div' && !everyNode(n).some((c) => c.tag === 'button' || c.tag === 'a')), 'nothing to open');
    assert.ok(!nodes.some((n) => n.tag === 'button' && /OLD_GENOME|BROKEN_GENOME/.test(n.attrs?.['aria-label'] ?? '')), 'no run for them');
    assert.match(html, /text-rose-800 dark:text-rose-300 break-words \[overflow-wrap:anywhere\]/, 'the reason breaks anywhere in both themes');
    assert.deepStrictEqual(emptyComponents(html), []);
  });

  it('says a folder that is gone in one line, with no rows, and a cap the scan hit in one line', async () => {
    const [batch] = parseResultsFolders(records.folders);
    const gone = { ...batch, id: 'b47c4a1e0009', path: '/data/gone', state: 'missing', message: '/data/gone is not a folder any more; it is not loaded.', sampleCount: 0, loadableCount: 0, unloaded: [] };
    const capped = { ...batch, id: 'b47c4a1e000a', path: '/data/big', note: 'Stopped after 2,000 samples; open a narrower folder for the rest.', sampleCount: 2000, loadableCount: 2000, unloaded: [] };
    const html = await home(contextOf({ samples: [OWN], folders: [gone, capped] }));
    const text = fullText(parseHtml(html));
    assert.ok(text.includes('/data/gone is not a folder any more; it is not loaded.'));
    assert.ok(text.includes('Stopped after 2,000 samples; open a narrower folder for the rest.'));
    const goneGroup = everyNode(parseHtml(html)).find((n) => n.attrs?.['aria-label'] === 'Results folder /data/gone');
    assert.ok(!fullText(goneGroup).includes('samples'), 'no count for a folder that is not there');
    assert.ok(!everyNode(goneGroup).some((n) => n.tag === 'button' && /^Load /.test(n.attrs?.['aria-label'] ?? '')));
    assert.ok(everyNode(goneGroup).some((n) => n.tag === 'button' && n.attrs?.['aria-label'] === 'Remove the folder /data/gone from the list'), 'it can still be removed');
    assert.deepStrictEqual(emptyComponents(html), []);
  });

  it('keeps the box as it was: the field is a row of the box, the list is the one scroller, and the page is not made taller by it', async () => {
    const html = await home(withFolders());
    const box = html.match(/<div data-testid="completed-runs" class="([^"]*)"/)?.[1] ?? '';
    for (const token of ['lg:grow', 'lg:basis-0', 'lg:min-h-0', 'flex flex-col']) assert.ok(box.includes(token), token);
    const list = html.match(/<div data-testid="completed-runs-list" role="group" aria-label="Completed runs" class="([^"]*)"/)?.[1] ?? '';
    for (const token of ['overflow-y-auto', 'lg:max-h-none', 'lg:grow', 'lg:basis-0', 'lg:min-h-0', 'max-h-72']) assert.ok(list.includes(token), token);
    const form = html.match(/<div class="([^"]*)" data-testid="open-results-folder"/)?.[1] ?? '';
    assert.ok(/\bshrink-0\b/.test(form), 'the field keeps its height while the list takes what is left');
    assert.strictEqual((html.match(/overflow-y-auto/g) ?? []).length, 1, 'the runs list is the only vertical scroller of the box');
    const noFolder = await home(contextOf({ samples: [OWN], folders: null }));
    assert.ok(noFolder.includes('1 dataset'), 'a server without the feature is drawn as before');
  });

  it('draws the empty state with the field, so a first folder can be opened before any run exists', async () => {
    const html = await home(contextOf({ samples: [], folders: [] }));
    const text = fullText(parseHtml(html));
    assert.match(text, /Open a results folder/);
    assert.match(text, /No processed runs yet — upload a genome above\./);
    assert.ok(!html.includes('data-testid="completed-runs-list"'));
    assert.deepStrictEqual(emptyComponents(html), []);
  });
});
