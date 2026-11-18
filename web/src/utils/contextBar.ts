/**
 * What the context bar says and does (T796, `docs/redesign/proposal.md` §6.2, §6.7, §6.8 and §6.9): the sample picker, the scope, the cluster picker, Prev and Next, and the
 * link back to the results from a page that names no sample.
 *
 * Everything that can be decided without a browser is decided here, as pure functions, and `contextBar.test.mjs` runs them over real records:
 *
 * - the LISTS the two pickers open: the samples of the server's own results and of each opened results folder (`sampleGroups`), the clusters a detector called
 *   (`clusterEntries`: the whole-sequence BGC of a Starship is a unit of analysis and never a detection, so it is never offered), and the FILTER each applies as its field is typed in
 *   (`filterSamples`, `filterClusters`: every word the person typed must be found, in any order, whatever its case);
 * - PREV and NEXT: the neighbours of a sample inside the opened folder it belongs to, in the folder's order (`sampleNeighbours`; the server's own results and a folder of one have none), and
 *   the neighbours of a cluster among the detected ones (`clusterNeighbours`; a sample with one cluster has none);
 * - the VIEW a choice of cluster carries (`viewForClusterChoice`): from a cluster, the view the person is on; from the whole sample, BGC Mining's. A Starship's cluster has no
 *   `Starship Machinery` view (`proposal.md` default 7), so a choice never carries it;
 * - the WORDS: the id of a sample or a cluster split so that a long one is cut in the middle with its end kept (`splitId`), the captions, the accessible names, the filter's placeholder
 *   and status line, and the link back (`backLink`) that every page with no sample of its own shows when results were open in this browser tab (`proposal.md` §6.9);
 * - the KEYS of a picker (`pickerKeyAction`, `pickerButtonKeyAction`): Down and Up move through the list, Home and End jump, Enter follows, Escape closes and returns the focus to the
 *   button, a printable key goes to the field. Hand-written, as the project has no component library, and the one new piece of keyboard code the design adds.
 *
 * It reads each recorded fact through the helper that already owns it (`utils/sampleKind.ts`, `utils/wholeSequence.ts`, `utils/resultsFolders.ts`, `utils/viewRoute.ts`,
 * `utils/sampleViews.ts`) and adds none.
 *
 * Pure: types and the readers it joins are imported with their `.ts` names.
 */
import type { AvailableSample } from '../context/BgcDataContext';
import type { ConsolidatedBGC } from '../types/bgc';
import { groupRuns, sampleNameOfKey } from './resultsFolders.ts';
import type { ResultsFolder } from './resultsFolders.ts';
import type { SampleKind } from './sampleKind.ts';
import { scopeWords, viewName } from './sampleViews.ts';
import { isClusterViewOffered } from './viewMenu.ts';
import { wholeSequenceView } from './wholeSequence.ts';
import { DEFAULT_CLUSTER_VIEW, DEFAULT_WHOLE_SAMPLE_VIEW, buildViewRoute, isClusterView, wholeSampleRoute } from './viewRoute.ts';
import type { ClusterView, ViewRoute } from './viewRoute.ts';

// ---------------------------------------------------------------------------------------------------------------------
// Words
// ---------------------------------------------------------------------------------------------------------------------

/** The label of the group of the server's own results in the sample picker. */
export const OWN_GROUP_LABEL = 'Results folder of this server';

/** The characters at the end of an id that are never cut: the end tells two ids apart (`BGC_003_NODE_22_length_1153684_cov_23.111_pilon` and `..._cov_23.112_pilon`). */
export const ID_TAIL = 9;

/** An id of at most this many characters is not split: it is short enough to be shown whole. */
export const ID_SPLIT_FROM = ID_TAIL + 6;

/**
 * An id on one line, as the bar draws it: the part that may be cut (`head`, which the browser ends with an ellipsis when the bar is short) and the part that never is (`tail`, the last
 * `ID_TAIL` characters). A short id is all `head`.
 */
