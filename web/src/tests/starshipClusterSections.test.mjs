// T802: sections 4 to 7 of the Starship dashboard as DATA (`utils/bgcAnnotationDashboard.ts`, `chemicalStructuresDashboard.ts`, `chemicalClassificationDashboard.ts`, `bioactivitiesDashboard.ts`), over the REAL
// served datasets of SSB002279.1 (46 genes, one Terpene cluster with an S1 curated match) and SSB000683.1 (no detected cluster), cut down by `tests/fixtures/web/starship_dashboard/make_cluster_records.py`.
// The numbers are those of the approved page f2 (and f3); where the mock-up's own snapshot of the same records holds the tally (`docs/redesign/mockups/data/viz_starship_example.json`) the view is compared with it,
// so a count is checked against a second counting made in Python. The virulence axis and the self-resistance track are recorded by no Starship result that exists today: those panels are tested on the
// example with blocks DERIVED in the test (the shapes are the genome's). Older results (no CAZy families, no family names) must draw what they have.
import { describe, it } from 'node:test';
import assert from 'node:assert';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

import { readDashboardGenes } from '../utils/dashboardGenes.ts';
import { bgcAnnotationView, domainShortName, domainTone, elementPanels } from '../utils/bgcAnnotationDashboard.ts';
import { bioactivitiesView, callKind, admetLabel } from '../utils/bioactivitiesDashboard.ts';
import { chemicalClassificationView } from '../utils/chemicalClassificationDashboard.ts';
import { chemicalStructuresView } from '../utils/chemicalStructuresDashboard.ts';
import { predictedStructure } from '../utils/predictedStructure.ts';
import { detectedClusters, shortClusterId, starshipDashboardView } from '../utils/starshipDashboard.ts';

const here = path.dirname(fileURLToPath(import.meta.url));
const FILE = JSON.parse(fs.readFileSync(path.join(here, 'starshipDashboardClusters.records.json'), 'utf-8'));
const MOCK = JSON.parse(fs.readFileSync(path.join(here, '..', '..', '..', 'docs', 'redesign', 'mockups', 'data', 'viz_starship_example.json'), 'utf-8'));
const EXAMPLE = FILE.records.example;
const TYPICAL = FILE.records.typical;
const clone = (value) => JSON.parse(JSON.stringify(value));
const tallied = (values) => Object.fromEntries([...values.reduce((m, v) => m.set(v, (m.get(v) ?? 0) + 1), new Map())].sort());

const clustersOf = (record) => detectedClusters(record).map((bgc) => ({ bgc, shortId: shortClusterId(bgc.consolidated_id), classWord: bgc.consensus_class ?? 'Other' }));
const genesOf = (record) => readDashboardGenes(record).genes;
const view4 = (record) => bgcAnnotationView({ metadata: record.metadata, clusters: clustersOf(record), genes: genesOf(record) });
const panelOf = (view, kind) => view.panels.find((p) => p.kind === kind);
const geneAnnotation = (record, locusTag) => {
  const all = [...record.bgcs.flatMap((b) => b.genes), ...(record.genes_outside_bgcs ?? [])];
  return all.find((g) => g.locus_tag === locusTag).annotation;
};

