/**
 * The names of the families a gene or BGC summary cites: the ONE reader of `metadata.reconciliation.family_names` (T791, `docs/bgc_annotate.md` §6.3, data dictionary §8.O).
 *
 * A gene summary names a family by its id only (a regulator's InterPro accession, a transporter's TCDB number, a P450's PANTHER subfamily, a peptidase's MEROPS family, a CAZy family) and so does a BGC summary
 * (`tf_families`, `tc_families`). BGC Annotate's run writes, after reconciliation, one entry for every id the summaries cite, with the name a row of the run or the package's list of regulator families records
 * (`FamilyNamesRecord`). This file looks an id up in it and nothing else (T125): an id the record has no entry for is shown by its id alone, an entry with no name is shown by its id alone too (nothing is made up
 * and nothing is read from the network), and a family the package's list marks as deleted says so ("deleted from InterPro"), because InterPro has deleted the accession since the list was made.
 * A subfamily has no name of its own: its `parent` is the entry of its family (a PANTHER or TCDB subfamily), or of its class (a CAZy family).
 *
 * The index is built once for a dataset's metadata object (a `WeakMap`), so a dashboard of 81 clusters looks up as many ids as it likes at the cost of a `Map` read.
 * Pure: no rendering and no fetch; `familyNames.test.mjs` runs it without a browser.
 */
import type { FamilyNameEntry, FamilyNameKind } from '../types/bgc';

/** The kinds the record names, in the order it lists them. */
export const FAMILY_NAME_KINDS: readonly FamilyNameKind[] = ['tf_family', 'tc_family', 'panther_family', 'merops_family', 'cazy_family', 'cazy_class'];

/** The note of a regulator's family the package's list marks `deleted` (InterPro has deleted the accession since the list was checked against the release the entry states). */
export const DELETED_FROM_INTERPRO = 'deleted from InterPro';

/** What a view needs of one family id. `recorded` is false for an id the record has no entry for: it is then shown by its id alone. */
export interface FamilyNameView {
  id: string;
  /** `null` for an id the record has no entry for (the kind is then not known). */
  kind: FamilyNameKind | null;
  /** The recorded name, `null` where no row or list records one. */
  name: string | null;
  /** "deleted from InterPro" where the entry's status says so, else `null`. */
  note: string | null;
  /** The entry of the family or class this id is a part of (a subfamily, a CAZy family), `null` for an id that is not a part of one or whose parent is not in the record. */
  parent: FamilyNameView | null;
  /** A MEROPS family's catalytic type and clan, as its row records them. */
  catalyticType: string | null;
  clan: string | null;
  /** The method of the row (or the package table) the entry's facts were read from, and the release the source states. */
  source: string | null;
  release: string | null;
  recorded: boolean;
}

const isObject = (value: unknown): value is Record<string, unknown> => typeof value === 'object' && value !== null && !Array.isArray(value);
const text = (value: unknown): string | null => (typeof value === 'string' && value.trim() !== '' ? value : null);

function entryOf(raw: unknown): FamilyNameEntry | null {
  if (!isObject(raw)) return null;
  const id = text(raw.id);
  const kind = FAMILY_NAME_KINDS.find((candidate) => candidate === raw.kind);
  if (id === null || kind === undefined) return null;
  return {
    id,
    kind,
    name: text(raw.name),
    source: text(raw.source),
    release: text(raw.release),
    parent: text(raw.parent),
    status: text(raw.status),
    catalytic_type: text(raw.catalytic_type),
    clan: text(raw.clan),
  };
}

interface FamilyNameIndex {
  /** The record's entries by kind and id, and the first kind that names an id (an id is in one kind in practice; PANTHER ids are the one namespace two kinds share). */
  byKind: Map<string, FamilyNameEntry>;
  byId: Map<string, FamilyNameEntry>;
  size: number;
}

const EMPTY_INDEX: FamilyNameIndex = { byKind: new Map(), byId: new Map(), size: 0 };
const indexes = new WeakMap<Record<string, unknown>, FamilyNameIndex>();

function indexOf(metadata: unknown): FamilyNameIndex {
  if (!isObject(metadata)) return EMPTY_INDEX;
  const cached = indexes.get(metadata);
  if (cached !== undefined) return cached;
  const reconciliation = metadata.reconciliation;
  const record = isObject(reconciliation) ? reconciliation.family_names : undefined;
  const families = isObject(record) && Array.isArray(record.families) ? record.families : [];
  const built: FamilyNameIndex = { byKind: new Map(), byId: new Map(), size: 0 };
  for (const raw of families) {
    const entry = entryOf(raw);
    if (entry === null) continue;
    built.byKind.set(`${entry.kind}\u0000${entry.id}`, entry);
    if (!built.byId.has(entry.id)) built.byId.set(entry.id, entry);
    built.size += 1;
  }
  indexes.set(metadata, built);
  return built;
}

function viewOf(index: FamilyNameIndex, id: string, entry: FamilyNameEntry | undefined, depth: number): FamilyNameView {
  if (entry === undefined) {
    return { id, kind: null, name: null, note: null, parent: null, catalyticType: null, clan: null, source: null, release: null, recorded: false };
  }
  // the parent is looked up in the kind of its own entry's family: a subfamily's parent is of the same kind (a CAZy family's is its class)
  const parentKind: FamilyNameKind = entry.kind === 'cazy_family' ? 'cazy_class' : entry.kind;
  const parentEntry = entry.parent !== null && depth < 3 ? index.byKind.get(`${parentKind}\u0000${entry.parent}`) : undefined;
  return {
    id: entry.id,
    kind: entry.kind,
    name: entry.name,
    note: entry.status === 'deleted' ? DELETED_FROM_INTERPRO : null,
    parent: parentEntry === undefined ? null : viewOf(index, parentEntry.id, parentEntry, depth + 1),
    catalyticType: entry.catalytic_type,
    clan: entry.clan,
    source: entry.source,
    release: entry.release,
    recorded: true,
  };
}

/**
 * The name of a family id, from the dataset's metadata (`report.metadata`). `kind` says which namespace the id is in where the caller knows (a gene's class decides it; a PANTHER id is the one id two kinds can
 * share); without it the first kind that names the id answers. An id the record has no entry for, a dataset with no record and a report written before the card all give the id alone (`recorded: false`).
 */
export function familyName(metadata: unknown, id: string, kind?: FamilyNameKind): FamilyNameView {
  const index = indexOf(metadata);
  const entry = kind === undefined ? index.byId.get(id) : index.byKind.get(`${kind}\u0000${id}`);
  return viewOf(index, id, entry, 0);
}

/** Whether the dataset carries the record at all (a report written before T791, or a dataset opened from an older file, does not). */
export function hasFamilyNames(metadata: unknown): boolean {
  return indexOf(metadata).size > 0;
}

/** The six CAZy classes the record always names, in the order it lists them (GH, GT, PL, CE, AA, CBM), each with its name; empty for a dataset with no record. */
export function cazyClasses(metadata: unknown): FamilyNameView[] {
  const index = indexOf(metadata);
  return [...index.byKind.values()].filter((entry) => entry.kind === 'cazy_class').map((entry) => viewOf(index, entry.id, entry, 0));
}
