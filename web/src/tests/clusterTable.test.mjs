// T806: what the cluster table of a genome says about itself, `utils/clusterTable.ts`, without a browser: the set of columns the address names, the page it shows (fifty clusters, kept inside
// the pages there are), the words of its count and its pager, the facts of its heading and the optional columns of the Annotation set.
// Records: REAL, cut down: the six clusters of NC_007199.1 of `curatedChemistry.records.json` and the three clusters of `resistance.records.json` (Af293 with its BGC Annotate run, one cluster with two
// resistance candidates). DERIVED by editing a record: a failed annotator. A battery of mutated copies of the module closes the file.
import { after, describe, it } from 'node:test';
import assert from 'node:assert';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

import * as ct from '../utils/clusterTable.ts';
import { annotationOverview, bgcAnnotateStates, overviewRow } from '../utils/annotationRecord.ts';
import { COLUMN_SETS, parseViewRoute } from '../utils/viewRoute.ts';

const here = path.dirname(fileURLToPath(import.meta.url));
const json = (name) => JSON.parse(fs.readFileSync(path.join(here, name), 'utf-8'));
const clone = (value) => JSON.parse(JSON.stringify(value));
const SIX = Object.values(json('curatedChemistry.records.json').records);
const RES = json('resistance.records.json').samples.af293_with_interpro;
const query = (suffix) => parseViewRoute(`#/s/S/all/clusters${suffix}`).query;
const report = { sample_id: 'NC_007199.1', organism: 'Aspergillus fumigatus', strain: 'Af293', metadata: {}, bgcs: SIX };

describe('The set of columns is the address\'s `columns`, and a word the name does not allow is the Overview (T806)', () => {
  it('reads each of the three sets from the address and falls back to the Overview for anything else', () => {
    assert.strictEqual(ct.columnSetOf(query('')), 'overview');
    assert.strictEqual(ct.columnSetOf(query('?columns=annotation')), 'annotation');
    assert.strictEqual(ct.columnSetOf(query('?columns=chemistry')), 'chemistry');
    assert.strictEqual(ct.columnSetOf(query('?columns=overview')), 'overview');
    for (const word of ['zzz', 'Annotation', 'ANNOTATION', '', 'annotation,chemistry']) assert.strictEqual(ct.columnSetOf(query(`?columns=${encodeURIComponent(word)}`)), 'overview', word);
  });

  it('words the three sets in the order of the address\'s names, once each', () => {
    assert.deepStrictEqual(Object.keys(ct.COLUMN_SET_WORDS), [...COLUMN_SETS]);
    assert.deepStrictEqual(Object.values(ct.COLUMN_SET_WORDS), ['Overview', 'Annotation', 'Chemistry']);
    assert.strictEqual(ct.COLUMN_SWITCH_CAPTION, 'Columns');
    assert.match(ct.COLUMN_SWITCH_LABEL, /Columns of the cluster table/);
  });
});

