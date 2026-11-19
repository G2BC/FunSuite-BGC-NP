import React from 'react';
import { formatCount, niceScale, percentAlong } from '../../../utils/chartGeometry';
import { ChartKey, ChartKeys } from './ChartKeys';

export interface ScatterPoint {
  readonly key: string;
  readonly x: number;
  readonly y: number;
  /** The fill (the class, for example) and the outline of the point; a hollow point has its fill as a ring (the tier, for example). */
  readonly tone: string;
  readonly edge: string;
  readonly hollow?: boolean;
  /** A point that names an item is a link to it. */
  readonly href?: string;
  /** What the point is, with its two values, in words: its accessible name and tooltip. */
  readonly words: string;
}

const PLOT_HEIGHT = 190;

/**
 * A scatter: one point for each item on two axes that start at 0 and end at a round value, the ticks printed, both axes titled. The class of an item is the fill and its legend; the tier is
 * a second cue, the point filled or hollow. Eleven pixels is under the 24 px target of a pointer: each point has a hit area of 24 px around it, and the item is also reachable from the
 * cluster picker. A point with no address is an image with its words. No point, nothing.
 */
export const Scatter: React.FC<{
  name: string;
  points: readonly ScatterPoint[];
  xTitle: string;
  yTitle: string;
  keys?: readonly ChartKey[];
  /** What the legend says beyond the colours (the filled and hollow points, for example): drawn after the keys. */
  legend?: React.ReactNode;
  format?: (tick: number) => string;
}> = ({ name, points, xTitle, yTitle, keys = [], legend, format = formatCount }) => {
  if (points.length === 0) return null;
  const x = niceScale(Math.max(...points.map((p) => p.x)));
  const y = niceScale(Math.max(...points.map((p) => p.y)));
  return (
    <div>
      <div role="group" aria-label={name} className="relative pb-[34px] pl-[34px] pr-3.5">
        <div aria-hidden="true" className="absolute left-0 top-0 w-[28px] text-caption text-slate-600 dark:text-slate-400" style={{ height: PLOT_HEIGHT }}>
          {y.ticks.map((tick) => (
            <span key={tick} className="absolute right-0 translate-y-1/2" style={{ bottom: `${percentAlong(tick, y.max)}%` }}>
              {format(tick)}
            </span>
          ))}
        </div>
        <div
          className="relative border-b border-l border-slate-500 dark:border-slate-400"
          style={{ height: PLOT_HEIGHT, background: 'repeating-linear-gradient(to top, transparent 0 calc(25% - 1px), var(--dv-line) calc(25% - 1px) 25%)' }}
        >
          {points.map((point) => {
            const className = `dv-point${point.hollow ? ' dv-point-open' : ''}`;
            const style = { left: `${percentAlong(point.x, x.max)}%`, bottom: `${percentAlong(point.y, y.max)}%`, '--c': point.tone, '--e': point.edge } as React.CSSProperties;
            return point.href !== undefined ? (
              <a key={point.key} href={point.href} className={className} style={style} aria-label={point.words} title={point.words} />
            ) : (
              <span key={point.key} role="img" className={className} style={style} aria-label={point.words} title={point.words} />
            );
          })}
        </div>
        <div aria-hidden="true" className="absolute bottom-3.5 left-[34px] right-3.5 h-4 text-caption text-slate-600 dark:text-slate-400">
          {x.ticks.map((tick, i) => (
            <span key={tick} className={`absolute ${i === x.ticks.length - 1 ? '-translate-x-full' : '-translate-x-1/2'}`} style={{ left: `${percentAlong(tick, x.max)}%` }}>
              {format(tick)}
            </span>
          ))}
        </div>
        <span className="absolute left-[38px] top-0 text-caption text-slate-600 dark:text-slate-400">{yTitle}</span>
        <span className="absolute -bottom-0.5 right-0 text-caption text-slate-600 dark:text-slate-400">{xTitle}</span>
      </div>
      <ChartKeys keys={keys} label={`Key: ${name}`} />
      {legend}
    </div>
  );
};