describe('section 4 of SSB002279.1 has the eight panels of the approved page f2, with its numbers (T802)', () => {
  const view = view4(EXAMPLE);

  it('the heading figures are one curated match and its label S1', () => {
    assert.deepStrictEqual(view.figures, { curated: 1, label: 'S1' });
  });

  it('the panels are the page\'s, in its order', () => {
    assert.deepStrictEqual(view.panels.map((p) => p.title), [
      'Roles: the cluster against the rest of the element',
      'Core enzymes',
      'Integrity check',
      'Precursor and tailoring enzymes',
      'CAZymes',
      'P450',
      'Regulator families',
      'Curated reference match: BGC_001',
    ]);
    assert.deepStrictEqual(view.panels.map((p) => p.span), [4, 4, 4, 4, 4, 4, 4, 8]);
    assert.deepStrictEqual(view.panels.map((p) => p.rule), ['BA-11', null, 'BA-9', 'BA-11', 'BA-22', 'BA-27', 'BA-14', 'BA-31']);
  });

  it('the roles of the cluster and of the rest of the element equal the tallies of the mock-up\'s snapshot of the same genes', () => {
    const roles = panelOf(view, 'roles');
    const cluster = MOCK.clusters[0].id;
    assert.deepStrictEqual(roles.rows[0].roles, tallied(MOCK.genes.filter((g) => g.cluster === cluster).map((g) => g.role)));
    assert.deepStrictEqual(roles.rows[1].roles, tallied(MOCK.genes.filter((g) => g.cluster !== cluster).map((g) => g.role)));
    assert.deepStrictEqual(roles.rows.map((r) => r.label), ['Cluster genes (19)', 'Other genes (27)']);
    assert.strictEqual(roles.scale, 27);
    assert.ok(Math.abs(roles.unknownFraction - MOCK.clusters[0].annotation.unknown_fraction) < 1e-9, 'the cluster summary\'s own fraction of genes of unknown role, 68 %');
  });

  it('the core enzyme is one terpene synthase and no active-site check or domain architecture is drawn for it', () => {
    assert.deepStrictEqual(panelOf(view, 'cores').rows.map((r) => [r.key, r.count]), [['TERPENE_SYNTHASE', 1]]);
    assert.strictEqual(panelOf(view, 'checks'), undefined, 'the only check is "not assessed"');
    assert.strictEqual(panelOf(view, 'domains'), undefined, 'a terpene synthase records no domain architecture');
  });

  it('the integrity check of the 46 genes, a result written before the kinds, is one donut equal to the snapshot: 2 competent, 8 not applicable, 36 not assessed', () => {
    const integrity = panelOf(view, 'integrity');
    assert.deepStrictEqual(Object.fromEntries(integrity.rows.map((r) => [r.key, r.count])), tallied(MOCK.genes.map((g) => g.integrity)));
    assert.deepStrictEqual(integrity.rows.map((r) => r.key), ['competent', 'not_applicable', 'not_assessed'], 'in the order of the five states');
    assert.strictEqual(integrity.total, 46);
  });

  it('the two tailoring enzymes are a cytochrome P450 and a glycosyltransferase, both of the cluster', () => {
    const enzymes = panelOf(view, 'enzymes');
    assert.deepStrictEqual(enzymes.rows.map((r) => [r.name, r.parts]), [['Cytochrome P450', { cluster: 1 }], ['Glycosyltransferase', { cluster: 1 }]]);
    assert.strictEqual(enzymes.unit, '2 genes of the two roles, by enzyme class');
    assert.deepStrictEqual(Object.keys(enzymes.tones), ['cluster', 'rest']);
  });

  it('the CAZyme is a glycosyltransferase with no family in its summary; the P450 is PTHR24287, named by the run', () => {
    const cazy = panelOf(view, 'cazy');
    assert.deepStrictEqual(cazy.rows.map((r) => [r.id, r.name, r.sub, r.parts]), [['GT', 'Glycosyltransferases', '1 gene with no family in the gene summary', { cluster: 1 }]]);
    const p450 = panelOf(view, 'p450');
    assert.deepStrictEqual(p450.rows.map((r) => [r.id, r.name, r.sub]), [['PTHR24287', 'P450, PUTATIVE (EUROFUNG)-RELATED', '1 subfamily']]);
    assert.strictEqual(p450.unit, '1 cytochrome P450 by PANTHER family (PANTHER 19.0): a grouping, not a CYP name');
  });

  it('the regulator families are the cluster\'s four, the bar of each counting the cluster and the rest of the element, with the deleted accession said', () => {
    const regulators = panelOf(view, 'regulators');
    assert.deepStrictEqual(regulators.rows.map((r) => [r.id, r.name, r.parts, r.note]), [
      ['IPR002100', 'Transcription factor, MADS-box', { cluster: 1, rest: 2 }, null],
      ['IPR001138', 'Zn(2)Cys(6) fungal-type DNA-binding domain', { cluster: 1, rest: 0 }, null],
      ['IPR007087', 'Zinc finger, C2H2-type', { cluster: 1, rest: 0 }, 'deleted from InterPro'],
      ['PF11951', 'Fungal specific transcription factor domain', { cluster: 0, rest: 0 }, null],
    ]);
    assert.ok(regulators.rows[3].emptyNote !== null, 'a family no regulator records has a note in place of a bar');
    assert.strictEqual(regulators.unit, "InterPro and Pfam families of the cluster's 3 regulators; the bar counts the regulators that record the family as theirs");
  });

  it('the curated reference match is S1 at 99.4 % (MIBiG BGC0002173) and 99.7 % (FunBGCs FBGC00466)', () => {
    const curated = panelOf(view, 'curated');
    assert.deepStrictEqual([curated.label, curated.labelWord], ['S1', 'Same cluster']);
    assert.deepStrictEqual(curated.gauges.map((g) => [g.databaseWords, g.accession, g.identityWords]), [['MIBiG', 'BGC0002173', '99.4%'], ['FunBGCs', 'FBGC00466', '99.7%']]);
    assert.deepStrictEqual(curated.gauges[0].lines, ['mean identity of the paired genes', '4 of 4 reference genes matched', 'gene order agreement 1.00 over 4 pairs', 'same species: Aspergillus fumigatus A1163']);
    assert.strictEqual(curated.entryLabel, 'fumihopaside A; compound 3; 21-β-H-hopane-3beta, 22-diol (Aspergillus fumigatus A1163)');
  });

  it('draws neither the virulence axis nor the self-resistance panel: this Starship records neither', () => {
    assert.strictEqual(panelOf(view, 'virulence'), undefined);
    assert.strictEqual(panelOf(view, 'resistance'), undefined);
  });
});

describe('a Starship with no detected cluster has no section 4 and puts what its genes are in Gene Annotation (T802)', () => {
  it('SSB000683.1 has no section 4 to 7 and nothing to add to Gene Annotation', () => {
    const view = starshipDashboardView(TYPICAL, null);
    assert.strictEqual(view.bgcAnnotation, null);
    assert.strictEqual(view.chemicalStructures, null);
    assert.strictEqual(view.chemicalClassification, null);
    assert.strictEqual(view.bioactivities, null);
    assert.deepStrictEqual(view.geneFamilies, [], 'no residue check was read, and the genes have no enzyme class of the panels');
  });

  it('the element-wide panels of a result with such genes carry no split (one part, the genes), as the page draws them under Gene Annotation', () => {
    const panels = elementPanels(EXAMPLE.metadata, genesOf(EXAMPLE), null);
    assert.deepStrictEqual(panels.map((p) => p.kind), ['integrity', 'enzymes', 'cazy', 'p450']);
    for (const panel of panels.filter((p) => p.rows.length > 0 && p.tones !== undefined)) assert.deepStrictEqual(Object.keys(panel.tones), ['genes'], panel.title);
  });

  it('the example with its cluster taken out of the report is a Starship with no cluster whose families go to Gene Annotation', () => {
    const record = clone(EXAMPLE);
    record.genes_outside_bgcs = [...record.genes_outside_bgcs, ...record.bgcs[0].genes];
    record.bgcs[0].whole_sequence = { method: 'funsuite-heuristic:whole-starship-bgc', rule_version: '1', reason: 'derived for the test', input_from_step: 'gene_prediction', detectors_asked: [], detector_predictions: 0, start: 1, end: 93334, gene_count: 46 };
    const view = starshipDashboardView(record, null);
    assert.strictEqual(view.bgcAnnotation, null);
    assert.deepStrictEqual(view.geneFamilies.map((p) => p.kind), ['integrity', 'enzymes', 'cazy', 'p450']);
  });
});

