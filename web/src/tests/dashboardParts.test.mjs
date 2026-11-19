// T800: the dashboard's parts RENDERED (`components/dashboard/DashboardSection.tsx`, `Panel.tsx`, `charts/*`, `components/common/CompoundMark.tsx`), the way `resultStates.test.mjs` renders the result
// views: each part is loaded through Vite's own pipeline, drawn to HTML with `react-dom/server` and read back for what a person would see and a screen reader would hear. The data are REAL records,
// cut down (`dashboardParts.records.json`: the 46 genes of the Starship SSB002279.1, its cluster, its regulators and compounds, and the 81 clusters and the compounds of the genome GCA_012959155.1,
// Fusarium avenaceum KA13; see `dashboardTallies.test.mjs`). No page uses these parts yet and none is added for them: this is the only place they are drawn.
//
// What every part must do (checked for each below): draw its numbers as text or in its accessible name, so the picture is never the only way to read them; name itself; leave out a part of 0 and
// draw NOTHING for no data (an empty string, never an empty frame); show no NaN, undefined or empty bar; and, where it is a link, be a real link with a name. `dashboardHarness.mjs` holds the
// scan that fails an empty component (`emptyDashboardParts`); its own test is the last block.
import { after, before, describe, it } from 'node:test';
import assert from 'node:assert';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

import { decode, emptyDashboardParts, find, readableOf, startHarness } from './dashboardHarness.mjs';
import { crossTally, tallyBy } from '../utils/dashboardTallies.ts';
import { compoundMarks } from '../utils/compoundMarks.ts';
import { DASHBOARD_SECTIONS } from '../utils/dashboardSections.ts';

const here = path.dirname(fileURLToPath(import.meta.url));
const RECORDS = JSON.parse(fs.readFileSync(path.join(here, 'dashboardParts.records.json'), 'utf-8'));
const SHIP = RECORDS.starship;
const GENOME = RECORDS.genome;

let harness;
before(async () => {
  harness = await startHarness();
});
after(async () => {
  await harness?.close();
});

const chart = (file, name, props) => harness.render(`components/dashboard/charts/${file}.tsx`, name, props);
const TONES = ['var(--dv-compound-1)', 'var(--dv-compound-2)', 'var(--dv-compound-3)', 'var(--dv-compound-4)', 'var(--dv-compound-5)', 'var(--dv-compound-6)', 'var(--dv-tone-2)', 'var(--dv-tone-3)'];
const words = (key) => key.replace(/_/g, ' ');
const LEVELS = { E1: 'var(--dv-lv-1)', E2: 'var(--dv-lv-2)', E3: 'var(--dv-lv-3)', E4: 'var(--dv-lv-4)', E5: 'var(--dv-lv-5)' };

const roleCounts = tallyBy(SHIP.genes, (g) => g.role);
const assertClean = (html, what) => assert.deepStrictEqual(emptyDashboardParts(html), [], `${what}: no empty component`);
/** Every count of the data is readable in the drawing, as text or in a name. */
const assertReadable = (html, counts, what) => {
  const readable = readableOf(html);
  for (const n of counts) assert.ok(readable.includes(n.toLocaleString('en-US')), `${what}: the count ${n} is readable`);
};

describe('RankedBars: a ranked list as a table (T800)', () => {
  const rows = roleCounts.map(([role, n]) => ({ key: role, label: words(role), count: n }));

  it('is a table: a caption, a header for the screen reader, a row header and a count in every row', async () => {
    const html = await chart('RankedBars', 'RankedBars', { name: 'Genes by role', rows });
    assertClean(html, 'ranked bars');
    assert.strictEqual(find(html, (n) => n.tag === 'caption').length, 1);
    assert.strictEqual(find(html, (n) => n.tag === 'th' && n.attrs.scope === 'row').length, 6);
    assert.strictEqual(find(html, (n) => n.tag === 'th' && n.attrs.scope === 'col').length, 3);
    assertReadable(html, roleCounts.map(([, n]) => n), 'ranked bars');
    assert.ok(readableOf(html).includes('unknown conserved'));
  });

  it('draws each bar as a share of the largest: the first is whole, the others in proportion, all hidden from a screen reader', async () => {
    const html = await chart('RankedBars', 'RankedBars', { name: 'Genes by role', rows });
    const widths = find(html, (n) => n.tag === 'i').map((n) => Number(/width:([\d.]+)%/.exec(n.attrs.style)[1]));
    assert.deepStrictEqual(widths.map((w) => Math.round(w * 10) / 10), [100, 29.6, 18.5, 11.1, 7.4, 3.7]);
    assert.ok(find(html, (n) => n.tag === 'td' && n.attrs['aria-hidden'] === 'true').length === 6, 'the bar cell is aria-hidden: the count is the text');
  });

  it('prints a share of a total when it is given, and draws no bar for a count of 0', async () => {
    const html = await chart('RankedBars', 'RankedBars', { name: 'Genes by role', rows: [...rows, { key: 'none', label: 'transport', count: 0 }], total: 46 });
    assert.ok(readableOf(html).includes('59%'), '27 of 46 genes');
    assert.strictEqual(find(html, (n) => n.tag === 'i').length, 6, 'the row of 0 has no bar');
    assert.ok(readableOf(html).includes('transport'), 'but it is a row: a count of 0 is a zero');
  });

  it('wraps a long label (the real product of a captain) in a box of 30 characters and takes the part\'s own tone', async () => {
    const long = SHIP.genes.find((g) => g.role === 'starship_machinery');
    const html = await chart('RankedBars', 'RankedBars', { name: 'x', rows: [{ key: 'a', label: 'Starship captain prometheusFam (tyrosine recombinase)', count: 1, tone: 'var(--dv-compound-2)' }, { key: 'b', label: 'short', count: 1 }] });
    assert.ok(long !== undefined);
    assert.ok(html.includes('w-[30ch]'), 'a long label wraps');
    assert.ok(html.includes('background:var(--dv-compound-2)') && html.includes('background:var(--dv-bar)'), 'a row has its tone, else the section\'s');
    assert.strictEqual((html.match(/w-\[30ch\]/g) ?? []).length, 1, 'a short label does not');
  });

  it('draws nothing for no row', async () => assert.strictEqual(await chart('RankedBars', 'RankedBars', { name: 'x', rows: [] }), ''));
});

