import { describe, it, after } from 'node:test';
import assert from 'node:assert';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

import * as launcher from '../utils/genePredictionLauncher.ts';
import * as files from '../utils/genePredictionFiles.ts';
import { NETWORK_NOTE } from '../utils/genePrediction.ts';

// T553: the launcher's opt-in Gene Prediction box (`utils/genePredictionLauncher.ts`) and the downloads of the Gene Prediction page
// (`utils/genePredictionFiles.ts`). Both read what the server sends, so both are checked against the server's REAL answers, kept as
// `genePrediction.options.json` (`GET /api/pipeline/gene-prediction`) and `genePrediction.files.json` (`GET /api/results/gene-prediction-files`
// of a real web job on the Starship SSB000004.1; a Python test keeps the first equal to `gene_prediction_options()`), against hand-written cases
// and against mutants. The decisions pinned here: the box never picks a predictor for the person, the default is preselected only when the
// server says it can run, a limit is the server's number, and a file is offered because the server listed it.

const here = path.dirname(fileURLToPath(import.meta.url));
const repoRoot = path.resolve(here, '..', '..', '..');
const read = (...parts) => fs.readFileSync(path.join(repoRoot, ...parts), 'utf-8');
const rawOptions = JSON.parse(fs.readFileSync(path.join(here, 'genePrediction.options.json'), 'utf-8'));
const rawFiles = JSON.parse(fs.readFileSync(path.join(here, 'genePrediction.files.json'), 'utf-8'));
const jobModule = read('src', 'funsuite_bgc_np', 'server', 'gene_prediction_job.py');
const models = read('src', 'funsuite_bgc_np', 'consolidation', 'models.py');

// The server answers with `combined` runnable since T559; an older server (or one whose strategy has no runner) says it cannot, with its reason: both are handled.
const withCombinedRunnable = () => rawOptions;
const withCombinedUnrunnable = () => ({
  ...rawOptions,
  strategies: rawOptions.strategies.map((s) => (s.id === 'combined' ? { ...s, runnable: false, reason: "The strategy 'combined' has no runner (strategies that can run: geneml)." } : s)),
});
const AVAILABLE = (over = {}) => ({ gene_prediction: { geneml: { ready: true, errors: [] }, tiberius: { ready: true, errors: [] }, minimap2: { ready: true, errors: [] }, ...over } });

