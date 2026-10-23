import type { IterativePksEvidence, TierAStructurePrediction } from '../types/bgc';
import { ROUTING_FAILED_WORD, isBypassedRecord, noEngineRoute, routingFailed } from './structureRoute.ts';

/**
 * Why the Chemical Structure step left a cluster without a structure (T188). A BGC whose route runs no structure engine is recorded
 * by `chemical_structure.py` as `tractability_tier: "Bypassed"` (since T233 the derived alias of its
 * `structure_route`; before it, the Tractability Gate's decision), with the `status` `Bypassed - Non-tractable
 * assembly line`, empty `a_domains` and monomers, the `consensus_class` it was routed by and `metadata.reason`
 * (the route's own words, or T204's sentence for an iterative PKS). That is all the producer records about
 * the decision, so the note is worded from it (T125: never from what the page could guess):
 *
 * - the class and `metadata.reason`, as recorded, always;
 * - the reason the Chemical Structure guide (`docs/chemical_structure.md`, section 2.1) gives for the
 *   classes it explains, quoted word for word and labelled as the guide's, never as a finding about
 *   this cluster's enzymes: the page does not know which enzymes the cluster carries;
 * - nothing more for a class the guide does not explain (`Other`, `Isocyanide`, `Saccharide`);
 * - for a cluster whose locus holds an iterative PKS core (T204: `metadata.iterative_pks_evidence`, which
 *   the consolidated class `PKS` cannot carry), the tools and strings that said so, as recorded, and the
 *   guide's sentence on iterative PKS: the record is what says the cluster was bypassed as one, never
 *   the page's own reading of a class string.
 * - whether the record is route-driven (`structure_route` is recorded, T233): the note then opens with the route's word (T244:
 *   "Class only: the Chemical Structure step did not predict a structure for this cluster.", read through `noEngineRoute()`), where a record of an
 *   older report keeps the words it was always given ("The Tractability Gate bypassed ...": nothing is inferred for it).
 *
 * `web/src/tests/frontendGuidelines.test.mjs` checks every quoted sentence against the guide.
 */

/** A reason the Chemical Structure guide states for a group of classes, as the guide words it. */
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
 * The classes section 2.1 explains, under the key `TractabilityGate.normalize_class` compares (upper case, runs of
 * whitespace and underscores to one space). HR-PKS and NR-PKS are keys the guide lists, but the consolidation's
 * ontology maps both to `PKS`, so only a report written by other means carries them as a class; a consolidated
 * report's iterative PKS arrives as `metadata.iterative_pks_evidence` (T204), which selects the same sentence.
 * `Alkaloid` and `Terpene` are the canonical classes that arrive.
 */
export const DOCUMENTED_BYPASS_REASONS: Readonly<Record<string, DocumentedBypassReason>> = {
  TERPENE: CYCLASES,
  INDOLE: CYCLASES,
  ALKALOID: CYCLASES,
  'HR-PKS': ITERATIVE_PKS,
  'NR-PKS': ITERATIVE_PKS,
};

/** The normalisation of a class that the Chemical Structure step uses (`TractabilityGate.normalize_class`). */
export function normalizeGateClass(raw: string | null | undefined): string {
  if (!raw) return 'UNKNOWN';
  return raw.trim().toUpperCase().replace(/[\s_]+/g, ' ');
}

export interface BypassNote {
  /** `consensus_class` as the Chemical Structure step recorded it; null when empty. */
  consensusClass: string | null;
  /** `metadata.reason`; null when the record has none (a report written by other means). */
  recordedReason: string | null;
  /** The guide's reason for this class, or for the iterative PKS a tool named; null when the guide explains neither. */
  documented: DocumentedBypassReason | null;
  /**
   * The tool predictions whose raw class named an iterative PKS to a routed core, as the Chemical Structure step recorded them
   * (`metadata.iterative_pks_evidence`, T204, derived from the route evidence since T233); empty for any
   * other cluster and for a record written before T204.
   */
  iterativePks: IterativePksEvidence[];
  /**
   * The route's word when the record carries its structure route (T233, T244: Homology analog, Class only, Needs review, Skipped),
   * read through `noEngineRoute()`; null for a record of an older report, whose note says the Tractability Gate bypassed it.
   */
  route: string | null;
  /** The note's first line: the route's word, then the sentence the note always opened with (T244); that sentence alone for an older report. */
  heading: string;
}

