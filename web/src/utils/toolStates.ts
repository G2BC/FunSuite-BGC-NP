/**
 * What a record, and a sample, say about each TOOL of a step (T429, decision 52: "when a tool as ClassyFire is not able to run, this
 * information must be shown in the web interface; do not show empty frontend components").
 *
 * A view never draws a result component with nothing in it. For every tool of the Chemical Classification and Bioactivity &
 * Properties steps it takes the state from the record and says three things: the tool's name, a state word and the reason the
 * producer recorded, in the record's own words (T125: nothing is inferred, no value is invented). A tool the record gives no reason
 * for says exactly that. This module is that state, pure (nothing is rendered here): `components/common/ToolStateNote.tsx` draws it.
 *
 * It composes the one-reader helpers and reads no record key of its own beyond the values a tool fills:
 * `serviceReasons.ts` (every `<tool>_error` / `<tool>_http_status`), `structureCompleteness.ts` (`metadata.withheld`), `chamois.ts`
 * and `deeppk.ts` (the opt-in tools' own five states), `bioactivityScores.ts`.
 *
 * States (the word is what the page prints):
 * - `answered`      Answered       the tool's value is in the record.
 * - `failed`        Failed         the run asked and the tool gave no answer; the reason is the tool's own message (HTTP status kept).
 * - `skipped`       Skipped        the run was told not to run the tool (`skipped (--skip-<tool> ...)`, the producer's own wording), or, for CHAMOIS,
 *                                  the BGC is one antiSMASH did not predict (`skipped (no antiSMASH region: ...)`, T631): no region to read.
 * - `withheld`      Not asked      the structure was not given to the tool on purpose (a partial structure, or a route with no
 *                                  structure): `metadata.withheld[<tool>]` names why. Not a failure of the tool.
 * - `not_requested` Not requested  an opt-in tool (CHAMOIS, Deep-PK) the run did not ask for. Not a failure: no component is drawn for it.
 * - `no_input`      No input       there is no predicted structure to give it, and the record names no other reason.
 * - `no_answer`     No answer      the tool should have answered and the record holds neither an answer nor a reason.
 * - `not_run`       Not run        the step wrote no record for this cluster (it has not run on the sample, or did not finish).
 * - `not_computed`  Not computed   no tool of FunSuite produces the value (`metadata.provenance[...] = not_computed`).
 *
 * T430 adds the Chemical Structure step (RAIChU, BGC-MAP, the A-domain predictors, the RiPP hunter, the structure routing and, opt-in, PARAS):
 * `structureToolState` at the end of this file. A tool that does not apply to a record (the RiPP hunter on a terpene) has NO state for it
 * (`null`), and is neither counted nor listed.
 */
import type { BioactivityProperties, ChemicalClassification, ConsolidatedBGC, TierAStructurePrediction } from '../types/bgc';
import { bioactivityScores } from './bioactivityScores.ts';
import { captainWords, type CaptainWords } from './captainOrientation.ts';
import { CHAMOIS_HOW_TO_ENABLE, chamoisState } from './chamois.ts';
import { DEEPPK_HOW_TO_ENABLE, deepPkState } from './deeppk.ts';
import { NO_SMILES_REASON, isSkippedReason, serviceReason } from './serviceReasons.ts';
import { withheldReason } from './structureCompleteness.ts';
import { problemsOfStages, routingFailureReason } from './chemicalStructureProblems.ts';
import { noEngineWords } from './chemicalStructureRecord.ts';
import { ROUTE_NOT_RECORDED_NOTE, isRippRecord, parasCalled, partialRouteReason, recordedRoute, routingFailed } from './structureRoute.ts';

export type ToolStateKind =
  | 'answered'
  | 'failed'
  | 'skipped'
  | 'withheld'
  | 'not_requested'
  | 'no_input'
  | 'no_answer'
  | 'not_run'
  | 'not_computed';

/** The state kinds in the order a page lists them: the ones a person has to act on first. */
export const TOOL_STATE_KINDS: readonly ToolStateKind[] = [
  'failed',
  'skipped',
  'no_answer',
  'withheld',
  'no_input',
  'not_run',
  'not_computed',
  'not_requested',
  'answered',
];

export const TOOL_STATE_WORDS: Readonly<Record<ToolStateKind, string>> = {
  answered: 'Answered',
  failed: 'Failed',
  skipped: 'Skipped',
  withheld: 'Not asked',
  not_requested: 'Not requested',
  no_input: 'No input',
  no_answer: 'No answer',
  not_run: 'Not run',
  not_computed: 'Not computed',
};

/** The sentence a state prints when the record gives no reason of its own (the producer recorded none: nothing is invented). */
export const NO_REASON_RECORDED = 'The record gives no reason.';
export const NOT_RUN_TEXT = 'The step wrote no record for this cluster: it has not run on this sample, or it did not finish.';
export const NO_INPUT_TEXT = 'No predicted structure, so there was nothing to give the tool.';

/** `provenance.bioactivity_scores = not_computed`: why the five propensity scores and the predicted targets are empty (T11). */
export const BIOACTIVITY_SCORES_NOT_COMPUTED_REASON = 'no bioactivity predictor is wired';
/** `provenance.scaffold_family = not_computed`: no tool produces it (`docs/chemical_classification.md`). */
export const SCAFFOLD_NOT_COMPUTED_REASON = 'no tool produces a scaffold family';

export type ClassificationToolId = 'npclassifier' | 'classyfire' | 'chamois' | 'mibig_class' | 'scaffold';
export type BioactivityToolId = 'pikachu' | 'admet_ai' | 'deeppk' | 'bioactivity_scores';
export type StructureToolId = 'structure_routing' | 'a_domain_calls' | 'raichu' | 'bgc_map' | 'ripp_hunter' | 'paras';
export type ToolId = ClassificationToolId | BioactivityToolId | StructureToolId;

/** The tools of each step, in the order a page lists them. */
export const CLASSIFICATION_TOOLS: readonly ClassificationToolId[] = ['npclassifier', 'classyfire', 'chamois', 'mibig_class', 'scaffold'];
export const BIOACTIVITY_TOOLS: readonly BioactivityToolId[] = ['pikachu', 'admet_ai', 'deeppk', 'bioactivity_scores'];

export const TOOL_LABELS: Readonly<Record<ToolId, string>> = {
  npclassifier: 'NP-Classifier',
  classyfire: 'ClassyFire',
  chamois: 'CHAMOIS',
  mibig_class: 'MIBiG biosynthetic class (BGC Mining hit)',
  scaffold: 'Structural scaffold topology',
  pikachu: 'PIKAChU (molecular weight)',
  admet_ai: 'ADMET-AI',
  deeppk: 'Deep-PK',
  bioactivity_scores: 'Bioactivity propensity scores and predicted targets',
  structure_routing: 'Structure routing',
  a_domain_calls: 'A-domain substrate predictors',
  raichu: 'RAIChU (structure assembly)',
  bgc_map: 'BGC-MAP (structure-to-BGC match)',
  ripp_hunter: 'RiPP precursor hunter',
  paras: 'PARAS (A-domain predictor)',
};

