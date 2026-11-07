// T454 (board decision 56 Q9.2): "complete" says only "no wildcard atom"; a structure without tailoring is a "core scaffold". The web reads the scope in ONE module
// (utils/structureCompleteness.ts) from REAL records: `structureScope.records.json` is BGC_008 of Af293 chromosome 6 as the real Chemical Structure, Chemical Classification and
// Bioactivity & Properties wrote it (read, not re-run), with the fields T454 adds made by the code that makes them (`tests/fixtures/structure_scope/build_web_records.py`:
// `structure_scope_for`, `carried_route`, `StructureCompleteness`). `older` is the report on disk before T454, `scoped` the same records as a run since T454 writes them and
// `fragment` a derived case with a wildcard atom. Pure: no rendering (the components are in structureScopeRender.test.mjs).
import { after, describe, it } from 'node:test';
import assert from 'node:assert';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

import {
  STRUCTURE_SCOPES,
  STRUCTURE_SCOPE_LABEL,
  STRUCTURE_SCOPE_MEANING,
  bgcStructureScope,
  partialStructure,
  structureScope,
  wildcardStatus,
} from '../utils/structureCompleteness.ts';

const here = path.dirname(fileURLToPath(import.meta.url));
const repoRoot = path.resolve(here, '..', '..', '..');
const records = JSON.parse(fs.readFileSync(path.join(here, 'structureScope.records.json'), 'utf-8'));
const clone = (value) => JSON.parse(JSON.stringify(value));
const python = fs.readFileSync(path.join(repoRoot, 'src', 'funsuite_bgc_np', 'structure_routing.py'), 'utf-8');
const models = fs.readFileSync(path.join(repoRoot, 'src', 'funsuite_bgc_np', 'consolidation', 'models.py'), 'utf-8');

describe('The scope is read from the record, never inferred (T454)', () => {
  it('a record written since T454 says it is a core scaffold, in the words of its subject', () => {
    const { scoped } = records;
    assert.strictEqual(scoped.structure_prediction.structure_scope, 'core_scaffold');
    for (const [record, subject, lead] of [
      [scoped.structure_prediction, 'structure', 'This structure is'],
      [scoped.structure_prediction, 'structures', 'These structures are'],
      [scoped.chemical_classification, 'classes', 'These classes are of'],
      [scoped.bioactivity_properties, 'properties', 'These properties are of'],
    ]) {
      const view = structureScope(record, subject);
      assert.ok(view, subject);
      assert.deepStrictEqual([view.scope, view.label], ['core_scaffold', 'Core scaffold']);
      assert.strictEqual(view.meaning, `${lead} the predicted core scaffold: no tailoring reaction is modelled, so it is not the final metabolite.`);
    }
  });

  it('a report written before T454 draws nothing and none is inferred from tailoring_modelled or from the SMILES', () => {
    const { older } = records;
    assert.strictEqual(older.structure_prediction.tailoring_modelled, false, 'the record carries the default that must not be read as a scope');
    assert.ok(older.structure_prediction.predicted_structure_smiles, 'and it holds a SMILES');
    for (const record of [older.structure_prediction, older.chemical_classification, older.bioactivity_properties]) {
      assert.strictEqual(structureScope(record, 'structure'), null);
    }
    assert.strictEqual(bgcStructureScope(older, 'structure'), null);
    assert.strictEqual(structureScope(null, 'structure'), null);
    assert.strictEqual(structureScope(undefined, 'classes'), null);
  });

  it('a scope of another spelling is not drawn or repaired', () => {
    for (const value of ['Core scaffold', 'scaffold', 'whole_metabolite', '', 3, true]) {
      assert.strictEqual(structureScope({ structure_scope: value }, 'structure'), null, String(value));
    }
    assert.strictEqual(structureScope({ structure_scope: null }, 'structure'), null);
  });

  it('a BGC takes the Chemical Structure scope first, then the one a later step carried', () => {
    const { scoped, older } = records;
    assert.strictEqual(bgcStructureScope(scoped, 'structure')?.scope, 'core_scaffold');
    const carriedOnly = clone(older);
    carriedOnly.chemical_classification.structure_scope = 'core_scaffold';
    assert.strictEqual(bgcStructureScope(carriedOnly, 'classes')?.scope, 'core_scaffold');
    const onlyBioactivity = clone(older);
    onlyBioactivity.bioactivity_properties.structure_scope = 'tailored_product';
    assert.strictEqual(bgcStructureScope(onlyBioactivity, 'properties')?.label, 'Tailored product');
    assert.strictEqual(bgcStructureScope(null, 'structure'), null);
  });

  it('the scope says nothing about the wildcard check and the check says nothing about the scope', () => {
    const { scoped, fragment } = records;
    assert.strictEqual(structureScope(fragment.structure_prediction, 'structure')?.scope, 'core_scaffold', 'a fragment is a fragment of a core scaffold');
    assert.strictEqual(wildcardStatus(fragment.structure_prediction.structure_completeness), 'has_wildcards');
    assert.strictEqual(wildcardStatus(scoped.structure_prediction.structure_completeness), 'no_wildcards');
    assert.ok(partialStructure(fragment.structure_prediction));
    assert.strictEqual(partialStructure(scoped.structure_prediction), null);
  });
});

