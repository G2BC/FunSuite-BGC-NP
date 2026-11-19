import React from 'react';
import { isBlank } from '../../../utils/panelFlow';

/**
 * A line of figures above a chart (T802; the function `figures` of `docs/redesign/tools/build_sections.py`): a number in bold and what it counts. A figure with no value is not drawn (null is never
 * zero), and a line with no figure is not drawn at all.
 */
export const FigureLine: React.FC<{ items: readonly { value: React.ReactNode; label: string }[] }> = ({ items }) => {
  const shown = items.filter((item) => !isBlank(item.value));
  if (shown.length === 0) return null;
  return (
    <p className="mb-2 mt-0 flex flex-wrap gap-x-4 gap-y-0.5 text-xs text-slate-600 dark:text-slate-400">
      {shown.map((item) => (
        <span key={item.label}>
          <b className="text-sm font-semibold text-slate-900 dark:text-slate-100">{item.value}</b> {item.label}
        </span>
      ))}
    </p>
  );
};

/** The heading of a block inside a panel: a panel with two charts names each. */
export const SubHeading: React.FC<{ children: React.ReactNode }> = ({ children }) => (
  <h4 className="mb-1 mt-3 text-caption font-semibold text-slate-600 first:mt-0 dark:text-slate-400">{children}</h4>
);

/** A row of key and value in a panel: the left a label in the muted tone, the right the value. */
export const FactRows: React.FC<{ rows: readonly { label: string; value: React.ReactNode }[]; label: string }> = ({ rows, label }) => {
  if (rows.length === 0) return null;
  return (
    <dl aria-label={label} className="m-0 text-xs">
      {rows.map((row, i) => (
        <div key={`${row.label}:${i}`} className="grid grid-cols-[132px_minmax(0,1fr)] gap-3 border-b border-slate-200 py-[3px] last:border-b-0 dark:border-slate-800">
          <dt className="min-w-0 text-slate-600 [overflow-wrap:anywhere] dark:text-slate-400">{row.label}</dt>
          <dd className="m-0 min-w-0 font-medium text-slate-900 [overflow-wrap:anywhere] dark:text-slate-100">{row.value}</dd>
        </div>
      ))}
    </dl>
  );
};
