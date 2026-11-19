import React from 'react';
import { formatCount } from '../../../utils/chartGeometry';
import { ChartKeys } from './ChartKeys';
import { PartsBar, Parts, sumParts } from './PartsBar';

export interface StackedRow {
  readonly key: string;
  readonly label: React.ReactNode;
  readonly parts: Parts;
}

/**
 * One stacked bar for each row, all on one scale (the largest row), with the total of the row at its end and the legend of the parts below with their totals. A row whose parts are all 0 is
 * not drawn: a bar of nothing says nothing. `scale` fixes the length of the full bar when several charts must share one.
 */
export const StackedBars: React.FC<{
  name: string;
  rows: readonly StackedRow[];
  tones: Readonly<Record<string, string>>;
  words: Readonly<Record<string, string>>;
  scale?: number;
  /** Lay the rows out in as many columns as the width holds, each at least 22rem wide (a panel as wide as the page), the legend below them all. */
  columns?: boolean;
}> = ({ name, rows, tones, words, scale, columns = false }) => {
  const kept = rows.filter((row) => sumParts(row.parts) > 0);
  if (kept.length === 0) return null;
  const top = scale ?? Math.max(...kept.map((row) => sumParts(row.parts)));
  const keys = Object.keys(tones)
    .map((k) => ({ label: words[k] ?? k, tone: tones[k], count: kept.reduce((sum, row) => sum + (row.parts[k] ?? 0), 0) }))
    .filter((key) => key.count > 0);
  return (
    <div role="group" aria-label={name}>
      <div className={columns ? '[column-gap:2rem] [columns:3_22rem]' : undefined}>
        {kept.map((row) => (
          <div key={row.key} className="break-inside-avoid grid grid-cols-[minmax(0,7.5rem)_minmax(0,1fr)_1.75rem] items-center gap-2.5 py-[3px] text-xs sm:grid-cols-[minmax(0,11rem)_minmax(0,1fr)_1.75rem]">
            <span className="min-w-0 [overflow-wrap:anywhere] text-slate-900 dark:text-slate-100">{row.label}</span>
            <PartsBar parts={row.parts} tones={tones} words={words} top={top} />
            <b className="text-right font-semibold text-slate-900 dark:text-slate-100">{formatCount(sumParts(row.parts))}</b>
          </div>
        ))}
      </div>
      <ChartKeys keys={keys} label={`Key: ${name}`} />
    </div>
  );
};
