// T772b (the user's review of 2026-11-08, "the scatter and the funnel count and plot the curated compounds"): what the chemical-space scatter plots and the funnel's drug-like
// stage counts, read by `utils/chemicalSpace.ts` from REAL records. `bgcTabs.records.json` holds the `chemical_classification` and `bioactivity_properties` records of SSB001884.1
// (a Starship whose BGC matches MIBiG BGC0002173: its structure of record is curated, so its own molecular weight and QED are null by design and the three curated compounds carry
// them) and of two BGCs of the whole genome A. fumigatus Af293 (a predicted structure of its own). Every helper is run unmutated and then with a mutant of its source.
import { after, describe, it } from 'node:test';
import assert from 'node:assert';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

import { anyQed, chemicalSpacePoints, clusterPoints, drugLikeBasis, drugLikeCount, DRUG_LIKE_QED } from '../utils/chemicalSpace.ts';
import { curatedStructureCount, structureCount } from '../utils/structureGallery.ts';

const here = path.dirname(fileURLToPath(import.meta.url));
const records = JSON.parse(fs.readFileSync(path.join(here, 'bgcTabs.records.json'), 'utf-8'));
const clone = (value) => JSON.parse(JSON.stringify(value));

const ssb = {
  consolidated_id: 'BGC_001_SSB001884.1',
  consensus_class: 'Terpene',
  chemical_classification: clone(records.ssb001884.chemical_classification),
  bioactivity_properties: clone(records.ssb001884.bioactivity_properties),
};
const af = (id) => ({
  consolidated_id: id,
  consensus_class: 'NRPS',
  chemical_classification: clone(records.af293[id].chemical_classification),
  bioactivity_properties: clone(records.af293[id].bioactivity_properties),
});
const af015 = af('BGC_015_NC_007196.1');
const af045 = af('BGC_045_NC_007199.1');

