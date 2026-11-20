/**
 * The Starship Machinery tab of the BGC page, as data (T629, board decision 73: "Focus on data"): the ONE reader that joins what the dataset holds of the
 * starfish captains of a cluster's contig into the rows the tab prints. Nothing is computed here and nothing is explained: a value the record does not hold
 * is an empty cell, a section with no row is not drawn, and the tab says one line when the cluster has no captain data at all (a failed starfish keeps its line).
 *
 * The tab is a GENOME's (T808): a Starship's cluster has no such view (`utils/viewMenu.ts` `clusterViewProblem`: the machinery belongs to the element and is on its dashboard), and the
 * element record, the Starship components and the captain-family genes exist only for a Gene Prediction sequence, which is a Starship, so they are the Starship dashboard's
 * (`utils/starshipDashboard.ts`, `utils/starshipElement.ts`) and the Gene Prediction view's.
 *
 * - **Captains** (`starfish_captains`, on the cluster's contig): every candidate captain starfish called, none chosen as "the" captain (decision 72), with its
 *   family, bit score, E-value, span and strand. The distance, side and orientation to this BGC are the producer's record of that captain
 *   (`mobilome.captains`, T632, board decision 74: one `CaptainProximity` for EVERY captain on the contig, whatever its distance; T77, T192,
 *   `utils/captainOrientation.ts` words each one). A report written before T632 records them for the nearest captain only (`mobilome.nearest_captain`, the one
 *   within the distance threshold), so another captain's cell is empty there: the browser computes none of it.
 *
 * Pure: types and the readers above, so `starshipMachinery.test.mjs` runs it without a browser.
 */
import type { CaptainProximity, ConsolidatedBGC, ConsolidatedSampleReport, StarfishCaptain } from '../types/bgc';
import {
  captainBadge,
  captainOrientation,
  captainWords,
  CAPTAIN_SIDE_SHORT,
  formatBpCount,
  type CaptainOrientation,
  type CaptainWords,
} from './captainOrientation.ts';
import { strandMark } from './geneStrand.ts';
import { evalueWords, spanWords } from './starshipComponents.ts';
import { starfishRunState, type StarfishRunState } from './toolStates.ts';

/** The words of a captain with no profile hit (`StarfishCaptain.captain_family` null). */
export const NO_FAMILY_HIT = 'no family hit';

/** Captains on one contig, in coordinate order. */
export function captainsOnContig(report: Pick<ConsolidatedSampleReport, 'starfish_captains'>, contig: string): StarfishCaptain[] {
  return (report.starfish_captains ?? [])
    .filter((captain) => captain.contig === contig)
    .sort((a, b) => a.start - b.start || a.end - b.end);
}

/** The BGC's distance, side and orientation to one captain, as the record gives them. */
export interface CaptainProximityView {
  orientation: CaptainOrientation;
  distance: string;
  side: string;
  /** The heuristic badge of the record (`captainBadge`): distance and orientation, or distance only for a report that records no orientation (T193). */
  badge: string;
  proximity: CaptainProximity;
}

export interface CaptainRowView {
  geneId: string;
  /** `622–3,185 (+)` */
  span: string;
  /** `starfish gene` for a gene starfish predicted, `input gene model` for one the input already had. */
  origin: string;
  /** The best `YRsuperfams` profile, or `no family hit`. */
  family: string;
  bitscore: string | null;
  evalue: string | null;
  /** The producer's distance, side and orientation of this captain to the BGC; `null` when the report does not record them for this captain (T632: a report written before it records the nearest captain's only). */
  proximity: CaptainProximityView | null;
  /** This captain is the BGC's `nearest_captain`: the nearest one within `metadata.captain_max_distance_bp` (a filter: a BGC whose captains are all farther has none). */
  isNearest: boolean;
}