export function splitId(id: string): { head: string; tail: string } {
  if (id.length <= ID_SPLIT_FROM) return { head: id, tail: '' };
  return { head: id.slice(0, id.length - ID_TAIL), tail: id.slice(id.length - ID_TAIL) };
}

/** `1 sample`, `369 samples`: the count with its noun in the right number. */
export const countWords = (count: number, noun: string): string => `${count} ${noun}${count === 1 ? '' : 's'}`;

/** The text of a picker's filter line for `shown` of `total`: `49 of 49 clusters`. */
export const statusWords = (shown: number, total: number, noun: string): string => `${shown} of ${total} ${noun}${total === 1 ? '' : 's'}`;

/** The placeholder of a picker's filter field: `Filter 369 samples by id, organism or strain`. */
export const filterPlaceholder = (total: number, noun: string, fields: string): string => `Filter ${countWords(total, noun)} by ${fields}`;

// ---------------------------------------------------------------------------------------------------------------------
// The samples
// ---------------------------------------------------------------------------------------------------------------------

/** A sample of the picker: the key the address names it by, the name a person knows it by, and what the dataset says it is. */
export interface SampleEntry {
  /** The key of the sample (`#/s/<key>/...`): its name, or `<folder id>/<name>` for a sample of an opened results folder. */
  key: string;
  name: string;
  organism: string;
  strain: string;
  /** The id of the opened folder the sample belongs to, or `null` for the server's own results. */
  folder: string | null;
}

/** The samples of one place: the server's own results (`id` `null`) or one opened results folder, with its path as its label. */
export interface SampleGroup {
  id: string | null;
  label: string;
  samples: SampleEntry[];
}

const entryOf = (sample: AvailableSample): SampleEntry => ({
  key: sample.id,
  name: sample.name,
  organism: sample.organism.trim(),
  strain: sample.strain.trim(),
  folder: sample.folder ?? null,
});

/**
 * The samples the picker lists, grouped by where they are: the server's own results first, then each opened folder in the order the server lists them. A sample whose dataset the server
 * says it cannot read is left out (it would not open; the Home page lists it with the reason), and a group with no sample is not listed.
 */
export function sampleGroups(available: readonly AvailableSample[], folders: readonly ResultsFolder[] | null | undefined): SampleGroup[] {
  const readable = available.filter((sample) => sample.unreadable !== true);
  const { own, groups } = groupRuns(readable, folders === null || folders === undefined ? null : [...folders]);
  const out: SampleGroup[] = [];
  if (own.length > 0) out.push({ id: null, label: OWN_GROUP_LABEL, samples: own.map(entryOf) });
  for (const group of groups) {
    if (group.samples.length > 0) out.push({ id: group.folder.id, label: group.folder.path, samples: group.samples.map(entryOf) });
  }
  return out;
}

/** The number of samples in `groups`. */
export const sampleCount = (groups: readonly SampleGroup[]): number => groups.reduce((sum, group) => sum + group.samples.length, 0);

/** The words a person typed, lower-cased, without the empty ones. */
export const queryWords = (query: string): string[] => query.toLowerCase().split(/\s+/).filter((word) => word !== '');

/** True when every word of `words` is somewhere in `fields` (any field, any order, whatever the case). No word matches everything. */
const matchesAll = (words: readonly string[], fields: readonly string[]): boolean => {
  if (words.length === 0) return true;
  const haystack = fields.join('\n').toLowerCase();
  return words.every((word) => haystack.includes(word));
};

/** The samples of `groups` that match `query` (by id, organism or strain); a group with none left is dropped. An empty query keeps everything. */
export function filterSamples(groups: readonly SampleGroup[], query: string): SampleGroup[] {
  const words = queryWords(query);
  if (words.length === 0) return [...groups];
  return groups
    .map((group) => ({ ...group, samples: group.samples.filter((sample) => matchesAll(words, [sample.name, sample.organism, sample.strain])) }))
    .filter((group) => group.samples.length > 0);
}

