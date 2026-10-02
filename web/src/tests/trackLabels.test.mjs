// T158: where the "anchor gene only" labels of one Track 3 row go, as a pure function (positions in,
// label boxes out), so that overlaps are checked without a browser. The positions below are synthetic and live
// only in this test; the three "measured" rows reproduce the x positions the demo sample's SMIPS rows had in
// the canvas's 980 px (BGC_007, BGC_008, BGC_009 of NC_007199.1) when the card was written.
import { describe, it } from 'node:test';
import assert from 'node:assert';

import { ANCHOR_LABEL_GAP, LABEL_CLEARANCE, pickLabelBoxes, placeAnchorLabels } from '../utils/trackLabels.ts';

const W = 128; // 'anchor gene only' at 8 px a character
const SMIPS_MIN_X = 14 + 5 * 8 + 12; // the tool name 'SMIPS' ends at 54; the labels stay 12 px clear of it
const LAYOUT = { width: W, minX: SMIPS_MIN_X, maxX: 980 };
const anchor = (x1, x2) => ({ x1, x2, labelled: true });
const bar = (x1, x2) => ({ x1, x2, labelled: false });

// Every property the card asks for, checked from the output alone: a drawn label sits inside the canvas,
// clear of the tool name, beside its own marker, and apart from every other mark and every other label.
function assertNoOverlap(marks, boxes, layout = LAYOUT) {
  assert.strictEqual(boxes.length, marks.length);
  boxes.forEach((box, i) => {
    if (box === null) return;
    assert.ok(marks[i].labelled, `mark ${i} is not an anchor-only marker and has no label`);
    assert.ok(box.x2 - box.x1 === layout.width, `label ${i} keeps its width`);
    assert.ok(box.x1 >= layout.minX && box.x2 <= layout.maxX, `label ${i} stays between the tool name and the canvas edge`);
    const own = box.side === 'right' ? box.x1 - marks[i].x2 : marks[i].x1 - box.x2;
    assert.strictEqual(own, ANCHOR_LABEL_GAP, `label ${i} is ${ANCHOR_LABEL_GAP} px from its own marker`);
    marks.forEach((other, k) => {
      if (k === i) return;
      assert.ok(box.x2 <= other.x1 || box.x1 >= other.x2, `label ${i} covers mark ${k}`);
      assert.ok(
        box.x2 + LABEL_CLEARANCE <= other.x1 || box.x1 >= other.x2 + LABEL_CLEARANCE,
        `label ${i} is closer than ${LABEL_CLEARANCE} px to mark ${k}`
      );
    });
    boxes.forEach((otherBox, k) => {
      if (k === i || otherBox === null) return;
      assert.ok(box.x2 <= otherBox.x1 || box.x1 >= otherBox.x2, `label ${i} covers label ${k}`);
    });
  });
}

const labelled = (boxes) => boxes.filter((b) => b !== null).length;

