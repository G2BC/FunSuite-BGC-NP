// T800: the arithmetic of the dashboard's chart parts (`utils/chartGeometry.ts`): shares, shades, the sectors of a donut and the arcs of rings, the round maximum and the ticks of an axis, the
// ruler of a sequence, and the columns of an icicle. Pure, so it is read here without a browser: tables of the values the mock-ups' Python functions give, invariants over the real records
// (`dashboardParts.records.json`), and mutants of the module's source.
import { after, describe, it } from 'node:test';
import assert from 'node:assert';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

import * as geo from '../utils/chartGeometry.ts';

const here = path.dirname(fileURLToPath(import.meta.url));
const RECORDS = JSON.parse(fs.readFileSync(path.join(here, 'dashboardParts.records.json'), 'utf-8'));

describe('counts, shares and shades (T800)', () => {
  it('writes a count with thousands separators and leaves a fraction as it is', () => {
    assert.strictEqual(geo.formatCount(0), '0');
    assert.strictEqual(geo.formatCount(1685), '1,685');
    assert.strictEqual(geo.formatCount(1234567), '1,234,567');
    assert.strictEqual(geo.formatCount(0.25), '0.25');
  });

  it('takes the share of a whole, and 0 where the whole is 0, never NaN', () => {
    assert.strictEqual(geo.shareOf(1, 4), 0.25);
    assert.strictEqual(geo.shareOf(0, 4), 0);
    assert.strictEqual(geo.shareOf(3, 0), 0);
    assert.strictEqual(geo.shareOf(-2, 4), 0);
    assert.strictEqual(geo.percentWords(1, 3), '33%');
    assert.strictEqual(geo.percentWords(2, 3), '67%');
    assert.strictEqual(geo.percentWords(0, 0), '0%');
  });

  it('draws a bar as a share of the largest, at least 1.5 % for a count above zero and none for zero', () => {
    assert.strictEqual(geo.barWidth(50, 100), 50);
    assert.strictEqual(geo.barWidth(1, 1000), 1.5);
    assert.strictEqual(geo.barWidth(0, 100), 0);
    assert.strictEqual(geo.barWidth(5, 0), 0);
    assert.strictEqual(geo.barWidth(120, 100), 100, 'never wider than the largest');
    assert.strictEqual(geo.barWidth(NaN, 100), 0);
  });

  it('shades a cell in five steps by its share of the row: none, then three bounds, then the rest', () => {
    const steps = [0, 0.001, 0.15, 0.1501, 0.35, 0.3501, 0.6, 0.6001, 1].map((share) => geo.heatStep(share));
    assert.deepStrictEqual(steps, [0, 1, 1, 2, 2, 3, 3, 4, 4]);
    assert.strictEqual(geo.heatStep(NaN), 0);
    assert.strictEqual(geo.heatStep(-1), 0);
    let last = 0;
    for (let share = 0; share <= 1.0001; share += 0.005) {
      const step = geo.heatStep(share);
      assert.ok(step >= last, 'a larger share is never a lighter step');
      last = step;
    }
  });

  it('words a list of parts for an accessible name', () => {
    assert.strictEqual(geo.partsWords([{ label: 'Terpene', count: 22 }, { label: 'PKS', count: 1400 }]), 'Terpene 22, PKS 1,400');
  });
});

