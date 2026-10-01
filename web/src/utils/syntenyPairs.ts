import type { GeneFeature, MibigHit } from '../types/bgc';

/**
 * The gene pairs of the MIBiG synteny tab (T159).
 *
 * `MibigHit.synteny_genes` holds what KnownClusterBlast scored, in scoring order: `source_locus` (the
 * query CDS), `target_locus` (the reference locus tag) and `identity` (DIAMOND percent identity). That is
 * all it holds: no reference position and no reference strand are recorded, so a view can draw the pairs
 * and the query gene's own coordinates, never where the reference gene sits.
 *
 * A pair belongs to a gene of this BGC only through its locus tag. A pair whose `source_locus` is not the
 * locus tag of any gene of the BGC is `unplaced`: it is named as such and never matched to another gene
 * (no positional fallback, T159). `order` is the 1-based place of the pair in the report's own list.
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
