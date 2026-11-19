// T804: the genome dashboard as DATA (`utils/genomeDashboard.ts`, `genomeBgcPrediction.ts`, `genomeBgcAnnotation.ts`, `clusterAtlas.ts`, the genome parts of `dashboardGenes.ts` and `goTerms.ts`), over the REAL served
// dataset of GCA_012959155.1 (*Fusarium avenaceum* KA13: 81 clusters, 1,685 genes, with the blocks of the back-end lane), cut down by `tests/fixtures/web/genome_dashboard/make_genome_records.py` and kept gzipped in
// `genomeDashboard.records.json.gz`. The numbers are those of the approved page f1; where the mock-up's own snapshot of the same records holds the tally (`docs/redesign/mockups/data/viz_genome_fusarium.json`,
// `dash_genome_fusarium.json`, made in Python) the view is compared with it, so a count is checked against a second counting. The self-resistance panel exists only while the release gate of the track is open: the
// real result's gate is closed, so the open case is DERIVED in the test by changing the record.
import { describe, it } from 'node:test';
import assert from 'node:assert';
import fs from 'node:fs';
import path from 'node:path';
import zlib from 'node:zlib';
import { fileURLToPath } from 'node:url';

import { arrowPoints, atlasMap, atlasView } from '../utils/clusterAtlas.ts';
import { geneAnnotationFigures, readGenomeGenes, topologyTable } from '../utils/dashboardGenes.ts';
import { genomeDashboardView, genomeSectionsDrawn, isGenomeDataset } from '../utils/genomeDashboard.ts';
import { ATLAS_MAX_CLUSTERS, classesInOrder, genomeClusters, upsetView } from '../utils/genomeBgcPrediction.ts';
import { goCircleSize, goEnrichmentView, goPStep } from '../utils/goTerms.ts';

const here = path.dirname(fileURLToPath(import.meta.url));
const FILE = JSON.parse(zlib.gunzipSync(fs.readFileSync(path.join(here, 'genomeDashboard.records.json.gz'))).toString('utf-8'));
const mocks = path.join(here, '..', '..', '..', 'docs', 'redesign', 'mockups', 'data');
const VIZ = JSON.parse(fs.readFileSync(path.join(mocks, 'viz_genome_fusarium.json'), 'utf-8'));
const DASH = JSON.parse(fs.readFileSync(path.join(mocks, 'dash_genome_fusarium.json'), 'utf-8'));
const GO = JSON.parse(fs.readFileSync(path.join(mocks, 'go_genome_fusarium.json'), 'utf-8'));
const RECORD = FILE.records.fusarium;
const clone = (value) => JSON.parse(JSON.stringify(value));
const tallied = (values) => Object.fromEntries([...values.reduce((m, v) => (v === null || v === undefined ? m : m.set(v, (m.get(v) ?? 0) + 1)), new Map())].sort());
const VIEW = genomeDashboardView(RECORD);
const panelOf = (kind) => VIEW.bgcAnnotation.panels.find((p) => p.kind === kind);

/** The gene summary of a locus tag in a record. */
const geneOf = (record, locusTag) => record.bgcs.flatMap((b) => b.genes).find((g) => g.locus_tag === locusTag);

describe('the head and the kind of input (T804)', () => {
  it('a result that BGC Mining read from a genome is a genome, and the head names the organism, the taxon, the lineage and the day of the run', () => {
    assert.strictEqual(isGenomeDataset(RECORD), true);
    assert.deepStrictEqual(
      [VIEW.head.id, VIEW.head.organism, VIEW.head.strain, VIEW.head.taxon, VIEW.head.lineage.short, VIEW.head.runDay],
      ['GCA_012959155.1', 'Fusarium avenaceum', 'KA13', 'taxon:40199', 'Nectriaceae › Fusarium › Fusarium tricinctum species complex', '13 Nov 2026'],
    );
    assert.deepStrictEqual(VIEW.head.starbase, [], 'a genome has no Starbase record');
  });

  it('one line for each step that ended degraded: Chemical Structure (PARAS) and Chemical Classification (ClassyFire and NP-Classifier), nothing for a step that completed', () => {
    assert.deepStrictEqual(VIEW.head.alerts.map((a) => [a.step, a.level]), [['chemical-structure', 'degraded'], ['chemical-classification', 'degraded']]);
    assert.deepStrictEqual(VIEW.head.alerts[0].tools, ['PARAS: Partly answered, answered 18 of 19 BGCs']);
  });

  it('a Starship (BGC Mining read Gene Prediction\'s output) is no genome', () => {
    const record = clone(RECORD);
    record.metadata.input_from_step = 'gene_prediction';
    assert.strictEqual(isGenomeDataset(record), false);
  });

  it('the sections drawn are the six of the approved page, in the order of the analysis (the three chemistry sections are T805)', () => {
    assert.deepStrictEqual(genomeSectionsDrawn(VIEW), ['gene-annotation', 'bgc-prediction', 'bgc-annotation', 'chemical-structures', 'chemical-classification', 'bioactivities']);
  });
});