describe('the sectors of a donut (T800)', () => {
  /** Every number of a path, in order. */
  const numbers = (d) => [...d.matchAll(/-?\d+(?:\.\d+)?/g)].map((m) => Number(m[0]));

  it('has no sector for no count, for zeros and for a total of 0', () => {
    assert.deepStrictEqual(geo.donutSectors([]), []);
    assert.deepStrictEqual(geo.donutSectors([0, 0]), []);
    assert.deepStrictEqual(geo.donutSectors([3, 0, 1]).map((s) => s.index), [0, 2], 'a part of 0 is no sector, and the others keep their index');
  });

  it('shares the circle in proportion, clockwise from the top', () => {
    const sectors = geo.donutSectors([27, 8, 5, 3, 2, 1]);
    assert.strictEqual(sectors.length, 6);
    assert.ok(Math.abs(sectors.reduce((sum, s) => sum + s.share, 0) - 1) < 1e-9);
    assert.ok(Math.abs(sectors[0].share - 27 / 46) < 1e-9);
    // the first sector starts at the top (x = centre) a little after the gap, and every sector's path stays on the two circles
    const { centre, outer, inner } = geo.DONUT;
    for (const sector of sectors) {
      const n = numbers(sector.d);
      // M x y A R R 0 large 1 x y L x y A r r 0 large 0 x y Z
      const points = [[n[0], n[1]], [n[7], n[8]], [n[9], n[10]], [n[16], n[17]]];
      assert.ok(Math.abs(Math.hypot(points[0][0] - centre, points[0][1] - centre) - outer) < 0.02, 'the start is on the outer circle');
      assert.ok(Math.abs(Math.hypot(points[1][0] - centre, points[1][1] - centre) - outer) < 0.02, 'the end is on the outer circle');
      assert.ok(Math.abs(Math.hypot(points[2][0] - centre, points[2][1] - centre) - inner) < 0.02, 'the inner edge is on the inner circle');
      assert.ok(Math.abs(Math.hypot(points[3][0] - centre, points[3][1] - centre) - inner) < 0.02);
      assert.strictEqual(sector.evenOdd, false);
    }
    const firstStart = numbers(sectors[0].d);
    assert.ok(firstStart[0] > geo.DONUT.centre && firstStart[0] < geo.DONUT.centre + 3 && firstStart[1] < geo.DONUT.centre - 60, 'the first sector begins just right of the top');
  });

  it('sets the large-arc flag for a sector over half the circle, and only for it', () => {
    const [big, small] = geo.donutSectors([3, 1]);
    assert.strictEqual(numbers(big.d)[5], 1);
    assert.strictEqual(numbers(small.d)[5], 0);
  });

  it('draws one part as a whole ring with a hole, by the even-odd rule', () => {
    const [only] = geo.donutSectors([5]);
    assert.strictEqual(only.evenOdd, true);
    assert.strictEqual(only.share, 1);
    assert.strictEqual((only.d.match(/M /g) ?? []).length, 2, 'an outer and an inner circle');
  });

  it('leaves no gap where a sector is too thin to lose one', () => {
    const sectors = geo.donutSectors([1000, 1]);
    assert.strictEqual(sectors.length, 2);
    assert.notStrictEqual(sectors[1].d, '', 'a thin sector is still a sector');
  });
});

describe('the arcs of concentric rings (T800)', () => {
  it('has the largest outside, three quarters of its circle, the others in proportion', () => {
    const arcs = geo.ringArcs([8, 4, 2]);
    assert.deepStrictEqual(arcs.map((a) => a.index), [0, 1, 2]);
    assert.ok(arcs[0].radius > arcs[1].radius && arcs[1].radius > arcs[2].radius);
    assert.ok(Math.abs(arcs[0].dash - arcs[0].circumference * 0.75) < 1e-9);
    assert.ok(Math.abs(arcs[1].dash - arcs[0].circumference * 0.75 * (4 / 8) * (arcs[1].circumference / arcs[0].circumference)) < 1e-9);
  });
  it('keeps eight rings, none for a count of 0 and none for nothing', () => {
    assert.strictEqual(geo.ringArcs(Array(12).fill(3)).length, 8);
    assert.deepStrictEqual(geo.ringArcs([4, 0, 2]).map((a) => a.index), [0, 2]);
    assert.deepStrictEqual(geo.ringArcs([]), []);
    assert.deepStrictEqual(geo.ringArcs([0, 0]), []);
  });
});

