// T165: a gene whose report records no strand (0, null, a number that is neither 1 nor -1) is not drawn as a forward
// gene and is not printed as `-`. The helper is pure (numbers in, an outline and words out), so the drawing is
// checked here without a browser; the legacy outline below is the code `GenomicTrackCanvas` had before T165
// (`gene.strand || 1`, head at the right for 1, at the left for anything else), kept to prove that a gene with a
// recorded strand is drawn exactly as it was.
import { describe, it } from 'node:test';
import assert from 'node:assert';

import {
  GENE_HEAD_MAX,
  STRAND_NOT_RECORDED,
  geneArrowShape,
  knownStrand,
  strandClause,
  strandMark,
  strandPhrase,
  strandSign,
  strandWords,
} from '../utils/geneStrand.ts';

const legacy = (xLeft, xRight, y, arrowHeight, geneStrand) => {
  const strand = geneStrand || 1;
  const w = Math.max(12, xRight - xLeft);
  const headWidth = Math.min(10, w * 0.35);
  const pathData =
    strand === 1
      ? `M ${xLeft} ${y} L ${xRight - headWidth} ${y} L ${xRight} ${y + arrowHeight / 2} L ${xRight - headWidth} ${y + arrowHeight} L ${xLeft} ${y + arrowHeight} Z`
      : `M ${xRight} ${y} L ${xLeft + headWidth} ${y} L ${xLeft} ${y + arrowHeight / 2} L ${xLeft + headWidth} ${y + arrowHeight} L ${xRight} ${y + arrowHeight} Z`;
  const cx = xLeft + w / 2 - (strand === 1 ? headWidth / 4 : -headWidth / 4);
  return { pathData, headWidth, w, cx };
};

const UNKNOWN = [0, null, undefined, 2, -2, 0.5, NaN];

describe('knownStrand: an orientation is recorded only as exactly 1 or -1 (T165)', () => {
  it('reads 1 and -1 and nothing else', () => {
    assert.strictEqual(knownStrand(1), 1);
    assert.strictEqual(knownStrand(-1), -1);
    for (const strand of UNKNOWN) assert.strictEqual(knownStrand(strand), null, String(strand));
  });

  it('words a recorded strand as the views always did, and an unknown one as not recorded', () => {
    assert.deepStrictEqual([strandMark(1), strandMark(-1)], ['+', '-']);
    assert.deepStrictEqual([strandClause(1), strandClause(-1)], ['+ strand', '- strand']);
    assert.deepStrictEqual([strandPhrase(1), strandPhrase(-1)], ['Strand: +', 'Strand: -']);
    assert.deepStrictEqual([strandWords(1), strandWords(-1)], ['plus strand', 'minus strand']);
    assert.deepStrictEqual([strandSign(1), strandSign(-1)], ['+', '-']);
    for (const strand of UNKNOWN) {
      assert.strictEqual(strandMark(strand), STRAND_NOT_RECORDED);
      assert.strictEqual(strandClause(strand), STRAND_NOT_RECORDED);
      assert.strictEqual(strandPhrase(strand), STRAND_NOT_RECORDED);
      assert.strictEqual(strandWords(strand), STRAND_NOT_RECORDED);
      assert.strictEqual(strandSign(strand), '?');
    }
    assert.strictEqual(STRAND_NOT_RECORDED, 'strand not recorded');
  });
});

