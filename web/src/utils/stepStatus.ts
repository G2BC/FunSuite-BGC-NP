/**
 * The status level of a step: `complete`, `degraded` or `failed` (T452, audit C19, Claude Science Q9.4). The ONE reader of `step_status`.
 *
 * Each step writes the level in its own report (`step_status`, `consolidation/models.py` `StepStatus`); the server's merge copies the five into
 * `metadata.step_status` of the dataset by step id (snake_case), and a web job's record carries the level each stage ended with
 * (`JobState.stage_status`). A view takes the level from here and says what the step recorded: the level, the one sentence the step's log line
 * prints, and, for the tools that lack a result, their counts and the reasons the step recorded, verbatim.
 *
 * Nothing is inferred (T125). A report written before the field has no status: the view is `not_recorded` and says so; a level is never read
 * from the tools' states, the warnings or the absence of a failure. A status that does not follow the shape (an unknown level, a tool without a
 * state) is read as not recorded, never repaired. The per-cluster states of decision 52 (`utils/toolStates.ts`) are a separate statement; the
 * golden counts of `stepStatus.golden.json` pin the two to the same numbers.
 *
 * Pure (no rendering): `components/common/StepStatusNote.tsx` draws it; `stepStatus.test.mjs` runs it without a browser.
 */
import type { ConsolidatedSampleReport, RestResponse, RestServiceSummary, StepStatus, StepStatusLevel, StepStatusReason, StepToolState, StepToolStatus } from '../types/bgc';
import type { StepId } from './steps.ts';

/** The level words a page prints. */
export const STEP_LEVEL_WORDS: Readonly<Record<StepStatusLevel, string>> = {
  complete: 'Complete',
  degraded: 'Degraded',
  failed: 'Failed',
};

/** What each level means, in the words of the decision (Q9.4). */
export const STEP_LEVEL_MEANINGS: Readonly<Record<StepStatusLevel, string>> = {
  complete: 'Every asked tool returned a result for every eligible item.',
  degraded: 'The output was made, but at least one item lacks a result from an asked tool.',
  failed: 'No output was made, or a required tool failed.',
};

/** The state words of one tool of a step. */
export const STEP_TOOL_WORDS: Readonly<Record<StepToolState, string>> = {
  answered: 'Answered',
  degraded: 'Partly answered',
  failed: 'Failed',
  no_items: 'Nothing eligible',
  not_requested: 'Not requested',
};

/** What a page says for a step whose report records no level (a report written before T452): one plain sentence. */
export const STEP_STATUS_NOT_RECORDED = 'This report records no status level for this step (it was written before FunSuite recorded one); none is inferred.';

/** The sentence for a recorded reason that is `null`: the producer named none (T125, as `utils/toolStates.ts` words it). */
export const NO_REASON_RECORDED_TEXT = 'The record gives no reason.';

/** The key of `metadata` that holds the status each step recorded, by snake_case step id (`pipeline_runner.STEP_STATUS_KEY`). */
export const STEP_STATUS_METADATA_KEY = 'step_status';

const LEVELS: readonly StepStatusLevel[] = ['complete', 'degraded', 'failed'];
const TOOL_STATES: readonly StepToolState[] = ['answered', 'degraded', 'failed', 'no_items', 'not_requested'];

const isObject = (value: unknown): value is Record<string, unknown> => typeof value === 'object' && value !== null && !Array.isArray(value);
const text = (value: unknown): string | null => (typeof value === 'string' && value.trim() !== '' ? value.trim() : null);
const count = (value: unknown): number | null => (typeof value === 'number' && Number.isInteger(value) && value >= 0 ? value : null);

/** The snake_case id the dataset keys a step by (`chemical-structure` is `chemical_structure`). */
export const snakeStepId = (id: StepId): string => id.replace(/-/g, '_');

function readReason(raw: unknown): StepStatusReason | null {
  if (!isObject(raw)) return null;
  const n = count(raw.count);
  if (n === null || n < 1) return null;
  const status = raw.http_status;
  return { reason: text(raw.reason), http_status: typeof status === 'number' && Number.isInteger(status) ? status : null, count: n };
}

function readRestSummary(raw: unknown): RestServiceSummary | null {
  if (!isObject(raw) || raw.reproducible !== false) return null;
  const service = text(raw.service);
  const answers = count(raw.answers);
  const withHash = count(raw.answers_with_hash);
  if (service === null || answers === null || withHash === null) return null;
  const strings = (value: unknown): string[] => (Array.isArray(value) ? value.filter((v): v is string => typeof v === 'string') : []);
  return {
    reproducible: false,
    service,
    answers,
    answers_with_hash: withHash,
    service_versions: strings(raw.service_versions),
    server_headers: strings(raw.server_headers),
    sources: strings(raw.sources),
    note: text(raw.note) ?? '',
  };
}