/** The tools a run asks for or turns off by choice (`--chamois`, `--deeppk`, `--no-paras`): their absence is a choice, never a failure. */
export const OPT_IN_TOOLS: ReadonlySet<ToolId> = new Set<ToolId>(['chamois', 'deeppk', 'paras']);

/**
 * The tools of `OPT_IN_TOOLS` that are ON by default (T453, board decision 56: PARAS): a run that left one out turned it off (`--no-paras`),
 * which is not "opt-in", so the page words it as turned off and never as "Not requested (opt-in)".
 */
export const DEFAULT_ON_TOOLS: ReadonlySet<ToolId> = new Set<ToolId>(['paras']);

/**
 * How a run has PARAS (T243; ON BY DEFAULT since T453, board decision 56), per execution path: the sentence the About page, the CLI help and
 * the config share. It says why a record can lack a PARAS call: the run turned PARAS off, or the report was written before T453, when PARAS
 * was opt-in.
 */
export const PARAS_HOW_TO_ENABLE =
  'run funsuite chemical-structure without --no-paras, leave chemical_structure.paras.enabled at its default (true) in the Snakemake config, or keep the PARAS box of the launcher ticked (PARAS is on by default: this run turned it off, or its report was written before PARAS became the default)';

/** How a run asks for an opt-in tool, per execution path (the one sentence the launcher, the CLI help and the config share). */
export const OPT_IN_HOW_TO: Readonly<Partial<Record<ToolId, string>>> = {
  chamois: CHAMOIS_HOW_TO_ENABLE,
  deeppk: DEEPPK_HOW_TO_ENABLE,
  paras: PARAS_HOW_TO_ENABLE,
};

export interface ToolState {
  tool: ToolId;
  label: string;
  kind: ToolStateKind;
  word: string;
  /** The producer's recorded reason, verbatim; `null` when the record gives none. */
  reason: string | null;
  /** The HTTP status of a failure, when the record has one. */
  httpStatus: number | null;
}

const state = (tool: ToolId, kind: ToolStateKind, reason: string | null = null, httpStatus: number | null = null): ToolState => ({
  tool,
  label: TOOL_LABELS[tool],
  kind,
  word: TOOL_STATE_WORDS[kind],
  reason,
  httpStatus,
});

const hasText = (value: unknown): boolean => typeof value === 'string' && value.trim() !== '';
const hasNumber = (value: unknown): boolean => typeof value === 'number' && Number.isFinite(value);

/** The state of a tool the record does not hold an answer of: a withheld reason, a recorded error, or neither. */
function missing(
  tool: ToolId,
  record: ChemicalClassification | BioactivityProperties,
  service: 'classyfire' | 'npclassifier' | 'molecular_weight' | 'admet_ai',
  withheldKey: 'classyfire' | 'npclassifier' | 'molecular_weight' | 'admet_ai' | null
): ToolState {
  const withheld = withheldKey ? withheldReason(record, withheldKey) : null;
  if (withheld) return state(tool, 'withheld', withheld);
  const reason = serviceReason(record, service);
  if (reason) {
    if (isSkippedReason(reason.message)) return state(tool, 'skipped', reason.message);
    if (reason.message === NO_SMILES_REASON) return state(tool, 'no_input', reason.message);
    return state(tool, 'failed', reason.message, reason.httpStatus);
  }
  return state(tool, 'no_answer');
}

/** The state of one Chemical Classification tool in one record (`null`: the step wrote no record for the cluster). */
export function classificationToolState(cc: ChemicalClassification | null | undefined, tool: ClassificationToolId): ToolState {
  if (!cc) return state(tool, 'not_run');
  switch (tool) {
    case 'classyfire': {
      const answered = [cc.classyfire_kingdom, cc.classyfire_superclass, cc.classyfire_class, cc.classyfire_subclass].some(hasText);
      return answered ? state(tool, 'answered') : missing(tool, cc, 'classyfire', 'classyfire');
    }
    case 'npclassifier': {
      const answered = [cc.npclassifier_pathway, cc.npclassifier_superclass, cc.npclassifier_class].some(hasText);
      return answered ? state(tool, 'answered') : missing(tool, cc, 'npclassifier', 'npclassifier');
    }
    case 'chamois': {
      const chamois = chamoisState(cc);
      if (!chamois || chamois.kind === 'unknown' || chamois.kind === 'no_answer') return state(tool, 'no_answer');
      if (chamois.kind === 'available') return state(tool, 'answered');
      if (chamois.kind === 'failed') return state(tool, 'failed', chamois.error);
      if (chamois.kind === 'skipped') return state(tool, 'skipped', chamois.reason);
      return state(tool, 'not_requested');
    }
    case 'mibig_class': {
      // The class of the BGC Mining MIBiG hit, copied verbatim; `metadata.mibig_chemical_class_reason` says why there is none (no hit, a
      // FunBGCeX hit that carries no class, a report that could not be read). Nothing is inferred when the record names no reason.
      if (hasText(cc.mibig_chemical_class)) return state(tool, 'answered');
      const why = (cc.metadata as Record<string, unknown> | undefined)?.mibig_chemical_class_reason;
      return hasText(why) ? state(tool, 'no_input', (why as string).trim()) : state(tool, 'no_answer');
    }
    case 'scaffold':
      return hasText(cc.scaffold_family) ? state(tool, 'answered') : state(tool, 'not_computed', SCAFFOLD_NOT_COMPUTED_REASON);
  }
}

/** The state of one Bioactivity & Properties tool in one record (`null`: the step wrote no record for the cluster). */
export function bioactivityToolState(bp: BioactivityProperties | null | undefined, tool: BioactivityToolId): ToolState {
  if (!bp) return state(tool, 'not_run');
  const noSmiles = !hasText(bp.predicted_structure_smiles);
  switch (tool) {
    case 'pikachu': {
      if (hasNumber(bp.molecular_weight)) return state(tool, 'answered');
      const absent = missing(tool, bp, 'molecular_weight', 'molecular_weight');
      return absent.kind === 'no_answer' && noSmiles ? state(tool, 'no_input') : absent;
    }
    case 'admet_ai': {
      const answered = [bp.logp, bp.tpsa, bp.hbd, bp.hba, bp.qed, bp.lipinski_violations].some(hasNumber);
      if (answered) return state(tool, 'answered');
      const absent = missing(tool, bp, 'admet_ai', 'admet_ai');
      return absent.kind === 'no_answer' && noSmiles ? state(tool, 'no_input') : absent;
    }
    case 'deeppk': {
      const deeppk = deepPkState(bp);
      if (!deeppk || deeppk.kind === 'unknown' || deeppk.kind === 'no_answer') return state(tool, 'no_answer');
      if (deeppk.kind === 'available') return state(tool, 'answered');
      if (deeppk.kind === 'withheld') return state(tool, 'withheld', deeppk.reason);
      if (deeppk.kind === 'failed') return state(tool, 'failed', deeppk.error);
      if (deeppk.kind === 'no_smiles') return state(tool, 'no_input');
      return state(tool, 'not_requested');
    }
    case 'bioactivity_scores':
      return bioactivityScores(bp) !== null ? state(tool, 'answered') : state(tool, 'not_computed', BIOACTIVITY_SCORES_NOT_COMPUTED_REASON);
  }
}

