/**
 * The properties of the curated compounds of a cluster (T604, board decision 68 D-C1 and D-C6 A). The ONE reader of `curated_compounds`, `predicted_benchmark`,
 * `curated_bioactivities`, `contradicts_curated`, `contradictions` and `activity_comparison` of a Bioactivity & Properties record.
 *
 * For a cluster whose structure of record is curated (T602) the Bioactivity & Properties step profiles EACH curated compound: its PREDICTED properties (PIKAChU mass,
 * ADMET-AI, Deep-PK) and MIBiG's curated bioactivities beside them, labelled `observed (curated)`. The local properties of the superseded prediction are in
 * `predicted_benchmark` alone and are never the cluster's properties.
 *
 * Nothing is inferred (T125): a record with none of the fields (a report written before T604, a cluster with no curated compound) gives no curated view
 * (`curatedProfileView` is `null`) and the tab draws the cluster's own predicted structure; every name, reference, value and reason is the producer's string unchanged, and the sentences here only connect them. A null `contradicts_curated` is "not
 * compared", never "agrees".
 *
 * The Bioactivity & Properties tab of a BGC (T770) draws ONE table of the local properties with a row for each compound of the structure of record (the curated compounds, or the
 * cluster's prediction) and the Deep-PK endpoints of the same compounds beside each other (`profileTableView`, `utils/deeppk.ts` `deepPkMatrix`).
 *
 * Pure (types only imported): `curatedProfile.test.mjs` runs it without a browser.
 */
import type { BioactivityProperties, CuratedCompoundProfile, DeepPKProfile } from '../types/bgc';
import { isSkippedReason, serviceReason } from './serviceReasons.ts';
import { deepPkMatrix, type DeepPkMatrix } from './deeppk.ts';
import { structureScope, type StructureScopeView } from './structureCompleteness.ts';

/** The label of every observation, as the producer writes it. */
export const OBSERVED_LABEL = 'observed (curated)';

/** The heading of the superseded prediction's local properties. */
export const PROFILE_BENCHMARK_HEADING = 'Benchmark of the structure engine';

export interface ObservationView {
  name: string;
  /** `observed`, `tested, not observed` or `not stated`, from MIBiG's flag. */
  state: string;
  references: string[];
}

export interface CompoundProfileView {
  key: string;
  name: string;
  origin: string;
  /** The predicted values the compound has, each as the tool gave it; the tools that gave none say why. */
  predicted: Array<{ label: string; value: string }>;
  /** A tool that gave no value for the compound: its name and the reason it recorded (`null` when none). */
  missing: Array<{ tool: string; why: string | null }>;
  deeppkEndpoints: number | null;
  observations: ObservationView[];
  /** How many curated observations the compound has (T627: the Bioactivity & Properties tab counts them and says where they are listed, never lists them twice). */
  observationCount: number;
  /** The producer's comparison, in words (`null` flag: not compared). */
  comparison: { contradicts: boolean | null; words: string };
}

export interface CuratedProfileView {
  compounds: CompoundProfileView[];
  /** The producer's sentence, the local values of the superseded prediction and what that structure is OF (T730: the Core scaffold chip, read by `structureScope` alone); `null` when the prediction is not superseded. */
  benchmark: { note: string; values: string[]; why: string | null; scope: StructureScopeView | null } | null;
}

function text(value: unknown): string | null {
  return typeof value === 'string' && value.trim() ? value : null;
}

function num(value: number | null | undefined, digits: number): string | null {
  return typeof value === 'number' && Number.isFinite(value) ? value.toFixed(digits) : null;
}

function reasonOf(meta: Record<string, unknown> | undefined, errorKey: string, withheldKey: string): string | null {
  const error = text(meta?.[errorKey]);
  if (error) return error;
  const withheld = meta?.withheld;
  if (withheld && typeof withheld === 'object') return text((withheld as Record<string, unknown>)[withheldKey]);
  return null;
}

function observationState(observed: boolean | null | undefined): string {
  if (observed === true) return 'observed';
  if (observed === false) return 'tested, not observed';
  return 'not stated';
}

