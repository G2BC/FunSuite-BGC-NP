// T201: the canvas of the chemical-space scatter and where its texts go, as pure functions (the card's width and the text sizes in,
// numbers out), so that "no text over another text, over an axis or past the canvas's edge, at 12.33 px or more" is checked without
// a browser. The numbers below are the ones the demo sample's Discovery page had when the card was written (headless Chrome 154,
// widths 1280 / 1024 / 768 / 390 / 320 px: the SVG box was 448.16 / 341.5 / 512 / 316 / 246 px wide).
import { describe, it, after } from 'node:test';
import assert from 'node:assert';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

import {
  ASCENT_EM,
  AXIS_GAP_PX,
  DIGIT_EM,
  EDGE_PX,
  END_MARGIN_PX,
  POPOVER_GAP_PX,
  SCATTER_ASPECT,
  SCATTER_MAX_WIDTH,
  SCATTER_MIN_HEIGHT,
  SCATTER_MIN_WIDTH,
  TEXT_GAP_PX,
  TITLE_CHAR_EM,
  Y_TICK_CHARS,
  placePopover,
  placeScatterTexts,
  scatterCanvasFor,
  scatterPlotArea,
  thinTicks,
} from '../utils/scatterLayout.ts';
import { FOCUS_RING_HALF_WIDTH_PX } from '../utils/selectedStroke.ts';
import { renderedTextPx, svgTextMetrics } from '../utils/svgText.ts';

const close = (a, b, message, tolerance = 1e-9) => assert.ok(Math.abs(a - b) < tolerance, `${message}: ${a} vs ${b}`);

// The focus ring of the biggest point: radius 10 x 1.3 + 5 + half its widest stroke, the halo (T200: 5 px neutral stroke + 1 px each side).
const REACH = 10 * 1.3 + 5 + FOCUS_RING_HALF_WIDTH_PX;
const TICK_PX = 12.33;
const TITLE_PX = 14.33;
const X_TICK_VALUES = [0, 200, 400, 600, 800];
const Y_TICK_VALUES = [0, 0.5, 1.0];
// The widths of the SVG box the card gave the figure on the demo, and others across the range.
const BOXES = [246, 288, 316, 341.5, 392.5, 448.16, 512, 700];

function generator(seed) {
  let state = seed >>> 0;
  return () => {
    state = (state * 1664525 + 1013904223) >>> 0;
    return state / 2 ** 32;
  };
}

/** The whole layout of a scatter on `canvas` at measured `scale`, for an axis that ends at `maxMw`. */
function layoutOf(canvas, scale, maxMw) {
  const tick = svgTextMetrics(scale, TICK_PX);
  const title = svgTextMetrics(scale, TITLE_PX);
  const plot = scatterPlotArea(canvas, tick, title, REACH);
  const xScale = (mw) => plot.left + (mw / maxMw) * (plot.right - plot.left);
  const yScale = (qed) => plot.bottom - qed * (plot.bottom - plot.top);
  const texts = placeScatterTexts(
    canvas,
    plot,
    tick,
    title,
    X_TICK_VALUES.map((mw) => ({ label: String(mw), at: xScale(mw) })),
    Y_TICK_VALUES.map((qed) => ({ label: qed.toFixed(1), at: yScale(qed) })),
  );
  return { tick, title, plot, texts, xScale, yScale };
}

