// T806: the Chemistry set of the cluster table, `utils/clusterChemistry.ts`, without a browser: one group of rows for each cluster, one row for each compound of its structure of record (the curated
// compounds, or the one predicted structure), the cells of the cluster that span them, the line that says why a cluster has no structure, and the columns that exist for the rows a table lists.
// Records: REAL, cut down: the six clusters of NC_007199.1 of `curatedChemistry.records.json` (a curated compound set of one, of three and of none; the join's S1 label; two clusters with no structure).
// DERIVED by editing a record: a predicted structure with its classes and properties, a compound with no property, the five bioactivity scores, an older report with no record of the step.
// A battery of mutated copies of the module closes the file.
import { after, describe, it } from 'node:test';
import assert from 'node:assert';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

import * as cc from '../utils/clusterChemistry.ts';

const here = path.dirname(fileURLToPath(import.meta.url));
const clone = (value) => JSON.parse(JSON.stringify(value));
const SIX = Object.values(JSON.parse(fs.readFileSync(path.join(here, 'curatedChemistry.records.json'), 'utf-8')).records);
const byId = (suffix) => SIX.find((b) => b.consolidated_id.startsWith(`${suffix}_`));
const GLIOTOXIN = byId('BGC_007a');
const FUMIQUINAZOLINES = byId('BGC_008');
const NO_STRUCTURE = byId('BGC_001');

/** The cluster of BGC_007a with its curated structure of record taken away: Chemical Structure's own prediction is the structure, with its classes and properties (DERIVED). */
const predicted = () => {
  const b = clone(GLIOTOXIN);
  b.structure_prediction.structure_of_record = { basis: 'predicted', reason: 'no curated match: the structure of record is the structure Chemical Structure predicted', compound_names: [] };
  b.structure_prediction.curated_structures = [];
  b.structure_prediction.superseded_by_curated = false;
  Object.assign(b.chemical_classification, {
    curated_compounds: [],
    npclassifier_pathway: 'Amino acids and Peptides',
    npclassifier_superclass: 'Oligopeptides',
    npclassifier_class: 'Cyclic peptides',
    structure_scope: 'core_scaffold',
  });
  Object.assign(b.bioactivity_properties, { curated_compounds: [], molecular_weight: 396.5, logp: 1.25, tpsa: 90.1, hbd: 2, hba: 6, qed: 0.31, lipinski_violations: 0, structure_scope: 'core_scaffold' });
  return b;
};

/** The predicted cluster with the five propensity scores a predictor would write (no predictor is wired today: DERIVED, with the provenance that says they were computed). */
function scoredCluster() {
  const b = predicted();
  Object.assign(b.bioactivity_properties, { antibacterial_score: 0.2, antifungal_score: 0.8, cytotoxic_anticancer_score: 0.1, antiviral_score: 0.05, immunosuppressive_score: 0.3 });
  b.bioactivity_properties.metadata = { ...b.bioactivity_properties.metadata, provenance: { ...(b.bioactivity_properties.metadata?.provenance ?? {}), bioactivity_scores: 'funsuite-heuristic:test-scores' } };
  return b;
}

