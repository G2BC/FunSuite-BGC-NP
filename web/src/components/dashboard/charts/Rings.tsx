import React from 'react';
import { formatCount, partsWords, percentWords, ringArcs } from '../../../utils/chartGeometry';

export interface RingPart {
  readonly key: string;
  readonly label: string;
  readonly count: number;
  readonly tone: string;
}

/**
 * Concentric rings, the largest outside: a compact picture of a ranking of up to eight parts, read from the list beside it (label, count, share of the parts shown). Each ring is an arc of
 * three quarters of a circle at most, in proportion to the largest, over a track; an outline under the arc (`--dv-edge`) keeps a pale tone an object of 3:1. A count of 0 has no ring. The list keeps at least `legendMin` px beside the picture and goes under it where the panel is narrower, so a word of it is never broken.
 */
export const Rings: React.FC<{ name: string; parts: readonly RingPart[]; legendMin?: number }> = ({ name, parts, legendMin = 190 }) => {
  const shown = parts.slice(0, 8).filter((part) => part.count > 0);
  if (shown.length === 0) return null;
  const arcs = ringArcs(parts.slice(0, 8).map((part) => part.count));
  const total = shown.reduce((sum, part) => sum + part.count, 0);
  return (
    <div className="flex flex-wrap items-center gap-4">
      <div className="h-[140px] w-[140px] flex-none" role="img" aria-label={`${name}: ${partsWords(shown)}`}>
        <svg width="140" height="140" viewBox="0 0 140 140" aria-hidden="true">
          {arcs.map((arc) => {
            const part = parts[arc.index];
            return (
              <g key={part.key} transform="rotate(-90 70 70)" fill="none" strokeLinecap="round">
                <circle cx="70" cy="70" r={arc.radius} stroke="var(--dv-tone-5)" strokeWidth="5" />
                <circle cx="70" cy="70" r={arc.radius} stroke="var(--dv-edge)" strokeWidth="6.5" strokeDasharray={`${arc.dash.toFixed(1)} ${arc.circumference.toFixed(1)}`} />
                <circle cx="70" cy="70" r={arc.radius} stroke={part.tone} strokeWidth="4" strokeDasharray={`${arc.dash.toFixed(1)} ${arc.circumference.toFixed(1)}`} />
              </g>
            );
          })}
        </svg>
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
