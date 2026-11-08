// T770 (the user's web review of 2026-11-08): the Step 4 and Step 5 tabs of a BGC, read by pure helpers from REAL records. `bgcTabs.records.json` holds the
// `chemical_classification.json` and `bioactivity_properties.json` records of SSB001884.1 (a Starship whose BGC matches MIBiG BGC0002173, a curated structure of record) and of two
// BGCs of the whole genome A. fumigatus Af293, cut down to the fields the tabs read (see its `_source`). Every helper is run unmutated and then with a mutant of its source: a
// check that does not fail on a wrong helper is not a check.
import { after, describe, it } from 'node:test';
import assert from 'node:assert';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

import { CHAMOIS_MIN_PROBABILITY, chamoisClassesByProbability } from '../utils/chamois.ts';
import { classificationTableView, clusterClassesView } from '../utils/curatedClassification.ts';
import { profileTableView } from '../utils/curatedProfile.ts';
import { deepPkMatrix, deepPkReading } from '../utils/deeppk.ts';

const here = path.dirname(fileURLToPath(import.meta.url));
const repoRoot = path.resolve(here, '..', '..', '..');
const records = JSON.parse(fs.readFileSync(path.join(here, 'bgcTabs.records.json'), 'utf-8'));
const clone = (value) => JSON.parse(JSON.stringify(value));
const SSB = records.ssb001884;
const AF015 = records.af293['BGC_015_NC_007196.1'];
const AF045 = records.af293['BGC_045_NC_007199.1'];

describe('CHAMOIS ChemOnt classes count only at probability >= 0.9 (the user\'s decision of 2026-11-08)', () => {
  const defaults = fs.readFileSync(path.join(repoRoot, 'src', 'funsuite_bgc_np', 'defaults.py'), 'utf-8');
  const block = (classes, threshold = 0.9) => ({ method: 'upstream:chamois@0.2.2', genbank_file: 'r.gbk', record_name: 'r', probability_threshold: threshold, classes });
  const k = (id, probability) => ({ chemont_id: `CHEMONTID:${String(id).padStart(7, '0')}`, name: `class ${id}`, probability });

  it('is the producer\'s constant: TOOL_DEFAULTS["chamois"]["min_probability"]', () => {
    const match = defaults.match(/"chamois": \{"min_probability": ([0-9.]+)\}/);
    assert.ok(match, 'defaults.py holds the floor');
    assert.strictEqual(CHAMOIS_MIN_PROBABILITY, Number(match[1]));
    assert.strictEqual(CHAMOIS_MIN_PROBABILITY, 0.9);
    const python = fs.readFileSync(path.join(repoRoot, 'src', 'funsuite_bgc_np', 'chamois.py'), 'utf-8');
    assert.match(python, /MIN_PROBABILITY: float = TOOL_DEFAULTS\["chamois"\]\["min_probability"\]/);
  });

  it('keeps a class at the floor and drops one just under it, most probable first, values untouched', () => {
    const shown = chamoisClassesByProbability(block([k(1, 0.8999), k(2, 0.9), k(3, 0.95), k(4, 0.5), k(5, 1)]));
    assert.deepStrictEqual(shown.map((c) => c.chemont_id), ['CHEMONTID:0000005', 'CHEMONTID:0000003', 'CHEMONTID:0000002']);
    assert.deepStrictEqual(shown.map((c) => c.probability), [1, 0.95, 0.9]);
  });

  it('reads a report written under the earlier floor (upstream\'s own call, 0.5) at 0.9 too, and a new report unchanged', () => {
    const real = AF015.chemical_classification.chamois;
    assert.strictEqual(real.probability_threshold, 0.5, 'the real record is from before the floor');
    assert.ok(real.classes.length > chamoisClassesByProbability(real).length, 'it holds classes between 0.5 and 0.9');
    assert.ok(chamoisClassesByProbability(real).every((c) => c.probability >= 0.9));
    const fresh = block(real.classes.filter((c) => c.probability >= 0.9));
    assert.deepStrictEqual(chamoisClassesByProbability(fresh), chamoisClassesByProbability(real), 'a report written under the new floor shows the same classes');
    assert.deepStrictEqual(chamoisClassesByProbability(block([])), []);
  });

  describe('mutants of utils/chamois.ts are noticed', () => {
    const utils = path.join(here, '..', 'utils');
    const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'chamois-'));
    after(() => fs.rmSync(dir, { recursive: true, force: true }));
    for (const f of fs.readdirSync(utils).filter((n) => n.endsWith('.ts'))) fs.copyFileSync(path.join(utils, f), path.join(dir, f));
    const source = fs.readFileSync(path.join(utils, 'chamois.ts'), 'utf-8');
    let n = 0;
    const load = async (from, to) => {
      assert.ok(source.includes(from), `mutation anchor missing: ${from}`);
      const file = path.join(dir, `chamois-mutant-${n++}.ts`);
      fs.writeFileSync(file, source.replace(from, to));
      return import(pathToFileURL(file).href);
    };
    const checks = (m) => {
      const wrong = [];
      const shown = m.chamoisClassesByProbability(block([k(1, 0.8999), k(2, 0.9), k(3, 0.95), k(4, 0.5), k(5, 1)])).map((c) => c.chemont_id.slice(-1));
      if (shown.join('') !== '532') wrong.push(`the classes at the floor, most probable first (${shown})`);
      if (m.CHAMOIS_MIN_PROBABILITY !== 0.9) wrong.push('the floor is 0.9');
      return wrong;
    };
    const MUTANTS = [
      ['the floor is exclusive', 'c.probability >= CHAMOIS_MIN_PROBABILITY', 'c.probability > CHAMOIS_MIN_PROBABILITY'],
      ['the floor is upstream\'s call', 'export const CHAMOIS_MIN_PROBABILITY = 0.9;', 'export const CHAMOIS_MIN_PROBABILITY = 0.5;'],
      ['no floor is applied', 'prediction.classes.filter((c) => c.probability >= CHAMOIS_MIN_PROBABILITY).sort', 'prediction.classes.sort'],
      ['the order is by name', '.sort((a, b) => b.probability - a.probability)', '.sort((a, b) => a.name.localeCompare(b.name))'],
      ['the floor is a ceiling', 'c.probability >= CHAMOIS_MIN_PROBABILITY', 'c.probability <= CHAMOIS_MIN_PROBABILITY'],
    ];
    it('is clean when unmutated', async () => {
      assert.deepStrictEqual(checks(await import(pathToFileURL(path.join(dir, 'chamois.ts')).href)), []);
    });
    for (const [name, from, to] of MUTANTS) {
      it(`fails when ${name}`, async () => {
        assert.ok(checks(await load(from, to)).length > 0, `no check noticed: ${name}`);
      });
    }
  });
});

