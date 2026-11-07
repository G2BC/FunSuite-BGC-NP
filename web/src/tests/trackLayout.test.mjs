// T169: where the tool names, the text on a bar and the CASSIS island of the genomic track go, as pure functions
// (positions in, boxes out), so that no text crossing another shape or the canvas edge is checked without a browser.
// The numbers below are synthetic and live only in this test; the "measured" cases reproduce the x positions the
// demo sample NC_007199.1 had in the canvas's 980 px when the card was written (BGC_001/003/005/007/009).
// T178 adds the ruler's tick labels, the locus tag on a gene arrow and the label under a captain marker.
// T184 adds the labels of close captain markers and the view a keyboard-focused gene is brought into.
// T185 adds the zoom keys while a gene holds the keyboard focus.
// T207: a selected, hovered or focused gene whose arrow has no room for its locus tag has none (it was squeezed over its neighbours).
// T197 adds the width the canvas is drawn at, the lines of a text that does not fit it, the rows that stack them, the island's
// caption in two wordings and the counts of the captains out of view.
// T209 adds the view a drag gives (panView: the mouse's pan and a finger's).
// T208 adds the tool names that stand above their rows on a narrow canvas (toolNamesStacked, toolGutter, toolRowLayout, anchorLabelsMinX).
import { describe, it, after } from 'node:test';
import assert from 'node:assert';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

import {
  BAR_TEXT_PADDING,
  CANVAS_MAX_WIDTH,
  CANVAS_MIN_WIDTH,
  TAG_BODY_PADDING,
  TAG_MIN_ROOM,
  TAG_MIN_SHOWN_ROOM,
  TAG_MIN_SQUEEZED_ROOM,
  TOOL_NAME_LINE,
  TRACK_LINE,
  TRACK_REFERENCE_WIDTH,
  STACKED_NAMES_GUTTER_SHARE,
  anchorLabelsMinX,
  canvasWidthFor,
  dataAreaRect,
  islandGeometry,
  keepTextInCanvas,
  layoutRuler,
  leftBufferBp,
  messageRowSpans,
  placeBarText,
  placeCaptainLabels,
  placeEdgeCounters,
  placeFirstCaption,
  placeIslandCaption,
  panView,
  placeLocusTag,
  revealGene,
  revealGeneInCanvas,
  tagBodyOf,
  toolDataStart,
  trackRows,
  visibleSpan,
  wrapLines,
  zoomKeepingGene,
  toolGutter,
  toolNamesStacked,
  toolRowLayout,
  zoomView,
} from '../utils/trackLayout.ts';
import { LABEL_CLEARANCE } from '../utils/trackLabels.ts';
import { geneArrowShape } from '../utils/geneStrand.ts';
import { nextTickStep, niceTickStep, tickLabels, tickPositions } from '../utils/coordinateMath.ts';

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

describe('a text kept inside the canvas (T178)', () => {
  it('is centred where it was asked to be when it fits with its margins', () => {
    const box = keepTextInCanvas(500, 100, W, 4);
    assert.deepStrictEqual(box, { x1: 450, x2: 550, centre: 500 });
  });

  it('moves inwards by as much as it needs, no more, at either edge', () => {
    // The captain label of a marker at the left edge: 480 px of text centred on x = 60 was drawn at -180..300.
    assert.deepStrictEqual(keepTextInCanvas(60, 480, W, 4), { x1: 4, x2: 484, centre: 244 });
    assert.deepStrictEqual(keepTextInCanvas(930, 480, W, 4), { x1: 496, x2: 976, centre: 736 });
    assert.deepStrictEqual(keepTextInCanvas(40, 64, W, 4), { x1: 8, x2: 72, centre: 40 }, 'it fits: untouched');
  });

  it('is left out when it is wider than the canvas minus its margins', () => {
    assert.strictEqual(keepTextInCanvas(490, W - 7, W, 4), null);
    assert.ok(keepTextInCanvas(490, W - 8, W, 4) !== null);
  });

  it('is what the island caption uses: the same boxes as before', () => {
    const caption = 36 * CHAR;
    assert.deepStrictEqual(placeIslandCaption({ x1: -900, x2: 20 }, caption, W, 4), keepTextInCanvas(10, caption, W, 4));
  });
});

// The step rule the ruler always had, and its labels, as the oracle for "a ruler that already kept its gap is unchanged".
function oldRuler(start, end) {
  const rough = Math.max(1, end - start) / 8;
  const step = niceTickStep(rough);
  return { step, positions: tickPositions(start, end, step) };
}

describe('the ruler of the genomic track (T178)', () => {
  const METRICS = { charWidth: CHAR, gap: 8, margin: 4, targetTicks: 8 };
  const width = (label) => label.length * CHAR;
  const xOf = (pos, start, end, canvas) => ((pos - start) / Math.max(1, end - start)) * canvas;

  // The views the demo sample NC_007199.1 had at its default zoom when the card was written (BGC_001 .. BGC_009), from the
  // positions of the ticks measured in headless Chrome.
  const VIEWS = {
    BGC_001: [99259, 136784],
    BGC_003: [709338, 790023],
    BGC_004: [1457745, 1474829],
    BGC_005: [1612424, 1627815],
    BGC_007: [2255048, 2423649],
    BGC_008: [2972228, 3073476],
  };

  it('widens a step whose labels overlapped: BGC_001 had 100.0 kb and 102.0 kb 52 px apart, 11 px over each other', () => {
    const [start, end] = VIEWS.BGC_001;
    const old = oldRuler(start, end);
    assert.strictEqual(old.step, 2000);
    assert.strictEqual(old.positions.length, 19, 'the 18-odd labels of the card');
    assert.ok(xOf(102000, start, end, W) - xOf(100000, start, end, W) < 53, 'the old ticks were 52 px apart for labels 64 px wide');
    const layout = layoutRuler(start, end, W, METRICS);
    assert.strictEqual(layout.step, 5000);
    assert.deepStrictEqual(layout.ticks.map((t) => t.label), ['100.0 kb', '105.0 kb', '110.0 kb', '115.0 kb', '120.0 kb', '125.0 kb', '130.0 kb', '135.0 kb']);
    assert.ok(layout.ticks.every((t) => t.box !== null), 'every tick keeps its label');
  });

  it('keeps the step of a ruler whose labels already kept their gap, and every label centred on its tick', () => {
    for (const name of ['BGC_007', 'BGC_008']) {
      const [start, end] = VIEWS[name];
      const layout = layoutRuler(start, end, W, METRICS);
      assert.strictEqual(layout.step, oldRuler(start, end).step, name);
      assert.deepStrictEqual(layout.ticks.map((t) => t.pos), oldRuler(start, end).positions, name);
      for (const tick of layout.ticks) {
        assert.ok(tick.box !== null, `${name} ${tick.label}`);
        assert.ok(Math.abs(tick.box.centre - tick.x) < 1e-9 || tick.x - width(tick.label) / 2 < 4 || tick.x + width(tick.label) / 2 > W - 4, `${name} ${tick.label}: centred unless it is at an edge`);
      }
    }
    assert.deepStrictEqual(layoutRuler(...VIEWS.BGC_007, W, METRICS).ticks.map((t) => t.label), ['2.26 Mb', '2.28 Mb', '2.30 Mb', '2.32 Mb', '2.34 Mb', '2.36 Mb', '2.38 Mb', '2.40 Mb', '2.42 Mb']);
  });

  it('prints three decimals where two made labels repeat: BGC_004 read 1.46 Mb four times in a row at its default view', () => {
    const [start, end] = VIEWS.BGC_004;
    const layout = layoutRuler(start, end, W, METRICS);
    assert.strictEqual(layout.step, 2000, 'the step did not need to change');
    assert.deepStrictEqual(layout.ticks.map((t) => t.label), ['1.458 Mb', '1.460 Mb', '1.462 Mb', '1.464 Mb', '1.466 Mb', '1.468 Mb', '1.470 Mb', '1.472 Mb', '1.474 Mb']);
    // BGC_005: 15 labels of 1.61 / 1.62 / 1.63 Mb at 62 px; its 3-decimal labels are 64 px wide, so the step goes to 2 kb.
    const second = layoutRuler(...VIEWS.BGC_005, W, METRICS);
    assert.strictEqual(second.step, 2000);
    assert.deepStrictEqual(second.ticks.map((t) => t.label), ['1.614 Mb', '1.616 Mb', '1.618 Mb', '1.620 Mb', '1.622 Mb', '1.624 Mb', '1.626 Mb']);
  });

  it('never repeats a label zoomed in on a Mb position: BGC_007 zoomed in 4 times read 2.32 2.33 2.33 2.33 2.34 ...', () => {
    const layout = layoutRuler(2_312_000, 2_366_000, W, METRICS);
    const labels = layout.ticks.map((t) => t.label);
    assert.strictEqual(new Set(labels).size, labels.length);
    assert.ok(labels.includes('2.325 Mb') || layout.step >= 10_000, 'a tick at 2,325,000 is 2.325 Mb');
    assert.deepStrictEqual(layout.ticks.map((t) => t.label), ['2.315 Mb', '2.320 Mb', '2.325 Mb', '2.330 Mb', '2.335 Mb', '2.340 Mb', '2.345 Mb', '2.350 Mb', '2.355 Mb', '2.360 Mb', '2.365 Mb'].filter((label) => labels.includes(label)));
  });

  it('moves the first and last label inwards instead of drawing them out of the canvas: 100.0 kb was drawn at -12.6..51.4', () => {
    const [start, end] = VIEWS.BGC_001;
    const first = layoutRuler(start, end, W, METRICS).ticks[0];
    assert.ok(Math.abs(first.x - 19.35) < 0.01, 'the tick is 19.35 px from the edge');
    assert.deepStrictEqual([first.box.x1, first.box.x2], [4, 68], 'its label keeps the 4 px margin and was moved no further');
    const last = layoutRuler(start, 136_784 + 1_600, W, METRICS).ticks.at(-1);
    assert.ok(last.box.x2 <= W - 4 && last.box.x1 >= 4);
  });

  it('leaves a label out, and keeps its tick, when moving it inwards would put it within the gap of its neighbour', () => {
    // BGC_002's view at the default zoom: ticks every 500 bp, 73.7 px apart; the tick at 178.0 kb is 30.6 px from the right edge,
    // so its label would be moved to 912..976 and sit 4.3 px from the label of 177.5 kb.
    const layout = layoutRuler(171_570, 178_207, W, METRICS);
    assert.strictEqual(layout.step, 500);
    const last = layout.ticks.at(-1);
    assert.strictEqual(last.pos, 178_000);
    assert.strictEqual(last.box, null, 'no label');
    assert.ok(last.x > 0 && last.x < W, 'the tick stays');
    assert.ok(layout.ticks.slice(0, -1).every((t) => t.box !== null));
  });

  it('gives a tick of a ruler no label rather than a cut one, whatever the canvas', () => {
    const narrow = layoutRuler(0, 10_000, 90, METRICS);
    for (const tick of narrow.ticks) assert.ok(tick.box === null || (tick.box.x1 >= 4 && tick.box.x2 <= 86));
    const none = layoutRuler(0, 10_000, 60, METRICS);
    assert.ok(none.ticks.every((t) => t.box === null || (t.box.x1 >= 4 && t.box.x2 <= 56)));
  });

  it('is finite and sound at the extremes: a 1 bp view, a view with no tick in it, a whole chromosome', () => {
    for (const [start, end] of [[0, 1], [5, 5], [1, 5], [0, 12_000_000], [3_999_999, 4_000_001]]) {
      const layout = layoutRuler(start, end, W, METRICS);
      assert.ok(Number.isFinite(layout.step) && layout.step > 0, `${start}..${end}`);
      assert.ok(layout.ticks.length <= 40, `${layout.ticks.length} ticks`);
      for (const tick of layout.ticks) assert.ok(tick.x >= -1e-6 && tick.x <= W + 1e-6);
    }
  });

  it('holds every rule on random views, widths and positions (brute-force oracle)', () => {
    const random = generator(20261014);
    let widened = 0;
    let moved = 0;
    let leftOut = 0;
    let unchanged = 0;
    for (let round = 0; round < 4000; round++) {
      const canvas = [980, 980, 980, 700, 420][Math.floor(random() * 5)];
      const start = Math.floor(random() * 6_000_000);
      const span = Math.round(Math.pow(10, 3.17 + random() * 3.4)); // 1.5 kb .. 3.7 Mb
      const end = start + span;
      const layout = layoutRuler(start, end, canvas, METRICS);
      const name = `round ${round}: ${start}..${end} on ${canvas}`;

      // The ticks: every multiple of a nice step inside the view, the labels distinct and exact.
      assert.strictEqual(niceTickStep(layout.step), layout.step, `${name}: step ${layout.step} is nice`);
      assert.deepStrictEqual(layout.ticks.map((t) => t.pos), tickPositions(start, end, layout.step), name);
      const labels = layout.ticks.map((t) => t.label);
      assert.deepStrictEqual(labels, tickLabels(layout.ticks.map((t) => t.pos)), name);
      assert.strictEqual(new Set(labels).size, labels.length, `${name}: a label repeats`);
      for (const tick of layout.ticks) assert.ok(Math.abs(tick.x - xOf(tick.pos, start, end, canvas)) < 1e-9, name);

      // The step: the first nice step from the old one up whose neighbouring labels keep the gap (checked label pair by label pair).
      const keepsGap = (step) => {
        const positions = tickPositions(start, end, step);
        const text = tickLabels(positions);
        return positions.every((pos, i) => i === 0 || xOf(pos, start, end, canvas) - xOf(positions[i - 1], start, end, canvas) >= (width(text[i - 1]) + width(text[i])) / 2 + 8 - 1e-9);
      };
      let expected = niceTickStep(span / 8);
      const base = expected;
      while (!keepsGap(expected)) expected = nextTickStep(expected);
      assert.strictEqual(layout.step, expected, `${name}: the step`);
      if (expected > base) widened++;
      else unchanged++;

      // The labels: every drawn box has its text's width, keeps the margin and the gap, and was moved no further than it had to be.
      const boxes = layout.ticks.filter((t) => t.box !== null).map((t) => ({ tick: t, ...t.box }));
      for (const { tick, x1, x2, centre } of boxes) {
        assert.ok(Math.abs(x2 - x1 - width(tick.label)) < 1e-9, `${name}: box width`);
        assert.ok(x1 >= 4 - 1e-9 && x2 <= canvas - 4 + 1e-9, `${name}: ${tick.label} at ${x1}..${x2} leaves the canvas`);
        assert.ok(Math.abs(centre - (x1 + x2) / 2) < 1e-9, name);
        const wanted1 = tick.x - width(tick.label) / 2;
        if (wanted1 >= 4 && wanted1 + width(tick.label) <= canvas - 4) assert.ok(Math.abs(x1 - wanted1) < 1e-9, `${name}: a label that fits stays centred on its tick`);
        else {
          moved++;
          assert.ok(Math.abs(x1 - 4) < 1e-9 || Math.abs(x2 - (canvas - 4)) < 1e-9, `${name}: a moved label sits against the margin it would have crossed`);
        }
      }
      for (let i = 0; i < boxes.length; i++) {
        for (let k = i + 1; k < boxes.length; k++) {
          const a = boxes[i];
          const b = boxes[k];
          assert.ok(a.x2 + 8 <= b.x1 + 1e-9 || b.x2 + 8 <= a.x1 + 1e-9, `${name}: ${a.tick.label} and ${b.tick.label} are within the gap`);
        }
      }
      // A label is left out only at an end of the ruler, and only because moving it inwards would not leave it clear of another.
      layout.ticks.forEach((tick, i) => {
        if (tick.box !== null) return;
        leftOut++;
        assert.ok(i === 0 || i === layout.ticks.length - 1, `${name}: ${tick.label} is left out but is not an end tick`);
        const w = width(tick.label);
        const x1 = Math.min(Math.max(tick.x - w / 2, 4), canvas - 4 - w);
        const clash = boxes.some((b) => !(x1 + w + 8 <= b.x1 + 1e-9 || b.x2 + 8 <= x1 + 1e-9));
        assert.ok(clash || w > canvas - 8, `${name}: ${tick.label} was left out although it fitted`);
      });
    }
    assert.ok(widened > 400 && unchanged > 400, `${widened} widened, ${unchanged} unchanged: both outcomes must be exercised`);
    assert.ok(moved > 500 && leftOut > 50, `${moved} moved and ${leftOut} left out: both must be exercised`);
  });
});

