import type { MibigHit } from '../types/bgc';

/**
 * A MIBiG top hit carries a percentage from one of two mutually exclusive producers:
 *
 * - `similarity` — KnownClusterBlast similarity: antiSMASH's own value, or the same
 *   algorithm run by FunSuite's DIAMOND search (`src/funsuite_bgc_np/mibig_blast.py`,
 *   `method: upstream:antismash-kcb-algorithm@8.0.4`); on FunBGCeX hits, its
 *   "Similarity score" column.
 * - `funsuite_synteny_score` — legacy records written before T41 by the retired FunSuite
 *   gene-overlap heuristic (`method: funsuite-heuristic:mibig-synteny`). It is NOT a
 *   KnownClusterBlast similarity.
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
    return 'FunSuite synteny score (legacy)';
  }
  if (hit && typeof hit.score === 'number') {
    return 'KnownClusterBlast similarity';
  }
  return 'Upstream similarity';
};