describe('the chemical-space scatter plots a curated cluster by its compounds (T772b)', () => {
  it('SSB001884.1 has no value of its own and three curated points, each with the producer\'s numbers and NP-Classifier\'s pathway', () => {
    assert.strictEqual(ssb.bioactivity_properties.molecular_weight, null);
    assert.strictEqual(ssb.bioactivity_properties.qed, null);
    const points = clusterPoints(ssb);
    assert.strictEqual(points.length, 3);
    assert.deepStrictEqual(
      points.map((p) => [p.compound, p.mw, p.pathway, p.consensusClass]),
      [
        ['21-β-H-hopane-3beta, 22-diol', 444.74, 'Terpenoids', 'Terpene'],
        ['compound 3', 488.75, 'Terpenoids', 'Terpene'],
        ['fumihopaside A', 652.87, 'Terpenoids', 'Terpene'],
      ],
    );
    assert.ok(points.every((p) => p.bgcId === 'BGC_001_SSB001884.1' && p.qed > 0 && p.qed < 1));
    assert.strictEqual(new Set(points.map((p) => p.key)).size, 3, 'the keys are unique over the plot');
  });

  it('a cluster with a predicted structure of its own is one point, by its own values, with no compound name', () => {
    const points = clusterPoints(af015);
    assert.strictEqual(points.length, 1);
    assert.strictEqual(points[0].compound, null);
    assert.strictEqual(points[0].mw, af015.bioactivity_properties.molecular_weight);
    assert.strictEqual(points[0].qed, af015.bioactivity_properties.qed);
    assert.strictEqual(points[0].key, 'BGC_015_NC_007196.1');
  });

  it('the pathway is NP-Classifier\'s as recorded and the consensus class is its own field: neither stands in for the other, and a record with no pathway has none (T773)', () => {
    // a cluster whose prediction NP-Classifier classified with two pathways: the producer\'s `"; "`-joined scalar, kept as it is
    assert.strictEqual(clusterPoints(af015)[0].pathway, 'Alkaloids; Amino acids and Peptides');
    assert.strictEqual(clusterPoints(af015)[0].consensusClass, 'NRPS');
    // no pathway recorded (the tool gave none or did not run): `null`, never the consensus class and never 'Other'
    const none = clone(af015);
    none.chemical_classification.npclassifier_pathway = null;
    assert.strictEqual(clusterPoints(none)[0].pathway, null);
    assert.strictEqual(clusterPoints(none)[0].consensusClass, 'NRPS');
    const blank = clone(af015);
    blank.chemical_classification.npclassifier_pathway = '  ';
    assert.strictEqual(clusterPoints(blank)[0].pathway, null);
    const noClassification = clone(af015);
    noClassification.chemical_classification = null;
    assert.strictEqual(clusterPoints(noClassification)[0].pathway, null);
    // a curated compound with no pathway of its own is not given its cluster\'s
    const compound = clone(ssb);
    compound.chemical_classification.npclassifier_pathway = 'Alkaloids';
    compound.chemical_classification.curated_compounds[0].npclassifier_pathway = null;
    assert.deepStrictEqual(clusterPoints(compound).map((p) => p.pathway), [null, 'Terpenoids', 'Terpenoids']);
    // and a record with no consensus class has none, not a made-up word
    const bare = clone(af015);
    bare.consensus_class = '';
    assert.strictEqual(clusterPoints(bare)[0].consensusClass, null);
  });

  it('a compound with no molecular weight or no QED is not plotted, never at zero; a cluster with neither is none', () => {
    const rec = clone(ssb);
    rec.bioactivity_properties.curated_compounds[0].qed = null;
    rec.bioactivity_properties.curated_compounds[1].molecular_weight = null;
    assert.deepStrictEqual(clusterPoints(rec).map((p) => p.compound), ['fumihopaside A']);
    const bare = clone(af015);
    bare.bioactivity_properties.qed = null;
    assert.deepStrictEqual(clusterPoints(bare), []);
    assert.deepStrictEqual(clusterPoints({ consolidated_id: 'B', consensus_class: 'NRPS' }), []);
  });

  it('the plot is the points of every cluster, in the dataset\'s order', () => {
    const all = chemicalSpacePoints([af015, ssb, af045]);
    assert.deepStrictEqual(all.map((p) => p.bgcId), ['BGC_015_NC_007196.1', ...Array(3).fill('BGC_001_SSB001884.1'), ...(clusterPoints(af045).length ? ['BGC_045_NC_007199.1'] : [])]);
    assert.deepStrictEqual(chemicalSpacePoints([]), []);
  });
});

describe('the funnel counts the clusters that are drug-like through their compounds too (T772b)', () => {
  const qedOf = (bgc) => bgc.bioactivity_properties.qed;

  it('QED 0.50 is the funnel\'s floor', () => {
    assert.strictEqual(DRUG_LIKE_QED, 0.5);
  });

  it('SSB001884.1\'s three compounds are all under the floor, so it is not counted; one at the floor counts it once, through its compounds', () => {
    assert.strictEqual(drugLikeBasis(ssb), null);
    assert.deepStrictEqual(drugLikeCount([ssb]), { clusters: 0, viaCompounds: 0 });
    const rec = clone(ssb);
    rec.bioactivity_properties.curated_compounds[0].qed = 0.5;
    rec.bioactivity_properties.curated_compounds[1].qed = 0.7;
    assert.strictEqual(drugLikeBasis(rec), 'compounds');
    assert.deepStrictEqual(drugLikeCount([rec]), { clusters: 1, viaCompounds: 1 }, 'a cluster counts once however many of its compounds qualify');
  });

  it('a cluster with a predicted structure counts by its own QED, and the two routes add up', () => {
    const own = qedOf(af015) >= 0.5 ? 'own' : null;
    assert.strictEqual(drugLikeBasis(af015), own);
    const rec = clone(ssb);
    rec.bioactivity_properties.curated_compounds[2].qed = 0.9;
    const high = clone(af015);
    high.bioactivity_properties.qed = 0.61;
    const low = clone(af045);
    low.bioactivity_properties.qed = 0.2;
    assert.deepStrictEqual(drugLikeCount([rec, high, low]), { clusters: 2, viaCompounds: 1 });
  });

  it('a cluster with a curated profile is judged by its compounds alone, never by its own (null) value', () => {
    const rec = clone(ssb);
    rec.bioactivity_properties.qed = 0.99;
    assert.strictEqual(drugLikeBasis(rec), null, 'the cluster\'s own value is that of a superseded prediction, not of its compounds');
  });

  it('a QED anywhere (a cluster\'s own or a curated compound\'s) is a value; none is none', () => {
    assert.strictEqual(anyQed([ssb]), true);
    assert.strictEqual(anyQed([af015]), qedOf(af015) !== null);
    const bare = clone(ssb);
    for (const c of bare.bioactivity_properties.curated_compounds) c.qed = null;
    assert.strictEqual(anyQed([bare]), false);
    assert.strictEqual(anyQed([]), false);
  });
});

