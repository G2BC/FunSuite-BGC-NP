import type { ConsolidatedBGC, RouteReason, StructureRoute, TierAStructurePrediction } from '../types/bgc';

/**
 * The structure route in the words the interface uses (T231, decision D3, `docs/step_02_structure_routing.md` 3.1 and 3.3).
 *
 * The one place the pages learn three things about a Step 2 record:
 *
 * - WHICH ROUTE it took and what to call it: `recordedRoute()` / `routeWord()`. The six words are the producer's own
 *   (`ROUTE_WORDS` and `NO_STRUCTURE_WHY` in `src/funsuite_bgc_np/structure_routing.py`; `structureRoute.test.mjs` reads that
 *   file, so the two cannot drift) and the meanings are the design's (3.1; the same test reads the table). The code values
 *   (`A_ASSEMBLE` ...) are for files and reports and are never printed.
 * - WHETHER it holds a structure, and whether Step 2 ran an engine for it: `hasStructure()` and `isBypassedRecord()`. Since T233
 *   `tractability_tier` is only the derived alias of the route ("Tier A" for Assembled and Partial, "Bypassed" for the rest,
 *   kept until the next minor version), and Partial holds no structure, so no page compares the alias any more: this file is
 *   the only one that reads it (`frontendGuidelines.test.mjs` fails a `=== 'Tier A'` or `=== 'Bypassed'` anywhere else).
 * - WHY: `decidingReason()`, the reason that decided the route, picked the way `deciding_reason` picks it in Python
 *   (T240: the first reason that EXPLAINS the route, not the first listed, which is often a flag such as "catalytic integrity is
 *   not assessed"), and passed on unchanged: no reason is ever worded here.
 *
 * An older report has no `structure_route` (written before T228). It is read through the alias for the two old words and nothing
 * more is inferred (design 7.5): `routeLabel()` gives "Tier A" or "Bypassed", the group is `LEGACY_*`, and
 * `ROUTE_NOT_RECORDED_NOTE` says the report predates the routing. A route is never guessed from a class, a status or a SMILES.
 *
 * Pure: types only are imported, so `structureRoute.test.mjs` runs it without a browser.
 */

export const STRUCTURE_ROUTES: readonly StructureRoute[] = [
  'A_ASSEMBLE',
  'A_PARTIAL',
  'B_HOMOLOGY',
  'B_CLASS',
  'REVIEW',
  'SKIP',
];

/** The interface's plain words (mirror of `ROUTE_WORDS` in `structure_routing.py`, decision D3). */
export const ROUTE_WORDS: Readonly<Record<StructureRoute, string>> = {
  A_ASSEMBLE: 'Assembled',
  A_PARTIAL: 'Partial',
  B_HOMOLOGY: 'Homology analog',
  B_CLASS: 'Class only',
  REVIEW: 'Needs review',
  SKIP: 'Skipped',
};

/** Why a record of each route holds no structure (mirror of `NO_STRUCTURE_WHY` in `structure_routing.py`). */
export const NO_STRUCTURE_WHY: Readonly<Record<StructureRoute, string>> = {
  A_ASSEMBLE: 'assembly gave none: RAIChU was skipped or failed',
  A_PARTIAL: 'building blocks only, no SMILES',
  B_HOMOLOGY: 'iterative or hybrid core, no assembly',
  B_CLASS: 'class recorded, no structure',
  REVIEW: 'reasons in structure_routes.tsv',
  SKIP: 'no scaffold-forming core enzyme',
};

/** What each route means (the "Meaning" column of `docs/step_02_structure_routing.md` 3.1, markdown emphasis removed). */
export const ROUTE_MEANINGS: Readonly<Record<StructureRoute, string>> = {
  A_ASSEMBLE: 'Assemble a backbone structure from the module architecture and the A-domain calls',
  A_PARTIAL: 'Report building blocks only; no SMILES',
  B_HOMOLOGY: 'No SMILES; the closest characterised reference is recorded',
  B_CLASS: 'No SMILES; the class is recorded, and the reference when there is one',
  REVIEW: 'Evidence is missing, the tools disagree, a label is unclassified, or a gate failed',
  SKIP: 'No structure routing',
};

/** The old two-way words of a report written before the routing (the stored `tractability_tier`). */
const LEGACY_TIER_A = 'Tier A';
const LEGACY_BYPASSED = 'Bypassed';

const NOT_RECORDED_DETAIL = 'this report was written before the structure routing. Rerun Step 2 to record it.';

/** The one line an older report gets wherever its route is missing (a single cluster's Step 2 tab). */
export const ROUTE_NOT_RECORDED_NOTE = `Route not recorded: ${NOT_RECORDED_DETAIL}`;

