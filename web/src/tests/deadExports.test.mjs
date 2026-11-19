// T813: no export of web/src/utils/ is dead. A helper that no app file reads, that no live declaration of its own file uses and that no test of another
// helper names pins nothing: when the pages that called it went (T808), it and its battery went with them, and this test keeps the next one from staying.
// The scan is `deadExports.mjs` (read it for the rule); this file runs it over the real sources, checks the one list it keeps, and proves the scan can
// fail: a small tree written for the test (every way an export is read or not), and mutated copies of the scan itself.
import { describe, it, after } from 'node:test';
import assert from 'node:assert';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

import { findDeadExports, isOwnTest } from './deadExports.mjs';

const here = path.dirname(fileURLToPath(import.meta.url));
const srcDir = path.join(here, '..');

/**
 * The test files that are the battery of a helper under another name (`<helper>.test.mjs` and `<helper><More>.test.mjs` are its own by name): the helper
 * (the file of `utils/` without its extension) and the tests that exercise it, so an export only they read is dead like one only its own test reads.
 * A test that merely USES an export to build something else (a seam, a fixture, an oracle) is not listed: it keeps that export.
 */
const BATTERIES = {
  annotationRecord: ['annotateStates.test.mjs'], // the states of the annotators the dataset records (`bgcAnnotateStates` and its readers)
  bigscapeNetwork: ['resultStates.test.mjs'], // the BiG-SCAPE run and reference-family readers, run beside the result states of the pages
  dashboardGenes: ['starshipDashboard.test.mjs'], // the gene readers of the Starship dashboard are tested through its view
  geneColour: ['geneRole.test.mjs', 'annotationRecord.test.mjs'], // the role a gene shows: its battery is `geneRole`, and a block of the annotation battery
  knownCluster: ['mibigAnalogue.test.mjs', 'mibigBgcSearch.test.mjs'], // the known-cluster verdict: the analogue and the search status are its inputs
  rulesRoute: ['rulesDocument.test.mjs'], // the address of the rules page, tested with the rules document
  structureGallery: ['chemicalSpace.test.mjs'], // what the funnel counts as a structure
  toolStates: ['captainWords.test.mjs', 'miningStates.test.mjs'], // the BGC Mining section of `toolStates.ts` and its captain words
};

/**
 * Exports that stay although nothing reads them, each with its reason. Empty: a type used by the signature of a live function of its file is live without
 * an entry (the scan follows the file's own declarations), and a seam or an oracle another helper's test uses is read by that test.
 */
const ALLOWED = {};

describe('no export of web/src/utils/ is dead (T813)', () => {
  it('holds on the real sources: every export is read by the app, by a live declaration of its file or by a test of another helper', () => {
    const dead = findDeadExports({ srcDir, allow: ALLOWED, extraOwnTests: BATTERIES });
    assert.deepStrictEqual(
      dead.map((entry) => `${entry.file}:${entry.line} ${entry.name}${entry.ownTests.length > 0 ? ` (read only by ${entry.ownTests.join(', ')})` : ''}`),
      [],
      'delete the export and the tests that only pin it, or make it a thing something reads',
    );
  });

  it('keeps no entry that names nothing: each battery is a test file that loads its helper, each allowed export exists', () => {
    for (const [helper, tests] of Object.entries(BATTERIES)) {
      assert.ok(fs.existsSync(path.join(srcDir, 'utils', `${helper}.ts`)), `utils/${helper}.ts exists`);
      for (const test of tests) {
        const file = path.join(here, test);
        assert.ok(fs.existsSync(file), `${test} exists`);
        assert.ok(fs.readFileSync(file, 'utf8').includes(`utils/${helper}`), `${test} loads utils/${helper}`);
        assert.strictEqual(isOwnTest(file, path.join(srcDir, 'utils', `${helper}.ts`)), false, `${test} is listed only because its name does not say it`);
      }
    }
    for (const key of Object.keys(ALLOWED)) assert.ok(fs.existsSync(path.join(srcDir, key.split(':')[0])), key);
  });
});

// ---- the scan can fail: a small tree with every way an export is read, or not ----------------------------------------------------------------------------

