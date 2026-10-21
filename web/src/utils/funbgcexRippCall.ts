import type { TierAStructurePrediction } from '../types/bgc';

/**
 * FunBGCeX's own RiPP precursor call, as the RiPP card shows it (T372, decision 42; Chemical Structure guide 4.7 and 4.8).
 *
 * When antiSMASH has no region for a RiPP cluster, the FunSuite precursor hunter has nothing to read and does not run (T355's
 * `ripp-hunter` warning). The record then carries what FunBGCeX 1.0.1 itself wrote in its `<genome>_analysis.csv`
 * (`funbgcex_ripp_calls`): the protein it called `RiPP PP`, its length, the repeat and the count FunBGCeX found, and the
 * proteins of the same cluster its own UstY test passes, each with its `Pfam` names and closest FunBGCs protein. This module
 * turns those values into the lines the card prints. It is the ONE reader of the fields (the T231 scan of
 * `frontendGuidelines.test.mjs`: no component reads `funbgcex_ripp_calls`, `usty_homologues`, `repeated_sequence`,
 * `repeat_count` or `funbgcex_bgc`):
 *
 * - every value is FunBGCeX's, printed as recorded (T125): the locus tags, the repeat (with the KexB site FunBGCeX split at), the
 *   count, the Pfam names, the homologue's name and id, the method label. Nothing is computed: no core peptide, no family, no
 *   cleavage position, no search over a sequence. The identity keeps FunBGCeX's one decimal (`30.0`, which JSON carries as 30);
 * - a value the record holds as null is printed as `Not recorded: <the record's reason>` (`not_recorded[<field>]`), never as a
 *   default;
 * - the field absent or null (every record but a RiPP one whose hunter had no region, and an older report) is
 *   `{ state: 'not_recorded' }` and the card shows nothing new; `[]` is `{ state: 'none' }` with its own sentence; an entry that
 *   is not what the Chemical Structure step writes (no locus tag, not an object) is dropped.
 *
 * Pure: types only are imported, so `funbgcexRippCall.test.mjs` runs it without a browser.
 */

/** The block's title. */
export const FUNBGCEX_RIPP_TITLE = "FunBGCeX's own RiPP precursor call";
/** What the call is and what it is not (FunBGCeX 1.0.1's `BGfinder.RiPPppFinder` and `DefineBoundary`). */
export const FUNBGCEX_RIPP_MEANING =
  'FunBGCeX calls a protein a RiPP precursor when its model predicts a signal peptide and the protein repeats a sequence between ' +
  'KexB sites (KR, KK, RK, RR), and keeps the call only beside a UstY homologue. These are its values, read from its own output: ' +
  'FunBGCeX names no core peptide, family or cleavage position, and FunSuite computes none from them.';
/** The record holds the field and FunBGCeX called no precursor in the BGC's clusters. */
export const FUNBGCEX_RIPP_NONE = 'FunBGCeX called no RiPP precursor in the clusters of this BGC.';
/** A cluster whose span holds no protein FunBGCeX's UstY test passes. */
export const FUNBGCEX_USTY_NONE = 'FunBGCeX names no UstY homologue in this cluster.';
/** The prefix of a value the record holds as null. */
export const FUNBGCEX_NOT_RECORDED = 'Not recorded';

export const FUNBGCEX_LABELS = {
  precursor: 'RiPP precursor (FunBGCeX RiPP PP)',
  length: 'Length',
  repeat: 'Repeat, as FunBGCeX writes it (ending with the KexB site it split at)',
  count: 'Repeats counted',
  usty: 'UstY homologue',
  profiles: 'FunBGCeX Pfam',
  homologue: 'Closest FunBGCs protein',
  homologueId: 'FunBGCs id',
  identity: 'Identity',
} as const;

/** One line of the card: a label and its value, or why there is none. `sequence` marks an amino-acid string (monospace, breaks anywhere). */
export interface FunbgcexField {
  label: string;
  value: string;
  recorded: boolean;
  sequence: boolean;
}

/** A protein of the call with its lines (`locusTag` is the first line's value). */
export interface FunbgcexProteinView {
  locusTag: string;
  fields: FunbgcexField[];
}

/** One FunBGCeX cluster's call. */
export interface FunbgcexCallView {
  /** `FunBGCeX cluster BGC2, read from NC_007199.1_analysis.csv: upstream:funbgcex@1.0.1`. */
  provenance: string;
  precursors: FunbgcexProteinView[];
  usty: FunbgcexProteinView[];
  /** What the card says where the cluster lists no UstY homologue (the record's reason, or `FUNBGCEX_USTY_NONE`); null when it lists some. */
  ustyNote: string | null;
}

export type FunbgcexRippView =
  | { state: 'not_recorded' }
  | { state: 'none'; text: string }
  | { state: 'calls'; calls: FunbgcexCallView[] };

const asObject = (value: unknown): Record<string, unknown> | null =>
  typeof value === 'object' && value !== null && !Array.isArray(value) ? (value as Record<string, unknown>) : null;

const nonEmptyString = (value: unknown): string | null =>
  typeof value === 'string' && value.trim() !== '' ? value.trim() : null;

const finiteNumber = (value: unknown): number | null => (typeof value === 'number' && Number.isFinite(value) ? value : null);

