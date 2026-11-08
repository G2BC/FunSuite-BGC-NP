import type { ConsolidatedBGC, RouteReason, StructureRoute, TierAStructurePrediction } from '../types/bgc';
import { problemsOfStages, routingFailureReason } from './chemicalStructureProblems.ts';
import { domainSelection, selectionLines } from './substrateSelection.ts';

/**
 * The structure route in the words the interface uses (T231, decision D3, `docs/chemical_structure_routing.md` 3.1 and 3.3).
 *
 * The one place the pages learn three things about a Chemical Structure record:
 *
 * - WHICH ROUTE it took and what to call it: `recordedRoute()` / `routeWord()`. The six words are the producer's own
 *   (`ROUTE_WORDS` and `NO_STRUCTURE_WHY` in `src/funsuite_bgc_np/structure_routing.py`; `structureRoute.test.mjs` reads that
 *   file, so the two cannot drift) and the meanings are the design's (3.1; the same test reads the table). The code values
 *   (`A_ASSEMBLE` ...) are for files and reports and are never printed.
 * - WHETHER it holds a structure, and whether the Chemical Structure step ran an engine for it: `hasStructure()` and `isBypassedRecord()`. Since T233
 *   `tractability_tier` is only the derived alias of the route ("Tier A" for Assembled and Partial, "Bypassed" for the rest,
 *   kept until the next minor version), and Partial holds no structure, so no page compares the alias any more: this file is
 *   the only one that reads it (`frontendGuidelines.test.mjs` fails a `=== 'Tier A'` or `=== 'Bypassed'` anywhere else).
 * - HOW TO SAY that no engine ran (T244): `noEngineRoute()` gives the route's word to the Chemical Structure tab's sentences that said
 *   "bypassed" (`noEngineWords()` in `chemicalStructureRecord.ts` builds them), and `isRippRecord()` tells the RiPP card from the record, never
 *   from the display text `status` (read here for an older report only).
 * - WHY: `decidingReason()`, the reason that decided the route, picked the way `deciding_reason` picks it in Python
 *   (T240: the first reason that EXPLAINS the route, not the first listed, which is often a flag such as "catalytic integrity is
 *   not assessed"), and passed on unchanged: no reason is ever worded here.
 *
 * - WHAT ELSE the Chemical Structure tab shows beside the route (T236): the cores with their own route and reasons (`coreEvidence()`, `locusReasons()`),
 *   the closest characterised cluster by name (`analogHits()`, D4) and antiSMASH's own core structure as a labelled hint (`hintSmiles()`,
 *   D15), each as a view the components render; the fields they come from are read here only (the T231 scan lists them) and every
 *   reason, label, name and SMILES is passed on unchanged.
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

/** What each route means (the "Meaning" column of `docs/chemical_structure_routing.md` 3.1, markdown emphasis removed). */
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

const NOT_RECORDED_DETAIL = 'this report was written before the structure routing. Rerun the Chemical Structure step to record it.';

/** The one line an older report gets wherever its route is missing (a single cluster's Chemical Structure tab). */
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
 * Did the Chemical Structure step fail to compute this record's route (T430)? The record carries no route AND a `routing` entry among
 * its Chemical Structure warnings (`_warn_unrouted`): nothing ran for it, and the entry says why. That is a failure of the structure routing,
 * not a report written before the routing (which carries neither), so the pages word the two apart: "Routing failed" against "Route not
 * recorded". Decided from what the record holds, never from its class, status or tier.
 */
export function routingFailed(prediction?: TierAStructurePrediction | null): boolean {
  return !!prediction && recordedRoute(prediction) === null && routingFailureReason(prediction) !== null;
}

/**
 * Did a predictor named PARAS call any A domain of the record (T430)? `predictor_calls` is read here only (the T231 scan): the Chemical
 * Structure states ask this question, they do not read the calls.
 */
export function parasCalled(prediction?: TierAStructurePrediction | null): boolean {
  return (prediction?.a_domains ?? []).some((domain) => (domain.predictor_calls ?? []).some((call) => /paras/i.test(call.tool ?? '')));
}

/** The word of a record whose route could not be computed. */
export const ROUTING_FAILED_WORD = 'Routing failed';

/**
 * Why a record of this route holds no structure, as one sentence for a tool that was not asked (T430): the route's word, that its record holds no
 * structure engine's output, and the producer's own reason (`NO_STRUCTURE_WHY`). RAIChU and BGC-MAP are not asked on any route but Assembled
 * (`plan_engines`); the sentence is the route's, never a tool's own claim.
 */
export function routeHoldsNoStructure(route: StructureRoute): string {
  const why = noStructureReason(route);
  return `The ${ROUTE_WORDS[route]} route holds no structure${why ? ` (${why})` : ''}.`;
}

/**
 * Why a Partial record has no RAIChU or BGC-MAP output (T430): the route's sentence (`routeHoldsNoStructure`), or null for a record of any other
 * route. The four routes that run no structure engine have the `noEngineWords()` sentence instead; the route code is compared here only.
 */
export function partialRouteReason(prediction?: TierAStructurePrediction | null): string | null {
  return recordedRoute(prediction) === 'A_PARTIAL' ? routeHoldsNoStructure('A_PARTIAL') : null;
}

/**
 * What to call the record: the route's word, or, for an older report, the old word it was stored with (null for no record).
 * A tier that is neither old word is "Route not recorded", never a word of the page's own.
 */
