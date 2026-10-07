// T187: where a label goes when it is a box of its own size that must not cover a mark or another label, as pure functions.
// The cases are synthetic; the properties are the ones the GCF network is judged on in the render (no label over a node or another
// label, inside the canvas, a label left out rather than crowded in).
import { describe, it } from 'node:test';
import assert from 'node:assert';

import {
  distanceToRect,
  placeLabels,
  rectClearsDisc,
  rectsClear,
  slideInto,
} from '../utils/labelPlacement.ts';
import { monoTextBox, svgTextMetrics } from '../utils/svgText.ts';

const BOUNDS = { x1: 0, y1: 0, x2: 1000, y2: 800 };
const EPS = 1e-6;
const ANCHOR = { x: 500, y: 400, r: 30 };
const base = { bounds: BOUNDS, discs: [], gap: 4, clearance: 3 };
const request = (over = {}) => ({ id: 'a', width: 100, height: 20, anchor: ANCHOR, towards: 0, ...over });
const centre = (b) => [(b.x1 + b.x2) / 2, (b.y1 + b.y2) / 2];

function generator(seed) {
  let state = seed;
  return () => {
    state = (state * 1664525 + 1013904223) % 4294967296;
    return state / 4294967296;
  };
}

describe('the geometry a label is judged with (T187)', () => {
  it('measures the distance from a point to a rectangle, 0 inside it', () => {
    const rect = { x1: 10, y1: 10, x2: 30, y2: 20 };
    assert.strictEqual(distanceToRect(rect, 20, 15), 0);
    assert.strictEqual(distanceToRect(rect, 40, 15), 10);
    assert.strictEqual(distanceToRect(rect, 20, 0), 10);
    assert.strictEqual(distanceToRect(rect, 40, 30), Math.hypot(10, 10));
  });

  it('clears a disc by its edge and a rectangle by an axis', () => {
    const rect = { x1: 10, y1: 10, x2: 30, y2: 20 };
    assert.ok(rectClearsDisc(rect, { x: 40, y: 15, r: 7 }, 3), 'exactly the clearance');
    assert.ok(!rectClearsDisc(rect, { x: 40, y: 15, r: 7.1 }, 3));
    assert.ok(!rectClearsDisc(rect, { x: 20, y: 15, r: 1 }, 0), 'a disc under the rectangle');
    assert.ok(rectsClear(rect, { x1: 33, y1: 10, x2: 50, y2: 20 }, 3), 'exactly the clearance along x');
    assert.ok(!rectsClear(rect, { x1: 32.9, y1: 10, x2: 50, y2: 20 }, 3));
    assert.ok(rectsClear(rect, { x1: 12, y1: 23, x2: 20, y2: 30 }, 3), 'clear along y only');
    assert.ok(!rectsClear(rect, { x1: 12, y1: 12, x2: 20, y2: 30 }, 0), 'overlapping');
  });

  it('slides a rectangle back into the bounds, and refuses one that is larger than they are', () => {
    assert.deepStrictEqual(slideInto({ x1: -10, y1: 5, x2: 40, y2: 25 }, BOUNDS), { x1: 0, y1: 5, x2: 50, y2: 25 });
    assert.deepStrictEqual(slideInto({ x1: 980, y1: 790, x2: 1030, y2: 810 }, BOUNDS), { x1: 950, y1: 780, x2: 1000, y2: 800 });
    assert.deepStrictEqual(slideInto({ x1: 100, y1: 100, x2: 150, y2: 120 }, BOUNDS), { x1: 100, y1: 100, x2: 150, y2: 120 });
    assert.strictEqual(slideInto({ x1: 0, y1: 0, x2: 1200, y2: 20 }, BOUNDS), null);
    assert.strictEqual(slideInto({ x1: 0, y1: 0, x2: 20, y2: 900 }, BOUNDS), null);
  });
});