describe('StackedBars: one bar for each row, all on one scale (T800)', () => {
  const cross = crossTally(SHIP.genes, (g) => g.role, (g) => g.level);
  const rows = cross.rows.map((role) => ({ key: role, label: words(role), parts: Object.fromEntries(cross.cols.map((level) => [level, cross.count(role, level)])) }));
  const props = { name: 'Evidence level by role', rows, tones: LEVELS, words: Object.fromEntries(Object.keys(LEVELS).map((k) => [k, k])) };

  it('draws a bar for each role with its parts, its total at the end and the legend with the totals of the parts', async () => {
    const html = await chart('StackedBars', 'StackedBars', props);
    assertClean(html, 'stacked bars');
    assert.strictEqual(find(html, (n) => n.attrs.role === 'img').length, 6, 'one image for each bar');
    assert.ok(readableOf(html).includes('E3 25'), 'the 25 genes of unknown conserved role at level E3 are in the name of the bar');
    assert.strictEqual(find(html, (n) => n.tag === 'b').map((n) => n.children[0].text).join(','), '27,8,5,3,2,1', 'the total of each row is the number at its end');
    assert.ok(readableOf(html).includes('E3 30') && readableOf(html).includes('E2 2'), 'the legend gives the total of each level');
    assert.strictEqual(find(html, (n) => n.tag === 'li').length, 4, 'the legend lists the levels the data holds: E1, E2, E3, E5');
  });

  it('shares one scale: the biggest row is the whole bar, a row of 8 is 8 of 27 of it', async () => {
    const html = await chart('StackedBars', 'StackedBars', props);
    const bars = find(html, (n) => n.attrs.role === 'img');
    const widths = (bar) => bar.children.filter((c) => c.tag === 'i').map((c) => Number(/width:([\d.]+)%/.exec(c.attrs.style)[1]));
    assert.ok(Math.abs(widths(bars[0]).reduce((a, b) => a + b, 0) - 100) < 0.01);
    assert.ok(Math.abs(widths(bars[1]).reduce((a, b) => a + b, 0) - (8 / 27) * 100) < 0.01);
    const fixed = await chart('StackedBars', 'StackedBars', { ...props, scale: 54 });
    assert.ok(Math.abs(widths(find(fixed, (n) => n.attrs.role === 'img')[0]).reduce((a, b) => a + b, 0) - 50) < 0.01, 'a scale given by the caller');
  });

  it('leaves out a row of nothing and a part of 0, and draws nothing for no row', async () => {
    const html = await chart('StackedBars', 'StackedBars', { ...props, rows: [...rows, { key: 'empty', label: 'transport', parts: { E1: 0, E2: 0 } }] });
    assert.ok(!readableOf(html).includes('transport'));
    assert.strictEqual(await chart('StackedBars', 'StackedBars', { ...props, rows: [] }), '');
    assert.strictEqual(await chart('StackedBars', 'StackedBars', { ...props, rows: [{ key: 'a', label: 'a', parts: { E1: 0 } }] }), '');
  });
});

