/**
 * The gene map of every cluster of a genome, at one scale (T804; the function `atlas` and `mini_map` of `docs/redesign/tools/build_dashboards.py`): a row for each class, in each row a small map for each cluster
 * with every gene an arrow in its direction, coloured by its role, and under the map the cluster's id, its tier mark and its curated label. The geometry is pure and tested; the component draws it.
 *
 * The role never rests on the hue alone: a scaffold-biosynthesis gene is taller than the others, a gene of unknown role is an outline, the key under the figure names every role, and the cluster's own views
 * give each gene's role as text. The tier is a mark (a filled circle, a ring, a dashed ring) beside its code. Drawn only for a genome of `ATLAS_MAX_CLUSTERS` clusters or fewer (`utils/genomeBgcPrediction.ts`).
 */
import { ANNOTATION_ROLES } from './annotationRecord.ts';
import { MARKED_TIER_CODES } from './evidenceTier.ts';
import type { DashboardGene } from './dashboardGenes.ts';
import { roleWords } from './dashboardGenes.ts';
import { classesInOrder, clusterWords } from './genomeBgcPrediction.ts';
import type { GenomeCluster } from './genomeBgcPrediction.ts';

/** One scale for every cluster of the atlas: px for each kb. */
export const ATLAS_PX_PER_KB = 2.8;
/** The height of a map in px, the body of an arrow and the taller body of a scaffold-biosynthesis gene. */
export const MAP_HEIGHT = 18;
const BODY = { top: 4, bottom: 14 } as const;
const BODY_TALL = { top: 0.5, bottom: 17.5 } as const;
/** The head of an arrow is at most this many px. */
const HEAD_PX = 3;
/** The narrowest a gene is drawn, px. */
const MIN_GENE_PX = 1.5;
/** The narrowest a map is drawn, px. */
const MIN_MAP_PX = 6;

export interface AtlasGene {
  locusTag: string;
  /** The `points` of a `<polygon>`. */
  points: string;
  role: string | null;
  /** An outline, not a fill: the gene's role is unknown or not recorded. */
  open: boolean;
}

export interface AtlasMap {
  clusterId: string;
  shortId: string;
  classWord: string;
  tier: string | null;
  /** `S1`, `S2` or `S3`: a curated label worth a tag; an S4 (weak) match is none. */
  label: string | null;
  /** The curated entry's name of the compound, for an S1 or S2 match only. */
  entry: string | null;
  words: string;
  width: number;
  genes: AtlasGene[];
}

export interface AtlasRow {
  classWord: string;
  count: number;
  maps: AtlasMap[];
}

export interface AtlasView {
  rows: AtlasRow[];
  /** The roles some gene of a map has, in the order of the vocabulary, with the genes of each. */
  roles: { role: string; words: string; genes: number }[];
  /** The tiers some map has a mark for (the keys of the tier marks: a tool-count word of an older report has none), strongest first. */
  tiers: string[];
  /** Some map carries a curated label tag (S1 to S3). */
  labelled: boolean;
  /** The length of the scale bar, 10 kb, in px. */
  scalePx: number;
}

const fixed = (value: number): string => (Math.round(value * 10) / 10).toFixed(1);

/** The outline of one gene from `x1` to `x2`: the head at the right for strand 1, at the left for -1, a plain box for a strand the report does not record. */
export function arrowPoints(x1: number, x2: number, strand: number | null, tall: boolean): string {
  const body = tall ? BODY_TALL : BODY;
  const head = Math.min(HEAD_PX, (x2 - x1) / 2);
  const middle = (body.top + body.bottom) / 2;
  const corners: [number, number][] =
    strand === 1
      ? [[x1, body.top], [x2 - head, body.top], [x2, middle], [x2 - head, body.bottom], [x1, body.bottom]]
      : strand === -1
        ? [[x2, body.top], [x1 + head, body.top], [x1, middle], [x1 + head, body.bottom], [x2, body.bottom]]
        : [[x1, body.top], [x2, body.top], [x2, body.bottom], [x1, body.bottom]];
  return corners.map(([x, y]) => `${fixed(x)},${y}`).join(' ');
}

/** One cluster as a small map at the atlas's scale: the axis runs from the first base of the cluster or its first gene to the last base of the cluster or its last gene. */
export function atlasMap(cluster: GenomeCluster, genes: readonly DashboardGene[], pxPerKb: number = ATLAS_PX_PER_KB): AtlasMap {
  const low = Math.min(cluster.start, ...genes.map((gene) => gene.start));
  const high = Math.max(cluster.end, ...genes.map((gene) => gene.end));
  const width = Math.max(MIN_MAP_PX, ((high - low + 1) / 1000) * pxPerKb);
  const shapes = genes.map((gene): AtlasGene => {
    const x1 = ((gene.start - low) / 1000) * pxPerKb;
    const x2 = Math.max(x1 + MIN_GENE_PX, ((gene.end - low + 1) / 1000) * pxPerKb);
    const strand = gene.strand === 1 || gene.strand === -1 ? gene.strand : null;
    return { locusTag: gene.locusTag, points: arrowPoints(x1, x2, strand, gene.role === 'scaffold_biosynthesis'), role: gene.role, open: gene.role === null || gene.role === 'unknown' };
  });
  return {
    clusterId: cluster.id,
    shortId: cluster.shortId,
    classWord: cluster.classWord,
    tier: cluster.tier,
    label: cluster.curatedLabel === 'S1' || cluster.curatedLabel === 'S2' || cluster.curatedLabel === 'S3' ? cluster.curatedLabel : null,
    entry: (cluster.curatedLabel === 'S1' || cluster.curatedLabel === 'S2') && cluster.curatedEntry !== null ? cluster.curatedEntry : null,
    words: clusterWords(cluster),
    width,
    genes: shapes,
  };
}

/** The atlas of the genome's clusters: a row for each class (the order of `classesInOrder`), a map for each cluster, and the roles the maps draw. */
export function atlasView(clusters: readonly GenomeCluster[], genes: readonly DashboardGene[]): AtlasView | null {
  if (clusters.length === 0) return null;
  const byCluster = new Map<string, DashboardGene[]>();
  for (const gene of genes) for (const id of gene.clusterIds) byCluster.set(id, [...(byCluster.get(id) ?? []), gene]);
  const rows = classesInOrder(clusters).map(({ classWord, members }): AtlasRow => ({ classWord, count: members.length, maps: members.map((cluster) => atlasMap(cluster, byCluster.get(cluster.id) ?? [])) }));
  const counted = new Map<string, number>();
  for (const row of rows) for (const map of row.maps) for (const gene of map.genes) if (gene.role !== null) counted.set(gene.role, (counted.get(gene.role) ?? 0) + 1);
  const order = [...ANNOTATION_ROLES.filter((role) => counted.has(role)), ...[...counted.keys()].filter((role) => !ANNOTATION_ROLES.includes(role as never)).sort()];
  const maps = rows.flatMap((row) => row.maps);
  return {
    rows,
    roles: order.map((role) => ({ role, words: roleWords(role), genes: counted.get(role) ?? 0 })),
    tiers: MARKED_TIER_CODES.filter((tier) => maps.some((map) => map.tier === tier)),
    labelled: maps.some((map) => map.label !== null),
    scalePx: ATLAS_PX_PER_KB * 10,
  };
}