/** The caption of a sample: its organism and strain as recorded, or `null` when the record has none (nothing is made up). A bare "." is the recorded placeholder of no organism. */
export function organismWords(sample: Pick<SampleEntry, 'organism' | 'strain'>): { organism: string; strain: string } | null {
  const organism = sample.organism === '.' ? '' : sample.organism;
  if (organism === '' && sample.strain === '') return null;
  return { organism, strain: sample.strain };
}

/** `Rickiella edulis Unclassified. NMJ514`: organism and strain on one line, for an accessible name. */
export const organismLine = (sample: Pick<SampleEntry, 'organism' | 'strain'>): string => {
  const words = organismWords(sample);
  return words === null ? '' : [words.organism, words.strain].filter((part) => part !== '').join(' ');
};

/** The accessible name of the sample picker's button. */
export const sampleButtonName = (sample: Pick<SampleEntry, 'name' | 'organism' | 'strain'>): string => {
  const line = organismLine(sample);
  return `Sample: ${sample.name}${line === '' ? '' : `, ${line}`}`;
};

/** A neighbour of a sample, as the link needs it. */
export interface SampleNeighbours {
  previous: SampleEntry | null;
  next: SampleEntry | null;
}

/**
 * The neighbours of `key` among the samples of the opened results folder it belongs to, in the folder's order (`proposal.md` default 8). `null` when there is nothing to step through: the
 * sample is one of the server's own results, or the only one of its folder (a batch of Starships is read one after another; a lone genome is not).
 */
export function sampleNeighbours(groups: readonly SampleGroup[], key: string): SampleNeighbours | null {
  const group = groups.find((candidate) => candidate.id !== null && candidate.samples.some((sample) => sample.key === key));
  if (group === undefined || group.samples.length < 2) return null;
  const index = group.samples.findIndex((sample) => sample.key === key);
  return { previous: index > 0 ? group.samples[index - 1] : null, next: index < group.samples.length - 1 ? group.samples[index + 1] : null };
}

/** The accessible name of a Prev or Next link of the samples (or of the disabled stand-in). */
export const sampleStepName = (direction: 'previous' | 'next', target: SampleEntry | null): string =>
  target === null ? `No ${direction} sample in this folder` : `${direction === 'previous' ? 'Previous' : 'Next'} sample: ${target.name}`;

// ---------------------------------------------------------------------------------------------------------------------
// The clusters
// ---------------------------------------------------------------------------------------------------------------------

/** A cluster of the picker. */
export interface ClusterEntry {
  id: string;
  /** Its place among the detected clusters, from 1. */
  position: number;
  className: string;
  scaffold: string;
  /** `71.6 kb`: the span of the consensus, from the recorded start and end. */
  length: string;
  /** `22 genes`. */
  genes: string;
}

/** `71.6 kb` for a span of 71,600 bp (1-based inclusive coordinates). */
export const spanWords = (start: number, end: number): string => `${((end - start + 1) / 1000).toFixed(1)} kb`;

/**
 * The clusters a detector called, in the dataset's order. The whole-sequence BGC of a Starship (`utils/wholeSequence.ts`: no detector called a cluster, so the unit of analysis is the
 * whole sequence) is not one and is never offered (`proposal.md` §6.1, default 6).
 */
export function clusterEntries(bgcs: readonly ConsolidatedBGC[]): ClusterEntry[] {
  const detected = bgcs.filter((bgc) => wholeSequenceView(bgc) === null);
  return detected.map((bgc, index) => ({
    id: bgc.consolidated_id,
    position: index + 1,
    className: bgc.consensus_class,
    scaffold: bgc.scaffold,
    length: spanWords(bgc.max_start, bgc.max_end),
    genes: countWords(bgc.genes.length, 'gene'),
  }));
}

