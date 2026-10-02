import type { GeneFeature, MibigHit } from '../types/bgc';

/**
 * The gene pairs of the MIBiG synteny tab (T159, T164).
 *
 * `MibigHit.synteny_genes` holds what KnownClusterBlast scored, in scoring order: `source_locus` (the
 * query CDS), `target_locus` (the reference locus tag) and `identity` (DIAMOND percent identity). Since T164
 * a pair also holds the position upstream gives its reference gene, `target_start` / `target_end` /
 * `target_strand`: 1-based inclusive, in the REFERENCE CLUSTER's own frame (the database rebases each
 * reference cluster so that its first gene starts at 1), not in MIBiG record coordinates and not on the
 * scale of the query BGC. A report written before T164 has none of them, and a view then draws the pairs
 * and the query gene's own coordinates, never where the reference gene sits.
 *
 * A pair belongs to a gene of this BGC only through its locus tag. A pair whose `source_locus` is not the
 * locus tag of any gene of the BGC is `unplaced`: it is named as such and never matched to another gene
 * (no positional fallback, T159). `order` is the 1-based place of the pair in the report's own list.
 *
 * A reference gene is drawn only where the report records it: `referenceX` is a function of `target_start`,
 * `target_end` and the scale of the drawn pairs, of nothing else (a scan in `frontendGuidelines.test.mjs`
 * holds it to that). A hit is drawn to scale only when EVERY pair of the report has a complete position
 * (`referenceView`); with one missing, the whole hit keeps the ladder, never a half-drawn picture.
 */
export type SyntenyPair = NonNullable<MibigHit['synteny_genes']>[number];

export interface PlacedPair {
  order: number;
  pair: SyntenyPair;
  gene: GeneFeature;
}

export interface UnplacedPair {
  order: number;
  pair: SyntenyPair;
}

export interface SyntenyLadder {
  placed: PlacedPair[];
  unplaced: UnplacedPair[];
}

export const syntenyLadder = (
  genes: readonly GeneFeature[],
  pairs: readonly SyntenyPair[] | null | undefined,
): SyntenyLadder => {
  const byLocusTag = new Map<string, GeneFeature>();
  for (const gene of genes) {
    if (typeof gene.locus_tag === 'string' && gene.locus_tag !== '' && !byLocusTag.has(gene.locus_tag)) {
      byLocusTag.set(gene.locus_tag, gene);
    }
  }
  const ladder: SyntenyLadder = { placed: [], unplaced: [] };
  (pairs ?? []).forEach((pair, index) => {
    const order = index + 1;
    const gene = typeof pair.source_locus === 'string' ? byLocusTag.get(pair.source_locus) : undefined;
    if (gene) ladder.placed.push({ order, pair, gene });
    else ladder.unplaced.push({ order, pair });
  });
  return ladder;
};

/** DIAMOND percent identity as the figure prints it (`99%`), or `n/a` when the report holds no number. */
export const identityLabel = (identity: number | null | undefined): string =>
  typeof identity === 'number' && Number.isFinite(identity) ? `${identity.toFixed(0)}%` : 'n/a';

/** The recorded position of a reference gene: 1-based inclusive in its reference cluster, strand `1` / `-1`. */
export interface ReferencePosition {
  start: number;
  end: number;
  strand: 1 | -1;
}

/**
 * The reference gene's position as the report records it, or `null` when the pair has none (a report
 * written before T164) or an incomplete or impossible one: both ends integers with `1 <= start <= end` and a
 * strand of `1` or `-1`. Nothing is derived or defaulted.
 */
export const referencePosition = (pair: SyntenyPair): ReferencePosition | null => {
  const { target_start: start, target_end: end, target_strand: strand } = pair;
  if (typeof start !== 'number' || typeof end !== 'number' || !Number.isInteger(start) || !Number.isInteger(end)) {
    return null;
  }
  if (start < 1 || end < start) return null;
  if (strand !== 1 && strand !== -1) return null;
  return { start, end, strand };
};

/** The span the matched reference genes cover, `lo` to `hi` bases inclusive (`span = hi - lo + 1`). */
export interface ReferenceScale {
  lo: number;
  hi: number;
  span: number;
}