describe('placing the anchor-only labels of one Track 3 row (T158)', () => {
  it('puts the label of a lone marker at its right, as before', () => {
    const marks = [anchor(300, 340)];
    const boxes = placeAnchorLabels(marks, LAYOUT);
    assert.deepStrictEqual(boxes, [{ side: 'right', x1: 348, x2: 476 }]);
    assertNoOverlap(marks, boxes);
  });

  it('moves the label to the marker\'s left when the right side would leave the canvas', () => {
    const marks = [anchor(784, 851)]; // BGC_005: 851 + 8 + 128 = 987 > 980
    const boxes = placeAnchorLabels(marks, LAYOUT);
    assert.deepStrictEqual(boxes, [{ side: 'left', x1: 648, x2: 776 }]);
    assertNoOverlap(marks, boxes);
  });

  it('BGC_007: two markers 55 px apart no longer draw the first label through the second marker and label', () => {
    const marks = [anchor(475, 499), anchor(553, 594)];
    const boxes = placeAnchorLabels(marks, LAYOUT);
    // The old rule drew both to the right: 507..635 over the second marker (553..594) and 601..729 over the second label.
    assert.deepStrictEqual(boxes, [
      { side: 'left', x1: 339, x2: 467 },
      { side: 'right', x1: 602, x2: 730 },
    ]);
    assertNoOverlap(marks, boxes);
  });

  it('BGC_008: a label that would cover a wide neighbouring marker goes to the left of its own', () => {
    const marks = [anchor(381, 421), anchor(478, 599)];
    const boxes = placeAnchorLabels(marks, LAYOUT);
    assert.deepStrictEqual(boxes.map((b) => b?.side), ['left', 'right']);
    assertNoOverlap(marks, boxes);
  });

  it('BGC_009: three markers get three labels, the first two on their left, so none shares a stretch', () => {
    const marks = [anchor(204, 215), anchor(445, 536), anchor(639, 653)];
    const boxes = placeAnchorLabels(marks, LAYOUT);
    // Greedy "right if it fits" would leave the middle marker without a label.
    assert.deepStrictEqual(boxes.map((b) => b?.side), ['left', 'left', 'right']);
    assert.strictEqual(labelled(boxes), 3);
    assertNoOverlap(marks, boxes);
  });

  it('prefers the right-hand side when every marker can be labelled either way', () => {
    const marks = [anchor(100, 120), anchor(400, 420), anchor(700, 720)];
    const boxes = placeAnchorLabels(marks, LAYOUT);
    assert.deepStrictEqual(boxes.map((b) => b?.side), ['right', 'right', 'right']);
    assertNoOverlap(marks, boxes);
  });

  it('draws no label for a marker with no room on either side, and invents nothing in its place', () => {
    // Free stretches of 40 px each way: nothing 128 px wide fits, so the row is three bare markers.
    const marks = [anchor(300, 340), anchor(380, 420), anchor(460, 500)];
    const boxes = placeAnchorLabels(marks, { ...LAYOUT, minX: 290, maxX: 510 });
    assert.deepStrictEqual(boxes, [null, null, null]);
  });

  it('lets the first marker take its left and leaves the second bare when the canvas ends before a label fits at its right', () => {
    // 100 px between the markers is too narrow for a label (128 + 2 * 16); the second marker's own right side ends
    // at 400 (a short canvas, as when the view is zoomed into one end of the cluster) and its left is the first's.
    const marks = [anchor(220, 240), anchor(320, 340)];
    const boxes = placeAnchorLabels(marks, { ...LAYOUT, maxX: 400 });
    assert.deepStrictEqual(boxes, [{ side: 'left', x1: 84, x2: 212 }, null]);
    assertNoOverlap(marks, boxes, { ...LAYOUT, maxX: 400 });
  });

  it('treats a filled bar as an obstacle that never gets a label of its own', () => {
    const marks = [anchor(300, 340), bar(360, 620)];
    const boxes = placeAnchorLabels(marks, LAYOUT);
    assert.strictEqual(boxes[1], null, 'a bar carries its class text inside itself, not this label');
    assert.deepStrictEqual(boxes[0], { side: 'left', x1: 164, x2: 292 });
    assertNoOverlap(marks, boxes);
  });

  it('keeps a label out of the stretch the tool name takes at the left of the row', () => {
    // The only left-hand box would start at 100 - 8 - 128 = -36, then at 160 - 136 = 24: under 'SMIPS' (14..54).
    const marks = [anchor(160, 170), bar(190, 970)];
    const boxes = placeAnchorLabels(marks, LAYOUT);
    assert.deepStrictEqual(boxes, [null, null]);
    // A marker 70 px further right has room at its left.
    const farther = [anchor(230, 240), bar(262, 970)];
    assert.deepStrictEqual(placeAnchorLabels(farther, LAYOUT)[0], { side: 'left', x1: 94, x2: 222 });
  });

  it('draws no label for a marker that is not in the viewport', () => {
    const marks = [anchor(-300, -250), anchor(1100, 1150), anchor(400, 440)];
    const boxes = placeAnchorLabels(marks, LAYOUT);
    assert.strictEqual(boxes[0], null);
    assert.strictEqual(boxes[1], null);
    assert.deepStrictEqual(boxes[2], { side: 'right', x1: 448, x2: 576 });
  });

  it('returns boxes in the order of the marks it was given, whatever their order along the row', () => {
    const sorted = [anchor(475, 499), anchor(553, 594)];
    const reversed = [sorted[1], sorted[0]];
    const a = placeAnchorLabels(sorted, LAYOUT);
    const b = placeAnchorLabels(reversed, LAYOUT);
    assert.deepStrictEqual(b, [a[1], a[0]]);
  });

  it('does not change its input and gives the same answer twice', () => {
    const marks = [anchor(204, 215), anchor(445, 536), anchor(639, 653)];
    const frozen = JSON.stringify(marks);
    const first = placeAnchorLabels(marks, LAYOUT);
    assert.strictEqual(JSON.stringify(marks), frozen);
    assert.deepStrictEqual(placeAnchorLabels(marks, LAYOUT), first);
  });

  it('answers for an empty row and for a row with no anchor-only marker', () => {
    assert.deepStrictEqual(placeAnchorLabels([], LAYOUT), []);
    assert.deepStrictEqual(placeAnchorLabels([bar(100, 900)], LAYOUT), [null]);
  });

  it('never overlaps and never leaves a labelable marker bare without a reason, on random rows (brute-force oracle)', () => {
    // A small seeded generator keeps the test repeatable.
    let state = 20260101;
    const random = () => {
      state = (state * 1664525 + 1013904223) % 4294967296;
      return state / 4294967296;
    };
    // The oracle tries every assignment of {none, left, right} to the markers and keeps the best by
    // (labels, right-hand labels), which is the rule the function states.
    const oracle = (marks, layout) => {
      const choices = marks.map((mark, i) => {
        const options = [null];
        if (mark.labelled && mark.x2 >= 0 && mark.x1 <= layout.maxX) {
          for (const [side, x1] of [
            ['right', mark.x2 + ANCHOR_LABEL_GAP],
            ['left', mark.x1 - ANCHOR_LABEL_GAP - layout.width],
          ]) {
            const box = { side, x1, x2: x1 + layout.width };
            const inBounds = box.x1 >= layout.minX && box.x2 <= layout.maxX;
            const clear = marks.every((o, k) => k === i || box.x2 <= o.x1 - LABEL_CLEARANCE || box.x1 >= o.x2 + LABEL_CLEARANCE);
            if (inBounds && clear) options.push(box);
          }
        }
        return options;
      });
      let best = { count: -1, rights: -1 };
      const walk = (i, chosen) => {
        if (i === marks.length) {
          const boxes = chosen.filter((b) => b !== null);
          for (const a of boxes) {
            for (const b of boxes) {
              if (a !== b && !(a.x2 + LABEL_CLEARANCE <= b.x1 || b.x2 + LABEL_CLEARANCE <= a.x1)) return;
            }
          }
          const rights = boxes.filter((b) => b.side === 'right').length;
          if (boxes.length > best.count || (boxes.length === best.count && rights > best.rights)) best = { count: boxes.length, rights };
          return;
        }
        for (const option of choices[i]) walk(i + 1, [...chosen, option]);
      };
      walk(0, []);
      return best;
    };

    let rowsWithLabels = 0;
    let rowsWithBareMarker = 0;
    for (let round = 0; round < 400; round++) {
      const n = 1 + Math.floor(random() * 6);
      const marks = [];
      for (let k = 0; k < n; k++) {
        const x1 = Math.round(random() * 1000 - 10);
        const width = Math.round(4 + random() * (random() < 0.3 ? 200 : 40));
        marks.push({ x1, x2: x1 + width, labelled: random() < 0.8 });
      }
      const boxes = placeAnchorLabels(marks, LAYOUT);
      assertNoOverlap(marks, boxes);
      const want = oracle(marks, LAYOUT);
      assert.strictEqual(labelled(boxes), want.count, `round ${round}: as many labels as the best layout gives (${JSON.stringify(marks)})`);
      assert.strictEqual(boxes.filter((b) => b?.side === 'right').length, want.rights, `round ${round}: the most right-hand labels among those`);
      if (labelled(boxes) > 0) rowsWithLabels++;
      if (marks.some((m, i) => m.labelled && boxes[i] === null)) rowsWithBareMarker++;
    }
    // The generator really exercises both outcomes.
    assert.ok(rowsWithLabels > 100, `only ${rowsWithLabels} of 400 random rows had a label`);
    assert.ok(rowsWithBareMarker > 20, `only ${rowsWithBareMarker} of 400 random rows had a bare marker`);
  });
});

