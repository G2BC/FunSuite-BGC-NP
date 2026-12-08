import { after, describe, it } from 'node:test';
import assert from 'node:assert';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

import * as record from '../utils/annotationRecord.ts';
import * as colours from '../utils/colorScales.ts';
import * as geneColour from '../utils/geneColour.ts';

// T281: `utils/annotationRecord.ts` is the one place the pages read BGC Annotate's summaries (`GeneFeature.annotation`,
// `ConsolidatedBGC.annotation`, decision 31). This file checks it three ways:
//   1. against its sources of truth: every word it holds for a vocabulary term is the producer's, read from the file that holds
//      it (`annotation_vocab.yaml`, `ROLE_WORDS` of `bgc_annotate/reconcile.py`, `resources/annotation_class_map.yaml`, spec §4.4
//      and §6.2 of `docs/bgc_annotate.md`), so none can drift unseen;
//   2. against real records: genes and BGCs of the merged dataset of NC_007199.1 (Af293 chromosome 6, every default annotator,
//      T280's tree) and of a run of the same tree with no annotator (`annotationRecord.records.json`; since T350 the dataset
//      holds no BGC-level rows and the fixture keeps them as the server's answers, `context_rows_responses`), each view checked against a
//      hand-written table, and every gene's role words checked against the summary reconciliation itself wrote for it;
//   3. against mutants: each rule is changed in a copy of the module, and the battery must notice.

const here = path.dirname(fileURLToPath(import.meta.url));
const webDir = path.resolve(here, '..', '..');
const repoRoot = path.resolve(webDir, '..');
const read = (...parts) => fs.readFileSync(path.join(repoRoot, ...parts), 'utf-8');
const vocabText = read('src', 'funsuite_bgc_np', 'annotation_vocab.yaml');
const reconcileText = read('src', 'funsuite_bgc_np', 'bgc_annotate', 'reconcile.py');
const classMapText = read('src', 'funsuite_bgc_np', 'resources', 'annotation_class_map.yaml');
const policiesText = read('src', 'funsuite_bgc_np', 'resources', 'annotation_policies.yaml');
const spec = read('docs', 'bgc_annotate.md');
const FIXTURE = JSON.parse(fs.readFileSync(path.join(here, 'annotationRecord.records.json'), 'utf-8'));
const GENE_FIXTURE = JSON.parse(fs.readFileSync(path.join(here, 'annotationGeneEvidence.records.json'), 'utf-8'));
const PRODUCT_FIXTURE = JSON.parse(fs.readFileSync(path.join(here, 'geneProduct.records.json'), 'utf-8'));
const modelsText = read('src', 'funsuite_bgc_np', 'consolidation', 'models.py');
const dictionaryText = read('docs', 'data_dictionary.md');
const clone = (value) => JSON.parse(JSON.stringify(value));
const bgcOf = (id) => {
  const bgc = FIXTURE.bgcs.find((b) => b.consolidated_id === id);
  assert.ok(bgc, `the fixture holds ${id}`);
  return clone(bgc);
};
/** The body the server gave for a BGC (`GET /api/results/annotation-context`, T350): the fixture's real rows, trimmed as the fixture notes. */
const responseOf = (id) => {
  const body = FIXTURE.context_rows_responses[id];
  assert.ok(body, `the fixture holds the rows response of ${id}`);
  return clone(body);
};
/** The body the server gave for a BGC's genes (`GET /api/results/annotation-evidence`, T352) and the evidence ids each gene's summary lists. */
const genesOf = (id) => {
  const entry = GENE_FIXTURE.bgcs[id];
  assert.ok(entry, `the gene evidence fixture holds ${id}`);
  return clone(entry);
};
/** The rows view of a BGC, from the server's answer. */
const rowsOf = (m, id) => m.contextRowsFromResponse(responseOf(id), id);
const geneOf = (bgc, tag) => {
  const gene = bgc.genes.find((g) => g.locus_tag === tag);
  assert.ok(gene, `the fixture's ${bgc.consolidated_id} holds ${tag}`);
  return gene;
};

/** One section of the vocabulary, read by its layout (a section at column 0, entries at two spaces, fields at four). */
function vocabSection(name) {
  const lines = vocabText.split('\n');
  const start = lines.indexOf(`${name}:`);
  assert.ok(start >= 0, `annotation_vocab.yaml has a ${name} section`);
  const entries = new Map();
  let current = null;
  for (const line of lines.slice(start + 1)) {
    if (/^\S/.test(line)) break;
    let m = line.match(/^ {2}(\w+):\s*$/);
    if (m) {
      current = {};
      entries.set(m[1], current);
      continue;
    }
    m = line.match(/^ {4}(\w+):\s*(.*)$/);
    if (m && current) current[m[1]] = scalar(m[2]);
  }
  return entries;
}
function scalar(raw) {
  const value = raw.trim();
  if (value === 'true') return true;
  if (value === 'false') return false;
  if (value.startsWith('"') && value.endsWith('"')) return value.slice(1, -1);
  if (value.startsWith('[') && value.endsWith(']')) {
    const inner = value.slice(1, -1).trim();
    return inner === '' ? [] : inner.split(',').map((item) => item.trim());
  }
  return value;
}

/** `ROLE_WORDS` of reconcile.py, entry for entry. */
function pythonRoleWords() {
  const start = reconcileText.indexOf('ROLE_WORDS = {');
  assert.ok(start >= 0, 'reconcile.py defines ROLE_WORDS');
  const body = reconcileText.slice(start, reconcileText.indexOf('\n}', start));
  return [...body.matchAll(/^\s+"(\w+)": "([^"]*)",/gm)].map((m) => [m[1], m[2]]);
}

/** Spec text between two headings, with its line breaks read as spaces. */
function specBetween(from, to) {
  const at = spec.indexOf(from);
  assert.ok(at >= 0, `the spec has "${from}"`);
  const end = spec.indexOf(to, at + from.length);
  assert.ok(end > at, `the spec has "${to}" after "${from}"`);
  return spec.slice(at, end).replace(/\s+/g, ' ');
}

const ALL_ANNOTATORS = [
  'antismash_harvest', 'catalytic_integrity', 'context_ingest', 'dbcan', 'eggnog_mapper', 'interproscan_ingest',
  'localization', 'merops', 'p450', 'reference_homology', 'tcdb', 'transcription_factors',
];

// ---------------------------------------------------------------------------------------------------------------------
// The checks, each a function of a module, so the same battery runs over the module and over its mutants
// ---------------------------------------------------------------------------------------------------------------------

