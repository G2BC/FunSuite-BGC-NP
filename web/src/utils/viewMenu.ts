/**
 * The view menu: which views a place offers, in what order, and what goes into `More` when they do not fit (T797, `docs/redesign/proposal.md` §6.1, §6.2, §6.7 and §6.8).
 *
 * The menu is the second row of the header and replaces the strip of today's pages and the cluster page's own tab strip. It has one list of views for each SCOPE (the whole sample, or
 * one cluster) and each KIND of input (a genome, a Starship), and every item is a link to its address (`utils/viewRoute.ts`). Everything that can be decided without a browser is
 * decided here, as pure functions that `viewMenu.test.mjs` runs over real records, and `components/layout/ViewMenu.tsx` only measures and draws:
 *
 * - THE RULE "A VIEW IS OFFERED WHEN" (`viewProblem`, `isViewOffered`, one function over the facts of the dataset, `utils/sampleViews.ts` `sampleFacts`): a genome offers `Dashboard` and
 *   `Clusters`, and `Compounds` and `GCF Network` only when some cluster holds a compound or the report holds gene cluster families; a Starship offers `Dashboard`, `Genes` and, when the
 *   dataset holds a Gene Prediction record, `Gene Prediction`; one cluster offers the five steps, `Starship Machinery` (a genome's cluster: a Starship's machinery is on its dashboard)
 *   and `MIBiG & FunBGCs Synteny`. The same rule decides whether an address names a place the sample has (`decideRoute`), so the menu and the address never disagree.
 * - THE ITEMS (`viewMenuItems`): the words, the step number in its box and the accessible name (its badge and title, as the catalogue's `stepLabel` words them) of each, in order, with the break between the two groups.
 * - THE MORE RULE (`fitViews`, `proposal.md` §6.7): when the items do not fit the row they leave from the END into `More`, in the same order for everyone, and the current view never
 *   leaves the row. Every width is a MEASUREMENT of the real elements (the component reads them), never a number written here.
 * - THE KEYS of the `More` list (`moreKeyAction`): Down opens it and moves through it, Up and Down, Home and End move, Escape closes and returns the focus to the button.
 *
 * TEMPORARY (T808 retires it): until the dashboards and the lists exist (T801 to T807) the whole-sample menu ends with today's step pages, `INTERIM_STEP_PAGES`, each offered when a
 * detector called a cluster (a sample without one has nothing to show on them), and `Dashboard` is the Starship dashboard for a Starship (T801, `pages/StarshipDashboardPage.tsx`) and BGC Mining's page for a genome until its dashboard is built (T804).
 *
 * Pure: types and the catalogue of the steps are the only imports (a type-only import of `sampleViews.ts`, which imports this file, so there is no cycle).
 */
import type { PickerKey } from './contextBar.ts';
import type { SampleKind } from './sampleKind.ts';
import type { SampleFacts } from './sampleViews.ts';
import { BGC_ANNOTATE, BGC_MINING, BIOACTIVITY_PROPERTIES, CHEMICAL_CLASSIFICATION, CHEMICAL_STRUCTURE, GENE_PREDICTION, pipelineStep, stepLabel } from './steps.ts';
import type { StepId } from './steps.ts';
import { CLUSTER_VIEWS } from './viewRoute.ts';
import type { ClusterView, WholeSampleView } from './viewRoute.ts';

// ---------------------------------------------------------------------------------------------------------------------
// The names of the views
// ---------------------------------------------------------------------------------------------------------------------

/** The views that are a step's page: the step each one shows. */
const STEP_OF_VIEW: Readonly<Record<string, StepId>> = {
  'gene-prediction': GENE_PREDICTION,
  'bgc-mining': BGC_MINING,
  'bgc-annotate': BGC_ANNOTATE,
  'chemical-structure': CHEMICAL_STRUCTURE,
  'chemical-classification': CHEMICAL_CLASSIFICATION,
  'bioactivity-properties': BIOACTIVITY_PROPERTIES,
};

/** The views that are no step's page: their words. */
const PLAIN_VIEW_NAMES: Readonly<Record<string, string>> = {
  dashboard: 'Dashboard',
  clusters: 'Clusters',
  genes: 'Genes',
  compounds: 'Compounds',
  'gcf-network': 'GCF Network',
  'starship-machinery': 'Starship Machinery',
  synteny: 'MIBiG & FunBGCs Synteny',
};