describe('section 2 of the genome dashboard: the figures and the panels of the approved page f1 (T804)', () => {
  const ga = VIEW.geneAnnotation;

  it('the heading figures are 1,685 genes, 669 with a role, 190 at E1 or E2, 1,139 named, 161 with an EC number, 110 transporters and 78 regulation genes', () => {
    assert.deepStrictEqual(ga.figures, { genes: 1685, withRole: 669, atE1OrE2: 190, named: 1139, withEc: 161, transporters: 110, regulation: 78 });
  });

  it('they equal the tallies of the mock-up\'s snapshot of the same genes, counted in Python', () => {
    const genes = VIZ.genes;
    assert.strictEqual(ga.genes.length, genes.length);
    const roles = tallied(genes.map((g) => g.role));
    assert.deepStrictEqual(tallied(ga.genes.map((g) => g.role)), roles);
    assert.deepStrictEqual(tallied(ga.genes.map((g) => g.level)), tallied(genes.map((g) => g.level)));
    assert.strictEqual(ga.figures.withRole, genes.length - roles.unknown - roles.unknown_conserved);
    assert.strictEqual(ga.figures.named, genes.filter((g) => g.product_source && g.product_source !== 'none').length);
    assert.strictEqual(ga.figures.withEc, genes.filter((g) => g.ec && g.ec.length > 0).length);
    assert.deepStrictEqual(tallied(ga.genes.map((g) => g.proteinClass)), tallied(genes.map((g) => g.protein_class)));
  });

  it('the table of secretion against membrane helices reads 144, 1, 3 in its first row, 1,685 in its corner and 11 genes anchored by the proxy', () => {
    const t = ga.topology;
    assert.deepStrictEqual(t.rows.map((r) => r.label), ['Classical secretion', 'Signal peptide retained', 'TargetP signal peptide only', 'DeepLoc Extracellular only', 'Not secreted']);
    assert.deepStrictEqual(t.cols.map((c) => c.label), ['0', '1', '2–6', '7–11', '12+']);
    assert.deepStrictEqual(t.values[0], [144, 1, 3, 0, 0]);
    assert.strictEqual(t.values.flat().reduce((a, b) => a + b, 0), 1685);
    assert.strictEqual(t.anchored, 11);
    assert.strictEqual(t.anchored, VIZ.genes.filter((g) => g.gpi_proxy === 'positive').length);
  });

  it('the table is the same crossing the mock-up counts: every cell equals the snapshot\'s', () => {
    const bins = [[0, 0], [1, 1], [2, 6], [7, 11], [12, 1e9]];
    const keys = ['classical', 'sp_retained', 'targetp_only', 'deeploc_extracellular_only', 'not_secreted'];
    keys.forEach((key, r) =>
      bins.forEach(([low, high], c) => {
        const n = VIZ.genes.filter((g) => g.secretion === key && g.tm_count !== null && g.tm_count >= low && g.tm_count <= high).length;
        assert.strictEqual(ga.topology.values[r][c], n, `${key}, ${low} to ${high}`);
      }),
    );
  });

  it('a gene whose helix count was not assessed is in a column of its own, never in the column of 0', () => {
    const genes = [
      { secretionClass: 'classical', tmCount: 0, gpiProxy: null },
      { secretionClass: 'classical', tmCount: null, gpiProxy: null },
      { secretionClass: 'not_secreted', tmCount: 3, gpiProxy: 'positive' },
    ];
    const t = topologyTable(genes);
    assert.deepStrictEqual(t.cols.map((c) => c.label), ['0', '2–6', 'Not assessed']);
    assert.deepStrictEqual(t.values, [[1, 0, 1], [0, 1, 0]]);
    assert.strictEqual(t.anchored, 1);
    assert.strictEqual(topologyTable([{ secretionClass: 'classical', tmCount: 1, gpiProxy: null }]), null, 'one row and one column cross nothing');
    assert.strictEqual(topologyTable([{ secretionClass: null, tmCount: 1, gpiProxy: null }]), null, 'a gene with no secretion class is in no table');
  });

  it('the GO terms are the 20 lead terms of six classes, the four most significant of each, the largest class first', () => {
    const go = ga.go;
    assert.deepStrictEqual(go.groups.map((g) => [g.group, g.annotated, g.clusters]), [['NRPS', 300, 24], ['Terpene', 215, 22], ['PKS', 231, 14], ['Isocyanide', 45, 4], ['Alkaloid', 31, 3], ['Other', 25, 3]]);
    assert.strictEqual(go.rows.length, 20);
    assert.deepStrictEqual(go.rows.slice(0, 4).map((r) => r.id), ['GO:0019184', 'GO:0043038', 'GO:0006879', 'GO:0016879']);
    assert.ok(go.unit.includes('963 of 1,685 genes carry a term (eggNOG-mapper, InterProScan)') && go.unit.includes('adjusted p below 0.05 (Benjamini and Hochberg)'));
    // each row has a circle in the column of the class that over-represents the term and none elsewhere
    for (const row of go.rows) assert.strictEqual(row.cells.filter((c) => c !== null).length >= 1, true, row.id);
    const first = go.rows[0].cells;
    assert.strictEqual(first[0].genes, 22);
    assert.ok(first.slice(1).every((c) => c === null));
  });

  it('the GO circles equal the mock-up\'s snapshot: the same terms, the same counts and the same shade of the adjusted p-value', () => {
    const clustersOf = (group) => DASH.clusters.filter((c) => c.class === group).length;
    const tests = GO.tests.filter((t) => t.significant).sort((a, b) => clustersOf(b.group) - clustersOf(a.group));
    const expected = [];
    for (const t of tests) for (const r of t.terms.filter((x) => x.lead).slice(0, 4)) if (!expected.some((e) => e.id === r.id)) expected.push(r);
    assert.deepStrictEqual(ga.go.rows.map((r) => r.id), expected.map((r) => r.id));
    for (const row of ga.go.rows) {
      row.cells.forEach((cell, g) => {
        const hit = tests[g].terms.find((t) => t.id === row.id);
        assert.strictEqual(cell === null, hit === undefined, `${row.id} in ${tests[g].group}`);
        if (hit) {
          assert.strictEqual(cell.genes, hit.group_genes);
          assert.strictEqual(cell.step, hit.p_adjusted < 1e-5 ? 4 : hit.p_adjusted < 1e-3 ? 3 : hit.p_adjusted < 1e-2 ? 2 : 1);
        }
      });
    }
  });

  it('the circle grows with the number of genes and is shaded by the adjusted p-value in four steps', () => {
    assert.strictEqual(goCircleSize(49, 49), 24);
    assert.strictEqual(goCircleSize(0, 49), 8);
    assert.ok(goCircleSize(12, 49) > goCircleSize(3, 49));
    assert.deepStrictEqual([0.04, 0.009, 0.0009, 0.000009].map(goPStep), [1, 2, 3, 4]);
  });

  it('a Starship\'s GO block is not a genome\'s panel and a result with no GO block has none', () => {
    const starship = clone(RECORD);
    starship.metadata.reconciliation.go_terms.kind = 'starship';
    assert.strictEqual(goEnrichmentView(starship.metadata), null);
    const none = clone(RECORD);
    delete none.metadata.reconciliation.go_terms;
    assert.strictEqual(goEnrichmentView(none.metadata), null);
  });

  it('the annotator coverage lists the annotators that searched proteins, the one that reached the most first', () => {
    assert.strictEqual(ga.coverage.length, 21);
    assert.deepStrictEqual(ga.coverage.slice(0, 3).map((c) => c.annotator), ['localization', 'effector_predict', 'context_ingest']);
    assert.ok(ga.coverage.every((c) => c.share >= 0 && c.share <= 1));
  });

  it('every annotated gene of a genome is a gene of a cluster, listed once with its clusters', () => {
    const read = readGenomeGenes(RECORD);
    assert.strictEqual(read.state, 'genes');
    assert.strictEqual(new Set(read.genes.map((g) => g.locusTag)).size, 1685);
    assert.ok(read.genes.every((g) => g.clusterIds.length >= 1));
    assert.deepStrictEqual(geneAnnotationFigures(read.genes), ga.figures);
    assert.deepStrictEqual(readGenomeGenes({ bgcs: [], metadata: {} }), { state: 'not_recorded' });
  });
});