describe('A cluster is a group of rows: one for each compound of its structure of record (T806)', () => {
  it('lists the three curated compounds of a cluster in the record\'s order, each with its own classes and properties', () => {
    const row = cc.chemistryRow(FUMIQUINAZOLINES);
    assert.deepStrictEqual(row.compounds.map((c) => c.name), ['fumiquinazoline A', 'fumiquinazoline C', 'fumiquinazoline D']);
    assert.deepStrictEqual(row.compounds.map((c) => c.mw), [445.48, 443.46, 443.46]);
    assert.deepStrictEqual(row.compounds.map((c) => c.lipinski), [0, 0, 0]);
    assert.deepStrictEqual(row.compounds[0].npclassifier, ['Alkaloids', 'Anthranilic acid alkaloids', 'Quinazoline alkaloids']);
    assert.strictEqual(row.why, null);
    assert.strictEqual(row.basis, 'Curated compound set (S1)');
    assert.strictEqual(row.routeWord, 'Assembled');
  });

  it('takes the properties from the compound, not from the cluster, whose own values are empty by design (BP-6)', () => {
    assert.strictEqual(GLIOTOXIN.bioactivity_properties.qed, null, 'the cluster\'s own QED is null: its compounds were profiled');
    const [gliotoxin] = cc.chemistryRow(GLIOTOXIN).compounds;
    assert.strictEqual(gliotoxin.name, 'gliotoxin');
    assert.ok(gliotoxin.qed > 0.6 && gliotoxin.qed < 0.7);
    assert.strictEqual(gliotoxin.mw, 326.39);
    assert.strictEqual(gliotoxin.missing, null, 'a compound with a value has no "missing" line');
  });

  it('says why a cluster has no structure, in the producer\'s words, and lists no compound for it', () => {
    for (const b of [NO_STRUCTURE, byId('BGC_007b')]) {
      const row = cc.chemistryRow(b);
      assert.deepStrictEqual(row.compounds, []);
      assert.strictEqual(row.why, 'class recorded, no structure');
      assert.strictEqual(row.routeWord, 'Class only');
      assert.strictEqual(row.basis, 'No structure');
    }
  });

  it('keeps the cluster\'s own classes beside its compounds\' (MIBiG\'s, KnownClusterBlast\'s as evidence, the rule-based class)', () => {
    assert.deepStrictEqual(cc.chemistryRow(GLIOTOXIN).clusterClasses.map((c) => [c.id, c.value]), [['mibig', 'NRPS (BGC0003307)'], ['kcb', 'NRPS:'], ['rule', 'NRP']]);
    assert.deepStrictEqual(cc.chemistryRow(NO_STRUCTURE).clusterClasses.map((c) => [c.id, c.value]), [['rule', 'Terpene']]);
  });
});

describe('A predicted structure is one row, the Core scaffold chip and the cluster\'s own numbers (T806, DERIVED)', () => {
  it('names the one compound `Predicted structure`, with the scope of the record and the values of the cluster', () => {
    const row = cc.chemistryRow(predicted());
    assert.deepStrictEqual(row.compounds.map((c) => c.name), ['Predicted structure']);
    const [compound] = row.compounds;
    assert.strictEqual(compound.scope?.label, 'Core scaffold');
    assert.deepStrictEqual([compound.mw, compound.logp, compound.tpsa, compound.qed, compound.lipinski], [396.5, 1.25, 90.1, 0.31, 0]);
    assert.deepStrictEqual(compound.npclassifier, ['Amino acids and Peptides', 'Oligopeptides', 'Cyclic peptides']);
    assert.strictEqual(row.basis, 'Predicted structure');
  });

  it('carries no scope for a curated compound: a curated structure is not a core scaffold', () => {
    assert.ok(cc.chemistryRow(GLIOTOXIN).compounds.every((c) => c.scope === null));
  });
});

describe('A compound with no property says which tool gave none and why, and a cluster with none of the step\'s records says nothing (T806, DERIVED)', () => {
  it('words the missing properties of a curated compound from its own record', () => {
    const b = clone(FUMIQUINAZOLINES);
    for (const compound of b.bioactivity_properties.curated_compounds) Object.assign(compound, { molecular_weight: null, logp: null, tpsa: null, qed: null, lipinski_violations: null, hbd: null, hba: null });
    const row = cc.chemistryRow(b);
    assert.ok(row.compounds.every((c) => typeof c.missing === 'string' && c.missing.length > 0), 'every compound says what is missing');
    assert.ok(row.compounds.every((c) => [c.mw, c.logp, c.tpsa, c.qed, c.lipinski].every((v) => v === null)));
  });

  it('words the missing properties of a predicted structure from the cluster\'s tools: PIKAChU and ADMET-AI, each with its state', () => {
    const b = predicted();
    Object.assign(b.bioactivity_properties, { molecular_weight: null, logp: null, tpsa: null, hbd: null, hba: null, qed: null, lipinski_violations: null });
    const [compound] = cc.chemistryRow(b).compounds;
    assert.match(compound.missing ?? '', /PIKAChU \(molecular weight\): /);
    assert.match(compound.missing ?? '', /ADMET-AI: /);
  });

  it('has no route, no basis and no compound for a cluster of an older report that records none of the step', () => {
    const row = cc.chemistryRow({ consolidated_id: 'BGC_001_X', consensus_class: 'PKS', genes: [] });
    assert.deepStrictEqual([row.routeWord, row.basis, row.compounds, row.why, row.clusterClasses, row.topBioactivity], [null, null, [], null, [], null]);
    assert.deepStrictEqual(cc.chemistryColumns([row]), { structure: false, compound: false, classes: false, clusterClasses: false, properties: [], topBioactivity: false });
  });
});

