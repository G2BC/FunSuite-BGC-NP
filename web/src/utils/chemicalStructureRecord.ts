import type { TierAStructurePrediction } from '../types/bgc';
import { isBypassed } from './bypassReason.ts';
import { noEngineRoute } from './structureRoute.ts';

/**
 * The words of the BGC page's Chemical Structure tab that state a value of the prediction record (T203). The page
 * words a value only from what the Chemical Structure step recorded for that cluster (T125), so each statement here is one of
 * three things, and never a constant standing in for a value:
 *
 * - the value as the record holds it (`raichu_details.cyclisation_type`, `metadata.tools_executed`,
 *   `metadata.engine`, `method`, the monomer list);
 * - for a record the Chemical Structure step ran no structure engine for (`isBypassed()`, the one definition), the cause: it assembled no
 *   structure and keeps no RAIChU result or BGC-MAP score, and no A-domain call except those of the NRPS module of a fused
 *   PKS-NRPS core (T237: the table then lists them, with no structure) (`chemical_structure.py`, `predict_bgc`;
 *   guide section 2.3), which is not the same as "none found". Since T233 the structure route decides this, and since T244 the
 *   words say the route (`noEngineWords()`): "the Class only route runs no structure engine", "Not run: Class only", the route's
 *   word from `noEngineRoute()` (`utils/structureRoute.ts`, the one reader of the route) and the producer's own account of the
 *   four routes (they hold no structure engine). A routed record also holds the evidence harvest (`cores`), an analog hit and a
 *   hint, and a mixed locus read its A-domain calls in process (gate G5) without keeping them, so the words claim no more than
 *   "no structure engine ran, nothing was assembled or kept": never "no engine ran", "nothing was searched" or "bypassed before
 *   the predictors ran". A record of an older report (no route) keeps the words it was always worded with ("bypassed"):
 *   nothing is inferred from its class or its status;
 * - "Not recorded" when an older or hand-written report lacks the field: no default is invented.
 *
 * Every function is pure and imports types only (and the one definition of "bypassed" and the route's word), so
 * `web/src/tests/frontendGuidelines.test.mjs` runs them without a browser.
 */

export const NOT_RECORDED = 'Not recorded';
/** A Bypassed cluster of an older report has no monomers because the Chemical Structure step never looked for any, not because it found none. */
export const BYPASSED_NOT_PREDICTED = 'Not predicted: bypassed';
/** A Bypassed cluster of an older report was routed past every engine: no value was computed. */
export const BYPASSED_NOT_RUN = 'Not run: bypassed';

/** One cell of the structure card's grid: a value the Chemical Structure step wrote, or a statement about why there is none. */
export interface CellText {
  text: string;
  /** True when `text` is a value the record holds; false for "Not recorded" and the Bypassed causes. */
  recorded: boolean;
  /** A caption under the value, also from the record; null when there is none. */
  detail: string | null;
}

const nonEmptyString = (value: unknown): string | null =>
  typeof value === 'string' && value.trim() !== '' ? value.trim() : null;

const absent = (text: string): CellText => ({ text, recorded: false, detail: null });
const value = (text: string, detail: string | null = null): CellText => ({ text, recorded: true, detail });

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

/** "Monomers": the length of the recorded list; for a cluster no structure engine ran for, the Chemical Structure step predicted none because it did not look. */
export function monomersCell(prediction: TierAStructurePrediction): CellText {
  const noEngine = noEngineWords(prediction);
  if (noEngine) return absent(noEngine.notPredicted);
  const monomers = prediction.predicted_monomer_sequence;
  if (!Array.isArray(monomers)) return absent(NOT_RECORDED);
  return value(`${monomers.length} ${monomers.length === 1 ? 'unit' : 'units'}`);
}

/**
 * "Cyclization": RAIChU's own `raichu_details.cyclisation_type`. The RiPP branch records no type but says
 * `source_mode: "fungal_ripp_hunter"` and `is_cyclic: false` (no macrocyclisation is declared to RAIChU,
 * `ripp.py`), which is stated as that and only while the record has a structure. No type, no word: never a
 * default such as "Linear".
 */
export function cyclizationCell(prediction: TierAStructurePrediction): CellText {
  const noEngine = noEngineWords(prediction);
  if (noEngine) return absent(noEngine.notRun);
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
  return absent(NOT_RECORDED);
}

/**
 * "Synthesis Engine": the tools the record says ran (`metadata.tools_executed`, with `metadata.engine` as the
 * caption), else the engine it names. The RiPP branch records `engine` and `ripp_hunter_method`: when that
 * method is `not_computed` the hunter did not run, whatever engine was asked for, and the caption says so.
 */