describe('the CAZyme panel shows the catalytic family and the carbohydrate-binding module of a gene, both (T802, the user\'s decision of 2026-11-18)', () => {
  const withFamilies = (families, subclass) => {
    const record = clone(EXAMPLE);
    const annotation = geneAnnotation(record, 'SSB002279.1_g00180');
    annotation.protein_class = 'carbohydrate_active_enzyme';
    annotation.subclass = subclass;
    if (families === undefined) delete annotation.cazy_families;
    else annotation.cazy_families = families;
    return record;
  };

  it('a gene with GH55 and CBM50 is counted under the class GH and under the class CBM, each row naming its family', () => {
    const cazy = panelOf(view4(withFamilies(['GH55', 'CBM50'], 'GH55')), 'cazy');
    assert.deepStrictEqual(cazy.rows.map((r) => [r.id, r.name, r.sub, r.parts]), [
      ['CBM', 'Carbohydrate-binding modules', 'CBM50', { cluster: 1 }],
      ['GH', 'Glycoside hydrolases', 'GH55', { cluster: 1 }],
    ]);
    assert.ok(cazy.unit.includes('a gene with two classes is under both'), cazy.unit);
    assert.ok(cazy.unit.startsWith('1 gene of a CAZy class'), 'the gene is counted once in the unit line');
  });

  it('a gene with a catalytic family only has one row, and a result written before the families falls back to the gene\'s subclass', () => {
    const one = panelOf(view4(withFamilies(['CE1'], 'CE1')), 'cazy');
    assert.deepStrictEqual(one.rows.map((r) => [r.id, r.sub]), [['CE', 'CE1']]);
    const older = panelOf(view4(withFamilies(undefined, 'GH5')), 'cazy');
    assert.deepStrictEqual(older.rows.map((r) => [r.id, r.sub]), [['GH', 'GH5']]);
    const none = panelOf(view4(withFamilies(undefined, null)), 'cazy');
    assert.deepStrictEqual(none.rows.map((r) => [r.id, r.name]), [[null, 'CAZy class not recorded']], 'a CAZyme of the class carbohydrate_active_enzyme with no family has no class to be counted under');
  });
});

describe('a result written before the names of the families draws the families by their id alone (T802)', () => {
  it('the rows keep their id and have no name, and the CAZy class is named by its id', () => {
    const record = clone(EXAMPLE);
    delete record.metadata.reconciliation.family_names;
    const view = view4(record);
    assert.deepStrictEqual(panelOf(view, 'regulators').rows.map((r) => [r.id, r.name, r.note]), [['IPR002100', '', null], ['IPR001138', '', null], ['IPR007087', '', null], ['PF11951', '', null]]);
    assert.deepStrictEqual(panelOf(view, 'cazy').rows.map((r) => [r.id, r.name]), [['GT', 'GT']]);
    assert.deepStrictEqual(panelOf(view, 'p450').rows.map((r) => [r.id, r.name]), [['PTHR24287', '']]);
  });
});

describe('the virulence axis charts only the genes the run grades supported and counts the rest in one line (T802, rule VX-5)', () => {
  const claims = (record) => {
    const rows = [
      ['SSB002279.1_g00010', 'supported', 'E3', ['curated_reference', 'family'], 'MEROPS family S08', 'classical'],
      ['SSB002279.1_g00020', 'supported', 'E2', ['family'], 'CFEM domain', 'sp_retained'],
      ['SSB002279.1_g00030', 'candidate', null, ['classifier'], null, null],
      ['SSB002279.1_g00040', 'candidate', null, ['curated_reference'], null, null],
      ['SSB002279.1_g00050', 'candidate', null, ['classifier'], null, null],
      ['SSB002279.1_g00060', 'tested_negative', null, ['curated_reference'], null, null],
    ];
    for (const [tag, association, level, kinds, role, secretion] of rows) {
      const annotation = geneAnnotation(record, tag);
      annotation.virulence = { association, association_level: level, evidence_kinds: kinds, predicted_virulence_role: role, host_track: 'plant', evidence_ids: [], summary: '', rule_version: '1', method: 'funsuite-heuristic:virulence-axis' };
      if (secretion !== null) annotation.secretion_class = secretion;
    }
    record.metadata.reconciliation.virulence = { status: 'assessed', host_context: 'plant', by_association: { supported: 2, candidate: 3, tested_negative: 1 }, effector_candidates: 0, release_gate: { open: true } };
    return record;
  };

  it('the funnel counts the genes with a claim, those a curated reference or a family backs and the supported ones', () => {
    const panel = panelOf(view4(claims(clone(EXAMPLE))), 'virulence');
    assert.deepStrictEqual(panel.funnel.map((row) => [row.label, row.count]), [['With a virulence claim', 5], ['With a curated reference or a virulence family', 3], ['Supported', 2]]);
    assert.strictEqual(panel.rule, 'VX-5');
    // The host context is the dashboard head's fact (T813); the panel does not repeat it (the user, 2026-11-20: "ok. remove it").
    assert.equal(panel.unit, 'genes; only the supported genes are charted by family');
  });

  it('only the supported genes are charted by family, split into the classically secreted and the rest, with their level', () => {
    const panel = panelOf(view4(claims(clone(EXAMPLE))), 'virulence');
    assert.strictEqual(panel.supported.level, 'E3, E2');
    assert.deepStrictEqual(panel.supported.rows.map((r) => [r.label, r.parts]), [['CFEM domain', { other: 1 }], ['MEROPS family S08', { classical: 1 }]]);
  });

  it('the genes that are not charted are counted in one line: the candidates and the tested negatives', () => {
    const panel = panelOf(view4(claims(clone(EXAMPLE))), 'virulence');
    assert.deepStrictEqual(panel.notCharted, ['3 candidates not charted', '1 tested, no virulence phenotype']);
  });

  it('a result with only candidates draws the funnel and no chart by family', () => {
    const record = claims(clone(EXAMPLE));
    for (const tag of ['SSB002279.1_g00010', 'SSB002279.1_g00020']) geneAnnotation(record, tag).virulence.association = 'candidate';
    const panel = panelOf(view4(record), 'virulence');
    assert.strictEqual(panel.supported, null);
    assert.deepStrictEqual(panel.funnel.map((row) => row.count), [5, 3, 0]);
  });
});

