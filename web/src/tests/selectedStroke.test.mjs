// T181: where the keyboard focus ring of a selected shape goes, as pure functions (px and drawing units in, a path out), so the
// geometry is checked without a browser. The numbers below are synthetic; the arrows are the shapes `geneArrowShape` draws.
import { describe, it } from 'node:test';
import assert from 'node:assert';

import {
  ACTIVE_EDGE_PX,
  ACTIVE_STROKE_PX,
  FOCUS_RING_COLOUR_PX,
  FOCUS_RING_GAP_PX,
  FOCUS_RING_HALF_WIDTH_PX,
  FOCUS_RING_KEYLINE_PX,
  FOCUS_RING_NEUTRAL_PX,
  FOCUS_RING_STROKES,
  SELECTED_GENE_STROKE_PX,
  outsetPolygonPath,
  ringOffsetPx,
  ringReachPx,
} from '../utils/selectedStroke.ts';
import { GENE_HEAD_MAX, geneArrowShape } from '../utils/geneStrand.ts';
import { revealGene } from '../utils/trackLayout.ts';

/** `M x y L x y ... Z` back to points */
const pointsOf = (path) => [...path.matchAll(/(-?\d+(?:\.\d+)?) (-?\d+(?:\.\d+)?)/g)].map((m) => [Number(m[1]), Number(m[2])]);

/** the distance from point `p` to the infinite line through `a` and `b` */
const distanceToLine = ([px, py], [ax, ay], [bx, by]) => Math.abs((bx - ax) * (ay - py) - (ax - px) * (by - ay)) / Math.hypot(bx - ax, by - ay);

const EPS = 1e-2; // the path is rounded to 3 decimals

// A seeded generator keeps the random cases repeatable.
function generator(seed) {
  let state = seed;
  return () => {
    state = (state * 1664525 + 1013904223) % 4294967296;
    return state / 4294967296;
  };
}

describe('the widths of the strokes of a selected or active state, in CSS px (T181)', () => {
  it('keeps the numbers the render was judged with', () => {
    assert.strictEqual(SELECTED_GENE_STROKE_PX, 4, 'a 2 px band outside the arrow once the inner half is under the fill');
    assert.strictEqual(ACTIVE_STROKE_PX, 2, 'a 2 px line always covers one whole pixel row');
    assert.strictEqual(ACTIVE_EDGE_PX, 2.5);
    assert.strictEqual(FOCUS_RING_NEUTRAL_PX, 5);
    assert.strictEqual(FOCUS_RING_COLOUR_PX, 2.5);
    assert.strictEqual(FOCUS_RING_GAP_PX, 1.25);
    assert.strictEqual(FOCUS_RING_KEYLINE_PX, 2, 'T200: a 2 px line in the canvas colour on each side of the neutral stroke (1 px left rays under 3:1 at DPR 1)');
    assert.strictEqual(FOCUS_RING_HALF_WIDTH_PX, 4.5, 'half the neutral stroke and the keyline: how far a ring on a shape\'s own edge reaches');
    assert.ok(FOCUS_RING_KEYLINE_PX >= 2, 'a whole device pixel at DPR 1 in the worst phase, the rule of the selected outline (T181)');
    assert.ok(FOCUS_RING_COLOUR_PX < FOCUS_RING_NEUTRAL_PX, 'the focus-coloured stroke is the narrower one, on top of the neutral one');
  });

  it('paints three strokes, widest first, the keyline under the neutral stroke under the focus stroke, each width from the constants (T200)', () => {
    assert.deepStrictEqual(FOCUS_RING_STROKES.map((s) => s.name), ['keyline', 'neutral', 'focus']);
    assert.deepStrictEqual(FOCUS_RING_STROKES.map((s) => s.width), [FOCUS_RING_NEUTRAL_PX + 2 * FOCUS_RING_KEYLINE_PX, FOCUS_RING_NEUTRAL_PX, FOCUS_RING_COLOUR_PX]);
    assert.deepStrictEqual(FOCUS_RING_STROKES.map((s) => s.width), [9, 5, 2.5], 'in CSS px');
    const widths = FOCUS_RING_STROKES.map((s) => s.width);
    assert.deepStrictEqual([...widths].sort((a, b) => b - a), widths, 'painted widest first: a narrower stroke painted before a wider one would be covered');
    assert.strictEqual(FOCUS_RING_STROKES[0].width / 2, FOCUS_RING_HALF_WIDTH_PX, 'the keyline is the outermost stroke');
    // every stroke has a class pair (light, dark): none is a bare colour that one theme would inherit
    for (const { name, className } of FOCUS_RING_STROKES) assert.match(className, /^stroke-\S+ dark:stroke-\S+$/, `${name}: a light class and its dark: pair`);
    assert.deepStrictEqual(FOCUS_RING_STROKES.map((s) => s.className), ['stroke-white dark:stroke-dark-950', 'stroke-slate-900 dark:stroke-white', 'stroke-focus dark:stroke-focus-dark']);
  });

  it('puts the ring\'s outermost stroke, its keyline, the gap beyond the outer edge of the stroke it must leave visible', () => {
    for (const stroke of [ACTIVE_STROKE_PX, ACTIVE_EDGE_PX, SELECTED_GENE_STROKE_PX, 1, 6]) {
      const innerEdgeOfRing = ringOffsetPx(stroke) - FOCUS_RING_HALF_WIDTH_PX;
      assert.strictEqual(innerEdgeOfRing - stroke / 2, FOCUS_RING_GAP_PX, `stroke ${stroke}`);
      assert.strictEqual(ringReachPx(stroke), ringOffsetPx(stroke) + FOCUS_RING_HALF_WIDTH_PX, 'the reach is to the outer edge of the keyline (T200)');
    }
    assert.strictEqual(ringOffsetPx(SELECTED_GENE_STROKE_PX), 7.75, 'was 5.75 before the keyline (T200)');
    assert.strictEqual(ringReachPx(SELECTED_GENE_STROKE_PX), 12.25, 'was 8.25 before the keyline (T200)');
    assert.strictEqual(ringOffsetPx(ACTIVE_STROKE_PX), 6.75, 'was 4.75 before the keyline (T200)');
    // a wider stroke pushes the ring further out, by half the difference
    assert.strictEqual(ringOffsetPx(6) - ringOffsetPx(2), 2);
  });

  it('is a distance in CSS px: the same ring is a longer drawing distance on a smaller figure', () => {
    // 7.75 px at the scale of 390 px (0.36) is 21.5 units; at 1280 px (1) it is 7.75 units
    assert.ok(Math.abs(ringOffsetPx(SELECTED_GENE_STROKE_PX) / 0.36 - 21.53) < 0.01);
    assert.strictEqual(ringOffsetPx(SELECTED_GENE_STROKE_PX) / 1, 7.75);
  });
});