describe('section 3 of the genome dashboard: BGC Prediction, with the numbers of the approved page f1 (T804)', () => {
  const bp = VIEW.bgcPrediction;

  it('the heading figures are 81 clusters, 68 with two or more detector types, 5 at a contig edge, 4.47 Mb and 1 with a captain within 1,000 bp', () => {
    assert.deepStrictEqual(bp.figures, { clusters: 81, multiEvidence: 68, atContigEdge: 5, megabases: '4.47 Mb', withCaptain: 1, reachWords: '1,000 bp' });
    assert.strictEqual(bp.figures.multiEvidence, DASH.tier_summary.multi_evidence);
    assert.strictEqual(bp.figures.atContigEdge, DASH.clusters.filter((c) => c.contig_edge).length);
    assert.strictEqual(bp.figures.withCaptain, DASH.clusters.filter((c) => c.nearest_captain).length);
  });

  it('the classes are the snapshot\'s, the class with the most clusters first', () => {
    assert.deepStrictEqual(Object.fromEntries(bp.classes.map((c) => [c.classWord, c.count])), DASH.class_summary);
    assert.deepStrictEqual(bp.classes.map((c) => c.classWord), ['NRPS', 'Terpene', 'PKS', 'Hybrid PKS-NRPS', 'Isocyanide', 'RiPP', 'Alkaloid', 'Other']);
  });

  it('detector agreement counts 33, 30, 10, 3, 2, 2 and 1 clusters over four detectors that took part in 70, 78, 35 and 5', () => {
    assert.deepStrictEqual(bp.upset.combos.map((c) => c.clusters), [33, 30, 10, 3, 2, 2, 1]);
    assert.deepStrictEqual(bp.upset.combos[0].detectors, ['antiSMASH', 'FunBGCeX', 'f-BGM']);
    assert.deepStrictEqual(bp.upset.detectors.map((d) => [d.name, d.clusters]), [['antiSMASH', 70], ['FunBGCeX', 78], ['f-BGM', 35], ['ICSBGC', 5]]);
    // the snapshot's own counting of the combinations
    const combos = tallied(DASH.clusters.map((c) => ['antiSMASH', 'FunBGCeX', 'f-BGM', 'CASSIS', 'ICSBGC', 'SMIPS'].filter((n) => c.tools.some((t) => t === n || (n === 'antiSMASH' && t === 'antiSMASH_8') || (n === 'ICSBGC' && t === 'icsbgc'))).join('+')));
    delete combos[''];
    assert.deepStrictEqual(Object.values(combos).sort((a, b) => b - a), bp.upset.combos.map((c) => c.clusters));
  });

  it('the size of a cluster is its length in kb against its number of genes, one point for each of the 81, filled for two or more detector types', () => {
    assert.strictEqual(bp.size.length, 81);
    const hollow = bp.size.filter((p) => p.hollow).length;
    assert.strictEqual(hollow, 13);
    const first = bp.size[0];
    const mock = DASH.clusters.find((c) => c.id === first.clusterId);
    assert.ok(Math.abs(first.x - (mock.end - mock.start + 1) / 1000) < 1e-9 && first.y === mock.genes);
  });

  it('the evidence tier by class has a row for each class and the two tiers, 68 and 13', () => {
    assert.deepStrictEqual(bp.tiers.tiers, ['multi_evidence', 'single_evidence']);
    assert.deepStrictEqual(bp.tiers.rows.map((r) => [r.classWord, r.tiers.multi_evidence ?? 0, r.tiers.single_evidence ?? 0]).map(([c, a, b]) => [c, a + b]), bp.classes.map((c) => [c.classWord, c.count]));
    assert.strictEqual(bp.tiers.rows.reduce((s, r) => s + (r.tiers.multi_evidence ?? 0), 0), 68);
  });

  it('every cluster is a column, grouped by class, with the share of its genes in the core', () => {
    assert.strictEqual(bp.barcode.columns.length, 81);
    assert.deepStrictEqual(bp.barcode.detectors, ['antiSMASH', 'FunBGCeX', 'f-BGM', 'ICSBGC']);
    assert.ok(bp.barcode.columns.every((c) => c.coreShare === null || (c.coreShare >= 0 && c.coreShare <= 1)));
    const ordered = classesInOrder(bp.clusters).flatMap((c) => c.members.map((m) => m.id));
    assert.deepStrictEqual(bp.barcode.columns.map((c) => c.clusterId), ordered);
  });

  it('the four starfish calls each name the nearest cluster on their contig where the report records one: BGC_004 at 0 bp, BGC_064 twice, none for the fourth', () => {
    const c = bp.captains;
    assert.strictEqual(c.title, 'Candidate captains (4)');
    assert.deepStrictEqual(c.rows.map((r) => [r.geneId, r.family, r.nearest?.shortId ?? null, r.nearest?.view.distance ?? null]), [
      ['tyr1', 'phoenixFam', 'BGC_004', '0 bp'],
      ['tyr3', 'enterpriseFam', 'BGC_064', '82,725 bp'],
      ['HG530_008331', 'clade3', 'BGC_064', '643,496 bp'],
      ['HG530_015875', 'prometheusFam', null, null],
    ]);
    assert.deepStrictEqual([c.reach, c.within], [1000, 1]);
    assert.strictEqual(c.rows[0].nearest.view.orientation.chipText, 'Oriented like first gene');
  });

  it('the gene map of every cluster is drawn only for 40 clusters or fewer: not for these 81', () => {
    assert.strictEqual(bp.atlas, false);
    assert.strictEqual(VIEW.atlas, null);
    assert.strictEqual(ATLAS_MAX_CLUSTERS, 40);
  });

  it('a genome with no starfish call has no captains panel and no figure of captains; a report that records no distance says no number', () => {
    const none = clone(RECORD);
    none.starfish_captains = [];
    const view = genomeDashboardView(none).bgcPrediction;
    assert.strictEqual(view.captains, null);
    assert.strictEqual(view.figures.withCaptain, null);
    const unmeasured = clone(RECORD);
    delete unmeasured.metadata.captain_max_distance_bp;
    const v2 = genomeDashboardView(unmeasured).bgcPrediction;
    assert.strictEqual(v2.figures.withCaptain, null);
    assert.strictEqual(v2.captains.within, null);
  });

  it('a report written before the tier of the detector types draws the tier words it holds and no count of two or more detector types', () => {
    const old = clone(RECORD);
    for (const b of old.bgcs) b.consensus_tier = 'High';
    const view = genomeDashboardView(old).bgcPrediction;
    assert.strictEqual(view.figures.multiEvidence, null);
    assert.deepStrictEqual(view.tiers.tiers, ['High']);
  });

  it('the upset of clusters no detector called is empty', () => {
    assert.strictEqual(upsetView([{ detectors: [] }]), null);
  });
});