describe('the axes of a scatter and the ruler of a sequence (T800)', () => {
  it('ends an axis at a round value with at most five intervals, ticks on the steps 1, 2 or 5', () => {
    const table = [
      [190, 200, [0, 50, 100, 150, 200]],
      [97, 100, [0, 20, 40, 60, 80, 100]],
      [12, 15, [0, 5, 10, 15]],
      [1, 1, [0, 0.2, 0.4, 0.6, 0.8, 1]],
      [1450, 1500, [0, 500, 1000, 1500]],
      [7, 8, [0, 2, 4, 6, 8]],
    ];
    for (const [value, max, ticks] of table) {
      const scale = geo.niceScale(value);
      assert.strictEqual(scale.max, max, `max for ${value}`);
      assert.deepStrictEqual(scale.ticks, ticks, `ticks for ${value}`);
      assert.ok(scale.max >= value, 'the axis holds the value');
      assert.ok(scale.ticks.length - 1 <= 5, 'at most five intervals');
    }
  });
  it('is a unit axis for nothing to scale, and never loops', () => {
    for (const value of [0, -4, NaN, Infinity, undefined]) assert.deepStrictEqual(geo.niceScale(value).ticks, [0, 0.2, 0.4, 0.6, 0.8, 1], String(value));
  });
  it('holds the real cluster sizes: every cluster of the genome sits on its axis', () => {
    const lengths = RECORDS.genome.clusters.map((c) => (c.end - c.start + 1) / 1000);
    const scale = geo.niceScale(Math.max(...lengths));
    assert.ok(lengths.every((x) => x <= scale.max));
    const genes = geo.niceScale(Math.max(...RECORDS.genome.clusters.map((c) => c.genes)));
    assert.ok(RECORDS.genome.clusters.every((c) => c.genes <= genes.max));
  });
  it('puts a value at its percentage along an axis, held to the axis', () => {
    assert.strictEqual(geo.percentAlong(50, 200), 25);
    assert.strictEqual(geo.percentAlong(300, 200), 100);
    assert.strictEqual(geo.percentAlong(-5, 200), 0);
    assert.strictEqual(geo.percentAlong(5, 0), 0);
  });

  it('steps the ruler by the least round step that gives twelve ticks or fewer', () => {
    assert.strictEqual(geo.spanTickStep(500), 100);
    assert.strictEqual(geo.spanTickStep(12_000), 1000);
    assert.strictEqual(geo.spanTickStep(12_001), 2000);
    assert.strictEqual(geo.spanTickStep(93_334), 10_000);
    assert.strictEqual(geo.spanTickStep(1_200_000), 100_000);
    assert.strictEqual(geo.spanTickStep(5_000_000), 500_000);
    assert.strictEqual(geo.spanTickStep(93_334, 6), 20_000, 'a panel asks for six ticks: its labels never touch');
    assert.deepStrictEqual(geo.spanTicks(0, 93_334, 6).map((t) => t.label), ['0 kb', '20 kb', '40 kb', '60 kb', '80 kb']);
  });
  it('prints the ticks of the real element in kb, each at its place', () => {
    const ticks = geo.spanTicks(0, 93_334);
    assert.deepStrictEqual(ticks.map((t) => t.label), ['0 kb', '10 kb', '20 kb', '30 kb', '40 kb', '50 kb', '60 kb', '70 kb', '80 kb', '90 kb']);
    assert.ok(Math.abs(ticks[1].left - (10_000 / 93_334) * 100) < 1e-9);
    assert.strictEqual(ticks[0].left, 0);
    assert.deepStrictEqual(geo.spanTicks(1000, 1400).map((t) => t.label), ['1,000 bp', '1,100 bp', '1,200 bp', '1,300 bp', '1,400 bp'], 'a step under a kilobase is in bases');
    assert.deepStrictEqual(geo.spanTicks(5, 5), []);
    assert.deepStrictEqual(geo.spanTicks(9, 3), []);
    assert.strictEqual(geo.spanTicks(15_000, 40_000)[0].label, '15 kb', 'the first tick is the first round position inside the range');
  });
  it('places a span and keeps it at least a hair wide', () => {
    const box = geo.spanBox(18_646, 50_784, 0, 100_000);
    assert.ok(Math.abs(box.left - 18.646) < 1e-9 && Math.abs(box.width - 32.138) < 1e-9, JSON.stringify(box));
    assert.strictEqual(geo.spanBox(10, 10, 0, 100_000).width, 0.6);
    assert.strictEqual(geo.spanBox(-50, 200, 0, 1000).left, 0, 'a span that starts before the axis is held to it');
    assert.deepStrictEqual(geo.spanBox(1, 2, 5, 5), { left: 0, width: 0 });
  });
});