/** The clusters of `entries` that match `query` (by id, class or scaffold). An empty query keeps everything. */
export function filterClusters(entries: readonly ClusterEntry[], query: string): ClusterEntry[] {
  const words = queryWords(query);
  return words.length === 0 ? [...entries] : entries.filter((entry) => matchesAll(words, [entry.id, entry.className, entry.scaffold]));
}

/** Where a cluster is among the detected ones, and its neighbours. */
export interface ClusterNeighbours {
  position: number;
  count: number;
  previous: ClusterEntry | null;
  next: ClusterEntry | null;
}

/** The position of `id` among `entries` and its neighbours; `null` when `id` is not one of them (no cluster chosen, or the whole-sequence BGC of a Starship). */
export function clusterNeighbours(entries: readonly ClusterEntry[], id: string | null): ClusterNeighbours | null {
  if (id === null) return null;
  const index = entries.findIndex((entry) => entry.id === id);
  if (index < 0) return null;
  return { position: index + 1, count: entries.length, previous: index > 0 ? entries[index - 1] : null, next: index < entries.length - 1 ? entries[index + 1] : null };
}

/** The accessible name of the cluster picker's button. */
export const clusterButtonName = (current: ClusterEntry | null, count: number): string =>
  current === null ? `Cluster: none chosen, ${countWords(count, 'cluster')} in this sample` : `Cluster: ${current.id}, ${current.position} of ${count}, ${current.className}`;

/** The accessible name of a Prev or Next link of the clusters (or of the disabled stand-in). */
export const clusterStepName = (direction: 'previous' | 'next', target: ClusterEntry | null): string =>
  target === null ? `No ${direction} cluster` : `${direction === 'previous' ? 'Previous' : 'Next'} cluster: ${target.id}`;

/**
 * The view of a cluster a choice of cluster opens (`proposal.md` §6.2): from a cluster, the view the person is on, so the same part of two clusters can be compared; from the whole sample, BGC Mining's.
 * A Starship's cluster has no `Starship Machinery` view (the machinery belongs to the element, default 7), so a choice made there never carries it.
 */
export function viewForClusterChoice(place: { cluster: string | null; view: string | null }, kind: SampleKind): ClusterView {
  if (place.cluster === null || !isClusterView(place.view)) return DEFAULT_CLUSTER_VIEW;
  return isClusterViewOffered(place.view, kind) ? place.view : DEFAULT_CLUSTER_VIEW;
}

// ---------------------------------------------------------------------------------------------------------------------
// The trail: sample, scope, cluster
// ---------------------------------------------------------------------------------------------------------------------

/** What the app holds of the sample an address names, when it holds it. */
export interface HeldSample {
  kind: SampleKind;
  bgcs: readonly ConsolidatedBGC[];
  organism: string;
  strain: string;
}

/** What the trail is made from. */
export interface TrailInput {
  /** The address's sample, cluster and view. */
  place: Pick<ViewRoute, 'sample' | 'cluster' | 'view'>;
  groups: readonly SampleGroup[];
  /** The dataset of the sample the address names, or `null` while it is being asked for (the trail then holds the sample picker alone). */
  held: HeldSample | null;
}

/** The bar's path for the place the address names: one control for each level that the sample has (`proposal.md` §6.2). */
export interface Trail {
  sample: SampleEntry;
  /** Prev and Next among the samples of the opened folder this one belongs to, or `null` (no folder, or a folder of one). */
  sampleSteps: SampleNeighbours | null;
  /**
   * The scope control: `Whole genome` or `Whole Starship`, a link to the dashboard from a cluster and the path's current level (`link` `null`) in the whole sample; `null` until the dataset
   * is held, because the words depend on the kind.
   */
  scope: { words: string; link: string | null } | null;
  /** The clusters a detector called. */
  clusters: ClusterEntry[];
  /** The cluster the address names, when it is one of them. */
  current: ClusterEntry | null;
  /** Prev and Next among the clusters, or `null` when none is chosen or there is one cluster only. */
  clusterSteps: ClusterNeighbours | null;
  /** The cluster picker is drawn: a detector called at least one cluster (no picker that would open an empty list). */
  showClusterPicker: boolean;
  /** The id of the cluster the address names when it is not offered (the whole-sequence BGC of a Starship): said as the path's current level, never as a choice. */
  unofferedCurrent: string | null;
  /** The view a choice of cluster opens. */
  view: ClusterView;
}