export type ToolStep = 'chemical_classification' | 'bioactivity_properties' | 'chemical_structure';

/** The tools of a step, in order. */
export const stepTools = (step: ToolStep): readonly ToolId[] =>
  step === 'chemical_classification' ? CLASSIFICATION_TOOLS : step === 'chemical_structure' ? STRUCTURE_TOOLS : BIOACTIVITY_TOOLS;

/** The state of every tool of a step in one BGC's record. */
export function bgcToolStates(bgc: Pick<ConsolidatedBGC, 'chemical_classification' | 'bioactivity_properties' | 'structure_prediction'>, step: ToolStep): ToolState[] {
  if (step === 'chemical_structure') return chemicalStructureToolStates(bgc.structure_prediction);
  return step === 'chemical_classification'
    ? CLASSIFICATION_TOOLS.map((tool) => classificationToolState(bgc.chemical_classification, tool))
    : BIOACTIVITY_TOOLS.map((tool) => bioactivityToolState(bgc.bioactivity_properties, tool));
}

/** What a view says about a state: the recorded reason, or the sentence for the state when the record gives none. */
export function stateText(s: Pick<ToolState, 'kind' | 'reason'>): string | null {
  if (s.reason) return s.reason;
  switch (s.kind) {
    case 'answered':
      return null;
    case 'not_run':
      return NOT_RUN_TEXT;
    case 'no_input':
      return NO_INPUT_TEXT;
    case 'not_requested':
      return null;
    default:
      return NO_REASON_RECORDED;
  }
}

/** The states of the tools that have NO answer for the cluster and are not an opt-in the run left out: what the tab lists. */
export const unansweredStates = (states: readonly ToolState[]): ToolState[] =>
  states
    .filter((s) => s.kind !== 'answered' && s.kind !== 'not_requested')
    .sort((a, b) => TOOL_STATE_KINDS.indexOf(a.kind) - TOOL_STATE_KINDS.indexOf(b.kind));

/** The opt-in tools the run did not ask for: one plain line, never a component. */
export const notRequestedOptIns = (states: readonly ToolState[]): ToolState[] => states.filter((s) => s.kind === 'not_requested');

// ---------------------------------------------------------------------------------------------------------------------
// The sample level: one statement per tool for the whole page
// ---------------------------------------------------------------------------------------------------------------------

/** One recorded reason and the clusters whose record says it. */
export interface ToolReason {
  reason: string | null;
  httpStatus: number | null;
  bgcIds: string[];
}

export interface ToolStateGroup {
  kind: ToolStateKind;
  /** The distinct recorded reasons of this state: one for a failure or a skip (each is said), the several of a by-design state folded together. */
  reasons: ToolReason[];
  /** Every cluster of the group, in dataset order. */
  bgcIds: string[];
}

/** The states a tool is in on purpose or by what the data holds, not by what went wrong: their reasons are folded into one group per state. */
const BY_DESIGN: ReadonlySet<ToolStateKind> = new Set<ToolStateKind>(['withheld', 'no_input', 'not_computed']);

export interface ToolSummary {
  tool: ToolId;
  label: string;
  /** How many clusters were read. */
  total: number;
  counts: Record<ToolStateKind, number>;
  /** The clusters the tool was meant to answer: answered, failed, skipped or no answer (not those it was not asked, an opt-out or unavailable). */
  asked: number;
  /** One group per state that is not an answer, the kinds in `TOOL_STATE_KINDS` order. */
  groups: ToolStateGroup[];
  /** `partial`: it answered for some of the clusters it was asked about and not for the others. */
  overall: ToolStateKind | 'partial';
}

const emptyCounts = (): Record<ToolStateKind, number> => ({
  answered: 0,
  failed: 0,
  skipped: 0,
  withheld: 0,
  not_requested: 0,
  no_input: 0,
  no_answer: 0,
  not_run: 0,
  not_computed: 0,
});

/** The sample's statement for one tool, from the state of the tool in each cluster (`states[i]` belongs to `bgcIds[i]`). */
export function summarizeTool(tool: ToolId, states: readonly ToolState[], bgcIds: readonly string[]): ToolSummary {
  const counts = emptyCounts();
  const byKey = new Map<string, { kind: ToolStateKind; reason: ToolReason }>();
  states.forEach((s, index) => {
    counts[s.kind] += 1;
    if (s.kind === 'answered') return;
    const key = `${s.kind}\u0000${s.reason ?? ''}\u0000${s.httpStatus ?? ''}`;
    const entry = byKey.get(key) ?? { kind: s.kind, reason: { reason: s.reason, httpStatus: s.httpStatus, bgcIds: [] } };
    entry.reason.bgcIds.push(bgcIds[index] ?? '');
    byKey.set(key, entry);
  });
  const groups: ToolStateGroup[] = [];
  for (const { kind, reason } of byKey.values()) {
    const folded = BY_DESIGN.has(kind) ? groups.find((g) => g.kind === kind) : undefined;
    if (folded) {
      folded.reasons.push(reason);
      folded.bgcIds.push(...reason.bgcIds);
    } else {
      groups.push({ kind, reasons: [reason], bgcIds: [...reason.bgcIds] });
    }
  }
  groups.sort((a, b) => TOOL_STATE_KINDS.indexOf(a.kind) - TOOL_STATE_KINDS.indexOf(b.kind));
  const asked = counts.answered + counts.failed + counts.skipped + counts.no_answer;
  let overall: ToolSummary['overall'];
  if (counts.answered > 0 && counts.answered === asked) overall = 'answered';
  else if (counts.answered > 0) overall = 'partial';
  else overall = TOOL_STATE_KINDS.find((kind) => counts[kind] > 0) ?? 'not_run';
  return { tool, label: TOOL_LABELS[tool], total: states.length, counts, asked, groups, overall };
}