// The code of GenomicTrackCanvas before T178, kept here as the oracle for "a gene wholly in view keeps its tag".
function oldTag(centre, room, natural, forced, canvas) {
  if (centre < -50 || centre > canvas + 50) return null;
  const available = Math.max(8, room);
  if (available < 14 && !forced) return null;
  const squeezed = natural > available;
  if (squeezed && available < 20 && !forced) return null;
  return { centre, width: squeezed ? available : natural, squeezed };
}

describe('the locus tag on a gene arrow (T178)', () => {
  const AREA_IN = { minX: 4, maxX: W - 4 };
  const TAG_CHAR = 12.33 * 0.58;
  const natural = (tag) => tag.length * TAG_CHAR;

  it('is the tag the arrow always got when the arrow is in view', () => {
    // BGC_003 of the default view: AFUA_6G03470 on an arrow whose body is centred on 428.25 with 37 px of room.
    const tag = placeLocusTag({ centre: 428.25, room: 52 }, natural('AFUA_6G03470'), AREA_IN, false);
    assert.deepStrictEqual(tag, { centre: 428.25, width: 52, squeezed: true });
    const roomy = placeLocusTag({ centre: 600, room: 140 }, natural('AFUA_6G03470'), AREA_IN, false);
    assert.deepStrictEqual(roomy, { centre: 600, width: natural('AFUA_6G03470'), squeezed: false });
  });

  it('is centred on the part of the arrow that is in the canvas, inside it, when the view cuts the arrow', () => {
    // An arrow whose body runs from -300 to 330 (centre 15, room 626): only 4..330 is in the area; the tag was drawn at -43..73.
    const tag = placeLocusTag({ centre: 15, room: 626 }, natural('AFUA_6G03470'), AREA_IN, false);
    assert.strictEqual(tag.centre, (4 + 328) / 2);
    assert.ok(tag.centre - tag.width / 2 >= 4 && tag.centre + tag.width / 2 <= 328 + 1e-9);
    assert.strictEqual(tag.squeezed, false);
    const right = placeLocusTag({ centre: 965, room: 100 }, natural('AFUA_6G03470'), AREA_IN, false);
    assert.strictEqual(right.squeezed, true, '22 px of the arrow are in the canvas');
    assert.ok(right.centre + right.width / 2 <= W - 4 + 1e-9);
  });

  it('is left out when what is left of the arrow in the canvas has too little room, selected or not', () => {
    assert.strictEqual(placeLocusTag({ centre: -40, room: 100 }, natural('AFUA_6G03470'), AREA_IN, false), null, 'only 14 px of room... not shown');
    assert.strictEqual(placeLocusTag({ centre: 1050, room: 100 }, natural('AFUA_6G03470'), AREA_IN, true), null, 'wholly out of the canvas: nothing to hold a tag, selected or not');
    assert.strictEqual(placeLocusTag({ centre: -200, room: 100 }, natural('AFUA_6G03470'), AREA_IN, true), null);
  });

  it('takes the body of the arrow the outline really spans, which is the arrow\'s laid-out body from 12 px up (T207)', () => {
    assert.strictEqual(TAG_BODY_PADDING, 4);
    for (const [xLeft, xRight, strand] of [[100, 112, 1], [100, 160, -1], [100, 400, 0], [-50, 20, 1], [900, 1100, -1], [300, 312.5, 0]]) {
      const shape = geneArrowShape(xLeft, xRight, 0, 22, strand);
      assert.deepStrictEqual(tagBodyOf(shape, xLeft, xRight), { centre: shape.centerX, room: shape.width - shape.headWidth - 4 }, `${xLeft}..${xRight} strand ${strand}`);
    }
    // A gene under 12 px is laid out in 12 (its head, its centre), but its outline is drawn from its own two ends: a 3 px box with no head
    // had 8 px of room in the laid-out width, enough for a forced tag, over the 3 px it really is and the arrows beside it.
    const box = geneArrowShape(300, 303, 0, 22, 0);
    assert.strictEqual(box.width - box.headWidth - 4, TAG_MIN_ROOM, 'the laid-out width left exactly the least room');
    assert.deepStrictEqual(tagBodyOf(box, 300, 303), { centre: box.centerX, room: -1 });
    assert.strictEqual(placeLocusTag(tagBodyOf(box, 300, 303), natural('AFUA_6G03470'), AREA_IN, true), null);
  });

  it('leaves out the tag of a selected, hovered or focused arrow whose body is under 8 px, as of any other (T207)', () => {
    // T178 kept it, squeezed to 8 px and centred on the body, over the arrows beside it.
    const tag = natural('AFUA_6G03470');
    for (const forced of [true, false]) {
      assert.strictEqual(placeLocusTag({ centre: 300, room: -2 }, tag, AREA_IN, forced), null, `a body of -2 px, forced ${forced}`);
      assert.strictEqual(placeLocusTag({ centre: 300, room: 0 }, tag, AREA_IN, forced), null);
      assert.strictEqual(placeLocusTag({ centre: 300, room: TAG_MIN_ROOM - 0.01 }, tag, AREA_IN, forced), null, 'just under the least room');
      assert.strictEqual(placeLocusTag({ centre: 6, room: -2 }, tag, AREA_IN, forced), null, 'at the very edge too');
    }
    assert.strictEqual(placeLocusTag({ centre: Number.NaN, room: 30 }, tag, AREA_IN, true), null, 'a body with no position has no tag');
    assert.strictEqual(placeLocusTag({ centre: 300, room: Number.NaN }, tag, AREA_IN, true), null, 'nor one with no width');
  });

  it('keeps the whole tag of a selected, hovered or focused arrow whose body has the least room when it fits, and none of an unselected one (T221)', () => {
    const tag = natural('AFUA_6G03470');
    assert.deepStrictEqual(placeLocusTag({ centre: 300, room: TAG_MIN_ROOM }, 6, AREA_IN, true), { centre: 300, width: 6, squeezed: false }, 'a tag that fits is not squeezed');
    assert.deepStrictEqual(placeLocusTag({ centre: 300, room: 11 }, 11, AREA_IN, true), { centre: 300, width: 11, squeezed: false });
    assert.strictEqual(placeLocusTag({ centre: 300, room: TAG_MIN_ROOM }, 6, AREA_IN, false), null, 'an unselected one needs 14 px');
    assert.ok(placeLocusTag({ centre: 300, room: TAG_MIN_SHOWN_ROOM }, 6, AREA_IN, false) !== null);
    assert.ok(tag > TAG_MIN_SQUEEZED_ROOM, 'a 12-character tag is wider than the squeezed floor');
  });

  it('draws no squeezed tag under 20 px, selected, hovered or focused or not (T221, board decision 84, option B)', () => {
    const tag = natural('AFUA_6G13920');
    for (const forced of [true, false]) {
      // 8 to 19.99 px for a tag that would be squeezed: the "condensed column of glyphs" of the card
      for (const room of [TAG_MIN_ROOM, 11, TAG_MIN_SHOWN_ROOM, 19, TAG_MIN_SQUEEZED_ROOM - 0.01]) {
        assert.strictEqual(placeLocusTag({ centre: 300, room }, tag, AREA_IN, forced), null, `room ${room}, forced ${forced}`);
      }
      assert.deepStrictEqual(placeLocusTag({ centre: 300, room: TAG_MIN_SQUEEZED_ROOM }, tag, AREA_IN, forced), { centre: 300, width: TAG_MIN_SQUEEZED_ROOM, squeezed: true }, `20 px, forced ${forced}`);
    }
    // a short tag that fits is still kept for a selected gene with 8 px, and is no squeeze
    assert.deepStrictEqual(placeLocusTag({ centre: 300, room: TAG_MIN_ROOM }, TAG_MIN_ROOM, AREA_IN, true), { centre: 300, width: TAG_MIN_ROOM, squeezed: false });
    // the part of a cut body in view decides, as before: 12 px of a long tag in view is a squeeze under 20
    assert.strictEqual(placeLocusTag({ centre: 4, room: 24 }, tag, AREA_IN, true), null, 'a body from -8 to 16 has 12 px in view (the area starts at 4): a long tag would be squeezed into them');
  });

  it('measures the room on the part of the body in the canvas: a selected arrow cut to under 8 px has no tag, one cut to 8 has it, inside the canvas', () => {
    const tag = natural('AFUA_6G03470');
    // A body from -4 to 12 (centre 4, room 16): the area starts at 4, so 8 px of it are in view. A long tag is not squeezed into 8 px (T221)...
    assert.strictEqual(placeLocusTag({ centre: 4, room: 16 }, tag, AREA_IN, true), null, 'a long tag has 8 px in view: not squeezed into them');
    // ...a short tag that fits the 8 px in view is kept, centred on them.
    assert.deepStrictEqual(placeLocusTag({ centre: 4, room: 16 }, 6, AREA_IN, true), { centre: 8, width: 6, squeezed: false });
    assert.strictEqual(placeLocusTag({ centre: 3.95, room: 16 }, 6, AREA_IN, true), null, '7.95 px in view');
    assert.strictEqual(placeLocusTag({ centre: -45, room: 100 }, 6, AREA_IN, true), null, 'the area catches 1 px of the body');
    const right = placeLocusTag({ centre: W - 4, room: 16 }, 6, AREA_IN, true);
    assert.deepStrictEqual(right, { centre: W - 8, width: 6, squeezed: false });
    assert.strictEqual(placeLocusTag({ centre: W - 3.95, room: 16 }, 6, AREA_IN, true), null);
  });

  it('squeezes a tag only when it is wider than the room, and draws one exactly as wide as the room as it is', () => {
    assert.deepStrictEqual(placeLocusTag({ centre: 400, room: 40 }, 40, AREA_IN, false), { centre: 400, width: 40, squeezed: false });
    assert.deepStrictEqual(placeLocusTag({ centre: 400, room: 40 }, 40.01, AREA_IN, false), { centre: 400, width: 40, squeezed: true });
    assert.deepStrictEqual(placeLocusTag({ centre: 400, room: 9 }, 9, AREA_IN, true), { centre: 400, width: 9, squeezed: false });
  });

  it('shows a tag only where the thresholds of the old rule said for an unselected gene (14 px of room, 20 when it must be squeezed)', () => {
    assert.deepStrictEqual([TAG_MIN_ROOM, TAG_MIN_SHOWN_ROOM, TAG_MIN_SQUEEZED_ROOM], [8, 14, 20]);
    assert.strictEqual(placeLocusTag({ centre: 400, room: 13.9 }, 10, AREA_IN, false), null);
    assert.ok(placeLocusTag({ centre: 400, room: 14 }, 10, AREA_IN, false) !== null, 'a short tag that fits 14 px');
    assert.strictEqual(placeLocusTag({ centre: 400, room: 19.9 }, 80, AREA_IN, false), null, 'would be squeezed into less than 20 px');
    assert.ok(placeLocusTag({ centre: 400, room: 20 }, 80, AREA_IN, false) !== null);
  });

  it('holds every rule on random arrows (brute-force oracle against the old code and an independent recomputation)', () => {
    const random = generator(20261015);
    let inView = 0;
    let cut = 0;
    let shown = 0;
    let left = 0;
    let droppedForced = 0;
    let droppedSqueezed = 0;
    for (let round = 0; round < 8000; round++) {
      // The arrow as the canvas draws it (utils/geneStrand geneArrowShape): a head at one end or none, laid out in at least 12 px.
      const arrowWidth = Math.round(1 + random() * (random() < 0.3 ? 60 : 800));
      const xLeft = Math.round(random() * 1800 - 500);
      const strand = [1, -1, 0][Math.floor(random() * 3)];
      const shape = geneArrowShape(xLeft, xLeft + arrowWidth, 0, 22, strand);
      const { centre, room } = tagBodyOf(shape, xLeft, xLeft + arrowWidth);
      const nat = (3 + Math.floor(random() * 14)) * TAG_CHAR;
      const forced = random() < 0.3;
      const result = placeLocusTag({ centre, room }, nat, AREA_IN, forced);
      const name = `round ${round}: arrow ${xLeft}+${arrowWidth} strand ${strand}, tag ${nat}, forced ${forced}`;
      const bodyLeft = centre - room / 2;
      const bodyRight = centre + room / 2;

      if (room >= TAG_MIN_ROOM && bodyLeft >= AREA_IN.minX && bodyRight <= AREA_IN.maxX) {
        // Wholly in view, with the least room: the old code's answer, exactly, but for a selected gene's tag squeezed under 20 px (T221).
        inView++;
        if (forced && nat > room && room < TAG_MIN_SQUEEZED_ROOM) {
          assert.strictEqual(result, null, `${name}: a selected gene's squeezed tag under 20 px is left out`);
          droppedSqueezed++;
        } else assert.deepStrictEqual(result, oldTag(centre, room, nat, forced, W), name);
      } else if (bodyLeft >= AREA_IN.minX && bodyRight <= AREA_IN.maxX) {
        // Wholly in view and too narrow: the old code kept the tag of a forced gene (squeezed to 8 px); there is none now.
        if (oldTag(centre, room, nat, forced, W) !== null) droppedForced++;
        assert.strictEqual(result, null, `${name}: a body of ${room} px has no tag`);
      } else cut++;

      // The part of the arrow's body in the area, and whether the tag has room there: recomputed here, not read back from the function.
      const from = Math.max(bodyLeft, AREA_IN.minX);
      const to = Math.min(bodyRight, AREA_IN.maxX);
      const visibleRoom = to - from;
      // T221: a tag that fits needs the least room (selected, hovered or focused) or 14 px; one that must be squeezed needs 20 px, whatever the gene
      const shouldShow = visibleRoom >= TAG_MIN_ROOM && (nat <= visibleRoom ? forced || visibleRoom >= TAG_MIN_SHOWN_ROOM : visibleRoom >= TAG_MIN_SQUEEZED_ROOM);
      assert.strictEqual(result !== null, shouldShow, `${name}: shown or not`);
      if (result === null) {
        left++;
        continue;
      }
      shown++;
      assert.strictEqual(result.squeezed, nat > visibleRoom, `${name}: squeezed`);
      assert.ok(Math.abs(result.width - (result.squeezed ? visibleRoom : nat)) < 1e-9, `${name}: width`);
      // Never outside the canvas, margin included, and inside the part of the arrow's body that is in the canvas (a forced tag too).
      assert.ok(result.centre - result.width / 2 >= AREA_IN.minX - 1e-9 && result.centre + result.width / 2 <= AREA_IN.maxX + 1e-9, `${name}: the tag leaves the canvas`);
      assert.ok(result.centre - result.width / 2 >= from - 1e-9 && result.centre + result.width / 2 <= to + 1e-9, `${name}: not inside its arrow`);
      if (bodyLeft < AREA_IN.minX || bodyRight > AREA_IN.maxX) assert.ok(Math.abs(result.centre - (from + to) / 2) < 1e-9, `${name}: centred on the part in view`);
    }
    assert.ok(inView > 1000 && cut > 1000 && shown > 2000 && left > 1000, `${inView} in view, ${cut} cut, ${shown} drawn, ${left} left out: every outcome must be exercised`);
    assert.ok(droppedForced > 50, `${droppedForced} forced tags of a narrow arrow in view: the case T207 changes must be exercised`);
    assert.ok(droppedSqueezed > 50, `${droppedSqueezed} selected squeezed tags under 20 px: the case T221 changes must be exercised`);
  });

  it('never draws a tag over a neighbouring arrow, selected, hovered or not (brute force over arrow widths, tag lengths and neighbour gaps), as the T178 rule did', () => {
    const random = generator(20261207);
    const gaps = [0, 0, 0.2, 1, 2.5, 5, 12];
    const over = (ink, others) => others.some((o) => ink.x1 < o.max - 1e-9 && ink.x2 > o.min + 1e-9);
    let drawn = 0;
    let forcedDrawn = 0;
    let forcedLeftOut = 0;
    let forcedSqueezedLeftOut = 0;
    let oldOver = 0;
    let oldOverUnforced = 0;
    for (let round = 0; round < 30000; round++) {
      // Three consecutive genes that do not overlap (the gap is 0 or more); the middle one is the one whose tag is placed. The row starts
      // anywhere, so each end of it is sometimes cut by the canvas.
      const widths = [0, 1, 2].map(() => (random() < 0.5 ? 0.5 + random() * 24 : 0.5 + random() * 300));
      const strands = [0, 1, 2].map(() => [1, -1, 0][Math.floor(random() * 3)]);
      let x = Math.round(random() * 1400 - 250);
      const starts = [];
      const arrows = widths.map((w, k) => {
        starts.push(x);
        const shape = geneArrowShape(x, x + w, 0, 22, strands[k]);
        x += w + gaps[Math.floor(random() * gaps.length)];
        return shape;
      });
      // What a gene occupies on the track: its own two ends (the outline of a gene under 4.2 px has a head that reaches past them: the
      // arrow's own defect, not the tag's).
      const span = (k) => ({ min: starts[k], max: starts[k] + widths[k] });
      const neighbours = [span(0), span(2)];
      const own = span(1);
      const { centre, room } = tagBodyOf(arrows[1], starts[1], starts[1] + widths[1]);
      const nat = (3 + Math.floor(random() * 14)) * TAG_CHAR;
      const forced = random() < 0.5;
      const name = `round ${round}: widths ${widths.map((w) => w.toFixed(1))}, strands ${strands}, tag ${nat}, forced ${forced}`;

      const tag = placeLocusTag({ centre, room }, nat, AREA_IN, forced);
      if (tag) {
        drawn++;
        if (forced) forcedDrawn++;
        const ink = { x1: tag.centre - tag.width / 2, x2: tag.centre + tag.width / 2 };
        assert.ok(ink.x1 >= own.min - 1e-9 && ink.x2 <= own.max + 1e-9, `${name}: the tag leaves its own arrow (${ink.x1}..${ink.x2} of ${own.min}..${own.max})`);
        assert.ok(!over(ink, neighbours), `${name}: the tag is over a neighbouring arrow`);
      } else if (forced && room < TAG_MIN_ROOM) forcedLeftOut++;
      else if (forced && nat > room && room >= TAG_MIN_ROOM && room < TAG_MIN_SQUEEZED_ROOM && starts[1] >= AREA_IN.minX && starts[1] + widths[1] <= AREA_IN.maxX) forcedSqueezedLeftOut++;

      // The rule of T178 for the same arrow: a forced tag of a narrow arrow, squeezed to 8 px, centred on the body.
      const old = oldTag(centre, room, nat, forced, W);
      if (old && over({ x1: old.centre - old.width / 2, x2: old.centre + old.width / 2 }, neighbours)) {
        oldOver++;
        if (!forced) oldOverUnforced++;
      }
    }
    assert.ok(drawn > 5000 && forcedDrawn > 2000, `${drawn} drawn, ${forcedDrawn} of them selected or hovered: both must be exercised`);
    assert.ok(forcedLeftOut > 1000, `${forcedLeftOut} selected or hovered narrow arrows left without a tag`);
    assert.ok(forcedSqueezedLeftOut > 100, `${forcedSqueezedLeftOut} selected or hovered arrows whose tag would be squeezed under 20 px left without one (T221)`);
    assert.ok(oldOver > 500, `the oracle must catch the old rule: ${oldOver} of its tags were over a neighbour`);
    assert.strictEqual(oldOverUnforced, 0, 'the old rule was only wrong for a forced gene: an unselected tag never left its arrow');
  });
});


