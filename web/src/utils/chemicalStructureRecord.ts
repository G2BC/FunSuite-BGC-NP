import type { TierAStructurePrediction } from '../types/bgc';
import { isBypassed } from './bypassReason.ts';
import { funbgcexRippCalls } from './funbgcexRippCall.ts';
import { ROUTING_FAILED_WORD, isRippRecord, noEngineRoute, routingFailed } from './structureRoute.ts';

/**
 * The words of the BGC page's Chemical Structure tab that state a value of the prediction record (T203, T430). The page words a value
 * only from what the Chemical Structure step recorded for that cluster (T125), so each statement here is one of two things, and never a
 * constant standing in for a value:
 *
 * - the value as the record holds it (`raichu_details.cyclisation_type`, `metadata.tools_executed`, `metadata.engine`, `method`, the
 *   monomer list), as a cell of the structure card; a record that holds none gets NO cell (`null`): since T430 (decision 52: "do not
 *   show empty frontend components") a tile with "Not recorded", "Not run: Class only" or "0 units" in it is not drawn, and what a tool
 *   gave a record is said once, with its state word and the reason the record gives, by `utils/toolStates.ts` and the tab's list;
 * - for a record the Chemical Structure step ran no structure engine for (`isBypassed()`, the one definition), the sentence that names
 *   the cause: it assembled no structure and keeps no RAIChU result or BGC-MAP score (`chemical_structure.py`, `predict_bgc`; guide
 *   section 2.3), which is not the same as "none found". Since T233 the structure route decides this, and since T244 the words say the
 *   route (`noEngineWords()`): "the Class only route runs no structure engine", the route's word from `noEngineRoute()`
 *   (`utils/structureRoute.ts`, the one reader of the route) and the producer's own account of the four routes (they hold no structure
 *   engine). A routed record also holds the evidence harvest (`cores`), an analog hit and a hint, and a mixed locus read its A-domain
 *   calls in process (gate G5) without keeping them, so the words claim no more than "no structure engine ran, nothing was assembled
 *   or kept": never "no engine ran", "nothing was searched" or "bypassed before the predictors ran". A record whose route could not be
 *   computed says the routing failed and the producer's own reason; a record of an older report (no route) keeps the words it was
 *   always worded with ("bypassed"): nothing is inferred from its class or its status.
 *
 * Every function is pure and imports types only (and the one definition of "bypassed" and the route's word), so
 * `web/src/tests/frontendGuidelines.test.mjs` runs them without a browser.
 */

/** One cell of the structure card's grid: a value the Chemical Structure step wrote. */
export interface CellText {
  text: string;
  /** A caption under the value, also from the record; null when there is none. */
  detail: string | null;
}

const nonEmptyString = (value: unknown): string | null =>
  typeof value === 'string' && value.trim() !== '' ? value.trim() : null;

const value = (text: string, detail: string | null = null): CellText => ({ text, detail });

/** Display text of a provenance label (`upstream:raichu@1.0.2` is "RAIChU 1.0.2"); null for `not_computed` and for no label. */
function producerOf(method: unknown): string | null {
  const label = nonEmptyString(method);
  if (!label || label === 'not_computed') return null;
  const upstream = label.match(/^upstream:([^@]+)@(.+)$/);
  if (!upstream) return label;
  return `${upstream[1].toLowerCase() === 'raichu' ? 'RAIChU' : upstream[1]} ${upstream[2]}`;
}

/** The line under the card's title: what the record says about the structure, not a claim about how it was made. */
export function structureSubtitle(prediction: TierAStructurePrediction): string {
  const noEngine = noEngineWords(prediction);
  if (noEngine) return noEngine.subtitle;
  if (!nonEmptyString(prediction.predicted_structure_smiles)) return 'No structure was recorded for this cluster.';
  const producer = producerOf(prediction.method);
  return producer
    ? `Structure assembled by ${producer}.`
    : 'Structure as the Chemical Structure step recorded it; the report names no producer for it.';
}

/** "Monomers": the length of the recorded list; null when the record holds none (an empty list is no finding: no tile is drawn for it). */
export function monomersCell(prediction: TierAStructurePrediction): CellText | null {
  const monomers = prediction.predicted_monomer_sequence;
  if (!Array.isArray(monomers) || monomers.length === 0) return null;
  return value(`${monomers.length} ${monomers.length === 1 ? 'unit' : 'units'}`);
}

/**
 * "Cyclization": RAIChU's own `raichu_details.cyclisation_type`. The RiPP branch of a report written before T233 records no type but says
 * `source_mode: "fungal_ripp_hunter"` and `is_cyclic: false` (no macrocyclisation is declared to RAIChU, `ripp.py`), which is stated as
 * that and only while the record has a structure. No type, no word: never a default such as "Linear"; null then.
 */
export function cyclizationCell(prediction: TierAStructurePrediction): CellText | null {
  const details = prediction.raichu_details;
  const type = nonEmptyString(details?.cyclisation_type);
  if (type) return value(type);
  if (
    nonEmptyString(details?.source_mode) === 'fungal_ripp_hunter' &&
    details?.is_cyclic === false &&
    nonEmptyString(prediction.predicted_structure_smiles)
  ) {
    return value('Linear', 'RiPP core peptide: no macrocyclisation is applied');
  }
  return null;
}

