import type { BigscapeEdge, BigscapeMetadata, ConsolidatedBGC, ConsolidatedSampleReport } from '../types/bgc';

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

// --- one genome: reference families, not GCFs (T451, audit C12, decision 56) --------------------------------------------------------------
//
// BiG-SCAPE's families of one genome are made of that genome's own tool predictions (the same locus seen by two tools), so a consolidation
// of one genome writes no `gcf_id`; the MIBiG entries in the family of a BGC are its `reference_family`. This file is the ONE reader of
// `gcf_reported`, `gcf_reason`, `mibig_version`, `reference_set`, `bgcs_with_reference_family` and a BGC's `reference_family`
// (`frontendGuidelines.test.mjs` fails a read elsewhere). A report written before T451 records none of them: it is "not recorded" here, its
// `gcf_id` values are drawn as recorded and nothing is inferred.

/** The run was of one genome: `gcf_id` is not reported, and the producer says why (null: the record gives no reason). */
export const singleGenomeRun = (meta: BigscapeMetadata | null): { reason: string | null } | null =>
  meta?.status === 'completed' && meta.gcf_reported === false
    ? { reason: typeof meta.gcf_reason === 'string' && meta.gcf_reason.trim() !== '' ? meta.gcf_reason.trim() : null }
    : null;

/** The MIBiG set a completed run compared with, or null (no references, or a record written before T451). */
export interface ReferenceRun {
  version: string;
  /** The set in words, as recorded. */
  set: string | null;
  /** BGCs the run gave a reference family; null when the record does not count them. */
  bgcsWithFamily: number | null;
  /** Distinct MIBiG entries that share a family with a candidate. */
  entries: number | null;
  cutoff: number | null;
}

export const referenceRun = (meta: BigscapeMetadata | null): ReferenceRun | null =>
  meta?.status === 'completed' && typeof meta.mibig_version === 'string' && meta.mibig_version.trim() !== ''
    ? {
        version: meta.mibig_version.trim(),
        set: typeof meta.reference_set === 'string' ? meta.reference_set : null,
        bgcsWithFamily: typeof meta.bgcs_with_reference_family === 'number' ? meta.bgcs_with_reference_family : null,
        entries: typeof meta.reference_entries === 'number' ? meta.reference_entries : null,
        cutoff: bigscapeCutoff(meta),
      }
    : null;

/** One MIBiG entry in a BGC's family, as BiG-SCAPE wrote it: `distance` is null when the entry is in the family through another record. */
export interface ReferenceEntryView {
  accession: string;
  familyId: string;
  distance: number | null;
  viaTools: string[];
}

export interface ReferenceFamilyView {
  mibigVersion: string;
  cutoff: number;
  method: string;
  entries: ReferenceEntryView[];
}

/** The MIBiG entries in the BiG-SCAPE family of a BGC (data dictionary §1.I), or null when it has none recorded. */
export const referenceFamilyView = (bgc: Pick<ConsolidatedBGC, 'reference_family'>): ReferenceFamilyView | null => {
  const family = bgc.reference_family;
  if (!family || !Array.isArray(family.references) || family.references.length === 0) return null;
  return {
    mibigVersion: family.mibig_version,
    cutoff: family.cutoff,
    method: family.method,
    entries: family.references.map((r) => ({
      accession: r.accession,
      familyId: r.family_id,
      distance: typeof r.distance === 'number' ? r.distance : null,
      viaTools: Array.isArray(r.via_tools) ? r.via_tools : [],
    })),
  };
};

/** The BGCs of a dataset that have a reference family, in the dataset's order. */
export const bgcsWithReferenceFamily = (bgcs: readonly ConsolidatedBGC[]): { bgcId: string; family: ReferenceFamilyView }[] =>
  bgcs.flatMap((bgc) => {
    const family = referenceFamilyView(bgc);
    return family ? [{ bgcId: bgc.consolidated_id, family }] : [];
  });

/** What a BGC without a reference family says: the run compared with references and none shares its family, or the dataset does not say. */
export function noReferenceFamilyWords(meta: BigscapeMetadata | null): { word: string; title: string } {
  const run = referenceRun(meta);
  if (run) {
    const at = run.cutoff !== null ? ` at cutoff ${run.cutoff}` : '';
    return { word: 'None', title: `BiG-SCAPE compared with MIBiG ${run.version} and no entry shares a family with this BGC${at}.` };
  }
  return { word: 'Not recorded', title: 'This dataset does not record that BiG-SCAPE compared with MIBiG references.' };
}

/** The sentence the BiG-SCAPE run of one genome gets in a summary: how many BGCs share a family with a MIBiG entry (nothing inferred). */
export function referenceRunSummary(meta: BigscapeMetadata | null): string | null {
  const run = referenceRun(meta);
  if (!run) return null;
  const at = run.cutoff !== null ? ` (cutoff ${run.cutoff})` : '';
  return run.bgcsWithFamily !== null
    ? `${run.bgcsWithFamily} BGC${run.bgcsWithFamily === 1 ? '' : 's'} with a MIBiG ${run.version} reference family${at}`
    : `compared with MIBiG ${run.version}${at}`;
}
