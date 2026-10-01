import React from 'react';
import { TOOL_NOTES_SHOWN, describeToolRun, type ToolRunRow } from '../../utils/toolRuns';

/**
 * One line per tool whose output the consolidation parsed, with what the report recorded for it
 * (`metadata.tool_runs`, T141): its number of raw predictions (`ran, 0 predictions` for a tool that
 * called nothing) and the notes of its run (the CASSIS anchors that gave no cluster, the starfish
 * captains read). A tool with no recorded count shows its name alone. Every string comes from the
 * report; the first `TOOL_NOTES_SHOWN` notes of a tool show and the rest sit behind a disclosure.
 */
export const ToolRunsList: React.FC<{
  rows: ToolRunRow[];
  /** The id of the element that names the list (a heading or the sentence above it). */
  labelledBy: string;
  className?: string;
}> = ({ rows, labelledBy, className = '' }) => (
  <ul
    aria-labelledby={labelledBy}
    data-testid="tool-runs"
    className={`space-y-2 text-sm text-slate-700 dark:text-slate-300 ${className}`}
  >
    {rows.map((row) => {
      const summary = describeToolRun(row);
      const shown = row.notes.slice(0, TOOL_NOTES_SHOWN);
      const hidden = row.notes.slice(TOOL_NOTES_SHOWN);
      return (
        <li key={row.tool} className="min-w-0" data-testid={`tool-run-${row.tool}`}>
          <span className="font-mono font-semibold text-slate-900 dark:text-slate-100">{row.label}</span>
          {summary && <span>: {summary}</span>}
          {shown.length > 0 && (
            <ul className="mt-1 ml-5 list-disc space-y-0.5 text-xs text-slate-700 dark:text-slate-300 [overflow-wrap:anywhere]">
              {shown.map((note, index) => (
                <li key={index}>{note}</li>
              ))}
            </ul>
          )}
          {hidden.length > 0 && (
            <details className="mt-1 ml-5 text-xs text-slate-700 dark:text-slate-300">
              <summary className="cursor-pointer rounded-sm font-semibold text-cyan-700 dark:text-cyan-300 focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:outline-hidden">
                {hidden.length} more note{hidden.length === 1 ? '' : 's'} for {row.label}
              </summary>
              <ul className="mt-1 ml-5 list-disc space-y-0.5 [overflow-wrap:anywhere]">
                {hidden.map((note, index) => (
                  <li key={index}>{note}</li>
                ))}
              </ul>
            </details>
          )}
        </li>
      );
    })}
  </ul>
);
