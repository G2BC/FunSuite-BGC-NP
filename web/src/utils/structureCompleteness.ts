import type { ConsolidatedBGC, StructureCompleteness } from '../types/bgc';

/**
 * What a record can say about a partial structure (T113, decision 19). RAIChU draws a wildcard
 * (dummy) atom, `[*]`, for a module no predictor called, so the SMILES of such a BGC is a fragment,
 * not a compound. The Chemical Structure step keeps the fragment and flags it (`structure_completeness`), and every
 * consumer that would have scored it or sent it to a service records under `metadata.withheld`
 * why its value is absent. Everything here reads only what the report recorded; nothing is
 * inferred from the SMILES (the browser has no chemistry toolkit, and the flag is FunSuite's own
 * check, `funsuite-heuristic:wildcard-atom`) and no value is invented.
 *
 * A record without the flag (no SMILES, or a report older than T113) is not partial as far as the
 * views know: its values are shown as they were written. Re-running `funsuite chemical-structure`,
 * `classify` and `bioactivity` adds the flag and withholds the fragment.
 */

/** The consumers that withhold a partial structure: the keys of `metadata.withheld`. */
export type WithheldConsumer =
  | 'bgc_map'
  | 'npclassifier'
  | 'classyfire'
  | 'molecular_weight'
  | 'admet_ai'
  | 'deeppk';

interface Flagged {
  structure_completeness?: StructureCompleteness | null;
  metadata?: unknown;
}

const nonEmptyString = (value: unknown): string | null =>
  typeof value === 'string' && value.trim() !== '' ? value.trim() : null;

/** The flag of a record when it says `partial`; `null` for a whole structure, none, or no flag. */
export function partialStructure(record?: Flagged | null): StructureCompleteness | null {
  const flag = record?.structure_completeness;
  return flag && flag.status === 'partial' ? flag : null;
}

export const isPartialStructure = (record?: Flagged | null): boolean => partialStructure(record) !== null;

/**
 * The reason a consumer recorded for withholding its value (`metadata.withheld[consumer]`), or
 * `null` when the record recorded none for it (a consumer the run skipped, or an older report).
 */
export function withheldReason(record: Flagged | null | undefined, consumer: WithheldConsumer): string | null {
  const metadata = record?.metadata;
  if (!metadata || typeof metadata !== 'object') return null;
  const withheld = (metadata as Record<string, unknown>).withheld;
  if (!withheld || typeof withheld !== 'object') return null;
  return nonEmptyString((withheld as Record<string, unknown>)[consumer]);
}

/** The partial flag of a BGC: the Chemical Structure step's, else the one the Chemical Classification step or the Bioactivity & Properties step recorded. */
export function bgcPartialStructure(bgc?: ConsolidatedBGC | null): StructureCompleteness | null {
  return (
    partialStructure(bgc?.structure_prediction) ??
    partialStructure(bgc?.chemical_classification) ??
    partialStructure(bgc?.bioactivity_properties)
  );
}

/** How many BGCs carry a partial structure: what the sample-level summaries and funnel count. */
export const countPartialStructures = (bgcs: ConsolidatedBGC[]): number =>
  bgcs.filter((bgc) => bgcPartialStructure(bgc) !== null).length;

/** The sentence every partial-structure surface repeats: what the flag means. */
export const PARTIAL_STRUCTURE_MEANING =
  'A wildcard atom (*) stands for a module no predictor called, so the SMILES is a fragment and not a whole compound.';

/** What happens to a partial structure, by step (named by function, T253). */
export const PARTIAL_STRUCTURE_CONSEQUENCE = {
  chemicalStructure: 'It is kept and drawn as RAIChU wrote it, but BGC-MAP was not run on it.',
  chemicalClassification: 'NPClassifier and ClassyFire were not asked about it: it was not given to NP-Classifier and nothing was sent to ClassyFire.',
  bioactivityProperties: 'No molecular weight or ADMET-AI profile was computed for it and nothing was sent to Deep-PK.',
} as const;