/** The ink boxes of every text of a layout, in canvas units: `{ x1, x2, y1, y2 }`. */
function inkBoxes({ tick, title, texts }) {
  const boxes = [];
  for (const t of texts.xTicks) {
    const w = Array.from(t.label).length * tick.charWidth;
    boxes.push({ name: `x tick ${t.label}`, x1: t.x - w / 2, x2: t.x + w / 2, y1: t.y - DIGIT_EM * tick.fontSize, y2: t.y });
  }
  for (const t of texts.yTicks) {
    const w = Array.from(t.label).length * tick.charWidth;
    boxes.push({ name: `y tick ${t.label}`, x1: t.x - w, x2: t.x, y1: t.y - DIGIT_EM * tick.fontSize, y2: t.y });
  }
  if (texts.xTitle) {
    const w = 'Molecular Weight (Da)'.length * TITLE_CHAR_EM * title.fontSize;
    boxes.push({ name: 'x title', x1: texts.xTitle.x - w / 2, x2: texts.xTitle.x + w / 2, y1: texts.xTitle.y - ASCENT_EM * title.fontSize, y2: texts.xTitle.y + (1 - ASCENT_EM) * title.fontSize });
  }
  if (texts.yTitle) {
    const l = 'Drug-Likeness (QED)'.length * TITLE_CHAR_EM * title.fontSize;
    boxes.push({ name: 'y title', x1: texts.yTitle.x - ASCENT_EM * title.fontSize, x2: texts.yTitle.x + (1 - ASCENT_EM) * title.fontSize, y1: texts.yTitle.y - l / 2, y2: texts.yTitle.y + l / 2 });
  }
  return boxes;
}

const overlap = (a, b) => a.x1 < b.x2 && b.x1 < a.x2 && a.y1 < b.y2 && b.y1 < a.y2;

describe('the width and height the scatter is drawn at (T201)', () => {
  it('is the box of the card rounded down, so the drawing fills it at scale 1: the demo\'s five widths', () => {
    // [window, svg box width] measured on the base build: the figure's box, which the new canvas fills
    const cases = [
      [1280, 448.16, 448],
      [1024, 341.5, 341],
      [768, 512, 512],
      [390, 316, 316],
      [320, 246, 246],
    ];
    for (const [window, box, width] of cases) assert.strictEqual(scatterCanvasFor(box).width, width, `${window} px`);
  });

  it('keeps the old figure\'s aspect ratio, 500 x 280, wherever the plot stays tall enough: 1280, 1024 and 768 px give the base\'s own box', () => {
    close(SCATTER_ASPECT, 0.56, 'the old figure was 500 x 280');
    // the SVG box heights of the base build at those widths (full precision, 1/64 px layout grid): 250.953125, 191.234375 and 286.71875
    assert.strictEqual(scatterCanvasFor(448.15625).height, 250.953125, '1280 px');
    assert.strictEqual(scatterCanvasFor(341.5).height, 191.234375, '1024 px');
    assert.strictEqual(scatterCanvasFor(512).height, 286.71875, '768 px');
  });

  it('is on the layout grid of 1/64 px, so the box is exactly as high as the viewBox and the scale is exactly 1, not 0.99994', () => {
    const next = generator(64);
    for (let i = 0; i < 300; i += 1) {
      const { height } = scatterCanvasFor(240 + next() * 272);
      assert.strictEqual(height * 64, Math.round(height * 64), `${height} is a multiple of 1/64`);
    }
  });

  it('is never shorter than SCATTER_MIN_HEIGHT: the base was 177 px high at 390 px and 138 px at 320 px, which left no plot once the margins hold 12.33 px texts', () => {
    assert.strictEqual(SCATTER_MIN_HEIGHT, 190);
    assert.strictEqual(scatterCanvasFor(316).height, 190);
    assert.strictEqual(scatterCanvasFor(246).height, 190);
    for (const box of BOXES) assert.ok(scatterCanvasFor(box).height >= SCATTER_MIN_HEIGHT);
  });

  it('never exceeds the card\'s max-w-lg, and a wider card is the widest canvas (centred, as before)', () => {
    assert.strictEqual(SCATTER_MAX_WIDTH, 512);
    for (const box of [512, 513, 700, 5000]) assert.deepStrictEqual(scatterCanvasFor(box), { width: 512, height: 286.71875 });
  });

  it('is the widest canvas for a box not measured yet, and at least SCATTER_MIN_WIDTH for a box that reads nothing', () => {
    for (const box of [null, undefined, 0, -3, Number.NaN, Infinity]) assert.strictEqual(scatterCanvasFor(box).width, SCATTER_MAX_WIDTH, String(box));
    assert.strictEqual(scatterCanvasFor(40).width, SCATTER_MIN_WIDTH, 'a box of 40 px is read as the guard width');
    assert.strictEqual(scatterCanvasFor(SCATTER_MIN_WIDTH).width, SCATTER_MIN_WIDTH);
  });

  it('gives a width the SVG can be exactly as wide as, so the scale is 1: the width is never more than the box', () => {
    const next = generator(2024);
    for (let i = 0; i < 400; i += 1) {
      const box = 200 + next() * 312;
      const { width, height } = scatterCanvasFor(box);
      assert.ok(width <= box + 1e-9 && width > box - 1, `${box} -> ${width}`);
      assert.ok(height >= SCATTER_MIN_HEIGHT);
    }
  });
});