// ---------------------------------------------------------------------------------------------------------------------
// T184: the labels under close captain markers
// ---------------------------------------------------------------------------------------------------------------------
const CAPTAIN_LAYOUT = { canvasWidth: W, margin: 4, edgeKeep: 60 };
// A captain marker as drawn (x1..x2 in canvas px, from the clamp the canvas applies) and a label `chars` characters wide.
const cap = (x1, x2, chars) => ({ x1, x2, width: chars * CHAR });
// The position the label under a captain marker always had (T178): centred, kept 60 px from the edges, moved inwards.
const oldCaptainLabel = (mark) =>
  keepTextInCanvas(Math.min(Math.max((mark.x1 + mark.x2) / 2, 60), W - 60), mark.width, W, 4);

// The rules the card asks for, read from the output alone: a label is inside the canvas minus its margins, as wide as its text,
// at least the clearance from every other label; and it names its marker from under it (centred, or held to one end of the
// part of the marker that is in the canvas).
function assertCaptainLabels(marks, boxes, layout = CAPTAIN_LAYOUT, clearance = LABEL_CLEARANCE) {
  assert.strictEqual(boxes.length, marks.length);
  boxes.forEach((box, i) => {
    if (box === null) return;
    assert.ok(Math.abs(box.x2 - box.x1 - marks[i].width) < 1e-9, `label ${i} keeps the width of its text`);
    assert.ok(Math.abs(box.centre - (box.x1 + box.x2) / 2) < 1e-9, `label ${i}: centre is the middle of the box`);
    assert.ok(box.x1 >= layout.margin - 1e-9 && box.x2 <= layout.canvasWidth - layout.margin + 1e-9, `label ${i} leaves the canvas`);
    if (box.place === 'centre') {
      assert.deepStrictEqual({ x1: box.x1, x2: box.x2, centre: box.centre }, oldCaptainLabel(marks[i]), `label ${i} is where it always was`);
    } else {
      const visible = visibleSpan(marks[i], { minX: 0, maxX: layout.canvasWidth });
      assert.ok(visible, `label ${i} is held to the end of a marker that is in the canvas`);
      if (box.place === 'start') assert.strictEqual(box.x1, visible.x1, `label ${i} starts where its marker's visible part starts`);
      else assert.strictEqual(box.x2, visible.x2, `label ${i} ends where its marker's visible part ends`);
    }
    boxes.forEach((other, k) => {
      if (k <= i || other === null) return;
      assert.ok(box.x2 + clearance <= other.x1 + 1e-9 || other.x2 + clearance <= box.x1 + 1e-9, `labels ${i} and ${k} are closer than ${clearance} px`);
    });
  });
}

describe('the labels under the captain markers of Track 2 (T184)', () => {
  it('gives a lone marker the label it always had, centred under it', () => {
    const marks = [cap(300, 340, 25)];
    const boxes = placeCaptainLabels(marks, CAPTAIN_LAYOUT);
    assert.deepStrictEqual(boxes, [{ x1: 220, x2: 420, centre: 320, place: 'centre' }]);
    assertCaptainLabels(marks, boxes);
  });

  it('keeps a lone marker\'s label where T178 put it, at the edges too: kept 60 px in, moved inwards, left out only when wider than the canvas', () => {
    for (const mark of [cap(-20, 40, 12), cap(-20, 5, 60), cap(940, 1000, 12), cap(950, 1000, 61), cap(10, 20, 3), cap(-20, 0, 40)]) {
      const boxes = placeCaptainLabels([mark], CAPTAIN_LAYOUT);
      const old = oldCaptainLabel(mark);
      assert.deepStrictEqual(boxes[0] === null ? null : { x1: boxes[0].x1, x2: boxes[0].x2, centre: boxes[0].centre }, old, JSON.stringify(mark));
    }
    assert.deepStrictEqual(placeCaptainLabels([cap(400, 500, 122)], CAPTAIN_LAYOUT), [null], '976 px is wider than the 972 the canvas holds with its margins');
    assert.ok(placeCaptainLabels([cap(400, 500, 121)], CAPTAIN_LAYOUT)[0] !== null);
  });

  it('holds two close markers\' labels to the two outer ends instead of drawing one through the other', () => {
    // Centred, two 200-px labels under markers 40 px apart sat 40 px apart: 160 px over each other.
    const marks = [cap(400, 410, 25), cap(440, 450, 25)];
    const boxes = placeCaptainLabels(marks, CAPTAIN_LAYOUT);
    assert.deepStrictEqual(
      boxes.map((b) => [b.place, b.x1, b.x2]),
      [
        ['end', 210, 410],
        ['start', 440, 640],
      ]
    );
    assertCaptainLabels(marks, boxes);
  });

  it('labels the outer two of three close markers and leaves the middle one to its tooltip', () => {
    const marks = [cap(400, 410, 25), cap(420, 430, 25), cap(440, 450, 25)];
    const boxes = placeCaptainLabels(marks, CAPTAIN_LAYOUT);
    assert.deepStrictEqual(boxes.map((b) => b?.place ?? null), ['end', null, 'start']);
    assertCaptainLabels(marks, boxes);
  });

  it('leaves every label where it was when the markers are far enough apart', () => {
    const marks = [cap(100, 140, 20), cap(400, 480, 30), cap(800, 830, 20)];
    const boxes = placeCaptainLabels(marks, CAPTAIN_LAYOUT);
    assert.deepStrictEqual(boxes.map((b) => b.place), ['centre', 'centre', 'centre']);
    boxes.forEach((box, i) => assert.deepStrictEqual({ x1: box.x1, x2: box.x2, centre: box.centre }, oldCaptainLabel(marks[i])));
  });

  it('labels as many markers as it can and no more than the canvas has room for, in the order of the markers', () => {
    // Ten 200-px labels cannot share 972 px with their clearance.
    const marks = Array.from({ length: 10 }, (_, i) => cap(200 + i * 20, 210 + i * 20, 25));
    const boxes = placeCaptainLabels(marks, CAPTAIN_LAYOUT);
    assertCaptainLabels(marks, boxes);
    const drawn = boxes.filter((b) => b !== null);
    assert.ok(drawn.length >= 2 && drawn.length < 10, `${drawn.length} labels`);
    assert.deepStrictEqual(drawn, [...drawn].sort((a, b) => a.x1 - b.x1), 'the labels read left to right as the markers do');
  });

  it('returns the labels in the order of the markers it was given, whatever their order along the track', () => {
    const marks = [cap(440, 450, 25), cap(400, 410, 25)];
    const boxes = placeCaptainLabels(marks, CAPTAIN_LAYOUT);
    assert.deepStrictEqual(boxes.map((b) => b.place), ['start', 'end']);
    assertCaptainLabels(marks, boxes);
  });

  it('draws no label for a marker that is wholly outside the canvas where the centred one is the only choice, and never ties it to a marker it does not touch', () => {
    const boxes = placeCaptainLabels([cap(-20, 0, 12), cap(500, 560, 12)], CAPTAIN_LAYOUT);
    assert.deepStrictEqual(boxes.map((b) => b.place), ['centre', 'centre']);
  });

  it('does not change its input, gives the same answer twice, and answers for no marker', () => {
    const marks = [cap(400, 410, 25), cap(420, 430, 25), cap(440, 450, 25)];
    const copy = JSON.parse(JSON.stringify(marks));
    assert.deepStrictEqual(placeCaptainLabels(marks, CAPTAIN_LAYOUT), placeCaptainLabels(marks, CAPTAIN_LAYOUT));
    assert.deepStrictEqual(marks, copy);
    assert.deepStrictEqual(placeCaptainLabels([], CAPTAIN_LAYOUT), []);
  });

  it('never overlaps, stays inside the canvas and labels the most markers that keep their order, on random tracks (brute-force oracle)', () => {
    const random = generator(20261102);
    // The oracle tries every assignment of {none, centred, start, end} to the markers, keeps those whose labels do not come closer than
    // the clearance and follow the markers' order, and takes the best by (labels, centred labels): the rule the function states.
    const candidatesOf = (mark) => {
      const options = [null];
      const centred = oldCaptainLabel(mark);
      if (centred) options.push({ ...centred, place: 'centre' });
      const visible = visibleSpan(mark, { minX: 0, maxX: W });
      if (visible) {
        const start = visible.x1;
        const end = visible.x2 - mark.width;
        if (mark.width <= W - 8 && start >= 4 && start + mark.width <= W - 4) options.push({ x1: start, x2: start + mark.width, place: 'start' });
        if (mark.width <= W - 8 && end >= 4 && end + mark.width <= W - 4) options.push({ x1: end, x2: end + mark.width, place: 'end' });
      }
      return options;
    };
    const oracle = (marks) => {
      const order = marks.map((_, i) => i).sort((a, b) => marks[a].x1 - marks[b].x1 || marks[a].x2 - marks[b].x2 || a - b);
      const options = marks.map(candidatesOf);
      let best = { count: -1, centred: -1 };
      const walk = (k, last, count, centred) => {
        if (k === order.length) {
          if (count > best.count || (count === best.count && centred > best.centred)) best = { count, centred };
          return;
        }
        for (const box of options[order[k]]) {
          if (box === null) walk(k + 1, last, count, centred);
          else if (last === null || box.x1 >= last + LABEL_CLEARANCE - 1e-9) walk(k + 1, box.x2, count + 1, centred + (box.place === 'centre' ? 1 : 0));
        }
      };
      walk(0, null, 0, 0);
      return best;
    };

    let withLabels = 0;
    let withBare = 0;
    let moved = 0;
    for (let round = 0; round < 500; round++) {
      const n = 1 + Math.floor(random() * 6);
      const marks = [];
      for (let k = 0; k < n; k++) {
        const x1 = Math.round(random() * 1040 - 40);
        const width = Math.round(10 + random() * (random() < 0.3 ? 220 : 30));
        const chars = 8 + Math.floor(random() * 28);
        marks.push({ x1: Math.max(-20, x1), x2: Math.min(W + 20, x1 + width) > Math.max(-20, x1) + 9 ? Math.min(W + 20, x1 + width) : Math.max(-20, x1) + 10, width: chars * CHAR });
      }
      const boxes = placeCaptainLabels(marks, CAPTAIN_LAYOUT);
      assertCaptainLabels(marks, boxes);
      const want = oracle(marks);
      const drawn = boxes.filter((b) => b !== null);
      assert.strictEqual(drawn.length, want.count, `round ${round}: as many labels as the best layout gives (${JSON.stringify(marks)})`);
      assert.strictEqual(drawn.filter((b) => b.place === 'centre').length, want.centred, `round ${round}: the most centred labels among those`);
      const order = marks.map((_, i) => i).sort((a, b) => marks[a].x1 - marks[b].x1 || marks[a].x2 - marks[b].x2 || a - b);
      const inOrder = order.map((i) => boxes[i]).filter((b) => b !== null);
      assert.deepStrictEqual(inOrder, [...inOrder].sort((a, b) => a.x1 - b.x1), `round ${round}: labels keep the order of their markers`);
      if (drawn.length > 0) withLabels++;
      if (drawn.length < n) withBare++;
      if (drawn.some((b) => b.place !== 'centre')) moved++;
    }
    assert.ok(withLabels > 400 && withBare > 100 && moved > 100, `${withLabels} rows labelled, ${withBare} with a bare marker, ${moved} with a held label: every outcome must be exercised`);
  });
});