const MIRRORS = [
  ['the roles, their words, meanings and MIBiG categories are the vocabulary\'s and reconcile.py\'s', (m) => {
    const roles = vocabSection('roles');
    assert.deepStrictEqual([...m.ANNOTATION_ROLES], [...roles.keys()]);
    assert.deepStrictEqual(pythonRoleWords(), Object.entries(m.ROLE_WORDS), 'ROLE_WORDS, in the order of reconcile.py');
    assert.deepStrictEqual(Object.keys(m.ROLE_WORDS), [...roles.keys()]);
    for (const [role, entry] of roles) {
      assert.strictEqual(m.ROLE_MEANINGS[role], entry.meaning, `${role} meaning`);
      assert.deepStrictEqual([...m.ROLE_MIBIG_CATEGORIES[role]], entry.mibig, `${role} MIBiG categories`);
    }
    assert.strictEqual(Object.keys(m.ROLE_MEANINGS).length, roles.size);
  }],
  ['the levels, their names and definitions are the vocabulary\'s', (m) => {
    const levels = vocabSection('levels');
    assert.deepStrictEqual([...m.EVIDENCE_LEVELS], [...levels.keys()]);
    for (const [level, entry] of levels) {
      assert.strictEqual(m.LEVEL_NAMES[level], entry.name, `${level} name`);
      assert.strictEqual(m.LEVEL_DEFINITIONS[level], entry.definition, `${level} definition`);
    }
    assert.strictEqual(Object.keys(m.LEVEL_NAMES).length, 5);
  }],
  ['the integrity values and whether each is assessed are the vocabulary\'s, their meanings spec §4.4\'s', (m) => {
    const integrity = vocabSection('integrity');
    assert.deepStrictEqual([...m.INTEGRITY_STATUSES], [...integrity.keys()]);
    for (const [value, entry] of integrity) assert.strictEqual(m.INTEGRITY_ASSESSED[value], entry.assessed, `${value} assessed`);
    const section = specBetween('### 4.4 Integrity check', '### 4.5');
    for (const value of integrity.keys()) {
      const paren = section.match(new RegExp(`\`${value}\` \\(([^)]*)\\)`));
      assert.ok(paren, `spec §4.4 explains ${value}`);
      assert.strictEqual(m.INTEGRITY_MEANINGS[value], paren[1].split(';')[0].trim(), `${value} meaning`);
    }
  }],
  ['the two kinds of integrity check and their labels are the vocabulary\'s (T820)', (m) => {
    const kinds = vocabSection('integrity_kinds');
    assert.deepStrictEqual([...m.INTEGRITY_KINDS], [...kinds.keys()]);
    for (const [kind, entry] of kinds) assert.strictEqual(m.INTEGRITY_KIND_LABELS[kind], entry.label, `${kind} label`);
    assert.strictEqual(Object.keys(m.INTEGRITY_KIND_LABELS).length, 2);
    assert.deepStrictEqual([m.integrityTitle('catalytic'), m.integrityTitle('domain'), m.integrityTitle(null)], ['Catalytic integrity', 'Domain integrity', m.INTEGRITY_CHECK_TITLE]);
    assert.strictEqual(m.INTEGRITY_CHECK_TITLE, 'Integrity check');
  }],
  ['the flags and the rule that sets each are the vocabulary\'s; the policy titles are spec §6.2\'s', (m) => {
    const flags = vocabSection('flags');
    assert.deepStrictEqual([...m.FLAG_NAMES], [...flags.keys()]);
    for (const [flag, entry] of flags) assert.strictEqual(m.FLAG_SET_BY[flag], entry.set_by, `${flag} set by`);
    const policies = specBetween('### 6.2 The policies', '## 7. Declared overlaps');
    const titles = [...policies.matchAll(/- \*\*(P\d+) ([^*]+?)\.?\*\*/g)].map((x) => [x[1], x[2]]);
    assert.strictEqual(titles.length, 20, 'spec §6.2 lists P1 to P20');
    assert.deepStrictEqual(Object.entries(m.POLICY_TITLES), titles);
  }],
  ['the evidence classes and ECO terms, the annotators and reconciliation are the vocabulary\'s', (m) => {
    const classes = vocabSection('evidence_classes');
    assert.deepStrictEqual(Object.keys(m.EVIDENCE_CLASS_ECO), [...classes.keys()]);
    for (const [name, entry] of classes) assert.deepStrictEqual(m.EVIDENCE_CLASS_ECO[name], { id: entry.eco_id, label: entry.eco_label }, name);
    const annotators = vocabSection('annotators');
    const reconcilers = [...annotators].filter(([, entry]) => entry.reconciliation === true).map(([name]) => name);
    assert.deepStrictEqual(reconcilers, [m.RECONCILE_ANNOTATOR]);
    // T677 + T689: an annotator the vocabulary declares before its card builds it (`built: false`) is not in the web's list, so no page says it "did not run"
    assert.deepStrictEqual([...m.ANNOTATORS], [...annotators].filter(([name, entry]) => name !== m.RECONCILE_ANNOTATOR && entry.built !== false).map(([name]) => name));
  }],
  ['the level E1 and the function that transfers are two things, and a gene that has the first and not the second says why (T468)', (m) => {
    // the vocabulary's E1 definition is the one the web shows, and spec P1 holds the sentence the drawer prints beside such a gene
    assert.strictEqual(m.LEVEL_DEFINITIONS.E1, vocabSection('levels').get('E1').definition);
    const p1 = specBetween('### 6.2 The policies', '## 7. Declared overlaps').replace(/`/g, '').replace(/\s+/g, ' ');
    // a real E1 gene with a reaction class carries no reason; the same gene as a version-4 report writes it for a reference that shows no activity
    const b1 = bgcOf('BGC_001_NC_007199.1');
    const gene = geneOf(b1, 'AFUA_6G00300');
    const withClass = m.geneAnnotation(gene, b1).gene;
    assert.deepStrictEqual([withClass.level, withClass.reactionClass, withClass.functionWithheld], ['E1', 'EC 2.3.1.50', null]);
    const why = 'its Swiss-Prot entry has experimental evidence of a phenotype, not of an activity';
    gene.annotation.reaction_class = null;
    gene.annotation.function_withheld = why;
    const withheld = m.geneAnnotation(gene, b1).gene;
    assert.deepStrictEqual([withheld.level, withheld.reactionClass, withheld.functionWithheld], ['E1', null, why]);
    // a report written before T468 has no such field: nothing is inferred from a missing reaction class
    delete gene.annotation.function_withheld;
    assert.strictEqual(m.geneAnnotation(gene, b1).gene.functionWithheld, null);
    gene.annotation.function_withheld = '';
    assert.strictEqual(m.geneAnnotation(gene, b1).gene.functionWithheld, null, 'an empty reason is no reason');
  }],
  ['the EC consensus families are the policies\' P17 families, in their order, with the labels the policies give (T474)', (m) => {
    const block = policiesText.slice(policiesText.indexOf('\n  P17:\n'), policiesText.indexOf('\n# What fills GeneAnnotation.integrity'));
    assert.ok(block.length > 100, 'the policies have a P17 block');
    const families = [...block.matchAll(/^ {6}([A-Z]{2,8}):\n {8}label: (.+)$/gm)].map((x) => [x[1], x[2].trim()]);
    assert.deepStrictEqual(Object.entries(m.EC_FAMILY_WORDS), families);
    assert.strictEqual(m.ecFamilyWord('ORTH'), 'orthology');
    assert.strictEqual(m.ecFamilyWord('XYZ'), 'XYZ', 'a family this build does not know is printed as recorded');
  }],
  ['a gene summary carries the EC consensus as the report recorded it, and a report written before it says so (T474)', (m) => {
    const b1 = bgcOf('BGC_001_NC_007199.1');
    const gene = geneOf(b1, 'AFUA_6G00300');
    const old = m.geneAnnotation(gene, b1).gene;
    assert.deepStrictEqual([old.ecConsensus, old.ecVotes, old.ec], [false, [], ['EC:2.3.1.50']], 'a summary with no ec_rule_version is the old unfiltered union');
    const source = (family, annotator, evidence_id, ec, note = null) => ({ family, annotator, evidence_id, ec, note });
    gene.annotation.ec = ['EC:2.3.1.-'];
    gene.annotation.ec_rule_version = '1';
    gene.annotation.ec_votes = [
      { ec: 'EC:2.3.1.-', depth: 3, families: ['ORTH', 'REF'], sources: [source('ORTH', 'eggnog_mapper', 'a'.repeat(20), 'EC:2.3.1.50'), source('REF', 'reference_homology', 'b'.repeat(20), 'EC:2.3.1.-', 'cut')], status: 'accepted', reason: null, enzyme_name: 'Transferring groups other than amino-acyl groups' },
      { ec: 'EC:2.3.1.50', depth: 4, families: ['ORTH'], sources: [source('ORTH', 'eggnog_mapper', 'a'.repeat(20), 'EC:2.3.1.50')], status: 'single_family', reason: null, enzyme_name: null },
      { ec: 'EC:2.3.1.99', depth: 4, families: ['ORTH', 'ML'], sources: [source('ORTH', 'eggnog_mapper', 'c'.repeat(20), 'EC:2.3.1.99')], status: 'rejected', reason: 'ENZYME lists it as deleted', enzyme_name: null },
    ];
    const view = m.geneAnnotation(gene, b1).gene;
    assert.strictEqual(view.ecConsensus, true);
    assert.deepStrictEqual(view.ec, ['EC:2.3.1.-']);
    assert.deepStrictEqual(view.ecVotes.map((v) => [v.ec, v.status, v.families, v.familyWords, v.reason, v.enzymeName]), [
      ['EC:2.3.1.-', 'accepted', ['ORTH', 'REF'], ['orthology', 'characterised reference'], null, 'Transferring groups other than amino-acyl groups'],
      ['EC:2.3.1.50', 'single_family', ['ORTH'], ['orthology'], null, null],
      ['EC:2.3.1.99', 'rejected', ['ORTH', 'ML'], ['orthology', 'learned predictor'], 'ENZYME lists it as deleted', null],
    ]);
    assert.deepStrictEqual(view.ecVotes[0].sources.map((s) => [s.family, s.annotator, s.evidenceId, s.ec, s.note]), [
      ['ORTH', 'eggnog_mapper', 'a'.repeat(20), 'EC:2.3.1.50', null],
      ['REF', 'reference_homology', 'b'.repeat(20), 'EC:2.3.1.-', 'cut'],
    ]);
    gene.annotation.ec_votes = [{ status: 'accepted' }, 'text', { ec: 'EC:1.1.1.1', status: 'accepted', families: 'ORTH' }];
    assert.deepStrictEqual(m.geneAnnotation(gene, b1).gene.ecVotes.map((v) => [v.ec, v.families]), [['EC:1.1.1.1', []]], 'a vote with no ec or status is dropped; nothing is made up');
  }],
  ['the protein class labels are the class map\'s, every class and nothing else', (m) => {
    const classes = [...classMapText.matchAll(/^ {2}- id: (\S+)\n {4}label: (.+)$/gm)].map((x) => [x[1], x[2].trim()]);
    assert.ok(classes.length >= 40, `the class map's classes are found (${classes.length})`);
    assert.strictEqual((classMapText.match(/^ {2}- id: /gm) ?? []).length, classes.length, 'every class has its label on the next line');
    assert.deepStrictEqual(Object.entries(m.CLASS_LABELS), classes);
  }],
];

const SENTENCES = [
  ['the page\'s own sentences say what is or is not in the dataset, in the step catalogue\'s titles', (m) => {
    assert.strictEqual(
      m.ANNOTATION_NOT_IN_DATASET,
      'The loaded dataset holds no BGC Annotate summary for this cluster: BGC Annotate has not run on this sample (it runs beside Chemical Structure, so it may still be running), its run made no summary, or its report was written for another BGC Mining result and was not merged.',
    );
    assert.strictEqual(
      m.ANNOTATION_NO_ANNOTATOR,
      'BGC Annotate ran no annotator on this sample, so nothing was annotated: its report gives every gene of this cluster the role Unknown at level E5 with no annotator run on it. That is the absence of an annotation, not a finding.',
    );
    // T351: the same two states for the whole sample, on the step page
    assert.strictEqual(
      m.ANNOTATION_NONE_IN_DATASET,
      'The loaded dataset holds no BGC Annotate summary for any cluster: BGC Annotate has not run on this sample (it runs beside Chemical Structure, so it may still be running), its run made no summary, or its report was written for another BGC Mining result and was not merged.',
    );
    assert.strictEqual(
      m.ANNOTATION_NO_ANNOTATOR_ANY,
      'BGC Annotate ran no annotator on this sample, so nothing was annotated: its report gives every gene of every cluster the role Unknown at level E5 with no annotator run on it. That is the absence of an annotation, not a finding.',
    );
    assert.strictEqual(m.GENE_NOT_IN_SUMMARY, "BGC Annotate's summary of this cluster does not list this gene: its report was written for another BGC Mining result. Re-run BGC Annotate on this sample.");
    assert.strictEqual(m.GENE_EVIDENCE_LOADING, "Loading the evidence rows behind this cluster's gene summaries from the server.");
    assert.strictEqual(m.GENE_EVIDENCE_FAILED, "The server did not give the evidence rows of this cluster's genes:");
    assert.strictEqual(m.GENE_EVIDENCE_NOT_SERVED, "This dataset was opened from a file, so there is no sample on the server to ask for the evidence rows of this cluster's genes: they are in bgc_annotate/evidence/<annotator>.tsv of the sample's results, one row per feature, under the evidence ids listed here.");
    assert.strictEqual(m.GENE_EVIDENCE_NOT_FOUND, "The summary lists these evidence ids and the sample's evidence tables (bgc_annotate/evidence/<annotator>.tsv) hold no row of this gene under them: the tables and the report come from different runs, or a table was removed. Re-run BGC Annotate on this sample.");
    assert.strictEqual('GENE_ROWS_NOT_SENT' in m, false, 'T352 replaced the sentence that said the rows are not sent');
    assert.strictEqual(m.CONTEXT_ROWS_LOADING, "Loading this cluster's BGC-level evidence rows from the server.");
    assert.strictEqual(m.CONTEXT_ROWS_FAILED, "The server did not give this cluster's BGC-level evidence rows:");
    assert.strictEqual(m.CONTEXT_ROWS_NOT_SERVED, "This dataset was opened from a file, so there is no sample on the server to ask for this cluster's BGC-level evidence rows: they are in bgc_annotate/evidence/<annotator>.bgc.tsv of the sample's results.");
    assert.strictEqual(m.CONTEXT_ROWS_NONE, 'BGC Annotate recorded no BGC-level evidence row for this cluster.');
    assert.strictEqual(m.GENE_NOT_SEARCHED, 'No annotator searched this gene.');
    assert.strictEqual(m.BGC_ANNOTATE_COMMAND, 'funsuite bgc-annotate results/<sample>');
  }],
];

const REAL = [
  ['every real gene\'s role and level are said as the summary reconciliation wrote for it says them', (m) => {
    let genes = 0;
    for (const bgc of [...FIXTURE.bgcs, FIXTURE.no_annotator_bgc]) {
      for (const gene of bgc.genes) {
        const summary = gene.annotation.summary;
        assert.ok(summary.startsWith(`${m.roleWord(gene.annotation.role)} (${gene.annotation.level})`), `${gene.locus_tag}: "${summary}"`);
        if (gene.annotation.protein_class) assert.ok(summary.includes(`Class: ${m.classWord(gene.annotation.protein_class)}`), `${gene.locus_tag} class`);
        genes += 1;
      }
    }
    assert.ok(genes >= 15, `${genes} real genes`);
  }],
  ['BGC_005 (three genes, three BGC-level rows) is the summary the dataset holds', (m) => {
    const view = m.bgcAnnotation(bgcOf('BGC_005_NC_007199.1'));
    assert.strictEqual(view.state, 'annotated');
    const s = view.summary;
    assert.strictEqual(s.bgcId, 'BGC_005_NC_007199.1');
    assert.strictEqual(s.genes, 3);
    assert.deepStrictEqual(s.roles.map((r) => [r.key, r.word, r.count]), [
      ['scaffold_biosynthesis', 'Scaffold biosynthesis', 1],
      ['regulation', 'Regulation', 1],
      ['unknown_conserved', 'Unknown, conserved', 1],
    ]);
    assert.strictEqual(s.roles[1].meaning, 'pathway-specific or global regulator (P12)');
    assert.deepStrictEqual(s.levels.map((l) => [l.key, l.count]), [['E1', 0], ['E2', 0], ['E3', 3], ['E4', 0], ['E5', 0]]);
    assert.deepStrictEqual(s.tailoring, []);
    assert.deepStrictEqual(s.tfFamilies, { state: 'values', values: ['IPR001138', 'PF04082'] });
    assert.deepStrictEqual(s.tcFamilies, { state: 'none' });
    assert.deepStrictEqual(s.integrity, { state: 'fraction', fraction: 1, parts: { competent: 1, assessed: 1 } });
    assert.deepStrictEqual(s.unknown, { fraction: 1 / 3, unknown: 1, genes: 3 });
    assert.deepStrictEqual(s.annotatorsRun, ALL_ANNOTATORS);
    // T339: the opt-in cupp was not asked for in the run the records come from, so the cluster says it did not run; T471, T492: the tree
    // predates the HIT-EC, KofamScan, phibase (T679), virulence_families (T680), effector_predict (T682), funvfpred (T683) and self_resistance (T692) annotators: it lists no run of them, so the cluster says they did not run either
    assert.deepStrictEqual(s.annotatorsNotRun, ['kofamscan', 'cupp', 'ec_predictor_hitec', 'contp', 'phibase', 'virulence_families', 'effector_predict', 'host_localization', 'funvfpred', 'self_resistance', 'structure_search', 'curated_match']);
    assert.strictEqual(s.method, 'funsuite-heuristic:annotation-reconcile');
    // T350: the dataset carries no BGC-level row, so the page asks (`inlineContextRows` null) and the rows are the server's answer
    assert.strictEqual(s.inlineContextRows, null);
    const rows = rowsOf(m, 'BGC_005_NC_007199.1');
    assert.strictEqual(rows.state, 'rows');
    assert.strictEqual(rows.total, 3);
    assert.deepStrictEqual(rows.groups.map((g) => `${g.annotator}/${g.featureType}:${g.rows.length}`), [
      'context_ingest/corefinder_product_class:1',
      'context_ingest/funbgcs_similar_bgc:1',
      'context_ingest/gcf_membership:1',
    ]);
    assert.deepStrictEqual(rows.groups[1].rows[0], {
      evidenceId: 'fefdd038cfa912c1aa58',
      annotator: 'context_ingest',
      tool: 'funbgcex',
      toolVersion: '1.0.1',
      method: 'upstream:funbgcex@1.0.1',
      database: 'FunBGCs funbgcex-1.0.1',
      featureType: 'funbgcs_similar_bgc',
      featureId: 'FunBGCs:FBGC00814',
      label: rows.groups[1].rows[0].label,
      levelHint: 'E4',
      levelHintName: 'ML, structural or heuristic only',
      evidenceClass: 'imported_tool_output',
      ecoId: 'ECO:0000313',
      position: null,
      score: '5.1 (funbgcex_similarity_score)',
      qualifiers: [
        { key: 'accession', value: 'FBGC00814' },
        { key: 'db_version_source', value: 'pinned' },
        { key: 'metabolite', value: 'asperpentyn' },
        { key: 'not_mibig', value: 'an entry of the FunBGCs database FunBGCeX ships (T134)' },
        { key: 'similarity_column', value: 'Similarity score' },
      ],
    });
  }],
  ['BGC_002 says its tailoring profile by the class map\'s words', (m) => {
    const s = m.bgcAnnotation(bgcOf('BGC_002_NC_007199.1')).summary;
    assert.deepStrictEqual(s.tailoring, [{ classId: 'ustya_family_oxidase', word: 'UstYa-family (DUF3328) oxidase', count: 1 }]);
    assert.deepStrictEqual(s.tfFamilies, { state: 'none' });
    assert.deepStrictEqual(s.integrity, { state: 'fraction', fraction: 1, parts: { competent: 1, assessed: 1 } });
  }],
  ['BGC_001\'s rows on the genome say where they are, with the score\'s kind', (m) => {
    const rows = rowsOf(m, 'BGC_001_NC_007199.1');
    // The records predate T370, which stopped writing antiSMASH's TFBS hits (decision 42: every PWM is bacterial; the
    // vocabulary keeps `antismash_tfbs` retired): a report written before still carries the rows and they render as recorded.
    const tfbs = rows.groups.find((g) => g.featureType === 'antismash_tfbs');
    const dasr = tfbs.rows.find((r) => r.featureId === 'DasR(+)');
    assert.strictEqual(dasr.position, '131,871–131,886 on the genome');
    assert.strictEqual(dasr.score, '20.83 (pwm_score)');
    assert.strictEqual(dasr.levelHint, 'E5');
    assert.strictEqual(dasr.database, null);
    const blast = rows.groups.find((g) => g.featureType === 'antismash_clusterblast').rows[0];
    assert.strictEqual(blast.database, 'antiSMASH ClusterBlast antismash-8.0.4');
    assert.strictEqual(blast.score, '3 (clusterblast_similarity_percent)');
    assert.strictEqual(blast.position, null);
  }],
  ['a fraction the genes on the page do not give is shown without parts (BGC_007, trimmed to two of its genes)', (m) => {
    const s = m.bgcAnnotation(bgcOf('BGC_007_NC_007199.1')).summary;
    assert.deepStrictEqual(s.integrity, { state: 'fraction', fraction: 0.625, parts: null });
  }],
  ['the real genes are the table\'s rows', (m) => {
    const b1 = bgcOf('BGC_001_NC_007199.1');
    const e1 = m.geneAnnotation(geneOf(b1, 'AFUA_6G00300'), b1);
    assert.strictEqual(e1.state, 'annotated');
    const g = e1.gene;
    assert.deepStrictEqual(
      [g.role, g.roleWord, g.level, g.levelName, g.classId, g.classWord, g.reactionClass, g.ec],
      ['other_enzymatic', 'Other enzymatic', 'E1', 'Characterized reference, no catalytic site lost', 'plp_dependent_enzyme', "pyridoxal 5'-phosphate-dependent enzyme", 'EC 2.3.1.50', ['EC:2.3.1.50']],
    );
    assert.deepStrictEqual(g.integrity, { state: 'value', value: { status: 'competent', word: 'competent', meaning: 'every essential residue present', assessed: true, degraded: false, kind: null, title: 'Integrity check', source: null, sourceWords: null } });
    assert.deepStrictEqual(g.localization, { state: 'value', value: 'Endoplasmic reticulum' });
    assert.deepStrictEqual(g.tmCount, { state: 'value', value: 0 });
    assert.deepStrictEqual([g.flags, g.conflicts, g.evidenceIds.length, g.searched, g.notSearched, g.notRun], [[], [], 6, ALL_ANNOTATORS, [], ['kofamscan', 'cupp', 'ec_predictor_hitec', 'contp', 'phibase', 'virulence_families', 'effector_predict', 'host_localization', 'funvfpred', 'self_resistance', 'structure_search', 'curated_match']]);
    assert.strictEqual(g.proteinId, geneOf(b1, 'AFUA_6G00300').annotation.protein_id);

    const e5 = m.geneAnnotation(geneOf(b1, 'AFUA_6G00380'), b1).gene;
    assert.deepStrictEqual([e5.role, e5.roleWord, e5.level, e5.levelName, e5.classWord, e5.roleMibig], ['unknown', 'Unknown', 'E5', 'Nothing informative', null, []]);
    assert.deepStrictEqual(e5.flags.map((f) => [f.flag, f.setBy, f.setByWords]), [['membership_support_weak', 'P13', 'P13: Membership support']]);
    assert.strictEqual(e5.flags[0].reason, geneOf(b1, 'AFUA_6G00380').annotation.flags[0].reason);

    const tc = m.geneAnnotation(geneOf(b1, 'AFUA_6G00412'), b1).gene;
    assert.deepStrictEqual([tc.roleWord, tc.classId, tc.subclass, tc.integrity.value.word, tc.integrity.value.assessed, tc.localization.value, tc.tmCount.value], ['Transport', 'secondary_transporter', '2.A.3', 'not applicable', false, 'Lysosome/Vacuole', 10]);
    assert.deepStrictEqual(tc.roleMibig, ['Transport']);

    const b6 = bgcOf('BGC_006_NC_007199.1');
    const p450 = m.geneAnnotation(geneOf(b6, 'AFUA_6G08460'), b6).gene;
    assert.deepStrictEqual([p450.level, p450.levelName, p450.classWord, p450.subclass], ['E2', 'Specialized classifier or curated model, catalytic site verified', 'cytochrome P450', 'PTHR24287']);

    const b7 = bgcOf('BGC_007_NC_007199.1');
    const te = m.geneAnnotation(geneOf(b7, 'AFUA_6G09470'), b7).gene;
    assert.deepStrictEqual([te.roleWord, te.classWord, te.ec], ['Transposable-element-derived', 'transposable-element-derived protein (transposase, integrase or reverse transcriptase)', ['EC:3.1.1.79', 'EC:4.1.1.105', 'EC:4.1.1.28']]);
    const truncated = m.geneAnnotation(geneOf(b7, 'AFUA_6G09520'), b7).gene;
    assert.deepStrictEqual(truncated.integrity.value, { status: 'truncated_model', word: 'truncated model', meaning: 'the alignment covers less than 70 % of the model', assessed: true, degraded: false, kind: null, title: 'Integrity check', source: null, sourceWords: null });

    const b8 = bgcOf('BGC_008_NC_007199.1');
    const conflicted = m.geneAnnotation(geneOf(b8, 'AFUA_6G12050'), b8).gene;
    assert.deepStrictEqual(conflicted.conflicts.map((c) => [c.policy, c.policyWords]), [['P1', 'P1: Sequence similarity is family evidence'], ['P10', 'P10: Core calls']]);
    assert.deepStrictEqual(conflicted.conflicts.map((c) => c.note), geneOf(b8, 'AFUA_6G12050').annotation.conflicts.map((c) => c.note));
    assert.deepStrictEqual(conflicted.conflicts[0].evidenceIds, geneOf(b8, 'AFUA_6G12050').annotation.conflicts[0].evidence_ids);

    const b9 = bgcOf('BGC_009_NC_007199.1');
    const degraded = m.geneAnnotation(geneOf(b9, 'AFUA_6G13970'), b9).gene;
    assert.deepStrictEqual(degraded.integrity.value, { status: 'degraded', word: 'degraded', meaning: 'at least one essential residue lost', assessed: true, degraded: true, kind: null, title: 'Integrity check', source: null, sourceWords: null });
    assert.strictEqual(degraded.summary, geneOf(b9, 'AFUA_6G13970').annotation.summary);
  }],
  ['a real run that ran no annotator is the not-computed state, for the BGC and for each of its genes', (m) => {
    const bgc = clone(FIXTURE.no_annotator_bgc);
    const view = m.bgcAnnotation(bgc);
    assert.deepStrictEqual(view, { state: 'no_annotator', note: m.ANNOTATION_NO_ANNOTATOR, bgcId: 'BGC_002_NC_007199.1', genes: 2, method: 'funsuite-heuristic:annotation-reconcile' });
    for (const gene of bgc.genes) assert.deepStrictEqual(m.geneAnnotation(gene, bgc), { state: 'no_annotator', note: m.ANNOTATION_NO_ANNOTATOR });
    assert.ok(bgc.genes.every((gene) => gene.annotation.summary === 'Unknown (E5): no annotator ran on this gene.'), 'the real report says so too');
  }],
];

const EDGES = [
  ['no summary in the dataset is said so, for the BGC and its genes', (m) => {
    for (const annotation of [null, undefined, 'x', [], 3]) {
      assert.deepStrictEqual(m.bgcAnnotation({ annotation, genes: [] }), { state: 'not_in_dataset', note: m.ANNOTATION_NOT_IN_DATASET });
      assert.deepStrictEqual(m.geneAnnotation({ locus_tag: 'g', annotation: null }, { annotation }), { state: 'not_in_dataset', note: m.ANNOTATION_NOT_IN_DATASET });
    }
    assert.deepStrictEqual(m.bgcAnnotation(null), { state: 'not_in_dataset', note: m.ANNOTATION_NOT_IN_DATASET });
    assert.strictEqual(m.hasAnnotatorSummary({ annotation: null }), false);
    assert.strictEqual(m.hasAnnotatorSummary(bgcOf('BGC_002_NC_007199.1')), true);
    assert.strictEqual(m.hasAnnotatorSummary(clone(FIXTURE.no_annotator_bgc)), false);
  }],
  ['the dataset the server serves holds no BGC-level row, so the page asks; one written before T350 is read as it stands', (m) => {
    const bgc = bgcOf('BGC_005_NC_007199.1');
    assert.ok(!('context_rows' in bgc.annotation), 'the fixture is the dataset as T350 serves it');
    assert.strictEqual(m.inlineContextRows(bgc), null);
    assert.strictEqual(m.bgcAnnotation(bgc).summary.inlineContextRows, null);
    for (const annotation of [null, undefined, 'x', []]) assert.strictEqual(m.inlineContextRows({ annotation }), null);
    assert.strictEqual(m.inlineContextRows(null), null);
    // a key that is not an object of rows is no record of rows
    for (const value of [null, undefined, 'x', 3, []]) {
      bgc.annotation.context_rows = value;
      assert.strictEqual(m.inlineContextRows(bgc), null, JSON.stringify(value));
    }
    // a record of none is not the rows being absent
    bgc.annotation.context_rows = {};
    assert.deepStrictEqual(m.inlineContextRows(bgc), { state: 'none', note: m.CONTEXT_ROWS_NONE });
    // the rows a dataset of before T350 holds are the rows the server gives
    bgc.annotation.context_rows = responseOf('BGC_005_NC_007199.1').context_rows;
    assert.deepStrictEqual(m.inlineContextRows(bgc), rowsOf(m, 'BGC_005_NC_007199.1'));
    assert.deepStrictEqual(m.bgcAnnotation(bgc).summary.inlineContextRows, rowsOf(m, 'BGC_005_NC_007199.1'));
  }],
  ['the server\'s answer is the rows, none, or an error in the server\'s words; it is never taken for another cluster\'s', (m) => {
    const id = 'BGC_005_NC_007199.1';
    assert.strictEqual(rowsOf(m, id).state, 'rows');
    const none = { ...responseOf(id), count: 0, context_rows: {} };
    assert.deepStrictEqual(m.contextRowsFromResponse(none, id), { state: 'none', note: m.CONTEXT_ROWS_NONE });
    for (const payload of [null, undefined, 'x', 3, [], {}, { bgc_id: id }, { bgc_id: id, context_rows: null }, { bgc_id: id, context_rows: [] }]) {
      const view = m.contextRowsFromResponse(payload, id);
      assert.deepStrictEqual(view, { state: 'error', note: `${m.CONTEXT_ROWS_FAILED} its answer holds no object of evidence rows.` }, JSON.stringify(payload));
    }
    assert.deepStrictEqual(m.contextRowsFromResponse(responseOf('BGC_001_NC_007199.1'), id), {
      state: 'error',
      note: `${m.CONTEXT_ROWS_FAILED} its answer is for BGC BGC_001_NC_007199.1, not ${id}.`,
    });
    assert.deepStrictEqual(m.contextRowsFromResponse({ ...responseOf(id), bgc_id: undefined }, id).state, 'error');
    // a row with no id or annotator is no row (the producer always writes both)
    const broken = responseOf(id);
    for (const row of Object.values(broken.context_rows)) delete row.annotator;
    assert.deepStrictEqual(m.contextRowsFromResponse(broken, id), { state: 'none', note: m.CONTEXT_ROWS_NONE });
  }],
  ['a refusal is said in the page\'s words and the server\'s own, an empty one without a dangling colon', (m) => {
    assert.deepStrictEqual(m.contextRowsFailed('Sample \'S\' has no BGC Annotate report.'), {
      state: 'error',
      note: "The server did not give this cluster's BGC-level evidence rows: Sample 'S' has no BGC Annotate report.",
    });
    assert.deepStrictEqual(m.contextRowsFailed('  '), { state: 'error', note: "The server did not give this cluster's BGC-level evidence rows." });
    assert.strictEqual(m.CONTEXT_ROWS_LOADING_VIEW.state, 'loading');
    assert.deepStrictEqual(m.CONTEXT_ROWS_NOT_SERVED_VIEW, { state: 'not_served', note: m.CONTEXT_ROWS_NOT_SERVED });
  }],
  ['the groups follow the vocabulary\'s order of the annotators, not the alphabet', (m) => {
    const id = 'BGC_005_NC_007199.1';
    const body = responseOf(id);
    const [first, row] = Object.entries(body.context_rows)[0];
    body.context_rows[`${first}x`] = { ...row, evidence_id: `${first}x`, annotator: 'interproscan_ingest', feature_type: 'domain' };
    const groups = m.contextRowsFromResponse(body, id).groups.map((g) => g.annotator);
    assert.deepStrictEqual(groups, ['interproscan_ingest', 'context_ingest', 'context_ingest', 'context_ingest']);
  }],
  ['a list one annotator fills is "not run" without it and "none" when it ran and found none', (m) => {
    const bgc = bgcOf('BGC_005_NC_007199.1');
    bgc.annotation.tools_run = bgc.annotation.tools_run.filter((name) => !['transcription_factors', 'tcdb', 'catalytic_integrity'].includes(name));
    const s = m.bgcAnnotation(bgc).summary;
    assert.deepStrictEqual(s.tfFamilies, { state: 'not_run', annotator: 'transcription_factors' });
    assert.deepStrictEqual(s.tcFamilies, { state: 'not_run', annotator: 'tcdb' });
    assert.deepStrictEqual(s.integrity, { state: 'not_run' });
    assert.deepStrictEqual(s.annotatorsNotRun, ['kofamscan', 'cupp', 'tcdb', 'transcription_factors', 'catalytic_integrity', 'ec_predictor_hitec', 'contp', 'phibase', 'virulence_families', 'effector_predict', 'host_localization', 'funvfpred', 'self_resistance', 'structure_search', 'curated_match']);
    const assessed = bgcOf('BGC_005_NC_007199.1');
    assessed.annotation.integrity_fraction = null;
    assert.deepStrictEqual(m.bgcAnnotation(assessed).summary.integrity, { state: 'none_assessed' });
    const noGenes = bgcOf('BGC_005_NC_007199.1');
    noGenes.annotation.unknown_fraction = null;
    assert.strictEqual(m.bgcAnnotation(noGenes).summary.unknown, null);
  }],
  ['a role with no gene is left out, every level is listed', (m) => {
    const s = m.bgcAnnotation(bgcOf('BGC_005_NC_007199.1')).summary;
    assert.ok(s.roles.every((r) => r.count > 0));
    assert.strictEqual(s.levels.length, 5);
  }],
  ['a gene the summary does not list, or with no summary of its own, is said so', (m) => {
    const bgc = bgcOf('BGC_002_NC_007199.1');
    const gene = bgc.genes[0];
    assert.deepStrictEqual(m.geneAnnotation({ ...gene, annotation: null }, bgc), { state: 'not_in_summary', note: m.GENE_NOT_IN_SUMMARY });
    bgc.annotation.locus_tags = bgc.annotation.locus_tags.filter((tag) => tag !== gene.locus_tag);
    assert.deepStrictEqual(m.geneAnnotation(gene, bgc), { state: 'not_in_summary', note: m.GENE_NOT_IN_SUMMARY });
  }],
  ['a value one annotator sets is "not run" without it on the gene, and "none" when it ran', (m) => {
    const bgc = bgcOf('BGC_002_NC_007199.1');
    const gene = bgc.genes[0];
    gene.annotation.integrity = null;
    gene.annotation.localization = null;
    gene.annotation.tm_count = null;
    let g = m.geneAnnotation(gene, bgc).gene;
    // T501: a null transmembrane count is "not assessed" (never 0 helices); nothing flags it here, so the words are the fixed sentence
    assert.deepStrictEqual(
      [g.integrity, g.localization, g.tmCount],
      [{ state: 'none' }, { state: 'none' }, { state: 'not_assessed', flagged: false, words: m.TM_NOT_ASSESSED_WORDS }],
    );
    gene.annotation.tools_run = gene.annotation.tools_run.filter((name) => !['catalytic_integrity', 'localization'].includes(name));
    g = m.geneAnnotation(gene, bgc).gene;
    assert.deepStrictEqual(g.integrity, { state: 'not_run', annotator: 'catalytic_integrity' });
    assert.deepStrictEqual(g.localization, { state: 'not_run', annotator: 'localization' });
    assert.deepStrictEqual(g.tmCount, { state: 'not_run', annotator: 'localization' });
    assert.deepStrictEqual(g.notSearched, ['catalytic_integrity', 'localization']);
    assert.deepStrictEqual(g.notRun, ['kofamscan', 'cupp', 'ec_predictor_hitec', 'contp', 'phibase', 'virulence_families', 'effector_predict', 'host_localization', 'funvfpred', 'self_resistance', 'structure_search', 'curated_match']);
  }],
  ['a transmembrane count is a number (zero included), "not assessed" when null, and the flag\'s recorded reason says why (T501)', (m) => {
    // BGC_002's first gene, DERIVED: the real records hold no gene DeepTMHMM2 gave no full-length topology (Af293 has none), so the count and flag are set on it
    const bgc = bgcOf('BGC_002_NC_007199.1');
    const gene = bgc.genes[0];
    gene.annotation.tm_count = 0;
    assert.deepStrictEqual(m.geneAnnotation(gene, bgc).gene.tmCount, { state: 'value', value: 0 }, 'zero helices is a count');
    gene.annotation.tm_count = null;
    const plain = m.geneAnnotation(gene, bgc).gene.tmCount;
    assert.deepStrictEqual(plain, { state: 'not_assessed', flagged: false, words: m.TM_NOT_ASSESSED_WORDS });
    assert.strictEqual(m.TM_NOT_ASSESSED_WORDS, 'Not assessed: no transmembrane count is recorded for this protein.');
    const reason = 'DeepTMHMM2 gave the protein no full-length topology (DeepTMHMM2 wrote no prediction for it) and no other transmembrane source answered, so its transmembrane segments are not assessed (P7)';
    gene.annotation.flags = [{ flag: 'tm_topology_not_assessed', reason, evidence_ids: [] }];
    const flagged = m.geneAnnotation(gene, bgc).gene;
    assert.deepStrictEqual(flagged.tmCount, { state: 'not_assessed', flagged: true, words: `${m.TM_NOT_ASSESSED_LEAD} ${reason}` });
    assert.strictEqual(m.TM_NOT_ASSESSED_LEAD, 'Not assessed:');
    assert.deepStrictEqual([flagged.flags[0].flag, flagged.flags[0].setBy, flagged.flags[0].reason], ['tm_topology_not_assessed', 'P7', reason]);
    // the flag without a reason keeps the fixed words; a gene localization did not search is "not run", flag or no flag
    gene.annotation.flags = [{ flag: 'tm_topology_not_assessed', reason: null, evidence_ids: [] }];
    assert.deepStrictEqual(m.geneAnnotation(gene, bgc).gene.tmCount, { state: 'not_assessed', flagged: true, words: m.TM_NOT_ASSESSED_WORDS });
    gene.annotation.tools_run = gene.annotation.tools_run.filter((name) => name !== 'localization');
    assert.deepStrictEqual(m.geneAnnotation(gene, bgc).gene.tmCount, { state: 'not_run', annotator: 'localization' });
    assert.strictEqual(m.TM_NOT_ASSESSED_CAPTION, 'TM segments: not assessed');
  }],
  ['an E1 gene no residue rule read carries its flag with the recorded reason, set by P16 (T438)', (m) => {
    // BGC_002's first gene, DERIVED: the real tree of the card holds the flagged genes only in a run made after it
    const bgc = bgcOf('BGC_002_NC_007199.1');
    const gene = bgc.genes[0];
    const unread = 'no catalytic-integrity residue check read the gene (integrity not_assessed: no residue rule covers its domains), so E1 rests on the characterized reference alone (P16)';
    const truncated = 'a catalytic domain is truncated (PF00067, alignment 55% of the model\'s extent) but the alignment reaches every essential site, so E1 stays (P16)';
    gene.annotation.flags = [
      { flag: 'e1_without_integrity_check', reason: unread, evidence_ids: [] },
      { flag: 'e1_truncated_integrity', reason: truncated, evidence_ids: [] },
    ];
    const view = m.geneAnnotation(gene, bgc).gene;
    assert.deepStrictEqual(view.flags.map((f) => [f.flag, f.setBy, f.reason]), [
      ['e1_without_integrity_check', 'P16', unread],
      ['e1_truncated_integrity', 'P16', truncated],
    ]);
    assert.ok(m.FLAG_NAMES.includes('e1_without_integrity_check') && m.FLAG_NAMES.includes('e1_truncated_integrity'));
    assert.strictEqual(m.LEVEL_NAMES.E1, 'Characterized reference, no catalytic site lost');
  }],
  ['a prenyltransferase that may be a tailoring enzyme carries its flag with the recorded reason, set by P10', (m) => {
    // BGC_002's first gene, DERIVED: of the kept results one Starship gene carries the flag, and no gene of this tree does
    const bgc = bgcOf('BGC_002_NC_007199.1');
    const gene = bgc.genes[0];
    const reason =
      'a dimethylallyl tryptophan synthase-type prenyltransferase is the scaffold enzyme of some clusters and a tailoring enzyme of others: its BGC also holds the scaffold gene G2 (NRPS-like enzyme (adenylation and thiolation domains)), and no characterized reference gives this gene its role (P10)';
    gene.annotation.flags = [{ flag: 'core_or_tailoring_ambiguous', reason, evidence_ids: [] }];
    const view = m.geneAnnotation(gene, bgc).gene;
    assert.deepStrictEqual(view.flags.map((f) => [f.flag, f.setBy, f.reason]), [['core_or_tailoring_ambiguous', 'P10', reason]]);
    // the vocabulary lists it beside P10's two other flags
    assert.deepStrictEqual(m.FLAG_NAMES.slice(m.FLAG_NAMES.indexOf('core_ml_only'), m.FLAG_NAMES.indexOf('membership_support_weak')), ['core_ml_only', 'core_disagreement', 'core_or_tailoring_ambiguous']);
    assert.strictEqual(m.FLAG_NAMES.length, 18);
  }],
  ['a gene with no usable translation says why no annotator searched it', (m) => {
    const bgc = bgcOf('BGC_002_NC_007199.1');
    const gene = bgc.genes[0];
    Object.assign(gene.annotation, {
      role: 'unknown', level: 'E5', tools_run: [], evidence_ids: [],
      flags: [{ flag: 'no_usable_translation', reason: 'the translation holds an internal stop (*) at residue 4', evidence_ids: [] }],
    });
    const g = m.geneAnnotation(gene, bgc).gene;
    assert.strictEqual(g.noTranslation, 'the translation holds an internal stop (*) at residue 4');
    assert.deepStrictEqual(g.searched, []);
    assert.strictEqual(g.flags[0].setByWords, '§1.5');
  }],
  ['a term the mirrors do not know is shown as recorded, never mapped to another', (m) => {
    assert.strictEqual(m.roleWord('a_newer_role'), 'a_newer_role');
    assert.strictEqual(m.levelWord('E9'), 'E9');
    assert.strictEqual(m.levelWord('E3'), 'E3: Family from sequence models or orthology');
    assert.strictEqual(m.classWord('a_newer_class'), 'a_newer_class');
    assert.strictEqual(m.policyWord('P99'), 'P99');
    assert.strictEqual(m.integrityWord('not_applicable'), 'not applicable');
    const bgc = bgcOf('BGC_002_NC_007199.1');
    const gene = bgc.genes[0];
    Object.assign(gene.annotation, { role: 'a_newer_role', level: 'E9', integrity: 'a_newer_state', protein_class: 'a_newer_class', flags: [{ flag: 'a_newer_flag', reason: null, evidence_ids: [] }] });
    const g = m.geneAnnotation(gene, bgc).gene;
    assert.deepStrictEqual(
      [g.roleWord, g.roleMeaning, g.roleMibig, g.levelName, g.levelDefinition, g.classWord, g.integrity.value.meaning, g.integrity.value.assessed, g.flags[0].setBy, g.flags[0].reason],
      ['a_newer_role', null, [], null, null, 'a_newer_class', null, null, null, null],
    );
  }],
  ['the server\'s gene rows are each gene\'s rows in the order of its ids, with tool, version, method, level hint and qualifiers (BGC_002, real rows)', (m) => {
    const id = 'BGC_002_NC_007199.1';
    const { evidence_ids: ids, response } = genesOf(id);
    const view = m.geneEvidenceFromResponse(response, id);
    assert.strictEqual(view.state, 'rows');
    assert.deepStrictEqual([...view.byGene.keys()], ['AFUA_6G00680', 'AFUA_6G00690']);
    const first = m.geneEvidenceOf(view, 'AFUA_6G00680', ids.AFUA_6G00680);
    assert.strictEqual(first.state, 'rows');
    assert.deepStrictEqual(first.shown.map((r) => r.evidenceId), ids.AFUA_6G00680, 'the rows follow the order of the gene\'s ids');
    assert.deepStrictEqual(first.notFound, []);
    const second = m.geneEvidenceOf(view, 'AFUA_6G00690', ids.AFUA_6G00690);
    assert.deepStrictEqual([second.shown.length, second.notFound], [3, []]);
    // one whole row, as the tables record it
    const golgi = first.shown.find((r) => r.featureId === 'DeepLoc:Golgi_apparatus');
    const recorded = response.gene_rows.AFUA_6G00680[golgi.evidenceId];
    assert.deepStrictEqual(
      { ...golgi, qualifiers: golgi.qualifiers.map((q) => q.key) },
      {
        evidenceId: golgi.evidenceId, annotator: 'localization', tool: 'DeepLoc', toolVersion: '2.1', method: 'upstream:deeploc@2.1', database: null,
        featureType: 'subcellular_location', featureId: 'DeepLoc:Golgi_apparatus', label: 'Golgi apparatus', levelHint: 'E4',
        levelHintName: 'ML, structural or heuristic only', evidenceClass: 'ml_prediction', ecoId: 'ECO:0008004', position: null,
        score: '0.6435 (probability)', qualifiers: Object.keys(recorded.qualifiers),
      },
    );
    // a qualifier is its recorded text: a string as it is, anything else as JSON
    const byKey = Object.fromEntries(golgi.qualifiers.map((q) => [q.key, q.value]));
    assert.strictEqual(byKey.call, 'localization');
    assert.strictEqual(byKey.localization_probabilities, JSON.stringify(recorded.qualifiers.localization_probabilities));
    assert.ok(byKey.localization_probabilities.startsWith('{"Cell membrane":0.33'), byKey.localization_probabilities);
    const integrity = first.shown.find((r) => r.featureType === 'integrity_status');
    assert.strictEqual(integrity.position, '50–272 on the protein');
    assert.strictEqual(Object.fromEntries(integrity.qualifiers.map((q) => [q.key, q.value])).aligned_match_states, JSON.stringify(response.gene_rows.AFUA_6G00680[integrity.evidenceId].qualifiers.aligned_match_states));
    // a position on the protein says so, with the score's kind
    const domain = first.shown.find((r) => r.featureType === 'domain');
    assert.ok(/ on the protein$/.test(domain.position ?? ''), String(domain.position));
  }],
  ['an id the answer holds no row of the gene for is listed apart, never given a row', (m) => {
    const id = 'BGC_005_NC_007199.1';
    const { evidence_ids: ids, response } = genesOf(id);
    const tag = 'AFUA_6G07240';
    const missing = ids[tag][3];
    delete response.gene_rows[tag][missing];
    const view = m.geneEvidenceFromResponse(response, id);
    const gene = m.geneEvidenceOf(view, tag, ids[tag]);
    assert.strictEqual(gene.state, 'rows');
    assert.deepStrictEqual(gene.notFound, [missing]);
    assert.deepStrictEqual(gene.shown.map((r) => r.evidenceId), ids[tag].filter((x) => x !== missing));
    // an id the report never cited, and a gene the answer has no entry for: nothing to show, every id not found
    assert.deepStrictEqual(m.geneEvidenceOf(view, tag, ['0'.repeat(20)]), { state: 'rows', shown: [], notFound: ['0'.repeat(20)] });
    assert.deepStrictEqual(m.geneEvidenceOf(view, 'AFUA_NOT_IN_THE_ANSWER', ids[tag]), { state: 'rows', shown: [], notFound: ids[tag] });
    assert.deepStrictEqual(m.geneEvidenceOf(view, tag, []), { state: 'rows', shown: [], notFound: [] });
    // the rows of one gene are not found for another gene that lists the same ids
    assert.deepStrictEqual(m.geneEvidenceOf(view, 'AFUA_6G07220', ids[tag].slice(0, 2)).shown, []);
    // an answer with no row at all is rows with nothing in them, not an error
    const none = m.geneEvidenceFromResponse({ ...response, count: 0, gene_rows: {}, tables: [] }, id);
    assert.deepStrictEqual(none, { state: 'rows', byGene: new Map() });
  }],
  ['a row is shown only for the gene it is the row of, under its own id', (m) => {
    const id = 'BGC_005_NC_007199.1';
    const { evidence_ids: ids, response } = genesOf(id);
    const [a, b] = ['AFUA_6G07220', 'AFUA_6G07230'];
    // gene a's rows filed under gene b, rows keyed by another id, and rows with no id or annotator
    const moved = clone(response);
    moved.gene_rows[b] = { ...moved.gene_rows[b], ...moved.gene_rows[a] };
    assert.deepStrictEqual(m.geneEvidenceOf(m.geneEvidenceFromResponse(moved, id), b, ids[a]).shown, [], 'another gene\'s row is not this gene\'s');
    assert.deepStrictEqual(m.geneEvidenceOf(m.geneEvidenceFromResponse(moved, id), b, ids[b]).shown.length, ids[b].length);
    const rekeyed = clone(response);
    const [key, row] = Object.entries(rekeyed.gene_rows[a])[0];
    rekeyed.gene_rows[a] = { ...rekeyed.gene_rows[a], [key]: { ...row, evidence_id: '1'.repeat(20) } };
    assert.deepStrictEqual(m.geneEvidenceOf(m.geneEvidenceFromResponse(rekeyed, id), a, [key]).notFound, [key]);
    const bare = clone(response);
    for (const r of Object.values(bare.gene_rows[a])) delete r.annotator;
    assert.deepStrictEqual(m.geneEvidenceFromResponse(bare, id).byGene.has(a), false);
  }],
  ['the gene rows answer is rows, or an error in the server\'s words; it is never taken for another cluster\'s', (m) => {
    const id = 'BGC_005_NC_007199.1';
    const { response } = genesOf(id);
    assert.strictEqual(m.geneEvidenceFromResponse(response, id).state, 'rows');
    for (const payload of [null, undefined, 'x', 3, [], {}, { bgc_id: id }, { bgc_id: id, gene_rows: null }, { bgc_id: id, gene_rows: [] }]) {
      assert.deepStrictEqual(m.geneEvidenceFromResponse(payload, id), { state: 'error', note: `${m.GENE_EVIDENCE_FAILED} its answer holds no object of gene evidence rows.` }, JSON.stringify(payload));
    }
    assert.deepStrictEqual(m.geneEvidenceFromResponse(genesOf('BGC_002_NC_007199.1').response, id), {
      state: 'error',
      note: `${m.GENE_EVIDENCE_FAILED} its answer is for BGC BGC_002_NC_007199.1, not ${id}.`,
    });
    assert.strictEqual(m.geneEvidenceFromResponse({ ...response, bgc_id: undefined }, id).state, 'error');
    assert.deepStrictEqual(m.geneEvidenceFromResponse({ ...response, gene_rows: { AFUA_6G07220: [] } }, id), {
      state: 'error',
      note: `${m.GENE_EVIDENCE_FAILED} its answer holds no object of rows for gene AFUA_6G07220.`,
    });
  }],
  ['a gene evidence refusal is said in the page\'s words and the server\'s own, and what is not rows is passed on', (m) => {
    assert.deepStrictEqual(m.geneEvidenceFailed("Sample 'S' has no evidence tables."), {
      state: 'error',
      note: "The server did not give the evidence rows of this cluster's genes: Sample 'S' has no evidence tables.",
    });
    assert.deepStrictEqual(m.geneEvidenceFailed('  '), { state: 'error', note: "The server did not give the evidence rows of this cluster's genes." });
    assert.deepStrictEqual(m.GENE_EVIDENCE_LOADING_VIEW, { state: 'loading', note: m.GENE_EVIDENCE_LOADING });
    assert.deepStrictEqual(m.GENE_EVIDENCE_NOT_SERVED_VIEW, { state: 'not_served', note: m.GENE_EVIDENCE_NOT_SERVED });
    for (const view of [m.GENE_EVIDENCE_LOADING_VIEW, m.GENE_EVIDENCE_NOT_SERVED_VIEW, m.geneEvidenceFailed('no')]) {
      assert.deepStrictEqual(m.geneEvidenceOf(view, 'AFUA_6G07220', ['a']), { state: view.state, note: view.note });
    }
  }],
  ['a row without qualifiers has none, and a nested value is its JSON', (m) => {
    const id = 'BGC_005_NC_007199.1';
    const { evidence_ids: ids, response } = genesOf(id);
    const tag = 'AFUA_6G07220';
    const [key, row] = Object.entries(response.gene_rows[tag])[0];
    response.gene_rows[tag][key] = { ...row, qualifiers: {} };
    const second = Object.keys(response.gene_rows[tag])[1];
    response.gene_rows[tag][second] = { ...response.gene_rows[tag][second], qualifiers: { n: 3, ok: true, none: null, list: [1, 'a'], nested: { x: { y: 2 } }, text: 'as is' } };
    const third = Object.keys(response.gene_rows[tag])[2];
    response.gene_rows[tag][third] = { ...response.gene_rows[tag][third], qualifiers: 'not an object' };
    const shown = m.geneEvidenceOf(m.geneEvidenceFromResponse(response, id), tag, ids[tag]).shown;
    assert.deepStrictEqual(shown.find((r) => r.evidenceId === key).qualifiers, []);
    assert.deepStrictEqual(shown.find((r) => r.evidenceId === second).qualifiers, [
      { key: 'n', value: '3' }, { key: 'ok', value: 'true' }, { key: 'none', value: 'null' }, { key: 'list', value: '[1,"a"]' },
      { key: 'nested', value: '{"x":{"y":2}}' }, { key: 'text', value: 'as is' },
    ]);
    assert.deepStrictEqual(shown.find((r) => r.evidenceId === third).qualifiers, []);
  }],
];

const OVERVIEW = [
  ['the real clusters of the merged dataset are one annotated row each, in the dataset\'s order, with the summary the BGC page\'s tab shows', (m) => {
    const bgcs = clone(FIXTURE.bgcs).map((bgc, i) => ({ ...bgc, consensus_class: ['Polyketide', 'NRP', 'Terpene', 'RiPP', 'Hybrid', 'Indole', 'Saccharide'][i] }));
    const view = m.annotationOverview(bgcs);
    assert.strictEqual(view.state, 'rows');
    assert.deepStrictEqual(view.counts, { clusters: bgcs.length, annotated: bgcs.length, noAnnotator: 0, notInDataset: 0 });
    assert.deepStrictEqual(view.rows.map((r) => [r.state, r.bgcId, r.consensusClass]), bgcs.map((b) => ['annotated', b.consolidated_id, b.consensus_class]));
    for (const [i, row] of view.rows.entries()) assert.deepStrictEqual(row.summary, m.bgcAnnotation(bgcs[i]).summary);
    assert.deepStrictEqual(view.methods, ['funsuite-heuristic:annotation-reconcile']);
  }],
  ['a run that ran no annotator is the page-level not-computed state, not a list of unknown genes', (m) => {
    const view = m.annotationOverview([clone(FIXTURE.no_annotator_bgc), { ...clone(FIXTURE.no_annotator_bgc), consolidated_id: 'BGC_003_NC_007199.1' }]);
    assert.deepStrictEqual(view, { state: 'no_annotator', note: m.ANNOTATION_NO_ANNOTATOR_ANY, counts: { clusters: 2, annotated: 0, noAnnotator: 2, notInDataset: 0 } });
    assert.notStrictEqual(view.note, m.ANNOTATION_NO_ANNOTATOR, 'the sample\'s sentence, not the cluster\'s');
  }],
  ['a dataset with no summary at all is the page-level not-in-dataset state', (m) => {
    for (const annotation of [null, undefined]) {
      const bgcs = [{ consolidated_id: 'a', consensus_class: 'NRP', annotation, genes: [] }, { consolidated_id: 'b', consensus_class: 'NRP', annotation, genes: [] }];
      assert.deepStrictEqual(m.annotationOverview(bgcs), { state: 'not_in_dataset', note: m.ANNOTATION_NONE_IN_DATASET, counts: { clusters: 2, annotated: 0, noAnnotator: 0, notInDataset: 2 } });
    }
  }],
  ['clusters in different states are rows, each saying its own state in the BGC page\'s words, and the counts add up', (m) => {
    const annotated = { ...bgcOf('BGC_005_NC_007199.1'), consensus_class: 'Polyketide' };
    const none = { ...clone(FIXTURE.no_annotator_bgc), consensus_class: 'NRP' };
    const absent = { consolidated_id: 'BGC_099_x', consensus_class: 'Terpene', annotation: null, genes: [] };
    const view = m.annotationOverview([absent, annotated, none]);
    assert.strictEqual(view.state, 'rows');
    assert.deepStrictEqual(view.counts, { clusters: 3, annotated: 1, noAnnotator: 1, notInDataset: 1 });
    assert.deepStrictEqual(view.rows[0], { state: 'not_in_dataset', bgcId: 'BGC_099_x', consensusClass: 'Terpene', note: m.ANNOTATION_NOT_IN_DATASET });
    assert.strictEqual(view.rows[1].state, 'annotated');
    assert.deepStrictEqual(view.rows[2], { state: 'no_annotator', bgcId: none.consolidated_id, consensusClass: 'NRP', note: m.ANNOTATION_NO_ANNOTATOR });
  }],
  ['clusters without a summary in two ways, and none with one, are rows too (neither sentence stands for the other)', (m) => {
    const none = { ...clone(FIXTURE.no_annotator_bgc), consensus_class: 'NRP' };
    const absent = { consolidated_id: 'BGC_099_x', consensus_class: 'Terpene', annotation: null, genes: [] };
    const view = m.annotationOverview([none, absent]);
    assert.strictEqual(view.state, 'rows');
    assert.deepStrictEqual(view.rows.map((r) => r.state), ['no_annotator', 'not_in_dataset']);
    assert.deepStrictEqual(view.methods, []);
  }],
  ['one cluster, none, and a missing class are said as they are', (m) => {
    const view = m.annotationOverview([]);
    assert.deepStrictEqual(view, { state: 'rows', rows: [], counts: { clusters: 0, annotated: 0, noAnnotator: 0, notInDataset: 0 }, methods: [] });
    const row = m.annotationOverview([{ consolidated_id: 'x', annotation: null, genes: [] }, bgcOf('BGC_005_NC_007199.1')]).rows[0];
    assert.strictEqual(row.consensusClass, '', 'a cluster with no class is an empty class, never a default');
  }],
  ['the methods are the distinct reconciliation methods the summaries record, in order', (m) => {
    const a = bgcOf('BGC_005_NC_007199.1');
    const b = bgcOf('BGC_002_NC_007199.1');
    const c = bgcOf('BGC_001_NC_007199.1');
    a.annotation.method = 'funsuite-heuristic:annotation-reconcile';
    b.annotation.method = 'funsuite-heuristic:annotation-reconcile-v2';
    c.annotation.method = 'funsuite-heuristic:annotation-reconcile';
    assert.deepStrictEqual(m.annotationOverview([a, b, c]).methods, ['funsuite-heuristic:annotation-reconcile', 'funsuite-heuristic:annotation-reconcile-v2']);
    a.annotation.method = '';
    assert.deepStrictEqual(m.annotationOverview([a]).methods, [], 'a summary that records no method adds none');
  }],
];

// T436 item 1 (board decision 84): the states a cell of a listing page is made with. REAL: `annotateStates.scenarios.json` (a real run, a real run in which an annotator failed); the
// failed reconciliation is that file's DERIVED scenario (an edit of a real report that `BgcAnnotateReport` validates: no tool breaks reconciliation).
const CELL_SCENARIOS = JSON.parse(fs.readFileSync(path.join(here, 'annotateStates.scenarios.json'), 'utf-8'));
const cellStates = (m, name) => m.bgcAnnotateStates(CELL_SCENARIOS[name].metadata, true);

const CELLS = [
  ['a cluster with no summary has no sentence in its cell: "Not computed" is gone (T436 item 1, decisions 73 and 84)', (m) => {
    assert.ok(!('CELL_WORDS' in m), 'the words of a cell with nothing in it are gone');
    for (const name of ['normal', 'failed', 'norecord', 'noann']) {
      assert.deepStrictEqual(m.annotationCell(null, cellStates(m, name)), { state: 'not_in_dataset', note: m.ANNOTATION_NOT_IN_DATASET, failure: null }, name);
    }
    assert.deepStrictEqual(m.annotationCell(null, m.ANNOTATE_STATES_NOT_RECORDED_VIEW), { state: 'not_in_dataset', note: m.ANNOTATION_NOT_IN_DATASET, failure: null });
  }],
  ['a failed reconciliation is the one thing a cluster with no summary still says: the short recorded cause of annotationShortCause, capitalised', (m) => {
    const failed = cellStates(m, 'reconcile_failed');
    assert.strictEqual(failed.reconciliation.state, 'failed');
    const cell = m.annotationCell(null, failed);
    assert.deepStrictEqual(cell, { state: 'not_in_dataset', note: m.ANNOTATION_NOT_IN_DATASET, failure: 'Its reconciliation failed, so the dataset holds no summary' });
    assert.strictEqual(cell.failure.toLowerCase(), m.annotationShortCause(failed, 'not_in_dataset').toLowerCase());
    // a cluster WITH a summary is the same in a run whose reconciliation failed elsewhere: the cell is its summary
    assert.strictEqual(m.annotationCell(bgcOf('BGC_005_NC_007199.1'), failed).state, 'annotated');
    // a run that ran no annotator keeps no failure; neither does a failed annotator (its failure is the page's row)
    assert.deepStrictEqual(m.annotationCell(clone(FIXTURE.no_annotator_bgc), failed), { state: 'no_annotator', note: m.ANNOTATION_NO_ANNOTATOR, failure: null });
    assert.strictEqual(m.annotationCell(null, cellStates(m, 'failed')).failure, null);
  }],
  ['a real cluster is its gene count and the roles that hold a gene with their counts (the share of genes of unknown role is the Unknown chips\' sum: no sentence of it, T772b)', (m) => {
    const cell = m.annotationCell(bgcOf('BGC_005_NC_007199.1'), m.ANNOTATE_STATES_NOT_RECORDED_VIEW);
    assert.deepStrictEqual(
      { state: cell.state, genes: cell.genes, genesWords: cell.genesWords, roles: cell.roles.map((r) => [r.key, r.word, r.count]), keys: Object.keys(cell).sort() },
      {
        state: 'annotated', genes: 3, genesWords: '3 genes',
        roles: [['scaffold_biosynthesis', 'Scaffold biosynthesis', 1], ['regulation', 'Regulation', 1], ['unknown_conserved', 'Unknown, conserved', 1]],
        keys: ['genes', 'genesWords', 'roles', 'state'],
      },
    );
    const big = m.annotationCell(bgcOf('BGC_001_NC_007199.1'), m.ANNOTATE_STATES_NOT_RECORDED_VIEW);
    assert.deepStrictEqual(big.roles.map((r) => [r.key, r.count]), [
      ['scaffold_biosynthesis', 1], ['tailoring', 1], ['transport', 3], ['regulation', 1], ['other_enzymatic', 6], ['unknown_conserved', 14], ['unknown', 2],
    ]);
    assert.deepStrictEqual(big.roles.map((r) => r.meaning).every((meaning) => meaning.length > 0), true);
  }],
  ['a cluster is the same view as its tab: the cell is derived from bgcAnnotation, never from the record again', (m) => {
    for (const bgc of FIXTURE.bgcs) {
      const cell = m.annotationCell(bgc, m.ANNOTATE_STATES_NOT_RECORDED_VIEW);
      const view = m.bgcAnnotation(bgc);
      assert.strictEqual(cell.state, view.state);
      assert.strictEqual(cell.genes, view.summary.genes);
      assert.deepStrictEqual(cell.roles, view.summary.roles);
    }
  }],
  ['a run that ran no annotator, and a cluster with no summary, are no role and no count, and say nothing in their cell', (m) => {
    const none = m.annotationCell(clone(FIXTURE.no_annotator_bgc), m.ANNOTATE_STATES_NOT_RECORDED_VIEW);
    assert.deepStrictEqual(none, { state: 'no_annotator', note: m.ANNOTATION_NO_ANNOTATOR, failure: null });
    for (const annotation of [null, undefined]) {
      const absent = m.annotationCell({ annotation, genes: [] }, m.ANNOTATE_STATES_NOT_RECORDED_VIEW);
      assert.deepStrictEqual(absent, { state: 'not_in_dataset', note: m.ANNOTATION_NOT_IN_DATASET, failure: null });
      assert.ok(!('roles' in absent) && !('genes' in absent), 'no count and no role is drawn for an absent annotation');
    }
    assert.deepStrictEqual(m.annotationCell(null, m.ANNOTATE_STATES_NOT_RECORDED_VIEW), { state: 'not_in_dataset', note: m.ANNOTATION_NOT_IN_DATASET, failure: null });
  }],
  ['one gene is singular and a summary that holds no gene has no gene count to say', (m) => {
    const bgc = bgcOf('BGC_005_NC_007199.1');
    bgc.annotation.locus_tags = [bgc.annotation.locus_tags[0]];
    assert.strictEqual(m.annotationCell(bgc, m.ANNOTATE_STATES_NOT_RECORDED_VIEW).genesWords, '1 gene');
    const empty = bgcOf('BGC_005_NC_007199.1');
    empty.annotation.locus_tags = [];
    empty.annotation.unknown_fraction = null;
    const cell = m.annotationCell(empty, m.ANNOTATE_STATES_NOT_RECORDED_VIEW);
    assert.strictEqual(cell.genesWords, '0 genes');
    assert.ok(!('unknownWords' in cell), 'the cell holds no sentence of the unknown share');
  }],
];


// ---------------------------------------------------------------------------------------------------------------------
// Where a protein goes: the localization call and the classical-secretion class (T505, `docs/bgc_annotate.md` §14.10)
// ---------------------------------------------------------------------------------------------------------------------

/**
 * The records are the dataset the server serves for Af293 (`localizationSecretion.records.json`: BGC_038, BGC_043 and BGC_044 of chromosome 6, and the
 * one ER-retention gene of the genome, AFUA_1G15050 of BGC_004 of chromosome 1), written by the code of this branch's base with every T481 value. A report
 * written before them is the fixture of T281 (`annotationRecord.records.json`, vocabulary 1.5.0) and the `normal` scenario of `annotateStates.scenarios.json`.
 * What no real tree holds (a Plastid-only call, SignalP not run, a call on a vocabulary this build does not know) is DERIVED from a real record, and each check says so.
 */
const LOC_FIXTURE = JSON.parse(fs.readFileSync(path.join(here, 'localizationSecretion.records.json'), 'utf-8'));
const OLD_STATES_METADATA = JSON.parse(fs.readFileSync(path.join(here, 'annotateStates.scenarios.json'), 'utf-8')).normal.metadata;
const locBgc = (id) => {
  const bgc = LOC_FIXTURE.bgcs.find((b) => b.consolidated_id.startsWith(id));
  assert.ok(bgc, `the fixture holds ${id}`);
  return clone(bgc);
};
const locView = (m, id, tag, mutate = null) => {
  const bgc = locBgc(id);
  const gene = geneOf(bgc, tag);
  if (mutate) mutate(gene.annotation, bgc);
  return m.geneAnnotation(gene, bgc).gene;
};
const locStates = (m) => m.bgcAnnotateStates(LOC_FIXTURE.metadata, true);
const oldStates = (m) => m.bgcAnnotateStates(OLD_STATES_METADATA, true);

/** The rows of the markdown table of spec §14.10 whose header line is `header`, as cells (the section starts at its item 10). */
function specTable(header) {
  const lines = spec.slice(spec.indexOf('10. **Where a protein goes, as far as it is known')).split('\n');
  const at = lines.findIndex((line) => line.trim() === header);
  assert.ok(at >= 0, `spec §14.10 has the table "${header}"`);
  const rows = [];
  for (const line of lines.slice(at + 2)) {
    const trimmed = line.trim();
    if (!trimmed.startsWith('|')) break;
    rows.push(trimmed.slice(1, -1).split('|').map((cell) => cell.trim()));
  }
  return rows;
}
const unticked = (cell) => cell.replace(/`/g, '');

const LOCALIZATION = [
  ['the secretion classes, their meanings and the page\'s words are spec §14.10\'s, the policies\' and models.py\'s', (m) => {
    const classes = specTable('| Class | Meaning |');
    assert.deepStrictEqual(classes.map(([id]) => unticked(id)), [...m.SECRETION_CLASSES], 'the classes, in the spec\'s order');
    for (const [id, meaning] of classes) assert.strictEqual(m.SECRETION_CLASS_MEANINGS[unticked(id)], unticked(meaning), `${unticked(id)} meaning`);
    assert.deepStrictEqual(Object.keys(m.SECRETION_CLASS_MEANINGS), [...m.SECRETION_CLASSES]);
    const policy = policiesText.slice(policiesText.indexOf('\nsecretion:\n'));
    assert.deepStrictEqual(policy.match(/\n {2}classes: \[([^\]]+)\]/)[1].split(',').map((x) => x.trim()), [...m.SECRETION_CLASSES], 'the policies\' classes');
    const models = read('src', 'funsuite_bgc_np', 'consolidation', 'models.py');
    const literal = (name) => [...models.slice(models.indexOf(`\n${name} = Literal[`), models.indexOf('\n]', models.indexOf(`\n${name} = Literal[`))).matchAll(/"(\w+)"/g)].map((x) => x[1]);
    assert.deepStrictEqual(literal('SecretionClass'), [...m.SECRETION_CLASSES], 'models.py SecretionClass');
    const words = specTable('| Class | The page\'s words |');
    assert.deepStrictEqual(words.map(([id, word]) => [unticked(id), word]), Object.entries(m.SECRETION_CLASS_WORDS));
    const reasons = specTable('| Reason | The page\'s sentence |');
    assert.deepStrictEqual(reasons.map(([id, sentence]) => [unticked(id), sentence]), Object.entries(m.SECRETION_REASON_WORDS));
    assert.deepStrictEqual(Object.keys(m.SECRETION_REASON_WORDS), literal('SecretionReason'), 'models.py SecretionReason');
  }],
  ['the notes, the proxy\'s rule and the vocabulary that added the values are the spec\'s, reconcile.py\'s and the policies\'', (m) => {
    const flat = spec.replace(/\s+/g, ' ').replace(/`/g, '');
    assert.ok(flat.includes('funsuite-heuristic:classical-secretion, hint E4'), 'the class is a hint at E4');
    assert.ok(flat.includes('it never sets a role or a level'));
    assert.ok(flat.includes('so it is reported apart and never merged'), 'DeepLoc Extracellular is reported apart');
    const fast = reconcileText.replace(/"\s*\n\s*"/g, '');
    assert.ok(flat.includes('every label does not apply to a fungus (a Plastid row, hint E5)'));
    assert.ok(m.LOCALIZATION_PLASTID_NOTE.includes('does not apply to a fungal cell') && m.LOCALIZATION_PLASTID_NOTE.includes('a Plastid row, hint E5'));
    assert.ok(policiesText.includes('none_applicable: "none applicable ({labels} only)"'), 'the pattern the page recognises is the policies\' none_applicable');
    assert.ok(flat.includes('NetGPI is a web service only'), 'the proxy exists because no GPI predictor is available');
    assert.ok(flat.includes('were probably in its training data') && flat.includes('the numbers are optimistic'));
    assert.ok(/\n# .*1\.9\.0 \(T481, decision 58\)/.test(vocabText) || vocabText.includes('1.9.0 (T481, decision 58)'), 'vocabulary 1.9.0 is the card\'s');
    assert.strictEqual(m.LOCALIZATION_VOCABULARY_VERSION, '1.9.0');
    assert.ok(spec.includes('policies 1.13.0, vocabulary 1.9.0'), 'spec §14.10 says which vocabulary added the values');
    assert.ok(policiesText.includes('signal_peptide: {tool: SignalP,'), 'the tool whose absence leaves no class is SignalP');
    assert.strictEqual(m.SECRETION_TOOL, 'SignalP');
    assert.ok(reconcileText.includes('f"{policies_sha256(res, values)}-{res.class_map_sha256}-{vocabulary().version}"'), 'reconciliation_version ends with the vocabulary version');
  }],
  ['the percentage of the sequence is the template summary\'s `.0f`: an exact half goes to the even number', (m) => {
    // Python's f"{100 * f:.0f}", computed by python 3 for each fraction
    const oracle = [[0, 0], [0.005, 0], [0.025, 2], [0.12, 12], [0.125, 12], [0.164, 16], [0.375, 38], [0.392, 39], [0.426, 43], [0.475, 48], [0.479, 48], [0.485, 48], [0.495, 50], [0.5, 50], [0.625, 62], [0.875, 88], [0.999, 100], [1, 100]];
    for (const [fraction, percent] of oracle) assert.strictEqual(m.percentOfSequence(fraction), percent, `${fraction}`);
  }],
  ['the vocabulary version of a report is the last of the three parts of its reconciliation_version, and versions compare by number', (m) => {
    const sha = 'a'.repeat(64);
    assert.strictEqual(m.vocabularyVersionOf(`${sha}-${sha}-1.12.0`), '1.12.0');
    assert.strictEqual(m.vocabularyVersionOf(LOC_FIXTURE.metadata.bgc_annotate.reconciliation_version).split('.').length, 3, 'the real record\'s');
    assert.strictEqual(m.vocabularyVersionOf(OLD_STATES_METADATA.bgc_annotate.reconciliation_version), '1.5.0', 'the real record of a report of vocabulary 1.5.0');
    for (const value of [null, '', 'x', `${sha}-1.9.0`, `${sha}-${sha}-v1`, `${sha}-${sha}-1.9.0-rc`]) assert.strictEqual(m.vocabularyVersionOf(value), null, String(value));
    assert.deepStrictEqual([['1.5.0', '1.9.0'], ['1.8.9', '1.9.0'], ['1.9.0', '1.9.0'], ['1.10.0', '1.9.0'], ['1.12.0', '1.9.0'], ['2.0.0', '1.9.0'], ['1.9', '1.9.0']].map(([a, b]) => m.versionBefore(a, b)), [true, true, false, false, false, false, false]);
  }],
  ['a real gene whose class rests on the GPI proxy says so, with the reason in words, and its DeepLoc call is not a secretion call', (m) => {
    const gene = locView(m, 'BGC_043', 'AFUA_6G08510');
    const secretion = m.geneSecretion(gene, locStates(m));
    assert.deepStrictEqual(secretion, {
      state: 'value',
      secretion: {
        klass: 'sp_retained', word: 'Signal peptide retained', meaning: m.SECRETION_CLASS_MEANINGS.sp_retained,
        reasons: [{ reason: 'gpi_anchor_proxy', words: m.SECRETION_REASON_WORDS.gpi_anchor_proxy }], reportedApart: false, gpiProxy: 'positive',
      },
    });
    const localization = m.geneLocalization(gene, locStates(m));
    assert.strictEqual(gene.localization.value, 'Extracellular', 'the cell the page used to show: DeepLoc says Extracellular for a GPI-anchored protein');
    assert.deepStrictEqual(localization, {
      state: 'recorded',
      detail: { value: 'Extracellular', plastidOnly: false, top: 'Extracellular', set: 'Extracellular', labels: ['Extracellular'], fractionRead: 1, shareWords: '100% of the sequence', partial: false, partialWords: null },
    });
  }],
  ['the real reasons: a helix after the signal peptide, an ER-retention signal, and nothing against a classical gene', (m) => {
    const states = locStates(m);
    const reasons = (id, tag) => m.geneSecretion(locView(m, id, tag), states).secretion;
    assert.deepStrictEqual([reasons('BGC_043', 'AFUA_6G08630').klass, reasons('BGC_043', 'AFUA_6G08630').reasons.map((r) => r.reason), reasons('BGC_043', 'AFUA_6G08630').gpiProxy], ['sp_retained', ['tm_helix_after_signal_peptide'], 'negative']);
    const er = reasons('BGC_004', 'AFUA_1G15050');
    assert.deepStrictEqual([er.klass, er.reasons, er.gpiProxy], ['sp_retained', [{ reason: 'er_retention_signal', words: m.SECRETION_REASON_WORDS.er_retention_signal }], 'negative']);
    assert.strictEqual(m.geneLocalization(locView(m, 'BGC_004', 'AFUA_1G15050'), states).detail.top, 'Endoplasmic reticulum');
    const classical = reasons('BGC_038', 'AFUA_6G00270');
    assert.deepStrictEqual([classical.klass, classical.word, classical.reasons, classical.gpiProxy, classical.reportedApart], ['classical', 'Classical secretion', [], 'negative', false]);
    const plain = reasons('BGC_043', 'AFUA_6G08440');
    assert.deepStrictEqual([plain.klass, plain.word, plain.meaning, plain.gpiProxy], ['not_secreted', 'Not secreted', 'no SignalP signal peptide and no DeepLoc Extracellular call', null]);
  }],
  ['DeepLoc\'s Extracellular without a signal peptide is reported apart, and the called labels are its top, its order and its alphabetical set', (m) => {
    const states = locStates(m);
    const apart = m.geneSecretion(locView(m, 'BGC_044', 'AFUA_6G09470'), states).secretion;
    assert.deepStrictEqual([apart.klass, apart.word, apart.reportedApart, apart.reasons, apart.gpiProxy], ['deeploc_extracellular_only', 'DeepLoc Extracellular only', true, [], null]);
    const call = m.geneLocalization(locView(m, 'BGC_044', 'AFUA_6G09470'), states).detail;
    assert.deepStrictEqual([call.value, call.top, call.set, call.labels, call.shareWords, call.partial], ['Nucleus; Extracellular; Cytoplasm', 'Nucleus', 'Cytoplasm; Extracellular; Nucleus', ['Cytoplasm', 'Extracellular', 'Nucleus'], '80% of the sequence', false]);
    // the same labels in another order of probability are the same set (C10)
    const other = m.geneLocalization(locView(m, 'BGC_043', 'AFUA_6G08420'), states).detail;
    assert.deepStrictEqual([other.value, other.top, other.set], ['Nucleus; Cytoplasm', 'Nucleus', 'Cytoplasm; Nucleus']);
  }],
  ['a call from under half of the protein says "From N% of the sequence", and N is the one the producer\'s own summary wrote for every partial gene of the fixture', (m) => {
    const states = locStates(m);
    let partial = 0;
    for (const bgc of LOC_FIXTURE.bgcs) {
      for (const raw of bgc.genes) {
        const gene = locView(m, bgc.consolidated_id.slice(0, 7), raw.locus_tag);
        const call = m.geneLocalization(gene, states).detail;
        const said = raw.annotation.summary.match(/Localisation from (\d+)% of the sequence/);
        assert.strictEqual(call.partial, raw.annotation.localization_partial_sequence, raw.locus_tag);
        assert.strictEqual(call.partialWords, said === null ? null : `From ${said[1]}% of the sequence`, `${raw.locus_tag}: the page and the summary agree`);
        if (said !== null) partial += 1;
      }
    }
    assert.strictEqual(partial, 3, 'the fixture holds three partial genes');
    assert.deepStrictEqual(['AFUA_6G08420', 'AFUA_6G08520'].map((tag) => m.geneLocalization(locView(m, 'BGC_043', tag), states).detail.partialWords), ['From 48% of the sequence', 'From 47% of the sequence']);
    const whole = m.geneLocalization(locView(m, 'BGC_043', 'AFUA_6G08430'), states).detail;
    assert.deepStrictEqual([whole.partial, whole.partialWords, whole.shareWords], [false, null, '100% of the sequence'], 'a call from the whole protein says nothing of a share in the cell, and 100% in the detail');
  }],
  ['every class and reason the producer\'s summary names is the one the view holds', (m) => {
    const states = locStates(m);
    let named = 0;
    for (const bgc of LOC_FIXTURE.bgcs) {
      for (const raw of bgc.genes) {
        const secretion = m.geneSecretion(locView(m, bgc.consolidated_id.slice(0, 7), raw.locus_tag), states);
        assert.strictEqual(secretion.state, 'value', raw.locus_tag);
        const said = raw.annotation.summary.match(/Secretion class (\w+)(?: \(([\w, ]+)\))? \(funsuite-heuristic/);
        if (raw.annotation.secretion_class === 'not_secreted') {
          assert.strictEqual(said, null);
          continue;
        }
        assert.strictEqual(said?.[1], secretion.secretion.klass, raw.locus_tag);
        if (secretion.secretion.reasons.length > 0) assert.deepStrictEqual(said[2].split(', '), secretion.secretion.reasons.map((r) => r.reason), raw.locus_tag);
        named += 1;
      }
    }
    assert.ok(named >= 10, `${named} genes name a class`);
  }],
  ['the run\'s record of the proxy is read as written: its minimum, calibration, the run\'s sentences on its use and the partial rule', (m) => {
    const record = m.secretionRecord(LOC_FIXTURE.metadata);
    assert.strictEqual(record.state, 'recorded');
    assert.strictEqual(record.proxy.minimumPpv, 0.8);
    assert.deepStrictEqual(record.proxy.usability, [{ sentence: 'used: the measured PPV 0.82 reaches the minimum 0.80 (gpi_proxy_min_ppv)', genes: 92 }]);
    const calibration = record.proxy.calibration;
    assert.deepStrictEqual([calibration.set, calibration.model, calibration.version, calibration.positives, calibration.negatives, calibration.ppv], ['extended', 'Fast', '2.1', 36, 300, 0.824176]);
    assert.strictEqual(calibration.words, 'PPV 0.82, sensitivity 0.97 (extended set; 36 positives, 300 negatives; DeepLoc 2.1 Fast; measured on 2026-10-29)');
    assert.strictEqual(record.partialMinFraction, 0.5);
    // derived: another policy number is quoted as the record gives it, never as 50
    const other = clone(LOC_FIXTURE.metadata);
    other.reconciliation.secretion.localization.partial_sequence_min_fraction = 0.4;
  }],
  ['the secretion column and the localization cell of a cluster whose genes carry the values are drawn; the ER gene\'s cluster too', (m) => {
    for (const id of ['BGC_038', 'BGC_043', 'BGC_044', 'BGC_004']) {
      const columns = m.geneColumns(locBgc(id), locStates(m));
      assert.deepStrictEqual([columns.secretion, columns.localization], [{ shown: true }, { shown: true }], id);
    }
  }],
  ['a report written before the values says "Not recorded", by the vocabulary version, whether its keys are absent or dumped as null (T505)', (m) => {
    const bgc = bgcOf('BGC_005_NC_007199.1');
    const states = oldStates(m);
    assert.strictEqual(states.vocabularyVersion, '1.5.0');
    const gene = m.geneAnnotation(geneOf(bgc, 'AFUA_6G07220'), bgc).gene;
    const note = m.localizationNotRecorded('1.5.0');
    assert.strictEqual(note, 'Not recorded: this report was written under vocabulary 1.5.0, before 1.9.0 added the top label, the label set, the share of the sequence read and the secretion class.');
    assert.deepStrictEqual(m.geneSecretion(gene, states), { state: 'not_recorded', note });
    assert.deepStrictEqual(m.geneLocalization(gene, states), { state: 'not_recorded', note });
    assert.deepStrictEqual(m.geneColumns(bgc, states).secretion, { shown: false, why: 'not_recorded', note });
    assert.deepStrictEqual(m.geneColumns(bgc, states).localization, { shown: true }, 'the localization column is drawn as it was');
    // what the server gives for such a report: the model's defaults, every key present as null or []
    const dumped = clone(geneOf(bgc, 'AFUA_6G07220'));
    Object.assign(dumped.annotation, { localization_top: null, localization_set: null, localization_fraction_read: null, localization_partial_sequence: null, gpi_proxy: null, secretion_class: null, secretion_reasons: [] });
    const dumpedView = m.geneAnnotation(dumped, bgc).gene;
    assert.deepStrictEqual(m.geneSecretion(dumpedView, states), { state: 'not_recorded', note }, 'null keys of an older vocabulary are not "SignalP did not run"');
    assert.deepStrictEqual(m.geneLocalization(dumpedView, states).state, 'not_recorded');
    // with no record of the run's vocabulary the keys decide: absent is not recorded, present as null is a gene SignalP did not run on
    const none = m.ANNOTATE_STATES_NOT_RECORDED_VIEW;
    assert.strictEqual(m.geneSecretion(gene, none).state, 'not_recorded');
    assert.deepStrictEqual(m.geneSecretion(dumpedView, none), { state: 'not_run', annotator: 'localization', tool: 'SignalP' });
    assert.match(m.localizationNotRecorded(null), /^Not recorded: this gene's summary carries none of the values vocabulary 1\.9\.0 added/);
  }],
  ['a gene SignalP did not run on says the state the run recorded for SignalP (derived: the real run with SignalP not requested), and a gene the annotator did not search says so', (m) => {
    const derived = clone(LOC_FIXTURE.metadata);
    const run = derived.bgc_annotate.tool_runs.find((r) => r.annotator === 'localization' && r.tool === 'SignalP');
    Object.assign(run, { status: 'not_requested', reason: 'a reason the report records', tool_version: null, keys_searched: null, keys_with_rows: null });
    const states = m.bgcAnnotateStates(derived, true);
    const gene = locView(m, 'BGC_043', 'AFUA_6G08430', (annotation) => Object.assign(annotation, { secretion_class: null, secretion_reasons: [], gpi_proxy: null }));
    assert.deepStrictEqual(m.geneSecretion(gene, states), { state: 'not_run', annotator: 'localization', tool: 'SignalP' });
    const tool = m.annotatorTools(states, 'localization').find((candidate) => candidate.tool === 'SignalP');
    assert.deepStrictEqual([tool.tool, tool.status, tool.word, tool.reason], ['SignalP', 'not_requested', 'Not requested', 'a reason the report records']);
    const columns = m.geneColumns(Object.assign(locBgc('BGC_038'), {}), states);
    assert.deepStrictEqual(columns.secretion, { shown: true }, 'the genes that carry a class keep their column');
    const bare = locBgc('BGC_043');
    for (const g of bare.genes) Object.assign(g.annotation, { secretion_class: null, secretion_reasons: [], gpi_proxy: null });
    assert.deepStrictEqual(m.geneColumns(bare, states).secretion, { shown: false, why: 'not_run', annotator: 'localization', tool: 'SignalP' });
    // the real record of a tool that did not run: Phobius, with the reason the report wrote
    const phobius = m.annotatorTools(locStates(m), 'localization').find((candidate) => candidate.tool === 'Phobius');
    assert.strictEqual(phobius.status, 'not_requested');
    assert.match(phobius.reason, /^Phobius was not part of the InterProScan run: Phobius: not installed/);
    // the annotator did not search the gene at all: its own state, not SignalP's
    const unsearched = locView(m, 'BGC_043', 'AFUA_6G08430', (annotation) => Object.assign(annotation, { tools_run: annotation.tools_run.filter((n) => n !== 'localization'), secretion_class: null, secretion_reasons: [], gpi_proxy: null, localization: null, tm_count: null }));
    assert.deepStrictEqual(m.geneSecretion(unsearched, locStates(m)), { state: 'not_run', annotator: 'localization', tool: null });
    assert.strictEqual(m.geneLocalization(unsearched, locStates(m)), null, 'a gene with no call has no detail: the cell says not run, or none');
    const mixed = locBgc('BGC_043');
    Object.assign(mixed.genes[0].annotation, { tools_run: mixed.genes[0].annotation.tools_run.filter((n) => n !== 'localization'), secretion_class: null, secretion_reasons: [], gpi_proxy: null, localization: null, tm_count: null });
    for (const g of mixed.genes.slice(1)) Object.assign(g.annotation, { secretion_class: null, secretion_reasons: [], gpi_proxy: null });
    assert.deepStrictEqual(m.geneColumns(mixed, states).secretion, { shown: false, why: 'no_value' }, 'genes in two states of not run are no one annotator\'s column');
  }],
  ['a call that applies to no fungal cell keeps its recorded words and says no top label or set is recorded (derived: no real tree holds one)', (m) => {
    const gene = locView(m, 'BGC_038', 'AFUA_6G00270', (annotation) =>
      Object.assign(annotation, { localization: 'none applicable (Plastid only)', localization_top: null, localization_set: null }),
    );
    const call = m.geneLocalization(gene, locStates(m)).detail;
    assert.deepStrictEqual([call.value, call.plastidOnly, call.top, call.set, call.labels], ['none applicable (Plastid only)', true, null, null, []]);
    assert.strictEqual(m.geneLocalization(locView(m, 'BGC_038', 'AFUA_6G00270'), locStates(m)).detail.plastidOnly, false);
    assert.ok(/^none applicable \((.+) only\)$/.test('none applicable (Plastid, Chloroplast only)'));
  }],
  ['a class or reason this build does not know is printed as recorded, never mapped to another (derived)', (m) => {
    const gene = locView(m, 'BGC_038', 'AFUA_6G00500', (annotation) => Object.assign(annotation, { secretion_class: 'novel_class', secretion_reasons: ['novel_reason', 'gpi_anchor_proxy'] }));
    const view = m.geneSecretion(gene, locStates(m)).secretion;
    assert.deepStrictEqual([view.klass, view.word, view.meaning], ['novel_class', 'novel_class', null]);
    assert.deepStrictEqual(view.reasons, [{ reason: 'novel_reason', words: 'novel_reason' }, { reason: 'gpi_anchor_proxy', words: m.SECRETION_REASON_WORDS.gpi_anchor_proxy }]);
  }],
  ['a fraction outside 0 to 1 and a flag that is not a boolean are not read as recorded (derived)', (m) => {
    const gene = locView(m, 'BGC_038', 'AFUA_6G00270', (annotation) => Object.assign(annotation, { localization_fraction_read: 1.5, localization_partial_sequence: 'yes' }));
    const call = m.geneLocalization(gene, locStates(m)).detail;
    assert.deepStrictEqual([call.fractionRead, call.shareWords, call.partial, call.partialWords], [null, null, false, null]);
  }],
  ['the reason "the GPI proxy is not used" is the run\'s own sentence when it records exactly one case of it, and the generic words otherwise (derived: no real tree holds one)', (m) => {
    const gene = () => locView(m, 'BGC_038', 'AFUA_6G00270', (annotation) => Object.assign(annotation, { secretion_class: 'gpi_not_assessed', secretion_reasons: ['gpi_proxy_not_used'], gpi_proxy: 'negative' }));
    const record = (usability) => {
      const metadata = clone(LOC_FIXTURE.metadata);
      metadata.reconciliation.secretion.gpi_proxy.genes_by_usability = usability;
      return m.secretionRecord(metadata);
    };
    const words = (run) => m.geneSecretion(gene(), locStates(m), run).secretion.reasons[0].words;
    // the sentence reconcile.py's proxy_usability writes for a proxy never measured, under the run's own "not used: " prefix
    const never = 'the proxy was never measured against a reference set (no calibration record)';
    assert.strictEqual(words(record({ [`not used: ${never}`]: 12 })), `the GPI proxy is not used: ${never}`);
    assert.strictEqual(words(record({ [`not used: ${never}`]: 12, 'used: the measured PPV 0.82 reaches the minimum 0.80 (gpi_proxy_min_ppv)': 80 })), `the GPI proxy is not used: ${never}`, 'the sentence of the case where it was used is not the reason');
    const generic = m.SECRETION_REASON_WORDS.gpi_proxy_not_used;
    assert.strictEqual(words(record({ 'used: the measured PPV 0.82 reaches the minimum 0.80 (gpi_proxy_min_ppv)': 80 })), generic, 'no case of it not being used: the generic words');
    assert.strictEqual(words(record({ 'not used: a': 1, 'not used: b': 2 })), generic, 'two cases: the generic words, and the run\'s sentences are listed under the reading');
    assert.strictEqual(words(m.secretionRecord(undefined)), generic, 'no record in the dataset: the generic words');
    assert.strictEqual(m.geneSecretion(gene(), locStates(m)).secretion.reasons[0].words, generic, 'no record passed: the generic words');
    assert.strictEqual(m.secretionReasonWords('novel_reason', record({ [`not used: ${never}`]: 12 })), 'novel_reason');
    assert.strictEqual(m.secretionReasonWords('gpi_anchor_proxy', record({ [`not used: ${never}`]: 12 })), m.SECRETION_REASON_WORDS.gpi_anchor_proxy, 'only gpi_proxy_not_used takes the run\'s sentence');
  }],
  ['the run\'s secretion record is not in a dataset that has none, a proxy never measured has no calibration, and a record with no proxy is still a record', (m) => {
    for (const metadata of [undefined, null, {}, { reconciliation: null }, { reconciliation: {} }, { reconciliation: { secretion: 'x' } }]) {
      assert.deepStrictEqual(m.secretionRecord(metadata), { state: 'not_in_dataset', note: m.SECRETION_RECORD_NOT_IN_DATASET }, JSON.stringify(metadata));
    }
    const never = clone(LOC_FIXTURE.metadata);
    never.reconciliation.secretion.gpi_proxy.calibration = null;
    assert.strictEqual(m.secretionRecord(never).proxy.calibration, null);
    assert.deepStrictEqual(m.secretionRecord({ reconciliation: { secretion: {} } }), { state: 'recorded', proxy: null, partialMinFraction: null });
  }],
];

// ---------------------------------------------------------------------------------------------------------------------
// A gene's product, where it comes from and the name FunSuite predicts beside it (T509; T475, T476, decision 58 U3)
// ---------------------------------------------------------------------------------------------------------------------

/** The real gene of the product fixture (Af293, `geneProduct.records.json`), a fresh copy. */
const productGene = (tag) => {
  const record = PRODUCT_FIXTURE.genes.find((r) => r.gene.locus_tag === tag);
  assert.ok(record, `the product fixture holds ${tag}`);
  return clone(record.gene);
};
/** A gene as a dataset written by main holds it, with the summary's product fields given (the summary's other fields are not read). */
const productOf = (m, fields, input = 'uncharacterized protein') => m.geneProduct({ product: input, annotation: { locus_tag: 'G1', ...fields } });
const NO_PRODUCT_WORDS = 'No product recorded';

const PRODUCT_MIRRORS = [
  ['the product sources are models.py\'s: the input\'s product, FunSuite\'s prefix and the placeholder\'s source', (m) => {
    const constant = (name) => modelsText.match(new RegExp(`^${name} = "([^"]+)"$`, 'm'))?.[1];
    assert.strictEqual(m.PRODUCT_SOURCE_INPUT, constant('PRODUCT_SOURCE_INPUT'));
    assert.strictEqual(m.PRODUCT_SOURCE_NONE, constant('PRODUCT_SOURCE_NONE'));
    assert.strictEqual(m.PRODUCT_SOURCE_FUNSUITE_PREFIX, constant('PRODUCT_SOURCE_FUNSUITE_PREFIX'));
    // and the dictionary says the three the same way (§8.B)
    const row = dictionaryText.split('\n').find((line) => line.startsWith('| `product_source` | `string \\| null` | No | '));
    assert.ok(row, 'the dictionary describes product_source');
    for (const value of [m.PRODUCT_SOURCE_INPUT, `${m.PRODUCT_SOURCE_FUNSUITE_PREFIX}<rule>`, m.PRODUCT_SOURCE_NONE]) assert.ok(row.includes(`\`${value}\``), `${value} is in the dictionary's row`);
    // the placeholder of a gene with source none is FunSuite's word; the real records of the fixture hold exactly models.py's
    const placeholder = constant('NO_NAME_PRODUCT');
    assert.ok(placeholder, 'models.py defines NO_NAME_PRODUCT');
    const none = PRODUCT_FIXTURE.genes.filter((r) => r.gene.annotation.product_source === m.PRODUCT_SOURCE_NONE);
    assert.ok(none.length >= 2, 'the fixture holds genes no rung names');
    for (const r of none) assert.strictEqual(r.gene.annotation.product, placeholder, `${r.gene.locus_tag}: the product of a gene no rung names`);
  }],
  ['the rungs of the naming ladder and their labels are policy P18\'s, in its order', (m) => {
    const p18 = policiesText.slice(policiesText.indexOf('\n  P18:'));
    const rungs = [...p18.slice(p18.indexOf('    rungs:\n'), p18.indexOf('    # The INSDC /inference')).matchAll(/^ {6}- \{id: (\w+), label: ([^}]+)\}$/gm)].map((x) => [x[1], x[2].trim()]);
    assert.strictEqual(rungs.length, 13, 'P18 lists thirteen rungs (N0 is the Starship component rung of T628, N0b the characterized-gene rung of T782; N6a, N6b and N6c the protein-signature rungs of T778; N6d the structural-neighbour rung of T287; N7 is no name)');
    assert.strictEqual(rungs[rungs.length - 1][0], 'N6d_structure_label_name', 'the structural-neighbour rung is the bottom one, below every sequence rung (T287 split (b))');
    assert.strictEqual(rungs[0][0], 'N0_starship_component', 'the Starship component rung is the top one (T628, D4-D6)');
    assert.strictEqual(rungs[1][0], 'N0b_characterized_gene', 'the characterized-gene rung is directly below it (T782, D4)');
    assert.deepStrictEqual(Object.entries(m.PRODUCT_RUNG_LABELS), rungs);
    // the spec names the same rungs in §29
    for (const [id] of rungs) assert.ok(spec.includes(id), `the spec names ${id}`);
  }],
  ['the product sentences say what the spec and the dictionary say', (m) => {
    assert.ok(m.PRODUCT_INPUT_WORDS.startsWith('Kept from the input annotation, unchanged'));
    assert.ok(m.PRODUCT_INPUT_WORDS.includes('identity label, never evidence (decisions 34 and 38)'));
    assert.ok(m.PRODUCT_NONE_WORDS.includes("FunSuite's word, not the input file's"));
    assert.ok(m.PRODUCT_NONE_WORDS.includes('policy P18'));
    assert.ok(spec.includes('## 29. Product names') && spec.includes('keeps its original product and gene name'));
    assert.strictEqual(m.productNotKeptWords('uncharacterized protein'), 'The input file\'s label, “uncharacterized protein”, was not kept: the naming rule keeps only an informative input product (spec section 29).');
    assert.strictEqual(m.PRODUCT_INPUT_NO_LABEL, 'The input file gave no product label for this gene.');
    assert.strictEqual(m.PREDICTED_NONE_WORDS, 'FunSuite predicts no name for this gene: no rung of the naming rule (policy P18) names it.');
    assert.ok(m.PREDICTED_BESIDE_WORDS.includes('a prediction'));
    assert.deepStrictEqual({ ...m.PRODUCT_SOURCE_SHORT }, { input_annotation: 'Input annotation', funsuite: 'Named by FunSuite', none: 'No name found' });
  }],
];

// What each real gene's product says, written by hand from the records: [locus tag, kind, name, source short, relation of the predicted name, input words]
const PRODUCT_TABLE = [
  ['AFUA_1G00920', 'input_annotation', 'HNH endonuclease signature motif containing protein', 'Input annotation', 'beside_input', null],
  ['AFUA_1G00970', 'input_annotation', 'putative MFS monocarboxylate transporter', 'Input annotation', 'beside_input', null],
  ['AFUA_1G00990', 'input_annotation', 'SDR family oxidoreductase', 'Input annotation', 'same_as_input', null],
  ['AFUA_1G01010', 'input_annotation', 'polyketide synthase fgnA', 'Input annotation', 'beside_input', null],
  ['AFUA_1G01100', 'input_annotation', 'putative transcription factor', 'Input annotation', null, null],
  ['AFUA_1G00960', 'funsuite', 'reverse transcriptase domain-containing protein', 'Named by FunSuite: InterPro entry name', 'is_product', 'uncharacterized protein'],
  ['AFUA_1G10380', 'funsuite', 'nonribosomal peptide synthetase', 'Named by FunSuite: core-enzyme architecture name', 'is_product', 'uncharacterized protein'],
  ['AFUA_1G10170', 'funsuite', '2OG-Fe(II) oxygenase family protein', 'Named by FunSuite: curated family name', 'is_product', 'uncharacterized protein'],
  ['AFUA_1G10440', 'funsuite', 'pumilio homology domain family member 6', 'Named by FunSuite: corroborated KEGG ortholog definition', 'is_product', 'uncharacterized protein'],
  ['AFUA_6G00310', 'funsuite', 'carboxypeptidase D', 'Named by FunSuite: ENZYME accepted name of the consensus EC', 'is_product', 'uncharacterized protein'],
  ['AFUA_1G00890', 'none', 'hypothetical protein', 'No name found', null, 'uncharacterized protein'],
  ['AFUA_6G03420', 'none', 'hypothetical protein', 'No name found', null, 'uncharacterized protein'],
];

const PRODUCT_REAL = [
  ['every real gene\'s product is the summary\'s, its source in words, and the prediction beside an input-kept one', (m) => {
    assert.strictEqual(PRODUCT_TABLE.length, PRODUCT_FIXTURE.genes.length, 'the table covers the fixture');
    for (const [tag, kind, name, short, relation, inputWords] of PRODUCT_TABLE) {
      const gene = productGene(tag);
      const a = gene.annotation;
      const view = m.geneProduct(gene);
      assert.strictEqual(view.state, 'recorded', tag);
      assert.strictEqual(view.kind, kind, `${tag} kind`);
      assert.strictEqual(view.name, name, `${tag} name`);
      assert.strictEqual(view.name, a.product, `${tag}: the name is the summary's product, verbatim`);
      assert.strictEqual(view.source, a.product_source, `${tag}: the source as recorded`);
      assert.strictEqual(view.sourceShort, short, `${tag} short source`);
      assert.strictEqual(view.labelText, `${name} (${short})`, `${tag} accessible name`);
      assert.strictEqual(view.geneName, a.gene_name, `${tag} gene name`);
      assert.strictEqual(view.predicted?.relation ?? null, relation, `${tag} relation`);
      assert.strictEqual(view.inputWords, inputWords === null ? null : m.productNotKeptWords(inputWords), `${tag} the input's label that was not kept`);
      if (a.predicted_product === null) {
        assert.strictEqual(view.predicted, null, `${tag}: no predicted name is recorded, none is shown`);
        assert.strictEqual(view.predictedNone, kind === 'input_annotation' ? m.PREDICTED_NONE_WORDS : null, `${tag} predictedNone`);
      } else {
        const p = view.predicted;
        assert.strictEqual(p.name, a.predicted_product, `${tag}: the predicted name, verbatim`);
        assert.strictEqual(p.source, a.predicted_product_source);
        assert.strictEqual(p.rung, a.predicted_product_source.replace('funsuite:', ''));
        assert.strictEqual(p.rungWords, m.PRODUCT_RUNG_LABELS[p.rung]);
        assert.strictEqual(p.ruleVersion, a.predicted_product_rule_version);
        assert.deepStrictEqual(p.evidenceIds, a.predicted_product_evidence_ids);
        assert.deepStrictEqual(p.inferences, a.predicted_product_inferences);
        assert.strictEqual(p.words, `${p.rungWords} (${p.rung}), naming rule version ${p.ruleVersion}`);
        assert.strictEqual(view.predictedNone, null);
      }
    }
  }],
  ['the rung of a syntenic ortholog (T605) is worded by its label and rule version, and names the product only where it is the product', (m) => {
    const gene = productGene('AFUA_1G10380');
    gene.annotation.product_source = 'funsuite:N1b_syntenic_curated_name';
    gene.annotation.predicted_product_source = 'funsuite:N1b_syntenic_curated_name';
    gene.annotation.predicted_product_rule_version = '2';
    const view = m.geneProduct(gene);
    assert.strictEqual(view.sourceShort, 'Named by FunSuite: curated name of the syntenic ortholog');
    assert.strictEqual(view.predicted.rungWords, 'curated name of the syntenic ortholog');
    assert.strictEqual(view.predicted.words, 'curated name of the syntenic ortholog (N1b_syntenic_curated_name), naming rule version 2');
  }],
  ['a gene the input annotated keeps its product unchanged, whatever the ladder predicts', (m) => {
    for (const r of PRODUCT_FIXTURE.genes.filter((x) => x.gene.annotation.product_source === 'input_annotation')) {
      const view = m.geneProduct(r.gene);
      assert.strictEqual(view.name, r.gene.product, `${r.gene.locus_tag}: the input file's own label`);
      assert.strictEqual(view.kind, 'input_annotation');
      assert.strictEqual(view.inputWords, null, 'no "not kept" sentence for a label that was kept');
    }
    const a = m.geneProduct(productGene('AFUA_1G00920'));
    assert.strictEqual(a.name, 'HNH endonuclease signature motif containing protein');
    assert.strictEqual(a.predicted.name, 'HNH nuclease domain-containing protein');
    assert.strictEqual(a.predicted.relation, 'beside_input', 'a prediction, never the gene\'s product');
  }],
  ['the rows a predicted name rests on are not always among the gene\'s evidence ids, which is why the server cites them too', (m) => {
    const gene = productGene('AFUA_1G00920');
    const view = m.geneProduct(gene);
    assert.deepStrictEqual(view.predicted.evidenceIds, gene.annotation.predicted_product_evidence_ids);
    assert.ok(view.predicted.evidenceIds.length > 0 && view.predicted.evidenceIds.some((id) => !gene.annotation.evidence_ids.includes(id)));
  }],
  ['the search finds the final product, the predicted name and the input\'s label, in any case', (m) => {
    const named = productGene('AFUA_1G00960');
    assert.ok(m.geneProductMatches(named, 'REVERSE transcriptase'), 'FunSuite\'s name');
    assert.ok(m.geneProductMatches(named, 'uncharacterized'), 'the input\'s label');
    const kept = productGene('AFUA_1G00970');
    assert.ok(m.geneProductMatches(kept, 'monocarboxylate'), 'the input\'s product');
    assert.ok(m.geneProductMatches(kept, 'mfs transporter'), 'the predicted name');
    assert.ok(!m.geneProductMatches(kept, 'reverse transcriptase'), 'another gene\'s name');
    assert.ok(m.geneProductMatches(kept, ''), 'an empty search matches');
    // the words that say the input gave no label are no product: a search for "product" finds no gene for them
    assert.ok(!m.geneProductMatches({ product: null, annotation: null }, 'product'), 'a gene with no label and no summary');
    assert.ok(!m.geneProductMatches({ product: null, annotation: { product: 'kinase' } }, 'recorded'), 'a summary with no source is not recorded');
  }],
];

const PRODUCT_EDGES = [
  ['a gene with no summary, or a summary written before T475, shows the input file\'s label as the views always did', (m) => {
    const bare = m.geneProduct({ product: 'putative MFS transporter', annotation: null });
    assert.deepStrictEqual(bare, { state: 'not_recorded', name: 'putative MFS transporter', labelText: 'putative MFS transporter' });
    assert.deepStrictEqual(m.geneProduct({ product: 'putative MFS transporter' }), bare);
    // a summary with its other fields but no product: BGC Annotate before T475
    const old = m.geneProduct({ product: 'putative MFS transporter', annotation: { locus_tag: 'G1', role: 'transport', level: 'E3', summary: 'x' } });
    assert.deepStrictEqual(old, bare);
    // the real genes of the NC_007199.1 fixture (written before T475) are all not_recorded and show their label
    let n = 0;
    for (const bgc of FIXTURE.bgcs) {
      for (const gene of bgc.genes) {
        const view = m.geneProduct(gene);
        assert.strictEqual(view.state, 'not_recorded', gene.locus_tag);
        assert.strictEqual(view.name, gene.product ?? NO_PRODUCT_WORDS);
        n += 1;
      }
    }
    assert.ok(n >= 10, `${n} real genes of a dataset written before T475`);
  }],
  ['a missing input label is the helper\'s words, not a placeholder product', (m) => {
    for (const input of [null, undefined, '', '   ']) {
      assert.strictEqual(m.geneProduct({ product: input, annotation: null }).name, NO_PRODUCT_WORDS, JSON.stringify(input));
    }
    const named = m.geneProduct({ product: null, annotation: { product: 'kinase', product_source: 'funsuite:N6_interpro_name', predicted_product: 'kinase', predicted_product_source: 'funsuite:N6_interpro_name', predicted_product_rule_version: '1' } });
    assert.strictEqual(named.name, 'kinase');
    assert.strictEqual(named.inputWords, m.PRODUCT_INPUT_NO_LABEL, 'the input gave no label: said, not a "not kept" label');
  }],
  ['a product with no source, or a source with no product, is not recorded: nothing is inferred', (m) => {
    assert.strictEqual(productOf(m, { product: 'kinase' }).state, 'not_recorded');
    assert.strictEqual(productOf(m, { product_source: 'input_annotation' }).state, 'not_recorded');
    assert.strictEqual(productOf(m, { product: '  ', product_source: 'none' }).state, 'not_recorded');
    assert.strictEqual(productOf(m, { product: 'kinase', product_source: '' }).state, 'not_recorded');
  }],
  ['a source the vocabulary does not know is shown as recorded and claims nothing', (m) => {
    const view = productOf(m, { product: 'kinase', product_source: 'curated:expert' });
    assert.strictEqual(view.state, 'recorded');
    assert.strictEqual(view.kind, 'other');
    assert.strictEqual(view.sourceShort, 'curated:expert');
    assert.strictEqual(view.sourceWords, 'Source as recorded: curated:expert.');
    assert.strictEqual(view.inputWords, null, 'no claim about the input file\'s label');
    assert.strictEqual(view.namedBy, null);
  }],
  ['a rung the mirror does not know is shown as recorded, never mapped to another', (m) => {
    const view = productOf(m, { product: 'kinase', product_source: 'funsuite:N9_new_rung', predicted_product: 'kinase', predicted_product_source: 'funsuite:N9_new_rung', predicted_product_rule_version: '2' });
    assert.strictEqual(view.kind, 'funsuite');
    assert.strictEqual(view.sourceShort, 'Named by FunSuite: N9_new_rung');
    assert.strictEqual(view.predicted.rungWords, 'N9_new_rung');
    assert.strictEqual(view.predicted.words, 'N9_new_rung, naming rule version 2');
    const bare = productOf(m, { product: 'kinase', product_source: 'funsuite:' });
    assert.strictEqual(bare.kind, 'funsuite');
    assert.strictEqual(bare.sourceShort, 'Named by FunSuite');
  }],
  ['a name beside the input\'s needs both its name and its source; a name with no rule version is shown without one', (m) => {
    assert.strictEqual(productOf(m, { product: 'kinase', product_source: 'input_annotation', predicted_product: 'protein kinase' }).predicted, null);
    assert.strictEqual(productOf(m, { product: 'kinase', product_source: 'input_annotation', predicted_product_source: 'funsuite:N6_interpro_name' }).predicted, null);
    const view = productOf(m, { product: 'kinase', product_source: 'input_annotation', predicted_product: 'protein kinase', predicted_product_source: 'funsuite:N6_interpro_name' });
    assert.strictEqual(view.predicted.ruleVersion, null);
    assert.strictEqual(view.predicted.words, 'InterPro entry name (N6_interpro_name)');
    assert.deepStrictEqual(view.predicted.evidenceIds, []);
    assert.strictEqual(view.predictedNone, null);
  }],
  ['the input\'s product is not trimmed, cased or cleaned', (m) => {
    const odd = '  Putative  ABC transporter, ATP-binding (EC 3.6.3.-) ';
    assert.strictEqual(productOf(m, { product: odd, product_source: 'input_annotation' }).name, odd);
    assert.strictEqual(productOf(m, { product: 'Cytochrome P450', product_source: 'input_annotation' }, 'x').name, 'Cytochrome P450');
  }],
  ['no label, product or predicted name moves a role, a class, a level, a flag or a summary (decisions 34 and 38)', (m) => {
    const bgc = bgcOf('BGC_005_NC_007199.1');
    let genes = 0;
    for (const gene of bgc.genes) {
      const before = m.geneAnnotation(gene, bgc);
      const labelled = clone(gene);
      labelled.product = 'cytochrome P450 monooxygenase';
      labelled.gene_name = 'tf1';
      labelled.annotation = {
        ...labelled.annotation,
        gene_name: 'tf1', product: 'transcription factor', product_source: 'funsuite:N6_interpro_name', predicted_product: 'transcription factor',
        predicted_product_source: 'funsuite:N6_interpro_name', predicted_product_rule_version: '1', predicted_product_evidence_ids: [], predicted_product_inferences: [],
      };
      assert.deepStrictEqual(m.geneAnnotation(labelled, bgc), before, `${gene.locus_tag}: the gene summary view`);
      assert.deepStrictEqual(geneColour.geneRole(labelled, bgc), geneColour.geneRole(gene, bgc), `${gene.locus_tag}: the role shown`);
      genes += 1;
    }
    assert.ok(genes >= 3);
  }],
];


// ---------------------------------------------------------------------------------------------------------------------
// The virulence axis and the Starship position (T687; the T686 contract, `docs/bgc_annotate.md` §32.11, data dictionary §8.B3, §8.E22, §8.O)
// ---------------------------------------------------------------------------------------------------------------------
// The records are REAL: `virulence.records.json` holds the datasets the server serves for T686's two live runs (the planted PHI-base tree SYN_AFUM, real DIAMOND against PHI-base 4.19,
// host context `both`; the real Gene Prediction tree SSB000003.1, whole-sequence BGC inside the Starship element Prometheus). Cases no live run has (a supported gene, a tested-negative association,
// an effector candidate, an undeclared host, a partial containment, a family or classifier row) are DERIVED from them by editing the field the case is about, and say so.

const VIRULENCE_FIXTURE = JSON.parse(fs.readFileSync(path.join(here, 'virulence.records.json'), 'utf-8'));
const virBgc = (sample, id) => clone(VIRULENCE_FIXTURE.samples[sample].bgcs.find((b) => b.consolidated_id === id));
const virMetadata = (sample) => clone(VIRULENCE_FIXTURE.samples[sample].metadata);
const virRows = (sample, bgcId) => clone(VIRULENCE_FIXTURE.samples[sample].evidence_responses[bgcId]);
const SYN_A = 'planted_A_fumigatus_LoP_animal_A3QX02';
const SYN_NEGATIVE = 'planted_tested_negative_only_animal_A0A0D2XDM3';
const SYN_NONE = 'AFUA_6G00330';
const SYN_NO_BLOCK = 'planted_A_fumigatus_reduced_virulence_mammal_A1CLC0';
const SYN_MANY = 'AFUA_6G03520';
const SSB_CARGO = 'SSB000003.1_g00020';
const SSB_CANDIDATE = 'SSB000003.1_g00130';
const SSB_ID = 'BGC_001_SSB000003.1';
const geneRaw = (bgc, tag) => {
  const gene = bgc.genes.find((g) => g.locus_tag === tag);
  assert.ok(gene, `the fixture holds ${tag}`);
  return gene;
};
const summaryOf = (m, bgc, tag) => {
  const view = m.geneAnnotation(geneRaw(bgc, tag), bgc);
  assert.strictEqual(view.state, 'annotated', tag);
  return view.gene;
};
/** The view of one gene's virulence block. */
const virOf = (m, bgc, tag) => m.geneVirulence(summaryOf(m, bgc, tag));
/** A copy of the BGC whose gene `tag` has its virulence block edited (a DERIVED case). */
const patched = (bgc, tag, patch) => {
  const copy = clone(bgc);
  const gene = geneRaw(copy, tag);
  gene.annotation.virulence = patch === null ? null : { ...gene.annotation.virulence, ...patch };
  return copy;
};
const blockOf = (m, bgc, tag) => {
  const view = virOf(m, bgc, tag);
  assert.strictEqual(view.state, 'block', tag);
  return view.block;
};
const cardTable = () => {
  const text = fs.readFileSync(path.join(here, 'fixtures', 'snapshots', 'virulence_wording_table.md'), 'utf-8');
  const at = text.indexOf('| Value | The page\'s words |');
  assert.ok(at >= 0, 'the snapshot has the wording table');
  const end = text.indexOf('\n\n', at);
  return Object.fromEntries([...text.slice(at, end < 0 ? undefined : end).matchAll(/^\s*\| `(\w+)` \| (.+) \|$/gm)].map((x) => [x[1], x[2]]));
};
const FORBIDDEN_PHRASES = ['horizontally transferred', 'acquired by horizontal transfer', 'effector cargo'];
const stringsOf = (value, out = []) => {
  if (typeof value === 'string') out.push(value);
  else if (Array.isArray(value)) value.forEach((item) => stringsOf(item, out));
  else if (value && typeof value === 'object') Object.values(value).forEach((item) => stringsOf(item, out));
  return out;
};

const VIRULENCE = [
  ['the five words of the association are the card T687\'s (item 2), and an association this build does not know is printed as recorded', (m) => {
    const card = cardTable();
    assert.deepStrictEqual(Object.keys(card), ['supported', 'candidate', 'tested_negative', 'none', 'null']);
    for (const key of ['supported', 'candidate', 'tested_negative', 'none']) assert.strictEqual(m.VIRULENCE_ASSOCIATION_WORDS[key], card[key], key);
    assert.strictEqual(m.VIRULENCE_NOT_ASSESSED_WORDS, card.null);
    assert.deepStrictEqual([...m.VIRULENCE_ASSOCIATIONS], ['supported', 'candidate', 'tested_negative', 'none']);
    const unknown = blockOf(m, patched(virBgc('SYN_AFUM', 'BGC_A'), SYN_A, { association: 'plausible' }), SYN_A);
    assert.strictEqual(unknown.word, 'plausible');
    assert.strictEqual(unknown.association, null);
    assert.strictEqual(unknown.claims, false, 'a value this build does not know is no statement');
  }],
  ['the effector chip, the evidence kinds and the example sentences are the contract\'s (data dictionary §8.B3)', (m) => {
    assert.strictEqual(m.EFFECTOR_CANDIDATE_WORDS, 'Effector candidate');
    assert.deepStrictEqual(Object.keys(m.VIRULENCE_KIND_WORDS), ['curated_reference', 'family', 'classifier', 'secretion', 'cargo_position']);
    for (const kind of Object.keys(m.VIRULENCE_KIND_WORDS)) assert.ok(dictionaryText.includes(`\`${kind}\``), `the dictionary lists the kind ${kind}`);
    for (const [feature, kind] of [['phi_hit', 'curated_reference'], ['virulence_family', 'family'], ['effector_prediction', 'classifier'], ['virulence_prediction', 'classifier'], ['starship_cargo_position', 'cargo_position']]) {
      assert.ok(vocabText.includes(`  ${feature}:`), `the vocabulary declares ${feature}`);
      const row = { evidenceId: 'e', featureType: feature, qualifiers: [], annotator: 'a', tool: 't', toolVersion: '1', method: '', database: null, label: null, levelHint: 'E4', levelHintName: null, evidenceClass: '', ecoId: null, position: null, score: null };
      assert.strictEqual(m.virulenceRowFacts(row).kind, kind, feature);
    }
    assert.strictEqual(m.virulenceRowFacts({ evidenceId: 'e', featureType: 'domain', qualifiers: [] }), null, 'a row of another feature type is not a row of the axis');
    // the polarity qualifier and its values are the annotators' (spec §32.11): a PHI-base hit is positive, negative or none
    assert.ok(spec.includes('`positive`: a virulence phenotype; `negative`: a tested negative; `none`'));
  }],
  ['a real candidate gene reads as the card says: the words, the level, the kind, the reference and the host track, no effector chip', (m) => {
    const bgc = virBgc('SYN_AFUM', 'BGC_A');
    const view = virOf(m, bgc, SYN_A);
    assert.strictEqual(view.state, 'block');
    assert.strictEqual(view.inCell, true);
    const block = view.block;
    assert.strictEqual(block.association, 'candidate');
    assert.strictEqual(block.word, 'Virulence candidate');
    assert.strictEqual(block.claims, true);
    assert.strictEqual(block.level, 'E2');
    assert.deepStrictEqual(block.kinds, [{ key: 'curated_reference', word: 'Curated reference' }]);
    assert.strictEqual(block.hostTrack, 'both');
    assert.strictEqual(block.hostTrackWords, 'Both plant and animal hosts');
    assert.strictEqual(block.effectorChip, false, 'the producer recorded no effector candidate');
    assert.strictEqual(block.referenceWords, 'loss of pathogenicity in Aspergillus fumigatus (animal host), PubMed 17542914');
    assert.strictEqual(block.againstWords, null);
    assert.strictEqual(block.alsoTestedNegative, false);
    assert.match(block.withheld, /^supported is withheld by the release gate: the calibration measurement\(s\) 1 /);
    assert.strictEqual(block.independentSupports, 2);
    assert.strictEqual(block.cargo, null);
    assert.strictEqual(block.summary, geneRaw(bgc, SYN_A).annotation.virulence.summary, 'the producer\'s sentence, unchanged');
    assert.deepStrictEqual(block.evidenceIds, ['930bd8aea39141b48dd3', 'd95da8a9c21fa3a243fe']);
  }],
  ['a real gene with a tested negative beside a positive row says so; a gene assessed with nothing writes nothing in the cell; a gene with no block is not recorded', (m) => {
    const bgc = virBgc('SYN_AFUM', 'BGC_A');
    const also = blockOf(m, bgc, SYN_NEGATIVE);
    assert.strictEqual(also.alsoTestedNegative, true);
    assert.strictEqual(also.association, 'candidate');
    assert.strictEqual(also.againstWords, null, 'the claim itself is positive; the negative is a row, listed in the drawer');
    const b = virBgc('SYN_AFUM', 'BGC_B');
    const none = virOf(m, b, SYN_NONE);
    assert.strictEqual(none.state, 'block');
    assert.strictEqual(none.inCell, false, 'a gene the axis assessed and found nothing for has an empty cell');
    assert.strictEqual(none.block.word, 'No virulence evidence');
    assert.strictEqual(none.block.association, 'none');
    assert.strictEqual(none.block.claims, false);
    assert.deepStrictEqual(virOf(m, bgc, SYN_NO_BLOCK), { state: 'not_recorded', inCell: false }, 'a gene no annotator of the axis reached has no block: nothing is inferred');
  }],
  ['the Virulence column is drawn when some gene has a claim, and not when every block is none, not assessed or absent', (m) => {
    const bgc = virBgc('SYN_AFUM', 'BGC_A');
    assert.deepStrictEqual(m.geneColumns(bgc).virulenceColumn, { shown: true });
    const quiet = clone(bgc);
    for (const gene of quiet.genes) if (gene.annotation?.virulence) gene.annotation.virulence = { ...gene.annotation.virulence, association: 'none', effector_candidate: null };
    assert.deepStrictEqual(m.geneColumns(quiet).virulenceColumn, { shown: false, why: 'no_value' });
    const ssb = virBgc('SSB000003.1', SSB_ID);
    assert.strictEqual(m.geneColumns(ssb).virulenceColumn.shown, false, 'the one candidate of the element is at E4 (a PHI-base homologue with no calibrated floor): no claim of the cell, so no column');
    assert.strictEqual(m.geneColumns(patched(ssb, SSB_CANDIDATE, { association_level: 'E3' })).virulenceColumn.shown, true, 'the same candidate at E3 is a claim of the cell');
    const onlyCargo = clone(ssb);
    onlyCargo.genes = onlyCargo.genes.filter((g) => g.locus_tag !== SSB_CANDIDATE);
    assert.strictEqual(m.geneColumns(onlyCargo).virulenceColumn.shown, false, 'a Starship position alone is no claim: the column is not drawn for it');
    const before = bgcOf('BGC_005_NC_007199.1');
    assert.strictEqual(m.geneColumns(before).virulenceColumn.shown, false, 'a report written before T686');
  }],
  ['a report written before T686 renders exactly as before: no block, no Starship position, no record of the run', (m) => {
    const bgc = bgcOf('BGC_005_NC_007199.1');
    for (const gene of bgc.genes) {
      const view = m.geneAnnotation(gene, bgc);
      if (view.state === 'annotated') assert.deepStrictEqual(m.geneVirulence(view.gene), { state: 'not_recorded', inCell: false }, gene.locus_tag);
    }
    const summary = m.bgcAnnotation(bgc);
    assert.strictEqual(summary.state, 'annotated');
    assert.deepStrictEqual(summary.summary.starshipCargo, { state: 'not_recorded' });
    assert.deepStrictEqual(m.virulenceRun(FIXTURE.metadata), { state: 'not_in_dataset' });
    assert.deepStrictEqual(m.virulenceRun(undefined), { state: 'not_in_dataset' });
    assert.deepStrictEqual(m.virulenceRun({ reconciliation: { secretion: {} } }), { state: 'not_in_dataset' });
  }],
  ['a supported gene (derived: the release gate open) reads as the card says; a tested-negative association is evidence against, with its species and PubMed id', (m) => {
    const bgc = virBgc('SYN_AFUM', 'BGC_A');
    const supported = blockOf(m, patched(bgc, SYN_A, { association: 'supported', association_withheld: null }), SYN_A);
    assert.strictEqual(supported.word, 'Virulence-associated (curated or family evidence)');
    assert.strictEqual(supported.claims, true);
    assert.strictEqual(supported.level, 'E2');
    // the tested negative: the fields of the real negative row of the gene, as T686 copies them from the strongest claim
    const rows = Object.values(virRows('SYN_AFUM', 'BGC_A').gene_rows[SYN_NEGATIVE]);
    const negative = rows.find((row) => row.qualifiers.polarity === 'negative');
    assert.ok(negative, 'the real gene has a tested-negative row');
    const q = negative.qualifiers;
    const against = blockOf(m, patched(bgc, SYN_NEGATIVE, {
      association: 'tested_negative', association_level: null, reference_phenotype: q.phenotype, reference_species: q.pathogen_species, reference_host_kingdom: q.host_kingdom, reference_pubmed: q.pubmed, independent_supports: 0,
    }), SYN_NEGATIVE);
    assert.strictEqual(against.word, 'Tested, no virulence phenotype');
    assert.strictEqual(against.claims, true);
    assert.strictEqual(against.level, null, 'a tested negative has no level on the axis');
    assert.strictEqual(against.againstWords, `Evidence against: unaffected pathogenicity in Fusarium oxysporum (${q.host_kingdom} host), PubMed 25865793`);
    assert.match(against.againstWords, /^Evidence against: .*Fusarium oxysporum.*PubMed 25865793$/);
    assert.strictEqual(against.alsoTestedNegative, false, 'it is the association itself');
    const levelled = blockOf(m, patched(bgc, SYN_NEGATIVE, { association: 'tested_negative', association_level: 'E3' }), SYN_NEGATIVE);
    assert.strictEqual(levelled.level, null, 'a level recorded beside a tested negative is not shown: it has no level on the axis');
    assert.strictEqual(blockOf(m, patched(bgc, SYN_A, { association: 'none', association_level: 'E3' }), SYN_A).level, null);
    const bare = blockOf(m, patched(bgc, SYN_NEGATIVE, { association: 'tested_negative', association_level: null, reference_phenotype: null, reference_species: null, reference_host_kingdom: null, reference_pubmed: null }), SYN_NEGATIVE);
    assert.strictEqual(bare.againstWords, 'Evidence against: the reference is not recorded.', 'never omitted, never invented');
  }],
  ['the Effector candidate chip is the plant track\'s alone: true, and the host track plant or both', (m) => {
    const bgc = virBgc('SYN_AFUM', 'BGC_A');
    for (const [track, expected] of [['plant', true], ['both', true], ['animal', false], ['unknown', false], [null, false]]) {
      assert.strictEqual(blockOf(m, patched(bgc, SYN_A, { effector_candidate: true, host_track: track }), SYN_A).effectorChip, expected, `host track ${track}`);
    }
    for (const value of [false, null]) assert.strictEqual(blockOf(m, patched(bgc, SYN_A, { effector_candidate: value, host_track: 'plant' }), SYN_A).effectorChip, false, `effector_candidate ${value}`);
    assert.strictEqual(blockOf(m, patched(bgc, SYN_A, { effector_candidate: 'yes', host_track: 'plant' }), SYN_A).effectorChip, false, 'a value that is not a boolean is no chip');
    // a gene with only the chip still writes it in the cell
    const chipOnly = virOf(m, patched(bgc, SYN_A, { association: 'none', association_level: null, effector_candidate: true, host_track: 'plant' }), SYN_A);
    assert.strictEqual(chipOnly.inCell, true);
    assert.strictEqual(chipOnly.block.claims, false);
    // the real candidate has no chip
    assert.strictEqual(blockOf(m, bgc, SYN_A).effectorChip, false);
  }],
  ['the cell writes only what matters (the user, 2026-11-20): supported, or a candidate at E1 to E3; a candidate at E4 and a tested negative stay in the drawer', (m) => {
    assert.deepStrictEqual([...m.VIRULENCE_CELL_LEVELS], ['E1', 'E2', 'E3']);
    assert.match(policiesText, /^\s*supported_max_level: E3\s*$/m, 'the strongest level the run can grade supported is the cell\'s weakest');
    const bgc = virBgc('SYN_AFUM', 'BGC_A');
    const real = virOf(m, bgc, SYN_A);
    assert.strictEqual(real.inCell, true);
    assert.strictEqual(real.block.strong, true, 'the real candidate at E2 (a near-identical PHI-base hit) is a claim of the cell');
    assert.strictEqual(real.block.basisWords, 'loss of pathogenicity in Aspergillus fumigatus (animal host), PubMed 17542914', 'no family: the PHI-base claim it rests on');
    for (const level of ['E4', 'E5', null, 'E9']) {
      const weak = virOf(m, patched(bgc, SYN_A, { association_level: level }), SYN_A);
      assert.strictEqual(weak.inCell, false, `a candidate at ${level} is not in the cell`);
      assert.strictEqual(weak.block.strong, false);
      assert.strictEqual(weak.block.claims, true, 'it is still a statement of the block, worded in the drawer');
      assert.strictEqual(weak.block.basisWords, null);
    }
    const negative = virOf(m, patched(bgc, SYN_NEGATIVE, { association: 'tested_negative', association_level: null }), SYN_NEGATIVE);
    assert.strictEqual(negative.inCell, false, 'a tested negative alone is not in the cell');
    assert.match(negative.block.againstWords, /^Evidence against: /, 'the drawer still words it as evidence against');
    const supported = virOf(m, patched(bgc, SYN_A, { association: 'supported', association_level: 'E3', predicted_virulence_role: 'Fungal hydrophobin' }), SYN_A);
    assert.strictEqual(supported.inCell, true);
    assert.strictEqual(supported.block.basisWords, 'Fungal hydrophobin', 'the family the claim rests on, before the PHI-base phenotype');
    const supportedBare = virOf(m, patched(bgc, SYN_A, { association: 'supported', association_level: 'E3', predicted_virulence_role: null, reference_phenotype: null, reference_species: null, reference_host_kingdom: null, reference_pubmed: null }), SYN_A);
    assert.strictEqual(supportedBare.block.basisWords, null, 'nothing recorded, nothing invented');
    assert.match(m.VIRULENCE_COLUMN_TITLE, /E1–E3/);
  }],
  ['a Starship position of a gene is a chip beside a claim and a line in the drawer; a gene with the position alone is not in the cell', (m) => {
    const ssb = virBgc('SSB000003.1', SSB_ID);
    const cargo = virOf(m, ssb, SSB_CARGO);
    assert.strictEqual(cargo.inCell, false);
    assert.strictEqual(cargo.block.word, 'No virulence evidence');
    assert.deepStrictEqual(cargo.block.cargo, { element: 'SSB000003.1', family: 'Prometheus', words: 'Starship element SSB000003.1 (Prometheus)', assembly: 'SSB000003.1' });
    assert.deepStrictEqual(cargo.block.kinds, [{ key: 'cargo_position', word: 'Starship position' }]);
    assert.match(cargo.block.summary, /Lies within Starship element SSB000003\.1 \(Prometheus\)\.$/, 'the producer\'s sentence');
    const candidate = blockOf(m, ssb, SSB_CANDIDATE);
    assert.strictEqual(candidate.association, 'candidate');
    assert.strictEqual(candidate.level, 'E4');
    assert.strictEqual(candidate.referenceWords, 'reduced virulence in Verticillium dahliae (plant host), PubMed 29177887');
    assert.strictEqual(candidate.cargo, null, 'this gene has no cargo row of its own');
    const both = blockOf(m, patched(ssb, SSB_CANDIDATE, { cargo_element_id: 'SSB000003.1', cargo_element_family: null, cargo_assembly_accession: null, evidence_kinds: ['curated_reference', 'cargo_position'] }), SSB_CANDIDATE);
    assert.strictEqual(both.cargo.words, 'Starship element SSB000003.1', 'no family without Starbase\'s comment: no parentheses');
    assert.strictEqual(both.cargo.assembly, null);
    const noPosition = blockOf(m, patched(ssb, SSB_CANDIDATE, { association: null, association_level: null, evidence_kinds: ['cargo_position'], cargo_element_id: 'X' }), SSB_CANDIDATE);
    assert.strictEqual(noPosition.word, 'Not assessed', 'no annotator of the axis finished: the block holds the position alone');
    assert.strictEqual(noPosition.claims, false);
    assert.strictEqual(noPosition.association, null);
  }],
  ['the BGC\'s Starship position: the element, its family and the containment word, and nothing about how it got there; a summary with none draws none', (m) => {
    const ssb = virBgc('SSB000003.1', SSB_ID);
    const view = m.bgcAnnotation(ssb);
    assert.strictEqual(view.state, 'annotated');
    const cargo = view.summary.starshipCargo;
    assert.strictEqual(cargo.state, 'cargo');
    assert.strictEqual(cargo.element, 'SSB000003.1');
    assert.strictEqual(cargo.family, 'Prometheus');
    assert.strictEqual(cargo.containment, 'contained');
    assert.strictEqual(cargo.containmentWords, 'wholly within');
    assert.strictEqual(cargo.words, 'Lies within Starship element SSB000003.1 (Prometheus), wholly within.');
    assert.strictEqual(cargo.assembly, 'SSB000003.1');
    const withCargo = (patch) => {
      const copy = clone(ssb);
      copy.annotation.starship_cargo = patch === null ? null : { ...copy.annotation.starship_cargo, ...patch };
      return m.bgcAnnotation(copy).summary.starshipCargo;
    };
    const partial = withCargo({ containment: 'partial', overlap_fraction: 0.4237 });
    assert.strictEqual(partial.containmentWords, 'partly overlapping, 42 %');
    assert.strictEqual(partial.words, 'Lies within Starship element SSB000003.1 (Prometheus), partly overlapping, 42 %.');
    assert.strictEqual(withCargo({ containment: 'partial', overlap_fraction: null }).containmentWords, 'partly overlapping', 'a fraction the record does not give is not invented');
    assert.strictEqual(withCargo({ containment: 'partial', overlap_fraction: 1.7 }).containmentWords, 'partly overlapping', 'a fraction outside 0 to 1 is no fraction');
    assert.strictEqual(withCargo({ containment: 'adjacent' }).containmentWords, 'adjacent', 'a containment this build does not know is printed as recorded');
    assert.strictEqual(withCargo({ family: null }).words, 'Lies within Starship element SSB000003.1, wholly within.');
    assert.deepStrictEqual(withCargo(null), { state: 'not_recorded' }, 'no row: never "not cargo"');
    assert.deepStrictEqual(withCargo({ element: null }), { state: 'not_recorded' });
    assert.deepStrictEqual(withCargo({ containment: null }), { state: 'not_recorded' });
    assert.deepStrictEqual(m.bgcAnnotation(virBgc('SYN_AFUM', 'BGC_A')).summary.starshipCargo, { state: 'not_recorded' });
  }],
  ['the rows behind a statement are read from their own qualifiers: a tested negative is a row of evidence against, never omitted, and the supporting rows come first', (m) => {
    const bgc = virBgc('SYN_AFUM', 'BGC_A');
    const view = m.geneEvidenceFromResponse(virRows('SYN_AFUM', 'BGC_A'), 'BGC_A');
    const block = blockOf(m, bgc, SYN_NEGATIVE);
    const shown = m.geneEvidenceOf(view, SYN_NEGATIVE, block.evidenceIds);
    assert.strictEqual(shown.state, 'rows');
    assert.strictEqual(shown.notFound.length, 0);
    const facts = m.virulenceRowsOf(shown.shown);
    assert.strictEqual(facts.length, 3, 'all three rows: none is left out');
    assert.deepStrictEqual(facts.map((f) => f.against), [false, true, true], 'the supporting row first, then the two rows that are evidence against');
    assert.strictEqual(facts[0].polarityWords, 'Supports a virulence phenotype');
    assert.strictEqual(facts[0].species, 'Magnaporthe oryzae');
    assert.strictEqual(facts[0].pubmed, '24098112');
    assert.strictEqual(facts[0].referenceWords, 'reduced virulence in Magnaporthe oryzae (plant host), PubMed 24098112');
    for (const f of facts.slice(1)) {
      assert.strictEqual(f.polarityWords, 'Evidence against: tested, no virulence phenotype');
      assert.strictEqual(f.species, 'Fusarium oxysporum');
      assert.strictEqual(f.pubmed, '25865793');
      assert.strictEqual(f.phenotype, 'unaffected pathogenicity');
      assert.strictEqual(f.kind, 'curated_reference');
    }
    assert.deepStrictEqual(facts.map((f) => f.track).sort(), ['animal', 'plant', 'plant']);
    for (const f of facts) {
      assert.strictEqual(f.tool.startsWith('DIAMOND (PHI-base'), true);
      assert.strictEqual(f.toolVersion, '2.2.8');
      assert.match(f.database, /^phibase_(plant|animal) PHIbase_release_v4\.19$/);
    }
    // a gene of 31 rows: every one is kept, the order stable inside a group
    const many = m.geneEvidenceOf(view, SYN_MANY, blockOf(m, virBgc('SYN_AFUM', 'BGC_B'), SYN_MANY).evidenceIds);
    assert.strictEqual(many.state, 'rows');
  }],
  ['a family row, a classifier row and a cargo row are read as the axis writes them (derived rows: no live run has them)', (m) => {
    const rowOf = (featureType, qualifiers, extra = {}) => ({
      evidence_id: `e-${featureType}`, locus_tag: 'G', annotator: 'a', tool: 't', tool_version: '1', method: 'm', feature_type: featureType, feature_id: 'f', level_hint: 'E3', evidence_class: 'sequence_model_match', qualifiers, ...extra,
    });
    const list = [
      rowOf('virulence_family', { family_class: 'effector_specific' }),
      rowOf('virulence_family', { family_class: 'context_only' }, { evidence_id: 'e-ctx', level_hint: 'E5' }),
      rowOf('effector_prediction', { polarity: 'positive', track: 'plant', correlated_with: ['sscp_features'] }, { evidence_id: 'e-pos', level_hint: 'E4' }),
      rowOf('virulence_prediction', { polarity: 'none' }, { evidence_id: 'e-none', level_hint: 'E5' }),
      rowOf('starship_cargo_position', { element_id: 'SSB1' }, { evidence_id: 'e-cargo', level_hint: 'E5' }),
      rowOf('effector_prediction', {}, { evidence_id: 'e-bare', level_hint: 'E4' }),
      rowOf('phi_hit', { phenotype: 'reduced virulence' }, { evidence_id: 'e-phi-bare', level_hint: 'E3' }),
      rowOf('phi_hit', { polarity: 'none', phenotype: 'lethal' }, { evidence_id: 'e-phi-none', level_hint: 'E4' }),
    ];
    const rows = Object.fromEntries(list.map((row) => [row.evidence_id, row]));
    const view = m.geneEvidenceFromResponse({ bgc_id: 'B', gene_rows: { G: rows } }, 'B');
    const facts = m.virulenceRowsOf(m.geneEvidenceOf(view, 'G', Object.values(rows).map((r) => r.evidence_id)).shown);
    const byId = Object.fromEntries(facts.map((f) => [f.evidenceId, f]));
    assert.strictEqual(byId['e-virulence_family'].polarityWords, 'Supports (effector-specific family)');
    assert.strictEqual(byId['e-ctx'].polarityWords, 'Context only (no claim)');
    assert.strictEqual(byId['e-pos'].polarityWords, 'Prediction: positive call');
    assert.strictEqual(byId['e-none'].polarityWords, 'Prediction: not a positive call');
    assert.strictEqual(byId['e-cargo'].polarityWords, 'Position only');
    assert.strictEqual(byId['e-bare'].polarityWords, 'No claim (polarity not recorded)', 'a row with no polarity makes no claim: nothing is inferred');
    assert.strictEqual(byId['e-phi-bare'].polarityWords, 'No claim (polarity not recorded)', 'a PHI-base hit with no polarity makes no claim either');
    assert.strictEqual(byId['e-phi-none'].polarityWords, 'No claim (not a virulence phenotype)');
    assert.strictEqual(byId['e-phi-none'].against, false);
    assert.strictEqual(byId['e-pos'].kind, 'classifier');
    assert.ok(facts.every((f) => f.against === false));
    assert.strictEqual(facts.length, 8);
  }],
  ['the run\'s record: the host context is a value; why a tool was not requested is the report\'s reason, unchanged, in the tooltip lines; the two tracks are stated once', (m) => {
    const run = m.virulenceRun(virMetadata('SYN_AFUM'));
    assert.strictEqual(run.state, 'recorded');
    assert.strictEqual(run.assessed, true);
    assert.strictEqual(run.hostContext, 'both');
    assert.strictEqual(run.hostWords, 'Both plant and animal hosts');
    const recorded = VIRULENCE_FIXTURE.samples.SYN_AFUM.metadata.reconciliation.virulence;
    const reason = recorded.not_run.find((entry) => entry.annotator === 'virulence_families').reasons[0];
    assert.ok(run.titleLines.includes(`virulence_families: Not requested — ${reason}`), 'the recorded reason, verbatim, after the lead');
    assert.ok(!run.titleLines.some((line) => line.startsWith('effector_predict')), 'an annotator not in the run has no recorded reason: no line');
    const silent = virMetadata('SYN_AFUM');
    silent.reconciliation.virulence.not_run.push({ annotator: 'funvfpred', state: 'not_requested', reasons: [] });
    assert.ok(!m.virulenceRun(silent).titleLines.some((line) => line.startsWith('funvfpred')), 'a tool the report records no reason for is not given one');
    assert.ok(run.titleLines.includes(recorded.release_gate.note), 'a closed release gate is said with the report\'s own note');
    assert.strictEqual(run.titleLines.at(-1), m.VIRULENCE_TWO_TRACK_WORDS);
    assert.match(m.VIRULENCE_TWO_TRACK_WORDS, /No validated host-matched effector predictor exists for human or animal-pathogenic fungi/);
    assert.deepStrictEqual(run.counts, [{ key: 'candidate', word: 'candidate', genes: 10 }]);
    assert.strictEqual(run.effectorCandidates, 0);
    // an undeclared host and a different run (DERIVED: the launcher's default, and the gated tools named by their reasons)
    const undeclared = virMetadata('SYN_AFUM');
    const rec = undeclared.reconciliation.virulence;
    rec.host_context = 'unknown';
    rec.not_run.push({ annotator: 'effector_predict', state: 'not_requested', reasons: ['host context undeclared (funsuite bgc-annotate --host-context {plant,animal,both,unknown})'] });
    rec.by_association = { supported: 1, candidate: 1, tested_negative: 2, none: 5, not_assessed: 0 };
    rec.effector_candidates = 2;
    const unknown = m.virulenceRun(undeclared);
    assert.strictEqual(unknown.hostContext, 'unknown');
    assert.strictEqual(unknown.hostWords, 'Not declared (default)');
    assert.ok(unknown.titleLines.includes('effector_predict: Not requested — host context undeclared (funsuite bgc-annotate --host-context {plant,animal,both,unknown})'));
    assert.strictEqual(unknown.effectorCandidates, 2);
  }],
  ['the run\'s record edge cases: a host this build does not know is printed as recorded, a run with no annotator is not assessed, a closed tool is not listed, an open gate is not said, no claim is no counts', (m) => {
    const base = () => virMetadata('SYN_AFUM');
    const withRecord = (patch) => {
      const metadata = base();
      Object.assign(metadata.reconciliation.virulence, patch);
      return metadata;
    };
    assert.strictEqual(m.virulenceRun(withRecord({ host_context: 'marine' })).hostWords, 'marine');
    assert.strictEqual(m.virulenceRun(withRecord({ status: 'not_assessed' })).assessed, false);
    assert.deepStrictEqual(m.virulenceRun(withRecord({ host_context: null })), { state: 'not_in_dataset' }, 'a record with no host context is not the record');
    const open = m.virulenceRun(withRecord({ release_gate: { ...base().reconciliation.virulence.release_gate, open: true } }));
    assert.ok(!open.titleLines.some((line) => line.includes('release gate') || line.includes('supported')), 'an open gate has nothing to say');
    const failed = withRecord({ not_run: [{ annotator: 'phibase', state: 'failed', reasons: ['diamond exited 1'] }] });
    assert.ok(!m.virulenceRun(failed).titleLines.some((line) => line.includes('diamond exited 1')), 'a failed annotator is the failure line of the tab, not a tooltip');
    const none = m.virulenceRun(withRecord({ by_association: { supported: 0, candidate: 0, tested_negative: 0, none: 13, not_assessed: 0 } }));
    assert.deepStrictEqual(none.counts, []);
  }],
  ['an annotator that ran and left a part out says the part in the tooltip, by the tool the report names, with its own reason; a failed part and a part with no reason are not said', (m) => {
    // DERIVED from the real Gene Prediction run (SSB000003.1: PHI-base ran): the entry of a plant-host run, with the words the producer wrote on a real plant-host genome (`host_gate_reason`)
    const partition = { tool: 'DIAMOND (PHI-base animal-host partition)', status: 'not_requested', reason: 'host context is plant; an animal-host PHI-base reference does not occur in this input' };
    const track = { tool: 'funsuite (animal track)', status: 'not_requested', reason: 'host context is plant; the animal-track family set does not occur in this input' };
    const metadata = virMetadata('SSB000003.1');
    metadata.reconciliation.virulence.host_context = 'plant';
    metadata.reconciliation.virulence.annotators.phibase = { state: 'ran', not_done: [partition, { tool: 'DIAMOND (PHI-base plant-host partition)', status: 'failed', reason: 'diamond exited 1' }, { tool: 'silent', status: 'not_requested', reason: '' }] };
    metadata.reconciliation.virulence.annotators.virulence_families = { state: 'ran', not_done: [track] };
    const lines = m.virulenceRun(metadata).titleLines;
    assert.ok(lines.includes(`${partition.tool}: ${m.VIRULENCE_NOT_REQUESTED_LEAD}${partition.reason}`));
    assert.ok(lines.includes(`${track.tool}: ${m.VIRULENCE_NOT_REQUESTED_LEAD}${track.reason}`));
    assert.ok(!lines.some((line) => line.includes('diamond exited 1') || line.startsWith('silent')), 'a failed part is the failure line of the tab; a part with no reason is given none');
    assert.strictEqual(lines.at(-1), m.VIRULENCE_TWO_TRACK_WORDS);
  }],
  ['the host context line of a dashboard head: drawn whenever the run is recorded, the undeclared default included, never for a dataset that records no run', (m) => {
    // the real Gene Prediction run (SSB000003.1, host context `both`: PHI-base ran, the family track was not in the annotator list)
    const real = m.hostContextLine(virMetadata('SSB000003.1'));
    assert.strictEqual(real.state, 'recorded');
    assert.deepStrictEqual([real.hostContext, real.hostWords], ['both', 'Both plant and animal hosts']);
    const recorded = VIRULENCE_FIXTURE.samples['SSB000003.1'].metadata.reconciliation.virulence;
    const reason = recorded.not_run.find((entry) => entry.annotator === 'virulence_families').reasons[0];
    assert.ok(real.titleLines.includes(`virulence_families: Not requested — ${reason}`), 'the report\'s reason, verbatim');
    assert.ok(real.titleLines.includes(recorded.release_gate.note), 'the virulence release gate is said while it is not open');
    assert.strictEqual(real.titleLines.at(-1), m.VIRULENCE_TWO_TRACK_WORDS);
    assert.ok(!real.titleLines.some((line) => line.includes('Resistance track')), 'a resistance record this run did not make says nothing');
    // DERIVED: the undeclared default (the launcher's words), EffectorP and FunVFPred not requested with the words `host_gate_reason` writes under `unknown`
    const undeclared = virMetadata('SSB000003.1');
    const how = 'host context undeclared (funsuite bgc-annotate --host-context {plant,animal,both,unknown})';
    undeclared.reconciliation.virulence.host_context = 'unknown';
    undeclared.reconciliation.virulence.not_run = [
      { annotator: 'effector_predict', state: 'not_requested', reasons: [how] },
      { annotator: 'funvfpred', state: 'not_requested', reasons: [how] },
    ];
    const line = m.hostContextLine(undeclared);
    assert.strictEqual(line.state, 'recorded', 'the undeclared default is drawn: the tooltip is where the reasons are');
    assert.deepStrictEqual([line.hostContext, line.hostWords], ['unknown', 'Not declared (default)']);
    assert.ok(line.titleLines.includes(`effector_predict: Not requested — ${how}`) && line.titleLines.includes(`funvfpred: Not requested — ${how}`));
    // no run recorded: nothing, and never "not declared"
    for (const none of [undefined, {}, FIXTURE.metadata, { reconciliation: {} }, { reconciliation: { resistance: { status: 'assessed', release_gate: { state: 'closed', surfaced_as_prioritisation: false, awaiting: ['x'] } } } }]) {
      assert.deepStrictEqual(m.hostContextLine(none), { state: 'not_recorded' });
    }
    const noHost = virMetadata('SSB000003.1');
    delete noHost.reconciliation.virulence.host_context;
    assert.deepStrictEqual(m.hostContextLine(noHost), { state: 'not_recorded' }, 'a record with no host context is not drawn with a guessed one');
  }],
  ['the host context tooltip says the resistance release gate while it is not open, in the record\'s words, before the statement of the two tracks; an open gate and a gate not recorded say nothing', (m) => {
    // the gate record of a real genome (GCA_012959155.1 of the genome dashboard's fixture), put on the real Gene Prediction run's metadata (the Starship tree has no resistance record: DERIVED)
    const gate = {
      awaiting: ['approval of the error rate of measurement 1'],
      error_rate_approved: false,
      missing_measurements: [],
      recorded: ['1', '2', '3', '4', '5', '6'],
      requires: ['1', '2', '3'],
      state: 'closed',
      surfaced_as_prioritisation: false,
    };
    const withGate = (patch) => {
      const metadata = virMetadata('SSB000003.1');
      metadata.reconciliation.resistance = { status: 'assessed', release_gate: { ...gate, ...patch } };
      return metadata;
    };
    const closed = m.hostContextLine(withGate({}));
    assert.strictEqual(closed.state, 'recorded');
    assert.ok(closed.titleLines.includes('Resistance track: release gate closed (awaiting approval of the error rate of measurement 1)'));
    assert.strictEqual(closed.titleLines.at(-1), m.VIRULENCE_TWO_TRACK_WORDS, 'the statement of the two tracks closes the tooltip');
    assert.strictEqual(closed.titleLines.at(-2), 'Resistance track: release gate closed (awaiting approval of the error rate of measurement 1)');
    assert.ok(m.hostContextLine(withGate({ missing_measurements: ['4', '5'], awaiting: [] })).titleLines.includes('Resistance track: release gate closed (measurements not recorded: 4, 5)'));
    assert.ok(m.hostContextLine(withGate({ missing_measurements: ['4'] })).titleLines.includes('Resistance track: release gate closed (measurements not recorded: 4; awaiting approval of the error rate of measurement 1)'));
    assert.ok(m.hostContextLine(withGate({ awaiting: [], missing_measurements: [] })).titleLines.includes(m.RESISTANCE_GATE_CLOSED_WORDS));
    const open = m.hostContextLine(withGate({ state: 'open', surfaced_as_prioritisation: true, awaiting: [] }));
    assert.ok(!open.titleLines.some((l) => l.includes('Resistance track')), 'an open gate has nothing to say');
    const half = m.hostContextLine(withGate({ state: 'open', surfaced_as_prioritisation: false, awaiting: [] }));
    assert.ok(half.titleLines.includes(m.RESISTANCE_GATE_CLOSED_WORDS), 'a half-edited gate is closed, as resistanceGate reads it');
    const unrecorded = withGate({});
    delete unrecorded.reconciliation.resistance.release_gate;
    assert.ok(!m.hostContextLine(unrecorded).titleLines.some((l) => l.includes('Resistance track')), 'a gate the report does not record is not said to be closed');
  }],
  ['the axis is beside the role: a block moves no role, class, level or role shown, and the page words never say the forbidden things', (m) => {
    const bgc = virBgc('SYN_AFUM', 'BGC_B');
    let genes = 0;
    for (const gene of bgc.genes) {
      const stripped = clone(bgc);
      geneRaw(stripped, gene.locus_tag).annotation.virulence = null;
      const a = m.geneAnnotation(gene, bgc);
      const b = m.geneAnnotation(geneRaw(stripped, gene.locus_tag), stripped);
      assert.strictEqual(a.state, 'annotated');
      for (const key of ['role', 'roleWord', 'level', 'classId', 'classWord', 'reactionClass', 'ec', 'summary', 'evidenceIds']) assert.deepStrictEqual(a.gene[key], b.gene[key], `${gene.locus_tag}: ${key}`);
      assert.deepStrictEqual(geneColour.geneRole(gene, bgc), geneColour.geneRole(geneRaw(stripped, gene.locus_tag), stripped), `${gene.locus_tag}: the role shown`);
      genes += 1;
    }
    assert.ok(genes >= 4);
    // the same on REAL annotated genes with roles and levels of their own (Af293, the T281 fixture): each gets a derived candidate block, then each is compared with itself without it
    const real = bgcOf('BGC_005_NC_007199.1');
    let roles = new Set();
    for (const gene of real.genes) {
      const view = m.geneAnnotation(gene, real);
      if (view.state !== 'annotated') continue;
      const withBlock = clone(real);
      geneRaw(withBlock, gene.locus_tag).annotation.virulence = { ...clone(VIRULENCE_FIXTURE.samples.SYN_AFUM.bgcs[0].genes[1].annotation.virulence), association: 'candidate', association_level: 'E4' };
      const after = m.geneAnnotation(geneRaw(withBlock, gene.locus_tag), withBlock);
      for (const key of ['role', 'roleWord', 'level', 'levelName', 'classId', 'reactionClass', 'ec', 'summary']) assert.deepStrictEqual(after.gene[key], view.gene[key], `${gene.locus_tag}: ${key}`);
      assert.deepStrictEqual(geneColour.geneRole(geneRaw(withBlock, gene.locus_tag), withBlock), geneColour.geneRole(gene, real), `${gene.locus_tag}: the role shown`);
      assert.strictEqual(m.geneVirulence(after.gene).state, 'block');
      roles.add(view.gene.role);
    }
    assert.ok(roles.size >= 3, `genes of ${roles.size} roles`);
    // the strings the module writes, and the strings of the real blocks, hold none of the phrasings T685 forbids
    const generated = stringsOf(Object.fromEntries(Object.entries(m).filter(([, value]) => typeof value !== 'function')));
    generated.push(...stringsOf(VIRULENCE_FIXTURE.samples['SSB000003.1'].bgcs));
    generated.push(...generated.map((text) => text.toLowerCase()));
    assert.ok(generated.length > 100);
    for (const text of generated) for (const phrase of FORBIDDEN_PHRASES) assert.ok(!text.toLowerCase().includes(phrase), `"${phrase}" in "${text.slice(0, 60)}"`);
    for (const key of ['cargo', 'starshipCargo']) {
      const view = m.bgcAnnotation(virBgc('SSB000003.1', SSB_ID)).summary;
      assert.ok(!JSON.stringify(view[key] ?? {}).toLowerCase().includes('effector'), 'a Starship position never mentions an effector');
    }
  }],
];

// ---------------------------------------------------------------------------------------------------------------------
// The resistance track (T695; the T694 contract, `docs/bgc_annotate.md` §6.2 P6 and §33.10, data dictionary §8.B4, §8.E23-E25, §8.O)
// ---------------------------------------------------------------------------------------------------------------------
// The records: `resistance.records.json` holds REAL served datasets of T694's live runs on Aspergillus fumigatus Af293 (the self_resistance annotator run for real; BGC_040 has two candidates and three
// co-locations, BGC_002 is assessed with none and co-locations, BGC_006 with none at all; `af293_no_interpro` is the same BGC with the curated panel NOT READ) and three DERIVED cases that no live run has,
// each written into one field of a real record by the producer's own code (`reconcile.reconcile` over rows from the unit tests' helpers): a candidate whose protein belongs to the CYP51/ERG11 family of the
// panel (`DERIVED_matched_and_amr`), a gene with a bacterial AMR profile (the same sample) and a Gene Prediction single sequence whose test is not assessable (`SSB000003.1_derived_not_assessable`, T686's real
// Starship record). The wording table, the standing clarification and the two tooltip states are the card's, parsed from it.

const RES_FIXTURE = JSON.parse(fs.readFileSync(path.join(here, 'resistance.records.json'), 'utf-8'));
const resBgc = (sample, id) => clone(RES_FIXTURE.samples[sample].bgcs.find((b) => b.consolidated_id === id));
const resMetadata = (sample) => clone(RES_FIXTURE.samples[sample].metadata);
const resRows = (sample, bgcId) => clone(RES_FIXTURE.samples[sample].evidence_responses[bgcId]);
const R_REAL = 'af293_with_interpro';
const R_NOT_READ = 'af293_no_interpro';
const R_DERIVED = 'DERIVED_matched_and_amr';
const R_STEP0 = 'SSB000003.1_derived_not_assessable';
const R_CANDIDATES = 'BGC_040_NC_007199.1';
const R_NONE = 'BGC_006_NC_007194.1';
const R_COLOCATED = 'BGC_002_NC_007194.1';
const R_CAND_A = 'AFUA_6G03470';
const R_CAND_B = 'AFUA_6G03570';
const R_COLOC = 'AFUA_6G03540';
const R_AMR = 'AFUA_6G03375';
const R_FORBIDDEN = ['resistant to', 'antifungal resistance', 'confers resistance', 'mechanism of action', 'resistance gene'];
const resCard = () => {
  const text = fs.readFileSync(path.join(here, 'fixtures', 'snapshots', 'resistance_wording.md'), 'utf-8');
  const at = text.indexOf("| Thing | The page's words |");
  assert.ok(at >= 0, 'the snapshot has the wording table');
  const end = text.indexOf('\n\n', at);
  const table = Object.fromEntries([...text.slice(at, end < 0 ? undefined : end).matchAll(/^\s*\| `(\w+)`(?: present)? \| (.+) \|$/gm)].map((x) => [x[1], x[2]]));
  const clarification = /\*"(Self-resistance candidates concern[^"]+)"\*/.exec(text);
  const notAssessable = /\*\*"(Not assessable — single-sequence input)"\*\*/.exec(text);
  const noCandidate = /\*\*"(No resistance candidate)"\*\*/.exec(text);
  assert.ok(clarification && notAssessable && noCandidate, 'the snapshot holds the clarification and the two states in quotes');
  return { table, clarification: clarification[1].replace(/\s+/g, ' '), notAssessable: notAssessable[1], noCandidate: noCandidate[1] };
};
const resSummary = (m, bgc) => {
  const view = m.bgcAnnotation(bgc);
  assert.strictEqual(view.state, 'annotated');
  return view.summary;
};
const resGene = (m, bgc, tag) => {
  const view = m.geneAnnotation(bgc.genes.find((g) => g.locus_tag === tag), bgc);
  assert.strictEqual(view.state, 'annotated', tag);
  return view.gene;
};
const resOf = (m, bgc, tag) => m.geneSelfResistance(resGene(m, bgc, tag));
/** A copy of the BGC whose summary's resistance block is edited (a DERIVED case, said so where used). */
const resPatched = (bgc, patch) => {
  const copy = clone(bgc);
  copy.annotation.resistance_candidates = patch === null ? null : { ...copy.annotation.resistance_candidates, ...patch };
  return copy;
};

