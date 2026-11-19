// T800: the counting helpers the sections of a dashboard share (`utils/dashboardTallies.ts`): the records by one reading, by two, the records of a role, the bases under a set of genes counted once.
// The records are REAL, cut down (`dashboardParts.records.json`: the 46 genes of the Starship SSB002279.1 and its cluster, and 55 genes of the first three clusters and all 81 clusters of the genome
// GCA_012959155.1, Fusarium avenaceum KA13, copied from the snapshots of docs/redesign/mockups/data/). Where the result already holds a count (`starship_summary.tsv` of the final output, the
// `class_summary` and `tier_summary` of the report) the tallies are compared with it; the rest is checked against a brute-force count written here, and against mutants of the module's source.
import { after, describe, it } from 'node:test';
import assert from 'node:assert';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

import * as tallies from '../utils/dashboardTallies.ts';

const here = path.dirname(fileURLToPath(import.meta.url));
const RECORDS = JSON.parse(fs.readFileSync(path.join(here, 'dashboardParts.records.json'), 'utf-8'));
const SHIP = RECORDS.starship;
const GENOME = RECORDS.genome;
const toObject = (entries) => Object.fromEntries(entries);

describe('the tallies agree with the counts the final output already holds (T800)', () => {
  it('counts the 46 genes the Starship keeps, as starship_summary.tsv does (genes_kept, genes_annotated)', () => {
    assert.strictEqual(SHIP.genes.length, Number(SHIP.summary.genes_kept));
    assert.strictEqual(SHIP.genes.length - tallies.countMissing(SHIP.genes, (g) => g.role), Number(SHIP.summary.genes_annotated), 'every kept gene has a role: the annotated genes');
    assert.strictEqual(SHIP.genes.length - tallies.countMissing(SHIP.genes, (g) => g.level), 46);
  });

  it('counts the clusters by class as starship_summary.tsv writes classes_detected, and the cluster\'s own genes as the cluster does', () => {
    const classes = tallies.tallyBy(SHIP.clusters, (c) => c.class).map(([name, n]) => `${name}=${n}`).join(';');
    assert.strictEqual(classes, SHIP.summary.classes_detected);
    assert.strictEqual(SHIP.clusters.length, Number(SHIP.summary.bgc_count));
    assert.strictEqual(SHIP.clusters.length, Number(SHIP.summary.bgcs_detected));
    const inside = tallies.where(SHIP.genes, (g) => g.cluster, SHIP.clusters[0].id);
    assert.strictEqual(inside.length, SHIP.clusters[0].genes, 'the genes that name the cluster are as many as the cluster says');
    assert.strictEqual(tallies.countMissing(SHIP.genes, (g) => g.cluster), SHIP.genes.length - SHIP.clusters[0].genes, 'the others have no cluster, and are counted as having none');
  });

  it('counts the Starship machinery by family and state as the summary writes its components', () => {
    const cross = tallies.crossTally(SHIP.components, (c) => c.family, (c) => c.state);
    const written = [...cross.rows].sort().map((family) => cross.cols.filter((state) => cross.count(family, state) > 0).map((state) => `${family}:${state}=${cross.count(family, state)}`).join(',')).join(';');
    assert.strictEqual(written, SHIP.summary.components.split(';').sort().join(';'), 'tyr:intact=1;myb:disrupted=1;nlr:intact=1');
    assert.strictEqual(cross.total, SHIP.components.length);
    assert.strictEqual(cross.missing, 0);
  });

  it('counts the clusters of the genome by class and by tier as the report summarises them', () => {
    assert.deepStrictEqual(toObject(tallies.tallyBy(GENOME.clusters, (c) => c.class)), GENOME.class_summary);
    assert.deepStrictEqual(toObject(tallies.tallyBy(GENOME.clusters, (c) => c.tier)), Object.fromEntries(Object.entries(GENOME.tier_summary).filter(([, n]) => n > 0)), 'a tier no cluster has is not a tally entry');
    assert.strictEqual(GENOME.clusters.length, 81);
  });

  it('counts the genes of each cluster as the cluster says (the cut genes are the genes of three whole clusters)', () => {
    const byCluster = toObject(tallies.tallyBy(GENOME.genes, (g) => g.cluster));
    assert.strictEqual(Object.keys(byCluster).length, 3);
    for (const [id, n] of Object.entries(byCluster)) assert.strictEqual(n, GENOME.clusters.find((c) => c.id === id).genes, id);
  });
});

