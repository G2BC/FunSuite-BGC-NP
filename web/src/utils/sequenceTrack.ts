/**
 * The geometry of the whole-sequence track of BGC Mining's step page (T639): every gene Gene Prediction kept on one axis from base 1 to the sequence's length, the BGCs as
 * bands over it and the Starship machinery marked under the genes. Pure (the canvas width and the text metrics come in, shapes and boxes go out), so
 * `sequenceTrack.test.mjs` runs it without a browser, over the real 35-gene Starship and a synthetic 400-gene one.
 *
 * One unit is one CSS px at every width and every zoom: the SVG is drawn at its own pixel size inside a scrolling region (the pan is the browser's own scroll: a pointer, a
 * touch or the arrow keys of the focused region), and the zoom changes that size (`zoomLevels`, `canvasWidthAt`), so a text keeps its 12.33 px size at every zoom
 * and nothing is scaled. The ruler, the labels under the captain marks and the text of a band go through the helpers the BGC page's track uses (`utils/trackLayout.ts`:
 * `layoutRuler`, `placeCaptainLabels`, `placeBarText`), so a label that has no room is left out and never drawn over a mark. Nothing is invented: a gene is where the
 * record puts it, a mark is a record's captain, component or captain-family gene, and the whole-sequence BGC is a dashed band worded as a unit of analysis.
 */
import { geneArrowShape } from './geneStrand.ts';
import { SVG_TEXT_PX, type SvgTextMetrics } from './svgText.ts';
import { layoutRuler, placeBarText, placeCaptainLabels, type RulerLayout, type TextBox } from './trackLayout.ts';
import type { SequenceBand, SequenceGeneRow, SequenceGenesView, SequenceMark } from './sequenceGenes.ts';

type GenesView = Extract<SequenceGenesView, { state: 'genes' }>;

/** The zoom levels the buttons step through, and the widest SVG the zoom may make (a 40,000 px drawing is still one scroll region of 400 shapes). */
export const ZOOM_LEVELS: readonly number[] = [1, 2, 4, 8, 16, 32];
export const MAX_CANVAS_PX = 40_000;
/** The narrowest drawing: a box of a phone is at least this wide. */
export const MIN_CANVAS_PX = 240;

/** The zoom levels a box `viewWidth` px wide may use. */
export const zoomLevels = (viewWidth: number): number[] => ZOOM_LEVELS.filter((level) => level === 1 || Math.max(MIN_CANVAS_PX, Math.floor(viewWidth)) * level <= MAX_CANVAS_PX);

/** The drawing's width at a zoom: the box's own width at zoom 1, rounded DOWN so the box never scrolls at rest. */
export const canvasWidthAt = (viewWidth: number | null | undefined, zoom: number): number =>
  Math.max(MIN_CANVAS_PX, Math.floor(typeof viewWidth === 'number' && Number.isFinite(viewWidth) ? viewWidth : 980)) * zoom;

/** The rows of the drawing, in px. */
export const RULER_HEIGHT = 34;
/** The ruler's axis line and the y its labels are centred on. */
export const RULER_LINE_Y = 28;
export const RULER_LABEL_Y = 11;
export const BAND_HEIGHT = 22;
export const GENE_HEIGHT = 22;
const ROW_GAP = 10;
const MARK_HALF = 5;
const MARK_LABEL_GAP = 6;
/** The narrowest an arrow is drawn: a gene narrower than this at the zoom is a plain box, never an arrow with a head wider than its body. */
export const ARROW_MIN_PX = 12;
/** The narrowest a box is drawn: a gene is never lost to a sub-pixel width. */
export const BOX_MIN_PX = 1.5;

export type GeneGroup = 'bgc' | 'whole' | 'outside';

export interface GeneShape {
  locusTag: string;
  path: string;
  x1: number;
  x2: number;
  group: GeneGroup;
  /** The hover text: the gene, its place, its BGCs and CoreFinder's label. */
  title: string;
}

export interface BandShape {
  id: string;
  x1: number;
  x2: number;
  whole: boolean;
  title: string;
  /** Where the text goes (inside the band, else beside it); `null`: no room, the title carries the words. */
  text: { x: number; anchor: 'middle' | 'start' | 'end'; value: string } | null;
}

export interface MarkShape {
  locusTag: string;
  kind: SequenceMark['kind'];
  x: number;
  /** The words under the glyph; `null`: no room (the title and the table carry them). */
  label: TextBox | null;
  text: string;
  title: string;
}

export interface TrackGeometry {
  width: number;
  height: number;
  ruler: RulerLayout;
  /** Row tops, `null` for a row the view has nothing to draw in. */
  bandsY: number | null;
  genesY: number;
  marksY: number | null;
  bands: BandShape[];
  genes: GeneShape[];
  marks: MarkShape[];
}

const groupOf = (row: SequenceGeneRow): GeneGroup => (row.bgcIds.length === 0 ? 'outside' : row.wholeSequenceOnly ? 'whole' : 'bgc');

const geneTitle = (row: SequenceGeneRow): string =>
  [
    `${row.locusTag}, ${row.span} bp`,
    row.bgcIds.length === 0 ? 'outside every BGC' : `in ${row.bgcIds.join(', ')}`,
    row.corefinder !== null ? `CoreFinder: ${row.corefinder.label}` : null,
    ...row.marks.map((mark) => `${mark.text}${mark.state ? `, ${mark.state.word}` : ''}`),
  ]
    .filter((part): part is string => part !== null)
    .join('; ');

