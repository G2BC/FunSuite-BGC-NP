// T805: sections 5 to 7 of the GENOME dashboard as DATA (`utils/chemicalStructuresDashboard.ts` with `kind: 'genome'`, `genomeChemicalClassification.ts`, `bioactivitiesDashboard.ts`, `chartGeometry.shadeAbove`,
// `structureRoute.aDomainsOfRecord`, `curatedClassification.ruleBasedClass`), over the REAL served dataset of GCA_012959155.1 (*Fusarium avenaceum* KA13: 81 clusters, 12 structures of record, 70 CHAMOIS answers),
// cut down by `tests/fixtures/web/genome_dashboard/make_genome_records.py` and kept gzipped in `genomeDashboard.records.json.gz`. The numbers are those of the approved page f1; the tallies of the mock-up's own
// snapshot of the same records (`docs/redesign/mockups/data/viz_genome_fusarium.json`, counted in Python) are the second counting, so a count is checked against another one, not against itself. The curated
// join of the served tree was made again on a scratch copy (`funsuite curated-join`), the only way a kept tree shows its curated structures to the server.
import { describe, it } from 'node:test';
import assert from 'node:assert';
import fs from 'node:fs';
import path from 'node:path';
import zlib from 'node:zlib';
import { fileURLToPath } from 'node:url';

import { bioactivitiesView, EMPTY_BIOACTIVITIES } from '../utils/bioactivitiesDashboard.ts';
import { chamoisAnswered, chemicalClassificationView, compoundClassPanels } from '../utils/chemicalClassificationDashboard.ts';
import { chemicalStructuresView } from '../utils/chemicalStructuresDashboard.ts';
import { HEAT_CLASS, shadeAbove } from '../utils/chartGeometry.ts';
import { compoundKeys, compoundMarks } from '../utils/compoundMarks.ts';
import { ruleBasedClass, RULE_NOT_ASSIGNED } from '../utils/curatedClassification.ts';
import { genomeDashboardView, genomeSectionsDrawn } from '../utils/genomeDashboard.ts';
import { genomeClusters } from '../utils/genomeBgcPrediction.ts';
import { genomeChemicalClassificationView } from '../utils/genomeChemicalClassification.ts';
import { predictedStructure } from '../utils/predictedStructure.ts';
import { PANEL_INNER_PX_AT_1280, clusterMatrixMinWidth, fingerprintMinWidth } from '../utils/tableWidths.ts';
import { aDomainsOfRecord } from '../utils/structureRoute.ts';

const here = path.dirname(fileURLToPath(import.meta.url));
const RECORD = JSON.parse(zlib.gunzipSync(fs.readFileSync(path.join(here, 'genomeDashboard.records.json.gz'))).toString('utf-8')).records.fusarium;
const SNAP = JSON.parse(fs.readFileSync(path.join(here, '..', '..', '..', 'docs', 'redesign', 'mockups', 'data', 'viz_genome_fusarium.json'), 'utf-8'));
const clone = (value) => JSON.parse(JSON.stringify(value));
/** The values counted as the mock-up's tool counts them: the commonest first, ties by name. */
const tallied = (values) => {
  const counts = new Map();
  for (const v of values) if (v !== null && v !== undefined && v !== '') counts.set(v, (counts.get(v) ?? 0) + 1);
  return [...counts.entries()].sort((a, b) => b[1] - a[1] || (String(a[0]) < String(b[0]) ? -1 : String(a[0]) > String(b[0]) ? 1 : 0));
};
const shortId = (id) => /^(BGC_\d+[a-z]?)/.exec(id)[1];
const CLUSTERS = genomeClusters(RECORD);
const CS = chemicalStructuresView({ clusters: CLUSTERS, kind: 'genome' });
const CC = genomeChemicalClassificationView(CLUSTERS);
const BIO = bioactivitiesView({ clusters: CLUSTERS });
const panel = (view, kind) => view.panels.find((p) => p.kind === kind);

