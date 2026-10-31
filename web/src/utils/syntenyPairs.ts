import type { CuratedCollinearity, CuratedPositionBasis, CuratedSyntenyPair, GeneFeature, MibigHit } from '../types/bgc';
import { ruleWords } from './firstDrawableCall.ts';

/**
 * The gene pairs of the synteny tab (T159, T164, T599).
 *
 * Two sources write pairs, and this file is the ONE reader of both. `MibigHit.synteny_genes` holds what KnownClusterBlast scored, in scoring
 * order: `source_locus` (the query CDS), `target_locus` (the reference locus tag) and `identity` (DIAMOND percent identity). Since T164 a pair
 * also holds the position upstream gives its reference gene, `target_start` / `target_end` / `target_strand`: 1-based inclusive, in the REFERENCE
 * CLUSTER's own frame (the database rebases each reference cluster to its MIBiG locus, position 1 being the locus start (the first gene starts there in most entries, not all: BGC0003307's starts at 1211)), not in MIBiG record coordinates and not
 * on the scale of the query BGC. A report written before T164 has none of them, and a view then draws the pairs and the query gene's own
 * coordinates, never where the reference gene sits. Since T599 the rows of FunBGCs (`funbgcs_entry_similarity`, `qualifiers.pairs`) record the
 * same pair, `funsuite-curated-synteny-pair/1` (`CuratedSyntenyPair`), with the curated name of the reference gene and `position_basis` (`genbank`:
 * the entry's own GenBank record; `proteins_csv_order`: NO position, only the gene's order in the entry). A KnownClusterBlast pair reads as a pair
 * of that schema with `position_basis` `kcb_data` (`mibigPairs`), its stored fields untouched.
 *
 * A pair belongs to a gene of this BGC only through its locus tag. A pair whose `source_locus` is not the
 * locus tag of any gene of the BGC is `unplaced`: it is named as such and never matched to another gene
 * (no positional fallback, T159). `order` is the 1-based place of the pair in the report's own list.
 *
 * A reference gene is drawn only where the report records it: `referenceX` is a function of `target_start`,
 * `target_end` and the scale of the drawn pairs, of nothing else (a scan in `frontendGuidelines.test.mjs` holds it to that). A hit is drawn to
 * scale only when EVERY pair of the report has a complete position (`referenceView`); with one missing, the whole hit keeps the ladder, never a
 * half-drawn picture. A FunBGCs entry that has no position at all (`proteins_csv_order`) is drawn as a ladder and says it is gene order only.
 */
export type SyntenyPair = Omit<CuratedSyntenyPair, 'target_strand' | 'query_strand'> & {
  target_strand?: number | null;
  query_strand?: number | null;
};

/** The shape of a FunBGCs row's `pairs` this reader knows (`CURATED_SYNTENY_PAIR_SCHEMA` of `models.py`). */
export const CURATED_PAIR_SCHEMA = 'funsuite-curated-synteny-pair/1';

/** A KnownClusterBlast hit's pairs read as pairs of the one schema (`position_basis` `kcb_data`): new objects, the stored pairs are never changed. */
export const mibigPairs = (hit: Pick<MibigHit, 'synteny_genes'> | null | undefined): SyntenyPair[] =>
  (hit?.synteny_genes ?? []).map((pair) => ({ ...pair, position_basis: 'kcb_data' }));

const BASES: readonly CuratedPositionBasis[] = ['genbank', 'proteins_csv_order', 'kcb_data', 'mibig_protein_order'];

/** The bases that carry no position, only the gene's order in its entry (`CURATED_ORDER_ONLY_BASES` of `models.py`). */
export const isOrderOnlyBasis = (basis: CuratedPositionBasis | null | undefined): boolean => basis === 'proteins_csv_order' || basis === 'mibig_protein_order';

/**
 * What each position basis says of the reference genes' places, in the words the figure's caption and the export use (`POSITION_BASIS_MEANS` of
 * `consolidation/curated_synteny.py`). `order_only` is the basis that has no position at all.
 */