function compoundView(compound: CuratedCompoundProfile): CompoundProfileView {
  const meta = compound.metadata as Record<string, unknown> | undefined;
  const predicted: Array<{ label: string; value: string }> = [];
  const add = (label: string, value: string | null) => {
    if (value !== null) predicted.push({ label, value });
  };
  add('Molecular weight', num(compound.molecular_weight, 2));
  add('logP', num(compound.logp, 2));
  add('TPSA', num(compound.tpsa, 1));
  add('QED', num(compound.qed, 2));
  const missing: Array<{ tool: string; why: string | null }> = [];
  if (num(compound.molecular_weight, 2) === null) missing.push({ tool: 'PIKAChU', why: reasonOf(meta, 'molecular_weight_error', 'molecular_weight') });
  if ([compound.logp, compound.tpsa, compound.qed].every((v) => num(v, 2) === null)) missing.push({ tool: 'ADMET-AI', why: reasonOf(meta, 'admet_ai_error', 'admet_ai') });
  if (!compound.deeppk) missing.push({ tool: 'Deep-PK', why: reasonOf(meta, 'deeppk_error', 'deeppk') });
  const observations = (compound.curated_bioactivities ?? []).map((o) => ({ name: o.name, state: observationState(o.observed), references: [...(o.references ?? [])] }));
  const contradicts = compound.contradicts_curated ?? null;
  const found = compound.contradictions ?? [];
  const cmp = compound.activity_comparison;
  const words =
    contradicts === true
      ? `A predicted activity contradicts a curated observation: ${found.map((c) => `${c.curated_name} (${c.curated_observed ? 'observed' : 'tested, not observed'}) against ${c.endpoint} predicted ${c.predicted}`).join('; ')}.`
      : contradicts === false
        ? `Compared ${cmp?.compared ?? 0} pair${cmp?.compared === 1 ? '' : 's'} of curated observation and predicted endpoint: none contradicts.`
        : `Not compared${text(cmp?.reason) ? `: ${cmp?.reason}` : ': the record gives no reason'}.`;
  return {
    key: compound.key,
    name: compound.name,
    origin: compound.structure_origin,
    predicted,
    missing,
    deeppkEndpoints: compound.deeppk ? compound.deeppk.endpoints.length : null,
    observations,
    observationCount: observations.length,
    comparison: { contradicts, words },
  };
}

/** The curated profile of a cluster, or `null` when the record carries none. */
export function curatedProfileView(bioactivity: BioactivityProperties | null | undefined): CuratedProfileView | null {
  const compounds = bioactivity?.curated_compounds;
  if (!bioactivity || !compounds || compounds.length === 0) return null;
  const benchmark = bioactivity.predicted_benchmark;
  const values: string[] = [];
  if (benchmark) {
    const add = (label: string, value: string | null) => {
      if (value !== null) values.push(`${label} ${value}`);
    };
    add('molecular weight', num(benchmark.molecular_weight, 2));
    add('logP', num(benchmark.logp, 2));
    add('QED', num(benchmark.qed, 2));
  }
  return {
    compounds: compounds.map(compoundView),
    benchmark: benchmark
      ? { note: benchmark.note, values, why: values.length ? null : (text(benchmark.withheld?.molecular_weight) ?? null), scope: structureScope(benchmark, 'properties') }
      : null,
  };
}

// ---------------------------------------------------------------------------------------------------------------------
// The Bioactivity & Properties page's table (T768, the review of 2026-11-08)
// ---------------------------------------------------------------------------------------------------------------------

/**
 * The physicochemical values of one curated compound, as the page's table lists them: one row for each compound of the structure of record. A cluster whose structure of record
 * is curated has no values of its own (`molecular_weight`, `logp`, ... are `null` on the record by design: the superseded prediction's are in `predicted_benchmark`), so a table
 * that read them showed "Not asked" under every column for a cluster whose three compounds were profiled. Each value is the producer's number (PIKAChU's mass, ADMET-AI's
 * logP, TPSA, QED and Lipinski count), `null` where the compound has none; `missing` names the tool that gave none and the reason it recorded, for a compound with no value at all.
 */