describe('Donut and Rings (T800)', () => {
  const parts = roleCounts.map(([role, n], i) => ({ key: role, label: words(role), plain: words(role), count: n, tone: TONES[i] }));

  it('draws a donut: a sector for each part, the total in the middle, the list with counts and shares beside it', async () => {
    const html = await chart('Donut', 'Donut', { name: 'Genes by role', parts, centre: 46, centreLabel: 'genes' });
    assertClean(html, 'donut');
    assert.strictEqual(find(html, (n) => n.tag === 'path').length, 6);
    assert.ok(find(html, (n) => n.tag === 'path').every((p) => p.attrs.stroke === 'var(--dv-edge)'), 'every sector is outlined, so a pale tone is still an object of 3:1');
    assert.strictEqual(find(html, (n) => n.tag === 'li').length, 6);
    assertReadable(html, [46, ...roleCounts.map(([, n]) => n)], 'donut');
    assert.ok(readableOf(html).includes('59%'));
    assert.strictEqual(find(html, (n) => n.tag === 'svg')[0].attrs['aria-hidden'], 'true', 'the picture is hidden: the list and the name carry the numbers');
    assert.ok(find(html, (n) => n.attrs.role === 'img')[0].attrs['aria-label'].startsWith('Genes by role: unknown conserved 27'));
  });

  it('drops a part of 0, draws one part as a whole ring and nothing for no part', async () => {
    const some = await chart('Donut', 'Donut', { name: 'x', parts: [...parts, { key: 'z', label: 'zero', plain: 'zero', count: 0, tone: TONES[7] }], centre: 46, centreLabel: 'genes' });
    assert.strictEqual(find(some, (n) => n.tag === 'li').length, 6);
    const whole = await chart('Donut', 'Donut', { name: 'x', parts: [parts[0]], centre: 27, centreLabel: 'genes' });
    assert.ok(whole.includes('fill-rule="evenodd"') && find(whole, (n) => n.tag === 'path').length === 1);
    assert.strictEqual(await chart('Donut', 'Donut', { name: 'x', parts: [], centre: 0, centreLabel: 'genes' }), '');
    assert.strictEqual(await chart('Donut', 'Donut', { name: 'x', parts: [{ ...parts[0], count: 0 }], centre: 0, centreLabel: 'genes' }), '');
  });

  it('draws concentric rings for the clusters of the genome by class: eight rings at most, the largest outside', async () => {
    const classes = tallyBy(GENOME.clusters, (c) => c.class);
    const ringParts = classes.map(([name, n], i) => ({ key: name, label: name, count: n, tone: TONES[i % TONES.length] }));
    const html = await chart('Rings', 'Rings', { name: 'Clusters by class', parts: ringParts });
    assertClean(html, 'rings');
    assert.strictEqual(find(html, (n) => n.tag === 'g').length, 8, 'eight classes, eight rings');
    assertReadable(html, classes.map(([, n]) => n), 'rings');
    assert.ok(readableOf(html).includes('NRPS 24') && readableOf(html).includes('Terpene 22'));
    const radii = find(html, (n) => n.tag === 'circle' && n.attrs.stroke === 'var(--dv-tone-5)').map((c) => Number(c.attrs.r));
    assert.deepStrictEqual(radii, [...radii].sort((a, b) => b - a), 'the first, the largest, is the outermost');
    const nine = await chart('Rings', 'Rings', { name: 'x', parts: [...ringParts, { key: 'extra', label: 'ninth', count: 99, tone: TONES[0] }] });
    assert.strictEqual(find(nine, (n) => n.tag === 'g').length, 8, 'a ninth is not drawn');
    assert.strictEqual(await chart('Rings', 'Rings', { name: 'x', parts: [] }), '');
  });
});

describe('Columns and Scatter: every cluster of the genome (T800)', () => {
  const sample = GENOME.sample;

  it('draws a column for each of the 81 clusters, a link with its numbers in its name, on one scale', async () => {
    const items = GENOME.clusters.map((c) => ({ key: c.id, title: `${c.id}, ${c.class}`, parts: { genes: c.genes }, href: `#/s/${sample}/${c.id}/bgc-mining`, band: 'var(--dv-tone-2)' }));
    const html = await chart('Columns', 'Columns', { name: 'Genes of each cluster', items, tones: { genes: 'var(--dv-bar)' }, words: { genes: 'Genes' }, bandKeys: [{ label: 'Terpene', tone: 'var(--dv-tone-2)' }] });
    assertClean(html, 'columns');
    const links = find(html, (n) => n.tag === 'a');
    assert.strictEqual(links.length, 81);
    assert.ok(links.every((a) => a.attrs.href.startsWith('#/s/') && a.attrs['aria-label'].includes(': Genes ')), 'a link with a name that holds its number');
    const top = Math.max(...GENOME.clusters.map((c) => c.genes));
    const tallest = find(html, (n) => n.tag === 'i' && /height:100%/.test(n.attrs.style ?? ''));
    assert.strictEqual(tallest.length, GENOME.clusters.filter((c) => c.genes === top).length, 'the largest cluster fills the column, the others are below');
  });

  it('a column with no address is an image with its name, a column of 0 is not drawn, no column no chart', async () => {
    const html = await chart('Columns', 'Columns', { name: 'x', items: [{ key: 'a', title: 'A', parts: { genes: 3 } }, { key: 'b', title: 'B', parts: { genes: 0 } }], tones: { genes: 'var(--dv-bar)' }, words: { genes: 'Genes' } });
    assert.strictEqual(find(html, (n) => n.tag === 'a').length, 0);
    assert.strictEqual(find(html, (n) => n.attrs.role === 'img').length, 1, 'only A');
    assert.strictEqual(await chart('Columns', 'Columns', { name: 'x', items: [], tones: {}, words: {} }), '');
  });

  it('draws a point for each cluster by its length and its genes, on axes that start at 0 and end at a round value', async () => {
    const points = GENOME.clusters.map((c) => ({ key: c.id, x: (c.end - c.start + 1) / 1000, y: c.genes, tone: 'var(--dv-compound-1)', edge: 'var(--dv-edge)', hollow: c.tier !== 'multi_evidence', href: `#/s/${sample}/${c.id}/bgc-mining`, words: `${c.id}, ${c.class}, ${c.genes} genes` }));
    const html = await chart('Scatter', 'Scatter', { name: 'Every cluster by length and genes', points, xTitle: 'length, kb', yTitle: 'genes', keys: [{ label: 'Terpene', tone: 'var(--dv-compound-1)' }] });
    assertClean(html, 'scatter');
    assert.strictEqual(find(html, (n) => n.tag === 'a').length, 81);
    assert.strictEqual(find(html, (n) => (n.attrs.class ?? '').includes('dv-point-open')).length, GENOME.clusters.filter((c) => c.tier !== 'multi_evidence').length, 'the tier is the second cue: filled or hollow');
    const style = find(html, (n) => n.tag === 'a')[0].attrs.style;
    const left = Number(/left:([\d.]+)%/.exec(style)[1]);
    const bottom = Number(/bottom:([\d.]+)%/.exec(style)[1]);
    assert.ok(left > 0 && left <= 100 && bottom > 0 && bottom <= 100, 'inside the axes');
    const readable = readableOf(html);
    assert.ok(readable.includes('length, kb') && readable.includes('genes'), 'both axes are titled');
    assert.ok(find(html, (n) => n.attrs['aria-hidden'] === 'true' && /\d/.test(JSON.stringify(n.children))).length >= 2, 'the ticks are printed, and hidden from a screen reader (each point has its own numbers)');
  });

  it('a point with no address is an image with its words; no point, no scatter', async () => {
    const html = await chart('Scatter', 'Scatter', { name: 'x', points: [{ key: 'p', x: 3, y: 2, tone: 'red', edge: 'blue', words: 'P, 3 and 2' }], xTitle: 'x', yTitle: 'y' });
    assert.strictEqual(find(html, (n) => n.attrs.role === 'img' && n.attrs['aria-label'] === 'P, 3 and 2').length, 1);
    assert.strictEqual(await chart('Scatter', 'Scatter', { name: 'x', points: [], xTitle: 'x', yTitle: 'y' }), '');
  });
});