/** The statement for every tool of a step over a set of clusters. */
export function summarizeStep(bgcs: ReadonlyArray<Pick<ConsolidatedBGC, 'consolidated_id' | 'chemical_classification' | 'bioactivity_properties' | 'structure_prediction'>>, step: ToolStep): ToolSummary[] {
  const ids = bgcs.map((b) => b.consolidated_id);
  if (step === 'chemical_structure') return summarizeChemicalStructure(bgcs);
  return stepTools(step).map((tool) =>
    summarizeTool(
      tool,
      bgcs.map((bgc) => (step === 'chemical_classification' ? classificationToolState(bgc.chemical_classification, tool as ClassificationToolId) : bioactivityToolState(bgc.bioactivity_properties, tool as BioactivityToolId))),
      ids
    )
  );
}

/** The word of a summary: its state's word, or `Partly answered`. */
export const summaryWord = (summary: Pick<ToolSummary, 'overall'>): string =>
  summary.overall === 'partial' ? 'Partly answered' : TOOL_STATE_WORDS[summary.overall];

/** Did the tool answer for at least one cluster (so its chart, column or card has something to show)? */
export const hasAnyAnswer = (summary: Pick<ToolSummary, 'counts'>): boolean => summary.counts.answered > 0;

/** Every cluster's record of the step is missing: the step has no results for the sample. */
export const stepNotRun = (summaries: readonly ToolSummary[]): boolean =>
  summaries.length > 0 && summaries.every((s) => s.total > 0 && s.counts.not_run === s.total);

/** The id a page row of a tool carries, which a cell that prints only the state word points to (`aria-describedby`). */
export const toolRowId = (step: ToolStep, tool: ToolId): string => `tool-state-${step.replace(/_/g, '-')}-${tool.replace(/_/g, '-')}`;

// ---------------------------------------------------------------------------------------------------------------------
// The Chemical Structure step (T430, decision 52)
// ---------------------------------------------------------------------------------------------------------------------

/** The Chemical Structure tools in the order a page lists them. */
export const STRUCTURE_TOOLS: readonly StructureToolId[] = ['structure_routing', 'a_domain_calls', 'raichu', 'bgc_map', 'ripp_hunter', 'paras'];

/** Sentence for an A_ASSEMBLE or Partial record with no A or AT domain: the record's own statement, not a finding about the enzymes. */
export const NO_DOMAINS_RECORDED = 'The Chemical Structure step recorded no adenylation (A) or acyltransferase (AT) domain for this cluster.';
/** The RiPP hunter ran, read the region and recorded no core-peptide candidate (`raichu_details` holds none and `ripp_hunter_method` is set). */
export const RIPP_NO_CANDIDATE = 'The precursor hunter ran and recorded no core-peptide candidate for this cluster.';

const nonEmpty = (value: unknown): string | null => (typeof value === 'string' && value.trim() !== '' ? value.trim() : null);

/** A `<tool>_error` of the Chemical Structure record as a state: `skipped (...)` is a skip, anything else the tool's own failure message. */
function recordedMiss(tool: StructureToolId, sp: TierAStructurePrediction, service: 'bgc_map' | 'raichu' | 'ripp_hunter'): ToolState | null {
  const reason = serviceReason(sp, service);
  if (!reason) return null;
  return isSkippedReason(reason.message) ? state(tool, 'skipped', reason.message) : state(tool, 'failed', reason.message, reason.httpStatus);
}

/** Why a record whose route holds no structure engine has no output of the engines: the route's own words (null when the route does not say). */
function engineReason(sp: TierAStructurePrediction): string | null {
  const noEngine = noEngineWords(sp);
  return noEngine ? noEngine.engines : partialRouteReason(sp);
}

const hasSmiles = (sp: TierAStructurePrediction): boolean => nonEmpty(sp.predicted_structure_smiles) !== null;

/**
 * The state of one Chemical Structure tool in one record. `null`: the tool does not apply to this record (the RiPP hunter on a record
 * that is not a RiPP, PARAS where no A domain was read), so it is neither counted nor listed; `not_run`: the step wrote no record for the
 * cluster. Everything else is read from the record: the route (`structureRoute.ts`, the one reader), `metadata.<tool>_error`
 * (`serviceReasons.ts`), `metadata.withheld` (`structureCompleteness.ts`) and the warnings (`chemicalStructureProblems.ts`); a record that gives
 * no reason says so, and a route's reason is its own words (`NO_STRUCTURE_WHY`, "the Class only route runs no structure engine").
 */
export function structureToolState(sp: TierAStructurePrediction | null | undefined, tool: StructureToolId): ToolState | null {
  if (!sp) return tool === 'ripp_hunter' || tool === 'paras' ? null : state(tool, 'not_run');
  const route = recordedRoute(sp);
  switch (tool) {
    case 'structure_routing': {
      if (route !== null) return state(tool, 'answered');
      const failure = routingFailureReason(sp);
      return failure !== null ? state(tool, 'failed', failure) : state(tool, 'no_answer', ROUTE_NOT_RECORDED_NOTE);
    }
    case 'a_domain_calls': {
      if ((sp.a_domains ?? []).length > 0) return state(tool, 'answered');
      const why = engineReason(sp);
      if (noEngineWords(sp)) return state(tool, 'withheld', why);
      return isRippRecord(sp) ? null : state(tool, 'no_answer', NO_DOMAINS_RECORDED);
    }
    case 'raichu': {
      if (hasSmiles(sp)) return state(tool, 'answered');
      const why = engineReason(sp);
      if (why !== null) return state(tool, 'withheld', why);
      return (
        recordedMiss(tool, sp, 'raichu') ??
        (problemsOfStages(sp, 'raichu-structure', 'raichu-region').length > 0
          ? state(tool, 'failed', problemsOfStages(sp, 'raichu-structure', 'raichu-region').map((p) => p.message).join('; '))
          : state(tool, 'no_answer'))
      );
    }
    case 'bgc_map': {
      if (typeof sp.bgc_map_match_score === 'number' && Number.isFinite(sp.bgc_map_match_score)) return state(tool, 'answered');
      const partial = withheldReason(sp, 'bgc_map');
      if (partial) return state(tool, 'withheld', partial);
      const why = engineReason(sp);
      if (why !== null) return state(tool, 'withheld', why);
      // A run told to skip BGC-MAP records it on the record BGC-MAP would have scored, whether or not RAIChU gave it a structure.
      const miss = recordedMiss(tool, sp, 'bgc_map');
      if (miss && miss.kind === 'skipped') return miss;
      if (!hasSmiles(sp)) return state(tool, 'no_input');
      return miss ?? state(tool, 'no_answer');
    }
    case 'ripp_hunter': {
      // the hunter is planned by the route: a record whose route could not be computed planned nothing (the older-report rule of
      // `isRippRecord` would otherwise read its class)
      if (routingFailed(sp) || !isRippRecord(sp)) return null;
      if (nonEmpty(sp.raichu_details?.core_peptide) || nonEmpty(sp.raichu_details?.full_precursor)) return state(tool, 'answered');
      const miss = recordedMiss(tool, sp, 'ripp_hunter');
      if (miss) return miss;
      const readError = nonEmpty(sp.raichu_details?.error);
      if (readError && sp.raichu_details?.source_mode === 'none') return state(tool, 'failed', readError);
      return nonEmpty(sp.metadata?.ripp_hunter_method) === 'not_computed' ? state(tool, 'no_answer') : state(tool, 'no_answer', RIPP_NO_CANDIDATE);
    }
    case 'paras': {
      if (sp.metadata?.paras_requested !== true) return state(tool, 'not_requested');
      if (parasCalled(sp)) return state(tool, 'answered');
      if (!(sp.a_domains ?? []).some((domain) => domain.domain_type === 'A')) return null;
      const problems = problemsOfStages(sp, 'paras').map((problem) => problem.message);
      return problems.length > 0 ? state(tool, 'failed', problems.join('; ')) : state(tool, 'no_answer');
    }
  }
}