const own = (table: Readonly<Record<string, unknown>>, key: string): boolean => Object.prototype.hasOwnProperty.call(table, key);

/** The step a view is the page of, or `null` for a view that is no step's. */
export const stepOfView = (view: string): StepId | null => (own(STEP_OF_VIEW, view) ? STEP_OF_VIEW[view] : null);

/** The title a view's page carries above its content (T798): the menu's title without the step's number (`BGC Mining`, `Chemical Structure`, `Starship Machinery`, `MIBiG & FunBGCs Synteny`). An unknown view is printed as it is. */
export function viewTitle(view: string): string {
  const step = stepOfView(view);
  return step !== null ? pipelineStep(step).title : viewName(view);
}

/** The name of a view of a place, as a person reads it: a step's view uses the step catalogue's label (its badge and title, as the catalogue's `stepLabel` words them), a word of the app's own the rest. An unknown view is printed as it is. */
export function viewName(view: string): string {
  const step = stepOfView(view);
  if (step !== null) return stepLabel(step);
  return own(PLAIN_VIEW_NAMES, view) ? PLAIN_VIEW_NAMES[view] : view;
}

// ---------------------------------------------------------------------------------------------------------------------
// The rule: a view is offered when
// ---------------------------------------------------------------------------------------------------------------------

/**
 * TEMPORARY (T808): the whole-sample pages of today that the dashboards and the lists will take over, in their order. Until then the menu lists them after the views of the design, as
 * today's strip did, so no page of the app is out of reach.
 */
export const INTERIM_STEP_PAGES: readonly WholeSampleView[] = ['bgc-annotate', 'chemical-structure', 'chemical-classification', 'bioactivity-properties'];

/** The clusters a detector called: the whole-sequence BGC of a Starship (`utils/wholeSequence.ts`) is a unit of analysis and never a detection. */
export const detectedClusterCount = (facts: Pick<SampleFacts, 'clusterIds' | 'wholeSequenceIds'>): number =>
  facts.clusterIds.filter((id) => !facts.wholeSequenceIds.includes(id)).length;

const kindWord = (kind: SampleKind): string => (kind === 'starship' ? 'Starship' : 'genome');

/**
 * Why the sample does not offer the view `view` of the whole sample, as the end of a sentence (`which only a Starship has`), or `null` when it does (`proposal.md` §6.1, "a view is
 * offered when"). A genome offers `Clusters`; a Starship `Genes`; `Compounds` and `GCF Network` are a genome's and only for a sample that has something to show there; `Gene Prediction`
 * is offered when the dataset holds its record, whatever the kind; today's step pages (TEMPORARY, T808) need a cluster a detector called, and a Starship's BGC Annotate page is its `Genes`.
 */
export function wholeSampleViewProblem(view: WholeSampleView, facts: SampleFacts): string | null {
  const kind = facts.kind;
  const only = (owner: SampleKind) => (kind === owner ? null : `which only a ${kindWord(owner)} has`);
  switch (view) {
    case 'dashboard':
      return null;
    case 'clusters':
      return only('genome');
    case 'genes':
      return only('starship');
    case 'compounds':
      return only('genome') ?? (facts.hasCompounds ? null : 'which this genome has nothing to show for: no cluster holds a compound');
    case 'gcf-network':
      return only('genome') ?? (facts.hasGcfNetwork ? null : 'which this genome has nothing to show for: it reports no gene cluster family');
    case 'gene-prediction':
      return facts.hasGenePrediction ? null : `which needs a Gene Prediction record, and this ${kindWord(kind)} has none`;
    case 'bgc-annotate':
      if (kind === 'starship') return 'which a Starship lists as its Genes';
      return detectedClusterCount(facts) > 0 ? null : 'which has nothing to show for a genome in which no detector called a cluster';
    case 'chemical-structure':
    case 'chemical-classification':
    case 'bioactivity-properties':
      return detectedClusterCount(facts) > 0 ? null : `which has nothing to show for a ${kindWord(kind)} in which no detector called a cluster`;
  }
}

/** Why a cluster of a sample of this kind does not offer the view `view`, or `null` when it does: a Starship's machinery is on its dashboard, not a view of its cluster. */
export function clusterViewProblem(view: ClusterView, kind: SampleKind): string | null {
  if (view === 'starship-machinery' && kind === 'starship') return "which a Starship's cluster does not have: the machinery belongs to the element and is on its dashboard";
  return null;
}

