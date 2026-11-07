/**
 * The canvas of the Discovery page's chemical-space scatter and where its texts go (T201). Pure: the width of the card, the
 * metrics of the two text sizes and the tick positions come in, numbers go out, so that "no text over another text, a point or the
 * edge of the canvas" is checked without a browser (web/src/tests/scatterLayout.test.mjs).
 *
 * Until T201 the scatter was a fixed 500 x 280 `viewBox` in a `w-full max-w-lg` SVG: the card is narrower than 500 px in every
 * window but 768 px, so the figure shrank (0.896 at 1280 px, 0.683 at 1024, 0.632 at 390, 0.492 at 320) and its ticks (12.33
 * units) and axis titles (14.33) rendered at 11.05 / 12.84 px, 8.42 / 9.79, 7.79 / 9.06 and 6.07 / 7.05 px, under the 12.33 px floor of
 * `AGENTS.md` (8 of 10 texts at 1280 px, all 10 at the others). The fix is the Track's (T197): the canvas is drawn at the width of
 * its card, so ONE UNIT IS ONE CSS PX at every width and a text keeps its size. The T187 fix (text sized `12.33 / scale` in a fixed
 * viewBox) does not suit a plot: its margins hold text that is as big in px at 320 px as at 1280 px, so in a viewBox of 500 units
 * they would take 100 of the 280 at 320 px and leave a plot 82 px high, and a viewBox whose height follows the measured scale can
 * never grow again after it shrank (the feedback trap noted in T197).
 *
 * Every length below is written in CSS px and multiplied by `unitsPerPx` of the metrics (1 at the scale the canvas is drawn at, but
 * read from the browser, never assumed, as `utils/svgText` asks).
 */

import type { SvgTextMetrics } from './svgText.ts';

/** The widest the figure is drawn, in CSS px: the card's `max-w-lg`, the width it always had. On a wider card it is centred, as it was. */
export const SCATTER_MAX_WIDTH = 512;
/** The narrowest canvas: a guard (a hidden card reads 0), under what the axis titles and the plot need; no window reaches it (the card is 246 px at 320 px). */
export const SCATTER_MIN_WIDTH = 200;
/** The figure's height over its width: the 500 x 280 the scatter always had, kept wherever the card is wide enough for the plot to stay as tall. */
export const SCATTER_ASPECT = 280 / 500;
/** The shortest canvas, in CSS px: the base's height at 1024 px, the narrowest card whose plot (height minus the margins, about 135 px) was still readable. */
export const SCATTER_MIN_HEIGHT = 190;

/**
 * The canvas width the EXPORT draws (T202, `utils/exportFrame`): the 500 x 280 viewBox the scatter always had (`scatterCanvasFor(500)` is
 * exactly that: 500 x 280 is on the layout grid), whatever the window the export is taken from. The live canvas is the card's width, up
 * to `SCATTER_MAX_WIDTH`; the file does not follow it.
 */
export const SCATTER_REFERENCE_WIDTH = 500;

/** Browsers lay a box out on a grid of 1/64 CSS px and round its height down to it: a height attribute off the grid is shorter on screen than in the viewBox. */
export const LAYOUT_UNIT_PX = 1 / 64;

/**
 * The canvas `{ width, height }` for an SVG box `boxWidth` CSS px wide (its layout width, `utils/useElementWidth`). The width is the
 * box's rounded DOWN (the drawing then fills the box's width at scale 1 and its height, a px attribute equal to the viewBox's, is
 * what limits it, so the scale is exactly 1), at most `SCATTER_MAX_WIDTH` and at least `SCATTER_MIN_WIDTH`; the height is the aspect
 * ratio of the old figure rounded down to the layout grid (the very height the old figure's box had: the page below does not move),
 * at least `SCATTER_MIN_HEIGHT`. A box not measured yet is the widest.
 */
export function scatterCanvasFor(boxWidth: number | null | undefined): { width: number; height: number } {
  const box =
    boxWidth === null || boxWidth === undefined || !Number.isFinite(boxWidth) || boxWidth <= 0
      ? SCATTER_MAX_WIDTH
      : Math.min(boxWidth, SCATTER_MAX_WIDTH);
  return {
    width: Math.max(SCATTER_MIN_WIDTH, Math.floor(box)),
    height: Math.max(SCATTER_MIN_HEIGHT, Math.floor((box * SCATTER_ASPECT) / LAYOUT_UNIT_PX) * LAYOUT_UNIT_PX),
  };
}