function launcherBattery(mod) {
  const wrong = [];
  const check = (name, fn) => {
    try {
      fn();
    } catch (error) {
      wrong.push(`${name}: ${String(error.message).split('\n')[0]}`);
    }
  };

  check('the server\'s options are read as sent: the limit, the strategies, the host modes, the upload bounds and the note', () => {
    const options = mod.readOptions(rawOptions);
    assert.strictEqual(options.maxSequenceBp, 1192580);
    assert.strictEqual(mod.limitWords(options), '1,192,580 bp');
    assert.strictEqual(mod.limitWords(mod.readOptions({ ...rawOptions, max_sequence_bp: 5000 })), '5,000 bp', 'the limit is the server\'s number, whatever it is');
    assert.strictEqual(options.defaultStrategy, 'combined');
    assert.deepStrictEqual(options.strategies.map((s) => [s.id, s.kind, s.runnable]), [['combined', 'default', true], ['annevo', 'single_predictor', true], ['combined_evm', 'variant', true], ['geneml', 'single_predictor', true], ['helixer', 'single_predictor', true], ['tiberius', 'single_predictor', true], ['vipsania', 'single_predictor', true]]);
    assert.ok(options.strategies[0].tools.includes('tsebra') && options.strategies.find((s) => s.id === 'combined_evm').tools.includes('evm'), 'the server lists the tools of each strategy');
    assert.deepStrictEqual(options.hostModes.map((m) => m.id), ['ncbi', 'offline', 'file', 'none']);
    assert.strictEqual(options.hostDefault, 'ncbi');
    assert.deepStrictEqual(options.uploadExtensions, ['.gff3', '.gff']);
    assert.strictEqual(options.maxUploadBytes, 268435456);
    assert.strictEqual(options.networkNote, NETWORK_NOTE);
    assert.deepStrictEqual(mod.runnableStrategies(options).map((s) => s.id), ['combined', 'annevo', 'combined_evm', 'geneml', 'helixer', 'tiberius', 'vipsania']);
    assert.strictEqual(options.strategies[0].reason, null);
  });

  check('an answer that is not the server\'s shape is an error naming what is missing, never a default', () => {
    for (const [what, bad] of [
      ['no limit', { ...rawOptions, max_sequence_bp: undefined }],
      ['a limit of 0', { ...rawOptions, max_sequence_bp: 0 }],
      ['no default', { ...rawOptions, default_strategy: undefined }],
      ['no strategies', { ...rawOptions, strategies: undefined }],
      ['a strategy with no runnable', { ...rawOptions, strategies: [{ id: 'x', label: 'X', kind: 'default' }] }],
      ['a strategy of another kind', { ...rawOptions, strategies: [{ id: 'x', label: 'X', kind: 'best', runnable: true }] }],
      ['an unknown host mode', { ...rawOptions, host_models: { ...rawOptions.host_models, modes: [{ id: 'ftp', label: 'x', help: '' }] } }],
      ['no host default', { ...rawOptions, host_models: { ...rawOptions.host_models, default: 'ftp' } }],
      ['no note', { ...rawOptions, network_note: undefined }],
      ['not an object', 'text'],
    ]) {
      assert.throws(() => mod.readOptions(bad), Error, `${what} is read`);
    }
  });

  check('the box preselects the default only when the server says it can run, and never picks a predictor for the person', () => {
    assert.strictEqual(mod.initialStrategy(mod.readOptions(rawOptions)), 'combined');
    assert.strictEqual(mod.initialStrategy(mod.readOptions(withCombinedUnrunnable())), null);
    const alone = { ...rawOptions, strategies: rawOptions.strategies.filter((s) => s.id === 'geneml') };
    assert.strictEqual(mod.initialStrategy(mod.readOptions(alone)), null);
    assert.strictEqual(mod.defaultStrategyOption(mod.readOptions(rawOptions)).id, 'combined');
  });

  check('no strategy chosen blocks the start and says why, with the default\'s own reason', () => {
    const options = mod.readOptions(withCombinedUnrunnable());
    const blocker = mod.launcherBlocker(options, AVAILABLE(), { strategy: null, hostMode: 'ncbi', hostFileName: null });
    assert.ok(blocker.startsWith(mod.NO_STRATEGY_CHOSEN));
    assert.ok(blocker.includes('The decided default combined cannot run') && blocker.includes('has no runner'));
    const ready = mod.readOptions(withCombinedRunnable());
    assert.ok(mod.launcherBlocker(ready, AVAILABLE(), { strategy: null, hostMode: 'ncbi', hostFileName: null }).startsWith(mod.NO_STRATEGY_CHOSEN));
    assert.strictEqual(mod.launcherBlocker(ready, null, { strategy: 'combined', hostMode: 'ncbi', hostFileName: null }), null);
  });

  check('a strategy the server did not list as runnable cannot be started', () => {
    const options = mod.readOptions(withCombinedUnrunnable());
    assert.ok(mod.launcherBlocker(options, AVAILABLE(), { strategy: 'combined', hostMode: 'none', hostFileName: null }).includes('cannot run on this server'));
    assert.ok(mod.launcherBlocker(options, AVAILABLE(), { strategy: 'nope', hostMode: 'none', hostFileName: null }).includes('cannot run on this server'));
  });

  check('a tool of the combined strategy that the server says is not ready blocks, naming it (the server lists the tools of each strategy)', () => {
    const options = mod.readOptions(rawOptions);
    const noTsebra = AVAILABLE({ tsebra: { ready: false, errors: ['The TSEBRA environment is not configured'] } });
    const blocked = mod.launcherBlocker(options, noTsebra, { strategy: 'combined', hostMode: 'none', hostFileName: null });
    assert.ok(blocked.includes('cannot run tsebra') && blocked.includes('funsuite setup --tools tsebra'));
    assert.strictEqual(mod.launcherBlocker(options, noTsebra, { strategy: 'combined_evm', hostMode: 'none', hostFileName: null }), null, 'EVidenceModeler does not need TSEBRA');
    assert.deepStrictEqual(mod.toolsOf({ strategy: 'combined_evm', hostMode: 'ncbi', hostFileName: null }, options.strategies).slice(-2), ['evm', 'minimap2']);
  });

  check('a host-model file that is not uploaded blocks; an uploaded one does not', () => {
    const options = mod.readOptions(rawOptions);
    assert.strictEqual(mod.launcherBlocker(options, AVAILABLE(), { strategy: 'geneml', hostMode: 'file', hostFileName: null }), mod.HOST_FILE_PENDING);
    assert.strictEqual(mod.launcherBlocker(options, AVAILABLE(), { strategy: 'geneml', hostMode: 'file', hostFileName: 'host.gff3' }), null);
  });

  check('a tool the server says is not ready blocks, naming the tool, the server\'s first error and the setup command; the host tool only when host models are asked', () => {
    const options = mod.readOptions(rawOptions);
    const noMinimap = AVAILABLE({ minimap2: { ready: false, errors: ['The minimap2 environment is not configured: x', 'second'] } });
    const blocked = mod.launcherBlocker(options, noMinimap, { strategy: 'geneml', hostMode: 'ncbi', hostFileName: null });
    assert.ok(blocked.includes('cannot run minimap2: The minimap2 environment is not configured: x') && blocked.includes("funsuite setup --tools minimap2") && !blocked.includes('second'));
    assert.strictEqual(mod.launcherBlocker(options, noMinimap, { strategy: 'geneml', hostMode: 'none', hostFileName: null }), null);
    const noGeneml = AVAILABLE({ geneml: { ready: false, errors: ['geneML helper environment not configured'] } });
    assert.ok(mod.launcherBlocker(options, noGeneml, { strategy: 'geneml', hostMode: 'none', hostFileName: null }).includes('cannot run geneml'));
    assert.strictEqual(mod.launcherBlocker(options, noGeneml, { strategy: 'tiberius', hostMode: 'none', hostFileName: null }), null);
    assert.strictEqual(mod.launcherBlocker(options, {}, { strategy: 'geneml', hostMode: 'ncbi', hostFileName: null }), null, 'a server that predates the check blocks nothing');
    assert.strictEqual(mod.launcherBlocker(null, AVAILABLE(), { strategy: null, hostMode: 'ncbi', hostFileName: null }), null);
  });

  check('the setup tools a choice needs', () => {
    assert.deepStrictEqual(mod.toolsOf({ strategy: 'geneml', hostMode: 'ncbi', hostFileName: null }), ['geneml', 'minimap2']);
    assert.deepStrictEqual(mod.toolsOf({ strategy: 'geneml', hostMode: 'none', hostFileName: null }), ['geneml']);
    assert.deepStrictEqual(mod.toolsOf({ strategy: null, hostMode: 'file', hostFileName: null }), ['minimap2']);
  });

  check('a FASTA alone is told it has no gene models; a GenBank, or a FASTA with its GFF3, is not', () => {
    assert.strictEqual(mod.fastaWithoutGff(['SSB.fasta']), true);
    assert.strictEqual(mod.fastaWithoutGff(['a.FNA']), true);
    assert.strictEqual(mod.fastaWithoutGff(['a.fa', 'a.gff3']), false);
    assert.strictEqual(mod.fastaWithoutGff(['a.gbk']), false);
    assert.strictEqual(mod.fastaWithoutGff([]), false);
    assert.ok(mod.FASTA_ALONE_NOTE.includes('Tick Gene Prediction'));
  });

  check('the launcher says that Gene Prediction always runs starfish on its six families, records a state for each locus and hands BGC Mining its run (T628, D1)', () => {
    const note = mod.STARFISH_WITH_STEP_0_NOTE;
    assert.ok(note.startsWith('Always on with Gene Prediction: it runs starfish on its six gene families'), note);
    for (const family of ['the YR captain family', 'DUF3723', 'FRE', 'MYB', 'NLR', 'PLP']) assert.ok(note.includes(family), family);
    assert.ok(note.includes('records a state for each family locus (intact, disrupted, truncated or remnant)'));
    assert.ok(note.endsWith('BGC Mining then skips starfish and reads this run.'));
    assert.ok(!/Step \d|opt-in|optional|may/i.test(note), 'no step number, and starfish is not optional here');
  });

  check('the sample name is held to the rule of the output files, as the server holds it', () => {
    for (const ok of ['SSB000004.1', 'NC_007194.1', 'a-b_c.1']) assert.strictEqual(mod.sampleNameProblem(ok), null, ok);
    for (const bad of ['my sample', 'S:1', 'naïve', '', 'a/b']) assert.ok(mod.sampleNameProblem(bad), bad);
  });

  check('the job\'s request is worded from the record and says the limit is the server\'s', () => {
    const lines = mod.requestLines({ strategy: 'geneml', host_models: 'offline', max_sequence_bp: 1192580 });
    assert.deepStrictEqual(lines, ['Strategy: geneml.', "Host-genome gene models: offline: only the server's NCBI cache was read.", "Size limit: 1,192,580 bp (the server's default; the web sets no threshold)."]);
    assert.ok(mod.requestLines({ strategy: 'geneml', host_models: 'file', host_models_file: 'host_models.gff3', max_sequence_bp: 5 })[1].includes('(host_models.gff3)'));
    assert.deepStrictEqual(mod.requestLines(null), []);
    assert.deepStrictEqual(Object.keys(mod.HOST_MODE_WORDS).sort(), ['file', 'none', 'ncbi', 'offline'].sort());
  });

  return wrong;
}