export const POSITION_BASIS_WORDS: Readonly<Record<CuratedPositionBasis, { short: string; means: string }>> = {
  genbank: {
    short: "positions in the entry's own GenBank record",
    means: "the gene's place in the entry's own GenBank record in FunBGCs (1-based inclusive; the record of the entry, not a genome)",
  },
  kcb_data: {
    short: "positions in the reference cluster's own frame",
    means: "the gene's place in the KnownClusterBlast database, in the reference cluster's own frame (position 1 is the MIBiG locus start, where the first gene starts in most entries, not all; 1-based inclusive)",
  },
  proteins_csv_order: {
    short: 'gene order only',
    means: "no position: this FunBGCs entry has no GenBank record, only the order of its genes in FunBGCs' proteins.csv",
  },
  mibig_protein_order: {
    short: 'gene order only',
    means:
      "no position: the order of the MIBiG entry's proteins in the pinned refhits MIBiG database (MIBiG's own FASTA, or the NCBI record's CDS, in record order); the curated MIBiG table holds no gene position",
  },
};

const text = (value: unknown): string | null => (typeof value === 'string' && value.trim() !== '' ? value : null);
const whole = (value: unknown): number | null => (typeof value === 'number' && Number.isInteger(value) && value >= 1 ? value : null);
const real = (value: unknown): number | null => (typeof value === 'number' && Number.isFinite(value) ? value : null);
const isRecord = (value: unknown): value is Record<string, unknown> => typeof value === 'object' && value !== null && !Array.isArray(value);

/** One recorded pair of a FunBGCs row, read strictly: a field that is not what the schema says is `null` and never defaulted; a pair with no locus tag on either side is not a pair (`null`). */
function readPair(raw: unknown): SyntenyPair | null {
  if (!isRecord(raw)) return null;
  const source = text(raw.source_locus);
  const target = text(raw.target_locus);
  if (source === null || target === null) return null;
  const identity = real(raw.identity);
  const basis = BASES.includes(raw.position_basis as CuratedPositionBasis) ? (raw.position_basis as CuratedPositionBasis) : null;
  const strand = (value: unknown): 1 | -1 | null => (value === 1 || value === -1 ? value : null);
  return {
    source_locus: source,
    target_locus: target,
    target_name: text(raw.target_name),
    identity: identity !== null && identity >= 0 && identity <= 100 ? identity : null,
    target_start: whole(raw.target_start),
    target_end: whole(raw.target_end),
    target_strand: strand(raw.target_strand),
    position_basis: basis,
    target_order: whole(raw.target_order),
    target_gene: text(raw.target_gene),
    target_id: text(raw.target_id),
    target_ncbi_protein_id: text(raw.target_ncbi_protein_id),
    query_index: whole(raw.query_index),
  };
}

/**
 * The pairs of a FunBGCs row as the page can draw them: `pairs` (the schema's, in the order recorded), `none` (the row records no pair) or `unknown_schema` (the row
 * names a shape of its pairs this reader does not know, for instance T598's draft: nothing is drawn from it, and the shape is said as recorded). `skipped` counts
 * recorded entries that are not pairs of the schema.
 */
export type CuratedPairsView =
  | { state: 'pairs'; pairs: SyntenyPair[]; skipped: number }
  | { state: 'none' }
  | { state: 'unknown_schema'; schema: string };

export const curatedPairs = (schema: unknown, raw: unknown): CuratedPairsView => {
  if (schema !== CURATED_PAIR_SCHEMA) return { state: 'unknown_schema', schema: text(schema) ?? 'not recorded' };
  const list = Array.isArray(raw) ? raw : [];
  const pairs = list.map(readPair).filter((pair): pair is SyntenyPair => pair !== null);
  return pairs.length === 0 ? { state: 'none' } : { state: 'pairs', pairs, skipped: list.length - pairs.length };
};