describe('the table of the classes of the compounds (Step 4 tab)', () => {
  it('SSB001884.1: one row for each curated compound, NP-Classifier pathway / superclass / class and ClassyFire superclass / class / subclass', () => {
    const view = classificationTableView(SSB.chemical_classification);
    assert.strictEqual(view.basis, 'curated');
    assert.deepStrictEqual(view.rows.map((r) => r.name), ['21-β-H-hopane-3beta, 22-diol', 'compound 3', 'fumihopaside A']);
    assert.deepStrictEqual(view.rows[0].npclassifier, ['Terpenoids', 'Triterpenoids', 'Hopane and Moretane triterpenoids']);
    assert.deepStrictEqual(view.rows[0].classyfire, ['Lipids and lipid-like molecules', 'Prenol lipids', 'Hopanoids']);
    assert.deepStrictEqual(view.rows[2].classyfire, ['Lipids and lipid-like molecules', 'Prenol lipids', 'Terpene glycosides']);
    assert.strictEqual(view.rows[0].origin, 'curated:mibig:BGC0002173');
    assert.strictEqual(view.scope, null, 'curated compounds have no core-scaffold chip');
    assert.strictEqual(view.benchmark, null, 'the prediction is not superseded here by a classified one');
    assert.strictEqual(view.hasCuratedClasses, false);
    assert.strictEqual(view.anyStereoFree, false);
    assert.deepStrictEqual(view.rows.flatMap((r) => r.failures), []);
  });

  it('the cluster\'s own classes are said once: MIBiG\'s, KnownClusterBlast\'s as evidence, the rule-based class', () => {
    const rows = clusterClassesView(SSB.chemical_classification);
    assert.deepStrictEqual(rows.map((r) => [r.id, r.value]), [
      ['mibig', 'terpene:Unknown; saccharide (BGC0002173)'],
      ['kcb', 'terpene+saccharide'],
      ['rule', 'Terpene'],
    ]);
    assert.match(rows[0].label, /curated donor entry/);
    // KnownClusterBlast's class is evidence only where it is not already the MIBiG class (a cluster with no curated match)
    const af = clusterClassesView(AF015.chemical_classification);
    assert.deepStrictEqual(af.map((r) => r.id), ['mibig', 'rule']);
    assert.match(af[0].label, /KnownClusterBlast/);
    assert.deepStrictEqual(clusterClassesView(null), []);
    assert.deepStrictEqual(clusterClassesView({ bgc_id: 'B' }), []);
  });

  it('Af293 (a whole genome): one row, the predicted structure, with the core-scaffold chip where the record has the scope; ClassyFire\'s empty column is a failure line of the tab', () => {
    const view = classificationTableView(AF015.chemical_classification);
    assert.strictEqual(view.basis, 'predicted');
    assert.strictEqual(view.rows.length, 1);
    assert.strictEqual(view.rows[0].name, 'Predicted structure');
    assert.deepStrictEqual(view.rows[0].npclassifier, ['Alkaloids; Amino acids and Peptides', 'Peptide alkaloids', 'Other indole diketopiperazine alkaloids']);
    assert.deepStrictEqual(view.rows[0].classyfire, []);
    assert.strictEqual(view.rows[0].origin, null);
    assert.strictEqual(view.scope, null, 'this report is from before the scope was recorded');
    const scoped = clone(AF015.chemical_classification);
    scoped.structure_scope = 'core_scaffold';
    assert.strictEqual(classificationTableView(scoped).scope.label, 'Core scaffold');
  });

  it('a class of the compound without stereochemistry is marked, with both InChIKeys; an exact answer and an older report are not', () => {
    const stereo = clone(AF045.chemical_classification);
    stereo.classyfire_superclass = 'Organic acids and derivatives';
    stereo.classyfire_class = 'Carboxylic acids and derivatives';
    stereo.metadata.classyfire = { inchikey: 'AAAAAAAAAAAAAA-BBBBBBBBBB-N', entity_inchikey: 'AAAAAAAAAAAAAA-UHFFFAOYSA-N', matched_on: 'stereo_free_inchikey' };
    const view = classificationTableView(stereo);
    assert.strictEqual(view.anyStereoFree, true);
    assert.strictEqual(view.rows[0].stereoFree.keys, 'Asked for AAAAAAAAAAAAAA-BBBBBBBBBB-N; ClassyFire answered AAAAAAAAAAAAAA-UHFFFAOYSA-N.');
    stereo.metadata.classyfire.matched_on = 'exact_inchikey';
    assert.strictEqual(classificationTableView(stereo).anyStereoFree, false);
    delete stereo.metadata.classyfire.matched_on;
    assert.strictEqual(classificationTableView(stereo).anyStereoFree, false, 'never inferred from the keys');
    // without a ClassyFire label there is nothing to mark
    const none = clone(AF045.chemical_classification);
    none.metadata.classyfire = { inchikey: 'AAAAAAAAAAAAAA-BBBBBBBBBB-N', entity_inchikey: 'AAAAAAAAAAAAAA-UHFFFAOYSA-N', matched_on: 'stereo_free_inchikey' };
    assert.strictEqual(classificationTableView(none).anyStereoFree, false);
  });

  it('a tool that FAILED for a compound is one failure; a skipped or withheld answer is nothing', () => {
    const rec = clone(SSB.chemical_classification);
    rec.curated_compounds[1].npclassifier_pathway = null;
    rec.curated_compounds[1].npclassifier_superclass = null;
    rec.curated_compounds[1].npclassifier_class = null;
    rec.curated_compounds[1].metadata.npclassifier_error = 'the driver exited with 1';
    rec.curated_compounds[2].classyfire_superclass = null;
    rec.curated_compounds[2].classyfire_class = null;
    rec.curated_compounds[2].classyfire_subclass = null;
    rec.curated_compounds[2].metadata.classyfire_error = 'skipped (--skip-classyfire)';
    rec.curated_compounds[0].metadata.withheld = { npclassifier: 'fragment' };
    const view = classificationTableView(rec);
    assert.deepStrictEqual(view.rows[1].failures, [{ tool: 'NP-Classifier', why: 'the driver exited with 1' }]);
    assert.deepStrictEqual(view.rows[2].failures, [], 'a skipped tool is no failure');
    assert.deepStrictEqual(view.rows[0].failures, []);
    assert.deepStrictEqual(view.rows[2].classyfire, []);
  });

  it('MIBiG\'s own classes of a compound are a column only when a compound has some; a cluster with no label has no table', () => {
    const rec = clone(SSB.chemical_classification);
    rec.curated_compounds[0].curated_classes = ['Terpene:Triterpene'];
    const view = classificationTableView(rec);
    assert.strictEqual(view.hasCuratedClasses, true);
    assert.deepStrictEqual(view.rows[0].curatedClasses, ['Terpene:Triterpene']);
    assert.strictEqual(classificationTableView(null), null);
    assert.strictEqual(classificationTableView({ bgc_id: 'B', metadata: {} }), null);
    const unlabelled = clone(AF015.chemical_classification);
    for (const f of ['npclassifier_pathway', 'npclassifier_superclass', 'npclassifier_class']) unlabelled[f] = null;
    assert.strictEqual(classificationTableView(unlabelled), null, 'no label, no table: the tab says which tool failed');
  });

  it('the superseded prediction is a benchmark with the producer\'s sentence and the scope of the predicted scaffold', () => {
    const rec = clone(SSB.chemical_classification);
    rec.predicted_benchmark = { smiles: 'CC', npclassifier_pathway: 'Amino acids and Peptides', npclassifier_superclass: null, npclassifier_class: 'Cyclic peptides', structure_scope: 'core_scaffold', note: 'Benchmark only: the prediction.', method: 'funsuite-heuristic:x' };
    const view = classificationTableView(rec);
    assert.strictEqual(view.benchmark.note, 'Benchmark only: the prediction.');
    assert.strictEqual(view.benchmark.labels, 'Amino acids and Peptides / Cyclic peptides');
    assert.strictEqual(view.benchmark.scope.label, 'Core scaffold');
  });

  describe('mutants of utils/curatedClassification.ts are noticed', () => {
    const utils = path.join(here, '..', 'utils');
    const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'classes-'));
    after(() => fs.rmSync(dir, { recursive: true, force: true }));
    for (const f of fs.readdirSync(utils).filter((n) => n.endsWith('.ts'))) fs.copyFileSync(path.join(utils, f), path.join(dir, f));
    const source = fs.readFileSync(path.join(utils, 'curatedClassification.ts'), 'utf-8');
    let n = 0;
    const load = async (from, to) => {
      assert.ok(source.includes(from), `mutation anchor missing: ${from}`);
      const file = path.join(dir, `classes-mutant-${n++}.ts`);
      fs.writeFileSync(file, source.replace(from, to));
      return import(pathToFileURL(file).href);
    };
    const checks = (m) => {
      const wrong = [];
      const ssb = m.classificationTableView(SSB.chemical_classification);
      if (ssb.rows.length !== 3) wrong.push('a row for each compound');
      if (ssb.rows[0].npclassifier.join('/') !== 'Terpenoids/Triterpenoids/Hopane and Moretane triterpenoids') wrong.push('NP-Classifier pathway / superclass / class');
      if (ssb.rows[0].classyfire.join('/') !== 'Lipids and lipid-like molecules/Prenol lipids/Hopanoids') wrong.push('ClassyFire superclass / class / subclass');
      const af = m.classificationTableView(AF015.chemical_classification);
      if (af.basis !== 'predicted' || af.rows.length !== 1) wrong.push('a predicted structure is one row');
      if (af.rows[0].classyfire.length !== 0) wrong.push('a tool with no label has no levels');
      if (m.clusterClassesView(SSB.chemical_classification).map((r) => r.id).join() !== 'mibig,kcb,rule') wrong.push('the cluster classes, each once');
      const same = clone(AF015.chemical_classification);
      same.kcb_cluster_type = same.mibig_chemical_class;
      if (m.clusterClassesView(same).map((r) => r.id).join() !== 'mibig,rule') wrong.push('KnownClusterBlast\'s class is not said twice');
      const unlabelled = clone(AF015.chemical_classification);
      for (const field of ['npclassifier_pathway', 'npclassifier_superclass', 'npclassifier_class']) unlabelled[field] = null;
      if (m.classificationTableView(unlabelled) !== null) wrong.push('no label, no table');
      const stereo = clone(AF045.chemical_classification);
      stereo.classyfire_superclass = 'S';
      stereo.classyfire_class = 'C';
      stereo.metadata.classyfire = { inchikey: 'A-B-N', entity_inchikey: 'A-UHFFFAOYSA-N', matched_on: 'stereo_free_inchikey' };
      if (m.classificationTableView(stereo).anyStereoFree !== true) wrong.push('a stereo-free class is marked');
      stereo.metadata.classyfire.matched_on = 'exact_inchikey';
      if (m.classificationTableView(stereo).anyStereoFree !== false) wrong.push('an exact class is not');
      const failed = clone(SSB.chemical_classification);
      failed.curated_compounds[1].metadata.npclassifier_error = 'boom';
      failed.curated_compounds[2].metadata.classyfire_error = 'skipped (--skip-classyfire)';
      const f = m.classificationTableView(failed);
      if (f.rows[1].failures.length !== 1 || f.rows[2].failures.length !== 0) wrong.push('a failure is said, a skip is not');
      if (m.classificationTableView(null) !== null) wrong.push('no record, no table');
      return wrong;
    };
    const MUTANTS = [
      ['the superclass of NP-Classifier is dropped', 'levels(compound.npclassifier_pathway, compound.npclassifier_superclass, compound.npclassifier_class)', 'levels(compound.npclassifier_pathway, compound.npclassifier_class)'],
      ['the subclass of ClassyFire is dropped', 'levels(compound.classyfire_superclass, compound.classyfire_class, compound.classyfire_subclass)', 'levels(compound.classyfire_superclass, compound.classyfire_class)'],
      ['a skipped tool is a failure', 'return reason && !isSkippedReason(reason.message) ? { tool, why: reason.message } : null;', 'return reason ? { tool, why: reason.message } : null;'],
      ['KnownClusterBlast\'s class is said twice', 'if (kcb && kcb !== mibig) rows.push', 'if (kcb) rows.push'],
      ['every class is stereo-free', "return match.state === 'stereo_free' ? { keys: match.keys } : null;", 'return { keys: match.keys };'],
      ['an exact class is stereo-free', "return match.state === 'stereo_free' ? { keys: match.keys } : null;", "return match.state !== 'no_answer' ? { keys: match.keys } : null;"],
      ['a prediction with no label has a row', 'if (np.length === 0 && cf.length === 0) return null;', ''],
      ['the rule-based class is dropped', "if (rule) rows.push({ id: 'rule'", "if (false) rows.push({ id: 'rule'"],
      ['the predicted row wears the curated basis', "basis: 'predicted',\n    rows: [{ key: PREDICTED_STRUCTURE_ROW", "basis: 'curated',\n    rows: [{ key: PREDICTED_STRUCTURE_ROW"],
    ];
    it('is clean when unmutated', async () => {
      assert.deepStrictEqual(checks(await import(pathToFileURL(path.join(dir, 'curatedClassification.ts')).href)), []);
    });
    for (const [name, from, to] of MUTANTS) {
      it(`fails when ${name}`, async () => {
        assert.ok(checks(await load(from, to)).length > 0, `no check noticed: ${name}`);
      });
    }
  });
});

