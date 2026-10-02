// T169: where the tool names, the text on a bar and the CASSIS island of the genomic track go, as pure functions
// (positions in, boxes out), so that no text crossing another shape or the canvas edge is checked without a browser.
// The numbers below are synthetic and live only in this test; the "measured" cases reproduce the x positions the
// demo sample NC_007199.1 had in the canvas's 980 px when the card was written (BGC_001/003/005/007/009).
import { describe, it } from 'node:test';
import assert from 'node:assert';

import {
  BAR_TEXT_PADDING,
  islandGeometry,
  leftBufferBp,
  placeBarText,
  placeIslandCaption,
  toolDataStart,
  visibleSpan,
} from '../utils/trackLayout.ts';

const W = 980;
const CHAR = 8; // the track's 13.33 px monospace face
const METRICS = { nameX: 14, charWidth: CHAR, gap: 8 };
const AREA = { minX: 94, maxX: W };

// A seeded generator keeps the random cases repeatable.
function generator(seed) {
  let state = seed;
  return () => {
    state = (state * 1664525 + 1013904223) % 4294967296;
    return state / 4294967296;
  };
}

describe('the part of a mark that is in the data area', () => {
  it('is the mark itself when it is inside', () => {
    assert.deepStrictEqual(visibleSpan({ x1: 200, x2: 500 }, AREA), { x1: 200, x2: 500 });
  });

  it('is cut at the left edge (the name gutter) and at the right edge (the canvas)', () => {
    assert.deepStrictEqual(visibleSpan({ x1: -300, x2: 500 }, AREA), { x1: 94, x2: 500 });
    assert.deepStrictEqual(visibleSpan({ x1: 700, x2: 1400 }, AREA), { x1: 700, x2: 980 });
    assert.deepStrictEqual(visibleSpan({ x1: -50, x2: 2000 }, AREA), { x1: 94, x2: 980 });
  });

  it('is nothing for a mark wholly outside, or one that only touches an edge', () => {
    assert.strictEqual(visibleSpan({ x1: 10, x2: 90 }, AREA), null, 'wholly under the names');
    assert.strictEqual(visibleSpan({ x1: 990, x2: 1100 }, AREA), null, 'wholly right of the canvas');
    assert.strictEqual(visibleSpan({ x1: 40, x2: 94 }, AREA), null, 'touching the gutter edge is not in view');
    assert.strictEqual(visibleSpan({ x1: 980, x2: 1000 }, AREA), null, 'touching the canvas edge is not in view');
  });
});

describe('the room kept for the tool names (T169)', () => {
  it('starts the data area right of the longest name, with the gap', () => {
    // 'antiSMASH' (9 characters) is drawn at x = 14 and ends at 86 (measured); the first bar of a cluster that begins at
    // its start was drawn at 81.7, 4.8 px under the name.
    assert.strictEqual(toolDataStart(['antiSMASH'], METRICS), 94);
    assert.strictEqual(toolDataStart(['CoreFinder'], METRICS), 102, 'CoreFinder ends at 94 and was 12 px under the bar');
    assert.strictEqual(toolDataStart(['SMIPS', 'f-BGM', 'antiSMASH', 'FunBGCeX'], METRICS), 94, 'the longest name of the rows decides');
    assert.strictEqual(toolDataStart(['SMIPS'], METRICS), 62);
  });

  it('keeps no gutter for a track with no row', () => {
    assert.strictEqual(toolDataStart([], METRICS), 0);
  });

  it('leaves a name clear of every bar drawn in the data area, in every row', () => {
    const names = ['CASSIS', 'antiSMASH', 'FunBGCeX', 'SMIPS', 'f-BGM', 'CoreFinder', 'ICSBGC', 'starfish'];
    const start = toolDataStart(names, METRICS);
    for (const name of names) {
      const nameEnd = METRICS.nameX + name.length * CHAR;
      assert.ok(nameEnd + METRICS.gap <= start, `${name} ends at ${nameEnd}, ${METRICS.gap} px before the data area at ${start}`);
    }
    // Whatever bar there is, what is drawn of it starts at or right of the data area.
    for (const x1 of [-500, 0, 50, 81.7, 94, 200]) {
      assert.ok(visibleSpan({ x1, x2: x1 + 1200 }, { minX: start, maxX: W }).x1 >= start);
    }
  });
});