// T184: the rule both the anchor-only labels (Track 3) and the captain labels (Track 2) pick their boxes with.
describe('picking the boxes of a row of labels (T184)', () => {
  const box = (x1, x2, preferred = false) => ({ x1, x2, preferred });
  const like = (b) => b.preferred;

  it('takes the most labels, then the most preferred boxes, and answers in the order of the candidates', () => {
    // Marker 0 can take a preferred box that blocks marker 1, or a plain one that does not: two labels beat one preferred.
    const candidates = [[box(100, 300, true), box(0, 50)], [box(120, 200, true)], []];
    const picks = pickLabelBoxes(candidates, [0, 1, 2], LABEL_CLEARANCE, like);
    assert.deepStrictEqual(picks, [box(0, 50), box(120, 200, true), null]);
    // With the same count, the preferred one wins.
    assert.deepStrictEqual(pickLabelBoxes([[box(0, 50), box(10, 60, true)]], [0], LABEL_CLEARANCE, like), [box(10, 60, true)]);
  });

  it('keeps the clearance between two picked boxes and the order of the markers it is given', () => {
    const candidates = [[box(0, 100)], [box(100 + LABEL_CLEARANCE - 1, 300)], [box(100 + LABEL_CLEARANCE, 400)]];
    assert.deepStrictEqual(pickLabelBoxes(candidates, [0, 1, 2], LABEL_CLEARANCE, like), [box(0, 100), null, box(100 + LABEL_CLEARANCE, 400)]);
    // The second marker comes first along the track here, so its box is the one the first is measured against.
    assert.deepStrictEqual(pickLabelBoxes([[box(200, 300)], [box(0, 100)]], [1, 0], LABEL_CLEARANCE, like), [box(200, 300), box(0, 100)]);
  });

  it('answers for no marker', () => {
    assert.deepStrictEqual(pickLabelBoxes([], [], LABEL_CLEARANCE, like), []);
  });
});
