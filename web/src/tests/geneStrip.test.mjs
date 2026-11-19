import { after, describe, it } from 'node:test';
import assert from 'node:assert';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

import * as strip from '../utils/geneStrip.ts';
import * as geneColour from '../utils/geneColour.ts';
import * as colours from '../utils/colorScales.ts';
import * as record from '../utils/annotationRecord.ts';

// T798 (`docs/redesign/proposal.md` §6.2 and §6.12, mock-up `a1`): the one-row gene strip a cluster page opens on, as data. `utils/geneStrip.ts` is pure; this file runs it over a real
// BGC of Af293 (BGC_044 of NC_007199.1: 37 genes on both strands, nine BGC Annotate roles, two genes of the role Unknown, the cut-down record `localizationSecretion.records.json`) and over
// DERIVED variants of it (marked: the annotation removed, one gene left without a summary, a strand not recorded, a gene with no length). The battery below is run on the real module and on
// mutated copies of it, and every mutant must be noticed.

const here = path.dirname(fileURLToPath(import.meta.url));
const FIXTURE = JSON.parse(fs.readFileSync(path.join(here, 'localizationSecretion.records.json'), 'utf-8'));
const REAL = FIXTURE.bgcs.find((b) => b.consolidated_id === 'BGC_044_NC_007199.1');
const clone = (value) => JSON.parse(JSON.stringify(value));
const WIDTH = 1200;

