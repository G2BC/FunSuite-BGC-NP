import { describe, it, after } from 'node:test';
import assert from 'node:assert';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

import * as names from '../utils/familyNames.ts';

// T791: `utils/familyNames.ts` is the ONE reader of `metadata.reconciliation.family_names`, the names of the families a gene or BGC summary cites. This file checks it four ways:
//   1. against the producer: the kinds and the six CAZy classes are the ones of `models.py` and `cazy_families.py`;
//   2. against a REAL record: `familyNames.records.json` is `metadata.reconciliation.family_names` of the kept *Fusarium avenaceum* run (GCA_012959155.1, 1,685 genes in 81 BGCs), made by
//      `tests/fixtures/annotation/family_names/make_family_names_fixture.py` from the kept evidence tables with the package's own `runner._reconcile`; its names equal the approved mock-ups' snapshot
//      (`docs/redesign/mockups/data/families_genome_fusarium.json`, read from the served evidence rows) and the counts of the card;
//   3. against hand-written cases: no record, an unnamed family, a subfamily and its family, a family list that InterPro has since deleted from;
//   4. against mutants: every rule is changed in a copy of the module, and the battery must notice.

const here = path.dirname(fileURLToPath(import.meta.url));
const repoRoot = path.resolve(here, '..', '..', '..');
const read = (...parts) => fs.readFileSync(path.join(repoRoot, ...parts), 'utf-8');
const record = JSON.parse(fs.readFileSync(path.join(here, 'familyNames.records.json'), 'utf-8'));
const models = read('src', 'funsuite_bgc_np', 'consolidation', 'models.py');
const types = read('web', 'src', 'types', 'bgc.ts');
const cazyFamilies = read('src', 'funsuite_bgc_np', 'bgc_annotate', 'cazy_families.py');
const mockup = JSON.parse(read('docs', 'redesign', 'mockups', 'data', 'families_genome_fusarium.json'));

const metadataOf = (families) => ({ reconciliation: { family_names: { method: 'funsuite-heuristic:family-names', rule_version: '1', families } } });
const entry = (id, kind, extra = {}) => ({ id, kind, name: null, source: null, release: null, parent: null, status: null, catalytic_type: null, clan: null, ...extra });
const real = { reconciliation: { family_names: record.family_names } };

