/**
 * A gene's strand as the views show it (T165, T176). The report records `1`, `-1` or `0`, "not recorded":
 * `consolidation/merger.py` writes `0` for a CDS whose parts lie on both strands, the GFF3 reader of `genome_io.py`
 * keeps a `.` or `?` as `0` and the GFF3 export writes `.` for it. The model types it as a plain `int`, so a report
 * from another producer, an older one (written before T176 it holds `1` for those genes) or a hand-edited one can
 * carry any number. The track used to draw such a gene as a forward gene (`gene.strand || 1`) and the tables printed
 * it as `-`: an invented orientation. Here an orientation is known only for exactly `1` or `-1`; anything else is
 * "not recorded", drawn without an arrowhead (as the synteny figure already did, T164) and worded as such.
 */

export type KnownStrand = 1 | -1;

export const STRAND_NOT_RECORDED = 'strand not recorded';

/** The orientation, or `null` when the report does not record one (`0`, a missing value, anything but 1 and -1). */
export const knownStrand = (strand: number | null | undefined): KnownStrand | null =>
  strand === 1 ? 1 : strand === -1 ? -1 : null;

/** `+`, `-`, or `?` for a strand that is not recorded (the compact form of the synteny figure). */
export const strandSign = (strand: number | null | undefined): string => {
  const known = knownStrand(strand);
  return known === 1 ? '+' : known === -1 ? '-' : '?';
};

/** `+`, `-`, or `strand not recorded`: what a table cell puts in its parentheses. */
export const strandMark = (strand: number | null | undefined): string => {
  const known = knownStrand(strand);
  return known === null ? STRAND_NOT_RECORDED : known === 1 ? '+' : '-';
};

/** `+ strand`, `- strand`, or `strand not recorded`: the clause of a sentence. */
export const strandClause = (strand: number | null | undefined): string =>
  knownStrand(strand) === null ? STRAND_NOT_RECORDED : `${strandMark(strand)} strand`;

/** `Strand: +`, `Strand: -`, or `strand not recorded`: the phrase of a tooltip. */
export const strandPhrase = (strand: number | null | undefined): string =>
  knownStrand(strand) === null ? STRAND_NOT_RECORDED : `Strand: ${strandMark(strand)}`;

/** `plus strand`, `minus strand`, or `strand not recorded`: the words of an accessible name. */
export const strandWords = (strand: number | null | undefined): string => {
  const known = knownStrand(strand);
  return known === null ? STRAND_NOT_RECORDED : known === 1 ? 'plus strand' : 'minus strand';
};

/** Longest arrowhead of a gene on the track, in px. */
export const GENE_HEAD_MAX = 10;

export interface GeneArrowShape {
  /** The outline (`d` of a `<path>`): an arrow in the gene's direction, or a plain box when the strand is not recorded. */
  path: string;
  /**
   * The corners of `path`, in its order (a convex pentagon, or the four corners of the box): what a ring drawn outside the
   * outline is offset from (`utils/selectedStroke` `outsetPolygonPath`, T181).
   */
  points: ReadonlyArray<readonly [number, number]>;
  /** Length of the arrowhead, `0` for a box. */
  headWidth: number;
  /** Width the gene is laid out in: at least 12 px so a short gene stays visible. */
  width: number;
  /** Centre of the gene's body, where its label goes (the head's quarter is left to the arrow). */
  centerX: number;
}

/**
 * The shape of a gene spanning `xLeft` to `xRight` on a track `height` high whose top edge is `y`: the head at the
 * right end for strand `1`, at the left end for `-1` (never more than 35 % of the gene), and a headless box for any
 * other value. `xLeft <= xRight`.
 */
export const geneArrowShape = (
  xLeft: number,
  xRight: number,
  y: number,
  height: number,
  strand: number | null | undefined,
): GeneArrowShape => {
  const known = knownStrand(strand);
  const width = Math.max(12, xRight - xLeft);
  const headWidth = known === null ? 0 : Math.min(GENE_HEAD_MAX, width * 0.35);
  const middle = y + height / 2;
  const bottom = y + height;
  const points: ReadonlyArray<readonly [number, number]> =
    known === 1
      ? [[xLeft, y], [xRight - headWidth, y], [xRight, middle], [xRight - headWidth, bottom], [xLeft, bottom]]
      : known === -1
        ? [[xRight, y], [xLeft + headWidth, y], [xLeft, middle], [xLeft + headWidth, bottom], [xRight, bottom]]
        : [[xLeft, y], [xRight, y], [xRight, bottom], [xLeft, bottom]];
  const path = `M ${points.map(([px, py]) => `${px} ${py}`).join(' L ')} Z`;
  const centerX = xLeft + width / 2 - (known === 1 ? headWidth / 4 : known === -1 ? -headWidth / 4 : 0);
  return { path, points, headWidth, width, centerX };
};
