// T553: the Gene Prediction page and its components, RENDERED (as `resultStates.test.mjs` renders the other steps): the real components are loaded
// through Vite's own pipeline (`ssrLoadModule`), rendered to HTML with `react-dom/server` and read for what a person would see. The records are the
// REAL ones of two web jobs on the Starship SSB000004.1 (`genePrediction.real.json`) and the summaries of the four reports of the testkit
// (`genePrediction.summary.json`: invented values built by the real models: tests only). Nothing is drawn empty (decision 52): a section with nothing to
// list says so in a sentence, a dataset with no record says why, and nothing is drawn for a download the server did not list. The one thing stood
// in for is the BgcDataContext (the fetching provider does not run on a server).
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
const real = JSON.parse(fs.readFileSync(path.join(here, 'genePrediction.real.json'), 'utf-8'));
const golden = JSON.parse(fs.readFileSync(path.join(here, 'genePrediction.summary.json'), 'utf-8'));
// T766: the summary of the REAL report of the Starship SSB000429.1 (strategy combined, EBC workstation, 2026-11-07): tests/fixtures/gene_prediction/make_tool_genes_fixture.py
const ssb = JSON.parse(fs.readFileSync(path.join(here, 'genePrediction.ssb000429.summary.json'), 'utf-8'));
const rawFiles = JSON.parse(fs.readFileSync(path.join(here, 'genePrediction.files.json'), 'utf-8'));
const rawOptions = JSON.parse(fs.readFileSync(path.join(here, 'genePrediction.options.json'), 'utf-8'));
const jobs = JSON.parse(fs.readFileSync(path.join(here, 'genePrediction.jobs.json'), 'utf-8'));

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

const contextOf = (sampleId, metadata, servedSampleId = sampleId) => ({
  report: { sample_id: sampleId, organism: 'Penicillium roqueforti', taxonomy: [], bgcs: [], tools_detected: [], metadata },
  servedSampleId,
  availableSamples: [],
  isLoading: false,
  setSelectedBgcId: () => {},
  loadSampleById: () => {},
});
const page = (context) => render('pages/GenePredictionPage.tsx', 'GenePredictionPage', { navigate: () => {} }, context);

