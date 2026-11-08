import type { BioactivityProperties, DeepPKEndpointPrediction, DeepPKProfile } from '../types/bgc';
import { serviceReason } from './serviceReasons.ts';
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
  const error = serviceReason(bp, 'deeppk')?.message ?? null;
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

/** The sentence every Deep-PK surface repeats: what leaves the machine, where, and for how long. */
export const DEEPPK_PRIVACY_STATEMENT =
  'Deep-PK is an external service: the predicted structures (SMILES) are sent to the Deep-PK server at the University of Queensland (biosig.lab.uq.edu.au/deeppk), which deletes stored data 7 days after the results are ready. Nothing is sent unless you ask for it.';

/** How a run switches Deep-PK on, per execution path. */
export const DEEPPK_HOW_TO_ENABLE =
  'tick the Deep-PK box when starting a job, run funsuite bioactivity-properties --deeppk, or set deeppk.enabled: true in config/config.yaml';

// ---------------------------------------------------------------------------------------------------------------------
// The Deep-PK tables of a BGC's Bioactivity & Properties tab (T770): every endpoint, grouped, one column for each compound
// ---------------------------------------------------------------------------------------------------------------------

/** One endpoint of one compound as the tab prints it, in Deep-PK's own words. */
export interface DeepPkReading {
  /** The prediction as the service gave it: a word (`Toxic`, `Safe`, `Inhibitor`) or a number. */
  value: string;
  /** The probability the service gives (a classification endpoint); `null` for a regression endpoint and where it gives none. */
  probability: string | null;
  /** What the service says beside the prediction (`High Confidence`, `Proper Value: > 2 x 10-6cm/s`): its interpretation without the prediction it repeats; `null` when it gave none. */
  note: string | null;
}

/** One endpoint of the service as the tab prints it: the prediction, its probability and the confidence words the interpretation adds. */
export function deepPkReading(endpoint: DeepPKEndpointPrediction): DeepPkReading {
  const value = String(endpoint.prediction);
  const interpretation = deepPkInterpretation(endpoint.interpretation);
  let note: string | null = interpretation;
  if (interpretation !== null && interpretation.toLowerCase().startsWith(value.toLowerCase())) {
    // "Safe (High Confidence)" says the prediction again: keep what it adds, without the brackets
    const rest = interpretation.slice(value.length).trim().replace(/^\((.*)\)$/, '$1').trim();
    note = rest === '' ? null : rest;
  }
  // a note with no letter or digit in it (the service writes "-" for some endpoints) says nothing
  if (note !== null && !/[A-Za-z0-9]/.test(note)) note = null;
  return { value, probability: typeof endpoint.probability === 'number' ? String(endpoint.probability) : null, note };
}

export interface DeepPkMatrixRow {
  name: string;
  /** `classification` or `regression`, as the service says. */
  task: string;
  /** One reading for each column of the matrix; `null` where that compound's answer holds no such endpoint. */
  cells: Array<DeepPkReading | null>;
}

export interface DeepPkMatrixSection {
  category: string;
  rows: DeepPkMatrixRow[];
}

export interface DeepPkMatrix {
  /** The compounds that have an answer, in the order given. */
  columns: Array<{ key: string; name: string }>;
  sections: DeepPkMatrixSection[];
  /** How many endpoints the matrix lists (a row each). */
  endpoints: number;
  /** The distinct dates the answers were retrieved on, and the distinct methods that wrote them (`upstream:deep-pk@<date>`). */
  retrieved: string[];
  methods: string[];
}

/**
 * Every endpoint of the answers Deep-PK gave for the compounds of a BGC, in its own categories (Absorption, Distribution, Metabolism, Excretion, Toxicity, General Properties),
 * one row for each endpoint and one column for each compound that has an answer, so the compounds are read side by side. An endpoint is matched by its category and name; a
 * compound whose answer lacks one has `null` there, never a value. `null` when no compound has an answer.
 */
export function deepPkMatrix(compounds: ReadonlyArray<{ key: string; name: string; profile: DeepPKProfile | null | undefined }>): DeepPkMatrix | null {
  const answered = compounds.filter((c): c is { key: string; name: string; profile: DeepPKProfile } => !!c.profile && c.profile.endpoints.length > 0);
  if (answered.length === 0) return null;
  const rowOrder = new Map<string, Array<{ id: string; name: string; task: string }>>();
  const readings = answered.map(() => new Map<string, DeepPkReading>());
  answered.forEach((compound, column) => {
    const seen = new Map<string, number>();
    for (const endpoint of compound.profile.endpoints) {
      const base = `${endpoint.category}\u0000${endpoint.name}`;
      const nth = (seen.get(base) ?? 0) + 1;
      seen.set(base, nth);
      const id = `${base}\u0000${nth}`;
      const list = rowOrder.get(endpoint.category) ?? [];
      if (!list.some((row) => row.id === id)) list.push({ id, name: endpoint.name, task: endpoint.task });
      rowOrder.set(endpoint.category, list);
      readings[column].set(id, deepPkReading(endpoint));
    }
  });
  const known: string[] = DEEPPK_CATEGORY_ORDER.filter((category) => rowOrder.has(category));
  const categories = [...known, ...[...rowOrder.keys()].filter((category) => !known.includes(category))];
  const sections = categories.map((category) => ({
    category,
    rows: (rowOrder.get(category) ?? []).map((row) => ({ name: row.name, task: row.task, cells: readings.map((byId) => byId.get(row.id) ?? null) })),
  }));
  const distinct = (values: string[]): string[] => [...new Set(values)];
  return {
    columns: answered.map((c) => ({ key: c.key, name: c.name })),
    sections,
    endpoints: sections.reduce((n, section) => n + section.rows.length, 0),
    retrieved: distinct(answered.map((c) => c.profile.retrieved_at.slice(0, 10))),
    methods: distinct(answered.map((c) => c.profile.method)),
  };
}
