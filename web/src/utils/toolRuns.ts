import type { ConsolidatedSampleReport, ToolRun } from '../types/bgc';
import { formatToolDisplayName } from './colorScales.ts';

/**
 * What the consolidation recorded about each tool whose output it parsed (T141,
 * `ConsolidatedSampleReport.metadata.tool_runs`). `tools_detected` is only the names, and a tool that
 * ran and called nothing is in it, so a view cannot tell "CASSIS ran and predicted no cluster" from
 * "CASSIS contributed predictions" without the count. Everything here reads what the report
 * recorded: a tool with no entry (CoreFinder, which only annotates; every tool of a report older
 * than T141) is listed by name with no count, never with an invented one.
 */

/** How many notes a tool shows before the rest sit behind a disclosure. */
export const TOOL_NOTES_SHOWN = 3;

export interface ToolRunRow {
  /** The name as the report spells it (`tools_detected`, `tool_runs` key). */
  tool: string;
  /** The name for display (`antiSMASH_8` reads `antiSMASH`). */
  label: string;
  /** Raw predictions the parser returned; `null` when the report holds no entry for the tool. */
  predictions: number | null;
  notes: string[];
}

/** The well-formed entries of `metadata.tool_runs`, by tool name; `{}` when the report has none. */
export function readToolRuns(report: Pick<ConsolidatedSampleReport, 'metadata'>): Record<string, ToolRun> {
  const raw = report.metadata?.tool_runs;
  if (!raw || typeof raw !== 'object' || Array.isArray(raw)) return {};
  const runs: Record<string, ToolRun> = {};
  for (const [tool, entry] of Object.entries(raw as Record<string, unknown>)) {
    if (!entry || typeof entry !== 'object') continue;
    const { predictions, notes } = entry as { predictions?: unknown; notes?: unknown };
    if (typeof predictions !== 'number' || !Number.isInteger(predictions) || predictions < 0) continue;
    runs[tool] = {
      predictions,
      notes: Array.isArray(notes) ? notes.filter((n): n is string => typeof n === 'string' && n.trim() !== '') : [],
    };
  }
  return runs;
}

/** Whether the report carries `tool_runs` at all (a report older than T141 does not). */
export const hasToolRuns = (report: Pick<ConsolidatedSampleReport, 'metadata'>): boolean =>
  Object.keys(readToolRuns(report)).length > 0;

/**
 * One row per tool of `tools_detected` (in that order) and then any `tool_runs` entry it does not
 * name, each with the recorded count and notes.
 */
export function toolRunRows(
  report: Pick<ConsolidatedSampleReport, 'metadata' | 'tools_detected'>
): ToolRunRow[] {
  const runs = readToolRuns(report);
  const names = [...(report.tools_detected ?? [])];
  for (const tool of Object.keys(runs)) if (!names.includes(tool)) names.push(tool);
  return names.map((tool) => ({
    tool,
    label: formatToolDisplayName(tool),
    predictions: runs[tool]?.predictions ?? null,
    notes: runs[tool]?.notes ?? [],
  }));
}

/**
 * The count of a row in words: `ran, 0 predictions` for a tool that called nothing, `1 prediction`
 * / `<n> predictions` otherwise, and `null` when the report holds no count for the tool.
 */
export function describeToolRun(row: Pick<ToolRunRow, 'predictions'>): string | null {
  if (row.predictions === null) return null;
  if (row.predictions === 0) return 'ran, 0 predictions';
  return `${row.predictions} prediction${row.predictions === 1 ? '' : 's'}`;
}
