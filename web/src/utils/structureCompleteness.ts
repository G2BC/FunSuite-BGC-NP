import type { ConsolidatedBGC, StructureCompleteness, StructureScope, WildcardStatus } from '../types/bgc';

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
 *
 * "Complete" says ONLY that the SMILES has no wildcard atom (T454, board decision 56 Q9.2): `wildcardStatus()` reads it in the precise words (`no_wildcards` / `has_wildcards`),
 * and WHAT the structure is lives in `structure_scope`: `structureScope()` and `bgcStructureScope()` are the ONE reader of it (`frontendGuidelines.test.mjs` fails a read
 * elsewhere). A `core_scaffold` is the product of the scaffold-forming enzymes alone, with no tailoring modelled, so the class and the properties computed from it are of the
 * scaffold and not of the final metabolite: the structure, the classes and the properties each carry a chip that says so. A record with no scope (no SMILES, or a report written
 * before T454) draws nothing: the scope is never inferred, and no sentence says it is missing.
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
  structure_scope?: StructureScope | null;
  metadata?: unknown;
}

const nonEmptyString = (value: unknown): string | null =>
  typeof value === 'string' && value.trim() !== '' ? value.trim() : null;

/**
 * What the wildcard check says, in the precise words (T454): `wildcard_status` as the record holds it, else `status` read in them (a file opened from disk may be a report written
 * before T454; the server fills the field). `null` for no flag or a value of another spelling.
 */
export function wildcardStatus(flag?: StructureCompleteness | null): WildcardStatus | null {
  if (!flag) return null;
  if (flag.wildcard_status === 'no_wildcards' || flag.wildcard_status === 'has_wildcards') return flag.wildcard_status;
  if (flag.status === 'partial') return 'has_wildcards';
  return flag.status === 'complete' ? 'no_wildcards' : null;
}

/** The flag of a record when it has a wildcard atom; `null` for a whole structure, none, or no flag. */
export function partialStructure(record?: Flagged | null): StructureCompleteness | null {
  const flag = record?.structure_completeness;
  return flag && wildcardStatus(flag) === 'has_wildcards' ? flag : null;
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

// ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------
// What the structure is (T454, board decision 56 Q9.2)
// ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------

/** The two scopes, in the order of `StructureScope` in `consolidation/models.py` (`dataIngestion.test.mjs` compares). */
export const STRUCTURE_SCOPES: readonly StructureScope[] = ['core_scaffold', 'tailored_product'];

/** The chip's label for each scope: `SCOPE_WORDS` of `structure_routing.py` (`structureScope.test.mjs` compares). */
export const STRUCTURE_SCOPE_LABEL: Record<StructureScope, string> = {
  core_scaffold: 'Core scaffold',
  tailored_product: 'Tailored product',
};

/** What each scope is, in the words of `SCOPE_MEANINGS` of `structure_routing.py` (`structureScope.test.mjs` compares). */
export const STRUCTURE_SCOPE_MEANING: Record<StructureScope, string> = {
  core_scaffold: 'the predicted core scaffold: no tailoring reaction is modelled, so it is not the final metabolite',
  tailored_product: 'a predicted product whose tailoring reactions were modelled',
};

/** What the chip sits on: the structure itself, the classes computed from it, or the properties computed from it. */
export type ScopeSubject = 'structure' | 'structures' | 'classes' | 'properties';

const SUBJECT_LEAD: Record<ScopeSubject, string> = {
  structure: 'This structure is',
  structures: 'These structures are',
  classes: 'These classes are of',
  properties: 'These properties are of',
};

export interface StructureScopeView {
  scope: StructureScope;
  /** The chip's text. */
  label: string;
  /** The tooltip (and the screen-reader description): what the record is OF, in the subject's words. */
  meaning: string;
}

/** The scope a record holds, as a view; `null` when it holds none (no SMILES, a report written before T454, a value of another spelling): nothing is drawn and none is inferred. */
export function structureScope(record: Flagged | null | undefined, subject: ScopeSubject): StructureScopeView | null {
  const scope = STRUCTURE_SCOPES.find((value) => value === record?.structure_scope);
  if (scope === undefined) return null;
  return { scope, label: STRUCTURE_SCOPE_LABEL[scope], meaning: `${SUBJECT_LEAD[subject]} ${STRUCTURE_SCOPE_MEANING[scope]}.` };
}

/** The scope of a BGC's structure: the Chemical Structure step's, else the one the Chemical Classification step or the Bioactivity & Properties step carried. */
export function bgcStructureScope(bgc: ConsolidatedBGC | null | undefined, subject: ScopeSubject): StructureScopeView | null {
  return (
    structureScope(bgc?.structure_prediction, subject) ??
    structureScope(bgc?.chemical_classification, subject) ??
    structureScope(bgc?.bioactivity_properties, subject)
  );
}
