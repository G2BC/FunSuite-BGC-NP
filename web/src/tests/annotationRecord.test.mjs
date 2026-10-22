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
//      T280's tree) and of a run of the same tree with no annotator (`annotationRecord.records.json`), each view checked against a
//      hand-written table, and every gene's role words checked against the summary reconciliation itself wrote for it;
//   3. against mutants: each rule is changed in a copy of the module, and the battery must notice.

const here = path.dirname(fileURLToPath(import.meta.url));
const webDir = path.resolve(here, '..', '..');
const repoRoot = path.resolve(webDir, '..');
const read = (...parts) => fs.readFileSync(path.join(repoRoot, ...parts), 'utf-8');
const vocabText = read('src', 'funsuite_bgc_np', 'annotation_vocab.yaml');
const reconcileText = read('src', 'funsuite_bgc_np', 'bgc_annotate', 'reconcile.py');
const classMapText = read('src', 'funsuite_bgc_np', 'resources', 'annotation_class_map.yaml');
const spec = read('docs', 'bgc_annotate.md');
const FIXTURE = JSON.parse(fs.readFileSync(path.join(here, 'annotationRecord.records.json'), 'utf-8'));
const clone = (value) => JSON.parse(JSON.stringify(value));
const bgcOf = (id) => {
  const bgc = FIXTURE.bgcs.find((b) => b.consolidated_id === id);
  assert.ok(bgc, `the fixture holds ${id}`);
  return clone(bgc);
};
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
    const section = specBetween('### 4.4 Integrity (T277)', '### 4.5');
    for (const value of integrity.keys()) {
      const paren = section.match(new RegExp(`\`${value}\` \\(([^)]*)\\)`));
      assert.ok(paren, `spec §4.4 explains ${value}`);
      assert.strictEqual(m.INTEGRITY_MEANINGS[value], paren[1].split(';')[0].trim(), `${value} meaning`);
    }
    assert.ok(section.replace(/`/g, '').includes(m.DEGRADED_NOTE), 'the degraded caution is spec §4.4\'s sentence');
  }],
  ['the flags and the rule that sets each are the vocabulary\'s; the policy titles are spec §6.2\'s', (m) => {
    const flags = vocabSection('flags');
    assert.deepStrictEqual([...m.FLAG_NAMES], [...flags.keys()]);
    for (const [flag, entry] of flags) assert.strictEqual(m.FLAG_SET_BY[flag], entry.set_by, `${flag} set by`);
    const policies = specBetween('### 6.2 The policies', '## 7. Declared overlaps');
    const titles = [...policies.matchAll(/- \*\*(P\d+) ([^*]+?)\.?\*\*/g)].map((x) => [x[1], x[2]]);
    assert.strictEqual(titles.length, 16, 'spec §6.2 lists P1 to P16');
    assert.deepStrictEqual(Object.entries(m.POLICY_TITLES), titles);
  }],
  ['the evidence classes and ECO terms, the annotators and reconciliation are the vocabulary\'s', (m) => {
    const classes = vocabSection('evidence_classes');
    assert.deepStrictEqual(Object.keys(m.EVIDENCE_CLASS_ECO), [...classes.keys()]);
    for (const [name, entry] of classes) assert.deepStrictEqual(m.EVIDENCE_CLASS_ECO[name], { id: entry.eco_id, label: entry.eco_label }, name);
    const annotators = vocabSection('annotators');
    const reconcilers = [...annotators].filter(([, entry]) => entry.reconciliation === true).map(([name]) => name);
    assert.deepStrictEqual(reconcilers, [m.RECONCILE_ANNOTATOR]);
    assert.deepStrictEqual([...m.ANNOTATORS], [...annotators.keys()].filter((name) => name !== m.RECONCILE_ANNOTATOR));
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
    assert.strictEqual(m.GENE_ROWS_NOT_SENT, "A gene's evidence rows are not sent to this page: they are in bgc_annotate/evidence/<annotator>.tsv of the sample's results, one row per feature, under these evidence ids.");
    assert.strictEqual(m.CONTEXT_ROWS_NOT_IN_DATASET, "The loaded dataset does not carry this cluster's BGC-level evidence rows: they are in bgc_annotate/evidence/<annotator>.bgc.tsv of the sample's results.");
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
    // T339: the opt-in cupp was not asked for in the run the records come from, so the cluster says it did not run
    assert.deepStrictEqual(s.annotatorsNotRun, ['cupp']);
    assert.strictEqual(s.method, 'funsuite-heuristic:annotation-reconcile');
    assert.strictEqual(s.contextRows.state, 'rows');
    assert.strictEqual(s.contextRows.total, 3);
    assert.deepStrictEqual(s.contextRows.groups.map((g) => `${g.annotator}/${g.featureType}:${g.rows.length}`), [
      'context_ingest/corefinder_product_class:1',
      'context_ingest/funbgcs_similar_bgc:1',
      'context_ingest/gcf_membership:1',
    ]);
    assert.deepStrictEqual(s.contextRows.groups[1].rows[0], {
      evidenceId: 'fefdd038cfa912c1aa58',
      annotator: 'context_ingest',
      tool: 'funbgcex',
      toolVersion: '1.0.1',
      method: 'upstream:funbgcex@1.0.1',
      database: 'FunBGCs funbgcex-1.0.1',
      featureType: 'funbgcs_similar_bgc',
      featureId: 'FunBGCs:FBGC00814',
      label: s.contextRows.groups[1].rows[0].label,
      levelHint: 'E4',
      levelHintName: 'ML, structural or heuristic only',
      evidenceClass: 'imported_tool_output',
      ecoId: 'ECO:0000313',
      position: null,
      score: '5.1 (funbgcex_similarity_score)',
    });
  }],
  ['BGC_002 says its tailoring profile by the class map\'s words', (m) => {
    const s = m.bgcAnnotation(bgcOf('BGC_002_NC_007199.1')).summary;
    assert.deepStrictEqual(s.tailoring, [{ classId: 'ustya_family_oxidase', word: 'UstYa-family (DUF3328) oxidase', count: 1 }]);
    assert.deepStrictEqual(s.tfFamilies, { state: 'none' });
    assert.deepStrictEqual(s.integrity, { state: 'fraction', fraction: 1, parts: { competent: 1, assessed: 1 } });
  }],
  ['BGC_001\'s rows on the genome say where they are, with the score\'s kind', (m) => {
    const s = m.bgcAnnotation(bgcOf('BGC_001_NC_007199.1')).summary;
    // The records predate T370, which stopped writing antiSMASH's TFBS hits (decision 42: every PWM is bacterial; the
    // vocabulary keeps `antismash_tfbs` retired): a report written before still carries the rows and they render as recorded.
    const tfbs = s.contextRows.groups.find((g) => g.featureType === 'antismash_tfbs');
    const dasr = tfbs.rows.find((r) => r.featureId === 'DasR(+)');
    assert.strictEqual(dasr.position, '131,871–131,886 on the genome');
    assert.strictEqual(dasr.score, '20.83 (pwm_score)');
    assert.strictEqual(dasr.levelHint, 'E5');
    assert.strictEqual(dasr.database, null);
    const blast = s.contextRows.groups.find((g) => g.featureType === 'antismash_clusterblast').rows[0];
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
      ['other_enzymatic', 'Other enzymatic', 'E1', 'Characterized reference, integrity competent', 'plp_dependent_enzyme', "pyridoxal 5'-phosphate-dependent enzyme", 'EC 2.3.1.50', ['EC:2.3.1.50']],
    );
    assert.deepStrictEqual(g.integrity, { state: 'value', value: { status: 'competent', word: 'competent', meaning: 'every essential residue present', assessed: true, degraded: false } });
    assert.deepStrictEqual(g.localization, { state: 'value', value: 'Endoplasmic reticulum' });
    assert.deepStrictEqual(g.tmCount, { state: 'value', value: 0 });
    assert.deepStrictEqual([g.flags, g.conflicts, g.evidenceIds.length, g.searched, g.notSearched, g.notRun], [[], [], 6, ALL_ANNOTATORS, [], ['cupp']]);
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
    assert.deepStrictEqual(truncated.integrity.value, { status: 'truncated_model', word: 'truncated model', meaning: 'the alignment covers less than 70 % of the model', assessed: true, degraded: false });

    const b8 = bgcOf('BGC_008_NC_007199.1');
    const conflicted = m.geneAnnotation(geneOf(b8, 'AFUA_6G12050'), b8).gene;
    assert.deepStrictEqual(conflicted.conflicts.map((c) => [c.policy, c.policyWords]), [['P1', 'P1: Sequence similarity is family evidence'], ['P10', 'P10: Core calls']]);
    assert.deepStrictEqual(conflicted.conflicts.map((c) => c.note), geneOf(b8, 'AFUA_6G12050').annotation.conflicts.map((c) => c.note));
    assert.deepStrictEqual(conflicted.conflicts[0].evidenceIds, geneOf(b8, 'AFUA_6G12050').annotation.conflicts[0].evidence_ids);

    const b9 = bgcOf('BGC_009_NC_007199.1');
    const degraded = m.geneAnnotation(geneOf(b9, 'AFUA_6G13970'), b9).gene;
    assert.deepStrictEqual(degraded.integrity.value, { status: 'degraded', word: 'degraded', meaning: 'at least one essential residue lost', assessed: true, degraded: true });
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
  ['BGC-level rows absent from the dataset differ from rows recorded as none', (m) => {
    const bgc = bgcOf('BGC_005_NC_007199.1');
    delete bgc.annotation.context_rows;
    assert.deepStrictEqual(m.bgcAnnotation(bgc).summary.contextRows, { state: 'not_in_dataset', note: m.CONTEXT_ROWS_NOT_IN_DATASET });
    bgc.annotation.context_rows = null;
    assert.deepStrictEqual(m.bgcAnnotation(bgc).summary.contextRows, { state: 'not_in_dataset', note: m.CONTEXT_ROWS_NOT_IN_DATASET });
    bgc.annotation.context_rows = {};
    assert.deepStrictEqual(m.bgcAnnotation(bgc).summary.contextRows, { state: 'none', note: m.CONTEXT_ROWS_NONE });
  }],
  ['the groups follow the vocabulary\'s order of the annotators, not the alphabet', (m) => {
    const bgc = bgcOf('BGC_005_NC_007199.1');
    const [id, row] = Object.entries(bgc.annotation.context_rows)[0];
    bgc.annotation.context_rows[`${id}x`] = { ...row, evidence_id: `${id}x`, annotator: 'interproscan_ingest', feature_type: 'domain' };
    const groups = m.bgcAnnotation(bgc).summary.contextRows.groups.map((g) => g.annotator);
    assert.deepStrictEqual(groups, ['interproscan_ingest', 'context_ingest', 'context_ingest', 'context_ingest']);
  }],
  ['a list one annotator fills is "not run" without it and "none" when it ran and found none', (m) => {
    const bgc = bgcOf('BGC_005_NC_007199.1');
    bgc.annotation.tools_run = bgc.annotation.tools_run.filter((name) => !['transcription_factors', 'tcdb', 'catalytic_integrity'].includes(name));
    const s = m.bgcAnnotation(bgc).summary;
    assert.deepStrictEqual(s.tfFamilies, { state: 'not_run', annotator: 'transcription_factors' });
    assert.deepStrictEqual(s.tcFamilies, { state: 'not_run', annotator: 'tcdb' });
    assert.deepStrictEqual(s.integrity, { state: 'not_run' });
    assert.deepStrictEqual(s.annotatorsNotRun, ['cupp', 'tcdb', 'transcription_factors', 'catalytic_integrity']);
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
    assert.deepStrictEqual([g.integrity, g.localization, g.tmCount], [{ state: 'none' }, { state: 'none' }, { state: 'none' }]);
    gene.annotation.tools_run = gene.annotation.tools_run.filter((name) => !['catalytic_integrity', 'localization'].includes(name));
    g = m.geneAnnotation(gene, bgc).gene;
    assert.deepStrictEqual(g.integrity, { state: 'not_run', annotator: 'catalytic_integrity' });
    assert.deepStrictEqual(g.localization, { state: 'not_run', annotator: 'localization' });
    assert.deepStrictEqual(g.tmCount, { state: 'not_run', annotator: 'localization' });
    assert.deepStrictEqual(g.notSearched, ['catalytic_integrity', 'localization']);
    assert.deepStrictEqual(g.notRun, ['cupp']);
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
  ['a gene\'s evidence ids are split into the rows the dataset holds and the ids it does not', (m) => {
    const s = m.bgcAnnotation(bgcOf('BGC_005_NC_007199.1')).summary;
    const split = m.evidenceRowsOf(['fefdd038cfa912c1aa58', 'not-in-the-dataset'], s.contextRows);
    assert.deepStrictEqual(split.shown.map((r) => r.evidenceId), ['fefdd038cfa912c1aa58']);
    assert.deepStrictEqual(split.notSent, ['not-in-the-dataset']);
    assert.deepStrictEqual(m.evidenceRowsOf(['a'], { state: 'none', note: '' }), { shown: [], notSent: ['a'] });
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
    assert.strictEqual(m.overviewWords(view.counts), `${bgcs.length} clusters: ${bgcs.length} with a summary.`);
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
    assert.strictEqual(m.overviewWords({ clusters: 2, annotated: 0, noAnnotator: 0, notInDataset: 2 }), '2 clusters: 0 with a summary, 2 with no summary in the loaded dataset.');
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
    assert.strictEqual(m.overviewWords(view.counts), '3 clusters: 1 with a summary, 1 from a run that ran no annotator, 1 with no summary in the loaded dataset.');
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
    assert.strictEqual(m.overviewWords({ clusters: 1, annotated: 1, noAnnotator: 0, notInDataset: 0 }), '1 cluster: 1 with a summary.');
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

const ALL = [...MIRRORS, ...SENTENCES, ...REAL, ...EDGES, ...OVERVIEW];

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

describe('Real BGC Annotate records read as the tab shows them (T281)', () => {
  for (const [name, check] of REAL) it(name, () => check(record));
});

describe('What is not in a record is said, never filled in (T281)', () => {
  for (const [name, check] of EDGES) it(name, () => check(record));
});

describe('The step page lists one row per cluster, in the BGC page\'s words (T351)', () => {
  for (const [name, check] of OVERVIEW) it(name, () => check(record));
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
    assert.strictEqual(g.defaultColourMode(bgcOf('BGC_005_NC_007199.1')), 'role');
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
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'funsuite-annotation-'));
  after(() => fs.rmSync(dir, { recursive: true, force: true }));
  let n = 0;
  const load = async (from, to) => {
    assert.ok(source.includes(from), `mutation anchor missing: ${from} (utils/annotationRecord.ts no longer has this shape)`);
    const file = path.join(dir, `mutant-${n++}.ts`);
    fs.writeFileSync(file, source.replace(from, to).replace("from './steps.ts'", `from '${steps}'`));
    return import(pathToFileURL(file).href);
  };

  it('the module itself passes the battery', () => {
    assert.deepStrictEqual(battery(record), []);
  });

  const MUTANTS = [
    ['a role is worded otherwise than the summaries', "unknown_conserved: 'Unknown, conserved',", "unknown_conserved: 'Unknown (conserved)',"],
    ['a level is named otherwise', "E5: 'Nothing informative',", "E5: 'No evidence',"],
    ['a role means something else', "transport: 'moves the product or an intermediate',", "transport: 'a transporter',"],
    ['an integrity value means something else', "truncated_model: 'the alignment covers less than 70 % of the model',", "truncated_model: 'a partial alignment',"],
    ['a policy has another title', "P13: 'Membership support',", "P13: 'Weak membership',"],
    ['a class has another label', "cytochrome_p450: 'cytochrome P450',", "cytochrome_p450: 'P450',"],
    ['an annotator is left out', "  'p450',\n];", '];'],
    ['a run with no annotator reads as annotated', 'if (run.length === 0) return {', 'if (false) return {'],
    ['rows absent from the dataset read as none', "if (!('context_rows' in summary) || summary.context_rows === undefined || summary.context_rows === null) {\n    return { state: 'not_in_dataset', note: CONTEXT_ROWS_NOT_IN_DATASET };", "if (!('context_rows' in summary) || summary.context_rows === undefined || summary.context_rows === null) {\n    return { state: 'none', note: CONTEXT_ROWS_NONE };"],
    ['no rows read as absent', "if (rows.length === 0) return { state: 'none', note: CONTEXT_ROWS_NONE };", "if (rows.length === 0) return { state: 'not_in_dataset', note: CONTEXT_ROWS_NOT_IN_DATASET };"],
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
    ['an id with no row in the dataset is dropped', 'if (row) shown.push(row);\n    else notSent.push(id);', 'if (row) shown.push(row);'],
    ['a row on the genome says the protein', "qualifiers.coord_system === 'genome' || text(row.locus_tag) === null", 'false'],
    ['the score loses its kind', "${text(row.score_kind) ? ` (${row.score_kind})` : ''}", ''],
    ['the database loses its release', 'database: dbName ? (dbVersion ? `${dbName} ${dbVersion}` : dbName) : null,', 'database: dbName,'],
    ['the overview calls a sample with no summary by the cluster\'s sentence', "return { state: 'not_in_dataset', note: ANNOTATION_NONE_IN_DATASET, counts };", "return { state: 'not_in_dataset', note: ANNOTATION_NOT_IN_DATASET, counts };"],
    ['the overview calls a sample with no annotator by the cluster\'s sentence', "note: ANNOTATION_NO_ANNOTATOR_ANY, counts }", "note: ANNOTATION_NO_ANNOTATOR, counts }"],
    ['the overview lists a sample with no summary as rows', 'if (rows.length > 0 && counts.notInDataset === rows.length) return', 'if (false) return'],
    ['the overview lists a sample with no annotator as rows', 'if (rows.length > 0 && counts.noAnnotator === rows.length) return', 'if (false) return'],
    ['the overview hides a mix of the two states without a summary', 'counts.noAnnotator === rows.length', 'counts.noAnnotator + counts.notInDataset === rows.length'],
    ['the overview drops a cluster without a summary', 'const rows: OverviewRow[] = bgcs.map((bgc) => {', 'const rows: OverviewRow[] = bgcs.filter((bgc) => bgcAnnotation(bgc).state === \'annotated\').map((bgc) => {'],
    ['the overview takes a method from a cluster without a summary', 'const summaries = rows.flatMap((row) => (row.state === \'annotated\' ? [row.summary] : []));', 'const summaries = rows.flatMap((row) => (row.state === \'annotated\' ? [row.summary] : [{ method: \'funsuite-heuristic:invented\' } as never]));'],
    ['the overview invents a class', "consensusClass: text(bgc.consensus_class) ?? ''", "consensusClass: text(bgc.consensus_class) ?? 'Unknown'"],
    ['the overview lists a method twice', 'const methods = [...new Set(summaries.map((summary) => summary.method).filter((method) => method !== \'\'))];', 'const methods = summaries.map((summary) => summary.method).filter((method) => method !== \'\');'],
    ['the overview words a state with none', 'if (counts.noAnnotator > 0) parts.push', 'if (counts.noAnnotator >= 0) parts.push'],
    ['the overview words one cluster in the plural', "counts.clusters === 1 ? 'cluster' : 'clusters'", "'clusters'"],
    ['the sample\'s no-annotator sentence stops saying it is no finding', 'every gene of every cluster the role Unknown at level E5 with no annotator run on it. That is the absence of an annotation, not a finding.', 'every gene of every cluster the role Unknown at level E5 with no annotator run on it.'],
    ['the no-annotator sentence stops saying it is no finding', ' That is the absence of an annotation, not a finding.', ''],
    ['the rows-not-sent sentence names no file', 'they are in bgc_annotate/evidence/<annotator>.tsv of the sample\'s results, ', ''],
    ['the flag set-by is lost', 'const setBy = isFlag(flag) ? FLAG_SET_BY[flag] : null;', 'const setBy = null;'],
    ['the no-translation reason is lost', "noTranslation: flags.find((flag) => flag.flag === 'no_usable_translation')?.reason ?? null,", 'noTranslation: null,'],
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