export interface CompoundPropertiesRow {
  key: string;
  name: string;
  molecularWeight: number | null;
  logp: number | null;
  tpsa: number | null;
  qed: number | null;
  lipinskiViolations: number | null;
  missing: Array<{ tool: string; why: string | null }>;
}

const finite = (value: number | null | undefined): number | null => (typeof value === 'number' && Number.isFinite(value) ? value : null);

/** The properties of each curated compound of a cluster, in the record's order; `[]` when the record carries none (a report written before the curated profiles, a cluster whose structure of record is not curated). */
export function curatedPropertyRows(bioactivity: BioactivityProperties | null | undefined): CompoundPropertiesRow[] {
  return (bioactivity?.curated_compounds ?? []).map((compound) => ({
    key: compound.key,
    name: compound.name,
    molecularWeight: finite(compound.molecular_weight),
    logp: finite(compound.logp),
    tpsa: finite(compound.tpsa),
    qed: finite(compound.qed),
    lipinskiViolations: finite(compound.lipinski_violations),
    missing: compoundView(compound).missing,
  }));
}

/** Does the compound have at least one of the five values the table lists? */
export const hasAnyProperty = (row: CompoundPropertiesRow): boolean =>
  [row.molecularWeight, row.logp, row.tpsa, row.qed, row.lipinskiViolations].some((value) => value !== null);

// The Bioactivity & Properties tab of a BGC (T770): one table of the local properties, one row per compound of the structure of record
// ---------------------------------------------------------------------------------------------------------------------

/** The name of the one row of a cluster whose structure of record is its prediction. */
export const PREDICTED_PROFILE_ROW = 'Predicted structure';

export type PropertyId = 'mw' | 'logp' | 'tpsa' | 'hbd' | 'hba' | 'rotb' | 'qed' | 'lipinski';

/** The columns of the properties table, in order, with the heading each prints (the unit where the property has one). */
export const PROPERTY_COLUMNS: ReadonlyArray<{ id: PropertyId; label: string }> = [
  { id: 'mw', label: 'MW (Da)' },
  { id: 'logp', label: 'LogP' },
  { id: 'tpsa', label: 'TPSA (Å²)' },
  { id: 'hbd', label: 'HBD' },
  { id: 'hba', label: 'HBA' },
  { id: 'rotb', label: 'RotB' },
  { id: 'qed', label: 'QED' },
  { id: 'lipinski', label: 'Lipinski violations' },
];

type Values = Record<PropertyId, string | null>;

export interface ProfileRowView {
  key: string;
  name: string;
  /** Where the structure comes from (`curated:mibig:BGC0002173`); `null` for the predicted structure. */
  origin: string | null;
  values: Values;
  /** How many curated bioactivities MIBiG records for the compound (listed on the Chemical Structure tab, counted here). */
  observationCount: number;
  /** A tool that FAILED for this compound (a skipped or withheld answer is no failure and is not said): its name and the recorded reason. */
  failures: Array<{ tool: string; why: string }>;
  /** The producer's comparison of a prediction with a curated observation, only where a rule compared something; `null` otherwise (not compared is nothing to say). */
  comparison: string | null;
  /** Deep-PK's answer for the compound, or `null`. */
  deeppk: DeepPKProfile | null;
  /** Why the compound has no Deep-PK answer: the recorded reason, only when the run asked for Deep-PK; `null` when it did not ask or the answer is here. */
  deeppkWhy: string | null;
}

export interface ProfileTableView {
  /** `predicted` is the cluster's own prediction, `curated` the curated compounds of its structure of record. */
  basis: 'curated' | 'predicted';
  rows: ProfileRowView[];
  /** The columns some row has a value for, in order: a column nobody fills is not drawn. */
  columns: Array<{ id: PropertyId; label: string }>;
  /** True when some compound has a curated bioactivity: the column is drawn only then. */
  hasObservations: boolean;
  /** What the predicted structure is OF (the Core scaffold chip); `null` for curated compounds and a record that records none. */
  scope: StructureScopeView | null;
  deeppk: DeepPkMatrix | null;
  /** The superseded prediction's local properties, apart; `null` when the prediction is not superseded. */
  benchmark: CuratedProfileView['benchmark'];
}

