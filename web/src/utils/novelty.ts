import type { ConsolidatedBGC, MibigHit } from '../types/bgc';

/**
 * The one novelty definition of the app (data dictionary §5, T64).
 *
 * A BGC is a *novel candidate* when it carries no reference-cluster hit: `mibig_top_hit` is
 * null, so none of its producers (antiSMASH KnownClusterBlast, FunSuite's KnownClusterBlast
 * search in `mibig_blast.py`, FunBGCeX) matched it. No similarity threshold applies: a hit
 * counts whatever its score, because the producers already applied their own acceptance rules
 * and FunSuite has no configured threshold of its own.
 *
 * Every view that counts or labels novelty reads it here, never from its own rule.
 */
export const NOVEL_CANDIDATE_LABEL = 'Novel candidate';

/** One-line statement of the rule, for tooltips and captions. */
export const NOVELTY_RULE = 'No reference-cluster hit (mibig_top_hit is empty); no similarity threshold';

/** The BGC's reference-cluster hit, or null when it is a novel candidate. */
export const knownClusterHit = (bgc: Pick<ConsolidatedBGC, 'mibig_top_hit'>): MibigHit | null =>
  bgc.mibig_top_hit ?? null;

export const isNovelCandidate = (bgc: Pick<ConsolidatedBGC, 'mibig_top_hit'>): boolean =>
  knownClusterHit(bgc) === null;