/** Everything the battery expects of a copy of the module; returns the list of what it got wrong (empty for the real one). */
function battery(mod) {
  const wrong = [];
  const check = (name, fn) => {
    try {
      fn();
    } catch (error) {
      wrong.push(`${name}: ${error.message.split('\n')[0]}`);
    }
  };
  check('a named regulator family', () => {
    const view = mod.familyName(real, 'IPR001138');
    assert.deepStrictEqual([view.id, view.kind, view.name, view.note, view.recorded, view.release, view.source], ['IPR001138', 'tf_family', 'Zn(2)Cys(6) fungal-type DNA-binding domain', null, true, '110.0', 'funsuite-heuristic:tf-domain-list']);
  });
  check('a family InterPro has deleted says so', () => assert.strictEqual(mod.familyName(real, 'IPR007087').note, 'deleted from InterPro'));
  check('a current family has no note', () => assert.strictEqual(mod.familyName(real, 'IPR004827').note, null));
  check('an id the record has no entry for is shown by its id alone', () => {
    const view = mod.familyName(real, 'IPR999999');
    assert.deepStrictEqual([view.id, view.kind, view.name, view.note, view.parent, view.recorded], ['IPR999999', null, null, null, null, false]);
  });
  check('a dataset with no record is the id alone', () => {
    for (const metadata of [undefined, null, {}, { reconciliation: {} }, { reconciliation: { family_names: null } }, { reconciliation: { family_names: { families: 'x' } } }]) {
      assert.strictEqual(mod.familyName(metadata, 'IPR001138').recorded, false);
      assert.strictEqual(mod.hasFamilyNames(metadata), false);
    }
  });
  check('a P450 subfamily has no name of its own and its family has', () => {
    const view = mod.familyName(real, 'PTHR46300:SF2');
    assert.deepStrictEqual([view.kind, view.name, view.recorded, view.parent?.id, view.parent?.name], ['panther_family', null, true, 'PTHR46300', 'P450, PUTATIVE (EUROFUNG)-RELATED-RELATED']);
    assert.strictEqual(view.parent.parent, null);
  });
  check('a TCDB subfamily takes the name of its family from the parent', () => {
    const view = mod.familyName(real, '2.A.3.10');
    assert.deepStrictEqual([view.kind, view.name, view.parent?.id, view.parent?.name], ['tc_family', null, '2.A.3', 'The Amino Acid-Polyamine-Organocation (APC) Family']);
  });
  check('a MEROPS family carries its catalytic type and clan', () => {
    const view = mod.familyName(real, 'S08');
    assert.deepStrictEqual([view.catalyticType, view.clan, view.release, view.name], ['serine', 'SB', '12.5', 'subtilisin']);
  });
  check('a CAZy family has no name and its class has', () => {
    const view = mod.familyName(real, 'GT2');
    assert.deepStrictEqual([view.kind, view.name, view.parent?.id, view.parent?.name, view.parent?.kind], ['cazy_family', null, 'GT', 'Glycosyltransferases', 'cazy_class']);
  });
  check('a family is looked up in the kind the caller names', () => {
    const metadata = metadataOf([entry('PTHR1', 'tf_family', { name: 'a regulator family' }), entry('PTHR1', 'panther_family', { name: 'a P450 family' })]);
    assert.strictEqual(mod.familyName(metadata, 'PTHR1', 'panther_family').name, 'a P450 family');
    assert.strictEqual(mod.familyName(metadata, 'PTHR1', 'tf_family').name, 'a regulator family');
    assert.strictEqual(mod.familyName(metadata, 'PTHR1', 'tc_family').recorded, false);
    assert.strictEqual(mod.familyName(metadata, 'PTHR1').name, 'a regulator family', 'without a kind the first entry answers');
  });
  check('a malformed entry is ignored, the rest are read', () => {
    const metadata = metadataOf([null, 'x', {}, entry('A', 'not_a_kind'), { kind: 'tf_family' }, entry('B', 'tf_family', { name: '  ' }), entry('C', 'tf_family', { name: 'c' })]);
    assert.strictEqual(mod.familyName(metadata, 'B').name, null, 'a blank name is no name');
    assert.strictEqual(mod.familyName(metadata, 'B').recorded, true);
    assert.strictEqual(mod.familyName(metadata, 'C').name, 'c');
    assert.strictEqual(mod.familyName(metadata, 'A').recorded, false);
    assert.strictEqual(mod.hasFamilyNames(metadataOf([null, {}, entry('A', 'not_a_kind'), { kind: 'tf_family' }])), false, 'only a well-formed entry is a record');
  });
  check('the six CAZy classes come in the record\'s order with their names', () => {
    assert.deepStrictEqual(mod.cazyClasses(real).map((view) => [view.id, view.name]), [
      ['GH', 'Glycoside hydrolases'], ['GT', 'Glycosyltransferases'], ['PL', 'Polysaccharide lyases'], ['CE', 'Carbohydrate esterases'], ['AA', 'Auxiliary activities'], ['CBM', 'Carbohydrate-binding modules'],
    ]);
    assert.deepStrictEqual(mod.cazyClasses({}), []);
  });
  check('a parent that is not in the record is no parent, and a cycle ends', () => {
    assert.strictEqual(mod.familyName(metadataOf([entry('P:SF1', 'panther_family', { parent: 'P' })]), 'P:SF1').parent, null);
    const loop = metadataOf([entry('A', 'tc_family', { parent: 'B' }), entry('B', 'tc_family', { parent: 'A' })]);
    let view = mod.familyName(loop, 'A');
    let depth = 0;
    while (view.parent !== null) {
      view = view.parent;
      depth += 1;
    }
    assert.ok(depth <= 3, `a cycle of parents ends (depth ${depth})`);
  });
  check('the index is built once for a dataset and answers the same twice', () => {
    assert.strictEqual(mod.familyName(real, 'IPR001138').name, mod.familyName(real, 'IPR001138').name);
    assert.strictEqual(mod.hasFamilyNames(real), true);
  });
  return wrong;
}