describe('The wildcard check is read in its precise words, from either spelling (T454)', () => {
  it('a flag written before T454 has no wildcard_status and is read from its own status', () => {
    const old = records.older.structure_prediction.structure_completeness;
    assert.strictEqual(old.wildcard_status, undefined, 'the real older flag');
    assert.strictEqual(wildcardStatus(old), 'no_wildcards');
    assert.strictEqual(wildcardStatus({ ...old, status: 'partial', wildcard_atoms: 1 }), 'has_wildcards');
  });

  it('a flag written since carries both words, and the same answer', () => {
    const flag = records.scoped.structure_prediction.structure_completeness;
    assert.deepStrictEqual([flag.status, flag.wildcard_status], ['complete', 'no_wildcards']);
    assert.strictEqual(wildcardStatus(flag), 'no_wildcards');
    const fragment = records.fragment.structure_prediction.structure_completeness;
    assert.deepStrictEqual([fragment.status, fragment.wildcard_status], ['partial', 'has_wildcards']);
  });

  it('no flag, or a word of another spelling, is no status', () => {
    assert.strictEqual(wildcardStatus(null), null);
    assert.strictEqual(wildcardStatus(undefined), null);
    assert.strictEqual(wildcardStatus({ status: 'whole', wildcard_atoms: 0 }), null);
  });
});

describe('The words are the producer\'s (T454)', () => {
  it('the two scopes are the ones models.py declares, in its order', () => {
    const declared = models.match(/StructureScope = Literal\[([^\]]+)\]/);
    assert.ok(declared, 'models.py declares StructureScope');
    assert.deepStrictEqual([...declared[1].matchAll(/"(\w+)"/g)].map((m) => m[1]), [...STRUCTURE_SCOPES]);
    const status = models.match(/WildcardStatus = Literal\[([^\]]+)\]/);
    assert.deepStrictEqual([...status[1].matchAll(/"(\w+)"/g)].map((m) => m[1]), ['no_wildcards', 'has_wildcards']);
  });

  it('the label and the meaning of each scope are SCOPE_WORDS and SCOPE_MEANINGS of structure_routing.py', () => {
    const words = python.match(/SCOPE_WORDS: dict\[str, str\] = \{([^}]+)\}/);
    assert.ok(words, 'structure_routing.py has SCOPE_WORDS');
    assert.deepStrictEqual(
      Object.fromEntries([...words[1].matchAll(/SCOPE_(\w+): "([^"]+)"/g)].map((m) => [m[1].toLowerCase(), m[2]])),
      STRUCTURE_SCOPE_LABEL,
    );
    const meanings = python.match(/SCOPE_MEANINGS: dict\[str, str\] = \{([\s\S]+?)\n\}/);
    assert.ok(meanings, 'structure_routing.py has SCOPE_MEANINGS');
    assert.deepStrictEqual(
      Object.fromEntries([...meanings[1].matchAll(/SCOPE_(\w+): "([^"]+)"/g)].map((m) => [m[1].toLowerCase(), m[2]])),
      STRUCTURE_SCOPE_MEANING,
    );
  });

  it('the data dictionary and the guides say the scope and the words', () => {
    const dictionary = fs.readFileSync(path.join(repoRoot, 'docs', 'data_dictionary.md'), 'utf-8');
    for (const text of ['core_scaffold', 'tailored_product', 'wildcard_status', 'structure_scope_method', 'funsuite-heuristic:structure-scope']) {
      assert.ok(dictionary.includes(text), `docs/data_dictionary.md must say ${text}`);
    }
    for (const guide of ['chemical_structure.md', 'chemical_classification.md', 'bioactivity_properties.md']) {
      assert.match(fs.readFileSync(path.join(repoRoot, 'docs', guide), 'utf-8'), /core scaffold/, guide);
    }
  });
});