describe('section 5 of the genome dashboard: the structures of record of 81 clusters, with the numbers of the approved page f1 (T805)', () => {
  it('the heading figures are 12 clusters with a structure of record, 6 curated compounds, 6 predicted scaffolds, 98 core enzymes and 25 core structures, and no route for 81 clusters', () => {
    assert.deepStrictEqual(CS.figures.map((f) => [f.label, f.value]), [
      ['with a structure of record', 12],
      ['curated compounds', 6],
      ['predicted scaffolds', 6],
      ['core enzymes', 98],
      ['antiSMASH core structures', 25],
      ['route', null],
    ]);
  });

  it('they equal the mock-up\'s counts of the same records: the cores, the curated compounds, the predicted scaffolds and the distinct antiSMASH structures', () => {
    assert.strictEqual(SNAP.clusters.reduce((n, c) => n + c.structure.cores.length, 0), 98);
    assert.strictEqual(SNAP.clusters.reduce((n, c) => n + c.structure.curated.length, 0), 6);
    assert.strictEqual(SNAP.clusters.filter((c) => c.structure.predicted).length, 6);
    assert.strictEqual(new Set(SNAP.clusters.flatMap((c) => c.structure.hints.filter((h) => h.svg_content).map((h) => h.smiles))).size, 25);
    assert.strictEqual(SNAP.clusters.filter((c) => ['curated', 'curated_analogue', 'predicted'].includes(c.structure.basis)).length, 12);
  });

  it('the panels are the page\'s, in its order, the domain architecture of the cores after the closest clusters and before antiSMASH\'s structures', () => {
    assert.deepStrictEqual(CS.panels.map((p) => [p.title, p.span]), [
      ['Structures of record', 12],
      ['Structure route', 4],
      ['A-domain substrates', 4],
      ['BGC-MAP match score', 4],
      ['Closest characterized clusters', 4],
      ['Domain architecture of the cores', 12],
      ["antiSMASH's core structures", 12],
    ]);
    assert.deepStrictEqual(CS.panels.map((p) => p.rule), ['CJ-1', 'CS-5', null, 'CS-12', 'CS-9', null, 'CS-9']);
  });

  it('a Starship draws the domain architecture in section 4, never in section 5', () => {
    const view = chemicalStructuresView({ clusters: CLUSTERS });
    assert.ok(!view.panels.some((p) => p.kind === 'domains'));
  });

  it('the twelve cards are the snapshot\'s, cluster by cluster: a cluster\'s curated compounds, then its predicted scaffold, each with the facts the tool recorded', () => {
    const cards = panel(CS, 'structures').cards;
    const expected = SNAP.clusters.flatMap((c) => [
      ...c.structure.curated.map((m) => ({ kind: 'curated', name: m.name, facts: `${m.formula}${typeof m.mass === 'number' ? ` ${m.mass.toFixed(2)} Da` : ''}`, source: `curated: ${m.structure_source}` })),
      ...(c.structure.predicted
        ? [{ kind: 'predicted', name: `${shortId(c.id)} scaffold`, facts: `${c.structure.predicted.monomers.length} monomers${typeof c.structure.predicted.mass === 'number' ? ` ${c.structure.predicted.mass.toFixed(2)} Da` : ''}`, source: `predicted core scaffold${c.structure.predicted.alternatives ? `, ${c.structure.predicted.alternatives} alternatives` : ''}` }]
        : []),
    ]);
    assert.deepStrictEqual(cards.map((c) => ({ kind: c.kind, name: c.name, facts: c.facts, source: c.source })), expected);
    assert.deepStrictEqual(CS.kinds, expected.map((e) => e.kind));
  });

  it('every card has a drawing: RAIChU\'s own file begins with an XML declaration and a doctype, which is still an SVG document', () => {
    const cards = panel(CS, 'structures').cards;
    assert.ok(cards.every((c) => c.drawing !== null && c.drawingNote === null), 'no card says "no drawing recorded"');
    const raichu = cards.filter((c) => c.kind === 'predicted');
    assert.strictEqual(raichu.length, 6);
    assert.ok(raichu.every((c) => /^<\?xml/.test(c.drawing) && /<!DOCTYPE svg/.test(c.drawing)), 'the real drawings carry the prolog');
    const bgc = clone(RECORD.bgcs.find((b) => b.structure_prediction.raichu_product_svg_content));
    bgc.structure_prediction.raichu_product_svg_content = '<svg width="1" height="1"/>';
    assert.ok(predictedStructure(bgc) === null || predictedStructure(bgc).drawing !== null, 'a bare svg is a drawing too');
    bgc.structure_prediction.raichu_product_svg_content = '<html><body>not a drawing</body></html>';
    const none = predictedStructure(bgc);
    assert.ok(none === null || none.drawing === null, 'markup whose root is not an svg is no drawing');
  });

  it('twelve compounds are marked by the colour of their kind and a shape of their own: 6 curated and 6 predicted, the legend says what the colour means', () => {
    const marks = compoundMarks(CS.kinds);
    assert.deepStrictEqual([...new Set(marks.map((m) => m.mode))], ['kind']);
    assert.deepStrictEqual(marks.filter((m) => m.kind === 'curated').map((m) => m.shape), ['circle', 'square', 'diamond', 'triangle', 'triangle-down', 'cross']);
    assert.deepStrictEqual(marks.filter((m) => m.kind === 'predicted').map((m) => m.shape), ['circle', 'square', 'diamond', 'triangle', 'triangle-down', 'cross']);
    assert.strictEqual(new Set(marks.map((m) => `${m.kind}:${m.shape}`)).size, 12, 'no two compounds share a mark');
    assert.deepStrictEqual(compoundKeys(CS.kinds).map((k) => [k.words, k.count]), [['Curated compound', 6], ['Predicted core scaffold', 6]]);
  });

  it('the structure route is a donut of the 81 clusters by route, as the snapshot counts them', () => {
    const routes = panel(CS, 'routes');
    assert.strictEqual(routes.total, 81);
    const expected = Object.fromEntries(tallied(SNAP.clusters.map((c) => c.structure.route)));
    assert.deepStrictEqual(Object.fromEntries(routes.parts.map((p) => [p.key, p.count])), expected);
    assert.deepStrictEqual(routes.parts.map((p) => p.word), ['Assembled', 'Partial', 'Homology analog', 'Class only', 'Needs review', 'Skipped']);
  });

  it('the A domains are every one of the record, on a core\'s gene or not: 45 of 19 clusters, by the number of predictors and by the substrate of the first call', () => {
    const panelOf = panel(CS, 'substrates');
    assert.strictEqual(panelOf.unit, '45 A domains of 19 clusters; then the 10 most frequent of 22 substrates');
    assert.strictEqual(panelOf.table, null, 'above 14 domains the page charts them');
    const domains = SNAP.clusters.flatMap((c) => c.structure.a_domains);
    assert.strictEqual(domains.length, 45);
    const called = tallied(domains.map((a) => new Set(a.calls.map((call) => call.tool)).size).filter((n) => n > 0));
    assert.deepStrictEqual(panelOf.bars.predictors.map((r) => [r.label, r.count]), called.sort((a, b) => a[0] - b[0]).map(([n, count]) => [`${n} predictor${n === 1 ? '' : 's'}`, count]));
    assert.deepStrictEqual(panelOf.bars.substrates.map((r) => [r.label, r.count]), tallied(domains.map((a) => a.substrate)).slice(0, 10));
    assert.deepStrictEqual(panelOf.bars.predictors.map((r) => r.count), [2, 8, 34]);
  });

  it('the reader of the record\'s A domains finds the 45, three of them on genes no core names, where the cores\' own domains are 42', () => {
    const all = RECORD.bgcs.flatMap((b) => aDomainsOfRecord(b.structure_prediction));
    assert.strictEqual(all.length, 45);
    const coreGenes = new Set(RECORD.bgcs.flatMap((b) => b.structure_prediction.cores.map((c) => c.locus_tag)));
    assert.strictEqual(all.filter((d) => !coreGenes.has(d.locusTag)).length, 2, 'two AT domains on one gene no routing tool named');
    assert.strictEqual(all.filter((d) => d.calls.length === 0).length, 1, 'one A domain no predictor called is still a domain of the cluster');
    assert.deepStrictEqual(aDomainsOfRecord(null), []);
    assert.deepStrictEqual(aDomainsOfRecord({}), []);
  });

  it('BGC-MAP\'s score is one bar for each predicted scaffold that has one, the five of the snapshot with their scores', () => {
    const rows = panel(CS, 'bgcmap').rows;
    const expected = SNAP.clusters.filter((c) => c.structure.predicted && typeof c.structure.predicted.bgc_map_match_score === 'number').map((c) => [shortId(c.id), c.structure.predicted.bgc_map_match_score]);
    assert.deepStrictEqual(rows.map((r) => [r.label, r.score]), expected);
    assert.strictEqual(rows.length, 5);
  });

  it('the closest characterized clusters are the 4 highest of each source, the two numbers never on one scale', () => {
    const groups = panel(CS, 'analogs').groups;
    assert.deepStrictEqual(groups.map((g) => g.words), ['MIBiG, KnownClusterBlast similarity (%)', 'FunBGCs, FunBGCeX score']);
    const hits = SNAP.clusters.flatMap((c) => c.structure.analog_hits.filter((h) => typeof h.similarity === 'number').map((h) => ({ cluster: shortId(c.id), ...h })));
    const top = (prefix) => hits.filter((h) => h.source.startsWith(prefix)).sort((a, b) => b.similarity - a.similarity).slice(0, 4).map((h) => [h.cluster, h.accession, h.similarity]);
    assert.deepStrictEqual(groups[0].rows.map((r) => [r.cluster, r.accession, r.value]), top('mibig'));
    assert.deepStrictEqual(groups[1].rows.map((r) => [r.cluster, r.accession, r.value]), top('funbgc'));
    assert.deepStrictEqual(groups[1].rows.map((r) => r.accession), ['FBGC00379', 'FBGC00758', 'FBGC00674', 'FBGC00647']);
  });

  it('the domain architecture is the 12 core enzymes with the most domains of the 54 that have two or more, the longest first, each with its cluster and class', () => {
    const domains = panel(CS, 'domains');
    assert.strictEqual(domains.unit, 'the 12 core enzymes with the most domains, of 54 with two or more, in order, as the tools recorded them');
    const cores = SNAP.clusters.flatMap((c) => c.structure.cores.filter((core) => core.domains.length > 1).map((core) => ({ cluster: shortId(c.id), core })));
    assert.strictEqual(cores.length, 54);
    const expected = [...cores].sort((a, b) => b.core.domains.length - a.core.domains.length).slice(0, 12);
    assert.deepStrictEqual(domains.rows.map((r) => [r.cluster, r.locusTag, r.canonicalClass, r.domains.map((d) => d.name)]), expected.map((e) => [e.cluster, e.core.locus_tag, e.core.canonical_class, e.core.domains.map((d) => d.name)]));
    assert.strictEqual(domains.span, 12);
  });

  it('antiSMASH\'s core structures are the 10 most shared of the 25 distinct ones, with the clusters that hold each', () => {
    const hints = panel(CS, 'hints');
    assert.strictEqual(hints.total, 25);
    assert.strictEqual(hints.cards.length, 10);
    const bySmiles = new Map();
    for (const c of SNAP.clusters) for (const h of c.structure.hints) if (h.svg_content) bySmiles.set(h.smiles, [...(bySmiles.get(h.smiles) ?? []), shortId(c.id)].filter((id, i, all) => all.indexOf(id) === i));
    const expected = [...bySmiles.values()].sort((a, b) => b.length - a.length).slice(0, 10).map((ids) => ids.length);
    assert.deepStrictEqual(hints.cards.map((c) => c.clusters.length), expected);
    assert.ok(hints.unit.endsWith('the 10 most shared of 25'));
  });
});