/**
 * "Synthesis Engine": the tools the record says ran (`metadata.tools_executed`, with `metadata.engine` as the caption), else the engine it
 * names; null when it names neither. It is read from the record whatever the route (T430): a Homology analog record that kept the A-domain
 * calls of a fused PKS-NRPS names the predictors that made them, and the route is not allowed to contradict it. The RiPP branch records
 * `engine` and `ripp_hunter_method`: when that method is `not_computed` the hunter did not run, whatever engine was asked for, and the
 * caption says so.
 */
export function synthesisEngineCell(prediction: TierAStructurePrediction): CellText | null {
  const metadata = prediction.metadata;
  const tools: unknown = metadata?.tools_executed;
  const executed = Array.isArray(tools)
    ? tools.map(nonEmptyString).filter((tool): tool is string => tool !== null)
    : [];
  const engine = nonEmptyString(metadata?.engine);
  if (executed.length > 0) return value(executed.join(' + '), engine ? `engine: ${engine}` : null);
  if (engine) {
    const hunterDidNotRun = nonEmptyString(metadata?.ripp_hunter_method) === 'not_computed';
    return value(engine, hunterDidNotRun ? 'the RiPP hunter did not run' : null);
  }
  return null;
}

/** The words of an older report's bypassed cluster's subtitle and engine sentence, as the tab always worded them (T188, T203). */
export const BYPASSED_SUBTITLE = 'No structure: the Chemical Structure step bypassed this cluster.';
export const BYPASSED_ENGINES = 'The Chemical Structure step bypassed this cluster.';

/**
 * `metadata.reason` of a record whose route could not be computed (`TractabilityGate.REASON_ROUTE_FAILED` in `chemical_structure.py`;
 * `structureRoute.test.mjs` reads the file so the two cannot drift). The record's own `metadata.reason` is used when it has one.
 */
export const ROUTING_FAILED_REASON = 'The structure route could not be computed, so no engine ran for this cluster';

/**
 * What the Chemical Structure tab says of a record the Chemical Structure step ran no structure engine for (T203, T244, T430): the line
 * under the card's title and the sentence that names the cause for every tool that engine would have run (RAIChU, BGC-MAP, the A-domain
 * predictors), which the tab's list says once for all of them. The tab words none of its own; `isBypassed()` decides that the record is one.
 */
export interface NoEngineWords {
  /** The route's word ("Class only"); `Routing failed` for a record whose route could not be computed; null for an older report, which keeps the "bypassed" words. */
  route: string | null;
  /** The line under the card's title. */
  subtitle: string;
  /** The cause, as a sentence: "The Class only route runs no structure engine." */
  engines: string;
}

/** The words of an older report's bypassed cluster: what the tab said before the routing, unchanged (nothing is inferred). */
export const BYPASSED_WORDS: Readonly<NoEngineWords> = {
  route: null,
  subtitle: BYPASSED_SUBTITLE,
  engines: BYPASSED_ENGINES,
};

/** Why a route of the four assembles nothing, in the producer's account of them (`_bypassed_record`: its locus route "holds no structure engine"). */
export const runsNoStructureEngine = (word: string): string => `the ${word} route runs no structure engine`;

/**
 * The words for a record the Chemical Structure step ran no structure engine for (`isBypassed()`), by its route (T244); null for every
 * other record (Assembled, Partial, no record), whose values the tab states from the record. A record that carries its route says the
 * route's word and that the route runs no structure engine; a record whose route could not be computed says that, with the reason it
 * recorded; one of an older report keeps `BYPASSED_WORDS`.
 */
export function noEngineWords(prediction?: TierAStructurePrediction | null): NoEngineWords | null {
  if (!prediction || !isBypassed(prediction)) return null;
  if (routingFailed(prediction)) {
    const reason = (nonEmptyString(prediction.metadata?.reason) ?? ROUTING_FAILED_REASON).replace(/[.\s]+$/, '');
    return { route: ROUTING_FAILED_WORD, subtitle: `No structure: ${reason}.`, engines: `${reason}.` };
  }
  const route = noEngineRoute(prediction);
  if (route === null) return BYPASSED_WORDS;
  const { word } = route;
  const engine = runsNoStructureEngine(word);
  return {
    route: word,
    subtitle: `No structure: ${engine}.`,
    engines: `${engine.charAt(0).toUpperCase()}${engine.slice(1)}.`,
  };
}

/**
 * Why a record that holds a SMILES holds no drawing of it: RAIChU's own `raichu_details.svg_error` when it recorded one, else that the record
 * gives none (the drawing may also be a file the server could not read, which the dataset does not carry). Never a reason of the page's own.
 */
export function diagramMissingReason(prediction: TierAStructurePrediction): string {
  const recorded = nonEmptyString(prediction.raichu_details?.svg_error);
  return recorded ?? 'The record gives no reason.';
}

/**
 * Does the RiPP card have anything to show (T430, decision 52)? A RiPP record whose precursor hunter recorded a core-peptide candidate, or that
 * carries FunBGCeX's own RiPP call. A hunter that was skipped, could not read its GenBank or found no candidate leaves the card undrawn: it
 * is a row of the tab's list of tools that gave nothing. The one definition, read by the card and by the tab that lays the card out.
 */
export function rippCardShown(prediction?: TierAStructurePrediction | null): boolean {
  if (!prediction || !isRippRecord(prediction)) return false;
  const details = prediction.raichu_details ?? {};
  return nonEmptyString(details.full_precursor) !== null || nonEmptyString(details.core_peptide) !== null || funbgcexRippCalls(prediction).state === 'calls';
}