export type ReferenceView =
  | { mode: 'scale'; scale: ReferenceScale; recorded: number; positioned: number }
  | { mode: 'ladder'; recorded: number; positioned: number };

/**
 * How the reference side of the tab is drawn. `scale` only when the report records a complete position for
 * every one of its pairs (`recorded`, the placed and the unplaced ones) and at least one pair is drawn: the
 * scale then runs from the first base of the first drawn reference gene to the last base of the last one.
 * Otherwise `ladder`, the T159 figure: a report written before T164 (no pair has a position) and a hit with
 * only some of them are both drawn as pairs in scoring order, not to scale. `positioned` counts the pairs
 * that have a complete position.
 */
export const referenceView = (
  pairs: readonly SyntenyPair[] | null | undefined,
  placed: readonly PlacedPair[],
): ReferenceView => {
  const all = pairs ?? [];
  const positioned = all.filter((pair) => referencePosition(pair) !== null).length;
  if (all.length === 0 || positioned !== all.length || placed.length === 0) {
    return { mode: 'ladder', recorded: all.length, positioned };
  }
  let lo = Infinity;
  let hi = -Infinity;
  for (const { pair } of placed) {
    const position = referencePosition(pair);
    if (position) {
      lo = Math.min(lo, position.start);
      hi = Math.max(hi, position.end);
    }
  }
  return { mode: 'scale', scale: { lo, hi, span: hi - lo + 1 }, recorded: all.length, positioned };
};

/**
 * Where a reference gene sits in a lane `laneWidth` wide that stands for `scale`: the left edge of its first
 * base and the right edge of its last one. A function of the recorded `start` and `end` and of the scale, of
 * nothing else.
 */
export const referenceX = (
  position: Pick<ReferencePosition, 'start' | 'end'>,
  scale: ReferenceScale,
  laneWidth: number,
): { x1: number; x2: number } => ({
  x1: ((position.start - scale.lo) / scale.span) * laneWidth,
  x2: ((position.end - scale.lo + 1) / scale.span) * laneWidth,
});

/** Round numbers of a ruler: 1, 2 and 5 times a power of ten. */
const niceStep = (atLeast: number): number => {
  const floor = Math.max(1, atLeast);
  const power = 10 ** Math.floor(Math.log10(floor));
  for (const factor of [1, 2, 5, 10]) {
    if (power * factor >= floor) return power * factor;
  }
  return power * 10;
};

/**
 * The ruler of the reference lane: positions (bases in the reference cluster) at round numbers inside the
 * scale, at least `minGapPx` apart on a lane `laneWidth` wide, each with the x of the left edge of its base.
 */
export const referenceTicks = (
  scale: ReferenceScale,
  laneWidth: number,
  minGapPx: number,
): Array<{ position: number; x: number }> => {
  const step = niceStep((minGapPx / laneWidth) * scale.span);
  const ticks: Array<{ position: number; x: number }> = [];
  for (let position = Math.ceil(scale.lo / step) * step; position <= scale.hi; position += step) {
    ticks.push({ position, x: ((position - scale.lo) / scale.span) * laneWidth });
  }
  return ticks;
};

/**
 * The polygon of a gene arrow spanning `x1` to `x2` between `top` and `bottom`: the head at the right end
 * for strand `1`, at the left end for `-1`, `headLength` long but never more than 60 % of the gene so a short
 * gene stays an arrow; a plain box for any other strand (none is assumed).
 */
export const arrowPoints = (
  x1: number,
  x2: number,
  top: number,
  bottom: number,
  strand: number,
  headLength: number,
): string => {
  const middle = (top + bottom) / 2;
  const head = Math.min(headLength, (x2 - x1) * 0.6);
  if (strand === 1) return `${x1},${top} ${x2 - head},${top} ${x2},${middle} ${x2 - head},${bottom} ${x1},${bottom}`;
  if (strand === -1) return `${x1 + head},${top} ${x2},${top} ${x2},${bottom} ${x1 + head},${bottom} ${x1},${middle}`;
  return `${x1},${top} ${x2},${top} ${x2},${bottom} ${x1},${bottom}`;
};