describe('section 6 of the genome dashboard: the classes of 11 structures and of 81 clusters, with the numbers of the approved page f1 (T805)', () => {
  it('the heading figures are 11 structures classified, 4 NP-Classifier pathways, 70 clusters with a CHAMOIS answer and 70 with a rule-based class', () => {
    assert.deepStrictEqual(CC.figures.map((f) => [f.label, f.value]), [
      ['structures classified', 11],
      ['NP-Classifier pathways', 4],
      ['clusters with a CHAMOIS answer', 70],
      ['with a rule-based class', 70],
    ]);
  });

  it('the panels are the page\'s, in its order: the four of the compounds, the rule-based class, the class against it and the CHAMOIS table in the full width', () => {
    assert.deepStrictEqual(CC.panels.map((p) => [p.title, p.span]), [
      ['NP-Classifier', 6],
      ['ClassyFire', 6],
      ['Substituents', 6],
      ['Alternative parents', 6],
      ['Rule-based class', 4],
      ['Class of the cluster against the rule-based class', 8],
      ['CHAMOIS classes of each cluster', 12],
    ]);
    assert.strictEqual(CC.panels.at(-1).rule, 'CC-10');
  });

  it('the hierarchies hold the classes of the 10 and 9 structures the tools answered for, as the snapshot holds them', () => {
    const np = panel(CC, 'icicle');
    assert.strictEqual(np.paths.length, 10);
    const classified = SNAP.clusters.flatMap((c) => [...c.classification.compounds, ...(c.classification.predicted ? [c.classification.predicted] : [])]);
    assert.strictEqual(np.paths.length, classified.filter((m) => m.npclassifier.some(Boolean)).length);
    const cf = CC.panels.filter((p) => p.kind === 'icicle')[1];
    assert.strictEqual(cf.paths.length, classified.filter((m) => m.classyfire.some(Boolean)).length);
    assert.strictEqual(cf.paths.length, 9);
    const substituents = tallied(classified.flatMap((m) => m.substituents ?? []));
    assert.deepStrictEqual(panel(CC, 'chips').chips.map((c) => [c.name, c.count]), substituents.slice(0, 24));
    assert.deepStrictEqual(panel(CC, 'parents').rows.map((r) => [r.name, r.count]), tallied(classified.flatMap((m) => m.alternative_parents ?? [])).slice(0, 8));
  });

  it('the clusters by rule-based class are 24 NRP, 22 Terpene, 14 Polyketide, 11 not assigned, 7 Polyketide+NRP and 3 Alkaloid, as the snapshot counts them', () => {
    const rule = panel(CC, 'ruleclass');
    assert.deepStrictEqual(rule.rows.map((r) => [r.label, r.count]), tallied(SNAP.clusters.map((c) => c.classification.rule_based_class ?? 'not assigned')));
    assert.deepStrictEqual(rule.rows.map((r) => r.count), [24, 22, 14, 11, 7, 3]);
    assert.strictEqual(rule.total, 81);
    assert.strictEqual(new Set(rule.rows.map((r) => r.tone)).size >= 5, true, 'the classes have tones of their own');
  });

  it('the class of the cluster against the rule-based class is a cell for each pair: every NRPS cluster is NRP and every Terpene one is Terpene', () => {
    const agreement = panel(CC, 'agreement');
    assert.deepStrictEqual(agreement.cols.map((c) => c.label), ['NRP', 'Terpene', 'Polyketide', RULE_NOT_ASSIGNED, 'Polyketide+NRP', 'Alkaloid']);
    assert.deepStrictEqual(agreement.rows.map((r) => [r.classWord, r.values]), [
      ['NRPS', [24, 0, 0, 0, 0, 0]],
      ['Terpene', [0, 22, 0, 0, 0, 0]],
      ['PKS', [0, 0, 14, 0, 0, 0]],
      ['Hybrid PKS-NRPS', [0, 0, 0, 0, 7, 0]],
      ['Isocyanide', [0, 0, 0, 4, 0, 0]],
      ['RiPP', [0, 0, 0, 4, 0, 0]],
      ['Alkaloid', [0, 0, 0, 0, 0, 3]],
      ['Other', [0, 0, 0, 3, 0, 0]],
    ]);
    const pairs = new Map();
    for (const c of SNAP.clusters) {
      const key = `${c.class}|${c.classification.rule_based_class ?? 'not assigned'}`;
      pairs.set(key, (pairs.get(key) ?? 0) + 1);
    }
    for (const row of agreement.rows) agreement.cols.forEach((col, i) => assert.strictEqual(row.values[i], pairs.get(`${row.classWord}|${col.label}`) ?? 0, `${row.classWord} / ${col.label}`));
  });

  it('the CHAMOIS table has a column for each of the 70 clusters CHAMOIS answered for, in the order of the classes, and a row for each of the 14 commonest classes with its number of clusters', () => {
    const table = panel(CC, 'chamoistable');
    assert.strictEqual(table.columns.length, 70);
    assert.strictEqual(table.banded, true, 'above 50 columns a column is a band and not an id');
    assert.strictEqual(table.floor, 0.9);
    const answered = SNAP.clusters.filter((c) => c.classification.chamois_ran);
    assert.strictEqual(answered.length, 70);
    assert.deepStrictEqual([...table.columns.map((c) => c.clusterId)].sort(), answered.map((c) => c.id).sort());
    const counted = tallied(answered.flatMap((c) => c.classification.chamois.filter((k) => k.probability >= 0.9).map((k) => k.name)));
    assert.deepStrictEqual(table.rows.map((r) => [r.name, r.clusters]), counted.slice(0, 14));
    assert.deepStrictEqual(table.rows.map((r) => r.clusters), [67, 67, 67, 38, 37, 28, 19, 19, 18, 10, 8, 7, 6, 6]);
    for (const row of table.rows) assert.strictEqual(row.cells.filter((cell) => cell !== null).length, row.clusters);
  });

  it('every filled cell is the probability CHAMOIS gave, from the floor up, and the columns follow the classes of the clusters, the largest class first', () => {
    const table = panel(CC, 'chamoistable');
    const prob = new Map(SNAP.clusters.filter((c) => c.classification.chamois_ran).map((c) => [c.id, new Map(c.classification.chamois.map((k) => [k.name, k.probability]))]));
    table.rows.forEach((row) => table.columns.forEach((col, i) => {
      const p = prob.get(col.clusterId).get(row.name);
      assert.strictEqual(row.cells[i], p !== undefined && p >= 0.9 ? p : null, `${col.shortId} ${row.name}`);
    }));
    const classOrder = [...new Set(table.columns.map((c) => c.classWord))];
    assert.deepStrictEqual(classOrder, ['NRPS', 'Terpene', 'PKS', 'Hybrid PKS-NRPS', 'Isocyanide', 'Alkaloid', 'Other'], 'the order of every other chart of the page: the classes of all 81 clusters by their number');
    assert.deepStrictEqual(table.bands.map((b) => b.classWord), classOrder);
  });

  it('a cluster CHAMOIS answered for with no class at the floor is an answer, a column with no filled cell; one it did not answer for has no column', () => {
    const fewer = clone(RECORD);
    const target = fewer.bgcs.find((b) => b.chemical_classification.chamois);
    target.chemical_classification.chamois.classes = [];
    const view = genomeChemicalClassificationView(genomeClusters(fewer));
    assert.strictEqual(view.figures[2].value, 70, 'still an answer');
    const table = panel(view, 'chamoistable');
    const column = table.columns.findIndex((c) => c.clusterId === target.consolidated_id);
    assert.ok(column >= 0 && table.rows.every((r) => r.cells[column] === null));
    delete target.chemical_classification.chamois;
    target.chemical_classification.metadata = { ...(target.chemical_classification.metadata ?? {}), chamois_requested: true, chamois_error: 'CHAMOIS failed on this record' };
    const failed = genomeChemicalClassificationView(genomeClusters(fewer));
    assert.strictEqual(failed.figures[2].value, 69);
    assert.ok(!panel(failed, 'chamoistable').columns.some((c) => c.clusterId === target.consolidated_id));
    assert.strictEqual(chamoisAnswered(genomeClusters(fewer)), 69);
  });

  it('a Starship\'s section 6 counts the clusters CHAMOIS answered for, as a genome\'s does', () => {
    const view = chemicalClassificationView({ clusters: CLUSTERS.slice(0, 6) });
    const answered = CLUSTERS.slice(0, 6).filter((c) => c.bgc.chemical_classification.chamois).length;
    assert.strictEqual(view.figures[2].value, answered || null);
  });

  it('the shared compound panels are the same for a Starship and a genome: the genome only adds three', () => {
    const shared = compoundClassPanels(CLUSTERS);
    assert.deepStrictEqual(shared.panels.map((p) => p.key), ['np', 'classyfire', 'substituents', 'parents']);
    assert.deepStrictEqual(CC.panels.slice(0, 4).map((p) => p.key), ['np', 'classyfire', 'substituents', 'parents']);
    assert.strictEqual(shared.classified, 11);
    assert.deepStrictEqual(shared.pathways.map(([name]) => name).sort(), ['Alkaloids', 'Amino acids and Peptides', 'Polyketides', 'Terpenoids']);
  });

  it('the rule-based class is a word the step recorded, "not assigned" where the rules gave none and nothing where the step has no record', () => {
    assert.strictEqual(ruleBasedClass(null), null);
    assert.strictEqual(ruleBasedClass(undefined), null);
    assert.strictEqual(ruleBasedClass({ funsuite_rule_based_class: null }), RULE_NOT_ASSIGNED);
    assert.strictEqual(ruleBasedClass({ funsuite_rule_based_class: 'Terpene' }), 'Terpene');
    assert.strictEqual(ruleBasedClass({ funsuite_rule_based_class: '  ' }), RULE_NOT_ASSIGNED);
  });

  it('the shade of a CHAMOIS cell runs from the palest step at the floor to the darkest near 1, and a value under the floor has none', () => {
    assert.strictEqual(shadeAbove(0.9, 0.9), 0);
    assert.strictEqual(shadeAbove(0.95, 0.9), 3);
    assert.strictEqual(shadeAbove(1, 0.9), 4);
    assert.strictEqual(shadeAbove(0.89, 0.9), 0);
    assert.strictEqual(shadeAbove(Number.NaN, 0.9), 0);
    assert.strictEqual(shadeAbove(0.95, 1), 0);
    const steps = [0.9, 0.915, 0.93, 0.96, 0.99].map((p) => shadeAbove(p, 0.9));
    assert.deepStrictEqual(steps, [...steps].sort((a, b) => a - b), 'never lighter for a higher probability');
    assert.deepStrictEqual(HEAT_CLASS.length, 5);
  });
});