describe('tally and tallyBy (T800)', () => {
  it('orders by count, then by name, and leaves out a record with no value', () => {
    assert.deepStrictEqual(tallies.tally(['b', 'a', 'b', null, 'c', undefined, 'a', '', '  ', 'b']), [['b', 3], ['a', 2], ['c', 1]]);
    assert.deepStrictEqual(tallies.tally(['y', 'x']), [['x', 1], ['y', 1]], 'a tie is in the order of the names');
    assert.deepStrictEqual(tallies.tally([]), []);
    assert.deepStrictEqual(tallies.tally([2, 10, 2]), [[2, 2], [10, 1]]);
    assert.deepStrictEqual(tallies.tally([0, 0, 1]), [[0, 2], [1, 1]], 'a 0 is a value');
  });

  it('counts the roles of the 46 real genes, the commonest first', () => {
    assert.deepStrictEqual(tallies.tallyBy(SHIP.genes, (g) => g.role), [['unknown_conserved', 27], ['unknown', 8], ['regulation', 5], ['starship_machinery', 3], ['tailoring', 2], ['scaffold_biosynthesis', 1]]);
    assert.deepStrictEqual(tallies.tallyBy(SHIP.genes, (g) => g.level), [['E3', 30], ['E5', 8], ['E1', 6], ['E2', 2]]);
  });

  it('says how many records have no value, apart from the tally', () => {
    const genes = [{ tm: 0 }, { tm: null }, { tm: 3 }, {}];
    assert.strictEqual(tallies.countMissing(genes, (g) => g.tm), 2, 'null and absent; a 0 is a value');
    assert.deepStrictEqual(tallies.tallyBy(genes, (g) => g.tm), [[0, 1], [3, 1]]);
  });

  it('counts a real field that is null for some genes without calling the null a value', () => {
    const withHelices = tallies.tallyBy(SHIP.genes, (g) => g.tm_count);
    assert.strictEqual(tallies.countMissing(SHIP.genes, (g) => g.tm_count) + withHelices.reduce((sum, [, n]) => sum + n, 0), SHIP.genes.length, 'every gene is either counted or missing');
  });
});

describe('where, the genes of a role (T800)', () => {
  it('keeps the genes of one role, or of several, in their order', () => {
    const regulators = tallies.where(SHIP.genes, (g) => g.role, 'regulation');
    assert.strictEqual(regulators.length, 5);
    assert.deepStrictEqual(regulators.map((g) => g.locus_tag), SHIP.genes.filter((g) => g.role === 'regulation').map((g) => g.locus_tag));
    assert.strictEqual(tallies.where(SHIP.genes, (g) => g.role, 'tailoring', 'scaffold_biosynthesis').length, 3);
    assert.deepStrictEqual(tallies.where(SHIP.genes, (g) => g.role), [], 'no value asked for, no gene');
    assert.deepStrictEqual(tallies.where(SHIP.genes, (g) => g.role, 'transport'), []);
  });
  it('counts the genome\'s genes of a role as the tally does', () => {
    const roles = toObject(tallies.tallyBy(GENOME.genes, (g) => g.role));
    for (const [role, n] of Object.entries(roles)) assert.strictEqual(tallies.where(GENOME.genes, (g) => g.role, role).length, n, role);
  });
});

