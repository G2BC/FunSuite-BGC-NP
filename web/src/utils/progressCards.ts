import type { PipelineStepInfo, ToolTelemetry } from '../services/api';

/**
 * What the progress page says about a tool card and a stage (T122). Everything here is read from
 * what the server sent for the job (or, before a job exists, from the server's own list of cards):
 * no tool name, file name or time is kept in the page, and a card the server has said nothing about
 * says so instead of naming an output file or a state it cannot know.
 */

/** What the page knows about the job while it words a card. */
export interface CardContext {
  /** The server answered with a job (false before any job exists: every card is then "not run yet"). */
  hasJob: boolean;
  /** The job's status: pending | running | completed | failed | cancelled. */
  jobStatus: string;
  /** The stage the job is in. */
  currentStep: number;
}

/**
 * The line a card shows: the server's own summary of the card when it sent one, else the truth
 * about its state. A running card is "Running"; a card that has not started says what it waits for
 * (never "Awaiting stage execution trigger.", which named nothing); with no job at all it is "Not
 * run yet".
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
    case 'bypassed':
      return 'Did not run';
    default:
      if (!ctx.hasJob) return 'Not run yet';
      if (ctx.jobStatus === 'failed' || ctx.jobStatus === 'cancelled') return 'Did not run: the job ended before this card';
      if (tool.step > ctx.currentStep) return 'Waiting for an earlier stage';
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

/**
 * What a stage runs, for the line under its button: the cards the job did not bypass (so a tool the
 * job did not select, and an opt-in tool that was not asked for, are not listed), the opt-in ones
 * marked, then what the stage runs without a card of its own (`alsoRuns`, from the server).
 */
export function stepSummary(step: PipelineStepInfo, tools: ToolTelemetry[]): string {
  const names = tools
    .filter((tool) => tool.step === step.step && tool.status !== 'bypassed')
    .map((tool) => shortToolName(tool.name) + (tool.optIn ? ' (opt-in)' : ''));
  return [...names, ...step.alsoRuns].join(', ');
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
