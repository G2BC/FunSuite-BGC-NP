import React from 'react';
import { CompoundMark } from '../../common/CompoundMark';
import type { CompoundMarkSpec } from '../../../utils/compoundMarks';

export interface BulletRow {
  readonly key: string;
  readonly label: string;
  /** The limit of the rule of five where the property has one: its place on the strip (0 to 100) and its number. */
  readonly limit: { left: number; text: string } | null;
  readonly marks: readonly { index: number; left: number; text: string }[];
}

/**
 * One strip for each property with a mark for each compound at its value and, where the rule of five has a limit for the property, the limit as a line with its number (T802; the function
 * `bullets` of `docs/redesign/tools/build_sections.py`). The values are printed in the order of the compounds beside each strip, so the marks are never the only way to read a value; each
 * compound is its own colour and shape (`utils/compoundMarks.ts`).
 */
export const Bullets: React.FC<{ name: string; rows: readonly BulletRow[]; names: readonly string[]; marks: readonly CompoundMarkSpec[] }> = ({ name, rows, names, marks }) => {
  if (rows.length === 0) return null;
  return (
    <div role="group" aria-label={name} className="grid gap-1.5">
      {rows.map((row) => (
        <div key={row.key} role="img" aria-label={`${row.label}: ${row.marks.map((mark) => `${names[mark.index]} ${mark.text}`).join(', ')}${row.limit === null ? '' : `; limit ${row.limit.text}`}`} className="grid grid-cols-[minmax(0,8.5rem)_minmax(0,1fr)_auto] items-center gap-2.5 text-xs max-[479px]:grid-cols-[minmax(0,6.5rem)_minmax(0,1fr)_auto]">
          <span className="min-w-0 text-slate-900 [overflow-wrap:anywhere] dark:text-slate-100">{row.label}</span>
          <span className="relative block h-3.5 rounded bg-slate-100 dark:bg-dark-800" aria-hidden="true">
            {row.limit !== null && (
              <i className="absolute inset-y-[-2px] w-0.5 bg-slate-900 dark:bg-slate-100" style={{ left: `${row.limit.left}%` }} title={`Limit of the rule of five: ${row.limit.text}`} />
            )}
            {row.marks.map((mark) => (
              <CompoundMark key={mark.index} spec={marks[mark.index]} className="absolute top-1/2 -translate-x-1/2 -translate-y-1/2" style={{ left: `${mark.left}%` }} />
            ))}
          </span>
          <span className="whitespace-nowrap font-mono text-caption text-slate-900 dark:text-slate-100" aria-hidden="true">
            {row.marks.map((mark) => mark.text).join(' ')}
          </span>
        </div>
      ))}
    </div>
  );
};