describe('the self-resistance summary follows the release gate of the track and is drawn only while it is open (T802, rules RS-2 and RS-6)', () => {
  const candidates = (record, gate) => {
    const rows = [
      ['SSB002279.1_g00160', 1, true, 'matched'],
      ['SSB002279.1_g00170', 2, false, 'no_match'],
      ['SSB002279.1_g00180', 4, true, 'no_match'],
    ];
    for (const [tag, outside, inCore, panel] of rows) {
      geneAnnotation(record, tag).self_resistance = { candidate: true, busco_model: '1at4890', copies_total: outside + 1, copies_outside_bgc: outside, in_core_extent: inCore, target_panel_status: panel, evidence_ids: [], summary: '', rule_version: '1', method: 'funsuite-heuristic:two-allele-core-duplication' };
    }
    record.metadata.reconciliation.resistance = { status: 'assessed', candidate_genes: 3, bgcs_with_candidates: 1, release_gate: gate };
    return record;
  };
  const OPEN = { state: 'open', surfaced_as_prioritisation: true, missing_measurements: [], awaiting: [] };
  const CLOSED = { state: 'closed', surfaced_as_prioritisation: false, missing_measurements: [], awaiting: ['approval of the error rate of measurement 1'] };

  it('while the gate is closed no panel exists, whatever the genes record', () => {
    assert.strictEqual(panelOf(view4(candidates(clone(EXAMPLE), CLOSED)), 'resistance'), undefined);
    const noGate = candidates(clone(EXAMPLE), CLOSED);
    delete noGate.metadata.reconciliation.resistance.release_gate;
    assert.strictEqual(panelOf(view4(noGate), 'resistance'), undefined, 'a result that records no gate could not have been calibrated');
  });

  it('with the gate open it is a summary of counts: the candidates, the clusters, those inside a core extent, those in a documented target family, and three charts', () => {
    const panel = panelOf(view4(candidates(clone(EXAMPLE), OPEN)), 'resistance');
    assert.deepStrictEqual(panel.figures, [
      { value: '3', label: 'candidate genes' },
      { value: '1 of 1', label: 'clusters' },
      { value: '2', label: 'inside a core extent' },
      { value: '1', label: 'in a documented target family' },
    ]);
    assert.deepStrictEqual(panel.roles.map((r) => [r.role, r.count]), [['tailoring', 2], ['scaffold_biosynthesis', 1]]);
    assert.deepStrictEqual(panel.copies.map((c) => [c.label, c.count]), [['One', 1], ['Two', 1], ['Three or more', 1]]);
    assert.deepStrictEqual(panel.byClass, [], 'a cluster is no chart of clusters by class: that is for two or more');
    assert.strictEqual(panel.rule, 'RS-2');
  });

  it('with two clusters it also draws the clusters with a candidate by class', () => {
    const record = candidates(clone(EXAMPLE), OPEN);
    const second = clone(record.bgcs[0]);
    second.consolidated_id = 'BGC_002_SSB002279.1';
    second.consensus_class = 'NRPS';
    second.genes = [];
    second.annotation = { ...second.annotation, bgc_id: 'BGC_002_SSB002279.1', locus_tags: [] };
    record.bgcs.push(second);
    const panel = panelOf(view4(record), 'resistance');
    assert.deepStrictEqual(new Map(panel.byClass.map((r) => [r.label, r.parts])), new Map([['NRPS', { with: 0, without: 1 }], ['Terpene', { with: 1, without: 0 }]]));
    assert.strictEqual(panel.figures[1].value, '1 of 2');
  });
});

describe('with two detected clusters the panels of a cluster are drawn for each and the element-wide ones once (T802)', () => {
  it('the titles carry the cluster id and the integrity and gene-family panels appear once', () => {
    const record = clone(EXAMPLE);
    const second = clone(record.bgcs[0]);
    second.consolidated_id = 'BGC_002_SSB002279.1';
    second.annotation = { ...second.annotation, bgc_id: 'BGC_002_SSB002279.1' };
    record.bgcs.push(second);
    const view = view4(record);
    const titles = view.panels.map((p) => p.title);
    assert.ok(titles.includes('Roles: BGC_001 against the rest of the element') && titles.includes('Roles: BGC_002 against the rest of the element'), titles.join(' | '));
    assert.ok(titles.includes('Regulator families: BGC_001') && titles.includes('Regulator families: BGC_002'));
    assert.deepStrictEqual(titles.filter((t) => t === 'Integrity check' || t === 'CAZymes' || t === 'P450' || t === 'Precursor and tailoring enzymes').length, 4, 'each once');
    assert.deepStrictEqual(new Set(view.panels.map((p) => p.key)).size, view.panels.length, 'no two panels share a key');
  });
});

describe('the domain chips, the colours and the words of the cores (T802)', () => {
  it('names a domain by its short word and gives each a tone', () => {
    assert.deepStrictEqual(['PKS_KS', 'AMP-binding', 'Condensation', 'Thioesterase', 'PP-binding', 'Epimerization', 'ACP_PCP', 'PKS_AT', 'SomethingLongName'].map(domainShortName), ['KS', 'A', 'C', 'TE', 'PP', 'E', 'ACP', 'AT', 'Somet']);
    assert.strictEqual(domainTone('KS'), '#4338ca');
    assert.strictEqual(domainTone('Unknown'), '#64748b');
  });

  it('draws the architecture of a core that records one, the longest first, and the active-site checks when one was read', () => {
    const record = clone(EXAMPLE);
    const core = record.bgcs[0].structure_prediction.cores[0];
    core.domain_architecture = [{ name: 'PKS_KS', subtype: 'Iterative-KS' }, { name: 'PKS_AT', subtype: null }, { name: 'ACP_PCP', subtype: null }];
    core.integrity = { flag: 'passed', checks: [] };
    const view = view4(record);
    const domains = panelOf(view, 'domains');
    assert.deepStrictEqual(domains.rows[0].domains.map((d) => d.short), ['KS', 'AT', 'ACP']);
    assert.strictEqual(domains.rows[0].domains[0].title, 'PKS_KS (Iterative-KS)');
    assert.strictEqual(domains.span, 8);
    assert.strictEqual(domains.unit, 'the 1 core enzyme with two or more domains, in order, as the tools recorded them');
    assert.deepStrictEqual(panelOf(view, 'checks').rows.map((r) => [r.key, r.count]), [['passed', 1]]);
    assert.deepStrictEqual(view.panels.map((p) => p.kind).slice(0, 5), ['roles', 'cores', 'checks', 'integrity', 'domains'], 'the order of the approved page');
  });
});