/** The same line for a list or a funnel that holds `count` such clusters. */
export const routesNotRecordedNote = (count: number): string =>
  `${count} ${count === 1 ? 'cluster has' : 'clusters have'} no structure route recorded: ${NOT_RECORDED_DETAIL}`;

const nonEmptyString = (value: unknown): string | null =>
  typeof value === 'string' && value.trim() !== '' ? value.trim() : null;

/**
 * Why a record of this route holds no structure, as the page says it: the producer's words (`NO_STRUCTURE_WHY`), except for Needs
 * review, whose entry points to a table the page does not show ("reasons in structure_routes.tsv") and whose reasons the page prints
 * itself, verbatim (`decidingReason()`, the bypass note), so it says nothing more than "holds no structure".
 */
export function noStructureReason(route: StructureRoute): string | null {
  return route === 'REVIEW' ? null : NO_STRUCTURE_WHY[route];
}

/** `route` when it is one of the six, else null: a missing, empty or unknown value is "not recorded", never a guess. */
export function asRoute(route: unknown): StructureRoute | null {
  return typeof route === 'string' && (STRUCTURE_ROUTES as readonly string[]).includes(route) ? (route as StructureRoute) : null;
}

/** The route the record carries; null for an older report and for no record. */
export function recordedRoute(prediction?: TierAStructurePrediction | null): StructureRoute | null {
  return prediction ? asRoute(prediction.structure_route) : null;
}

export function routeWord(route: StructureRoute): string {
  return ROUTE_WORDS[route];
}

/**
 * What to call the record: the route's word, or, for an older report, the old word it was stored with (null for no record).
 * A tier that is neither old word is "Route not recorded", never a word of the page's own.
 */
export function routeLabel(prediction?: TierAStructurePrediction | null): string | null {
  if (!prediction) return null;
  const route = recordedRoute(prediction);
  if (route !== null) return ROUTE_WORDS[route];
  if (prediction.tractability_tier === LEGACY_TIER_A || prediction.tractability_tier === LEGACY_BYPASSED) return prediction.tractability_tier;
  return 'Route not recorded';
}

/**
 * Does Step 2 hold a structure for this cluster? The route is Assembled and a SMILES exists (a partial one with a wildcard atom
 * counts: it is flagged, not absent). An older report is read through its alias ("Tier A" and a SMILES): Partial, which the
 * alias folds into "Tier A", holds none and is not an assembled structure.
 */
export function hasStructure(prediction?: TierAStructurePrediction | null): boolean {
  if (!prediction || nonEmptyString(prediction.predicted_structure_smiles) === null) return false;
  const route = recordedRoute(prediction);
  return route !== null ? route === 'A_ASSEMBLE' : prediction.tractability_tier === LEGACY_TIER_A;
}

/**
 * Did Step 2 run no structure engine for this record? The one definition behind `isBypassed()` (`bypassReason.ts`, T203):
 * the route is not Assembled or Partial, or, for an older report, its alias reads "Bypassed". A BGC with no record is not
 * bypassed (Step 2 records every bypassed cluster).
 */
export function isBypassedRecord(prediction?: TierAStructurePrediction | null): boolean {
  if (!prediction) return false;
  const route = recordedRoute(prediction);
  return route !== null ? route !== 'A_ASSEMBLE' && route !== 'A_PARTIAL' : prediction.tractability_tier === LEGACY_BYPASSED;
}

// --- the reason that decided the route (mirror of `deciding_reason` in structure_routing.py, T240 / T242) ---------------------

/** Reason codes that record a fact or a flag, not why the locus has its route (`INFORMATIONAL_CODES` in `structure_routing.py`). */
export const INFORMATIONAL_CODES: ReadonlySet<string> = new Set([
  'integrity_not_assessed',
  'iterative_risk_unknown',
  'tailoring_not_modelled',
  'excluded_from_roll_up',
  'class_vote_noted',
  'tool_disagreement',
  'metallophore_component',
]);

interface CoreRoute {
  route: StructureRoute | null;
  reasons: RouteReason[];
}

function asReasons(raw: unknown): RouteReason[] {
  if (!Array.isArray(raw)) return [];
  const reasons: RouteReason[] = [];
  for (const entry of raw as unknown[]) {
    if (typeof entry !== 'object' || entry === null) continue;
    const { code, gate, core, message } = entry as Record<string, unknown>;
    if (typeof code !== 'string' || typeof message !== 'string') continue;
    reasons.push({ code, gate: typeof gate === 'string' ? gate : null, core: typeof core === 'string' ? core : null, message });
  }
  return reasons;
}