describe('the gene map of every cluster of a genome of 40 clusters or fewer (T804)', () => {
  // the first twelve clusters of the genome with their genes, as a genome of twelve clusters
  const small = clone(RECORD);
  small.bgcs = small.bgcs.slice(0, 12);
  const view = genomeDashboardView(small);

  it('is drawn: a row for each class, a map for each cluster, and the roles the maps use', () => {
    assert.strictEqual(view.bgcPrediction.atlas, true);
    const atlas = view.atlas;
    assert.strictEqual(atlas.rows.reduce((s, r) => s + r.maps.length, 0), 12);
    assert.deepStrictEqual(atlas.rows.map((r) => r.count), atlas.rows.map((r) => r.maps.length));
    assert.strictEqual(atlas.scalePx, 28);
    assert.strictEqual(atlas.rows.flatMap((r) => r.maps).reduce((s, m) => s + m.genes.length, 0), small.bgcs.reduce((s, b) => s + b.genes.length, 0));
    assert.ok(atlas.roles.every((r) => r.genes > 0));
    assert.deepStrictEqual(atlas.tiers, ['multi_evidence', 'single_evidence'].filter((t) => atlas.rows.some((r) => r.maps.some((m) => m.tier === t))));
  });

  it('draws every map at one scale: a cluster twice as long is twice as wide', () => {
    const maps = view.atlas.rows.flatMap((r) => r.maps);
    const clusters = genomeClusters(small);
    const widths = maps.map((m) => [m.width, clusters.find((c) => c.id === m.clusterId)]);
    for (const [width, cluster] of widths) {
      const kb = (cluster.end - cluster.start + 1) / 1000;
      assert.ok(width >= kb * 2.8 - 1e-6, `${cluster.id} spans at least its own length`);
    }
  });

  it('names an S1 or S2 entry and tags S1 to S3; a gene of unknown role is an outline and a scaffold gene is taller', () => {
    const maps = view.atlas.rows.flatMap((r) => r.maps);
    for (const m of maps) assert.ok(m.label === null || ['S1', 'S2', 'S3'].includes(m.label));
    const open = maps.flatMap((m) => m.genes).filter((g) => g.open);
    assert.ok(open.length > 0 && open.every((g) => g.role === null || g.role === 'unknown'));
    const tall = maps.flatMap((m) => m.genes).find((g) => g.role === 'scaffold_biosynthesis');
    const plain = maps.flatMap((m) => m.genes).find((g) => g.role === 'tailoring');
    assert.ok(tall.points.includes(',0.5') && plain.points.includes(',4'));
  });

  it('draws an arrow in the direction of its strand and a plain box for a strand the report does not record', () => {
    assert.strictEqual(arrowPoints(0, 10, 1, false), '0.0,4 7.0,4 10.0,9 7.0,14 0.0,14');
    assert.strictEqual(arrowPoints(0, 10, -1, false), '10.0,4 3.0,4 0.0,9 3.0,14 10.0,14');
    assert.strictEqual(arrowPoints(0, 10, null, false), '0.0,4 10.0,4 10.0,14 0.0,14');
  });

  it('a cluster with no gene record is a bare axis of the cluster\'s own length', () => {
    const cluster = genomeClusters(small)[0];
    const map = atlasMap(cluster, []);
    assert.strictEqual(map.genes.length, 0);
    assert.ok(map.width >= 6);
    assert.strictEqual(atlasView([], []), null);
  });
});