// ---------------------------------------------------------------------------------------------------------------------

describe('section 5 of SSB002279.1 has the panels of the approved page f2 (T802)', () => {
  const view = chemicalStructuresView({ clusters: clustersOf(EXAMPLE) });

  it('the heading figures: 1 with a structure of record, 3 curated compounds, 1 core enzyme, the Class only route', () => {
    assert.deepStrictEqual(view.figures, [
      { value: 1, label: 'with a structure of record' },
      { value: 3, label: 'curated compounds' },
      { value: null, label: 'predicted scaffolds' },
      { value: 1, label: 'core enzyme' },
      { value: null, label: 'antiSMASH core structures' },
      { value: 'Class only', label: 'route' },
    ]);
  });

  it('the panels are the compounds of the structure of record and the closest characterized clusters', () => {
    assert.deepStrictEqual(view.panels.map((p) => [p.title, p.span, p.rule]), [['Compounds of the structure of record', 8, 'CJ-1'], ['Closest characterized clusters', 4, 'CS-9']]);
    assert.strictEqual(view.panels[0].unit, "the pipeline's own drawings (PIKAChU)");
  });

  it('the three cards are the curated compounds of the snapshot, each with PIKAChU\'s own drawing, its formula and mass and its source', () => {
    const cards = view.panels[0].cards;
    assert.deepStrictEqual(cards.map((c) => c.name), MOCK.clusters[0].structure.curated.map((m) => m.name));
    assert.deepStrictEqual(cards.map((c) => c.facts), ['C30H52O2 444.40 Da', 'C31H52O4 488.39 Da', 'C36H60O10 652.42 Da']);
    assert.deepStrictEqual(cards.map((c) => c.source), ['curated: mibig', 'curated: mibig', 'curated: mibig']);
    assert.ok(cards.every((c) => c.drawing !== null && c.drawing.startsWith('<svg') && c.drawingNote === null && c.kind === 'curated'));
    assert.deepStrictEqual(view.kinds, ['curated', 'curated', 'curated']);
  });

  it('the closest characterized clusters are one name for each source, the two numbers never on one scale', () => {
    const analogs = view.panels[1];
    assert.deepStrictEqual(analogs.groups.map((g) => [g.words, g.rows.map((r) => [r.accession, r.value])]), [
      ['MIBiG, KnownClusterBlast similarity (%)', [['BGC0002173.2', 100]]],
      ['FunBGCs, FunBGCeX score', [['FBGC00466', 99.7]]],
    ]);
    assert.strictEqual(analogs.unit, 'a name, not a structure; the numbers of the two sources are not comparable');
  });

  it('draws no route donut for one cluster, no BGC-MAP bar and no table of A domains for a locus that has none', () => {
    assert.deepStrictEqual(view.panels.map((p) => p.kind), ['structures', 'analogs']);
  });
});