describe('Mutants of the reader are noticed (T454)', () => {
  const utils = path.join(here, '..', 'utils');
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'structurescope-'));
  after(() => fs.rmSync(dir, { recursive: true, force: true }));
  fs.copyFileSync(path.join(utils, 'structureCompleteness.ts'), path.join(dir, 'structureCompleteness.ts'));
  const source = fs.readFileSync(path.join(utils, 'structureCompleteness.ts'), 'utf-8');
  let n = 0;
  const load = async (from, to) => {
    assert.ok(source.includes(from), `mutation anchor missing: ${from} (utils/structureCompleteness.ts no longer has this shape)`);
    const file = path.join(dir, `mutant-${n++}.ts`);
    fs.writeFileSync(file, source.replace(from, to));
    return import(pathToFileURL(file).href);
  };
  const checks = (m) => {
    const wrong = [];
    if (m.structureScope(records.scoped.structure_prediction, 'structure')?.label !== 'Core scaffold') wrong.push('a scoped record says core scaffold');
    if (m.structureScope(records.older.structure_prediction, 'structure') !== null) wrong.push('an older record says nothing');
    if (m.structureScope({ structure_scope: 'whole_metabolite' }, 'structure') !== null) wrong.push('another spelling says nothing');
    if (m.structureScope(records.scoped.chemical_classification, 'classes')?.meaning !== 'These classes are of the predicted core scaffold: no tailoring reaction is modelled, so it is not the final metabolite.') wrong.push('the classes are said to be of the scaffold');
    if (m.structureScope(records.scoped.bioactivity_properties, 'properties')?.meaning.startsWith('These properties are of') !== true) wrong.push('the properties are said to be of the scaffold');
    if (m.bgcStructureScope(records.older, 'structure') !== null) wrong.push('an older BGC says nothing');
    const carried = clone(records.older);
    carried.chemical_classification.structure_scope = 'core_scaffold';
    if (m.bgcStructureScope(carried, 'classes')?.scope !== 'core_scaffold') wrong.push('a carried scope is found');
    if (m.wildcardStatus(records.older.structure_prediction.structure_completeness) !== 'no_wildcards') wrong.push('an older flag is read from its status');
    if (m.wildcardStatus({ ...records.older.structure_prediction.structure_completeness, status: 'partial', wildcard_atoms: 1 }) !== 'has_wildcards') wrong.push('an older partial flag is read from its status');
    if (m.wildcardStatus(records.fragment.structure_prediction.structure_completeness) !== 'has_wildcards') wrong.push('a fragment has wildcards');
    if (m.partialStructure(records.fragment.structure_prediction) === null) wrong.push('a fragment is partial');
    if (m.partialStructure(records.scoped.structure_prediction) !== null) wrong.push('a whole structure is not partial');
    if (m.partialStructure(records.older.structure_prediction) !== null) wrong.push('an older whole structure is not partial');
    return wrong;
  };

  it('is clean when unmutated', async () => {
    assert.deepStrictEqual(checks(await import(pathToFileURL(path.join(dir, 'structureCompleteness.ts')).href)), []);
  });

  const MUTANTS = [
    ['a record with no scope is read as a core scaffold', 'if (scope === undefined) return null;', "if (scope === undefined) return { scope: 'core_scaffold', label: STRUCTURE_SCOPE_LABEL.core_scaffold, meaning: STRUCTURE_SCOPE_MEANING.core_scaffold };"],
    ['a scope of another spelling is repaired', 'const scope = STRUCTURE_SCOPES.find((value) => value === record?.structure_scope);', "const scope = STRUCTURE_SCOPES.find((value) => value === record?.structure_scope) ?? (record?.structure_scope ? 'core_scaffold' : undefined);"],
    ['the classes are said to be of the structure', "classes: 'These classes are of',", "classes: 'This structure is',"],
    ['the properties lead is dropped', "properties: 'These properties are of',", "properties: 'Properties:',"],
    ['the meaning is cut', 'no tailoring reaction is modelled, so it is not the final metabolite', 'no tailoring reaction is modelled'],
    ['the label is another', "core_scaffold: 'Core scaffold',", "core_scaffold: 'Scaffold',"],
    ['the BGC reads the Chemical Structure record alone', '    structureScope(bgc?.structure_prediction, subject) ??\n    structureScope(bgc?.chemical_classification, subject) ??', '    structureScope(bgc?.structure_prediction, subject) ??\n    null ??'],
    ['an older flag has no wildcard word', "if (flag.status === 'partial') return 'has_wildcards';", 'if (flag.status === \'partial\') return null;'],
    ['a partial flag is not partial', "return flag && wildcardStatus(flag) === 'has_wildcards' ? flag : null;", "return flag && wildcardStatus(flag) === 'has_wildcards_x' ? flag : null;"],
    ['a whole structure is partial', "return flag && wildcardStatus(flag) === 'has_wildcards' ? flag : null;", "return flag && wildcardStatus(flag) !== null ? flag : null;"],
  ];
  for (const [name, from, to] of MUTANTS) {
    it(`fails when ${name}`, async () => {
      const mutant = await load(from, to);
      assert.ok(checks(mutant).length > 0, `no check noticed: ${name}`);
    });
  }
});