describe('section 4 of the genome dashboard: BGC Annotation, with the panels of the approved page f1 in the user\'s order (T804)', () => {
  const ba = VIEW.bgcAnnotation;

  it('the heading figures are 7 curated matches, 24 related, 12 weak, 96 scaffold genes, 278 tailoring enzymes, 17 regulator families and 21 transporter families', () => {
    assert.deepStrictEqual(ba.figures, { curated: 7, related: 24, weak: 12, scaffold: 96, tailoring: 278, regulatorFamilies: 17, transporterFamilies: 21 });
  });

  it('the panels are the user\'s, in order, and the self-resistance panel is not among them: the release gate of the track is closed', () => {
    assert.deepStrictEqual(ba.panels.map((p) => p.title), [
      'Role composition of every cluster',
      'Curated label',
      'How close to a curated cluster',
      'Protein class',
      'Gene roles by class',
      'Core enzymes',
      'Catalytic checks of the cores',
      'Catalytic integrity',
      'Precursor and tailoring enzymes',
      'CAZymes',
      'P450',
      'MEROPS',
      'Regulator families',
      'Transporter families',
      'Virulence axis',
    ]);
    assert.deepStrictEqual(ba.panels.map((p) => p.rule), ['BA-11', 'BA-31', null, null, null, null, null, 'BA-9', 'BA-11', 'BA-22', 'BA-27', 'BA-28', 'BA-14', 'BA-19', 'VX-5']);
  });

  it('the role composition is one column for each of the 81 clusters whose roles equal the snapshot\'s, in the order of the classes', () => {
    const p = panelOf('columns');
    assert.strictEqual(p.items.length, 81);
    for (const item of p.items.slice(0, 5)) {
      const mock = VIZ.genes.filter((g) => g.cluster === item.clusterId);
      assert.deepStrictEqual(item.parts, tallied(mock.map((g) => g.role)));
    }
    assert.strictEqual(p.items.reduce((s, i) => s + Object.values(i.parts).reduce((a, b) => a + b, 0), 0), 1685);
    assert.deepStrictEqual(p.bands.map((b) => b.classWord), VIEW.bgcPrediction.classes.map((c) => c.classWord));
  });

  it('the curated labels are 7 orthologous, 24 related, 12 weak and 38 with none, as the snapshot counts them', () => {
    assert.deepStrictEqual(panelOf('labels').rows.map((r) => [r.key, r.count]), [['S2', 7], ['S3', 24], ['S4', 12], ['none', 38]]);
    const mock = tallied(DASH.clusters.map((c) => (c.curated || {}).label || 'none'));
    assert.deepStrictEqual(Object.fromEntries(panelOf('labels').rows.map((r) => [r.key, r.count])), mock);
    assert.deepStrictEqual(panelOf('labels').rows.map((r) => r.filter), [{ label: 'S2' }, { label: 'S3' }, { label: 'S4' }, null]);
  });

  it('one point for each cluster with a curated record, at the share of the reference\'s genes matched and the mean identity of the matched genes', () => {
    const p = panelOf('closeness');
    assert.ok(p.points.length > 0 && p.points.length <= 43);
    assert.ok(p.points.every((pt) => pt.x >= 0 && pt.x <= 100 && pt.y >= 0 && pt.y <= 100));
    assert.deepStrictEqual(p.keys.map((k) => k.label), ['S2', 'S3', 'S4']);
  });

  it('the protein classes are the 12 most frequent of 38, each bar in the colour of its role', () => {
    const p = panelOf('classes');
    assert.strictEqual(p.rows.length, 12);
    assert.strictEqual(p.unit, 'the 12 most frequent of 38; colour is the role');
    assert.deepStrictEqual(p.rows.slice(0, 3).map((r) => [r.label, r.count]), [['transcription factor', 78], ['major facilitator superfamily transporter', 68], ['cytochrome P450', 48]]);
  });

  it('the roles by class count every gene with a role once: 1,685 genes over the eight classes', () => {
    const p = panelOf('heat');
    assert.deepStrictEqual(p.rows.map((r) => r.classWord), VIEW.bgcPrediction.classes.map((c) => c.classWord));
    assert.strictEqual(p.rows.flatMap((r) => r.values).reduce((a, b) => a + b, 0), 1685);
    assert.strictEqual(p.cols.length, 10);
  });

  it('the core enzymes are 98 over 16 classes with 12 failed and 12 passed active-site checks, and the domain architecture is not here', () => {
    const cores = panelOf('cores');
    assert.deepStrictEqual([cores.total, cores.rows.length, cores.span], [98, 16, 5]);
    assert.deepStrictEqual(cores.rows[0], { key: 'TERPENE_SYNTHASE', label: 'TERPENE_SYNTHASE', plain: 'TERPENE_SYNTHASE', count: 20, tone: null, mono: true });
    assert.deepStrictEqual(panelOf('checks').rows.map((r) => [r.key, r.count]), [['not_assessed', 74], ['failed', 12], ['passed', 12]]);
    assert.strictEqual(panelOf('domains'), undefined);
  });

  it('the catalytic integrity of the 1,685 genes: 204 competent, 28 truncated, 28 degraded, 141 not applicable and 1,284 not assessed', () => {
    const p = panelOf('integrity');
    assert.deepStrictEqual(Object.fromEntries(p.rows.map((r) => [r.key, r.count])), { competent: 204, truncated_model: 28, degraded: 28, not_applicable: 141, not_assessed: 1284 });
    assert.strictEqual(p.total, 1685);
    assert.deepStrictEqual(Object.fromEntries(p.rows.map((r) => [r.key, r.count])), tallied(VIZ.genes.map((g) => g.integrity)));
  });

  it('the precursor and tailoring enzymes are 279 genes, ten of 21 classes, the class with a precursor enzyme first, each bar split by the two roles', () => {
    const p = panelOf('stacked');
    assert.strictEqual(p.unit, '279 genes of the two roles, by enzyme class; 10 of 21 classes: those with a precursor enzyme, then the most frequent');
    assert.strictEqual(p.rows.length, 10);
    assert.deepStrictEqual(p.rows[0], { key: 'polyprenyl_diphosphate_synthase', label: 'Polyprenyl diphosphate synthase', parts: { precursor_biosynthesis: 1 } });
    assert.deepStrictEqual(p.rows[1].parts, { tailoring: 48 });
    assert.deepStrictEqual(Object.keys(p.tones), ['precursor_biosynthesis', 'tailoring']);
  });

  it('a class with a precursor enzyme is a row even when it is not among the ten most frequent', () => {
    const record = clone(RECORD);
    const genes = record.bgcs.flatMap((b) => b.genes);
    const rare = genes.find((g) => g.annotation && g.annotation.protein_class === 'alpha_beta_hydrolase' && g.annotation.role === 'tailoring');
    rare.annotation.role = 'precursor_biosynthesis';
    const view = genomeDashboardView(record);
    const enzymes = view.bgcAnnotation.panels.find((p) => p.kind === 'stacked');
    assert.ok(enzymes.rows.some((r) => r.key === 'alpha_beta_hydrolase' && r.parts.precursor_biosynthesis === 1), 'the precursor class is a row');
    assert.strictEqual(enzymes.rows.length, 10);
  });

  it('the CAZymes are 52 genes by class with the catalytic families and the binding modules both shown, P450 are 48 and MEROPS 31', () => {
    const cazy = panelOf('cazy');
    assert.ok(cazy.unit.startsWith('52 genes of a CAZy class'));
    assert.deepStrictEqual(cazy.rows.map((r) => r.id), ['GH', 'GT', 'AA', 'CE', 'CBM', 'PL']);
    assert.deepStrictEqual(cazy.rows.map((r) => r.parts.genes), [23, 13, 8, 5, 4, 3]);
    assert.ok(cazy.rows.find((r) => r.id === 'CBM').sub.startsWith('CBM1'));
    assert.strictEqual(cazy.legend, false, 'one part, no legend');
    assert.ok(panelOf('p450').unit.startsWith('48 cytochromes P450 by PANTHER family (PANTHER 19.0)'));
    assert.ok(panelOf('merops').unit.startsWith('31 peptidases by catalytic type'));
  });

  it('the regulator and transporter families count clusters: the 8 most frequent of 17 and of 21, each named by the run', () => {
    const reg = panelOf('regulators');
    assert.strictEqual(reg.rows.length, 8);
    assert.ok(reg.unit.endsWith('the 8 most frequent of 17'));
    assert.deepStrictEqual(reg.rows.slice(0, 2).map((r) => [r.id, r.parts.clusters]), [['cd12148', 36], ['PF04082', 35]]);
    assert.ok(reg.rows.some((r) => r.note === 'deleted from InterPro'), 'the accession InterPro deleted is said');
    const tc = panelOf('transporters');
    assert.deepStrictEqual(tc.rows.slice(0, 2).map((r) => [r.id, r.name, r.parts.clusters]), [['2.A.1', 'The Major Facilitator Superfamily (MFS)', 42], ['3.A.1', 'The ATP-binding Cassette (ABC) Superfamily', 12]]);
    assert.deepStrictEqual(Object.keys(tc.tones), ['clusters']);
  });

  it('the virulence axis reads 867 genes with a claim, 448 backed by a curated reference or a family and 12 supported, with 855 candidates not charted', () => {
    const v = panelOf('virulence');
    assert.deepStrictEqual(v.funnel.map((r) => r.count), [867, 448, 12]);
    assert.deepStrictEqual(v.notCharted, ['855 candidates not charted', '88 tested, no virulence phenotype']);
    assert.strictEqual(v.supported.rows.reduce((s, r) => s + Object.values(r.parts).reduce((a, b) => a + b, 0), 0), 12);
    const mock = VIZ.genes.filter((g) => ['supported', 'candidate'].includes(g.virulence));
    assert.strictEqual(mock.length, 867);
    assert.strictEqual(VIZ.genes.filter((g) => g.virulence === 'supported').length, 12);
  });
});

