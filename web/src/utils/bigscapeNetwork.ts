import type { BigscapeEdge, BigscapeMetadata, ConsolidatedSampleReport } from '../types/bgc';

/**
 * Reads the consolidation's BiG-SCAPE run (`metadata.bigscape`, data dictionary §1.A) for the GCF
 * network (T64). Nothing here computes a distance or a family: every value is BiG-SCAPE's.
 */

/** One drawn edge: the smallest BiG-SCAPE distance between the records of two consolidated BGCs. */
export interface BgcDistanceEdge {
  /** `consolidated_id` of one end; `source < target` in string order. */
  source: string;
  target: string;
  /** Smallest distance over the collapsed record pairs, as BiG-SCAPE wrote it (two decimals). */
  distance: number;
  /** BiG-SCAPE bin of that pair. */
  bin: string;
  /** Record pairs collapsed into this edge. */
  pairs: number;
}

export interface CollapsedBigscapeEdges {
  edges: BgcDistanceEdge[];
  /** Pairs with an end that no consolidated BGC holds (`source_bgc` / `target_bgc` null). */
  unmapped: number;
  /** Pairs whose two records belong to the same consolidated BGC. */
  sameBgc: number;
}

/** The report's BiG-SCAPE run record, or null when the report has none (skipped, or pre-T48). */
export const readBigscapeMetadata = (
  report: Pick<ConsolidatedSampleReport, 'metadata'>
): BigscapeMetadata | null => {
  const meta = report.metadata?.bigscape;
  if (!meta || typeof meta !== 'object') return null;
  return meta.status === 'completed' || meta.status === 'skipped' ? meta : null;
};

/** The run's GCF cutoff; null unless the run completed and recorded one. */
export const bigscapeCutoff = (meta: BigscapeMetadata | null): number | null =>
  meta?.status === 'completed' && typeof meta.cutoff === 'number' && Number.isFinite(meta.cutoff)
    ? meta.cutoff
    : null;

/** The BiG-SCAPE version of `method: upstream:big-scape@<version>`, or null. */
export const bigscapeVersion = (meta: BigscapeMetadata | null): string | null => {
  const match = /^upstream:big-scape@(\S+)$/i.exec(meta?.method ?? '');
  return match ? match[1] : null;
};

/**
 * Collapses BiG-SCAPE's record pairs onto consolidated BGCs: one edge per pair of BGCs, keeping
 * the smallest distance. A pair with an unmapped end or with both ends in the same BGC is not
 * drawn, only counted.
 */
export const collapseBgcEdges = (edges: BigscapeEdge[] | null | undefined): CollapsedBigscapeEdges => {
  const byPair = new Map<string, BgcDistanceEdge>();
  let unmapped = 0;
  let sameBgc = 0;
  for (const edge of edges ?? []) {
    const a = edge.source_bgc;
    const b = edge.target_bgc;
    if (typeof a !== 'string' || typeof b !== 'string' || typeof edge.distance !== 'number') {
      unmapped += 1;
      continue;
    }
    if (a === b) {
      sameBgc += 1;
      continue;
    }
    const [source, target] = a < b ? [a, b] : [b, a];
    const key = `${source}\u0000${target}`;
    const seen = byPair.get(key);
    if (!seen) {
      byPair.set(key, { source, target, distance: edge.distance, bin: edge.bin, pairs: 1 });
    } else {
      seen.pairs += 1;
      if (edge.distance < seen.distance) {
        seen.distance = edge.distance;
        seen.bin = edge.bin;
      }
    }
  }
  const collapsed = [...byPair.values()].sort(
    (x, y) => x.source.localeCompare(y.source) || x.target.localeCompare(y.target)
  );
  return { edges: collapsed, unmapped, sameBgc };
};

/** A distance as BiG-SCAPE writes it: two decimals. */
export const formatDistance = (distance: number): string => distance.toFixed(2);