describe('A column no cluster has a value for is not drawn (T431, T806)', () => {
  const columnsOf = (bgcs) => cc.chemistryColumns(cc.chemistryRows(bgcs));

  it('draws every column the six real clusters hold a value for, and none of the top bioactivity (no predictor is wired)', () => {
    assert.deepStrictEqual(columnsOf(SIX), { structure: true, compound: true, classes: true, clusterClasses: true, properties: ['mw', 'logp', 'tpsa', 'qed', 'lipinski'], topBioactivity: false });
  });

  it('draws the structure and the cluster classes but no compound column for clusters with no structure', () => {
    assert.deepStrictEqual(columnsOf([NO_STRUCTURE, byId('BGC_007b')]), { structure: true, compound: false, classes: false, clusterClasses: true, properties: [], topBioactivity: false });
  });

  it('draws a property only where some compound has it, in the order of the columns (DERIVED)', () => {
    const b = predicted();
    Object.assign(b.bioactivity_properties, { logp: null, tpsa: null, lipinski_violations: null });
    assert.deepStrictEqual(columnsOf([b]).properties, ['mw', 'qed']);
  });

  it('draws the top bioactivity only for a cluster that has the five scores (DERIVED)', () => {
    const b = scoredCluster();
    const rows = cc.chemistryRows([b, NO_STRUCTURE]);
    assert.strictEqual(rows[0].topBioactivity?.short, 'Antifungal');
    assert.strictEqual(rows[1].topBioactivity, null);
    assert.strictEqual(cc.chemistryColumns(rows).topBioactivity, true);
  });
});

