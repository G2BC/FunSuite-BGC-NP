import { after, describe, it } from 'node:test';
import assert from 'node:assert';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

import * as exportsView from '../utils/annotationExports.ts';

// T368 (board decision 51): `utils/annotationExports.ts` words the listing of BGC Annotate's annotated exports
// (`GET /api/results/annotation-exports`, data dictionary §8.N): the TSV, GFF3 and GenBank files that carry the summaries, since
// `consolidated/` stays as BGC Mining wrote it. This file checks it three ways:
//   1. against the real listing the server gave for NC_007199.1 (`annotationExports.listing.json`: 9 clusters, every default annotator),
//      every file worded and sized as a hand-written table says;
//   2. against hand-written cases: an entry the server does not write is left out and never guessed, a listing with nothing left is an
//      error and not an empty list, a refusal is the server's own words, the sizes at their edges;
//   3. against mutants: each rule is changed in a copy of the module, and the battery must notice.

const here = path.dirname(fileURLToPath(import.meta.url));
const src = path.resolve(here, '..');
const LISTING = JSON.parse(fs.readFileSync(path.join(here, 'annotationExports.listing.json'), 'utf-8'));
const clone = (value) => JSON.parse(JSON.stringify(value));

/** Checks of a copy of the module (the real one, or a mutant): the list of what is wrong, empty when nothing is. */
function findings(mod) {
  const found = [];
  const check = (what, actual, expected) => {
    if (JSON.stringify(actual) !== JSON.stringify(expected)) found.push(`${what}: ${JSON.stringify(actual)}, expected ${JSON.stringify(expected)}`);
  };
  // 1. the real listing
  const view = mod.exportsFromResponse(LISTING);
  check('the state', view.state, 'listed');
  check('the directory', view.dir, 'bgc_annotate/exports');
  check('the flat files, in the server\'s order', view.files.map((f) => [f.file, f.base, f.label, f.size]), [
    ['fungi_bgc_annotated.tsv', 'fungi_bgc_annotated.tsv', 'BGC table (TSV)', '4.6 KiB'],
    ['fungi_bgc_annotated.gff3', 'fungi_bgc_annotated.gff3', 'GFF3', '112.3 KiB'],
    ['fungi_bgc_annotated_genes.tsv', 'fungi_bgc_annotated_genes.tsv', 'Gene table (TSV)', '130.1 KiB'],
  ]);
  check('nine clusters, one GenBank each, the file asked for and the name it is saved as', view.genbank.map((f) => [f.file, f.base, f.bgcId]).slice(0, 2), [
    ['clusters/BGC_001_NC_007199.1.gbk', 'BGC_001_NC_007199.1.gbk', 'BGC_001_NC_007199.1'],
    ['clusters/BGC_002_NC_007199.1.gbk', 'BGC_002_NC_007199.1.gbk', 'BGC_002_NC_007199.1'],
  ]);
  check('the number of GenBank files', view.genbank.length, 9);
  check('every file is in the total', view.bytes, LISTING.files.reduce((s, f) => s + f.size_bytes, 0) + LISTING.genbank.reduce((s, f) => s + f.size_bytes, 0));
  check('the archive is the server\'s name', view.archive, 'exports.zip');
  check('a flat file holds no cluster', view.files.map((f) => f.bgcId), [null, null, null]);
  check('the meanings name the consolidated file each is a copy of', [
    view.files[0].meaning.includes('consolidated/fungi_bgc_consolidated.tsv'),
    view.files[1].meaning.includes('consolidated/fungi_bgc_consolidated.gff3'),
    view.genbank[0].meaning.includes('consolidated/fungi_bgc_consolidated.gbk'),
  ], [true, true, true]);
  check('a cluster\'s GenBank', mod.genbankOf(view, 'BGC_002_NC_007199.1')?.file, 'clusters/BGC_002_NC_007199.1.gbk');
  check('a cluster with none', mod.genbankOf(view, 'BGC_099_other'), null);
  check('a state that is no listing has none', mod.genbankOf(mod.EXPORTS_LOADING_VIEW, 'BGC_002_NC_007199.1'), null);
  // the curated compounds table (T601, on the server's allow-list since T627) is worded like the others
  const withCurated = clone(LISTING);
  withCurated.files.push({ name: 'fungi_bgc_curated_compounds.tsv', kind: 'compound_table', size_bytes: 2048 });
  check('the curated compounds table', mod.exportsFromResponse(withCurated).files.map((f) => [f.file, f.label, f.size]).slice(3), [['fungi_bgc_curated_compounds.tsv', 'Curated compounds (TSV)', '2.0 KiB']]);
  // 2. what the server does not write is left out, not guessed
  const dropped = clone(LISTING);
  dropped.files[0].kind = 'tsv';
  dropped.files[1].size_bytes = -1;
  dropped.files[2].name = '';
  dropped.genbank[0].bgc_id = '';
  dropped.genbank[1].size_bytes = 'big';
  dropped.genbank[2] = 7;
  const kept = mod.exportsFromResponse(dropped);
  check('an unknown kind, a negative size, no name, no cluster, a size that is no number and an entry that is no object are left out', [kept.files.length, kept.genbank.length], [0, 6]);
  const empty = clone(LISTING);
  empty.files = [];
  empty.genbank = [];
  check('a listing of nothing is an error, not an empty list', mod.exportsFromResponse(empty).state, 'error');
  const noArchive = clone(LISTING);
  delete noArchive.archive;
  check('a listing with no archive is an error', mod.exportsFromResponse(noArchive).state, 'error');
  for (const bad of [null, undefined, 'x', 3, [], {}, { files: [] }, { files: 'x', genbank: [] }, { files: [], genbank: {} }]) {
    check(`${JSON.stringify(bad)} is no listing`, mod.exportsFromResponse(bad).state, 'error');
  }
  // 3. the words of a refusal and of the states
  check('the server\'s words are kept', mod.exportsFailed('  BGC Annotate has not run on this sample  ').note, "The server did not list BGC Annotate's annotated exports: BGC Annotate has not run on this sample");
  check('no reason is still a sentence', mod.exportsFailed('   ').note, "The server did not list BGC Annotate's annotated exports.");
  check('loading', [mod.EXPORTS_LOADING_VIEW.state, mod.EXPORTS_LOADING_VIEW.note], ['loading', "Looking for BGC Annotate's annotated exports in this sample's results."]);
  check('a dataset opened from a file', [mod.EXPORTS_NOT_SERVED_VIEW.state, mod.EXPORTS_NOT_SERVED_VIEW.note.includes('bgc_annotate/exports/')], ['not_served', true]);
  // 4. sizes
  check('sizes', [0, 1, 2, 1023, 1024, 1536, 1048575, 1048576, 5 * 1048576 + 52429].map(mod.sizeWords), ['0 bytes', '1 byte', '2 bytes', '1023 bytes', '1.0 KiB', '1.5 KiB', '1024.0 KiB', '1.0 MiB', '5.1 MiB']);
  check('a size that is no size', [-1, Number.NaN, Number.POSITIVE_INFINITY].map(mod.sizeWords), ['size not recorded', 'size not recorded', 'size not recorded']);
  return found;
}

