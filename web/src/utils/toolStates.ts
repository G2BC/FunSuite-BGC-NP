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
 * - `skipped`       Skipped        the run was told not to run the tool (`skipped (--skip-<tool> ...)`, the producer's own wording).
 * - `withheld`      Not asked      the structure was not given to the tool on purpose (a partial structure, or a route with no
 *                                  structure): `metadata.withheld[<tool>]` names why. Not a failure of the tool.
 * - `not_requested` Not requested  an opt-in tool (CHAMOIS, Deep-PK) the run did not ask for. Not a failure: no component is drawn for it.
 * - `no_input`      No input       there is no predicted structure to give it, and the record names no other reason.
 * - `no_answer`     No answer      the tool should have answered and the record holds neither an answer nor a reason.
 * - `not_run`       Not run        the step wrote no record for this cluster (it has not run on the sample, or did not finish).
 * - `not_computed`  Not computed   no tool of FunSuite produces the value (`metadata.provenance[...] = not_computed`).
 */
import type { BioactivityProperties, ChemicalClassification, ConsolidatedBGC } from '../types/bgc';
import { bioactivityScores } from './bioactivityScores.ts';
import { CHAMOIS_HOW_TO_ENABLE, chamoisState } from './chamois.ts';
import { DEEPPK_HOW_TO_ENABLE, deepPkState } from './deeppk.ts';
import { NO_SMILES_REASON, isSkippedReason, serviceReason } from './serviceReasons.ts';
import { withheldReason } from './structureCompleteness.ts';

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

export type ClassificationToolId = 'bgc_mac' | 'npclassifier' | 'classyfire' | 'chamois' | 'mibig_class' | 'scaffold';
export type BioactivityToolId = 'pikachu' | 'admet_ai' | 'deeppk' | 'bioactivity_scores';
export type ToolId = ClassificationToolId | BioactivityToolId;

/** The tools of each step, in the order a page lists them. */
export const CLASSIFICATION_TOOLS: readonly ClassificationToolId[] = ['npclassifier', 'classyfire', 'bgc_mac', 'chamois', 'mibig_class', 'scaffold'];
export const BIOACTIVITY_TOOLS: readonly BioactivityToolId[] = ['pikachu', 'admet_ai', 'deeppk', 'bioactivity_scores'];

export const TOOL_LABELS: Readonly<Record<ToolId, string>> = {
  bgc_mac: 'BGC-MAC',
  npclassifier: 'NP-Classifier',
  classyfire: 'ClassyFire',
  chamois: 'CHAMOIS',
  mibig_class: 'MIBiG biosynthetic class (BGC Mining hit)',
  scaffold: 'Structural scaffold topology',
  pikachu: 'PIKAChU (molecular weight)',
  admet_ai: 'ADMET-AI',
  deeppk: 'Deep-PK',
  bioactivity_scores: 'Bioactivity propensity scores and predicted targets',
};

/** The tools a run has to ask for (`--chamois`, `--deeppk`): their absence is a choice, never a failure. */
export const OPT_IN_TOOLS: ReadonlySet<ToolId> = new Set<ToolId>(['chamois', 'deeppk']);

/** How a run asks for an opt-in tool, per execution path (the one sentence the launcher, the CLI help and the config share). */
export const OPT_IN_HOW_TO: Readonly<Partial<Record<ToolId, string>>> = {
  chamois: CHAMOIS_HOW_TO_ENABLE,
  deeppk: DEEPPK_HOW_TO_ENABLE,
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
  service: 'classyfire' | 'npclassifier' | 'bgc_mac' | 'molecular_weight' | 'admet_ai',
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
    case 'bgc_mac':
      return hasText(cc.bgc_mac_prediction) ? state(tool, 'answered') : missing(tool, cc, 'bgc_mac', null);
    case 'chamois': {
      const chamois = chamoisState(cc);
      if (!chamois || chamois.kind === 'unknown' || chamois.kind === 'no_answer') return state(tool, 'no_answer');
      if (chamois.kind === 'available') return state(tool, 'answered');
      if (chamois.kind === 'failed') return state(tool, 'failed', chamois.error);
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

export type ToolStep = 'chemical_classification' | 'bioactivity_properties';

/** The tools of a step, in order. */
export const stepTools = (step: ToolStep): readonly ToolId[] => (step === 'chemical_classification' ? CLASSIFICATION_TOOLS : BIOACTIVITY_TOOLS);

/** The state of every tool of a step in one BGC's record. */
export function bgcToolStates(bgc: Pick<ConsolidatedBGC, 'chemical_classification' | 'bioactivity_properties'>, step: ToolStep): ToolState[] {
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
export function summarizeStep(bgcs: ReadonlyArray<Pick<ConsolidatedBGC, 'consolidated_id' | 'chemical_classification' | 'bioactivity_properties'>>, step: ToolStep): ToolSummary[] {
  const ids = bgcs.map((b) => b.consolidated_id);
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