const FILES = {
  'utils/alpha.ts': `
    // NOBODY is named in this comment and in the string below: neither is a reader
    export const WORD_ONLY = 'NOBODY';
    export const USED = 1;
    export const NOBODY = 2;
    export const ONLY_OWN_TEST = 3;
    export const ONLY_RENDER_TWIN = 4;
    export const OTHER_TEST_USES = 5;
    export const IMPORTED_NOT_USED = 6;
    export const CHAIN_ROOT = (): number => CHAIN_LEAF + 1;
    export const CHAIN_LEAF = 7;
    export type Shape = { a: number };
    export type Unused = { b: number };
    export const LIVE_ROOT = (): Shape => ({ a: LIVE_LEAF });
    export const LIVE_LEAF = 8;
    export const NS_READ = 9;
    export const NS_UNREAD = 10;
    export const LOADED_BY_PATH = 11;
    export const SSR_LOADED = 12;
    export const SIBLING_ONLY = 13;
    export const ONLY_A_LONGER_NAME = 14;
    export const ALLOWED_DEAD = 15;
    export const IMPORT_AS = 16;
    export function declared(): number {
      return 17;
    }
  `,
  'utils/barrel.ts': `
    export { USED as USED_AGAIN } from './alpha';
  `,
  'components/App.tsx': `
    import { USED, LIVE_ROOT, IMPORT_AS as renamed } from '../utils/alpha';
    export const App = () => [USED, LIVE_ROOT(), renamed];
  `,
  'components/Ns.tsx': `
    import * as alpha from '../utils/alpha';
    export const Ns = () => alpha.NS_READ;
  `,
  'tests/alpha.test.mjs': `
    import { ONLY_OWN_TEST } from '../utils/alpha.ts';
    ONLY_OWN_TEST;
  `,
  'tests/alphaRender.test.mjs': `
    import { ONLY_RENDER_TWIN } from '../utils/alpha.ts';
    ONLY_RENDER_TWIN;
  `,
  'tests/alphabet.test.mjs': `
    import { ONLY_A_LONGER_NAME } from '../utils/alpha.ts';
    ONLY_A_LONGER_NAME;
  `,
  'tests/beta.test.mjs': `
    import { OTHER_TEST_USES, IMPORTED_NOT_USED } from '../utils/alpha.ts';
    // IMPORTED_NOT_USED is imported above and never used: its name in this comment and in the string below is no use
    const label = 'IMPORTED_NOT_USED';
    OTHER_TEST_USES;
  `,
  'tests/gamma.test.mjs': `
    const load = async (name) => import('../' + name);
    const { LOADED_BY_PATH } = await load('utils/alpha.ts');
    LOADED_BY_PATH;
    const mod = await server.ssrLoadModule('/src/utils/alpha.ts');
    mod.SSR_LOADED;
  `,
  'tests/sibling.test.mjs': `
    import * as alpha from '../utils/alpha.ts';
    alpha.SIBLING_ONLY;
  `,
};

function makeTree() {
  const root = fs.mkdtempSync(path.join(os.tmpdir(), 'funsuite-deadexports-'));
  const srcRoot = path.join(root, 'src');
  for (const [name, text] of Object.entries(FILES)) {
    const file = path.join(srcRoot, name);
    fs.mkdirSync(path.dirname(file), { recursive: true });
    fs.writeFileSync(file, text);
  }
  return { root, srcRoot };
}

const names = (dead) => dead.map((entry) => `${entry.file}:${entry.name}`).sort();

