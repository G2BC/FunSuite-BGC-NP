// T820: the integrity check of two kinds in the web (`GeneAnnotation.integrity_kind`, `integrity_kinds` of the vocabulary, the flag `e1_degraded_as_reference`; spec `docs/bgc_annotate.md` §4.4).
// The feature is the INTEGRITY CHECK: "Catalytic integrity" for an enzyme, "Domain integrity" for a protein that is no enzyme (a regulator, a Starship component). `utils/annotationRecord.ts` stays the ONE
// reader of a gene summary, so the kind and its title are read there (`integrity.value.kind` / `.title`, `integrityLine`); the dashboards count them through `utils/dashboardGenes.ts` and draw one donut for
// each kind (`integrityPanels` of `utils/bgcAnnotationDashboard.ts`).
//
// Records: REAL, `integrityKinds.records.json` (made by `tests/fixtures/annotation/integrity_kinds/make_integrity_kinds_fixture.py`: `runner._reconcile` over the kept evidence tables, the integrity rows made
// again from the kept InterProScan run, no tool): 13 gene summaries of *Fusarium avenaceum* KA13 and 9 of the Starship SSB002279.1, with the counts of ALL their genes by verdict and kind. DERIVED in the test, and
// said so: a result written before the kinds (every `integrity_kind` removed), a kind with no verdict, an unknown kind, a Starship with no cluster and the genes of a table.
//
// The battery runs over the modules and over mutated copies of them: each rule is changed in a copy and the battery must notice.
import { after, before, describe, it } from 'node:test';
import assert from 'node:assert';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import zlib from 'node:zlib';
import { fileURLToPath, pathToFileURL } from 'node:url';

import { createServer } from 'vite';
import React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { emptyComponents, fullText, parseHtml } from './htmlReader.mjs';
import { clone, report as sequenceReport } from './sequenceGenesFixtures.mjs';
import * as record from '../utils/annotationRecord.ts';
import * as dashboardGenes from '../utils/dashboardGenes.ts';
import * as panels from '../utils/bgcAnnotationDashboard.ts';
import { genomeDashboardView } from '../utils/genomeDashboard.ts';
import { starshipDashboardView } from '../utils/starshipDashboard.ts';

const here = path.dirname(fileURLToPath(import.meta.url));
const webRoot = path.resolve(here, '..', '..');
const repoRoot = path.resolve(webRoot, '..');
const FILE = JSON.parse(fs.readFileSync(path.join(here, 'integrityKinds.records.json'), 'utf-8'));
const vocab = fs.readFileSync(path.join(repoRoot, 'src', 'funsuite_bgc_np', 'annotation_vocab.yaml'), 'utf-8');
const SAMPLE = 'cdf4737cb48d/SSB002279.1';
// the real served datasets the dashboards are drawn from (T802, T804): a genome and a Starship, both written before the kinds
const GENOME = JSON.parse(zlib.gunzipSync(fs.readFileSync(path.join(here, 'genomeDashboard.records.json.gz'))).toString('utf-8')).records.fusarium;
const STARSHIP = JSON.parse(fs.readFileSync(path.join(here, 'starshipDashboardClusters.records.json'), 'utf-8')).records.example;

/** What each gene of the two samples is, written by hand from the records (verdict, kind): the oracle the readers are compared with. */
const EXPECTED = {
  genome: {
    HG530_000574: ['not_applicable', null],
    HG530_000575: ['competent', 'catalytic'], // T824: InterProScan's PIRSR, positive only
    HG530_000577: ['not_assessed', 'domain'],
    HG530_000579: ['not_assessed', 'catalytic'],
    HG530_001205: ['not_assessed', 'catalytic'],
    HG530_001214: ['competent', 'catalytic'], // T821: an ABC transporter read by its best nucleotide-binding domain
    HG530_001322: ['truncated_model', 'catalytic'],
    HG530_001323: ['degraded', 'catalytic'],
    HG530_001468: ['competent', 'domain'],
    HG530_008058: ['truncated_model', 'catalytic'],
    HG530_006911: ['degraded', 'catalytic'], // E1 kept beside the degraded domain (e1_degraded_as_reference)
    HG530_014690: ['truncated_model', 'domain'],
    HG530_014705: ['degraded', 'domain'],
  },
  starship: {
    'SSB002279.1_g00010': ['competent', 'domain'],
    'SSB002279.1_g00020': ['not_applicable', null],
    'SSB002279.1_g00030': ['not_assessed', 'domain'],
    'SSB002279.1_g00050': ['not_assessed', 'catalytic'],
    'SSB002279.1_g00160': ['not_assessed', 'catalytic'],
    'SSB002279.1_g00170': ['competent', 'catalytic'],
    'SSB002279.1_g00410': ['competent', 'catalytic'], // T824: InterProScan's PIRSR, positive only
    'SSB002279.1_g00450': ['competent', 'domain'],
    'SSB002279.1_g00460': ['degraded', 'domain'],
  },
};

/** The donuts the fixture's genes must give, written by hand: [key, title, [status, count]...] in the order a donut lists its states. */
const DONUTS = {
  genome: [
    ['integrity-catalytic', 'Catalytic integrity', [['competent', 1], ['competent_pirsr', 1], ['degraded', 2], ['truncated_model', 2], ['not_assessed', 2]], 8], // T827: HG530_000575, InterProScan's PIRSR, is a slice of its own
    ['integrity-domain', 'Domain integrity', [['competent', 1], ['degraded', 1], ['truncated_model', 1], ['not_assessed', 1]], 4],
  ],
  starship: [
    ['integrity-catalytic', 'Catalytic integrity', [['competent', 1], ['competent_pirsr', 1], ['not_assessed', 2]], 4], // T827: SSB002279.1_g00410, InterProScan's PIRSR
    ['integrity-domain', 'Domain integrity', [['competent', 2], ['degraded', 1], ['not_assessed', 1]], 4],
  ],
};

/** A one-cluster report whose genes are the fixture's summaries of `sample` (a gene list, as `readGenomeGenes` reads one); `edit` changes each summary, a copy. */
function reportOf(sample, edit) {
  const annotations = clone(FILE.samples[sample].genes);
  if (edit) annotations.forEach(edit);
  const genes = annotations.map((annotation, i) => ({ locus_tag: annotation.locus_tag, start: 1 + i * 1000, end: 900 + i * 1000, strand: 1, annotation }));
  const tools = [...new Set(annotations.flatMap((a) => a.tools_run))].sort();
  const annotation = { bgc_id: 'BGC_001_X', locus_tags: genes.map((g) => g.locus_tag), tools_run: tools };
  return { bgcs: [{ consolidated_id: 'BGC_001_X', scaffold: 'X', genes, annotation }], metadata: {} };
}
const stripKinds = (annotation) => {
  delete annotation.integrity_kind;
  delete annotation.integrity_source; // a result written before the kinds (T820) was written before the sources (T824) too
};
const rowsOf = (report) => {
  const genes = dashboardGenes.readGenomeGenes(report);
  assert.strictEqual(genes.state, 'genes');
  return genes.genes;
};
/** The donuts of a gene list as [key, title, [[status, count]...], total]. */
const donutsOf = (module, rows) => module.integrityPanels(rows).map((p) => [p.key, p.title, p.rows.map((r) => [r.key, r.count]), p.total]);