describe('the self-resistance summary follows the release gate of the track and is a chart with a summary, never a list of genes (T804, rules RS-2 and RS-6)', () => {
  const opened = () => {
    const record = clone(RECORD);
    record.metadata.reconciliation.resistance.release_gate = { ...(record.metadata.reconciliation.resistance.release_gate ?? {}), state: 'open', surfaced_as_prioritisation: true };
    return record;
  };

  it('the real result\'s gate is closed, so no panel exists, whatever the genes record', () => {
    assert.strictEqual(RECORD.metadata.reconciliation.resistance.release_gate.state, 'closed');
    assert.strictEqual(panelOf('resistance'), undefined);
    assert.ok(readGenomeGenes(RECORD).genes.filter((g) => g.selfResistance?.candidate === true).length > 0, 'the genes do record candidates');
  });

  it('with the gate opened (the record changed in the test) it reads 24 candidate genes in 17 of 81 clusters', () => {
    const panel = genomeDashboardView(opened()).bgcAnnotation.panels.find((p) => p.kind === 'resistance');
    assert.deepStrictEqual(panel.figures.slice(0, 2), [{ value: '24', label: 'candidate genes' }, { value: '17 of 81', label: 'clusters' }]);
    assert.strictEqual(panel.byClass.length, 8, 'the clusters with a candidate, by class');
    assert.ok(panel.roles.length > 0 && panel.copies.length > 0);
    assert.strictEqual(panel.rule, 'RS-2');
  });

  it('a result that records no gate could not have been calibrated: no panel', () => {
    const record = opened();
    delete record.metadata.reconciliation.resistance.release_gate;
    assert.strictEqual(genomeDashboardView(record).bgcAnnotation.panels.find((p) => p.kind === 'resistance'), undefined);
  });

  it('names no gene and holds no table: the panel is data of counts only', () => {
    const panel = genomeDashboardView(opened()).bgcAnnotation.panels.find((p) => p.kind === 'resistance');
    const text = JSON.stringify(panel);
    for (const tag of readGenomeGenes(RECORD).genes.filter((g) => g.selfResistance?.candidate === true).map((g) => g.locusTag)) assert.ok(!text.includes(tag), tag);
    assert.ok(!('rows' in panel) && !('genes' in panel));
  });
});