/** `Not recorded: <why>`, the record's reason for a null value (`Not recorded` alone when it gives none). */
function notRecorded(reasons: Record<string, unknown> | null, key: string): string {
  const why = nonEmptyString(reasons?.[key]);
  return why ? `${FUNBGCEX_NOT_RECORDED}: ${why}` : FUNBGCEX_NOT_RECORDED;
}

function field(label: string, value: string | null, reasons: Record<string, unknown> | null, key: string, sequence = false): FunbgcexField {
  return value === null
    ? { label, value: notRecorded(reasons, key), recorded: false, sequence: false }
    : { label, value, recorded: true, sequence };
}

/** FunBGCeX rounds the identity to one decimal (`round(..., 1)`), which JSON drops when it is 0 (`30.0` is 30): a value with at most
 * one decimal is printed with one, any other as JSON gives it. */
export function identityText(identity: number): string {
  return Math.abs(identity * 10 - Math.round(identity * 10)) < 1e-9 ? `${identity.toFixed(1)} %` : `${identity} %`;
}

/** The homologue's lines: its name, id and identity, or one line saying why there is none. */
function homologueFields(value: unknown, reasons: Record<string, unknown> | null): FunbgcexField[] {
  const homologue = asObject(value);
  const name = nonEmptyString(homologue?.name);
  if (homologue === null || name === null) return [field(FUNBGCEX_LABELS.homologue, null, reasons, 'homologue')];
  const identity = finiteNumber(homologue.identity);
  return [
    field(FUNBGCEX_LABELS.homologue, name, reasons, 'homologue'),
    field(FUNBGCEX_LABELS.homologueId, nonEmptyString(homologue.accession), reasons, 'homologue.accession'),
    field(FUNBGCEX_LABELS.identity, identity !== null ? identityText(identity) : null, reasons, 'homologue.identity'),
  ];
}

function precursorView(value: unknown): FunbgcexProteinView | null {
  const entry = asObject(value);
  const locusTag = nonEmptyString(entry?.locus_tag);
  if (entry === null || locusTag === null) return null;
  const reasons = asObject(entry.not_recorded);
  const length = finiteNumber(entry.length);
  const count = finiteNumber(entry.repeat_count);
  return {
    locusTag,
    fields: [
      field(FUNBGCEX_LABELS.precursor, locusTag, reasons, 'locus_tag'),
      field(FUNBGCEX_LABELS.length, length !== null ? `${length} aa` : null, reasons, 'length'),
      field(FUNBGCEX_LABELS.repeat, nonEmptyString(entry.repeated_sequence), reasons, 'repeated_sequence', true),
      field(FUNBGCEX_LABELS.count, count !== null ? String(count) : null, reasons, 'repeat_count'),
    ],
  };
}

function ustyView(value: unknown): FunbgcexProteinView | null {
  const entry = asObject(value);
  const locusTag = nonEmptyString(entry?.locus_tag);
  if (entry === null || locusTag === null) return null;
  const reasons = asObject(entry.not_recorded);
  const profiles = Array.isArray(entry.funbgcex_pfam) ? entry.funbgcex_pfam.map(nonEmptyString).filter((name): name is string => name !== null) : [];
  return {
    locusTag,
    fields: [
      field(FUNBGCEX_LABELS.usty, locusTag, reasons, 'locus_tag'),
      field(FUNBGCEX_LABELS.profiles, profiles.length > 0 ? profiles.join(', ') : null, reasons, 'funbgcex_pfam'),
      ...homologueFields(entry.homologue, reasons),
    ],
  };
}

function callView(value: unknown): FunbgcexCallView | null {
  const call = asObject(value);
  if (call === null) return null;
  const cluster = nonEmptyString(call.funbgcex_bgc);
  const source = nonEmptyString(call.source_file);
  const method = nonEmptyString(call.method);
  const precursors = (Array.isArray(call.precursors) ? call.precursors : []).map(precursorView).filter((v): v is FunbgcexProteinView => v !== null);
  const usty = (Array.isArray(call.usty_homologues) ? call.usty_homologues : []).map(ustyView).filter((v): v is FunbgcexProteinView => v !== null);
  if (cluster === null || precursors.length === 0) return null;
  const reasons = asObject(call.not_recorded);
  const where = source ? `, read from ${source}` : '';
  return {
    provenance: `FunBGCeX cluster ${cluster}${where}: ${method ?? 'no method recorded'}`,
    precursors,
    usty,
    ustyNote: usty.length > 0 ? null : nonEmptyString(reasons?.usty_homologues) ? notRecorded(reasons, 'usty_homologues') : FUNBGCEX_USTY_NONE,
  };
}

/** What the RiPP card shows of FunBGCeX's own precursor call (see the module comment). */
export function funbgcexRippCalls(prediction?: TierAStructurePrediction | null): FunbgcexRippView {
  const recorded: unknown = prediction?.funbgcex_ripp_calls;
  if (!Array.isArray(recorded)) return { state: 'not_recorded' };
  if (recorded.length === 0) return { state: 'none', text: FUNBGCEX_RIPP_NONE };
  const calls = recorded.map(callView).filter((v): v is FunbgcexCallView => v !== null);
  return calls.length > 0 ? { state: 'calls', calls } : { state: 'not_recorded' };
}