describe('the funnel\'s structure stage counts a curated structure of record (T772b)', () => {
  // REAL records (`structureGallery.records.json`, T768): SSB001884.1's BGC_001 (a Class only route, no SMILES, a curated structure of record) and one cluster of each route of Af293
  const gal = JSON.parse(fs.readFileSync(path.join(here, 'structureGallery.records.json'), 'utf-8'));
  const curated = clone(gal.ssb001884);
  const assembled = clone(gal.af293.find((b) => b.structure_prediction.structure_route === 'A_ASSEMBLE'));
  const classOnly = clone(gal.af293.find((b) => b.structure_prediction.structure_route === 'B_CLASS'));

  it('a Class only cluster with a curated structure of record holds a structure, and is counted as curated', () => {
    assert.ok(!curated.structure_prediction.predicted_structure_smiles, 'its own prediction holds no SMILES, which is why the funnel counted none');
    assert.strictEqual(structureCount([curated]), 1);
    assert.strictEqual(curatedStructureCount([curated]), 1);
  });

  it('an Assembled cluster is a structure but not a curated one, and a Class only cluster with none is no structure', () => {
    assert.strictEqual(structureCount([assembled]), 1);
    assert.strictEqual(curatedStructureCount([assembled]), 0);
    assert.strictEqual(structureCount([classOnly]), 0);
    assert.strictEqual(structureCount([curated, assembled, classOnly]), 2);
    assert.strictEqual(curatedStructureCount([curated, assembled, classOnly]), 1);
  });
});

