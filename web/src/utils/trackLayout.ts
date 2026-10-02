// Where the texts of the genomic track go so that none is drawn through another shape or outside the canvas (T169, T178).
// Pure: numbers in, boxes out, so the rules are tested without a browser (web/src/tests/trackLayout.test.mjs).
// `placeAnchorLabels` (utils/trackLabels.ts, T158) places the words beside the anchor-only markers; this file
// holds the other rules: the room kept for the tool names, the text on a bar, the CASSIS island (T169), the ruler's
// tick labels, the locus tag on a gene arrow and the label under a captain marker (T178).

import { nextTickStep, niceTickStep, tickLabels, tickPositions } from './coordinateMath.ts';

/** A horizontal extent in canvas px (`x1 <= x2`). */
export interface Span {
  x1: number;
  x2: number;
}

/** The part of the canvas a mark may be drawn in. */
export interface Area {
  minX: number;
  maxX: number;
}

/**
 * Free space kept between the text on a bar and the end of the visible part of that bar, on each side, in
 * canvas px: the bar's 1 px outline is half inside it, and the glyphs have side bearings of their own, so the ink
 * keeps clear of the edge. A text that fits inside its bar with this much to spare is drawn, as it always was.
 */
export const BAR_TEXT_PADDING = 2;

/** The part of `span` that lies inside `area`, or `null` when none of it does (a zero-width part is none). */
export function visibleSpan(span: Span, area: Area): Span | null {
  const x1 = Math.max(span.x1, area.minX);
  const x2 = Math.min(span.x2, area.maxX);
  return x2 > x1 ? { x1, x2 } : null;
}

// ---------------------------------------------------------------------------------------------
// The tool names of Track 3
// ---------------------------------------------------------------------------------------------

export interface NameMetrics {
  /** Where a tool's name starts (the canvas's left text margin). */
  nameX: number;
  /** Advance of one character of the monospace face. */
  charWidth: number;
  /** Free space between the end of the longest name and the first bar. */
  gap: number;
}

/**
 * The x where Track 3's data area starts: right of the longest tool name of the rows, with `gap` to spare, so no
 * bar (and no part of one) is ever drawn under a name. 0 when there is no row, so the track keeps no gutter.
 */
export function toolDataStart(names: ReadonlyArray<string>, metrics: NameMetrics): number {
  if (names.length === 0) return 0;
  const longest = Math.max(...names.map((name) => name.length));
  return metrics.nameX + longest * metrics.charWidth + metrics.gap;
}

/**
 * Width in bp of the default view's left buffer: at least `bufferBp` (the buffer the view always had), and wide
 * enough that the cluster's first base is drawn at or right of `dataStartPx`. The view is `[start - left, end +
 * bufferBp]` over `canvasWidth` px, so the tool bars of a cluster that begin at its start are not cut by the
 * name gutter, and every track keeps the one coordinate mapping.
 */
export function leftBufferBp(spanBp: number, bufferBp: number, dataStartPx: number, canvasWidth: number): number {
  if (dataStartPx <= 0 || dataStartPx >= canvasWidth) return bufferBp;
  const needed = Math.ceil((dataStartPx * (spanBp + bufferBp)) / (canvasWidth - dataStartPx));
  return Math.max(bufferBp, needed);
}

// ---------------------------------------------------------------------------------------------
// The text on a bar
// ---------------------------------------------------------------------------------------------

/** The box one text is drawn in (`x1 < x2`), with the x it is centred on. */
export interface TextBox extends Span {
  centre: number;
}

/**
 * Where the class text of a bar goes: centred on the part of the bar that is inside `area`, and only when the
 * whole text, with `padding` on each side, fits in that part; `null` otherwise (the bar's text alternative and
 * tooltip still carry the class). A bar that is wholly in view gives the position the text always had, the
 * bar's centre.
 */
export function placeBarText(
  bar: Span,
  textWidth: number,
  area: Area,
  padding: number = BAR_TEXT_PADDING
): TextBox | null {
  const visible = visibleSpan(bar, area);
  if (!visible || visible.x2 - visible.x1 < textWidth + 2 * padding) return null;
  const centre = (visible.x1 + visible.x2) / 2;
  return { x1: centre - textWidth / 2, x2: centre + textWidth / 2, centre };
}

// ---------------------------------------------------------------------------------------------
// The CASSIS island of Track 1
// ---------------------------------------------------------------------------------------------

/**
 * A text `width` wide centred on `centre`, moved inwards when it would come closer than `margin` to either edge of a
 * canvas `canvasWidth` wide; `null` when the text is wider than the canvas minus its margins.
 */
