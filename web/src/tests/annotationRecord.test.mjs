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
const spec = read('docs', 'bgc_annotate.md');
const FIXTURE = JSON.parse(fs.readFileSync(path.join(here, 'annotationRecord.records.json'), 'utf-8'));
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
    assert.strictEqual(m.GENE_NOT_IN_SUMMARY, "BGC Annotate's summary of this cluster does not list this gene: its report was written for another BGC Mining result. Re-run BGC Annotate on this sample.");
    assert.strictEqual(m.GENE_ROWS_NOT_SENT, "A gene's evidence rows are not sent to this page: they are in bgc_annotate/evidence/<annotator>.tsv of the sample's results, one row per feature, under these evidence ids.");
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
    // T339: the opt-in cupp was not asked for in the run the records come from, so the cluster says it did not run
    assert.deepStrictEqual(s.annotatorsNotRun, ['cupp']);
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
    const rows = rowsOf(m, 'BGC_005_NC_007199.1');
    const split = m.evidenceRowsOf(['fefdd038cfa912c1aa58', 'not-in-the-dataset'], rows);
    assert.deepStrictEqual(split.shown.map((r) => r.evidenceId), ['fefdd038cfa912c1aa58']);
    assert.deepStrictEqual(split.notSent, ['not-in-the-dataset']);
    for (const view of [{ state: 'none', note: '' }, m.CONTEXT_ROWS_LOADING_VIEW, m.CONTEXT_ROWS_NOT_SERVED_VIEW, m.contextRowsFailed('no')]) {
      assert.deepStrictEqual(m.evidenceRowsOf(['a'], view), { shown: [], notSent: ['a'] });
    }
  }],
];

const ALL = [...MIRRORS, ...SENTENCES, ...REAL, ...EDGES];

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
    ['an id with no row in the dataset is dropped', 'if (row) shown.push(row);\n    else notSent.push(id);', 'if (row) shown.push(row);'],
    ['a row on the genome says the protein', "qualifiers.coord_system === 'genome' || text(row.locus_tag) === null", 'false'],
    ['the score loses its kind', "${text(row.score_kind) ? ` (${row.score_kind})` : ''}", ''],
    ['the database loses its release', 'database: dbName ? (dbVersion ? `${dbName} ${dbVersion}` : dbName) : null,', 'database: dbName,'],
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