describe('the battery can fail: mutated copies of the module disagree with it (T806)', () => {
  const utils = path.join(here, '..', 'utils');
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'funsuite-cluster-chemistry-'));
  after(() => fs.rmSync(dir, { recursive: true, force: true }));
  const abs = (name) => pathToFileURL(path.join(utils, name)).href;
  let n = 0;
  const loadMutant = async (from, to) => {
    const source = fs.readFileSync(path.join(utils, 'clusterChemistry.ts'), 'utf-8');
    assert.ok(source.includes(from), `mutation anchor missing: ${from} (utils/clusterChemistry.ts no longer has this shape)`);
    const body = source.replace(from, to).replace(/from '(\.\/[A-Za-z]+\.ts)'/g, (_, rel) => `from '${abs(rel.slice(2))}'`);
    const out = path.join(dir, `mutant-${n++}.ts`);
    fs.writeFileSync(out, body);
    return import(pathToFileURL(out).href);
  };
  const broken = (() => {
    const b = clone(FUMIQUINAZOLINES);
    for (const compound of b.bioactivity_properties.curated_compounds) Object.assign(compound, { molecular_weight: null, logp: null, tpsa: null, qed: null, lipinski_violations: null });
    return b;
  })();
  const scored = scoredCluster();
  const outputs = (m) =>
    JSON.stringify([
      SIX.map(m.chemistryRow),
      m.chemistryRow(predicted()),
      m.chemistryRow(broken),
      m.chemistryRow(scored),
      m.chemistryRow({ consolidated_id: 'BGC_001_X', consensus_class: 'PKS', genes: [] }),
      m.chemistryColumns(m.chemistryRows(SIX)),
      m.chemistryColumns(m.chemistryRows([{ consolidated_id: 'BGC_001_X', consensus_class: 'PKS', genes: [] }])),
      m.chemistryColumns(m.chemistryRows([NO_STRUCTURE, byId('BGC_007b')])),
      m.chemistryColumns(m.chemistryRows([scored])),
      m.chemistryColumns(m.chemistryRows([(() => { const b = predicted(); Object.assign(b.bioactivity_properties, { logp: null, tpsa: null, lipinski_violations: null }); return b; })()])),
      m.PROPERTY_IDS,
    ]);
  const real = outputs(cc);
  const MUTANTS = [
    ['a cluster with no structure lists a compound', "if (entry.kind === 'none') return { ...head, compounds: [], why: entry.why };", ''],
    ['the reason is not carried', "return { ...head, compounds: [], why: entry.why };", "return { ...head, compounds: [], why: null };"],
    ['a curated compound takes the cluster\'s values', 'measures.get(structure.key)', 'measures.get(PREDICTED_PROFILE_ROW)'],
    ['a curated compound takes the cluster\'s classes', 'classes.get(structure.key)', 'classes.get(PREDICTED_STRUCTURE_ROW)'],
    ['the predicted structure has another name', "const PREDICTED_NAME = 'Predicted structure';", "const PREDICTED_NAME = 'Synthesized Natural Product';"],
    ['the predicted structure carries no scope', 'measures.get(PREDICTED_PROFILE_ROW), classification?.scope ?? null)]', 'measures.get(PREDICTED_PROFILE_ROW), null)]'],
    ['a compound with values says it is missing one', 'missing: values.some((value) => value != null) ? null : missingWords(bgc, key),', 'missing: missingWords(bgc, key),'],
    ['a compound with none says nothing', 'missing: values.some((value) => value != null) ? null : missingWords(bgc, key),', 'missing: null,'],
    ['a missing value is read as 0', 'mw: measures?.physchem.mw ?? null,', 'mw: measures?.physchem.mw ?? 0,'],
    ['the basis of a record that records none is No structure', "basis: basis === 'not_recorded' ? null : BASIS_FACET_WORDS[basis],", "basis: BASIS_FACET_WORDS[basis === 'not_recorded' ? 'none' : basis],"],
    ['the route word is not carried', 'routeWord: routeLabel(bgc.structure_prediction),', 'routeWord: null,'],
    ['the cluster\'s classes are not carried', 'clusterClasses: clusterClassesView(bgc.chemical_classification),', 'clusterClasses: [],'],
    ['the top bioactivity is not carried', 'topBioactivity: topBioactivityScore(bgc.bioactivity_properties),', 'topBioactivity: null,'],
    ['the structure column is drawn for every table', 'structure: rows.some((row) => row.routeWord !== null || row.basis !== null),', 'structure: true,'],
    ['the compound column is drawn for every table', 'compound: compounds.length > 0,', 'compound: true,'],
    ['the classes column is drawn for every table', "classes: compounds.some((compound) => compound.npclassifier.length > 0 || compound.classyfire.length > 0),", 'classes: true,'],
    ['every property is a column', 'properties: PROPERTY_IDS.filter((id) => compounds.some((compound) => compound[id] !== null)),', 'properties: [...PROPERTY_IDS],'],
    ['the properties are in another order', "export const PROPERTY_IDS = ['mw', 'logp', 'tpsa', 'qed', 'lipinski'] as const;", "export const PROPERTY_IDS = ['lipinski', 'qed', 'tpsa', 'logp', 'mw'] as const;"],
    ['the top bioactivity column is drawn for every table', 'topBioactivity: rows.some((row) => row.topBioactivity !== null),', 'topBioactivity: true,'],
  ];
  for (const [name, from, to] of MUTANTS) {
    it(`notices: ${name}`, async () => {
      const mutant = await loadMutant(from, to);
      let found;
      try {
        found = outputs(mutant);
      } catch (error) {
        found = `the module stopped: ${error.message}`;
      }
      assert.notStrictEqual(found, real, `the battery did not notice: ${name}`);
    });
  }
});