export function synthesisEngineCell(prediction: TierAStructurePrediction): CellText {
  const noEngine = noEngineWords(prediction);
  if (noEngine) return absent(noEngine.notRun);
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
  return absent(NOT_RECORDED);
}

/** The ribbon's empty text for a record a structure engine ran for: an Assembled record whose list is empty, a Partial one (it assembles none). */
export const RIBBON_EMPTY = 'No collinear assembly monomers predicted for this cluster.';
/** The domain table's empty text: "recorded", because a Partial record may be a RiPP one whose branch harvests no A or AT domain. */
export const DOMAINS_EMPTY = 'The Chemical Structure step recorded no adenylation (A) or acyltransferase (AT) domains for this cluster.';
/** The structure canvas's empty text for a record a structure engine ran for. */
export const CANVAS_EMPTY = 'No chemical scaffold was generated for this cluster.';

/** The words of a cluster of an older report (no route) that the Chemical Structure step bypassed, as the tab always worded them (T188, T203). */
export const RIBBON_EMPTY_BYPASSED = 'The Chemical Structure step assembled no monomers for this cluster: it was bypassed.';
export const DOMAINS_EMPTY_BYPASSED =
  'The Chemical Structure step recorded no adenylation (A) or acyltransferase (AT) domain calls for this cluster: it was bypassed, and a bypassed cluster keeps A-domain calls only for the NRPS module of a fused PKS-NRPS.';
export const BGC_MAP_BYPASSED =
  'BGC-MAP was not run on this cluster: it scores a predicted structure, and the Chemical Structure step predicted none for this bypassed cluster.';

/**
 * What the Chemical Structure tab says of a record the Chemical Structure step ran no structure engine for, wherever it would otherwise state a value (T203), in
 * the route's word (T244). The tab draws these strings and words none of its own; `isBypassed()` decides that the record is one.
 */
export interface NoEngineWords {
  /** The route's word ("Class only"); null for a record of an older report, which keeps the "bypassed" words it was always given. */
  route: string | null;
  /** The line under the card's title. */
  subtitle: string;
  /** The Monomers cell. */
  notPredicted: string;
  /** The Cyclization, BGC-MAP Match and Synthesis Engine cells. */
  notRun: string;
  /** The structure canvas, which holds no drawing. */
  canvas: string;
  /** The assembly ribbon, which holds no module. */
  ribbon: string;
  /** The domain table when it lists no domain (a Homology analog record may keep the A domain of a fused PKS-NRPS's NRPS module). */
  domains: string;
  /** The BGC-MAP card, which holds no score. */
  bgcMap: string;
}

/** The words of an older report's bypassed cluster: what the tab said before the routing, unchanged (nothing is inferred). */
export const BYPASSED_WORDS: Readonly<NoEngineWords> = {
  route: null,
  subtitle: 'No structure: the Chemical Structure step bypassed this cluster.',
  notPredicted: BYPASSED_NOT_PREDICTED,
  notRun: BYPASSED_NOT_RUN,
  canvas: 'No chemical scaffold was generated for this bypassed cluster.',
  ribbon: RIBBON_EMPTY_BYPASSED,
  domains: DOMAINS_EMPTY_BYPASSED,
  bgcMap: BGC_MAP_BYPASSED,
};

/** Why a route of the four assembles nothing, in the producer's account of them (`_bypassed_record`: its locus route "holds no structure engine"). */
export const runsNoStructureEngine = (word: string): string => `the ${word} route runs no structure engine`;

/**
 * The words for a record the Chemical Structure step ran no structure engine for (`isBypassed()`), by its route (T244); null for every other record
 * (Assembled, Partial, no record), whose values the tab states from the record. A record that carries its route says the route's
 * word and that the route runs no structure engine; one of an older report keeps `BYPASSED_WORDS`.
 */
export function noEngineWords(prediction?: TierAStructurePrediction | null): NoEngineWords | null {
  if (!prediction || !isBypassed(prediction)) return null;
  const route = noEngineRoute(prediction);
  if (route === null) return BYPASSED_WORDS;
  const { word } = route;
  const engine = runsNoStructureEngine(word);
  return {
    route: word,
    subtitle: `No structure: ${engine}.`,
    notPredicted: `Not predicted: ${word}`,
    notRun: `Not run: ${word}`,
    canvas: `No chemical scaffold was generated on the ${word} route.`,
    ribbon: `The Chemical Structure step assembled no monomers for this cluster: ${engine}.`,
    domains: `The Chemical Structure step recorded no adenylation (A) or acyltransferase (AT) domain calls for this cluster: ${engine} and keeps ${
      route.keepsModuleCalls ? 'A-domain calls only for the NRPS module of a fused PKS-NRPS' : 'no A-domain call'
    }.`,
    bgcMap: `BGC-MAP was not run on this cluster: it scores a predicted structure, and the ${word} route predicts none.`,
  };
}