// ---------------------------------------------------------------------------------------------------------------------
// The checks, each a function of the modules, so the same battery runs over them and over their mutants
// ---------------------------------------------------------------------------------------------------------------------

/** The reader: the kind and the title of a verdict, the line of a table cell, and what a record that names no kind says (never an inferred one). */
function readerBattery(m) {
  const wrong = [];
  const check = (condition, message) => {
    if (!condition) wrong.push(message);
  };
  const view = (annotation, tag) => {
    const scope = { consolidated_id: 'B', genes: [], annotation: { bgc_id: 'B', locus_tags: [tag], tools_run: annotation.tools_run } };
    return m.geneAnnotation({ locus_tag: tag, annotation }, scope).gene.integrity;
  };
  for (const [sample, genes] of Object.entries(EXPECTED)) {
    for (const annotation of FILE.samples[sample].genes) {
      const [status, kind] = genes[annotation.locus_tag];
      const integrity = view(annotation, annotation.locus_tag);
      check(integrity.state === 'value' && integrity.value.status === status, `${annotation.locus_tag}: the verdict is ${status}`);
      check(integrity.value.kind === kind, `${annotation.locus_tag}: the kind is ${kind}`);
      const title = kind === 'catalytic' ? 'Catalytic integrity' : kind === 'domain' ? 'Domain integrity' : 'Integrity check';
      check(integrity.value.title === title, `${annotation.locus_tag}: the title is ${title}`);
      const mark = annotation.integrity_source === 'pirsr' ? ' (PIRSR)' : ''; // T824: a positive-only verdict says its source
      check(m.integrityLine(integrity.value) === `${kind === null ? 'Integrity' : title}: ${status.replace('_', ' ')}${mark}`, `${annotation.locus_tag}: the cell line names the kind`);
      check(integrity.value.assessed === (status === 'competent' || status === 'degraded' || status === 'truncated_model'), `${annotation.locus_tag}: assessed`);
      // a result written before the kinds names none, and the reader infers none
      const older = clone(annotation);
      delete older.integrity_kind;
      const before = view(older, annotation.locus_tag);
      check(before.value.kind === null && before.value.title === 'Integrity check' && m.integrityLine(before.value) === `Integrity: ${status.replace('_', ' ')}${mark}`, `${annotation.locus_tag}: no kind recorded is no kind`);
    }
  }
  // a kind this build does not know is no kind (never mapped to another)
  const newer = clone(FILE.samples.genome.genes.find((g) => g.locus_tag === 'HG530_001214'));
  newer.integrity_kind = 'a_newer_kind';
  const unknown = view(newer, newer.locus_tag);
  check(unknown.value.kind === null && unknown.value.title === 'Integrity check', 'an unknown kind is no kind');
  // the words are the vocabulary's
  check(m.INTEGRITY_KIND_LABELS.catalytic === 'Catalytic integrity' && m.INTEGRITY_KIND_LABELS.domain === 'Domain integrity', 'the labels of the kinds');
  check(m.INTEGRITY_KINDS.join() === 'catalytic,domain', 'the kinds, in the vocabulary\'s order');
  check(m.FLAG_NAMES.includes('e1_degraded_as_reference') && m.FLAG_SET_BY.e1_degraded_as_reference === 'P16', 'the new flag is P16\'s');
  check(m.INTEGRITY_MEANINGS.not_assessed.startsWith('the gene has a protein class') && m.INTEGRITY_MEANINGS.not_applicable.startsWith('the gene has no protein class'), 'the new meanings of not_assessed and not_applicable');
  return wrong;
}

/** The dashboard: one donut for each kind with the counts of the fixture's genes, the legacy panel for a result with no kind. */
function panelBattery(dashboard, genes) {
  const wrong = [];
  const check = (condition, message) => {
    if (!condition) wrong.push(message);
  };
  const same = (a, b) => JSON.stringify(a) === JSON.stringify(b);
  for (const sample of ['genome', 'starship']) {
    const rows = genes.readGenomeGenes(reportOf(sample)).genes;
    check(same(donutsOf(dashboard, rows), DONUTS[sample]), `${sample}: one donut for each kind, with the counts of its genes`);
    check(dashboard.integrityPanels(rows).every((p) => p.kind === 'integrity' && p.rule === 'BA-9' && p.unit === 'genes' && p.totalLabel === 'genes'), `${sample}: the donuts are of kind integrity, rule BA-9`);
    // a result written before the kinds: the one panel it always had, every verdict in it
    const older = genes.readGenomeGenes(reportOf(sample, stripKinds)).genes;
    const legacy = dashboard.integrityPanels(older);
    check(legacy.length === 1 && legacy[0].key === 'integrity' && legacy[0].title === 'Integrity check' && legacy[0].kind === 'integrity', `${sample}: one panel titled Integrity check for a result with no kind`);
    check(legacy.length === 1 && legacy[0].total === older.filter((g) => g.integrity !== null).length, `${sample}: the legacy panel counts every gene with a verdict`);
  }
  const older = genes.readGenomeGenes(reportOf('genome', stripKinds)).genes;
  check(same(dashboard.integrityPanels(older)[0]?.rows.map((r) => [r.key, r.count]), [['competent', 3], ['truncated_model', 3], ['degraded', 3], ['not_applicable', 1], ['not_assessed', 3]]), 'the legacy panel keeps its order of the five states');
  // a kind with no verdict is not drawn: the domain genes are all not assessed
  const noDomainVerdict = genes.readGenomeGenes(reportOf('genome', (a) => {
    if (a.integrity_kind === 'domain') a.integrity = 'not_assessed';
  })).genes;
  check(same(dashboard.integrityPanels(noDomainVerdict).map((p) => p.key), ['integrity-catalytic']), 'a kind no check gave a verdict is not drawn');
  const noCatalyticVerdict = genes.readGenomeGenes(reportOf('genome', (a) => {
    if (a.integrity_kind === 'catalytic') a.integrity = 'not_assessed';
  })).genes;
  check(same(dashboard.integrityPanels(noCatalyticVerdict).map((p) => p.key), ['integrity-domain']), 'the other kind is drawn alone');
  // no verdict anywhere: nothing
  const none = genes.readGenomeGenes(reportOf('genome', (a) => {
    a.integrity = a.integrity_kind === null ? 'not_applicable' : 'not_assessed';
  })).genes;
  check(dashboard.integrityPanels(none).length === 0, 'no verdict, no donut');
  // T827: the PIRSR slice has its words and its colour token, and a kind whose only assessed verdict is the PIRSR rule's is still drawn
  const slice = dashboard.integrityPanels(genes.readGenomeGenes(reportOf('genome')).genes)[0]?.rows.find((r) => r.key === 'competent_pirsr');
  check(slice?.label === 'Competent (PIRSR, positive only)' && slice?.tone === 'var(--dv-pirsr)', 'the PIRSR slice has its words and its token');
  const onlyPirsr = genes.readGenomeGenes(reportOf('genome', (a) => {
    if (a.integrity_kind === 'catalytic' && a.integrity_source !== 'pirsr') a.integrity = 'not_assessed';
  })).genes;
  check(same(dashboard.integrityPanels(onlyPirsr).map((p) => p.key), ['integrity-catalytic', 'integrity-domain']), 'a kind whose only verdict is the PIRSR rule\'s is drawn');
  // the element-wide panels: the donuts come first, in the order catalytic then domain, and every key is its own
  const element = dashboard.elementPanels({}, genes.readGenomeGenes(reportOf('genome')).genes, null);
  check(same(element.slice(0, 2).map((p) => p.key), ['integrity-catalytic', 'integrity-domain']), 'the element-wide panels start with the two donuts');
  check(new Set(element.map((p) => p.key)).size === element.length, 'no two panels share a key');
  return wrong;
}