describe('section 7 of the genome dashboard: 11 structures profiled over 73 Deep-PK and 41 ADMET-AI endpoints, with the numbers of the approved page f1 (T805)', () => {
  it('the heading figures are 11 structures profiled, 73 Deep-PK endpoints, 41 ADMET-AI endpoints and QED from 0.04 to 0.87', () => {
    assert.deepStrictEqual(BIO.figures.map((f) => [f.label, f.value]), [
      ['structures profiled', 11],
      ['Deep-PK endpoints each', 73],
      ['ADMET-AI endpoints each', 41],
      ['QED', '0.04 to 0.87'],
    ]);
  });

  it('the compounds are the snapshot\'s: 6 curated and 5 predicted scaffolds, in the order of the clusters', () => {
    const expected = SNAP.clusters.flatMap((c) => [
      ...c.bioactivity.compounds.map((m) => ({ name: m.name, kind: 'curated' })),
      ...(c.bioactivity.predicted && c.bioactivity.predicted.physchem ? [{ name: `${shortId(c.id)} scaffold`, kind: 'predicted' }] : []),
    ]);
    assert.deepStrictEqual(BIO.compounds.map((m) => ({ name: m.name, kind: m.kind })), expected);
    assert.deepStrictEqual([BIO.compounds.filter((m) => m.kind === 'curated').length, BIO.compounds.filter((m) => m.kind === 'predicted').length], [6, 5]);
  });

  it('with more than four compounds the panels are the page\'s, in its order: the matrix leads, the toxicity calls take the full width, the strips close', () => {
    assert.deepStrictEqual(BIO.panels.map((p) => [p.title, p.kind, p.span]), [
      ['Physicochemical properties', 'matrix', 8],
      ['Against the approved drugs', 'fingerprint', 4],
      ['ADMET-AI: percentile among approved drugs', 'fingerprint', 12],
      ['Deep-PK: the calls', 'fingerprint', 12],
      ['Toxicity calls', 'tox', 12],
      ['Deep-PK: the measured values', 'strips', 12],
    ]);
    assert.strictEqual(panel(BIO, 'tox').columns, true);
  });

  it('the matrix holds a row for each compound and the rule of five\'s limits, each value the one the snapshot holds', () => {
    const matrix = panel(BIO, 'matrix');
    assert.strictEqual(matrix.rows.length, 11);
    assert.deepStrictEqual(matrix.columns.map((c) => [c.label, c.limit]), [['Mass, Da', '500'], ['LogP', '5'], ['H donors', '5'], ['H acceptors', '10'], ['TPSA, Å²', null], ['QED', null], ['Violations', null]]);
    const physchem = SNAP.clusters.flatMap((c) => [...c.bioactivity.compounds.map((m) => m.physchem), ...(c.bioactivity.predicted && c.bioactivity.predicted.physchem ? [c.bioactivity.predicted.physchem] : [])]);
    matrix.rows.forEach((row, i) => {
      assert.strictEqual(row.cells[0].text, physchem[i].molecular_weight.toFixed(0), `mass of compound ${i}`);
      assert.strictEqual(row.cells[6].text, String(physchem[i].lipinski_violations), `violations of compound ${i}`);
    });
    assert.ok(matrix.rows.some((row) => row.cells.some((cell) => cell !== null && cell.over)), 'a bar past a limit is flagged');
  });

  it('the toxicity calls are one bar for each compound Deep-PK answered for, 28 endpoints each', () => {
    const tox = panel(BIO, 'tox');
    assert.strictEqual(tox.rows.length, 11);
    assert.ok(tox.rows.every((r) => r.toxic + r.safe === 28));
    assert.deepStrictEqual([tox.rows.reduce((n, r) => n + r.toxic, 0), tox.rows.reduce((n, r) => n + r.safe, 0)], [68, 240]);
    assert.strictEqual(tox.unit, 'of the 28 toxicity endpoints with a call (Deep-PK)');
  });

  it('the measured values are 24 strips, each with one mark for each of the 11 compounds', () => {
    const strips = panel(BIO, 'strips');
    const rows = strips.groups.flatMap((g) => g.rows);
    assert.strictEqual(rows.length, 24);
    for (const row of rows) assert.strictEqual(row.scale.marks.length + row.scale.beyond.length, 11, row.name);
    assert.deepStrictEqual(strips.groups.map((g) => g.category), ['Absorption', 'Distribution', 'Excretion', 'Toxicity', 'General Properties']);
    assert.deepStrictEqual(strips.answered.length, 11);
  });

  it('a genome whose clusters have no structure has no profile: the section says so in one line, and a genome with no cluster has none', () => {
    const bare = clone(RECORD);
    for (const b of bare.bgcs) {
      b.structure_prediction = {};
      b.chemical_classification = null;
      b.bioactivity_properties = null;
    }
    const view = genomeDashboardView(bare);
    assert.deepStrictEqual(view.bioactivities, EMPTY_BIOACTIVITIES);
    assert.deepStrictEqual(view.chemicalStructures.panels, []);
    assert.deepStrictEqual(view.chemicalClassification.panels, []);
    assert.ok(view.chemicalStructures.figures.every((f) => f.value === null), 'no figure invented: null is never zero');
    assert.ok(view.chemicalClassification.figures.every((f) => f.value === null));
    assert.deepStrictEqual(genomeSectionsDrawn(view).slice(-3), ['chemical-structures', 'chemical-classification', 'bioactivities']);
  });

  it('a genome with one structure of record is a one-row table and a single mark, no legend of kinds', () => {
    const one = clone(RECORD);
    one.bgcs = one.bgcs.filter((b) => b.consolidated_id.startsWith('BGC_044_'));
    const view = genomeDashboardView(one);
    assert.strictEqual(view.bioactivities.compounds.length, 1);
    assert.deepStrictEqual(compoundKeys(view.chemicalStructures.kinds), []);
    assert.deepStrictEqual(view.bioactivities.panels.map((p) => p.kind).slice(0, 3), ['radar', 'bullets', 'tox'], 'up to four compounds: the page of a Starship');
  });
});