/** The states of the Chemical Structure tools in one record, those that apply to it (see `structureToolState`). */
export function chemicalStructureToolStates(sp: TierAStructurePrediction | null | undefined): ToolState[] {
  return STRUCTURE_TOOLS.map((tool) => structureToolState(sp, tool)).filter((s): s is ToolState => s !== null);
}

/** The sample's statement per Chemical Structure tool; a tool that applies to no cluster is not listed. */
export function summarizeChemicalStructure(bgcs: ReadonlyArray<Pick<ConsolidatedBGC, 'consolidated_id' | 'structure_prediction'>>): ToolSummary[] {
  return STRUCTURE_TOOLS.flatMap((tool) => {
    const states: ToolState[] = [];
    const ids: string[] = [];
    for (const bgc of bgcs) {
      const s = structureToolState(bgc.structure_prediction, tool);
      if (s === null) continue;
      states.push(s);
      ids.push(bgc.consolidated_id);
    }
    return states.length > 0 ? [summarizeTool(tool, states, ids)] : [];
  });
}

/** One row of a tab's list when several tools share the same state and reason (T430): the tools named together, the reason said once. */
export interface StateGroupRow {
  tools: ToolId[];
  label: string;
  kind: ToolStateKind;
  word: string;
  reason: string | null;
  httpStatus: number | null;
}

/** Group the rows of a list that share a state word, a reason and an HTTP status, in the order of their first member. */
export function groupSameStates(rows: readonly ToolState[]): StateGroupRow[] {
  const groups: StateGroupRow[] = [];
  for (const row of rows) {
    const same = groups.find((g) => g.kind === row.kind && g.reason === row.reason && g.httpStatus === row.httpStatus);
    if (same) {
      same.tools.push(row.tool);
      same.label = `${same.label}, ${row.label}`;
    } else {
      groups.push({ tools: [row.tool], label: row.label, kind: row.kind, word: row.word, reason: row.reason, httpStatus: row.httpStatus });
    }
  }
  return groups;
}

// ---------------------------------------------------------------------------------------------------------------------
// BGC Mining (T431, decision 52)
// ---------------------------------------------------------------------------------------------------------------------
// What the loaded DATASET says about each BGC Mining tool: the nine tools of the step in one list, each in one of seven states, with the
// reason the producer recorded (T125: nothing is inferred; a state with no recorded reason says so). The sources, in order of what they
// are worth: `metadata.tool_runs` and `tools_detected` (the six mining tools and CoreFinder: what each parser found), `metadata.bigscape`,
// `metadata.mibig_blast` and `metadata.corefinder` (the consolidation's own records of the three things it runs), `starfish_captains`,
// and, for a web job only, `metadata.parameters.bgc_mining` (what the job asked for: the one record that separates "not requested"
// from "requested and absent"). A report that holds none of them says "the report does not record it": a tool's absence from
// `tools_detected` alone is never read as "not run".
//
// The imports sit here, beside the section they serve, and are hoisted by the language.
import type { ConsolidatedSampleReport } from '../types/bgc';
import { readBigscapeMetadata, bigscapeCutoff, referenceRunSummary, singleGenomeRun } from './bigscapeNetwork.ts';
import { formatToolDisplayName } from './colorScales.ts';
import { evidenceToolNames } from './detectorTools.ts';
import { mibigHitOf } from './funbgcs.ts';
import type { MibigSearchContext } from './knownCluster.ts';
import { readToolRuns } from './toolRuns.ts';

export type MiningToolId = 'antismash' | 'funbgcex' | 'fbgm' | 'cassis' | 'icsbgc' | 'starfish' | 'corefinder' | 'mibig_blast' | 'bigscape';

/** The mining tools that call BGCs or locate candidate captains: what the launcher's tool cards select, in the launcher's order. */
export const MINING_PRODUCERS: readonly MiningToolId[] = ['antismash', 'funbgcex', 'fbgm', 'cassis', 'icsbgc', 'starfish'];
/** Every BGC Mining tool of a dataset, in the order a page lists them: the callers, CoreFinder (annotates), the MIBiG search, BiG-SCAPE. */
export const MINING_TOOLS: readonly MiningToolId[] = [...MINING_PRODUCERS, 'corefinder', 'mibig_blast', 'bigscape'];

/** The label of each tool: the producers' names are the ones `formatToolDisplayName` gives their parser's `tool_name`. */
export const MINING_TOOL_LABELS: Readonly<Record<MiningToolId, string>> = {
  antismash: 'antiSMASH',
  funbgcex: 'FunBGCeX',
  fbgm: 'f-BGM',
  cassis: 'CASSIS',
  icsbgc: 'ICSBGC',
  starfish: 'starfish',
  corefinder: 'CoreFinder',
  mibig_blast: 'MIBiG search',
  bigscape: 'BiG-SCAPE',
};

/**
 * - `ran`           the dataset records the tool's output (or the consolidation's record of the search / run says it completed).
 * - `ran_empty`     it ran and called nothing (a caller with 0 predictions; starfish with no candidate captain).
 * - `failed`        the consolidation recorded a failure (`metadata.corefinder.status = failed`); BGC Mining otherwise stops on a failure.
 * - `skipped`       the run was told not to run it, or had nothing to run it on: the record's own reason.
 * - `not_found`     the job asked for it and the report holds nothing of it (only a web job can say so).
 * - `not_requested` the job's parameters do not ask for it (only a web job can say so). An opt-in choice, never a failure.
 * - `not_in_report` the report holds nothing of it and does not record whether the run asked: the three states above cannot be told apart.
 */
export type MiningStateKind = 'ran' | 'ran_empty' | 'failed' | 'skipped' | 'not_found' | 'not_requested' | 'not_in_report';