/** The outline of a gene `x1` to `x2` px: an arrow in its direction when it is wide enough to carry the head, else a plain box. */
export function geneShapePath(x1: number, x2: number, y: number, height: number, strand: number): string {
  if (x2 - x1 >= ARROW_MIN_PX) return geneArrowShape(x1, x2, y, height, strand).path;
  const right = Math.max(x2, x1 + BOX_MIN_PX);
  return `M ${x1} ${y} L ${right} ${y} L ${right} ${y + height} L ${x1} ${y + height} Z`;
}

function placeBand(band: SequenceBand, x1: number, x2: number, textWidth: number, canvasWidth: number, taken: TextBox[]): BandShape['text'] {
  const gap = 6;
  const free = (box: TextBox): boolean => box.x1 >= 0 && box.x2 <= canvasWidth && taken.every((other) => box.x2 + gap <= other.x1 || other.x2 + gap <= box.x1);
  const inside = placeBarText({ x1, x2 }, textWidth, { minX: 0, maxX: canvasWidth });
  if (inside && free(inside)) {
    taken.push(inside);
    return { x: inside.centre, anchor: 'middle', value: band.label };
  }
  const right: TextBox = { x1: x2 + gap, x2: x2 + gap + textWidth, centre: x2 + gap + textWidth / 2 };
  if (free(right)) {
    taken.push(right);
    return { x: right.x1, anchor: 'start', value: band.label };
  }
  const left: TextBox = { x1: x1 - gap - textWidth, x2: x1 - gap, centre: x1 - gap - textWidth / 2 };
  if (free(left)) {
    taken.push(left);
    return { x: left.x2, anchor: 'end', value: band.label };
  }
  return null;
}

/** Every shape and box of the track at `canvasWidth` px. */
export function sequenceTrackLayout(view: GenesView, canvasWidth: number, metrics: SvgTextMetrics): TrackGeometry {
  const length = Math.max(1, view.length);
  // base 1 is the left edge, the sequence's last base the right edge: 1-based inclusive positions are drawn over their own extent
  const xAt = (zeroBased: number): number => (zeroBased / length) * canvasWidth;
  const ruler = layoutRuler(0, length, canvasWidth, {
    charWidth: metrics.charWidth,
    gap: 8 * metrics.unitsPerPx,
    margin: 4 * metrics.unitsPerPx,
    targetTicks: Math.max(2, Math.round(canvasWidth / 130)),
  });

  const hasBands = view.bands.length > 0;
  const marked = view.rows.filter((row) => row.marks.length > 0);
  const bandsY = hasBands ? RULER_HEIGHT : null;
  const genesY = bandsY === null ? RULER_HEIGHT : bandsY + BAND_HEIGHT + ROW_GAP;
  const marksY = marked.length > 0 ? genesY + GENE_HEIGHT + ROW_GAP : null;
  const labelRoom = marksY === null ? 0 : MARK_HALF * 2 + MARK_LABEL_GAP + metrics.lineHeight;
  const height = Math.ceil((marksY === null ? genesY + GENE_HEIGHT : marksY + labelRoom) + 6);

  const taken: TextBox[] = [];
  const bands: BandShape[] = view.bands.map((band) => {
    const x1 = xAt(band.start - 1);
    const x2 = Math.max(xAt(band.end), x1 + BOX_MIN_PX);
    const textWidth = Array.from(band.label).length * metrics.charWidth;
    return {
      id: band.id,
      x1,
      x2,
      whole: band.whole,
      title: band.whole ? `${band.id}: ${band.label}` : `${band.id}, ${band.start.toLocaleString('en-US')}-${band.end.toLocaleString('en-US')} bp`,
      text: placeBand(band, x1, x2, textWidth, canvasWidth, taken),
    };
  });

  const genes: GeneShape[] = view.rows.map((row) => {
    const x1 = xAt(row.start - 1);
    const x2 = xAt(row.end);
    return { locusTag: row.locusTag, path: geneShapePath(x1, x2, genesY, GENE_HEIGHT, row.strand), x1, x2, group: groupOf(row), title: geneTitle(row) };
  });

  const markRows = marked.map((row) => {
    const centre = xAt((row.start - 1 + row.end) / 2);
    const text = row.marks.map((mark) => mark.text).join(' + ');
    return { row, centre, text, width: Array.from(text).length * metrics.charWidth };
  });
  const labels = placeCaptainLabels(
    markRows.map((item) => ({ x1: item.centre - MARK_HALF, x2: item.centre + MARK_HALF, width: item.width })),
    { canvasWidth, margin: 4 * metrics.unitsPerPx, edgeKeep: 0, clearance: 8 * metrics.unitsPerPx },
  );
  const marks: MarkShape[] = markRows.map((item, index) => ({
    locusTag: item.row.locusTag,
    kind: item.row.marks[0].kind,
    x: item.centre,
    label: labels[index],
    text: item.text,
    title: `${item.row.locusTag}: ${item.row.marks.map((mark) => `${mark.text}${mark.state ? `, ${mark.state.word}` : ''}`).join('; ')}`,
  }));

  return { width: canvasWidth, height, ruler, bandsY, genesY, marksY, bands, genes, marks };
}

/** A mark's glyph: a diamond for a captain, a triangle for another component, an open diamond for a Pfam captain-family gene (the shape says it, never the colour alone). */
export function markGlyph(kind: SequenceMark['kind'], x: number, y: number): string {
  const h = MARK_HALF;
  const centreY = y + h;
  if (kind === 'component') return `M ${x} ${centreY - h} L ${x + h} ${centreY + h} L ${x - h} ${centreY + h} Z`;
  return `M ${x} ${centreY - h} L ${x + h} ${centreY} L ${x} ${centreY + h} L ${x - h} ${centreY} Z`;
}

export const MARK_LABEL_OFFSET = MARK_HALF * 2 + MARK_LABEL_GAP;
export const TRACK_FONT_PX = SVG_TEXT_PX;
