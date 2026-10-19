import type { BioactivityProperties, DeepPKEndpointPrediction, DeepPKProfile } from '../types/bgc';
import { withheldReason } from './structureCompleteness.ts';

/**
 * What a Bioactivity & Properties record can say about Deep-PK (T95, decision 15). Deep-PK is opt-in: its SMILES go
 * to an external server, so the default run never asks for it and its `deeppk` block is `null`.
 * The five states keep that apart from failures and from missing data, read only from what the
 * report recorded (`deeppk`, `metadata.deeppk_requested`, `metadata.deeppk_error`,
 * `predicted_structure_smiles`); nothing is inferred and no value is invented.
 *
 * - `available`: the service answered; `profile` holds its own endpoints.
 * - `withheld`: the run asked for Deep-PK but there was no structure to send for a reason the
 *   record gives: the structure is partial (T113: it has a wildcard atom, so it is a fragment and
 *   not a compound) or, since T230, the Chemical Structure route of the BGC predicts no structure at all. It
 *   was not sent, and `metadata.withheld.deeppk` names why. Not a failure of the service.
 * - `failed`: the run asked for Deep-PK but the service refused or could not process this
 *   structure (`metadata.deeppk_error` names why).
 * - `not_requested`: the run did not ask for Deep-PK (`metadata.deeppk_requested` is `false`):
 *   nothing was sent, which is the default.
 * - `no_smiles`: there is no predicted structure for this cluster, so nothing could be sent.
 * - `no_answer`: the run asked for Deep-PK and the record holds neither an answer nor an error.
 * - `unknown`: a report older than T95 (no `deeppk_requested`) with a structure and no block: it
 *   cannot say whether Deep-PK was requested.
 */
export type DeepPkState =
  | { kind: 'available'; profile: DeepPKProfile }
  | { kind: 'withheld'; reason: string }
  | { kind: 'failed'; error: string }
  | { kind: 'not_requested' }
  | { kind: 'no_smiles' }
  | { kind: 'no_answer' }
  | { kind: 'unknown' };

const nonEmptyString = (value: unknown): string | null =>
  typeof value === 'string' && value.trim() !== '' ? value.trim() : null;

export function deepPkState(bp?: BioactivityProperties | null): DeepPkState | null {
  if (!bp) return null;
  if (bp.deeppk) return { kind: 'available', profile: bp.deeppk };
  const withheld = withheldReason(bp, 'deeppk');
  if (withheld) return { kind: 'withheld', reason: withheld };
  const error = nonEmptyString(bp.metadata?.deeppk_error);
  if (error) return { kind: 'failed', error };
  const requested = bp.metadata?.deeppk_requested;
  if (requested === false) return { kind: 'not_requested' };
  if (!nonEmptyString(bp.predicted_structure_smiles)) return { kind: 'no_smiles' };
  return requested === true ? { kind: 'no_answer' } : { kind: 'unknown' };
}

/** Deep-PK's own categories in the order its answer lists them; any other category follows. */
export const DEEPPK_CATEGORY_ORDER = [
  'Absorption',
  'Distribution',
  'Metabolism',
  'Excretion',
  'Toxicity',
  'General Properties',
] as const;

export interface DeepPkCategoryGroup {
  category: string;
  endpoints: DeepPKEndpointPrediction[];
}

/** Endpoints grouped by the category Deep-PK reported, each group in the service's own order. */
export function groupDeepPkEndpoints(endpoints: DeepPKEndpointPrediction[]): DeepPkCategoryGroup[] {
  const byCategory = new Map<string, DeepPKEndpointPrediction[]>();
  for (const endpoint of endpoints) {
    const list = byCategory.get(endpoint.category);
    if (list) list.push(endpoint);
    else byCategory.set(endpoint.category, [endpoint]);
  }
  const known: string[] = DEEPPK_CATEGORY_ORDER.filter((category) => byCategory.has(category));
  const others = [...byCategory.keys()].filter((category) => !known.includes(category));
  return [...known, ...others].map((category) => ({ category, endpoints: byCategory.get(category) ?? [] }));
}

/**
 * Deep-PK's interpretation as text: its HTML line breaks and non-breaking spaces become plain
 * spaces (React would print the tags), nothing else is touched. `null` when the service gave
 * none (the API sends the string `None`).
 */
export function deepPkInterpretation(text?: string | null): string | null {
  if (typeof text !== 'string') return null;
  const plain = text
    .replace(/<br\s*\/?>/gi, ' ')
    .replace(/&nbsp;/gi, ' ')
    .replace(/\s+/g, ' ')
    .trim();
  return plain === '' || plain === 'None' ? null : plain;
}

/** How many of the records carry each state: what the sample-level summary counts. */
export function deepPkStateCounts(records: Array<BioactivityProperties | null | undefined>): Record<DeepPkState['kind'], number> {
  const counts: Record<DeepPkState['kind'], number> = {
    available: 0,
    withheld: 0,
    failed: 0,
    not_requested: 0,
    no_smiles: 0,
    no_answer: 0,
    unknown: 0,
  };
  for (const record of records) {
    const state = deepPkState(record);
    if (state) counts[state.kind] += 1;
  }
  return counts;
}

/** The sentence every Deep-PK surface repeats: what leaves the machine, where, and for how long. */
export const DEEPPK_PRIVACY_STATEMENT =
  'Deep-PK is an external service: the predicted structures (SMILES) are sent to the Deep-PK server at the University of Queensland (biosig.lab.uq.edu.au/deeppk), which deletes stored data 7 days after the results are ready. Nothing is sent unless you ask for it.';

/** How a run switches Deep-PK on, per execution path. */
export const DEEPPK_HOW_TO_ENABLE =
  'tick the Deep-PK box when starting a job, run funsuite bioactivity-properties --deeppk, or set deeppk.enabled: true in config/config.yaml';