/** Where the ink of a text begins above its baseline (ascenders and capitals), in em, for the sans face of the axis titles. */
export const ASCENT_EM = 0.76;
/** How far the ink of a text goes below its baseline (the `g` and the parentheses of a title), in em. */
export const DESCENT_EM = 0.24;
/** The height of a digit above its baseline, in em: a tick label's ink. */
export const DIGIT_EM = 0.73;
/** The width of a character of an axis title, in em, a little wide (the widest of Inter semi-bold and the system faces): a title is left out when this estimate does not fit. */
export const TITLE_CHAR_EM = 0.6;
/** CSS px between the ink of a text and the canvas's edge. */
export const EDGE_PX = 2;
/** CSS px between the ink of two texts that sit side by side (a tick label and the axis title; two tick labels). */
export const TEXT_GAP_PX = 5;
/**
 * CSS px between an axis and the ink of its tick labels, the least: the gap of T201. A point that sits ON an axis (QED near 0, MW near 0)
 * reaches 10 to 13 px past it, so the scatter draws its labels `axisGapFor(<the biggest point's reach>)` away instead (T211, below).
 */
export const AXIS_GAP_PX = 7;
/** CSS px of clear space between the biggest point's reach and the ink of a tick label. */
export const POINT_LABEL_CLEARANCE_PX = 2;

/**
 * The gap between an axis and the ink of its tick labels, in CSS px, that keeps the labels clear of a point centred on that axis (T211, the
 * user's answer of 2026-11-07, board decision 84: "margin": more room for the labels, not an axis that starts under 0, which would be a
 * statement about the scale). `pointReachPx` is how far the biggest point reaches from its centre as it is drawn when hovered or focused
 * (its grown radius and half its stroke): the point then never covers a label in any state. Never less than `AXIS_GAP_PX`.
 */
export function axisGapFor(pointReachPx: number): number {
  return Math.max(AXIS_GAP_PX, Math.ceil(pointReachPx) + POINT_LABEL_CLEARANCE_PX);
}

/**
 * CSS px between the plot's top or right end and the canvas edge when no point reaches further (a margin the focus ring of the biggest point needs: `pointReach`).
 * The ring's keyline (T200, 2 px beyond the neutral stroke's old reach, which `pointReach` now includes) took the two pixels this left the ring,
 * so the plot's margin, `pointReach + END_MARGIN_PX`, and with it every mark of the scatter at rest, is where it was: the keyline, which is the
 * canvas colour, ends on the canvas's edge.
 */
export const END_MARGIN_PX = 0;
/** The characters of the widest y tick label (`0.0`, `0.5`, `1.0`). */
export const Y_TICK_CHARS = 3;

/** The most intervals the x axis holds at the 200 Da step the scatter always had; a longer axis takes the next coarser 1-2-5 step (500, 1000, 2000, 5000 ...). */
export const MW_MAX_INTERVALS = 10;

/** The tick step, in Da, of an axis that ends at `axisEnd`: the smallest of 200, 500, 1000, 2000, 5000 ... that leaves it at most `MW_MAX_INTERVALS` intervals. */
export function mwTickStep(axisEnd: number): number {
  // an axis that is not a length (NaN, Infinity, 0) has the base step: the loop below would never end for it
  if (!Number.isFinite(axisEnd) || axisEnd <= 0) return 200;
  for (let decade = 100; ; decade *= 10) {
    for (const lead of [2, 5, 10]) {
      if (axisEnd / (lead * decade) <= MW_MAX_INTERVALS) return lead * decade;
    }
  }
}

/**
 * The molecular-weight ticks of an axis that runs from 0 to `axisEnd` Da, from 0 to the last multiple of the step that the axis holds
 * (T211, the first part): every 200 Da, so a 1,450 Da axis has a tick every 200 up to 1,400 and no stretch of it goes without one (until T211 the
 * ticks stopped at 800 Da whatever the axis); an axis of more than 2,000 Da takes the next 1-2-5 step (`mwTickStep`). An 800 Da axis, the shortest
 * the scatter draws, has the five ticks it always had. A tick the labels would crowd is left out by `thinTicks`, not here, and counted.
 */
export function mwTickValues(axisEnd: number): number[] {
  if (!Number.isFinite(axisEnd) || axisEnd <= 0) return [0];
  const step = mwTickStep(axisEnd);
  return Array.from({ length: Math.floor(axisEnd / step) + 1 }, (_, i) => i * step);
}