/** Everything the strip must say of `REAL` and of three derived variants; `m` is the module under test (the real one, or a mutant). */
function battery(m, geneColourModule = geneColour) {
  const found = [];
  const check = (ok, what) => {
    if (!ok) found.push(what);
  };
  const bgc = clone(REAL);
  const view = m.geneStripView(bgc, null, WIDTH);
  check(view !== null, 'a cluster with genes has a strip');
  if (view === null) return found;

  // 1. one shape for each gene, in the report's order, each inside the drawing, none lost
  check(view.shapes.length === bgc.genes.length, `one shape for each of the ${bgc.genes.length} genes, got ${view.shapes.length}`);
  check(JSON.stringify(view.shapes.map((s) => s.locusTag)) === JSON.stringify(bgc.genes.map((g) => g.locus_tag)), 'the shapes are in the report\'s order');
  check(view.shapes.every((s) => s.x1 >= 0 && s.x2 <= WIDTH + 1e-9 && s.x2 - s.x1 >= m.STRIP_GENE_MIN_PX - 1e-9), 'every shape lies inside the drawing and is at least STRIP_GENE_MIN_PX wide');
  check(view.width === WIDTH && view.height === 56 && m.STRIP_HEIGHT === 56 && m.STRIP_MID_Y === 28, 'the drawing is as wide as it was asked and 56 px high, as the mock-up draws it, the genes on the row at 28');

  // 2. the axis: the first base of the first gene or of the cluster, to the last; the printed ends are those
  const low = Math.min(bgc.max_start, ...bgc.genes.map((g) => g.start));
  const high = Math.max(bgc.max_end, ...bgc.genes.map((g) => g.end));
  check(JSON.stringify(m.stripAxis(bgc)) === JSON.stringify({ low, high }), `the axis runs ${low} to ${high}`);
  check(view.axisStart === low.toLocaleString('en-US') && view.axisEnd === high.toLocaleString('en-US'), `the axis ends are printed ${low.toLocaleString('en-US')} and ${high.toLocaleString('en-US')}, got ${view.axisStart} and ${view.axisEnd}`);
  check(m.stripX(low, { low, high }, WIDTH) === 0 && Math.abs(m.stripX(high + 1, { low, high }, WIDTH) - WIDTH) < 1e-9, 'the first base is at the left edge and the end of the last base at the right edge (1-based inclusive)');
  const first = bgc.genes.find((g) => g.start === low);
  const firstShape = first ? view.shapes.find((s) => s.locusTag === first.locus_tag) : null;
  check(firstShape === null || firstShape === undefined || firstShape.x1 === 0, 'a gene that starts the axis starts at x = 0');
  const mid = bgc.genes[10];
  const midShape = view.shapes[10];
  const wantedX1 = ((mid.start - low) / (high - low + 1)) * WIDTH;
  const wantedX2 = ((mid.end + 1 - low) / (high - low + 1)) * WIDTH;
  check(Math.abs(midShape.x1 - wantedX1) < 1e-9 && Math.abs(midShape.x2 - wantedX2) < 1e-9, 'a gene is where the record puts it, to scale');

  // 2b. DERIVED: a cluster that begins before its first gene starts its axis there; a gene that ends after the cluster ends the axis there
  const early = clone(REAL);
  early.max_start -= 500;
  check(m.stripAxis(early).low === early.max_start, 'derived, a cluster that begins 500 bases before its first gene: the axis begins at the cluster');
  const late = clone(REAL);
  late.max_end = late.genes.reduce((last, g) => Math.max(last, g.end), 0) - 5000;
  check(m.stripAxis(late).high === late.genes.reduce((last, g) => Math.max(last, g.end), 0), 'derived, a gene that ends after the cluster: the axis ends at the gene');

  // 3. the arrows: the head at the right end for strand 1, at the left for -1, a plain box for a strand the report does not record; a head is at most STRIP_HEAD_MAX_PX and half the gene
  const pointsOf = (points) => points.split(' ').map((p) => p.split(',').map(Number));
  for (const [i, gene] of bgc.genes.entries()) {
    const shape = view.shapes[i];
    const corners = pointsOf(shape.points);
    const xs = corners.map(([x]) => x);
    const tip = corners.find(([, y]) => y === m.STRIP_MID_Y);
    if (gene.strand === 1) check(corners.length === 5 && tip && Math.abs(tip[0] - Math.max(...xs)) < 0.11, `${gene.locus_tag}: a plus-strand gene points right`);
    else if (gene.strand === -1) check(corners.length === 5 && tip && Math.abs(tip[0] - Math.min(...xs)) < 0.11, `${gene.locus_tag}: a minus-strand gene points left`);
    if (corners.length === 5) {
      const head = Math.abs(tip[0] - (gene.strand === 1 ? Math.max(...corners.filter(([, y]) => y !== m.STRIP_MID_Y).map(([x]) => x)) : Math.min(...corners.filter(([, y]) => y !== m.STRIP_MID_Y).map(([x]) => x))));
      check(head <= m.STRIP_HEAD_MAX_PX + 0.11 && head <= (shape.x2 - shape.x1) / 2 + 0.11, `${gene.locus_tag}: the head is at most ${m.STRIP_HEAD_MAX_PX} px and half the gene`);
    }
  }
  check(m.stripShapePoints(10, 60, 1) === '10.0,16 51.0,16 60.0,28 51.0,40 10.0,40', `an arrow of 50 px with a 9 px head: ${m.stripShapePoints(10, 60, 1)}`);
  check(m.stripShapePoints(10, 60, -1) === '60.0,16 19.0,16 10.0,28 19.0,40 60.0,40', `the same facing left: ${m.stripShapePoints(10, 60, -1)}`);
  check(m.stripShapePoints(10, 60, 0) === '10.0,16 60.0,16 60.0,40 10.0,40', 'a strand that is not recorded is a plain box, never an arrow');
  check(m.stripShapePoints(10, 60, null) === m.stripShapePoints(10, 60, 0) && m.stripShapePoints(10, 60, 2) === m.stripShapePoints(10, 60, 0), 'a missing or odd strand is a box too');
  check(m.stripShapePoints(10, 16, 1) === '10.0,16 13.0,16 16.0,28 13.0,40 10.0,40', `a 6 px gene has a head of half its width: ${m.stripShapePoints(10, 16, 1)}`);
  check(m.stripShapePoints(10, 10.2, 1).split(' ')[2] === '11.5,28', `a gene narrower than the minimum is drawn that wide: ${m.stripShapePoints(10, 10.2, 1)}`);

  // 4. the legend: the roles of the genes with their counts, every gene in exactly one entry, BGC Annotate's order, the words of the role alone while every role is BGC Annotate's
  check(view.legend.reduce((sum, entry) => sum + entry.count, 0) === bgc.genes.length, 'every gene is in exactly one legend entry');
  const wantedLabels = ['Scaffold biosynthesis', 'Tailoring', 'Transport', 'Regulation', 'Other enzymatic', 'Transposable-element-derived', 'Housekeeping (likely)', 'Unknown, conserved', 'Unknown'];
  check(JSON.stringify(view.legend.map((e) => e.label)) === JSON.stringify(wantedLabels), `the legend lists the roles in the vocabulary's order, got ${JSON.stringify(view.legend.map((e) => e.label))}`);
  check(JSON.stringify(view.legend.map((e) => e.count)) === JSON.stringify([3, 9, 2, 2, 5, 1, 1, 12, 2]), `the counts are the genes' roles, got ${JSON.stringify(view.legend.map((e) => e.count))}`);
  const open = view.legend.filter((e) => e.open).map((e) => e.label);
  check(JSON.stringify(open) === JSON.stringify(['Unknown']), `only the role Unknown is an outline, got ${JSON.stringify(open)}`);
  check(view.shapes.filter((s) => s.open).length === 2 && view.shapes.filter((s) => !s.open).every((s) => s.fill !== undefined), 'the two Unknown genes are drawn as outlines and every other gene as a filled shape');
  const regulation = view.legend.find((e) => e.label === 'Regulation');
  check(regulation && regulation.fill === colours.ANNOTATION_ROLE_COLORS.regulation.bg && regulation.stroke === colours.ANNOTATION_ROLE_COLORS.regulation.border, 'a legend swatch is the role\'s fill and outline');
  check(view.caption === `${bgc.scaffold}, ${bgc.genes.length} genes by role (BGC Annotate)`, `the caption: ${view.caption}`);
  check(view.ariaLabel.startsWith(`Gene map of ${bgc.consolidated_id}: ${bgc.genes.length} genes. `) && view.ariaLabel.includes('Unknown, conserved 12') && view.ariaLabel.endsWith('Unknown 2.'), `the figure is named by its counts: ${view.ariaLabel}`);

  // 5. the words of a shape: the gene, its product, its role and its place
  const t = view.shapes[0].title;
  check(t === `${bgc.genes[0].locus_tag}: ${record.geneProduct(bgc.genes[0]).name} (${geneColourModule.geneRole(bgc.genes[0], bgc).label}), ${bgc.genes[0].start.toLocaleString('en-US')} to ${bgc.genes[0].end.toLocaleString('en-US')} bp, ${bgc.genes[0].strand === 1 ? 'plus' : 'minus'} strand`, `the title of a shape: ${t}`);

  // 6. the selected gene, and no other
  const picked = bgc.genes[5].locus_tag;
  const chosen = m.geneStripView(bgc, picked, WIDTH);
  check(JSON.stringify(chosen.shapes.filter((s) => s.selected).map((s) => s.locusTag)) === JSON.stringify([picked]), 'the selected gene is marked, and only it');
  check(m.geneStripView(bgc, null, WIDTH).shapes.every((s) => !s.selected) && m.geneStripView(bgc, 'no-such-gene', WIDTH).shapes.every((s) => !s.selected), 'nothing is selected with no selection, or one the cluster does not hold');

  // 7. DERIVED: the annotation removed, so every role is the BGC Mining tools'; and one gene left without a summary, so the two sources are told apart
  const mining = clone(REAL);
  for (const g of mining.genes) g.annotation = null;
  mining.annotation = null;
  const miningView = m.geneStripView(mining, null, WIDTH);
  check(miningView.caption === `${mining.scaffold}, ${mining.genes.length} genes by role (BGC Mining tools)`, `derived, no annotation: the caption names the tools, got ${miningView.caption}`);
  check(miningView.legend.reduce((sum, e) => sum + e.count, 0) === mining.genes.length, 'derived, no annotation: every gene is counted');
  check(miningView.legend.every((e) => !e.label.includes('(BGC')), 'derived, no annotation: one source, so the entries are the roles\' words alone');
  const mixed = clone(REAL);
  mixed.genes[0].annotation = null;
  const mixedView = m.geneStripView(mixed, null, WIDTH);
  check(mixedView.caption.endsWith('by role (BGC Annotate, else BGC Mining tools)'), `derived, one gene with no summary: the caption names both sources, got ${mixedView.caption}`);
  check(mixedView.legend.every((e) => /\(BGC (Annotate|Mining tools)\)$/.test(e.label)), 'derived, two sources: each entry names its source (the same words from the two are two entries)');
  check(mixedView.legend.reduce((sum, e) => sum + e.count, 0) === mixed.genes.length, 'derived, two sources: every gene is counted once');

  // 8. DERIVED: nothing to draw, nothing drawn
  check(m.geneStripView({ ...clone(REAL), genes: [] }, null, WIDTH) === null, 'derived, no gene record: no strip (the page says so and offers the full track)');
  const one = clone(REAL);
  one.genes = [{ ...one.genes[0], start: one.max_start, end: one.max_start }];
  const oneShape = m.geneStripView(one, null, WIDTH).shapes[0];
  check(oneShape.x2 - oneShape.x1 >= m.STRIP_GENE_MIN_PX - 1e-9, 'derived, a gene of one base is still drawn');

  // 9. the drawing's width: the box rounded down, 160 at least, 1200 until it is measured
  check(m.stripCanvasWidth(1380.6) === 1380 && m.stripCanvasWidth(100) === m.STRIP_MIN_WIDTH && m.stripCanvasWidth(null) === m.STRIP_DEFAULT_WIDTH && m.stripCanvasWidth(0) === m.STRIP_DEFAULT_WIDTH && m.stripCanvasWidth(NaN) === m.STRIP_DEFAULT_WIDTH, 'the width follows the box');
  const narrow = m.geneStripView(bgc, null, 290);
  check(narrow.shapes.every((s) => s.x2 <= 290 + 1e-9), 'at 290 px every gene is inside the drawing');
  check(new Set(narrow.shapes.map((s) => pointsOf(s.points).length)).size <= 2 && narrow.shapes.length === bgc.genes.length, 'at 290 px no gene is lost');

  // 10. the words of the two buttons
  check(m.SHOW_FULL_TRACK_WORDS === 'Show the full track' && m.SHOW_STRIP_WORDS === 'Show the one-row strip' && m.STRIP_NO_GENES_TEXT === 'No gene records for this BGC', 'the words of the buttons and of the empty line');
  return found;
}

