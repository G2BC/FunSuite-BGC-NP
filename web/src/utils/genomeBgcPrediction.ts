/**
 * Section 3 of the GENOME dashboard, BGC Prediction (T804; `docs/redesign/proposal.md` section 6.17, the function `bgc_prediction` (genome branch) of `docs/redesign/tools/build_sections.py` with `upset`, `scatter`, the barcode
 * and `captains_table` of `build_visual.py` and `build_dashboards.py`): what the detectors called, over every cluster of the genome.
 *
 * Heading figures: the clusters, those with two or more detector types, at a contig edge, the megabases in clusters and the clusters with a captain within the recorded distance. Panels: clusters by class, detector
 * agreement (an UpSet plot), cluster size, evidence tier by class, every cluster column by column and the candidate captains. The gene map of every cluster is drawn only for a genome of
 * `ATLAS_MAX_CLUSTERS` clusters or fewer (`utils/clusterAtlas.ts`): above that the page would be taller than the rest of it, and the column chart already shows each cluster.
 *
 * The web computes no statistic: every number is a count of records or a value the producer wrote; a value the dataset does not hold is `null` and nothing is drawn for it (never a 0): a genome with no
 * captain has no captains panel and no figure of them, a report written before the tier of T443 d draws the tier words it holds. Pure, so `genomeDashboard.test.mjs` runs it without a browser.
 */
import type { ConsolidatedBGC, ConsolidatedSampleReport } from '../types/bgc';
import { curatedMatch } from './annotationRecord.ts';
import type { CuratedMatchView } from './annotationRecord.ts';
import { captainThresholdBp, captainWords } from './captainOrientation.ts';
import { CLASS_COLORS, formatToolDisplayName } from './colorScales.ts';
import { detectorToolNames } from './detectorTools.ts';
import { tally } from './dashboardTallies.ts';
import { EVIDENCE_TIER_CODES, hasTwoDetectorTypes, tierCode } from './evidenceTier.ts';
import { wholeSequenceView } from './wholeSequence.ts';
import { hasNearestCaptain, recordedProximities } from './starshipMachinery.ts';
import type { CaptainProximityView } from './starshipMachinery.ts';

/** A genome with more clusters than this draws no gene map of every cluster. */
export const ATLAS_MAX_CLUSTERS = 40;

/** The detectors in one fixed order (the order the tools run in); a detector this build does not know follows them, in alphabetical order. */
export const DETECTOR_ORDER: readonly string[] = ['antiSMASH', 'FunBGCeX', 'f-BGM', 'CASSIS', 'ICSBGC', 'SMIPS'];

const n0 = (n: number): string => n.toLocaleString('en-US');
const plural = (n: number, one: string, many: string): string => `${n0(n)} ${n === 1 ? one : many}`;

/** One detected cluster as the section reads it: the facts of its record, no more. */
export interface GenomeCluster {
  id: string;
  /** `BGC_004`, the counter and its part letter. */
  shortId: string;
  classWord: string;
  /** The tier code the record gives (`multi_evidence`), `null` for a cluster with none. */
  tier: string | null;
  scaffold: string;
  /** 1-based inclusive. */
  start: number;
  end: number;
  genes: number;
  /** The detectors that called it, in the fixed order. */
  detectors: string[];
  /** The genes of its core extent; `null` where the record gives none. */
  coreGenes: number | null;
  /** The envelope touches a contig end; `null` where the record says nothing of it. */
  contigEdge: boolean | null;
  /** What BGC Annotate recorded of the lookup of a curated match: `matched` (a label), `no_record` (searched, no entry paired two genes), `not_searched`, `not_recorded`; `null` where the cluster has no summary. */
  curatedLookup: 'matched' | 'no_record' | 'not_searched' | 'not_recorded' | null;
  /** BGC Annotate's curated match of the cluster where it found one (the best record whole); `null` otherwise. */
  curatedMatch: Extract<CuratedMatchView, { state: 'matched' }> | null;
  /** The curated label of its record (`S1` to `S4`), `null` where BGC Annotate recorded none. */
  curatedLabel: string | null;
  /** The curated entry's own name for the compound of an S1 or S2 match. */
  curatedEntry: string | null;
  /** The nearest captain within the distance the report was consolidated with (`hasNearestCaptain` of `utils/starshipMachinery.ts`). */
  hasNearCaptain: boolean;
  bgc: ConsolidatedBGC;
}

export const lengthBp = (cluster: Pick<GenomeCluster, 'start' | 'end'>): number => cluster.end - cluster.start + 1;

const detectorsOf = (bgc: ConsolidatedBGC): string[] => {
  const names = new Set(detectorToolNames(bgc).filter((name) => name !== formatToolDisplayName('starfish')));
  const known = DETECTOR_ORDER.filter((name) => names.has(name));
  return [...known, ...[...names].filter((name) => !DETECTOR_ORDER.includes(name)).sort()];
};