export const MINING_STATE_WORDS: Readonly<Record<MiningStateKind, string>> = {
  ran: 'Ran',
  ran_empty: 'Ran, called nothing',
  failed: 'Failed',
  skipped: 'Skipped',
  not_found: 'No output',
  not_requested: 'Not requested',
  not_in_report: 'Not in this report',
};

/** The kinds in the order a page lists them: what needs attention first. */
export const MINING_STATE_ORDER: readonly MiningStateKind[] = ['failed', 'not_found', 'skipped', 'ran_empty', 'ran', 'not_requested', 'not_in_report'];

/** A mining state drawn with the chip of the nearest Chemical Classification state (`ToolStateChip` takes a `ToolStateKind`). */
export const MINING_CHIP_TONE: Readonly<Record<MiningStateKind, ToolStateKind>> = {
  ran: 'answered',
  ran_empty: 'skipped',
  failed: 'failed',
  skipped: 'skipped',
  not_found: 'no_answer',
  not_requested: 'not_requested',
  not_in_report: 'not_computed',
};

export interface MiningToolState {
  tool: MiningToolId;
  label: string;
  kind: MiningStateKind;
  word: string;
  /** What the dataset records it produced, in a few words ("6 predictions", "3 candidate captains"); null when it records none. */
  produced: string | null;
  /** The producer's recorded reason or sentence, verbatim, or the sentence for a state the record cannot explain; null for a plain run. */
  reason: string | null;
  /** The notes the run recorded (`metadata.tool_runs[tool].notes`), verbatim. */
  notes: string[];
}

export const MINING_NOT_REQUESTED_TEXT = "This job's parameters do not ask for it.";
export const MINING_NOT_IN_REPORT_TEXT = 'The report does not record whether the run asked for it.';
export const MINING_NOT_FOUND_TEXT = 'The job asked for it, but the report holds no output of it.';

const isObject = (value: unknown): value is Record<string, unknown> => typeof value === 'object' && value !== null && !Array.isArray(value);
const plural = (n: number, one: string, many: string): string => `${n} ${n === 1 ? one : many}`;

/** `metadata.parameters.bgc_mining` of a web job's report (T126); `null` for every other path and for a report written before T126. */
function jobMining(report: Pick<ConsolidatedSampleReport, 'metadata'>): Record<string, unknown> | null {
  const parameters: unknown = report.metadata?.parameters;
  const mining = isObject(parameters) ? parameters.bgc_mining : null;
  return isObject(mining) ? mining : null;
}

/** The labels of the mining tools the job asked for (`parameters.bgc_mining.mining_tools`), or `null` when the report records no job. */
function requestedProducers(report: Pick<ConsolidatedSampleReport, 'metadata'>): Set<string> | null {
  const list = jobMining(report)?.mining_tools;
  if (!Array.isArray(list)) return null;
  return new Set(list.filter((name): name is string => typeof name === 'string').map(formatToolDisplayName));
}

/** `parameters.bgc_mining.<stage>.run`: whether a web job asked for the MIBiG search, BiG-SCAPE or CoreFinder; `null` when the report records no job. */
function jobRuns(report: Pick<ConsolidatedSampleReport, 'metadata'>, stage: 'mibig_blast' | 'bigscape' | 'corefinder'): boolean | null {
  const section = jobMining(report)?.[stage];
  return isObject(section) && typeof section.run === 'boolean' ? section.run : null;
}

const mining = (
  tool: MiningToolId,
  kind: MiningStateKind,
  detail: { produced?: string | null; reason?: string | null; notes?: string[] } = {}
): MiningToolState => ({
  tool,
  label: MINING_TOOL_LABELS[tool],
  kind,
  word: MINING_STATE_WORDS[kind],
  produced: detail.produced ?? null,
  reason: detail.reason ?? null,
  notes: detail.notes ?? [],
});

const trimmed = (value: unknown): string | null => (typeof value === 'string' && value.trim() !== '' ? value.trim() : null);

/** What a producer absent from the report is: the web job's parameters decide between asked and not asked; a report with none says it cannot tell. */
function absentProducer(report: Pick<ConsolidatedSampleReport, 'metadata'>, tool: MiningToolId): MiningToolState {
  const requested = requestedProducers(report);
  if (requested === null) return mining(tool, 'not_in_report', { reason: MINING_NOT_IN_REPORT_TEXT });
  return requested.has(MINING_TOOL_LABELS[tool])
    ? mining(tool, 'not_found', { reason: MINING_NOT_FOUND_TEXT })
    : mining(tool, 'not_requested', { reason: MINING_NOT_REQUESTED_TEXT });
}

// --- starfish: the one mining tool whose result is not a BGC, read by four views (tile, chart, cells, tracks) ----------------------

export type StarfishRunState = 'captains' | 'no_captains' | 'not_recorded' | 'not_requested' | 'not_found' | 'not_in_report';

/**
 * What the report says about starfish: it found captains, ran and found none, ran in a report consolidated before captains were recorded,
 * or is not in it (and, when the report is a web job's, whether the job asked for it). It replaces the `starfishRunState` that read
 * "not run" from the tool's absence from `tools_detected` alone (T431).
 */
export function starfishRunState(report: Pick<ConsolidatedSampleReport, 'tools_detected' | 'starfish_captains' | 'metadata'>): StarfishRunState {
  const ran = (report.tools_detected ?? []).some((tool) => tool.toLowerCase() === 'starfish');
  if (report.starfish_captains === undefined) {
    if (ran) return 'not_recorded';
  } else if (report.starfish_captains.length > 0) {
    return 'captains';
  } else if (ran) {
    return 'no_captains';
  }
  const requested = requestedProducers(report);
  if (requested === null) return 'not_in_report';
  return requested.has(MINING_TOOL_LABELS.starfish) ? 'not_found' : 'not_requested';
}

/**
 * The sentence a view prints in place of what starfish did not give (the recorded situation in words; nothing about the genome is claimed), in the dataset's words for a starfish
 * YR call (T634, `utils/captainOrientation.ts` `captainWords(report)`: `captain` on a Starship sequence, `candidate captain` on a whole genome).
 */
export const starfishRunStateText = (state: Exclude<StarfishRunState, 'captains'>, words: CaptainWords): string =>
  ({
    not_recorded: `starfish ran, but this report was consolidated before FunSuite recorded ${words.plural}. Re-run consolidation to show them.`,
    no_captains: `starfish found no ${words.singular} in this ${words.starship ? 'sequence' : 'genome'}.`,
    not_requested: "starfish was not asked for: this job's parameters do not list it among the mining tools.",
    not_found: 'This job asked for starfish, but the report holds no output of it.',
    not_in_report: 'starfish is not in this report, and the report does not record whether the run asked for it.',
  })[state];