describe('HeatTable and CrossTable: counts by two readings, shaded by the share of the row (T800)', () => {
  const genes = GENOME.genes;
  const classOf = Object.fromEntries(GENOME.clusters.map((c) => [c.id, c.class]));

  it('shades each count by its share of its row, five steps, and prints the count in every cell', async () => {
    const cross = crossTally(genes, (g) => classOf[g.cluster], (g) => g.role);
    const rows = cross.rows.map((r) => ({ key: r, label: r, values: cross.cols.map((c) => cross.count(r, c)) }));
    const html = await chart('HeatTable', 'HeatTable', { caption: 'Genes by class of the cluster and role', rows, cols: cross.cols.map((c) => ({ key: c, label: words(c) })) });
    assertClean(html, 'heat table');
    const cells = find(html, (n) => n.tag === 'td' && (n.attrs.class ?? '').includes('dv-heat-'));
    assert.strictEqual(cells.length, cross.total === 0 ? 0 : cross.rows.flatMap((r) => cross.cols.filter((c) => cross.count(r, c) > 0)).length, 'a cell for each pair that has genes');
    assert.ok(cells.every((c) => /^\d+$/.test(c.children[0].text)), 'the count is printed in the cell');
    assert.ok(cells.every((c) => /dv-heat-[0-4]\b/.test(c.attrs.class) && c.attrs.class.includes('dv-edge')), 'a step of the five, outlined');
    assert.strictEqual(find(html, (n) => n.tag === 'td' && n.attrs.class === 'h-[30px] p-0').length > 0, true, 'a pair with no gene is a blank cell, not a 0');
    assert.ok(find(html, (n) => n.tag === 'th' && n.attrs.scope === 'col').length === cross.cols.length);
    assert.ok(find(html, (n) => n.tag === 'th' && n.attrs.scope === 'row').length === cross.rows.length);
    assertReadable(html, cross.cols.map((c) => cross.colTotal(c)).filter((n) => n <= 3), 'heat table');
    assert.ok(find(html, (n) => n.attrs.role === 'region' && n.attrs.tabindex === '0').length === 1, 'a table that may scroll is a named region with one tab stop');
  });

  it('shades the cell of a row by its share of that row: the largest cell of a row is the darkest of it', async () => {
    const html = await chart('HeatTable', 'HeatTable', { caption: 'x', rows: [{ key: 'a', label: 'a', values: [9, 1, 0] }, { key: 'b', label: 'b', values: [1, 1, 1] }], cols: [{ key: 'p', label: 'p' }, { key: 'q', label: 'q' }, { key: 'r', label: 'r' }] });
    const step = (n) => Number(/dv-heat-(\d)/.exec(n.attrs.class)[1]);
    const cells = find(html, (n) => n.tag === 'td' && (n.attrs.class ?? '').includes('dv-heat-'));
    assert.deepStrictEqual(cells.map(step), [4, 1, 2, 2, 2], '9 of 10 is the darkest, 1 of 10 the second palest, a third is the middle');
  });

  it('counts the real genes by secretion class and by membrane helices, with the total of each row and each column and of all', async () => {
    const buckets = [['0', (n) => n === 0], ['1', (n) => n === 1], ['2 or more', (n) => n >= 2]];
    const bucketOf = (g) => (g.tm_count === null || g.tm_count === undefined ? null : buckets.find(([, test]) => test(g.tm_count))[0]);
    const cross = crossTally(genes, (g) => g.secretion, bucketOf, { cols: buckets.map(([name]) => name) });
    const html = await chart('CrossTable', 'CrossTable', {
      caption: 'Genes by secretion class and by helices',
      corner: 'Secretion class',
      rows: cross.rows.map((r) => ({ key: r, label: words(r) })),
      cols: buckets.map(([name]) => ({ key: name, label: name })),
      values: cross.rows.map((r) => buckets.map(([name]) => cross.count(r, name))),
    });
    assertClean(html, 'cross table');
    const footer = find(html, (n) => n.tag === 'tfoot')[0];
    const foot = footer.children[0].children.filter((c) => c.tag === 'td').map((c) => c.children[0].text);
    assert.deepStrictEqual(foot, [...buckets.map(([name]) => String(cross.colTotal(name))), String(cross.total)], 'the foot: the total of each column, then of all');
    const rowTotals = find(html, (n) => n.tag === 'tbody')[0].children.map((tr) => tr.children[tr.children.length - 1].children[0].text);
    assert.deepStrictEqual(rowTotals, cross.rows.map((r) => String(cross.rowTotal(r))), 'the total at the end of each row');
    assert.strictEqual(cross.total + cross.missing, genes.length, 'every gene is in a cell or is said not to be (no helix count is recorded)');
    assert.ok(find(html, (n) => n.tag === 'th' && n.attrs.scope === 'col').some((n) => n.children[0].text === 'All'));
  });

  it('draws nothing for no row or no column', async () => {
    assert.strictEqual(await chart('HeatTable', 'HeatTable', { caption: 'x', rows: [], cols: [{ key: 'a', label: 'a' }] }), '');
    assert.strictEqual(await chart('CrossTable', 'CrossTable', { caption: 'x', corner: '', rows: [{ key: 'a', label: 'a' }], cols: [], values: [[]] }), '');
  });
});