export interface StarshipMachineryView {
  captains: CaptainRowView[];
  /** The starfish run state of the report, for the one line a tab with no captain says. */
  starfish: StarfishRunState;
  /** The words the dataset speaks of a starfish YR call in (T634): `candidate captain` on a genome (the tab is a genome's, T808). */
  words: CaptainWords;
  /** The cluster's contig, and how many captains lie on it and in the whole report. */
  scaffold: string;
  contigCount: number;
  reportCount: number;
}

function proximityView(proximity: CaptainProximity): CaptainProximityView {
  return {
    orientation: captainOrientation(proximity),
    distance: formatBpCount(proximity.distance_bp),
    side: CAPTAIN_SIDE_SHORT[proximity.bgc_side],
    badge: captainBadge(proximity),
    proximity,
  };
}

/**
 * What the report records of each captain's place against the BGC, by the captain's gene id: every entry of `mobilome.captains` (T632), else, in a report
 * written before it (`captains` absent or `null`: "not recorded", never inferred), the `nearest_captain` record alone. An entry the list does not hold
 * for a captain of the contig is simply absent (the cell stays empty).
 */
export function recordedProximities(bgc: Pick<ConsolidatedBGC, 'mobilome'>): Map<string, CaptainProximityView> {
  const records = new Map<string, CaptainProximityView>();
  const listed = bgc.mobilome?.captains;
  if (Array.isArray(listed)) {
    for (const proximity of listed) if (!records.has(proximity.gene_id)) records.set(proximity.gene_id, proximityView(proximity));
    return records;
  }
  const nearest = bgc.mobilome?.nearest_captain ?? null;
  if (nearest) records.set(nearest.gene_id, proximityView(nearest));
  return records;
}

/** Whether the BGC has a captain within the distance the report was consolidated with (`mobilome.nearest_captain`, a filter: a BGC whose captains are all farther has none). */
export const hasNearestCaptain = (bgc: Pick<ConsolidatedBGC, 'mobilome'>): boolean => (bgc.mobilome?.nearest_captain ?? null) !== null;

export function starshipMachineryView(report: ConsolidatedSampleReport, bgc: ConsolidatedBGC): StarshipMachineryView {
  const contig = captainsOnContig(report, bgc.scaffold);
  const proximities = recordedProximities(bgc);
  const nearestId = bgc.mobilome?.nearest_captain?.gene_id ?? null;
  const captains: CaptainRowView[] = contig.map((captain) => ({
    geneId: captain.gene_id,
    span: `${spanWords(captain.start, captain.end)} (${strandMark(captain.strand)})`,
    origin: captain.gene_origin === 'predicted' ? 'starfish gene' : 'input gene model',
    family: captain.captain_family ?? NO_FAMILY_HIT,
    bitscore: typeof captain.family_bitscore === 'number' ? String(captain.family_bitscore) : null,
    evalue: typeof captain.family_evalue === 'number' ? evalueWords(captain.family_evalue) : null,
    proximity: proximities.get(captain.gene_id) ?? null,
    isNearest: nearestId !== null && nearestId === captain.gene_id,
  }));
  return {
    captains,
    starfish: starfishRunState(report),
    words: captainWords(report),
    scaffold: bgc.scaffold,
    contigCount: contig.length,
    reportCount: report.starfish_captains?.length ?? 0,
  };
}

/**
 * The one line a tab with nothing to list says (T629): starfish ran and found no captain, or asked for it and left no output (a failed tool keeps its line), else
 * that the cluster has no captain data. `null` when the tab has rows to draw.
 */
export function starshipMachineryLine(view: StarshipMachineryView): string | null {
  if (view.captains.length > 0) return null;
  if (view.starfish === 'no_captains') return `starfish found no ${view.words.singular}.`;
  if (view.starfish === 'not_found') return 'starfish was asked for, and the report holds no output of it.';
  if (view.starfish === 'captains') return `No ${view.words.singular} on ${view.scaffold}.`;
  return 'No Starship machinery recorded for this cluster.';
}