describe('the plot area the texts are given room for (T201)', () => {
  it('is the base\'s margins in CSS px at the sizes the texts are drawn in: about 50 on the left, 37 at the bottom, 22.5 at the top and the right', () => {
    const canvas = scatterCanvasFor(448.16);
    const tick = svgTextMetrics(1, TICK_PX);
    const title = svgTextMetrics(1, TITLE_PX);
    const plot = scatterPlotArea(canvas, tick, title, REACH);
    // left: the edge, the rotated title (one em), a gap, three digits at 0.6 em, the gap to the axis
    close(plot.left, EDGE_PX + 14.33 + TEXT_GAP_PX + Y_TICK_CHARS * 12.33 * 0.6 + AXIS_GAP_PX, 'left margin', 1e-9);
    close(plot.left, 50.524, 'left margin in px', 0.001);
    // bottom: the gap to the axis, a digit, a gap, the title's em, the edge
    close(canvas.height - plot.bottom, AXIS_GAP_PX + DIGIT_EM * 12.33 + TEXT_GAP_PX + 14.33 + EDGE_PX, 'bottom margin', 1e-9);
    // top and right: the focus ring of the biggest point and a gap. The ring's halo (T200) is 1 px wider than the ring the margin was made
    // for (20.5 + 2) and END_MARGIN_PX took that pixel, so the margin is the same 22.5 px: nothing of the scatter moves at rest.
    close(plot.top, REACH + END_MARGIN_PX, 'top margin', 1e-9);
    close(canvas.width - plot.right, REACH + END_MARGIN_PX, 'right margin', 1e-9);
    close(plot.top, 22.5, 'top margin in px (as before the halo)', 1e-9);
    close(canvas.width - plot.right, 22.5, 'right margin in px (as before the halo)', 1e-9);
    assert.ok(plot.right > plot.left && plot.bottom > plot.top, 'a plot with room');
  });

  it('leaves a plot at least 130 px high and 150 px wide in the narrowest card (246 x 190 at 320 px)', () => {
    const canvas = scatterCanvasFor(246);
    const plot = scatterPlotArea(canvas, svgTextMetrics(1, TICK_PX), svgTextMetrics(1, TITLE_PX), REACH);
    assert.ok(plot.bottom - plot.top >= 130, `plot height ${plot.bottom - plot.top}`);
    assert.ok(plot.right - plot.left >= 150, `plot width ${plot.right - plot.left}`);
  });

  it('holds the focus ring of the biggest point at the top and right of the plot (QED 1.0 at the end of the axis)', () => {
    const canvas = scatterCanvasFor(316);
    const plot = scatterPlotArea(canvas, svgTextMetrics(1, TICK_PX), svgTextMetrics(1, TITLE_PX), REACH);
    assert.ok(plot.top - REACH >= 0, 'the ring of a point at QED 1.0 is inside the canvas');
    assert.ok(plot.right + REACH <= canvas.width, 'the ring of a point at the end of the axis is inside the canvas');
  });
});