export function routeLabel(prediction?: TierAStructurePrediction | null): string | null {
  if (!prediction) return null;
  const route = recordedRoute(prediction);
  if (route !== null) return ROUTE_WORDS[route];
  if (routingFailed(prediction)) return ROUTING_FAILED_WORD;
  if (prediction.tractability_tier === LEGACY_TIER_A || prediction.tractability_tier === LEGACY_BYPASSED) return prediction.tractability_tier;
  return 'Route not recorded';
}

/**
 * Does the Chemical Structure step hold a structure for this cluster? The route is Assembled and a SMILES exists (a partial one with a wildcard atom
 * counts: it is flagged, not absent). An older report is read through its alias ("Tier A" and a SMILES): Partial, which the
 * alias folds into "Tier A", holds none and is not an assembled structure.
 */
export function hasStructure(prediction?: TierAStructurePrediction | null): boolean {
  if (!prediction || nonEmptyString(prediction.predicted_structure_smiles) === null) return false;
  const route = recordedRoute(prediction);
  return route !== null ? route === 'A_ASSEMBLE' : prediction.tractability_tier === LEGACY_TIER_A;
}

/**
 * Did the Chemical Structure step run no structure engine for this record? The one definition behind `isBypassed()` (`bypassReason.ts`, T203):
 * the route is not Assembled or Partial, or, for an older report, its alias reads "Bypassed". A BGC with no record is not
 * bypassed (the Chemical Structure step records every bypassed cluster).
 */
export function isBypassedRecord(prediction?: TierAStructurePrediction | null): boolean {
  if (!prediction) return false;
  const route = recordedRoute(prediction);
  return route !== null ? route !== 'A_ASSEMBLE' && route !== 'A_PARTIAL' : prediction.tractability_tier === LEGACY_BYPASSED;
}

/**
 * The route of a record the Chemical Structure step ran no structure engine for, as the Chemical Structure tab words it (T244): the sentences that said "bypassed"
 * say the route's word instead (Homology analog, Class only, Needs review, Skipped), and that it runs no structure engine, which is
 * the producer's own account of these four routes (`_bypassed_record` builds "the record of a BGC whose locus route holds no
 * structure engine"). `keepsModuleCalls` is true for Homology analog only, the one of the four whose record may keep A-domain calls:
 * those of the NRPS module of a fused PKS-NRPS core (T237; `nrps_module_loci` answers none for any other locus route).
 *
 * Null for a record that ran an engine (Assembled, Partial), for no record, and for a record of an older report (no route, or a route
 * value that is not one of the six), whose tab keeps the words it was always worded with ("bypassed"): nothing is inferred.
 */
export interface NoEngineRoute {
  word: string;
  keepsModuleCalls: boolean;
}

export function noEngineRoute(prediction?: TierAStructurePrediction | null): NoEngineRoute | null {
  const route = recordedRoute(prediction);
  if (route === null || !isBypassedRecord(prediction)) return null;
  return { word: ROUTE_WORDS[route], keepsModuleCalls: route === 'B_HOMOLOGY' };
}

/**
 * Is this the record of a fungal RiPP, whose Chemical Structure card shows the precursor hunter's candidates (T244)? Decided from what the record
 * holds, never from its display text:
 *
 * - a record that carries its route: the route is Partial and `metadata.ripp_hunter_method` is recorded. `_partial_record` writes that
 *   key when, and only when, the route planned the precursor hunter (`plan.ripp`): the hunter's method when it ran, `not_computed` when
 *   it did not (no region GenBank, `--skip-ripp`), so the card can say which. No other route runs the hunter, so a cluster whose class
 *   names a RiPP on another route gets no card that would speak of a search;
 * - a record of an older report (no route): the rule the card always had, kept so that such a report renders as it did (a family
 *   hypothesis, the stored `status` naming RiPP, or the consolidated class naming RiPP). `status` is read here and nowhere else.
 */