describe('BGC Annotate\'s annotated exports are worded from the server\'s listing (T368)', () => {
  it('holds on the real module: the real listing, the entries the server does not write, the refusals and the sizes', () => {
    assert.deepStrictEqual(findings(exportsView), []);
  });

  it('keeps the listing the fixture holds equal to the data contract (models.py, bgc.ts, the dictionary)', () => {
    assert.deepStrictEqual(Object.keys(LISTING), ['sample', 'dir', 'files', 'genbank', 'archive']);
    assert.deepStrictEqual(Object.keys(LISTING.files[0]), ['name', 'kind', 'size_bytes']);
    assert.deepStrictEqual(Object.keys(LISTING.genbank[0]), ['name', 'bgc_id', 'size_bytes']);
    assert.deepStrictEqual([...new Set(LISTING.files.map((f) => f.kind))], ['bgc_table', 'gff3', 'gene_table']);
    // the four kinds of the words are the four kinds of models.py (the real listing of NC_007199.1 predates the curated table: it holds three)
    const models = fs.readFileSync(path.join(here, '..', '..', '..', 'src', 'funsuite_bgc_np', 'consolidation', 'models.py'), 'utf-8');
    assert.match(models, /kind: Literal\["bgc_table", "gff3", "gene_table", "compound_table"\]/);
    assert.deepStrictEqual(Object.keys(exportsView.EXPORT_KIND_WORDS), ['bgc_table', 'gff3', 'gene_table', 'compound_table']);
    assert.deepStrictEqual(Object.keys(exportsView.EXPORT_KIND_MEANINGS), ['bgc_table', 'gff3', 'gene_table', 'compound_table']);
  });
});