describe('outsetPolygonPath pushes a convex outline outwards by a distance, mitred (T181)', () => {
  it('moves every edge of a gene arrow out by exactly that distance and keeps the arrow\'s shape', () => {
    for (const strand of [1, -1, 0]) {
      const { points, path } = geneArrowShape(100, 160, 50, 22, strand);
      for (const distance of [0.5, 3, 5.75, 16]) {
        const out = pointsOf(outsetPolygonPath(points, distance));
        assert.strictEqual(out.length, points.length, 'one corner per corner');
        points.forEach((a, i) => {
          const b = points[(i + 1) % points.length];
          // the outset corners i and i + 1 lie on the line `distance` outside edge i
          assert.ok(Math.abs(distanceToLine(out[i], a, b) - distance) < EPS, `strand ${strand} d ${distance}: corner ${i}`);
          assert.ok(Math.abs(distanceToLine(out[(i + 1) % points.length], a, b) - distance) < EPS, `strand ${strand} d ${distance}: corner ${i + 1}`);
        });
        // outside, not inside: every corner of the arrow is `distance` or more inside every outset edge
        const xs = out.map(([x]) => x), ys = out.map(([, y]) => y);
        assert.ok(Math.min(...xs) < Math.min(...points.map(([x]) => x)) && Math.max(...xs) > Math.max(...points.map(([x]) => x)));
        assert.ok(Math.min(...ys) < 50 && Math.max(...ys) > 72);
      }
      assert.strictEqual(outsetPolygonPath(points, 0), path, 'no distance, no change');
    }
  });

  it('pushes the corners of a box straight out and the tip of an arrow along its bisector', () => {
    assert.strictEqual(outsetPolygonPath(geneArrowShape(100, 160, 50, 22, 0).points, 3), 'M 97 47 L 163 47 L 163 75 L 97 75 Z');
    const arrow = outsetPolygonPath(geneArrowShape(100, 160, 50, 22, 1).points, 5);
    // the tip (160, 61) moves right only (the shape is symmetric about y = 61), further than 5 because the corner is sharp
    const tip = pointsOf(arrow)[2];
    assert.strictEqual(tip[1], 61);
    assert.ok(tip[0] > 165 && tip[0] < 175, `tip at ${tip}`);
    const minus = pointsOf(outsetPolygonPath(geneArrowShape(100, 160, 50, 22, -1).points, 5))[2];
    assert.strictEqual(minus[1], 61);
    assert.ok(minus[0] < 95 && minus[0] > 85, `minus tip at ${minus}`);
  });

  it('does not depend on the winding of the polygon', () => {
    const { points } = geneArrowShape(10, 90, 0, 22, 1);
    const clockwise = pointsOf(outsetPolygonPath(points, 4));
    const counter = pointsOf(outsetPolygonPath([...points].reverse(), 4));
    assert.deepStrictEqual(counter.map((p) => p.join(',')).sort(), clockwise.map((p) => p.join(',')).sort());
  });

  it('draws a ring around every gene the track can draw, short ones included, which is never inside the gene', () => {
    const random = generator(181);
    for (let n = 0; n < 400; n += 1) {
      const xLeft = random() * 900;
      const width = random() < 0.3 ? random() * 14 : random() * 400; // from a sliver to a long gene
      const strand = [1, -1, 0, 1, -1][Math.floor(random() * 5)];
      const { points } = geneArrowShape(xLeft, xLeft + width, 69, 22, strand);
      const distance = 0.1 + random() * 25;
      const ring = pointsOf(outsetPolygonPath(points, distance));
      assert.ok(ring.length >= 4 && ring.every(([x, y]) => Number.isFinite(x) && Number.isFinite(y)), `gene ${n}`);
      // the ring encloses the gene's own bounding box, `distance` or more outside it on every side (an arrow's tip is the nearest corner)
      const left = Math.min(...points.map(([x]) => x)), right = Math.max(...points.map(([x]) => x));
      assert.ok(Math.min(...ring.map(([x]) => x)) <= left - distance + EPS, `gene ${n}: left`);
      assert.ok(Math.max(...ring.map(([x]) => x)) >= right + distance - EPS, `gene ${n}: right`);
      assert.ok(Math.min(...ring.map(([, y]) => y)) <= 69 - distance + EPS, `gene ${n}: top`);
      assert.ok(Math.max(...ring.map(([, y]) => y)) >= 91 + distance - EPS, `gene ${n}: bottom`);
    }
  });

  it('falls back to the rectangle around a shape that is not convex (a gene so short that its head overruns its tail), and to nothing for a line', () => {
    // 1 unit wide: `geneArrowShape` lays it out 12 wide for the label but its path ends at xRight, so the head's base is left of xLeft
    const { points } = geneArrowShape(100, 101, 50, 22, 1);
    assert.ok(points[1][0] < points[0][0], 'the head base is left of the tail: not a convex pentagon');
    const ring = outsetPolygonPath(points, 5);
    const corners = pointsOf(ring);
    assert.strictEqual(corners.length, 4, 'a rectangle');
    const xs = points.map(([x]) => x);
    assert.deepStrictEqual([Math.min(...corners.map(([x]) => x)), Math.max(...corners.map(([x]) => x))], [Math.min(...xs) - 5, Math.max(...xs) + 5]);
    assert.strictEqual(outsetPolygonPath([[0, 0], [1, 1]], 3), '');
    assert.strictEqual(outsetPolygonPath([], 3), '');
  });
});