describe('the Gene Prediction page shows the record of a real job and draws nothing empty (T553)', () => {
  it('draws every section for the real ticked job: status, facts, tools, the rejected rule, the host found, no curation event and the files section', async () => {
    const html = await page(contextOf('SSB000004.1', real.ticked.metadata));
    assert.deepStrictEqual(emptyComponents(html), []);
    const text = fullText(parseHtml(html));
    for (const expected of [
      'Step 0: Gene Prediction',
      'BGC Mining read this output: the genes below are the ones it mined.',
      '7 intact gene models kept.',
      'geneML alone',
      '1,192,580 bp',
      'non_representative_transcript',
      'Another transcript of gene GML000004 is its representative',
      'GCA_023141305.1 · ASM2314130v1 · Penicillium roqueforti · CBS 147310',
      "the assembly's genome package; JAKIKJ010000022.1:3,609-23,568 (plus strand); full-length identity 0.9991",
      'lift_indel',
      "Offline: no request was made to NCBI; 3 answers were read from the server's cache.",
    ]) {
      assert.ok(text.includes(expected), `the page says: ${expected}`);
    }
    // T630 (board decision 73): data first. A step that completed draws no status block, a record with no curation event draws no section and says nothing of it,
    // and no paragraph explains the step, the network use or the host-model meaning
    for (const removed of [
      'Gene Prediction status',
      'Complete',
      'The report holds no curation record',
      "Gene Prediction asks NCBI for the host genome's gene models while it runs",
      'Curation of the predictions',
      'Gene Prediction is opt-in: it runs only when its box is ticked',
      'was written before FunSuite recorded them',
    ]) {
      assert.ok(!text.includes(removed), `the page no longer says: ${removed}`);
    }
    // the BGC page of a Starship may be empty: the page needs no BGC
    assert.ok(!text.includes('No Consolidated Dataset Loaded') && !text.includes('no tool called a BGC'));
  });

  it('has real tables with a caption and scoped headers, and labelled scrolling regions', async () => {
    const html = await page(contextOf('SSB000004.1', real.ticked.metadata));
    assert.strictEqual((html.match(/<table/g) ?? []).length, 2);
    assert.strictEqual((html.match(/<caption/g) ?? []).length, 2);
    assert.ok(!/<th(?=[\s>])(?![^>]*scope=)/.test(html), 'every <th> declares a scope');
    assert.strictEqual((html.match(/role="region"/g) ?? []).length, 2);
    assert.ok(/aria-label="The tools of the strategy: role, state/.test(html));
    assert.ok(!/<button(?![^>]*type=)/.test(html), 'every button has a type');
  });

  it('prints, for the real SSB000429.1 report, how many genes each tool gave: the consensus, the projection, miniprot and the failed host run, and no "not applicable" (T766)', async () => {
    const tableOf = (html) => {
      const table = html.match(/<table[^>]*data-testid="step-zero-predictors"[\s\S]*?<\/table>/)[0];
      return [...table.matchAll(/<tr[^>]*>([\s\S]*?)<\/tr>/g)].map((row) => [...row[1].matchAll(/<t[hd][^>]*>([\s\S]*?)<\/t[hd]>/g)].map((cell) => cell[1].replace(/<[^>]+>/g, '').trim()));
    };
    const html = await page(contextOf('SSB000429.1', { gene_prediction: ssb, step_status: { gene_prediction: { level: ssb.status_level, method: 'funsuite-heuristic:step-status', unit: 'tool_run', summary: 'the SSB000429.1 report', tools: [] } } }));
    assert.deepStrictEqual(emptyComponents(html), []);
    const rows = tableOf(html);
    assert.deepStrictEqual(rows[0], ['Tool', 'Role', 'State', 'Models proposed', 'Genes kept', 'Method']); // no Version column (the review of 2026-11-08): the version is in the Method cell
    // by hand from the report: 80 kept genes; geneML 42 proposed and 34 kept ... TSEBRA 58 selected and 39 of the kept genes out of its consensus, 16 projected, 55 with an intact miniprot alignment
    assert.deepStrictEqual(
      rows.slice(1).map((row) => [row[0], row[1], row[2], row[3], row[4]]),
      [
        ['geneML', 'Gene predictor', 'Answered', '42', '34'],
        ['Tiberius', 'Gene predictor', 'Answered', '38', '23'],
        ['Vipsania', 'Gene predictor', 'Answered', '43', '25'],
        ['Helixer', 'Gene predictor', 'Answered', '62', '37'],
        ['ANNEVO', 'Gene predictor', 'Answered', '39', '23'],
        ['MetaEuk', 'Protein evidence', 'Answered', 'evidence only', 'evidence for miniprot'],
        ['miniprot', 'Protein evidence', 'Answered', 'evidence only', '55 supported'],
        ['TSEBRA', 'Consensus', 'Answered', '58', '39'],
        ['Related-species projection', 'Related-species projection', 'Answered', '16', '16'],
        ['Host-genome models (NCBI)', 'Host-genome models', 'Failed', 'no output', 'host run failed'],
        ['starfish (gene families)', 'Family finder', 'Answered', 'evidence only', 'family-locus evidence'],
        ['Pfam domain scan', 'Domain scan', 'Answered', 'evidence only', 'family-locus evidence'],
      ],
    );
    assert.ok(!html.includes('not applicable'), 'no tool is "not applicable"');
    assert.ok(/<caption class="sr-only">[^<]*resulted from it/.test(html), 'the caption says what the column counts');
  });

  it('prints the host-genome models of a run that used a host as "N from the host, M supported"', async () => {
    const predictors = ssb.predictors.map((p) => (p.tool === 'host_models' ? { ...p, state: 'answered', genes_called: 20, genes_kept: 3, genes_supported: 5 } : p));
    const html = await page(contextOf('SSB000429.1', { gene_prediction: { ...ssb, predictors, host_models: { ...ssb.host_models, status: 'used' } } }));
    assert.ok(fullText(parseHtml(html)).includes('3 from the host, 5 supported'));
    assert.deepStrictEqual(emptyComponents(html), []);
  });

  it('shows the files section as loading while the server has not answered, and the listing as downloads once it has', async () => {
    const html = await page(contextOf('SSB000004.1', real.ticked.metadata));
    assert.ok(fullText(parseHtml(html)).includes("Looking for Gene Prediction's files in this sample's results."));
    assert.ok(!/<a [^>]*download/.test(html), 'no file is offered before the server listed it');
    const card = await render(
      'components/genePrediction/GenePredictionFilesCard.tsx',
      'GenePredictionFilesCard',
      { sampleId: 'SSB000004.1', view: (await load('utils/genePredictionFiles.ts')).filesFromResponse(rawFiles), onRetry: () => {} },
      null,
    );
    assert.deepStrictEqual(emptyComponents(card), []);
    const links = [...card.matchAll(/<a href="([^"]+)" download/g)].map((m) => m[1]);
    assert.deepStrictEqual(links, ['genbank', 'gff3', 'proteins', 'rejected', 'report'].map((role) => `/api/results/gene-prediction-files?sample=SSB000004.1&amp;file=${role}`));
    const text = fullText(parseHtml(card));
    assert.ok(text.includes('SSB000004.1.gbk') && text.includes('(35.6 KiB)'));
  });

  it('says why there is no file to offer: the server\'s refusal in its own words, and a dataset opened from a file', async () => {
    const files = await load('utils/genePredictionFiles.ts');
    const refused = await render('components/genePrediction/GenePredictionFilesCard.tsx', 'GenePredictionFilesCard', { sampleId: 'S', view: files.filesFailed("Sample 'S' has no Gene Prediction files"), onRetry: () => {} }, null);
    assert.ok(fullText(parseHtml(refused)).includes("Sample 'S' has no Gene Prediction files") && refused.includes('role="alert"') && refused.includes('Ask the server again'));
    assert.ok(!/<a [^>]*download/.test(refused));
    const fromFile = await render('components/genePrediction/GenePredictionFilesCard.tsx', 'GenePredictionFilesCard', { sampleId: null, view: files.FILES_LOADING_VIEW, onRetry: () => {} }, null);
    assert.ok(fullText(parseHtml(fromFile)).includes('opened from a file') && !/<a [^>]*download/.test(fromFile));
  });

  it('draws the four reports of the testkit: a degraded one names the tool that failed, zero genes is a result, a failed step says Failed', async () => {
    for (const name of ['complete', 'degraded', 'zero_genes', 'failed']) {
      const metadata = { gene_prediction: golden[name], step_status: { gene_prediction: { level: golden[name].status_level, method: 'funsuite-heuristic:step-status', unit: 'tool_run', summary: `the ${name} report`, tools: [] } } };
      const html = await page(contextOf('SYN000001', metadata));
      assert.deepStrictEqual(emptyComponents(html), [], name);
    }
    const degraded = fullText(parseHtml(await page(contextOf('SYN', { gene_prediction: golden.degraded }))));
    assert.ok(degraded.includes('Failed'), 'the failed tool is a row that says Failed');
    const zero = fullText(parseHtml(await page(contextOf('SYN', { gene_prediction: golden.zero_genes }))));
    assert.ok(zero.includes('No gene was predicted (the report is flagged no_gene_predicted).'));
    const complete = fullText(parseHtml(await page(contextOf('SYN', { gene_prediction: golden.complete }))));
    assert.ok(complete.includes("Online: 1 request was made to NCBI and 1 answer was read from the server's cache."));
    assert.ok(complete.includes('Host model adopted where the consensus had none: 1'));
    assert.ok(complete.includes('2 genes cut by the end of the sequence (partial)'));
  });

  it('says it when BGC Mining did not read the output the record describes', async () => {
    const html = await page(contextOf('S', { gene_prediction: { ...golden.complete, read_by_bgc_mining: false } }));
    assert.ok(fullText(parseHtml(html)).includes('BGC Mining did not read this output'));
    assert.ok(!fullText(parseHtml(html)).includes('the genes below are the ones it mined'));
  });

  it('says why a dataset has no record: the unticked real job, a job that asked and a dataset that records nothing; no section, no table, no download', async () => {
    for (const [metadata, sentence] of [
      [real.unticked.metadata, 'did not run for this dataset: the job did not tick its box (the step is opt-in)'],
      [{ parameters: { gene_prediction: { requested: true, strategy: 'geneml', host_models: 'ncbi', offline: false, host_models_file: null, max_sequence_bp: 1 } } }, 'The job asked for Gene Prediction, but the dataset holds no Gene Prediction record'],
      [{}, 'This dataset records no Gene Prediction run.'],
    ]) {
      const html = await page(contextOf('SSB000004U', metadata));
      assert.deepStrictEqual(emptyComponents(html), []);
      const text = fullText(parseHtml(html));
      assert.ok(text.includes(sentence), sentence);
      assert.ok(!html.includes('<table') && !/<a [^>]*download/.test(html) && !text.includes('Tools of the strategy'));
      assert.ok(html.includes('data-testid="step-zero-absent"'));
    }
  });

  it('with no dataset loaded it is the page every step shows: the no-dataset screen', async () => {
    const html = await page({ ...contextOf('', {}), report: { sample_id: '', bgcs: [], metadata: undefined } });
    assert.ok(fullText(parseHtml(html)).includes('No'), 'a screen of its own');
    assert.ok(!html.includes('data-testid="gene-prediction-page"'));
  });

  it('draws opt-in Gene Prediction\'s note on the progress page only for a job that asked for it', async () => {
    const note = (request) => render('components/genePrediction/GenePredictionNotes.tsx', 'GenePredictionRequestNote', { request }, null);
    assert.strictEqual(await note(null), '');
    const asked = fullText(parseHtml(await note(jobs.ticked.gene_prediction)));
    assert.ok(asked.includes('Gene Prediction was requested for this job') && asked.includes('Strategy: geneml.') && asked.includes("offline: only the server's NCBI cache was read"), 'the real job record of the ticked job');
    const record = { requested: true, strategy: 'geneml', host_models: 'ncbi', offline: false, host_models_file: null, max_sequence_bp: 1192580, policy_version: '1.4.0' };
    const ncbi = fullText(parseHtml(await note(record)));
    assert.ok(ncbi.includes('Strategy: geneml.') && ncbi.includes('fetched from NCBI at run time') && ncbi.includes('This is the one place FunSuite downloads at run time'));
    const offline = fullText(parseHtml(await note({ ...record, host_models: 'offline', offline: true })));
    assert.ok(offline.includes("offline: only the server's NCBI cache was read") && !offline.includes('This is the one place FunSuite downloads at run time'), 'the note on the network only where the network is asked');
  });
});

describe('the options the launcher is told draw as one the person can choose from (T553, T559)', () => {
  it('lists the strategies that can run in the select, the default first and preselected; one that cannot run says why and is not offered', async () => {
    const launcher = await load('utils/genePredictionLauncher.ts');
    const options = launcher.readOptions(rawOptions);
    assert.deepStrictEqual(launcher.runnableStrategies(options).map((s) => s.id), ['combined', 'annevo', 'combined_evm', 'geneml', 'helixer', 'tiberius', 'vipsania']);
    assert.strictEqual(launcher.initialStrategy(options), 'combined');
    assert.strictEqual(launcher.defaultStrategyOption(options).reason, null);
    const older = launcher.readOptions({
      ...rawOptions,
      strategies: rawOptions.strategies.map((s) => (s.id === 'combined' ? { ...s, runnable: false, reason: "The strategy 'combined' has no runner (strategies that can run: geneml)." } : s)),
    });
    assert.ok(!launcher.runnableStrategies(older).some((s) => s.id === 'combined'));
    assert.strictEqual(launcher.initialStrategy(older), null);
    assert.ok(launcher.defaultStrategyOption(older).reason.includes('has no runner'));
  });
});
