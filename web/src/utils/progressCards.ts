import type { JobState, ToolTelemetry } from '../services/api';
import type { StageInfo } from './steps';

/**
 * What the progress page says about a tool card and a stage (T122, T253). Everything here is read from
 * what the server sent for the job (or, before a job exists, from the server's own list of cards and
 * stages): no tool name, file name or time is kept in the page, and a card the server has said nothing
 * about says so instead of naming an output file or a state it cannot know. A stage's badge and title
 * are the server's, from the one step map (`utils/steps.ts`); its place among the others is its `after`
 * list, so two stages that start after the same one run side by side.
 */

/** What the page knows about the job while it words a card. */
export interface CardContext {
  /** The server answered with a job (false before any job exists: every card is then "not run yet"). */
  hasJob: boolean;
  /** The job's status: pending | running | completed | failed | cancelled. */
  jobStatus: string;
  /** The stages that have finished (`finishedStages()`). */
  finished: readonly string[];
  /** The stages each stage starts after, by stage id (the catalogue's `after`). */
  after: Readonly<Record<string, readonly string[]>>;
}

/**
 * The opt-in stages `job` was asked to run (T553: opt-in Gene Prediction): the job record's own `requested_stages`. A stage of the server's
 * list that is `optIn` and not in it was not requested; a record that predates T553 sends none, and the server it came from lists no opt-in stage
 * either.
 */
export const requestedStages = (job: Pick<JobState, 'requested_stages'> | null | undefined): readonly string[] => job?.requested_stages ?? [];

/** Was `stage` asked for by `job`? Every stage is, but an opt-in one the job did not request (its box was not ticked). */
export const stageRequested = (stage: Pick<StageInfo, 'id' | 'optIn'>, job: Pick<JobState, 'requested_stages'> | null | undefined): boolean =>
  !stage.optIn || requestedStages(job).includes(stage.id);

/**
 * The context of the cards of `job` (null before a job exists) with the server's `stages`. A stage the job did not request is never waited for:
 * BGC Mining waits for opt-in Gene Prediction in the server's list, and a job that did not tick its box has no such wait.
 */
export function cardContext(job: JobState | null, jobStatus: string, stages: readonly StageInfo[]): CardContext {
  const notRequested = new Set(stages.filter((stage) => job !== null && !stageRequested(stage, job)).map((stage) => stage.id as string));
  return {
    hasJob: job !== null,
    jobStatus,
    finished: finishedStages(job),
    after: Object.fromEntries(stages.map((stage) => [stage.id, stage.after.filter((prior) => !notRequested.has(prior))])),
  };
}

/**
 * The line a card shows: the server's own summary of the card when it sent one, else the truth
 * about its state. A running card is "Running"; a card that has not started says what it waits for
 * (never "Awaiting stage execution trigger.", which named nothing): a stage its own stage starts after
 * that has not finished, or an earlier tool of its own stage; with no job at all it is "Not run yet".
 */
export function cardDetail(tool: ToolTelemetry, ctx: CardContext): string {
  const snippet = (tool.logSnippet ?? '').trim();
  if (snippet) return snippet;
  switch (tool.status) {
    case 'running':
      return 'Running';
    case 'completed':
      return 'Finished';
    case 'failed':
      return 'Failed: the reason is in the log below';
    case 'stopped':
      return 'Stopped when the job ended';
    case 'bypassed':
      return 'Did not run';
    default:
      if (!ctx.hasJob) return 'Not run yet';
      if (ctx.jobStatus === 'failed' || ctx.jobStatus === 'cancelled') return 'Did not run: the job ended before this card';
      if ((ctx.after[tool.stage] ?? []).some((prior) => !ctx.finished.includes(prior))) return 'Waiting for an earlier stage';
      return 'Waiting for an earlier tool of this stage';
  }
}

/** The word of a card's status pill: a card with no job behind it is "not run yet", not "pending". */
export function cardStatusLabel(tool: ToolTelemetry, ctx: CardContext): string {
  return tool.status === 'pending' && !ctx.hasJob ? 'not run yet' : tool.status;
}

/** A tool's name without the trailing parenthesis that describes it ("f-BGM (Deep Learning)" -> "f-BGM"). */
export function shortToolName(name: string): string {
  return name.replace(/\s*\([^()]*\)\s*$/, '');
}

/** The cards of `stage`, in the server's order. */
export function stageCards<T extends Pick<ToolTelemetry, 'stage'>>(stage: Pick<StageInfo, 'id'>, tools: readonly T[]): T[] {
  return tools.filter((tool) => tool.stage === stage.id);
}

/**
 * Does a web job run this stage? Not when the server lists no card for it and nothing it runs without one (BGC Annotate
 * was such a stage until its runner joined the job, T266). Such a stage is shown, with `STAGE_NOT_RUN`, never as waiting
 * or finished.
 */
export function stageRuns(stage: StageInfo, tools: readonly Pick<ToolTelemetry, 'stage'>[]): boolean {
  return stageCards(stage, tools).length > 0 || stage.alsoRuns.length > 0;
}

/** What the progress page says of a stage a web job does not run (`stageRuns()` is false), under its tool list's title. */
export const STAGE_NOT_RUN = 'Not run: the server runs no tool for this step, so a web job skips it.';

/** The same, on the stage's button, where the line is one row. */
export const STAGE_NOT_RUN_SUMMARY = 'Not run in a web job';

/**
 * What the progress page says of an opt-in stage the job did not request (T553: Gene Prediction's box was not ticked), under its tool list's title and on its
 * button. It is not a stage the server skips and not one that waits: it is a stage nobody asked for.
 */