describe('The page of the table is kept inside the pages there are (T806, the pager fix of the proposal)', () => {
  const at = (requested, count) => {
    const p = ct.clusterPage(requested, count);
    return [p.page, p.pages, p.first, p.last];
  };

  it('lists fifty clusters a page, as the mock-ups draw it', () => {
    assert.strictEqual(ct.CLUSTER_PAGE_SIZE, 50);
    assert.deepStrictEqual(at(1, 49), [1, 1, 1, 49], 'a genome of 49 clusters is one page');
    assert.deepStrictEqual(at(1, 50), [1, 1, 1, 50]);
    assert.deepStrictEqual(at(1, 51), [1, 2, 1, 50]);
    assert.deepStrictEqual(at(2, 81), [2, 2, 51, 81], 'the 81 clusters of the Fusarium genome are two pages');
    assert.deepStrictEqual(at(1, 392), [1, 8, 1, 50], 'a stress list of 392 is eight pages');
    assert.deepStrictEqual(at(8, 392), [8, 8, 351, 392]);
  });

  it('keeps a page the address names inside the pages: past the end is the last, below one or not a number is the first', () => {
    assert.deepStrictEqual(at(99, 125), [3, 3, 101, 125]);
    assert.deepStrictEqual(at(0, 125), [1, 3, 1, 50]);
    assert.deepStrictEqual(at(-4, 125), [1, 3, 1, 50]);
  });

  it('shows the one page a filter leaves when the page asked for is past its end, and no row for no cluster', () => {
    assert.deepStrictEqual(at(3, 4), [1, 1, 1, 4], 'a filter that shortened the list to 4: page 3 does not exist, page 1 does');
    assert.deepStrictEqual(at(1, 0), [1, 1, 0, 0]);
    assert.deepStrictEqual(at(7, 0), [1, 1, 0, 0]);
  });

  it('says the count, the rows and the page in the words of the mock-up', () => {
    assert.strictEqual(ct.showingWords(49, 49), 'Showing 49 of 49 BGCs');
    assert.strictEqual(ct.showingWords(3, 81), 'Showing 3 of 81 BGCs');
    assert.strictEqual(ct.showingWords(1, 1), 'Showing 1 of 1 BGC');
    assert.strictEqual(ct.showingWords(0, 6), 'Showing 0 of 6 BGCs');
    assert.strictEqual(ct.rowsWords(ct.clusterPage(1, 392), 392), 'Rows 1 to 50 of 392');
    assert.strictEqual(ct.rowsWords(ct.clusterPage(8, 392), 392), 'Rows 351 to 392 of 392');
    assert.strictEqual(ct.pageWords(ct.clusterPage(2, 125)), 'Page 2 of 3');
  });

  it('spells the window in which the header sticks as the stylesheet does', () => {
    const css = fs.readFileSync(path.join(here, '..', 'index.css'), 'utf-8');
    const width = /\(min-width: (\d+)px\) and \(min-height: (\d+)px\)/.exec(ct.CLUSTERS_TABLE_WIDE_QUERY);
    assert.ok(width, 'the query names a width and a height');
    assert.ok(css.includes(`@media (min-width: ${width[1]}px) and (min-height: ${width[2]}px) {\n  .clusters-region {\n    overflow-x: visible;\n  }`), 'index.css has the same window for the table\'s region');
  });
});

describe('The facts of the heading are the sample\'s, once (T806)', () => {
  it('says the sample, its organism and strain, how many clusters and on how many scaffolds', () => {
    const facts = ct.tableFacts(report, 'NC_007199.1');
    assert.deepStrictEqual(facts, { sample: 'NC_007199.1', organism: 'Aspergillus fumigatus', strain: 'Af293', clusters: '6 BGCs', scaffolds: '1 scaffold' });
  });

  it('names a sample of an opened folder by its name, never by the key that carries the folder\'s id', () => {
    // the report's own sample id is another word: the name is the key's, as the page's address and the picker word it
    assert.strictEqual(ct.tableFacts({ ...report, sample_id: 'recorded-id' }, 'ab5f1d891200/NC_007199.1').sample, 'NC_007199.1');
  });

  it('counts the scaffolds the clusters lie on and says none for none (DERIVED)', () => {
    const two = { ...report, bgcs: SIX.map((b, i) => ({ ...b, scaffold: i < 3 ? 'c1' : 'c2' })) };
    assert.strictEqual(ct.tableFacts(two, null).scaffolds, '2 scaffolds');
    assert.strictEqual(ct.tableFacts({ ...report, bgcs: [] }, null).clusters, '0 BGCs');
    assert.strictEqual(ct.tableFacts({ ...report, bgcs: [] }, null).scaffolds, null);
    assert.strictEqual(ct.tableFacts({ ...report, bgcs: [SIX[0]] }, null).clusters, '1 BGC');
  });

  it('falls back to the report\'s own sample id when no key is given (a dataset opened from a file)', () => {
    assert.strictEqual(ct.tableFacts(report, null).sample, 'NC_007199.1');
    assert.strictEqual(ct.tableFacts(report, undefined).sample, 'NC_007199.1');
    assert.strictEqual(ct.tableFacts(report, '').sample, 'NC_007199.1');
  });
});