/** `BGC_003` of `BGC_003_Redu_c0002`: the counter and its part letter, which name a cluster within one sample. */
export function shortId(clusterId: string): string {
  const match = /^(BGC_\d+[a-z]?)/.exec(clusterId);
  return match === null ? clusterId : match[1];
}

/** The detected clusters of a result, in the order of its report. */
export function genomeClusters(report: Pick<ConsolidatedSampleReport, 'bgcs'>): GenomeCluster[] {
  return (report.bgcs ?? [])
    .filter((bgc) => wholeSequenceView(bgc) === null)
    .map((bgc): GenomeCluster => {
      const match = curatedMatch(bgc);
      const matched = match !== null && match.state === 'matched' ? match : null;
      return {
        id: bgc.consolidated_id,
        shortId: shortId(bgc.consolidated_id),
        classWord: typeof bgc.consensus_class === 'string' && bgc.consensus_class !== '' ? bgc.consensus_class : 'Other',
        tier: tierCode(bgc) || null,
        scaffold: bgc.scaffold,
        start: bgc.max_start,
        end: bgc.max_end,
        genes: (bgc.genes ?? []).length,
        detectors: detectorsOf(bgc),
        coreGenes: bgc.core && typeof bgc.core.gene_count === 'number' ? bgc.core.gene_count : null,
        contigEdge: typeof bgc.envelope?.contig_edge === 'boolean' ? bgc.envelope.contig_edge : null,
        curatedLookup: match === null ? null : match.state,
        curatedMatch: matched,
        curatedLabel: matched === null ? null : matched.label,
        curatedEntry: matched === null ? null : (matched.best.sources[0]?.entryLabel ?? null),
        hasNearCaptain: hasNearestCaptain(bgc),
        bgc,
      };
    });
}

const TIER_RANK = (tier: string | null): number => {
  const at = tier === null ? -1 : EVIDENCE_TIER_CODES.indexOf(tier);
  return at === -1 ? 0 : EVIDENCE_TIER_CODES.length - at;
};

/**
 * The clusters by class, the class with the most clusters first (ties by name); within a class the strongest tier first, then the longest (the order of the app's table of candidates).
 * One reading: the donut, the tier chart, the column charts and the atlas all follow it, so a class is in the same place in each.
 */
export function classesInOrder(clusters: readonly GenomeCluster[]): { classWord: string; members: GenomeCluster[] }[] {
  const byClass = new Map<string, GenomeCluster[]>();
  for (const cluster of clusters) byClass.set(cluster.classWord, [...(byClass.get(cluster.classWord) ?? []), cluster]);
  return [...byClass.entries()]
    .sort((a, b) => b[1].length - a[1].length || (a[0] < b[0] ? -1 : a[0] > b[0] ? 1 : 0))
    .map(([classWord, members]) => ({ classWord, members: [...members].sort((a, b) => TIER_RANK(b.tier) - TIER_RANK(a.tier) || lengthBp(b) - lengthBp(a)) }));
}

/** The colour of a class: the one it has everywhere else on the page. */
export const classTone = (classWord: string): string => CLASS_COLORS[classWord] ?? CLASS_COLORS.Other ?? '#64748b';

// ---------------------------------------------------------------------------------------------------------------------
// The panels
// ---------------------------------------------------------------------------------------------------------------------

export interface UpsetView {
  /** The detectors some combination has, with the clusters each took part in. */
  detectors: { name: string; clusters: number }[];
  /** The combinations of detectors that called a cluster, the commonest first; a cluster no detector called is in none. */
  combos: { key: string; detectors: string[]; clusters: number }[];
}

/** Detector agreement: the clusters counted by the combination of detectors that called them. `null` where no cluster has a detector. */
export function upsetView(clusters: readonly GenomeCluster[]): UpsetView | null {
  const counted = new Map<string, { detectors: string[]; clusters: number }>();
  for (const cluster of clusters) {
    if (cluster.detectors.length === 0) continue;
    const key = cluster.detectors.join('+');
    const known = counted.get(key);
    if (known === undefined) counted.set(key, { detectors: cluster.detectors, clusters: 1 });
    else known.clusters += 1;
  }
  const combos = [...counted.entries()]
    .map(([key, value]) => ({ key, ...value }))
    .sort((a, b) => b.clusters - a.clusters || (a.key < b.key ? -1 : a.key > b.key ? 1 : 0));
  if (combos.length === 0) return null;
  const order = [...DETECTOR_ORDER, ...[...new Set(combos.flatMap((combo) => combo.detectors))].filter((name) => !DETECTOR_ORDER.includes(name)).sort()];
  const detectors = order
    .filter((name) => combos.some((combo) => combo.detectors.includes(name)))
    .map((name) => ({ name, clusters: combos.filter((combo) => combo.detectors.includes(name)).reduce((sum, combo) => sum + combo.clusters, 0) }));
  return { detectors, combos };
}

