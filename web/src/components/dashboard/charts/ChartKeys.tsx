import React from 'react';
import { formatCount } from '../../../utils/chartGeometry';

export interface ChartKey {
  /** What the colour stands for, in words. */
  label: React.ReactNode;
  /** A CSS colour. */
  tone: string;
  /** How many the part holds, printed after the label. */
  count?: number;
}

/**
 * The legend of a chart: a swatch and its words for each colour the chart draws, with the number it stands for. The swatch is decorative (`aria-hidden`): the words carry the meaning, so a
 * colour is never the only way to tell a part. A chart draws the keys of the parts it has and no other; with none, nothing.
 */
export const ChartKeys: React.FC<{ keys: readonly ChartKey[]; label?: string; className?: string }> = ({ keys, label = 'Key', className = '' }) => {
  if (keys.length === 0) return null;
  return (
    <ul aria-label={label} className={`mt-2 flex list-none flex-wrap gap-x-3.5 gap-y-0.5 p-0 text-caption text-slate-600 dark:text-slate-400 ${className}`}>
      {keys.map((key, i) => (
        <li key={i} className="inline-flex items-center gap-1.5">
          <span className="dv-key" style={{ '--c': key.tone } as React.CSSProperties} aria-hidden="true" />
          <span>
            {key.label}
            {key.count !== undefined && ` ${formatCount(key.count)}`}
          </span>
        </li>
      ))}
    </ul>
  );
};