describe('The Annotation set draws its optional columns only where some cluster has a value (T806)', () => {
  const states = bgcAnnotateStates(RES.metadata, true);
  const rowsOf = (bgcs) => bgcs.map(overviewRow);

  it('draws the resistance column only while the release gate is open and some cluster has a candidate, and none for a cluster with none', () => {
    const rows = rowsOf(RES.bgcs);
    const candidates = rows.map((row) => ct.resistanceCandidatesOf(row));
    assert.deepStrictEqual(candidates.map((list) => list.length), [0, 0, 2], 'BGC_040 of Af293 has two candidates, the other two clusters have none');
    assert.strictEqual(ct.annotationColumns(rows, states, true).resistanceCandidates, true);
    assert.strictEqual(ct.annotationColumns(rows, states, false).resistanceCandidates, false, 'a closed gate draws no column');
    assert.strictEqual(ct.annotationColumns(rows.slice(0, 2), states, true).resistanceCandidates, false, 'no cluster of the rows has a candidate');
  });

  it('draws the failed-annotators column only when some cluster lists one that failed, and says nothing for the annotators that ran', () => {
    const rows = rowsOf(RES.bgcs);
    assert.deepStrictEqual(rows.map((row) => ct.failedAnnotatorsOf(row, states)), [[], [], []], 'the run of the fixture failed no annotator');
    assert.strictEqual(ct.annotationColumns(rows, states, true).failedAnnotators, false);
    const failing = clone(RES);
    failing.metadata.bgc_annotate.tool_runs = failing.metadata.bgc_annotate.tool_runs.map((run) => (run.annotator === 'dbcan' ? { ...run, status: 'failed', reason: 'run_dbcan exited 1' } : run));
    failing.bgcs[0].annotation.annotators_not_run = [...(failing.bgcs[0].annotation.annotators_not_run ?? []), 'dbcan'];
    const failedStates = bgcAnnotateStates(failing.metadata, true);
    const failedRows = rowsOf(failing.bgcs);
    assert.deepStrictEqual(ct.failedAnnotatorsOf(failedRows[0], failedStates), ['dbcan']);
    assert.strictEqual(ct.annotationColumns(failedRows, failedStates, true).failedAnnotators, true);
  });

  it('draws the integrity, unknown-role and family columns only where some cluster has a value: Af293 of the fixture has the share of unknown genes and nothing else', () => {
    const columns = ct.annotationColumns(rowsOf(RES.bgcs), states, false);
    assert.deepStrictEqual([columns.integrity, columns.unknown, columns.tfFamilies, columns.tcFamilies], [false, true, false, false], 'a run that made no residue check and no list draws no column of them');
  });

  it('draws the integrity column for a residue check, or for the failure of the annotator that makes it, and the family columns for a name (DERIVED)', () => {
    const checked = clone(RES);
    checked.bgcs[0].annotation.tools_run = [...checked.bgcs[0].annotation.tools_run, 'catalytic_integrity'];
    checked.bgcs[0].annotation.integrity_fraction = 0.5;
    assert.strictEqual(ct.annotationColumns(rowsOf(checked.bgcs), states, false).integrity, true);
    checked.bgcs[0].annotation.integrity_fraction = null;
    assert.strictEqual(ct.annotationColumns(rowsOf(checked.bgcs), states, false).integrity, true, 'the annotator ran and assessed nothing: the cell says so');
    const named = clone(RES);
    Object.assign(named.bgcs[1].annotation, { tools_run: [...named.bgcs[1].annotation.tools_run, 'transcription_factors'], tf_families: ['Zn2Cys6'] });
    const namedColumns = ct.annotationColumns(rowsOf(named.bgcs), states, false);
    assert.deepStrictEqual([namedColumns.tfFamilies, namedColumns.tcFamilies], [true, false]);
    Object.assign(named.bgcs[1].annotation, { tf_families: [], tc_families: [] });
    Object.assign(named.bgcs[1].annotation, { tools_run: [...named.bgcs[1].annotation.tools_run, 'tcdb'] });
    const emptied = ct.annotationColumns(rowsOf(named.bgcs), states, false);
    assert.deepStrictEqual([emptied.tfFamilies, emptied.tcFamilies], [false, false], 'a list that ran and found nothing has no cell to draw');
    const failing = clone(RES);
    failing.metadata.bgc_annotate.tool_runs = failing.metadata.bgc_annotate.tool_runs.map((run) => (run.annotator === 'catalytic_integrity' ? { ...run, status: 'failed', reason: 'pyhmmer stopped' } : run));
    const failedStates = bgcAnnotateStates(failing.metadata, true);
    const failedColumns = ct.annotationColumns(rowsOf(failing.bgcs), failedStates, false);
    assert.strictEqual(failedColumns.integrity, failing.metadata.bgc_annotate.tool_runs.some((run) => run.annotator === 'catalytic_integrity'), 'a failed annotator keeps its state word in the column, when the dataset records it');
  });

  it('names no annotator and no candidate for a cluster with no summary (a row that says it has none)', () => {
    const stripped = rowsOf(SIX.map((b) => ({ ...b, annotation: null })));
    assert.ok(stripped.every((row) => row.state !== 'annotated'));
    assert.deepStrictEqual(stripped.map((row) => ct.resistanceCandidatesOf(row)), SIX.map(() => []));
    assert.deepStrictEqual(stripped.map((row) => ct.failedAnnotatorsOf(row, states)), SIX.map(() => []));
    assert.strictEqual(annotationOverview(SIX.map((b) => ({ ...b, annotation: null }))).state, 'not_in_dataset');
  });
});