function filesBattery(mod) {
  const wrong = [];
  const check = (name, fn) => {
    try {
      fn();
    } catch (error) {
      wrong.push(`${name}: ${String(error.message).split('\n')[0]}`);
    }
  };
  check('the real listing is worded and every file keeps its role, name and size', () => {
    const view = mod.filesFromResponse(rawFiles);
    assert.strictEqual(view.state, 'listed');
    assert.strictEqual(view.dir, 'gene_prediction');
    assert.deepStrictEqual(view.files.map((f) => [f.role, f.name, f.label, f.bytes, f.size]), [
      ['genbank', 'SSB000004.1.gbk', 'Annotated GenBank', 36416, '35.6 KiB'],
      ['gff3', 'SSB000004.1.gff3', 'GFF3', 5722, '5.6 KiB'],
      ['proteins', 'SSB000004.1.faa', 'Protein FASTA', 3218, '3.1 KiB'],
      ['rejected', 'rejected_models.tsv', 'Rejected models', 296, '296 bytes'],
      ['report', 'gene_prediction.json', 'Report (JSON)', 19624, '19.2 KiB'],
    ]);
    assert.ok(view.files.every((f) => f.meaning.length > 20));
    assert.strictEqual(mod.filesFromResponse({ ...rawFiles, dir: 'elsewhere' }).dir, 'elsewhere', 'the directory is the server\'s');
  });
  check('an entry that is not what the server writes is left out, and a listing with nothing left is an error', () => {
    const view = mod.filesFromResponse({ ...rawFiles, files: [{ role: 'genbank', name: 'a.gbk', kind: 'Annotated GenBank', size_bytes: 5 }, { role: 'x' }, 7, { role: 'gff3', name: 'a.gff3', kind: 'GFF3', size_bytes: -1 }] });
    assert.deepStrictEqual(view.files.map((f) => f.role), ['genbank']);
    assert.strictEqual(mod.filesFromResponse({ ...rawFiles, files: [{ role: 'x' }] }).state, 'error');
    assert.strictEqual(mod.filesFromResponse({ files: 'x' }).state, 'error');
    assert.strictEqual(mod.filesFromResponse(null).state, 'error');
  });
  check('a role the page has no words for is listed with no invented meaning', () => {
    const view = mod.filesFromResponse({ ...rawFiles, files: [{ role: 'future', name: 'f.txt', kind: 'Future file', size_bytes: 1 }] });
    assert.strictEqual(view.files[0].meaning, '');
    assert.strictEqual(view.files[0].label, 'Future file');
  });
  check('the server\'s refusal is shown in its own words; a dataset opened from a file says so', () => {
    assert.strictEqual(mod.filesFailed('Sample \'S\' has no Gene Prediction files').note, "The server did not list Gene Prediction's files: Sample 'S' has no Gene Prediction files");
    assert.strictEqual(mod.filesFailed('  ').note, "The server did not list Gene Prediction's files.");
    assert.strictEqual(mod.FILES_NOT_SERVED_VIEW.state, 'not_served');
    assert.ok(mod.FILES_NOT_SERVED.includes('gene_prediction/') && mod.FILES_NOT_SERVED.includes('opened from a file'));
    assert.strictEqual(mod.FILES_LOADING_VIEW.state, 'loading');
  });
  check('the meanings name the five roles of the server\'s allow-list, and no other', () => {
    const server = read('src', 'funsuite_bgc_np', 'server', 'gene_prediction_files.py');
    const roles = [...server.slice(server.indexOf('FILE_ROLES')).matchAll(/^ {4}"([a-z0-9]+)": \(/gm)].map((m) => m[1]);
    assert.deepStrictEqual(Object.keys(mod.FILE_MEANINGS).sort(), roles.sort());
  });
  return wrong;
}

describe('The launcher\'s opt-in Gene Prediction box reads the server and blocks what would fail (T553)', () => {
  it('holds on the real module, against the server\'s real options', () => {
    assert.deepStrictEqual(launcherBattery(launcher), []);
  });

  it('keeps the host modes, the network note and the options in step with the server\'s own source', () => {
    const ids = [...jobModule.slice(jobModule.indexOf('HOST_MODE_NCBI = "ncbi"'), jobModule.indexOf('HOST_MODES:')).matchAll(/= "([a-z]+)"/g)].map((m) => m[1]);
    assert.deepStrictEqual(Object.keys(launcher.HOST_MODE_WORDS).sort(), ids.sort());
    assert.ok(rawOptions.network_note === NETWORK_NOTE);
    assert.ok(models.includes('GenePredictionHostSummary'));
  });

  it('has the server\'s options in step with `gene_prediction_options()`: this file is what GET /api/pipeline/gene-prediction answers today', () => {
    // the Python twin (tests/test_server_gene_prediction.py) compares the same file with the function's answer
    assert.deepStrictEqual(Object.keys(rawOptions).sort(), ['default_strategy', 'host_models', 'max_sequence_bp', 'network_note', 'step', 'strategies', 'title']);
  });
});

describe('Gene Prediction\'s files are offered because the server listed them (T553)', () => {
  it('holds on the real module, against a real listing', () => {
    assert.deepStrictEqual(filesBattery(files), []);
  });
});

describe('The batteries can fail: mutated copies of the two modules disagree with them (T553)', () => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'funsuite-geneprediction-launcher-'));
  for (const sibling of ['steps.ts', 'annotationExports.ts', 'genePrediction.ts']) {
    const from = path.join(here, '..', 'utils', sibling);
    fs.copyFileSync(from, path.join(dir, sibling));
  }
  after(() => fs.rmSync(dir, { recursive: true, force: true }));
  let n = 0;
  const loadFrom = async (file, from, to) => {
    const source = fs.readFileSync(path.join(here, '..', 'utils', file), 'utf-8');
    assert.ok(source.includes(from), `mutation anchor missing: ${from} (utils/${file} no longer has this shape)`);
    const copy = path.join(dir, `mutant-${n++}.ts`);
    fs.writeFileSync(copy, source.replace(from, to));
    return import(pathToFileURL(copy).href);
  };
  const LAUNCHER = [
    ['the default is preselected whether or not it can run', "return preferred !== undefined && preferred.runnable ? preferred.id : null;", "return preferred !== undefined ? preferred.id : null;"],
    ['a predictor is picked when no strategy is chosen', "return preferred !== undefined && preferred.runnable ? preferred.id : null;", "return preferred !== undefined && preferred.runnable ? preferred.id : (options.strategies.find((s) => s.runnable)?.id ?? null);"],
    ['no strategy chosen does not block', "if (choice.strategy === null) {", "if (false) {"],
    ['the default\'s reason is dropped', "const why = preferred !== null && !preferred.runnable && preferred.reason ? ` The decided default ${preferred.label} cannot run: ${preferred.reason}` : '';", "const why = '';"],
    ['a strategy that cannot run is let through', "if (chosen === undefined || !chosen.runnable) return", "if (chosen === undefined) return"],
    ['a missing host file does not block', "if (choice.hostMode === 'file' && choice.hostFileName === null) return HOST_FILE_PENDING;", ''],
    ['a tool that is not ready does not block', "if (state !== undefined && !state.ready) {", "if (false) {"],
    ['minimap2 is wanted with no host models', "...(choice.hostMode !== 'none' ? ['minimap2'] : [])", "...['minimap2']"],
    ['the limit is a number of the page', "export const limitWords = (options: GenePredictionOptions): string => `${options.maxSequenceBp.toLocaleString('en-US')} bp`;", "export const limitWords = (options: GenePredictionOptions): string => '1,192,580 bp';"],
    ['an options answer with no limit is read', "if (typeof limit !== 'number' || !Number.isInteger(limit) || limit < 1) throw", "if (false) throw"],
    ['a strategy with no runnable flag is read', "typeof item.runnable !== 'boolean' ||", ''],
    ['a FASTA with its GFF3 is told it has no gene models', "&& !has(['.gff', '.gff3'])", ''],
    ['starfish is said to be optional with Gene Prediction', "Always on with ${TITLE}: it runs starfish", "Optional with ${TITLE}: it runs starfish"],
    ['the states of a family locus are not named', "and records a state for each family locus (intact, disrupted, truncated or remnant). BGC Mining", "and records its loci. BGC Mining"],
    ['BGC Mining is said to run starfish again', "BGC Mining then skips starfish and reads this run.`;", "BGC Mining then runs starfish again.`;"],
    ['the sample name rule is dropped', "if (/^[A-Za-z0-9._-]+$/.test(sampleName)) return null;", "return null;"],
    ['the request line names no limit', "`Size limit: ${record.max_sequence_bp.toLocaleString('en-US')} bp (the server's default; the web sets no threshold).`", "'Size limit.'"],
  ];
  for (const [name, from, to] of LAUNCHER) {
    it(`notices (launcher): ${name}`, async () => {
      const mod = await loadFrom('genePredictionLauncher.ts', from, to);
      let found;
      try {
        found = launcherBattery(mod);
      } catch (error) {
        found = [`the checks stopped: ${error.message}`];
      }
      assert.ok(found.length > 0, `the mutant "${name}" passed every check`);
    });
  }
  const FILES = [
    ['an entry with no size is listed', "const bytes = whole(entry.size_bytes);\n    if (role === null || name === null || kind === null || bytes === null) continue;", "const bytes = whole(entry.size_bytes) ?? 0;\n    if (role === null || name === null || kind === null) continue;"],
    ['an empty listing is a listing', "if (files.length === 0) return filesFailed('the answer lists no file');", ''],
    ['a file is offered with a made-up meaning', "meaning: FILE_MEANINGS[role] ?? ''", "meaning: FILE_MEANINGS[role] ?? 'The file.'"],
    ['the server\'s reason is dropped', "return { state: 'error', note: why === '' ? FILES_FAILED.replace(/:$/, '.') : `${FILES_FAILED} ${why}` };", "return { state: 'error', note: FILES_FAILED };"],
    ['a refusal with no reason has no full stop', "FILES_FAILED.replace(/:$/, '.')", "FILES_FAILED"],
    ['the directory is invented', "dir: text(payload.dir) ?? FILES_DIR", "dir: FILES_DIR"],
  ];
  for (const [name, from, to] of FILES) {
    it(`notices (files): ${name}`, async () => {
      const mod = await loadFrom('genePredictionFiles.ts', from, to);
      let found;
      try {
        found = filesBattery(mod);
      } catch (error) {
        found = [`the checks stopped: ${error.message}`];
      }
      assert.ok(found.length > 0, `the mutant "${name}" passed every check`);
    });
  }
});
