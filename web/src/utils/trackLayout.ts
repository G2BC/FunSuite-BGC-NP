// Where the texts of the genomic track go so that none is drawn through another shape or outside the canvas (T169).
// Pure: numbers in, boxes out, so the rules are tested without a browser (web/src/tests/trackLayout.test.mjs).
// `placeAnchorLabels` (utils/trackLabels.ts, T158) places the words beside the anchor-only markers; this file
// holds the three other rules: the room kept for the tool names, the text on a bar, and the CASSIS island.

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
 * Where the caption of the island goes: centred on the part of the island that is in the canvas, moved inwards
 * when it would leave it; `null` when no part of the island is in the canvas or the caption is wider than the
 * canvas minus its margins.
 */
export function placeIslandCaption(island: Span, textWidth: number, canvasWidth: number, margin: number): TextBox | null {
  const visible = visibleSpan(island, { minX: 0, maxX: canvasWidth });
  if (!visible || textWidth > canvasWidth - 2 * margin) return null;
  const wanted = (visible.x1 + visible.x2) / 2 - textWidth / 2;
  const x1 = Math.min(Math.max(wanted, margin), canvasWidth - margin - textWidth);
  return { x1, x2: x1 + textWidth, centre: x1 + textWidth / 2 };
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
