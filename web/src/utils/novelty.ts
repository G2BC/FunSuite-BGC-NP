import type { ConsolidatedBGC, MibigHit } from '../types/bgc';
import { mibigHitOf } from './funbgcs.ts';

/**
 * The one novelty definition of the app (data dictionary §5, T64, T134).
 *
 * A BGC is a *novel candidate* when it carries no MIBiG reference-cluster hit: `mibig_top_hit` is
 * null, so neither antiSMASH KnownClusterBlast nor FunSuite's KnownClusterBlast search in
 * `mibig_blast.py` matched it to a MIBiG cluster. No similarity threshold applies: a hit counts
 * whatever its score, because the producers already applied their own acceptance rules and
 * FunSuite has no configured threshold of its own.
 *
 * FunBGCeX's "Similar BGC" is an entry of the FunBGCs database, not a MIBiG cluster, and does not
 * count (T134): a BGC with only a FunBGCs entry is a novel candidate here, and the views show the
 * entry beside that label (`funbgcs_similar_bgc`). Before T134 the entry was stored in
 * `mibig_top_hit` and made 43 of Af293's 57 FunBGCeX BGCs "known" while the MIBiG search skipped
 * them; a report written then still loads, and its FunBGCs-shaped `mibig_top_hit` is read as the
 * FunBGCs entry it is, not as a MIBiG hit (`mibigHitOf`).
 *
 * Every view that counts or labels novelty reads it here, never from its own rule.
 */
export const NOVEL_CANDIDATE_LABEL = 'Novel candidate';

/** One-line statement of the rule, for tooltips and captions. */
export const NOVELTY_RULE =
  'No MIBiG reference-cluster hit (mibig_top_hit is empty); a FunBGCs entry does not count; no similarity threshold';

/** The BGC's MIBiG reference-cluster hit, or null when it is a novel candidate. */
export const knownClusterHit = (bgc: Pick<ConsolidatedBGC, 'mibig_top_hit'>): MibigHit | null => mibigHitOf(bgc);

export const isNovelCandidate = (bgc: Pick<ConsolidatedBGC, 'mibig_top_hit'>): boolean =>
  knownClusterHit(bgc) === null;