describe('FamilyRows, WholeBar, Spans and Icicle: the real cluster and compounds of the Starship, the compounds of the genome (T800)', () => {
  it('draws the regulator families of the cluster: the id in a chip, its description, a bar and "of N"', async () => {
    const rows = [
      ...SHIP.regulators.map((r) => ({ key: r.id, id: r.id, description: r.description, parts: { cluster: r.genes.length, rest: 0 } })),
      { key: 'IPR001138', id: 'IPR001138', description: SHIP.family_names.IPR001138.description, parts: {}, note: 'a further family of one of the regulators' },
      { key: 'PF11951', id: 'PF11951', description: SHIP.family_names.PF11951.description, parts: { cluster: 2, rest: 3 } },
    ];
    const html = await chart('FamilyRows', 'FamilyRows', { name: 'Regulator families', rows, tones: { cluster: 'var(--dv-bar)', rest: 'var(--dv-tone-3)' }, words: { cluster: 'In the cluster', rest: 'Elsewhere on the element' } });
    assertClean(html, 'family rows');
    assert.deepStrictEqual(find(html, (n) => (n.attrs.class ?? '').includes('dv-id')).map((n) => n.children[0].text), ['IPR002100', 'IPR007087', 'IPR001138', 'PF11951']);
    assert.ok(readableOf(html).includes('Transcription factor, MADS-box') && readableOf(html).includes('Zinc finger, C2H2-type'));
    assert.ok(readableOf(html).includes('of 5'), 'PF11951: 2 in the cluster of 5 on the element');
    assert.ok(readableOf(html).includes('a further family of one of the regulators'), 'a family with nothing to count says why instead of an empty bar');
    assert.ok(find(html, (n) => (n.attrs.class ?? '').includes('dv-id')).map((n) => n.attrs.style).every((s) => /--c:var\(--dv-family-(ipr|pfam|other)\)/.test(s)), 'the chip is the colour of its database');
    assert.ok(find(html, (n) => (n.attrs.class ?? '').includes('dv-id')).some((n) => n.attrs.style.includes('--dv-family-pfam')) && find(html, (n) => (n.attrs.class ?? '').includes('dv-id')).some((n) => n.attrs.style.includes('--dv-family-ipr')));
  });

  it('a group with no id has no chip, and the legend is optional', async () => {
    const rows = [{ key: 'a', description: 'Cytochrome P450', parts: { cluster: 1, rest: 0 } }];
    const tones = { cluster: 'var(--dv-bar)', rest: 'var(--dv-tone-3)' };
    const withLegend = await chart('FamilyRows', 'FamilyRows', { name: 'x', rows, tones, words: { cluster: 'In the cluster', rest: 'Elsewhere' } });
    const without = await chart('FamilyRows', 'FamilyRows', { name: 'x', rows, tones, words: { cluster: 'In the cluster', rest: 'Elsewhere' }, legend: false });
    assert.strictEqual(find(withLegend, (n) => (n.attrs.class ?? '').includes('dv-id')).length, 0);
    assert.strictEqual(find(withLegend, (n) => n.tag === 'li').length, 1, 'only the part the data holds');
    assert.strictEqual(find(without, (n) => n.tag === 'li').length, 0);
    assert.strictEqual(await chart('FamilyRows', 'FamilyRows', { name: 'x', rows: [], tones, words: {} }), '');
  });

  it('splits one whole into parts: the genes of the element by role, as one bar and a key with the numbers', async () => {
    const parts = roleCounts.map(([role, n], i) => ({ key: role, label: words(role), count: n, tone: TONES[i] }));
    const html = await chart('WholeBar', 'WholeBar', { name: 'Genes by role', parts });
    assertClean(html, 'whole bar');
    assert.strictEqual(find(html, (n) => n.tag === 'i').length, 6);
    assert.strictEqual(find(html, (n) => n.tag === 'li').length, 6);
    assertReadable(html, roleCounts.map(([, n]) => n), 'whole bar');
    assert.strictEqual(await chart('WholeBar', 'WholeBar', { name: 'x', parts: [{ key: 'a', label: 'a', count: 0, tone: 'red' }] }), '');
  });

  it('draws the spans of the cluster\'s predictions on the real element, with a ruler in kb and every span\'s positions in the name', async () => {
    const rows = SHIP.predictions.map((p, i) => ({ key: p.tool, label: p.tool, start: p.start, end: p.end, tone: TONES[i], note: `${((p.end - p.start + 1) / 1000).toFixed(1)} kb` }));
    const html = await chart('Spans', 'Spans', { name: 'Where each detector called the cluster', rows, low: 1, high: Number(SHIP.summary.element_length_bp) });
    assertClean(html, 'spans');
    const name = find(html, (n) => n.attrs.role === 'img')[0].attrs['aria-label'];
    assert.ok(name.includes('antiSMASH_8: 18,646 to 50,784'), name);
    assert.strictEqual(find(html, (n) => n.tag === 'i').length, 4);
    assert.ok(html.includes('>80 kb<') && !html.includes('>90 kb<'), 'the ruler has six ticks at most, so its labels never touch');
    assert.ok(find(html, (n) => n.tag === 'i').every((n) => /left:[\d.]+%;width:[\d.]+%/.test(n.attrs.style)));
    const width = (n) => Number(/width:([\d.]+)%/.exec(n.attrs.style)[1]);
    const wholeSequence = SHIP.predictions.findIndex((p) => p.start === 1 && p.end === 93334);
    assert.ok(wholeSequence >= 0 && width(find(html, (n) => n.tag === 'i')[wholeSequence]) === 100, 'CoreFinder\'s span is the whole element and the bar is as wide as the axis');
    assert.strictEqual(await chart('Spans', 'Spans', { name: 'x', rows: [], low: 1, high: 10 }), '');
    assert.strictEqual(await chart('Spans', 'Spans', { name: 'x', rows, low: 5, high: 5 }), '');
  });

  it('draws the NP-Classifier hierarchy of the genome\'s compounds: three columns, a block as tall as the compounds under it, a compound with no class is no block', async () => {
    const html = await chart('Icicle', 'Icicle', { name: 'NP-Classifier classes', paths: GENOME.compounds.map((c) => c.npclassifier), tone: 'var(--dv-bar)' });
    assertClean(html, 'icicle');
    const img = find(html, (n) => n.attrs.role === 'img')[0];
    const named = decode(img.attrs['aria-label']);
    assert.ok(named.includes('Polyketides > Naphthalenes > Naphthoquinones: 1') && named.includes('Terpenoids > Diterpenoids > Gibberellins: 1'), named);
    const columns = img.children;
    assert.strictEqual(columns.length, 3);
    assert.deepStrictEqual(columns[0].children.map((b) => /flex:(\d+)/.exec(b.attrs.style)[1]), ['1', '2', '2'], 'Alkaloids 1, Polyketides 2, Terpenoids 2');
    assert.ok(columns[0].children.every((b) => b.attrs.class.includes('dv-ic-0')), 'the first level is the tone itself, with paper text; the others are lighter, with ink');
    assert.ok(columns[1].children.every((b) => !b.attrs.class.includes('dv-ic-0')));
    assert.ok(readableOf(html).includes('Polyketides') && readableOf(html).includes('Hopane') === false);
    const ship = await chart('Icicle', 'Icicle', { name: 'x', paths: SHIP.clusters[0].compounds.map((c) => c.npclassifier), tone: 'var(--dv-bar)' });
    assert.ok(readableOf(ship).includes('Hopane and Moretane triterpenoids') && readableOf(ship).includes(': 3'), 'the three real compounds of the cluster share one class');
    assert.strictEqual(await chart('Icicle', 'Icicle', { name: 'x', paths: [], tone: 'red' }), '');
    assert.strictEqual(await chart('Icicle', 'Icicle', { name: 'x', paths: [[null, null]], tone: 'red' }), '');
  });
});