const fixed = (value: number | null | undefined, digits: number): string | null => num(value, digits);
const count = (value: number | null | undefined): string | null => (typeof value === 'number' && Number.isFinite(value) ? (Number.isInteger(value) ? String(value) : value.toFixed(1)) : null);

function valuesOf(r: { molecular_weight?: number | null; logp?: number | null; tpsa?: number | null; hbd?: number | null; hba?: number | null; rotatable_bonds?: number | null; qed?: number | null; lipinski_violations?: number | null }): Values {
  return {
    mw: fixed(r.molecular_weight, 2),
    logp: fixed(r.logp, 2),
    tpsa: fixed(r.tpsa, 1),
    hbd: count(r.hbd),
    hba: count(r.hba),
    rotb: count(r.rotatable_bonds),
    qed: fixed(r.qed, 2),
    lipinski: count(r.lipinski_violations),
  };
}

const failureOf = (record: { metadata?: unknown }, service: 'molecular_weight' | 'admet_ai' | 'deeppk', tool: string): { tool: string; why: string } | null => {
  const reason = serviceReason(record, service);
  return reason && !isSkippedReason(reason.message) ? { tool, why: reason.message } : null;
};

function deeppkAbsence(record: { metadata?: unknown }): string | null {
  const meta = record.metadata as Record<string, unknown> | undefined;
  if (meta?.deeppk_requested !== true) return null;
  const why = reasonOf(meta, 'deeppk_error', 'deeppk');
  if (why !== null && isSkippedReason(why)) return null;
  return why ?? NO_REASON_FOR_DEEPPK;
}

/** What a compound with no Deep-PK answer says when the run asked for Deep-PK and the record gives no reason. */
export const NO_REASON_FOR_DEEPPK = 'The record gives no reason.';

function curatedRow(compound: CuratedCompoundProfile): ProfileRowView {
  const view = compoundView(compound);
  const failures = [
    failureOf(compound, 'molecular_weight', 'PIKAChU'),
    failureOf(compound, 'admet_ai', 'ADMET-AI'),
  ].filter((f): f is { tool: string; why: string } => f !== null);
  const deeppk = compound.deeppk ?? null;
  return {
    key: compound.key,
    name: compound.name,
    origin: compound.structure_origin,
    values: valuesOf(compound),
    observationCount: view.observationCount,
    failures,
    comparison: view.comparison.contradicts === null ? null : view.comparison.words,
    deeppk,
    deeppkWhy: deeppk ? null : deeppkAbsence(compound),
  };
}

/**
 * The table of the compounds the cluster's properties are of, or `null` when the record holds nothing to put in one. A cluster whose structure of record is curated has a row for
 * each curated compound; any other has one row, its predicted structure, from the record's own fields. A comparison with a curated observation is said only where a rule
 * compared something, and the curated bioactivities only where MIBiG records some (the Chemical Structure tab lists them).
 */
export function profileTableView(bioactivity: BioactivityProperties | null | undefined): ProfileTableView | null {
  if (!bioactivity) return null;
  const curated = curatedProfileView(bioactivity);
  let rows: ProfileRowView[];
  let scope: StructureScopeView | null = null;
  if (curated) {
    rows = (bioactivity.curated_compounds ?? []).map(curatedRow);
  } else {
    const values = valuesOf(bioactivity);
    const deeppk = bioactivity.deeppk ?? null;
    if (Object.values(values).every((v) => v === null) && deeppk === null) return null;
    rows = [
      {
        key: PREDICTED_PROFILE_ROW,
        name: PREDICTED_PROFILE_ROW,
        origin: null,
        values,
        observationCount: 0,
        failures: [],
        comparison: null,
        deeppk,
        deeppkWhy: null,
      },
    ];
    scope = structureScope(bioactivity, 'properties');
  }
  const columns = PROPERTY_COLUMNS.filter((column) => rows.some((row) => row.values[column.id] !== null));
  return {
    basis: curated ? 'curated' : 'predicted',
    rows,
    columns,
    hasObservations: rows.some((row) => row.observationCount > 0),
    scope,
    deeppk: deepPkMatrix(rows.map((row) => ({ key: row.key, name: row.name, profile: row.deeppk }))),
    benchmark: curated?.benchmark ?? null,
  };
}
