import type { JobState, ToolTelemetry } from '../services/api';
import type { StageInfo, StepId } from './steps';
import { shortToolName, stageCards, stageRuns, stageState } from './progressCards.ts';

/**
 * What the completion dialog and the banner of a finished job say it produced (T304). Every figure and every reason is the
 * server's own: the text of a tool card is the `logSnippet` the runner wrote for it from the report it just read (`3 SMILES and
 * 3 product SVG(s) for 3 Assembled BGC(s)`, `0 molecular weight(s) from predicted SMILES`), and a step is finished when the job
 * record gives it a time and no longer lists it as running. The browser counts nothing, parses no number out of a snippet and
 * keeps no sentence that claims a result: until T304 the dialog said that RAIChU structures were synthesized and molecular
 * weights computed for every completed job, including one with no structure at all.
 *
 * A card that produced nothing says so in a word of its status (`did not run`, `failed`, `stopped`, `no result recorded`) beside
 * the reason the card gives, never as a zero or as silence. Pure: `completionSummary.test.mjs` runs it without a browser.
 */

/**
 * The cards whose line the completion text always prints when the job has the card: the ones that carry what a step produced
 * (the consolidated dataset, BGC Annotate's report, the routing with its count of BGCs and structures, RAIChU's structures,
 * BGC-MAC's classes, PIKAChU's molecular weights). `completionSummary.test.mjs` reads `job_manager.py` and fails an id the
 * server does not list. An opt-in card the job asked for (not `bypassed`) and any card that failed or was stopped are printed
 * too, from the card itself (`isShown`), so a tool added to the runner needs no change here.
 */
export const RESULT_CARD_IDS: readonly string[] = ['consensus', 'bgc_annotate', 'tractability', 'raichu', 'bgcmac', 'pikachu'];

/** What a finished card with no summary line says: the card is finished, and records nothing more. */
export const FINISHED_NO_SUMMARY = 'finished; the card records no summary line';

/** The word a card that produced nothing carries, by its status (the reason the card gives follows it). */
const NOT_PRODUCED_WORDS: Readonly<Record<Exclude<ToolTelemetry['status'], 'completed'>, string>> = {
  bypassed: 'did not run',
  failed: 'failed',
  stopped: 'stopped',
  pending: 'no result recorded (the card never started)',
  running: 'no result recorded (the card is still running)',
};

/** What a card that gave no reason says after its word. */
export const NO_REASON_RECORDED = 'the card records no reason';

/** One line of the completion text: a tool card, in its own words. */
export interface ResultLine {
  stageId: StepId;
  /** The step's title (from the server's stages). */
  stageTitle: string;
  cardId: string;
  /** The card's name without the parenthesis that describes it. */
  cardName: string;
  status: ToolTelemetry['status'];
  /** `produced`: the card finished; `problem`: it failed or was stopped; `none`: it did not run or has no result. */
  tone: 'produced' | 'problem' | 'none';
  /** What follows `<card>:` on the line: the card's summary when it finished, else a word of its status and its reason. */
  words: string;
}

/** The card's own summary line, trimmed (empty when the runner wrote none). */
const recorded = (tool: Pick<ToolTelemetry, 'logSnippet'>): string => (tool.logSnippet ?? '').trim();

/** What follows the card's name on its line (see `ResultLine.words`). */
export function resultWords(tool: Pick<ToolTelemetry, 'status' | 'logSnippet'>): string {
  const said = recorded(tool);
  if (tool.status === 'completed') return said || FINISHED_NO_SUMMARY;
  // A status the server adds later is worded as what it is, never as `undefined`.
  const word = NOT_PRODUCED_WORDS[tool.status] ?? `no result recorded (the card's status is ${String(tool.status)})`;
  return `${word}: ${said || NO_REASON_RECORDED}`;
}

/** Does the completion text print this card? A result card, an opt-in card the job asked for, or one that failed or was stopped. */
export function isShown(tool: Pick<ToolTelemetry, 'id' | 'status' | 'optIn'>): boolean {
  if (RESULT_CARD_IDS.includes(tool.id)) return true;
  if (tool.status === 'failed' || tool.status === 'stopped') return true;
  return tool.optIn === true && tool.status !== 'bypassed';
}

/**
 * The lines of the completion text: the cards `isShown()` selects, by step in the server's order and within a step in the
 * order of the record, which is the server's. A step a web job does not run has no card, so no line (its sentence is
 * `stepSentences()`'s).
 */
export function completionLines(stages: readonly StageInfo[], tools: readonly ToolTelemetry[]): ResultLine[] {
  const lines: ResultLine[] = [];
  for (const stage of stages) {
    for (const tool of stageCards(stage, tools)) {
      if (!isShown(tool)) continue;
      lines.push({
        stageId: stage.id,
        stageTitle: stage.title,
        cardId: tool.id,
        cardName: shortToolName(tool.name),
        status: tool.status,
        tone: tool.status === 'completed' ? 'produced' : tool.status === 'failed' || tool.status === 'stopped' ? 'problem' : 'none',
        words: resultWords(tool),
      });
    }
  }
  return lines;
}

/** The titles of the steps by where the job record puts them. */
export interface StepAccount {
  /** The job gave the step a time and no longer lists it as running. */
  finished: string[];
  /** A step a web job runs that the record does not show as finished. */
  unfinished: string[];
  /** A step the server lists no tool for (`stageRuns()` is false). */
  notRun: string[];
}

/** The steps of `job`, in the server's order, by `stageState()` (the job record first, the cards second). */
export function stepAccount(
  stages: readonly StageInfo[],
  job: Pick<JobState, 'status' | 'running_stages' | 'stage_durations'> | null,
  tools: readonly ToolTelemetry[]
): StepAccount {
  const account: StepAccount = { finished: [], unfinished: [], notRun: [] };
  for (const stage of stages) {
    if (!stageRuns(stage, tools)) account.notRun.push(stage.title);
    else if (stageState(stage, job, tools) === 'finished') account.finished.push(stage.title);
    else account.unfinished.push(stage.title);
  }
  return account;
}

/** The sentences about the steps: which finished, which have no recorded end, which a web job does not run. */
export function stepSentences(account: StepAccount): string[] {
  const sentences: string[] = [];
  if (account.finished.length > 0) sentences.push(`Steps finished: ${account.finished.join(', ')}.`);
  if (account.unfinished.length > 0) sentences.push(`Steps with no recorded end: ${account.unfinished.join(', ')}.`);
  if (account.notRun.length > 0) sentences.push(`Not run in a web job: ${account.notRun.join(', ')}.`);
  return sentences;
}

/** The line above the list of cards. */
export const RESULTS_INTRO = 'What the tool cards recorded:';

/** What the list says when no card is printed (a job record with no tools). */
export const NO_RESULT_CARDS = 'No tool card recorded a result.';