describe('the default view keeps the room for the names (T169)', () => {
  // The view is [clusterStart - left, clusterEnd + right] over 980 px: where the cluster's first base is drawn.
  const firstBaseX = (span, right, left) => (left / (left + span + right)) * W;

  it('is the buffer the view always had when the names already fit in it', () => {
    // BGC_001: span 30,839, buffer 10 % = 3,084 bp, so the first base was drawn at 81.7.
    assert.strictEqual(leftBufferBp(30839, 3084, 62, W), 3084, 'SMIPS only: ends at 54, the buffer is wide enough');
    assert.strictEqual(leftBufferBp(30839, 3084, 0, W), 3084, 'no row, no gutter');
  });

  it('grows just enough for the first base to be drawn at the data area, antiSMASH and CoreFinder', () => {
    for (const [dataStart, name] of [[94, 'antiSMASH'], [102, 'CoreFinder']]) {
      const left = leftBufferBp(30839, 3084, dataStart, W);
      assert.ok(left > 3084, `${name} needs more than the 10 % buffer`);
      assert.ok(firstBaseX(30839, 3084, left) >= dataStart, `${name}: the first base is at ${firstBaseX(30839, 3084, left)}`);
      assert.ok(firstBaseX(30839, 3084, left - 1) < dataStart, `${name}: one base less would cut it`);
    }
  });

  it('puts the first base at or right of the data area for any cluster, buffer and gutter, random cases', () => {
    const random = generator(20261002);
    let grown = 0;
    for (let round = 0; round < 500; round++) {
      const span = Math.round(500 + random() * 400000);
      const buffer = Math.max(2000, Math.round(span * 0.1));
      const dataStart = Math.round(random() * 300);
      const left = leftBufferBp(span, buffer, dataStart, W);
      assert.ok(left >= buffer, 'never narrower than the buffer the view had');
      assert.ok(firstBaseX(span, buffer, left) >= dataStart - 1e-9, `round ${round}: ${firstBaseX(span, buffer, left)} < ${dataStart}`);
      if (left > buffer) {
        grown++;
        assert.ok(firstBaseX(span, buffer, left - 1) < dataStart, `round ${round}: more room than needed`);
      }
    }
    assert.ok(grown > 20 && grown < 480, `${grown} of 500 cases grew: both outcomes must be exercised`);
  });

  it('does not divide by nothing for a gutter as wide as the canvas', () => {
    assert.strictEqual(leftBufferBp(1000, 2000, W, W), 2000);
    assert.strictEqual(leftBufferBp(1000, 2000, W + 50, W), 2000);
  });
});