describe('geneArrowShape hands out the corners its path is drawn from (T181)', () => {
  it('writes the path from the points, in the order and the format it always had', () => {
    for (const strand of [1, -1, 0]) {
      const { points, path } = geneArrowShape(100, 160, 50, 22, strand);
      assert.strictEqual(path, `M ${points.map(([x, y]) => `${x} ${y}`).join(' L ')} Z`);
    }
    assert.strictEqual(geneArrowShape(100, 160, 50, 22, 1).points.length, 5);
    assert.strictEqual(geneArrowShape(100, 160, 50, 22, -1).points.length, 5);
    assert.strictEqual(geneArrowShape(100, 160, 50, 22, null).points.length, 4);
  });
});

describe('the ring of the selected gene reaches further than the view\'s reveal reach once the figure is small (T181, T184)', () => {
  // The track's canvas is 980 units wide; at 390 px the figure is drawn at 0.36 and at 320 px about 0.25. A ring that reaches 12.25 CSS px
  // beyond the arrow's edge, 15 at the tip of the longest arrowhead (8.25 and 10.3 before the keyline of T200), is 34 / 42 and 49 / 60
  // canvas units, and the canvas's clip path cuts whatever is drawn beyond its edge.

  const TIP = Math.hypot(GENE_HEAD_MAX, 22 / 2) / (22 / 2); // the mitre of the longest arrowhead (GenomicTrackCanvas ARROW_TIP_MITRE)
  const reachUnits = (scale) => ringReachPx(SELECTED_GENE_STROKE_PX, TIP) / scale;
  const view = { start: 1000, end: 1980 }; // one bp per canvas unit, away from the start of the contig (a view at 0 is never panned left)
  const gene = { start: 1015, end: 1080 };

  it('has the mitre of a 95 degree corner at the tip of the longest arrowhead, and none on an edge', () => {
    assert.ok(Math.abs(TIP - 1.352) < 0.001, `mitre ${TIP}`);
    assert.strictEqual(ringReachPx(SELECTED_GENE_STROKE_PX), 12.25, 'on an edge, or a circle: no mitre');
    assert.ok(Math.abs(ringReachPx(SELECTED_GENE_STROKE_PX, TIP) - 14.98) < 0.01);
    // measured in the render at 390 px (ring bbox + its widest stroke's half, minus the gene's gap to the canvas edge): 10.3 px at the head of a minus-strand gene
    // before the keyline (T181), 15 with it (T200)
    const arrow = pointsOf(outsetPolygonPath(geneArrowShape(100, 160, 50, 22, -1).points, ringOffsetPx(SELECTED_GENE_STROKE_PX)));
    assert.ok(Math.abs(100 - Math.min(...arrow.map(([x]) => x)) + FOCUS_RING_HALF_WIDTH_PX - ringReachPx(SELECTED_GENE_STROKE_PX, TIP)) < 0.01, 'the tip of the outset arrow is where ringReachPx says');
  });

  it('is 15 canvas units at the scale of 1280 px and more than the old reach of 10 at every scale', () => {
    assert.ok(reachUnits(1) > 14.9 && reachUnits(1) < 15.1, `${reachUnits(1)}`);
    assert.ok(Math.abs(reachUnits(0.36) - 41.6) < 0.1);
    assert.ok(Math.abs(reachUnits(0.25) - 59.9) < 0.1);
  });

  it('reaches 4.5 px beyond the edge for a gene that is not selected: more than the old reach once the figure is under 0.45 (T200)', () => {
    // the ring of an unselected gene is centred on the arrow's edge, so its keyline is 4.5 CSS px beyond it: 10 canvas units at 0.45, 12.5 at 0.36 (390 px), 18 at 0.25 (320 px)
    assert.ok(Math.abs(FOCUS_RING_HALF_WIDTH_PX / 0.45 - 10) < 1e-9);
    assert.ok(Math.abs(FOCUS_RING_HALF_WIDTH_PX / 0.36 - 12.5) < 1e-9);
    assert.ok(Math.abs(FOCUS_RING_HALF_WIDTH_PX / 0.25 - 18) < 1e-9);
    const near = { start: 1000 + 12, end: 1000 + 70 }; // 12 units inside the nearer edge: inside the old 10 units, inside the ring's 12.5 at 0.36 and 18 at 0.25
    assert.strictEqual(revealGene(view, near, 24, 10), null, 'the old reach of 10: the gene is inside, its ring is cut by the canvas edge');
    for (const scale of [0.36, 0.25]) {
      const ring = FOCUS_RING_HALF_WIDTH_PX / scale;
      const next = revealGene(view, near, Math.max(24, ring + 1), Math.max(10, ring));
      assert.ok(next, `scale ${scale}: with the reach its ring needs the gene is panned in`);
    }
  });

  it('leaves a gene 15 units from the edge where it is with the old reach, and brings it in with the reach its ring needs', () => {
    assert.strictEqual(revealGene(view, gene, 24, 10), null, 'the old reach: the gene is inside, its ring is cut by the canvas edge');
    for (const scale of [0.36, 0.25]) {
      const ring = reachUnits(scale);
      const next = revealGene(view, gene, Math.max(24, ring + 1), Math.max(10, ring));
      assert.ok(next, `scale ${scale}: the gene is panned`);
      assert.ok(gene.start - next.start >= Math.max(24, ring + 1) - 1, `scale ${scale}: the gene lies the margin inside the edge, which holds the ring (${ring.toFixed(1)} units)`);
      assert.strictEqual(revealGene(next, gene, Math.max(24, ring + 1), Math.max(10, ring)), null, 'and is then left alone');
    }
    // at the scale of 1280 px the margin is the old one (the reach, 15 units, is still under the 24 of the margin)
    assert.strictEqual(Math.max(24, reachUnits(1) + 1), 24);
  });
});