/** The same sentences in the words of a whole genome (`candidate captain`): what a view that does not know the input prints; `captainWords.test.mjs` keeps it equal to `starfishRunStateText`. */
export const STARFISH_RUN_STATE_TEXT: Readonly<Record<Exclude<StarfishRunState, 'captains'>, string>> = {
  not_recorded: 'starfish ran, but this report was consolidated before FunSuite recorded candidate captains. Re-run consolidation to show them.',
  no_captains: 'starfish found no candidate captain in this genome.',
  not_requested: "starfish was not asked for: this job's parameters do not list it among the mining tools.",
  not_found: 'This job asked for starfish, but the report holds no output of it.',
  not_in_report: 'starfish is not in this report, and the report does not record whether the run asked for it.',
};

/** The few words a table cell prints for each of those states (the sentence is its title), in the dataset's words for a starfish YR call (T634). */
export const starfishCellWord = (state: Exclude<StarfishRunState, 'captains'>, words: CaptainWords): string =>
  ({
    not_recorded: 'Captains not recorded',
    no_captains: `No ${words.singular}`,
    not_requested: 'Not requested',
    not_found: 'No starfish output',
    not_in_report: 'Not in this report',
  })[state];

/** The same words for a whole genome. */
export const STARFISH_CELL_WORDS: Readonly<Record<Exclude<StarfishRunState, 'captains'>, string>> = {
  not_recorded: 'Captains not recorded',
  no_captains: 'No candidate captain',
  not_requested: 'Not requested',
  not_found: 'No starfish output',
  not_in_report: 'Not in this report',
};

/** True when starfish ran for the report (a tile, a chart, a column or a track of it has something to say). */
export const starfishRan = (state: StarfishRunState): boolean => state === 'captains' || state === 'no_captains' || state === 'not_recorded';

// --- the nine tools -----------------------------------------------------------------------------------------------------------------

function producerState(report: ConsolidatedSampleReport, tool: MiningToolId): MiningToolState {
  const label = MINING_TOOL_LABELS[tool];
  const runs = readToolRuns(report);
  const key = Object.keys(runs).find((name) => formatToolDisplayName(name) === label);
  const detected = (report.tools_detected ?? []).some((name) => formatToolDisplayName(name) === label);
  const notes = key ? runs[key].notes : [];
  if (tool === 'starfish') {
    const state = starfishRunState(report);
    const captains = report.starfish_captains?.length ?? 0;
    const words = captainWords(report);
    if (state === 'captains') return mining(tool, 'ran', { produced: plural(captains, words.singular, words.plural), notes });
    if (state === 'no_captains') return mining(tool, 'ran_empty', { produced: `no ${words.singular}`, notes });
    if (state === 'not_recorded') return mining(tool, 'ran', { reason: starfishRunStateText('not_recorded', words), notes });
    return absentProducer(report, tool);
  }
  if (!detected && !key) return absentProducer(report, tool);
  const predictions = key ? runs[key].predictions : null;
  if (predictions === null) return mining(tool, 'ran', { notes });
  return predictions === 0
    ? mining(tool, 'ran_empty', { produced: '0 predictions', notes })
    : mining(tool, 'ran', { produced: plural(predictions, 'prediction', 'predictions'), notes });
}

function corefinderState(report: ConsolidatedSampleReport): MiningToolState {
  const record = report.metadata?.corefinder;
  if (record?.status === 'completed') {
    const enriched = typeof record.bgcs_enriched === 'number' ? plural(record.bgcs_enriched, 'BGC labelled', 'BGCs labelled') : null;
    return mining('corefinder', 'ran', { produced: enriched, reason: record.reused ? 'Reused a completed run that records the same input.' : null });
  }
  if (record?.status === 'skipped') return mining('corefinder', 'skipped', { reason: trimmed(record.reason) ?? NO_REASON_RECORDED });
  if (record?.status === 'failed') return mining('corefinder', 'failed', { reason: trimmed(record.error) ?? NO_REASON_RECORDED });
  // No record: the Snakemake route writes none, and a run that was not asked for writes none. The parser's evidence tells the first.
  if ((report.tools_detected ?? []).some((name) => formatToolDisplayName(name) === MINING_TOOL_LABELS.corefinder)) {
    return mining('corefinder', 'ran', { reason: 'The consolidation wrote no CoreFinder record (CoreFinder ran by its own rule); its gene roles are in the report.' });
  }
  const asked = jobRuns(report, 'corefinder');
  if (asked === null) return mining('corefinder', 'not_in_report', { reason: MINING_NOT_IN_REPORT_TEXT });
  return asked ? mining('corefinder', 'not_found', { reason: MINING_NOT_FOUND_TEXT }) : mining('corefinder', 'not_requested', { reason: MINING_NOT_REQUESTED_TEXT });
}

/** The state of the MIBiG KnownClusterBlast search the consolidation makes (`metadata.mibig_blast`, T431). */
function mibigState(report: ConsolidatedSampleReport): MiningToolState {
  const record = report.metadata?.mibig_blast;
  if (record?.status === 'completed') return mining('mibig_blast', 'ran', { reason: trimmed(record.summary) });
  if (record?.status === 'skipped') return mining('mibig_blast', 'skipped', { reason: trimmed(record.reason) ?? NO_REASON_RECORDED });
  const asked = jobRuns(report, 'mibig_blast');
  if (asked === false) return mining('mibig_blast', 'skipped', { reason: "This job's parameters record the MIBiG search as not run (bgc_mining.mibig_blast.run is false)." });
  if (asked === true) return mining('mibig_blast', 'ran', { reason: "This job's parameters record the search as run; the report holds no record of its outcome." });
  return mining('mibig_blast', 'not_in_report', { reason: 'The report records neither a MIBiG search nor whether one was asked for, so a BGC with no hit is not known to have been searched.' });
}

function bigscapeState(report: ConsolidatedSampleReport): MiningToolState {
  const record = readBigscapeMetadata(report);
  if (record?.status === 'completed') {
    const cutoff = bigscapeCutoff(record);
    // One genome (T451): its families are not GCFs, so the row says what the run is for (the reference families), never a family count.
    if (singleGenomeRun(record)) {
      const summary = referenceRunSummary(record);
      return mining('bigscape', 'ran', { produced: [summary ?? (cutoff !== null ? `cutoff ${cutoff}` : null), 'one genome: no GCFs reported'].filter(Boolean).join(', ') });
    }
    const families = typeof record.gcf_count === 'number' ? plural(record.gcf_count, 'family', 'families') : null;
    return mining('bigscape', 'ran', { produced: [families, cutoff !== null ? `cutoff ${cutoff}` : null].filter(Boolean).join(', ') || null });
  }
  if (record?.status === 'skipped') return mining('bigscape', 'skipped', { reason: trimmed(record.reason) ?? NO_REASON_RECORDED });
  const asked = jobRuns(report, 'bigscape');
  if (asked === false) return mining('bigscape', 'skipped', { reason: "This job's parameters record BiG-SCAPE as not run (bgc_mining.bigscape.run is false)." });
  if (asked === true) return mining('bigscape', 'not_found', { reason: 'The job asked for BiG-SCAPE, but the report holds no record of its run.' });
  return mining('bigscape', 'not_in_report', {
    reason: 'The report holds no BiG-SCAPE record: it was written before FunSuite recorded a skipped run, so it does not say whether BiG-SCAPE was asked for.',
  });
}