describe('the scan can fail: a small tree with every way an export is read, or not (T813)', () => {
  const tree = makeTree();
  after(() => fs.rmSync(tree.root, { recursive: true, force: true }));
  const scan = (options = {}) => findDeadExports({ srcDir: tree.srcRoot, ...options });

  it('finds the exports nothing reads, and none that something reads', () => {
    assert.deepStrictEqual(names(scan()), [
      'utils/alpha.ts:ALLOWED_DEAD',
      'utils/alpha.ts:CHAIN_LEAF',
      'utils/alpha.ts:CHAIN_ROOT',
      'utils/alpha.ts:IMPORTED_NOT_USED',
      'utils/alpha.ts:NOBODY',
      'utils/alpha.ts:NS_UNREAD',
      'utils/alpha.ts:ONLY_OWN_TEST',
      'utils/alpha.ts:ONLY_RENDER_TWIN',
      'utils/alpha.ts:Unused',
      'utils/alpha.ts:WORD_ONLY',
      'utils/alpha.ts:declared',
      'utils/barrel.ts:USED_AGAIN',
    ]);
  });

  it('reads an app import (renamed or not), a namespace import, a test of another helper and a module a test loads by path', () => {
    const dead = new Set(names(scan()));
    for (const live of ['USED', 'IMPORT_AS', 'NS_READ', 'OTHER_TEST_USES', 'LOADED_BY_PATH', 'SSR_LOADED', 'ONLY_A_LONGER_NAME']) assert.ok(!dead.has(`utils/alpha.ts:${live}`), live);
  });

  it('follows a file\'s own declarations: a leaf read by a live export is live, one read only by a dead export is dead, a type in a live signature is live', () => {
    const dead = new Set(names(scan()));
    assert.ok(!dead.has('utils/alpha.ts:LIVE_LEAF') && !dead.has('utils/alpha.ts:Shape') && !dead.has('utils/alpha.ts:LIVE_ROOT'));
    assert.ok(dead.has('utils/alpha.ts:CHAIN_ROOT') && dead.has('utils/alpha.ts:CHAIN_LEAF'));
  });

  it('counts a test of the helper by its name (`alpha`, `alphaRender`) and not a test whose name only begins with it (`alphabet`)', () => {
    const own = Object.fromEntries(scan().map((entry) => [entry.name, entry.ownTests]));
    assert.deepStrictEqual(own.ONLY_OWN_TEST, ['tests/alpha.test.mjs']);
    assert.deepStrictEqual(own.ONLY_RENDER_TWIN, ['tests/alphaRender.test.mjs']);
    assert.ok(!('ONLY_A_LONGER_NAME' in own));
  });

  it('takes a battery listed under another name as the helper\'s own, and an allowed export out of the list', () => {
    assert.ok(!names(scan()).includes('utils/alpha.ts:SIBLING_ONLY'), 'a test of another name reads it: live');
    assert.ok(names(scan({ extraOwnTests: { alpha: ['sibling.test.mjs'] } })).includes('utils/alpha.ts:SIBLING_ONLY'));
    assert.ok(!names(scan({ allow: { 'utils/alpha.ts:ALLOWED_DEAD': 'a reason' } })).includes('utils/alpha.ts:ALLOWED_DEAD'));
  });

  it('gives a line for each dead export', () => {
    const entry = scan().find((e) => e.name === 'NOBODY');
    assert.strictEqual(entry.line, 5);
    assert.strictEqual(entry.kind, 'variable');
    assert.strictEqual(scan().find((e) => e.name === 'Unused').kind, 'type');
    assert.strictEqual(scan().find((e) => e.name === 'USED_AGAIN').kind, 'reexport');
  });
});

describe('mutated copies of the scan disagree with the small tree (T813)', () => {
  const tree = makeTree();
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'funsuite-deadexports-mutant-'));
  after(() => {
    fs.rmSync(tree.root, { recursive: true, force: true });
    fs.rmSync(dir, { recursive: true, force: true });
  });
  // a copy next to nothing: `typescript` is found from the real file's place
  const realUrl = pathToFileURL(path.join(here, 'deadExports.mjs')).href;
  const source = fs.readFileSync(path.join(here, 'deadExports.mjs'), 'utf8').replace('createRequire(import.meta.url)', `createRequire(${JSON.stringify(realUrl)})`);
  let n = 0;
  const load = async (from, to) => {
    assert.ok(source.includes(from), `mutation anchor missing: ${from}`);
    const file = path.join(dir, `scan-mutant-${n++}.mjs`);
    fs.writeFileSync(file, source.replace(from, to));
    return import(pathToFileURL(file).href);
  };
  const expected = names(findDeadExports({ srcDir: tree.srcRoot }));
  const MUTANTS = [
    ['an import nothing uses is a reader', '&& usesImport(sourceOf(reader), entry.name)', ''],
    ['a word in a string is a reader', 'if (ts.isIdentifier(node)) counts.set(node.text,', 'if (ts.isIdentifier(node) || ts.isStringLiteral(node)) counts.set(node.text,'],
    ['a test of the helper itself is another helper\'s', 'return true;\n  return (extraOwnTests', 'return false;\n  return (extraOwnTests'],
    ['a test whose name only begins with the helper\'s is its own', '/^[A-Z.]/.test(test.slice(helper.length))', 'true'],
    ['a declaration of the file keeps nothing alive', 'for (const used of identifiersIn(declarations.get(name))) if (used !== name) mark(used);', ''],
    ['a re-export is no export', "out.push({ name: element.name.text, kind: 'reexport', node: element });", ''],
    ['a module a test loads by path is no load', "if (module && !taken.has(module)) take(module, '*');", ''],
    ['a namespace import reads every name', "taken === '*' ? identifierCount(sourceOf(reader), entry.name) > 0", "taken === '*' ? true"],
  ];
  for (const [name, from, to] of MUTANTS) {
    it(`fails when ${name}`, async () => {
      let found;
      try {
        const mutant = await load(from, to);
        found = names(mutant.findDeadExports({ srcDir: tree.srcRoot }));
      } catch {
        found = ['the mutant does not run'];
      }
      assert.notDeepStrictEqual(found, expected, `the scan did not notice: ${name}`);
    });
  }
});