/** The trail of the place `input` names, or `null` when the address names no sample. */
export function buildTrail(input: TrailInput): Trail | null {
  const key = input.place.sample;
  if (key === '') return null;
  const listed = input.groups.flatMap((group) => group.samples).find((sample) => sample.key === key);
  const sample: SampleEntry = listed ?? {
    key,
    name: sampleNameOfKey(key),
    organism: input.held?.organism.trim() ?? '',
    strain: input.held?.strain.trim() ?? '',
    folder: null,
  };
  const held = input.held;
  const clusters = held === null ? [] : clusterEntries(held.bgcs);
  const current = input.place.cluster === null ? null : (clusters.find((entry) => entry.id === input.place.cluster) ?? null);
  const kind = held?.kind ?? 'genome';
  const unofferedCurrent =
    held !== null && input.place.cluster !== null && current === null && held.bgcs.some((bgc) => bgc.consolidated_id === input.place.cluster) ? input.place.cluster : null;
  const steps = clusterNeighbours(clusters, current?.id ?? null);
  return {
    sample,
    sampleSteps: sampleNeighbours(input.groups, key),
    scope: held === null ? null : { words: scopeWords(null, held.kind), link: input.place.cluster === null ? null : wholeSampleRoute(key, 'dashboard') },
    clusters,
    current,
    clusterSteps: steps !== null && steps.count > 1 ? steps : null,
    showClusterPicker: clusters.length > 0,
    unofferedCurrent,
    view: viewForClusterChoice(input.place, kind),
  };
}

/** True when the last item of a row ends beyond the row's inner edge: the row is squeezed and the wordmark gives way (`proposal.md` §6.7). Half a pixel is rounding. */
export const rowOverflows = (lastItemRight: number, innerRight: number): boolean => lastItemRight > innerRight + 0.5;

// ---------------------------------------------------------------------------------------------------------------------
// The way back from a page that names no sample
// ---------------------------------------------------------------------------------------------------------------------

/** The link back to the results a tab had open, as the bar words it (`proposal.md` §6.9). */
export interface BackLink {
  href: string;
  /** The cluster the place named, or `null` for the whole sample. */
  cluster: string | null;
  /** The name of the view: `BGC Mining`, `Dashboard`. */
  view: string;
  /** The sample's name (never the folder id of an opened folder). */
  sample: string;
}

/** The link back to `last`, the place of the results this browser tab last showed (`utils/lastPlace.ts`), or `null` when it showed none. */
export function backLink(last: ViewRoute | null): BackLink | null {
  if (last === null || last.sample === '') return null;
  const view = last.view ?? (last.cluster === null ? DEFAULT_WHOLE_SAMPLE_VIEW : DEFAULT_CLUSTER_VIEW);
  return {
    href: buildViewRoute({ sample: last.sample, cluster: last.cluster, view, query: last.query }),
    cluster: last.cluster,
    view: viewName(view),
    sample: sampleNameOfKey(last.sample),
  };
}

/** The words of the link back, as one line (its accessible name): `Back to BGC_003 · BGC Mining in Redulis`. */
export const backLinkName = (link: BackLink): string => `Back to ${link.cluster === null ? '' : `${link.cluster} · `}${link.view} in ${link.sample}`;

// ---------------------------------------------------------------------------------------------------------------------
// The keys of a picker
// ---------------------------------------------------------------------------------------------------------------------

/** Where the focus is inside an open panel: in its filter field, or on one of the links of its list. */
export type PickerFocus = { on: 'field' } | { on: 'item'; index: number };