/** The state of one BGC Mining tool in a loaded dataset. */
export function miningToolState(report: ConsolidatedSampleReport, tool: MiningToolId): MiningToolState {
  switch (tool) {
    case 'corefinder':
      return corefinderState(report);
    case 'mibig_blast':
      return mibigState(report);
    case 'bigscape':
      return bigscapeState(report);
    default:
      return producerState(report, tool);
  }
}

/** The state of every BGC Mining tool, in the order of `MINING_TOOLS`. */
export const miningStates = (report: ConsolidatedSampleReport): MiningToolState[] => MINING_TOOLS.map((tool) => miningToolState(report, tool));

/** The states a page lists as rows: a tool that ran, failed, was skipped, or was asked for and gave nothing. */
export const miningRows = (states: readonly MiningToolState[]): MiningToolState[] =>
  states.filter((s) => s.kind !== 'not_requested' && s.kind !== 'not_in_report').sort((a, b) => MINING_STATE_ORDER.indexOf(a.kind) - MINING_STATE_ORDER.indexOf(b.kind));

/** The tools the report holds nothing of: they are a plain line, never a row, a tile, a chart or a track. */
export const miningNotRequested = (states: readonly MiningToolState[]): MiningToolState[] => states.filter((s) => s.kind === 'not_requested');
export const miningNotInReport = (states: readonly MiningToolState[]): MiningToolState[] => states.filter((s) => s.kind === 'not_in_report');

/** The id the row of a mining tool carries on the page that lists it (a cell that prints only a state word points to it, `aria-describedby`). */
export const miningRowId = (tool: MiningToolId): string => `mining-state-${tool.replace(/_/g, '-')}`;

// --- the views that ask one question of a tool ------------------------------------------------------------------------------------------

/**
 * What the dataset says of the MIBiG search, for `utils/knownCluster.ts` (T503): `completed` (the REPORT's `metadata.mibig_blast.status`),
 * `skipped` with the reason (the report's, else the job's parameters'), or `unrecorded` with the sentence that says why. A job's parameters
 * that say the search ran are not a record of its outcome: a BGC with no hit is told "no reference match" only when the report itself records
 * a search that ran. `release` is the MIBiG release of the first hit that names one (`data_version`; every hit of a report comes from the one
 * KnownClusterBlast database), else null.
 */
export function mibigSearchContext(report: ConsolidatedSampleReport): MibigSearchContext {
  const release = (report.bgcs ?? []).map((bgc) => mibigHitOf(bgc)?.data_version).find((version) => typeof version === 'string' && version.trim() !== '') ?? null;
  if (report.metadata?.mibig_blast?.status === 'completed') return { search: 'completed', reason: null, release };
  const state = mibigState(report);
  if (state.kind === 'skipped') return { search: 'skipped', reason: state.reason ?? NO_REASON_RECORDED, release };
  return { search: 'unrecorded', reason: state.reason, release };
}

/**
 * What the report records of the MIBiG search for ONE BGC (T444; `ConsolidatedBGC.mibig_search`, data dictionary §2.L): `searched` (proteins of it were sent
 * to DIAMOND, so a BGC with no hit is "searched, no hit"), `skipped_parser_hit` (its own tool's KnownClusterBlast ranking was kept), `not_searched` (no
 * protein could be sent, with the producer's `reason`: no hit is then no answer) or `not_recorded` (a report written before it, a search that was skipped,
 * a BGC with no tool prediction; a status word this reader does not know). Nothing is inferred from the hit: the record is the only source.
 */
export type MibigBgcSearchView =
  | { state: 'searched' }
  | { state: 'skipped_parser_hit' }
  | { state: 'not_searched'; reason: string }
  | { state: 'not_recorded' };

export function mibigBgcSearch(bgc: Pick<ConsolidatedBGC, 'mibig_search'>): MibigBgcSearchView {
  const record = bgc.mibig_search;
  if (record?.status === 'searched') return { state: 'searched' };
  if (record?.status === 'skipped_parser_hit') return { state: 'skipped_parser_hit' };
  if (record?.status === 'no_query_proteins') return { state: 'not_searched', reason: trimmed(record.reason) ?? NO_REASON_RECORDED };
  return { state: 'not_recorded' };
}

/** What a cluster with no GCF id says: a singleton when BiG-SCAPE ran, the state of the run otherwise. */
export function noGcfWords(report: ConsolidatedSampleReport): { word: string; title: string; ran: boolean } {
  const state = bigscapeState(report);
  const single = singleGenomeRun(readBigscapeMetadata(report));
  if (single) return { word: 'One genome', title: single.reason ?? 'BiG-SCAPE ran on one genome: no gcf_id is reported.', ran: true };
  if (state.kind === 'ran') return { word: 'Unclustered', title: 'BiG-SCAPE ran and placed this BGC in no family (a singleton).', ran: true };
  if (state.kind === 'skipped') return { word: 'BiG-SCAPE skipped', title: `BiG-SCAPE skipped: ${state.reason ?? NO_REASON_RECORDED}`, ran: false };
  return { word: 'No BiG-SCAPE record', title: state.reason ?? NO_REASON_RECORDED, ran: false };
}

/**
 * The mining tools that called BGCs in the sample and have no evidence on THIS cluster (`tool_predictions`): "ran, none overlaps this BGC".
 * CoreFinder's answer for a BGC no detector called is kept as evidence only (T611: `metadata.corefinder_evidence`, no tool prediction): it
 * labelled this cluster's genes, so it is not listed as a tool that gave the cluster nothing.
 */
export function toolsWithoutCallHere(report: ConsolidatedSampleReport, bgc: Pick<ConsolidatedBGC, 'tool_predictions' | 'metadata'>): MiningToolState[] {
  const called = new Set(evidenceToolNames(bgc));
  if (bgc.metadata?.corefinder_evidence) called.add(MINING_TOOL_LABELS.corefinder);
  return miningStates(report).filter(
    (s) => s.tool !== 'starfish' && (MINING_PRODUCERS.includes(s.tool) || s.tool === 'corefinder') && (s.kind === 'ran' || s.kind === 'ran_empty') && !called.has(s.label)
  );
}