describe('the columns of an icicle (T800)', () => {
  // the real NP-Classifier paths of the three compounds of the real cluster, and a made-up path that stops early (a record with no class)
  const paths = RECORDS.starship.clusters[0].compounds.map((c) => c.npclassifier);
  const weights = (column) => column.reduce((sum, b) => sum + b.weight, 0);

  it('adds up to the same weight in every column, so a block stands level with its parent', () => {
    for (const list of [paths, [...paths, ['Alkaloids', 'Indole alkaloids'], ['Alkaloids'], ['Polyketides', 'Macrolides', 'Erythromycins', 'Others']], [['A'], ['A', 'B'], ['C', 'D', 'E']]]) {
      const columns = geo.icicleColumns(list);
      for (const column of columns) assert.strictEqual(weights(column), list.length);
      assert.strictEqual(columns.length, Math.max(...list.map((p) => p.length)));
    }
  });
  it('reads the real paths: one pathway, one superclass, one class of three compounds', () => {
    const columns = geo.icicleColumns(paths);
    assert.deepStrictEqual(columns.map((c) => c.map((b) => [b.path.join(' > '), b.weight])), [
      [['Terpenoids', 3]],
      [['Terpenoids > Triterpenoids', 3]],
      [['Terpenoids > Triterpenoids > Hopane and Moretane triterpenoids', 3]],
    ]);
    assert.strictEqual(geo.icicleBusiest(columns), 1);
  });
  it('leaves a gap where a path stops above a level, in its place, and ends a path at a blank name', () => {
    const columns = geo.icicleColumns([['A', 'B'], ['A'], ['C', 'D'], ['E', null, 'X'], ['E', '', 'Y']]);
    assert.deepStrictEqual(columns[1].map((b) => [b.path.join('>'), b.weight]), [['', 1], ['A>B', 1], ['C>D', 1], ['', 2]], 'a path that stops comes before the longer paths of its parent; a path with a blank name stops there');
    assert.deepStrictEqual(columns[0].map((b) => [b.path.join('>'), b.weight]), [['A', 2], ['C', 1], ['E', 2]]);
    assert.strictEqual(columns.length, 2, 'the names after a blank are not a level');
    assert.strictEqual(geo.icicleBusiest(columns), 3);
  });
  it('sorts by name so the same items give the same picture, and draws nothing for no path', () => {
    assert.deepStrictEqual(geo.icicleColumns([['b'], ['a']]), geo.icicleColumns([['a'], ['b']]));
    assert.deepStrictEqual(geo.icicleColumns([]), []);
    assert.deepStrictEqual(geo.icicleColumns([[], [null], ['', 'x']]), []);
  });
  it('reads the real compounds of the genome: a compound with no NP-Classifier class (fosfonochlorin: null, null, null) is no block, a ClassyFire path that stops (null at the end) leaves a gap', () => {
    const np = geo.icicleColumns(RECORDS.genome.compounds.map((c) => c.npclassifier));
    assert.strictEqual(np.length, 3);
    for (const column of np) assert.strictEqual(weights(column), 5, 'five of the six compounds have a class');
    assert.deepStrictEqual(np[0].map((b) => [b.path.join(' > '), b.weight]), [['Alkaloids', 1], ['Polyketides', 2], ['Terpenoids', 2]]);
    const cf = geo.icicleColumns(RECORDS.genome.compounds.map((c) => c.classyfire));
    for (const column of cf) assert.strictEqual(weights(column), 6, 'all six have a ClassyFire superclass');
    assert.deepStrictEqual(cf[2].filter((b) => b.path.length === 0).map((b) => b.weight), [1], 'the compound that stops at its class leaves one gap at the third level');
  });
});