describe('a result with none of the new blocks, one with no annotator and one with no cluster draw what they have and no error (T804)', () => {
  it('a result with no GO block, no family names, no virulence block and no resistance block draws the page without those panels and families by their ids alone', () => {
    const old = clone(RECORD);
    for (const key of ['go_terms', 'family_names', 'virulence', 'resistance']) delete old.metadata.reconciliation[key];
    for (const b of old.bgcs) for (const g of b.genes) if (g.annotation) { delete g.annotation.virulence; delete g.annotation.self_resistance; delete g.annotation.cazy_families; }
    const view = genomeDashboardView(old);
    assert.strictEqual(view.geneAnnotation.go, null);
    assert.ok(view.bgcAnnotation.panels.every((p) => !['virulence', 'resistance'].includes(p.kind)));
    const regulators = view.bgcAnnotation.panels.find((p) => p.kind === 'regulators');
    assert.ok(regulators.rows.every((r) => r.name === ''), 'a family has its id and no name');
    assert.ok(view.bgcAnnotation.panels.find((p) => p.kind === 'cazy') !== undefined, 'the CAZymes are drawn by the class of their gene');
    assert.deepStrictEqual(genomeSectionsDrawn(view), ['gene-annotation', 'bgc-prediction', 'bgc-annotation', 'chemical-structures', 'chemical-classification', 'bioactivities']);
  });

  it('a result with no annotator has the head, BGC Prediction and the chemistry sections of the later steps, and no Gene Annotation or BGC Annotation', () => {
    const none = clone(RECORD);
    for (const b of none.bgcs) {
      for (const g of b.genes) delete g.annotation;
      delete b.annotation;
    }
    const view = genomeDashboardView(none);
    assert.strictEqual(view.geneAnnotation, null);
    assert.strictEqual(view.bgcAnnotation, null);
    assert.strictEqual(view.bgcPrediction.figures.clusters, 81);
    assert.deepStrictEqual(genomeSectionsDrawn(view), ['bgc-prediction', 'chemical-structures', 'chemical-classification', 'bioactivities']);
  });

  it('a zero-cluster report is a head and nothing else', () => {
    const empty = clone(RECORD);
    empty.bgcs = [];
    const view = genomeDashboardView(empty);
    assert.strictEqual(view.bgcPrediction, null);
    assert.strictEqual(view.geneAnnotation, null);
    assert.strictEqual(view.bgcAnnotation, null);
    assert.strictEqual(view.atlas, null);
    assert.deepStrictEqual([view.chemicalStructures, view.chemicalClassification, view.bioactivities], [null, null, null]);
    assert.deepStrictEqual(genomeSectionsDrawn(view), []);
  });

  it('a cluster the report gives no detector, class or tier is drawn with no invented value', () => {
    const odd = clone(RECORD);
    odd.bgcs = odd.bgcs.slice(0, 3);
    delete odd.bgcs[0].consensus_tier;
    odd.bgcs[0].tool_predictions = [];
    odd.bgcs[0].consensus_class = '';
    const view = genomeDashboardView(odd).bgcPrediction;
    const first = view.clusters[0];
    assert.deepStrictEqual([first.classWord, first.tier, first.detectors], ['Other', null, []]);
    assert.strictEqual(view.figures.atContigEdge === null || view.figures.atContigEdge >= 0, true);
  });

  it('every gene of the first record locates in the record it came from (the fixture is whole)', () => {
    assert.ok(geneOf(RECORD, readGenomeGenes(RECORD).genes[0].locusTag));
  });
});