describe('crossTally: the records by two readings (T800)', () => {
  it('counts the real genes by role and by level, with the total of each row and each column', () => {
    const cross = tallies.crossTally(SHIP.genes, (g) => g.role, (g) => g.level);
    assert.deepStrictEqual([...cross.rows], ['unknown_conserved', 'unknown', 'regulation', 'starship_machinery', 'tailoring', 'scaffold_biosynthesis']);
    assert.deepStrictEqual([...cross.cols], ['E3', 'E5', 'E1', 'E2']);
    // a brute-force count of every cell
    for (const role of cross.rows) {
      for (const level of cross.cols) assert.strictEqual(cross.count(role, level), SHIP.genes.filter((g) => g.role === role && g.level === level).length, `${role} ${level}`);
      assert.strictEqual(cross.rowTotal(role), SHIP.genes.filter((g) => g.role === role).length);
    }
    for (const level of cross.cols) assert.strictEqual(cross.colTotal(level), SHIP.genes.filter((g) => g.level === level).length);
    assert.strictEqual(cross.total, 46);
    assert.strictEqual(cross.missing, 0);
    assert.strictEqual(cross.rows.reduce((sum, r) => sum + cross.rowTotal(r), 0), cross.total, 'the row totals add up to all');
    assert.strictEqual(cross.cols.reduce((sum, c) => sum + cross.colTotal(c), 0), cross.total, 'the column totals add up to all');
    assert.strictEqual(cross.count('nothing', 'E1'), 0, 'a pair nobody has is 0');
  });

  it('puts a record that lacks either reading in no cell, and says how many', () => {
    const items = [{ a: 'x', b: 1 }, { a: 'x', b: null }, { a: null, b: 1 }, { a: 'y', b: 2 }, { a: 'x', b: 1 }];
    const cross = tallies.crossTally(items, (i) => i.a, (i) => i.b);
    assert.strictEqual(cross.total, 3);
    assert.strictEqual(cross.missing, 2);
    assert.strictEqual(cross.rowTotal('x'), 2, 'the row total counts the records that have both');
    assert.strictEqual(cross.count('x', 1), 2);
  });

  it('follows the order it is given, and keeps a value no record has as an empty row', () => {
    const items = [{ a: 'x', b: 1 }, { a: 'y', b: 2 }, { a: 'y', b: 2 }];
    const cross = tallies.crossTally(items, (i) => i.a, (i) => i.b, { rows: ['x', 'y', 'z'], cols: [2, 1] });
    assert.deepStrictEqual([...cross.rows], ['x', 'y', 'z']);
    assert.deepStrictEqual([...cross.cols], [2, 1]);
    assert.strictEqual(cross.rowTotal('z'), 0);
    assert.strictEqual(cross.count('y', 2), 2);
  });

  it('does not mix the string "1" and the number 1', () => {
    const cross = tallies.crossTally([{ a: 1, b: 'p' }, { a: '1', b: 'p' }], (i) => i.a, (i) => i.b);
    assert.strictEqual(cross.count(1, 'p'), 1);
    assert.strictEqual(cross.count('1', 'p'), 1);
  });
});

describe('basesCoveredOnce: the bases under the genes, each once (T800)', () => {
  /** A brute-force count: one flag for each base. */
  const brute = (spans, length) => {
    const covered = new Uint8Array(length + 2);
    for (const { start, end } of spans) for (let base = start; base <= end; base += 1) covered[base] = 1;
    return covered.reduce((sum, x) => sum + x, 0);
  };

  it('counts a span as its length and two overlapping spans as their union', () => {
    assert.strictEqual(tallies.basesCoveredOnce([{ start: 1, end: 3 }]), 3, '1-based inclusive: 1 to 3 is three bases');
    assert.strictEqual(tallies.basesCoveredOnce([{ start: 1, end: 10 }, { start: 5, end: 15 }]), 15);
    assert.strictEqual(tallies.basesCoveredOnce([{ start: 1, end: 10 }, { start: 11, end: 20 }]), 20, 'touching spans are two runs of bases');
    assert.strictEqual(tallies.basesCoveredOnce([{ start: 5, end: 8 }, { start: 6, end: 7 }]), 4, 'a span inside another adds nothing');
    assert.strictEqual(tallies.basesCoveredOnce([{ start: 20, end: 30 }, { start: 1, end: 5 }]), 16, 'any order');
    assert.strictEqual(tallies.basesCoveredOnce([{ start: 7, end: 7 }]), 1);
    assert.strictEqual(tallies.basesCoveredOnce([]), 0);
  });

  it('covers nothing with a span that is not a span', () => {
    for (const bad of [{ start: 5, end: 4 }, { start: 0, end: 4 }, { start: 1.5, end: 4 }, { start: NaN, end: 3 }, { start: 2, end: Infinity }]) assert.strictEqual(tallies.basesCoveredOnce([bad]), 0, JSON.stringify(bad));
    assert.strictEqual(tallies.basesCoveredOnce([{ start: 5, end: 4 }, { start: 1, end: 2 }]), 2, 'a span that is not one is no obstacle to the others');
  });

  it('counts the 46 real genes of the element under one base each: 54 % of 93,334 bp, where the sum of their lengths says 55 %', () => {
    const length = Number(SHIP.summary.element_length_bp);
    const covered = tallies.basesCoveredOnce(SHIP.genes);
    assert.strictEqual(covered, brute(SHIP.genes, length), 'agrees with the one-flag-per-base count');
    const summed = SHIP.genes.reduce((sum, g) => sum + g.end - g.start + 1, 0);
    assert.ok(summed > covered, 'genes overlap on this element: summing their lengths counts some bases twice');
    assert.strictEqual(Math.round((covered / length) * 100), 54);
    assert.strictEqual(Math.round((summed / length) * 100), 55);
  });

  it('counts the real genes of the genome\'s three clusters as the one-flag-per-base count does, scaffold by scaffold', () => {
    const byScaffold = new Map();
    for (const cluster of GENOME.clusters) byScaffold.set(cluster.id, cluster.scaffold);
    const scaffolds = new Map();
    for (const gene of GENOME.genes) {
      const scaffold = byScaffold.get(gene.cluster);
      scaffolds.set(scaffold, [...(scaffolds.get(scaffold) ?? []), gene]);
    }
    for (const [scaffold, genes] of scaffolds) {
      const top = Math.max(...genes.map((g) => g.end));
      assert.strictEqual(tallies.basesCoveredOnce(genes), brute(genes, top), scaffold);
    }
  });
});

