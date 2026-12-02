// T801: what the Starship dashboard counts and draws (`utils/starshipDashboard.ts`, `utils/dashboardGenes.ts`, `utils/supportFigure.ts`) over the REAL served datasets of the two Starships of the approved
// pages, cut down by `tests/fixtures/web/starship_dashboard/make_records.py` (`starshipDashboard.records.json`): SSB002279.1 (`example`: 46 genes, one cluster, Terpene) and SSB000683.1 (`typical`: 58
// genes, no detected cluster). The datasets were served by this branch's server with the blocks of the back-end lane (the gene-model support, the GO terms and the family names). The numbers asserted
// are the ones the approved pages `f2`, `f3` and `f4` print, so a page that disagrees with the mock-up fails here; the second block reads a result with none of the new blocks (an older result) and
// a result with no BGC Annotate summary, which must draw what they have and nothing they do not. Mutants of the readers are caught in the last block.
import { describe, it, after } from 'node:test';
import assert from 'node:assert';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

import * as dash from '../utils/starshipDashboard.ts';
import * as genes from '../utils/dashboardGenes.ts';
import * as support from '../utils/supportFigure.ts';
import { elementRows } from '../utils/starshipElement.ts';
import { FLAG_NAMES, PRODUCT_RUNG_LABELS, ANNOTATION_ROLES } from '../utils/annotationRecord.ts';
import { ANNOTATION_ROLE_COLORS } from '../utils/colorScales.ts';
import { CURATION_WORDS } from '../utils/genePrediction.ts';

const here = path.dirname(fileURLToPath(import.meta.url));
const FILE = JSON.parse(fs.readFileSync(path.join(here, 'starshipDashboard.records.json'), 'utf-8'));
const clone = (value) => JSON.parse(JSON.stringify(value));
const EXAMPLE = FILE.records.example;
const TYPICAL = FILE.records.typical;
const viewOf = (record) => dash.starshipDashboardView(record, elementRows(record.starship_summary_tsv)[0]?.record ?? null);
const EX = viewOf(EXAMPLE);
const TY = viewOf(TYPICAL);
const names = (tally) => tally.map(([key, n]) => [key, n]);