export interface ScatterPlotArea {
  /** The x of the y axis (MW 0). */
  left: number;
  /** The x of the right end of the x axis. */
  right: number;
  /** The y of QED 1.0. */
  top: number;
  /** The y of the x axis (QED 0). */
  bottom: number;
}

/**
 * The plot's axes inside `canvas`: the margins hold the texts, at the sizes they are drawn in, and the focus ring of the biggest
 * point (`pointReach`, in CSS px, from its centre) at the top and right. Left: the canvas edge, the rotated title (one em), a gap, the
 * widest y tick label, the gap to the axis. Bottom: the gap to the axis, the tick labels' digits, a gap, the title's em, the edge. `axisGap`
 * (CSS px, `axisGapFor`) is the gap between an axis and its tick labels' ink: T211 made it as big as a point centred on the axis reaches.
 */
export function scatterPlotArea(
  canvas: { width: number; height: number },
  tick: SvgTextMetrics,
  title: SvgTextMetrics,
  pointReach: number,
  axisGap: number,
): ScatterPlotArea {
  const u = tick.unitsPerPx;
  const left = EDGE_PX * u + title.fontSize + TEXT_GAP_PX * u + Y_TICK_CHARS * tick.charWidth + axisGap * u;
  const bottomMargin = axisGap * u + DIGIT_EM * tick.fontSize + TEXT_GAP_PX * u + title.fontSize + EDGE_PX * u;
  const endMargin = (pointReach + END_MARGIN_PX) * u;
  return { left, right: canvas.width - endMargin, top: endMargin, bottom: canvas.height - bottomMargin };
}

export interface ScatterTickLabel {
  label: string;
  /** The x of the tick (x axis) or the y of the tick (y axis), in canvas units. */
  at: number;
}

/**
 * The indexes of the ticks whose labels are kept: every `stride`-th one, the smallest stride at which no two kept labels come within
 * `gap` of each other (a regular scale stays regular, as the Track's ruler does). `widths[i]` is the width of label i, centred on
 * `positions[i]`. Every tick when none touches another.
 */
export function thinTicks(positions: ReadonlyArray<number>, widths: ReadonlyArray<number>, gap: number): number[] {
  const all = positions.map((_, i) => i);
  for (let stride = 1; stride < positions.length; stride += 1) {
    const kept = all.filter((i) => i % stride === 0);
    let clear = true;
    for (let k = 1; k < kept.length && clear; k += 1) {
      const a = kept[k - 1];
      const b = kept[k];
      clear = positions[b] - widths[b] / 2 - (positions[a] + widths[a] / 2) >= gap;
    }
    if (clear) return kept;
  }
  return positions.length > 0 ? [0] : [];
}

export interface ScatterTexts {
  /** The x tick labels that have room, each at the baseline `y`. */
  xTicks: Array<{ label: string; x: number; y: number }>;
  /** How many x tick labels were left out because two would have touched, or one would have passed the canvas's edge. */
  xTicksLeftOut: number;
  /** The y tick labels (right-aligned at `x`, baseline `y`). */
  yTicks: Array<{ label: string; x: number; y: number }>;
  /** The x axis title (centred at `x`, baseline `y`), or null when it is wider than the canvas. */
  xTitle: { x: number; y: number } | null;
  /** The y axis title, rotated: its centre `y` along the canvas and the `x` of its baseline; null when it is longer than the canvas is high. */
  yTitle: { x: number; y: number } | null;
}

/**
 * Where each text of the scatter goes. `xLabels` / `yLabels` are the ticks (`at` is the x of an x tick, the y of a y tick). Texts are
 * placed from the ink: x tick digits sit `axisGap` under the axis, the x title `TEXT_GAP_PX` under them, the y tick labels end
 * `axisGap` before the axis (their middle on the tick: half a digit above the baseline), the y title is rotated and its baseline
 * `ASCENT_EM` in from the canvas edge. A tick label that would touch another is dropped (`thinTicks`), a title wider than the canvas is
 * left out, the x title moves right of the y title when a canvas that narrow would put one over the other; nothing is shrunk.
 */