/** The position basis the pairs share (`null` when they hold none or hold two: a figure then says nothing of a basis it cannot name). */
export const sharedPositionBasis = (pairs: readonly SyntenyPair[]): CuratedPositionBasis | null => {
  const bases = new Set(pairs.map((pair) => pair.position_basis ?? null));
  return bases.size === 1 ? ([...bases][0] ?? null) : null;
};

/** The name a reference gene carries on its box: the curated symbol, else the curated protein name, else the reference's locus tag (a KnownClusterBlast pair has only the last). */
export const referenceLabel = (pair: SyntenyPair): string => pair.target_gene ?? pair.target_name ?? pair.target_locus;

/** The same name with the gene's place in its entry first where the entry has only an order (`7. gliP`), so a ladder of an order-only entry shows the order it rests on. */
export const referenceBoxLabel = (pair: SyntenyPair): string =>
  isOrderOnlyBasis(pair.position_basis) && pair.target_order !== null && pair.target_order !== undefined ? `${pair.target_order}. ${referenceLabel(pair)}` : referenceLabel(pair);

/** What a pair says of its reference gene in a tooltip or an accessible name: the curated name, the id the reference gives it and, where there is one, its place in the entry. */
export const referenceDescription = (pair: SyntenyPair): string => {
  const named = pair.target_gene ?? null;
  const protein = pair.target_name ?? null;
  const id = pair.target_id && pair.target_id !== pair.target_locus ? `${pair.target_locus}, ${pair.target_id}` : pair.target_locus;
  const what = [named, protein].filter((part, index, all): part is string => part !== null && all.indexOf(part) === index).join(', ');
  return what === '' ? id : `${what} (${id})`;
};

/** How well a match's pairs keep the BGC's gene order, as the page words it (`collinearityView`). Every number is the record's. */
export interface CollinearityView {
  /** `FunSuite heuristic: curated collinearity`, the rule that made it, in words. */
  methodWords: string | null;
  pairs: number;
  positioned: number;
  /** |Kendall tau| of the BGC's gene order against the reference's, or null when it was not measured (`reason` says why). */
  absTau: number | null;
  tau: number | null;
  /** The sign of tau is negative: the reference runs the other way round. Said in `summary` only for one collinear block (the same cluster stored on the other strand, not a rearrangement). */
  reversed: boolean;
  inversions: number | null;
  blocks: number | null;
  blockSizes: number[] | null;
  largestBlock: number | null;
  /** BGC genes between the first and the last paired one that have no pair. */
  extraGenes: number | null;
  spanGenes: number | null;
  reason: string | null;
  /** The record's own numbers in one line, for the page and the export. */
  summary: string;
}

export type CollinearityState = { state: 'not_recorded'; note: string } | { state: 'recorded'; view: CollinearityView };

export const COLLINEARITY_NOT_RECORDED =
  'This report records no collinearity for this match (it was written before the card that made it): nothing is said of how well the genes keep their order.';

const plural = (n: number, one: string, many: string): string => `${n} ${n === 1 ? one : many}`;

/**
 * The collinearity record of a match (`MibigHit.collinearity`, or `qualifiers.collinearity` of a FunBGCs row; data dictionary §5.C) in words, or `not_recorded`
 * when the record is absent or is not that object. The ONE reader of it. `|tau|` is the headline: 1.00 is the same genes in the same order whichever strand the
 * reference is stored on; a low value with many blocks is scattered best hits. It is similarity of gene order, never a claim of orthology.
 */