describe('mutants of utils/chartGeometry.ts are noticed', () => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'chart-geometry-'));
  after(() => fs.rmSync(dir, { recursive: true, force: true }));
  const source = fs.readFileSync(path.join(here, '..', 'utils', 'chartGeometry.ts'), 'utf-8');
  let n = 0;
  const load = async (from, to) => {
    assert.ok(source.includes(from), `mutation anchor missing: ${from}`);
    const file = path.join(dir, `geometry-mutant-${n++}.ts`);
    fs.writeFileSync(file, source.replace(from, to));
    return import(pathToFileURL(file).href);
  };
  const wrong = (m) => {
    const found = [];
    if (m.shareOf(3, 0) !== 0 || m.shareOf(1, 4) !== 0.25) found.push('shareOf');
    if (m.barWidth(1, 1000) !== 1.5 || m.barWidth(0, 10) !== 0 || m.barWidth(50, 100) !== 50) found.push('barWidth');
    if (JSON.stringify([0, 0.15, 0.1501, 0.35, 0.3501, 0.6, 0.6001].map((s) => m.heatStep(s))) !== '[0,1,2,2,3,3,4]') found.push('heatStep');
    if (m.donutSectors([0, 0]).length !== 0 || m.donutSectors([3, 0, 1]).length !== 2) found.push('donut parts');
    if (!m.donutSectors([5])[0].evenOdd) found.push('a whole ring');
    if (!m.donutSectors([3, 1])[1].d.startsWith('M 6 69.33 A')) found.push('sector start');
    if (m.ringArcs(Array(12).fill(3)).length !== 8 || m.ringArcs([4, 0, 2]).length !== 2) found.push('ring arcs');
    const scale = m.niceScale(190);
    if (scale.max !== 200 || scale.ticks.join() !== '0,50,100,150,200') found.push('niceScale');
    if (m.spanTickStep(12_000) !== 1000 || m.spanTickStep(12_001) !== 2000 || m.spanTickStep(93_334, 6) !== 20_000) found.push('spanTickStep');
    if (m.spanTicks(0, 93_334).map((t) => t.label).join() !== '0 kb,10 kb,20 kb,30 kb,40 kb,50 kb,60 kb,70 kb,80 kb,90 kb') found.push('spanTicks');
    if (m.spanTicks(1000, 1400)[0].label !== '1,000 bp') found.push('ticks under a kilobase');
    if (m.spanBox(10, 10, 0, 100_000).width !== 0.6) found.push('a span is at least a hair wide');
    const columns = m.icicleColumns([['A', 'B'], ['A'], ['C', 'D']]);
    if (columns.some((c) => c.reduce((s, b) => s + b.weight, 0) !== 3)) found.push('icicle columns add up');
    if (columns[1].map((b) => b.path.join('>')).join('|') !== '|A>B|C>D') found.push('icicle gap in place');
    if (m.icicleColumns([['A'], ['B'], ['C', 'D']])[1].map((b) => b.weight).join() !== '2,1') found.push('two paths that stop at one level are one gap');
    if (m.icicleColumns([['b'], ['a']])[0][0].path[0] !== 'a') found.push('icicle sort');
    return found;
  };
  it('the real module is right', () => assert.deepStrictEqual(wrong(geo), []));
  const MUTANTS = [
    ['a share of a whole of 0 is not 0', 'whole > 0 && part > 0 ? part / whole : 0', 'part / whole'],
    ['a bar has no floor', 'Math.max(floor, (count / top) * 100)', '(count / top) * 100'],
    ['a bar of 0 is drawn', 'if (!(count > 0) || !(top > 0)) return 0;', 'if (!(top > 0)) return 0;'],
    ['the first shade bound is 0.2', 'readonly [number, number, number] = [0.15, 0.35, 0.6]', 'readonly [number, number, number] = [0.2, 0.35, 0.6]'],
    ['a share of exactly a bound moves up', 'if (share <= HEAT_BOUNDS[0]) return 1;', 'if (share < HEAT_BOUNDS[0]) return 1;'],
    ['a donut part of 0 is a sector', 'if (!(n > 0)) return;\n    const sweep', 'const sweep'],
    ['one part is not a whole ring', 'if (present === 1) {', 'if (present === 99) {'],
    ['a sector starts at the right', 'return `${num(c + Math.cos(angle) * radius)}', 'return `${num(c + Math.sin(angle) * radius)}'],
    ['a sector has no gap', 'const gap = sweep > gapDegrees * 2 ? gapDegrees : 0;', 'const gap = 0;'],
    ['a ring count of nine is drawn', 'export const MAX_RINGS = 8;', 'export const MAX_RINGS = 9;'],
    ['an axis has twenty intervals', 'niceScale(value: number, maxIntervals = 5)', 'niceScale(value: number, maxIntervals = 20)'],
    ['the ruler step allows thirteen ticks', 'spanBp / step <= 12', 'spanBp / step <= 13'],
    ['a tick label is in bases', "step < 1000 ? `${formatCount(position)} bp`", "step < 99 ? `${formatCount(position)} bp`"],
    ['a span can be a hair', 'Math.max(0.6, ((end - start) / length) * 100)', '((end - start) / length) * 100'],
    ['the icicle has no gaps', 'const key = path.length > level ? JSON.stringify(prefix) : `gap`;', 'const key = JSON.stringify(prefix);'],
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
  it('the table catches: the icicle is not sorted', async () => {
    const found = wrong(await load('.sort((a, b) => {\n      for (let i = 0; i < Math.min(a.length, b.length); i += 1) if (a[i] !== b[i]) return a[i] < b[i] ? -1 : 1;\n      return a.length - b.length;\n    });', ';'));
    assert.ok(found.length > 0);
  });
});