describe('the class text of a bar (T169)', () => {
  const text = (chars) => chars * CHAR;

  it('stays at the bar\'s centre when the whole bar is in view, as before', () => {
    // BGC_003: antiSMASH 'NRPS-like' on a bar from 94.4 to 898.8 (the view of the cluster with its buffer).
    const box = placeBarText({ x1: 94.4, x2: 898.8 }, text(9), AREA);
    assert.strictEqual(box.centre, (94.4 + 898.8) / 2);
    assert.strictEqual(box.x1, box.centre - 36);
    assert.strictEqual(box.x2, box.centre + 36);
  });

  it('keeps a text that fits inside its bar with a little to spare, as before', () => {
    // BGC_001 of NC_007199.1, FunBGCeX 'TC (Pyr4)' (72 px) on a bar 78.5 px wide: drawn before, still drawn.
    const box = placeBarText({ x1: 429.2, x2: 507.7 }, text(9), AREA);
    assert.ok(box !== null);
    assert.ok(box.x1 >= 429.2 + BAR_TEXT_PADDING && box.x2 <= 507.7 - BAR_TEXT_PADDING);
    assert.strictEqual(BAR_TEXT_PADDING, 2);
  });

  it('is centred on the part of the bar that is in the canvas when the bar leaves it', () => {
    // BGC_007 zoomed in 4 times: 'NRPS, chimeric TS' (17 characters) on a bar of 760..1400: it was drawn at 972..1108.
    const box = placeBarText({ x1: 760, x2: 1400 }, text(17), AREA);
    assert.strictEqual(box.centre, 870);
    assert.deepStrictEqual([box.x1, box.x2], [802, 938]);
    assert.ok(box.x1 >= AREA.minX && box.x2 <= AREA.maxX);
    // BGC_005: 'PT (UbiA)' (9 characters) was drawn at 975..1047 on a bar that runs on past the right edge.
    const second = placeBarText({ x1: 640, x2: 1300 }, text(9), AREA);
    assert.strictEqual(second.centre, 810);
    assert.ok(second.x2 <= W);
  });

  it('is centred on the part right of the name gutter when the bar starts under the names', () => {
    const box = placeBarText({ x1: -400, x2: 600 }, text(4), AREA);
    assert.strictEqual(box.centre, (94 + 600) / 2);
    assert.ok(box.x1 >= AREA.minX, 'never over the tool names');
  });

  it('is left out when the visible part is too short for the text and its padding', () => {
    // 'NRPS, chimeric TS' needs 136 + 2 * 2 = 140 px of visible bar.
    assert.ok(placeBarText({ x1: 841, x2: 1500 }, text(17), AREA) === null, 'only 139 px in the canvas');
    assert.ok(placeBarText({ x1: 840, x2: 1500 }, text(17), AREA) !== null, 'exactly 140 px: fits');
    assert.ok(placeBarText({ x1: 940, x2: 1052 }, text(5), AREA) === null, 'BGC_007 \'Other\' at 1012..1052: only 40 px of its bar is in the canvas');
    assert.ok(placeBarText({ x1: 50, x2: 160 }, text(9), AREA) === null, 'a bar cut by the gutter');
  });

  it('is left out for a bar with nothing in view', () => {
    assert.strictEqual(placeBarText({ x1: 1000, x2: 1800 }, text(4), AREA), null);
    assert.strictEqual(placeBarText({ x1: -800, x2: 60 }, text(4), AREA), null);
    assert.strictEqual(placeBarText({ x1: 200, x2: 200 }, text(0), AREA) === null, true, 'a bar of no width has no text');
  });

  it('is a box of the text width, always inside the canvas and the bar, never closer than the padding (random cases, brute-force oracle)', () => {
    const random = generator(20261003);
    let drawn = 0;
    let left = 0;
    for (let round = 0; round < 2000; round++) {
      const x1 = Math.round(random() * 1600 - 500);
      const bar = { x1, x2: x1 + Math.round(1 + random() * (random() < 0.5 ? 150 : 1500)) };
      const width = text(1 + Math.floor(random() * 20));
      const box = placeBarText(bar, width, AREA);
      // The oracle: every box position on a half-pixel grid that has the padding on both sides inside the visible bar.
      let fits = false;
      for (let at = AREA.minX - width; at <= AREA.maxX; at += 0.5) {
        if (at - BAR_TEXT_PADDING >= Math.max(bar.x1, AREA.minX) && at + width + BAR_TEXT_PADDING <= Math.min(bar.x2, AREA.maxX)) {
          fits = true;
          break;
        }
      }
      assert.strictEqual(box !== null, fits, `round ${round}: bar ${JSON.stringify(bar)}, text ${width}`);
      if (!box) {
        left++;
        continue;
      }
      drawn++;
      assert.ok(Math.abs(box.x2 - box.x1 - width) < 1e-9, 'the text keeps its width');
      assert.ok(box.x1 >= AREA.minX && box.x2 <= AREA.maxX, `round ${round}: inside the data area`);
      assert.ok(box.x1 >= bar.x1 + BAR_TEXT_PADDING - 1e-9 && box.x2 <= bar.x2 - BAR_TEXT_PADDING + 1e-9, `round ${round}: inside the bar`);
      const visible = visibleSpan(bar, AREA);
      assert.ok(Math.abs(box.centre - (visible.x1 + visible.x2) / 2) < 1e-9, 'centred on the visible part');
      if (bar.x1 >= AREA.minX && bar.x2 <= AREA.maxX) assert.ok(Math.abs(box.centre - (bar.x1 + bar.x2) / 2) < 1e-9, 'a bar wholly in view: its own centre');
    }
    assert.ok(drawn > 300 && left > 300, `${drawn} drawn and ${left} left out: both outcomes must be exercised`);
  });
});

describe('the caption of the CASSIS island (T169)', () => {
  const caption = 'CASSIS Co-regulated Island [17.8 kb]'.length * CHAR;

  it('is centred on the island when the island is in view', () => {
    const box = placeIslandCaption({ x1: 394.4, x2: 619.1 }, caption, W, 4);
    assert.strictEqual(box.centre, (394.4 + 619.1) / 2);
    assert.ok(Math.abs(box.x2 - box.x1 - caption) < 1e-9);
  });

  it('is centred on the visible part of an island the view cuts, and moved inwards at the canvas edge', () => {
    // BGC_007 zoomed in 4 times: the island runs from x = -250 to 640; its caption was drawn at -109..178.
    const cut = placeIslandCaption({ x1: -250, x2: 640 }, caption, W, 4);
    assert.strictEqual(cut.centre, 320);
    assert.ok(cut.x1 >= 4 && cut.x2 <= W - 4);
    // An island whose visible part is narrower than its caption, at the left edge: the caption is kept inside.
    const edge = placeIslandCaption({ x1: -900, x2: 20 }, caption, W, 4);
    assert.strictEqual(edge.x1, 4);
    const right = placeIslandCaption({ x1: 950, x2: 3000 }, caption, W, 4);
    assert.strictEqual(right.x2, W - 4);
  });

  it('is left out for an island with no part in the canvas, or a caption wider than the canvas', () => {
    assert.strictEqual(placeIslandCaption({ x1: -900, x2: -10 }, caption, W, 4), null);
    assert.strictEqual(placeIslandCaption({ x1: 1000, x2: 1500 }, caption, W, 4), null);
    assert.strictEqual(placeIslandCaption({ x1: 100, x2: 500 }, W, W, 4), null);
  });

  it('never leaves the canvas, on random islands', () => {
    const random = generator(20261004);
    for (let round = 0; round < 1000; round++) {
      const x1 = Math.round(random() * 2000 - 700);
      const island = { x1, x2: x1 + Math.round(2 + random() * 1200) };
      const width = (20 + Math.floor(random() * 30)) * CHAR;
      const box = placeIslandCaption(island, width, W, 4);
      if (visibleSpan(island, { minX: 0, maxX: W }) === null) {
        assert.strictEqual(box, null);
        continue;
      }
      assert.ok(box.x1 >= 4 - 1e-9 && box.x2 <= W - 4 + 1e-9, `round ${round}`);
      assert.ok(Math.abs(box.x2 - box.x1 - width) < 1e-9);
    }
  });
});

