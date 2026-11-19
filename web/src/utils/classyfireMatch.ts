/**
 * How a ClassyFire answer was matched to the structure asked about (T462, board decision 57). The ONE reader of `metadata.classyfire.matched_on`,
 * `inchikey` and `entity_inchikey`.
 *
 * The Chemical Classification step asks ClassyFire for the entity of a structure's InChIKey. A service may answer the entity of the SAME structure
 * WITHOUT its stereochemistry (the first block of the InChIKey is the same and the second is the standard stereo-free `UHFFFAOYSA`): the Fiehn mirror
 * keeps one entity per skeleton and did so for the two stereo structures of the Af293 run of the audit. The client accepts that answer, flagged
 * `matched_on: stereo_free_inchikey`, with both keys; an answer for the exact key is `exact_inchikey`. The `classyfire_*` labels are the same fields
 * either way, so a view that shows them takes the match from here and says, for a stereo-free answer, that the class is of the compound without
 * stereochemistry.
 *
 * Nothing is inferred (T125). A record written before T462 has no `matched_on`: the view is `not_recorded` and says so; a stereo-free answer is never
 * recognised from the keys, the SMILES or the host. A `matched_on` that is not one of the two values is read as not recorded, never repaired. A record
 * with no ClassyFire block (the service gave nothing, or was not asked) has `no_answer`: the tool's state is `utils/toolStates.ts`'s.
 *
 * Pure (no rendering): `components/classification/CompoundClassesTable.tsx` (the dagger and its footnote) and `components/common/StereoFreeClassCaption.tsx` (the gallery tile) draw it; `classyfireMatch.test.mjs` runs it over real records without a browser.
 */
import type { ChemicalClassification, ClassyFireMatchedOn } from '../types/bgc';

/** The two values of `matched_on`, in the order of `consolidation/models.py` `CLASSYFIRE_MATCHED_ON` (`dataIngestion.test.mjs` compares). */
export const CLASSYFIRE_MATCHED_ON: readonly ClassyFireMatchedOn[] = ['exact_inchikey', 'stereo_free_inchikey'];

/**
 * The one sentence a view says about a ClassyFire class that is of the compound without stereochemistry. It is the producer's own text
 * (`consolidation/models.py` `CLASSYFIRE_STEREO_FREE_TEXT`, which the step status quotes; `dataIngestion.test.mjs` compares the two).
 */
export const STEREO_FREE_CLASS_TEXT = "ClassyFire's class of the compound without stereochemistry (the service has no entry for this stereoisomer)";

/** What a card says for an exact answer. */
export const EXACT_MATCH_TEXT = 'ClassyFire answered the entity of the exact InChIKey of this structure.';

/** What a card says for a record that does not hold the match (a report written before T462). */
export const MATCH_NOT_RECORDED_TEXT = 'This report does not record how ClassyFire matched the structure (it was written before FunSuite recorded it); none is inferred.';

export type ClassyFireMatchView =
  | { state: 'no_answer' }
  | { state: 'not_recorded'; text: string }
  | { state: 'exact'; text: string; keys: string | null }
  | { state: 'stereo_free'; text: string; keys: string | null };

const isObject = (value: unknown): value is Record<string, unknown> => typeof value === 'object' && value !== null && !Array.isArray(value);
const key = (value: unknown): string | null => (typeof value === 'string' && value.trim() !== '' ? value.trim() : null);

/** "Asked for X; ClassyFire answered Y." from the two keys the record holds, or `null` when it holds neither. */
function keysText(asked: string | null, answered: string | null): string | null {
  if (asked !== null && answered !== null) return asked === answered ? `InChIKey ${asked}.` : `Asked for ${asked}; ClassyFire answered ${answered}.`;
  if (asked !== null) return `Asked for ${asked}.`;
  if (answered !== null) return `ClassyFire answered ${answered}.`;
  return null;
}

/** The match of the ClassyFire answer a Chemical Classification record holds. */
export function classyfireMatch(classification: Pick<ChemicalClassification, 'metadata'> | null | undefined): ClassyFireMatchView {
  const metadata = classification?.metadata;
  const block = isObject(metadata) ? metadata.classyfire : undefined;
  if (!isObject(block)) return { state: 'no_answer' };
  const matched = CLASSYFIRE_MATCHED_ON.find((value) => value === block.matched_on);
  if (matched === undefined) return { state: 'not_recorded', text: MATCH_NOT_RECORDED_TEXT };
  const keys = keysText(key(block.inchikey), key(block.entity_inchikey));
  return matched === 'stereo_free_inchikey' ? { state: 'stereo_free', text: STEREO_FREE_CLASS_TEXT, keys } : { state: 'exact', text: EXACT_MATCH_TEXT, keys };
}

/**
 * Whether the class a compact view shows is ClassyFire's AND of the compound without stereochemistry: the molecule gallery prints NP-Classifier's
 * class when it has one and ClassyFire's otherwise, so the sentence belongs there only in the second case.
 */
export function showsStereoFreeClass(classification: Pick<ChemicalClassification, 'metadata' | 'npclassifier_class' | 'classyfire_class'> | null | undefined): boolean {
  if (!classification || classification.npclassifier_class || !classification.classyfire_class) return false;
  return classyfireMatch(classification).state === 'stereo_free';
}

/** What ClassyFire's answer holds beyond the four ranks (T802: the dashboard's Substituents and Alternative parents panels): the names as the service wrote them, in its order; empty where the record has none. */
export interface ClassyFireFacts {
  substituents: string[];
  alternativeParents: string[];
}

export function classyfireFacts(classification: Pick<ChemicalClassification, 'metadata'> | null | undefined): ClassyFireFacts {
  const metadata = classification?.metadata;
  const block = isObject(metadata) ? metadata.classyfire : undefined;
  if (!isObject(block)) return { substituents: [], alternativeParents: [] };
  const names = (value: unknown, pick: (entry: unknown) => unknown): string[] =>
    (Array.isArray(value) ? value : []).map(pick).filter((name): name is string => typeof name === 'string' && name.trim() !== '');
  return {
    substituents: names(block.substituents, (entry) => entry),
    alternativeParents: names(block.alternative_parents, (entry) => (isObject(entry) ? entry.name : undefined)),
  };
}