/** Does a cluster of a sample of this kind offer the view `view`? */
export const isClusterViewOffered = (view: ClusterView, kind: SampleKind): boolean => clusterViewProblem(view, kind) === null;

/** Does the place (`cluster` null for the whole sample) offer the view `view`? A view that is of neither scope is not offered. */
export function isViewOffered(cluster: string | null, view: string, facts: SampleFacts): boolean {
  if (cluster === null) return (viewsOfWholeSample(facts) as string[]).includes(view);
  return (CLUSTER_VIEWS as readonly string[]).includes(view) && isClusterViewOffered(view as ClusterView, facts.kind);
}

/** The views of the whole sample a sample with these facts offers, in the order the menu lists them: the views of the design first, then today's step pages (TEMPORARY). */
export function viewsOfWholeSample(facts: SampleFacts): WholeSampleView[] {
  const design: WholeSampleView[] = ['dashboard', 'clusters', 'genes', 'compounds', 'gcf-network', 'gene-prediction'];
  return [...design, ...INTERIM_STEP_PAGES].filter((view) => wholeSampleViewProblem(view, facts) === null);
}

// ---------------------------------------------------------------------------------------------------------------------
// The items
// ---------------------------------------------------------------------------------------------------------------------

/** One item of the menu, as it is drawn and named. */
export interface ViewItem {
  /** The view's name in the address. */
  view: WholeSampleView | ClusterView;
  /** The words drawn. */
  title: string;
  /** The number of its step, drawn in a box before the title, or `null` for a view that is no step of the five. */
  badge: string | null;
  /** The accessible name: the catalogue's `stepLabel` (badge and title) for a step, the title for the others. */
  name: string;
  /** A break is drawn before it when an item stands before it in the row: the line between the steps and the views that follow them. */
  startsGroup: boolean;
}

function itemOf(view: WholeSampleView | ClusterView, startsGroup: boolean): ViewItem {
  const stepId = stepOfView(view);
  const step = stepId === null ? null : pipelineStep(stepId);
  // The five analysis steps carry their number; opt-in Gene Prediction, in front of them, has none and is a word, as the mock-ups draw it
  if (step !== null && step.order >= 1) return { view, title: step.title, badge: String(step.order), name: stepLabel(step.id), startsGroup };
  const title = step !== null ? step.title : viewName(view);
  return { view, title, badge: null, name: title, startsGroup };
}

/**
 * The items of the menu of a place: one cluster (`cluster` not null) lists the five steps and then the views that follow them, a place of the whole sample lists its views and, after a
 * break, today's step pages (TEMPORARY). Empty for a sample that offers nothing, which no sample does: the dashboard is always there.
 */
export function viewMenuItems(cluster: string | null, facts: SampleFacts): ViewItem[] {
  if (cluster !== null) {
    const offered = CLUSTER_VIEWS.filter((view) => isClusterViewOffered(view, facts.kind));
    let seenAfterSteps = false;
    return offered.map((view) => {
      const isStep = stepOfView(view) !== null;
      const startsGroup = !isStep && !seenAfterSteps;
      if (!isStep) seenAfterSteps = true;
      return itemOf(view, startsGroup);
    });
  }
  const offered = viewsOfWholeSample(facts);
  let seenInterim = false;
  return offered.map((view) => {
    const interim = INTERIM_STEP_PAGES.includes(view as WholeSampleView);
    const startsGroup = interim && !seenInterim;
    if (interim) seenInterim = true;
    return itemOf(view, startsGroup);
  });
}

/** The accessible name of the menu: `Views of BGC_003_Redu_c0002`, `Views of the whole genome`, `Views of the whole Starship`. */
export const viewMenuLabel = (cluster: string | null, kind: SampleKind): string => (cluster !== null ? `Views of ${cluster}` : `Views of the whole ${kindWord(kind)}`);

/** The index of the item that is the current view, or `null` when the address names none of them (no view, or one the place does not offer). */
export function currentItemIndex(items: readonly ViewItem[], view: string | null): number | null {
  if (view === null) return null;
  const at = items.findIndex((item) => item.view === view);
  return at < 0 ? null : at;
}

// ---------------------------------------------------------------------------------------------------------------------
// The More rule
// ---------------------------------------------------------------------------------------------------------------------

