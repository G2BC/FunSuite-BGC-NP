import React from 'react';
import { DONUT, donutSectors, formatCount, partsWords, percentWords } from '../../../utils/chartGeometry';

export interface DonutPart {
  readonly key: string;
  /** The words of the legend line (may carry a swatch or an abbreviation). */
  readonly label: React.ReactNode;
  /** The same in plain text, for the picture's name. */
  readonly plain: string;
  readonly count: number;
  /** A CSS colour. */
  readonly tone: string;
}

/**
 * A donut: one sector for each part with a count above zero, clockwise from the top, the total in the middle and, beside it, the table of the parts with their counts and shares (a list: the
 * picture is its image, the list is its text; `legendMin` is the least width the list keeps beside the picture, below which it goes under it). Each sector is outlined (`--dv-edge`) so a pale tone is still an object of 3:1. No part, or all of 0, draws nothing.
 */
export const Donut: React.FC<{ name: string; parts: readonly DonutPart[]; centre: React.ReactNode; centreLabel: string; small?: boolean; legendMin?: number }> = ({ name, parts, centre, centreLabel, small = false, legendMin = 190 }) => {
  const shown = parts.filter((part) => part.count > 0);
  const total = shown.reduce((sum, part) => sum + part.count, 0);
  if (shown.length === 0) return null;
  const sectors = donutSectors(shown.map((part) => part.count));
  return (
    <div className="flex flex-wrap items-center gap-4">
      <div className="relative h-[140px] w-[140px] flex-none" role="img" aria-label={`${name}: ${partsWords(shown.map((p) => ({ label: p.plain, count: p.count })))}`}>
        <svg width={DONUT.size} height={DONUT.size} viewBox={`0 0 ${DONUT.size} ${DONUT.size}`} aria-hidden="true">
          {sectors.map((sector) => (
            <path key={shown[sector.index].key} d={sector.d} fillRule={sector.evenOdd ? 'evenodd' : undefined} fill={shown[sector.index].tone} stroke="var(--dv-edge)" strokeWidth="1" strokeLinejoin="round" />
          ))}
        </svg>
        <div className="absolute inset-0 flex flex-col items-center justify-center">
          <b className={`${small ? 'text-base' : 'text-2xl'} font-semibold leading-none text-slate-900 dark:text-slate-100`}>{centre}</b>
          <span className="text-caption text-slate-600 dark:text-slate-400">{centreLabel}</span>
        </div>
      </div>
      <ul className="m-0 min-w-0 list-none p-0 text-xs" style={{ flex: `1 1 ${legendMin}px` }}>
        {shown.map((part) => (
          <li key={part.key} className="grid grid-cols-[10px_minmax(0,1fr)_auto_2.5rem] items-center gap-2 py-px">
            <span className="dv-key" style={{ '--c': part.tone } as React.CSSProperties} aria-hidden="true" />
            <span className="[overflow-wrap:anywhere]">{part.label}</span>
            <b className="font-semibold">{formatCount(part.count)}</b>
            <span className="text-right text-caption text-slate-600 dark:text-slate-400">{percentWords(part.count, total)}</span>
          </li>
        ))}
      </ul>
    </div>
  );
};