describe('The battery can fail: mutated copies of utils/annotationExports.ts disagree with it (T368)', () => {
  const source = fs.readFileSync(path.join(src, 'utils', 'annotationExports.ts'), 'utf-8');
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'funsuite-annotationexports-'));
  after(() => fs.rmSync(dir, { recursive: true, force: true }));
  // the module imports ./steps.ts: a copy next to the mutant resolves it
  fs.copyFileSync(path.join(src, 'utils', 'steps.ts'), path.join(dir, 'steps.ts'));
  let n = 0;
  const load = async (from, to) => {
    assert.ok(source.includes(from), `mutation anchor missing: ${from} (utils/annotationExports.ts no longer has this shape)`);
    const file = path.join(dir, `mutant-${n++}.ts`);
    fs.writeFileSync(file, source.replace(from, to));
    return import(pathToFileURL(file).href);
  };
  const MUTANTS = [
    ['the directory is typed another way', "export const EXPORTS_DIR = 'bgc_annotate/exports';", "export const EXPORTS_DIR = 'exports';"],
    ['the listing\'s directory is ignored', "dir: text(payload.dir) ?? EXPORTS_DIR,", "dir: EXPORTS_DIR + '/',"],
    ['a kind has the wrong words', "gff3: 'GFF3',", "gff3: 'GFF',"],
    ['the BGC table loses the file it is a copy of', 'The annotated copy of consolidated/fungi_bgc_consolidated.tsv.', 'The annotated table.'],
    ['the GFF3 loses the file it is a copy of', 'The annotated copy of consolidated/fungi_bgc_consolidated.gff3.', 'The annotated GFF3.'],
    ['the GenBank loses the file it is a copy of', 'The annotated copy of consolidated/fungi_bgc_consolidated.gbk, a cluster at a time.', 'Annotated.'],
    ['a kind the page has no words for is kept', "(kind !== 'bgc_table' && kind !== 'gff3' && kind !== 'gene_table' && kind !== 'compound_table')", 'false'],
    ['a size that is not a size is kept', 'typeof value === \'number\' && Number.isFinite(value) && value >= 0 ? value : null', 'typeof value === \'number\' ? value : null'],
    ['a negative size is a size', "Number.isFinite(value) && value >= 0 ? value : null", "Number.isFinite(value) ? value : null"],
    ['a GenBank without its cluster is kept', 'if (file === null || bgcId === null || bytes === null) continue;', 'if (file === null || bytes === null) continue;'],
    ['a file without a name is kept', 'if (file === null || bytes === null || (kind', 'if (bytes === null || (kind'],
    ['the name it is saved as keeps its directory', "const baseOf = (file: string): string => file.slice(file.lastIndexOf('/') + 1);", 'const baseOf = (file: string): string => file;'],
    ['a listing of nothing is an empty list', "if (archive === null || files.length + genbank.length === 0) return exportsFailed('the answer lists no export');", 'if (archive === null) return exportsFailed(\'x\');'],
    ['a listing without an archive is fine', "if (archive === null || files.length", "if (files.length"],
    ['an answer that is not a listing is read', "if (!isObject(payload) || !Array.isArray(payload.files) || !Array.isArray(payload.genbank)) {", "if (!isObject(payload)) {"],
    ['the total counts the flat files only', '[...files, ...genbank].reduce(', '[...files].reduce('],
    ['a refusal drops the server\'s words', "`${EXPORTS_FAILED} ${why}`", 'EXPORTS_FAILED'],
    ['no reason is a hanging colon', "EXPORTS_FAILED.replace(/:$/, '.')", 'EXPORTS_FAILED'],
    ['a cluster is found by position', "view.genbank.find((entry) => entry.bgcId === bgcId) ?? null", 'view.genbank[0] ?? null'],
    ['a state that is no listing has a GenBank', "view.state === 'listed' ? (view.genbank", "view.state ? (view.genbank"],
    ['a KiB is 1000 bytes', "(bytes / 1024).toFixed(1)} KiB", "(bytes / 1000).toFixed(1)} KiB"],
    ['a MiB is 1000 KiB', "(bytes / (1024 * 1024)).toFixed(1)} MiB", "(bytes / (1000 * 1000)).toFixed(1)} MiB"],
    ['the KiB edge moves', 'if (bytes < 1024 * 1024) return', 'if (bytes < 1000 * 1000) return'],
    ['one byte is bytes', "${bytes === 1 ? 'byte' : 'bytes'}", "bytes"],
    ['a size that is no size is a number', "if (!Number.isFinite(bytes) || bytes < 0) return 'size not recorded';", ''],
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