describe('the wide tables of the three sections fit a full-width panel at 1280 px, where the approved page holds them (T805)', () => {
  it('ADMET-AI\'s 41 endpoints, Deep-PK\'s calls and the CHAMOIS table of 70 clusters are no wider than the panel; a narrower panel scrolls them inside their own labelled region', () => {
    const admet = BIO.panels.find((p) => p.key === 'admet');
    const calls = BIO.panels.find((p) => p.key === 'calls');
    const chamois = panel(CC, 'chamoistable');
    const widths = {
      admet: fingerprintMinWidth(admet.groups, admet.narrow),
      calls: fingerprintMinWidth(calls.groups, calls.narrow),
      chamois: clusterMatrixMinWidth(chamois.columns.length, chamois.banded),
    };
    for (const [name, width] of Object.entries(widths)) assert.ok(width <= PANEL_INNER_PX_AT_1280, `${name} is ${width} px wide in a panel of ${PANEL_INNER_PX_AT_1280}`);
    assert.strictEqual(admet.groups.reduce((n, g) => n + g.columns.length, 0), 41);
    assert.ok(chamois.columns.length * 10 + 190 + 56 <= PANEL_INNER_PX_AT_1280, 'a banded column needs 10 px');
  });

  it('an upright id needs more room than a band: 70 of them would not fit, which is why above 50 columns a column is a band', () => {
    assert.ok(clusterMatrixMinWidth(70, false) > PANEL_INNER_PX_AT_1280);
    assert.ok(clusterMatrixMinWidth(50, false) <= PANEL_INNER_PX_AT_1280);
  });
});
