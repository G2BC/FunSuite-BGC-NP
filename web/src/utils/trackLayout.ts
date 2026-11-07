// Where the texts of the genomic track go so that none is drawn through another shape or outside the canvas (T169, T178).
// Pure: numbers in, boxes out, so the rules are tested without a browser (web/src/tests/trackLayout.test.mjs).
// `placeAnchorLabels` (utils/trackLabels.ts, T158) places the words beside the anchor-only markers; this file
// holds the other rules: the room kept for the tool names, the text on a bar, the CASSIS island (T169), the ruler's
// tick labels, the locus tag on a gene arrow (T178; T207: none where the arrow's body has no room, selected or not) and the
// label under a captain marker (T178), the labels of close captain
// markers and the view a keyboard-focused gene is brought into (T184), and the width the canvas is drawn at, the lines of
// the texts that do not fit it on one and the rows of the figure that stack them (T197).

import { nextTickStep, niceTickStep, tickLabels, tickPositions } from './coordinateMath.ts';
import { LABEL_CLEARANCE, pickLabelBoxes } from './trackLabels.ts';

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
 * The rectangle of Track 3's data area, the clip path of its bars: from `dataMinX` (right of the longest tool name) to the canvas's right
 * edge. Its width is never negative (T518): names that take more room than the canvas has leave a data area of no width, and an SVG
 * `<rect>` with a negative `width` is an error, not a smaller rectangle. Chrome logged one at 320 px, in the render that has a new canvas
 * width and the scale of the previous one (`utils/svgScaleReading`), whose names were four times as wide in units as the canvas.
 */
