/**
 * The one-row gene strip of a cluster page, as data (T798, `docs/redesign/proposal.md` §6.2 and §6.12, mock-ups `a1`, `a6` and `b1`; the worked example is `gene_strip` of
 * `docs/redesign/tools/build_mockups.py`).
 *
 * A cluster page opens on this strip, not on the full three-track figure: every gene of the cluster on ONE axis, from the first base of the first gene (or of the cluster, when it begins
 * earlier) to the last, drawn to scale and coloured by the role the page shows (`utils/geneColour.ts` `geneRole`: BGC Annotate's, else the BGC Mining tools'), with one legend entry and
 * a count for each role and a button that opens the full track. Pure: the cluster, the selected gene and the width of the drawing come in, shapes and words go out, so
 * `geneStrip.test.mjs` runs it over real records without a browser.
 *
 * - ONE UNIT IS ONE CSS PX. The drawing is as wide as its box (`stripCanvasWidth`, rounded down), as the full track's canvas is (T197): an arrowhead is `STRIP_HEAD_MAX_PX` wide at
 *   every width and never squeezed, and a gene is where the record puts it (`stripX`: 1-based inclusive coordinates, a gene that ends at the last base of the axis ends at its right edge).
 * - NO GENE IS LOST: a gene narrower than `STRIP_GENE_MIN_PX` is drawn that wide; a gene whose strand is not recorded is a plain box (`utils/geneStrand.ts`), never an arrow facing a way
 *   the report does not say.
 * - A ROLE IS NEVER TOLD BY COLOUR ALONE: the legend names each role with its count, the gene of an unknown role is an OUTLINE (`isOpenRole`), and every shape has its words in a title.
 * - NOTHING IS INVENTED: a cluster with no gene record has no strip (`geneStripView` answers `null`), the page says so and offers the full track, which holds the tool evidence.
 */
import type { ConsolidatedBGC, GeneFeature } from '../types/bgc';
import { geneIdentity, geneProduct } from './annotationRecord.ts';
import { geneRole, isOpenRole, roleTally, ROLE_SOURCE_WORDS } from './geneColour.ts';
import type { RoleSource } from './geneColour.ts';
import { knownStrand, strandWords } from './geneStrand.ts';

/** The height of the drawing in px, the row the genes lie on and the height of a gene's body. */
export const STRIP_HEIGHT = 56;
export const STRIP_MID_Y = 28;
export const STRIP_BODY_TOP = 16;
export const STRIP_BODY_BOTTOM = 40;
/** The longest arrowhead, in px; a gene shorter than twice that has a head of half its width. */
export const STRIP_HEAD_MAX_PX = 9;
/** The narrowest a gene is drawn: a gene is never lost to a sub-pixel width. */
export const STRIP_GENE_MIN_PX = 1.5;
/** The width of the drawing until its box has been measured (a server render, the first frame of a test), and the least a box of a phone gives it. */
export const STRIP_DEFAULT_WIDTH = 1200;
export const STRIP_MIN_WIDTH = 160;

/** What a cluster with no gene record says in place of the strip (the full track says the same words, `NO_GENE_RECORDS_TEXT`: a test keeps them equal). */
export const STRIP_NO_GENES_TEXT = 'No gene records for this BGC';

/** The button that opens the full three-track figure, and the one in the full figure's card that returns to the strip. */
export const SHOW_FULL_TRACK_WORDS = 'Show the full track';
export const SHOW_STRIP_WORDS = 'Show the one-row strip';

/** The drawing's width: the box's own width rounded DOWN (so the box never scrolls at rest), at least `STRIP_MIN_WIDTH`; `STRIP_DEFAULT_WIDTH` until it is measured. */
export const stripCanvasWidth = (boxWidth: number | null | undefined): number =>
  typeof boxWidth === 'number' && Number.isFinite(boxWidth) && boxWidth > 0 ? Math.max(STRIP_MIN_WIDTH, Math.floor(boxWidth)) : STRIP_DEFAULT_WIDTH;

/** The axis of the strip: the first base of the first gene (or of the cluster, when it begins earlier) to the last base of the last gene (or of the cluster). 1-based inclusive. */
export function stripAxis(bgc: Pick<ConsolidatedBGC, 'max_start' | 'max_end' | 'genes'>): { low: number; high: number } {
  const starts = [bgc.max_start, ...bgc.genes.map((gene) => gene.start)].filter((value) => Number.isFinite(value));
  const ends = [bgc.max_end, ...bgc.genes.map((gene) => gene.end)].filter((value) => Number.isFinite(value));
  const low = Math.min(...starts);
  const high = Math.max(...ends);
  return { low, high: Math.max(low, high) };
}

/** The x of the left edge of base `bp` on an axis from `low` to `high` drawn `width` px wide; `bp = high + 1` is the right edge. */
export const stripX = (bp: number, axis: { low: number; high: number }, width: number): number => ((bp - axis.low) / (axis.high - axis.low + 1)) * width;

const fixed = (value: number): string => (Math.round(value * 10) / 10).toFixed(1);

