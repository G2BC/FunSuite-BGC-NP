import { describe, it, after } from 'node:test';
import assert from 'node:assert';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

import * as annotation from '../utils/annotationRecord.ts';
import * as names from '../utils/familyNames.ts';

// T810: a CAZyme records its catalytic family as its `subclass`, and `GeneAnnotation.cazy_families` lists every CAZy family the gene carries, the carbohydrate-binding modules included
// (the user's decision of 2026-11-18: "both catalytic family (GH, CE, PL or AA) AND CBM are important to be presented"). `utils/annotationRecord.ts` `cazyFamiliesView` is the ONE reader. This file
// checks it four ways:
//   1. against the producer: the field, its type and its dictionary row are in the three places, and the module class the reader tells apart is the one `cazy_families.py` writes;
//   2. against REAL records: `cazyFamilies.records.json` holds the summaries of the CAZymes (and of one gene with none) of the kept *Fusarium avenaceum* run (GCA_012959155.1, 1,685 genes in 81 BGCs),
//      made by `tests/fixtures/annotation/family_names/make_cazy_families_fixture.py` from the kept evidence tables with the package's own `runner._reconcile`; the four genes of the card are the oracle;
//   3. against hand-written cases: a list that is empty, null, absent, with blanks, with a module first;
//   4. against mutants: every rule is changed in a copy of the reader, and the battery must notice.

const here = path.dirname(fileURLToPath(import.meta.url));
const repoRoot = path.resolve(here, '..', '..', '..');
const read = (...parts) => fs.readFileSync(path.join(repoRoot, ...parts), 'utf-8');
const fixture = JSON.parse(fs.readFileSync(path.join(here, 'cazyFamilies.records.json'), 'utf-8'));
const familyRecord = JSON.parse(fs.readFileSync(path.join(here, 'familyNames.records.json'), 'utf-8'));
const real = { reconciliation: { family_names: familyRecord.family_names } };
const models = read('src', 'funsuite_bgc_np', 'consolidation', 'models.py');
const types = read('web', 'src', 'types', 'bgc.ts');
const dictionary = read('docs', 'data_dictionary.md');
const cazyFamiliesPy = read('src', 'funsuite_bgc_np', 'bgc_annotate', 'cazy_families.py');
const classMap = read('src', 'funsuite_bgc_np', 'resources', 'annotation_class_map.yaml');
const readerSource = fs.readFileSync(path.join(here, '..', 'utils', 'annotationRecord.ts'), 'utf-8');

const geneOf = (tag) => {
  const gene = fixture.genes.find((g) => g.locus_tag === tag);
  assert.ok(gene, `the fixture holds ${tag}`);
  return gene;
};
/** The gene as a page reads it: the record under a cluster summary that lists it (only the keys the reader needs). */
const viewOf = (summary) => {
  const bgc = { annotation: { tools_run: ['dbcan'], locus_tags: [summary.locus_tag] } };
  const found = annotation.geneAnnotation({ locus_tag: summary.locus_tag, annotation: summary }, bgc);
  assert.strictEqual(found.state, 'annotated');
  return found.gene;
};

/** Everything the battery expects of a copy of the reader; returns the list of what it got wrong (empty for the real one). */
function battery(view) {
  const wrong = [];
  const check = (name, fn) => {
    try {
      fn();
    } catch (error) {
      wrong.push(`${name}: ${error.message.split('\n')[0]}`);
    }
  };
  check('a catalytic family and its modules', () => assert.deepStrictEqual(view(['GH55', 'CBM50']), { state: 'families', all: ['GH55', 'CBM50'], catalytic: ['GH55'], modules: ['CBM50'] }));
  check('the order is the report\'s, never sorted', () => assert.deepStrictEqual(view(['GH16', 'CE4', 'GH5', 'CBM20', 'CBM1']).all, ['GH16', 'CE4', 'GH5', 'CBM20', 'CBM1']));
  check('every family that is no module is catalytic', () => assert.deepStrictEqual(view(['AA9', 'GT2', 'PL1', 'CBM13']).catalytic, ['AA9', 'GT2', 'PL1']));
  check('the modules are apart', () => assert.deepStrictEqual(view(['AA9', 'CBM1', 'CBM13']).modules, ['CBM1', 'CBM13']));
  check('an empty list is assessed and none', () => assert.deepStrictEqual(view([]), { state: 'families', all: [], catalytic: [], modules: [] }));
  check('null is not recorded', () => assert.strictEqual(view(null).state, 'not_recorded'));
  check('absent is not recorded', () => assert.strictEqual(view(undefined).state, 'not_recorded'));
  check('anything that is no list is not recorded', () => {
    for (const value of ['GH5', 5, {}, true]) assert.strictEqual(view(value).state, 'not_recorded');
  });
  check('not recorded lists nothing', () => assert.deepStrictEqual(view(null), { state: 'not_recorded', all: [], catalytic: [], modules: [] }));
  check('a blank or non-text family is no family', () => assert.deepStrictEqual(view(['GH5', '', ' ', null, 7, 'CBM1']).all, ['GH5', 'CBM1']));
  check('a family whose name only starts like a module is not one', () => assert.deepStrictEqual(view(['CBMX', 'CBM']).modules, []));
  return wrong;
}