// ---------------------------------------------------------------------------------------------------------------------
// T184: the view a keyboard-focused gene is brought into
// ---------------------------------------------------------------------------------------------------------------------
describe('bringing a keyboard-focused gene into the view (T184)', () => {
  // Measured on the demo sample (NC_007199.1, BGC_003 zoomed in 3 times, 1280 px): the view was 733,698..767,123 bp (33,425 bp over
  // the canvas's 980 px, 34.1 bp a px), Tab landed on AFUA_6G03375 at x = -411 and End on mcsA at x = 1456..1500.
  const VIEW = { start: 733698, end: 767123 };
  const MARGIN = 24 * (33425 / 980);
  const REACH = 10 * (33425 / 980);

  it('leaves the view alone when the gene is wholly in view', () => {
    assert.strictEqual(revealGene(VIEW, { start: 740000, end: 741000 }, MARGIN, REACH), null);
    assert.strictEqual(revealGene(VIEW, { start: 733698 + 400, end: 767123 - 400 }, MARGIN, REACH), null, 'just inside the reach at both ends');
    assert.strictEqual(revealGene({ start: 100, end: 200 }, { start: 100, end: 200 }, 0), null, 'a gene as long as the view, no margin, no reach');
  });

  it('pans right to the first gene, so it lies one margin inside the left end, and keeps the zoom', () => {
    const view = revealGene(VIEW, { start: 719686, end: 720070 }, MARGIN, REACH);
    assert.deepStrictEqual(view, { start: 718867, end: 718867 + 33425 });
    assert.ok(719686 - view.start >= MARGIN && 719686 - view.start < MARGIN + 1);
  });

  it('pans left to the last gene (mcsA), so it lies one margin inside the right end', () => {
    const view = revealGene(VIEW, { start: 783347, end: 784866 }, MARGIN, REACH);
    assert.deepStrictEqual(view, { start: 752260, end: 785685 });
    assert.ok(view.end - 784866 >= MARGIN && view.end - 784866 < MARGIN + 1);
  });

  it('treats a gene within the reach of an end as at it: its focus ring would be cut by the canvas there', () => {
    // 5 px inside the right end: wholly in view, but the ring (half outside the arrow) is cut by the canvas's edge.
    const gene = { start: 766000, end: 767123 - 5 * (33425 / 980) };
    const view = revealGene(VIEW, gene, MARGIN, REACH);
    assert.ok(view && view.start > VIEW.start, 'pans right');
    assert.ok(view.end - gene.end >= MARGIN);
    // 15 px inside is in view: the ring is whole.
    assert.strictEqual(revealGene(VIEW, { start: 766000, end: 767123 - 15 * (33425 / 980) }, MARGIN, REACH), null);
  });

  it('centres a gene too long for the view and leaves a view already centred on it', () => {
    const long = { start: 700000, end: 800000 };
    const view = revealGene(VIEW, long, MARGIN, REACH);
    assert.deepStrictEqual(view, { start: 733288, end: 733288 + 33425 }, '750,000 - 16,712.5, rounded');
    assert.strictEqual(revealGene(view, long, MARGIN, REACH), null, 'calling again changes nothing');
    // A gene that covers the view is no closer to fitting: centred too.
    assert.ok(revealGene(VIEW, { start: 733000, end: 768000 }, MARGIN, REACH) !== null);
  });

  it('never starts the view before 0, and does not move a view that is already at 0', () => {
    assert.deepStrictEqual(revealGene({ start: 5000, end: 9000 }, { start: 100, end: 300 }, 200, 50), { start: 0, end: 4000 });
    assert.strictEqual(revealGene({ start: 0, end: 4000 }, { start: 10, end: 300 }, 200, 50), null, 'the gene is in view; the view cannot go further');
    assert.strictEqual(revealGene({ start: 0, end: 4000 }, { start: 1, end: 3999 }, 200, 50), null, 'nothing to gain at 0');
  });

  it('is not defeated by a reversed gene, a degenerate view or a non-finite number', () => {
    assert.deepStrictEqual(revealGene(VIEW, { start: 784866, end: 783347 }, MARGIN, REACH), revealGene(VIEW, { start: 783347, end: 784866 }, MARGIN, REACH));
    assert.strictEqual(revealGene({ start: 10, end: 10 }, { start: 1, end: 2 }, 1), null);
    assert.strictEqual(revealGene({ start: 10, end: 5 }, { start: 1, end: 2 }, 1), null);
    assert.strictEqual(revealGene(VIEW, { start: NaN, end: 5 }, 1), null);
    assert.strictEqual(revealGene({ start: 0, end: Infinity }, { start: 1, end: 2 }, 1), null);
  });

  it('keeps the margin on the side it moves towards when the margin is a fraction of a bp, as the canvas gives it (24 px of a 34.1 bp/px view)', () => {
    const random = generator(20261104);
    let towards = 0;
    for (let round = 0; round < 4000; round++) {
      const span = 60 + Math.floor(random() * 300);
      const start = 200 + Math.floor(random() * 300);
      const view = { start, end: start + span };
      const geneStart = Math.floor(random() * 1000);
      const geneEnd = geneStart + Math.floor(random() * span);
      const reach = random() * 8;
      const margin = reach + random() * 25;
      const name = `round ${round}: view ${start}+${span}, gene ${geneStart}..${geneEnd}, margin ${margin}, reach ${reach}`;
      const result = revealGene(view, { start: geneStart, end: geneEnd }, margin, reach);
      if (geneStart >= view.start + reach && geneEnd <= view.end - reach) {
        assert.strictEqual(result, null, name);
        continue;
      }
      if (result === null) continue;
      assert.strictEqual(result.end - result.start, span, `${name}: the zoom is kept`);
      assert.ok(Number.isInteger(result.start), `${name}: whole bp`);
      if (geneEnd - geneStart + 2 * margin <= span && result.start > 0) {
        towards++;
        const left = geneStart - result.start;
        const right = result.end - geneEnd;
        assert.ok(geneStart < view.start + reach ? left >= margin - 1e-9 : right >= margin - 1e-9, `${name}: the margin holds on the side the view moved towards`);
        assert.ok(left > margin - 1 - 1e-9 && right > margin - 1 - 1e-9, `${name}: the other side is short by under 1 bp at most (${left}, ${right})`);
      }
    }
    assert.ok(towards > 1000, `${towards} pans with a fractional margin`);
  });

  it('holds every rule on random views and genes (brute-force oracle over the whole-bp views)', () => {
    const random = generator(20261103);
    let still = 0;
    let panned = 0;
    let centred = 0;
    let clamped = 0;
    for (let round = 0; round < 4000; round++) {
      const span = 50 + Math.floor(random() * 400);
      const start = Math.floor(random() * 300);
      const view = { start, end: start + span };
      const geneStart = Math.floor(random() * 700);
      const geneEnd = geneStart + Math.floor(random() * (random() < 0.2 ? span * 1.5 : span * 0.5));
      const reach = Math.floor(random() * 15);
      const margin = reach + Math.floor(random() * 30);
      const name = `round ${round}: view ${start}+${span}, gene ${geneStart}..${geneEnd}, margin ${margin}, reach ${reach}`;
      const result = revealGene(view, { start: geneStart, end: geneEnd }, margin, reach);

      const inView = geneStart >= view.start + reach && geneEnd <= view.end - reach;
      if (inView) {
        still++;
        assert.strictEqual(result, null, `${name}: a gene in view does not move the view`);
        continue;
      }
      // Every whole-bp view start >= 0 that holds the gene with its margins, and the one nearest to the current start.
      const fits = [];
      for (let s = 0; s <= 1200; s++) if (geneStart >= s + margin && geneEnd <= s + span - margin) fits.push(s);
      const slack = span - (geneEnd - geneStart) - 2 * margin;
      let want;
      if (slack < 0) {
        want = Math.max(0, Math.round((geneStart + geneEnd) / 2 - span / 2));
        centred++;
      } else if (fits.length > 0) {
        want = fits.reduce((best, s) => (Math.abs(s - view.start) < Math.abs(best - view.start) ? s : best));
      } else {
        want = 0; // the margin cannot hold before the start of the contig: the gene is at the start of it
        clamped++;
      }
      if (want === view.start) {
        assert.strictEqual(result, null, `${name}: no move possible`);
        continue;
      }
      assert.ok(result, `${name}: the view moves to ${want}`);
      panned++;
      assert.strictEqual(result.end - result.start, span, `${name}: the zoom is kept`);
      assert.strictEqual(result.start, want, `${name}: the least pan that holds the margins`);
      assert.ok(result.start >= 0, `${name}: never before 0`);
      if (slack >= 0 && fits.length > 0) {
        assert.ok(geneStart >= result.start + margin && geneEnd <= result.end - margin, `${name}: the gene is a margin inside both ends`);
      } else if (slack >= 0) {
        assert.ok(geneStart >= result.start && geneEnd <= result.end, `${name}: the gene is at least inside the view`);
      }
      // Asking again about the same gene changes nothing.
      assert.strictEqual(revealGene(result, { start: geneStart, end: geneEnd }, margin, reach), null, `${name}: idempotent`);
    }
    assert.ok(still > 300 && panned > 1500 && centred > 100 && clamped > 20, `${still} in view, ${panned} panned, ${centred} centred, ${clamped} clamped at 0: every outcome must be exercised`);
  });
});

// ---------------------------------------------------------------------------------------------------------------------
// T185: the zoom keys while a gene holds the keyboard focus
// ---------------------------------------------------------------------------------------------------------------------
describe('zooming with a gene focused keeps it in the view (T185)', () => {
  // `+` / `=` zoom in (factor 0.75) and `-` / `_` out (1.33) about the midpoint of the view, in the track's own limits: never under 1,500 bp,
  // never over four times the cluster. Measured on the demo sample (NC_007199.1, BGC_001, default view, 1280 px) the focus was put on a gene at the
  // right of the view and `+` carried its arrow past the canvas's edge (14 of 27 BGC / gene states after one press, 16 of 27 after three).
  const LIMITS = { minSpan: 1500, maxSpan: 4 * 33425 };
  const ROOM = { marginPx: 24, reachPx: 10 };
  // what `handleZoom` computed before T185, written out here from that code (the span is `viewSpan * factor` with `viewSpan` at least 1)
  const before = (view, factor, limits) => {
    const viewSpan = Math.max(1, view.end - view.start);
    const mid = (view.start + view.end) / 2;
    const newSpan = Math.max(limits.minSpan, Math.min(limits.maxSpan, viewSpan * factor));
    const newStart = Math.max(0, Math.round(mid - newSpan / 2));
    return { start: newStart, end: Math.round(newStart + newSpan) };
  };

  it('has the same zoom as before when no gene is focused (zoomView), on views, factors and limits at and past their ends', () => {
    const random = generator(20261105);
    let clampedLow = 0;
    let clampedHigh = 0;
    let atZero = 0;
    for (let round = 0; round < 6000; round++) {
      const span = random() < 0.1 ? 1 + Math.floor(random() * 3000) : 1000 + Math.floor(random() * 200000);
      const start = random() < 0.2 ? Math.floor(random() * 500) : Math.floor(random() * 5000000);
      const view = { start, end: start + span };
      const factor = [0.75, 1.33, 0.75, 1.33, 0.5, 2][Math.floor(random() * 6)];
      const limits = random() < 0.3 ? { minSpan: 1500, maxSpan: 4 * (1 + Math.floor(random() * 6000)) } : LIMITS;
      const got = zoomView(view, factor, limits);
      assert.deepStrictEqual(got, before(view, factor, limits), `round ${round}: view ${start}+${span}, factor ${factor}, limits ${JSON.stringify(limits)}`);
      assert.ok(got.start >= 0 && Number.isInteger(got.start) && Number.isInteger(got.end), 'whole bp, never before 0');
      if (span * factor < limits.minSpan) clampedLow++;
      if (span * factor > limits.maxSpan) clampedHigh++;
      if (got.start === 0) atZero++;
    }
    assert.ok(clampedLow > 300 && clampedHigh > 300 && atZero > 300, `${clampedLow} held by the lower limit, ${clampedHigh} by the upper, ${atZero} at 0: every case must be exercised`);
    // the two keys' own numbers, from the demo view of the card
    assert.deepStrictEqual(zoomView({ start: 733698, end: 767123 }, 0.75, LIMITS), { start: 737876, end: 762945 }, '25,068.75 bp about 750,410.5, rounded');
    assert.deepStrictEqual(zoomView({ start: 733698, end: 767123 }, 1.33, LIMITS), { start: 728183, end: 772638 }, '44,455.25 bp about 750,410.5, rounded');
  });

  it('carries a gene off the midpoint out of the view when only the zoom moves, and keeps it in with zoomKeepingGene', () => {
    // BGC view of the card's kind: 33,425 bp over 980 canvas px; a gene 3,000 bp long at the right of it, 7.4 % (2,500 bp) from its end.
    const view = { start: 733698, end: 767123 };
    const gene = { start: 761000, end: 764000 };
    const zoomed = zoomView(view, 0.75, LIMITS);
    assert.ok(gene.end > zoomed.end - ROOM.reachPx * (zoomed.end - zoomed.start) / W, 'the plain zoom leaves the gene beyond the reach of the end');
    const kept = zoomKeepingGene(view, 0.75, LIMITS, gene, W, ROOM);
    assert.strictEqual(kept.end - kept.start, zoomed.end - zoomed.start, 'the span is the one the zoom asks for');
    const margin = ROOM.marginPx * ((kept.end - kept.start) / W);
    assert.ok(gene.start >= kept.start + margin && gene.end <= kept.end - margin + 1, 'the gene lies a margin inside the view');
    assert.ok(kept.start > zoomed.start && kept.start - zoomed.start < 3000, 'panned right by the least that holds it');
    // the same gene, zoomed out: it was in view and stays where the plain zoom leaves it
    assert.deepStrictEqual(zoomKeepingGene(view, 1.33, LIMITS, gene, W, ROOM), zoomView(view, 1.33, LIMITS));
  });

  it('leaves the zoom as it is when the gene stays in view, and keeps the zoom\'s span when it pans (brute-force oracle)', () => {
    const random = generator(20261106);
    let unchanged = 0;
    let panned = 0;
    let centred = 0;
    let atStart = 0;
    for (let round = 0; round < 6000; round++) {
      const span = 4000 + Math.floor(random() * 60000);
      const start = random() < 0.15 ? Math.floor(random() * 3000) : Math.floor(random() * 800000);
      const view = { start, end: start + span };
      const factor = random() < 0.5 ? 0.75 : 1.33;
      const limits = random() < 0.25 ? { minSpan: 1500, maxSpan: 4 * Math.floor(span * (0.4 + random() * 1.2)) } : LIMITS;
      const length = random() < 0.1 ? Math.floor(span * (0.8 + random())) : Math.floor(random() * span * 0.3);
      // a gene in or near the view, so that both outcomes occur
      const geneStart = Math.max(0, start - Math.floor(span * 0.2) + Math.floor(random() * span * 1.3));
      const gene = { start: geneStart, end: geneStart + length };
      const room = { marginPx: 10 + Math.floor(random() * 40), reachPx: Math.floor(random() * 10) };
      room.marginPx = Math.max(room.marginPx, room.reachPx);
      const name = `round ${round}: view ${start}+${span}, factor ${factor}, limits ${JSON.stringify(limits)}, gene ${gene.start}..${gene.end}, room ${JSON.stringify(room)}`;

      const zoomed = before(view, factor, limits);
      const result = zoomKeepingGene(view, factor, limits, gene, W, room);
      const zoomedSpan = zoomed.end - zoomed.start;
      assert.strictEqual(result.end - result.start, zoomedSpan, `${name}: the span is the one the zoom asks for`);
      assert.ok(result.start >= 0 && Number.isInteger(result.start), `${name}: whole bp, never before 0`);

      const bpPerPx = zoomedSpan / W;
      const margin = room.marginPx * bpPerPx;
      const reach = room.reachPx * bpPerPx;
      if (gene.start >= zoomed.start + reach && gene.end <= zoomed.end - reach) {
        assert.deepStrictEqual(result, zoomed, `${name}: a gene that stays in view leaves the zoom as it was`);
        unchanged++;
        continue;
      }
      if (length + 2 * margin > zoomedSpan) {
        centred++;
        // a gene too long for the view with its margins is centred (the nearest whole bp), or held at 0
        assert.strictEqual(result.start, Math.max(0, Math.round((gene.start + gene.end) / 2 - zoomedSpan / 2)), `${name}: centred`);
        continue;
      }
      // the whole-bp view starts that hold the gene a margin inside both ends, and the one nearest to the zoomed view's start
      const fits = [];
      for (let s = Math.max(0, Math.floor(gene.end + margin - zoomedSpan) - 2); s <= Math.ceil(gene.start - margin) + 2; s++) {
        if (s >= 0 && gene.start >= s + margin && gene.end <= s + zoomedSpan - margin) fits.push(s);
      }
      if (fits.length === 0) {
        atStart++; // the margin cannot hold before the start of the contig
        assert.strictEqual(result.start, 0, `${name}: held at the start of the contig`);
        continue;
      }
      const want = fits.reduce((best, s) => (Math.abs(s - zoomed.start) < Math.abs(best - zoomed.start) ? s : best));
      assert.strictEqual(result.start, want, `${name}: the least pan that puts the gene a margin inside the view`);
      assert.ok(gene.start >= result.start + margin && gene.end <= result.end - margin, `${name}: the focused gene is a margin inside both ends`);
      panned++;
      // asking again about the same gene, now in view, changes nothing
      assert.strictEqual(revealGeneInCanvas(result, gene, W, room), null, `${name}: idempotent`);
    }
    assert.ok(unchanged > 1000 && panned > 1500 && centred > 100 && atStart > 20, `${unchanged} unchanged, ${panned} panned, ${centred} centred, ${atStart} held at 0: every outcome must be exercised`);
  });

  it('never loses the focused gene over a run of presses of either key, and the span follows the zoom with no gene', () => {
    // the demo's BGC_001-like view; first, middle and last gene of a 13-gene cluster, three presses of `+` then six of `-` then six of `+`
    const clusterSpan = 33425 / 1.1;
    const limits = { minSpan: 1500, maxSpan: clusterSpan * 4 };
    const start0 = 733698;
    const view0 = { start: start0, end: start0 + 33425 };
    const genes = [{ start: 735000, end: 736900 }, { start: 748000, end: 750700 }, { start: 764800, end: 766600 }];
    const keys = [0.75, 0.75, 0.75, 1.33, 1.33, 1.33, 1.33, 1.33, 1.33, 0.75, 0.75, 0.75, 0.75, 0.75, 0.75];
    for (const gene of genes) {
      let view = view0;
      let free = view0;
      keys.forEach((factor, i) => {
        view = zoomKeepingGene(view, factor, limits, gene, W, ROOM);
        free = zoomView(free, factor, limits);
        const margin = ROOM.marginPx * ((view.end - view.start) / W);
        const wholly = gene.start >= view.start + ROOM.reachPx * ((view.end - view.start) / W) && gene.end <= view.end - ROOM.reachPx * ((view.end - view.start) / W);
        assert.ok(wholly || gene.end - gene.start + 2 * margin > view.end - view.start, `gene ${gene.start}: in view after press ${i + 1} (${factor})`);
      });
      assert.ok(view.end - view.start >= limits.minSpan - 1 && view.end - view.start <= limits.maxSpan + 1);
      assert.strictEqual(free.end - free.start, view.end - view.start, `the span after the run is the one the zoom with no gene reaches (gene ${gene.start})`);
    }
  });

  it('converts the room from canvas px to bp at the scale of the view it is given (revealGeneInCanvas)', () => {
    const view = { start: 733698, end: 767123 };
    const gene = { start: 719686, end: 720070 };
    const direct = revealGene(view, gene, 24 * (33425 / 980), 10 * (33425 / 980));
    assert.deepStrictEqual(revealGeneInCanvas(view, gene, 980, { marginPx: 24, reachPx: 10 }), direct);
    assert.deepStrictEqual(direct, { start: 718867, end: 718867 + 33425 }, 'T184\'s own measured case, unchanged');
    // the same room on a view a quarter as wide is a quarter of the bp
    const narrow = { start: 733698, end: 733698 + 8356 };
    assert.deepStrictEqual(revealGeneInCanvas(narrow, { start: 733698 + 100, end: 733698 + 500 }, 980, { marginPx: 24, reachPx: 10 }), revealGene(narrow, { start: 733698 + 100, end: 733698 + 500 }, 24 * (8356 / 980), 10 * (8356 / 980)));
    assert.strictEqual(revealGeneInCanvas({ start: 10, end: 10 }, gene, 980, { marginPx: 24, reachPx: 10 }), null, 'a degenerate view is left alone');
  });
});


