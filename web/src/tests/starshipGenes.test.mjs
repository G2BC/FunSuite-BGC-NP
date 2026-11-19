// T803: the reader of the Starship's `Genes` view, `utils/starshipGenes.ts`, without a browser: the rows (the join of the genes of the clusters and the genes outside them, with the detectors, the
// Starship marks, CoreFinder's label and the weak-model flag), the columns that exist, the page the address asks for, the words of the count, and the filter.
// Records: REAL, cut down: `sequenceGenes.records.json` (SSB000756.1: 35 genes, one in the cluster f-BGM called, two captains and a myb component) and `outsideGenes.records.json` (SSB000082.1: 8
// genes, 3 outside its BGC). DERIVED by editing the record, as the render test does: no detected cluster (the whole-sequence BGC), a report that predates `genes_outside_bgcs`, a genome, a weak
// model. SYNTHETIC: 400 genes. A battery of mutated copies of the module closes the file.
import { after, describe, it } from 'node:test';
import assert from 'node:assert';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

import * as sg from '../utils/starshipGenes.ts';
import { OUTSIDE_GENES_NOT_RECORDED } from '../utils/annotationRecord.ts';
import { clone, report, syntheticSequence, wholeSequenceReport } from './sequenceGenesFixtures.mjs';

const here = path.dirname(fileURLToPath(import.meta.url));
const SMALL = JSON.parse(fs.readFileSync(path.join(here, 'outsideGenes.records.json'), 'utf-8'));
const view = sg.starshipGenesView(report());
const ALL = { table: 'all', q: '', page: null, gene: '' };
const rowOf = (v, suffix) => v.rows.find((row) => row.locusTag.endsWith(suffix));

describe('The Starship\'s gene rows are the join of the two gene lists, in coordinate order (T803)', () => {
  it('reads all 35 genes of SSB000756.1 once each: one in the cluster f-BGM called, 34 outside every cluster', () => {
    assert.strictEqual(view.state, 'genes');
    assert.strictEqual(view.rows.length, 35);
    assert.strictEqual(new Set(view.rows.map((row) => row.locusTag)).size, 35);
    assert.deepStrictEqual(view.rows.map((row) => row.gene.start), [...view.rows.map((row) => row.gene.start)].sort((a, b) => a - b));
    assert.strictEqual(view.outsideCount, 34);
    assert.strictEqual(view.inClusterCount, 1);
    assert.strictEqual(view.sequenceId, 'SSB000756.1');
    assert.strictEqual(view.lengthBp, 62_273);
    assert.deepStrictEqual(view.rows.filter((row) => row.clusterIds.length > 0).map((row) => [row.locusTag, row.clusterIds, row.detectors]), [['SSB000756.1_g00090', ['BGC_001_SSB000756.1'], ['f-BGM']]]);
    assert.ok(view.rows.filter((row) => row.bgcIds.length === 0).every((row) => row.clusterIds.length === 0 && row.detectors.length === 0));
  });

  it('draws the cluster, CoreFinder and Starship columns for this Starship, with CoreFinder\'s scope once in the heading, and carries the marks', () => {
    assert.strictEqual(view.showClusterColumn, true);
    assert.strictEqual(view.showCorefinderColumn, true);
    assert.strictEqual(view.showStarshipColumn, true);
    assert.strictEqual(view.corefinderHeading, 'CoreFinder (whole sequence)');
    assert.deepStrictEqual(view.rows.filter((row) => row.marks.length > 0).map((row) => row.locusTag.replace('SSB000756.1_', '')), ['g00010', 'g00210', 'g00350']);
    assert.strictEqual(rowOf(view, 'g00100').corefinder, 'biosynthetic-additional');
  });

  it('has no cluster column for a Starship no detector called a cluster on: the whole-sequence BGC is a unit of analysis, never a cluster of a gene (DERIVED)', () => {
    const whole = sg.starshipGenesView(wholeSequenceReport());
    assert.strictEqual(whole.state, 'genes');
    assert.strictEqual(whole.showClusterColumn, false);
    assert.ok(whole.rows.every((row) => row.clusterIds.length === 0 && row.bgcIds.length === 1), 'each gene is listed by the whole-sequence BGC only');
    assert.strictEqual(whole.outsideCount, 0, 'no gene lies outside the unit of analysis: nothing to switch to');
    assert.strictEqual(whole.inClusterCount, 0);
  });

  it('carries the weak-model flag of a flagged gene through the one reader, and none for a gene with no flag or none recorded (DERIVED)', () => {
    const weak = sg.starshipGenesView(report((r) => {
      r.genes_outside_bgcs[2].gene_prediction_flags = ['weak_gene_model'];
      r.genes_outside_bgcs[3].gene_prediction_flags = [];
    }));
    assert.deepStrictEqual(weak.rows.filter((row) => row.modelFlag !== null).map((row) => [row.locusTag, row.modelFlag.code, sg.weakModelWords(row.modelFlag)]), [[weak.rows.find((row) => row.gene.locus_tag === report().genes_outside_bgcs[2].locus_tag).locusTag, 'weak_gene_model', 'Weak model']]);
    assert.ok(view.rows.every((row) => row.modelFlag === null));
  });

  it('says what a report that predates the genes outside the clusters says, and nothing of a genome (DERIVED)', () => {
    assert.deepStrictEqual(sg.starshipGenesView(report((r) => delete r.genes_outside_bgcs)), { state: 'not_recorded', note: OUTSIDE_GENES_NOT_RECORDED });
    const genome = report((r) => {
      delete r.genes_outside_bgcs;
      delete r.metadata.input_from_step;
    });
    assert.deepStrictEqual(sg.starshipGenesView(genome), { state: 'not_applicable' });
    assert.deepStrictEqual(sg.starshipGenesView(null), { state: 'not_applicable' });
    assert.deepStrictEqual(sg.starshipGenesView(undefined), { state: 'not_applicable' });
  });

  it('gives the length only when the Gene Prediction record has it, never the farthest gene end (DERIVED)', () => {
    assert.strictEqual(sg.starshipGenesView(report((r) => delete r.metadata.gene_prediction)).lengthBp, null);
  });

  it('reads the other real Starship: 8 genes, 3 of them outside its cluster', () => {
    const small = sg.starshipGenesView(clone(SMALL));
    assert.strictEqual(small.rows.length, 8);
    assert.strictEqual(small.outsideCount, 3);
    assert.strictEqual(small.inClusterCount, 5);
  });
});