export function keepTextInCanvas(centre: number, width: number, canvasWidth: number, margin: number): TextBox | null {
  if (width > canvasWidth - 2 * margin) return null;
  const x1 = Math.min(Math.max(centre - width / 2, margin), canvasWidth - margin - width);
  return { x1, x2: x1 + width, centre: x1 + width / 2 };
}

/**
 * Where the caption of the island goes: centred on the part of the island that is in the canvas, moved inwards
 * when it would leave it; `null` when no part of the island is in the canvas or the caption is wider than the
 * canvas minus its margins.
 */
export function placeIslandCaption(island: Span, textWidth: number, canvasWidth: number, margin: number): TextBox | null {
  const visible = visibleSpan(island, { minX: 0, maxX: canvasWidth });
  if (!visible) return null;
  return keepTextInCanvas((visible.x1 + visible.x2) / 2, textWidth, canvasWidth, margin);
}

/** The island's dashed box and its caption, as y positions of one canvas. */
export interface IslandGeometry {
  /** Top and height of the box (the stroke is centred on these). */
  boxY: number;
  boxHeight: number;
  /** Baseline of the caption, below the box. */
  captionY: number;
}

export interface IslandMetrics {
  /** How far above Track 1's line the title's baseline is (the title is a line of capitals: no descenders). */
  titleOffset: number;
  /** Height of a gene arrow of Track 1, centred on the track's line. */
  geneHeight: number;
  boxStroke: number;
  /** The gene arrow's own outline. */
  geneStroke: number;
  /** Free space between the title's ink and the box line, and between the box line and a gene arrow. */
  clearance: number;
  /** Cap height of the caption's face, and free space between the box line and the caption. */
  captionCapHeight: number;
  captionGap: number;
}

/**
 * The island's box starts below the Track 1 title and encloses the gene arrows with a margin on both sides; its
 * caption sits under the box, where nothing else of Track 1 is. The title is left where it is.
 */
export function islandGeometry(trackY: number, metrics: IslandMetrics): IslandGeometry {
  const half = metrics.boxStroke / 2;
  const boxY = trackY - metrics.titleOffset + metrics.clearance + half;
  // Symmetric about the track's line, never narrower than the arrows plus their outline and the margin.
  const boxHalfHeight = Math.max(trackY - boxY, metrics.geneHeight / 2 + metrics.geneStroke / 2 + metrics.clearance + half);
  const top = trackY - boxHalfHeight;
  const boxHeight = 2 * boxHalfHeight;
  return {
    boxY: top,
    boxHeight,
    captionY: top + boxHeight + half + metrics.captionGap + metrics.captionCapHeight,
  };
}

// ---------------------------------------------------------------------------------------------
// The ruler (T178)
// ---------------------------------------------------------------------------------------------

export interface RulerMetrics {
  /** Advance of one character of the labels' monospace face. */
  charWidth: number;
  /** Free space kept between two neighbouring labels. */
  gap: number;
  /** Free space kept between a label and either edge of the canvas. */
  margin: number;
  /** About this many ticks over the view: the step the ruler always started from. */
  targetTicks: number;
}

export interface RulerTick {
  /** The position, in bp. */
  pos: number;
  /** Where the tick is drawn, in canvas px. */
  x: number;
  label: string;
  /** Where the label is drawn (centred on the tick, or moved inwards at an edge); `null`: left out, the tick stays. */
  box: TextBox | null;
}

export interface RulerLayout {
  /** The tick step, in bp. */
  step: number;
  ticks: RulerTick[];
}

/**
 * The ticks of a ruler over the view `[viewStart, viewEnd]` drawn across `canvasWidth` px, and where each label goes.
 *
 * The step starts where it always did, a nice number (1, 2 or 5 times a power of ten) near a `targetTicks`-th of the
 * view, and goes up to the next nice number for as long as two neighbouring labels, centred on their ticks, would
 * come closer than `gap` (the old rule gave 49 to 122 px between ticks for labels 64 px wide, so labels overlapped).
 * A ruler that already kept its gap keeps its step. Labels come from `tickLabels`: no two of one ruler read the same
 * and each names its position. A label that would come closer than `margin` to an edge of the canvas is moved
 * inwards by as much as it needs, and is left out (the tick stays) when that would put it within `gap` of another
 * label, so no label is ever cut by the canvas or drawn through another.
 */