// ---------------------------------------------------------------------------------------------------------------------
// T197: the canvas as wide as its card, the lines of a text that does not fit, the rows, the caption, the counts
// ---------------------------------------------------------------------------------------------------------------------
describe('the width the canvas is drawn at (T197)', () => {
  it('is 980 units for a box that is wider or not measured yet, as it always was', () => {
    assert.strictEqual(CANVAS_MAX_WIDTH, 980);
    for (const box of [1166, 1280.7, 980, 980.4, 981, 5000]) assert.strictEqual(canvasWidthFor(box), 980, String(box));
    for (const unmeasured of [null, undefined, 0, -3, Number.NaN, Number.POSITIVE_INFINITY]) assert.strictEqual(canvasWidthFor(unmeasured), 980, String(unmeasured));
  });

  it('is the box\'s width rounded down below 980, so the drawing fills the box and its height decides the scale: exactly 1', () => {
    assert.strictEqual(canvasWidthFor(910), 910);
    assert.strictEqual(canvasWidthFor(313.6), 313);
    assert.strictEqual(canvasWidthFor(244), 244);
    assert.strictEqual(canvasWidthFor(979.99), 979);
    const next = generator(197);
    for (let trial = 0; trial < 500; trial += 1) {
      const box = CANVAS_MIN_WIDTH + next() * 1600;
      const canvas = canvasWidthFor(box);
      assert.ok(canvas <= CANVAS_MAX_WIDTH && canvas >= CANVAS_MIN_WIDTH);
      // the browser draws a viewBox of `canvas` units into `box` px at min(box / canvas, height / viewBox height): 1 when the height limits it
      assert.ok(Number.isInteger(canvas), 'whole units');
      assert.ok(canvas <= Math.max(box, CANVAS_MIN_WIDTH), 'never wider than the box (a narrower drawing is centred), so box / canvas >= 1');
      if (box < CANVAS_MAX_WIDTH) assert.ok(box - canvas < 1, 'the unused strip is under a px');
    }
  });

  it('never goes under CANVAS_MIN_WIDTH, whatever a hidden or collapsed card reports, and takes other limits when asked', () => {
    assert.strictEqual(CANVAS_MIN_WIDTH, 160);
    assert.strictEqual(canvasWidthFor(40), 160);
    assert.strictEqual(canvasWidthFor(0.5), 160);
    assert.strictEqual(canvasWidthFor(500, 400, 100), 400);
    assert.strictEqual(canvasWidthFor(50, 400, 100), 100);
  });
});

describe('a text wrapped to the canvas (T197)', () => {
  const words = (lines) => lines.join(' ').split(/\s+/).filter(Boolean);

  it('keeps a text that fits on its one line, untouched', () => {
    assert.deepStrictEqual(wrapLines('Track 1: Consolidated Consensus Architecture', 956, 10.13), ['Track 1: Consolidated Consensus Architecture']);
    assert.deepStrictEqual(wrapLines('anchor gene only', 128, 8), ['anchor gene only']);
    assert.deepStrictEqual(wrapLines('anchor gene only', 127.9, 8), ['anchor gene', 'only']);
  });

  it('breaks at the words of a long title, greedily, as a phone\'s canvas needs', () => {
    // 0.76 em of 13.33 px a character: the room of a 314-unit canvas (390 px viewport) less its two 12-unit margins is 290, a 244-unit one's 220
    assert.deepStrictEqual(wrapLines('Track 1: Consolidated Consensus Architecture', 290, 10.13), ['Track 1: Consolidated', 'Consensus Architecture']);
    assert.deepStrictEqual(wrapLines('Track 2: Candidate captain (starfish Gene Finder)', 290, 10.13), ['Track 2: Candidate captain', '(starfish Gene Finder)']);
    assert.deepStrictEqual(wrapLines('Track 3: Individual Tool Evidence (5 tools)', 290, 10.13), ['Track 3: Individual Tool', 'Evidence (5 tools)']);
    assert.deepStrictEqual(wrapLines('Track 1: Consolidated Consensus Architecture', 220, 10.13), ['Track 1: Consolidated', 'Consensus', 'Architecture']);
    assert.deepStrictEqual(wrapLines('Track 2: Candidate captain (starfish Gene Finder)', 220, 10.13), ['Track 2: Candidate', 'captain (starfish', 'Gene Finder)']);
    assert.deepStrictEqual(wrapLines('Track 3: Individual Tool Evidence (5 tools)', 220, 10.13), ['Track 3: Individual', 'Tool Evidence (5', 'tools)']);
  });

  it('breaks a word that is wider than a line into pieces that fill one, and always ends', () => {
    assert.deepStrictEqual(wrapLines('abcdefghij', 24, 8), ['abc', 'def', 'ghi', 'j']);
    assert.deepStrictEqual(wrapLines('BGC_007_NC_007199.1 near', 80, 8), ['BGC_007_NC', '_007199.1', 'near']);
    assert.deepStrictEqual(wrapLines('a b', 0, 8), ['a', 'b'], 'a room under a character still gets one a line');
    assert.deepStrictEqual(wrapLines('', 100, 8), ['']);
    assert.deepStrictEqual(wrapLines('   ', 100, 8), ['']);
    assert.deepStrictEqual(wrapLines('◀ 30 captains', 40, 8), ['◀ 30', 'capta', 'ins']);
    // a character outside the basic plane is one character (two UTF-16 units): four of them fill a line of four, the fifth shares the next with "ab", and none is cut in half
    assert.deepStrictEqual(wrapLines('\u{1F600}\u{1F600}\u{1F600}\u{1F600}\u{1F600} ab', 32, 8), ['\u{1F600}\u{1F600}\u{1F600}\u{1F600}', '\u{1F600} ab']);
  });

  it('never makes a line wider than the room, keeps every character in order and wraps greedily (random texts and widths)', () => {
    const next = generator(1970);
    const letters = 'abcdefghijklmnopqrstuvwxyz()[]:_.0123456789';
    for (let trial = 0; trial < 400; trial += 1) {
      const count = 1 + Math.floor(next() * 12);
      const text = Array.from({ length: count }, () => Array.from({ length: 1 + Math.floor(next() * 16) }, () => letters[Math.floor(next() * letters.length)]).join('')).join(' ');
      const charWidth = 6 + next() * 6;
      const room = charWidth * (3 + next() * 40);
      const perLine = Math.max(1, Math.floor(room / charWidth + 1e-9));
      const lines = wrapLines(text, room, charWidth);
      assert.ok(lines.length >= 1);
      assert.ok(lines.every((line) => line.length > 0 && Array.from(line).length <= perLine), `a line is empty or wider than ${perLine}: ${JSON.stringify(lines)}`);
      assert.strictEqual(lines.join('').replace(/\s/g, ''), text.replace(/\s/g, ''), 'no character is lost or moved');
      const overlong = text.split(' ').some((word) => word.length > perLine);
      if (!overlong) {
        assert.deepStrictEqual(words(lines), text.split(' '), 'the words are kept whole and in order');
        lines.slice(0, -1).forEach((line, i) => {
          const nextFirst = lines[i + 1].split(' ')[0];
          assert.ok(Array.from(line).length + 1 + nextFirst.length > perLine, `greedy: "${nextFirst}" fitted on line ${i}`);
        });
      }
    }
  });
});

describe('the rows of the figure under titles that wrap (T197)', () => {
  const ONE = { titleLines: [1, 1, 1], messageLines: 0, zoomedIn: false, toolRows: 5 };

  it('are the rows the figure always had when every title is on a line and the message has at most two', () => {
    assert.deepStrictEqual(trackRows(ONE), { rulerY: 32, consensusTrackY: 80, captainTrackY: 170, toolTrackStartY: 237, totalHeight: 402 });
    assert.deepStrictEqual(trackRows({ ...ONE, zoomedIn: true }), { rulerY: 32, consensusTrackY: 80, captainTrackY: 195, toolTrackStartY: 272, totalHeight: 437 });
    for (const messageLines of [0, 1, 2]) assert.deepStrictEqual(trackRows({ ...ONE, messageLines }), trackRows(ONE), `a message of ${messageLines} lines fits the band it always had`);
    assert.strictEqual(trackRows({ ...ONE, toolRows: 0 }).totalHeight, 237 + 45);
    assert.strictEqual(trackRows({ ...ONE, toolRows: 7 }, 24).totalHeight, 237 + 7 * 24 + 45);
  });

  it('move down by one line for each extra line of a title above them, and of the message in Track 2\'s band', () => {
    assert.strictEqual(TRACK_LINE, 17, 'the pitch of the two lines the message always had');
    assert.deepStrictEqual(trackRows({ ...ONE, titleLines: [2, 1, 1] }), { rulerY: 32, consensusTrackY: 97, captainTrackY: 187, toolTrackStartY: 254, totalHeight: 419 });
    assert.deepStrictEqual(trackRows({ ...ONE, titleLines: [1, 3, 1] }), { rulerY: 32, consensusTrackY: 80, captainTrackY: 204, toolTrackStartY: 271, totalHeight: 436 });
    assert.deepStrictEqual(trackRows({ ...ONE, titleLines: [1, 1, 2] }), { rulerY: 32, consensusTrackY: 80, captainTrackY: 170, toolTrackStartY: 254, totalHeight: 419 });
    assert.deepStrictEqual(trackRows({ ...ONE, messageLines: 5 }), { rulerY: 32, consensusTrackY: 80, captainTrackY: 170, toolTrackStartY: 288, totalHeight: 453 }, 'three lines past the two the band holds');
  });

  it('keep every text at the distance from its track line it had, whatever the lines (random inputs)', () => {
    const next = generator(19700);
    for (let trial = 0; trial < 300; trial += 1) {
      const lines = [1 + Math.floor(next() * 4), 1 + Math.floor(next() * 4), 1 + Math.floor(next() * 4)];
      const input = { titleLines: lines, messageLines: Math.floor(next() * 7), zoomedIn: next() < 0.5, toolRows: Math.floor(next() * 10) };
      const rows = trackRows(input);
      const base = trackRows({ ...ONE, zoomedIn: input.zoomedIn, toolRows: input.toolRows });
      const extraMessage = Math.max(0, input.messageLines - 2) * TRACK_LINE;
      // the first line of a title is where it always was against the block above it, and its last line against its own track line
      const firstOf = (trackY, count) => trackY - 14 - (count - 1) * TRACK_LINE;
      assert.strictEqual(rows.consensusTrackY - 16 - (lines[0] - 1) * TRACK_LINE, 64, 'Track 1 title block starts at y = 64');
      assert.strictEqual(firstOf(rows.captainTrackY, lines[1]) - rows.consensusTrackY, firstOf(base.captainTrackY, 1) - base.consensusTrackY, 'Track 2 title block against Track 1');
      assert.strictEqual(firstOf(rows.toolTrackStartY, lines[2]) - rows.captainTrackY - extraMessage, firstOf(base.toolTrackStartY, 1) - base.captainTrackY, 'Track 3 title block against Track 2 and its message');
      assert.strictEqual(rows.totalHeight - rows.toolTrackStartY, input.toolRows * 24 + 45, 'the rows of Track 3 and the foot keep their room');
      assert.ok(rows.rulerY < rows.consensusTrackY && rows.consensusTrackY < rows.captainTrackY && rows.captainTrackY < rows.toolTrackStartY);
    }
  });
});

