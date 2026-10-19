import type { ChamoisClass, ChamoisPrediction, ChemicalClassification } from '../types/bgc';

/**
 * What a Chemical Classification record can say about CHAMOIS (T101, decision 15). CHAMOIS is optional and opt-in:
 * the default run never asks for it, so its `chamois` block is `null`. The five states keep that
 * apart from a failure and from missing data, read only from what the report recorded (`chamois`,
 * `metadata.chamois_requested`, `metadata.chamois_error`); nothing is inferred and no value is
 * invented.
 *
 * - `available`: CHAMOIS ran and predicted this BGC's region; `prediction` holds its own classes
 *   (possibly none: a region for which no class passed upstream's 0.5 call).
 * - `failed`: the run asked for CHAMOIS but it gave this BGC no prediction (`metadata.chamois_error`
 *   names why: no region GenBank file located, a record CHAMOIS cannot be given, a failed run).
 * - `not_requested`: the run did not ask for CHAMOIS (`metadata.chamois_requested` is `false`):
 *   nothing ran, which is the default.
 * - `no_answer`: the run asked for CHAMOIS and the record holds neither a prediction nor an error.
 * - `unknown`: a report older than T101 (no `chamois_requested`) with no block: it cannot say
 *   whether CHAMOIS was requested.
 */
export type ChamoisState =
  | { kind: 'available'; prediction: ChamoisPrediction }
  | { kind: 'failed'; error: string }
  | { kind: 'not_requested' }
  | { kind: 'no_answer' }
  | { kind: 'unknown' };

const nonEmptyString = (value: unknown): string | null =>
  typeof value === 'string' && value.trim() !== '' ? value.trim() : null;

/** The CHAMOIS state of one Chemical Classification record, or `null` when the Chemical Classification step has no record for the BGC at all. */
export function chamoisState(cc?: ChemicalClassification | null): ChamoisState | null {
  if (!cc) return null;
  if (cc.chamois) return { kind: 'available', prediction: cc.chamois };
  const requested = cc.metadata?.chamois_requested;
  const error = nonEmptyString(cc.metadata?.chamois_error);
  if (error) return { kind: 'failed', error };
  if (requested === false) return { kind: 'not_requested' };
  return requested === true ? { kind: 'no_answer' } : { kind: 'unknown' };
}

/** The classes CHAMOIS called, most probable first (a display order: every value is CHAMOIS' own). */
export function chamoisClassesByProbability(prediction: ChamoisPrediction): ChamoisClass[] {
  return [...prediction.classes].sort((a, b) => b.probability - a.probability);
}

/** How many of the records carry each state: what the sample-level summary counts. */
export function chamoisStateCounts(
  records: Array<ChemicalClassification | null | undefined>
): Record<ChamoisState['kind'], number> {
  const counts: Record<ChamoisState['kind'], number> = {
    available: 0,
    failed: 0,
    not_requested: 0,
    no_answer: 0,
    unknown: 0,
  };
  for (const record of records) {
    const state = chamoisState(record);
    if (state) counts[state.kind] += 1;
  }
  return counts;
}

/** The sentence every CHAMOIS surface repeats: it is optional and nothing leaves the machine. */
export const CHAMOIS_LOCAL_STATEMENT =
  'CHAMOIS is optional and runs locally on the server (the upstream chamois command in its own environment): nothing is sent to any external service.';

/** How a run switches CHAMOIS on, per execution path. */
export const CHAMOIS_HOW_TO_ENABLE =
  'tick the CHAMOIS box when starting a job, run funsuite chemical-classification --chamois, or set chemical_classification.chamois.enabled: true in config/config.yaml';

/** The reference every CHAMOIS surface cites. */
export const CHAMOIS_CITATION = 'Larralde & Zeller (2025) bioRxiv, doi:10.1101/2025.03.13.642868';