describe('the island\'s box and the Track 1 title (T169)', () => {
  // The numbers of GenomicTrackCanvas: Track 1's line at y = 80, the title's baseline 16 above it, 22 px gene arrows
  // with a 1 px outline, a 1.5 px dashed box line, 1.5 px between the title and the box line and between that and the arrows.
  const METRICS_1 = {
    titleOffset: 16,
    geneHeight: 22,
    boxStroke: 1.5,
    geneStroke: 1,
    clearance: 1.5,
    captionCapHeight: 9.8,
    captionGap: 3,
  };

  it('starts the box below the title, with air: no part of the box line is at the title\'s height', () => {
    const geometry = islandGeometry(80, METRICS_1);
    const titleBaseline = 80 - 16;
    // The title is a line of capitals, so its ink ends at its baseline; the box line's upper edge is below that.
    assert.ok(geometry.boxY - METRICS_1.boxStroke / 2 > titleBaseline, `the box line's upper edge ${geometry.boxY - 0.75} is above the title's baseline ${titleBaseline}`);
    assert.strictEqual(geometry.boxY, 66.25, 'the box that used to start at y = 54, through the title');
    assert.ok(geometry.boxY - 0.75 - titleBaseline >= 1.5, 'with 1.5 px of air under the title');
  });

  it('keeps the gene arrows inside the box, centred on the track line, with room for both outlines', () => {
    const geometry = islandGeometry(80, METRICS_1);
    const arrowTop = 80 - 11 - 0.5;
    const arrowBottom = 80 + 11 + 0.5;
    assert.ok(geometry.boxY + 0.75 + 1.5 <= arrowTop, 'the box line is above the arrows, with 1.5 px of air');
    assert.ok(geometry.boxY + geometry.boxHeight - 0.75 - 1.5 >= arrowBottom, 'and below them');
    assert.strictEqual(geometry.boxY + geometry.boxHeight / 2, 80, 'centred on the track line');
  });

  it('never makes the box narrower than the arrows, whatever the title\'s position', () => {
    // A title that sat lower than the arrows' top would leave no room under it; the box still holds the arrows.
    const geometry = islandGeometry(80, { ...METRICS_1, titleOffset: 8 });
    assert.ok(geometry.boxY + 0.75 <= 80 - 11.5 && geometry.boxY + geometry.boxHeight - 0.75 >= 80 + 11.5);
    // A title far above gives the box the room up to it, never less than the arrows' need.
    const tall = islandGeometry(80, { ...METRICS_1, titleOffset: 30 });
    assert.ok(tall.boxHeight >= 25.5);
  });

  it('puts the caption under the box, clear of it and of the Track 2 title', () => {
    const geometry = islandGeometry(80, METRICS_1);
    const boxBottom = geometry.boxY + geometry.boxHeight + 0.75;
    const captionInkTop = geometry.captionY - 9.8;
    assert.ok(captionInkTop >= boxBottom + 3 - 1e-9, 'its capitals start 3 px under the box line');
    // Track 2's title is at captainTrackY - 14 = 156 at the closest (not zoomed); the caption's descenders end by captionY + 2.7.
    assert.ok(geometry.captionY + 2.7 < 156 - 9.8, 'and ends above the Track 2 title');
  });

  it('holds for any track position', () => {
    for (const trackY of [60, 80, 120]) {
      const geometry = islandGeometry(trackY, METRICS_1);
      assert.ok(geometry.boxY - 0.75 > trackY - 16);
      assert.ok(geometry.boxY + geometry.boxHeight > trackY + 11);
      assert.ok(geometry.captionY > geometry.boxY + geometry.boxHeight);
    }
  });
});