describe('the caption of the CASSIS island in two wordings (T197)', () => {
  const FULL = { text: 'CASSIS Co-regulated Island [87.6 kb]', width: 36 * CHAR };
  const SHORT = { text: 'CASSIS island [87.6 kb]', width: 23 * CHAR };

  it('takes the full wording where it fits and puts it where placeIslandCaption puts it', () => {
    const island = { x1: 200, x2: 560 };
    const box = placeFirstCaption(island, [FULL, SHORT], W, 4);
    assert.strictEqual(box.text, FULL.text);
    assert.deepStrictEqual({ x1: box.x1, x2: box.x2, centre: box.centre }, placeIslandCaption(island, FULL.width, W, 4));
  });

  it('takes the short one when the full one is wider than the canvas less its margins, and none when neither fits', () => {
    const island = { x1: 40, x2: 200 };
    assert.strictEqual(placeFirstCaption(island, [FULL, SHORT], 244, 4)?.text, SHORT.text, 'a 244-unit canvas holds 236: the full caption is 288 wide, the short one 184');
    assert.strictEqual(placeFirstCaption(island, [FULL, SHORT], 300, 4)?.text, FULL.text);
    assert.strictEqual(placeFirstCaption(island, [FULL, SHORT], 160, 4), null);
    assert.strictEqual(placeFirstCaption({ x1: -300, x2: -10 }, [FULL, SHORT], W, 4), null, 'an island wholly out of view has no caption');
  });

  it('keeps the box it is given inside the canvas, whatever the wording (random islands and widths)', () => {
    const next = generator(1971);
    for (let trial = 0; trial < 300; trial += 1) {
      const canvas = 160 + Math.floor(next() * 820);
      const x1 = -200 + next() * (canvas + 300);
      const box = placeFirstCaption({ x1, x2: x1 + 5 + next() * 600 }, [FULL, SHORT], canvas, 4);
      if (box === null) continue;
      assert.ok(box.x1 >= 4 - 1e-9 && box.x2 <= canvas - 4 + 1e-9);
      assert.ok(box.text === FULL.text || box.text === SHORT.text);
    }
  });
});

describe('the counts of the captains out of view, never drawn over a marker or a label (T197)', () => {
  const LAYOUT = { canvasWidth: W, margin: 12, clearance: 8 };
  const COUNTS = [{ side: 'left', width: 4 * CHAR }, { side: 'right', width: 4 * CHAR }];

  it('are where they always were, 12 from their edge on the markers\' row, when nothing is near', () => {
    assert.deepStrictEqual(placeEdgeCounters(COUNTS, [{ x1: 400, x2: 420 }], [{ x1: 300, x2: 520 }], LAYOUT), [
      { x1: 12, x2: 44, row: 'marker' },
      { x1: W - 12 - 32, x2: W - 12, row: 'marker' },
    ]);
  });

  it('move to the labels\' row when a marker is within the clearance, and are left out when a label is there too', () => {
    const marker = { x1: 0, x2: 30 };
    assert.deepStrictEqual(placeEdgeCounters(COUNTS, [marker], [], LAYOUT)[0], { x1: 12, x2: 44, row: 'label' });
    assert.strictEqual(placeEdgeCounters(COUNTS, [marker], [{ x1: 4, x2: 240 }], LAYOUT)[0], null);
    // a marker 8 px away is still in the way; 8.01 is clear
    assert.strictEqual(placeEdgeCounters(COUNTS, [{ x1: 52, x2: 70 }], [], LAYOUT)[0].row, 'marker');
    assert.strictEqual(placeEdgeCounters(COUNTS, [{ x1: 51.9, x2: 70 }], [], LAYOUT)[0].row, 'label');
    // the right count is judged against its own end
    assert.strictEqual(placeEdgeCounters(COUNTS, [{ x1: W - 20, x2: W + 20 }], [], LAYOUT)[1].row, 'label');
  });

  it('leave out a count with no room in a canvas too narrow to hold it, and never let the two share a row on top of each other', () => {
    assert.deepStrictEqual(placeEdgeCounters([{ side: 'left', width: 200 }], [], [], { canvasWidth: 150, margin: 12, clearance: 8 }), [null]);
    const [left, right] = placeEdgeCounters(COUNTS, [], [], { canvasWidth: 70, margin: 12, clearance: 8 });
    assert.strictEqual(left.row, 'marker');
    assert.strictEqual(right.row, 'label', 'the right count would sit 8 px from the left one: it takes the other row');
  });

  it('clear every mark and label of their row by the clearance, and keep the markers\' row when it is free (random layouts)', () => {
    const next = generator(19711);
    for (let trial = 0; trial < 600; trial += 1) {
      const canvas = 160 + Math.floor(next() * 820);
      const span = () => { const x1 = -30 + next() * (canvas + 30); return { x1, x2: x1 + 4 + next() * 120 }; };
      const markers = Array.from({ length: Math.floor(next() * 5) }, span);
      const labels = Array.from({ length: Math.floor(next() * 4) }, span);
      const counts = [{ side: 'left', width: (3 + Math.floor(next() * 4)) * CHAR }, { side: 'right', width: (3 + Math.floor(next() * 4)) * CHAR }];
      const layout = { canvasWidth: canvas, margin: 12, clearance: 8 };
      const boxes = placeEdgeCounters(counts, markers, labels, layout);
      boxes.forEach((box, i) => {
        if (box === null) return;
        assert.ok(box.x1 >= 0 && box.x2 <= canvas);
        assert.strictEqual(box.x2 - box.x1, counts[i].width);
        const others = box.row === 'marker' ? markers : labels;
        others.forEach((other) => assert.ok(!(other.x1 < box.x2 + 8 && other.x2 > box.x1 - 8), `a ${box.row} is within 8 px of the count ${i}`));
        if (box.row === 'label') {
          const free = !markers.some((m) => m.x1 < box.x2 + 8 && m.x2 > box.x1 - 8);
          assert.ok(!free || (i === 1 && boxes[0]?.row === 'marker'), 'a count goes to the labels\' row only when the markers\' row is taken');
        }
      });
      if (boxes[0] && boxes[1] && boxes[0].row === boxes[1].row) assert.ok(boxes[0].x2 + 8 <= boxes[1].x1 + 1e-9, 'two counts of one row are 8 apart');
    }
  });
});

describe('the counts of the captains out of view keep off the first two lines of Track 2\'s message (T746)', () => {
  // The real lines of BGC_007 and BGC_008 of the T208 scratch dataset (`T209_track`, three starfish captains) in a 320 px window (a 238-unit canvas), as headless Chrome 157 wrapped them: the first line of
  // BGC_007, "Nearest candidate captain:", measured x 34 to 204 and the counts `◀ 1` / `2 ▶` stood at 12 to 36 and 202 to 226 on its row (y 228 to 246): they overlapped it by 1.7 px.
  const CANVAS = 238;
  const LAYOUT = { canvasWidth: CANVAS, margin: 12, clearance: 2 };
  const BGC_007 = ['Nearest candidate captain:', 'AFUA_6G09300', '(prometheusFam), 92,071', 'bp, BGC 3\u2032 of captain', 'Oriented against first', 'gene \u00b7 FunSuite heuristic:'];
  const BGC_008 = ['Nearest candidate captain:', 'tyr1 (galacticaFam),', '95,650 bp, BGC 3\u2032 of', 'captain', 'Oriented against first', 'gene \u00b7 FunSuite heuristic:'];
  const COUNTS_007 = [{ side: 'left', width: 3 * CHAR }, { side: 'right', width: 3 * CHAR }];

  it('puts the extents of the first two lines on the two rows a count can take, centred, an estimate of CHAR a character', () => {
    const rows = messageRowSpans(BGC_007, CANVAS, CHAR);
    const width = (line) => Array.from(line).length * CHAR;
    assert.deepStrictEqual(rows.marker, [{ x1: CANVAS / 2 - width(BGC_007[0]) / 2, x2: CANVAS / 2 + width(BGC_007[0]) / 2 }]);
    assert.deepStrictEqual(rows.label, [{ x1: CANVAS / 2 - width(BGC_007[1]) / 2, x2: CANVAS / 2 + width(BGC_007[1]) / 2 }]);
    assert.deepStrictEqual(messageRowSpans([], CANVAS, CHAR), { marker: [], label: [] }, 'no message, no obstacle');
    assert.strictEqual(messageRowSpans(['one line'], CANVAS, CHAR).label.length, 0, 'one line leaves the labels\' row free');
    assert.strictEqual(messageRowSpans(BGC_007, CANVAS, CHAR).marker.length + messageRowSpans(BGC_007, CANVAS, CHAR).label.length, 2, 'a third line is below both rows');
    // a character is a code point: the prime and the arrows count once, an astral one too
    assert.strictEqual(messageRowSpans(['′◀\u{1d7d8}'], CANVAS, CHAR).marker[0].x2 - messageRowSpans(['′◀\u{1d7d8}'], CANVAS, CHAR).marker[0].x1, 3 * CHAR);
  });

  it('are what the real 320 px window needed: the first line reaches both counts, so both take the second row (the base drew them on the first, over it)', () => {
    const rows = messageRowSpans(BGC_007, CANVAS, CHAR);
    // without the message (the base), both are on the markers' row where the line is
    assert.deepStrictEqual(placeEdgeCounters(COUNTS_007, [], [], LAYOUT).map((box) => box.row), ['marker', 'marker']);
    assert.deepStrictEqual(placeEdgeCounters(COUNTS_007, [], [], LAYOUT, rows), [
      { x1: 12, x2: 36, row: 'label' },
      { x1: CANVAS - 12 - 24, x2: CANVAS - 12, row: 'label' },
    ]);
    // BGC_008 has the left count only
    assert.deepStrictEqual(placeEdgeCounters([COUNTS_007[0], { side: 'right', width: 0 }], [], [], LAYOUT, messageRowSpans(BGC_008, CANVAS, CHAR))[0], { x1: 12, x2: 36, row: 'label' });
  });

  it('never leave a count out for an estimate: with both lines in the way it stays where it always was, and a marker or a label still decides', () => {
    const wide = { marker: [{ x1: 4, x2: CANVAS - 4 }], label: [{ x1: 4, x2: CANVAS - 4 }] };
    assert.deepStrictEqual(placeEdgeCounters(COUNTS_007, [], [], LAYOUT, wide).map((box) => box.row), ['marker', 'marker']);
    // a marker on the first row sends it to the second, which a line of the message may not have: the first pass finds none free, the second honours the marker alone
    const marker = { x1: 0, x2: 30 };
    assert.strictEqual(placeEdgeCounters(COUNTS_007, [marker], [], LAYOUT, wide)[0].row, 'label');
    assert.strictEqual(placeEdgeCounters(COUNTS_007, [marker], [{ x1: 4, x2: 240 }], LAYOUT, wide)[0], null, 'a label there too: left out, as before');
    // where the message is not in the way nothing moves (the 1280 px figure, a 980-unit canvas)
    const rows = messageRowSpans(['No candidate captain within 100,000 bp of this BGC (3 candidate captains on contig NC_007199.1, all farther).'], 980, CHAR);
    assert.deepStrictEqual(placeEdgeCounters([{ side: 'left', width: 24 }, { side: 'right', width: 24 }], [], [], { canvasWidth: 980, margin: 12, clearance: 2 }, rows).map((box) => box.row), ['marker', 'marker']);
  });

  it('keep the first row when the second is not needed, and clear every line of their row by the clearance whenever a row is free of them (random layouts)', () => {
    const next = generator(74611);
    for (let trial = 0; trial < 800; trial += 1) {
      const canvas = 200 + Math.floor(next() * 800);
      const span = () => { const x1 = -30 + next() * (canvas + 30); return { x1, x2: x1 + 4 + next() * 100 }; };
      const markers = Array.from({ length: Math.floor(next() * 3) }, span);
      const labels = Array.from({ length: Math.floor(next() * 3) }, span);
      const lines = Array.from({ length: Math.floor(next() * 4) }, () => 'x'.repeat(1 + Math.floor(next() * (canvas / CHAR - 3))));
      const messages = messageRowSpans(lines, canvas, CHAR);
      const counts = [{ side: 'left', width: (3 + Math.floor(next() * 3)) * CHAR }, { side: 'right', width: (3 + Math.floor(next() * 3)) * CHAR }];
      const layout = { canvasWidth: canvas, margin: 12, clearance: 2 };
      const boxes = placeEdgeCounters(counts, markers, labels, layout, messages);
      const base = placeEdgeCounters(counts, markers, labels, layout);
      const clashes = (box, others) => others.some((o) => o.x1 < box.x2 + 2 && o.x2 > box.x1 - 2);
      boxes.forEach((box, i) => {
        // a message never leaves a count out, and never takes one away from where markers and labels alone would put it unless a row is free of it
        assert.strictEqual(box === null, base[i] === null, `count ${i}: the message decides nothing about whether it is drawn`);
        if (box === null) return;
        const hard = box.row === 'marker' ? markers : labels;
        assert.ok(!clashes(box, hard), 'never over a marker or a label of its row');
        const own = messages[box.row];
        if (clashes(box, own)) {
          // over a line of the message only when no row was free of both: the other row is a marker, a label, a line or a count
          const other = box.row === 'marker' ? 'label' : 'marker';
          const otherHard = other === 'marker' ? markers : labels;
          const placedBefore = boxes.slice(0, i).filter((b) => b && b.row === other);
          assert.ok(clashes(box, otherHard) || clashes(box, messages[other]) || clashes(box, placedBefore), `count ${i} is over a line of its row while the ${other} row was free`);
        }
      });
    }
  });

  it('are the base\'s for a message that no count can touch: a message of the width wrapLines gives it in a room that spares the counts', () => {
    // wrapLines keeps every line within its room by the same advance, so a message wrapped inside a room of `canvas - 2 * (12 + 24 + 2)` can never reach a 24-wide count 12 from its edge
    const next = generator(1177);
    for (let trial = 0; trial < 300; trial += 1) {
      const canvas = 238 + Math.floor(next() * 700);
      const room = canvas - 2 * (12 + 24 + 2);
      const text = Array.from({ length: 4 + Math.floor(next() * 14) }, () => 'w'.repeat(1 + Math.floor(next() * 12))).join(' ');
      const rows = messageRowSpans(wrapLines(text, room, CHAR), canvas, CHAR);
      const layout = { canvasWidth: canvas, margin: 12, clearance: 2 };
      const counts = [{ side: 'left', width: 24 }, { side: 'right', width: 24 }];
      assert.deepStrictEqual(placeEdgeCounters(counts, [], [], layout, rows), placeEdgeCounters(counts, [], [], layout));
    }
  });
});