describe('CompoundMark (T800)', () => {
  it('is decorative beside a name, and an image with a name where it stands alone', async () => {
    const [mark] = compoundMarks(['curated']);
    const beside = await harness.render('components/common/CompoundMark.tsx', 'CompoundMark', { spec: mark });
    assert.ok(beside.includes('aria-hidden="true"') && beside.includes('dv-mk-circle') && beside.includes('--c:var(--dv-compound-1)'));
    const alone = await harness.render('components/common/CompoundMark.tsx', 'CompoundMark', { spec: mark, label: 'gibberellin (circle)', style: { left: '12%' } });
    assert.ok(alone.includes('role="img"') && alone.includes('aria-label="gibberellin (circle)"') && alone.includes('left:12%'));
  });
  it('draws the eight shapes of a kind, each its own class', async () => {
    const marks = compoundMarks([...Array(8).fill('curated'), 'predicted']);
    const shapes = [];
    for (const mark of marks.slice(0, 8)) shapes.push(/dv-mk-([a-z-]+)/.exec(await harness.render('components/common/CompoundMark.tsx', 'CompoundMark', { spec: mark }))[1]);
    assert.deepStrictEqual(shapes, ['circle', 'square', 'diamond', 'triangle', 'triangle-down', 'cross', 'ring', 'frame']);
  });
});