describe('the battery can fail: mutated copies of the module disagree with it (T806)', () => {
  const utils = path.join(here, '..', 'utils');
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'funsuite-cluster-table-'));
  after(() => fs.rmSync(dir, { recursive: true, force: true }));
  const abs = (name) => pathToFileURL(path.join(utils, name)).href;
  let n = 0;
  const loadMutant = async (from, to) => {
    const source = fs.readFileSync(path.join(utils, 'clusterTable.ts'), 'utf-8');
    assert.ok(source.includes(from), `mutation anchor missing: ${from} (utils/clusterTable.ts no longer has this shape)`);
    const body = source.replace(from, to).replace(/from '(\.\/[A-Za-z]+\.ts)'/g, (_, rel) => `from '${abs(rel.slice(2))}'`);
    const out = path.join(dir, `mutant-${n++}.ts`);
    fs.writeFileSync(out, body);
    return import(pathToFileURL(out).href);
  };
  const states = bgcAnnotateStates(RES.metadata, true);
  const outputs = (m) => {
    const rows = RES.bgcs.map(overviewRow);
    return JSON.stringify([
      [m.CLUSTER_PAGE_SIZE, m.CLUSTERS_TABLE_WIDE_QUERY, m.COLUMN_SET_WORDS, m.COLUMN_SWITCH_LABEL, m.COLUMN_SWITCH_CAPTION],
      ['', '?columns=annotation', '?columns=chemistry', '?columns=zzz'].map((suffix) => m.columnSetOf(query(suffix))),
      [[1, 0], [1, 49], [1, 50], [1, 51], [2, 81], [8, 392], [99, 125], [0, 125], [3, 4], [7, 0]].map(([page, count]) => m.clusterPage(page, count)),
      [m.showingWords(49, 49), m.showingWords(1, 1), m.rowsWords(m.clusterPage(8, 392), 392), m.pageWords(m.clusterPage(2, 125))],
      m.tableFacts(report, 'NC_007199.1'),
      m.tableFacts({ ...report, sample_id: 'recorded-id' }, 'ab5f1d891200/NC_007199.1').sample,
      m.tableFacts({ ...report, bgcs: SIX.map((b, i) => ({ ...b, scaffold: i < 3 ? 'c1' : 'c2' })) }, null).scaffolds,
      m.tableFacts({ ...report, bgcs: [] }, null),
      m.tableFacts(report, undefined).sample,
      rows.map((row) => m.resistanceCandidatesOf(row)),
      m.annotationColumns(rows, states, true),
      m.annotationColumns(rows, states, false),
      m.annotationColumns(rows.slice(0, 2), states, true),
      m.annotationColumns(SIX.map((b) => ({ ...b, annotation: null })).map(overviewRow), states, true),
      (() => {
        const named = clone(RES);
        Object.assign(named.bgcs[1].annotation, { tools_run: [...named.bgcs[1].annotation.tools_run, 'transcription_factors', 'tcdb', 'catalytic_integrity'], tf_families: ['Zn2Cys6'], tc_families: [], integrity_fraction: 0.5 });
        return m.annotationColumns(named.bgcs.map(overviewRow), states, false);
      })(),
    ]);
  };
  const real = outputs(ct);
  const MUTANTS = [
    ['the page is not fifty', 'export const CLUSTER_PAGE_SIZE = 50;', 'export const CLUSTER_PAGE_SIZE = 15;'],
    ['another window for the sticky header', "'(min-width: 1280px) and (min-height: 501px)'", "'(min-width: 1280px)'"],
    ['a word the name does not allow is a set', "choiceOf(query, 'columns') as ColumnSet", "(query.columns ?? 'overview') as ColumnSet"],
    ['the sets are worded in capitals', "{ overview: 'Overview', annotation: 'Annotation', chemistry: 'Chemistry' }", "{ overview: 'OVERVIEW', annotation: 'Annotation', chemistry: 'Chemistry' }"],
    ['the switch has another caption', "export const COLUMN_SWITCH_CAPTION = 'Columns';", "export const COLUMN_SWITCH_CAPTION = 'Show';"],
    ['a page past the end is shown', 'const { page, totalPages } = pageShown(requested, count, CLUSTER_PAGE_SIZE);', 'const page = requested; const totalPages = Math.max(1, Math.ceil(count / CLUSTER_PAGE_SIZE));'],
    ['the first row of a page is counted from 0', 'first: (page - 1) * CLUSTER_PAGE_SIZE + 1,', 'first: (page - 1) * CLUSTER_PAGE_SIZE,'],
    ['the last row passes the list', 'last: Math.min(page * CLUSTER_PAGE_SIZE, count)', 'last: page * CLUSTER_PAGE_SIZE'],
    ['an empty list has a first row', 'if (count === 0) return { page, pages: totalPages, first: 0, last: 0 };', ''],
    ['one cluster is plural', "count === 1 ? 'BGC' : 'BGCs'", "'BGCs'"],
    ['the count does not name the total', 'Showing ${shown} of ${total} ${clustersWord(total)}', 'Showing ${shown} ${clustersWord(total)}'],
    ['the rows are said from 0', 'Rows ${page.first} to ${page.last} of ${count}', 'Rows ${page.first - 1} to ${page.last} of ${count}'],
    ['a folder key is shown', "typeof sampleKey === 'string' && sampleKey !== '' ? sampleNameOfKey(sampleKey) : (report.sample_id ?? '')", "report.sample_id ?? ''"],
    ['no scaffold is counted', 'scaffolds: scaffolds.size > 0 ?', 'scaffolds: false ?'],
    ['the scaffolds are not distinct', 'const scaffolds = new Set(bgcs.map((bgc) => bgc.scaffold).filter((scaffold) => typeof scaffold === \'string\' && scaffold !== \'\'));', 'const scaffolds = new Set(bgcs.map((bgc, index) => `${bgc.scaffold}${index}`));'],
    ['the resistance column ignores the gate', 'resistanceCandidates: resistanceSurfaced && rows.some', 'resistanceCandidates: rows.some'],
    ['the resistance column is drawn for no candidate', 'resistanceCandidates: resistanceSurfaced && rows.some((row) => resistanceCandidatesOf(row).length > 0),', 'resistanceCandidates: resistanceSurfaced,'],
    ['the integrity column is always drawn', "integrity: annotated.some((summary) => summary.integrity.state !== 'not_run' || annotatorFailed(states, 'catalytic_integrity')),", 'integrity: true,'],
    ['the integrity column ignores a failed annotator', "summary.integrity.state !== 'not_run' || annotatorFailed(states, 'catalytic_integrity')", "summary.integrity.state !== 'not_run' && annotatorFailed(states, 'catalytic_integrity')"],
    ['the unknown-role column is always drawn', 'unknown: annotated.some((summary) => summary.unknown !== null),', 'unknown: true,'],
    ['the family columns are drawn for a list with no name', "view.state === 'values' || (view.state === 'not_run' && annotatorFailed(states, view.annotator))", "view.state !== 'not_run' || annotatorFailed(states, view.annotator)"],
    ['a list that did not run is a value', "(view.state === 'not_run' && annotatorFailed(states, view.annotator))", "view.state === 'not_run'"],
    ['the TCDB column follows the transcription-factor list', 'tcFamilies: annotated.some((summary) => listHasValue(summary.tcFamilies, states)),', 'tcFamilies: annotated.some((summary) => listHasValue(summary.tfFamilies, states)),'],
    ['the failed-annotators column is always drawn', 'failedAnnotators: rows.some((row) => failedAnnotatorsOf(row, states).length > 0),', 'failedAnnotators: true,'],
    ['a cluster with no summary has candidates', "row.state === 'annotated' && row.summary.resistanceBlock.state === 'assessed'", "row.state !== 'zzz' && row.summary.resistanceBlock.state === 'assessed'"],
  ];
  for (const [name, from, to] of MUTANTS) {
    it(`notices: ${name}`, async () => {
      const mutant = await loadMutant(from, to);
      let found;
      try {
        found = outputs(mutant);
      } catch (error) {
        found = `the module stopped: ${error.message}`;
      }
      assert.notStrictEqual(found, real, `the battery did not notice: ${name}`);
    });
  }
});