export function placeScatterTexts(
  canvas: { width: number; height: number },
  plot: ScatterPlotArea,
  tick: SvgTextMetrics,
  title: SvgTextMetrics,
  xLabels: ReadonlyArray<ScatterTickLabel>,
  yLabels: ReadonlyArray<ScatterTickLabel>,
  axisGap: number,
): ScatterTexts {
  const u = tick.unitsPerPx;
  const xBaseline = plot.bottom + axisGap * u + DIGIT_EM * tick.fontSize;
  const widthOf = (label: string): number => Array.from(label).length * tick.charWidth;
  // A label whose ink would pass the canvas's edge (the last tick of a long axis: "100000" is wider than the plot's right margin) is left out and
  // counted with the ones thinned; so are the labels that would touch (`thinTicks`).
  const edgeClear = EDGE_PX * u;
  const fitting = xLabels.filter((t) => t.at - widthOf(t.label) / 2 >= edgeClear && t.at + widthOf(t.label) / 2 <= canvas.width - edgeClear);
  const kept = thinTicks(
    fitting.map((t) => t.at),
    fitting.map((t) => widthOf(t.label)),
    TEXT_GAP_PX * u,
  );
  const titleWidth = (text: string): number => Array.from(text).length * TITLE_CHAR_EM * title.fontSize;
  const xTitleWidth = titleWidth('Molecular Weight (Da)');
  const yTitleLength = titleWidth('Drug-Likeness (QED)');
  const edge = EDGE_PX * u;
  const xTitleBaseline = xBaseline + TEXT_GAP_PX * u + ASCENT_EM * title.fontSize;
  const yTitle =
    yTitleLength <= canvas.height - 2 * edge ? { x: edge + ASCENT_EM * title.fontSize, y: canvas.height / 2 } : null;
  // The x title is centred on the canvas, as it always was; in a canvas so narrow that this puts it over the end of the y title (the
  // two share the bottom left corner) it moves right of that title, and it is left out when it then does not fit.
  let centre = canvas.width / 2;
  if (yTitle && yTitle.y + yTitleLength / 2 > xTitleBaseline - ASCENT_EM * title.fontSize) {
    centre = Math.max(centre, edge + title.fontSize + TEXT_GAP_PX * u + xTitleWidth / 2);
  }
  const xTitle =
    centre - xTitleWidth / 2 >= edge && centre + xTitleWidth / 2 <= canvas.width - edge ? { x: centre, y: xTitleBaseline } : null;
  return {
    xTicks: kept.map((i) => ({ label: fitting[i].label, x: fitting[i].at, y: xBaseline })),
    xTicksLeftOut: xLabels.length - kept.length,
    yTicks: yLabels.map((t) => ({ label: t.label, x: plot.left - axisGap * u, y: t.at + (DIGIT_EM * tick.fontSize) / 2 })),
    xTitle,
    yTitle,
  };
}

/**
 * Where the hover card of a point goes (T210). The card is an `absolute` box of the scatter's card, so its `left` / `top` are in the card's
 * padding box, in CSS px, and the point's centre and radius in that box are read from the screen when the pointer arrives (the point's own
 * box, the figure's scale): until T210 the card was placed at the point's DRAWING UNITS, which are the SVG's, not the card's (the SVG
 * sits 20 px of padding, a header and a wrapper below the card's top edge), so it appeared 38 to 71 px away from its point.
 *
 * The card is centred on the point and kept inside the card: `left` is clamped to [0, card width - popover width] (a popover wider than the
 * card starts at its left edge), and the vertical side is above the point when it fits there (its bottom `gap` px above the grown
 * point), else below it, else the side that leaves less of it outside, clamped. `radius` is the point as it is drawn while hovered or
 * focused (the grown radius), so the card never covers the point it names. Pure: sizes in, numbers out.
 */
export const POPOVER_GAP_PX = 6;

export interface PopoverPlacement {
  /** The popover's left edge in the card's padding box, CSS px. */
  left: number;
  /** The popover's top edge in the card's padding box, CSS px. */
  top: number;
  /** Which side of the point it is on. */
  side: 'above' | 'below';
}

export function placePopover(
  point: { x: number; y: number; radius: number },
  popover: { width: number; height: number },
  card: { width: number; height: number },
  gap: number = POPOVER_GAP_PX,
): PopoverPlacement {
  const left = Math.min(Math.max(point.x - popover.width / 2, 0), Math.max(0, card.width - popover.width));
  const aboveTop = point.y - point.radius - gap - popover.height;
  const belowTop = point.y + point.radius + gap;
  const aboveOut = Math.max(0, -aboveTop);
  const belowOut = Math.max(0, belowTop + popover.height - card.height);
  const side: PopoverPlacement['side'] = aboveOut === 0 || (belowOut !== 0 && aboveOut <= belowOut) ? 'above' : 'below';
  const top = Math.min(Math.max(side === 'above' ? aboveTop : belowTop, 0), Math.max(0, card.height - popover.height));
  return { left: Math.round(left), top: Math.round(top), side };
}