describe('Panel, DashboardSection and SectionNav (T800)', () => {
  const body = (text) => harness.element('components/dashboard/charts/ChartKeys.tsx', 'ChartKeys', { keys: [{ label: text, tone: 'var(--dv-bar)', count: 1 }] });

  it('a panel has its title, its unit, the rule it rests on and its body, named by its heading', async () => {
    const { RuleLink } = await harness.load('components/common/RuleLink.tsx');
    const React = (await import('react')).default;
    const html = await harness.render('components/dashboard/Panel.tsx', 'Panel', { title: 'Genes by role', unit: 'genes', rule: React.createElement(RuleLink, { id: 'BA-11' }), span: 6, children: await body('role') });
    assertClean(html, 'panel');
    assert.strictEqual(find(html, (n) => n.tag === 'section').length, 1);
    const heading = find(html, (n) => n.tag === 'h3')[0];
    assert.strictEqual(find(html, (n) => n.tag === 'section')[0].attrs['aria-labelledby'], heading.attrs.id, 'the panel is named by its title');
    assert.ok(readableOf(html).includes('genes') && html.includes('href="#/rules?rule=BA-11"') && html.includes('Rule BA-11'));
    assert.ok(html.includes('min-[1100px]:col-span-6') && html.includes('col-span-12'), 'the span of the grid, the whole width below 1100 px');
  });

  it('a panel with no body is not drawn', async () => {
    for (const children of [null, undefined, false, '', [], [null, false]]) assert.strictEqual(await harness.render('components/dashboard/Panel.tsx', 'Panel', { title: 'Empty', children }), '', JSON.stringify(children));
  });

  it('a section has its number, its title, its figures (a figure with no value is not drawn, a 0 is) and its panels in the flow', async () => {
    const props = {
      section: 'bgc-prediction',
      figures: [{ value: 81, label: 'clusters' }, { value: 0, label: 'captains' }, { value: null, label: 'unknown' }, { value: '', label: 'blank' }, { value: undefined, label: 'absent' }, { value: '4.47 Mb', label: 'in clusters' }],
      panels: [
        { title: 'Class', span: 4, unit: 'clusters', body: await body('a') },
        { title: 'Nothing here', span: 4, body: null },
        { title: 'Size', span: 4, body: await body('b') },
        false,
        { title: 'Tiers', span: 4, body: await body('c') },
        { title: 'Routes', span: 4, body: await body('d') },
      ],
    };
    const html = await harness.render('components/dashboard/DashboardSection.tsx', 'DashboardSection', props);
    assertClean(html, 'section');
    const heading = find(html, (n) => n.tag === 'h2')[0];
    assert.strictEqual(heading.children[0].text, 'BGC Prediction');
    assert.strictEqual(heading.attrs.tabindex, '-1', 'the heading takes the focus when its chip is followed');
    const section = find(html, (n) => n.tag === 'section' && n.attrs['aria-labelledby'] === heading.attrs.id)[0];
    assert.ok(section !== undefined && section.attrs.id === 's-bgc-prediction', 'the section is named by its heading and is the target of its chip');
    const figures = find(html, (n) => n.tag === 'b' && (n.attrs.class ?? '').includes('font-semibold') && n.children[0]?.tag === '#text' && /^[\d.,]+( Mb)?$/.test(n.children[0].text)).map((n) => n.children[0].text);
    assert.deepStrictEqual(figures.slice(0, 3), ['81', '0', '4.47 Mb'], 'null, blank and absent figures are not drawn; the 0 is');
    assert.strictEqual(find(html, (n) => n.tag === 'h3').length, 4, 'a panel with no body and a false entry are left out');
    assert.ok(find(html, (n) => n.tag === 'span' && n.attrs.class?.includes('dv-badge')).length >= 1 && html.includes('>3<'), 'the number of the section is in its badge');
    assert.ok(html.includes('--dv-sec:var(--dv-sec-bgc-prediction)') && html.includes('--dv-bar:var(--dv-bar-bgc-prediction)'), 'the section sets its colour for everything inside it');
    // four small panels: three then one alone, so two rows of two (6 and 6)
    assert.strictEqual((html.match(/min-\[1100px\]:col-span-6/g) ?? []).length, 4);
  });

  it('draws nothing for a section with no figure, no panel and no line, one line for a section with only its line, and its heading line alone for one with only figures', async () => {
    assert.strictEqual(await harness.render('components/dashboard/DashboardSection.tsx', 'DashboardSection', { section: 'gene-annotation' }), '');
    assert.strictEqual(await harness.render('components/dashboard/DashboardSection.tsx', 'DashboardSection', { section: 'gene-annotation', figures: [{ value: null, label: 'x' }], panels: [{ title: 'p', span: 4, body: null }] }), '');
    const line = await harness.render('components/dashboard/DashboardSection.tsx', 'DashboardSection', { section: 'bgc-prediction', figures: [{ value: 0, label: 'clusters detected' }], empty: 'No detector called a cluster on this element.' });
    assertClean(line, 'section with one line');
    assert.ok(line.includes('No detector called a cluster on this element.'));
    const figuresOnly = await harness.render('components/dashboard/DashboardSection.tsx', 'DashboardSection', { section: 'chemical-structures', figures: [{ value: 12, label: 'structures' }] });
    assertClean(figuresOnly, 'section with only figures');
    assert.ok(!figuresOnly.includes('grid-cols-12'), 'no grid for no panel');
    const withPanel = await harness.render('components/dashboard/DashboardSection.tsx', 'DashboardSection', { section: 'bgc-prediction', empty: 'unused', panels: [{ title: 'p', span: 12, body: await body('x') }] });
    assert.ok(!withPanel.includes('unused'), 'the line is for a section with nothing else');
  });

  it('numbers the seven sections, each with its own tone variable', async () => {
    assert.deepStrictEqual(DASHBOARD_SECTIONS.map((s) => s.number), [1, 2, 3, 4, 5, 6, 7]);
    for (const def of DASHBOARD_SECTIONS) {
      const html = await harness.render('components/dashboard/DashboardSection.tsx', 'DashboardSection', { section: def.id, figures: [{ value: 1, label: 'x' }] });
      assert.ok(html.includes(`id="s-${def.id}"`) && html.includes(`--dv-sec-${def.id}`) && html.includes(`--dv-bar-${def.id}`) && html.includes(def.title), def.id);
    }
  });

  it('a chip for each section drawn, in the order of the analysis, as a link to the section that scrolls without changing the address', async () => {
    const html = await harness.render('components/dashboard/DashboardSection.tsx', 'SectionNav', { sections: ['bgc-prediction', 'gene-prediction', 'gene-annotation', 'gene-prediction', 'nonsense'] });
    assertClean(html, 'section navigation');
    const links = find(html, (n) => n.tag === 'a');
    assert.deepStrictEqual(links.map((a) => a.attrs.href), ['#s-gene-prediction', '#s-gene-annotation', '#s-bgc-prediction']);
    assert.deepStrictEqual(find(html, (n) => n.tag === 'nav').map((n) => n.attrs['aria-label']), ['Sections of this dashboard']);
    const named = await harness.render('components/dashboard/DashboardSection.tsx', 'SectionNav', { sections: ['gene-prediction'], pageHref: '#/s/SSB002279.1/all/dashboard' });
    assert.ok(named.includes('href="#/s/SSB002279.1/all/dashboard"'), 'a middle click opens the dashboard: the link carries the page\'s own address');
    assert.strictEqual(await harness.render('components/dashboard/DashboardSection.tsx', 'SectionNav', { sections: [] }), '');
    assert.strictEqual(await harness.render('components/dashboard/DashboardSection.tsx', 'SectionNav', { sections: ['nonsense'] }), '');
  });
});