describe('a label sits next to what it names and is left out rather than crowded in (T187)', () => {
  it('puts a lone label exactly the gap from its anchor, on the side it was asked for', () => {
    const [right] = placeLabels([request({ towards: 0 })], base);
    assert.ok(Math.abs(right.x1 - (ANCHOR.x + ANCHOR.r + 4)) < 1e-6, 'right: its near edge is the gap from the anchor');
    assert.ok(Math.abs(centre(right)[1] - ANCHOR.y) < 1e-6);
    const [above] = placeLabels([request({ towards: -Math.PI / 2 })], base);
    assert.ok(Math.abs(above.y2 - (ANCHOR.y - ANCHOR.r - 4)) < 1e-6, 'above: its near edge is the gap from the anchor');
    assert.ok(Math.abs(centre(above)[0] - ANCHOR.x) < 1e-6);
    const [left] = placeLabels([request({ towards: Math.PI })], base);
    assert.ok(Math.abs(left.x2 - (ANCHOR.x - ANCHOR.r - 4)) < 1e-6);
    // a diagonal: the box touches the gap at its corner, no nearer
    const [diagonal] = placeLabels([request({ towards: Math.PI / 4 })], base);
    assert.ok(Math.abs(distanceToRect(diagonal, ANCHOR.x, ANCHOR.y) - (ANCHOR.r + 4)) < 1e-6);
  });

  it('turns to the neighbouring direction when something is in the preferred one, and keeps clear of it', () => {
    const blocker = { x: 600, y: 400, r: 30 };
    const [box] = placeLabels([request({ towards: 0 })], { ...base, discs: [blocker] });
    assert.ok(box, 'a free direction exists');
    assert.ok(rectClearsDisc(box, blocker, 3));
    assert.ok(centre(box)[0] !== undefined && Math.abs(centre(box)[1] - ANCHOR.y) > 1, 'it left the horizontal');
  });

  it('is left out (null) when every direction is blocked, and drawn anyway, inside the bounds, when it is forced', () => {
    // a wall of boxes over the whole canvas: nothing is free at any distance
    const wall = [{ x1: 0, y1: 0, x2: 1000, y2: 800 }];
    assert.deepStrictEqual(placeLabels([request()], { ...base, boxes: wall }), [null]);
    const [forced] = placeLabels([request({ force: true })], { ...base, boxes: wall });
    assert.ok(forced && forced.x1 >= 0 && forced.x2 <= 1000 && forced.y1 >= 0 && forced.y2 <= 800, 'inside the bounds');
  });

  it('places a forced label like any other when a free place exists: forcing only matters when nothing is free', () => {
    const node = { x: 560, y: 400, r: 25 };
    const [placed] = placeLabels([request({ towards: 0, force: true })], { ...base, discs: [node] });
    assert.ok(placed && rectClearsDisc(placed, node, 3), 'a free place was there, and the label took one');
    assert.deepStrictEqual(placed, placeLabels([request({ towards: 0 })], { ...base, discs: [node] })[0], 'the same box as without force');
  });

  it('forced, it covers no more than the first candidate would (random scenes, an independent measure of the overlap)', () => {
    const depth = (box, r, discs, boxes, gap, clearance) => {
      let total = Math.max(0, r.anchor.r + gap - distanceToRect(box, r.anchor.x, r.anchor.y));
      for (const d of discs) total += Math.max(0, d.r + clearance - distanceToRect(box, d.x, d.y));
      for (const b of boxes) {
        const dx = Math.min(box.x2, b.x2) - Math.max(box.x1, b.x1) + clearance;
        const dy = Math.min(box.y2, b.y2) - Math.max(box.y1, b.y1) + clearance;
        if (dx > 0 && dy > 0) total += Math.min(dx, dy);
      }
      return total;
    };
    const rnd = generator(77);
    let compared = 0;
    let better = 0;
    for (let scene = 0; scene < 300; scene += 1) {
      const anchor = { x: 100 + rnd() * 800, y: 80 + rnd() * 640, r: 10 + rnd() * 30 };
      const discs = Array.from({ length: 20 + Math.floor(rnd() * 120) }, () => ({ x: rnd() * 1000, y: rnd() * 800, r: 8 + rnd() * 26 }));
      const r = request({ anchor, towards: rnd() * 6, width: 80 + rnd() * 200, height: 16 + rnd() * 6, force: true });
      const options = { ...base, discs, gap: 4, clearance: 3, reach: [0] };
      const [wide] = placeLabels([r], { ...options, directions: 16 });
      const [narrow] = placeLabels([r], { ...options, directions: 1 });
      if (!wide || !narrow) continue;
      compared += 1;
      const dWide = depth(wide, r, discs, [], 4, 3);
      const dNarrow = depth(narrow, r, discs, [], 4, 3);
      assert.ok(dWide <= dNarrow + 1e-6, `scene ${scene}: ${dWide} vs ${dNarrow}`);
      if (dWide < dNarrow - 1e-6) better += 1;
    }
    assert.ok(compared > 200 && better > 20, `compared ${compared}, improved ${better}`);
  });

  it('is left out when the label is wider than the canvas, forced or not', () => {
    assert.deepStrictEqual(placeLabels([request({ width: 1200 })], base), [null]);
    assert.deepStrictEqual(placeLabels([request({ width: 1200, force: true })], base), [null]);
  });

  it('gives the first request the first pick: a second one with the same wish takes the next free place, clear of the first', () => {
    const [a, b] = placeLabels([request({ id: 'a' }), request({ id: 'b' })], base);
    assert.ok(a && b);
    assert.ok(Math.abs(a.x1 - (ANCHOR.x + ANCHOR.r + 4)) < 1e-6, 'the first one has its place');
    assert.ok(rectsClear(a, b, 3), 'the second keeps clear of it');
    const [b2, a2] = placeLabels([request({ id: 'b' }), request({ id: 'a' })], base);
    assert.deepStrictEqual(b2, a, 'the order decides who gets the place');
    assert.deepStrictEqual(a2, b);
  });

  it('goes further out (a line of its height, then more) before it gives up, and only after every direction at the gap failed', () => {
    // a box around the anchor that a label at the gap overlaps in every direction; one line further out is free
    const around = [{ x1: 500 - 38, y1: 400 - 38, x2: 500 + 38, y2: 400 + 38 }];
    const hugging = placeLabels([request({ width: 40, height: 20 })], base)[0];
    const outer = placeLabels([request({ width: 40, height: 20 })], { ...base, boxes: around })[0];
    assert.ok(outer, 'free one line out');
    assert.ok(distanceToRect(outer, ANCHOR.x, ANCHOR.y) > distanceToRect(hugging, ANCHOR.x, ANCHOR.y) + 1, 'it sits further from the anchor than a label that had room');
    assert.ok(distanceToRect(outer, ANCHOR.x, ANCHOR.y) >= ANCHOR.r + 4 + 20 - 1e-6, 'a line (its height) further than the gap');
    // the default reach is one line: a wall two lines thick is not crossed, a longer reach crosses it
    const thick = [{ x1: 500 - 38, y1: 400 - 38, x2: 500 + 38, y2: 400 + 38 }, { x1: 500 - 62, y1: 400 - 62, x2: 500 + 62, y2: 400 - 36 }, { x1: 500 - 62, y1: 400 + 36, x2: 500 + 62, y2: 400 + 62 }, { x1: 500 - 62, y1: 400 - 62, x2: 500 - 36, y2: 400 + 62 }, { x1: 500 + 36, y1: 400 - 62, x2: 500 + 62, y2: 400 + 62 }];
    assert.deepStrictEqual(placeLabels([request({ width: 40, height: 20 })], { ...base, boxes: thick }), [null], 'the default reach stops one line out');
    const far = placeLabels([request({ width: 40, height: 20 })], { ...base, boxes: thick, reach: [0, 1, 2, 3] })[0];
    assert.ok(far, 'a longer reach finds the free place beyond the wall');
    assert.ok(thick.every((box) => rectsClear(far, box, 3)));
  });

  it('keeps off a soft disc while a free candidate avoids it, and crosses it when none does', () => {
    const halo = { x: 630, y: 400, r: 50 };
    // preferred direction (right) lies over the halo: the label turns away from it
    const [turned] = placeLabels([request({ towards: 0 })], { ...base, soft: [halo] });
    assert.ok(rectClearsDisc(turned, halo, 0), 'a candidate that avoids the soft disc exists and wins');
    // a canvas so narrow that only the right-hand direction fits: the label crosses the soft disc rather than vanish
    const narrow = { x1: 480, y1: 380, x2: 800, y2: 420 };
    const [crossed] = placeLabels([request({ towards: 0, width: 100, height: 20, anchor: { x: 500, y: 400, r: 10 } })], { ...base, bounds: narrow, soft: [halo] });
    assert.ok(crossed, 'not left out');
    assert.ok(!rectClearsDisc(crossed, halo, 0), 'it crosses the soft disc: it was the only free place');
  });

  it('never covers a hard disc with a soft preference: a soft disc is not a node', () => {
    const node = { x: 600, y: 400, r: 20 };
    const [box] = placeLabels([request({ towards: 0 })], { ...base, discs: [node], soft: [{ x: 700, y: 300, r: 5 }] });
    assert.ok(box && rectClearsDisc(box, node, 3));
  });

  it('gives no label to a circle that lies outside the bounds, and still labels one that is half in', () => {
    // a circle far outside the window (the GCF network zoomed in: most families are off screen): sliding its label in would put it
    // at the edge, far from the circle it names
    const far = { x: 2000, y: 400, r: 30 };
    assert.deepStrictEqual(placeLabels([request({ anchor: far, towards: Math.PI })], base), [null]);
    assert.deepStrictEqual(placeLabels([request({ anchor: far, towards: Math.PI, force: true })], base), [null], 'forced or not');
    assert.deepStrictEqual(placeLabels([request({ anchor: { x: 500, y: -300, r: 30 }, towards: 0 })], base), [null]);
    // a circle at the very edge of the window: its label is slid in, within a line of where it was
    const edge = { x: 995, y: 400, r: 30 };
    const [box] = placeLabels([request({ anchor: edge, towards: 0 })], base);
    assert.ok(box && box.x2 <= 1000 + EPS && distanceToRect(box, edge.x, edge.y) >= edge.r + 4 - 1e-6, 'placed inside, the gap from the circle');
    // a circle just outside the left edge, label above it: still near it
    const [near] = placeLabels([request({ anchor: { x: -10, y: 400, r: 30 }, towards: -Math.PI / 2, width: 40 })], base);
    assert.ok(near === null || distanceToRect(near, -10, 400) <= 30 + 4 + 20 + 20 + 1e-6, 'never further than a line plus the slide');
  });

  it('does not change what it is given and answers the same twice', () => {
    const discs = [{ x: 560, y: 380, r: 12 }];
    const boxes = [{ x1: 520, y1: 330, x2: 600, y2: 350 }];
    const snapshot = JSON.stringify({ discs, boxes });
    const requests = [request({ id: 'a' }), request({ id: 'b', towards: 2 })];
    const first = placeLabels(requests, { ...base, discs, boxes });
    assert.strictEqual(JSON.stringify({ discs, boxes }), snapshot);
    assert.deepStrictEqual(placeLabels(requests, { ...base, discs, boxes }), first);
    assert.strictEqual(boxes.length, 1, 'the fixed boxes are not extended by the labels placed');
  });

  it('holds on random scenes: every box placed is inside the bounds, the gap from its anchor and the clearance from every disc and box', () => {
    const rnd = generator(20261007);
    let placed = 0;
    let left = 0;
    for (let scene = 0; scene < 400; scene += 1) {
      const count = 1 + Math.floor(rnd() * 30);
      const gap = 2 + rnd() * 8;
      const clearance = 1 + rnd() * 6;
      const anchors = Array.from({ length: count }, () => ({ x: -200 + rnd() * 1400, y: -150 + rnd() * 1100, r: 10 + rnd() * 40 }));
      const discs = Array.from({ length: Math.floor(rnd() * 160) }, () => ({ x: rnd() * 1000, y: rnd() * 800, r: 3 + rnd() * 24 }));
      const fixed = Array.from({ length: Math.floor(rnd() * 3) }, () => { const x = rnd() * 900; const y = rnd() * 700; return { x1: x, y1: y, x2: x + 20 + rnd() * 100, y2: y + 10 + rnd() * 40 }; });
      const requests = anchors.map((anchor, i) => ({ id: `r${i}`, width: 30 + rnd() * 260, height: 14 + rnd() * 16, anchor, towards: (rnd() - 0.5) * 2 * Math.PI }));
      const out = placeLabels(requests, { bounds: BOUNDS, discs, boxes: fixed, gap, clearance, soft: anchors });
      assert.strictEqual(out.length, requests.length);
      const earlier = [...fixed];
      out.forEach((box, i) => {
        if (!box) { left += 1; return; }
        placed += 1;
        const r = requests[i];
        assert.ok(box.x1 >= -EPS && box.y1 >= -EPS && box.x2 <= 1000 + EPS && box.y2 <= 800 + EPS, `scene ${scene} #${i}: inside the bounds`);
        assert.ok(Math.abs(box.x2 - box.x1 - r.width) < EPS && Math.abs(box.y2 - box.y1 - r.height) < EPS, 'the box is the size asked for');
        assert.ok(distanceToRect(box, r.anchor.x, r.anchor.y) >= r.anchor.r + gap - 1e-6, `scene ${scene} #${i}: the gap from its anchor`);
        // and never far from it: the gap, the default reach (a line) and at most one more line of sliding back into the bounds
        assert.ok(distanceToRect(box, r.anchor.x, r.anchor.y) <= r.anchor.r + gap + 2 * r.height + 1e-6, `scene ${scene} #${i}: within a line or two of its anchor`);
        discs.forEach((disc, k) => assert.ok(rectClearsDisc(box, disc, clearance - 1e-6), `scene ${scene} #${i}: clear of disc ${k}`));
        earlier.forEach((other, k) => assert.ok(rectsClear(box, other, clearance - 1e-6), `scene ${scene} #${i}: clear of box ${k}`));
        earlier.push(box);
      });
    }
    assert.ok(placed > 400, `the scenes place labels (${placed})`);
    assert.ok(left > 20, `and some are crowded out (${left}): the property above is not met by luck`);
  });
});

