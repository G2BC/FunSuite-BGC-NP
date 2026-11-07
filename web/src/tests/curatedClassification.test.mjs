import { describe, it } from 'node:test';
import assert from 'node:assert';

import { curatedClassificationView, mibigClassEntry, mibigClassLabel } from '../utils/curatedClassification.ts';

// T603: `utils/curatedClassification.ts` is the one reader of the curated compounds' classification. Hand-written records in the shape the producer writes
// (tests/test_curated_classification.py): nothing inferred, an older report gives no view.

const compound = (key, extra = {}) => ({
  key,
  name: key,
  smiles: 'CCO',
  structure_origin: 'curated:mibig:BGC0003307',
  structure_source: 'mibig',
  record_id: 'R1',
  label: 'S1',
  claim: 'curated_compound_set',
  curated_classes: ['alkaloid'],
  method: 'funsuite-heuristic:curated-compound-classification',
  metadata: {},
  ...extra,
});
const RECORD = {
  bgc_id: 'BGC_007a',
  kcb_cluster_type: 'NRPS:',
  curated_compounds: [
    compound('gliotoxin', { npclassifier_pathway: 'Amino acids and Peptides', npclassifier_class: 'Epipolythiodioxopiperazines', classyfire_superclass: 'Organic acids', classyfire_class: 'Carboxylic acids' }),
    compound('analogue', { metadata: { npclassifier_error: 'upstream raised', withheld: { classyfire: 'incomplete structure: a wildcard atom' } } }),
  ],
  class_set: {
    basis: 'curated',
    compounds: 2,
    classes: { npclassifier_pathway: ['Amino acids and Peptides'] },
    class_disagreement: true,
    disagreement_in: ['curated_class'],
    method: 'funsuite-heuristic:curated-class-set',
  },
  predicted_benchmark: {
    smiles: 'CCN',
    npclassifier_pathway: 'Amino acids and Peptides',
    npclassifier_class: 'Cyclic peptides',
    withheld: { classyfire: 'never sent' },
    note: 'Benchmark only: ...',
    method: 'funsuite-heuristic:predicted-benchmark-classification',
  },
  metadata: { mibig_chemical_class_source: 'mibig_biosynthesis_classes', mibig_chemical_class_entry: 'BGC0003307' },
};

describe('the curated classification view (T603)', () => {
  it('lists each compound with its tools, the class set, the disagreement and the benchmark', () => {
    const view = curatedClassificationView(RECORD);
    assert.ok(view);
    assert.deepStrictEqual(view.compounds.map((c) => c.name), ['gliotoxin', 'analogue']);
    assert.strictEqual(view.compounds[0].npclassifier.label, 'Amino acids and Peptides / Epipolythiodioxopiperazines');
    assert.strictEqual(view.compounds[0].classyfire.label, 'Organic acids / Carboxylic acids');
    assert.deepStrictEqual(view.compounds[0].curatedClasses, ['alkaloid']);
    assert.deepStrictEqual(view.classSet, [{ vocabulary: 'npclassifier_pathway', labels: ['Amino acids and Peptides'] }]);
    assert.strictEqual(view.disagreement, true);
    assert.strictEqual(view.kcbClusterType, 'NRPS:');
    assert.strictEqual(view.benchmark.labels, 'Amino acids and Peptides / Cyclic peptides');
  });

  it('says why a tool gave a compound nothing, in the producer\'s words, and invents none', () => {
    const view = curatedClassificationView(RECORD);
    assert.deepStrictEqual(view.compounds[1].npclassifier, { label: null, why: 'upstream raised' });
    assert.deepStrictEqual(view.compounds[1].classyfire, { label: null, why: 'incomplete structure: a wildcard atom' });
    const bare = curatedClassificationView({ ...RECORD, curated_compounds: [compound('x')] });
    assert.deepStrictEqual(bare.compounds[0].npclassifier, { label: null, why: null });
  });

  it('gives no view for a record without curated compounds (an older report, a predicted structure of record)', () => {
    assert.strictEqual(curatedClassificationView(null), null);
    assert.strictEqual(curatedClassificationView({ bgc_id: 'B' }), null);
    assert.strictEqual(curatedClassificationView({ bgc_id: 'B', curated_compounds: null, class_set: null }), null);
    assert.strictEqual(curatedClassificationView({ ...RECORD, curated_compounds: [] }), null);
    assert.strictEqual(curatedClassificationView({ ...RECORD, class_set: null }), null);
  });

  it('has no benchmark block unless the record has one', () => {
    assert.strictEqual(curatedClassificationView({ ...RECORD, predicted_benchmark: null }).benchmark, null);
  });

  it('reads what the superseded prediction is OF through the one reader (T730, T454): the classes of a core scaffold, and nothing where the record has no scope', () => {
    assert.strictEqual(curatedClassificationView(RECORD).benchmark.scope, null, 'a benchmark that records no scope (a report written before T454) has none: nothing is inferred');
    const scoped = (value) => curatedClassificationView({ ...RECORD, predicted_benchmark: { ...RECORD.predicted_benchmark, structure_scope: value } }).benchmark.scope;
    assert.deepStrictEqual(scoped('core_scaffold'), {
      scope: 'core_scaffold',
      label: 'Core scaffold',
      meaning: 'These classes are of the predicted core scaffold: no tailoring reaction is modelled, so it is not the final metabolite.',
    });
    assert.strictEqual(scoped('tailored_product').label, 'Tailored product');
    for (const value of [undefined, null, 'whole_metabolite', '', 3]) assert.strictEqual(scoped(value), null, String(value));
  });

  it('words the MIBiG class tile by where the class comes from', () => {
    assert.strictEqual(mibigClassLabel(RECORD), 'MIBiG Biosynthetic Class (curated donor entry)');
    assert.strictEqual(mibigClassLabel({ bgc_id: 'B', metadata: { mibig_chemical_class_source: 'kcb_cluster_type' } }), 'MIBiG Biosynthetic Class (KnownClusterBlast)');
    assert.strictEqual(mibigClassLabel({ bgc_id: 'B' }), 'MIBiG Biosynthetic Class (KnownClusterBlast)', 'an older report keeps the label it had');
    assert.strictEqual(mibigClassEntry(RECORD), 'BGC0003307');
    assert.strictEqual(mibigClassEntry({ bgc_id: 'B' }), null);
  });
});
