import { MibigHit } from '../types/bgc';

/**
 * A MIBiG top hit carries a percentage from one of two mutually exclusive producers:
 *
 * - `funsuite_synteny_score` — FunSuite's own bidirectional gene-overlap heuristic
 *   (`src/funsuite_bgc_np/mibig_blast.py`, `method: funsuite-heuristic:mibig-synteny`).
 *   It is NOT an antiSMASH KnownClusterBlast similarity.
 * - `similarity` — the value reported by the upstream tool that found the hit
 *   (antiSMASH KnownClusterBlast, or the FunBGCeX "Similarity score" column).
 *
 * The two are different quantities, so they are never averaged or mixed; a record
 * carries one or the other and the first present wins.
 */
export const mibigHitScore = (hit?: MibigHit | null): number | null => {
  if (!hit) return null;
  if (typeof hit.funsuite_synteny_score === 'number') return hit.funsuite_synteny_score;
  if (typeof hit.similarity === 'number') return hit.similarity;
  return null;
};

/** Human-readable name of the metric `mibigHitScore` returned, for labels and tooltips. */
export const mibigHitScoreLabel = (hit?: MibigHit | null): string => {
  if (hit && typeof hit.funsuite_synteny_score === 'number') {
    return 'FunSuite synteny score';
  }
  return 'Upstream similarity';
};
