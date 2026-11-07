import { describe, it } from 'node:test';
import assert from 'node:assert';

import { curatedProfileView, OBSERVED_LABEL } from '../utils/curatedProfile.ts';

// T604: `utils/curatedProfile.ts` is the one reader of the curated compounds' profile. Hand-written records in the shape the producer writes
// (tests/test_bioactivity_properties.py): nothing inferred, an older report gives no view, a null comparison is never "agrees".

const compound = (key, extra = {}) => ({
  key,
  name: key,
  smiles: 'CCO',
  structure_origin: 'curated:mibig:BGC0003307',
  structure_source: 'mibig',
  record_id: 'R1',
  label: 'S1',
  claim: 'curated_compound_set',
  metadata: {},
  ...extra,
});
const RECORD = {
  bgc_id: 'BGC_007a',
  curated_compounds: [
    compound('gliotoxin', {
      molecular_weight: 326.4,
      qed: 0.55,
      logp: -0.6,
      deeppk: { method: 'upstream:deep-pk@2026-10-31', submitted_smiles: 'CCO', pred_type: 'admet', job_id: 'j', retrieved_at: 't', endpoints: [{ category: 'Toxicity', name: 'x', task: 'classification', prediction: 'Safe' }] },
      curated_bioactivities: [
        { name: 'Antibacterial', observed: true, references: ['doi:10.1/x'], label: OBSERVED_LABEL },
        { name: 'Antifungal', observed: false, references: [] },
      ],
      contradicts_curated: null,
      activity_comparison: { rules: 0, compared: 0, reason: 'no rule maps a name', method: 'funsuite-heuristic:curated-activity-contradiction' },
    }),
    compound('fragment', { metadata: { withheld: { molecular_weight: 'incomplete structure: a wildcard atom', admet_ai: 'incomplete structure: a wildcard atom' }, deeppk_error: 'service down' } }),
  ],
  predicted_benchmark: { smiles: 'CCN', molecular_weight: 146.15, qed: 0.45, withheld: { deeppk: 'never sent' }, note: 'Benchmark only: ...' },
};

describe('the curated profile view (T604)', () => {
  it('lists each compound with its predictions, its observations and the comparison, and the benchmark apart', () => {
    const view = curatedProfileView(RECORD);
    assert.ok(view);
    assert.deepStrictEqual(view.compounds.map((c) => c.name), ['gliotoxin', 'fragment']);
    const [g, f] = view.compounds;
    assert.deepStrictEqual(g.predicted.map((p) => `${p.label} ${p.value}`), ['Molecular weight 326.40', 'logP -0.60', 'QED 0.55']);
    assert.strictEqual(g.deeppkEndpoints, 1);
    assert.deepStrictEqual(g.observations, [
      { name: 'Antibacterial', state: 'observed', references: ['doi:10.1/x'] },
      { name: 'Antifungal', state: 'tested, not observed', references: [] },
    ]);
    assert.strictEqual(g.comparison.contradicts, null);
    assert.match(g.comparison.words, /^Not compared: no rule maps a name\.$/);
    assert.deepStrictEqual(f.missing, [
      { tool: 'PIKAChU', why: 'incomplete structure: a wildcard atom' },
      { tool: 'ADMET-AI', why: 'incomplete structure: a wildcard atom' },
      { tool: 'Deep-PK', why: 'service down' },
    ]);
    assert.match(f.comparison.words, /the record gives no reason/);
    assert.deepStrictEqual(view.benchmark.values, ['molecular weight 146.15', 'QED 0.45']);
    assert.match(view.benchmark.note, /^Benchmark only/);
  });

  it('words a contradiction and a clean comparison from the record, never an agreement from a null', () => {
    const base = { activity_comparison: { rules: 1, compared: 1, method: 'funsuite-heuristic:curated-activity-contradiction' } };
    const yes = curatedProfileView({ curated_compounds: [compound('a', { ...base, contradicts_curated: true, contradictions: [{ curated_name: 'Toxic', curated_observed: true, source: 'deeppk', endpoint: 'Hepatotoxicity', predicted: 'Safe', rule: 'r' }] })] });
    assert.match(yes.compounds[0].comparison.words, /contradicts a curated observation: Toxic \(observed\) against Hepatotoxicity predicted Safe/);
    const no = curatedProfileView({ curated_compounds: [compound('a', { ...base, contradicts_curated: false })] });
    assert.match(no.compounds[0].comparison.words, /Compared 1 pair of curated observation and predicted endpoint: none contradicts\./);
    const nul = curatedProfileView({ curated_compounds: [compound('a', { ...base, contradicts_curated: null })] });
    assert.doesNotMatch(nul.compounds[0].comparison.words, /none contradicts/);
  });

  it('gives no view to a report written before T604, a cluster with no curated compound or a record that is not there', () => {
    assert.strictEqual(curatedProfileView({ bgc_id: 'B', molecular_weight: 1 }), null);
    assert.strictEqual(curatedProfileView({ bgc_id: 'B', curated_compounds: [] }), null);
    assert.strictEqual(curatedProfileView(null), null);
    assert.strictEqual(curatedProfileView(undefined), null);
  });

  it('prints no benchmark when the prediction is not superseded and says why a benchmark has no value', () => {
    assert.strictEqual(curatedProfileView({ curated_compounds: [compound('a')] }).benchmark, null);
    const view = curatedProfileView({ curated_compounds: [compound('a')], predicted_benchmark: { smiles: 'C', withheld: { molecular_weight: 'no parse' }, note: 'n' } });
    assert.deepStrictEqual(view.benchmark, { note: 'n', values: [], why: 'no parse', scope: null }, 'a benchmark that records no scope (a report written before T454) has none: nothing is inferred');
  });

  it('reads what the superseded prediction is OF through the one reader (T730, T454): the properties of a core scaffold', () => {
    const benchmark = (extra) => ({ curated_compounds: [compound('a')], predicted_benchmark: { smiles: 'C', molecular_weight: 16.04, note: 'n', ...extra } });
    const scoped = curatedProfileView(benchmark({ structure_scope: 'core_scaffold' })).benchmark.scope;
    assert.deepStrictEqual(scoped, {
      scope: 'core_scaffold',
      label: 'Core scaffold',
      meaning: 'These properties are of the predicted core scaffold: no tailoring reaction is modelled, so it is not the final metabolite.',
    });
    assert.strictEqual(curatedProfileView(benchmark({ structure_scope: 'tailored_product' })).benchmark.scope.label, 'Tailored product');
    for (const value of [undefined, null, 'whole_metabolite', '', 3]) assert.strictEqual(curatedProfileView(benchmark({ structure_scope: value })).benchmark.scope, null, String(value));
  });

  it('never draws a zero for a missing value', () => {
    const view = curatedProfileView({ curated_compounds: [compound('a', { molecular_weight: null, qed: null })] });
    assert.deepStrictEqual(view.compounds[0].predicted, []);
  });
});
