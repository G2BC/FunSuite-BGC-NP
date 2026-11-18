import { describe, it, after } from 'node:test';
import assert from 'node:assert';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

import * as go from '../utils/goTerms.ts';

// T792: `utils/goTerms.ts` is the ONE reader of `metadata.reconciliation.go_terms`, the GO terms of the genes of a report counted by GO slim and tested for over-representation by BGC Annotate's run.
// This file checks it four ways:
//   1. against the producer: the words (aspects, kinds, reference sets) are the ones of `models.py`;
//   2. against REAL records: `goTerms.records.json` holds `metadata.reconciliation.go_terms` of the kept *Fusarium avenaceum* run (GCA_012959155.1, 1,685 genes in 81 BGCs) and of two kept Starships
//      (SSB002279.1 and SSB000683.1), made by `tests/fixtures/annotation/go_terms/make_go_terms_fixture.py` from the kept evidence tables with the package's own `runner._reconcile`. They equal, term for
//      term, the approved mock-ups' snapshots (`docs/redesign/mockups/data/go_*.json`, made by `snapshot_go_data.py` from the same tables);
//   3. against hand-written cases: no block, a block that was not assessed, a run that found no term, a malformed entry;
//   4. against mutants: every rule is changed in a copy of the module, and the battery must notice.

const here = path.dirname(fileURLToPath(import.meta.url));
const repoRoot = path.resolve(here, '..', '..', '..');
const read = (...parts) => fs.readFileSync(path.join(repoRoot, ...parts), 'utf-8');
const records = JSON.parse(fs.readFileSync(path.join(here, 'goTerms.records.json'), 'utf-8')).records;
const oracle = (tag) => JSON.parse(read('docs', 'redesign', 'mockups', 'data', `go_${tag}.json`));
const models = read('src', 'funsuite_bgc_np', 'consolidation', 'models.py');
const types = read('web', 'src', 'types', 'bgc.ts');