/** The sentence after a colon: "Class only: the Chemical Structure step did not ...". */
const lowerFirst = (sentence: string): string => sentence.charAt(0).toLowerCase() + sentence.slice(1);

/** The sentence the note opens with: the same for every record the Chemical Structure step ran no structure engine for. */
export const NO_STRUCTURE_PREDICTED = 'The Chemical Structure step did not predict a structure for this cluster.';

const nonEmptyString = (value: unknown): string | null =>
  typeof value === 'string' && value.trim() !== '' ? value.trim() : null;

/**
 * The entries of `metadata.iterative_pks_evidence` that are what the Chemical Structure step writes (a tool, its original id,
 * its raw class and the labels read from it), in the order recorded. An entry that is not one, or a value
 * that is not a list, is dropped: nothing is made up to fill the note.
 */
export function iterativePksEvidence(prediction?: TierAStructurePrediction | null): IterativePksEvidence[] {
  const recorded: unknown = prediction?.metadata?.iterative_pks_evidence;
  if (!Array.isArray(recorded)) return [];
  const entries: IterativePksEvidence[] = [];
  for (const entry of recorded as unknown[]) {
    if (typeof entry !== 'object' || entry === null) continue;
    const { tool_name, original_id, raw_class, iterative_pks_classes } = entry as Record<string, unknown>;
    const tool = nonEmptyString(tool_name);
    const id = nonEmptyString(original_id);
    const raw = nonEmptyString(raw_class);
    const labels = Array.isArray(iterative_pks_classes)
      ? (iterative_pks_classes as unknown[]).map(nonEmptyString).filter((label): label is string => label !== null)
      : [];
    if (tool === null || id === null || raw === null || labels.length === 0) continue;
    entries.push({ tool_name: tool, original_id: id, raw_class: raw, iterative_pks_classes: labels });
  }
  return entries;
}

/**
 * Is this prediction a Bypassed one? The one definition of "bypassed" on the page (T203): the Chemical Structure step ran no structure engine for it,
 * decided by the structure route (T231: Skipped, Needs review, Class only and Homology analog) and, for a report written before
 * the routing, by the alias it was stored with (`isBypassedRecord`, `utils/structureRoute.ts`, the only file that reads either),
 * never by the status text, the class or an empty `a_domains`. A BGC with no record at all is not bypassed (the Chemical Structure step records every
 * bypassed cluster), and a Partial record whose lists are empty is not either (it holds building blocks and never a SMILES).
 */
export function isBypassed(prediction?: TierAStructurePrediction | null): boolean {
  return isBypassedRecord(prediction);
}

/**
 * What to say about a Bypassed prediction; null for every other record (Assembled, Partial, no record), so the
 * note is drawn only while `isBypassed()`.
 */
export function bypassNote(prediction?: TierAStructurePrediction | null): BypassNote | null {
  if (!prediction || !isBypassed(prediction)) return null;
  const consensusClass = nonEmptyString(prediction.consensus_class);
  const iterativePks = iterativePksEvidence(prediction);
  // a route that could not be computed is `Routing failed` (T430), not an older report; the routing warning itself is in the problems notice
  const route = noEngineRoute(prediction)?.word ?? (routingFailed(prediction) ? ROUTING_FAILED_WORD : null);
  return {
    consensusClass,
    recordedReason: nonEmptyString(prediction.metadata?.reason),
    documented:
      iterativePks.length > 0
        ? ITERATIVE_PKS
        : consensusClass
          ? (DOCUMENTED_BYPASS_REASONS[normalizeGateClass(consensusClass)] ?? null)
          : null,
    iterativePks,
    route,
    heading: route !== null ? `${route}: ${lowerFirst(NO_STRUCTURE_PREDICTED)}` : NO_STRUCTURE_PREDICTED,
  };
}