describe('section 5 for a predicted scaffold, several clusters and the evidence of the cores (T802)', () => {
  const SVG = '<svg xmlns="http://www.w3.org/2000/svg" width="40" height="30" viewBox="0 0 40 30"><circle cx="10" cy="10" r="5"/></svg>';
  /** The example's cluster as a cluster whose structure of record is its prediction: no curated structure, a SMILES, RAIChU's drawing, BGC-MAP's score. */
  const predicted = () => {
    const record = clone(EXAMPLE);
    const bgc = record.bgcs[0];
    const sp = bgc.structure_prediction;
    sp.structure_of_record = { ...sp.structure_of_record, basis: 'predicted', reason: 'derived for the test' };
    delete sp.curated_structures;
    sp.predicted_structure_smiles = 'CCO';
    sp.raichu_product_svg_content = SVG;
    sp.predicted_monomer_sequence = ['Ala', 'Gly', 'Ser'];
    sp.structure_alternatives = [{}, {}];
    sp.bgc_map_match_score = 0.82;
    sp.structure_route = 'A_ASSEMBLE';
    bgc.bioactivity_properties.molecular_weight = 305.5;
    bgc.bioactivity_properties.curated_compounds = [];
    return record;
  };

  it('a cluster whose structure of record is its prediction has one card, named by its cluster, with the monomers, the mass and the alternatives', () => {
    const view = chemicalStructuresView({ clusters: clustersOf(predicted()) });
    const card = view.panels[0].cards[0];
    assert.deepStrictEqual([card.name, card.kind, card.facts, card.source, card.alt], ['BGC_001 scaffold', 'predicted', '3 monomers 305.50 Da', 'predicted core scaffold, 2 alternatives', 'Predicted core scaffold of BGC_001']);
    assert.strictEqual(card.drawing, SVG);
    assert.strictEqual(view.panels[0].title, 'Structures of record');
    assert.strictEqual(view.panels[0].unit, "the pipeline's own drawings: PIKAChU's of a curated compound, RAIChU's of a predicted scaffold");
    assert.deepStrictEqual(view.figures.slice(0, 3).map((f) => f.value), [1, null, 1]);
  });

  it('BGC-MAP\'s score is a panel of its own, with its rule, and exists only for a predicted scaffold', () => {
    const view = chemicalStructuresView({ clusters: clustersOf(predicted()) });
    const bgcmap = view.panels.find((p) => p.kind === 'bgcmap');
    assert.deepStrictEqual(bgcmap.rows, [{ key: 'BGC_001', label: 'BGC_001', score: 0.82 }]);
    assert.strictEqual(bgcmap.rule, 'CS-12');
    assert.strictEqual(chemicalStructuresView({ clusters: clustersOf(EXAMPLE) }).panels.find((p) => p.kind === 'bgcmap'), undefined, 'a curated cluster\'s prediction is a benchmark and has no score drawn');
  });

  it('a cluster whose structure of record is curated has no predicted scaffold even when the step also predicted one', () => {
    const record = clone(EXAMPLE);
    record.bgcs[0].structure_prediction.predicted_structure_smiles = 'CCO';
    assert.strictEqual(predictedStructure(record.bgcs[0]), null);
  });

  it('a result written before the join shows the predicted structure as the earlier pages did', () => {
    const record = predicted();
    delete record.bgcs[0].structure_prediction.structure_of_record;
    assert.notStrictEqual(predictedStructure(record.bgcs[0]), null);
  });

  it('with more than one cluster the structure route is a donut of the routes and the A domains are a table of what each predictor called', () => {
    const record = predicted();
    const second = clone(record.bgcs[0]);
    second.consolidated_id = 'BGC_002_SSB002279.1';
    second.structure_prediction.structure_route = 'B_CLASS';
    record.bgcs.push(second);
    const core = record.bgcs[0].structure_prediction.cores[0];
    core.locus_tag = 'SSB002279.1_g00160';
    record.bgcs[0].structure_prediction.a_domains = [
      { locus_tag: 'SSB002279.1_g00160', domain_id: 'a1', domain_type: 'A', predicted_substrate: 'Ala', tool: 'PARAS', predictor_calls: [{ tool: 'antiSMASH_NRPSPredictor', substrate: 'ala' }, { tool: 'PARAS', substrate: 'Ala' }] },
      { locus_tag: 'SSB002279.1_g00160', domain_id: 'a2', domain_type: 'A', predicted_substrate: 'Gly', tool: 'MASPR', predictor_calls: [{ tool: 'MASPR', substrate: 'Gly' }] },
    ];
    const view = chemicalStructuresView({ clusters: clustersOf(record) });
    const routes = view.panels.find((p) => p.kind === 'routes');
    assert.deepStrictEqual(routes.parts.map((p) => [p.word, p.count]), [['Assembled', 1], ['Class only', 1]]);
    assert.strictEqual(routes.total, 2);
    const substrates = view.panels.find((p) => p.kind === 'substrates');
    assert.deepStrictEqual(substrates.table.tools.map((t) => t.word), ['antiSMASH', 'MASPR', 'PARAS']);
    assert.deepStrictEqual(substrates.table.rows.map((r) => r.calls), [{ antiSMASH_NRPSPredictor: 'ala', PARAS: 'Ala' }, { MASPR: 'Gly' }]);
    assert.strictEqual(view.figures.at(-1).value, null, 'no single route is said for two clusters');
  });

  it('antiSMASH\'s core structures are the distinct structures of the clusters, the most shared first, drawn as the pipeline drew them', () => {
    const record = predicted();
    const second = clone(record.bgcs[0]);
    second.consolidated_id = 'BGC_002_SSB002279.1';
    record.bgcs.push(second);
    const hint = (smiles, polymer) => ({ smiles, polymer, region: 'r1', candidate_clusters: [1], ordering: [], svg: 'hints/h.svg', svg_content: SVG, svg_method: 'upstream:pikachu-chem@1.1.6', structure_completeness: { status: 'complete', wildcard_atoms: 0 } });
    record.bgcs[0].structure_prediction.hint_smiles = [hint('CCN', '(Gly)'), hint('CCC', '(Ala)')];
    record.bgcs[1].structure_prediction.hint_smiles = [hint('CCN', '(Gly)')];
    const panel = chemicalStructuresView({ clusters: clustersOf(record) }).panels.find((p) => p.kind === 'hints');
    assert.deepStrictEqual(panel.cards.map((c) => [c.polymer, c.clusters]), [['(Gly)', ['BGC_001', 'BGC_002']], ['(Ala)', ['BGC_001']]]);
    assert.strictEqual(panel.total, 2);
    assert.ok(panel.unit.startsWith('assuming collinear assembly: not a prediction'));
  });
});

// ---------------------------------------------------------------------------------------------------------------------

describe('section 6 of SSB002279.1 has the panels of the approved page f2 (T802)', () => {
  const view = chemicalClassificationView({ clusters: clustersOf(EXAMPLE) });
  const MOCK_COMPOUNDS = MOCK.clusters[0].classification.compounds;

  it('the heading figures: 3 structures classified, one NP-Classifier pathway (Terpenoids), 1 cluster with a CHAMOIS answer', () => {
    assert.deepStrictEqual(view.figures, [
      { value: 3, label: 'structures classified' },
      { value: 'Terpenoids', label: 'NP-Classifier pathway' },
      { value: 1, label: 'cluster with a CHAMOIS answer' },
    ]);
  });

  it('the panels are NP-Classifier, ClassyFire, substituents, alternative parents, the CHAMOIS classes and the classes of the cluster, at six columns each', () => {
    assert.deepStrictEqual(view.panels.map((p) => [p.title, p.span]), [['NP-Classifier', 6], ['ClassyFire', 6], ['Substituents', 6], ['Alternative parents', 6], ['CHAMOIS classes: BGC_001', 6], ['Classes of the cluster', 6]]);
  });

  it('each hierarchy is the classes the tools answered for the three structures, from the top down', () => {
    const [np, cf] = view.panels;
    assert.deepStrictEqual(np.paths, MOCK_COMPOUNDS.map((m) => m.npclassifier.filter(Boolean)));
    assert.deepStrictEqual(cf.paths, MOCK_COMPOUNDS.map((m) => m.classyfire.filter(Boolean)));
    assert.strictEqual(np.unit, '3 structures; pathway, superclass, class; a block is as tall as its number of structures');
    assert.strictEqual(cf.unit, '3 structures; kingdom, superclass, class, subclass');
  });

  it('the substituents are counted over the structures, the commonest first, and the alternative parents are the eight most frequent', () => {
    const substituents = view.panels[2];
    const expected = tallied(MOCK_COMPOUNDS.flatMap((m) => m.substituents));
    for (const chip of substituents.chips) assert.strictEqual(chip.count, expected[chip.name], chip.name);
    assert.ok(substituents.chips.length <= 24 && substituents.chips[0].count >= substituents.chips.at(-1).count);
    const parents = view.panels[3];
    assert.strictEqual(parents.rows.length, 8);
    const expectedParents = tallied(MOCK_COMPOUNDS.flatMap((m) => m.alternative_parents));
    for (const row of parents.rows) assert.strictEqual(row.count, expectedParents[row.name], row.name);
  });

  it('the CHAMOIS classes of the cluster are every class the report holds, most probable first, the ones from 0.9 counting', () => {
    const chamois = view.panels[4];
    assert.deepStrictEqual(chamois.rows.map((r) => [r.name, r.counts]).slice(0, 4), [['Hydrocarbon derivatives', true], ['Organic oxygen compounds', true], ['Organooxygen compounds', true], ['Organic acids and derivatives', false]]);
    assert.strictEqual(chamois.rows.length, MOCK.clusters[0].classification.chamois.length);
    assert.strictEqual(chamois.floor, 0.9);
    assert.strictEqual(chamois.rule, 'CC-10');
  });

  it('the classes of the cluster are its own: the MIBiG class of the donor, KnownClusterBlast\'s as evidence, the rule-based class', () => {
    const rows = view.panels[5].rows;
    assert.deepStrictEqual(rows.map((r) => r.id), ['mibig', 'kcb', 'rule']);
    assert.strictEqual(rows.find((r) => r.id === 'rule').value, 'Terpene');
  });
});