describe('thinning the tick labels that would touch (T201)', () => {
  const widths = (n, w) => Array.from({ length: n }, () => w);

  it('keeps every tick when none touches another', () => {
    assert.deepStrictEqual(thinTicks([0, 50, 100, 150], widths(4, 22), 5), [0, 1, 2, 3]);
  });

  it('keeps every second tick, then every third, when the labels come within the gap: a regular scale stays regular', () => {
    assert.deepStrictEqual(thinTicks([0, 20, 40, 60, 80], widths(5, 22), 5), [0, 2, 4], 'stride 2 clears');
    assert.deepStrictEqual(thinTicks([0, 10, 20, 30, 40, 50, 60], widths(7, 22), 5), [0, 3, 6], 'stride 3 clears');
  });

  it('keeps the first tick alone when even the two ends touch, and nothing for no tick', () => {
    assert.deepStrictEqual(thinTicks([0, 5, 10, 15, 20], widths(5, 22), 5), [0]);
    assert.deepStrictEqual(thinTicks([], [], 5), []);
    assert.deepStrictEqual(thinTicks([40], [22], 5), [0], 'a lone tick is kept');
  });

  it('measures the gap between the boxes, not between the centres', () => {
    // centres 27 apart with 22 wide labels: a gap of 5, exactly enough; 26 apart is 4, not enough
    assert.deepStrictEqual(thinTicks([0, 27], [22, 22], 5), [0, 1]);
    assert.deepStrictEqual(thinTicks([0, 26], [22, 22], 5), [0]);
    // labels of different widths: the box of the wider one counts
    assert.deepStrictEqual(thinTicks([0, 30], [22, 30], 5), [0], 'half 11 + half 15 = 26, the gap is 4');
  });
});