const RESISTANCE = [
  ['the wording table, the clarification and the two tooltip states are the card T695\'s (items 1 to 3), parsed from it', (m) => {
    const card = resCard();
    assert.deepStrictEqual(Object.keys(card.table), ['self_resistance_candidate', 'bgc_colocation', 'bacterial_amr_model_hit', 'target_family']);
    assert.strictEqual(m.RESISTANCE_ROW_WORDS.self_resistance_candidate, card.table.self_resistance_candidate);
    assert.strictEqual(m.RESISTANCE_ROW_WORDS.bgc_colocation, card.table.bgc_colocation);
    assert.strictEqual(m.amrProfileWords('<name>'), card.table.bacterial_amr_model_hit.replace('`<name>`', '<name>'));
    assert.strictEqual(m.targetFamilyWords('<compound>', '<species>'), card.table.target_family.replace('`<compound>`', '<compound>').replace('`<species>`', '<species>'));
    assert.strictEqual(m.RESISTANCE_CLARIFICATION, card.clarification, 'a tested string, not a free-text comment');
    assert.strictEqual(m.notAssessableWords('single_sequence_input'), card.notAssessable);
    assert.strictEqual(m.RESISTANCE_NO_CANDIDATE_WORDS, card.noCandidate);
    assert.strictEqual(m.RESISTANCE_HEADING, 'Resistance candidates');
    // a reason code this build does not know is printed as recorded, its underscores read as spaces; none gives the bare state
    assert.strictEqual(m.notAssessableWords('host_assembly_missing'), 'Not assessable — host assembly missing');
    assert.strictEqual(m.notAssessableWords(null), 'Not assessable');
    // the standing clarification is a sentence about the cluster's own product: it names no clinical phenomenon as a finding
    assert.ok(/not antifungal-susceptibility predictions and say nothing about clinical resistance\.$/.test(m.RESISTANCE_CLARIFICATION));
  }],
  ['a real cluster with two candidates reads as the producer recorded it: marker, copy counts, distance, level; the panel found no family, so no target is shown', (m) => {
    const bgc = resBgc(R_REAL, R_CANDIDATES);
    const view = resSummary(m, bgc).resistanceBlock;
    assert.strictEqual(view.state, 'assessed');
    assert.deepStrictEqual(view.candidates.map((c) => c.locusTag), [R_CAND_A, R_CAND_B]);
    assert.strictEqual(view.colocated, 3);
    const a = view.candidates[0];
    assert.strictEqual(a.buscoModel, '276743at147545');
    assert.strictEqual(a.buscoDataset, 'eurotiomycetes_odb12.2');
    assert.strictEqual(a.level, 'E3');
    assert.strictEqual(a.levelWords, 'E3: Family from sequence models or orthology');
    assert.deepStrictEqual([a.copiesTotal, a.copiesInBgc, a.copiesOutside], [10, 3, 7]);
    assert.strictEqual(a.copiesWords, '10 copies in the assembly: 3 in this cluster, 7 outside every BGC');
    assert.strictEqual(a.outsideLocusTags.length, 7);
    assert.strictEqual(a.distanceWords, '25,172 bp from the nearer boundary (start); 9 genes between');
    assert.strictEqual(a.coreWords, null, 'the record does not say whether the gene is in the core extent: nothing is said');
    assert.strictEqual(a.panelStatus, 'no_match');
    assert.strictEqual(a.target, null, 'no family: nothing is inferred from the BUSCO marker');
    assert.strictEqual(a.statement, 'Duplicated conserved gene in this cluster (self-resistance candidate)');
    assert.strictEqual(view.candidates[1].distanceWords, '5,600 bp from the nearer boundary (end); 2 genes between');
    assert.deepStrictEqual(view.titleLines, [m.RESISTANCE_CLARIFICATION], 'the heading\'s tooltip is the clarification, and nothing about an empty result');
  }],
  ['a candidate gene outside the core extent reads as such and stays a candidate at E3; the gene block carries the position too (T718 item 3, DERIVED from the real candidate: no real tree records a core)', (m) => {
    const rawGene = (bgc, tag) => bgc.genes.find((g) => g.locus_tag === tag);
    for (const [core, words] of [[true, 'Inside the core extent'], [false, 'Outside the core extent'], [null, null]]) {
      const bgc = clone(resBgc(R_REAL, R_CANDIDATES));
      bgc.annotation.resistance_candidates.candidates[0].in_core_extent = core;
      rawGene(bgc, R_CAND_A).annotation.self_resistance.in_core_extent = core;
      const cluster = resSummary(m, bgc).resistanceBlock.candidates[0];
      assert.deepStrictEqual([cluster.inCoreExtent, cluster.coreWords, cluster.level], [core, words, 'E3'], 'the cluster candidate: the position as recorded, the level unchanged');
      const gene = resOf(m, bgc, R_CAND_A);
      assert.strictEqual(gene.coreWords, words, 'the drawer reads the same words');
      assert.strictEqual(gene.candidate, true, 'a gene outside the core is a candidate, never a weaker one');
    }
    // with no cluster candidate the gene block alone gives the words, and a block that records none (a report written before T718) says nothing
    const alone = resPatched(resBgc(R_REAL, R_CANDIDATES), null);
    rawGene(alone, R_CAND_A).annotation.self_resistance.in_core_extent = false;
    assert.strictEqual(resOf(m, alone, R_CAND_A).coreWords, 'Outside the core extent');
    delete rawGene(alone, R_CAND_A).annotation.self_resistance.in_core_extent;
    assert.strictEqual(resOf(m, alone, R_CAND_A).coreWords, null);
  }],
  ['a cluster assessed with no candidate has no candidate to draw: its tooltip says so, and a cluster with none and no co-location reads the same', (m) => {
    for (const [id, colocated] of [[R_COLOCATED, 15], [R_NONE, 0]]) {
      const view = resSummary(m, resBgc(R_REAL, id)).resistanceBlock;
      assert.strictEqual(view.state, 'assessed', id);
      assert.deepStrictEqual(view.candidates, [], id);
      assert.strictEqual(view.colocated, colocated, id);
      assert.deepStrictEqual(view.titleLines, ['No resistance candidate', m.RESISTANCE_CLARIFICATION], id);
    }
  }],
  ['a candidate gene is a statement in the cell and the column; a co-located single-copy gene is the drawer\'s alone; a gene with no block is not recorded', (m) => {
    const bgc = resBgc(R_REAL, R_CANDIDATES);
    const candidate = resOf(m, bgc, R_CAND_A);
    assert.strictEqual(candidate.state, 'block');
    assert.strictEqual(candidate.inCell, true);
    assert.strictEqual(candidate.inDrawer, true);
    assert.deepStrictEqual(candidate.statements, [{ key: 'self_resistance_candidate', words: 'Duplicated conserved gene in this cluster (self-resistance candidate)' }]);
    assert.strictEqual(candidate.copiesWords, '10 copies in the assembly, 7 outside every BGC');
    assert.strictEqual(candidate.clusterCandidate.locusTag, R_CAND_A, 'the cluster\'s record of this gene');
    const colocated = resOf(m, bgc, R_COLOC);
    assert.strictEqual(colocated.inCell, false, 'a co-location is recorded and never a candidate');
    assert.strictEqual(colocated.inDrawer, true);
    assert.deepStrictEqual(colocated.statements, [{ key: 'bgc_colocation', words: 'Conserved single-copy gene in this cluster' }]);
    assert.strictEqual(colocated.clusterCandidate, null);
    assert.deepStrictEqual(resOf(m, bgc, R_AMR), { state: 'not_recorded', inCell: false, inDrawer: false });
    // the column: some gene is a candidate; a cluster of co-locations alone, and one with no block, have no column
    assert.deepStrictEqual(m.geneColumns(bgc).resistanceColumn, { shown: true });
    assert.deepStrictEqual(m.geneColumns(resBgc(R_REAL, R_COLOCATED)).resistanceColumn, { shown: false, why: 'no_value' });
    assert.deepStrictEqual(m.geneColumns(resBgc(R_REAL, R_NONE)).resistanceColumn, { shown: false, why: 'no_value' });
  }],
  ['a candidate the curated panel could not read is a candidate all the same, and says nothing about a family', (m) => {
    const bgc = resBgc(R_NOT_READ, R_CANDIDATES);
    const view = resSummary(m, bgc).resistanceBlock;
    assert.deepStrictEqual(view.candidates.map((c) => [c.panelStatus, c.target]), [['not_read', null], ['not_read', null]]);
    const gene = resOf(m, bgc, R_CAND_A);
    assert.deepStrictEqual(gene.statements.map((s) => s.key), ['self_resistance_candidate'], 'not read is not a finding of no match, and is not a statement of the cell');
    assert.strictEqual(gene.targetFamily, null);
  }],
  ['a matched family (derived: the panel\'s own match written into the real candidate) is a configuration documented elsewhere: the compound, the species, the kind of evidence in the record\'s words, the reference as a link', (m) => {
    const bgc = resBgc(R_DERIVED, R_CANDIDATES);
    const view = resSummary(m, bgc).resistanceBlock;
    assert.strictEqual(view.state, 'assessed');
    const matched = view.candidates[0];
    assert.strictEqual(matched.panelStatus, 'matched');
    assert.ok(matched.target);
    assert.strictEqual(matched.target.families.length, 1);
    const family = matched.target.families[0];
    assert.strictEqual(family.family, 'CYP51/ERG11');
    assert.strictEqual(family.enzyme, 'sterol 14alpha-demethylase');
    assert.deepStrictEqual(family.ec, ['1.14.14.154']);
    assert.deepStrictEqual(family.cases.map((c) => c.words), [
      'Configuration documented for restricticin in Aspergillus nomiae',
      'Configuration documented for lanomycin in Pyrenophora dematioidea',
      'Configuration documented for restricticin in Aspergillus sclerotiorum',
    ]);
    assert.deepStrictEqual(family.cases.map((c) => c.evidenceWords), ['resistance shown experimentally', 'resistance shown experimentally', "inferred from the cluster's content, not tested"]);
    assert.strictEqual(family.cases[0].species.startsWith('Aspergillus nomiae NRRL (strain'), true, 'the record\'s species keeps its strain; the words give the genus and species');
    assert.deepStrictEqual(family.cases[0].references, [{ doi: '10.1021/jacs.1c01516', pmid: '33857369', label: 'Liu 2021', doiUrl: 'https://doi.org/10.1021/jacs.1c01516', pubmedUrl: 'https://pubmed.ncbi.nlm.nih.gov/33857369/' }]);
    // the record\'s own sentence and the panel\'s claim are a tooltip, and the sentence names the species the way the words do
    assert.match(family.documentedWords, /^A configuration documented elsewhere: a copy of CYP51\/ERG11 in the cluster of restricticin \(Aspergillus nomiae; resistance shown experimentally\)/);
    assert.match(family.documentedWords, /It does not say that the product of this cluster acts on CYP51\/ERG11\.$/);
    assert.match(matched.target.claim, /R3, the target of this cluster's product, is not computable/);
    // the other candidate, which the panel did not match, shows no target
    assert.strictEqual(view.candidates[1].target, null);
    // the gene: the candidate statement and, beside it, one configuration line for each documented case
    const gene = resOf(m, bgc, R_CAND_A);
    assert.deepStrictEqual(gene.statements.map((s) => s.key), ['self_resistance_candidate', 'target_family', 'target_family', 'target_family']);
    assert.strictEqual(gene.targetFamily, 'CYP51/ERG11');
    assert.strictEqual(gene.statements[1].words, 'Configuration documented for restricticin in Aspergillus nomiae');
    assert.strictEqual(m.speciesBinomial('Aspergillus nomiae NRRL (strain ATCC 15546 / NRRL 13137 / CBS 260.88 / M93)'), 'Aspergillus nomiae');
    assert.strictEqual(m.speciesBinomial('Aspergillus sclerotiorum'), 'Aspergillus sclerotiorum');
  }],
  ['a protein that is in no family of the panel shows no target, whatever the record carries beside the status (a malformed record is not trusted)', (m) => {
    const bgc = resBgc(R_DERIVED, R_CANDIDATES);
    const forged = clone(bgc);
    forged.annotation.resistance_candidates.candidates[0].target_panel_status = 'no_match';
    assert.strictEqual(resSummary(m, forged).resistanceBlock.candidates[0].target, null);
    forged.annotation.resistance_candidates.candidates[0].target_panel_status = 'a_new_status';
    const unknown = resSummary(m, forged).resistanceBlock.candidates[0];
    assert.strictEqual(unknown.panelStatus, null, 'a status this build does not know is not a match');
    assert.strictEqual(unknown.target, null);
    // a family with no case to word is no target
    const hollow = clone(bgc);
    hollow.annotation.resistance_candidates.candidates[0].predicted_target.families = [{ family: 'X' }];
    const hollowFamily = resSummary(m, hollow).resistanceBlock.candidates[0].target;
    assert.deepStrictEqual(hollowFamily.families[0].cases, [], 'no case, no configuration line: nothing is invented');
    const none = clone(bgc);
    none.annotation.resistance_candidates.candidates[0].predicted_target.families = [];
    assert.strictEqual(resSummary(m, none).resistanceBlock.candidates[0].target, null);
    // the kind of evidence is the record's words: a case that records none is given none (derived: the field removed from a real case)
    const bare = clone(bgc);
    delete bare.annotation.resistance_candidates.candidates[0].predicted_target.families[0].documented_cases[0].evidence_words;
    assert.strictEqual(resSummary(m, bare).resistanceBlock.candidates[0].target.families[0].cases[0].evidenceWords, '');
    // a protein in two families of the panel (derived: the first family copied under another name and compound): the gene's cell lists the configurations of the family its block names, the cluster's record lists both
    const two = clone(bgc);
    const second = clone(two.annotation.resistance_candidates.candidates[0].predicted_target.families[0]);
    second.family = 'Other family';
    second.documented_cases = [{ ...second.documented_cases[0], compound: 'another compound' }];
    two.annotation.resistance_candidates.candidates[0].predicted_target.families.push(second);
    const twoView = resSummary(m, two).resistanceBlock.candidates[0].target.families.map((f) => f.family);
    assert.deepStrictEqual(twoView, ['CYP51/ERG11', 'Other family']);
    assert.deepStrictEqual(resOf(m, two, R_CAND_A).statements.map((s) => s.words).filter((w) => w.includes('another compound')), [], 'the gene names the first family, not the second');
    assert.strictEqual(resOf(m, two, R_CAND_A).statements.filter((s) => s.key === 'target_family').length, 3);
    // a gene whose block names a family but whose panel status is not `matched` states no configuration (the producer refuses such a block; the reader does not trust it)
    const unmatched = clone(bgc);
    unmatched.genes.find((g) => g.locus_tag === R_CAND_A).annotation.self_resistance.target_panel_status = 'no_match';
    assert.deepStrictEqual(resOf(m, unmatched, R_CAND_A).statements.map((s) => s.key), ['self_resistance_candidate']);
  }],
  ['a bacterial AMR profile (derived: the producer\'s block for a Resfams row) is a resemblance in the card\'s words, never a "resistance gene"', (m) => {
    const bgc = resBgc(R_DERIVED, R_CANDIDATES);
    const gene = resOf(m, bgc, R_AMR);
    assert.strictEqual(gene.state, 'block');
    assert.strictEqual(gene.inCell, true);
    assert.strictEqual(gene.inDrawer, true);
    assert.deepStrictEqual(gene.statements, [{ key: 'bacterial_amr_model_hit', words: 'Matches bacterial AMR profile ABC_efflux (Resfams; bacterial model set)' }]);
    assert.strictEqual(gene.amrProfile, 'ABC_efflux');
    assert.strictEqual(gene.candidate, null, 'a gene with an AMR profile and no R2 row is no candidate');
    assert.ok(!JSON.stringify(gene.statements).toLowerCase().includes('resistance gene'));
    assert.deepStrictEqual(m.geneColumns(bgc).resistanceColumn, { shown: true });
    // a cluster with an AMR gene alone still has the column (the drawer lists it), and no candidate section
    const alone = resPatched(resBgc(R_DERIVED, R_CANDIDATES), { candidates: [], candidate_count: 0 });
    for (const gene of alone.genes) if (gene.annotation.self_resistance?.candidate === true) gene.annotation.self_resistance = null;
    assert.strictEqual(m.geneColumns(alone).resistanceColumn.shown, true);
    assert.deepStrictEqual(resSummary(m, alone).resistanceBlock.candidates, []);
  }],
  ['a test that is not assessable (derived: the producer\'s blocks for a Gene Prediction single sequence) is undefined, not negative: no candidate, no column, a tooltip', (m) => {
    const bgc = resBgc(R_STEP0, 'BGC_001_SSB000003.1');
    const view = resSummary(m, bgc).resistanceBlock;
    assert.strictEqual(view.state, 'not_assessable');
    assert.strictEqual(view.code, 'single_sequence_input');
    assert.strictEqual(view.words, 'Not assessable — single-sequence input');
    assert.match(view.reason, /^the input is a single Gene Prediction sequence, so the second allele of a conserved gene is not in it/);
    assert.deepStrictEqual(view.titleLines, [view.words, view.reason, m.RESISTANCE_CLARIFICATION]);
    assert.ok(!('candidates' in view), 'undefined has no candidate list: a view that listed none would read as a negative');
    for (const gene of bgc.genes) {
      const g = resOf(m, bgc, gene.locus_tag);
      assert.strictEqual(g.state, 'block');
      assert.strictEqual(g.inCell, false);
      assert.strictEqual(g.inDrawer, false, 'the run\'s state is not a finding about a gene');
      assert.strictEqual(g.notAssessable, 'Not assessable — single-sequence input');
      assert.deepStrictEqual(g.statements, []);
    }
    assert.deepStrictEqual(m.geneColumns(bgc).resistanceColumn, { shown: false, why: 'no_value' });
    // a not-assessable block that records candidates is not trusted either: the producer's validation refuses it, and the reader draws none
    assert.strictEqual(m.bgcAnnotation(resPatched(bgc, { candidates: [] })).summary.resistanceBlock.state, 'not_assessable');
  }],
  ['a summary written before T694 records no block: nothing is drawn, nothing is inferred', (m) => {
    const before = bgcOf('BGC_005_NC_007199.1');
    assert.deepStrictEqual(resSummary(m, before).resistanceBlock, { state: 'not_recorded' });
    for (const gene of before.genes) {
      const view = m.geneAnnotation(gene, before);
      if (view.state === 'annotated') assert.deepStrictEqual(m.geneSelfResistance(view.gene), { state: 'not_recorded', inCell: false, inDrawer: false }, gene.locus_tag);
    }
    assert.deepStrictEqual(m.geneColumns(before).resistanceColumn, { shown: false, why: 'no_value' });
    assert.deepStrictEqual(m.resistanceRun(FIXTURE.metadata), { state: 'not_in_dataset' });
    assert.deepStrictEqual(m.resistanceRun(undefined), { state: 'not_in_dataset' });
    assert.deepStrictEqual(m.resistanceRun({ reconciliation: { virulence: {} } }), { state: 'not_in_dataset' });
    // a block the annotator never wrote (null: it did not run or failed) is "not recorded", never "no candidate"
    assert.deepStrictEqual(resSummary(m, resPatched(resBgc(R_REAL, R_CANDIDATES), null)).resistanceBlock, { state: 'not_recorded' });
    assert.deepStrictEqual(resSummary(m, resPatched(resBgc(R_REAL, R_CANDIDATES), { status: 'a_new_state' })).resistanceBlock, { state: 'not_recorded' }, 'a state this build does not know is not read as assessed');
  }],
  ['the run\'s value on the step page: the candidate count, 0 only for a run that was assessed, "not assessable" for an undefined test, nothing for an annotator that did not finish', (m) => {
    const real = m.resistanceRun(resMetadata(R_REAL));
    assert.strictEqual(real.state, 'recorded');
    assert.strictEqual(real.status, 'assessed');
    assert.strictEqual(real.valueWords, '17 candidate genes in 14 clusters');
    assert.deepStrictEqual([real.candidateGenes, real.clusters], [17, 14]);
    assert.deepStrictEqual(real.titleLines, ['No resistance candidate: 39 of 53 clusters', m.RESISTANCE_CLARIFICATION]);
    // the real record of the run in which InterProScan's rows were not available: the panel was not read for its 17 candidates, which is not a finding of no match
    const notRead = m.resistanceRun(resMetadata(R_NOT_READ));
    assert.deepStrictEqual(notRead.titleLines, [
      'No resistance candidate: 39 of 53 clusters',
      "Curated target panel not read for 17 candidates: InterProScan's rows were not available, which is not a finding of no match",
      m.RESISTANCE_CLARIFICATION,
    ]);
    assert.strictEqual(notRead.valueWords, '17 candidate genes in 14 clusters', 'the value is the same: the candidates do not depend on the panel');
    const empty = resMetadata(R_REAL);
    Object.assign(empty.reconciliation.resistance, { candidate_genes: 0, bgcs_with_candidates: 0 });
    const zero = m.resistanceRun(empty);
    assert.strictEqual(zero.valueWords, '0', 'assessed, none');
    assert.deepStrictEqual(zero.titleLines, ['No resistance candidate', m.RESISTANCE_CLARIFICATION]);
    const one = resMetadata(R_REAL);
    Object.assign(one.reconciliation.resistance, { candidate_genes: 1, bgcs_with_candidates: 1 });
    assert.strictEqual(m.resistanceRun(one).valueWords, '1 candidate gene in 1 cluster');
    const undefinedRun = m.resistanceRun(resMetadata(R_STEP0));
    assert.strictEqual(undefinedRun.status, 'not_assessable');
    assert.strictEqual(undefinedRun.valueWords, 'not assessable', 'never 0');
    assert.deepStrictEqual(undefinedRun.titleLines.length, 3);
    assert.strictEqual(undefinedRun.titleLines[0], 'Not assessable — single-sequence input');
    assert.strictEqual(undefinedRun.titleLines[2], m.RESISTANCE_CLARIFICATION);
    for (const status of ['not_recorded', undefined, 'failed']) {
      const meta = resMetadata(R_REAL);
      meta.reconciliation.resistance.status = status;
      const view = m.resistanceRun(meta);
      assert.strictEqual(view.state, 'recorded');
      assert.strictEqual(view.status, 'not_recorded');
      assert.strictEqual(view.valueWords, null, `status ${status}: the annotator's failure is the annotator line's, the value is not drawn`);
    }
  }],
  ['the rows behind a statement are the producer\'s rows: the marker\'s OrthoDB description stays a description of its group, and the AMR row is served beside it', (m) => {
    const real = m.geneEvidenceFromResponse(resRows(R_REAL, R_CANDIDATES), R_CANDIDATES);
    const block = resOf(m, resBgc(R_REAL, R_CANDIDATES), R_CAND_A);
    const shown = m.geneEvidenceOf(real, R_CAND_A, block.evidenceIds);
    assert.strictEqual(shown.state, 'rows');
    assert.strictEqual(shown.notFound.length, 0);
    assert.strictEqual(shown.shown.length, 1);
    const row = shown.shown[0];
    assert.strictEqual(row.featureType, 'self_resistance_candidate');
    assert.match(row.label, /^BUSCO marker 276743at147545 \(OrthoDB group: /, 'the group description is labelled as the group\'s, never as the gene\'s function');
    // no view of the cluster or of the gene carries that description
    const description = row.qualifiers.find((q) => q.key === 'orthodb_group_description').value;
    assert.ok(description.length > 3);
    assert.ok(!JSON.stringify([resSummary(m, resBgc(R_REAL, R_CANDIDATES)).resistanceBlock, block]).includes(description));
    const derived = m.geneEvidenceFromResponse(resRows(R_DERIVED, R_CANDIDATES), R_CANDIDATES);
    const amr = m.geneEvidenceOf(derived, R_AMR, resOf(m, resBgc(R_DERIVED, R_CANDIDATES), R_AMR).evidenceIds);
    assert.strictEqual(amr.state, 'rows');
    assert.deepStrictEqual(amr.shown.map((r) => r.featureType), ['bacterial_amr_model_hit']);
    assert.strictEqual(amr.shown[0].levelHint, 'E5', 'a resemblance to a bacterial profile informs no level');
  }],
  ['the lineage the marker set was chosen on is read from the record, never typed: a candidate names its dataset and nothing else', (m) => {
    const view = resSummary(m, resBgc(R_REAL, R_CANDIDATES)).resistanceBlock;
    assert.deepStrictEqual([...new Set(view.candidates.map((c) => c.buscoDataset))], ['eurotiomycetes_odb12.2']);
    const nameless = resPatched(resBgc(R_REAL, R_CANDIDATES), null);
    nameless.annotation.resistance_candidates = clone(resBgc(R_REAL, R_CANDIDATES).annotation.resistance_candidates);
    nameless.annotation.resistance_candidates.candidates[0].busco_dataset = null;
    assert.strictEqual(resSummary(m, nameless).resistanceBlock.candidates[0].buscoDataset, null);
    // a candidate whose record gives no distance says none, and none of its extent: nothing is made up
    const unplaced = clone(resBgc(R_REAL, R_CANDIDATES));
    Object.assign(unplaced.annotation.resistance_candidates.candidates[0], { nearest_boundary_distance: null, boundary_side: null, genes_from_boundary: null, in_core_extent: null });
    const shown = resSummary(m, unplaced).resistanceBlock.candidates[0];
    assert.deepStrictEqual([shown.distanceWords, shown.coreWords], [null, null]);
    Object.assign(unplaced.annotation.resistance_candidates.candidates[0], { nearest_boundary_distance: 0, in_core_extent: false });
    const touching = resSummary(m, unplaced).resistanceBlock.candidates[0];
    assert.deepStrictEqual([touching.distanceWords, touching.coreWords], ['0 bp from the nearer boundary', 'Outside the core extent'], 'a distance of 0 is a distance, not a missing one');
    // a candidate that lacks its marker or its counts is not drawn: nothing is made up
    const broken = clone(resBgc(R_REAL, R_CANDIDATES));
    delete broken.annotation.resistance_candidates.candidates[0].busco_model;
    delete broken.annotation.resistance_candidates.candidates[1].copies_total;
    assert.deepStrictEqual(resSummary(m, broken).resistanceBlock.candidates, []);
  }],
  ['no string this section writes contains a forbidden phrase (card item 4): the helper\'s words, every view over every record, and the records themselves', (m) => {
    const lower = (value) => value.toLowerCase();
    const constants = Object.entries(m).filter(([name, value]) => /^(?:RESISTANCE_|EFFECTOR_)/.test(name) && (typeof value === 'string' || (value && typeof value === 'object'))).flatMap(([, value]) => stringsOf(value));
    const words = [m.amrProfileWords('P'), m.targetFamilyWords('C', 'S'), m.notAssessableWords('single_sequence_input'), m.notAssessableWords('x_y')];
    const views = [];
    for (const [sample, entry] of Object.entries(RES_FIXTURE.samples)) {
      views.push(m.resistanceRun(clone(entry.metadata)));
      for (const bgc of entry.bgcs) {
        views.push(resSummary(m, clone(bgc)).resistanceBlock);
        for (const gene of bgc.genes) {
          const view = m.geneAnnotation(clone(gene), clone(bgc));
          if (view.state === 'annotated') views.push(m.geneSelfResistance(view.gene));
        }
      }
      assert.ok(sample.length > 0);
    }
    const generated = [...constants, ...words, ...views.flatMap((view) => stringsOf(view))];
    assert.ok(generated.length > 300, `${generated.length} strings are scanned`);
    for (const text of generated) for (const phrase of R_FORBIDDEN) assert.ok(!lower(text).includes(phrase), `"${phrase}" in "${text.slice(0, 80)}"`);
    // the records the views are made of are the producer's, and say none of it either (T694 scans the same list over every scenario it builds)
    for (const text of stringsOf(RES_FIXTURE.samples)) for (const phrase of R_FORBIDDEN) assert.ok(!lower(text).includes(phrase), `"${phrase}" in the record "${text.slice(0, 80)}"`);
  }],
];

// T220 (board decision 84): where a gene's locus tag may not be on screen (the track's accessible name and popover) a gene with a name of its
// own is named by it first and the locus tag follows; a gene without a name, or whose name is its locus tag, is named by the locus tag alone.
const GENE_IDENTITY = [
  ['a named gene keeps its name first and gains its locus tag after it, over the real genes of the product fixture', (m) => {
    const named = PRODUCT_FIXTURE.genes.map((r) => r.gene).filter((g) => typeof g.gene_name === 'string' && g.gene_name !== '' && g.gene_name !== g.locus_tag);
    assert.ok(named.length >= 2, 'the fixture holds named genes');
    for (const gene of named) {
      assert.deepStrictEqual(m.geneIdentity(gene), { name: gene.gene_name, locusTagBeside: gene.locus_tag, nameWithLocusTag: `${gene.gene_name}, ${gene.locus_tag}` }, gene.locus_tag);
    }
    assert.deepStrictEqual(m.geneIdentity({ locus_tag: 'AFUA_6G12050', gene_name: 'nrps11' }), { name: 'nrps11', locusTagBeside: 'AFUA_6G12050', nameWithLocusTag: 'nrps11, AFUA_6G12050' });
  }],
  ['an unnamed gene is named by its locus tag alone, and nothing is beside it', (m) => {
    const alone = { name: 'AFUA_1G00010', locusTagBeside: null, nameWithLocusTag: 'AFUA_1G00010' };
    for (const gene_name of [undefined, null, '', '   ', 'AFUA_1G00010']) assert.deepStrictEqual(m.geneIdentity({ locus_tag: 'AFUA_1G00010', gene_name }), alone, JSON.stringify(gene_name));
    assert.deepStrictEqual(m.geneIdentity({ locus_tag: 'AFUA_1G00010' }), alone);
    for (const gene of PRODUCT_FIXTURE.genes.map((r) => r.gene).filter((g) => !g.gene_name)) assert.strictEqual(m.geneIdentity(gene).locusTagBeside, null, gene.locus_tag);
  }],
];

// T782 (the user's decision of 2026-11-11, D1-D5; rule BA-42): a gene that is the same protein as a characterized gene of the same species takes the symbol Swiss-Prot Fungi or FunBGCs records. The
// reader gives the gene's name (the input's, else that symbol) with its source, and the sources behind it. The records are the GeneAnnotation that reconciliation wrote for the real cut-down cases of
// tests/test_characterized_gene.py (rows of the kept 368-Starship batch: SSB002279.1's afumA, BAS1, an HrmA cluster protein, pgaB with every hit of another family, a Starship MYB named by rung N0).
const CHARACTERIZED_FIXTURE = JSON.parse(fs.readFileSync(path.join(here, 'characterizedGene.records.json'), 'utf-8'));
const characterized = (name) => clone(CHARACTERIZED_FIXTURE.genes[name]);
const CHARACTERIZED = [
  ['the sources, their words and the rung are the producer\'s', (m) => {
    const sources = modelsText.match(/CharacterizedSource = Literal\[([^\]]*)\]/);
    assert.ok(sources, 'models.py defines CharacterizedSource');
    assert.deepStrictEqual([...sources[1].matchAll(/"(\w+)"/g)].map((x) => x[1]), Object.keys(m.CHARACTERIZED_SOURCE_WORDS));
    assert.deepStrictEqual(Object.values(m.CHARACTERIZED_SOURCE_WORDS), ['Swiss-Prot Fungi', 'FunBGCs']);
    assert.ok(modelsText.includes(`SOURCE_WORDS = {"swissprot_fungi": "${m.CHARACTERIZED_SOURCE_WORDS.swissprot_fungi}", "funbgcs": "${m.CHARACTERIZED_SOURCE_WORDS.funbgcs}"}`), 'models.py words the sources as the web does');
    assert.strictEqual(m.PRODUCT_RUNG_CHARACTERIZED, 'N0b_characterized_gene');
    assert.ok(policiesText.includes(`{id: ${m.PRODUCT_RUNG_CHARACTERIZED}, label: ${m.PRODUCT_RUNG_LABELS[m.PRODUCT_RUNG_CHARACTERIZED]}}`), 'policy P18 lists the rung with the web\'s label');
  }],
  ['a gene that took a symbol is named by it, with the entry it came from, and the locus tag beside it', (m) => {
    const gene = characterized('afumA');
    assert.deepStrictEqual(m.geneSymbol(gene), { name: 'afumA', kind: 'swissprot_fungi', transferred: true, sourceWords: 'Swiss-Prot Fungi B0Y565' });
    assert.deepStrictEqual(m.geneIdentity(gene), { name: 'afumA', locusTagBeside: gene.locus_tag, nameWithLocusTag: `afumA, ${gene.locus_tag}` });
    const product = m.geneProduct(gene);
    assert.strictEqual(product.state, 'recorded');
    assert.strictEqual(product.name, 'Squalene hopane cyclase afumA');
    assert.strictEqual(product.predicted?.rung, 'N0b_characterized_gene');
    assert.strictEqual(product.predicted?.rungWords, 'name of a characterized gene of the same species');
  }],
  ['the input\'s own gene name is shown as it is, and FunSuite\'s symbol is not put in its place', (m) => {
    const gene = characterized('afumA_with_input_gene_name');
    assert.deepStrictEqual(m.geneSymbol(gene), { name: 'hopA', kind: 'input_annotation', transferred: false, sourceWords: null });
    assert.strictEqual(m.geneIdentity(gene).name, 'hopA');
    // the symbol is still recorded beside it, for the references table
    assert.strictEqual(m.geneCharacterizedReferences(gene).filter((r) => r.givesSymbol).length, 1);
    // a "name" that is the locus tag is no name: the symbol is not written as the gene's name there either (the exports write it only where the input gave none)
    const same = characterized('afumA');
    same.gene_name = same.locus_tag;
    assert.strictEqual(m.geneSymbol(same), null);
    assert.strictEqual(m.geneIdentity(same).locusTagBeside, null);
  }],
  ['a gene with no recorded symbol, a gene of another family, a gene with no summary and an older report have no symbol and no references', (m) => {
    for (const name of ['hrma_no_symbol', 'pgab_r4']) {
      const gene = characterized(name);
      assert.strictEqual(m.geneSymbol(gene), null, name);
      assert.deepStrictEqual(m.geneIdentity(gene), { name: gene.locus_tag, locusTagBeside: null, nameWithLocusTag: gene.locus_tag }, name);
    }
    assert.deepStrictEqual(m.geneCharacterizedReferences(characterized('pgab_r4')), []);
    const old = characterized('afumA');
    for (const key of ['gene_symbol', 'gene_symbol_source', 'gene_symbol_evidence_ids', 'gene_symbol_inferences', 'characterized_references']) delete old.annotation[key];
    assert.strictEqual(m.geneSymbol(old), null);
    assert.deepStrictEqual(m.geneCharacterizedReferences(old), []);
    assert.strictEqual(m.geneSymbol({ locus_tag: 'X_1' }), null);
    assert.deepStrictEqual(m.geneCharacterizedReferences({}), []);
  }],
  ['the sources behind a symbol are listed Swiss-Prot first with their release, identity, coverages and relation, and say which gave the symbol and the product', (m) => {
    const views = m.geneCharacterizedReferences(characterized('afumA'));
    assert.deepStrictEqual(views.map((v) => [v.source, v.sourceWords, v.accession, v.symbol, v.productAsRecorded, v.givesSymbol, v.givesProduct]), [
      ['swissprot_fungi', 'Swiss-Prot Fungi', 'B0Y565', 'afumA', 'Squalene hopane cyclase afumA', true, true],
      ['funbgcs', 'FunBGCs', 'PROT003686', 'afumA', 'oxidosqualene cyclase AfumA', false, false],
    ]);
    const [swissprot, funbgcs] = views;
    assert.deepStrictEqual([swissprot.entry, swissprot.release, swissprot.identity, swissprot.coverage, swissprot.relation], ['AFUMA_ASPFC', '2026_03', '98.8 %', '93.8 % / 90.5 %', 'R2']);
    assert.deepStrictEqual([funbgcs.entry, funbgcs.identity, funbgcs.coverage, funbgcs.relation], ['FBGC00466', '100.0 %', '100.0 % / 100.0 %', 'R2']);
  }],
  ['the reference genome\'s locus tag is named beside the product as recorded, and the name is the product without it', (m) => {
    const [view] = m.geneCharacterizedReferences(characterized('hrma_no_symbol'));
    assert.strictEqual(view.referenceLocusTags.length, 1);
    assert.ok(view.productAsRecorded.endsWith(view.referenceLocusTags[0]), 'the product is as the source records it, with the locus tag');
    assert.strictEqual(view.name, 'Subtelomeric hrmA-associated cluster protein');
    assert.strictEqual(view.symbol, null);
    assert.strictEqual(view.givesProduct, true);
    assert.strictEqual(view.givesSymbol, false);
  }],
  ['a Starship component keeps its N0 name and the reference is listed beside it, giving neither the symbol nor the product', (m) => {
    const gene = characterized('starship_myb_n0');
    assert.strictEqual(m.geneProduct(gene).name, 'Starship MYB (Myb DNA-binding protein)');
    const [view] = m.geneCharacterizedReferences(gene);
    assert.strictEqual(view.accession, 'A4D9H4');
    assert.deepStrictEqual([view.givesSymbol, view.givesProduct], [false, false]);
  }],
  ['the search finds a gene by the symbol FunSuite took', (m) => {
    // BAS1's product ("Biotrophy-associated secreted protein 1") does not hold its symbol: only the symbol finds it by "bas1"
    assert.strictEqual(m.geneProductMatches(characterized('bas1'), 'BAS1'), true);
    assert.strictEqual(m.geneProductMatches(characterized('bas1'), 'biotrophy-associated'), true);
    assert.strictEqual(m.geneProductMatches(characterized('pgab_r4'), 'bas1'), false);
  }],
];

const ALL = [...MIRRORS, ...SENTENCES, ...REAL, ...EDGES, ...OVERVIEW, ...CELLS, ...LOCALIZATION, ...PRODUCT_MIRRORS, ...PRODUCT_REAL, ...PRODUCT_EDGES, ...GENE_IDENTITY, ...CHARACTERIZED, ...VIRULENCE, ...RESISTANCE];

/** The checks a module fails, by name (an empty list for a module that keeps every rule). */
function battery(m) {
  const failed = [];
  for (const [name, check] of ALL) {
    try {
      check(m);
    } catch (error) {
      failed.push(`${name}: ${error.message.split('\n')[0]}`);
    }
  }
  return failed;
}

describe('BGC Annotate\'s words are the producer\'s (T281)', () => {
  for (const [name, check] of MIRRORS) it(name, () => check(record));
  for (const [name, check] of SENTENCES) it(name, () => check(record));
});

describe('The gene symbol of a characterized gene of the same species and the sources behind it (T782)', () => {
  for (const [name, check] of CHARACTERIZED) it(name, () => check(record));
});

describe('A gene\'s product, where it comes from and the name FunSuite predicts beside it (T509)', () => {
  for (const [name, check] of PRODUCT_MIRRORS) it(name, () => check(record));
  for (const [name, check] of PRODUCT_REAL) it(name, () => check(record));
  for (const [name, check] of PRODUCT_EDGES) it(name, () => check(record));
});

describe('A gene with a name is named by it and its locus tag, one without by its locus tag (T220)', () => {
  for (const [name, check] of GENE_IDENTITY) it(name, () => check(record));
});

describe('Real BGC Annotate records read as the tab shows them (T281)', () => {
  for (const [name, check] of REAL) it(name, () => check(record));
});

describe('What is not in a record is said, never filled in (T281)', () => {
  for (const [name, check] of EDGES) it(name, () => check(record));
});

describe('The step page lists one row per cluster, in the BGC page\'s words (T351)', () => {
  for (const [name, check] of OVERVIEW) it(name, () => check(record));
});

describe('A cluster in one cell and the sample in one card, in the step page\'s words (T368)', () => {
  for (const [name, check] of CELLS) it(name, () => check(record));
});

describe('Where a protein goes: the localization call, the partial-sequence flag and the classical-secretion class are read in the producer\'s words (T505)', () => {
  for (const [name, check] of LOCALIZATION) it(name, () => check(record));
});

describe('The virulence axis of a gene and the Starship position of a cluster are read in the card\'s words, from the records alone (T687; the T686 contract)', () => {
  for (const [name, check] of VIRULENCE) it(name, () => check(record));
});

describe('The resistance track of a cluster and of a gene is read in the card\'s words, from the records alone (T695; the T694 contract)', () => {
  for (const [name, check] of RESISTANCE) it(name, () => check(record));
});

describe('The seven roles of T826 are words, meanings, categories and fills of their own, told apart from every other role', () => {
  const NEW_ROLES = ['signaling', 'nonself_recognition', 'meiotic_drive', 'virulence', 'stress_resistance', 'dna_chromatin', 'other_cellular'];
  it('lists them after other_enzymatic, in the vocabulary\'s order, each with a word, a meaning and no MIBiG category', () => {
    const order = [...record.ANNOTATION_ROLES];
    assert.strictEqual(order.length, 20);
    assert.deepStrictEqual(order.slice(order.indexOf('other_enzymatic') + 1, order.indexOf('other_enzymatic') + 8), NEW_ROLES);
    for (const role of NEW_ROLES) {
      assert.ok(record.ROLE_WORDS[role] && record.ROLE_MEANINGS[role], role);
      assert.deepStrictEqual(record.ROLE_MIBIG_CATEGORIES[role], [], `${role} is a FunSuite role`);
      assert.strictEqual(record.roleWord(role), record.ROLE_WORDS[role]);
    }
  });
  it('gives each of the twenty roles its own fill (the legend of the track, the strip and the charts tells them apart by colour and by words)', () => {
    const fills = Object.values(colours.ANNOTATION_ROLE_COLORS).map((c) => c.bg);
    assert.strictEqual(new Set(fills).size, fills.length);
    for (const role of NEW_ROLES) assert.ok(colours.ANNOTATION_ROLE_COLORS[role], role);
  });
});

describe('Each role has a fill whose ink holds 4.5:1, and the colour never stands alone (T281)', () => {
  it('fills every role of the vocabulary, with the ink readableTextColor gives', () => {
    assert.deepStrictEqual(Object.keys(colours.ANNOTATION_ROLE_COLORS), [...record.ANNOTATION_ROLES]);
    for (const [role, fill] of [...Object.entries(colours.ANNOTATION_ROLE_COLORS), ['fallback', colours.ANNOTATION_ROLE_FALLBACK]]) {
      assert.match(fill.bg, /^#[0-9a-f]{6}$/, role);
      assert.match(fill.border, /^#[0-9a-f]{6}$/, role);
      assert.strictEqual(fill.text, colours.readableTextColor(fill.bg), role);
      assert.ok(colours.contrastRatio(fill.text, fill.bg) >= 4.5, `${role}: ${fill.text} on ${fill.bg}`);
      assert.ok(colours.contrastRatio(fill.border, '#ffffff') > colours.contrastRatio(fill.bg, '#ffffff'), `${role}: its outline is darker than its fill`);
    }
  });
});

describe('The track colours a gene by the role shown, BGC Annotate\'s where it has a summary, and by the BGC Mining tools alone on demand (T281, T371)', () => {
  const g = geneColour;
  it('offers the BGC Mining tools alone only beside a BGC with a summary of an annotator run', () => {
    assert.deepStrictEqual(g.colourModes(bgcOf('BGC_005_NC_007199.1')), ['role', 'mining']);
    assert.deepStrictEqual(g.colourModes(clone(FIXTURE.no_annotator_bgc)), ['role']);
    assert.deepStrictEqual(g.colourModes({ annotation: null }), ['role']);
    assert.deepStrictEqual(g.COLOUR_MODE_WORDS, { role: 'Role', mining: 'BGC Mining tools only' });
  });
  it('gives a gene its role\'s fill and words with its source, the BGC Mining tools\' unchanged, and a gene with no summary the tools\' role', () => {
    const bgc = bgcOf('BGC_005_NC_007199.1');
    const regulator = { ...geneOf(bgc, 'AFUA_6G07230'), function: 'other', is_core: false };
    const shown = g.geneColour(regulator, bgc, 'role');
    assert.deepStrictEqual(shown, { ...colours.ANNOTATION_ROLE_COLORS.regulation, label: 'Regulation', hideTag: false, source: 'annotate', sourceWords: 'BGC Annotate', named: 'Regulation (BGC Annotate)' });
    assert.strictEqual(g.geneColour(geneOf(bgc, 'AFUA_6G07220'), bgc, 'role').hideTag, true, 'Unknown, conserved carries no tag, as Unknown never did');
    const mining = g.geneColour(regulator, bgc, 'mining');
    const base = colours.getGeneRoleColor(regulator);
    assert.deepStrictEqual(mining, { ...base, hideTag: base.label === 'Unknown', source: 'mining', sourceWords: 'BGC Mining tools', named: `${base.label} (BGC Mining tools)` });
    const missing = g.geneRole({ ...regulator, annotation: null }, bgc);
    assert.deepStrictEqual([missing.label, missing.source, missing.noAnnotation, missing.level], ['Unknown', 'mining', 'not_in_summary', null]);
    assert.ok(colours.contrastRatio(missing.text, missing.bg) >= 4.5);
  });
  it('lists in its legend the roles the BGC\'s genes are shown with, each with its source, in the vocabulary\'s order', () => {
    const bgc = bgcOf('BGC_005_NC_007199.1');
    for (const gene of bgc.genes) Object.assign(gene, { function: 'other', is_core: false });
    assert.deepStrictEqual(g.roleLegend(bgc.genes, bgc).map((e) => e.label), ['Scaffold biosynthesis (BGC Annotate)', 'Regulation (BGC Annotate)', 'Unknown, conserved (BGC Annotate)']);
    // AFUA_6G07220 (Unknown, conserved) dropped from the genes' summaries: the tools' role, said so, after BGC Annotate's
    bgc.genes[0].annotation = null;
    assert.deepStrictEqual(g.roleLegend(bgc.genes, bgc).map((e) => e.label), ['Scaffold biosynthesis (BGC Annotate)', 'Regulation (BGC Annotate)', 'Unknown (BGC Mining tools)']);
  });
});

describe('The battery can fail: mutated copies of utils/annotationRecord.ts disagree with it (T281)', () => {
  const source = fs.readFileSync(path.join(here, '..', 'utils', 'annotationRecord.ts'), 'utf-8');
  const steps = pathToFileURL(path.join(here, '..', 'utils', 'steps.ts')).href;
  const geneProductWords = pathToFileURL(path.join(here, '..', 'utils', 'geneProduct.ts')).href;
  const syntenyPairsModule = pathToFileURL(path.join(here, '..', 'utils', 'syntenyPairs.ts')).href;
  const hostContextModule = pathToFileURL(path.join(here, '..', 'utils', 'hostContext.ts')).href;
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'funsuite-annotation-'));
  after(() => fs.rmSync(dir, { recursive: true, force: true }));
  let n = 0;
  const load = async (from, to) => {
    assert.ok(source.includes(from), `mutation anchor missing: ${from} (utils/annotationRecord.ts no longer has this shape)`);
    const file = path.join(dir, `mutant-${n++}.ts`);
    fs.writeFileSync(file, source.replace(from, to).replace("from './steps.ts'", `from '${steps}'`).replace("from './geneProduct.ts'", `from '${geneProductWords}'`).replace("from './syntenyPairs.ts'", `from '${syntenyPairsModule}'`).replace("from './hostContext.ts'", `from '${hostContextModule}'`));
    return import(pathToFileURL(file).href);
  };

  it('the module itself passes the battery', () => {
    assert.deepStrictEqual(battery(record), []);
  });

  const MUTANTS = [
    ['a named gene loses its locus tag', "return { name: given, locusTagBeside: gene.locus_tag, nameWithLocusTag: `${given}, ${gene.locus_tag}` };", "return { name: given, locusTagBeside: null, nameWithLocusTag: given };"],
    ['an unnamed gene gets a locus tag beside its own', "if (given === null || given === gene.locus_tag) return { name: gene.locus_tag, locusTagBeside: null, nameWithLocusTag: gene.locus_tag };", "if (given === null) return { name: gene.locus_tag, locusTagBeside: gene.locus_tag, nameWithLocusTag: `${gene.locus_tag}, ${gene.locus_tag}` };"],
    ['a blank name counts as a name', "const given = text(gene.gene_name);\n  if (given !== null && given !==", "const given = gene.gene_name ?? null;\n  if (given !== null && given !=="],
    ['a transferred symbol is written although the input gave a name', "  if (given !== null) return null;\n  const symbol = transferredSymbol(gene.annotation);", "  const symbol = transferredSymbol(gene.annotation);"],
    ['the symbol replaces the input\'s gene name', "if (given !== null && given !== gene.locus_tag) return { name: given, kind: 'input_annotation', transferred: false, sourceWords: null };", "if (given !== null && given !== gene.locus_tag && transferredSymbol(gene.annotation) === null) return { name: given, kind: 'input_annotation', transferred: false, sourceWords: null };"],
    ['the entry a symbol came from is not said', "sourceWords: accession ? `${words} ${accession}` : words };", "sourceWords: null };"],
    ['the product is said to come from every reference', "const givesProduct: boolean = named && !productTaken && name !== null && name === product;", "const givesProduct: boolean = named;"],
    ['the symbol is said to come from every reference', "givesSymbol: symbolSource === `${source}:${accession}`,", "givesSymbol: symbolSource !== null,"],
    ['the search ignores the symbol FunSuite took', "  texts.push(transferredSymbol(gene.annotation)?.name ?? null); // T782: the symbol FunSuite took from a characterized gene of the same species is found too\n", ""],
    ['the coverages of one side are shown as both', "coverage: q !== null && t !== null ? `${q} / ${t}` : null,", "coverage: q !== null ? `${q} / ${q}` : null,"],
    ['a role is worded otherwise than the summaries', "unknown_conserved: 'Unknown, conserved',", "unknown_conserved: 'Unknown (conserved)',"],
    ['a level is named otherwise', "E5: 'Nothing informative',", "E5: 'No evidence',"],
    ['a role means something else', "transport: 'moves the product or an intermediate',", "transport: 'a transporter',"],
    ['an integrity value means something else', "truncated_model: 'the alignment covers less than 70 % of the model',", "truncated_model: 'a partial alignment',"],
    ['a policy has another title', "P13: 'Membership support',", "P13: 'Weak membership',"],
    ['a class has another label', "cytochrome_p450: 'cytochrome P450',", "cytochrome_p450: 'P450',"],
    ['an annotator is left out', "  'curated_match',\n];", '];'],
    ['a run with no annotator reads as annotated', 'if (run.length === 0) return {', 'if (false) return {'],
    ['rows absent from the dataset read as none', "if (!isObject(summary) || !('context_rows' in summary)) return null;", "if (!isObject(summary) || !('context_rows' in summary)) return { state: 'none', note: CONTEXT_ROWS_NONE };"],
    ['rows recorded as none read as absent', 'return isObject(raw) ? rowsView(raw) : null;', 'return isObject(raw) && Object.keys(raw).length > 0 ? rowsView(raw) : null;'],
    ['no rows read as still loading', "if (rows.length === 0) return { state: 'none', note: CONTEXT_ROWS_NONE };", "if (rows.length === 0) return { state: 'loading', note: CONTEXT_ROWS_LOADING };"],
    ['an answer for another cluster is taken', "  if (payload.bgc_id !== bgcId) return contextRowsFailed(`its answer is for BGC ${String(payload.bgc_id)}, not ${bgcId}.`);\n", ''],
    ['an answer that is not rows is read as none', "return contextRowsFailed('its answer holds no object of evidence rows.');", "return { state: 'none', note: CONTEXT_ROWS_NONE };"],
    ['the server\'s words are dropped', 'note: why === \'\' ? CONTEXT_ROWS_FAILED.replace(/:$/, \'.\') : `${CONTEXT_ROWS_FAILED} ${why}` };', 'note: CONTEXT_ROWS_FAILED };'],
    ['an empty reason leaves a dangling colon', "CONTEXT_ROWS_FAILED.replace(/:$/, '.')", 'CONTEXT_ROWS_FAILED'],
    ['the groups are sorted by the alphabet only', 'rank(a.annotator) - rank(b.annotator) || ', ''],
    ['a family list of an annotator that did not run reads as none', "if (!run.includes(annotator)) return { state: 'not_run', annotator };", ''],
    ['integrity reads as computed without its annotator', "if (!run.includes('catalytic_integrity')) integrity = { state: 'not_run' };\n  else if", 'if'],
    ['parts that disagree with the fraction are printed', 'const agrees = assessed.length > 0 && Math.abs(competent / assessed.length - fraction) < 1e-9;', 'const agrees = assessed.length > 0;'],
    ['a role with no gene is listed', '.filter((role) => (count(roleCounts[role]) ?? 0) > 0)', '.filter((role) => (count(roleCounts[role]) ?? 0) >= 0)'],
    ['a gene the summary does not list reads as annotated', ' || !strings(bgcRaw.locus_tags).includes(gene.locus_tag)', ''],
    ['a gene with no summary of its own reads as not in the dataset', "if (!isObject(raw) || !strings(bgcRaw.locus_tags).includes(gene.locus_tag)) return { state: 'not_in_summary', note: GENE_NOT_IN_SUMMARY };", "if (!isObject(raw) || !strings(bgcRaw.locus_tags).includes(gene.locus_tag)) return { state: 'not_in_dataset', note: ANNOTATION_NOT_IN_DATASET };"],
    ['a gene integrity not run reads as none', "searched.includes('catalytic_integrity') ? { state: 'none' } : { state: 'not_run', annotator: 'catalytic_integrity' }", "{ state: 'none' }"],
    ['a localization not run reads as none', "searched.includes('localization')\n        ? { state: 'none' }\n        : { state: 'not_run', annotator: 'localization' }", "{ state: 'none' }"],
    ['the summary is reworded', "summary: text(raw.summary) ?? '',", "summary: (text(raw.summary) ?? '').toLowerCase(),"],
    ['a flag reason is invented', 'reason: text(entry.reason),', "reason: text(entry.reason) ?? 'flagged',"],
    ['a conflict note is reworded', "note: text(entry.note) ?? ''", "note: (text(entry.note) ?? '').slice(0, 40)"],
    ['an unknown role is mapped to Unknown', '(isRole(role) ? ROLE_WORDS[role] : role)', '(isRole(role) ? ROLE_WORDS[role] : ROLE_WORDS.unknown)'],
    ['an unknown class is given a label', '(id: string): string => CLASS_LABELS[id] ?? id', "(id: string): string => CLASS_LABELS[id] ?? 'other protein'"],
    ['the gene\'s unsearched annotators are dropped', 'notSearched: bgcRun.filter((name) => !searched.includes(name)),', 'notSearched: [],'],
    ['an id with no row is dropped from the gene\'s answer', 'if (row) shown.push(row);\n    else notFound.push(id);', 'if (row) shown.push(row);'],
    ['an id with no row is shown as a row of nothing', 'if (row) shown.push(row);\n    else notFound.push(id);', 'if (row) shown.push(row);\n    else shown.push({ evidenceId: id } as never);'],
    ['a row of another gene is shown under this one', 'raw.locus_tag === locusTag && raw.evidence_id === evidenceId', 'raw.evidence_id === evidenceId'],
    ['a row under another id than its key is taken', 'raw.locus_tag === locusTag && raw.evidence_id === evidenceId', 'raw.locus_tag === locusTag'],
    ['rows for a gene the answer holds none of are looked up on another gene', 'const held = view.byGene.get(locusTag);', 'const held = [...view.byGene.values()][0];'],
    ['a gene answer for another cluster is taken', "  if (payload.bgc_id !== bgcId) return geneEvidenceFailed(`its answer is for BGC ${String(payload.bgc_id)}, not ${bgcId}.`);\n", ''],
    ['a gene answer that is not rows is read as none', "return geneEvidenceFailed('its answer holds no object of gene evidence rows.');", "return { state: 'rows', byGene: new Map() };"],
    ['a gene entry that is not rows is skipped', "if (!isObject(rows)) return geneEvidenceFailed(`its answer holds no object of rows for gene ${locusTag}.`);", 'if (!isObject(rows)) continue;'],
    ['the gene refusal drops the server\'s words', 'note: why === \'\' ? GENE_EVIDENCE_FAILED.replace(/:$/, \'.\') : `${GENE_EVIDENCE_FAILED} ${why}` };', 'note: GENE_EVIDENCE_FAILED };'],
    ['a gene loading or refusal state is lost on the way to the drawer', "if (view.state !== 'rows') return { state: view.state, note: view.note };", "if (view.state !== 'rows') return { state: 'rows', shown: [], notFound: [...ids] };"],
    ['the qualifiers are dropped', 'qualifiers: Object.entries(qualifiers).map(([key, value]) => ({ key, value: typeof value === \'string\' ? value : JSON.stringify(value) })),', 'qualifiers: [],'],
    ['a qualifier value is not its JSON', "value: typeof value === 'string' ? value : JSON.stringify(value)", 'value: String(value)'],
    ['a qualifier string is quoted', "value: typeof value === 'string' ? value : JSON.stringify(value)", 'value: JSON.stringify(value)'],
    ['the not-found sentence stops saying what to do', ' Re-run ${STEP} on this sample.`;\n\n/** The BGC-level rows are on their way', '`;\n\n/** The BGC-level rows are on their way'],
    ['a row on the genome says the protein', "qualifiers.coord_system === 'genome' || text(row.locus_tag) === null", 'false'],
    ['the score loses its kind', "${text(row.score_kind) ? ` (${row.score_kind})` : ''}", ''],
    ['the database loses its release', 'database: dbName ? (dbVersion ? `${dbName} ${dbVersion}` : dbName) : null,', 'database: dbName,'],
    ['the overview calls a sample with no summary by the cluster\'s sentence', "return { state: 'not_in_dataset', note: ANNOTATION_NONE_IN_DATASET, counts };", "return { state: 'not_in_dataset', note: ANNOTATION_NOT_IN_DATASET, counts };"],
    ['the overview calls a sample with no annotator by the cluster\'s sentence', "note: ANNOTATION_NO_ANNOTATOR_ANY, counts }", "note: ANNOTATION_NO_ANNOTATOR, counts }"],
    ['the overview lists a sample with no summary as rows', 'if (rows.length > 0 && counts.notInDataset === rows.length) return', 'if (false) return'],
    ['the overview lists a sample with no annotator as rows', 'if (rows.length > 0 && counts.noAnnotator === rows.length) return', 'if (false) return'],
    ['the overview hides a mix of the two states without a summary', 'counts.noAnnotator === rows.length', 'counts.noAnnotator + counts.notInDataset === rows.length'],
    ['the overview drops a cluster without a summary', 'const rows: OverviewRow[] = bgcs.map(overviewRow);', 'const rows: OverviewRow[] = bgcs.filter((bgc) => bgcAnnotation(bgc).state === \'annotated\').map(overviewRow);'],
    ['the overview takes a method from a cluster without a summary', 'const summaries = rows.flatMap((row) => (row.state === \'annotated\' ? [row.summary] : []));', 'const summaries = rows.flatMap((row) => (row.state === \'annotated\' ? [row.summary] : [{ method: \'funsuite-heuristic:invented\' } as never]));'],
    ['the overview invents a class', "consensusClass: text(bgc.consensus_class) ?? ''", "consensusClass: text(bgc.consensus_class) ?? 'Unknown'"],
    ['the overview lists a method twice', 'const methods = [...new Set(summaries.map((summary) => summary.method).filter((method) => method !== \'\'))];', 'const methods = summaries.map((summary) => summary.method).filter((method) => method !== \'\');'],
    ['the sample\'s no-annotator sentence stops saying it is no finding', 'every gene of every cluster the role Unknown at level E5 with no annotator run on it. That is the absence of an annotation, not a finding.', 'every gene of every cluster the role Unknown at level E5 with no annotator run on it.'],
    ['the no-annotator sentence stops saying it is no finding', ' That is the absence of an annotation, not a finding.', ''],
    ['the opened-from-a-file sentence names no file', 'they are in bgc_annotate/evidence/<annotator>.tsv of the sample\'s results, one row per feature, under the evidence ids listed here.`', 'they are in the sample\'s results.`'],
    ['the cell of a cluster with no summary is drawn as annotated', "    return { state: 'not_in_dataset', note: view.note, failure: cause === null ? null : `${cause.charAt(0).toUpperCase()}${cause.slice(1)}` };\n  }\n", "  }\n"],
    ['the cell of a run with no annotator is drawn as annotated', "  if (view.state === 'no_annotator') return { state: 'no_annotator', note: view.note, failure: null };\n", ''],
    ['a cluster with no summary always says a failure', "const cause = states.state === 'recorded' && states.reconciliation.state === 'failed' ? annotationShortCause(states, 'not_in_dataset') : null;", "const cause = annotationShortCause(states, 'not_in_dataset');"],
    ['a failed reconciliation says nothing', "states.state === 'recorded' && states.reconciliation.state === 'failed' ? annotationShortCause(states, 'not_in_dataset') : null;", "null;"],
    ['the failure is not the recorded short cause', "annotationShortCause(states, 'not_in_dataset') : null;", "'Not computed' : null;"],
    ['the failure is not capitalised', "failure: cause === null ? null : `${cause.charAt(0).toUpperCase()}${cause.slice(1)}` }", "failure: cause }"],
    ['a failed annotator is a failed reconciliation', "states.reconciliation.state === 'failed' ? annotationShortCause", "states.annotators.some((a) => a.kind === 'failed') ? annotationShortCause"],
    ['the "Not computed" words come back', "export type AnnotationCellView =", "export const CELL_WORDS = { not_in_dataset: 'Not computed: no summary in the loaded dataset' } as const;\nexport type AnnotationCellView ="],
    ['one gene is plural', "`${n} ${n === 1 ? 'gene' : 'genes'}`", "`${n} genes`"],
    ['the cell says the unknown share again', "    roles: summary.roles,\n  };", "    roles: summary.roles,\n    unknownWords: `${summary.unknown?.unknown ?? 0} of ${genesWord(summary.genes)} of unknown role`,\n  };"],
    ['the cell lists a role with no gene', 'roles: summary.roles,\n  };', 'roles: ANNOTATION_ROLES.map((role) => ({ key: role, word: ROLE_WORDS[role], meaning: ROLE_MEANINGS[role], count: summary.roles.find((r) => r.key === role)?.count ?? 0 })),\n  };'],
    ['a null transmembrane count reads as zero helices', "state: 'not_assessed',\n            flagged: notAssessedFlag !== undefined,", "state: 'value',\n            value: 0,\n            flagged: notAssessedFlag !== undefined,"],
    ['a null transmembrane count of a gene localization did not search reads as not assessed', "        : { state: 'not_run', annotator: 'localization' };\n  const fraction", "        : { state: 'not_assessed', flagged: false, words: TM_NOT_ASSESSED_WORDS };\n  const fraction"],
    ['the not-assessed flag is not noticed', 'flagged: notAssessedFlag !== undefined,', 'flagged: false,'],
    ['the not-assessed flag\'s reason is replaced by the fixed words', 'words: notAssessedFlag?.reason ? `${TM_NOT_ASSESSED_LEAD} ${notAssessedFlag.reason}` : TM_NOT_ASSESSED_WORDS', 'words: TM_NOT_ASSESSED_WORDS'],
    ['the not-assessed flag\'s reason is reworded', 'words: notAssessedFlag?.reason ? `${TM_NOT_ASSESSED_LEAD} ${notAssessedFlag.reason}` : TM_NOT_ASSESSED_WORDS', 'words: notAssessedFlag?.reason ? `${TM_NOT_ASSESSED_LEAD} ${notAssessedFlag.reason.toLowerCase()}` : TM_NOT_ASSESSED_WORDS'],
    ['the not-assessed flag is not set by P7', "  tm_topology_not_assessed: 'P7',", "  tm_topology_not_assessed: 'P12',"],
    ['the withheld-transport flag is not set by P7', "  transport_role_withheld: 'P7',", "  transport_role_withheld: 'P12',"],
    ['the flag set-by is lost', 'const setBy = isFlag(flag) ? FLAG_SET_BY[flag] : null;', 'const setBy = null;'],
    ['the no-translation reason is lost', "noTranslation: flags.find((flag) => flag.flag === 'no_usable_translation')?.reason ?? null,", 'noTranslation: null,'],
    // T505: the localization call, the partial-sequence flag and the secretion class
    ['the share rounds an exact half up', 'if (scaled - floor === 0.5) return floor % 2 === 0 ? floor : floor + 1;', ''],
    ['the share is a fraction, not a percentage', '`${percentOfSequence(record.fractionRead)}% of the sequence`', '`${record.fractionRead}% of the sequence`'],
    ['a report of an earlier vocabulary reads as recorded', 'if (vocabulary !== null && versionBefore(vocabulary, LOCALIZATION_VOCABULARY_VERSION)) return { recorded: false, vocabulary };', ''],
    ['a report with no keys and no vocabulary reads as recorded', 'return { recorded: record.keysPresent, vocabulary };', 'return { recorded: true, vocabulary };'],
    ['versions are compared as text', "const left = a.split('.').map(Number);", "const left = a.split('.');"],
    ['the vocabulary version is the first part of the reconciliation version', 'const last = parts[parts.length - 1];', 'const last = parts[0];'],
    ['a gene SignalP did not run on reads as not secreted', "if (record.secretionClass === null) return { state: 'not_run', annotator: 'localization', tool: gene.searched.includes('localization') ? SECRETION_TOOL : null };", "if (record.secretionClass === null) return { state: 'value', secretion: { klass: 'not_secreted', word: SECRETION_CLASS_WORDS.not_secreted, meaning: null, reasons: [], reportedApart: false, gpiProxy: null } };"],
    ['a gene the annotator did not search is blamed on SignalP', "tool: gene.searched.includes('localization') ? SECRETION_TOOL : null }", 'tool: SECRETION_TOOL }'],
    ['an unknown class is given a known word', 'word: isSecretionClass(klass) ? SECRETION_CLASS_WORDS[klass] : klass,', 'word: isSecretionClass(klass) ? SECRETION_CLASS_WORDS[klass] : SECRETION_CLASS_WORDS.not_secreted,'],
    ['an unknown class is given a meaning', 'meaning: isSecretionClass(klass) ? SECRETION_CLASS_MEANINGS[klass] : null,', 'meaning: SECRETION_CLASS_MEANINGS.not_secreted,'],
    ['an unknown reason is blanked', 'if (!isSecretionReason(reason)) return reason;', "if (!isSecretionReason(reason)) return '';"],
    ['the reasons are dropped', 'reasons: record.secretionReasons.map(', 'reasons: [].filter('],
    ['DeepLoc Extracellular is merged with the classical class', "reportedApart: klass === 'deeploc_extracellular_only',", 'reportedApart: false,'],
    ['the GPI proxy reading is dropped', 'gpiProxy: record.gpiProxy,\n    },\n  };\n}', 'gpiProxy: null,\n    },\n  };\n}'],
    ['a class has another word', "classical: 'Classical secretion',", "classical: 'Secreted',"],
    ['not secreted has another meaning', "not_secreted: 'no SignalP signal peptide and no DeepLoc Extracellular call',", "not_secreted: 'neither',"],
    ['a reason has another sentence', "er_retention_signal: 'the protein ends in an ER-retention signal, [HKR]DEL',", "er_retention_signal: 'ER retention',"],
    ['the partial flag is computed in the browser', 'const partial = record.partial === true;', 'const partial = record.fractionRead !== null && record.fractionRead < 0.9;'],
    ['the partial words lose the share', 'partialWords: partial && share !== null ? `From ${share}` : null,', "partialWords: partial ? 'Partial' : null,"],
    ['the top label is the first of the alphabetical set', '      top: record.top,\n      set: record.set,', '      top: record.set === null ? null : record.set.split(\'; \')[0],\n      set: record.set,'],
    ['the set is split on another separator', "labels: record.set === null ? [] : record.set.split('; '),", "labels: record.set === null ? [] : record.set.split(', '),"],
    ['a Plastid-only call is not recognised', 'plastidOnly: NONE_APPLICABLE.test(value),', 'plastidOnly: false,'],
    ['a fraction over 1 is read as recorded', 'fractionRead: fraction !== null && fraction >= 0 && fraction <= 1 ? fraction : null,', 'fractionRead: fraction,'],
    ['a flag that is no boolean is read as one', "partial: typeof raw.localization_partial_sequence === 'boolean' ? raw.localization_partial_sequence : null,", 'partial: raw.localization_partial_sequence === undefined ? null : Boolean(raw.localization_partial_sequence),'],
    ['the secretion column is drawn with no class', "if (secretions.some((view) => view.state === 'value')) secretion = { shown: true };", 'if (secretions.length > 0) secretion = { shown: true };'],
    ['a report that predates the class has a column of not run', "else if (secretions.length > 0 && secretions.every((view) => view.state === 'not_recorded')) {", 'else if (false) {'],
    ['the proxy\'s PPV is shown with another precision', '`PPV ${decimals(ppv, 2)}`', '`PPV ${decimals(ppv, 3)}`'],
    ['the run\'s sentences on the proxy\'s use are dropped', "(typeof genes === 'number' && Number.isFinite(genes) ? [{ sentence, genes }] : [])", '[]'],
    ['a proxy never measured reads as measured', 'calibration: isObject(proxy.calibration) ? calibrationView(proxy.calibration) : null,', 'calibration: calibrationView(isObject(proxy.calibration) ? proxy.calibration : {}),'],
    ['the run\'s sentence is never the reason of a proxy that was not used', "if (notUsed.length === 1) return `the GPI proxy is not used: ${notUsed[0].sentence.slice(NOT_USED_PREFIX.length)}`;", ''],
    ['the sentence of a case where the proxy was used is taken for a reason', "entry.sentence.startsWith(NOT_USED_PREFIX));", "entry.sentence.length > 0);"],
    ['the run\'s sentence keeps its prefix', 'notUsed[0].sentence.slice(NOT_USED_PREFIX.length)', 'notUsed[0].sentence'],
    ['a record with no secretion section reads as recorded', 'if (!isObject(secretion)) return NO_SECRETION_RECORD;', ''],
    // T509: a gene's product, where it comes from and the name FunSuite predicts beside it
    ['a gene with no recorded product reads as recorded', 'if (!isObject(raw) || product === null || source === null) {', 'if (!isObject(raw)) {'],
    ['a product with no source takes the input\'s as its source', 'if (!isObject(raw) || product === null || source === null) {', "if (!isObject(raw) || product === null) {"],
    ['the placeholder is called the input\'s', "source === PRODUCT_SOURCE_INPUT ? 'input_annotation' : source === PRODUCT_SOURCE_NONE ? 'none' :", "source === PRODUCT_SOURCE_INPUT || source === PRODUCT_SOURCE_NONE ? 'input_annotation' :"],
    ['a FunSuite name is called the input\'s', ": source.startsWith(PRODUCT_SOURCE_FUNSUITE_PREFIX) ? 'funsuite' : 'other';", ": source.startsWith(PRODUCT_SOURCE_FUNSUITE_PREFIX) ? 'input_annotation' : 'other';"],
    ['an unknown source is called FunSuite\'s', ": source.startsWith(PRODUCT_SOURCE_FUNSUITE_PREFIX) ? 'funsuite' : 'other';", ": 'funsuite';"],
    ['the prediction replaces the input\'s product', '    name: product,\n    labelText: `${product} (${sourceShort})`,', '    name: predicted?.name ?? product,\n    labelText: `${product} (${sourceShort})`,'],
    ['the accessible name drops the source', 'labelText: `${product} (${sourceShort})`,', 'labelText: product,'],
    ['a prediction beside the input\'s product reads as the gene\'s own', "productSource === source && name === product ? 'is_product' : name === product ? 'same_as_input' : 'beside_input';", "'is_product';"],
    ['an identical prediction reads as a different one', "productSource === source && name === product ? 'is_product' : name === product ? 'same_as_input' : 'beside_input';", "productSource === source && name === product ? 'is_product' : 'beside_input';"],
    ['a prediction is invented where none was recorded', 'if (name === null || source === null) return null;', 'if (name === null || source === null) return { name: product, source: \'funsuite:N4_family_name\', rung: \'N4_family_name\', rungWords: null, ruleVersion: null, evidenceIds: [], inferences: [], relation: \'beside_input\', words: \'\' };'],
    ['a gene the ladder named nothing for reads as not predicted', "predictedNone: kind === 'input_annotation' && predicted === null ? PREDICTED_NONE_WORDS : null,", 'predictedNone: null,'],
    ['a gene the ladder was not run for says it found nothing', "predictedNone: kind === 'input_annotation' && predicted === null ? PREDICTED_NONE_WORDS : null,", 'predictedNone: predicted === null ? PREDICTED_NONE_WORDS : null,'],
    ['an unknown rung is mapped to another label', 'PRODUCT_RUNG_LABELS[rung] : rung;', 'PRODUCT_RUNG_LABELS[rung] : PRODUCT_RUNG_LABELS.N4_family_name;'],
    ['a rung is worded otherwise than policy P18', "N4_family_name: 'curated family name',", "N4_family_name: 'family name',"],
    ['the signed-table rung is worded otherwise than policy P18', "N6b_superfamily_name: 'signed homologous-superfamily name',", "N6b_superfamily_name: 'superfamily name',"],
    ['the identifier rung is worded otherwise than policy P18', "N6c_signature_identifier: 'signature identifier',", "N6c_signature_identifier: 'identifier',"],
    ['the member-signature rung is worded otherwise than policy P18', "N6a_signed_member_name: 'signed CDD or PANTHER signature name',", "N6a_signed_member_name: 'CDD or PANTHER name',"],
    ['a source constant differs from models.py', "export const PRODUCT_SOURCE_NONE = 'none';", "export const PRODUCT_SOURCE_NONE = 'unnamed';"],
    ['a missing input label is a placeholder product', 'const name = input ?? NO_PRODUCT_RECORDED;', "const name = input ?? 'Uncharacterized protein';"],
    ['the input\'s label of a FunSuite-named gene is hidden', "inputWords: kind !== 'funsuite' && kind !== 'none' ? null : input === null ? PRODUCT_INPUT_NO_LABEL : productNotKeptWords(input),", 'inputWords: null,'],
    ['the input\'s label of a kept product is said not kept', "inputWords: kind !== 'funsuite' && kind !== 'none' ? null : input === null ? PRODUCT_INPUT_NO_LABEL : productNotKeptWords(input),", 'inputWords: input === null ? PRODUCT_INPUT_NO_LABEL : productNotKeptWords(input),'],
    ['a missing input label is said not kept', 'input === null ? PRODUCT_INPUT_NO_LABEL : productNotKeptWords(input),\n    predicted,', 'productNotKeptWords(input ?? \'\'),\n    predicted,'],
    ['the evidence ids behind the name are dropped', 'evidenceIds: strings(raw.predicted_product_evidence_ids),', 'evidenceIds: [],'],
    ['the INSDC inferences behind the name are dropped', 'inferences: strings(raw.predicted_product_inferences),', 'inferences: [],'],
    ['the rule version is dropped', 'const ruleVersion = text(raw.predicted_product_rule_version);', 'const ruleVersion = null;'],
    ['the rung loses its label in the source caption', '`${PRODUCT_SOURCE_SHORT.funsuite}${rungWords ? `: ${rungWords}` : \'\'}`', 'PRODUCT_SOURCE_SHORT.funsuite'],
    ['the gene name is taken from the locus tag', 'geneName: text(raw.gene_name),', "geneName: text(raw.gene_name) ?? text(raw.locus_tag),"],
    ['the input\'s product is cleaned', '    name: product,\n    labelText', '    name: product.trim().toLowerCase(),\n    labelText'],
    ['the search ignores the predicted name', 'const texts = view.state === \'recorded\' ? [view.name, view.predicted?.name ?? null, input] : [input];', 'const texts = view.state === \'recorded\' ? [view.name, input] : [input];'],
    ['the search finds the helper\'s words of a gene with no label', 'const texts = view.state === \'recorded\' ? [view.name, view.predicted?.name ?? null, input] : [input];', 'const texts = view.state === \'recorded\' ? [view.name, view.predicted?.name ?? null, input] : [view.name];'],
    ['the search is case sensitive', 'const needle = term.toLowerCase();', 'const needle = term;'],
    ['a product label moves a gene summary', 'summary: text(raw.summary) ?? \'\',', "summary: (text(raw.summary) ?? '') + (text(raw.product) ?? ''),"],
    ['the reason an E1 gene has no reaction class is lost (T468)', 'functionWithheld: text(raw.function_withheld),', 'functionWithheld: null,'],
    ['the reason an E1 gene has no reaction class is read from the reaction class (T468)', 'functionWithheld: text(raw.function_withheld),', 'functionWithheld: text(raw.reaction_class) === null ? "no reaction class" : null,'],
    // T687: the virulence axis and the Starship position
    ['a candidate is worded as supported', "candidate: 'Virulence candidate',", "candidate: 'Virulence-associated (curated or family evidence)',"],
    ['a tested negative is worded as no evidence', "tested_negative: 'Tested, no virulence phenotype',\n  none:", "tested_negative: 'No virulence evidence',\n  none:"],
    ['the supported words are reworded', "supported: 'Virulence-associated (curated or family evidence)',", "supported: 'Virulence factor',"],
    ['not assessed is worded as none', "export const VIRULENCE_NOT_ASSESSED_WORDS = 'Not assessed';", "export const VIRULENCE_NOT_ASSESSED_WORDS = 'No virulence evidence';"],
    ['a gene with no block is read as assessed with nothing', 'virulenceBlockRecord(raw: unknown): VirulenceBlockRecord | null {\n  if (!isObject(raw)) return null;', 'virulenceBlockRecord(raw: unknown): VirulenceBlockRecord | null {\n  if (!isObject(raw)) raw = {};'],
    ['a value of the axis this build does not know is mapped to none', ": record.association === null ? VIRULENCE_NOT_ASSESSED_WORDS : record.association,", ': record.association === null ? VIRULENCE_NOT_ASSESSED_WORDS : VIRULENCE_ASSOCIATION_WORDS.none,'],
    ['not assessed is worded as none in the block', ": record.association === null ? VIRULENCE_NOT_ASSESSED_WORDS : record.association,", ': VIRULENCE_ASSOCIATION_WORDS.none,'],
    ['a none association makes a statement', "const claims = association === 'supported' || association === 'candidate' || association === 'tested_negative';", "const claims = association !== null;"],
    ['a tested negative is not a statement', "const claims = association === 'supported' || association === 'candidate' || association === 'tested_negative';", "const claims = association === 'supported' || association === 'candidate';"],
    ['the effector chip is drawn on the animal track', "const effectorChip = record.effectorCandidate === true && (track === 'plant' || track === 'both');", 'const effectorChip = record.effectorCandidate === true;'],
    ['the effector chip is drawn when the producer recorded nothing', "const effectorChip = record.effectorCandidate === true && (track === 'plant' || track === 'both');", "const effectorChip = record.effectorCandidate !== false && (track === 'plant' || track === 'both');"],
    ['the effector chip is drawn for a plant gene whatever the producer said', "const effectorChip = record.effectorCandidate === true && (track === 'plant' || track === 'both');", "const effectorChip = track === 'plant' || track === 'both';"],
    ['a gene with only the chip is left out of the column', 'return { state: \'block\', inCell: strong || effectorChip, block };', "return { state: 'block', inCell: strong, block };"],
    ['a gene with no claim is in the cell', 'return { state: \'block\', inCell: strong || effectorChip, block };', "return { state: 'block', inCell: true, block };"],
    ['a candidate at E4 is in the cell', 'return { state: \'block\', inCell: strong || effectorChip, block };', "return { state: 'block', inCell: claims || effectorChip, block };"],
    ['a candidate at any level is strong', "(association === 'candidate' && isLevel(level) && VIRULENCE_CELL_LEVELS.includes(level))", "association === 'candidate'"],
    ['E4 is a level of the cell', "export const VIRULENCE_CELL_LEVELS: readonly EvidenceLevel[] = ['E1', 'E2', 'E3'];", "export const VIRULENCE_CELL_LEVELS: readonly EvidenceLevel[] = ['E1', 'E2', 'E3', 'E4'];"],
    ['the cell names the PHI-base phenotype before the family', 'basisWords: strong ? (record.predictedRole ?? reference) : null,', 'basisWords: strong ? (reference ?? record.predictedRole) : null,'],
    ['a weak claim gets a basis', 'basisWords: strong ? (record.predictedRole ?? reference) : null,', 'basisWords: record.predictedRole ?? reference,'],
    ['a level is shown for a tested negative', "const level = association === 'supported' || association === 'candidate' ? record.associationLevel : null;", 'const level = record.associationLevel;'],
    ['a tested negative loses its evidence-against words', "againstWords: association === 'tested_negative' ? (reference === null ? 'Evidence against: the reference is not recorded.' : `Evidence against: ${reference}`) : null,", 'againstWords: null,'],
    ['a tested negative without a reference is given one', "(reference === null ? 'Evidence against: the reference is not recorded.' : `Evidence against: ${reference}`)", "(reference === null ? 'Evidence against: Magnaporthe oryzae.' : `Evidence against: ${reference}`)"],
    ['the PubMed id is dropped from a reference', "return pubmed === null ? head : head === '' ? `PubMed ${pubmed}` : `${head}, PubMed ${pubmed}`;", 'return head;'],
    ['the species is dropped from a reference', "species === null ? null : `in ${species}`", 'null'],
    ['a tested negative beside a positive row is not said', "alsoTestedNegative: association !== 'tested_negative' && record.conflictsWithTestedNegative === true,", 'alsoTestedNegative: false,'],
    ['a gene without a position is given one', 'cargo: record.cargoElementId === null ? null :', "cargo: record.cargoElementId === null ? { element: 'x', family: null, words: 'Starship element x', assembly: null } :"],
    ['a Starship element is named without its family', "`Starship element ${element}${family === null ? '' : ` (${family})`}`", '`Starship element ${element}`'],
    ['a partial containment is called wholly within', "STARSHIP_CONTAINMENT_WORDS.partial}, ${Math.round(fraction * 100)} %`", "STARSHIP_CONTAINMENT_WORDS.contained}`"],
    ['a partial containment drops its fraction', "STARSHIP_CONTAINMENT_WORDS.partial}, ${Math.round(fraction * 100)} %`", 'STARSHIP_CONTAINMENT_WORDS.partial}`'],
    ['a fraction nobody recorded is invented', ": STARSHIP_CONTAINMENT_WORDS.partial\n        : containment;", ": `${STARSHIP_CONTAINMENT_WORDS.partial}, 0 %`\n        : containment;"],
    ['a containment this build does not know is called wholly within', ": STARSHIP_CONTAINMENT_WORDS.partial\n        : containment;", ': STARSHIP_CONTAINMENT_WORDS.partial\n        : STARSHIP_CONTAINMENT_WORDS.contained;'],
    ['a position with no element is drawn', "if (element === null || containment === null) return { state: 'not_recorded' };", ''],
    ['a Starship position says how the cluster got there', "words: `Lies within ${starshipElementWords(element, family)}, ${containmentWords}.`,", "words: `Lies within ${starshipElementWords(element, family)}, ${containmentWords}: acquired by horizontal transfer.`,"],
    ['a summary with no position is not cargo', 'function starshipCargoView(raw: unknown): StarshipCargoView {\n  if (!isObject(raw)) return { state: \'not_recorded\' };', "function starshipCargoView(raw: unknown): StarshipCargoView {\n  if (!isObject(raw)) raw = { element: 'none', containment: 'none' };"],
    ['a tested-negative row is left out of the rows', ".filter((fact): fact is VirulenceRowFacts => fact !== null);", '.filter((fact): fact is VirulenceRowFacts => fact !== null && !fact.against);'],
    ['the rows that are evidence against come first', "const rank = (fact: VirulenceRowFacts) => (fact.against ? 1 : fact.polarityWords.startsWith('Supports') || fact.polarity === 'positive' ? 0 : 2);", "const rank = (fact: VirulenceRowFacts) => (fact.against ? 0 : 1);"],
    ['a row with no polarity is a positive claim', "polarity === 'positive' ? words.positive : polarity === 'negative' ? words.negative : polarity === 'none' ? words.none : words.notRecorded;", "polarity === 'negative' ? words.negative : polarity === 'none' ? words.none : words.positive;"],
    ['a negative row is not evidence against', "against: kind === 'curated_reference' && polarity === 'negative',", 'against: false,'],
    ['a context-only family is a claim', "familyClass === 'effector_specific' || familyClass === 'virulence_associated' || familyClass === 'context_only' ? words[familyClass] : words.notRecorded;", "familyClass === 'effector_specific' || familyClass === 'virulence_associated' || familyClass === 'context_only' ? words.effector_specific : words.notRecorded;"],
    ['the host context is guessed when the record has none', "const host = text(record.host_context);\n  if (host === null) return { state: 'not_in_dataset' };", "const host = text(record.host_context) ?? 'unknown';"],
    ['the host context is worded otherwise than the launcher', "hostWords: known === null ? host : HOST_CONTEXT_WORDS[known],", "hostWords: host,"],
    ['the reason a tool was not requested is invented', "titleLines.push(`${annotator}: ${VIRULENCE_NOT_REQUESTED_LEAD}${reasons.join('; ')}`);", "titleLines.push(`${annotator}: ${VIRULENCE_NOT_REQUESTED_LEAD}host context undeclared`);"],
    ['a tool the report records no reason for gets one', "if (annotator !== null && reasons.length > 0) titleLines", "if (annotator !== null) titleLines"],
    ['a failed annotator is called not requested', "if (!isObject(entry) || entry.state !== 'not_requested') continue;", "if (!isObject(entry) || entry.state === 'ran') continue;"],
    ['the two tracks are not stated', 'titleLines.push(VIRULENCE_TWO_TRACK_WORDS);', ''],
    ['an open release gate is said closed', "if (gate !== undefined && gate.open === false && text(gate.note) !== null)", "if (gate !== undefined && text(gate.note) !== null)"],
    ['the counts include genes with nothing', ".filter((entry) => entry.genes > 0);\n  return {\n    state: 'recorded',\n    assessed", ".filter((entry) => entry.genes >= 0);\n  return {\n    state: 'recorded',\n    assessed"],
    ['a run with no annotator is called assessed', "assessed: record.status === 'assessed',", 'assessed: true,'],
    ['a virulence block moves the role shown', "const role = text(raw.role) ?? '';\n  const level = text(raw.level) ?? '';", "const role = (virulenceBlockRecord(raw.virulence)?.association === 'candidate' ? 'unknown' : text(raw.role)) ?? '';\n  const level = text(raw.level) ?? '';"],
    ['a virulence block moves the level', "const role = text(raw.role) ?? '';\n  const level = text(raw.level) ?? '';", "const role = text(raw.role) ?? '';\n  const level = virulenceBlockRecord(raw.virulence)?.association === 'candidate' ? 'E5' : text(raw.level) ?? '';"],
    // T695: the resistance track
    ['the clarification is reworded', "They are not antifungal-susceptibility predictions and say nothing about clinical resistance.", "They are susceptibility predictions."],
    ['the clarification is dropped from the heading\'s tooltip', "titleLines: [...(candidates.length === 0 ? [RESISTANCE_NO_CANDIDATE_WORDS] : []), RESISTANCE_CLARIFICATION],", "titleLines: [...(candidates.length === 0 ? [RESISTANCE_NO_CANDIDATE_WORDS] : [])],"],
    ['a candidate is worded as a function', "self_resistance_candidate: 'Duplicated conserved gene in this cluster (self-resistance candidate)',", "self_resistance_candidate: 'Resistance gene of this cluster',"],
    ['a co-location is worded as a candidate', "bgc_colocation: 'Conserved single-copy gene in this cluster',", "bgc_colocation: 'Duplicated conserved gene in this cluster (self-resistance candidate)',"],
    ['a bacterial AMR profile is a resistance gene', "`Matches bacterial AMR profile ${profile} (Resfams; bacterial model set)`", "`Resistance gene: ${profile}`"],
    ['a documented target is a mode of action', "`Configuration documented for ${compound} in ${species}`", "`Mechanism of action: ${compound} in ${species}`"],
    ['the species keeps its strain in the words', "words: targetFamilyWords(compound, speciesBinomial(species)),", "words: targetFamilyWords(compound, species),"],
    ['the species is cut to the genus', ".slice(0, 2).join(' ')", ".slice(0, 1).join(' ')"],
    ['the evidence kind is invented', "evidenceWords: text(entry.evidence_words) ?? '',", "evidenceWords: text(entry.evidence_words) ?? 'resistance shown experimentally',"],
    ['a reference is linked over http', "doiUrl: `https://doi.org/", "doiUrl: `http://doi.org/"],
    ['a PubMed id is not encoded into its record', "pubmedUrl: `https://pubmed.ncbi.nlm.nih.gov/${encodeURIComponent(pmid)}/`,", "pubmedUrl: `https://pubmed.ncbi.nlm.nih.gov/`,"],
    ['a target is shown whatever the panel said', "const target = panel === 'matched' ? targetView(raw.predicted_target) : null;", "const target = targetView(raw.predicted_target);"],
    ['a status this build does not know is a match', "const isPanelStatus = (value: unknown): value is ResistancePanelStatus => value === 'matched' || value === 'no_match' || value === 'not_read';", "const isPanelStatus = (value: unknown): value is ResistancePanelStatus => typeof value === 'string';"],
    ['a candidate with no marker is drawn', "if (locusTag === null || marker === null || total === null || inBgc === null || outside === null) return null;", "if (locusTag === null) return null;"],
    ['a block that is not assessable is read as assessed with none', "if (raw.status === 'not_assessable') {", "if (false) {"],
    ['a state this build does not know is read as assessed', "if (raw.status !== 'assessed') return { state: 'not_recorded' };", ''],
    ['a missing block is read as assessed with none', "function resistanceBlockView(raw: unknown): ResistanceBlockView {\n  if (!isObject(raw)) return { state: 'not_recorded' };", "function resistanceBlockView(raw: unknown): ResistanceBlockView {\n  if (!isObject(raw)) raw = { status: 'assessed' };"],
    ['a code this build does not know is called a single sequence', "RESISTANCE_NOT_ASSESSABLE_CODES[code] ?? code.split('_').join(' ')", "RESISTANCE_NOT_ASSESSABLE_CODES[code] ?? 'single-sequence input'"],
    ['the recorded reason of an undefined test is dropped from the tooltip', "titleLines: [words, ...(reason === null ? [] : [reason]), RESISTANCE_CLARIFICATION] };", "titleLines: [words, RESISTANCE_CLARIFICATION] };"],
    ['an undefined test lists no candidate but is given a count of none', "return { state: 'not_assessable', code, words, reason,", "return { state: 'not_assessable', candidates: [], code, words, reason,"],
    ['a co-location is a statement of the cell', "inCell: record.candidate === true || record.bacterialAmrProfile !== null,", "inCell: record.candidate !== null || record.bacterialAmrProfile !== null,"],
    ['an AMR profile is not a statement of the cell', "inCell: record.candidate === true || record.bacterialAmrProfile !== null,", "inCell: record.candidate === true,"],
    ['the state of an undefined test is a drawer term of every gene', "inDrawer: record.candidate !== null || record.bacterialAmrProfile !== null,", "inDrawer: true,"],
    ['the column is drawn for the drawer\'s genes', "resistanceColumn: column((gene) => geneSelfResistance(gene).inCell),", "resistanceColumn: column((gene) => geneSelfResistance(gene).inDrawer),"],
    ['a gene with no block is read as a candidate', "if (record === null) return { state: 'not_recorded', inCell: false, inDrawer: false };", "if (record === null) return { state: 'block', inCell: true, inDrawer: true, statements: [], candidate: true, buscoModel: null, clusterCandidate: null, copiesWords: null, distanceWords: null, targetFamily: null, amrProfile: null, notAssessable: null, evidenceIds: [], summary: '', method: '', ruleVersion: '' };"],
    ['the cluster\'s record of a gene is the first candidate\'s', "block.candidates.find((candidate) => candidate.locusTag === locusTag) ?? null", "block.candidates[0] ?? null"],
    ['a gene shows the configurations of every family', "(candidate?.target?.families ?? []).filter((entry) => entry.family === record.targetFamily)", "(candidate?.target?.families ?? [])"],
    ['a gene\'s configurations are shown without a matched panel', "if (record.targetFamily !== null && record.targetPanelStatus === 'matched') {", "if (record.targetFamily !== null) {"],
    ['the run says 0 for an undefined test', "valueWords: 'not assessable',", "valueWords: '0',"],
    ['the run says nothing is wrong for an annotator that did not finish', "if (status !== 'assessed') return { state: 'recorded', status: 'not_recorded', valueWords: null,", "if (status !== 'assessed') return { state: 'recorded', status: 'not_recorded', valueWords: '0',"],
    ['the run says no candidate when there are some', "if (genes === 0) titleLines.push(RESISTANCE_NO_CANDIDATE_WORDS);", "if (genes >= 0) titleLines.push(RESISTANCE_NO_CANDIDATE_WORDS);"],
    ['the run does not say no candidate when there is none', "if (genes === 0) titleLines.push(RESISTANCE_NO_CANDIDATE_WORDS);", "if (false) titleLines.push(RESISTANCE_NO_CANDIDATE_WORDS);"],
    ['the run drops the panel that was not read', "if (notRead > 0) titleLines.push(", "if (false) titleLines.push("],
    ['the run drops the clarification', "  titleLines.push(RESISTANCE_CLARIFICATION);\n  return {\n    state: 'recorded',\n    status,", "  return {\n    state: 'recorded',\n    status,"],
    ['the run counts the clusters it assessed as those with a candidate', "valueWords: genes === 0 ? '0' : `${plural(genes, 'candidate gene', 'candidate genes')} in ${plural(clusters, 'cluster', 'clusters')}`,", "valueWords: genes === 0 ? '0' : `${plural(genes, 'candidate gene', 'candidate genes')}`,"],
    ['the run is 0 when it has one candidate', "valueWords: genes === 0 ? '0' :", "valueWords: genes <= 1 ? '0' :"],
    ['a part an annotator left out is not said', "if (!isObject(state) || state.state !== 'ran') continue;", "continue;"],
    ['a failed part is said as not requested', "isObject(part) && part.status === 'not_requested' ? text(part.tool) : null;", "isObject(part) ? text(part.tool) : null;"],
    ['the reason of a left-out part is invented', "if (tool !== null && reason !== null) titleLines.push(`${tool}: ${VIRULENCE_NOT_REQUESTED_LEAD}${reason}`);", "if (tool !== null) titleLines.push(`${tool}: ${VIRULENCE_NOT_REQUESTED_LEAD}host context undeclared`);"],
    ['the host context line is drawn for a dataset that records no run', "const run = virulenceRun(metadata);\n  if (run.state !== 'recorded') return { state: 'not_recorded' };\n  const gate", "const run = virulenceRun(metadata);\n  if (run.state !== 'recorded') return { state: 'recorded', hostContext: 'unknown', hostWords: 'Not declared (default)', titleLines: [] };\n  const gate"],
    ['the host context line is left out for the undeclared default', "const run = virulenceRun(metadata);\n  if (run.state !== 'recorded') return { state: 'not_recorded' };\n  const gate", "const run = virulenceRun(metadata);\n  if (run.state !== 'recorded' || run.hostContext === 'unknown') return { state: 'not_recorded' };\n  const gate"],
    ['the resistance gate is said when it is open', "if (gate.state !== 'closed') return null;\n  const parts", "const parts"],
    ['the resistance gate is said when it is not recorded', "if (gate.state !== 'closed') return null;\n  const parts", "if (gate.state === 'open') return null;\n  const parts"],
    ['the measurements the gate lacks are dropped', "...(gate.missing.length > 0 ? [`measurements not recorded: ${gate.missing.join(', ')}`] : []), ", ""],
    ['what the gate awaits is dropped', ", ...(gate.awaiting.length > 0 ? [`awaiting ${gate.awaiting.join('; ')}`] : [])]", "]"],
    ['the statement of the two tracks is dropped from the host context tooltip', "...(gate === null ? [] : [gate]), VIRULENCE_TWO_TRACK_WORDS],", "...(gate === null ? [] : [gate])],"],
    ['a record with no run is drawn', "if (!isObject(record)) return { state: 'not_in_dataset' };\n  const status = record.status;", "if (!isObject(record)) return { state: 'recorded', status: 'assessed', valueWords: '0', candidateGenes: 0, clusters: 0, titleLines: [] };\n  const status = record.status;"],
    ['a distance is invented for a record that gives none', "distance === null\n        ? null\n        :", "distance === null\n        ? '0 bp from the nearer boundary'\n        :"],
    ['the core extent is claimed when the record does not say', "coreWords: core === null ? null : core ? 'Inside the core extent' : 'Outside the core extent',", "coreWords: core ? 'Inside the core extent' : 'Outside the core extent',"],
    ['the copies outside are counted as the copies in the cluster', "${inBgc.toLocaleString('en-US')} in this cluster, ${outside.toLocaleString('en-US')} outside every BGC", "${outside.toLocaleString('en-US')} in this cluster, ${inBgc.toLocaleString('en-US')} outside every BGC"],
    ['the level of a candidate is the strongest', "const level = isLevel(raw.level) ? raw.level : null;\n  const distance", "const level: EvidenceLevel | null = 'E1';\n  const distance"],
  ];
  for (const [name, from, to] of MUTANTS) {
    it(`fails when ${name}`, async () => {
      const mutant = await load(from, to);
      let noticed;
      try {
        noticed = battery(mutant).length > 0;
      } catch {
        noticed = true; // a mutant that breaks the battery's own reads is noticed too
      }
      assert.ok(noticed, `the battery did not notice: ${name}`);
    });
  }
});