function readTool(raw: unknown): StepToolStatus | null {
  if (!isObject(raw)) return null;
  const tool = text(raw.tool);
  const label = text(raw.label);
  const state = TOOL_STATES.find((s) => s === raw.state);
  if (tool === null || label === null || state === undefined) return null;
  const reasons = (Array.isArray(raw.reasons) ? raw.reasons : []).map(readReason);
  if (reasons.some((r) => r === null)) return null;
  return {
    tool,
    label,
    state,
    required: raw.required === true,
    supporting: raw.supporting === true,
    eligible: count(raw.eligible),
    answered: count(raw.answered),
    missing: count(raw.missing),
    reasons: reasons as StepStatusReason[],
    note: text(raw.note),
    caveat: text(raw.caveat),
    rest: raw.rest === null || raw.rest === undefined ? null : readRestSummary(raw.rest),
  };
}

/** A recorded status as the contract shapes it, or `null` (not recorded) for anything else. */
export function readStepStatus(raw: unknown): StepStatus | null {
  if (!isObject(raw)) return null;
  const level = LEVELS.find((l) => l === raw.level);
  const summary = text(raw.summary);
  if (level === undefined || summary === null || !Array.isArray(raw.tools)) return null;
  const tools = raw.tools.map(readTool);
  if (tools.some((t) => t === null)) return null;
  const unit = raw.unit === 'tool_run' ? 'tool_run' : 'bgc';
  return { level, method: (text(raw.method) ?? 'funsuite-heuristic:step-status') as StepStatus['method'], unit, summary, tools: tools as StepToolStatus[] };
}

export type StepStatusView = { state: 'recorded'; status: StepStatus; word: string; meaning: string } | { state: 'not_recorded'; text: string };

const recorded = (status: StepStatus): StepStatusView => ({ state: 'recorded', status, word: STEP_LEVEL_WORDS[status.level], meaning: STEP_LEVEL_MEANINGS[status.level] });
const notRecorded: StepStatusView = { state: 'not_recorded', text: STEP_STATUS_NOT_RECORDED };

/**
 * The level `step` recorded in the dataset: `metadata.step_status.<step>`, else, for BGC Mining, the consolidated report's own `step_status` (a
 * dataset opened from the consolidated file, with no merge). Absent or malformed: `not_recorded`.
 */
export function stepStatusOf(report: Pick<ConsolidatedSampleReport, 'metadata' | 'step_status'> | null | undefined, step: StepId): StepStatusView {
  const byStep: unknown = report?.metadata?.[STEP_STATUS_METADATA_KEY];
  const merged = isObject(byStep) ? readStepStatus(byStep[snakeStepId(step)]) : null;
  if (merged) return recorded(merged);
  const own = step === 'bgc-mining' ? readStepStatus(report?.step_status) : null;
  return own ? recorded(own) : notRecorded;
}

/** The level a web job's stage ended with (`JobState.stage_status`), or `null` when the job recorded none for it. */
export function stageStatusOf(job: { stage_status?: unknown } | null | undefined, stage: StepId): StepStatus | null {
  const all = job?.stage_status;
  return isObject(all) ? readStepStatus(all[stage]) : null;
}

/** How many stages of a job ended `degraded` or `failed` by their recorded level (the completion dialog counts them). */
export function degradedStageCount(job: { stage_status?: unknown } | null | undefined): number {
  const all = job?.stage_status;
  if (!isObject(all)) return 0;
  return Object.values(all).filter((raw) => {
    const status = readStepStatus(raw);
    return status !== null && status.level !== 'complete';
  }).length;
}

// ---------------------------------------------------------------------------------------------------------------------
// What a page lists
// ---------------------------------------------------------------------------------------------------------------------

export interface StepToolLine {
  tool: string;
  label: string;
  state: StepToolState;
  word: string;
  /** "answered 0 of 4 BGCs" for a tool with counts, else its note ("4 of 10 protein(s) with a row"), else `null`. */
  counts: string | null;
  /** The reasons the step recorded, each with the number of items it concerns (`null` count text for a tool with no per-item counts). */
  reasons: { text: string; httpStatus: number | null; count: number }[];
  required: boolean;
}

const plural = (n: number, one: string, many: string): string => `${n} ${n === 1 ? one : many}`;

