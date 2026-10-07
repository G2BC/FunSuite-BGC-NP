import type { TierAStructurePrediction } from '../types/bgc';

/**
 * Why Step 2 left a cluster without a structure (T188). A BGC whose class has no collinear assembly
 * line is recorded by `TractabilityGate` (`step2_structure_predictor.py`) as `tractability_tier:
 * "Bypassed"`, with the `status` `Bypassed - Non-tractable assembly line`, empty `a_domains` and
 * monomers, the `consensus_class` it was routed by and `metadata.reason`. That is all the producer
 * records, so the note is worded from it (T125: never from what the page could guess):
 *
 * - the class and `metadata.reason`, as recorded, always;
 * - the reason the Step 2 guide (`docs/step_02_structure_prediction.md`, section 2.1) gives for the
 *   classes it explains, quoted word for word and labelled as the guide's, never as a finding about
 *   this cluster's enzymes: the page does not know which enzymes the cluster carries;
 * - nothing more for a class the guide does not explain (`Other`, `Isocyanide`, `Saccharide`).
 *
 * `web/src/tests/frontendGuidelines.test.mjs` checks every quoted sentence against the guide.
 */

/** A reason the Step 2 guide states for a group of classes, as the guide words it. */
export interface DocumentedBypassReason {
  /** The guide's heading for the group the sentence is about. */
  subject: string;
  /** The guide's sentence, word for word (markdown emphasis removed). */
  quote: string;
}

const CYCLASES: DocumentedBypassReason = {
  subject: 'Terpenes, Indoles, and Alkaloids',
  quote:
    'Biosynthesis is catalyzed by cyclases, prenyltransferases, and decorating monooxygenases acting on central precursors (IPP, DMAPP, tryptophan), lacking modular domain assembly lines.',
};

const ITERATIVE_PKS: DocumentedBypassReason = {
  subject: 'Iterative Fungal PKS (HR-PKS and NR-PKS)',
  quote:
    'Unlike modular bacterial PKS, fungal polyketide synthases are overwhelmingly iterative single enzymes that reuse their active sites cyclically to produce diverse chain lengths and folding patterns without collinear domain order.',
};

/**
 * The classes section 2.1 explains, under the key the gate itself compares:
 * `TractabilityGate.normalize_class` (upper case, runs of whitespace and underscores to one space).
 * HR-PKS and NR-PKS are keys the gate bypasses and the guide lists, but the consolidation's ontology
 * maps both to `PKS` (which the gate processes), so only a report written by other means carries them;
 * `Alkaloid` and `Terpene` are the canonical classes that arrive.
 */
export const DOCUMENTED_BYPASS_REASONS: Readonly<Record<string, DocumentedBypassReason>> = {
  TERPENE: CYCLASES,
  INDOLE: CYCLASES,
  ALKALOID: CYCLASES,
  'HR-PKS': ITERATIVE_PKS,
  'NR-PKS': ITERATIVE_PKS,
};

/** The gate's own normalisation of a class (`TractabilityGate.normalize_class`). */
export function normalizeGateClass(raw: string | null | undefined): string {
  if (!raw) return 'UNKNOWN';
  return raw.trim().toUpperCase().replace(/[\s_]+/g, ' ');
}

export interface BypassNote {
  /** `consensus_class` as Step 2 recorded it; null when empty. */
  consensusClass: string | null;
  /** `metadata.reason`; null when the record has none (a report written by other means). */
  recordedReason: string | null;
  /** The guide's reason for this class; null for a class the guide does not explain. */
  documented: DocumentedBypassReason | null;
}

const nonEmptyString = (value: unknown): string | null =>
  typeof value === 'string' && value.trim() !== '' ? value.trim() : null;

/**
 * Is this prediction a Bypassed one? The one definition of "bypassed" on the page (T203): the tier
 * `TractabilityGate` records, never the status text, the class or an empty `a_domains`. A BGC with no
 * record at all is not bypassed (Step 2 records every bypassed cluster), and a Tier A record whose
 * lists are empty is not either.
 */
export function isBypassed(prediction?: TierAStructurePrediction | null): boolean {
  return !!prediction && prediction.tractability_tier === 'Bypassed';
}

/**
 * What to say about a Bypassed prediction; null for every other tier (Tier A, no record), so the
 * note is drawn only while `isBypassed()`.
 */
export function bypassNote(prediction?: TierAStructurePrediction | null): BypassNote | null {
  if (!prediction || !isBypassed(prediction)) return null;
  const consensusClass = nonEmptyString(prediction.consensus_class);
  return {
    consensusClass,
    recordedReason: nonEmptyString(prediction.metadata?.reason),
    documented: consensusClass ? (DOCUMENTED_BYPASS_REASONS[normalizeGateClass(consensusClass)] ?? null) : null,
  };
}