describe('Deep-PK: every endpoint, in the service\'s own categories, one column for each compound (Step 5 tab)', () => {
  const profile = (record, i = 0) => (record.curated_compounds ?? [])[i]?.deeppk ?? record.deeppk;
  const SIZES = [['Absorption', 8], ['Distribution', 5], ['Metabolism', 13], ['Excretion', 3], ['Toxicity', 35], ['General Properties', 9]];

  it('lists all 73 endpoints of a real answer in its six categories', () => {
    const matrix = deepPkMatrix([{ key: 'a', name: 'A', profile: profile(SSB.bioactivity_properties) }]);
    assert.deepStrictEqual(matrix.sections.map((s) => [s.category, s.rows.length]), SIZES);
    assert.strictEqual(matrix.endpoints, 73);
    assert.deepStrictEqual(matrix.columns, [{ key: 'a', name: 'A' }]);
    assert.deepStrictEqual(matrix.methods, ['upstream:deep-pk@2026-11-05']);
    assert.deepStrictEqual(matrix.retrieved, ['2026-11-05']);
  });

  it('puts the three compounds of SSB001884.1 side by side, each cell the compound\'s own answer', () => {
    const view = profileTableView(SSB.bioactivity_properties);
    const matrix = view.deeppk;
    assert.deepStrictEqual(matrix.columns.map((c) => c.name), ['21-β-H-hopane-3beta, 22-diol', 'compound 3', 'fumihopaside A']);
    const caco = matrix.sections[0].rows.find((r) => r.name === 'Caco-2 (logPaap)');
    assert.deepStrictEqual(caco.cells.map((c) => c.value), ['-4.81', '-5.39', '-5.92']);
    assert.deepStrictEqual(caco.cells.map((c) => c.probability), [null, null, null], 'a regression endpoint has no probability');
    const hia = matrix.sections[0].rows.find((r) => r.name === 'Human Intestinal Absorption');
    assert.deepStrictEqual(hia.cells.map((c) => [c.value, c.probability, c.note]), [['Absorbed', '0.984', 'High Confidence'], ['Absorbed', '0.967', 'High Confidence'], ['Absorbed', '0.856', 'High Confidence']]);
    // each compound's column is its own answer, endpoint by endpoint
    SSB.bioactivity_properties.curated_compounds.forEach((compound, column) => {
      let row = 0;
      for (const section of matrix.sections) {
        for (const r of section.rows) {
          const endpoint = compound.deeppk.endpoints.filter((e) => e.category === section.category)[section.rows.indexOf(r)];
          assert.strictEqual(r.cells[column].value, String(endpoint.prediction), `${compound.name} ${endpoint.name}`);
          row++;
        }
      }
      assert.strictEqual(row, 73);
    });
  });

  it('an endpoint a compound\'s answer lacks is a null cell, never a value; a category the service adds is kept after the known ones', () => {
    const a = clone(profile(SSB.bioactivity_properties, 0));
    const b = clone(profile(SSB.bioactivity_properties, 1));
    b.endpoints = b.endpoints.filter((e) => e.name !== 'Caco-2 (logPaap)');
    b.endpoints.push({ category: 'Novel', name: 'x', task: 'regression', prediction: 1, probability: null, interpretation: 'None' });
    const matrix = deepPkMatrix([{ key: 'a', name: 'A', profile: a }, { key: 'b', name: 'B', profile: b }]);
    const caco = matrix.sections[0].rows.find((r) => r.name === 'Caco-2 (logPaap)');
    assert.strictEqual(caco.cells[1], null);
    assert.strictEqual(caco.cells[0].value, '-4.81');
    assert.strictEqual(matrix.sections.at(-1).category, 'Novel');
    assert.strictEqual(matrix.sections.at(-1).rows[0].cells[0], null);
    assert.strictEqual(matrix.endpoints, 74);
  });

  it('a compound with no answer has no column; no answer at all is no matrix', () => {
    const matrix = deepPkMatrix([{ key: 'a', name: 'A', profile: null }, { key: 'b', name: 'B', profile: profile(SSB.bioactivity_properties, 1) }]);
    assert.deepStrictEqual(matrix.columns.map((c) => c.key), ['b']);
    assert.strictEqual(deepPkMatrix([{ key: 'a', name: 'A', profile: null }]), null);
    assert.strictEqual(deepPkMatrix([]), null);
    assert.strictEqual(deepPkMatrix([{ key: 'a', name: 'A', profile: { ...profile(SSB.bioactivity_properties), endpoints: [] } }]), null);
  });

  it('reads an endpoint in the service\'s own words: the prediction, its probability, and only what the interpretation adds', () => {
    const e = (prediction, probability, interpretation) => ({ category: 'C', name: 'N', task: probability === null ? 'regression' : 'classification', prediction, probability, interpretation });
    assert.deepStrictEqual(deepPkReading(e('Safe', 0.91, 'Safe  (High Confidence)')), { value: 'Safe', probability: '0.91', note: 'High Confidence' });
    assert.deepStrictEqual(deepPkReading(e('Toxic', 0.5, 'Toxic')), { value: 'Toxic', probability: '0.5', note: null });
    assert.deepStrictEqual(deepPkReading(e(-4.46, null, 'Proper Value:  > 2 x 10-6cm/s')), { value: '-4.46', probability: null, note: 'Proper Value: > 2 x 10-6cm/s' });
    assert.deepStrictEqual(deepPkReading(e(7.1, null, 'None')), { value: '7.1', probability: null, note: null });
    assert.deepStrictEqual(deepPkReading(e(-1.71, null, '- ')), { value: '-1.71', probability: null, note: null }, 'a dash says nothing');
    assert.deepStrictEqual(deepPkReading(e(398.13, null, 'BP<25: gas')), { value: '398.13', probability: null, note: 'BP<25: gas' });
    assert.deepStrictEqual(deepPkReading(e(12.54, null, null)), { value: '12.54', probability: null, note: null });
    assert.strictEqual(deepPkReading(e('Inhibitor', 0, 'Inhibitor (Low Confidence)')).probability, '0', 'a zero probability is a probability');
  });

  describe('mutants of utils/deeppk.ts are noticed', () => {
    const utils = path.join(here, '..', 'utils');
    const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'deeppk-'));
    after(() => fs.rmSync(dir, { recursive: true, force: true }));
    for (const f of fs.readdirSync(utils).filter((n) => n.endsWith('.ts'))) fs.copyFileSync(path.join(utils, f), path.join(dir, f));
    const source = fs.readFileSync(path.join(utils, 'deeppk.ts'), 'utf-8');
    let n = 0;
    const load = async (from, to) => {
      assert.ok(source.includes(from), `mutation anchor missing: ${from}`);
      const file = path.join(dir, `deeppk-mutant-${n++}.ts`);
      fs.writeFileSync(file, source.replace(from, to));
      return import(pathToFileURL(file).href);
    };
    const checks = (m) => {
      const wrong = [];
      const three = SSB.bioactivity_properties.curated_compounds.map((c) => ({ key: c.key, name: c.name, profile: c.deeppk }));
      const matrix = m.deepPkMatrix(three);
      if (matrix.sections.map((s) => s.rows.length).join() !== '8,5,13,3,35,9') wrong.push('the six categories, in order');
      if (matrix.endpoints !== 73) wrong.push('all 73');
      if (matrix.columns.length !== 3) wrong.push('a column for each compound');
      if (matrix.sections[0].rows[0].cells.map((c) => c.value).join() !== '-4.81,-5.39,-5.92') wrong.push('each cell its compound\'s');
      const b = clone(three[1].profile);
      b.endpoints = b.endpoints.filter((e) => e.name !== 'Caco-2 (logPaap)');
      if (m.deepPkMatrix([three[0], { ...three[1], profile: b }]).sections[0].rows.find((r) => r.name === 'Caco-2 (logPaap)').cells[1] !== null) wrong.push('a lacking endpoint is null');
      if (m.deepPkMatrix([{ key: 'a', name: 'A', profile: null }]) !== null) wrong.push('no answer, no matrix');
      const r = (prediction, probability, interpretation) => m.deepPkReading({ category: 'C', name: 'N', task: 'x', prediction, probability, interpretation });
      if (JSON.stringify(r('Safe', 0.91, 'Safe  (High Confidence)')) !== JSON.stringify({ value: 'Safe', probability: '0.91', note: 'High Confidence' })) wrong.push('the confidence words, without the prediction repeated');
      if (r(-4.46, null, 'Proper Value:  > 2 x 10-6cm/s').note !== 'Proper Value: > 2 x 10-6cm/s') wrong.push('a regression endpoint keeps its reading');
      if (r(-1.71, null, '- ').note !== null) wrong.push('a dash says nothing');
      if (r('Inhibitor', 0, 'Inhibitor').probability !== '0') wrong.push('a zero probability is a probability');
      return wrong;
    };
    const MUTANTS = [
      ['the categories are alphabetical', '[...known, ...[...rowOrder.keys()].filter', '[...[...rowOrder.keys()].sort(), ...[].filter'],
      ['the cells are matched by position', 'readings[column].set(id, deepPkReading(endpoint));', 'readings[column].set(`${endpoint.category}\\u0000${endpoint.name}\\u00001`, deepPkReading(endpoint)); if (column > 0) readings[column].clear();'],
      ['a lacking endpoint takes the first compound\'s value', 'cells: readings.map((byId) => byId.get(row.id) ?? null)', 'cells: readings.map((byId) => byId.get(row.id) ?? readings[0].get(row.id) ?? null)'],
      ['a compound with no answer is a column', 'const answered = compounds.filter((c): c is { key: string; name: string; profile: DeepPKProfile } => !!c.profile && c.profile.endpoints.length > 0);\n  if (answered.length === 0) return null;', 'const answered = compounds as Array<{ key: string; name: string; profile: DeepPKProfile }>;\n  if (answered.length === 0) return null;'],
      ['the probability is rounded', "probability: typeof endpoint.probability === 'number' ? String(endpoint.probability) : null", "probability: typeof endpoint.probability === 'number' ? endpoint.probability.toFixed(1) : null"],
      ['a zero probability is no probability', "probability: typeof endpoint.probability === 'number' ?", "probability: endpoint.probability ?"],
      ['the prediction is repeated', 'note = rest === \'\' ? null : rest;', 'note = interpretation;'],
      ['a dash is a note', "if (note !== null && !/[A-Za-z0-9]/.test(note)) note = null;", ''],
      ['the endpoints are not counted', 'endpoints: sections.reduce((n, section) => n + section.rows.length, 0),', 'endpoints: sections.length,'],
    ];
    it('is clean when unmutated', async () => {
      assert.deepStrictEqual(checks(await import(pathToFileURL(path.join(dir, 'deeppk.ts')).href)), []);
    });
    for (const [name, from, to] of MUTANTS) {
      it(`fails when ${name}`, async () => {
        let wrong;
        try {
          wrong = checks(await load(from, to));
        } catch {
          wrong = ['the mutant does not run'];
        }
        assert.ok(wrong.length > 0, `no check noticed: ${name}`);
      });
    }
  });
});