describe('the scan that fails an empty component finds each kind of one (T800)', () => {
  const caught = (html, pattern) => assert.ok(emptyDashboardParts(html).some((f) => pattern.test(f)), `${html.slice(0, 80)} is caught (${pattern})`);
  it('finds a panel with only its title (or an empty box), a table with no caption, a nameless image, an empty bar, a placeholder', () => {
    caught('<section aria-labelledby="a"><header><h3 id="a">T</h3></header></section>', /only its heading/);
    caught('<section aria-labelledby="a"><header><h3 id="a">T</h3></header><div class="min-w-0"></div></section>', /only its heading/);
    caught('<div role="img"><i></i></div>', /no name/);
    caught('<div role="group" aria-label=" "><i></i></div>', /no name/);
    caught('<table><tbody><tr><td>1</td></tr></tbody></table>', /no caption/);
    caught('<table><caption>c</caption><thead><tr><th>a</th></tr></thead></table>', /only its header/);
    caught('<ul></ul>', /empty <ul>/);
    caught('<i style="width:0%"></i>', /no size/);
    caught('<i style="height:0.0%;background:red"></i>', /no size/);
    caught('<i style="flex:0 0 0;background:red"></i>', /no size/);
    caught('<i style="width:NaN%"></i>', /placeholder/);
    caught('<span>undefined</span>', /placeholder/);
    caught('<span title="null">x</span>', /placeholder/);
    caught('<span>[object Object]</span>', /placeholder/);
    caught('<span>Infinity genes</span>', /placeholder/);
  });
  it('finds nothing in a part that is whole: a heading line with its figures, a panel with a body', () => {
    assert.deepStrictEqual(emptyDashboardParts('<section aria-labelledby="a"><header><span>1</span><h2 id="a">T</h2><ul><li>3 genes</li></ul></header></section>'), []);
    assert.deepStrictEqual(emptyDashboardParts('<section aria-labelledby="a"><header><h3 id="a">T</h3></header><div><p>x</p></div></section>'), []);
    assert.deepStrictEqual(emptyDashboardParts('<div role="img" aria-label="n"><i style="width:30%"></i></div>'), []);
  });
});