describe('the six families of the demo report keep their 12.33 px labels at every width of the card (T187)', () => {
  // The orbit layout of GcfNetworkGraph for six single-BGC families (the demo `NC_007199.1`): the inner ring, radius 135 around
  // (550, 430), a family circle of 28 units, one node of 14 units at its centre. The scales are the ones measured in headless
  // Chrome on the 1100 x 900 canvas: 1280 and 1024 px (a window 900 px high: 0.78), 768, 390 and 320 px.
  const CENTRE = { x: 550, y: 430 };
  const families = Array.from({ length: 6 }, (_, k) => {
    const angle = (k / 6) * 2 * Math.PI;
    return { id: `FAM_0000${k + 3}`, x: CENTRE.x + 135 * Math.cos(angle), y: CENTRE.y + 135 * Math.sin(angle), angle };
  });
  const scenes = [[1280, 0.78], [1024, 0.78], [768, 0.595], [390, 0.2709], [320, 0.207]];

  for (const [width, scale] of scenes) {
    it(`places all six labels, clear of every node and of each other, inside the canvas, at ${width} px`, () => {
      const metrics = svgTextMetrics(scale);
      const px = metrics.unitsPerPx;
      const bounds = { x1: 3 * px, y1: 3 * px, x2: 1100 - 3 * px, y2: 900 - 3 * px };
      const discs = families.map((f) => ({ x: f.x, y: f.y, r: 14 + px }));
      const requests = families.map((f) => ({ id: f.id, ...monoTextBox(f.id, metrics), anchor: { x: f.x, y: f.y, r: 28 }, towards: f.angle }));
      const boxes = placeLabels(requests, { bounds, discs, soft: families.map((f) => ({ x: f.x, y: f.y, r: 28 })), gap: 4 * px, clearance: 3 * px });
      assert.ok(boxes.every(Boolean), `${boxes.filter((b) => !b).length} left out`);
      boxes.forEach((box, i) => {
        assert.ok(box.x1 >= bounds.x1 - 1e-6 && box.x2 <= bounds.x2 + 1e-6 && box.y1 >= bounds.y1 - 1e-6 && box.y2 <= bounds.y2 + 1e-6, 'inside the canvas');
        discs.forEach((disc) => assert.ok(rectClearsDisc(box, disc, 3 * px - 1e-6), 'clear of every node'));
        boxes.forEach((other, k) => { if (k > i) assert.ok(rectsClear(box, other, 3 * px - 1e-6), 'clear of every other label'); });
        // 12.33 CSS px high text: the box is the line (14.8 px) and the halo (3 px)
        assert.ok(Math.abs((box.y2 - box.y1) * scale - (12.33 * 1.2 + 3)) < 1e-6);
        assert.ok(Math.abs((box.x2 - box.x1) * scale - (9 * 12.33 * 0.6 + 3)) < 1e-6);
      });
    });
  }

  it('leaves labels out, rather than crowd them, when sixteen families have no room for sixteen 67 px labels (a 298 px canvas)', () => {
    // sixteen families on the three orbits of the layout (6 + 10), as the stress sample draws them
    const rings = [[6, 135, 0], [10, 250, 0.25]];
    const many = rings
      .flatMap(([count, radius, phase]) => Array.from({ length: count }, (_, k) => {
        const angle = (k / count) * 2 * Math.PI + phase;
        return { x: CENTRE.x + radius * Math.cos(angle), y: CENTRE.y + radius * Math.sin(angle), angle };
      }))
      .map((f, i) => ({ ...f, id: `FAM_${String(i + 1).padStart(5, '0')}` }));
    const placedAt = (scale) => {
      const metrics = svgTextMetrics(scale);
      const px = metrics.unitsPerPx;
      const bounds = { x1: 3 * px, y1: 3 * px, x2: 1100 - 3 * px, y2: 900 - 3 * px };
      const requests = many.map((f) => ({ id: f.id, ...monoTextBox(f.id, metrics), anchor: { x: f.x, y: f.y, r: 40 }, towards: f.angle }));
      return placeLabels(requests, { bounds, discs: many.map((f) => ({ x: f.x, y: f.y, r: 14 + px })), gap: 4 * px, clearance: 3 * px }).filter(Boolean).length;
    };
    assert.strictEqual(placedAt(0.78), 16, 'at 1280 px every family has its label');
    const narrow = placedAt(0.207);
    assert.ok(narrow < 16, `at 320 px some are left out (${narrow} of 16 placed)`);
    assert.ok(narrow >= 6, `but not all of them (${narrow} of 16 placed)`);
  });
});