describe('The table the address chooses: which genes, which filter, which page (T803)', () => {
  it('shows every gene, or the ones outside every cluster', () => {
    assert.strictEqual(sg.shownGenes(view.rows, ALL).matching.length, 35);
    const outside = sg.shownGenes(view.rows, { ...ALL, table: 'outside' });
    assert.strictEqual(outside.matching.length, 34);
    assert.ok(outside.matching.every((row) => row.bgcIds.length === 0));
    assert.strictEqual(outside.chosenCount, 34);
  });

  it('filters by locus tag, gene name, product, cluster and Starship mark, case and blanks aside', () => {
    const names = (q) => sg.shownGenes(view.rows, { ...ALL, q }).matching.map((row) => row.locusTag.replace('SSB000756.1_', ''));
    assert.deepStrictEqual(names('g00090'), ['g00090']);
    assert.deepStrictEqual(names('  G00090  '), ['g00090']);
    assert.deepStrictEqual(names('bgc_001'), ['g00090'], 'a cluster id');
    assert.deepStrictEqual(names('CAPTAIN'), ['g00010', 'g00210'], 'a Starship mark');
    assert.deepStrictEqual(names('myb'), ['g00350']);
    assert.strictEqual(names('').length, 35);
    assert.deepStrictEqual(names('nothing matches this'), []);
    // the product a gene is named by, and the name the input gave it
    const named = clone(report());
    named.genes_outside_bgcs[1].gene_name = 'abcX';
    const v = sg.starshipGenesView(named);
    assert.deepStrictEqual(sg.shownGenes(v.rows, { ...ALL, q: 'abcx' }).matching.map((row) => row.locusTag), [named.genes_outside_bgcs[1].locus_tag]);
    assert.ok(sg.shownGenes(v.rows, { ...ALL, q: 'hypothetical' }).matching.length > 0 || sg.shownGenes(v.rows, { ...ALL, q: 'protein' }).matching.length > 0, 'a product is searched');
  });

  const long = sg.starshipGenesView(syntheticSequence());
  it('pages by a hundred: the pages, the range of each, a page past the end is the last one, a page below 1 is the first', () => {
    assert.strictEqual(sg.GENES_PAGE_SIZE, 100);
    const first = sg.shownGenes(long.rows, ALL);
    assert.deepStrictEqual([first.page, first.pages, first.first, first.last, first.pageRows.length], [1, 4, 1, 100, 100]);
    const third = sg.shownGenes(long.rows, { ...ALL, page: 3 });
    assert.deepStrictEqual([third.page, third.first, third.last], [3, 201, 300]);
    assert.deepStrictEqual([sg.shownGenes(long.rows, { ...ALL, page: 99 }).page, sg.shownGenes(long.rows, { ...ALL, page: 0 }).page], [4, 1]);
    const short = sg.shownGenes(view.rows, ALL);
    assert.deepStrictEqual([short.pages, short.pageRows.length], [1, 35], 'a Starship of 35 genes is one page, with no pager');
    assert.ok(sg.shownGenes(long.rows, { ...ALL, q: 'zzz' }).pageRows.length === 0 && sg.shownGenes(long.rows, { ...ALL, q: 'zzz' }).pages === 1);
  });

  it('opens a gene the address names on the page that holds it, unless the address names a page', () => {
    const tag = long.rows[349].locusTag;
    assert.strictEqual(sg.shownGenes(long.rows, { ...ALL, gene: tag }).page, 4);
    assert.strictEqual(sg.shownGenes(long.rows, { ...ALL, gene: tag, page: 2 }).page, 2);
    assert.strictEqual(sg.shownGenes(long.rows, { ...ALL, gene: 'NOT_A_GENE' }).page, 1);
    assert.strictEqual(sg.shownGenes(long.rows, { ...ALL, gene: tag, q: 'zzz' }).page, 1, 'a gene the filter hides is on no page');
  });

  it('words the count: all of them, a range of a long table, and under a filter how many of how many', () => {
    assert.strictEqual(sg.showingWords(sg.shownGenes(view.rows, ALL)), 'Showing 35 of 35 genes');
    assert.strictEqual(sg.showingWords(sg.shownGenes(view.rows, { ...ALL, q: 'g00090' })), 'Showing 1 of 35 genes');
    assert.strictEqual(sg.showingWords(sg.shownGenes(view.rows, { ...ALL, q: 'zzz' })), 'No gene matches');
    assert.strictEqual(sg.showingWords(sg.shownGenes(long.rows, { ...ALL, page: 2 })), 'Showing 101–200 of 400 genes');
    assert.strictEqual(sg.showingWords(sg.shownGenes(long.rows, { ...ALL, q: 'SYN_g0' })), 'Showing 1–100 of 400 genes', 'a filter every gene matches is no filter');
    assert.strictEqual(sg.showingWords(sg.shownGenes(long.rows, { ...ALL, table: 'outside', page: 2 })), 'Showing 101–200 of 390 genes');
    assert.match(sg.showingWords(sg.shownGenes(long.rows, { ...ALL, q: '1' })), /^Showing 1–100 of \d+ matching genes \(400 in all\)$/);
  });

  it('names a cluster by its counter and leaves an id that is not one as it is', () => {
    assert.strictEqual(sg.shortClusterId('BGC_001_SSB000683.1'), 'BGC_001');
    assert.strictEqual(sg.shortClusterId('BGC_007b_Redu_c0002'), 'BGC_007b');
    assert.strictEqual(sg.shortClusterId('BGC_012'), 'BGC_012');
    assert.strictEqual(sg.shortClusterId('custom-cluster'), 'custom-cluster');
  });
});