describe('The oracles of the counts beside Track 2\'s message can fail: mutated copies of utils/trackLayout.ts disagree with them (T746)', () => {
  const source = fs.readFileSync(path.join(path.dirname(fileURLToPath(import.meta.url)), '..', 'utils', 'trackLayout.ts'), 'utf-8');
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'funsuite-counters-'));
  after(() => fs.rmSync(dir, { recursive: true, force: true }));
  let n = 0;
  const LAYOUT = { canvasWidth: 238, margin: 12, clearance: 2 };
  const COUNTS = [{ side: 'left', width: 24 }, { side: 'right', width: 24 }];
  const LINES = ['Nearest candidate captain:', 'AFUA_6G09300 (prometheusFam),', 'third line'];
  /** What is wrong with a copy of the module: empty when nothing is. */
  const findings = (mod) => {
    const found = [];
    const check = (what, actual, expected) => {
      if (JSON.stringify(actual) !== JSON.stringify(expected)) found.push(`${what}: ${JSON.stringify(actual)}, expected ${JSON.stringify(expected)}`);
    };
    const rows = mod.messageRowSpans(LINES, 238, 8);
    check('line 0 is on the markers\' row, centred', rows.marker, [{ x1: 15, x2: 223 }]);
    check('line 1 is on the labels\' row, centred', rows.label, [{ x1: 3, x2: 235 }]);
    check('a third line is on neither', rows.marker.length + rows.label.length, 2);
    check('no line, no obstacle', mod.messageRowSpans([], 238, 8), { marker: [], label: [] });
    check('a code point is a character', mod.messageRowSpans(['\u{1d7d8}'], 100, 8).marker, [{ x1: 46, x2: 54 }]);
    check('the first line is in the way of both counts', mod.placeEdgeCounters(COUNTS, [], [], LAYOUT, mod.messageRowSpans(['Nearest candidate captain:'], 238, 8)).map((b) => b && b.row), ['label', 'label']);
    check('both lines in the way: where they always were', mod.placeEdgeCounters(COUNTS, [], [], LAYOUT, mod.messageRowSpans(LINES, 238, 8)).map((b) => b && b.row), ['marker', 'marker']);
    check('no message: where they always were', mod.placeEdgeCounters(COUNTS, [], [], LAYOUT).map((b) => b && b.row), ['marker', 'marker']);
    check('a marker still sends a count to the labels\' row', mod.placeEdgeCounters(COUNTS, [{ x1: 0, x2: 30 }], [], LAYOUT, mod.messageRowSpans(['x'], 238, 8))[0].row, 'label');
    check('a marker and a label leave it out', mod.placeEdgeCounters(COUNTS, [{ x1: 0, x2: 30 }], [{ x1: 4, x2: 236 }], LAYOUT, mod.messageRowSpans(['x'], 238, 8))[0], null);
    check('the message never leaves a count out', mod.placeEdgeCounters(COUNTS, [], [], LAYOUT, { marker: [{ x1: 0, x2: 238 }], label: [{ x1: 0, x2: 238 }] }).map((b) => b === null), [false, false]);
    check('a message that is far away moves nothing', mod.placeEdgeCounters(COUNTS, [], [], LAYOUT, mod.messageRowSpans(['ab'], 238, 8)).map((b) => b && b.row), ['marker', 'marker']);
    check('the clearance is kept off a line', mod.placeEdgeCounters([COUNTS[0]], [], [], LAYOUT, { marker: [{ x1: 38, x2: 100 }], label: [] })[0].row, 'marker');
    check('and a line within it is in the way', mod.placeEdgeCounters([COUNTS[0]], [], [], LAYOUT, { marker: [{ x1: 37.9, x2: 100 }], label: [] })[0].row, 'label');
    return found;
  };
  const MUTANTS = [
    ['the first line is on the labels\' row', 'return { marker: span(lines[0]), label: span(lines[1]) };', 'return { marker: span(lines[1]), label: span(lines[0]) };'],
    ['the second line is not an obstacle', 'return { marker: span(lines[0]), label: span(lines[1]) };', 'return { marker: span(lines[0]), label: [] };'],
    ['the first line is not an obstacle', 'return { marker: span(lines[0]), label: span(lines[1]) };', 'return { marker: [], label: span(lines[1]) };'],
    ['a third line is an obstacle', 'return { marker: span(lines[0]), label: span(lines[1]) };', 'return { marker: [...span(lines[0]), ...span(lines[2])], label: span(lines[1]) };'],
    ['a line is left-aligned', 'const x1 = canvasWidth / 2 - width / 2;', 'const x1 = 0;'],
    ['a line is as wide as the canvas', 'const width = Array.from(line).length * charWidth;', 'const width = canvasWidth;'],
    ['a character is a UTF-16 unit', 'const width = Array.from(line).length * charWidth;', 'const width = line.length * charWidth;'],
    ['a line is half its width', 'const width = Array.from(line).length * charWidth;', 'const width = Array.from(line).length * charWidth / 2;'],
    ['the message is ignored', 'const taken: Record<\'marker\' | \'label\', Span[]> = { marker: [...markers], label: [...labels] };\n  return counters.map((counter) => {\n    const x1', 'const taken: Record<\'marker\' | \'label\', Span[]> = { marker: [...markers], label: [...labels] };\n  messages = { marker: [], label: [] };\n  return counters.map((counter) => {\n    const x1'],
    ['a message line leaves a count out', 'for (const clearOfMessage of [true, false]) {', 'for (const clearOfMessage of [true]) {'],
    ['the message is a hard obstacle on the first row only', 'if (!clash(box, taken[row]) && !(clearOfMessage && clash(box, messages[row]))) {', 'if (!clash(box, taken[row]) && !(clearOfMessage && row === \'marker\' && clash(box, messages[row]))) {'],
    ['the message is never soft', 'if (!clash(box, taken[row]) && !(clearOfMessage && clash(box, messages[row]))) {', 'if (!clash(box, taken[row])) {'],
    ['the second pass honours the message too', 'if (!clash(box, taken[row]) && !(clearOfMessage && clash(box, messages[row]))) {', 'if (!clash(box, taken[row]) && !clash(box, messages[row])) {'],
    ['a marker no longer decides', 'const taken: Record<\'marker\' | \'label\', Span[]> = { marker: [...markers], label: [...labels] };', 'const taken: Record<\'marker\' | \'label\', Span[]> = { marker: [], label: [...labels] };'],
    ['the second row is tried before the first', 'for (const row of [\'marker\', \'label\'] as const) {\n        if (!clash(box, taken[row]) && !(clearOfMessage', 'for (const row of [\'label\', \'marker\'] as const) {\n        if (!clash(box, taken[row]) && !(clearOfMessage'],
    ['the clearance is not kept off a line', 'others.some((other) => other.x1 < box.x2 + clearance && other.x2 > box.x1 - clearance);\n  const taken', 'others.some((other) => other.x1 < box.x2 && other.x2 > box.x1);\n  const taken'],
  ];
  it('agrees with the cases', () => assert.deepStrictEqual(findings({ messageRowSpans, placeEdgeCounters }), []));
  for (const [name, from, to] of MUTANTS) {
    it(`notices: ${name}`, async () => {
      assert.ok(source.includes(from), `mutation anchor missing: ${from}`);
      const file = path.join(dir, `mutant-${n++}.ts`);
      // the module imports its neighbours by relative path, so the copy keeps their absolute location
      fs.writeFileSync(file, source.replaceAll("from './", `from '${pathToFileURL(path.join(path.dirname(fileURLToPath(import.meta.url)), '..', 'utils')).href}/`).replace(from, to));
      const mod = await import(pathToFileURL(file).href);
      assert.ok(findings(mod).length > 0, `the mutant "${name}" passed every check`);
    });
  }
});

describe('the rows of the figure when Track 2 is not drawn (T431, decision 52)', () => {
  const ONE = { titleLines: [1, 0, 1], messageLines: 0, zoomedIn: false, toolRows: 5, captainTrack: false };

  it('start the tool-evidence track where Track 2\'s title was, and keep every other row where it was', () => {
    assert.deepStrictEqual(trackRows(ONE), { rulerY: 32, consensusTrackY: 80, captainTrackY: 170, toolTrackStartY: 170, totalHeight: 170 + 5 * 24 + 45 });
    // a zoomed view does not move it: the 195 was the room of Track 2's labels
    assert.deepStrictEqual(trackRows({ ...ONE, zoomedIn: true }), trackRows(ONE));
    // the message Track 2 would have said is not drawn, so it takes no room
    assert.deepStrictEqual(trackRows({ ...ONE, messageLines: 6 }), trackRows(ONE));
    // a wrapped Track 1 title moves everything under it, a wrapped tool-evidence title grows upwards from the track's start
    assert.deepStrictEqual(trackRows({ ...ONE, titleLines: [2, 0, 1] }), { rulerY: 32, consensusTrackY: 97, captainTrackY: 187, toolTrackStartY: 187, totalHeight: 187 + 5 * 24 + 45 });
    assert.strictEqual(trackRows({ ...ONE, titleLines: [1, 0, 3] }).toolTrackStartY, 170 + 2 * TRACK_LINE);
    assert.strictEqual(trackRows({ ...ONE, titleLines: [1, 5, 1] }).toolTrackStartY, 170, 'a second title that is not drawn takes no line');
  });

  it('are the rows the figure always had when Track 2 is drawn, asked or not (the default)', () => {
    const drawn = { titleLines: [1, 1, 1], messageLines: 0, zoomedIn: false, toolRows: 5 };
    assert.deepStrictEqual(trackRows({ ...drawn, captainTrack: true }), trackRows(drawn));
    assert.strictEqual(trackRows(drawn).toolTrackStartY, 237);
    assert.ok(trackRows({ ...drawn, captainTrack: false }).totalHeight < trackRows(drawn).totalHeight, 'without Track 2 the figure is shorter');
  });

  it('never put the tool-evidence track above Track 1\'s line (random inputs)', () => {
    const next = generator(43100);
    for (let trial = 0; trial < 300; trial += 1) {
      const input = { titleLines: [1 + Math.floor(next() * 4), 0, 1 + Math.floor(next() * 4)], messageLines: Math.floor(next() * 7), zoomedIn: next() < 0.5, toolRows: Math.floor(next() * 10), captainTrack: false };
      const rows = trackRows(input);
      assert.ok(rows.toolTrackStartY - rows.consensusTrackY >= 90, `${JSON.stringify(input)}: Track 1 keeps the 90 px under its line that Track 2's title used`);
    }
  });
});

describe('the data area of Track 3 (T518)', () => {
  it('runs from the end of the names to the canvas\'s right edge', () => {
    assert.deepStrictEqual(dataAreaRect(980, 94), { x: 94, width: 886 });
    assert.deepStrictEqual(dataAreaRect(244, 94), { x: 94, width: 150 });
    assert.deepStrictEqual(dataAreaRect(244, 0), { x: 0, width: 244 });
  });

  it('has no width, never a negative one, when the names take more room than the canvas', () => {
    assert.deepStrictEqual(dataAreaRect(244, 244), { x: 244, width: 0 });
    assert.deepStrictEqual(dataAreaRect(244, 311.18032786885243), { x: 311.18032786885243, width: 0 });
    assert.deepStrictEqual(dataAreaRect(160, 1e6), { x: 1e6, width: 0 });
  });

  it('is never negative over random canvases and name gutters', () => {
    let state = 7;
    const next = () => {
      state = (state * 1664525 + 1013904223) % 4294967296;
      return state / 4294967296;
    };
    for (let trial = 0; trial < 1000; trial += 1) {
      const canvas = 160 + next() * 820;
      const dataMinX = next() * 1500;
      const area = dataAreaRect(canvas, dataMinX);
      assert.ok(area.width >= 0, `canvas ${canvas}, names to ${dataMinX}`);
      assert.strictEqual(area.x, dataMinX);
      assert.strictEqual(area.width, Math.max(0, canvas - dataMinX));
    }
  });
});

describe('The battery can fail: mutated copies of dataAreaRect disagree with it (T518)', () => {
  const source = fs.readFileSync(path.join(path.dirname(fileURLToPath(import.meta.url)), '..', 'utils', 'trackLayout.ts'), 'utf-8');
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'funsuite-tracklayout-'));
  after(() => fs.rmSync(dir, { recursive: true, force: true }));
  let n = 0;
  /** What is wrong with a copy of the module: empty when nothing is. */
  const findings = (mod) => {
    const found = [];
    const check = (what, actual, expected) => {
      if (JSON.stringify(actual) !== JSON.stringify(expected)) found.push(`${what}: ${JSON.stringify(actual)}, expected ${JSON.stringify(expected)}`);
    };
    check('room', mod.dataAreaRect(244, 94), { x: 94, width: 150 });
    check('wide canvas', mod.dataAreaRect(980, 94), { x: 94, width: 886 });
    check('no names', mod.dataAreaRect(244, 0), { x: 0, width: 244 });
    check('names to the edge', mod.dataAreaRect(244, 244), { x: 244, width: 0 });
    check('names past the edge', mod.dataAreaRect(244, 311.18032786885243), { x: 311.18032786885243, width: 0 });
    return found;
  };
  const MUTANTS = [
    ['the width can be negative', 'width: Math.max(0, canvasWidth - dataMinX)', 'width: canvasWidth - dataMinX'],
    ['the width is the absolute value', 'width: Math.max(0, canvasWidth - dataMinX)', 'width: Math.abs(canvasWidth - dataMinX)'],
    ['the width is the other way round', 'width: Math.max(0, canvasWidth - dataMinX)', 'width: Math.max(0, dataMinX - canvasWidth)'],
    ['the width is the canvas', 'width: Math.max(0, canvasWidth - dataMinX)', 'width: canvasWidth'],
    ['the area starts at 0', 'return { x: dataMinX,', 'return { x: 0,'],
    ['the area starts at the canvas edge', 'return { x: dataMinX,', 'return { x: canvasWidth,'],
  ];
  for (const [name, from, to] of MUTANTS) {
    it(`notices: ${name}`, async () => {
      assert.ok(source.includes(from), `mutation anchor missing: ${from}`);
      const file = path.join(dir, `mutant-${n++}.ts`);
      // the module imports its neighbours by relative path, so the copy keeps their absolute location
      fs.writeFileSync(file, source.replaceAll("from './", `from '${pathToFileURL(path.join(path.dirname(fileURLToPath(import.meta.url)), '..', 'utils')).href}/`).replace(from, to));
      const mod = await import(pathToFileURL(file).href);
      assert.deepStrictEqual(findings(await import('../utils/trackLayout.ts')), [], 'the real module passes');
      assert.ok(findings(mod).length > 0, `the mutant "${name}" passed every check`);
    });
  }
});

describe('The view a drag gives (T209: panView, one canvas px for one px dragged, as the mouse pan was since T197)', () => {
  const view = { start: 100000, end: 200000 };
  it('moves the content with the pointer: a drag to the left shows what lies after, to the right what lies before', () => {
    assert.deepStrictEqual(panView(view, -100, 1000), { start: 110000, end: 210000 }, '100 px of a 1000 px canvas is a tenth of the span');
    assert.deepStrictEqual(panView(view, 100, 1000), { start: 90000, end: 190000 });
    assert.deepStrictEqual(panView(view, 0, 1000), view);
  });
  it('is one for one at the canvas\'s own scale: a canvas of 314 px shows 100,000 bp, so 100 px are 31,847 bp', () => {
    assert.deepStrictEqual(panView(view, -100, 314), { start: 131847, end: 231847 });
  });
  it('keeps the span and never starts before 0: a drag past the start stops at 0 with the same span', () => {
    assert.deepStrictEqual(panView(view, 5000, 1000), { start: 0, end: 100000 });
    assert.deepStrictEqual(panView({ start: 0, end: 5000 }, 40, 100), { start: 0, end: 5000 });
  });
  it('rounds to whole bp, the start first and the end from the rounded start', () => {
    const got = panView({ start: 1001, end: 2002 }, -1, 3);
    assert.strictEqual(got.start, Math.round(1001 + 1001 / 3));
    assert.strictEqual(got.end, Math.round(got.start + 1001));
    assert.ok(Number.isInteger(got.start) && Number.isInteger(got.end));
  });
  it('is the drag from where it began: the same distance from the same start gives the same view (no accumulation)', () => {
    assert.deepStrictEqual(panView(view, -37, 800), panView(view, -37, 800));
    assert.notDeepStrictEqual(panView(view, -37, 800), panView(panView(view, -37, 800), -37, 800));
  });
  it('does not move a canvas that has no width, and never returns NaN', () => {
    for (const w of [0, -5, NaN]) {
      const got = panView(view, 50, w);
      assert.deepStrictEqual(got, view, `width ${w}`);
    }
  });
});

