/**
 * What the Chemical Structure page's gallery shows for each cluster (T768, the user's review of 2026-11-08: "filter is not working. No cluster chosen by the filter holds a structure").
 *
 * The gallery drew a cluster only when Chemical Structure's own prediction held a SMILES. A cluster whose structure of record is curated (an S1 or S2 curated
 * match, T602) has none of its own by design: its route is "Class only", its prediction is absent or kept as a benchmark, and the compounds are in the join. The
 * filter then chose a cluster and the page said it "holds no structure", which is false: it holds the curated compounds. A cluster is therefore one of three
 * entries, decided from what its record holds and nothing else (T125, never computed):
 *
 *  - `curated`: the structure of record is curated (`structureOfRecordView`) and the join lists compounds with a structure. They are the cluster's structure on this page,
 *    and a superseded prediction is not drawn (it is a benchmark, and it is on the BGC page);
 *  - `predicted`: Chemical Structure's prediction holds a SMILES (the Assembled route, or an older report);
 *  - `none`: neither. The route's word and the producer's short reason say why, and the cluster links to its page.
 *
 * Pure (the readers it joins are imported with their `.ts` names): `structureGallery.test.mjs` runs it without a browser.
 */
import type { ConsolidatedBGC } from '../types/bgc';
import {
  CURATED_DRAWING_NOT_EMBEDDED,
  structureOfRecordView,
  type CuratedDrawingView,
  type StructureOfRecordView,
} from './structureOfRecord.ts';
import { GROUP_WORDS, asRoute, decidingReason, noStructureReason, routeGroupOf } from './structureRoute.ts';

export type GalleryEntry =
  /** The structure of record is curated: the compounds with a structure are drawn, from the join. */
  | { kind: 'curated'; bgc: ConsolidatedBGC; record: StructureOfRecordView }
  /** Chemical Structure's prediction holds a SMILES (kept as it was drawn before this change). */
  | { kind: 'predicted'; bgc: ConsolidatedBGC }
  /** No structure of any kind: the route's word and the producer's short reason. */
  | { kind: 'none'; bgc: ConsolidatedBGC; word: string; why: string | null };

/** The entry of one cluster. */
export function galleryEntry(bgc: ConsolidatedBGC): GalleryEntry {
  const record = structureOfRecordView(bgc.structure_prediction);
  if (record !== null && (record.basis === 'curated' || record.basis === 'curated_analogue') && record.structures.length > 0) return { kind: 'curated', bgc, record };
  const prediction = bgc.structure_prediction;
  if (prediction && typeof prediction.predicted_structure_smiles === 'string' && prediction.predicted_structure_smiles.trim() !== '') return { kind: 'predicted', bgc };
  const group = routeGroupOf(bgc);
  const route = asRoute(group);
  // the route's own short reason (`NO_STRUCTURE_WHY`); a route whose entry points at a table (Needs review) gives the deciding reason as the record words it
  const why = route === null ? null : (noStructureReason(route) ?? decidingReason(prediction)?.message ?? null);
  return { kind: 'none', bgc, word: GROUP_WORDS[group], why };
}

/** The short badge of a curated structure of record; the join's own reason is its tooltip. */
export const CURATED_BADGE_WORDS: Readonly<Record<'curated' | 'curated_analogue', string>> = {
  curated: 'Curated (S1)',
  curated_analogue: 'Curated analogue (S2)',
};

/**
 * What a curated compound with no drawing says in its tile: the join's own reason, or the one sentence of a file the server did not find. A join made before curated
 * structures were drawn records nothing and says nothing (`null`, T769: the tile keeps the SMILES text).
 */
export function drawingMissingWords(drawing: Exclude<CuratedDrawingView, { state: 'drawn' }>): string | null {
  if (drawing.state === 'not_drawn') return `No drawing: ${drawing.reason}.`;
  return drawing.state === 'not_embedded' ? CURATED_DRAWING_NOT_EMBEDDED(drawing.file) : null;
}

/** The entries of the clusters, in the dataset's order. */
export function galleryEntries(bgcs: readonly ConsolidatedBGC[]): GalleryEntry[] {
  return bgcs.map(galleryEntry);
}

/** How many of the clusters have a structure to draw, curated or predicted. */
export function structureCount(bgcs: readonly ConsolidatedBGC[]): number {
  return bgcs.reduce((n, bgc) => n + (galleryEntry(bgc).kind === 'none' ? 0 : 1), 0);
}

/** How many of the clusters draw their curated structure of record (T772b: the funnel's structure stage counts them and says how many it counted through curated compounds). */
export function curatedStructureCount(bgcs: readonly ConsolidatedBGC[]): number {
  return bgcs.reduce((n, bgc) => n + (galleryEntry(bgc).kind === 'curated' ? 1 : 0), 0);
}

/**
 * Does the gallery list the clusters that hold no structure beside the ones that do? Only when the person chose something: a route, or "all clusters" (the first
 * stage). With nothing chosen the gallery is the library of structures, as it was.
 */
export function listsClustersWithoutStructure(activeStage: string | null): boolean {
  return activeStage !== null;
}