const reasonKey = (r: RouteReason): string => JSON.stringify([r.code, r.gate ?? null, r.core ?? null, r.message]);

/** True when `reason` can be why a locus has `route`: not a flag, and a `class_route` line only when it ends in that route. */
function explainsRoute(reason: RouteReason, route: StructureRoute): boolean {
  return !INFORMATIONAL_CODES.has(reason.code) && (reason.code !== 'class_route' || reason.message.endsWith(`: ${route}`));
}

function explainingReasons(route: StructureRoute, routeReasons: RouteReason[], cores: CoreRoute[]): RouteReason[] {
  const onCores = new Set(cores.flatMap((core) => core.reasons.map(reasonKey)));
  const wanted = routeReasons.filter(
    // a gate-6 `class_vote_conflict` that no core lists is the flag recorded beside a route the class decided (T242)
    (r) => !onCores.has(reasonKey(r)) && r.code !== 'class_vote_conflict' && explainsRoute(r, route),
  );
  for (const core of cores) {
    const excluded = core.reasons.some((r) => r.code === 'excluded_from_roll_up');
    if (core.route === route && !excluded) wanted.push(...core.reasons.filter((r) => explainsRoute(r, route)));
  }
  return wanted;
}

/**
 * The reason that decided the record's route, one entry of its `route_reasons` unchanged: the first that explains the route,
 * else the first listed. Null for a record with no route (an older report: nothing is invented) and for one listing no reason.
 */
export function decidingReason(prediction?: TierAStructurePrediction | null): RouteReason | null {
  const route = recordedRoute(prediction);
  if (!prediction || route === null) return null;
  const reasons = asReasons(prediction.route_reasons);
  if (reasons.length === 0) return null;
  const cores: CoreRoute[] = (Array.isArray(prediction.cores) ? prediction.cores : []).map((core) => ({
    route: asRoute(core?.structure_route),
    reasons: asReasons(core?.route_reasons),
  }));
  const explaining = explainingReasons(route, reasons, cores);
  return explaining.length > 0 ? explaining[0] : reasons[0];
}

/**
 * The line under the route word on the Step 2 tab: the producer's reason for the route verbatim, "Mixed locus" when the
 * cluster's cores take different routes, and for an older report the one-line note that it predates the routing.
 * Nothing here is worded by the page except the two fixed sentences below.
 */
export interface RouteExplanation {
  /** The route's reason as Step 2 recorded it; null when it recorded none, for an older report and for a bypassed record (its notice carries the reason). */
  reason: string | null;
  /** True when the scaffold-forming cores take different routes (the cluster's route is the one that ranks first, design 6). */
  mixed: boolean;
  /** Set for an older report only. */
  notRecordedNote: string | null;
  /** Why a record of this route holds no structure (`noStructureReason`); null for Assembled with a structure, for Needs review (its reasons are printed) and for older reports. */
  noStructureWhy: string | null;
}

export const MIXED_LOCUS_NOTE =
  'Mixed locus: the cores of this cluster take different routes, and the cluster takes the route that ranks first of them.';

export function routeExplanation(prediction?: TierAStructurePrediction | null): RouteExplanation | null {
  if (!prediction) return null;
  const route = recordedRoute(prediction);
  if (route === null) return { reason: null, mixed: false, notRecordedNote: ROUTE_NOT_RECORDED_NOTE, noStructureWhy: null };
  return {
    // a bypassed record's reason is the one `BypassedNotice` draws from `metadata.reason`: not said twice
    reason: isBypassedRecord(prediction) ? null : nonEmptyString(decidingReason(prediction)?.message),
    mixed: prediction.mixed_locus === true,
    notRecordedNote: null,
    noStructureWhy: hasStructure(prediction) ? null : noStructureReason(route),
  };
}

// --- groups: the funnel's route strip and its filter ----------------------------------------------------------------------

/** Where one cluster stands: one of the six routes, or what an older / absent record leaves. */
export type RouteGroupId = StructureRoute | 'LEGACY_TIER_A' | 'LEGACY_BYPASSED' | 'NOT_RECORDED' | 'NO_STEP2_RECORD';

export const LEGACY_GROUPS: readonly RouteGroupId[] = ['LEGACY_TIER_A', 'LEGACY_BYPASSED', 'NOT_RECORDED'];

export const GROUP_WORDS: Readonly<Record<RouteGroupId, string>> = {
  ...ROUTE_WORDS,
  LEGACY_TIER_A: 'Tier A (route not recorded)',
  LEGACY_BYPASSED: 'Bypassed (route not recorded)',
  NOT_RECORDED: 'Route not recorded',
  NO_STEP2_RECORD: 'No Step 2 record',
};