export interface SizePoint {
  key: string;
  /** The length in kb and the number of genes. */
  x: number;
  y: number;
  classWord: string;
  /** Filled for two or more detector types, hollow for any other tier. */
  hollow: boolean;
  /** What the point is, in words: the cluster, its class, length, genes, tier and curated label. */
  words: string;
  clusterId: string;
}

/** The words of a cluster's mark: everything the mark encodes, in words (the accessible name and the tooltip). */
export function clusterWords(cluster: GenomeCluster): string {
  const label = cluster.curatedLabel === 'S1' || cluster.curatedLabel === 'S2' || cluster.curatedLabel === 'S3' ? `, curated label ${cluster.curatedLabel}` : '';
  return `${cluster.id}, ${cluster.classWord}, ${(lengthBp(cluster) / 1000).toFixed(1)} kb, ${plural(cluster.genes, 'gene', 'genes')}${cluster.tier !== null ? `, ${cluster.tier}` : ''}${label}`;
}

/** Every cluster by its length and its number of genes. */
export const sizePoints = (clusters: readonly GenomeCluster[]): SizePoint[] =>
  clusters.map((cluster) => ({ key: cluster.id, x: lengthBp(cluster) / 1000, y: cluster.genes, classWord: cluster.classWord, hollow: !hasTwoDetectorTypes(cluster.tier), words: clusterWords(cluster), clusterId: cluster.id }));

export interface TierRow {
  classWord: string;
  /** The clusters of the class by tier, a tier with none absent. */
  tiers: Readonly<Record<string, number>>;
}

/** The clusters of each class by their evidence tier, in the order of the classes; the tiers some cluster has, strongest first. */
export function tierByClass(clusters: readonly GenomeCluster[]): { rows: TierRow[]; tiers: string[] } | null {
  const present = [...new Set(clusters.flatMap((cluster) => (cluster.tier === null ? [] : [cluster.tier])))];
  if (present.length === 0) return null;
  const tiers = [...EVIDENCE_TIER_CODES.filter((tier) => present.includes(tier)), ...present.filter((tier) => !EVIDENCE_TIER_CODES.includes(tier)).sort()];
  return {
    tiers,
    rows: classesInOrder(clusters).map(({ classWord, members }) => ({ classWord, tiers: Object.fromEntries(tally(members.map((member) => member.tier))) })),
  };
}

export interface BarcodeColumn {
  clusterId: string;
  shortId: string;
  classWord: string;
  detectors: string[];
  /** The genes of the core extent over the genes of the cluster, 0 to 1; `null` where no core is recorded. */
  coreShare: number | null;
  words: string;
}

/** Each cluster as a column, grouped by class: its class, the detectors that called it and the share of its genes in the core extent. */
export function barcodeView(clusters: readonly GenomeCluster[]): { columns: BarcodeColumn[]; detectors: string[] } | null {
  const ordered = classesInOrder(clusters).flatMap(({ members }) => members);
  if (ordered.length === 0) return null;
  const detectors = [...DETECTOR_ORDER, ...[...new Set(ordered.flatMap((cluster) => cluster.detectors))].filter((name) => !DETECTOR_ORDER.includes(name)).sort()].filter((name) => ordered.some((cluster) => cluster.detectors.includes(name)));
  return {
    detectors,
    columns: ordered.map((cluster): BarcodeColumn => ({
      clusterId: cluster.id,
      shortId: cluster.shortId,
      classWord: cluster.classWord,
      detectors: cluster.detectors,
      coreShare: cluster.coreGenes === null || cluster.genes === 0 ? null : cluster.coreGenes / cluster.genes,
      words: `${cluster.shortId}, ${cluster.classWord}, ${cluster.detectors.join(', ') || 'no detector'}${cluster.coreGenes === null ? '' : `, ${n0(cluster.coreGenes)} of ${n0(cluster.genes)} genes in the core`}`,
    })),
  };
}

export interface CaptainRow {
  geneId: string;
  family: string;
  contig: string;
  /** `3,507,636-3,507,872`, with the strand mark after it. */
  span: string;
  strand: string;
  /** The nearest cluster on the captain's contig the report records a distance for: its distance, side and orientation. */
  nearest: { clusterId: string; shortId: string; view: CaptainProximityView } | null;
}