const metadataOf = (block) => ({ reconciliation: { go_terms: block } });
const realOf = (tag) => metadataOf(records[tag].go_terms);
const genome = realOf('genome_fusarium');
const example = realOf('starship_example');
const typical = realOf('starship_typical');
const close = (a, b) => a === b || Math.abs(a - b) <= 1e-12 * Math.max(1, Math.abs(a), Math.abs(b));
const parameters = { alpha: 0.05, min_genes: 3, slim_subset: 'goslim_yeast', lowest_listed: 6, test: 'hypergeometric_upper_tail', correction: 'benjamini_hochberg_within_group_and_namespace' };
const termRow = (id, extra = {}) => ({ id, name: `term ${id}`, namespace: 'biological_process', group_genes: 3, group_size: 4, set_genes: 3, set_size: 10, p: 0.03, p_adjusted: 0.04, lead: true, ...extra });
const assessed = (extra = {}) => ({
  method: 'funsuite-heuristic:go-over-representation', rule_version: '1', status: 'assessed', reason: null, kind: 'genome', reference_set: 'cluster_genes', go_release: '2026-08-05', go_data_version: 'releases/test',
  ontology_sha256: '0'.repeat(64), sources: ['eggnog_mapper'], rows: { read: { eggnog_mapper: 5 }, not_current: 1, tagged: 1, used: 3 }, genes: 10, annotated_genes: 4, parameters, tests: [],
  slim: { subset: 'goslim_yeast', terms: [] }, ...extra,
});
const notAssessed = (extra = {}) => ({ ...assessed(), status: 'not_assessed', reason: 'no annotator that carries GO terms finished in this run', rows: null, genes: null, annotated_genes: null, slim: null, sources: [], ...extra });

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
  check('a record of the kept Fusarium run is assessed, with its eight classes in the recorded order', () => {
    const view = mod.goTerms(genome);
    assert.strictEqual(view.state, 'assessed');
    assert.deepStrictEqual([view.record.kind, view.record.reference_set, view.record.genes, view.record.annotated_genes], ['genome', 'cluster_genes', 1685, 963]);
    assert.deepStrictEqual(view.record.tests.map((t) => t.group), ['Terpene', 'PKS', 'Hybrid PKS-NRPS', 'Isocyanide', 'NRPS', 'Alkaloid', 'RiPP', 'Other']);
    assert.deepStrictEqual(view.record.tests.map((t) => t.significant), [14, 23, 0, 4, 18, 1, 0, 11]);
    assert.deepStrictEqual(view.record.sources, ['eggnog_mapper', 'interproscan_ingest']);
  });
  check('the groups with a significant term are the six the card names', () => {
    const view = mod.goTerms(genome);
    assert.deepStrictEqual(mod.groupsWithSignificantTerms(view.record).map((t) => t.group), ['Terpene', 'PKS', 'Isocyanide', 'NRPS', 'Alkaloid', 'Other']);
  });
  check('the lead terms of a group are the marked ones, in the order of the p-value, at most the limit', () => {
    const nrps = mod.goTerms(genome).record.tests.find((t) => t.group === 'NRPS');
    const four = mod.leadTerms(nrps, 4);
    assert.ok(four.length === 4 && four.every((t) => t.lead === true));
    assert.deepStrictEqual(four.map((t) => t.id), nrps.terms.filter((t) => t.lead).slice(0, 4).map((t) => t.id));
    assert.ok(four.every((t, i) => i === 0 || four[i - 1].p <= t.p));
    assert.ok(nrps.terms.some((t) => !t.lead), 'the group has terms that are not a lead');
    assert.deepStrictEqual(mod.leadTerms(nrps, 0), []);
    assert.deepStrictEqual(mod.leadTerms(nrps, -3), []);
    assert.ok(mod.leadTerms(nrps, 1000).length === nrps.terms.filter((t) => t.lead).length);
  });
  check('a Starship has the slim split between its cluster and the rest, and one with no detected cluster does not', () => {
    const split = mod.goTerms(example).record;
    assert.strictEqual(mod.slimIsSplit(split), true);
    assert.deepStrictEqual([split.kind, split.reference_set, split.genes, split.annotated_genes, split.parameters.min_genes], ['starship', 'element_genes', 46, 19, 2]);
    assert.strictEqual(split.tests[0].group_kind, 'cluster');
    const plain = mod.goTerms(typical).record;
    assert.strictEqual(mod.slimIsSplit(plain), false);
    assert.deepStrictEqual(plain.tests, []);
    assert.ok(plain.slim.terms.every((t) => t.cluster === 0 && t.rest > 0));
  });
  check('the slim terms of an aspect are the recorded ones of it, most genes first, cut at the limit with the total said', () => {
    const record = mod.goTerms(example).record;
    const all = record.slim.terms.filter((t) => t.namespace === 'biological_process');
    const cut = mod.slimTerms(record, 'biological_process', 3);
    assert.deepStrictEqual(cut.shown.map((t) => t.id), all.slice(0, 3).map((t) => t.id));
    assert.strictEqual(cut.total, all.length);
    assert.ok(all.length > 3);
    assert.deepStrictEqual(mod.slimTerms(record, 'cellular_component').shown.map((t) => t.id), record.slim.terms.filter((t) => t.namespace === 'cellular_component').map((t) => t.id));
    assert.deepStrictEqual(mod.slimTerms(record, 'molecular_function', 0).shown, []);
    assert.ok(mod.slimTerms(record, 'molecular_function', 0).total > 0);
    assert.ok(mod.slimTerms(record, 'biological_process').shown.every((t, i, list) => i === 0 || list[i - 1].cluster + list[i - 1].rest >= t.cluster + t.rest));
  });
  check('a block the run could not make is not assessed, with its reason and no count', () => {
    const view = mod.goTerms(metadataOf(notAssessed()));
    assert.deepStrictEqual(view, { state: 'not_assessed', kind: 'genome', reason: 'no annotator that carries GO terms finished in this run' });
    const unnamed = mod.goTerms(metadataOf(notAssessed({ reason: '  ' })));
    assert.strictEqual(unnamed.state, 'not_recorded', 'a block that does not say why it was not made is not a statement');
  });
  check('a run whose sources found no term is assessed, never not assessed', () => {
    const view = mod.goTerms(metadataOf(assessed({ annotated_genes: 0, rows: { read: {}, not_current: 0, tagged: 0, used: 0 } })));
    assert.strictEqual(view.state, 'assessed');
    assert.strictEqual(view.record.annotated_genes, 0);
    assert.deepStrictEqual(mod.groupsWithSignificantTerms(view.record), []);
    assert.deepStrictEqual(mod.slimTerms(view.record, 'biological_process').shown, []);
  });
  check('a dataset with no block, or a block that does not read as the contract says, is not recorded', () => {
    for (const metadata of [undefined, null, 'x', [], {}, { reconciliation: {} }, { reconciliation: { go_terms: null } }, { reconciliation: 'x' }, metadataOf('x'), metadataOf([]), metadataOf({})]) {
      assert.deepStrictEqual(mod.goTerms(metadata), { state: 'not_recorded' });
    }
    for (const broken of [
      assessed({ status: 'finished' }), assessed({ kind: 'plasmid' }), assessed({ reference_set: 'genome' }), assessed({ parameters: null }), assessed({ parameters: { ...parameters, alpha: 'x' } }),
      assessed({ rows: null }), assessed({ rows: { read: {}, not_current: -1, tagged: 0, used: 0 } }), assessed({ slim: null }), assessed({ slim: { terms: [] } }), assessed({ genes: 1.5 }), assessed({ annotated_genes: null }),
    ]) {
      assert.strictEqual(mod.goTerms(metadataOf(broken)).state, 'not_recorded', JSON.stringify(broken).slice(0, 80));
    }
  });
  check('a malformed entry is left out and the others are read', () => {
    const group = (extra = {}) => ({ group: 'g', group_kind: 'class', clusters: 1, genes: 5, annotated: 4, terms_tested: 3, significant: 2, terms: [], lowest: [], ...extra });
    const block = assessed({
      tests: [null, 'x', group({ group: '' }), group({ group_kind: 'family' }), group({ clusters: -1 }), group({ terms: [termRow('GO:1'), termRow('GO:2', { namespace: 'process' }), termRow('GO:3', { p: 'x' }), termRow('GO:4', { group_genes: 1.5 }), termRow('GO:5', { name: ' ' }), null, termRow('GO:6', { lead: 'yes' })] })],
      slim: { subset: 'goslim_yeast', terms: [null, { id: 'GO:7', name: 'n', namespace: 'molecular_function', cluster: 1, rest: -1 }, { id: 'GO:8', name: 'n', namespace: 'molecular_function', cluster: 0, rest: 2 }, { id: 'GO:9', name: '', namespace: 'molecular_function', cluster: 0, rest: 2 }, { id: 'GO:10', name: 'n', namespace: 'process', cluster: 0, rest: 2 }] },
    });
    const view = mod.goTerms(metadataOf(block));
    assert.strictEqual(view.state, 'assessed');
    assert.strictEqual(view.record.tests.length, 1);
    assert.deepStrictEqual(view.record.tests[0].terms.map((t) => [t.id, t.lead]), [['GO:1', true], ['GO:6', false]], 'a term is a lead only when the record says true');
    assert.deepStrictEqual(view.record.slim.terms.map((t) => t.id), ['GO:8']);
  });
  check('the words of the three aspects', () => {
    assert.deepStrictEqual([...mod.GO_NAMESPACES], ['biological_process', 'molecular_function', 'cellular_component']);
    assert.deepStrictEqual(mod.GO_NAMESPACES.map((n) => [mod.GO_NAMESPACE_WORDS[n].short, mod.GO_NAMESPACE_WORDS[n].long]), [['BP', 'Biological process'], ['MF', 'Molecular function'], ['CC', 'Cellular component']]);
  });
  check('the block is read once for a dataset and answers the same twice', () => {
    assert.strictEqual(mod.goTerms(genome), mod.goTerms(genome));
    assert.notStrictEqual(mod.goTerms(genome), mod.goTerms(example));
  });
  return wrong;
}