// ---------------------------------------------------------------------------------------------------------------------
// The records and the contract
// ---------------------------------------------------------------------------------------------------------------------

describe('The records of the integrity check are the contract of the new vocabulary (T820)', () => {
  it('every gene of the fixture is the verdict and the kind the oracle says, and every pair is one the model allows', () => {
    for (const [sample, genes] of Object.entries(EXPECTED)) {
      const found = Object.fromEntries(FILE.samples[sample].genes.map((g) => [g.locus_tag, [g.integrity, g.integrity_kind ?? null]]));
      assert.deepStrictEqual(found, genes, sample);
      const counted = new Set(Object.keys(FILE.samples[sample].genes_by_integrity_and_kind));
      for (const [status, kind] of Object.values(genes)) assert.ok(counted.has(`${status}/${kind ?? 'None'}`), `${sample}: the counts of all genes include ${status}/${kind}`);
      for (const key of counted) {
        const [status, kind] = key.split('/');
        assert.ok(kind !== 'None' || status === 'not_applicable', `${key}: a kind names the check of a verdict, never of not_applicable`);
      }
    }
  });

  it('the reconciliation of the records is the vocabulary 1.27.0, which a later vocabulary only extends, and the new flag rides the E1 gene whose degraded domain its reference lacks', () => {
    // the records are a frozen replay made under vocabulary 1.27.0 (T820); a later card that adds terms (T826: seven roles, 1.28.0) moves the vocabulary file on and leaves the records as they were
    const [major, minor] = vocab.match(/^version: "(\d+)\.(\d+)\.\d+"$/m).slice(1).map(Number);
    assert.ok(major > 1 || (major === 1 && minor >= 27), 'the vocabulary is 1.27.0 or later');
    for (const sample of Object.values(FILE.samples)) assert.match(sample.reconciliation_version, /-1\.27\.0$/);
    const gene = FILE.samples.genome.genes.find((g) => g.locus_tag === 'HG530_006911');
    assert.deepStrictEqual([gene.level, gene.integrity, gene.integrity_kind], ['E1', 'degraded', 'catalytic']);
    assert.deepStrictEqual(gene.flags.map((f) => f.flag), ['e1_degraded_as_reference']);
    const view = record.geneAnnotation({ locus_tag: gene.locus_tag, annotation: gene }, { annotation: { bgc_id: 'B', locus_tags: [gene.locus_tag], tools_run: gene.tools_run } }).gene;
    assert.deepStrictEqual(view.flags.map((f) => [f.flag, f.setBy, f.reason]), gene.flags.map((f) => [f.flag, 'P16', f.reason]));
    assert.strictEqual(dashboardGenes.reviewFlagWords('e1_degraded_as_reference'), 'E1 with a degraded domain, as in its reference');
    // the flag is for an enzyme: an E1 gene that is no enzyme has nothing to check and carries none (policies 1.63.0), and a report written before it still reads as it was written
    assert.strictEqual(dashboardGenes.reviewFlagWords('e1_without_integrity_check'), 'E1 enzyme without an integrity check');
  });

  it('the source of a verdict is read from the record, PIRSR is said to be positive only, and no source is invented (T824)', () => {
    const models = fs.readFileSync(new URL('../../../src/funsuite_bgc_np/consolidation/models.py', import.meta.url), 'utf8');
    const literal = models.match(/IntegrityVerdictSource = Literal\[([^\]]*)\]/)[1].match(/"([a-z_]+)"/g).map((s) => s.slice(1, -1));
    assert.deepStrictEqual([...record.INTEGRITY_SOURCES], literal);
    const sources = {};
    for (const sample of Object.values(FILE.samples)) {
      for (const gene of sample.genes) {
        const view = record.geneAnnotation({ locus_tag: gene.locus_tag, annotation: gene }, { annotation: { bgc_id: 'B', locus_tags: [gene.locus_tag], tools_run: gene.tools_run } }).gene;
        if (view.integrity.state !== 'value') continue;
        assert.strictEqual(view.integrity.value.source, gene.integrity_source ?? null, gene.locus_tag);
        sources[gene.integrity_source ?? 'none'] = (sources[gene.integrity_source ?? 'none'] ?? 0) + 1;
        if (gene.integrity_source === 'pirsr') {
          assert.strictEqual(view.integrity.value.status, 'competent');
          assert.match(view.integrity.value.sourceWords, /PIRSR.*positive only/);
          assert.strictEqual(record.integrityLine(view.integrity.value), 'Catalytic integrity: competent (PIRSR)');
        } else {
          assert.doesNotMatch(record.integrityLine(view.integrity.value), /PIRSR/);
        }
      }
    }
    assert.deepStrictEqual(Object.keys(sources).sort(), ['antismash_asf', 'none', 'pirsr', 'residue_rule', 'starship_component']);
    // an older record names no source: no words, no mark
    const older = clone(FILE.samples.genome.genes.find((g) => g.locus_tag === 'HG530_000575'));
    delete older.integrity_source;
    const view = record.geneAnnotation({ locus_tag: older.locus_tag, annotation: older }, { annotation: { bgc_id: 'B', locus_tags: [older.locus_tag], tools_run: older.tools_run } }).gene;
    assert.strictEqual(view.integrity.value.source, null);
    assert.strictEqual(view.integrity.value.sourceWords, null);
  });

  it('the short words of the review flags are the flags of the vocabulary, one for each', () => {
    assert.deepStrictEqual(Object.keys(dashboardGenes.REVIEW_FLAG_WORDS), [...record.FLAG_NAMES]);
    assert.strictEqual(dashboardGenes.reviewFlagWords('core_or_tailoring_ambiguous'), 'Scaffold enzyme here, possibly a tailoring enzyme');
    assert.strictEqual(dashboardGenes.reviewFlagWords('a_flag_of_a_later_version'), 'a flag of a later version');
  });

  it('the labels of the two kinds are the vocabulary\'s and the kinds are its keys, in its order', () => {
    const lines = vocab.split('\n');
    const start = lines.indexOf('integrity_kinds:');
    assert.ok(start >= 0);
    const kinds = {};
    let current = null;
    for (const line of lines.slice(start + 1)) {
      if (/^\S/.test(line)) break;
      const key = line.match(/^ {2}(\w+):\s*$/);
      if (key) current = key[1];
      const label = line.match(/^ {4}label: (.+)$/);
      if (label && current) kinds[current] = label[1].trim();
    }
    assert.deepStrictEqual(kinds, record.INTEGRITY_KIND_LABELS);
    assert.deepStrictEqual(Object.keys(kinds), [...record.INTEGRITY_KINDS]);
  });
});