describe('the table of the properties of the compounds (Step 5 tab)', () => {
  it('SSB001884.1: a row for each curated compound, and a column only for a property some compound has', () => {
    const view = profileTableView(SSB.bioactivity_properties);
    assert.strictEqual(view.basis, 'curated');
    assert.deepStrictEqual(view.rows.map((r) => r.name), ['21-β-H-hopane-3beta, 22-diol', 'compound 3', 'fumihopaside A']);
    assert.deepStrictEqual(view.columns.map((c) => c.id), ['mw', 'logp', 'tpsa', 'hbd', 'hba', 'qed', 'lipinski'], 'RotB is not drawn: no compound has it');
    assert.deepStrictEqual(view.rows[0].values, { mw: '444.74', logp: '7.22', tpsa: '40.5', hbd: '2', hba: '2', rotb: null, qed: '0.45', lipinski: '1' });
    assert.deepStrictEqual(view.rows[2].values.lipinski, '2');
    assert.strictEqual(view.hasObservations, false, 'MIBiG records no bioactivity for these compounds: no column, no sentence');
    assert.deepStrictEqual(view.rows.map((r) => [r.observationCount, r.comparison, r.deeppkWhy]), [[0, null, null], [0, null, null], [0, null, null]]);
    assert.deepStrictEqual(view.rows.flatMap((r) => r.failures), []);
    assert.strictEqual(view.scope, null);
    assert.strictEqual(view.benchmark, null);
  });

  it('Af293 (a whole genome): one row, the predicted structure, its own Deep-PK answer', () => {
    const view = profileTableView(AF045.bioactivity_properties);
    assert.strictEqual(view.basis, 'predicted');
    assert.strictEqual(view.rows.length, 1);
    assert.strictEqual(view.rows[0].name, 'Predicted structure');
    assert.deepStrictEqual(view.rows[0].values, { mw: '399.45', logp: '-0.28', tpsa: '132.2', hbd: '5', hba: '4', rotb: null, qed: '0.48', lipinski: '0' });
    assert.strictEqual(view.deeppk.endpoints, 73);
    assert.strictEqual(view.hasObservations, false);
    const scoped = clone(AF045.bioactivity_properties);
    scoped.structure_scope = 'core_scaffold';
    assert.strictEqual(profileTableView(scoped).scope.label, 'Core scaffold');
  });

  it('curated bioactivities are counted where MIBiG records some, and a comparison is said only where a rule compared something', () => {
    const rec = clone(SSB.bioactivity_properties);
    rec.curated_compounds[0].curated_bioactivities = [{ name: 'antifungal', observed: true, references: ['doi:10.1/x'] }, { name: 'cytotoxic', observed: false, references: [] }];
    let view = profileTableView(rec);
    assert.strictEqual(view.hasObservations, true);
    assert.deepStrictEqual(view.rows.map((r) => r.observationCount), [2, 0, 0]);
    assert.strictEqual(view.rows[0].comparison, null, 'no rule compared anything: nothing to say, and it is not agreement');
    rec.curated_compounds[0].contradicts_curated = false;
    rec.curated_compounds[0].activity_comparison = { rules: 1, compared: 2, reason: null, method: 'funsuite-heuristic:curated-activity-contradiction' };
    view = profileTableView(rec);
    assert.strictEqual(view.rows[0].comparison, 'Compared 2 pairs of curated observation and predicted endpoint: none contradicts.');
    rec.curated_compounds[0].contradicts_curated = true;
    rec.curated_compounds[0].contradictions = [{ curated_name: 'antifungal', curated_observed: true, source: 'deeppk', endpoint: 'Fungal', predicted: 'Inactive', rule: 'r' }];
    view = profileTableView(rec);
    assert.match(view.rows[0].comparison, /contradicts a curated observation: antifungal \(observed\) against Fungal predicted Inactive/);
  });

  it('a compound Deep-PK was asked about and did not answer says why, once; Deep-PK not asked says nothing', () => {
    const rec = clone(SSB.bioactivity_properties);
    rec.curated_compounds[0].deeppk = null;
    rec.curated_compounds[0].metadata.deeppk_error = 'HTTP 500 from Deep-PK';
    rec.curated_compounds[1].deeppk = null;
    rec.curated_compounds[2].deeppk = null;
    rec.curated_compounds[2].metadata.deeppk_error = 'skipped (--skip-deeppk)';
    const view = profileTableView(rec);
    assert.deepStrictEqual(view.rows.map((r) => r.deeppkWhy), ['HTTP 500 from Deep-PK', 'The record gives no reason.', null]);
    assert.strictEqual(view.deeppk, null);
    for (const c of rec.curated_compounds) c.metadata.deeppk_requested = false;
    assert.deepStrictEqual(profileTableView(rec).rows.map((r) => r.deeppkWhy), [null, null, null]);
  });

  it('a tool that FAILED for a compound is one failure; the properties it did give are kept', () => {
    const rec = clone(SSB.bioactivity_properties);
    rec.curated_compounds[1].molecular_weight = null;
    rec.curated_compounds[1].metadata.molecular_weight_error = 'PIKAChU could not parse the SMILES';
    rec.curated_compounds[2].qed = null;
    rec.curated_compounds[2].metadata.admet_ai_error = 'skipped (--skip-admet-ai)';
    const view = profileTableView(rec);
    assert.deepStrictEqual(view.rows[1].failures, [{ tool: 'PIKAChU', why: 'PIKAChU could not parse the SMILES' }]);
    assert.deepStrictEqual(view.rows[2].failures, []);
    assert.strictEqual(view.rows[1].values.mw, null);
    assert.strictEqual(view.rows[1].values.logp, '6.53');
  });

  it('the superseded prediction is a benchmark; a cluster with no value and no answer has no table', () => {
    const rec = clone(SSB.bioactivity_properties);
    rec.predicted_benchmark = { smiles: 'CC', molecular_weight: 30.07, logp: 1.1, qed: 0.3, structure_scope: 'core_scaffold', note: 'Benchmark only.', method: 'funsuite-heuristic:x' };
    const view = profileTableView(rec);
    assert.deepStrictEqual(view.benchmark.values, ['molecular weight 30.07', 'logP 1.10', 'QED 0.30']);
    assert.strictEqual(view.benchmark.scope.label, 'Core scaffold');
    assert.strictEqual(profileTableView(null), null);
    assert.strictEqual(profileTableView({ bgc_id: 'B', metadata: {} }), null);
    assert.strictEqual(profileTableView({ bgc_id: 'B', deeppk: null, molecular_weight: null }), null);
  });

  describe('mutants of utils/curatedProfile.ts are noticed', () => {
    const utils = path.join(here, '..', 'utils');
    const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'profile-'));
    after(() => fs.rmSync(dir, { recursive: true, force: true }));
    for (const f of fs.readdirSync(utils).filter((n) => n.endsWith('.ts'))) fs.copyFileSync(path.join(utils, f), path.join(dir, f));
    const source = fs.readFileSync(path.join(utils, 'curatedProfile.ts'), 'utf-8');
    let n = 0;
    const load = async (from, to) => {
      assert.ok(source.includes(from), `mutation anchor missing: ${from}`);
      const file = path.join(dir, `profile-mutant-${n++}.ts`);
      fs.writeFileSync(file, source.replace(from, to));
      return import(pathToFileURL(file).href);
    };
    const checks = (m) => {
      const wrong = [];
      const ssb = m.profileTableView(SSB.bioactivity_properties);
      if (ssb.rows.length !== 3) wrong.push('a row for each compound');
      if (ssb.columns.map((c) => c.id).join() !== 'mw,logp,tpsa,hbd,hba,qed,lipinski') wrong.push('a column only for a property some compound has');
      if (ssb.rows[0].values.mw !== '444.74' || ssb.rows[0].values.tpsa !== '40.5') wrong.push('the values, with their digits');
      if (ssb.hasObservations !== false) wrong.push('no observation column without observations');
      if (ssb.deeppk.endpoints !== 73 || ssb.deeppk.columns.length !== 3) wrong.push('the Deep-PK matrix of the compounds');
      const af = m.profileTableView(AF045.bioactivity_properties);
      if (af.basis !== 'predicted' || af.rows.length !== 1) wrong.push('a predicted structure is one row');
      const rec = clone(SSB.bioactivity_properties);
      rec.curated_compounds[0].curated_bioactivities = [{ name: 'a', observed: true, references: [] }];
      const o = m.profileTableView(rec);
      if (!o.hasObservations || o.rows[0].observationCount !== 1) wrong.push('observations are counted');
      if (o.rows[0].comparison !== null) wrong.push('not compared is nothing to say');
      rec.curated_compounds[1].deeppk = null;
      rec.curated_compounds[1].metadata.deeppk_error = 'HTTP 500';
      rec.curated_compounds[2].deeppk = null;
      rec.curated_compounds[2].metadata.deeppk_error = 'skipped (x)';
      const d = m.profileTableView(rec);
      if (d.rows[1].deeppkWhy !== 'HTTP 500' || d.rows[2].deeppkWhy !== null) wrong.push('a failure is said, a skip is not');
      rec.curated_compounds[0].metadata.molecular_weight_error = 'boom';
      rec.curated_compounds[0].metadata.admet_ai_error = 'skipped (y)';
      const f = m.profileTableView(rec);
      if (f.rows[0].failures.length !== 1) wrong.push('a failed tool is one line, a skipped one is none');
      rec.curated_compounds[1].metadata.deeppk_requested = false;
      if (m.profileTableView(rec).rows[1].deeppkWhy !== null) wrong.push('Deep-PK not asked says nothing');
      if (m.profileTableView(null) !== null) wrong.push('no record, no table');
      if (m.profileTableView({ bgc_id: 'B', deeppk: null, molecular_weight: null }) !== null) wrong.push('a cluster with no value has no table');
      return wrong;
    };
    const MUTANTS = [
      ['every property is a column', 'const columns = PROPERTY_COLUMNS.filter((column) => rows.some((row) => row.values[column.id] !== null));', 'const columns = [...PROPERTY_COLUMNS];'],
      ['TPSA has no decimal', 'tpsa: fixed(r.tpsa, 1),', 'tpsa: fixed(r.tpsa, 0),'],
      ['the molecular weight is not the compound\'s', 'mw: fixed(r.molecular_weight, 2),', 'mw: fixed(r.qed, 2),'],
      ['a skipped tool is a failure', 'return reason && !isSkippedReason(reason.message) ? { tool, why: reason.message } : null;', 'return reason ? { tool, why: reason.message } : null;'],
      ['a skipped Deep-PK is a reason', 'if (why !== null && isSkippedReason(why)) return null;', ''],
      ['Deep-PK not asked is a reason', "if (meta?.deeppk_requested !== true) return null;", ''],
      ['not compared is said', 'comparison: view.comparison.contradicts === null ? null : view.comparison.words,', 'comparison: view.comparison.words,'],
      ['the observations are not counted', 'observationCount: view.observationCount,', 'observationCount: 0,'],
      ['a predicted structure takes the curated basis', "basis: curated ? 'curated' : 'predicted',", "basis: 'curated',"],
      ['a cluster with no value has a table', 'if (Object.values(values).every((v) => v === null) && deeppk === null) return null;', ''],
    ];
    it('is clean when unmutated', async () => {
      assert.deepStrictEqual(checks(await import(pathToFileURL(path.join(dir, 'curatedProfile.ts')).href)), []);
    });
    for (const [name, from, to] of MUTANTS) {
      it(`fails when ${name}`, async () => {
        let wrong;
        try {
          wrong = checks(await load(from, to));
        } catch {
          wrong = ['the mutant does not run'];
        }
        assert.ok(wrong.length > 0, `no check noticed: ${name}`);
      });
    }
  });
});