describe('where each text goes: none over another text, an axis or the canvas edge, at every width, at 12.33 px and more (T201)', () => {
  it('the demo\'s five widths: every x tick and both titles are placed, and nothing touches', () => {
    for (const box of [448.16, 341.5, 512, 316, 246]) {
      const canvas = scatterCanvasFor(box);
      const layout = layoutOf(canvas, 1, 800);
      assert.strictEqual(layout.texts.xTicks.length, 5, `${box}: the five x ticks`);
      assert.strictEqual(layout.texts.xTicksLeftOut, 0);
      assert.strictEqual(layout.texts.yTicks.length, 3);
      assert.ok(layout.texts.xTitle && layout.texts.yTitle, `${box}: both titles`);
    }
  });

  it('puts the texts where the base put them, in px: tick digits 7 px under the axis, y labels 7 px before it, titles at the edges', () => {
    const canvas = scatterCanvasFor(448.16);
    const { plot, texts, tick, title } = layoutOf(canvas, 1, 800);
    close(texts.xTicks[0].y, plot.bottom + 7 + 0.73 * 12.33, 'the digits of an x tick start 7 px under the axis');
    close(texts.yTicks[0].x, plot.left - 7, 'a y label ends 7 px before the axis');
    close(texts.yTicks[0].y, plot.bottom + (0.73 * 12.33) / 2, 'the middle of the digits is on the tick (QED 0)');
    close(texts.xTitle.x, canvas.width / 2, 'the x title is centred on the canvas, as before');
    close(texts.yTitle.y, canvas.height / 2, 'the y title is centred on the canvas\'s height, as before');
    close(texts.yTitle.x, 2 + 0.76 * 14.33, 'its baseline is 2 px + its ascent in from the edge');
    assert.ok(Math.abs(tick.fontSize - 12.33) < 1e-9 && Math.abs(title.fontSize - 14.33) < 1e-9);
  });

  it('never overlaps two texts, an axis or the canvas edge, over every width of the card, every axis end and every scale (random)', () => {
    const next = generator(7);
    let layouts = 0;
    for (let i = 0; i < 1500; i += 1) {
      const box = SCATTER_MIN_WIDTH + next() * (SCATTER_MAX_WIDTH + 40 - SCATTER_MIN_WIDTH);
      const scale = [1, 1, 1, 0.9999, 0.8, 1.25][Math.floor(next() * 6)];
      const maxMw = [800, 800, 900, 1200, 1450, 2500, 12000][Math.floor(next() * 7)];
      // the canvas is in drawing units: a figure drawn at `scale` shows `canvas x scale` px
      const canvas = scatterCanvasFor(box);
      const scaled = { width: canvas.width / scale, height: canvas.height / scale };
      const layout = layoutOf(scaled, scale, maxMw);
      const boxes = inkBoxes(layout);
      layouts += 1;
      for (let a = 0; a < boxes.length; a += 1) {
        const b = boxes[a];
        const e = (EDGE_PX - 1e-9) / scale;
        assert.ok(b.x1 >= e - 1e-6 && b.x2 <= scaled.width - e + 1e-6 && b.y1 >= e - 1e-6 && b.y2 <= scaled.height - e + 1e-6, `${b.name} inside the canvas (box ${box}, scale ${scale}, max ${maxMw})`);
        for (let c = a + 1; c < boxes.length; c += 1) assert.ok(!overlap(b, boxes[c]), `${b.name} over ${boxes[c].name} (box ${box}, scale ${scale}, max ${maxMw})`);
        // no text over the axes: the y axis is the line x = plot.left from plot.top to plot.bottom, the x axis y = plot.bottom
        const yAxis = { x1: layout.plot.left - 0.5, x2: layout.plot.left + 0.5, y1: layout.plot.top, y2: layout.plot.bottom };
        const xAxis = { x1: layout.plot.left, x2: layout.plot.right, y1: layout.plot.bottom - 0.5, y2: layout.plot.bottom + 0.5 };
        assert.ok(!overlap(b, yAxis), `${b.name} over the y axis`);
        assert.ok(!overlap(b, xAxis), `${b.name} over the x axis`);
        // nor inside the plot: every text lies in the margins
        assert.ok(b.x2 <= layout.plot.left + 1e-6 || b.y1 >= layout.plot.bottom - 1e-6, `${b.name} is outside the plot`);
      }
    }
    assert.strictEqual(layouts, 1500);
  });

  it('leaves out the tick labels that would touch, never draws them over each other, and counts them: an axis ending at 1450 Da at 320 px', () => {
    const canvas = scatterCanvasFor(246);
    const wide = layoutOf(canvas, 1, 800);
    assert.strictEqual(wide.texts.xTicksLeftOut, 0, 'a 800 Da axis: 41 px between ticks, labels 22 px wide');
    const long = layoutOf(canvas, 1, 1450);
    assert.ok(long.texts.xTicksLeftOut > 0, 'a 1450 Da axis in 173 px: 24 px between ticks');
    assert.strictEqual(long.texts.xTicks.length + long.texts.xTicksLeftOut, 5, 'kept and left out are the five ticks');
    assert.deepStrictEqual(long.texts.xTicks.map((t) => t.label), ['0', '400', '800'], 'every second tick: the scale stays regular');
    const huge = layoutOf(canvas, 1, 100000);
    assert.deepStrictEqual(huge.texts.xTicks.map((t) => t.label), ['0'], 'when no two labels fit only the origin is kept');
    assert.strictEqual(huge.texts.xTicksLeftOut, 4);
  });

  it('leaves a title out when it is wider than the canvas (never shrunk), and keeps both in every canvas a window can give', () => {
    for (const box of BOXES) {
      const layout = layoutOf(scatterCanvasFor(box), 1, 800);
      assert.ok(layout.texts.xTitle && layout.texts.yTitle, `both titles at ${box}`);
    }
    // 21 characters x 0.6 em x 14.33 px = 180.6 px: it does not fit a 150 px canvas
    const tight = layoutOf({ width: 150, height: 190 }, 1, 800);
    assert.strictEqual(tight.texts.xTitle, null);
    assert.ok(tight.texts.yTitle, 'the y title is 163 px long and the canvas 190 px high');
    const short = layoutOf({ width: 300, height: 150 }, 1, 800);
    assert.ok(short.texts.xTitle);
    assert.strictEqual(short.texts.yTitle, null, 'a canvas 150 px high cannot hold a 163 px title');
  });

  it('moves the x title right of the y title in a canvas so narrow that centring it would put one over the other (209 px: no window reaches it)', () => {
    const canvas = { width: 209, height: 190 };
    const layout = layoutOf(canvas, 1, 800);
    assert.ok(layout.texts.xTitle && layout.texts.yTitle, 'both titles still fit');
    assert.ok(layout.texts.xTitle.x > canvas.width / 2, 'the x title left its centre');
    const [x, y] = [inkBoxes(layout).find((b) => b.name === 'x title'), inkBoxes(layout).find((b) => b.name === 'y title')];
    assert.ok(!overlap(x, y), 'and no longer touches the y title');
    assert.ok(x.x2 <= canvas.width - EDGE_PX, 'nor the canvas edge');
    // where the canvas is a window's card (246 px and up) the title is centred, as it always was
    for (const width of [246, 316, 448, 512]) {
      const wide = layoutOf({ width, height: 190 }, 1, 800);
      close(wide.texts.xTitle.x, width / 2, `centred at ${width}`);
    }
  });

  it('draws the same px layout at any scale: lengths are CSS px written in units and turned back by the measured scale', () => {
    for (const scale of [0.5, 0.8, 1, 1.5, 2]) {
      const canvasPx = scatterCanvasFor(316);
      const canvas = { width: canvasPx.width / scale, height: canvasPx.height / scale };
      const layout = layoutOf(canvas, scale, 800);
      const reference = layoutOf(canvasPx, 1, 800);
      close(layout.plot.left * scale, reference.plot.left, `plot left at ${scale}`, 1e-9);
      close((canvas.height - layout.plot.bottom) * scale, canvasPx.height - reference.plot.bottom, `bottom margin at ${scale}`, 1e-9);
      close(layout.texts.xTicks[1].x * scale, reference.texts.xTicks[1].x, `a tick's x at ${scale}`, 1e-9);
      close(layout.texts.xTitle.y * scale, reference.texts.xTitle.y, `the x title's baseline at ${scale}`, 1e-9);
      close(renderedTextPx(layout.tick.fontSize, scale), 12.33, `ticks at ${scale}`);
      close(renderedTextPx(layout.title.fontSize, scale), 14.33, `titles at ${scale}`);
    }
  });

  it('draws the ticks at 12.33 px and the titles at 14.33 px, the floor and the band AGENTS.md asks for, at every scale', () => {
    for (const scale of [0.2, 0.492, 0.683, 0.896, 1, 1.024, 3]) {
      assert.ok(renderedTextPx(svgTextMetrics(scale, TICK_PX).fontSize, scale) >= 12.33 - 1e-9);
      const title = renderedTextPx(svgTextMetrics(scale, TITLE_PX).fontSize, scale);
      assert.ok(title >= 14.33 - 1e-9 && title <= 15.33, `a title of ${title} px`);
    }
  });
});