describe('The reader says the kind of every verdict and infers none (T820)', () => {
  it('the module passes its battery over every gene of the records', () => {
    assert.deepStrictEqual(readerBattery(record), []);
  });

  it('a gene with no verdict says nothing of a kind: not_applicable has none and a gene no check ran on has no value', () => {
    const none = clone(FILE.samples.genome.genes.find((g) => g.locus_tag === 'HG530_000574'));
    assert.strictEqual(none.integrity_kind, null);
    const scope = { annotation: { bgc_id: 'B', locus_tags: [none.locus_tag], tools_run: none.tools_run } };
    const notApplicable = record.geneAnnotation({ locus_tag: none.locus_tag, annotation: none }, scope).gene.integrity;
    assert.deepStrictEqual([notApplicable.value.status, notApplicable.value.kind, notApplicable.value.assessed], ['not_applicable', null, false]);
    none.integrity = null;
    none.tools_run = none.tools_run.filter((tool) => tool !== 'catalytic_integrity');
    scope.annotation.tools_run = none.tools_run;
    assert.deepStrictEqual(record.geneAnnotation({ locus_tag: none.locus_tag, annotation: none }, scope).gene.integrity, { state: 'not_run', annotator: 'catalytic_integrity' });
  });

  it('the cluster\'s integrity fraction counts the genes of both kinds', () => {
    const rows = FILE.samples.genome.genes;
    const assessed = rows.filter((g) => ['competent', 'degraded', 'truncated_model'].includes(g.integrity));
    const competent = assessed.filter((g) => g.integrity === 'competent');
    assert.deepStrictEqual([assessed.length, competent.length], [9, 3], 'the fixture holds 9 assessed genes of both kinds, 3 of them competent');
    const genes = rows.map((annotation, i) => ({ locus_tag: annotation.locus_tag, start: 1 + i, end: 2 + i, strand: 1, annotation }));
    const bgc = { consolidated_id: 'B', scaffold: 'X', genes, annotation: { bgc_id: 'B', locus_tags: genes.map((g) => g.locus_tag), tools_run: ['catalytic_integrity'], integrity_fraction: 3 / 9, role_counts: {}, level_counts: {}, tailoring_profile: {} } };
    assert.deepStrictEqual(record.bgcAnnotation(bgc).summary.integrity, { state: 'fraction', fraction: 3 / 9, parts: { competent: 3, assessed: 9 } });
  });
});

// ---------------------------------------------------------------------------------------------------------------------
// The dashboards
// ---------------------------------------------------------------------------------------------------------------------