describe('takeTop: what is shown of how many (T800)', () => {
  it('cuts a tally and says how many entries there were', () => {
    const roles = tallies.tallyBy(SHIP.genes, (g) => g.role);
    const top = tallies.takeTop(roles, 4);
    assert.deepStrictEqual(top.shown, roles.slice(0, 4));
    assert.strictEqual(top.of, 6);
    assert.strictEqual(top.more, 2);
    assert.deepStrictEqual(tallies.takeTop(roles, 10).shown, roles);
    assert.strictEqual(tallies.takeTop(roles, 10).more, 0);
    assert.deepStrictEqual(tallies.takeTop(roles, -3).shown, []);
  });
});

describe('mutants of utils/dashboardTallies.ts are noticed', () => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'dashboard-tallies-'));
  after(() => fs.rmSync(dir, { recursive: true, force: true }));
  const source = fs.readFileSync(path.join(here, '..', 'utils', 'dashboardTallies.ts'), 'utf-8');
  let n = 0;
  const load = async (from, to) => {
    assert.ok(source.includes(from), `mutation anchor missing: ${from}`);
    const file = path.join(dir, `tallies-mutant-${n++}.ts`);
    fs.writeFileSync(file, source.replace(from, to));
    return import(pathToFileURL(file).href);
  };
  const wrong = (m) => {
    const found = [];
    const roles = JSON.stringify(m.tallyBy(SHIP.genes, (g) => g.role));
    if (roles !== JSON.stringify([['unknown_conserved', 27], ['unknown', 8], ['regulation', 5], ['starship_machinery', 3], ['tailoring', 2], ['scaffold_biosynthesis', 1]])) found.push('the roles of the real genes');
    if (JSON.stringify(m.tally(['y', 'x'])) !== '[["x",1],["y",1]]') found.push('a tie is in the order of the names');
    if (JSON.stringify(m.tally(['a', null, '', ' ', 'a'])) !== '[["a",2]]') found.push('a blank is no value');
    if (JSON.stringify(m.tally([0, 0, 1])) !== '[[0,2],[1,1]]') found.push('a 0 is a value');
    if (m.countMissing([{ v: 0 }, { v: null }, {}], (r) => r.v) !== 2) found.push('countMissing');
    if (JSON.stringify(m.where(SHIP.genes, (g) => g.role, 'regulation').length) !== '5') found.push('where');
    const cross = m.crossTally(SHIP.genes, (g) => g.role, (g) => g.level);
    if (cross.count('regulation', 'E1') !== SHIP.genes.filter((g) => g.role === 'regulation' && g.level === 'E1').length) found.push('a cell');
    if (cross.rowTotal('regulation') !== 5 || cross.colTotal('E2') !== 2 || cross.total !== 46) found.push('the totals');
    const gaps = m.crossTally([{ a: 'x', b: 1 }, { a: 'x', b: null }, { a: null, b: 1 }], (i) => i.a, (i) => i.b);
    if (gaps.total !== 1 || gaps.missing !== 2 || gaps.rowTotal('x') !== 1) found.push('a record that lacks a reading is in no cell');
    if (m.basesCoveredOnce([{ start: 1, end: 3 }]) !== 3) found.push('1-based inclusive');
    if (m.basesCoveredOnce([{ start: 1, end: 10 }, { start: 5, end: 15 }]) !== 15) found.push('overlapping spans');
    if (m.basesCoveredOnce([{ start: 5, end: 8 }, { start: 6, end: 7 }]) !== 4) found.push('a span inside another');
    if (m.basesCoveredOnce([{ start: 20, end: 30 }, { start: 1, end: 5 }]) !== 16) found.push('spans in any order');
    if (m.basesCoveredOnce(SHIP.genes) !== tallies.basesCoveredOnce(SHIP.genes)) found.push('the real genes');
    if (m.basesCoveredOnce([{ start: 5, end: 4 }]) !== 0) found.push('a span with its end before its start');
    if (m.basesCoveredOnce([{ start: 1.5, end: 4 }]) !== 0 || m.basesCoveredOnce([{ start: 0, end: 4 }]) !== 0) found.push('a coordinate that is not a 1-based whole number covers nothing');
    if (m.takeTop([['a', 2], ['b', 1]], 1).more !== 1) found.push('takeTop');
    return found;
  };
  it('the real module is right', () => assert.deepStrictEqual(wrong(tallies), []));
  const MUTANTS = [
    ['the commonest comes last', 'if (b[1] !== a[1]) return b[1] - a[1];', 'if (b[1] !== a[1]) return a[1] - b[1];'],
    ['a tie is not ordered', 'return x < y ? -1 : x > y ? 1 : 0;', 'return 0;'],
    ['a blank is a value', "!(typeof value === 'string' && value.trim() === '')", 'true'],
    ['a null is a value', 'value !== null && value !== undefined &&', 'value !== null &&'],
    ['a 0 is no value', 'const isValue = (value: unknown): boolean =>', 'const isValue = (value: unknown): boolean => value !== 0 &&'],
    ['the genes of a role include every gene', 'return value !== null && value !== undefined && wanted.has(value);', 'return true;'],
    ['a record that lacks a reading is counted', 'if (!isValue(r) || !isValue(c)) {', 'if (false) {'],
    ['the column totals count the rows', 'colCounts.set(c as C, (colCounts.get(c as C) ?? 0) + 1);', 'colCounts.set(c as C, (colCounts.get(c as C) ?? 0) + 2);'],
    ['the cells forget the column', 'return `${typeof r}:${String(r)}|${typeof c}:${String(c)}`', 'return `${typeof r}:${String(r)}`'],
    ['the genes are summed, not united', 'covered += Math.max(0, end - Math.max(start - 1, reach));', 'covered += end - start + 1;'],
    ['a span counts one base too few', 'covered += Math.max(0, end - Math.max(start - 1, reach));', 'covered += Math.max(0, end - Math.max(start, reach));'],
    ['the spans are not sorted', '.sort((a, b) => a.start - b.start || a.end - b.end);', ';'],
    ['a span from position 0 counts', 's.start >= 1 &&', ''],
    ['a fractional coordinate counts', 'Number.isInteger(s.start) && Number.isInteger(s.end) &&', ''],
    ['takeTop forgets what it cut', 'more: Math.max(0, entries.length - n)', 'more: 0'],
  ];
  for (const [name, from, to] of MUTANTS) {
    it(`the table catches: ${name}`, async () => {
      let found;
      try {
        found = wrong(await load(from, to));
      } catch (error) {
        found = [`the mutant does not run: ${error.message}`];
      }
      assert.ok(found.length > 0, `the mutant "${name}" is not noticed`);
    });
  }
});