/** What a picker needs of a key press. */
export interface PickerKey {
  key: string;
  ctrlKey?: boolean;
  metaKey?: boolean;
  altKey?: boolean;
  isComposing?: boolean;
}

/** What the panel holds when the key is pressed. */
export interface PickerState {
  /** The number of links in the list now (after the filter). */
  count: number;
  /** What is typed in the field. */
  query: string;
  /** The link a Down from the field goes to: the current one when it is in the list, else the first. */
  startIndex: number;
}

/** What the picker does with a key. `null` leaves the key to the browser (a caret move in the field, Enter on a link, Tab). */
export type PickerAction =
  | { type: 'focusItem'; index: number }
  | { type: 'focusField' }
  /** Close the panel and return the focus to its button. */
  | { type: 'close' }
  /** Follow the first link of the list: Enter in the field once something is typed. */
  | { type: 'openFirst' }
  /** Move the focus to the field, which then takes the character: a printable key, or Backspace, pressed on a link. */
  | { type: 'typeInField' }
  | null;

const isPrintable = (key: string): boolean => key.length === 1 && key !== ' ';

/**
 * What an open panel does with a key (`proposal.md` §6.8): Down and Up move through the links (Down from the field goes to the current link or the first, Up from the first link goes back to the
 * field), Home and End jump to the first and the last link, Enter follows the link it is on (the browser does that) or, in the field once something is typed, the first match, Escape closes,
 * and a printable key or Backspace pressed on a link goes to the field so typing always filters. A key pressed with Ctrl, Meta or Alt, or during an IME composition, is the browser's.
 * Tab is the browser's too: the panel closes when the focus leaves it. There is no wrap-around.
 */
export function pickerKeyAction(focus: PickerFocus, event: PickerKey, state: PickerState): PickerAction {
  if (event.isComposing === true) return null;
  const { key } = event;
  if (key === 'Escape') return { type: 'close' };
  if (event.ctrlKey === true || event.metaKey === true || event.altKey === true) return null;
  const last = state.count - 1;
  if (focus.on === 'field') {
    if (key === 'ArrowDown') return state.count > 0 ? { type: 'focusItem', index: Math.min(Math.max(state.startIndex, 0), last) } : null;
    if (key === 'Enter') return state.query.trim() !== '' && state.count > 0 ? { type: 'openFirst' } : null;
    return null;
  }
  if (key === 'ArrowDown') return focus.index < last ? { type: 'focusItem', index: focus.index + 1 } : null;
  if (key === 'ArrowUp') return focus.index > 0 ? { type: 'focusItem', index: focus.index - 1 } : { type: 'focusField' };
  if (key === 'Home') return state.count > 0 ? { type: 'focusItem', index: 0 } : null;
  if (key === 'End') return state.count > 0 ? { type: 'focusItem', index: last } : null;
  if (key === 'Backspace' || isPrintable(key)) return { type: 'typeInField' };
  return null;
}

/** What the button of a picker does with a key: Down opens a closed panel (the focus goes to its field), Escape closes an open one. Enter and Space click the button, which the browser does. */
export function pickerButtonKeyAction(open: boolean, event: PickerKey): 'open' | 'close' | null {
  if (event.isComposing === true || event.ctrlKey === true || event.metaKey === true || event.altKey === true) return null;
  if (event.key === 'ArrowDown' && !open) return 'open';
  if (event.key === 'Escape' && open) return 'close';
  return null;
}

/**
 * Where the list of a panel scrolls so that the current link is in view when the panel opens: the offset that puts it one row below the top, or 0 when it is already visible from the top. The
 * list scrolls itself and nothing else (a `scrollIntoView` would scroll the page).
 */
export function listScrollFor(itemTop: number, itemHeight: number, viewHeight: number): number {
  if (itemTop + itemHeight <= viewHeight) return 0;
  return Math.max(0, itemTop - itemHeight);
}