describe('The one-row gene strip of a cluster page, as data (T798)', () => {
  it('holds on a real BGC of Af293 and on the variants derived from it', () => {
    assert.deepStrictEqual(battery(strip), []);
  });

  it('is the real thing: the record has 37 genes on both strands and nine roles', () => {
    assert.strictEqual(REAL.genes.length, 37);
    assert.deepStrictEqual([...new Set(REAL.genes.map((g) => g.strand))].sort(), [-1, 1]);
    assert.strictEqual(new Set(REAL.genes.map((g) => g.annotation.role)).size, 9);
  });

  it('says the number of genes in the words of the singular', () => {
    const one = clone(REAL);
    one.genes = one.genes.slice(0, 1);
    assert.match(strip.geneStripView(one, null, WIDTH).caption, /, 1 gene by role/);
    assert.match(strip.geneStripView(one, null, WIDTH).ariaLabel, /: 1 gene\. /);
  });

  it('keeps the words of the empty line equal to the full track\'s', () => {
    const track = fs.readFileSync(path.join(here, '..', 'components', 'visualizer', 'GenomicTrackCanvas.tsx'), 'utf-8');
    assert.ok(track.includes(`const NO_GENE_RECORDS_TEXT = '${strip.STRIP_NO_GENES_TEXT}';`), 'the strip and the track say the same words');
  });
});