export function dataAreaRect(canvasWidth: number, dataMinX: number): { x: number; width: number } {
  return { x: dataMinX, width: Math.max(0, canvasWidth - dataMinX) };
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
// The tool names above their rows on a narrow canvas (T208)
// ---------------------------------------------------------------------------------------------

/**
 * A tool's name stands on its own line above its row's marks, and the data area starts at the canvas's left edge, when the gutter that
 * keeps the names off the marks (`toolDataStart`) takes more than this share of the canvas. T197 made the canvas as wide as its card, so
 * on a phone the same 94 units of gutter (the demo's longest name, `antiSMASH`) were 30 % of a 314-unit canvas and 38 % of a 244-unit one, and the
 * 37 genes of a cluster were drawn across 138 px where the card could give them 244 (median arrow 4.2 px). A quarter is the width the gutter
 * passes at 376 units for that name: no desktop and no tablet canvas stacks (a 768 px window's is about 670), a phone's does.
 */
export const STACKED_NAMES_GUTTER_SHARE = 0.25;

/** Whether the names go above their rows: the gutter they would take is more than `STACKED_NAMES_GUTTER_SHARE` of the canvas. Never when there is no gutter (no row). */
export function toolNamesStacked(gutter: number, canvasWidth: number): boolean {
  return gutter > 0 && gutter > canvasWidth * STACKED_NAMES_GUTTER_SHARE;
}

export interface ToolGutter {
  /** The names stand above their rows. */
  stacked: boolean;
  /** Where Track 3's data area starts: right of the longest name, or 0 when the names are stacked (the marks then own the canvas's width). */
  dataStart: number;
}

/** The gutter of Track 3 on a canvas `canvasWidth` units wide: `toolDataStart`, or none when the names are stacked above their rows. */
export function toolGutter(names: ReadonlyArray<string>, metrics: NameMetrics, canvasWidth: number): ToolGutter {
  const gutter = toolDataStart(names, metrics);
  const stacked = toolNamesStacked(gutter, canvasWidth);
  return { stacked, dataStart: stacked ? 0 : gutter };
}

/**
 * The height of the line a stacked tool name takes: the bounding box of the track's 13.33 px monospace `<text>` is 18 px high (measured in Chrome: the
 * pitch of two lines of one wrapped text, `TRACK_LINE`, is 17, which lets two boxes touch by a pixel), so a bar's own text, which sits below the name, never
 * has a box that meets the name's.
 */
export const TOOL_NAME_LINE = 18;

export interface ToolRowLayout {
  /** The pitch of two rows of Track 3. */
  rowHeight: number;
  /** The top of a row's bars, from the top of the row. */
  barTop: number;
  /** The baseline of the row's tool name, from the top of the row. */
  nameBaseline: number;
}

/**
 * The vertical layout of a Track 3 row. Beside its marks (the layout the figure always had) the name is centred on the bar; stacked, it keeps
 * that baseline and the bar goes down one name line (`TOOL_NAME_LINE`), so the row is a line higher and the name sits right above the bar it names.
 */
export function toolRowLayout(stacked: boolean, rowHeight: number = 24, barHeight: number = 16): ToolRowLayout {
  const top = 6;
  const line = stacked ? TOOL_NAME_LINE : 0;
  return { rowHeight: rowHeight + line, barTop: top + line, nameBaseline: top + barHeight / 2 + 4 };
}

/**
 * The left limit of the "anchor gene only" words of a row: right of the row's own name plus `clearance` when the name stands beside the
 * marks, the canvas's text `margin` when it is stacked above them (the name is then on a line of its own and the words are kept off nothing).
 */
export function anchorLabelsMinX(stacked: boolean, name: string, metrics: NameMetrics, clearance: number, margin: number): number {
  return stacked ? margin : metrics.nameX + name.length * metrics.charWidth + clearance;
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

/** A way of wording one caption, longest first, and the width it takes. */
export interface CaptionVariant {
  text: string;
  width: number;
}

/**
 * The first of `variants` (the fullest wording first) that `placeIslandCaption` can place, with its box; `null` when none fits (T197:
 * on a narrow canvas the island's long caption does not, and its short one does).
 */
export function placeFirstCaption(
  island: Span,
  variants: ReadonlyArray<CaptionVariant>,
  canvasWidth: number,
  margin: number
): (TextBox & { text: string }) | null {
  for (const variant of variants) {
    const box = placeIslandCaption(island, variant.width, canvasWidth, margin);
    if (box) return { ...box, text: variant.text };
  }
  return null;
}

// ---------------------------------------------------------------------------------------------
// The canvas's width, the lines of a text that does not fit it, the rows of the figure (T197)
// ---------------------------------------------------------------------------------------------

/** The widest the canvas is drawn, in CSS px: the width it has always had. On a wider card it is centred, as it was. */
export const CANVAS_MAX_WIDTH = 980;
/** The narrowest canvas: a guard, so a card that reports no width (a hidden one reads 0) is never drawn into. */
export const CANVAS_MIN_WIDTH = 160;
/**
 * The canvas the EXPORT draws (T202, `utils/exportFrame`): the width the figure was always drawn at, whatever the window the export is
 * taken from, so the file is the figure at the width a desktop card gives it and not the width of a phone's.
 */
export const TRACK_REFERENCE_WIDTH = CANVAS_MAX_WIDTH;

/**
 * The width, in canvas units, the Track is drawn at in a box `boxWidth` CSS px wide: the box's width rounded DOWN (the drawing
 * then fills the box's width at scale 1 and the box's height is what limits it, so the scale is exactly 1), at most
 * `CANVAS_MAX_WIDTH` and at least `CANVAS_MIN_WIDTH`; `CANVAS_MAX_WIDTH` for a box not measured yet. One unit is then one CSS
 * px at every width, so every text of the figure is placed in the sizes it is drawn at (`utils/svgText`), and a label that
 * does not fit a narrow card is left out by the helpers below, not shrunk.
 */
export function canvasWidthFor(boxWidth: number | null | undefined, max: number = CANVAS_MAX_WIDTH, min: number = CANVAS_MIN_WIDTH): number {
  if (boxWidth === null || boxWidth === undefined || !Number.isFinite(boxWidth) || boxWidth <= 0) return max;
  return Math.max(min, Math.min(max, Math.floor(boxWidth)));
}

/**
 * `text` broken into lines of at most `maxWidth`, at the words, for a face whose characters are `charWidth` wide (a monospace
 * advance, or the estimate of a proportional face: the caller says which). A word wider than a line is broken in pieces that
 * fill one. Never returns no line, and never a line wider than the room except where one character is (a room narrower than a
 * character still gets one character a line, never an endless loop). Lines are counted in characters of the text (code points).
 */
export function wrapLines(text: string, maxWidth: number, charWidth: number): string[] {
  const perLine = Math.max(1, Math.floor(maxWidth / charWidth + 1e-9));
  const words = text.split(/\s+/).filter((word) => word.length > 0);
  if (words.length === 0) return [''];
  const lines: string[] = [];
  let current = '';
  let currentLength = 0;
  for (const word of words) {
    const letters = Array.from(word);
    if (currentLength > 0) {
      if (currentLength + 1 + letters.length <= perLine) {
        current += ` ${word}`;
        currentLength += 1 + letters.length;
        continue;
      }
      lines.push(current);
      current = '';
      currentLength = 0;
    }
    while (letters.length > perLine) lines.push(letters.splice(0, perLine).join(''));
    current = letters.join('');
    currentLength = letters.length;
  }
  if (currentLength > 0) lines.push(current);
  return lines;
}

/** Pitch of two lines of one wrapped text, in canvas units (the track's 13.33 px face on a 17 px line, as its two-line message always had). */
export const TRACK_LINE = 17;

export interface TrackRowsInput {
  /** Lines each of the three track titles takes: 1 on a canvas that holds it on one line. */
  titleLines: readonly [number, number, number];
  /** Lines of the message that stands in Track 2 where its markers would be (0 when there is none); the band holds two. */
  messageLines: number;
  /** The view is zoomed in: Track 2's labels are drawn lower (the rows keep the room they always had). */
  zoomedIn: boolean;
  /** Rows of Track 3, one for each tool. */
  toolRows: number;
  /**
   * False when the figure draws no Track 2 (T431: starfish gave no candidate captain, so the track would be a title and a sentence). The
   * tool-evidence track then takes the place Track 2's title had, and the rows under Track 1 keep the room they always had. Default true.
   */
  captainTrack?: boolean;
}

export interface TrackRows {
  rulerY: number;
  /** The line Track 1's gene arrows are centred on. */
  consensusTrackY: number;
  /** The line Track 2's markers are centred on. */
  captainTrackY: number;
  /** The top of Track 3's first row. */
  toolTrackStartY: number;
  /** The height of the whole canvas. */
  totalHeight: number;
}

/**
 * The y of each row of the figure. With every title on one line and no long message these are the numbers the figure always
 * had (32, 80, 170 / 195, 237 / 272). A title that wraps keeps its LAST line where the one line was, so the rows under it
 * move down by one `TRACK_LINE` for each extra line, and so do the rows under a message of more than the two lines Track 2's
 * band holds. Nothing is drawn over a text that way, whatever the width.
 */
export function trackRows(input: TrackRowsInput, rowHeight: number = 24): TrackRows {
  const [first, second, third] = input.titleLines.map((lines) => Math.max(0, Math.max(1, lines) - 1) * TRACK_LINE);
  const withCaptains = input.captainTrack !== false;
  const message = withCaptains ? Math.max(0, input.messageLines - 2) * TRACK_LINE : 0;
  // Without Track 2 its band is not there: the next track starts where Track 2's title was (170 px under the ruler, as the band's line was).
  const captainTrackY = (withCaptains && input.zoomedIn ? 195 : 170) + first + (withCaptains ? second : 0);
  const toolTrackStartY = withCaptains ? (input.zoomedIn ? 272 : 237) + first + second + third + message : captainTrackY + third;
  return {
    rulerY: 32,
    consensusTrackY: 80 + first,
    captainTrackY,
    toolTrackStartY,
    totalHeight: toolTrackStartY + input.toolRows * rowHeight + 45,
  };
}

// ---------------------------------------------------------------------------------------------
// The labels under the captain markers of Track 2 (T178, T184)
// ---------------------------------------------------------------------------------------------

/** A captain marker as drawn (canvas px, `x1 < x2`, possibly cut by the canvas) and the width of the label that names it. */
export interface CaptainMark extends Span {
  width: number;
}

/** Where a label sits against the marker it names: centred under it, or held back to one end of it. */
export interface CaptainLabelBox extends TextBox {
  place: 'centre' | 'start' | 'end';
}

export interface CaptainLabelLayout {
  canvasWidth: number;
  /** Free space kept between a label and either edge of the canvas. */
  margin: number;
  /** A label is centred no closer than this to either edge, whatever the marker's position (the rule the track always had). */
  edgeKeep: number;
  /** Free space kept between two labels. */
  clearance?: number;
}

/**
 * The label under each captain marker of Track 2, in the order of `marks` (`null`: the marker gets none, and its tooltip and
 * accessible name carry the words). The labels are drawn in one row under the markers' own, so a label can only cover
 * another label, and none does: each is at least `clearance` clear of the next and inside the canvas minus its margins.
 *
 * A label is centred under its marker, kept `edgeKeep` from the canvas edges and moved inwards when it would leave the canvas
 * (the position it always had, and the one a lone marker keeps). When that would cover the label of a neighbour, it may instead
 * start at the left end of the visible part of its marker, or end at its right end, so it still sits under what it names.
 * Among the layouts whose labels read left to right in the order of their markers, the one with the most labels is drawn,
 * preferring centred labels; a marker that no choice leaves room for gets none (nothing is shortened, merged or invented).
 */
export function placeCaptainLabels(marks: ReadonlyArray<CaptainMark>, layout: CaptainLabelLayout): Array<CaptainLabelBox | null> {
  const { canvasWidth, margin, edgeKeep } = layout;
  const clearance = layout.clearance ?? LABEL_CLEARANCE;
  const inside = (x1: number, width: number): boolean => width <= canvasWidth - 2 * margin && x1 >= margin && x1 + width <= canvasWidth - margin;

  const candidates = marks.map((mark): CaptainLabelBox[] => {
    const boxes: CaptainLabelBox[] = [];
    const centred = keepTextInCanvas(
      Math.min(Math.max((mark.x1 + mark.x2) / 2, edgeKeep), canvasWidth - edgeKeep),
      mark.width,
      canvasWidth,
      margin
    );
    if (centred) boxes.push({ ...centred, place: 'centre' });
    const visible = visibleSpan(mark, { minX: 0, maxX: canvasWidth });
    if (visible) {
      if (inside(visible.x1, mark.width)) {
        boxes.push({ x1: visible.x1, x2: visible.x1 + mark.width, centre: visible.x1 + mark.width / 2, place: 'start' });
      }
      if (inside(visible.x2 - mark.width, mark.width)) {
        boxes.push({ x1: visible.x2 - mark.width, x2: visible.x2, centre: visible.x2 - mark.width / 2, place: 'end' });
      }
    }
    return boxes;
  });
  const order = marks.map((_, i) => i).sort((a, b) => marks[a].x1 - marks[b].x1 || marks[a].x2 - marks[b].x2 || a - b);
  return pickLabelBoxes(candidates, order, clearance, (box) => box.place === 'centre');
}

/** Which end of the canvas a count of captains out of view belongs to, and the width of its text. */
export interface EdgeCounter {
  side: 'left' | 'right';
  width: number;
}

/** Where a count goes: on the markers' row, or on the labels' row when a marker is in the way there; `x1 < x2`. */
export interface EdgeCounterBox extends Span {
  row: 'marker' | 'label';
}

export interface EdgeCounterLayout {
  canvasWidth: number;
  /** Free space between a count and the canvas edge it belongs to: where it has always been drawn. */
  margin: number;
  /** Free space kept between a count and a marker or a label. */
  clearance: number;
}

/**
 * The lines of Track 2's message that stand on a counter's row (T746): the figure draws line `k` of the message at `trackY + 4 + k * TRACK_LINE`, the markers' row of a count is
 * `trackY + 4` and the labels' row `trackY + 21`, so line 0 is on the first and line 1 on the second; a later line is below both.
 */
export interface EdgeCounterMessages {
  marker: ReadonlyArray<Span>;
  label: ReadonlyArray<Span>;
}

/**
 * Where each line of Track 2's message is drawn (T746): centred on the canvas, its width the figure's own estimate (`charWidth` for each code point). `wrapLines` breaks a message by the same
 * advance, so a line is never wider than the room it was given, and the estimate is an upper bound of the line as drawn (the message is in the page's proportional face, which measures 0.8 to 0.95 of
 * the monospace advance, digits the most). Returns the extents of the first two lines, the only ones on a count's rows.
 */
export function messageRowSpans(lines: ReadonlyArray<string>, canvasWidth: number, charWidth: number): EdgeCounterMessages {
  const span = (line: string | undefined): Span[] => {
    if (line === undefined) return [];
    const width = Array.from(line).length * charWidth;
    const x1 = canvasWidth / 2 - width / 2;
    return [{ x1, x2: x1 + width }];
  };
  return { marker: span(lines[0]), label: span(lines[1]) };
}

/**
 * The count of the captains out of view at each end of Track 2 (`◀ 30`, `12 ▶`), in the order of `counters`: drawn where it always was, `margin` from its edge on the markers' row, unless a marker of
 * `markers` (the markers as drawn, cut by the canvas) is within `clearance` of it, which on a narrow canvas happens as soon as a captain is in view near that end; then on the labels' row, unless a
 * label of `labels` is there; then `null`: the count is left out, never drawn over a marker or a label (T197). The two counts of a canvas too narrow to hold both side by side never share a row.
 *
 * A line of Track 2's message is a second kind of obstacle (T746, `messages`: the extent of line 0 on the markers' row, of line 1 on the labels' row; `messageRowSpans`). Its extent is an estimate, an
 * upper bound, so it never leaves a count out: a count that the first line reaches takes the second row, and where both lines reach it it stays where it always was (the estimate is then the only
 * thing in the way, and a count is not given up for a guess). Markers and labels are exact and still decide whether it is drawn at all.
 */
export function placeEdgeCounters(
  counters: ReadonlyArray<EdgeCounter>,
  markers: ReadonlyArray<Span>,
  labels: ReadonlyArray<Span>,
  layout: EdgeCounterLayout,
  messages: EdgeCounterMessages = { marker: [], label: [] }
): Array<EdgeCounterBox | null> {
  const { canvasWidth, margin, clearance } = layout;
  const clash = (box: Span, others: ReadonlyArray<Span>): boolean =>
    others.some((other) => other.x1 < box.x2 + clearance && other.x2 > box.x1 - clearance);
  const taken: Record<'marker' | 'label', Span[]> = { marker: [...markers], label: [...labels] };
  return counters.map((counter) => {
    const x1 = counter.side === 'left' ? margin : canvasWidth - margin - counter.width;
    const box = { x1, x2: x1 + counter.width };
    if (box.x1 < 0 || box.x2 > canvasWidth) return null;
    // first a row that no marker, label or line of the message is in, then, the message being an estimate, a row of markers and labels alone
    for (const clearOfMessage of [true, false]) {
      for (const row of ['marker', 'label'] as const) {
        if (!clash(box, taken[row]) && !(clearOfMessage && clash(box, messages[row]))) {
          taken[row].push(box);
          return { ...box, row };
        }
      }
    }
    return null;
  });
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
// The locus tag on a gene arrow of Track 1 (T178, T207)
// ---------------------------------------------------------------------------------------------

/**
 * Narrowest room a tag is drawn in, selected, hovered or keyboard-focused or not (T207): an arrow whose body, or whose part in
 * view, is narrower than this has no tag. A tag of such a gene used to be squeezed to this width and centred on the body (T178's
 * "wanted whatever the room"), so it lay over the arrows beside it: on the demo, with each of its 165 genes selected in turn, 15 / 24 /
 * 58 / 63 of them at 1280 / 768 / 390 / 320 px (a gene is as many px as it is units since T197).
 */
export const TAG_MIN_ROOM = 8;
/** Least room an arrow must leave for its tag to be drawn when the gene is neither selected, hovered nor focused. */
export const TAG_MIN_SHOWN_ROOM = 14;
/**
 * Least room an arrow must leave for a tag that has to be squeezed to be drawn, selected, hovered or focused or not (T221, board
 * decision 84, option B): a 12-character tag at 12.33 px is 86 px wide, so squeezed into 8-19 px it is drawn 4 to 10 times narrower
 * than its own letters, a column of glyphs nobody reads. A gene whose whole tag fits in less room keeps it.
 */
export const TAG_MIN_SQUEEZED_ROOM = 20;

/** What a gene arrow holds for its tag: the centre of its body and the width left inside it. */
export interface TagBody {
  centre: number;
  /** Arrow body width minus the head and the padding (may be negative for a tiny arrow). */
  room: number;
}

/** What is taken off an arrow's body besides its head, in canvas px, in all (the body is the arrow less the head and this). */
export const TAG_BODY_PADDING = 4;

/**
 * The body of the arrow a gene is drawn as, for `placeLocusTag` (T207): its centre and what is left of the arrow the outline really spans
 * (`xRight - xLeft`) once the head and `TAG_BODY_PADDING` are taken off. `GeneArrowShape.width` is NOT that width: a gene shorter than 12 px
 * is laid out in 12 px (its head and its centre) but its outline is drawn from its own two ends, so a box with no recorded strand and no
 * head, 3 px wide, had 8 px of room and kept an 8 px tag over its neighbours. A gene of 12 px or more has the same body either way.
 */
export function tagBodyOf(arrow: { centerX: number; headWidth: number }, xLeft: number, xRight: number): TagBody {
  return { centre: arrow.centerX, room: xRight - xLeft - arrow.headWidth - TAG_BODY_PADDING };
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
 * it is wider, so it never leaves the part of its own arrow that is in view, nor the canvas: it is never drawn over a neighbour. An
 * arrow wholly in view gives what it always gave: its body's centre and room.
 *
 * A text with no room is left out, a `forced` gene's too (T207; the gene is selected, hovered or keyboard-focused, and is still
 * drawn with its outline and ring and named by its popover, its accessible name and the gene panel): `null` when the body, or
 * the part of it in the area when the view cuts it, is narrower than `TAG_MIN_ROOM`, and so for an arrow with nothing in the area.
 * A tag that has to be squeezed needs `TAG_MIN_SQUEEZED_ROOM`, forced or not (T221); `forced` only relaxes the `TAG_MIN_SHOWN_ROOM`
 * floor, for a tag that fits the room it has as it is.
 */
export function placeLocusTag(body: TagBody, natural: number, area: Area, forced: boolean): TagPlacement | null {
  const region = { x1: body.centre - body.room / 2, x2: body.centre + body.room / 2 };
  const visible = visibleSpan(region, area);
  if (!visible) return null;
  // The arrow's own centre and room when none of the region is cut (no arithmetic on them, so the tag is exactly where it was).
  const cut = visible.x1 > region.x1 || visible.x2 < region.x2;
  const room = cut ? visible.x2 - visible.x1 : body.room;
  if (room < TAG_MIN_ROOM) return null;
  if (room < TAG_MIN_SHOWN_ROOM && !forced) return null;
  const squeezed = natural > room;
  if (squeezed && room < TAG_MIN_SQUEEZED_ROOM) return null;
  const width = squeezed ? room : natural;
  const centre = cut ? (visible.x1 + visible.x2) / 2 : body.centre;
  return { centre, width, squeezed };
}

// ---------------------------------------------------------------------------------------------
// A gene that takes the keyboard focus (T184)
// ---------------------------------------------------------------------------------------------

/** The stretch of the contig the track shows, in bp (`start < end`), as the track's own view state holds it. */
export interface GenomeView {
  start: number;
  end: number;
}

/** Where a gene lies, in bp: the coordinates its arrow is drawn between (`start <= end`). */
export interface GeneSpan {
  start: number;
  end: number;
}

/** The x, in canvas units, of the position `bp` on a canvas `canvasWidth` units wide that shows `view` (a view is at least 1 bp long). */
export function bpToCanvasX(view: GenomeView, canvasWidth: number, bp: number): number {
  return ((bp - view.start) / Math.max(1, view.end - view.start)) * canvasWidth;
}

/**
 * The view a gene that has just taken the keyboard focus is brought into, or `null` when it needs none.
 *
 * A gene counts as in view when it lies wholly inside the view less `reach` at each end (the room its focus ring needs:
 * the canvas cuts whatever is drawn beyond its edge). Then the view stays where it is (`null`). Otherwise the view is
 * panned, its span kept (the zoom does not change), by the least it takes for the gene to lie `margin` inside the nearer
 * end. A gene too wide for that (wider than the view less both margins) is centred instead, and a view already centred on
 * it, or already at the start of the contig, is left alone (`null`): calling again with the result gives `null`.
 *
 * Positions are whole bp, rounded outwards so the margin is kept on the side the view moved towards (a gene that almost
 * fills the view has the other margin short by under 1 bp); the view never starts before 0 (the track's other pans do not
 * either) and has no upper limit (the track does not know the contig's length). `margin` and `reach` are in bp; `margin` is
 * at least `reach`.
 */
export function revealGene(view: GenomeView, gene: GeneSpan, margin: number, reach: number = 0): GenomeView | null {
  const span = view.end - view.start;
  if (!(span > 0) || !Number.isFinite(span) || !Number.isFinite(view.start)) return null;
  const geneStart = Math.min(gene.start, gene.end);
  const geneEnd = Math.max(gene.start, gene.end);
  if (!Number.isFinite(geneStart) || !Number.isFinite(geneEnd)) return null;
  const room = Math.max(margin, reach, 0);
  const near = Math.max(reach, 0);
  if (geneStart >= view.start + near && geneEnd <= view.end - near) return null;

  let start: number;
  if (geneEnd - geneStart + 2 * room > span) start = Math.round((geneStart + geneEnd) / 2 - span / 2);
  else if (geneStart < view.start + near) start = Math.floor(geneStart - room);
  else start = Math.ceil(geneEnd + room - span);
  start = Math.max(0, start);
  return start === view.start ? null : { start, end: start + span };
}

// ---------------------------------------------------------------------------------------------
// The zoom keys while a gene holds the keyboard focus (T185)
// ---------------------------------------------------------------------------------------------

/** How much room a gene keeps inside the view's ends, in canvas px (the track's canvas is `canvasWidth` units wide). */
export interface RevealRoom {
  /** Where a gene brought into the view lies from the nearer end. */
  marginPx: number;
  /** How near an end a gene may lie and still count as in view: the room its focus ring needs. */
  reachPx: number;
}

/**
 * `revealGene` with its room given in canvas px, converted to bp at the scale of `view` itself (`view` spans `canvasWidth`
 * canvas px). One conversion for the two moments a gene must be in view: when it takes the keyboard focus (T184) and when a zoom
 * key changes the view under it (T185), so the numbers of the room are written once, by the caller, and not twice.
 */
export function revealGeneInCanvas(view: GenomeView, gene: GeneSpan, canvasWidth: number, room: RevealRoom): GenomeView | null {
  const bpPerPx = Math.max(1, view.end - view.start) / canvasWidth;
  return revealGene(view, gene, room.marginPx * bpPerPx, room.reachPx * bpPerPx);
}

/** The span the zoom keys and buttons may give the view, in bp. */
export interface ZoomLimits {
  minSpan: number;
  maxSpan: number;
}

/**
 * The view a zoom by `factor` (below 1 zooms in) gives, about the midpoint of `view`: the span is `factor` times the current one,
 * kept within `limits` (the lower limit wins over the upper one), the start is a whole bp and never before 0, and the end is the
 * start plus the span rounded.
 */
export function zoomView(view: GenomeView, factor: number, limits: ZoomLimits): GenomeView {
  const mid = (view.start + view.end) / 2;
  const span = Math.max(limits.minSpan, Math.min(limits.maxSpan, Math.max(1, view.end - view.start) * factor));
  const start = Math.max(0, Math.round(mid - span / 2));
  return { start, end: Math.round(start + span) };
}

/**
 * The view a drag of `dxPx` canvas px gives, from the view `start` the drag began with (T209; the mouse's pan, T197's one-for-one, and now a finger's):
 * the content follows the pointer, so a drag to the right (positive `dxPx`) shows what lies before `start` and the view moves by `dxPx / canvasWidth` of
 * its span, the span itself never changing. The start is a whole bp and never before 0, and the end is the start plus the span rounded; the view of a
 * canvas with no width does not move.
 */
export function panView(start: GenomeView, dxPx: number, canvasWidth: number): GenomeView {
  const span = start.end - start.start;
  const bpDelta = canvasWidth > 0 ? (dxPx / canvasWidth) * span : 0;
  const newStart = Math.max(0, Math.round(start.start - bpDelta));
  return { start: newStart, end: Math.round(newStart + span) };
}

/**
 * The view a zoom key gives while `gene` holds the keyboard focus: the view `zoomView` gives, panned by the least that keeps the
 * gene in it (`revealGeneInCanvas`, with the room the focus handler uses), never by more and never changing the span. A zoom about the
 * midpoint carries a gene that is off the midpoint toward an end of the view, and the track's clip path draws nothing beyond it, so
 * the focus would sit on an arrow that is not drawn (WCAG 2.2 SC 2.4.7, 2.4.11); a gene that stays wholly in view leaves the zoomed
 * view as `zoomView` gives it, so the zoom is the one a zoom with no focused gene makes.
 */
export function zoomKeepingGene(
  view: GenomeView,
  factor: number,
  limits: ZoomLimits,
  gene: GeneSpan,
  canvasWidth: number,
  room: RevealRoom
): GenomeView {
  const zoomed = zoomView(view, factor, limits);
  return revealGeneInCanvas(zoomed, gene, canvasWidth, room) ?? zoomed;
}