describe('geneArrowShape draws a recorded strand as before and an unknown one as a plain box (T165)', () => {
  const genes = [
    [100, 160, 50],
    [100, 103, 50], // shorter than 12 px
    [10.5, 480.25, 7],
    [0, 12, 0],
  ];

  it('gives exactly the outline, head and label centre of the old code for strand 1 and -1', () => {
    for (const [xLeft, xRight, y] of genes) {
      for (const strand of [1, -1]) {
        const shape = geneArrowShape(xLeft, xRight, y, 22, strand);
        const old = legacy(xLeft, xRight, y, 22, strand);
        assert.strictEqual(shape.path, old.pathData, `strand ${strand} at ${xLeft}-${xRight}`);
        assert.strictEqual(shape.headWidth, old.headWidth);
        assert.strictEqual(shape.width, old.w);
        assert.strictEqual(shape.centerX, old.cx);
      }
    }
    assert.strictEqual(geneArrowShape(100, 160, 50, 22, 1).path, 'M 100 50 L 150 50 L 160 61 L 150 72 L 100 72 Z');
    assert.strictEqual(geneArrowShape(100, 160, 50, 22, -1).path, 'M 160 50 L 110 50 L 100 61 L 110 72 L 160 72 Z');
    assert.strictEqual(GENE_HEAD_MAX, 10);
  });

  it('draws a gene with no recorded strand as a headless box, never as the forward arrow it used to be', () => {
    for (const strand of UNKNOWN) {
      for (const [xLeft, xRight, y] of genes) {
        const shape = geneArrowShape(xLeft, xRight, y, 22, strand);
        assert.strictEqual(shape.path, `M ${xLeft} ${y} L ${xRight} ${y} L ${xRight} ${y + 22} L ${xLeft} ${y + 22} Z`, `${strand} at ${xLeft}-${xRight}`);
        assert.strictEqual(shape.headWidth, 0);
        assert.strictEqual(shape.centerX, xLeft + shape.width / 2, 'the label sits at the middle of the box');
        // the forward arrow of the old code ends in a point at the right edge, half way down; the box has no such vertex
        assert.ok(!shape.path.includes(`L ${xRight} ${y + 11} `), 'no arrow tip');
        assert.notStrictEqual(shape.path, legacy(xLeft, xRight, y, 22, strand).pathData, 'it is no longer the forward arrow');
        assert.strictEqual(shape.path.split(' L ').length, 4, 'four corners');
      }
    }
  });
});

describe('the track and the gene table go through the helper (T165)', () => {
  it('no component defaults a missing strand to forward or reads a non-positive strand as reverse', async () => {
    const fs = await import('node:fs');
    const path = await import('node:path');
    const { fileURLToPath } = await import('node:url');
    const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..', 'components');
    const files = [];
    const walk = (dir) => {
      for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
        const full = path.join(dir, entry.name);
        if (entry.isDirectory()) walk(full);
        else if (entry.name.endsWith('.tsx')) files.push(full);
      }
    };
    walk(root);
    const offenders = [];
    for (const file of files) {
      fs.readFileSync(file, 'utf-8').split('\n').forEach((line, i) => {
        if (/\bstrand\s*\|\|\s*1\b/.test(line) || /\.strand\s*>\s*0\b/.test(line) || /\.strand\s*[<>]=?\s*0\s*\?/.test(line)) {
          offenders.push(`${path.relative(root, file)}:${i + 1}: ${line.trim()}`);
        }
      });
    }
    assert.deepStrictEqual(offenders, []);
    const track = fs.readFileSync(path.join(root, 'visualizer', 'GenomicTrackCanvas.tsx'), 'utf-8');
    assert.match(track, /geneArrowShape\(xLeft, xRight, y, arrowHeight, gene\.strand\)/);
    assert.match(track, /geneArrowShape\(xLeft, xRight, 0, arrowHeight, gene\.strand\)/);
    assert.match(track, /strandWords\(gene\.strand\)/);
    assert.match(track, /strandPhrase\(hoveredGene\.strand\)/);
    // T629: the gene table is BGC Annotate's (the old Gene & Domain Features table was merged into it); the gene's coordinates and strand are in its first cell and in its drawer
    const table = fs.readFileSync(path.join(root, 'annotation', 'GeneRoleTable.tsx'), 'utf-8');
    assert.match(table, /strandMark\(gene\.strand\)/);
    assert.match(table, /strandMark\(openGene\.strand\)/);
  });
});