describe('The role tally and the outline of an unknown role (T798)', () => {
  it('counts every gene once, in the legend\'s order, and draws only the role Unknown open', () => {
    const tally = geneColour.roleTally(REAL.genes, REAL);
    assert.strictEqual(tally.reduce((sum, e) => sum + e.count, 0), 37);
    assert.deepStrictEqual(tally.map((e) => e.named), geneColour.roleLegend(REAL.genes, REAL).map((e) => e.label), 'the order is the legend\'s');
    assert.deepStrictEqual(tally.filter((e) => e.open).map((e) => e.named), ['Unknown (BGC Annotate)']);
    assert.strictEqual(geneColour.isOpenRole({ label: colours.ROLE_COLORS.other.label }), true, 'the BGC Mining tools\' "Unknown" is open too');
    assert.strictEqual(geneColour.isOpenRole({ label: 'Unknown, conserved' }), false, 'Unknown, conserved has a family or an orthology assignment: a filled shape');
    assert.deepStrictEqual(geneColour.roleTally([], REAL), []);
  });
});

describe('The battery can fail: mutated copies of utils/geneStrip.ts disagree with it (T798)', () => {
  const utils = path.join(here, '..', 'utils');
  const source = fs.readFileSync(path.join(utils, 'geneStrip.ts'), 'utf-8');
  const imports = Object.fromEntries(['annotationRecord', 'geneColour', 'geneStrand'].map((name) => [`from './${name}.ts'`, `from '${pathToFileURL(path.join(utils, `${name}.ts`)).href}'`]));
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'funsuite-gene-strip-'));
  after(() => fs.rmSync(dir, { recursive: true, force: true }));
  let n = 0;
  const load = async (from, to) => {
    assert.ok(source.includes(from), `mutation anchor missing: ${from} (utils/geneStrip.ts no longer has this shape)`);
    let code = source.replace(from, to);
    for (const [relative, absolute] of Object.entries(imports)) code = code.replace(relative, absolute);
    const file = path.join(dir, `mutant-${n++}.ts`);
    fs.writeFileSync(file, code);
    return import(pathToFileURL(file).href);
  };
  const MUTANTS = [
    ['the axis ignores the cluster\'s own span', 'const starts = [bgc.max_start, ...bgc.genes.map((gene) => gene.start)]', 'const starts = [...bgc.genes.map((gene) => gene.start)]'],
    ['the axis ignores the genes', 'const ends = [bgc.max_end, ...bgc.genes.map((gene) => gene.end)]', 'const ends = [bgc.max_end]'],
    ['a base is a 0-based position', '((bp - axis.low) / (axis.high - axis.low + 1)) * width', '((bp - axis.low) / (axis.high - axis.low)) * width'],
    ['the end of a gene is its last base, not the one after', 'const x2 = stripX(gene.end + 1, axis, width);', 'const x2 = stripX(gene.end, axis, width);'],
    ['a gene narrower than the minimum is lost', 'const right = Math.max(x2, x1 + STRIP_GENE_MIN_PX);', 'const right = x2;'],
    ['the head is never shortened for a short gene', 'const head = Math.min(STRIP_HEAD_MAX_PX, (right - left) / 2);', 'const head = STRIP_HEAD_MAX_PX;'],
    ['the head is longer than it is allowed', 'export const STRIP_HEAD_MAX_PX = 9;', 'export const STRIP_HEAD_MAX_PX = 30;'],
    ['a minus-strand gene points right', ': known === -1\n        ? [[right, top], [left + head, top], [left, STRIP_MID_Y], [left + head, bottom], [right, bottom]]', ': known === -1\n        ? [[left, top], [right - head, top], [right, STRIP_MID_Y], [right - head, bottom], [left, bottom]]'],
    ['a strand that is not recorded is an arrow', "        : [[left, top], [right, top], [right, bottom], [left, bottom]];", "        : [[left, top], [right - head, top], [right, STRIP_MID_Y], [right - head, bottom], [left, bottom]];"],
    ['a gene is drawn as a forward gene whatever its strand', 'const known = knownStrand(strand);\n  const top', 'const known = 1 as 1 | -1 | null;\n  const top'],
    ['an unknown role is a filled shape', 'open: isOpenRole(role),', 'open: false,'],
    ['every role is an outline', 'open: isOpenRole(role),', 'open: true,'],
    ['the selected gene is every gene', "selected: selectedLocusTag !== null && selectedLocusTag !== undefined && gene.locus_tag === selectedLocusTag,", 'selected: selectedLocusTag !== null && selectedLocusTag !== undefined,'],
    ['no gene is ever selected', "selected: selectedLocusTag !== null && selectedLocusTag !== undefined && gene.locus_tag === selectedLocusTag,", 'selected: false,'],
    ['a cluster with no gene is drawn as an empty strip', 'if (genes.length === 0) return null;', ''],
    ['the legend names the source whatever it is', 'label: bothSources ? entry.named : entry.label,', 'label: entry.named,'],
    ['the legend never names the source', 'label: bothSources ? entry.named : entry.label,', 'label: entry.label,'],
    ['the legend has no counts', 'count: entry.count,', 'count: 1,'],
    ['the caption names BGC Annotate whatever the genes have', "return sources.has('mining') ? ROLE_SOURCE_WORDS.mining : ROLE_SOURCE_WORDS.annotate;", 'return ROLE_SOURCE_WORDS.annotate;'],
    ['the caption never names both sources', "if (sources.has('annotate') && sources.has('mining')) return `${ROLE_SOURCE_WORDS.annotate}, else ${ROLE_SOURCE_WORDS.mining}`;", ''],
    ['the title forgets the role', "(${roleLabel}), ${bp(gene.start)}", "${bp(gene.start)}"],
    ['the title forgets the strand', ', ${strandWords(gene.strand)}`;', '`;'],
    ['the box is not rounded down', 'Math.max(STRIP_MIN_WIDTH, Math.floor(boxWidth))', 'Math.max(STRIP_MIN_WIDTH, Math.ceil(boxWidth))'],
    ['an unmeasured box has no width', ' : STRIP_DEFAULT_WIDTH;\n\n/** The axis of the strip', ' : 0;\n\n/** The axis of the strip'],
    ['the figure has a height of its own', 'export const STRIP_HEIGHT = 56;', 'export const STRIP_HEIGHT = 80;'],
    ['the figure\'s name loses its counts', 'ariaLabel: `Gene map of ${bgc.consolidated_id}: ${genesWords(genes.length)}. ${legend.map((entry) => `${entry.label} ${entry.count}`).join(\', \')}.`,', 'ariaLabel: `Gene map of ${bgc.consolidated_id}`,'],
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
