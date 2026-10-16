import type { TierAStructurePrediction } from '../types/bgc';
import { isBypassed } from './bypassReason.ts';

/**
 * The words of the BGC page's Step 2 tab that state a value of the prediction record (T203). The page
 * words a value only from what Step 2 recorded for that cluster (T125), so each statement here is one of
 * three things, and never a constant standing in for a value:
 *
 * - the value as the record holds it (`raichu_details.cyclisation_type`, `metadata.tools_executed`,
 *   `metadata.engine`, `method`, the monomer list);
 * - for a Bypassed record, the cause: Step 2 bypassed the cluster, so it assembled no structure and keeps no
 *   RAIChU result or BGC-MAP score, and no A-domain call except those of the NRPS module of a fused PKS-NRPS core
 *   (T237: the table then lists them, with no structure) (`step2_structure_predictor.py`, `predict_bgc`; guide
 *   section 2.3), which is not the same as "none found". Since T233 the structure route decides this, and a routed
 *   record also holds the evidence harvest (`cores`), an analog hit and a hint, and a mixed locus read its A-domain
 *   calls in process (gate G5) without keeping them, so the words below claim no more than "nothing was assembled
 *   or kept": never "no engine ran", "nothing was searched" or "bypassed before the predictors ran";
 * - "Not recorded" when an older or hand-written report lacks the field: no default is invented.
 *
 * Every function is pure and imports types only (and the one definition of "bypassed"), so
 * `web/src/tests/frontendGuidelines.test.mjs` runs them without a browser.
 */

export const NOT_RECORDED = 'Not recorded';
/** A Bypassed cluster has no monomers because Step 2 never looked for any, not because it found none. */
export const BYPASSED_NOT_PREDICTED = 'Not predicted: bypassed';
/** A Bypassed cluster was routed past every engine: no value was computed. */
export const BYPASSED_NOT_RUN = 'Not run: bypassed';

/** One cell of the structure card's grid: a value Step 2 wrote, or a statement about why there is none. */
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
  if (isBypassed(prediction)) return 'No structure: Step 2 bypassed this cluster.';
  if (!nonEmptyString(prediction.predicted_structure_smiles)) return 'No structure was recorded for this cluster.';
  const producer = producerOf(prediction.method);
  return producer
    ? `Structure assembled by ${producer}.`
    : 'Structure as Step 2 recorded it; the report names no producer for it.';
}

/** "Monomers": the length of the recorded list; for a Bypassed cluster Step 2 predicted none because it did not look. */
export function monomersCell(prediction: TierAStructurePrediction): CellText {
  if (isBypassed(prediction)) return absent(BYPASSED_NOT_PREDICTED);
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
  if (isBypassed(prediction)) return absent(BYPASSED_NOT_RUN);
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
  if (isBypassed(prediction)) return absent(BYPASSED_NOT_RUN);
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

/** The ribbon's empty text. A Bypassed cluster was not looked at for monomers; a Tier A one was and none was assembled (an A_PARTIAL record, Tier A by the alias, assembles none). */
export const RIBBON_EMPTY = 'No collinear assembly monomers predicted for this cluster.';
export const RIBBON_EMPTY_BYPASSED = 'Step 2 assembled no monomers for this cluster: it was bypassed.';

/** The domain table's empty text: "recorded", because a Tier A record may be a RiPP one whose branch harvests no A or AT domain. */
export const DOMAINS_EMPTY = 'Step 2 recorded no adenylation (A) or acyltransferase (AT) domains for this cluster.';
export const DOMAINS_EMPTY_BYPASSED =
  'Step 2 recorded no adenylation (A) or acyltransferase (AT) domain calls for this cluster: it was bypassed, and a bypassed cluster keeps A-domain calls only for the NRPS module of a fused PKS-NRPS.';

/** What the BGC-MAP card says when there is no score because the cluster was bypassed (it scores a predicted structure). */
export const BGC_MAP_BYPASSED =
  'BGC-MAP was not run on this cluster: it scores a predicted structure, and Step 2 predicted none for this bypassed cluster.';