/** The words for the number of items a tool answered, in the step's unit. */
function countsOf(tool: StepToolStatus, unit: StepStatus['unit']): string | null {
  if (tool.eligible !== null && tool.answered !== null && tool.eligible > 0) {
    return `answered ${tool.answered} of ${plural(tool.eligible, unit === 'bgc' ? 'BGC' : 'run', unit === 'bgc' ? 'BGCs' : 'runs')}`;
  }
  return tool.note;
}

export function toolLine(tool: StepToolStatus, unit: StepStatus['unit']): StepToolLine {
  return {
    tool: tool.tool,
    label: tool.label,
    state: tool.state,
    word: STEP_TOOL_WORDS[tool.state],
    counts: countsOf(tool, unit),
    reasons: tool.reasons.map((r) => ({ text: r.reason ?? NO_REASON_RECORDED_TEXT, httpStatus: r.http_status, count: r.count })),
    required: tool.required,
  };
}

/** The tools that lack a result (degraded or failed): what a degraded or failed step names, failures first. */
export function missingToolLines(status: StepStatus): StepToolLine[] {
  const order: StepToolState[] = ['failed', 'degraded'];
  return status.tools
    .filter((t) => t.state === 'failed' || t.state === 'degraded')
    .sort((a, b) => order.indexOf(a.state) - order.indexOf(b.state))
    .map((t) => toolLine(t, status.unit));
}

/**
 * What the step says about answers it counted as answered (T462: ClassyFire's class of N BGCs is of the compound without stereochemistry), by tool.
 * The summary sentence of a `complete` step already carries it (`step_status.describe`); a page that lists the tools instead of the summary
 * (`degraded`, `failed`) prints these lines.
 */
export const caveatLines = (status: StepStatus): { tool: string; label: string; text: string }[] =>
  status.tools.flatMap((t) => (t.caveat ? [{ tool: t.tool, label: t.label, text: t.caveat }] : []));

/** The tools that answered every eligible item, by label. */
export const answeredLabels = (status: StepStatus): string[] => status.tools.filter((t) => t.state === 'answered' && !t.supporting).map((t) => t.label);

/** The tools the run did not ask for, with the reason it recorded (a skip flag) where it recorded one. */
export function notRequestedLines(status: StepStatus): StepToolLine[] {
  return status.tools.filter((t) => t.state === 'not_requested').map((t) => toolLine(t, status.unit));
}

// ---------------------------------------------------------------------------------------------------------------------
// REST services: never reproducible
// ---------------------------------------------------------------------------------------------------------------------

/** The label every REST result carries (the producer's own, `REST_NOT_REPRODUCIBLE_NOTE` of `consolidation/models.py`; `stepStatus.test.mjs` compares). */
export const REST_NOT_REPRODUCIBLE_TEXT =
  "REST service: the answer depends on the server's data at the time of the request and cannot be reproduced; response_sha256 identifies the response FunSuite received.";

export interface RestLine {
  label: string;
  service: string;
  /** "4 answers, 3 with a response hash", or "3 answers, all with a response hash". */
  answers: string;
  versions: string | null;
  servers: string | null;
  note: string;
}

/** How many of a service's answers carry the hash of the response (T768, the review of 2026-11-08: "3 answers, 3 with a response hash" read as noise): "all" when every one does. */
function hashWords(answers: number, withHash: number): string {
  if (answers > 0 && withHash === answers) return answers === 1 ? 'with a response hash' : 'all with a response hash';
  return `${withHash} with a response hash`;
}

/** What a step says about each REST service one of its tools used: the label, the answers and the versions it stated. */
export function restLines(status: StepStatus): RestLine[] {
  return status.tools
    .filter((t) => t.rest !== null)
    .map((t) => {
      const rest = t.rest as RestServiceSummary;
      return {
        label: t.label,
        service: rest.service,
        answers: `${plural(rest.answers, 'answer', 'answers')}, ${hashWords(rest.answers, rest.answers_with_hash)}`,
        versions: rest.service_versions.length > 0 ? rest.service_versions.join(', ') : null,
        servers: rest.server_headers.length > 0 ? rest.server_headers.join(', ') : null,
        note: rest.note || REST_NOT_REPRODUCIBLE_TEXT,
      };
    });
}

/** The few words one REST answer prints: its hash (shortened for a cell, whole in the title) or why it has none. */
export function restResponseWords(response: RestResponse | null | undefined): { short: string; title: string } | null {
  if (!response) return null;
  const hash = text(response.response_sha256);
  if (hash === null) return { short: 'no response hash', title: text(response.note) ?? 'The record holds no response hash.' };
  return { short: `sha256 ${hash.slice(0, 12)}`, title: `SHA-256 of the response as received: ${hash}` };
}