describe('The GO terms of the genes, from one reader (T792)', () => {
  it('the real module passes its own battery', () => {
    assert.deepStrictEqual(battery(go), []);
  });

  it('names the aspects, kinds, reference sets and group kinds models.py and bgc.ts name', () => {
    const python = (name) => [...(models.match(new RegExp(`\\n${name} = Literal\\[([^\\]]*)\\]`))?.[1] ?? '').matchAll(/"([^"]+)"/g)].map((m) => m[1]);
    const typescript = (name) => [...(types.match(new RegExp(`export type ${name} =([^;]*);`))?.[1] ?? '').matchAll(/'([^']+)'/g)].map((m) => m[1]);
    for (const name of ['GoNamespace', 'GoTermsStatus', 'GoInputKind', 'GoReferenceSet', 'GoGroupKind']) {
      assert.ok(python(name).length >= 2, `models.py names ${name}`);
      assert.deepStrictEqual(typescript(name), python(name), name);
    }
    assert.deepStrictEqual([...go.GO_NAMESPACES], python('GoNamespace'));
  });

  for (const tag of ['genome_fusarium', 'starship_example', 'starship_typical']) {
    it(`holds the real ${tag} record and equals the mock-up's snapshot term for term`, () => {
      const expected = oracle(tag);
      const view = go.goTerms(realOf(tag));
      assert.strictEqual(view.state, 'assessed');
      const record = view.record;
      assert.deepStrictEqual([record.kind, record.genes, record.annotated_genes, record.go_release, record.ontology_sha256], [expected.kind, expected.genes, expected.annotated_genes, expected.go_release, expected.ontology_sha256]);
      assert.deepStrictEqual([record.parameters.alpha, record.parameters.min_genes, record.parameters.slim_subset], [expected.method.alpha, expected.method.min_genes, expected.slim.subset]);
      assert.deepStrictEqual(record.sources, ['eggnog_mapper', 'interproscan_ingest']);
      assert.strictEqual(record.rows.read.eggnog_mapper, expected.rows['eggnog_mapper: rows']);
      assert.strictEqual(record.rows.read.interproscan_ingest, expected.rows['interproscan_ingest: rows']);
      assert.strictEqual(record.rows.not_current, expected.rows['left out: id not current in the pinned release']);
      assert.strictEqual(record.rows.tagged, expected.rows['left out: tagged by the over-propagation rules']);
      assert.deepStrictEqual(record.tests.map((t) => t.group), expected.tests.map((t) => t.group));
      for (const [mine, theirs] of record.tests.map((t, i) => [t, expected.tests[i]])) {
        assert.deepStrictEqual([mine.genes, mine.annotated, mine.terms_tested, mine.significant], [theirs.genes, theirs.annotated, theirs.terms_tested, theirs.significant], mine.group);
        for (const list of ['terms', 'lowest']) {
          assert.deepStrictEqual(mine[list].map((t) => t.id), theirs[list].map((t) => t.id), `${mine.group} ${list}`);
          mine[list].forEach((t, i) => {
            const o = theirs[list][i];
            assert.deepStrictEqual([t.name, t.namespace, t.group_genes, t.group_size, t.set_genes, t.set_size], [o.name, o.namespace, o.group_genes, o.group_size, o.set_genes, o.set_size], `${mine.group} ${t.id}`);
            assert.ok(close(t.p, o.p) && close(t.p_adjusted, o.p_adjusted), `${mine.group} ${t.id} p ${t.p} ${o.p}`);
            if (list === 'terms') assert.strictEqual(t.lead, o.lead, `${mine.group} ${t.id} lead`);
          });
        }
      }
      assert.deepStrictEqual(record.slim.terms.map((t) => [t.id, t.name, t.namespace, t.cluster + t.rest]), expected.slim.terms.map((t) => [t.id, t.name, t.namespace, t.cluster + t.rest]));
      // the mock-up's snapshot counts a genome's slim all as `rest`; the record counts a gene of a detected cluster as `cluster` (a Starship's two sides equal the snapshot's)
      if (expected.kind === 'starship') assert.deepStrictEqual(record.slim.terms.map((t) => [t.cluster, t.rest]), expected.slim.terms.map((t) => [t.cluster, t.rest]));
      else assert.ok(record.slim.terms.every((t) => t.rest === 0));
    });
  }

  it('says what the card says of the three kept samples', () => {
    const fusarium = go.goTerms(genome).record;
    assert.deepStrictEqual(fusarium.tests.map((t) => [t.group, t.significant]), [['Terpene', 14], ['PKS', 23], ['Hybrid PKS-NRPS', 0], ['Isocyanide', 4], ['NRPS', 18], ['Alkaloid', 1], ['RiPP', 0], ['Other', 11]]);
    assert.deepStrictEqual(fusarium.tests.filter((t) => t.significant === 0).map((t) => t.lowest.length), [6, 2], 'a group with none keeps its lowest p-values (a RiPP group has only two terms tested)');
    const one = go.goTerms(example).record;
    assert.deepStrictEqual([one.tests.length, one.tests[0].annotated, one.tests[0].terms_tested, one.tests[0].significant, one.tests[0].group], [1, 11, 35, 0, 'BGC_001_SSB002279.1']);
    assert.strictEqual(one.slim.terms.length, 27);
    assert.strictEqual(go.goTerms(typical).record.slim.terms.length, 36);
    for (const metadata of [genome, example, typical]) {
      const record = go.goTerms(metadata).record;
      assert.strictEqual(record.rows.not_current + record.rows.tagged + record.rows.used, Object.values(record.rows.read).reduce((a, b) => a + b, 0), 'the rows add up');
      assert.ok(record.tests.every((t) => t.significant === t.terms.length && t.annotated <= t.genes), 'a test counts what it lists');
      assert.ok(record.tests.every((t) => t.terms.every((term) => term.p_adjusted < record.parameters.alpha)), 'a term listed is below alpha');
    }
  });

  it('holds no gene: the block has counts and GO terms only', () => {
    for (const tag of ['genome_fusarium', 'starship_example', 'starship_typical']) {
      const text = JSON.stringify(records[tag].go_terms);
      assert.ok(!/HG530_|SSB\d{6}\.\d_g\d|"locus_tag"/.test(text), `${tag}: no locus tag`);
    }
  });
});