export function layoutRuler(viewStart: number, viewEnd: number, canvasWidth: number, metrics: RulerMetrics): RulerLayout {
  const span = Math.max(1, viewEnd - viewStart);
  const xOf = (pos: number): number => ((pos - viewStart) / span) * canvasWidth;
  const widthOf = (label: string): number => label.length * metrics.charWidth;

  const ticksFor = (step: number): Array<{ pos: number; x: number; label: string }> => {
    const positions = tickPositions(viewStart, viewEnd, step);
    const labels = tickLabels(positions);
    return positions.map((pos, i) => ({ pos, x: xOf(pos), label: labels[i] }));
  };
  const keepsGap = (ticks: ReadonlyArray<{ x: number; label: string }>): boolean =>
    ticks.every(
      (tick, i) =>
        i === 0 ||
        tick.x - ticks[i - 1].x >= (widthOf(ticks[i - 1].label) + widthOf(tick.label)) / 2 + metrics.gap - 1e-9
    );

  let step = niceTickStep(span / metrics.targetTicks);
  let ticks = ticksFor(step);
  // A step as wide as the view leaves at most one tick, which has no neighbour: the loop ends there.
  for (let guard = 0; guard < 64 && !keepsGap(ticks); guard += 1) {
    step = nextTickStep(step);
    ticks = ticksFor(step);
  }

  const inside = (box: TextBox): boolean => box.x1 >= metrics.margin && box.x2 <= canvasWidth - metrics.margin;
  const placed: Array<TextBox | null> = ticks.map((tick) => {
    const half = widthOf(tick.label) / 2;
    const box = { x1: tick.x - half, x2: tick.x + half, centre: tick.x };
    return inside(box) ? box : null;
  });
  const clear = (a: TextBox, b: TextBox): boolean => a.x2 + metrics.gap <= b.x1 + 1e-9 || b.x2 + metrics.gap <= a.x1 + 1e-9;
  ticks.forEach((tick, i) => {
    if (placed[i]) return;
    const moved = keepTextInCanvas(tick.x, widthOf(tick.label), canvasWidth, metrics.margin);
    if (moved && placed.every((other) => other === null || clear(moved, other))) placed[i] = moved;
  });

  return { step, ticks: ticks.map((tick, i) => ({ ...tick, box: placed[i] })) };
}

// ---------------------------------------------------------------------------------------------
// The locus tag on a gene arrow of Track 1 (T178)
// ---------------------------------------------------------------------------------------------

/** Narrowest room a tag is laid out in (the width a selected or hovered tag of a tiny arrow is squeezed to). */
export const TAG_MIN_ROOM = 8;
/** Least room an arrow must leave for its tag to be drawn when the gene is neither selected nor hovered. */
export const TAG_MIN_SHOWN_ROOM = 14;
/** Least room an arrow must leave for a tag that has to be squeezed to be drawn (a gene neither selected nor hovered). */
export const TAG_MIN_SQUEEZED_ROOM = 20;

/** What a gene arrow holds for its tag: the centre of its body and the width left inside it. */
export interface TagBody {
  centre: number;
  /** Arrow body width minus the head and the padding (may be negative for a tiny arrow). */
  room: number;
}

export interface TagPlacement {
  /** Where the tag is centred. */
  centre: number;
  /** Width it is drawn at: its own, or the room when it is squeezed to fit (`textLength`). */
  width: number;
  squeezed: boolean;
}

/**
 * Where the locus tag of a gene arrow goes, or `null` for none. The tag is laid out in the part of the arrow's body that
 * is inside `area` (the canvas less a margin), centred on it, at its own `natural` width, or squeezed to the room when
 * it is wider. An arrow wholly in view gives what it always gave: its body's centre and room. A tag that has little
 * room is left out unless the gene is `forced` (selected or hovered, whose tag is wanted whatever the room), and the
 * tag of an arrow with nothing in the area is left out even then. A forced tag wider than the part of the arrow in view
 * is moved inwards to stay inside the area, never cut by the canvas.
 */
export function placeLocusTag(body: TagBody, natural: number, area: Area, forced: boolean): TagPlacement | null {
  const wanted = Math.max(TAG_MIN_ROOM, body.room);
  const region = { x1: body.centre - wanted / 2, x2: body.centre + wanted / 2 };
  const visible = visibleSpan(region, area);
  if (!visible) return null;
  // The arrow's own centre and room when none of the region is cut (no arithmetic on them, so the tag is exactly where it was).
  const cut = visible.x1 > region.x1 || visible.x2 < region.x2;
  const room = cut ? Math.max(TAG_MIN_ROOM, visible.x2 - visible.x1) : wanted;
  if (room < TAG_MIN_SHOWN_ROOM && !forced) return null;
  const squeezed = natural > room;
  if (squeezed && room < TAG_MIN_SQUEEZED_ROOM && !forced) return null;
  const width = squeezed ? room : natural;
  const centre = cut ? (visible.x1 + visible.x2) / 2 : body.centre;
  return { centre: Math.min(Math.max(centre, area.minX + width / 2), area.maxX - width / 2), width, squeezed };
}