describe('The CAZy families of a gene are read in one place (T810)', () => {
  it('equals the producer: the field, its type, its dictionary row and the module class', () => {
    assert.match(models, /cazy_families: list\[str\] \| None = None/);
    assert.match(types, /cazy_families\?: string\[\] \| null;/);
    assert.match(dictionary, /\| `cazy_families` \| `list\[string\] \\\| null` \| No \|/);
    assert.match(cazyFamiliesPy, /CAZY_MODULE_CLASS = "CBM"/);
    assert.match(readerSource, /!\/\^CBM\\d\/\.test\(family\)/, 'the reader tells the module class the producer writes');
    // the class map says which classes take the catalytic family and which fall back to the module
    assert.match(classMap, /id: carbohydrate_active_enzyme[\s\S]*?subclass_prefixes: \[GH, CE, PL\][^\n]*\n\s+subclass_fallback_prefixes: \[CBM\]/);
    assert.match(classMap, /id: cazy_auxiliary_activity[\s\S]*?subclass_prefixes: \[AA\][^\n]*\n\s+subclass_fallback_prefixes: \[CBM\]/);
  });

  it('passes the hand-written battery', () => assert.deepStrictEqual(battery(annotation.cazyFamiliesView), []));

  it('holds the real summaries of the kept Fusarium avenaceum run: 76 genes with a family, 52 CAZymes of a CAZy class, one gene with none', () => {
    assert.strictEqual(fixture.genes.length, 77);
    assert.strictEqual(fixture.genes.filter((g) => g.cazy_families.length > 0).length, 76);
    assert.strictEqual(fixture.genes.filter((g) => ['carbohydrate_active_enzyme', 'cazy_auxiliary_activity', 'glycosyltransferase'].includes(g.protein_class)).length, 52);
    assert.strictEqual(fixture.genes.filter((g) => g.cazy_families.length === 0).length, 1);
  });

  it('gives the four genes of the card their catalytic family and both families', () => {
    for (const [tag, subclass, families] of [
      ['HG530_001462', 'CE1', ['CE1', 'CBM1']],
      ['HG530_003977', 'GH55', ['GH55', 'CBM50']],
      ['HG530_006912', 'GH15', ['GH15', 'CBM20']],
      ['HG530_015202', 'GH142', ['GH142', 'CBM13']],
    ]) {
      const gene = geneOf(tag);
      assert.strictEqual(gene.protein_class, 'carbohydrate_active_enzyme');
      assert.strictEqual(gene.subclass, subclass, tag);
      assert.deepStrictEqual(gene.cazy_families, families, tag);
      const view = viewOf(gene);
      assert.strictEqual(view.subclass, subclass);
      assert.deepStrictEqual(view.cazyFamilies, { state: 'families', all: families, catalytic: [families[0]], modules: [families[1]] });
      assert.ok(gene.summary.includes(`(${families.join(', ')}).`), `${tag}: the summary names both: ${gene.summary.slice(0, 200)}`);
    }
  });

  it('keeps every CAZyme\'s subclass among its families, a module only where it has no catalytic family, and no gene with a module as its subclass', () => {
    for (const gene of fixture.genes) {
      const view = viewOf(gene).cazyFamilies;
      assert.strictEqual(view.state, 'families');
      assert.deepStrictEqual([...view.catalytic, ...view.modules], view.all, `${gene.locus_tag}: the catalytic families come first`);
      if (gene.subclass !== null && ['carbohydrate_active_enzyme', 'cazy_auxiliary_activity', 'glycosyltransferase'].includes(gene.protein_class)) {
        assert.ok(gene.cazy_families.includes(gene.subclass), `${gene.locus_tag}: ${gene.subclass} is one of ${gene.cazy_families}`);
        assert.ok(!gene.subclass.startsWith('CBM') || view.catalytic.length === 0, `${gene.locus_tag}: a module is the subclass only where the gene has no catalytic family`);
      }
    }
  });

  it('names every family of every list in the family names of the same run, the modules with the CBM class as their parent', () => {
    const ids = new Set(fixture.genes.flatMap((g) => g.cazy_families));
    assert.ok(ids.size >= 40, `${ids.size} distinct families`);
    for (const id of ids) {
      const found = names.familyName(real, id, 'cazy_family');
      assert.ok(found.recorded, `${id} has an entry`);
      assert.ok(found.parent !== null, `${id} has its class as parent`);
      assert.strictEqual(found.parent.id, id.replace(/\d+$/, ''), id);
    }
    assert.strictEqual(names.familyName(real, 'CBM50', 'cazy_family').parent.name, 'Carbohydrate-binding modules');
  });

  it('is not recorded for a summary written before T810 and does not infer the list from the subclass', () => {
    const { cazy_families: dropped, ...older } = geneOf('HG530_003977');
    assert.ok(Array.isArray(dropped));
    const view = viewOf(older);
    assert.deepStrictEqual(view.cazyFamilies, { state: 'not_recorded', all: [], catalytic: [], modules: [] });
    assert.strictEqual(view.subclass, 'GH55');
  });
});