// ---------------------------------------------------------------------------------------------------------------------

describe('section 7 of SSB002279.1 has the panels of the approved page f2, with its numbers (T802)', () => {
  const view = bioactivitiesView({ clusters: clustersOf(EXAMPLE) });
  const MOCK_PROFILES = MOCK.clusters[0].bioactivity.compounds;

  it('the heading figures: 3 structures profiled over 73 Deep-PK and 41 ADMET-AI endpoints, QED 0.23 to 0.45', () => {
    assert.deepStrictEqual(view.figures, [
      { value: 3, label: 'structures profiled' },
      { value: 73, label: 'Deep-PK endpoints each' },
      { value: 41, label: 'ADMET-AI endpoints each' },
      { value: '0.23 to 0.45', label: 'QED' },
    ]);
    assert.deepStrictEqual(view.compounds.map((c) => [c.name, c.kind]), MOCK_PROFILES.map((m) => [m.name, 'curated']));
  });

  it('the panels are the page\'s, in its order: a radar and bullets for up to four compounds', () => {
    assert.deepStrictEqual(view.panels.map((p) => [p.kind, p.title, p.span]), [
      ['radar', 'Against the approved drugs', 4],
      ['bullets', 'Physicochemical properties', 4],
      ['tox', 'Toxicity calls', 4],
      ['fingerprint', 'ADMET-AI: percentile among approved drugs', 12],
      ['fingerprint', 'Deep-PK: the calls', 12],
      ['strips', 'Deep-PK: the measured values', 12],
    ]);
  });

  it('the radar holds the seven percentiles of ADMET-AI for each compound, as the tool gave them', () => {
    const radar = view.panels[0];
    assert.deepStrictEqual(radar.axes.map((a) => a.label), ['Mass', 'LogP', 'H donors', 'H acceptors', 'TPSA', 'QED', 'Stereo centres']);
    const keys = ['molecular_weight', 'logP', 'hydrogen_bond_donors', 'hydrogen_bond_acceptors', 'tpsa', 'QED', 'stereo_centers'];
    radar.polygons.forEach((polygon, i) => assert.deepStrictEqual(polygon.values, keys.map((k) => MOCK_PROFILES[i].admet_ai.drugbank_percentiles[`${k}_drugbank_approved_percentile`])));
  });

  it('the bullets hold the six properties with the limits of the rule of five and the violations of each compound', () => {
    const bullets = view.panels[1];
    assert.deepStrictEqual(bullets.rows.map((r) => [r.label, r.limit?.text ?? null]), [['Molecular weight, Da', '500'], ['LogP', '5'], ['H-bond donors', '5'], ['H-bond acceptors', '10'], ['TPSA, Å²', null], ['QED', null]]);
    assert.deepStrictEqual(bullets.rows[0].marks.map((m) => m.text), MOCK_PROFILES.map((m) => m.physchem.molecular_weight.toFixed(0)));
    assert.deepStrictEqual(bullets.violations.map((v) => v.count), MOCK_PROFILES.map((m) => m.physchem.lipinski_violations));
    assert.ok(bullets.rows.every((r) => r.marks.every((m) => m.left >= 0 && m.left <= 100)));
  });

  it('the toxicity calls count the Toxic and Safe answers of Deep-PK for each compound, 28 endpoints', () => {
    const tox = view.panels[2];
    assert.strictEqual(tox.unit, 'of the 28 toxicity endpoints with a call (Deep-PK)');
    tox.rows.forEach((row, i) => {
      const endpoints = MOCK_PROFILES[i].deeppk.endpoints;
      assert.strictEqual(row.toxic, endpoints.filter((e) => e.prediction === 'Toxic').length);
      assert.strictEqual(row.safe, endpoints.filter((e) => e.prediction === 'Safe').length);
    });
    assert.deepStrictEqual(tox.rows.map((r) => r.toxic + r.safe), [28, 28, 28]);
  });

  it('ADMET-AI\'s table has the five letters of the acronym and each cell is the percentile of the snapshot', () => {
    const admet = view.panels[3];
    assert.deepStrictEqual(admet.groups.map((g) => [g.group, g.columns.length]), [['Absorption', 8], ['Distribution', 3], ['Metabolism', 8], ['Excretion', 3], ['Toxicity', 19]]);
    assert.strictEqual(admet.unit, '41 endpoints; the number and the shade are the percentile (0 to 100)');
    const cell = admet.rows[0].cells.Caco2_Wang;
    assert.strictEqual(cell.text, MOCK_PROFILES[0].admet_ai.drugbank_percentiles.Caco2_Wang_drugbank_approved_percentile.toFixed(0));
    assert.ok(admet.rows.every((row) => Object.values(row.cells).every((c) => c === null || (c.shade >= 0 && c.shade <= 100))));
  });

  it('Deep-PK\'s calls are every classification endpoint by category, with the REST service said once', () => {
    const calls = view.panels[4];
    const answered = MOCK_PROFILES[0].deeppk.endpoints.filter((e) => e.task === 'classification').length;
    assert.strictEqual(calls.groups.reduce((n, g) => n + g.columns.length, 0), answered);
    assert.ok(calls.restNote.startsWith('REST service, not reproducible. upstream:deep-pk@'), calls.restNote);
    const toxic = calls.rows[0].cells['Bee'];
    assert.deepStrictEqual([toxic.call, toxic.text], ['toxic', '!']);
    assert.strictEqual(calls.narrow, true);
  });

  it('the measured values are one strip for each regression endpoint, in the categories of the service, each scaled by the strip rule', () => {
    const strips = view.panels[5];
    assert.deepStrictEqual(strips.groups.map((g) => [g.category, g.rows.length]), [['Absorption', 3], ['Distribution', 4], ['Excretion', 1], ['Toxicity', 7], ['General Properties', 9]]);
    assert.deepStrictEqual(strips.answered, [0, 1, 2]);
    assert.strictEqual(strips.pastBreak, false);
    assert.strictEqual(strips.logarithmic, false);
    const caco = strips.groups[0].rows.find((r) => r.name === 'Caco-2 (logPaap)');
    assert.deepStrictEqual([caco.scale.low, caco.scale.high], [-5.92, -4.81]);
    assert.ok(strips.unit.endsWith('a strip runs from the lowest to the highest value on its scale'));
  });
});