describe('The battery can fail: mutated copies of utils/goTerms.ts disagree with it (T792)', () => {
  const source = fs.readFileSync(path.join(here, '..', 'utils', 'goTerms.ts'), 'utf-8');
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'funsuite-goterms-'));
  after(() => fs.rmSync(dir, { recursive: true, force: true }));
  let n = 0;
  const load = async (from, to) => {
    assert.ok(source.includes(from), `mutation anchor missing: ${from} (utils/goTerms.ts no longer has this shape)`);
    const file = path.join(dir, `mutant-${n++}.ts`);
    fs.writeFileSync(file, source.replace(from, to));
    return import(pathToFileURL(file).href);
  };
  const MUTANTS = [
    ['a block not assessed is not told apart from no block', "{ state: 'not_assessed', kind, reason };", "{ state: 'not_recorded' };"],
    ['a block not assessed loses its reason', "{ state: 'not_assessed', kind, reason };", "{ state: 'not_assessed', kind, reason: '' };"],
    ['a block that says no reason is a statement', 'return reason === null ? { state:', 'return false ? { state:'],
    ['a blank string is a name', "typeof value === 'string' && value.trim() !== '' ? value : null);\nconst count", "typeof value === 'string' ? value : null);\nconst count"],
    ['a fractional count is a count', 'typeof value === \'number\' && Number.isInteger(value) && value >= 0 ? value : null', "typeof value === 'number' && value >= 0 ? value : null"],
    ['a negative count is a count', "Number.isInteger(value) && value >= 0 ? value : null", 'Number.isInteger(value) ? value : null'],
    ['a p-value may be a string', "typeof value === 'number' && Number.isFinite(value) ? value : null", 'value as number'],
    ['an unknown aspect is read', 'const namespace = oneOf(raw.namespace, GO_NAMESPACES);\n  const groupGenes', 'const namespace = raw.namespace as GoNamespace;\n  const groupGenes'],
    ['an unknown aspect of a slim term is read', 'const namespace = oneOf(raw.namespace, GO_NAMESPACES);\n  const cluster', 'const namespace = raw.namespace as GoNamespace;\n  const cluster'],
    ['an unknown kind of input is read', 'const kind = oneOf(raw.kind, KINDS);', 'const kind = raw.kind as GoInputKind;'],
    ['an unknown reference set is read', 'const referenceSet = oneOf(referenceSetWord, REFERENCE_SETS);', 'const referenceSet = referenceSetWord as GoReferenceSet;'],
    ['an unknown kind of group is read', 'const kind = oneOf(raw.group_kind, GROUP_KINDS);', 'const kind = raw.group_kind as GoGroupKind;'],
    ['an unknown status is read as assessed', "if (raw.status !== 'assessed' || rows === null", 'if (rows === null'],
    ['a block with no rows is assessed', '|| rows === null ||', '||'],
    ['a block with no slim is assessed', '|| slim === null) return', ') return'],
    ['a block with no parameters is a record', 'if (kind === null || referenceSet === null || parameters === null) return', 'if (kind === null || referenceSet === null) return'],
    ['a term is a lead whatever the record says', 'lead: raw.lead === true }', 'lead: true }'],
    ['no term is a lead', 'lead: raw.lead === true }', 'lead: false }'],
    ['the lead terms are not only the marked ones', 'return test.terms.filter((term) => term.lead).slice(', 'return test.terms.slice('],
    ['the lead terms are not cut at the limit', ').slice(0, Math.max(0, limit));\n}\n\n/** The groups', ');\n}\n\n/** The groups'],
    ['a negative limit takes from the end', 'slice(0, Math.max(0, limit));\n}\n\n/** The groups', 'slice(0, limit);\n}\n\n/** The groups'],
    ['a group with no significant term has a column', 'record.tests.filter((test) => test.significant > 0)', 'record.tests.filter((test) => test.significant >= 0)'],
    ['the slim of every aspect is one list', "(record.slim?.terms ?? []).filter((term) => term.namespace === namespace);", '(record.slim?.terms ?? []);'],
    ['the slim is not cut at the limit', 'shown: limit === undefined ? all : all.slice(0, Math.max(0, limit)), total: all.length', 'shown: all, total: all.length'],
    ['the total of an aspect is the number shown', 'total: all.length }', 'total: limit === undefined ? all.length : Math.min(all.length, limit) }'],
    ['a slim is split when the rest has genes', '.some((term) => term.cluster > 0)', '.some((term) => term.rest > 0)'],
    ['a malformed slim term is read', 'return id === null || name === null || namespace === null || cluster === null || rest === null ? null :', 'return id === null || name === null || namespace === null ? null :'],
    ['a malformed test is read', 'if (group === null || kind === null || clusters === null', 'if (group === null || clusters === null'],
    ['the block is read from another key', 'const { go_terms: block } =', 'const { go_term: block } ='],
    ['the tests are dropped', 'tests: Array.isArray(raw.tests) ? raw.tests.flatMap((item) => groupTestOf(item) ?? []) : [],', 'tests: [],'],
    ['the sources are dropped', 'sources: Array.isArray(raw.sources) ? raw.sources.flatMap((source) => text(source) ?? []) : [],', 'sources: [],'],
    ['the short name of an aspect is wrong', "short: 'BP'", "short: 'BPX'"],
    ['the aspects come in another order', "['biological_process', 'molecular_function', 'cellular_component'];\n\n/** How", "['molecular_function', 'biological_process', 'cellular_component'];\n\n/** How"],
  ];

  for (const [name, from, to] of MUTANTS) {
    it(`notices: ${name}`, async () => {
      const wrong = battery(await load(from, to));
      assert.ok(wrong.length > 0, `the battery must fail for "${name}"`);
    });
  }

  it('has at least 25 mutants', () => assert.ok(MUTANTS.length >= 25));
});