describe('the dataset is the Starship the approved pages draw (T801)', () => {
  it('the genes of SSB002279.1 are the 46 of the page, 19 in its cluster and 27 outside it, and those of SSB000683.1 the 58 it has', () => {
    const a = genes.readDashboardGenes(EXAMPLE);
    const b = genes.readDashboardGenes(TYPICAL);
    assert.strictEqual(a.state, 'genes');
    assert.strictEqual(a.genes.length, 46);
    assert.strictEqual(a.genes.filter((g) => g.clusterIds.length > 0).length, 19);
    assert.deepStrictEqual([...new Set(a.genes.flatMap((g) => g.clusterIds))], ['BGC_001_SSB002279.1']);
    assert.strictEqual(b.genes.length, 58);
    assert.strictEqual(b.genes.filter((g) => g.clusterIds.length > 0).length, 0, 'the whole-sequence BGC is a unit of analysis, never a cluster');
    assert.ok(a.genes.every((g, i, all) => i === 0 || all[i - 1].start <= g.start), 'in coordinate order');
    assert.ok(a.genes.every((g) => g.summarised));
  });

  it('the heading figures of Gene Annotation: 46, 11, 8, 18, 2 and 5 regulation genes (f2); 58, 11, 5, 19, 0 and 4 (f3); no transporter figure for a result with none', () => {
    assert.deepStrictEqual(EX.geneAnnotation.figures, { genes: 46, withRole: 11, atE1OrE2: 8, named: 18, withEc: 2, transporters: null, regulation: 5 });
    assert.deepStrictEqual(TY.geneAnnotation.figures, { genes: 58, withRole: 11, atE1OrE2: 5, named: 19, withEc: 0, transporters: null, regulation: 4 });
  });

  it('the roles, the levels and the classes are the page\'s, the commonest first', () => {
    const g = EX.geneAnnotation.genes;
    assert.deepStrictEqual(names(genes.roleTally(g)), [['unknown_conserved', 27], ['unknown', 8], ['regulation', 5], ['starship_machinery', 3], ['tailoring', 2], ['scaffold_biosynthesis', 1]]);
    assert.deepStrictEqual(genes.levelByRole(g).map((row) => [row.role, row.levels]), [
      ['unknown_conserved', { E1: 2, E3: 25 }],
      ['unknown', { E5: 8 }],
      ['regulation', { E1: 1, E3: 4 }],
      ['starship_machinery', { E2: 2, E3: 1 }],
      ['tailoring', { E1: 2 }],
      ['scaffold_biosynthesis', { E1: 1 }],
    ]);
    const classes = genes.proteinClasses(g);
    assert.strictEqual(classes.rows.length, 7);
    assert.strictEqual(classes.of, 7);
    assert.deepStrictEqual(classes.rows.map((r) => [r.classId, r.genes]).slice(0, 2), [['transcription_factor', 5], ['starship_family_component', 2]]);
    assert.strictEqual(classes.rows[0].role, 'regulation', 'the bar takes the colour of the role the class gives');
    assert.deepStrictEqual(genes.proteinClasses(TY.geneAnnotation.genes).rows.length, 4);
  });

  it('the class of a starfish YR call is a captain on a Starship (T634), not a candidate captain', () => {
    const captain = EX.geneAnnotation.genes.find((x) => x.proteinClass === 'starship_captain');
    assert.ok(captain, 'the captain gene');
    assert.match(captain.classWord, /^Starship captain|captain/i);
    assert.doesNotMatch(captain.classWord, /candidate/i);
  });

  it('where a product name comes from, in the order of the naming rules, with no placeholder spelled', () => {
    const rows = genes.namingTally(EX.geneAnnotation.genes).map((r) => [r.words, r.genes]);
    assert.deepStrictEqual(rows, [['Starship component', 3], ['Enzyme name (EC)', 1], ['Syntenic curated name', 4], ['Family name', 4], ['KEGG ortholog', 1], ['InterPro entry', 5], ['No name found', 28]]);
    assert.ok(!JSON.stringify(rows).includes('hypothetical'));
  });

  it('the review flags and the localization of the page', () => {
    assert.deepStrictEqual(genes.flagTally(EX.geneAnnotation.genes).map(([f, n]) => [genes.reviewFlagWords(f), n]), [['Weak support for cluster membership', 17], ['E1 enzyme without an integrity check', 4], ['Membrane topology unchecked', 2], ['Housekeeping candidate', 1]]);
    assert.deepStrictEqual(names(genes.localizationTally(EX.geneAnnotation.genes)), [['Cytoplasm', 19], ['Nucleus', 17], ['Lysosome/Vacuole', 3], ['Mitochondrion', 3], ['Cell membrane', 2], ['Endoplasmic reticulum', 1], ['Extracellular', 1]]);
    assert.deepStrictEqual(names(genes.localizationTally(TY.geneAnnotation.genes)), [['Cytoplasm', 24], ['Nucleus', 22], ['Extracellular', 8], ['Cell membrane', 3], ['Mitochondrion', 1]]);
  });

  it('the heading figures of Gene Prediction: 46 genes kept, 54 %, 35, 8 weak, 2 of 3 (f2); 58, 61 %, 34, 12, 5 of 7 (f3)', () => {
    const f = EX.genePrediction.figures;
    assert.deepStrictEqual([f.genesKept, Math.round(f.underGene * 100), f.withAlignment, f.weak, f.machinery], [46, 54, 35, 8, '2 of 3']);
    const t = TY.genePrediction.figures;
    assert.deepStrictEqual([t.genesKept, Math.round(t.underGene * 100), t.withAlignment, t.weak, t.machinery], [58, 61, 34, 12, '5 of 7']);
  });

  it('the support of the kept gene models: 8 weak, 36 not weak, 2 not assessed (f2); 12, 42 and 4 (f3); the grid of the approved page, cell for cell', () => {
    const s = EX.genePrediction.support;
    assert.deepStrictEqual([s.weak, s.notWeak, s.notAssessed, s.total], [8, 36, 2, 46]);
    assert.deepStrictEqual([TY.genePrediction.support.weak, TY.genePrediction.support.notWeak, TY.genePrediction.support.notAssessed], [12, 42, 4]);
    // rows are the number of predictors agreeing from 5 to 0 and columns none, 1 or more, not recorded; each cell is [genes, weak]
    const grid = Object.fromEntries(s.grid.rows.map((row) => [row.predictorsAgreeing, row.cells.map((c) => [c.genes, c.weak])]));
    assert.deepStrictEqual(s.grid.columns, ['none', 'some', 'not_recorded']);
    assert.deepStrictEqual(grid, { 5: [[0, 0], [9, 0], [0, 0]], 4: [[0, 0], [4, 0], [1, 0]], 3: [[0, 0], [4, 0], [1, 0]], 2: [[1, 0], [5, 0], [0, 0]], 1: [[8, 8], [11, 0], [0, 0]], 0: [[0, 0], [2, 0], [0, 0]] });
    assert.strictEqual(s.genes[0].verdict, 'weak', 'the weakest first');
  });

  it('the tools: the five predictors, the evidence (MetaEuk 68, miniprot 79 with the 35 genes it supports, starfish 3, Pfam 31), the combination and the final gene set of 46 (T815)', () => {
    const bars = EX.genePrediction.bars;
    assert.deepStrictEqual(
      bars.groups.map((g) => g.label),
      ['geneML', 'Tiberius', 'Vipsania', 'Helixer', 'ANNEVO', 'MetaEuk', 'miniprot', 'starfish', 'Pfam', 'TSEBRA', 'Rescue', 'Projection', 'Family domains', 'Kept genes'],
    );
    assert.deepStrictEqual(bars.groups.map((g) => g.section), [
      'predictors', 'predictors', 'predictors', 'predictors', 'predictors', 'evidence', 'evidence', 'evidence', 'evidence', 'combination', 'combination', 'combination', 'combination', 'final',
    ]);
    assert.deepStrictEqual(bars.groups.filter((g) => g.sectionFirst).map((g) => g.label), ['geneML', 'MetaEuk', 'TSEBRA', 'Kept genes']);
    const of = (label) => bars.groups.find((g) => g.label === label).bars.map((b) => [b.kind, b.value]);
    assert.deepStrictEqual(of('geneML'), [['proposed', 41], ['kept', 35]]);
    assert.deepStrictEqual(of('MetaEuk'), [['evidence', 68]]);
    assert.deepStrictEqual(of('miniprot'), [['evidence', 79], ['supported', 35]]);
    assert.deepStrictEqual(of('starfish'), [['evidence', 3]]);
    assert.deepStrictEqual(of('Pfam'), [['evidence', 31]]);
    assert.deepStrictEqual(of('TSEBRA'), [['proposed', 41], ['kept', 29]]);
    assert.deepStrictEqual(of('Rescue'), [['kept', 13]]);
    assert.deepStrictEqual(of('Projection'), [['proposed', 2], ['kept', 2]]);
    assert.deepStrictEqual(of('Family domains'), [['kept', 2]]);
    assert.deepStrictEqual(of('Kept genes'), [['final', 46]]);
    assert.strictEqual(
      bars.groups.at(-1).bars[0].title,
      "Final gene set: 46 kept genes: 29 from TSEBRA's consensus, 13 from the rescue, 2 from the related-species projection, 2 from the family-domain choice",
    );
    assert.strictEqual(bars.top, 79);
    assert.deepStrictEqual(bars.kinds, ['proposed', 'kept', 'supported', 'evidence', 'final']);
    // the host-genome models of SSB000683.1 answered: lifted 33, kept 10, of which a host model supports 9; they come right after the consensus, as the strategy runs them
    const typical = TY.genePrediction.bars;
    assert.deepStrictEqual(typical.groups.filter((g) => g.section === 'combination').map((g) => g.label), ['TSEBRA', 'Host models', 'Rescue', 'Projection', 'Family domains']);
    const host = typical.groups.find((g) => g.tool === 'host_models');
    assert.deepStrictEqual(host.bars.map((b) => [b.kind, b.value]), [['proposed', 33], ['kept', 10], ['supported', 9]]);
    assert.strictEqual(EX.genePrediction.bars.groups.find((g) => g.tool === 'host_models'), undefined, 'a tool that failed has no bar');
    // every kept gene is decided by one stage: the kept bars of the combination add up to the final gene set
    for (const view of [bars, typical]) {
      const kept = view.groups.filter((g) => g.section === 'combination').flatMap((g) => g.bars.filter((b) => b.kind === 'kept').map((b) => b.value));
      assert.strictEqual(kept.reduce((a, b) => a + b, 0), view.groups.at(-1).bars[0].value);
    }
    assert.strictEqual(typical.groups.at(-1).bars[0].value, 58);
  });

  it('starfish\'s six families by state: the captain and the NLR intact, the Myb disrupted (f2); five of seven intact (f3)', () => {
    const m = EX.genePrediction.machinery;
    assert.deepStrictEqual([m.intact, m.total], [2, 3]);
    assert.deepStrictEqual(m.states.map((s) => s.state), ['intact', 'disrupted']);
    assert.deepStrictEqual(m.rows.map((r) => [r.family, r.loci]).filter(([, n]) => n > 0), [['tyr', 1], ['myb', 1], ['nlr', 1]]);
    assert.strictEqual(m.rows.length, 6, 'a family with no locus is a row that says so');
    assert.deepStrictEqual([TY.genePrediction.machinery.intact, TY.genePrediction.machinery.total], [5, 7]);
  });

  it('the support figure has the rows of the approved page: the verdict, the predictors, one row for each predictor, the alignments, the curation and the three flags some gene carries', () => {
    const s = EX.genePrediction.support;
    const model = support.supportModel(s, false);
    assert.deepStrictEqual(
      model.rows.map((r) => r.kind),
      ['verdict', 'steps', 'dots', 'dots', 'dots', 'dots', 'dots', 'gap', 'alignments', 'marks', 'gap', 'marks', 'marks', 'marks'],
    );
    assert.deepStrictEqual(model.rows.filter((r) => r.kind === 'marks').map((r) => r.name), ['Curation', 'Only predictor with a model here', 'Possibly truncated at a lesion', 'Lesion in one of its introns']);
    assert.deepStrictEqual(model.rows[0].cells.filter((c) => c === 'weak').length, 8);
    assert.strictEqual(model.rows[0].cells.filter((c) => c === 'na').length, 2);
    assert.deepStrictEqual(model.shades, [1, 2, 3]);
    assert.strictEqual(model.anyNotRecorded, true);
    assert.ok(model.curations.every((k) => k in CURATION_WORDS), 'every curation drawn has the app\'s words');
    // the host-genome row appears only when the run used host models (the SSB000683.1 run did)
    assert.ok(support.supportModel(TY.genePrediction.support, true).rows.some((r) => r.name === 'Host-genome model'));
    assert.ok(!model.rows.some((r) => r.name === 'Host-genome model'));
  });

  it('GO terms by slim: 19 of 46 genes carry a term, three aspects, none of the 35 terms tested over-represented (f2); 13 of 58, not split (f3)', () => {
    const go = EX.geneAnnotation.go;
    assert.deepStrictEqual(go.blocks.map((b) => [b.namespace, b.rows.length, b.of]), [['biological_process', 6, 12], ['molecular_function', 6, 9], ['cellular_component', 6, null]]);
    assert.strictEqual(go.split, true);
    assert.match(go.unit, /^genes by term of the yeast GO slim \(SGD\); 19 of 46 genes carry a term \(eggNOG-mapper, InterProScan\); against the rest of the element, none of the 35 terms tested is over-represented in the cluster \(Fisher's exact test, adjusted p below 0\.05\)$/);
    assert.deepStrictEqual(go.blocks[0].rows[0], { id: 'GO:0006629', name: 'lipid metabolic process', cluster: 3, rest: 0 });
    assert.deepStrictEqual(go.blocks[1].rows.slice(0, 2).map((r) => [r.id, r.cluster, r.rest]), [['GO:0043167', 2, 4], ['GO:0003677', 2, 3]]);
    const typical = TY.geneAnnotation.go;
    assert.strictEqual(typical.split, false);
    assert.match(typical.unit, /^genes by term of the yeast GO slim \(SGD\); 13 of 58 genes carry a term/);
    assert.ok(typical.blocks.every((b) => b.rows.every((r) => r.cluster === 0)));
  });

  it('annotator coverage: the annotator that reached the most proteins first, as a share of the proteins it searched', () => {
    const rows = EX.geneAnnotation.coverage;
    assert.deepStrictEqual(rows.slice(0, 2).map((r) => [r.annotator, Math.round(r.share * 100)]), [['context_ingest', 100], ['localization', 100]]);
    assert.deepStrictEqual(rows.slice(2, 6).map((r) => [r.annotator, Math.round(r.share * 100)]), [['eggnog_mapper', 80], ['ec_predictor_hitec', 80], ['interproscan_ingest', 70], ['kofamscan', 63]]);
    assert.ok(rows.every((r, i, all) => i === 0 || all[i - 1].withRows >= r.withRows));
  });

  it('BGC Prediction: the cluster of SSB002279.1 with the spans each detector called; no cluster for SSB000683.1, said in one line with the detectors that ran', () => {
    const [cluster] = EX.bgcPrediction.clusters;
    assert.deepStrictEqual([cluster.shortId, cluster.classWord, cluster.tier, cluster.genes, cluster.coreGenes], ['BGC_001', 'Terpene', 'Medium', 19, 6]);
    assert.deepStrictEqual(cluster.spans.map((s) => s.label), ['Cluster', 'Core extent', 'antiSMASH', 'f-BGM', 'FunBGCeX']);
    assert.deepStrictEqual(cluster.spans.slice(0, 2).map((s) => [s.note]), [['32.1 kb'], ['6 genes']]);
    assert.deepStrictEqual(cluster.captains, ['prometheusFam, 15,431 bp']);
    assert.ok(cluster.low < cluster.spans[0].start && cluster.high > cluster.spans[0].end);
    assert.strictEqual(EX.bgcPrediction.noneRecorded, false);
    assert.strictEqual(TY.bgcPrediction.clusters.length, 0);
    assert.strictEqual(TY.bgcPrediction.noneRecorded, true);
    assert.strictEqual(TY.bgcPrediction.noneLine, 'No detector called a cluster on this element. Detectors that ran: antiSMASH, FunBGCeX, f-BGM, ICSBGC.');
  });

  it('the head: the id, what Starbase says, the host organism, the taxon and lineage, the day of the run, and the step that is degraded (f2); no alert for SSB000683.1 (f3)', () => {
    const head = EX.head;
    assert.strictEqual(head.id, 'SSB002279.1');
    assert.deepStrictEqual(head.starbase, [{ label: 'Family', value: 'Prometheus' }, { label: 'Navis', value: 'navis06' }, { label: 'Haplotype', value: 'var41' }]);
    assert.deepStrictEqual([head.organism, head.strain, head.taxon, head.lineage.short, head.runDay], ['Aspergillus fumigatus', 'CEA10-lr', 'taxon:746128', 'Eurotiales › Aspergillaceae › Aspergillus', '6 Nov 2026']);
    assert.deepStrictEqual(head.alerts, [{ step: 'gene-prediction', title: 'Gene Prediction', level: 'degraded', levelWord: 'Degraded', tools: ['Host-genome models (NCBI): Failed'] }]);
    assert.deepStrictEqual(TY.head.alerts, []);
    assert.deepStrictEqual(TY.head.starbase.map((f) => f.value), ['Enterprise', 'navis09', 'var07']);
  });

  it('the element record: the fields the final output holds, StarshipID first, none where the file says "not recorded"', () => {
    assert.deepStrictEqual(EX.elementRecord.map((r) => r.label), ['StarshipID', 'Host assembly', 'Curation status', 'Evidence', 'Source dataset', 'Starbase release']);
    assert.deepStrictEqual(TY.elementRecord.map((r) => r.label), ['StarshipID', 'Direct repeats (DR)', 'Terminal inverted repeats (TIR)', 'Host assembly', 'Curation status', 'Evidence', 'Source dataset', 'Starbase release']);
    assert.strictEqual(TY.elementRecord[0].value, '47-10_s00012');
    assert.strictEqual(TY.elementRecord[0].mono, true);
    assert.strictEqual(dash.starshipDashboardView(EXAMPLE, null).elementRecord.length, 0, 'no record while the summary is not read');
  });

  it('the map: its length, its facts and the roles of its genes in the legend', () => {
    assert.strictEqual(EX.map.length, 93_334);
    assert.deepStrictEqual(EX.map.facts, ['46 genes', '1 captain', '3 Starship components', '1 cluster detected']);
    assert.deepStrictEqual(TY.map.facts, ['58 genes', '2 captains', '7 Starship components', 'No cluster detected']);
    assert.deepStrictEqual(EX.map.legend.map((l) => [l.words, l.genes]), [['Unknown, conserved', 27], ['Unknown', 8], ['Regulation', 5], ['Starship machinery (starfish family)', 3], ['Tailoring', 2], ['Scaffold biosynthesis', 1]]);
    assert.strictEqual(EX.map.map.rows[0].brackets.length, 1);
    assert.strictEqual(TY.map.map.rows[0].brackets.length, 0);
    assert.strictEqual(EX.map.map.rows[0].flags.length, 3);
  });
});

describe('a result written before the new blocks, and a result with no gene summary, draw what they have (T801)', () => {
  const without = (record, ...paths) => {
    const copy = clone(record);
    for (const p of paths) {
      const keys = p.split('.');
      let node = copy;
      for (const key of keys.slice(0, -1)) node = node?.[key];
      if (node) delete node[keys.at(-1)];
    }
    return copy;
  };

  it('with no gene-support list, no evidence-model counts, no GO block and no family names: the page draws the rest and the support figure is not drawn', () => {
    const old = clone(EXAMPLE);
    delete old.metadata.gene_prediction.gene_support;
    delete old.metadata.gene_prediction.genes_by_stage;
    for (const run of old.metadata.gene_prediction.predictors) {
      delete run.evidence_models;
      delete run.evidence_loci;
    }
    delete old.metadata.reconciliation.go_terms;
    delete old.metadata.reconciliation.family_names;
    const view = dash.starshipDashboardView(old, null);
    assert.strictEqual(view.genePrediction.support.state, 'not_recorded');
    assert.strictEqual(view.genePrediction.figures.weak, null, 'null is never zero');
    assert.strictEqual(view.genePrediction.figures.withAlignment, 35, 'miniprot\'s own count of the genes it supports stands in');
    assert.strictEqual(view.genePrediction.figures.underGene !== null, true, 'the genes of the dataset give the share under a gene');
    // a summary written before T790 and T815: MetaEuk, starfish and the Pfam scan have no count, the rescue and the family-domain choice no stage; the consensus and the projection
    // keep their own genes_kept and the final gene set is the gene count
    assert.deepStrictEqual(view.genePrediction.bars.groups.map((g) => g.label).slice(5), ['miniprot', 'TSEBRA', 'Projection', 'Kept genes'], 'no bar for a count not recorded');
    assert.deepStrictEqual(view.genePrediction.bars.groups.find((g) => g.label === 'miniprot').bars.map((b) => b.kind), ['supported']);
    assert.deepStrictEqual(view.genePrediction.bars.groups.find((g) => g.label === 'TSEBRA').bars.map((b) => [b.kind, b.value]), [['proposed', 41], ['kept', 29]]);
    assert.strictEqual(view.genePrediction.bars.groups.at(-1).bars[0].title, 'Final gene set: 46 kept genes');
    assert.strictEqual(view.geneAnnotation.go, null);
    assert.strictEqual(view.geneAnnotation.figures.genes, 46);
    assert.strictEqual(view.map.facts[0], '46 genes');
  });

  it('with no Gene Prediction record there is no Gene Prediction section and no map: the dataset cannot place the genes on the element', () => {
    const view = dash.starshipDashboardView(without(EXAMPLE, 'metadata.gene_prediction'), null);
    assert.strictEqual(view.genePrediction, null);
    assert.strictEqual(view.map, null);
    assert.strictEqual(view.geneAnnotation.figures.genes, 46);
  });

  it('with no BGC Annotate summary on any gene there is no Gene Annotation section, and the map draws its genes as outlines with no role', () => {
    const bare = clone(EXAMPLE);
    for (const bgc of bare.bgcs) {
      delete bgc.annotation;
      for (const gene of bgc.genes) delete gene.annotation;
    }
    for (const gene of bare.genes_outside_bgcs) delete gene.annotation;
    const view = dash.starshipDashboardView(bare, null);
    assert.strictEqual(view.geneAnnotation, null);
    assert.strictEqual(view.map.legend.length, 0);
    assert.ok(view.map.map.rows[0].genes.every((g) => g.outline && g.role === null));
  });

  it('a dataset that records no genes outside the BGCs gives no genes, and no map and no Gene Annotation are drawn from the genes of the BGCs alone', () => {
    const view = dash.starshipDashboardView(without(EXAMPLE, 'genes_outside_bgcs'), null);
    assert.strictEqual(view.map, null);
    assert.strictEqual(view.geneAnnotation, null);
    assert.strictEqual(genes.readDashboardGenes(without(EXAMPLE, 'genes_outside_bgcs')).state, 'not_recorded');
  });

  it('a genome is no Starship: its dataset is not read as one', () => {
    const genome = without(EXAMPLE, 'metadata.input_from_step');
    assert.strictEqual(genes.readDashboardGenes(genome).state, 'not_recorded');
  });

  it('a step that failed is one line, and a step that completed says nothing', () => {
    const failed = clone(TYPICAL);
    failed.metadata.step_status.bgc_mining = { ...failed.metadata.step_status.bgc_mining, level: 'failed', tools: [{ tool: 'antismash', label: 'antiSMASH', state: 'failed', required: true, supporting: false, eligible: null, answered: null, missing: null, reasons: [{ reason: 'no output', http_status: null, count: 1 }], note: null, caveat: null, rest: null }] };
    const alerts = dash.stepAlerts(failed);
    assert.deepStrictEqual(alerts.map((a) => [a.title, a.levelWord, a.tools]), [['BGC Mining', 'Failed', ['antiSMASH: Failed']]]);
  });
});

describe('the words and the small functions (T801)', () => {
  it('every naming rung, every flag and every role the app knows has its words and its colour here', () => {
    assert.deepStrictEqual(Object.keys(genes.NAMING_WORDS), ['input_annotation', ...Object.keys(PRODUCT_RUNG_LABELS), 'none']);
    assert.deepStrictEqual(Object.keys(genes.REVIEW_FLAG_WORDS), [...FLAG_NAMES]);
    for (const role of ANNOTATION_ROLES) {
      assert.ok(ANNOTATION_ROLE_COLORS[role], `${role} has a colour`);
      assert.ok(genes.roleWords(role) !== role.replace(/_/g, ' ') || role === 'tailoring' || role === 'transport' || role === 'regulation' || role === 'unknown', `${role} has words`);
    }
    assert.strictEqual(genes.roleWords('a_role_of_a_later_vocabulary'), 'a_role_of_a_later_vocabulary', 'a role this build does not know is printed as recorded');
    assert.strictEqual(genes.reviewFlagWords('a_flag_of_a_later_vocabulary'), 'a flag of a later vocabulary');
    assert.strictEqual(genes.namingWords('funsuite:N9_later_rung'), 'N9_later_rung');
  });

  it('a base under two genes is counted once, and no genes or no length is no share', () => {
    assert.strictEqual(dash.codingShare([{ start: 1, end: 100 }, { start: 50, end: 150 }], 300), 0.5);
    assert.strictEqual(dash.codingShare([], 300), null);
    assert.strictEqual(dash.codingShare([{ start: 1, end: 10 }], 0), null);
  });

  it('the day of a run is read from the text and never converted', () => {
    assert.strictEqual(dash.dayWords('2026-11-06T23:59:59+00:00'), '6 Nov 2026');
    assert.strictEqual(dash.dayWords('2026-01-01'), '1 Jan 2026');
    assert.strictEqual(dash.dayWords('2026-13-01'), null);
    assert.strictEqual(dash.dayWords('yesterday'), null);
    assert.strictEqual(dash.dayWords(null), null);
  });

  it('a cluster is named within its sample by its counter and its part letter', () => {
    assert.strictEqual(dash.shortClusterId('BGC_003_Redu_c0002'), 'BGC_003');
    assert.strictEqual(dash.shortClusterId('BGC_050a_NC_007201.1'), 'BGC_050a');
    assert.strictEqual(dash.shortClusterId('something else'), 'something else');
  });

  it('an alignment count has its shade: none is none, 1 to 9, 10 to 99, 100 or more', () => {
    assert.deepStrictEqual([0, 1, 9, 10, 99, 100, 5000].map(support.alignmentStep), [null, 1, 1, 2, 2, 3, 3]);
  });

  it('a gene\'s tooltip says who proposed it, its alignments, its curation and its verdict', () => {
    const weak = EX.genePrediction.support.genes[0];
    const labels = new Map(EX.genePrediction.support.predictors.map((p) => [p.tool, p.label]));
    const text = support.geneSupportWords(weak, labels, CURATION_WORDS);
    assert.match(text, /^SSB002279\.1_g\d+, [\d,]+ to [\d,]+ bp: proposed by .+; \d+ intact protein alignments?.*; weak gene model$/);
  });
});

describe('the battery can fail: mutated copies of the readers disagree with the approved numbers (T801)', () => {
  const utils = path.join(here, '..', 'utils');
  const root = fs.mkdtempSync(path.join(os.tmpdir(), 'funsuite-starship-dashboard-'));
  after(() => fs.rmSync(root, { recursive: true, force: true }));
  let counter = 0;
  // the mutated copy of one module imports the real ones by their absolute address, so only the file under test differs
  const load = async (name, from, to) => {
    const original = fs.readFileSync(path.join(utils, name), 'utf-8');
    assert.ok(original.includes(from), `mutation anchor missing in ${name}: ${from}`);
    const dir = path.join(root, String((counter += 1)));
    fs.mkdirSync(dir);
    const text = original.replace(from, to).replace(/from '\.\/([A-Za-z]+\.ts)'/g, (_, file) => `from '${pathToFileURL(path.join(utils, file)).href}'`);
    fs.writeFileSync(path.join(dir, name), text);
    return import(pathToFileURL(path.join(dir, name)).href);
  };

  it('a count of the genes with a role that includes the unknown ones is caught', async () => {
    const mod = await load('dashboardGenes.ts', "gene.role !== null && !NO_ASSIGNED_ROLE.has(gene.role)", 'gene.role !== null');
    assert.notStrictEqual(mod.geneAnnotationFigures(EX.geneAnnotation.genes).withRole, 11);
  });
  it('a gene named by the placeholder source is caught: "named" is a source that is not none', async () => {
    const mod = await load('dashboardGenes.ts', "gene.productSource !== null && gene.productSource !== 'none'", 'gene.productSource !== null');
    assert.notStrictEqual(mod.geneAnnotationFigures(EX.geneAnnotation.genes).named, 18);
  });
  it('a share under a gene that counts a base twice is caught', async () => {
    const mod = await load('dashboardTallies.ts', 'covered += Math.max(0, end - Math.max(start - 1, reach));', 'covered += end - start + 1;');
    const spans = EX.geneAnnotation.genes.map((g) => ({ start: g.start, end: g.end }));
    assert.notStrictEqual(mod.basesCoveredOnce(spans), (await import('../utils/dashboardTallies.ts')).basesCoveredOnce(spans));
  });
  it('a tally that counts a gene with no value is caught', async () => {
    const mod = await load('dashboardTallies.ts', 'if (!isValue(value)) continue;', '');
    assert.notDeepStrictEqual(mod.tally([null, 'a', 'a']), [['a', 2]]);
  });
  it('a machinery view that counts every state as intact is caught', async () => {
    const mod = await load('starshipDashboard.ts', "components.filter((c) => c.state === 'intact').length", 'components.length');
    assert.notStrictEqual(mod.machineryView(EXAMPLE).intact, 2);
  });
  it('a support row that draws a count the report does not record as zero is caught', async () => {
    const mod = await load('supportFigure.ts', "gene.alignmentsIntact === null ? 'na' : alignmentStep(gene.alignmentsIntact)", 'alignmentStep(gene.alignmentsIntact ?? 0)');
    const row = mod.supportModel(EX.genePrediction.support, false).rows.find((r) => r.kind === 'alignments');
    assert.ok(!row.cells.includes('na'), 'the mutant hides the not-recorded cells');
    assert.ok(support.supportModel(EX.genePrediction.support, false).rows.find((r) => r.kind === 'alignments').cells.includes('na'));
  });
});