describe('section 7 for more than four compounds and for a compound a tool did not answer for (T802)', () => {
  /** The example with eight compounds: the three curated ones and five copies of the first, named apart. */
  const many = () => {
    const record = clone(EXAMPLE);
    const compounds = record.bgcs[0].bioactivity_properties.curated_compounds;
    for (let i = 0; i < 5; i += 1) compounds.push({ ...clone(compounds[0]), key: `copy-${i}`, name: `copy ${i}` });
    return record;
  };

  it('a row for each compound: the properties are a matrix of bars, then the drugs a table of percentiles, no radar, then the calls and the toxicity calls in the full width (T805: the order of the approved page f1)', () => {
    const view = bioactivitiesView({ clusters: clustersOf(many()) });
    assert.deepStrictEqual(view.panels.slice(0, 2).map((p) => [p.kind, p.variant ?? null, p.span]), [['matrix', null, 8], ['fingerprint', 'drugs', 4]]);
    assert.deepStrictEqual(view.panels.map((p) => p.kind), ['matrix', 'fingerprint', 'fingerprint', 'fingerprint', 'tox', 'strips']);
    const tox = view.panels.find((p) => p.kind === 'tox');
    assert.deepStrictEqual([tox.span, tox.columns], [12, true], 'the toxicity bars of many compounds lie in columns');
    assert.strictEqual(view.panels[0].rows.length, 8);
    assert.deepStrictEqual(view.panels[0].columns.map((c) => c.label).slice(0, 2), ['Mass, Da', 'LogP']);
    assert.strictEqual(view.panels[0].columns.at(-1).label, 'Violations');
    const over = view.panels[0].rows[0].cells.find((c) => c !== null && c.over);
    assert.ok(over !== undefined, 'the first compound has a LogP past 5');
  });

  it('a compound Deep-PK gave no answer is in no Deep-PK chart, and ADMET-AI\'s table leaves a compound with no percentiles out', () => {
    const record = clone(EXAMPLE);
    const compounds = record.bgcs[0].bioactivity_properties.curated_compounds;
    delete compounds[1].deeppk;
    delete compounds[2].metadata.admet_ai;
    const view = bioactivitiesView({ clusters: clustersOf(record) });
    const strips = view.panels.find((p) => p.kind === 'strips');
    assert.deepStrictEqual(strips.answered, [0, 2]);
    assert.deepStrictEqual(view.panels.find((p) => p.title === 'Toxicity calls').rows.map((r) => r.index), [0, 2]);
    assert.deepStrictEqual(view.panels.find((p) => p.title.startsWith('ADMET-AI')).rows.map((r) => r.index), [0, 1]);
    assert.strictEqual(view.panels.find((p) => p.kind === 'radar').polygons.length, 2, 'a compound with no percentiles has no polygon');
  });

  it('a cluster with no profiled structure has no section', () => {
    const record = clone(EXAMPLE);
    record.bgcs[0].bioactivity_properties = null;
    assert.strictEqual(bioactivitiesView({ clusters: clustersOf(record) }), null);
  });

  it('words an ADMET-AI endpoint without the author of its data set and Deep-PK\'s answers by their kind', () => {
    assert.deepStrictEqual(['CYP2C9_Veith', 'CYP2C9_Substrate_CarbonMangels', 'Caco2_Wang', 'NR-AR', 'hERG', 'HydrationFreeEnergy_FreeSolv'].map(admetLabel), ['CYP2C9', 'CYP2C9 Substrate', 'Caco2', 'NR-AR', 'hERG', 'HydrationFreeEnergy']);
    assert.deepStrictEqual(['Toxic', 'Safe', 'Inhibitor', 'Non-Inhibitor', 'Maybe'].map(callKind), ['toxic', 'safe', 'positive', 'negative', 'other']);
  });
});

describe('the whole page view carries the four sections of a Starship with a cluster and none of a Starship without one (T802)', () => {
  it('SSB002279.1 has all four and SSB000683.1 has none', () => {
    const view = starshipDashboardView(EXAMPLE, null);
    assert.ok(view.bgcAnnotation !== null && view.chemicalStructures !== null && view.chemicalClassification !== null && view.bioactivities !== null);
    assert.deepStrictEqual(view.geneFamilies, []);
    const none = starshipDashboardView(TYPICAL, null);
    assert.ok(none.bgcAnnotation === null && none.chemicalStructures === null && none.chemicalClassification === null && none.bioactivities === null);
  });

  it('an older result with no structure, classification or profile of its clusters draws section 4 and no more', () => {
    const record = clone(EXAMPLE);
    for (const key of ['structure_prediction', 'chemical_classification', 'bioactivity_properties']) delete record.bgcs[0][key];
    const view = starshipDashboardView(record, null);
    assert.ok(view.bgcAnnotation !== null);
    assert.ok(view.chemicalStructures === null || view.chemicalStructures.panels.length === 0);
    assert.deepStrictEqual(view.chemicalClassification?.panels ?? [], []);
    assert.strictEqual(view.bioactivities, null);
  });
});