describe('mutants of utils/chemicalSpace.ts are noticed', () => {
  const utils = path.join(here, '..', 'utils');
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'space-'));
  after(() => fs.rmSync(dir, { recursive: true, force: true }));
  for (const f of fs.readdirSync(utils).filter((n) => n.endsWith('.ts'))) fs.copyFileSync(path.join(utils, f), path.join(dir, f));
  const source = fs.readFileSync(path.join(utils, 'chemicalSpace.ts'), 'utf-8');
  let n = 0;
  const load = async (from, to) => {
    assert.ok(source.includes(from), `mutation anchor missing: ${from}`);
    const file = path.join(dir, `space-mutant-${n++}.ts`);
    fs.writeFileSync(file, source.replace(from, to));
    return import(pathToFileURL(file).href);
  };
  const checks = (m) => {
    const wrong = [];
    const pts = m.clusterPoints(ssb);
    if (pts.length !== 3) wrong.push('a point for each curated compound');
    if (pts[0]?.mw !== 444.74) wrong.push('the compound\'s own molecular weight');
    if (pts[2]?.pathway !== 'Terpenoids') wrong.push('NP-Classifier\'s pathway of the compound');
    if (pts[2]?.consensusClass !== 'Terpene') wrong.push('the consensus class is its own field');
    const noPathway = clone(af015);
    noPathway.chemical_classification.npclassifier_pathway = null;
    if (m.clusterPoints(noPathway)[0].pathway !== null) wrong.push('no pathway is none, not the consensus class');
    const noClass = clone(ssb);
    noClass.chemical_classification.npclassifier_pathway = 'Alkaloids';
    noClass.chemical_classification.curated_compounds[0].npclassifier_pathway = null;
    if (m.clusterPoints(noClass)[0].pathway !== null) wrong.push('a compound with no pathway is not given the cluster\'s');
    if (new Set(pts.map((p) => p.key)).size !== 3) wrong.push('unique keys');
    const own = m.clusterPoints(af015);
    if (own.length !== 1 || own[0].compound !== null) wrong.push('a predicted structure is one point');
    const rec = clone(ssb);
    rec.bioactivity_properties.curated_compounds[0].qed = null;
    if (m.clusterPoints(rec).length !== 2) wrong.push('a compound with no QED is not plotted');
    const edge = clone(ssb);
    edge.bioactivity_properties.curated_compounds[0].qed = 0.5;
    if (m.drugLikeBasis(edge) !== 'compounds') wrong.push('the floor is inclusive');
    const drug = clone(ssb);
    drug.bioactivity_properties.curated_compounds[0].qed = 0.5;
    drug.bioactivity_properties.curated_compounds[1].qed = 0.9;
    if (m.drugLikeBasis(drug) !== 'compounds') wrong.push('the floor is inclusive and compounds count');
    const c = m.drugLikeCount([drug]);
    if (c.clusters !== 1 || c.viaCompounds !== 1) wrong.push('a cluster counts once');
    drug.bioactivity_properties.qed = 0.99;
    for (const comp of drug.bioactivity_properties.curated_compounds) comp.qed = 0.1;
    if (m.drugLikeBasis(drug) !== null) wrong.push('a curated cluster is judged by its compounds alone');
    const high = clone(af015);
    high.bioactivity_properties.qed = 0.61;
    if (m.drugLikeBasis(high) !== 'own') wrong.push('a predicted structure counts by its own QED');
    const bare = clone(ssb);
    for (const comp of bare.bioactivity_properties.curated_compounds) comp.qed = null;
    if (m.anyQed([bare]) !== false || m.anyQed([ssb]) !== true) wrong.push('a QED anywhere is a value');
    return wrong;
  };
  const MUTANTS = [
    ['a curated cluster is plotted by its own (null) value', 'if (compounds.length > 0) {', 'if (false) {'],
    ['the compound\'s weight is its QED', 'mw: row.molecularWeight as number,', 'mw: row.qed as number,'],
    ['a compound without a QED is plotted', '.filter((row) => row.molecularWeight !== null && row.qed !== null)', '.filter((row) => row.molecularWeight !== null)'],
    ['the keys repeat over a cluster', 'key: `${bgc.consolidated_id}::${row.key}`,', 'key: bgc.consolidated_id,'],
    ['the pathway of a compound is the consensus class', 'pathway: recorded(classes.get(row.key)),', 'pathway: recorded(bgc.consensus_class),'],
    ['the pathway of a prediction falls back to the consensus class', 'pathway: recorded(bgc.chemical_classification?.npclassifier_pathway),', 'pathway: recorded(bgc.chemical_classification?.npclassifier_pathway) ?? recorded(bgc.consensus_class),'],
    ['a compound takes its cluster\'s pathway when it has none', 'pathway: recorded(classes.get(row.key)),', 'pathway: recorded(classes.get(row.key)) ?? recorded(bgc.chemical_classification?.npclassifier_pathway),'],
    ['the floor is exclusive', 'row.qed >= DRUG_LIKE_QED', 'row.qed > DRUG_LIKE_QED'],
    ['a curated cluster is judged by its own value as well', 'if (compounds.length > 0) return compounds.some', 'if (compounds.length > 0 && false) return compounds.some'],
    ['a cluster counts once for each compound', '    clusters += 1;', '    clusters += basis === \'compounds\' ? 2 : 1;'],
    ['the compounds are not counted apart', "if (basis === 'compounds') viaCompounds += 1;", ''],
    ['a QED of the compounds is not a value', 'return rows.length > 0 ? rows.some((row) => row.qed !== null) : finite(bgc.bioactivity_properties?.qed);', 'return finite(bgc.bioactivity_properties?.qed);'],
  ];
  it('is clean when unmutated', async () => {
    assert.deepStrictEqual(checks(await import(pathToFileURL(path.join(dir, 'chemicalSpace.ts')).href)), []);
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