/** The outline of one gene from `x1` to `x2`: the arrow's head at the right for strand 1, at the left for -1, and a plain box for a strand the report does not record. */
export function stripShapePoints(x1: number, x2: number, strand: number | null | undefined): string {
  const left = x1;
  const right = Math.max(x2, x1 + STRIP_GENE_MIN_PX);
  const head = Math.min(STRIP_HEAD_MAX_PX, (right - left) / 2);
  const known = knownStrand(strand);
  const top = STRIP_BODY_TOP;
  const bottom = STRIP_BODY_BOTTOM;
  const corners: Array<[number, number]> =
    known === 1
      ? [[left, top], [right - head, top], [right, STRIP_MID_Y], [right - head, bottom], [left, bottom]]
      : known === -1
        ? [[right, top], [left + head, top], [left, STRIP_MID_Y], [left + head, bottom], [right, bottom]]
        : [[left, top], [right, top], [right, bottom], [left, bottom]];
  return corners.map(([x, y]) => `${fixed(x)},${y}`).join(' ');
}

export interface StripShape {
  locusTag: string;
  /** The `points` of a `<polygon>`. */
  points: string;
  x1: number;
  x2: number;
  fill: string;
  stroke: string;
  /** Drawn as a dashed outline: the gene's role is unknown (`isOpenRole`). */
  open: boolean;
  selected: boolean;
  /** The words of the shape: the gene (its name, then its locus tag), its product, its role and where it lies. */
  title: string;
}

export interface StripLegendEntry {
  key: string;
  /** The role's words, with its source when the genes' roles come from both sources. */
  label: string;
  count: number;
  fill: string;
  stroke: string;
  open: boolean;
}

export interface GeneStripView {
  width: number;
  height: number;
  /** The coordinates at the two ends of the axis, as printed (`278,179`). */
  axisStart: string;
  axisEnd: string;
  /** `Redu_c0002, 22 genes by role (BGC Annotate)`. */
  caption: string;
  shapes: StripShape[];
  legend: StripLegendEntry[];
  /** The accessible name of the figure: the cluster, its gene count and every role with its count. */
  ariaLabel: string;
}

const bp = (value: number): string => value.toLocaleString('en-US');
const genesWords = (count: number): string => `${count} ${count === 1 ? 'gene' : 'genes'}`;

/** The source of the genes' roles in words: BGC Annotate's, the BGC Mining tools', or both (a gene BGC Annotate has no summary of takes the tools' role). */
export function roleSourceWords(sources: ReadonlySet<RoleSource>): string {
  if (sources.has('annotate') && sources.has('mining')) return `${ROLE_SOURCE_WORDS.annotate}, else ${ROLE_SOURCE_WORDS.mining}`;
  return sources.has('mining') ? ROLE_SOURCE_WORDS.mining : ROLE_SOURCE_WORDS.annotate;
}

/** `GeneFeature`'s words in a tooltip: `gliZ, AFUA_6G09630: zinc cluster transcription factor (Regulation), 2,711,018 to 2,712,456 bp, plus strand`. */
function shapeTitle(gene: GeneFeature, roleLabel: string): string {
  const identity = geneIdentity(gene);
  return `${identity.nameWithLocusTag}: ${geneProduct(gene).name} (${roleLabel}), ${bp(gene.start)} to ${bp(gene.end)} bp, ${strandWords(gene.strand)}`;
}

/**
 * The strip of `bgc` drawn `width` px wide, with the gene `selectedLocusTag` marked; `null` for a cluster with no gene record (nothing is drawn over nothing).
 * The genes are drawn in the order the report lists them, so one that overlaps its neighbour is over it, as on the full track.
 */
export function geneStripView(bgc: ConsolidatedBGC, selectedLocusTag: string | null | undefined, width: number = STRIP_DEFAULT_WIDTH): GeneStripView | null {
  const genes = bgc.genes ?? [];
  if (genes.length === 0) return null;
  const axis = stripAxis(bgc);
  const sources = new Set<RoleSource>();
  const shapes: StripShape[] = genes.map((gene) => {
    const role = geneRole(gene, bgc);
    sources.add(role.source);
    const x1 = stripX(gene.start, axis, width);
    const x2 = stripX(gene.end + 1, axis, width);
    return {
      locusTag: gene.locus_tag,
      points: stripShapePoints(x1, x2, gene.strand),
      x1,
      x2: Math.max(x2, x1 + STRIP_GENE_MIN_PX),
      fill: role.bg,
      stroke: role.border,
      open: isOpenRole(role),
      selected: selectedLocusTag !== null && selectedLocusTag !== undefined && gene.locus_tag === selectedLocusTag,
      title: shapeTitle(gene, role.label),
    };
  });
  const bothSources = sources.size > 1;
  const legend: StripLegendEntry[] = roleTally(genes, bgc).map((entry) => ({
    key: entry.named,
    label: bothSources ? entry.named : entry.label,
    count: entry.count,
    fill: entry.bg,
    stroke: entry.border,
    open: entry.open,
  }));
  const sourceWords = roleSourceWords(sources);
  return {
    width,
    height: STRIP_HEIGHT,
    axisStart: bp(axis.low),
    axisEnd: bp(axis.high),
    caption: `${bgc.scaffold}, ${genesWords(genes.length)} by role (${sourceWords})`,
    shapes,
    legend,
    ariaLabel: `Gene map of ${bgc.consolidated_id}: ${genesWords(genes.length)}. ${legend.map((entry) => `${entry.label} ${entry.count}`).join(', ')}.`,
  };
}