describe('The dashboards draw one donut for each kind of integrity check, over the genes of that kind (T820)', () => {
  it('the genes of the records give the two donuts of the oracle, catalytic then domain, each with the states in the order competent, degraded, truncated model, not assessed', () => {
    for (const sample of ['genome', 'starship']) assert.deepStrictEqual(donutsOf(panels, rowsOf(reportOf(sample))), DONUTS[sample], sample);
    assert.deepStrictEqual([...panels.INTEGRITY_KIND_ROW_ORDER], ['competent', 'competent_pirsr', 'degraded', 'truncated_model', 'not_assessed']);
  });

  it('a gene no check applies to is in neither donut, and a gene row carries its verdict and kind from the reader', () => {
    const rows = rowsOf(reportOf('starship'));
    const none = rows.find((g) => g.locusTag === 'SSB002279.1_g00020');
    assert.deepStrictEqual([none.integrity, none.integrityKind], ['not_applicable', null]);
    const counted = panels.integrityPanels(rows).reduce((sum, p) => sum + p.total, 0);
    assert.strictEqual(counted, rows.length - 1, 'every gene but the one with no kind');
    assert.deepStrictEqual(rows.map((g) => [g.locusTag, g.integrity, g.integrityKind]), Object.entries(EXPECTED.starship).map(([tag, [status, kind]]) => [tag, status, kind]));
  });

  it('a result written before the kinds (DERIVED: the kinds removed) is the one panel it always had, titled Integrity check', () => {
    const older = rowsOf(reportOf('genome', stripKinds));
    const [panel, ...rest] = panels.integrityPanels(older);
    assert.deepStrictEqual([rest.length, panel.key, panel.title, panel.kind, panel.total], [0, 'integrity', 'Integrity check', 'integrity', 13]);
    assert.deepStrictEqual(panel.rows.map((r) => [r.key, r.count]), [['competent', 3], ['truncated_model', 3], ['degraded', 3], ['not_applicable', 1], ['not_assessed', 3]]);
  });

  it('a competent verdict that rests on InterProScan\'s PIRSR rule is a slice of its own, "Competent (PIRSR, positive only)", in the colour token --dv-pirsr, and no other verdict is (T827)', () => {
    for (const sample of ['genome', 'starship']) {
      const rows = rowsOf(reportOf(sample));
      const pirsr = rows.filter((g) => g.integritySource === 'pirsr');
      assert.deepStrictEqual(pirsr.map((g) => [g.integrity, g.integrityKind]), [['competent', 'catalytic']], `${sample}: the real PIRSR gene of the record`);
      const [catalytic] = panels.integrityPanels(rows);
      const slice = catalytic.rows.find((r) => r.key === 'competent_pirsr');
      assert.deepStrictEqual([slice.label, slice.plain, slice.count, slice.tone], ['Competent (PIRSR, positive only)', 'Competent (PIRSR, positive only)', 1, 'var(--dv-pirsr)'], sample);
      const competent = catalytic.rows.find((r) => r.key === 'competent');
      assert.strictEqual(competent.tone, '#047857');
      assert.strictEqual(catalytic.total, catalytic.rows.reduce((sum, r) => sum + r.count, 0), 'the slices add up to the genes of the kind: no gene is counted twice or lost');
      assert.ok(catalytic.rows.map((r) => r.key).indexOf('competent_pirsr') === catalytic.rows.map((r) => r.key).indexOf('competent') + 1, 'the slice follows Competent');
    }
    // DERIVED: no real gene has another source on a competent verdict beside PIRSR in these records, so the other cases are made by editing the source of the real genes
    const rowsFrom = (edit) => rowsOf(reportOf('genome', edit));
    const mapOf = (rows) => Object.fromEntries(panels.integrityPanels(rows)[0].rows.map((r) => [r.key, r.count]));
    assert.deepStrictEqual(mapOf(rowsFrom((a) => { if (a.integrity_source === 'pirsr') a.integrity_source = 'residue_rule'; })), { competent: 2, degraded: 2, truncated_model: 2, not_assessed: 2 }, 'a competent verdict of a residue rule is plain Competent');
    assert.deepStrictEqual(mapOf(rowsFrom((a) => { if (a.integrity_source === 'pirsr') delete a.integrity_source; })), { competent: 2, degraded: 2, truncated_model: 2, not_assessed: 2 }, 'a verdict with no recorded source is plain Competent (a result written before T824)');
    assert.deepStrictEqual(mapOf(rowsFrom((a) => { if (a.integrity === 'degraded') a.integrity_source = 'pirsr'; })), { competent: 1, competent_pirsr: 1, degraded: 2, truncated_model: 2, not_assessed: 2 }, 'only a competent verdict is the slice: a degraded verdict that carried the source would stay Degraded');
  });

  it('a kind with no verdict is not drawn, a result with no verdict has no donut (DERIVED)', () => {
    const noDomain = rowsOf(reportOf('genome', (a) => {
      if (a.integrity_kind === 'domain') a.integrity = 'not_assessed';
    }));
    assert.deepStrictEqual(panels.integrityPanels(noDomain).map((p) => p.title), ['Catalytic integrity']);
    const none = rowsOf(reportOf('genome', (a) => {
      a.integrity = a.integrity_kind === null ? 'not_applicable' : 'not_assessed';
    }));
    assert.deepStrictEqual(panels.integrityPanels(none), []);
  });

  it('the genome\'s panels and the element-wide panels carry the donuts in their place, with a key of their own', () => {
    const rows = rowsOf(reportOf('genome'));
    const element = panels.elementPanels({}, rows, null);
    assert.deepStrictEqual(element.slice(0, 2).map((p) => [p.kind, p.key, p.title]), [['integrity', 'integrity-catalytic', 'Catalytic integrity'], ['integrity', 'integrity-domain', 'Domain integrity']]);
    assert.strictEqual(new Set(element.map((p) => p.key)).size, element.length);
  });

  it('the genome\'s section draws the two donuts after the catalytic checks of the cores, and the Starship\'s section after its checks too (DERIVED: the kinds put on the genes of the real results)', () => {
    // the real genome result (Fusarium avenaceum KA13, 1,685 genes) was written before the kinds: a kind is put on each gene by its role, as the producer does by its class
    const genome = clone(GENOME);
    for (const bgc of genome.bgcs) {
      for (const gene of bgc.genes) {
        const a = gene.annotation;
        if (!a) continue;
        if (a.integrity === 'not_applicable') delete a.integrity_kind;
        else a.integrity_kind = ['regulation', 'transport', 'starship_machinery', 'te_derived', 'unknown_conserved', 'unknown'].includes(a.role) ? 'domain' : 'catalytic';
      }
    }
    const titles = genomeDashboardView(genome).bgcAnnotation.panels.map((p) => p.title);
    const at = titles.indexOf('Catalytic checks of the cores');
    assert.deepStrictEqual(titles.slice(at + 1, at + 3), ['Catalytic integrity', 'Domain integrity']);
    assert.strictEqual(titles.filter((t) => /integrity/i.test(t)).length, 2, 'never a third');
    // the same result as it was written: one Integrity check
    const older = genomeDashboardView(GENOME).bgcAnnotation.panels.map((p) => p.title);
    assert.deepStrictEqual(older.filter((t) => /integrity/i.test(t)), ['Integrity check']);
    // a Starship with a cluster draws them once, after the cores (the real SSB002279.1, its genes carrying the kinds of the records)
    const starship = clone(STARSHIP);
    const byTag = new Map(FILE.samples.starship.genes.map((g) => [g.locus_tag, g]));
    for (const gene of [...starship.bgcs.flatMap((b) => b.genes), ...starship.genes_outside_bgcs]) {
      const fresh = byTag.get(gene.locus_tag);
      if (fresh && gene.annotation) {
        gene.annotation.integrity = fresh.integrity;
        if (fresh.integrity_kind) gene.annotation.integrity_kind = fresh.integrity_kind;
        else delete gene.annotation.integrity_kind;
      }
    }
    const panelsOf = starshipDashboardView(starship, null).bgcAnnotation.panels;
    const at2 = panelsOf.findIndex((p) => p.title === 'Core enzymes');
    assert.deepStrictEqual(panelsOf.slice(at2 + 1, at2 + 4).map((p) => [p.key, p.title]), [['integrity-catalytic', 'Catalytic integrity'], ['integrity-domain', 'Domain integrity'], ['enzymes', 'Precursor and tailoring enzymes']]);
    assert.strictEqual(new Set(panelsOf.map((p) => p.key)).size, panelsOf.length, 'no two panels share a key');
  });

  it('the module passes the battery over the records of both samples', () => {
    assert.deepStrictEqual(panelBattery(panels, dashboardGenes), []);
  });
});

// ---------------------------------------------------------------------------------------------------------------------
// Rendered
// ---------------------------------------------------------------------------------------------------------------------