export interface CaptainsView {
  /** The panel's title in the words of the dataset's input: `Candidate captains (4)` on a genome. */
  title: string;
  rows: CaptainRow[];
  /** `1,000 bp`, the distance the report was consolidated with; `null` where it records none. */
  reach: number | null;
  /** The clusters with a captain within `reach`; `null` where the report records no distance or no captain. */
  within: number | null;
}

const strandMark = (strand: number | null | undefined): string => (strand === 1 ? ' (+)' : strand === -1 ? ' (-)' : '');

/** The starfish calls with, for each, the nearest cluster on its contig; `null` for a genome starfish called no captain on. */
export function captainsView(report: Pick<ConsolidatedSampleReport, 'starfish_captains' | 'metadata'>, clusters: readonly GenomeCluster[]): CaptainsView | null {
  const captains = report.starfish_captains ?? [];
  if (captains.length === 0) return null;
  const nearest = new Map<string, { cluster: GenomeCluster; view: CaptainProximityView }>();
  for (const cluster of clusters) {
    for (const [geneId, view] of recordedProximities(cluster.bgc)) {
      const known = nearest.get(geneId);
      if (known === undefined || view.proximity.distance_bp < known.view.proximity.distance_bp) nearest.set(geneId, { cluster, view });
    }
  }
  const reach = captainThresholdBp(report.metadata as { captain_max_distance_bp?: unknown });
  return {
    title: `${captainWords(report).Plural} (${n0(captains.length)})`,
    rows: captains.map((captain): CaptainRow => {
      const near = nearest.get(captain.gene_id) ?? null;
      return {
        geneId: captain.gene_id,
        family: captain.captain_family ?? 'no family hit',
        contig: captain.contig,
        span: `${n0(captain.start)}-${n0(captain.end)}`,
        strand: strandMark(captain.strand),
        nearest: near === null ? null : { clusterId: near.cluster.id, shortId: near.cluster.shortId, view: near.view },
      };
    }),
    reach,
    within: reach === null ? null : clusters.filter((cluster) => cluster.hasNearCaptain).length,
  };
}

// ---------------------------------------------------------------------------------------------------------------------
// The section
// ---------------------------------------------------------------------------------------------------------------------

export interface BgcPredictionFigures {
  clusters: number;
  /** The clusters whose core genes are supported by two or more detector types; `null` where no cluster has the tier (an older report). */
  multiEvidence: number | null;
  /** The clusters whose envelope touches a contig end; `null` where none does. */
  atContigEdge: number | null;
  /** `4.47 Mb`. */
  megabases: string;
  withCaptain: number | null;
  /** The distance of that figure, `1,000 bp`. */
  reachWords: string | null;
}

export interface GenomeBgcPredictionView {
  clusters: GenomeCluster[];
  figures: BgcPredictionFigures;
  classes: { classWord: string; count: number }[];
  upset: UpsetView | null;
  size: SizePoint[];
  tiers: { rows: TierRow[]; tiers: string[] } | null;
  barcode: { columns: BarcodeColumn[]; detectors: string[] } | null;
  captains: CaptainsView | null;
  /** The gene map of every cluster is drawn for this genome (it has `ATLAS_MAX_CLUSTERS` clusters or fewer). */
  atlas: boolean;
  /** The code a filled point of the size chart stands for (two or more detector types), in the producer's words. */
  filledTier: string;
}

/** The BGC Prediction section of a genome; `null` where the result records no detected cluster. */
export function genomeBgcPredictionView(report: Pick<ConsolidatedSampleReport, 'bgcs' | 'starfish_captains' | 'metadata'>): GenomeBgcPredictionView | null {
  const clusters = genomeClusters(report);
  if (clusters.length === 0) return null;
  const captains = captainsView(report, clusters);
  const orNull = (n: number): number | null => (n > 0 ? n : null);
  return {
    clusters,
    figures: {
      clusters: clusters.length,
      multiEvidence: orNull(clusters.filter((cluster) => hasTwoDetectorTypes(cluster.tier)).length),
      atContigEdge: orNull(clusters.filter((cluster) => cluster.contigEdge === true).length),
      megabases: `${(clusters.reduce((sum, cluster) => sum + lengthBp(cluster), 0) / 1e6).toFixed(2)} Mb`,
      withCaptain: captains !== null && captains.reach !== null ? captains.within : null,
      reachWords: captains !== null && captains.reach !== null ? `${n0(captains.reach)} bp` : null,
    },
    classes: classesInOrder(clusters).map(({ classWord, members }) => ({ classWord, count: members.length })),
    upset: upsetView(clusters),
    size: sizePoints(clusters),
    tiers: tierByClass(clusters),
    barcode: barcodeView(clusters),
    captains,
    atlas: clusters.length <= ATLAS_MAX_CLUSTERS,
    filledTier: EVIDENCE_TIER_CODES[0],
  };
}
