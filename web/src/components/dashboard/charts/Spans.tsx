import React from 'react';
import { formatCount, spanBox, spanTicks } from '../../../utils/chartGeometry';

export interface SpanRow {
  readonly key: string;
  /** The name of the row (a detector, a cluster), in plain text. */
  readonly label: string;
  /** 1-based inclusive positions on the sequence. */
  readonly start: number;
  readonly end: number;
  readonly tone: string;
  /** Printed at the end of the row: a length, a class. */
  readonly note?: string;
}

/**
 * Spans on ONE axis of the sequence: a ruler in kilobases, then one row for each span with its name, its bar and a note. A span is a bar at its place and width, at least a hair wide, with its
 * two positions in its tooltip; the figure's name lists every span with its positions, so the picture has its numbers as text. No span, nothing.
 */
export const Spans: React.FC<{ name: string; rows: readonly SpanRow[]; low: number; high: number }> = ({ name, rows, low, high }) => {
  if (rows.length === 0 || !(high > low)) return null;
  const ticks = spanTicks(low, high, 6);
  const said = rows.map((row) => `${row.label}: ${formatCount(row.start)} to ${formatCount(row.end)}`).join('; ');
  const grid = 'grid grid-cols-[96px_minmax(0,1fr)_150px] items-center gap-2.5 py-0.5 text-caption max-[699px]:grid-cols-[70px_minmax(0,1fr)]';
  return (
    <div role="img" aria-label={`${name}. ${said}`}>
      <div className={grid} aria-hidden="true">
        <span />
        <div className="relative h-[18px] text-slate-600 dark:text-slate-400">
          {ticks.map((tick, i) => (
            <span
              key={tick.position}
              className={`absolute whitespace-nowrap ${tick.left > 93 ? '-translate-x-full' : tick.left < 7 ? '' : '-translate-x-1/2'} ${i % 2 === 1 ? 'max-[699px]:hidden' : ''}`}
              style={{ left: `${tick.left}%` }}
            >
              {tick.label}
            </span>
          ))}
        </div>
        <span className="max-[699px]:hidden" />
      </div>
      {rows.map((row) => {
        const box = spanBox(row.start, row.end, low, high);
        return (
          <div key={row.key} className={grid}>
            <span className="min-w-0 [overflow-wrap:anywhere] text-slate-900 dark:text-slate-100">{row.label}</span>
            <span className="relative h-3 rounded-sm bg-slate-100 dark:bg-dark-800" aria-hidden="true">
              <i className="dv-edge absolute top-0 h-full rounded-[3px]" style={{ left: `${box.left}%`, width: `${Math.min(box.width, 100 - box.left)}%`, background: row.tone }} title={`${formatCount(row.start)} to ${formatCount(row.end)}`} />
            </span>
            <span className="truncate font-mono text-slate-600 dark:text-slate-400 max-[699px]:hidden">{row.note}</span>
          </div>
        );
      })}
    </div>
  );
};