export function isRippRecord(prediction?: TierAStructurePrediction | null): boolean {
  if (!prediction) return false;
  const route = recordedRoute(prediction);
  if (route !== null) return route === 'A_PARTIAL' && nonEmptyString(prediction.metadata?.ripp_hunter_method) !== null;
  return Boolean(
    prediction.raichu_details?.ripp_family_hypothesis ||
      prediction.status?.includes('RiPP') ||
      prediction.consensus_class?.toLowerCase().includes('ripp'),
  );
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
 * The line under the route word on the Chemical Structure tab: the producer's reason for the route verbatim, "Mixed locus" when the
 * cluster's cores take different routes, and for an older report the one-line note that it predates the routing.
 * Nothing here is worded by the page except the two fixed sentences below.
 */
export interface RouteExplanation {
  /** The route's reason as the Chemical Structure step recorded it; null when it recorded none, for an older report and for a bypassed record (its notice carries the reason). */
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
  // A route that could not be computed is not a report written before the routing (T430): its note is the BypassedNotice's routing warning.
  if (route === null) return { reason: null, mixed: false, notRecordedNote: routingFailed(prediction) ? null : ROUTE_NOT_RECORDED_NOTE, noStructureWhy: null };
  return {
    // a bypassed record's reason is the one `BypassedNotice` draws from `metadata.reason`: not said twice
    reason: isBypassedRecord(prediction) ? null : nonEmptyString(decidingReason(prediction)?.message),
    mixed: prediction.mixed_locus === true,
    notRecordedNote: null,
    noStructureWhy: hasStructure(prediction) ? null : noStructureReason(route),
  };
}

// --- the cores, the reasons, the analog hit and antiSMASH's core structure (T236) ----------------------------------------------

/*
 * What the Chemical Structure tab says beside the route, still read from the record alone (T125): one row per core protein with its own
 * route and reasons (`cores`, T227 and T228), the closest characterised cluster by name (`analog_hit`, T229, decision D4) and
 * antiSMASH's own core structure (`hint_smiles`, T229, decision D15: a hint, collinearity assumed, never a prediction). Every
 * function answers `null` for a record with no route (an older report: the tab shows nothing of this and renders as T231 left
 * it), and `not_recorded` / `none` apart where the field is absent or empty, because the two mean different things. Reason
 * codes, messages, labels, names, accessions and SMILES are the producer's strings, passed on unchanged; the page words only the
 * fixed sentences and the few mappings below, each checked against the producer's vocabulary by `structureRoute.test.mjs`.
 */

const isObject = (value: unknown): value is Record<string, unknown> =>
  typeof value === 'object' && value !== null && !Array.isArray(value);

const finiteNumber = (value: unknown): number | null => (typeof value === 'number' && Number.isFinite(value) ? value : null);

const nonNegativeInteger = (value: unknown): number | null =>
  typeof value === 'number' && Number.isInteger(value) && value >= 0 ? value : null;

const stringList = (value: unknown): string[] =>
  Array.isArray(value) ? value.map(nonEmptyString).filter((entry): entry is string => entry !== null) : [];

/** Part of a protein that carries a route of its own: a fused PKS-NRPS has a `protein` route and an `nrps_module` one. */
export const CONTRIBUTION_PARTS: Readonly<Record<string, string>> = { protein: 'Protein', nrps_module: 'NRPS module' };

/** The words of `CoreIntegrity.flag` (decision D16: NRPS cores are `not_assessed`, a PKS core's flag comes from antiSMASH's active-site checks). */
export const INTEGRITY_WORDS: Readonly<Record<string, string>> = { passed: 'Passed', failed: 'Failed', not_assessed: 'Not assessed' };

export type ModuleAgreement = 'agree' | 'disagree' | 'one_source' | 'none';

/** Whether the two tools' A-T module counts of a core agree (`CoreModuleCounts.agree` is null unless both counts exist). */
export const AGREEMENT_WORDS: Readonly<Record<ModuleAgreement, string>> = {
  agree: 'the two counts agree',
  disagree: 'the two counts disagree',
  one_source: 'one tool counted',
  none: 'no count recorded',
};

export const NO_ROUTE_WORD = 'No route';

export interface CoreCall {
  tool: string;
  substrate: string;
  /** As the predictor gave it (antiSMASH's constant 1.0 and the Stachelhaus-NN similarity are not probabilities); null for MASPR. */
  confidence: number | null;
  rank: number | null;
  /** What `confidence` is, as a report written by T243 named it (`score_kind`: `vote_fraction` for PARAS); present only on such a call. */
  scoreKind?: string;
  /** What `confidence` is on every call of a report written since T453 (`none`, `match_rank`, `vote_fraction`, `interaction_probability`). */
  scoreType?: string;
  /** The plausibility marker (T453): true only when the call's record says the substrate is not met in fungi in the reference. */
  implausible?: boolean;
  /** The predictor's own next-ranked substrates (PARAS's top 5 after its call, T243); present only when the call records some. */
  alternatives?: { substrate: string; confidence: number | null; rank: number | null }[];
  /** How the call was joined to its domain when not by the domain's residues (T765), as recorded; present only on such a call. */
  joinMethod?: string;
}

/** One A (or AT) domain of the core and every predictor's call on it (`ADomainFeature.predictor_calls`, T227, decision D17). */
export interface CoreDomainCalls {
  domainId: string | null;
  domainType: string | null;
  /** The domain's headline call, as the record holds it; null when no predictor called it. */
  headline: string | null;
  headlineTool: string | null;
  calls: CoreCall[];
  /** What the selection says of the domain (T453): the called and the drawn substrate and the step's reason, in lines; empty for an AT domain and a report written before it. */
  selection: string[];
}

export interface CoreIntegrityView {
  /** The record's flag as it is; null when the record holds none or an unknown value. */
  flag: string | null;
  /** `Passed` / `Failed` / `Not assessed`, else `Not recorded`. */
  word: string;
  checks: { domainId: string | null; domain: string | null; findings: string[] }[];
}

export interface CoreView {
  /** Null for an entry that names no protein (never expected: shown as "No locus tag recorded"). */
  locusTag: string | null;
  /** The mapping's class that decided the core's route (`NRPS_MODULAR`, `PKS_HR` ...), as recorded; null for a core with no route. */
  canonicalClass: string | null;
  /** The core's own route; null = it takes none (a siderophore-pathway component, or a report written before T228). */
  route: StructureRoute | null;
  word: string;
  /** Other routes the protein adds to the locus (a fused PKS-NRPS adds its NRPS module as Partial), worded `NRPS module: Partial (PKS_NRPS_FUSED)`; [] when it adds one only. */
  alsoRoutes: string[];
  antismashModules: number | null;
  funbgcexModules: number | null;
  agreement: ModuleAgreement;
  /** antiSMASH's KS subtype, as it writes it (`Iterative-KS`); null for a core that is not a PKS and for a missing one. */
  ksSubtype: string | null;
  integrity: CoreIntegrityView;
  /** The reason that explains the core's route (the first that does, else the first listed); null when the core lists none. */
  deciding: RouteReason | null;
  reasons: RouteReason[];
  /** The tool labels that nominated the protein, as the tools wrote them. */
  sources: { tool: string; label: string; originalId: string | null }[];
  /** True when the producer left the core out of the cluster's roll-up (a tailoring or accessory class beside a scaffold-forming core). */
  leftOut: boolean;
  /** Gate G3 for an NRPS core: `signature` or `unknown`; null for any other core. */
  iterativeRisk: string | null;
  /** The predictors' calls on the core's own A / AT domains (`a_domains` of the record); [] when none was recorded for it. */
  domains: CoreDomainCalls[];
}

export type CoreEvidenceView =
  /** `cores` is absent: a report written before the Chemical Structure step recorded the evidence. Not the same as "no core". */
  | { state: 'not_recorded' }
  /** `cores` is `[]`: no routing tool named a core enzyme. */
  | { state: 'none' }
  | { state: 'rows'; rows: CoreView[] };

export const CORES_NOT_RECORDED =
  'Per-core evidence is not recorded: this report was written before the Chemical Structure step recorded it. Rerun the Chemical Structure step to record it.';
export const CORES_NONE = 'No routing tool (antiSMASH, FunBGCeX, f-BGM) named a core enzyme in this cluster.';

function coreDeciding(route: StructureRoute | null, reasons: RouteReason[]): RouteReason | null {
  if (reasons.length === 0) return null;
  if (route === null) return reasons[0];
  return reasons.find((reason) => explainsRoute(reason, route)) ?? reasons[0];
}

function moduleAgreement(antismash: number | null, funbgcex: number | null, agree: unknown): ModuleAgreement {
  if (agree === true) return 'agree';
  if (agree === false) return 'disagree';
  return (antismash === null) !== (funbgcex === null) ? 'one_source' : 'none';
}

function coreContributions(raw: unknown): { part: string; route: StructureRoute | null; canonicalClass: string | null }[] {
  if (!Array.isArray(raw)) return [];
  return raw.filter(isObject).map((c) => ({
    part: nonEmptyString(c.part) ?? 'protein',
    route: asRoute(c.structure_route),
    canonicalClass: nonEmptyString(c.canonical_class),
  }));
}

function coreDomainCalls(prediction: TierAStructurePrediction, locusTag: string | null): CoreDomainCalls[] {
  if (locusTag === null || !Array.isArray(prediction.a_domains)) return [];
  return (prediction.a_domains as unknown[])
    .filter(isObject)
    .filter((domain) => domain.locus_tag === locusTag)
    .map((domain) => ({
      domainId: nonEmptyString(domain.domain_id),
      domainType: nonEmptyString(domain.domain_type),
      headline: nonEmptyString(domain.predicted_substrate),
      headlineTool: nonEmptyString(domain.tool),
      calls: (Array.isArray(domain.predictor_calls) ? (domain.predictor_calls as unknown[]) : [])
        .filter(isObject)
        .map((call) => {
          const scoreKind = nonEmptyString(call.score_kind);
          const scoreType = nonEmptyString(call.score_type);
          const joinMethod = nonEmptyString(call.join_method);
          const alternatives = (Array.isArray(call.alternatives) ? (call.alternatives as unknown[]) : [])
            .filter(isObject)
            .map((alt) => ({
              substrate: nonEmptyString(alt.substrate) ?? '',
              confidence: finiteNumber(alt.confidence),
              rank: nonNegativeInteger(alt.rank),
            }))
            .filter((alt) => alt.substrate !== '');
          return {
            tool: nonEmptyString(call.tool) ?? '',
            substrate: nonEmptyString(call.substrate) ?? '',
            confidence: finiteNumber(call.confidence),
            rank: nonNegativeInteger(call.rank),
            // T243: only when the producer recorded them, so a call of the other predictors reads exactly as before
            ...(scoreKind !== null && scoreType === null ? { scoreKind } : {}),
            ...(scoreType !== null ? { scoreType } : {}),
            ...(call.implausible_for_taxon === true ? { implausible: true } : {}),
            ...(joinMethod !== null ? { joinMethod } : {}),
            ...(alternatives.length > 0 ? { alternatives } : {}),
          };
        })
        .filter((call) => call.tool !== '' && call.substrate !== ''),
      selection: selectionLines(domainSelection(domain)),
    }));
}

function coreView(prediction: TierAStructurePrediction, raw: Record<string, unknown>): CoreView {
  const locusTag = nonEmptyString(raw.locus_tag);
  const route = asRoute(raw.structure_route);
  const reasons = asReasons(raw.route_reasons);
  const counts = isObject(raw.module_counts) ? raw.module_counts : {};
  const antismashModules = nonNegativeInteger(counts.antismash);
  const funbgcexModules = nonNegativeInteger(counts.funbgcex);
  const integrity = isObject(raw.integrity) ? raw.integrity : {};
  const flag = nonEmptyString(integrity.flag);
  const contributions = coreContributions(raw.contributions);
  return {
    locusTag,
    canonicalClass: nonEmptyString(raw.canonical_class),
    route,
    word: route === null ? NO_ROUTE_WORD : ROUTE_WORDS[route],
    alsoRoutes:
      contributions.length > 1
        ? contributions.map(
            (c) =>
              `${CONTRIBUTION_PARTS[c.part] ?? c.part}: ${c.route === null ? NO_ROUTE_WORD : ROUTE_WORDS[c.route]}${c.canonicalClass ? ` (${c.canonicalClass})` : ''}`,
          )
        : [],
    antismashModules,
    funbgcexModules,
    agreement: moduleAgreement(antismashModules, funbgcexModules, counts.agree),
    ksSubtype: nonEmptyString(raw.ks_subtype),
    integrity: {
      flag,
      word: flag !== null && Object.prototype.hasOwnProperty.call(INTEGRITY_WORDS, flag) ? INTEGRITY_WORDS[flag] : 'Not recorded',
      checks: (Array.isArray(integrity.checks) ? (integrity.checks as unknown[]) : []).filter(isObject).map((check) => ({
        domainId: nonEmptyString(check.domain_id),
        domain: nonEmptyString(check.domain),
        findings: stringList(check.findings),
      })),
    },
    deciding: coreDeciding(route, reasons),
    reasons,
    sources: (Array.isArray(raw.source_labels) ? (raw.source_labels as unknown[]) : []).filter(isObject).map((label) => ({
      tool: nonEmptyString(label.tool) ?? '',
      label: nonEmptyString(label.label) ?? '',
      originalId: nonEmptyString(label.original_id),
    })),
    leftOut: reasons.some((reason) => reason.code === 'excluded_from_roll_up'),
    iterativeRisk: nonEmptyString(raw.iterative_risk),
    domains: coreDomainCalls(prediction, locusTag),
  };
}

/**
 * The cores of the cluster as the Chemical Structure tab's table shows them, in the order the record lists them. Null for no record and for a
 * record with no route (an older report).
 */
export function coreEvidence(prediction?: TierAStructurePrediction | null): CoreEvidenceView | null {
  if (!prediction || recordedRoute(prediction) === null) return null;
  const raw: unknown = prediction.cores;
  if (!Array.isArray(raw)) return { state: 'not_recorded' };
  const rows = raw.filter(isObject).map((entry) => coreView(prediction, entry));
  return rows.length === 0 ? { state: 'none' } : { state: 'rows', rows };
}

/** The cluster's reasons: the one that decided the route first, and every recorded reason in the recorded order. */
export interface LocusReasons {
  deciding: RouteReason | null;
  all: RouteReason[];
}

export function locusReasons(prediction?: TierAStructurePrediction | null): LocusReasons | null {
  if (!prediction || recordedRoute(prediction) === null) return null;
  return { deciding: decidingReason(prediction), all: asReasons(prediction.route_reasons) };
}

/** Said when the record lists no reason for its route: nothing is invented to fill the place. */
export const NO_REASON_RECORDED = 'The Chemical Structure step recorded no reason for this route.';

/** True when `reason` is the entry `deciding` names (the three fields and the message equal): marks it in the full list. */
export const isSameReason = (a: RouteReason | null, b: RouteReason | null): boolean =>
  a !== null && b !== null && reasonKey(a) === reasonKey(b);

/**
 * The Assembled cores of a cluster that is not Assembled and holds no structure (design 3.2, reading note 3): RAIChU runs only
 * when the locus route is Assembled (decided, item 5), so the structure of such a core is not predicted. Locus tags, in the
 * record's order; [] when there is no such core, or when the record holds a SMILES (then the claim would not stand).
 */
export function assembledCoresWithoutStructure(prediction?: TierAStructurePrediction | null): string[] {
  const route = recordedRoute(prediction);
  // a SMILES the record holds (a report between the routing's shadow phase and T233 kept the old gate's) makes the claim untrue
  if (!prediction || route === null || route === 'A_ASSEMBLE' || nonEmptyString(prediction.predicted_structure_smiles) !== null) return [];
  if (!Array.isArray(prediction.cores)) return [];
  return (prediction.cores as unknown[])
    .filter(isObject)
    .filter((core) => asRoute(core.structure_route) === 'A_ASSEMBLE')
    .map((core) => nonEmptyString(core.locus_tag) ?? 'a core with no locus tag');
}

export function assembledNoStructureNote(locusTags: readonly string[]): string {
  return `No structure is predicted for the ${ROUTE_WORDS.A_ASSEMBLE} ${locusTags.length === 1 ? 'core' : 'cores'} ${locusTags.join(', ')}: structure assembly runs only when the whole cluster is ${ROUTE_WORDS.A_ASSEMBLE}.`;
}

// --- the analog hit: the closest characterised cluster, by name only (D4) ------------------------------------------------------

/** The two sources of an analog hit (`AnalogHit.source`) and the number each one's `similarity` is (`similarity_basis`). */
export const ANALOG_SOURCE_WORDS: Readonly<Record<string, string>> = {
  mibig_knownclusterblast: 'MIBiG KnownClusterBlast',
  funbgcex_similar_bgc: 'FunBGCeX Similar BGC (FunBGCs database)',
};
export const ANALOG_BASIS_WORDS: Readonly<Record<string, string>> = {
  knownclusterblast_cluster_similarity: 'KnownClusterBlast cluster similarity',
  funbgcex_similarity_score: 'FunBGCeX similarity score',
};

export interface AnalogHitView {
  /** The source's name; an unknown source value is passed on as recorded. */
  source: string;
  accession: string | null;
  /** The compound name as the source writes it; null when it wrote none. */
  name: string | null;
  /** The MIBiG class (`terpene`, `NRPS:Type I`); null for a FunBGCs entry. */
  clusterType: string | null;
  /** The tool's number, unchanged (a KnownClusterBlast one with its `%`); null when the source has none. */
  similarity: string | null;
  /** Which number that is; the two sources' numbers are never compared. */
  basis: string | null;
}

export type AnalogHitsView =
  | { state: 'not_recorded' }
  | { state: 'none' }
  | { state: 'hits'; hits: AnalogHitView[] };

/** D4: a name, an accession and a similarity; no pipeline step reads a MIBiG structure (T597's compound table holds them; nothing reads it yet) and FunBGCs holds none. */
export const ANALOG_NO_STRUCTURE = 'No structure is recorded for it: an analog hit is a name, an accession and a similarity.';

export function analogHits(prediction?: TierAStructurePrediction | null): AnalogHitsView | null {
  if (!prediction || recordedRoute(prediction) === null) return null;
  const raw: unknown = prediction.analog_hit;
  if (!Array.isArray(raw)) return { state: 'not_recorded' };
  const hits = raw.filter(isObject).map((hit): AnalogHitView => {
    const source = nonEmptyString(hit.source);
    const basis = nonEmptyString(hit.similarity_basis);
    const similarity = finiteNumber(hit.similarity);
    return {
      source: source === null ? 'Source not recorded' : (ANALOG_SOURCE_WORDS[source] ?? source),
      accession: nonEmptyString(hit.accession),
      name: nonEmptyString(hit.name),
      clusterType: nonEmptyString(hit.cluster_type),
      similarity: similarity === null ? null : `${similarity}${basis === 'knownclusterblast_cluster_similarity' ? '%' : ''}`,
      basis: similarity === null ? null : basis === null ? 'basis not recorded' : (ANALOG_BASIS_WORDS[basis] ?? basis),
    };
  });
  return hits.length === 0 ? { state: 'none' } : { state: 'hits', hits };
}

// --- antiSMASH's core structure: a hint, never a prediction (D15) ----------------------------------------------------------------

/** The block's title: the card's own words. */
export const HINT_TITLE = "antiSMASH's core structure, assuming collinear assembly: not a prediction";
/** What the block says about the hint itself. */
export const HINT_MEANING =
  'antiSMASH chains the consensus substrate of every module of the region in the gene order it found, each module once, so it assumes the assembly line is collinear. FunSuite did not predict it.';
/** The browser draws no molecule and the report holds no drawing of a hint: it is shown as text (a report written before T245). */
export const HINT_NOT_DRAWN = 'Shown as text: the report holds no drawing of it, and the structure canvas draws FunSuite\'s own prediction only.';
/**
 * Since T245 the Chemical Structure step draws each hint with PIKAChU (`pikachu.general.svg_from_smiles`, upstream's call) and the report records the
 * drawing, which the server embeds: the block shows it under the block's own title, beside the SMILES as text, never on the canvas.
 */
export const HINT_DRAWN =
  "Drawn by PIKAChU in the Chemical Structure step from antiSMASH's SMILES, which is shown as text under each drawing; the structure canvas draws FunSuite's own prediction only.";
/** Under the drawing of a fragment: PIKAChU writes a wildcard atom as a `*` label. */
export const HINT_WILDCARD_KEY = 'Each * in the drawing is a wildcard atom: a module whose substrate no tool called.';
/**
 * A hint the Chemical Structure step recorded no drawing for (`svg: null`): PIKAChU could not draw it, and the record's Chemical Structure
 * warnings say why (T430: the sentence prints that warning, as written; a record without it says it gives no reason).
 */
export const hintDrawingNone = (reason: string | null): string =>
  `Not drawn: ${reason ?? NO_REASON_RECORDED_TEXT} The SMILES is shown as text.`;
const NO_REASON_RECORDED_TEXT = 'The record gives no reason.';
/** A drawing the record names and the server did not find beside the report. */
export const hintDrawingNotFound = (file: string): string =>
  `The drawing the Chemical Structure step recorded (${file}) is not beside the report, so the SMILES is shown as text.`;
/** The name of the scroll region that holds a drawing (T154: a figure kept at its own size scrolls sideways on a narrow screen). */
export const HINT_DRAWING_REGION = "Drawing of antiSMASH's core structure, not a prediction (scrolls sideways on a narrow screen)";

/** The consumers a hint is withheld from (`HintSmiles.withheld` keys) in the names the interface uses elsewhere. */
export const WITHHELD_CONSUMER_WORDS: Readonly<Record<string, string>> = {
  bgc_map: 'BGC-MAP',
  npclassifier: 'NP-Classifier',
  classyfire: 'ClassyFire',
  molecular_weight: 'PIKAChU mass',
  admet_ai: 'ADMET-AI',
  deeppk: 'Deep-PK',
};

/**
 * PIKAChU's drawing of a hint (T245), as the report and the server give it: `not_recorded` = a report written before T245 (no `svg`
 * field: the block reads exactly as it did), `none` = the Chemical Structure step recorded no drawing (`svg: null`), `not_found` = it names a file the
 * server did not embed, `drawn` = the drawing's markup (the file PIKAChU wrote, unchanged) and who drew it (`svg_method`).
 */
export type HintDrawingView =
  | { state: 'not_recorded' }
  | { state: 'none'; reason: string | null }
  | { state: 'not_found'; file: string }
  | { state: 'drawn'; file: string; markup: string; drawnBy: string | null };

export interface HintGroupView {
  smiles: string;
  /** antiSMASH's own polymer string, `(Phe - Ser) + (D-Trp)`. */
  polymer: string | null;
  region: string | null;
  /** The candidate clusters of the region that have this very structure (entries that repeat one structure are one group). */
  candidateClusters: number[];
  /** The genes in the order antiSMASH assumed. */
  ordering: string[];
  dockingUsed: boolean | null;
  /** FunSuite's wildcard check (T113): a `fragment` is not a whole compound; `unchecked` = the record holds no flag. */
  completeness: 'whole' | 'fragment' | 'unchecked';
  wildcardAtoms: number | null;
  completenessReason: string | null;
  /** The interface's names of the consumers the hint is withheld from, and the reasons recorded for it (once each). */
  withheldFrom: string[];
  withheldReasons: string[];
  method: string | null;
  /** PIKAChU's drawing of the SMILES, made by the Chemical Structure step (T245); never drawn here and never the structure canvas. */
  drawing: HintDrawingView;
}

export type HintView =
  | { state: 'not_recorded' }
  | { state: 'none' }
  /** `drawingsRecorded`: the report records drawings (written since T245): the block says they are drawn, else it says "Shown as text". */
  | { state: 'hints'; groups: HintGroupView[]; drawingsRecorded: boolean };

function hintDrawing(hint: Record<string, unknown>): HintDrawingView {
  if (!Object.prototype.hasOwnProperty.call(hint, 'svg')) return { state: 'not_recorded' };
  const file = nonEmptyString(hint.svg);
  if (file === null) return { state: 'none', reason: null };
  const markup = nonEmptyString(hint.svg_content);
  if (markup === null || !/^\s*<svg[\s>]/.test(markup)) return { state: 'not_found', file };
  return { state: 'drawn', file, markup, drawnBy: nonEmptyString(hint.svg_method) };
}

/**
 * The accessible name of a hint's drawing: what it is (antiSMASH's core structure, collinear assembly assumed), that it is not a
 * prediction, the SMILES it was drawn from and, for a fragment, how its wildcard atoms are drawn. The drawing's own atom labels are
 * not read out (the element is an image).
 */
export function hintDrawingName(group: HintGroupView): string {
  const fragment =
    group.completeness === 'fragment'
      ? group.wildcardAtoms !== null
        ? `; a fragment: ${group.wildcardAtoms} wildcard ${group.wildcardAtoms === 1 ? 'atom' : 'atoms'}, drawn as *`
        : '; a fragment: its wildcard atoms are drawn as *'
      : '';
  return `${HINT_TITLE}. Drawn by PIKAChU from the SMILES ${group.smiles}${fragment}.`;
}

function hintGroup(hint: Record<string, unknown>): HintGroupView | null {
  const smiles = nonEmptyString(hint.smiles);
  if (smiles === null) return null; // antiSMASH's empty prediction is no hint (the producer never records one)
  const completeness = isObject(hint.structure_completeness) ? hint.structure_completeness : {};
  const status = nonEmptyString(completeness.status);
  const withheld = isObject(hint.withheld) ? hint.withheld : {};
  const consumers = Object.keys(withheld);
  const candidate = nonNegativeInteger(hint.candidate_cluster);
  return {
    smiles,
    polymer: nonEmptyString(hint.polymer),
    region: nonEmptyString(hint.region),
    candidateClusters: candidate === null ? [] : [candidate],
    ordering: stringList(hint.ordering),
    dockingUsed: typeof hint.docking_used === 'boolean' ? hint.docking_used : null,
    completeness: status === 'partial' ? 'fragment' : status === 'complete' ? 'whole' : 'unchecked',
    wildcardAtoms: nonNegativeInteger(completeness.wildcard_atoms),
    completenessReason: status === 'partial' ? nonEmptyString(completeness.reason) : null,
    withheldFrom: consumers.map((consumer) => WITHHELD_CONSUMER_WORDS[consumer] ?? consumer),
    withheldReasons: [...new Set(consumers.map((consumer) => nonEmptyString(withheld[consumer])).filter((r): r is string => r !== null))],
    method: nonEmptyString(hint.method),
    drawing: hintDrawing(hint),
  };
}

/** Everything that tells one hint from another except its candidate cluster: the entries that agree on it are one group. */
const hintKey = (group: HintGroupView): string =>
  JSON.stringify([
    group.smiles,
    group.polymer,
    group.region,
    group.ordering,
    group.dockingUsed,
    group.completeness,
    group.wildcardAtoms,
    group.completenessReason,
    group.withheldFrom,
    group.withheldReasons,
    group.method,
    group.drawing,
  ]);

/**
 * antiSMASH's core structures of the cluster's region (`hint_smiles`), one group per distinct structure: the demo's BGC_007 has the
 * same structure for candidate clusters 4 and 5, which the group lists together. Nothing is drawn or computed from the SMILES here:
 * the drawing, where the report records one, is PIKAChU's, made by the Chemical Structure step (T245) and embedded by the server.
 */
export function hintSmiles(prediction?: TierAStructurePrediction | null): HintView | null {
  if (!prediction || recordedRoute(prediction) === null) return null;
  const raw: unknown = prediction.hint_smiles;
  if (!Array.isArray(raw)) return { state: 'not_recorded' };
  const groups: HintGroupView[] = [];
  const byKey = new Map<string, HintGroupView>();
  for (const entry of raw.filter(isObject)) {
    const group = hintGroup(entry);
    if (group === null) continue;
    const known = byKey.get(hintKey(group));
    if (known) known.candidateClusters.push(...group.candidateClusters);
    else {
      byKey.set(hintKey(group), group);
      groups.push(group);
    }
  }
  if (groups.length === 0) return { state: 'none' };
  // T430: a hint PIKAChU could not draw carries the warning that says so (`routing-evidence`: "the hint_smiles <SMILES> of <region> was not
  // drawn (<why>)", or the sample's "no hint_smiles could be drawn: <why>"), as recorded.
  const drawingProblems = problemsOfStages(prediction, 'routing-evidence').map((problem) => problem.message);
  for (const group of groups) {
    if (group.drawing.state !== 'none') continue;
    const messages = drawingProblems.filter((message) => message.includes(`hint_smiles ${group.smiles} `) || message.startsWith('no hint_smiles could be drawn'));
    group.drawing = { state: 'none', reason: messages.length > 0 ? messages.join('; ') : null };
  }
  return { state: 'hints', groups, drawingsRecorded: groups.some((group) => group.drawing.state !== 'not_recorded') };
}

// --- groups: the funnel's route strip and its filter ----------------------------------------------------------------------

/** Where one cluster stands: one of the six routes, or what an older / absent record leaves. */
export type RouteGroupId = StructureRoute | 'ROUTING_FAILED' | 'LEGACY_TIER_A' | 'LEGACY_BYPASSED' | 'NOT_RECORDED' | 'NO_CHEMICAL_STRUCTURE_RECORD';

export const LEGACY_GROUPS: readonly RouteGroupId[] = ['LEGACY_TIER_A', 'LEGACY_BYPASSED', 'NOT_RECORDED'];

export const GROUP_WORDS: Readonly<Record<RouteGroupId, string>> = {
  ...ROUTE_WORDS,
  ROUTING_FAILED: ROUTING_FAILED_WORD,
  LEGACY_TIER_A: 'Tier A (route not recorded)',
  LEGACY_BYPASSED: 'Bypassed (route not recorded)',
  NOT_RECORDED: 'Route not recorded',
  NO_CHEMICAL_STRUCTURE_RECORD: 'No Chemical Structure record',
};

export function routeGroupOf(bgc: Pick<ConsolidatedBGC, 'structure_prediction'>): RouteGroupId {
  const prediction = bgc.structure_prediction;
  if (!prediction) return 'NO_CHEMICAL_STRUCTURE_RECORD';
  const route = recordedRoute(prediction);
  if (route !== null) return route;
  if (routingFailed(prediction)) return 'ROUTING_FAILED';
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
  /** The six routes in the design's order, then the groups a failed routing (T430), an older or an absent record leaves that are not empty. */
  groups: RouteGroup[];
  /** True when at least one record carries its route (the six words are then all listed, with their zeros). */
  anyRouted: boolean;
  /** Records that carry no route although they exist (an older report): drives the one-line note. */
  unrouted: number;
  /** Clusters with no Chemical Structure record at all. */
  noRecord: number;
  total: number;
}

/**
 * The route of every cluster counted from its record. The Chemical Structure report's own `route_counts` is not part of the dataset the page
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
    ...((tally.get('ROUTING_FAILED') ?? 0) > 0 ? (['ROUTING_FAILED'] as RouteGroupId[]) : []),
    ...LEGACY_GROUPS.filter((id) => (tally.get(id) ?? 0) > 0),
    ...(tally.get('NO_CHEMICAL_STRUCTURE_RECORD') ? (['NO_CHEMICAL_STRUCTURE_RECORD'] as RouteGroupId[]) : []),
  ];
  const unrouted = LEGACY_GROUPS.reduce((sum, id) => sum + (tally.get(id) ?? 0), 0);
  return {
    groups: listed.map((id) => ({ id, word: GROUP_WORDS[id], count: tally.get(id) ?? 0 })),
    anyRouted,
    unrouted,
    noRecord: tally.get('NO_CHEMICAL_STRUCTURE_RECORD') ?? 0,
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
 * (an older report's old word, a cluster with no Chemical Structure record), where the gallery keeps its generic sentence.
 */
export function routeFilterEmptyNote(stage: string | null, count: number): string | null {
  const route = asRoute(routeFilterGroup(stage));
  if (route === null) return null;
  if (count === 0) return `No cluster of this dataset is ${ROUTE_WORDS[route]}.`;
  const subject = count === 1 ? '1 cluster is' : `${count} clusters are`;
  const why = noStructureReason(route);
  return `${subject} ${ROUTE_WORDS[route]} and ${count === 1 ? 'holds' : 'hold'} no structure${why ? ` (${why})` : ''}.`;
}
