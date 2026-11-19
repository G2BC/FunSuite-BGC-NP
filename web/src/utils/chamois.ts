import type { ChamoisClass, ChamoisPrediction, ChemicalClassification } from '../types/bgc';
import { isSkippedReason, serviceReason } from './serviceReasons.ts';

/**
 * What a Chemical Classification record can say about CHAMOIS (T101, decision 15). CHAMOIS is optional and opt-in:
 * the default run never asks for it, so its `chamois` block is `null`. The five states keep that
 * apart from a failure and from missing data (six since T631), read only from what the report recorded (`chamois`,
 * `metadata.chamois_requested`, `metadata.chamois_error`); nothing is inferred and no value is
 * invented.
 *
 * - `available`: CHAMOIS ran and predicted this BGC's region; `prediction` holds its own classes
 *   (possibly none: a region for which no class passed upstream's 0.5 call).
 * - `failed`: the run asked for CHAMOIS but it gave this BGC no prediction (`metadata.chamois_error`
 *   names why: no region GenBank file located, a record CHAMOIS cannot be given, a failed run).
 * - `skipped`: the run asked for CHAMOIS but the BGC is one antiSMASH did not predict, so there is no region for CHAMOIS to read
 *   (T631, board decision 73): the record's `metadata.chamois_error` starts `skipped (`, the producer's word for a tool that was not run.
 *   It is no failure and no missing data: the BGC was never an item CHAMOIS was asked about.
 * - `not_requested`: the run did not ask for CHAMOIS (`metadata.chamois_requested` is `false`):
 *   nothing ran, which is the default.
 * - `no_answer`: the run asked for CHAMOIS and the record holds neither a prediction nor an error.
 * - `unknown`: a report older than T101 (no `chamois_requested`) with no block: it cannot say
 *   whether CHAMOIS was requested.
 */
export type ChamoisState =
  | { kind: 'available'; prediction: ChamoisPrediction }
  | { kind: 'failed'; error: string }
  | { kind: 'skipped'; reason: string }
  | { kind: 'not_requested' }
  | { kind: 'no_answer' }
  | { kind: 'unknown' };

/** The CHAMOIS state of one Chemical Classification record, or `null` when the Chemical Classification step has no record for the BGC at all. */
export function chamoisState(cc?: ChemicalClassification | null): ChamoisState | null {
  if (!cc) return null;
  if (cc.chamois) return { kind: 'available', prediction: cc.chamois };
  const requested = cc.metadata?.chamois_requested;
  const error = serviceReason(cc, 'chamois')?.message ?? null;
  if (error) return isSkippedReason(error) ? { kind: 'skipped', reason: error } : { kind: 'failed', error };
  if (requested === false) return { kind: 'not_requested' };
  return requested === true ? { kind: 'no_answer' } : { kind: 'unknown' };
}

/**
 * The floor a ChemOnt class needs to count as CHAMOIS' prediction for a BGC: a probability of at least this (the user's decision of 2026-11-08). It is the producer's
 * `TOOL_DEFAULTS["chamois"]["min_probability"]` (`chamois.MIN_PROBABILITY`), mirrored here for a report written under the earlier floor (upstream's own call, 0.5), whose
 * `classes` still hold the lower ones; `chamois.test.mjs` / `dataIngestion.test.mjs` keep the two numbers equal. A report written under the new floor holds only classes at
 * or above it, so the filter below changes nothing there.
 */
export const CHAMOIS_MIN_PROBABILITY = 0.9;

/** The classes CHAMOIS called at the floor, most probable first (a display order: every value is CHAMOIS' own). */
export function chamoisClassesByProbability(prediction: ChamoisPrediction): ChamoisClass[] {
  return prediction.classes.filter((c) => c.probability >= CHAMOIS_MIN_PROBABILITY).sort((a, b) => b.probability - a.probability);
}

/** What the CHAMOIS heading says on hover: the producer's method, the region it read and how many genes it took, apart from the numbers the table shows. */
export function chamoisProvenance(prediction: ChamoisPrediction): string {
  const parts = [prediction.method, `region ${prediction.genbank_file} (${prediction.record_name})`];
  if (typeof prediction.genes === 'number') parts.push(`${prediction.genes} genes`);
  parts.push(CHAMOIS_CITATION);
  return parts.join('; ');
}

/** The sentence every CHAMOIS surface repeats: it is optional and nothing leaves the machine. */
export const CHAMOIS_LOCAL_STATEMENT =
  'CHAMOIS is optional and runs locally on the server (the upstream chamois command in its own environment): nothing is sent to any external service.';

/** How a run switches CHAMOIS on, per execution path. */
export const CHAMOIS_HOW_TO_ENABLE =
  'tick the CHAMOIS box when starting a job, run funsuite chemical-classification --chamois, or set chemical_classification.chamois.enabled: true in config/config.yaml';

/** The reference every CHAMOIS surface cites. */
export const CHAMOIS_CITATION = 'Larralde & Zeller (2025) bioRxiv, doi:10.1101/2025.03.13.642868';

export interface ChamoisProbabilityRow {
  name: string;
  /** CHAMOIS' own probability, 0 to 1. */
  probability: number;
  /** The class counts as CHAMOIS' prediction for the cluster: its probability reaches `CHAMOIS_MIN_PROBABILITY`. */
  counts: boolean;
}

/**
 * Every class the report holds for the cluster, most probable first, each with whether it counts (T802: the dashboard draws the classes the report holds with the floor as a line, so a class under
 * it is seen to be under it). A report written under the floor of 0.9 holds only classes that count; one written under upstream's 0.5 holds the lower ones too.
 */
export function chamoisProbabilityRows(prediction: ChamoisPrediction): ChamoisProbabilityRow[] {
  return prediction.classes
    .map((c) => ({ name: c.name, probability: c.probability, counts: c.probability >= CHAMOIS_MIN_PROBABILITY }))
    .sort((a, b) => b.probability - a.probability || a.name.localeCompare(b.name));
}
