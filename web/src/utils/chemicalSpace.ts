/**
 * What the Bioactivity & Properties page's chemical-space scatter plots and the Discovery funnel's drug-like stage counts (T772b, the gap T768 left).
 *
 * A cluster whose structure of record is curated (an S1 or S2 curated match) has no molecular weight or QED of its own by design: its properties are those of its curated
 * compounds, in `bioactivity_properties.curated_compounds`, which `utils/curatedProfile.ts` `curatedPropertyRows` reads (the ONE reader). The scatter and the funnel read the
 * cluster's own values only, so SSB001884.1's three profiled compounds were not plotted and not counted. A curated cluster is now plotted by its compounds (one point each, labelled by
 * the compound) and counted once when any of its compounds counts (the funnel says how many clusters count through compounds); any other cluster is plotted and counted by its own
 * values, exactly as before. Nothing is computed here beyond the choice of which record's values a point is made from (T125): a number is the producer's, a compound without MW or
 * QED is not plotted (never zero).
 *
 * Pure: `chemicalSpace.test.mjs` runs it without a browser.
 */
import type { ConsolidatedBGC } from '../types/bgc';
import { curatedCompoundPathways } from './curatedClassification.ts';
import { curatedPropertyRows } from './curatedProfile.ts';

/** QED at or above which a cluster counts as a drug-like scaffold (the funnel's stage). */
export const DRUG_LIKE_QED = 0.5;

/** One point of the chemical-space scatter. */
export interface SpacePoint {
  /** Unique over the plot: the cluster id, with the compound's key for a curated compound. */
  key: string;
  bgcId: string;
  /** The curated compound's name; `null` for a cluster's own predicted structure. */
  compound: string | null;
  mw: number;
  qed: number;
  /** NP-Classifier's pathway of the compound (a curated point) or of the cluster's prediction, as the producer wrote it (`"; "`-joined when it answered several); `null` when the record holds none.
   *  The colour and the legend read it through `utils/pathwayColours.ts`; it is never replaced by the consensus class. */
  pathway: string | null;
  /** The cluster's consensus class, shown beside the pathway and never in its place; `null` when the record holds none. */
  consensusClass: string | null;
  /** The cluster: the scatter reads BGC-MAP's score of its own predicted structure from it (never for a curated compound: that score is of the superseded prediction, never of the compound). */
  bgc: ConsolidatedBGC;
}

const finite = (value: number | null | undefined): value is number => typeof value === 'number' && Number.isFinite(value);

/** A recorded label, or `null` for none (absent, blank): nothing is made up. */
const recorded = (value: string | null | undefined): string | null => (typeof value === 'string' && value.trim() !== '' ? value : null);

/** The points of a cluster: one for each curated compound with both a molecular weight and a QED, else the cluster's own when it has both. */
export function clusterPoints(bgc: ConsolidatedBGC): SpacePoint[] {
  const own = bgc.bioactivity_properties;
  const compounds = curatedPropertyRows(own);
  if (compounds.length > 0) {
    const classes = curatedCompoundPathways(bgc.chemical_classification);
    return compounds
      .filter((row) => row.molecularWeight !== null && row.qed !== null)
      .map((row) => ({
        key: `${bgc.consolidated_id}::${row.key}`,
        bgcId: bgc.consolidated_id,
        compound: row.name,
        mw: row.molecularWeight as number,
        qed: row.qed as number,
        pathway: recorded(classes.get(row.key)),
        consensusClass: recorded(bgc.consensus_class),
        bgc,
      }));
  }
  if (!own || !finite(own.molecular_weight) || !finite(own.qed)) return [];
  return [
    {
      key: bgc.consolidated_id,
      bgcId: bgc.consolidated_id,
      compound: null,
      mw: own.molecular_weight,
      qed: own.qed,
      pathway: recorded(bgc.chemical_classification?.npclassifier_pathway),
      consensusClass: recorded(bgc.consensus_class),
      bgc,
    },
  ];
}

/** Every point of the plot, in the dataset's order. */
export function chemicalSpacePoints(bgcs: readonly ConsolidatedBGC[]): SpacePoint[] {
  return bgcs.flatMap(clusterPoints);
}

/** How a cluster counts as drug-like: through its curated compounds (any with QED >= `DRUG_LIKE_QED`), through its own prediction, or not. */
export function drugLikeBasis(bgc: ConsolidatedBGC): 'compounds' | 'own' | null {
  const compounds = curatedPropertyRows(bgc.bioactivity_properties);
  if (compounds.length > 0) return compounds.some((row) => row.qed !== null && row.qed >= DRUG_LIKE_QED) ? 'compounds' : null;
  const qed = bgc.bioactivity_properties?.qed;
  return finite(qed) && qed >= DRUG_LIKE_QED ? 'own' : null;
}

export interface DrugLikeCount {
  /** Clusters that count, by either route. */
  clusters: number;
  /** Of them, the clusters that count through their curated compounds. */
  viaCompounds: number;
}

export function drugLikeCount(bgcs: readonly ConsolidatedBGC[]): DrugLikeCount {
  let clusters = 0;
  let viaCompounds = 0;
  for (const bgc of bgcs) {
    const basis = drugLikeBasis(bgc);
    if (basis === null) continue;
    clusters += 1;
    if (basis === 'compounds') viaCompounds += 1;
  }
  return { clusters, viaCompounds };
}

/** Has any cluster a QED value, its own or a curated compound's? (The stage says the tool's state when none has.) */
export function anyQed(bgcs: readonly ConsolidatedBGC[]): boolean {
  return bgcs.some((bgc) => {
    const rows = curatedPropertyRows(bgc.bioactivity_properties);
    return rows.length > 0 ? rows.some((row) => row.qed !== null) : finite(bgc.bioactivity_properties?.qed);
  });
}