export function routeGroupOf(bgc: Pick<ConsolidatedBGC, 'structure_prediction'>): RouteGroupId {
  const prediction = bgc.structure_prediction;
  if (!prediction) return 'NO_STEP2_RECORD';
  const route = recordedRoute(prediction);
  if (route !== null) return route;
  if (prediction.tractability_tier === LEGACY_TIER_A) return 'LEGACY_TIER_A';
  if (prediction.tractability_tier === LEGACY_BYPASSED) return 'LEGACY_BYPASSED';
  return 'NOT_RECORDED';
}

export interface RouteGroup {
  id: RouteGroupId;
  word: string;
  count: number;
}

export interface RouteGroups {
  /** The six routes in the design's order, then the groups an older or absent record leaves that are not empty. */
  groups: RouteGroup[];
  /** True when at least one record carries its route (the six words are then all listed, with their zeros). */
  anyRouted: boolean;
  /** Records that carry no route although they exist (an older report): drives the one-line note. */
  unrouted: number;
  /** Clusters with no Step 2 record at all. */
  noRecord: number;
  total: number;
}

/**
 * The route of every cluster counted from its record. The Step 2 report's own `route_counts` is not part of the dataset the page
 * loads (only the per-BGC records are merged into it), so the counts are tallied from the records: the same figures, since the
 * report's sum is `total_bgcs` and each record is one BGC.
 */
export function routeGroups(bgcs: ReadonlyArray<Pick<ConsolidatedBGC, 'structure_prediction'>>): RouteGroups {
  const tally = new Map<RouteGroupId, number>();
  for (const bgc of bgcs) {
    const id = routeGroupOf(bgc);
    tally.set(id, (tally.get(id) ?? 0) + 1);
  }
  const anyRouted = STRUCTURE_ROUTES.some((route) => (tally.get(route) ?? 0) > 0);
  const listed: RouteGroupId[] = [
    ...(anyRouted ? STRUCTURE_ROUTES : []),
    ...LEGACY_GROUPS.filter((id) => (tally.get(id) ?? 0) > 0),
    ...(tally.get('NO_STEP2_RECORD') ? (['NO_STEP2_RECORD'] as RouteGroupId[]) : []),
  ];
  const unrouted = LEGACY_GROUPS.reduce((sum, id) => sum + (tally.get(id) ?? 0), 0);
  return {
    groups: listed.map((id) => ({ id, word: GROUP_WORDS[id], count: tally.get(id) ?? 0 })),
    anyRouted,
    unrouted,
    noRecord: tally.get('NO_STEP2_RECORD') ?? 0,
    total: bgcs.length,
  };
}

/** The funnel's filter id of a group, and back: `route:Assembled` stays inside this file's vocabulary (a code value, never printed). */
export const ROUTE_FILTER_PREFIX = 'route:';
export const routeFilterId = (id: RouteGroupId): string => `${ROUTE_FILTER_PREFIX}${id}`;

/** The group a funnel filter id names; null for any other stage id. */
export function routeFilterGroup(stage: string | null): RouteGroupId | null {
  if (!stage || !stage.startsWith(ROUTE_FILTER_PREFIX)) return null;
  const id = stage.slice(ROUTE_FILTER_PREFIX.length);
  return Object.prototype.hasOwnProperty.call(GROUP_WORDS, id) ? (id as RouteGroupId) : null;
}

/** Does the cluster belong to the group a funnel filter names? */
export function matchesRouteFilter(bgc: Pick<ConsolidatedBGC, 'structure_prediction'>, stage: string | null): boolean {
  const group = routeFilterGroup(stage);
  return group !== null && routeGroupOf(bgc) === group;
}

/**
 * What the gallery says when a route filter is on and none of the chosen clusters holds a structure: how many clusters the filter
 * chose and why they hold none, in the route's own words (`NO_STRUCTURE_WHY`). Null for a group the design gives no reason for
 * (an older report's old word, a cluster with no Step 2 record), where the gallery keeps its generic sentence.
 */
export function routeFilterEmptyNote(stage: string | null, count: number): string | null {
  const route = asRoute(routeFilterGroup(stage));
  if (route === null) return null;
  if (count === 0) return `No cluster of this dataset is ${ROUTE_WORDS[route]}.`;
  const subject = count === 1 ? '1 cluster is' : `${count} clusters are`;
  const why = noStructureReason(route);
  return `${subject} ${ROUTE_WORDS[route]} and ${count === 1 ? 'holds' : 'hold'} no structure${why ? ` (${why})` : ''}.`;
}