describe('The names of the families a summary cites, from one reader (T791)', () => {
  it('the real module passes its own battery', () => {
    assert.deepStrictEqual(battery(names), []);
  });

  it('names the kinds models.py and bgc.ts name, and the six CAZy classes cazy_families.py names', () => {
    const python = [...(models.match(/\nFamilyNameKind = Literal\[([^\]]*)\]/)?.[1] ?? '').matchAll(/"([^"]+)"/g)].map((m) => m[1]);
    const typescript = [...(types.match(/export type FamilyNameKind =([^;]*);/)?.[1] ?? '').matchAll(/'([^']+)'/g)].map((m) => m[1]);
    assert.deepStrictEqual(python, typescript);
    assert.deepStrictEqual([...names.FAMILY_NAME_KINDS], python);
    const block = cazyFamilies.match(/CAZY_CLASS_NAMES: dict\[str, str\] = \{([^}]*)\}/)?.[1] ?? '';
    const classes = Object.fromEntries([...block.matchAll(/"([A-Z]+)": "([^"]+)"/g)].map((m) => [m[1], m[2]]));
    assert.deepStrictEqual(Object.keys(classes), ['GH', 'GT', 'PL', 'CE', 'AA', 'CBM']);
    assert.deepStrictEqual(names.cazyClasses(real).map((view) => [view.id, view.name]), Object.entries(classes));
    assert.match(read('docs', 'redesign', 'tools', 'build_sections.py'), /CAZY = \{"GH": "Glycoside hydrolases", "GT": "Glycosyltransferases", "PL": "Polysaccharide lyases", "CE": "Carbohydrate esterases", "AA": "Auxiliary activities", "CBM": "Carbohydrate-binding modules"\}/);
  });

  it('holds the real record of the kept Fusarium run: every entry is a kind of the contract, once', () => {
    const families = record.family_names.families;
    assert.strictEqual(families.length, 161); // T810: the 153 of T791 and the eight CAZy families the genes' lists cite (AA1, AA3, AA7, CE1, GH15, GH55, GH76, GH142)
    assert.strictEqual(new Set(families.map((e) => `${e.kind}\u0000${e.id}`)).size, families.length);
    for (const e of families) {
      assert.ok(names.FAMILY_NAME_KINDS.includes(e.kind), e.kind);
      assert.deepStrictEqual(Object.keys(e).sort(), ['catalytic_type', 'clan', 'id', 'kind', 'name', 'parent', 'release', 'source', 'status']);
      if (e.parent !== null) assert.ok(families.some((p) => p.id === e.parent), `${e.id}: its parent ${e.parent} is in the record`);
    }
    assert.strictEqual(record.family_names.method, 'funsuite-heuristic:family-names');
    assert.ok(!JSON.stringify(record.family_names).includes('HG530_'), 'no gene is in the block');
  });

  it('names the 17 regulator families of the clusters, one of them deleted from InterPro (the card)', () => {
    const ids = record.cited.bgcs.tf_families;
    assert.strictEqual(ids.length, 17);
    for (const id of ids) assert.ok(names.familyName(real, id, 'tf_family').name !== null, `${id} has a name`);
    assert.deepStrictEqual(ids.filter((id) => names.familyName(real, id).note !== null), ['IPR007087']);
    assert.strictEqual(names.familyName(real, 'IPR007087').name, 'Zinc finger, C2H2-type');
  });

  it('resolves the 48 P450s to 7 PANTHER families with names, the 31 peptidases to 19 MEROPS families of 5 catalytic types, the 13 glycosyltransferases to 6 GT families', () => {
    const p450 = record.cited.genes.cytochrome_p450;
    assert.strictEqual(Object.values(p450).reduce((a, b) => a + b, 0), 48);
    const families = new Set(Object.keys(p450).map((id) => (names.familyName(real, id).parent ?? names.familyName(real, id)).id));
    assert.strictEqual(families.size, 7);
    for (const id of families) assert.ok(names.familyName(real, id).name !== null, `${id} has a name`);
    const peptidases = record.cited.genes.peptidase;
    assert.strictEqual(Object.values(peptidases).reduce((a, b) => a + b, 0), 31);
    assert.strictEqual(Object.keys(peptidases).length, 19);
    assert.strictEqual(new Set(Object.keys(peptidases).map((id) => names.familyName(real, id).catalyticType)).size, 5);
    assert.deepStrictEqual(record.cited.genes.glycosyltransferase, { GT1: 5, GT2: 3, GT32: 2, GT21: 1, GT50: 1, GT8: 1 });
    for (const id of Object.keys(record.cited.genes.glycosyltransferase)) assert.strictEqual(names.familyName(real, id).parent.name, 'Glycosyltransferases');
  });

  it('names every TCDB family a cluster summary lists', () => {
    const ids = record.cited.bgcs.tc_families;
    assert.strictEqual(ids.length, 21);
    for (const id of ids) assert.ok(names.familyName(real, id, 'tc_family').name !== null, `${id} has a name`);
    for (const id of Object.keys(record.cited.genes.mfs_transporter ?? {})) assert.ok(names.familyName(real, id, 'tc_family').recorded, `${id} has an entry`);
  });

  it('equals the approved mock-up\'s snapshot of the served evidence rows, family by family', () => {
    const wrong = [];
    for (const [id, expected] of Object.entries(mockup.names)) {
      const view = names.familyName(real, id, 'tf_family');
      const note = expected.status === 'deleted' ? 'deleted from InterPro' : null;
      if (view.name !== expected.description || view.note !== note || view.release !== expected.interpro_release) wrong.push(`tf ${id}`);
    }
    for (const [id, expected] of Object.entries(mockup.panther_names)) {
      const view = names.familyName(real, id, 'panther_family');
      if (view.name !== expected.name || view.release !== expected.release) wrong.push(`panther ${id}`);
    }
    for (const [id, expected] of Object.entries(mockup.merops_families)) {
      const view = names.familyName(real, id, 'merops_family');
      if (view.catalyticType !== expected.catalytic_type || view.clan !== expected.clan || view.release !== expected.release) wrong.push(`merops ${id}`);
    }
    // the mock-up lists the TCDB family of every transporter row it saw; the record names the families a summary cites: those it names agree
    let compared = 0;
    for (const [id, name] of Object.entries(mockup.tc_names)) {
      const view = names.familyName(real, id, 'tc_family');
      if (!view.recorded) continue;
      compared += 1;
      if (view.name !== name) wrong.push(`tc ${id}`);
    }
    assert.deepStrictEqual(wrong, []);
    assert.ok(compared >= 20, `${compared} TCDB families compared`);
    assert.strictEqual(Object.keys(mockup.names).length, 18);
    assert.strictEqual(Object.keys(mockup.panther_names).length, 7);
    assert.strictEqual(Object.keys(mockup.merops_families).length, 19);
  });

  it('keeps the entry\'s source and release as the producer wrote them', () => {
    const tf = names.familyName(real, 'IPR001138');
    assert.deepStrictEqual([tf.source, tf.release], ['funsuite-heuristic:tf-domain-list', '110.0']);
    const tc = names.familyName(real, '2.A.1');
    assert.deepStrictEqual([tc.source, tc.release, tc.name], ['upstream:diamond@2.2.8', '2026-11-04', 'The Major Facilitator Superfamily (MFS)']);
    assert.deepStrictEqual([names.familyName(real, 'GH').source, names.familyName(real, 'GH').release], ['cazy.org (CAZy class names)', null]);
  });
});