/** What `fitViews` is given: the widths of the real elements, in px, as the component measured them. */
export interface FitInput {
  /** The width of each item's link, in the order of the items. The title's bold width is reserved, so an item is as wide whichever view is current. */
  widths: readonly number[];
  /** For each item, the width the break before it takes (its own width, its margins and the gap beside it), counted when an item stands before it in the row; 0 for an item that starts no group. */
  breaks: readonly number[];
  /** The width of the `More` button. */
  more: number;
  /** The gap between the elements of the row. */
  gap: number;
  /** The width of the row. */
  available: number;
  /** The index of the current item: it never leaves the row. `null` when there is none. */
  current: number | null;
}

/** Which items stay in the row and which are in `More`, as indices of the items, each in order. */
export interface Fit {
  row: number[];
  more: number[];
}

/** Half a pixel is rounding (the same tolerance as the context bar's `rowOverflows`). */
const FIT_TOLERANCE = 0.5;

/** The width of a row that holds the items `kept` (indices, in order), with the `More` button when `withMore`. */
export function rowWidth(input: FitInput, kept: readonly number[], withMore: boolean): number {
  let total = 0;
  let count = 0;
  for (const index of kept) {
    total += input.widths[index] + (count > 0 ? input.breaks[index] : 0);
    count += 1;
  }
  if (withMore) total += input.more;
  const elements = count + (withMore ? 1 : 0);
  return total + Math.max(0, elements - 1) * input.gap;
}

/**
 * The items that stay in the row (`proposal.md` §6.7). All of them when they fit; otherwise the last item that is not the current one leaves, again and again, until the row with its
 * `More` button fits, so the items leave from the end, in the same order for everyone, and the current view never leaves. When even the current item and `More` do not fit, the row keeps
 * the current one alone (no window the app supports is that narrow).
 */
export function fitViews(input: FitInput): Fit {
  const count = input.widths.length;
  const everything = Array.from({ length: count }, (_, index) => index);
  if (rowWidth(input, everything, false) <= input.available + FIT_TOLERANCE) return { row: everything, more: [] };
  const kept = [...everything];
  const moved: number[] = [];
  while (rowWidth(input, kept, true) > input.available + FIT_TOLERANCE) {
    let leaving = -1;
    for (let at = kept.length - 1; at >= 0; at -= 1) {
      if (kept[at] !== input.current) {
        leaving = at;
        break;
      }
    }
    if (leaving < 0) break;
    moved.unshift(kept[leaving]);
    kept.splice(leaving, 1);
  }
  return { row: kept, more: moved };
}

// ---------------------------------------------------------------------------------------------------------------------
// The keys of the More list
// ---------------------------------------------------------------------------------------------------------------------

/** Where the focus is: on the `More` button or on a link of its list. */
export type MoreFocus = { on: 'button' } | { on: 'item'; index: number };

/** What the `More` menu does with a key. `null` leaves the key to the browser (Enter and Space on the button, Enter on a link, Tab). */
export type MoreAction =
  /** Open the list (when closed) and move the focus to its first link. */
  | { type: 'open' }
  | { type: 'focusItem'; index: number }
  /** Move the focus back to the button. */
  | { type: 'focusButton' }
  /** Close the list and return the focus to the button. */
  | { type: 'close' }
  | null;

/**
 * What the `More` menu does with a key (`proposal.md` §6.8): Down on the button opens the list and goes to its first link (when open, to the first link), Down and Up move through the
 * links (Up from the first goes back to the button), Home and End jump, Escape closes the list and returns the focus to the button. A key pressed with Ctrl, Meta or Alt, or during an IME
 * composition, is the browser's. Tab is the browser's too: the list closes when the focus leaves it. There is no wrap-around.
 */
export function moreKeyAction(focus: MoreFocus, open: boolean, event: PickerKey, count: number): MoreAction {
  if (event.isComposing === true) return null;
  if (event.ctrlKey === true || event.metaKey === true || event.altKey === true) return null;
  const { key } = event;
  const last = count - 1;
  if (key === 'Escape') return open ? { type: 'close' } : null;
  if (focus.on === 'button') {
    if (key === 'ArrowDown' && count > 0) return open ? { type: 'focusItem', index: 0 } : { type: 'open' };
    return null;
  }
  if (key === 'ArrowDown') return focus.index < last ? { type: 'focusItem', index: focus.index + 1 } : null;
  if (key === 'ArrowUp') return focus.index > 0 ? { type: 'focusItem', index: focus.index - 1 } : { type: 'focusButton' };
  if (key === 'Home') return count > 0 ? { type: 'focusItem', index: 0 } : null;
  if (key === 'End') return count > 0 ? { type: 'focusItem', index: last } : null;
  return null;
}