export const STAGE_NOT_REQUESTED = 'Not requested: this step is opt-in and its box was not ticked, so this job did not run it.';
export const STAGE_NOT_REQUESTED_SUMMARY = 'Not requested (opt-in)';

/**
 * What a stage runs, for the line under its button: the cards the job did not bypass (so a tool the
 * job did not select, and an opt-in tool that was not asked for, are not listed), the opt-in ones
 * marked, then what the stage runs without a card of its own (`alsoRuns`, from the server). A stage
 * a web job does not run says so.
 */
export function stageSummary(stage: StageInfo, tools: ToolTelemetry[], job?: Pick<JobState, 'requested_stages'> | null): string {
  if (job && !stageRequested(stage, job)) return STAGE_NOT_REQUESTED_SUMMARY;
  if (!stageRuns(stage, tools)) return STAGE_NOT_RUN_SUMMARY;
  const names = stageCards(stage, tools)
    .filter((tool) => tool.status !== 'bypassed')
    .map((tool) => shortToolName(tool.name) + (tool.optIn ? ' (opt-in)' : ''));
  return [...names, ...stage.alsoRuns].join(', ');
}

/** The stages of `job` that have finished: they have a time and are no longer running (a stopped job keeps its stage running). */
export function finishedStages(job: Pick<JobState, 'running_stages' | 'stage_durations'> | null): string[] {
  if (!job) return [];
  const running: readonly string[] = job.running_stages ?? [];
  return Object.keys(job.stage_durations ?? {}).filter((stage) => !running.includes(stage));
}

/** Where a stage is in a job: what its button shows. */
export type StageState = 'finished' | 'running' | 'stopped' | 'waiting' | 'not-run' | 'not-requested';

/**
 * The state of `stage` in `job` (null before a job exists), the job record first: `running` while the job runs it (two
 * stages can run at once), `stopped` when the job failed or was cancelled while it ran, `finished` once it ended; else
 * `not-requested` when it is an opt-in stage the job did not ask for (T553), `not-run` when a web job does not run it at all
 * (`stageRuns()`), else `waiting`.
 */
export function stageState(
  stage: StageInfo,
  job: Pick<JobState, 'status' | 'running_stages' | 'stage_durations' | 'requested_stages'> | null,
  tools: readonly Pick<ToolTelemetry, 'stage'>[]
): StageState {
  if (job) {
    const inRunning = (job.running_stages ?? []).includes(stage.id);
    if (inRunning && job.status === 'running') return 'running';
    if (inRunning && (job.status === 'failed' || job.status === 'cancelled')) return 'stopped';
    if (finishedStages(job).includes(stage.id)) return 'finished';
    if (!stageRequested(stage, job)) return 'not-requested';
  }
  return stageRuns(stage, tools) ? 'waiting' : 'not-run';
}

/**
 * The stage the page shows the cards of while it follows the job: the first stage running (in the order of the stages),
 * else, for a job that ended, the last stage it reached, else the first stage the job asks for. An opt-in stage nobody asked for
 * (Gene Prediction with its box unticked, and before any job exists) is never the one followed (T553).
 */
export function followedStage(
  job: Pick<JobState, 'running_stages' | 'stage_durations' | 'requested_stages'> | null,
  stages: readonly StageInfo[]
): string | null {
  const asked = stages.filter((stage) => (job ? stageRequested(stage, job) : !stage.optIn));
  const candidates = asked.length > 0 ? asked : stages;
  if (candidates.length === 0) return null;
  const running: readonly string[] = job?.running_stages ?? [];
  const firstRunning = candidates.find((stage) => running.includes(stage.id));
  if (firstRunning) return firstRunning.id;
  const reached = candidates.filter((stage) => job?.stage_durations?.[stage.id] !== undefined);
  return (reached.length > 0 ? reached[reached.length - 1] : candidates[0]).id;
}

/**
 * The sentence above stages that start together: "Both start after BGC Mining." (titles from the server's stages), or null
 * for a column of one stage, or stages that do not share what they start after.
 */
export function sideBySideNote(column: readonly StageInfo[], stages: readonly StageInfo[]): string | null {
  if (column.length < 2) return null;
  const key = (stage: StageInfo) => [...stage.after].sort().join(' ');
  if (column.some((stage) => key(stage) !== key(column[0])) || column[0].after.length === 0) return null;
  const titles = column[0].after.map((id) => stages.find((stage) => stage.id === id)?.title ?? id);
  const count = column.length === 2 ? 'Both' : `All ${column.length}`;
  return `${count} start after ${titles.join(' and ')} and run side by side.`;
}

/** The directory a job writes a sample's results to: `<output_dir>/<sample>`, or `output_dir` itself when it is named so. */
export function sampleResultsDir(outputDir: string, sampleName: string): string | null {
  const root = outputDir.replace(/\/+$/, '');
  if (!root || !sampleName) return null;
  return root.split('/').pop() === sampleName ? root : `${root}/${sampleName}`;
}

/**
 * The path a card shows for its output: relative to the sample's results directory when the output
 * is inside it (the page names the sample), else the full path the server sent. `null` when the
 * card has no output.
 */
export function artifactLabel(artifact: string | undefined, resultsDir: string | null): string | null {
  const path = (artifact ?? '').trim();
  if (!path) return null;
  if (resultsDir && path.startsWith(`${resultsDir}/`)) return path.slice(resultsDir.length + 1);
  return path;
}
