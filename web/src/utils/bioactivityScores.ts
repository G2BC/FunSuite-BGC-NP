import type { BioactivityProperties } from '../types/bgc';

/** The five Bioactivity & Properties propensity scores, in radar order. */
export const BIOACTIVITY_SCORE_AXES = [
  { key: 'antibacterial_score', label: 'Antibacterial', short: 'Antibacterial', color: '#06b6d4' },
  { key: 'antifungal_score', label: 'Antifungal', short: 'Antifungal', color: '#10b981' },
  { key: 'cytotoxic_anticancer_score', label: 'Cytotoxic / Anti-cancer', short: 'Cytotoxic', color: '#a855f7' },
  { key: 'antiviral_score', label: 'Antiviral', short: 'Antiviral', color: '#f59e0b' },
  { key: 'immunosuppressive_score', label: 'Immunosuppressive', short: 'Immunosuppressive', color: '#ec4899' },
] as const;

/** Propensity at or above which a BGC counts as a "high bioactivity hit". */
export const HIGH_BIOACTIVITY_THRESHOLD = 0.6;

export interface BioactivityScore {
  label: string;
  short: string;
  color: string;
  val: number;
}

/**
 * The five scores of a Bioactivity & Properties record, or `null` when they were not computed.
 *
 * The contract declares one provenance for all five (`metadata.provenance.bioactivity_scores`),
 * so they are read as one unit: `null` unless every score is a number and the record does not
 * declare them `not_computed`. No bioactivity predictor is wired, so today this is always
 * `null` (T11). A missing score is never read as 0: consumers render <BioactivityNotComputed>.
 */
export const bioactivityScores = (bp?: BioactivityProperties | null): BioactivityScore[] | null => {
  if (!bp) return null;
  const provenance = bp.metadata?.provenance;
  if (provenance && typeof provenance === 'object' && (provenance as Record<string, unknown>).bioactivity_scores === 'not_computed') {
    return null;
  }
  const scores: BioactivityScore[] = [];
  for (const axis of BIOACTIVITY_SCORE_AXES) {
    const val = bp[axis.key];
    if (typeof val !== 'number') return null;
    scores.push({ label: axis.label, short: axis.short, color: axis.color, val });
  }
  return scores;
};

/** Highest of the five scores, or `null` when they were not computed. */
export const topBioactivityScore = (bp?: BioactivityProperties | null): BioactivityScore | null => {
  const scores = bioactivityScores(bp);
  return scores ? scores.reduce((top, s) => (s.val > top.val ? s : top)) : null;
};

/** True only for computed scores with at least one at or above the threshold. */
export const isHighBioactivity = (bp?: BioactivityProperties | null): boolean =>
  (bioactivityScores(bp) ?? []).some((s) => s.val >= HIGH_BIOACTIVITY_THRESHOLD);