describe('the battery can fail: mutated copies of the reader disagree with it (T803)', () => {
  const utils = path.join(here, '..', 'utils');
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'funsuite-starship-genes-'));
  after(() => fs.rmSync(dir, { recursive: true, force: true }));
  const abs = (name) => pathToFileURL(path.join(utils, name)).href;
  let n = 0;
  const loadMutant = async (from, to) => {
    const source = fs.readFileSync(path.join(utils, 'starshipGenes.ts'), 'utf-8');
    assert.ok(source.includes(from), `mutation anchor missing: ${from} (utils/starshipGenes.ts no longer has this shape)`);
    const body = source.replace(from, to).replace(/from '(\.\/[A-Za-z]+\.ts)'/g, (_, rel) => `from '${abs(rel.slice(2))}'`);
    const out = path.join(dir, `mutant-${n++}.ts`);
    fs.writeFileSync(out, body);
    return import(pathToFileURL(out).href);
  };
  const long = syntheticSequence();
  const outputs = (m) => {
    const v = m.starshipGenesView(report((r) => { r.genes_outside_bgcs[2].gene_prediction_flags = ['weak_gene_model']; }));
    const w = m.starshipGenesView(wholeSequenceReport());
    const l = m.starshipGenesView(long);
    const shown = (view2, choice) => { const s = m.shownGenes(view2.rows, choice); return [s.chosenCount, s.matching.map((row) => row.locusTag), s.pageRows.length, s.page, s.pages, s.first, s.last, m.showingWords(s)]; };
    const skipped = m.starshipGenesView(report((r) => { for (const g of [...r.genes_outside_bgcs, ...r.bgcs[0].genes]) delete g.annotations.corefinder_function; }));
    const named = m.starshipGenesView(report((r) => { r.genes_outside_bgcs[1].gene_name = 'abcX'; }));
    return JSON.stringify([
      [skipped.showCorefinderColumn, skipped.rows.filter((row) => row.corefinder !== null).length],
      m.starshipGenesView(null),
      shown(named, { table: 'all', q: 'abcx', page: null, gene: '' }),
      shown(l, { table: 'all', q: '1', page: null, gene: '' }),
      v.rows.map((row) => [row.locusTag, row.clusterIds, row.bgcIds, row.detectors, row.corefinder, row.marks.length, row.modelFlag?.code ?? null]),
      [v.outsideCount, v.inClusterCount, v.showClusterColumn, v.showCorefinderColumn, v.showStarshipColumn, v.lengthBp, v.sequenceId],
      [w.showClusterColumn, w.outsideCount, w.rows.map((row) => row.clusterIds.length)],
      [m.starshipGenesView(report((r) => delete r.metadata.gene_prediction)).lengthBp],
      m.starshipGenesView(report((r) => delete r.genes_outside_bgcs)),
      shown(v, { table: 'all', q: '', page: null, gene: '' }),
      shown(v, { table: 'outside', q: '', page: null, gene: '' }),
      shown(v, { table: 'all', q: 'CAPTAIN', page: null, gene: '' }),
      shown(v, { table: 'all', q: ' bgc_001 ', page: null, gene: '' }),
      shown(v, { table: 'all', q: 'zzz', page: null, gene: '' }),
      shown(l, { table: 'all', q: '', page: null, gene: '' }),
      shown(l, { table: 'all', q: '', page: 99, gene: '' }),
      shown(l, { table: 'all', q: '', page: 0, gene: '' }),
      shown(l, { table: 'all', q: '', page: null, gene: l.rows[349].locusTag }),
      shown(l, { table: 'all', q: '', page: 2, gene: l.rows[349].locusTag }),
      shown(l, { table: 'outside', q: 'g0', page: 2, gene: '' }),
      ['BGC_001_SSB000683.1', 'BGC_007b_Redu', 'BGC_012', 'custom'].map(m.shortClusterId),
      m.weakModelWords({ word: 'Weak', code: 'weak_gene_model' }),
      [m.GENES_PAGE_SIZE, m.GENES_TABLE_WIDE_QUERY],
    ]);
  };
  const real = outputs(sg);
  const MUTANTS = [
    ['the page is not a hundred', 'export const GENES_PAGE_SIZE = 100;', 'export const GENES_PAGE_SIZE = 50;'],
    ['another window for the sticky header', "'(min-width: 1280px) and (min-height: 501px)'", "'(min-width: 1280px)'"],
    ['the whole-sequence BGC is a cluster of a gene', 'clusterIds: entry.bgcIds.filter((id) => !wholeIds.has(id)),', 'clusterIds: entry.bgcIds,'],
    ['the detectors are not carried', 'detectors: found?.detectors ?? [],', 'detectors: [],'],
    ['the marks are not carried', 'marks: found?.marks ?? [],', 'marks: [],'],
    ['CoreFinder\'s label is not carried', 'corefinder: corefinderCell(entry.gene, all.labels),', 'corefinder: null,'],
    ['the weak flag is not carried', 'modelFlag: geneModelFlag(entry.gene),', 'modelFlag: null,'],
    ['the outside count is the whole-sequence BGC\'s too', 'outsideCount: rows.filter((row) => row.bgcIds.length === 0).length,', 'outsideCount: rows.filter((row) => row.clusterIds.length === 0).length,'],
    ['the cluster column for every Starship', 'showClusterColumn: rows.some((row) => row.clusterIds.length > 0),', 'showClusterColumn: true,'],
    ['CoreFinder\'s column for every Starship', 'showCorefinderColumn: rows.some((row) => row.corefinder !== null),', 'showCorefinderColumn: true,'],
    ['the length is the farthest gene', 'lengthBp: summary?.input_length_bp ?? null,', 'lengthBp: summary?.input_length_bp ?? 0,'],
    ['a genome has genes', 'if (!report) return { state: \'not_applicable\' };', ''],
    ['the table `outside` lists every gene', "const chosen = choice.table === 'outside' ? rows.filter((row) => row.bgcIds.length === 0) : rows;", 'const chosen = rows;'],
    ['the filter is case sensitive', 'const needle = term.trim().toLowerCase();', 'const needle = term.trim();'],
    ['the filter does not trim', 'const needle = term.trim().toLowerCase();', 'const needle = term.toLowerCase();'],
    ['the filter does not read the cluster', 'row.clusterIds.some((id) => id.toLowerCase().includes(needle)) ||', ''],
    ['the filter does not read the marks', 'row.marks.some((mark) => mark.text.toLowerCase().includes(needle))', 'false'],
    ['the filter does not read the name', "(geneSymbol(row.gene)?.name ?? '').toLowerCase().includes(needle) ||", ''],
    ['a gene is not brought to its page', 'const wanted = choice.page ?? (atGene >= 0 ? Math.floor(atGene / pageSize) + 1 : 1);', 'const wanted = choice.page ?? 1;'],
    ['the page of the address is not respected', 'const wanted = choice.page ?? (atGene >= 0 ? Math.floor(atGene / pageSize) + 1 : 1);', 'const wanted = atGene >= 0 ? Math.floor(atGene / pageSize) + 1 : (choice.page ?? 1);'],
    ['a page past the end is shown', 'const page = Math.min(Math.max(1, wanted), pages);', 'const page = Math.max(1, wanted);'],
    ['a page below 1 is shown', 'const page = Math.min(Math.max(1, wanted), pages);', 'const page = Math.min(wanted, pages);'],
    ['the first of a page is counted from 0', 'first: pageRows.length === 0 ? 0 : (page - 1) * pageSize + 1,', 'first: pageRows.length === 0 ? 0 : (page - 1) * pageSize,'],
    ['no gene matches is not said', "if (shown.matching.length === 0) return 'No gene matches';", ''],
    ['a filter is not said', "return shown.matching.length === shown.chosenCount ? `Showing ${range} ${noun}` : `Showing ${range} matching genes (${n(shown.chosenCount)} in all)`;", 'return `Showing ${range} ${noun}`;'],
    ['a cluster has no counter', 'const match = /^(BGC_\\d+[a-z]?)(?:_|$)/.exec(id);', 'const match = null;'],
  ];
  for (const [name, from, to] of MUTANTS) {
    it(`notices: ${name}`, async () => {
      const mutant = await loadMutant(from, to);
      let found;
      try {
        found = outputs(mutant);
      } catch (error) {
        found = `the reader stopped: ${error.message}`;
      }
      assert.notStrictEqual(found, real, `the battery did not notice: ${name}`);
    });
  }
});