describe('The battery can fail: mutated copies of utils/familyNames.ts disagree with it (T791)', () => {
  const source = fs.readFileSync(path.join(here, '..', 'utils', 'familyNames.ts'), 'utf-8');
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'funsuite-familynames-'));
  after(() => fs.rmSync(dir, { recursive: true, force: true }));
  let n = 0;
  const load = async (from, to) => {
    assert.ok(source.includes(from), `mutation anchor missing: ${from} (utils/familyNames.ts no longer has this shape)`);
    const file = path.join(dir, `mutant-${n++}.ts`);
    fs.writeFileSync(file, source.replace(from, to));
    return import(pathToFileURL(file).href);
  };
  const MUTANTS = [
    ['a deleted family is not said to be deleted', "note: entry.status === 'deleted' ? DELETED_FROM_INTERPRO : null,", 'note: null,'],
    ['a current family is said to be deleted', "note: entry.status === 'deleted' ? DELETED_FROM_INTERPRO : null,", 'note: entry.status !== null ? DELETED_FROM_INTERPRO : null,'],
    ['the note says something else', "export const DELETED_FROM_INTERPRO = 'deleted from InterPro';", "export const DELETED_FROM_INTERPRO = 'obsolete';"],
    ['a blank name is a name', "const text = (value: unknown): string | null => (typeof value === 'string' && value.trim() !== '' ? value : null);", "const text = (value: unknown): string | null => (typeof value === 'string' ? value : null);"],
    ['an id with no entry is given a made-up name', "return { id, kind: null, name: null, note: null,", "return { id, kind: null, name: id, note: null,"],
    ['an id with no entry is said to be recorded', "clan: null, source: null, release: null, recorded: false };", "clan: null, source: null, release: null, recorded: true };"],
    ['a family has no parent', "parent: parentEntry === undefined ? null : viewOf(index, parentEntry.id, parentEntry, depth + 1),", 'parent: null,'],
    ['a CAZy family looks for its parent among the families', "const parentKind: FamilyNameKind = entry.kind === 'cazy_family' ? 'cazy_class' : entry.kind;", 'const parentKind: FamilyNameKind = entry.kind;'],
    ['a cycle of parents does not end', 'entry.parent !== null && depth < 3 ?', 'entry.parent !== null && depth < 1000 ?'],
    ['the kind the caller names is ignored', "const entry = kind === undefined ? index.byId.get(id) : index.byKind.get(`${kind}\\u0000${id}`);", 'const entry = index.byId.get(id);'],
    ['an entry of an unknown kind is read', 'FAMILY_NAME_KINDS.find((candidate) => candidate === raw.kind);', "raw.kind as FamilyNameKind | undefined;"],
    ['an entry with no id is read', 'if (id === null || kind === undefined) return null;', 'if (kind === undefined) return null;'],
    ['the catalytic type is dropped', 'catalyticType: entry.catalytic_type,', 'catalyticType: null,'],
    ['the clan is dropped', 'clan: entry.clan,\n    source: entry.source,', 'clan: null,\n    source: entry.source,'],
    ['the source is dropped', 'source: entry.source,\n    release: entry.release,\n    recorded: true,', 'source: null,\n    release: entry.release,\n    recorded: true,'],
    ['the release is dropped', 'release: entry.release,\n    recorded: true,', 'release: null,\n    recorded: true,'],
    ['the first entry of an id is not kept', 'if (!built.byId.has(entry.id)) built.byId.set(entry.id, entry);', 'built.byId.set(entry.id, entry);'],
    ['the record is read when it is no list', 'Array.isArray(record.families) ? record.families : [];', 'record.families as unknown[];'],
    ['the record is read from another key', 'reconciliation.family_names : undefined;', 'reconciliation.family_name : undefined;'],
    ['the classes are not told apart', "entry.kind === 'cazy_class'", "entry.kind === 'cazy_family'"],
    ['a record with no entry is a record', 'return indexOf(metadata).size > 0;', 'return true;'],
  ];

  for (const [name, from, to] of MUTANTS) {
    it(`notices: ${name}`, async () => {
      const wrong = battery(await load(from, to));
      assert.ok(wrong.length > 0, `the battery must fail for "${name}"`);
    });
  }

  it('has at least 20 mutants', () => assert.ok(MUTANTS.length >= 20));
});