export const collinearityView = (raw: unknown): CollinearityState => {
  if (!isRecord(raw)) return { state: 'not_recorded', note: COLLINEARITY_NOT_RECORDED };
  const record = raw as unknown as Partial<CuratedCollinearity>;
  const pairs = whole(record.pairs) ?? (record.pairs === 0 ? 0 : null);
  const positioned = whole(record.pairs_positioned) ?? (record.pairs_positioned === 0 ? 0 : null);
  if (pairs === null || positioned === null) return { state: 'not_recorded', note: COLLINEARITY_NOT_RECORDED };
  const count = (value: unknown): number | null => (typeof value === 'number' && Number.isInteger(value) && value >= 0 ? value : null);
  const tau = real(record.kendall_tau);
  const absTau = real(record.kendall_tau_abs);
  const blockSizes = Array.isArray(record.block_sizes) && record.block_sizes.every((n) => whole(n) !== null) ? (record.block_sizes as number[]) : null;
  const inversions = count(record.inversions);
  const blocks = count(record.collinear_blocks);
  const extraGenes = count(record.query_extra_genes);
  const spanGenes = count(record.query_span_genes);
  const reason = text(record.reason);
  const reversed = record.reference_direction === 'reverse';
  const parts: string[] = [];
  if (absTau !== null) {
    // the direction is said only for ONE collinear block: the sign of a tau near zero is noise, a single block that runs backwards is one cluster stored the other way round
    parts.push(`|τ| ${absTau.toFixed(2)}${reversed && blocks === 1 ? ' (the whole reference lies the other way round)' : ''}`);
    if (blocks !== null && blockSizes !== null) {
      parts.push(blocks === 1 ? `1 collinear block of ${plural(blockSizes[0] ?? 0, 'pair', 'pairs')}` : `${blocks} collinear blocks (${blockSizes.join(', ')} pairs)`);
    }
    if (inversions !== null) parts.push(plural(inversions, 'inversion', 'inversions'));
  } else {
    parts.push(`order not measured${reason ? `: ${reason}` : ''}`);
  }
  if (extraGenes !== null) parts.push(`${plural(extraGenes, 'BGC gene', 'BGC genes')} inside the matched span with no pair`);
  return {
    state: 'recorded',
    view: {
      methodWords: ruleWords(record.method),
      pairs,
      positioned,
      absTau,
      tau,
      reversed,
      inversions,
      blocks,
      blockSizes,
      largestBlock: count(record.largest_block_pairs),
      extraGenes,
      spanGenes,
      reason,
      summary: parts.join(' · '),
    },
  };
};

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
  | { mode: 'scale'; scale: ReferenceScale; recorded: number; positioned: number; basis: CuratedPositionBasis | null }
  | { mode: 'ladder'; recorded: number; positioned: number; basis: CuratedPositionBasis | null };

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
  const basis = sharedPositionBasis(all);
  if (all.length === 0 || positioned !== all.length || placed.length === 0) {
    return { mode: 'ladder', recorded: all.length, positioned, basis };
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
  return { mode: 'scale', scale: { lo, hi, span: hi - lo + 1 }, recorded: all.length, positioned, basis };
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

/**
 * The references the figure can compare a BGC with: the KnownClusterBlast hit (MIBiG), an entry of the fungal MIBiG 5.0rc1 set matched by BGC Annotate's `reference_homology` (T480,
 * drawn since T615) and an entry of FunBGCs matched by BGC Annotate (T599).
 */
export type SyntenyReferenceKind = 'mibig' | 'mibig_entry' | 'funbgcs';

/** What each reference is called in the figure's words, how its pairs are ordered and which frame their positions are in. */
export const SYNTENY_REFERENCES: Readonly<Record<SyntenyReferenceKind, { name: string; pairsName: string; orderWords: string; frameShort: string }>> = {
  mibig: {
    name: 'MIBiG',
    pairsName: 'KnownClusterBlast gene',
    orderWords: 'scoring order',
    frameShort: "the reference cluster's own frame",
  },
  mibig_entry: {
    name: 'MIBiG entry',
    pairsName: 'MIBiG entry gene',
    orderWords: "the order of this BGC's genes",
    frameShort: "the entry's own gene order",
  },
  funbgcs: {
    name: 'FunBGCs',
    pairsName: 'FunBGCs gene',
    orderWords: "the order of this BGC's genes",
    frameShort: "the entry's own GenBank record",
  },
};

/**
 * Which reference the figure draws: the one the person chose where the report holds it, else the MIBiG hit when there is one (it is in the dataset and needs no
 * request), else a MIBiG 5.0rc1 entry, else a FunBGCs entry; `null` when the report holds none. A choice for a reference the report does not hold (another BGC's) is not followed.
 */
export const pickReference = (
  chosen: SyntenyReferenceKind | null,
  hasMibig: boolean,
  hasFunbgcs: boolean,
  hasMibigEntry = false,
): SyntenyReferenceKind | null => {
  if (chosen === 'funbgcs' && hasFunbgcs) return 'funbgcs';
  if (chosen === 'mibig_entry' && hasMibigEntry) return 'mibig_entry';
  if (chosen === 'mibig' && hasMibig) return 'mibig';
  return hasMibig ? 'mibig' : hasMibigEntry ? 'mibig_entry' : hasFunbgcs ? 'funbgcs' : null;
};

export interface SyntenyCaptionInput {
  reference: SyntenyReferenceKind;
  mode: 'scale' | 'ladder';
  basis: CuratedPositionBasis | null;
  /** Every pair the report records for the match, drawn or not. */
  totalPairs: number;
  /** The pairs that have a complete reference position, and the pairs recorded (`ReferenceView.positioned` / `recorded`). */
  positioned: number;
  recorded: number;
}

/**
 * The sentence under the figure: what is drawn, in which frame, and what is not (T164's words for a KnownClusterBlast hit, kept as they were; T599's for a
 * FunBGCs entry: the entry's own GenBank record, or gene order only where the entry has no record). A ladder says why it is one: no position is recorded for
 * the pairs, only for some of them, or the entry has no position at all. Never a position or a distance the report does not hold.
 */
export const syntenyCaption = (input: SyntenyCaptionInput): string => {
  const { reference, mode, basis, totalPairs, positioned, recorded } = input;
  const pairs = `${totalPairs} ${SYNTENY_REFERENCES[reference].pairsName} ${totalPairs === 1 ? 'pair' : 'pairs'}`;
  const listed = `listed in ${SYNTENY_REFERENCES[reference].orderWords} (the numbers)`;
  const identity = 'The percentage is DIAMOND identity.';
  if (reference === 'mibig') {
    if (mode === 'scale') {
      return `${pairs}, ${listed}. The reference genes are drawn at the positions recorded for them, in bases of the reference cluster itself (counted from its first gene; not coordinates of the MIBiG record), on a scale of their own: only the reference genes that matched a query gene are drawn, not the rest of the reference cluster. Query genes show their real coordinates and strand in this BGC, a different scale, so distances cannot be compared between the two sides. ${identity}`;
    }
    return `${pairs}, ${listed} and not to scale: ${positioned === 0 ? 'reference positions are not recorded' : `reference positions are recorded for only ${positioned} of the ${recorded} pairs, so no reference gene is placed`}. Query genes show their real coordinates and strand in this BGC; the percentage is DIAMOND identity.`;
  }
  if (reference === 'mibig_entry') {
    if (mode === 'scale') {
      return `${pairs}, ${listed}. The reference genes are drawn at the positions recorded for them, in bases of the reference cluster itself (counted from the start of its locus in the KnownClusterBlast data of MIBiG 5.0rc1, a pre-release; not coordinates of the MIBiG record), on a scale of their own: only the reference genes that matched a query gene are drawn, not the rest of the entry. Query genes show their real coordinates and strand in this BGC, a different scale, so distances cannot be compared between the two sides. ${identity}`;
    }
    if (basis === 'mibig_protein_order') {
      return `${pairs}, ${listed}, gene order only: the curated MIBiG table holds no gene position for this entry, so its genes have an order in the entry and no position, and nothing is drawn to scale. The number before each reference gene is its place in the entry. Query genes show their real coordinates and strand in this BGC; the percentage is DIAMOND identity.`;
    }
    return `${pairs}, ${listed} and not to scale: the order of the entry's genes is not recorded for these pairs. Query genes show their real coordinates and strand in this BGC; the percentage is DIAMOND identity.`;
  }
  if (mode === 'scale') {
    return `${pairs}, ${listed}. The reference genes are drawn at the positions recorded for them, in bases of the entry's own GenBank record in FunBGCs (1-based; the record of the entry, not a genome), on a scale of their own: only the reference genes that matched a query gene are drawn, not the rest of the entry. Query genes show their real coordinates and strand in this BGC, a different scale, so distances cannot be compared between the two sides. ${identity}`;
  }
  if (basis === 'proteins_csv_order') {
    return `${pairs}, ${listed}, gene order only: this FunBGCs entry has no GenBank record, so its genes have an order in the entry and no position, and nothing is drawn to scale. The number before each reference gene is its place in the entry. Query genes show their real coordinates and strand in this BGC; the percentage is DIAMOND identity.`;
  }
  return `${pairs}, ${listed} and not to scale: ${positioned === 0 ? 'reference positions are not recorded' : `reference positions are recorded for only ${positioned} of the ${recorded} pairs, so no reference gene is placed`}. Query genes show their real coordinates and strand in this BGC; the percentage is DIAMOND identity.`;
};

/** The subtitle of the exported figure: the reference, what is drawn, and the match's similarity as the producer states it. */
export const syntenyExportSubtitle = (
  reference: SyntenyReferenceKind,
  mode: 'scale' | 'ladder',
  basis: CuratedPositionBasis | null,
  similarity: string,
): string => {
  if (mode === 'scale') return `${similarity} • reference genes at recorded positions, own scale, matched genes only; query scale differs`;
  if (reference === 'funbgcs' && basis === 'proteins_csv_order') return `${similarity} • gene order only: this entry has no GenBank record, pairs in the order of the BGC's genes, not to scale`;
  if (reference === 'mibig_entry') {
    return basis === 'mibig_protein_order'
      ? `${similarity} • gene order only: the curated MIBiG table holds no gene position, pairs in the order of the BGC's genes, not to scale`
      : `${similarity} • entry gene order not recorded: pairs in the order of the BGC's genes, not to scale`;
  }
  return reference === 'mibig'
    ? `${similarity} • reference positions not recorded: pairs in KnownClusterBlast scoring order, not to scale`
    : `${similarity} • reference positions not recorded: pairs in the order of the BGC's genes, not to scale`;
};

/** What the figure says when an entry's row (FunBGCs, or since T615 MIBiG 5.0rc1) holds no pair it can draw: the row records none, or records them in a shape this reader does not know (nothing is drawn from it). */
export const noPairsWords = (view: CuratedPairsView, accession: string): string =>
  view.state === 'unknown_schema'
    ? `The pairs of ${accession} are recorded in a shape this page does not read (${view.schema === 'not recorded' ? 'an older shape that names no schema' : view.schema}; it reads ${CURATED_PAIR_SCHEMA}), so nothing is drawn from them. Run BGC Annotate again on this sample to record them in the current shape.`
    : `This report holds no gene pairs for ${accession}, so there is nothing to draw.`;

/** A KnownClusterBlast hit's collinearity (`MibigHit.collinearity`, written by the consolidation), in words; `not_recorded` for a report written before T599 or no hit. */
export const mibigCollinearity = (hit: Pick<MibigHit, 'collinearity'> | null | undefined): CollinearityState => collinearityView(hit?.collinearity);

/**
 * What one pair says of where its reference gene is, in a tooltip or an accessible name: the position text the caller formatted (`text`, from `referencePosition`) in the frame it
 * is in, the gene's number in the entry where the entry has an order and no position, else that the position is not recorded. Never a position the report does not hold.
 */
export const referencePlaceWords = (pair: SyntenyPair, text: string | null, frame: string): string =>
  text !== null
    ? `the reference gene is at ${text} in ${frame}`
    : isOrderOnlyBasis(pair.position_basis)
      ? `the reference gene is number ${pair.target_order ?? 'unknown'} of the entry: gene order only, no position`
      : 'the reference position is not recorded';