// ---- T210: where the hover card of a point goes ------------------------------------------------------------------------------
// Measured on the base (demo report, hover on BGC_006, headless Chrome 154): the card's bottom edge was 71 px above the point at 1280 px and
// 38 px at 390 px, because `left` / `top` were the point's drawing units in the scatter card's px. The card is 223 x 102 px.

const POPOVER = { width: 223, height: 102 };
const CARD = { width: 446, height: 380 };
const place = (point, popover = POPOVER, card = CARD, fn = placePopover) => fn(point, popover, card);

describe('where the hover card of a point goes (T210)', () => {
  it('centres the card on the point, its bottom edge POPOVER_GAP_PX above the grown point', () => {
    const at = place({ x: 223, y: 200, radius: 13 });
    assert.deepStrictEqual(at, { left: 112, top: 200 - 13 - POPOVER_GAP_PX - 102, side: 'above' });
    assert.strictEqual(POPOVER_GAP_PX, 6);
    // the card's bottom edge (top + height) is exactly gap + radius above the point's centre
    assert.strictEqual(at.top + POPOVER.height, 200 - 13 - POPOVER_GAP_PX);
  });

  it('keeps the card inside the scatter card sideways: a point near either end, and a card wider than the card it sits in', () => {
    assert.strictEqual(place({ x: 10, y: 250, radius: 8 }).left, 0);
    assert.strictEqual(place({ x: 440, y: 250, radius: 8 }).left, CARD.width - POPOVER.width);
    // 320 px window: the scatter card is 288 px wide, and the point of 800 Da is about 40 px from its right edge
    const narrow = { width: 288, height: 380 };
    assert.strictEqual(place({ x: 248, y: 250, radius: 8 }, POPOVER, narrow).left, 288 - 223);
    // a card wider than the card it sits in starts at the left edge (it overflows on the right, never the left)
    assert.strictEqual(place({ x: 100, y: 250, radius: 8 }, { width: 300, height: 102 }, { width: 288, height: 380 }).left, 0);
  });

  it('goes below the point when there is no room above, and the card never covers the point it names', () => {
    const at = place({ x: 223, y: 70, radius: 13 });
    assert.deepStrictEqual(at, { left: 112, top: 70 + 13 + POPOVER_GAP_PX, side: 'below' });
    // a point just low enough to fit above keeps the card above, flush with the card's top edge
    const flush = place({ x: 223, y: 102 + POPOVER_GAP_PX + 13, radius: 13 });
    assert.deepStrictEqual([flush.top, flush.side], [0, 'above']);
  });

  it('with no room on either side takes the side that leaves less outside, and stays inside the card', () => {
    const short = { width: 446, height: 150 };
    const up = place({ x: 223, y: 90, radius: 13 }, POPOVER, short); // above overflows by 29, below by 59
    assert.strictEqual(up.side, 'above');
    assert.strictEqual(up.top, 0);
    const down = place({ x: 223, y: 70, radius: 13 }, POPOVER, short); // above overflows by 51, below by 41
    assert.strictEqual(down.side, 'below');
    assert.strictEqual(down.top, 150 - 102);
    // a tie goes above
    assert.strictEqual(place({ x: 223, y: 75, radius: 0 }, { width: 100, height: 100 }, { width: 446, height: 150 }).side, 'above');
  });

  it('puts the card inside the scatter card and clear of the point whenever one side has room, over random points, sizes and cards', () => {
    let seed = 20261107;
    const random = () => ((seed = (seed * 1664525 + 1013904223) % 4294967296) / 4294967296);
    let fitting = 0;
    for (let n = 0; n < 4000; n += 1) {
      const card = { width: 246 + random() * 300, height: 300 + random() * 150 };
      const popover = { width: 150 + random() * 120, height: 80 + random() * 60 };
      const point = { x: random() * card.width, y: 40 + random() * (card.height - 80), radius: 5 + random() * 8 };
      const at = placePopover(point, popover, card);
      assert.ok(at.left >= 0 && at.top >= 0, `inside the card at the top and left: ${JSON.stringify([point, at])}`);
      assert.ok(at.top + popover.height <= card.height + 0.5, `inside the card at the bottom: ${JSON.stringify([point, at])}`);
      if (popover.width <= card.width) assert.ok(at.left + popover.width <= card.width + 0.5, `inside the card at the right: ${JSON.stringify([point, at])}`);
      const roomAbove = point.y - point.radius - POPOVER_GAP_PX >= popover.height;
      const roomBelow = point.y + point.radius + POPOVER_GAP_PX + popover.height <= card.height;
      if (roomAbove || roomBelow) {
        fitting += 1;
        const overPoint = at.top < point.y + point.radius && at.top + popover.height > point.y - point.radius && at.left < point.x + point.radius && at.left + popover.width > point.x - point.radius;
        assert.ok(!overPoint, `the card covers its point: ${JSON.stringify([point, at])}`);
        assert.strictEqual(at.side, roomAbove ? 'above' : 'below');
      }
    }
    assert.ok(fitting > 3000, 'most random cases have room on one side');
  });

  it('is whole pixels (no blurred text) and depends on nothing but its arguments', () => {
    const at = place({ x: 100.4, y: 233.7, radius: 12.6 });
    assert.ok(Number.isInteger(at.left) && Number.isInteger(at.top));
    assert.deepStrictEqual(place({ x: 100.4, y: 233.7, radius: 12.6 }), at);
  });
});