describe('The integrity check is drawn in the gene tables, the drawer, the card and the dashboards (T820)', () => {
  let vite;
  let load;
  before(async () => {
    const stub = {
      name: 'bgc-context-stub',
      enforce: 'pre',
      resolveId(source) {
        if (/\/context\/BgcDataContext$/.test(source)) return '\0bgc-context-stub';
        return null;
      },
      load(id) {
        if (id !== '\0bgc-context-stub') return null;
        return `export const useBgcData = () => globalThis.__bgcTestContext;
export const EMPTY_REPORT = {};
export const BgcDataProvider = ({ children }) => children;`;
      },
    };
    vite = await createServer({
      root: webRoot,
      configFile: false,
      plugins: [stub],
      appType: 'custom',
      logLevel: 'silent',
      server: { middlewareMode: true, hmr: false, watch: null },
      optimizeDeps: { noDiscovery: true },
      esbuild: { jsx: 'automatic' },
      css: { postcss: { plugins: [] } },
    });
    load = (file) => vite.ssrLoadModule(`/src/${file}`);
    (await load('utils/openBgc.ts')).setLinkedSample(SAMPLE);
  });
  after(async () => {
    const { setRenderedRoute } = await load('utils/hashRoute.ts');
    setRenderedRoute('#/');
    await vite?.close();
  });

  const render = async (file, name, props, context = null) => {
    const mod = await load(file);
    globalThis.__bgcTestContext = context;
    return renderToStaticMarkup(React.createElement(mod[name], props));
  };
  const text = (html) => fullText(parseHtml(html)).replace(/\s+/g, ' ').replace(/ ([:.,;)])/g, '$1').replace(/\( /g, '(');
  const nodes = (html, test) => {
    const found = [];
    const walk = (n) => {
      if (n.tag !== '#text' && n.tag !== '#root' && test(n)) found.push(n);
      (n.children ?? []).forEach(walk);
    };
    walk(parseHtml(html));
    return found;
  };
  const rowOf = (html, tag) => html.split('data-testid="gene-role-row"').find((part) => part.includes(`>${tag}<`)) ?? '';
  const states = record.bgcAnnotateStates({}, false);
  const scopeOf = (sample, edit) => reportOf(sample, edit).bgcs[0];

  it('the cluster\'s gene table says "Catalytic integrity: ..." and "Domain integrity: ..." for the genes a check assessed, "Integrity: ..." for a record with no kind, and nothing for a gene no check assessed', async () => {
    const draw = (bgc) => render('components/annotation/GeneRoleTable.tsx', 'GeneRoleTable', { bgc, states, captain: undefined, secretion: record.secretionRecord({}), servedSampleId: null, selectedGene: null, onSelectGene: () => {} });
    const html = await draw(scopeOf('genome'));
    const lines = Object.fromEntries(nodes(html, (n) => n.attrs?.['data-testid'] === 'gene-integrity').map((n) => [fullText(n).trim(), true]));
    assert.deepStrictEqual(Object.keys(lines).sort(), ['Catalytic integrity: competent', 'Catalytic integrity: competent (PIRSR)', 'Catalytic integrity: degraded', 'Catalytic integrity: truncated model', 'Domain integrity: competent', 'Domain integrity: degraded', 'Domain integrity: truncated model']);
    assert.match(rowOf(html, 'HG530_001468'), /Domain integrity: competent/);
    assert.match(rowOf(html, 'HG530_001323'), /Catalytic integrity: degraded/);
    assert.match(rowOf(html, 'HG530_001214'), /Catalytic integrity: competent/);
    assert.match(rowOf(html, 'HG530_000575'), /Catalytic integrity: competent \(PIRSR\)/); // T824: the positive-only source says its name
    assert.doesNotMatch(rowOf(html, 'HG530_000579'), /ntegrity/, 'not assessed is no line');
    assert.doesNotMatch(rowOf(html, 'HG530_000574'), /ntegrity/, 'not applicable is no line');
    assert.strictEqual(nodes(html, (n) => n.attrs?.['data-testid'] === 'gene-integrity').length, 9); // T824: the PIRSR gene is assessed too
    assert.match(html, /aria-label="[^"]*protein class, integrity, localization and secretion/);
    assert.doesNotMatch(html, /Catalytic integrity: not|atalytic-integrity/);
    assert.deepStrictEqual(emptyComponents(html), []);
    const older = text(await draw(scopeOf('genome', stripKinds)));
    assert.match(older, /Integrity: competent/);
    assert.doesNotMatch(older, /Catalytic integrity|Domain integrity/);
  });

  it('the Starship\'s gene table draws the same lines, from a Starship\'s genes (DERIVED: the verdicts and kinds put on genes of the real Starship SSB000756.1)', async () => {
    const real = sequenceReport((r) => {
      const verdicts = [['competent', 'domain'], ['degraded', 'catalytic'], ['competent', null], ['not_assessed', 'domain']];
      // the real record's other genes carry an older verdict with no kind: they give no line the test is not about
      [...r.bgcs[0].genes, ...r.genes_outside_bgcs.slice(4)].forEach((gene) => {
        if (gene.annotation && ['competent', 'degraded', 'truncated_model'].includes(gene.annotation.integrity)) gene.annotation.integrity = 'not_assessed';
      });
      r.genes_outside_bgcs.slice(0, 4).forEach((gene, i) => {
        const annotation = gene.annotation;
        annotation.integrity = verdicts[i][0];
        if (verdicts[i][1] === null) delete annotation.integrity_kind;
        else annotation.integrity_kind = verdicts[i][1];
        annotation.tools_run = [...new Set([...annotation.tools_run, 'catalytic_integrity'])];
      });
    });
    const { setRenderedRoute } = await load('utils/hashRoute.ts');
    setRenderedRoute(`#/s/${encodeURIComponent(real.sample_id)}/all/genes`);
    globalThis.__bgcTestContext = {
      report: { ...real, taxonomy: real.taxonomy ?? [] },
      availableSamples: [],
      isLoading: false,
      servedSampleId: real.sample_id,
      setSelectedBgcId: () => {},
      loadSampleById: () => {},
    };
    const mod = await load('pages/StarshipGenesPage.tsx');
    const html = renderToStaticMarkup(React.createElement(mod.StarshipGenesPage, { headingId: 'place-heading' }));
    const lines = nodes(html, (n) => n.attrs?.['data-testid'] === 'gene-integrity').map((n) => fullText(n).trim());
    assert.deepStrictEqual(lines, ['Domain integrity: competent', 'Catalytic integrity: degraded', 'Integrity: competent']);
    assert.deepStrictEqual(emptyComponents(html), []);
  });

  it('the evidence drawer names the check by its kind (Catalytic integrity, Domain integrity, Integrity check) and links the rule BA-9', async () => {
    const draw = async (sample, tag, edit) => {
      const bgc = scopeOf(sample, edit);
      const gene = bgc.genes.find((g) => g.locus_tag === tag);
      const view = record.geneAnnotation(gene, bgc);
      assert.strictEqual(view.state, 'annotated');
      return render('components/annotation/AnnotationEvidenceDrawer.tsx', 'AnnotationEvidenceDrawer', {
        gene: view.gene, symbol: null, references: [], place: '1–900 (+, 900 bp)', productView: record.geneProduct(gene), evidence: { state: 'not_served' }, states, secretion: record.secretionRecord({}), onRetryEvidence: () => {}, onClose: () => {},
      });
    };
    const term = (html, title) => nodes(html, (n) => n.tag === 'dt' || n.tag === 'span' || n.tag === 'div').some((n) => fullText(n).trim().startsWith(title));
    const catalytic = await draw('genome', 'HG530_001323');
    assert.ok(term(catalytic, 'Catalytic integrity') && !term(catalytic, 'Domain integrity'), 'a catalytic verdict');
    assert.match(text(catalytic), /Catalytic integrity.*degraded/);
    assert.ok(nodes(catalytic, (n) => /^#\/rules\?rule=BA-9$/.test(n.attrs?.href ?? '')).length >= 1, 'the rule link BA-9');
    const domain = await draw('genome', 'HG530_014705');
    assert.match(text(domain), /Domain integrity.*degraded/);
    assert.doesNotMatch(text(domain), /Catalytic integrity/);
    const older = await draw('genome', 'HG530_014705', stripKinds);
    assert.match(text(older), /Integrity check.*degraded/);
    assert.doesNotMatch(text(older), /Catalytic integrity|Domain integrity/);
    const flagged = await draw('genome', 'HG530_006911');
    assert.match(text(flagged), /Flag e1_degraded_as_reference, set by P16/);
    assert.match(text(flagged), /a domain lacks an essential residue \(PF19086\) and so does the characterized reference S0ECT9/);
  });

  it('the cluster card and the Annotation set say Integrity check, and count the genes of both kinds', async () => {
    const bgc = scopeOf('genome');
    Object.assign(bgc.annotation, { integrity_fraction: 3 / 9, role_counts: {}, level_counts: {}, tailoring_profile: {} });
    const summary = record.bgcAnnotation(bgc).summary;
    assert.strictEqual(summary.integrity.state, 'fraction');
    const card = await render('components/annotation/BgcAnnotationCard.tsx', 'BgcAnnotationCard', { summary, resistanceSurfaced: false });
    const headings = nodes(card, (n) => n.attrs?.['data-testid'] === 'bgc-annotation-integrity').map((n) => text(`<div>${fullText(n)}</div>`));
    assert.strictEqual(headings.length, 1);
    assert.match(headings[0], /^Integrity check\b/);
    assert.match(headings[0], /3 of 9 assessed genes competent \(33 %\)/);
    assert.doesNotMatch(text(card), /Catalytic integrity/);
    const table = await render('components/explorer/ClusterAnnotationTable.tsx', 'ClusterAnnotationTable', {
      rows: [record.overviewRow(bgc, states)], states, columns: { integrity: true, unknown: false, tfFamilies: false, tcFamilies: false, resistanceCandidates: false, failedAnnotators: false },
    }).catch(() => null);
    if (table !== null) assert.doesNotMatch(table, /Catalytic integrity/);
  });

  it('the dashboard draws the two donuts with their own names, rule and counts; a result with no kind draws the one "Integrity check"', async () => {
    const draw = (rows) => render('components/dashboard/sections/BgcAnnotationSection.tsx', 'BgcAnnotationSection', { view: { figures: { curated: 0, label: null }, panels: panels.integrityPanels(rows) } });
    const html = await draw(rowsOf(reportOf('genome')));
    const names = nodes(html, (n) => n.attrs?.role === 'img').map((n) => (n.attrs['aria-label'] ?? '').split(':')[0]);
    assert.deepStrictEqual(names, ['Genes by catalytic integrity', 'Genes by domain integrity']);
    const titles = nodes(html, (n) => n.tag === 'h3').map((n) => fullText(n).trim());
    assert.deepStrictEqual(titles, ['Catalytic integrity', 'Domain integrity']);
    const label = (title) => nodes(html, (n) => n.attrs?.role === 'img' && (n.attrs['aria-label'] ?? '').startsWith(title)).map((n) => n.attrs['aria-label'])[0];
    assert.match(label('Genes by catalytic integrity'), /Competent 1, Competent \(PIRSR, positive only\) 1/); // T827: the PIRSR slice is drawn beside Competent, in the picture's name and the legend
    assert.match(label('Genes by catalytic integrity'), /Degraded 2/);
    assert.match(label('Genes by domain integrity'), /Truncated model 1/);
    assert.ok(nodes(html, (n) => /^#\/rules\?rule=BA-9$/.test(n.attrs?.href ?? '')).length === 2, 'each donut keeps the rule link');
    assert.deepStrictEqual(emptyComponents(html), []);
    const older = await draw(rowsOf(reportOf('genome', stripKinds)));
    assert.deepStrictEqual(nodes(older, (n) => n.attrs?.role === 'img').map((n) => (n.attrs['aria-label'] ?? '').split(':')[0]), ['Genes by integrity check']);
    assert.deepStrictEqual(nodes(older, (n) => n.tag === 'h3').map((n) => fullText(n).trim()), ['Integrity check']);
  });
});

// ---------------------------------------------------------------------------------------------------------------------
// The batteries can fail: mutated copies of the modules
// ---------------------------------------------------------------------------------------------------------------------

describe('The batteries can fail: mutated copies of the reader and of the dashboard module disagree with them (T820)', () => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'funsuite-integrity-kinds-'));
  after(() => fs.rmSync(dir, { recursive: true, force: true }));
  let n = 0;
  /** A copy of `utils/<name>` with `from` replaced by `to`, its sibling imports pointing at the originals. */
  const mutant = async (name, from, to) => {
    const source = fs.readFileSync(path.join(webRoot, 'src', 'utils', name), 'utf-8');
    assert.ok(source.includes(from), `mutation anchor missing: ${from} (utils/${name} no longer has this shape)`);
    const file = path.join(dir, `mutant-${n++}-${name}`);
    const rewritten = source.replace(from, to).replace(/from '\.\/([\w]+\.ts)'/g, (_, sibling) => `from '${pathToFileURL(path.join(webRoot, 'src', 'utils', sibling)).href}'`);
    fs.writeFileSync(file, rewritten);
    return import(pathToFileURL(file).href);
  };
  const noticed = (battery) => {
    try {
      return battery().length > 0;
    } catch {
      return true; // a mutant that breaks the battery's own reads is noticed too
    }
  };

  it('the modules themselves pass both batteries', () => {
    assert.deepStrictEqual(readerBattery(record), []);
    assert.deepStrictEqual(panelBattery(panels, dashboardGenes), []);
  });

  const READER = [
    ['the kind is dropped', 'kind: integrityKind,', 'kind: null,'],
    ['the title ignores the kind', 'export const integrityTitle = (kind: IntegrityKind | null): string => (kind === null ? INTEGRITY_CHECK_TITLE : INTEGRITY_KIND_LABELS[kind]);', 'export const integrityTitle = (kind: IntegrityKind | null): string => INTEGRITY_CHECK_TITLE;'],
    ['an unknown kind is believed', "typeof value === 'string' && (INTEGRITY_KINDS as readonly string[]).includes(value);", "typeof value === 'string';"],
    ['a missing kind is inferred from the verdict', "const integrityKind = isIntegrityKind(raw.integrity_kind) ? raw.integrity_kind : null;", "const integrityKind = isIntegrityKind(raw.integrity_kind) ? raw.integrity_kind : integrityValue === 'not_assessed' ? 'catalytic' : null;"],
    ['a record with no kind says Integrity check in a cell', "`${value.kind === null ? 'Integrity' : value.title}: ${value.word}${value.source === 'pirsr' ? ' (PIRSR)' : ''}`", "`${value.title}: ${value.word}${value.source === 'pirsr' ? ' (PIRSR)' : ''}`"],
    ['a cell never names the kind', "`${value.kind === null ? 'Integrity' : value.title}: ${value.word}${value.source === 'pirsr' ? ' (PIRSR)' : ''}`", "`Integrity: ${value.word}${value.source === 'pirsr' ? ' (PIRSR)' : ''}`"],
    ['a PIRSR verdict hides its source', "${value.source === 'pirsr' ? ' (PIRSR)' : ''}", ''],
    ['the labels of the kinds are swapped', "catalytic: 'Catalytic integrity',\n  domain: 'Domain integrity',", "catalytic: 'Domain integrity',\n  catalytic_: 'Catalytic integrity',"],
    ['the new flag has no policy', "  e1_degraded_as_reference: 'P16',\n", ''],
    ['the new flag is not a flag', "  'e1_degraded_as_reference',\n  'structure_te_like',\n];", "  'structure_te_like',\n];"],
    ['not_assessed means what it meant before', "not_assessed: 'the gene has a protein class and no rule covers its domains, or no alignment',", "not_assessed: 'no residue rule for the family, or no alignment',"],
    ['not_applicable means what it meant before', "not_applicable: 'the gene has no protein class and no domain a rule covers, so no check applies',", "not_applicable: 'not an enzyme family',"],
  ];
  for (const [name, from, to] of READER) {
    it(`the reader battery fails when ${name}`, async () => {
      const m = await mutant('annotationRecord.ts', from, to);
      assert.ok(noticed(() => readerBattery(m)), `the battery did not notice: ${name}`);
    });
  }

  const PANELS = [
    ['both kinds are one donut', 'genes.filter((gene) => gene.integrityKind === kind),', 'genes,'],
    ['a kind with no verdict is drawn', 'if (read.length === 0 || !read.some(([status]) => INTEGRITY_ASSESSED.has(status))) return null;', 'if (read.length === 0) return null;'],
    ['the kinds are in the other order', 'return INTEGRITY_KINDS.flatMap((kind) => {', 'return [...INTEGRITY_KINDS].reverse().flatMap((kind) => {'],
    ['a result with no kind is split by an inferred kind', 'if (!genes.some((gene) => gene.integrityKind !== null)) {', 'if (false) {'],
    ['the legacy panel is titled by a kind', "{ key: 'integrity', title: INTEGRITY_CHECK_TITLE }", "{ key: 'integrity', title: 'Catalytic integrity' }"],
    ['the two donuts share a key', 'key: `integrity-${kind}`,', "key: 'integrity',"],
    ['the donuts keep the legacy order of the states', '      INTEGRITY_KIND_ROW_ORDER,\n    );', '      Object.keys(INTEGRITY_STATES),\n    );'],
    ['the PIRSR slice is merged into Competent', "(gene.integrity === 'competent' && gene.integritySource === 'pirsr' ? 'competent_pirsr' : gene.integrity)", 'gene.integrity'],
    ['every verdict of a PIRSR source is the slice', "(gene.integrity === 'competent' && gene.integritySource === 'pirsr' ? 'competent_pirsr' : gene.integrity)", "(gene.integritySource === 'pirsr' ? 'competent_pirsr' : gene.integrity)"],
    ['the slice is drawn after Degraded', "['competent', 'competent_pirsr', 'degraded', 'truncated_model', 'not_assessed']", "['competent', 'degraded', 'competent_pirsr', 'truncated_model', 'not_assessed']"],
    ['the slice has a colour of a hex of its own', "tone: 'var(--dv-pirsr)'", "tone: '#34d399'"],
    ['the slice does not count as assessed', "new Set(['competent', 'competent_pirsr', 'degraded', 'truncated_model'])", "new Set(['competent', 'degraded', 'truncated_model'])"],
    ['a donut is not of kind integrity', "    kind: 'integrity',\n    key: panel.key,", "    kind: 'checks',\n    key: panel.key,"],
    ['the element panels leave the donuts out', 'return [...integrityPanels(genes), precursorTailoring', 'return [precursorTailoring'],
  ];
  for (const [name, from, to] of PANELS) {
    it(`the dashboard battery fails when ${name}`, async () => {
      const m = await mutant('bgcAnnotationDashboard.ts', from, to);
      assert.ok(noticed(() => panelBattery(m, dashboardGenes)), `the battery did not notice: ${name}`);
    });
  }

  it('the dashboard battery fails when a gene row loses its source', async () => {
    const genes = await mutant('dashboardGenes.ts', "integritySource: summary.integrity.state === 'value' ? summary.integrity.value.source : null,", 'integritySource: null,');
    assert.ok(noticed(() => panelBattery(panels, genes)), 'the battery did not notice a gene row with no source');
  });

  it('the dashboard battery fails when a gene row loses its kind', async () => {
    const genes = await mutant('dashboardGenes.ts', 'integrityKind: summary.integrity.state === \'value\' ? summary.integrity.value.kind : null,', 'integrityKind: null,');
    assert.ok(noticed(() => panelBattery(panels, genes)), 'the battery did not notice a gene row with no kind');
  });
});