describe('The oracle of panView can fail: mutated copies of panView disagree with it (T209)', () => {
  const source = fs.readFileSync(path.join(path.dirname(fileURLToPath(import.meta.url)), '..', 'utils', 'trackLayout.ts'), 'utf-8');
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'funsuite-panview-'));
  after(() => fs.rmSync(dir, { recursive: true, force: true }));
  let n = 0;
  const load = async (from, to) => {
    assert.ok(source.includes(from), `mutation anchor missing: ${from}`);
    const file = path.join(dir, `mutant-${n++}.ts`);
    // the module imports its neighbours by relative path, so the copy keeps their absolute location
    fs.writeFileSync(file, source.replaceAll("from './", `from '${pathToFileURL(path.join(path.dirname(fileURLToPath(import.meta.url)), '..', 'utils')).href}/`).replace(from, to));
    return import(pathToFileURL(file).href);
  };
  const CASES = [
    [{ start: 100000, end: 200000 }, -100, 1000, { start: 110000, end: 210000 }],
    [{ start: 100000, end: 200000 }, 100, 1000, { start: 90000, end: 190000 }],
    [{ start: 100000, end: 200000 }, -100, 314, { start: 131847, end: 231847 }],
    [{ start: 100000, end: 200000 }, 5000, 1000, { start: 0, end: 100000 }],
    [{ start: 100000, end: 200000 }, 50, 0, { start: 100000, end: 200000 }],
    [{ start: 1001, end: 2002 }, -1, 3, { start: 1335, end: 2336 }],
  ];
  const wrong = (fn) => CASES.filter(([view, dx, w, want]) => JSON.stringify(fn(view, dx, w)) !== JSON.stringify(want)).length;
  it('agrees with the cases', () => assert.strictEqual(wrong(panView), 0));
  const MUTANTS = [
    ['the content follows the pointer the other way', 'Math.round(start.start - bpDelta)', 'Math.round(start.start + bpDelta)'],
    ['the drag is not scaled by the canvas width', '(dxPx / canvasWidth) * span', 'dxPx * span / 1000'],
    ['the view may start before 0', 'const newStart = Math.max(0, Math.round(start.start - bpDelta));', 'const newStart = Math.round(start.start - bpDelta);'],
    ['the span grows with the drag', 'return { start: newStart, end: Math.round(newStart + span) };', 'return { start: newStart, end: Math.round(start.end - bpDelta) };'],
    ['the start is not rounded', 'const newStart = Math.max(0, Math.round(start.start - bpDelta));', 'const newStart = Math.max(0, start.start - bpDelta);'],
    ['a canvas with no width moves the view', 'const bpDelta = canvasWidth > 0 ? (dxPx / canvasWidth) * span : 0;', 'const bpDelta = (dxPx / canvasWidth) * span;'],
  ];
  for (const [name, from, to] of MUTANTS) {
    it(`fails when ${name}`, async () => {
      const mutant = await load(from, to);
      assert.ok(wrong(mutant.panView) > 0, `the cases did not notice: ${name}`);
    });
  }
});

describe('the tool names stand above their rows on a narrow canvas (T208)', () => {
  const METRICS = { nameX: 14, charWidth: 8, gap: 8 };
  const NAMES = ['antiSMASH', 'FunBGCeX', 'f-BGM'];

  it('stacks when the gutter takes more than a quarter of the canvas: a 94-unit gutter stacks below 376 units', () => {
    assert.strictEqual(STACKED_NAMES_GUTTER_SHARE, 0.25);
    assert.strictEqual(toolNamesStacked(94, 375), true);
    assert.strictEqual(toolNamesStacked(94, 376), false, '94 is exactly a quarter of 376: not more');
    assert.strictEqual(toolNamesStacked(94, 377), false);
    assert.strictEqual(toolNamesStacked(94, 244), true, 'a 320 px window');
    assert.strictEqual(toolNamesStacked(94, 308), true, 'a 390 px window');
    assert.strictEqual(toolNamesStacked(94, 670), false, 'a 768 px window');
    assert.strictEqual(toolNamesStacked(94, 980), false);
    assert.strictEqual(toolNamesStacked(0, 244), false, 'no row, no gutter, nothing to stack');
    assert.strictEqual(toolNamesStacked(0, 0), false);
  });

  it('gives no gutter when the names are stacked, and the one gutter of T169 otherwise', () => {
    assert.deepStrictEqual(toolGutter(NAMES, METRICS, 980), { stacked: false, dataStart: 94 });
    assert.deepStrictEqual(toolGutter(NAMES, METRICS, 670), { stacked: false, dataStart: 94 });
    assert.deepStrictEqual(toolGutter(NAMES, METRICS, 376), { stacked: false, dataStart: 94 });
    assert.deepStrictEqual(toolGutter(NAMES, METRICS, 375), { stacked: true, dataStart: 0 });
    assert.deepStrictEqual(toolGutter(NAMES, METRICS, 308), { stacked: true, dataStart: 0 });
    assert.deepStrictEqual(toolGutter(NAMES, METRICS, 244), { stacked: true, dataStart: 0 });
    assert.deepStrictEqual(toolGutter([], METRICS, 244), { stacked: false, dataStart: 0 }, 'no tool, no row');
  });

  it('is decided by the longest name: a short list keeps its gutter on a canvas where a long name stacks', () => {
    assert.deepStrictEqual(toolGutter(['f-BGM'], METRICS, 308), { stacked: false, dataStart: 62 }, '62 of 308 is under a quarter');
    assert.deepStrictEqual(toolGutter(['f-BGM'], METRICS, 244), { stacked: true, dataStart: 0 }, '62 of 244 is over a quarter');
    assert.deepStrictEqual(toolGutter(['CoreFinder'], METRICS, 400), { stacked: true, dataStart: 0 }, '102 of 400 is over a quarter');
    assert.deepStrictEqual(toolGutter(['CoreFinder'], METRICS, 408), { stacked: false, dataStart: 102 });
  });

  it('never stacks the export\'s reference canvas: the file is the desktop layout whatever the window (T202)', () => {
    for (const name of ['antiSMASH', 'CoreFinder', 'FunBGCeX', 'f-BGM', 'SMIPS', 'CASSIS', 'ICSBGC', 'starfish']) {
      assert.deepStrictEqual(toolGutter([name], METRICS, TRACK_REFERENCE_WIDTH).stacked, false, name);
    }
  });

  it('leaves the default view its own buffer when there is no gutter', () => {
    assert.strictEqual(leftBufferBp(100000, 5000, toolGutter(NAMES, METRICS, 244).dataStart, 244), 5000);
    assert.ok(leftBufferBp(100000, 5000, toolGutter(NAMES, METRICS, 980).dataStart, 980) > 5000, 'beside the marks the buffer grows to hold the names');
  });

  it('lays a row out as it always was beside the marks, and one name line higher with the name above the bar', () => {
    assert.strictEqual(TOOL_NAME_LINE, 18);
    assert.deepStrictEqual(toolRowLayout(false), { rowHeight: 24, barTop: 6, nameBaseline: 18 }, 'the numbers the figure always had');
    assert.deepStrictEqual(toolRowLayout(true), { rowHeight: 42, barTop: 24, nameBaseline: 18 });
    assert.deepStrictEqual(toolRowLayout(false, 30, 20), { rowHeight: 30, barTop: 6, nameBaseline: 20 }, 'the name is centred on a bar of any height');
    assert.deepStrictEqual(toolRowLayout(true, 30, 20), { rowHeight: 48, barTop: 24, nameBaseline: 20 });
  });

  it('keeps the space under a bar, and puts the bar below the name\'s line box, so no text of a stacked row meets another', () => {
    for (const [rowHeight, barHeight] of [[24, 16], [30, 20], [28, 12]]) {
      const beside = toolRowLayout(false, rowHeight, barHeight);
      const stacked = toolRowLayout(true, rowHeight, barHeight);
      assert.strictEqual(stacked.rowHeight - stacked.barTop - barHeight, beside.rowHeight - beside.barTop - barHeight, 'the room under a bar is the same');
      assert.strictEqual(stacked.barTop - beside.barTop, stacked.rowHeight - beside.rowHeight, 'the bar goes down by the line the row gained');
      assert.ok(stacked.barTop - beside.barTop >= TOOL_NAME_LINE, 'one name line');
      assert.strictEqual(stacked.nameBaseline, beside.nameBaseline, 'the name keeps its baseline');
    }
    // the bar's own text (baseline 12 under the bar's top at the track's face) starts a name line under the name's baseline, so the boxes of the two do not meet
    const row = toolRowLayout(true);
    assert.ok(row.barTop + 12 - row.nameBaseline >= TOOL_NAME_LINE);
  });

  it('keeps the "anchor gene only" words off the row\'s own name beside the marks and off nothing when the name is above them', () => {
    assert.strictEqual(anchorLabelsMinX(false, 'antiSMASH', METRICS, 12, 4), 14 + 9 * 8 + 12);
    assert.strictEqual(anchorLabelsMinX(false, 'f-BGM', METRICS, 12, 4), 14 + 5 * 8 + 12);
    assert.strictEqual(anchorLabelsMinX(true, 'antiSMASH', METRICS, 12, 4), 4);
    assert.strictEqual(anchorLabelsMinX(true, 'f-BGM', METRICS, 12, 4), 4);
  });

  it('stacks monotonically: once a canvas is wide enough, every wider one is too (500 random names and canvases)', () => {
    let state = 11;
    const next = () => {
      state = (state * 1664525 + 1013904223) % 4294967296;
      return state / 4294967296;
    };
    for (let trial = 0; trial < 500; trial += 1) {
      const names = Array.from({ length: 1 + Math.floor(next() * 4) }, () => 'x'.repeat(1 + Math.floor(next() * 14)));
      const narrow = 160 + next() * 400;
      const wide = narrow + next() * 600;
      const a = toolGutter(names, METRICS, narrow);
      const b = toolGutter(names, METRICS, wide);
      if (!a.stacked) assert.strictEqual(b.stacked, false, `${names} at ${narrow} then ${wide}`);
      assert.strictEqual(a.dataStart, a.stacked ? 0 : toolGutter(names, METRICS, 1e9).dataStart);
    }
  });
});

describe('The oracles of the stacked tool names can fail: mutated copies of utils/trackLayout.ts disagree with them (T208)', () => {
  const source = fs.readFileSync(path.join(path.dirname(fileURLToPath(import.meta.url)), '..', 'utils', 'trackLayout.ts'), 'utf-8');
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'funsuite-stackednames-'));
  after(() => fs.rmSync(dir, { recursive: true, force: true }));
  let n = 0;
  const METRICS = { nameX: 14, charWidth: 8, gap: 8 };
  const NAMES = ['antiSMASH', 'FunBGCeX', 'f-BGM'];
  /** What is wrong with a copy of the module: empty when nothing is. */
  const findings = (mod) => {
    const found = [];
    const check = (what, actual, expected) => {
      if (JSON.stringify(actual) !== JSON.stringify(expected)) found.push(`${what}: ${JSON.stringify(actual)}, expected ${JSON.stringify(expected)}`);
    };
    check('375', mod.toolNamesStacked(94, 375), true);
    check('376', mod.toolNamesStacked(94, 376), false);
    check('phone', mod.toolNamesStacked(94, 244), true);
    check('desktop', mod.toolNamesStacked(94, 980), false);
    check('no gutter', mod.toolNamesStacked(0, 244), false);
    check('wide', mod.toolGutter(NAMES, METRICS, 980), { stacked: false, dataStart: 94 });
    check('narrow', mod.toolGutter(NAMES, METRICS, 308), { stacked: true, dataStart: 0 });
    check('no rows', mod.toolGutter([], METRICS, 244), { stacked: false, dataStart: 0 });
    check('short list', mod.toolGutter(['f-BGM'], METRICS, 308), { stacked: false, dataStart: 62 });
    check('long name', mod.toolGutter(['CoreFinder'], METRICS, 400), { stacked: true, dataStart: 0 });
    check('beside', mod.toolRowLayout(false), { rowHeight: 24, barTop: 6, nameBaseline: 18 });
    check('stacked', mod.toolRowLayout(true), { rowHeight: 42, barTop: 24, nameBaseline: 18 });
    check('tall bar', mod.toolRowLayout(true, 30, 20), { rowHeight: 48, barTop: 24, nameBaseline: 20 });
    check('words beside', mod.anchorLabelsMinX(false, 'antiSMASH', METRICS, 12, 4), 98);
    check('words above', mod.anchorLabelsMinX(true, 'antiSMASH', METRICS, 12, 4), 4);
    return found;
  };
  const MUTANTS = [
    ['the share is a third', 'export const STACKED_NAMES_GUTTER_SHARE = 0.25;', 'export const STACKED_NAMES_GUTTER_SHARE = 0.33;'],
    ['the share is a fifth', 'export const STACKED_NAMES_GUTTER_SHARE = 0.25;', 'export const STACKED_NAMES_GUTTER_SHARE = 0.2;'],
    ['a gutter of exactly the share stacks', 'return gutter > 0 && gutter > canvasWidth * STACKED_NAMES_GUTTER_SHARE;', 'return gutter > 0 && gutter >= canvasWidth * STACKED_NAMES_GUTTER_SHARE;'],
    ['a wider canvas stacks', 'return gutter > 0 && gutter > canvasWidth * STACKED_NAMES_GUTTER_SHARE;', 'return gutter > 0 && gutter < canvasWidth * STACKED_NAMES_GUTTER_SHARE;'],
    ['the names never stack', 'return gutter > 0 && gutter > canvasWidth * STACKED_NAMES_GUTTER_SHARE;', 'return false;'],
    ['the names always stack', 'return gutter > 0 && gutter > canvasWidth * STACKED_NAMES_GUTTER_SHARE;', 'return true;'],
    ['stacked names keep the gutter', 'return { stacked, dataStart: stacked ? 0 : gutter };', 'return { stacked, dataStart: gutter };'],
    ['names beside the marks lose the gutter', 'return { stacked, dataStart: stacked ? 0 : gutter };', 'return { stacked, dataStart: 0 };'],
    ['the gutter is not the longest name\'s', 'const gutter = toolDataStart(names, metrics);\n  const stacked', 'const gutter = toolDataStart(names.slice(-1), metrics);\n  const stacked'],
    ['a stacked row is not taller', 'rowHeight: rowHeight + line,', 'rowHeight,'],
    ['a stacked bar does not go down', 'barTop: top + line,', 'barTop: top,'],
    ['a stacked bar goes down by a different line', 'const line = stacked ? TOOL_NAME_LINE : 0;', 'const line = stacked ? TOOL_NAME_LINE - 1 : 0;'],
    ['the name moves with the bar', 'nameBaseline: top + barHeight / 2 + 4', 'nameBaseline: top + line + barHeight / 2 + 4'],
    ['the name is not centred on the bar beside it', 'nameBaseline: top + barHeight / 2 + 4', 'nameBaseline: top + 4'],
    ['the words keep off a name that is above them', 'return stacked ? margin : metrics.nameX + name.length * metrics.charWidth + clearance;', 'return metrics.nameX + name.length * metrics.charWidth + clearance;'],
    ['the words keep off nothing beside the name', 'return stacked ? margin : metrics.nameX + name.length * metrics.charWidth + clearance;', 'return margin;'],
    ['the clearance is forgotten', 'return stacked ? margin : metrics.nameX + name.length * metrics.charWidth + clearance;', 'return stacked ? margin : metrics.nameX + name.length * metrics.charWidth;'],
  ];
  it('agrees with the cases', () => assert.deepStrictEqual(findings({ toolNamesStacked, toolGutter, toolRowLayout, anchorLabelsMinX }), []));
  for (const [name, from, to] of MUTANTS) {
    it(`notices: ${name}`, async () => {
      assert.ok(source.includes(from), `mutation anchor missing: ${from}`);
      const file = path.join(dir, `mutant-${n++}.ts`);
      // the module imports its neighbours by relative path, so the copy keeps their absolute location
      fs.writeFileSync(file, source.replaceAll("from './", `from '${pathToFileURL(path.join(path.dirname(fileURLToPath(import.meta.url)), '..', 'utils')).href}/`).replace(from, to));
      const mod = await import(pathToFileURL(file).href);
      assert.ok(findings(mod).length > 0, `the mutant "${name}" passed every check`);
    });
  }
});