describe('The battery can fail: mutated copies of utils/scatterLayout.ts place the card elsewhere (T210)', () => {
  const here = path.dirname(fileURLToPath(import.meta.url));
  const source = fs.readFileSync(path.join(here, '..', 'utils', 'scatterLayout.ts'), 'utf-8');
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'funsuite-scatter-layout-'));
  after(() => fs.rmSync(dir, { recursive: true, force: true }));
  let n = 0;
  const load = async (from, to) => {
    assert.ok(source.includes(from), `mutation anchor missing: ${from} (utils/scatterLayout.ts no longer has this shape)`);
    const file = path.join(dir, `mutant-${n++}.ts`);
    fs.writeFileSync(file, source.replace(from, to));
    return import(pathToFileURL(file).href);
  };
  /** What the battery above expects of a copy of `placePopover`: the list of what it got wrong. */
  function battery(fn) {
    const wrong = [];
    const eq = (name, actual, expected) => {
      if (JSON.stringify(actual) !== JSON.stringify(expected)) wrong.push(`${name}: ${JSON.stringify(actual)}`);
    };
    eq('centred above', fn({ x: 223, y: 200, radius: 13 }, POPOVER, CARD), { left: 112, top: 79, side: 'above' });
    eq('left end', fn({ x: 10, y: 250, radius: 8 }, POPOVER, CARD).left, 0);
    eq('right end', fn({ x: 440, y: 250, radius: 8 }, POPOVER, CARD).left, 223);
    eq('wider than the card', fn({ x: 100, y: 250, radius: 8 }, { width: 300, height: 102 }, { width: 288, height: 380 }).left, 0);
    eq('below', fn({ x: 223, y: 70, radius: 13 }, POPOVER, CARD), { left: 112, top: 89, side: 'below' });
    eq('flush above', fn({ x: 223, y: 121, radius: 13 }, POPOVER, CARD), { left: 112, top: 0, side: 'above' });
    eq('neither fits, above is nearer', fn({ x: 223, y: 90, radius: 13 }, POPOVER, { width: 446, height: 150 }), { left: 112, top: 0, side: 'above' });
    eq('neither fits, below is nearer', fn({ x: 223, y: 70, radius: 13 }, POPOVER, { width: 446, height: 150 }), { left: 112, top: 48, side: 'below' });
    eq('tie', fn({ x: 223, y: 75, radius: 0 }, { width: 100, height: 100 }, { width: 446, height: 150 }).side, 'above');
    eq('rounded', fn({ x: 100.4, y: 233.7, radius: 12.6 }, POPOVER, CARD), { left: 0, top: 113, side: 'above' });
    return wrong;
  }
  it('passes its own battery', () => assert.deepStrictEqual(battery(placePopover), []));
  const MUTANTS = [
    ['the card is not centred on the point', 'point.x - popover.width / 2', 'point.x'],
    ['the card is not kept inside on the left', 'Math.max(point.x - popover.width / 2, 0)', '(point.x - popover.width / 2)'],
    ['the card is not kept inside on the right', 'Math.max(0, card.width - popover.width)', 'card.width'],
    ['a wider card pushes the left edge negative', 'Math.max(0, card.width - popover.width)', '(card.width - popover.width)'],
    ['the gap is lost', 'point.y - point.radius - gap - popover.height', 'point.y - point.radius - popover.height'],
    ['the grown point is not cleared', 'point.y - point.radius - gap - popover.height', 'point.y - gap - popover.height'],
    ['below the point it is not cleared', 'point.y + point.radius + gap;', 'point.y + gap;'],
    ['it never flips below', "aboveOut === 0 || (belowOut !== 0 && aboveOut <= belowOut) ? 'above' : 'below'", "'above'"],
    ['it flips below whenever it can', "aboveOut === 0 || (belowOut !== 0 && aboveOut <= belowOut) ? 'above' : 'below'", "belowOut === 0 ? 'below' : 'above'"],
    ['it picks the side that leaves more outside', 'aboveOut <= belowOut', 'aboveOut >= belowOut'],
    ['a tie goes below', 'aboveOut <= belowOut', 'aboveOut < belowOut'],
    ['it is not clamped to the card at the bottom', 'Math.max(0, card.height - popover.height)', 'card.height'],
    ['it is not clamped to the card at the top', "Math.max(side === 'above' ? aboveTop : belowTop, 0)", "(side === 'above' ? aboveTop : belowTop)"],
    ['it is not rounded', 'return { left: Math.round(left), top: Math.round(top), side };', 'return { left, top, side };'],
    ['the gap default moves', 'export const POPOVER_GAP_PX = 6;', 'export const POPOVER_GAP_PX = 0;'],
  ];
  for (const [name, from, to] of MUTANTS) {
    it(`fails when ${name}`, async () => {
      const mutant = await load(from, to);
      let noticed;
      try {
        noticed = battery(mutant.placePopover).length > 0;
      } catch {
        noticed = true;
      }
      assert.ok(noticed, `the battery did not notice: ${name}`);
    });
  }
});