describe('The battery can fail: mutated copies of the reader disagree with it (T810)', () => {
  const start = readerSource.indexOf('export interface CazyFamiliesView');
  const stop = readerSource.indexOf('function ecVoteViews(');
  assert.ok(start > 0 && stop > start, 'the reader is in utils/annotationRecord.ts');
  const source = readerSource.slice(start, stop);
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'funsuite-cazyfamilies-'));
  after(() => fs.rmSync(dir, { recursive: true, force: true }));
  let n = 0;
  const load = async (from, to) => {
    assert.ok(source.includes(from), `mutation anchor missing: ${from} (cazyFamiliesView no longer has this shape)`);
    const file = path.join(dir, `mutant-${n++}.ts`);
    fs.writeFileSync(file, source.replace(from, to));
    return import(pathToFileURL(file).href);
  };
  it('the copy of the real reader passes the battery', async () => {
    const file = path.join(dir, 'real.ts');
    fs.writeFileSync(file, source);
    assert.deepStrictEqual(battery((await import(pathToFileURL(file).href)).cazyFamiliesView), []);
  });
  const MUTANTS = [
    ['a value that is no list is read as one', "if (!Array.isArray(value)) return", "if (value === null || value === undefined) return"],
    ['an empty list is not recorded', "if (!Array.isArray(value)) return", "if (!Array.isArray(value) || value.length === 0) return"],
    ['a blank family is kept', "typeof family === 'string' && family.trim() !== ''", "typeof family === 'string'"],
    ['a value that is no text is kept', "typeof family === 'string' && family.trim() !== ''", "family.trim() !== ''"],
    ['the families are sorted', "const all = value.filter(", "const all = [...value].sort().filter("],
    ['the modules are not told apart', "modules: all.filter((family) => /^CBM\\d/.test(family))", "modules: []"],
    ['the catalytic families include the modules', "catalytic: all.filter((family) => !/^CBM\\d/.test(family))", "catalytic: all"],
    ['another prefix is the module', "modules: all.filter((family) => /^CBM\\d/.test(family))", "modules: all.filter((family) => /^CB/.test(family))"],
    ['the state is always recorded', "return { state: 'not_recorded', all: [], catalytic: [], modules: [] };", "return { state: 'families', all: [], catalytic: [], modules: [] };"],
    ['the modules come first', "return { state: 'families', all,", "return { state: 'families', all: [...all.filter((family) => /^CBM\\d/.test(family)), ...all.filter((family) => !/^CBM\\d/.test(family))],"],
  ];
  for (const [name, from, to] of MUTANTS) {
    it(`notices: ${name}`, async () => {
      const wrong = battery((await load(from, to)).cazyFamiliesView);
      assert.ok(wrong.length > 0, `the battery must fail for "${name}"`);
    });
  }
  it('has at least 10 mutants', () => assert.ok(MUTANTS.length >= 10));
});
