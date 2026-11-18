import React from 'react';
import { barWidth, formatCount, percentWords } from '../../../utils/chartGeometry';
import { nodeText } from './nodeText';

export interface RankedRow {
  readonly key: string;
  readonly label: React.ReactNode;
  readonly count: number;
  /** A CSS colour for this bar; the section's own tone where none is given. */
  readonly tone?: string;
  /** What the row's tooltip says beyond its label and count. */
  readonly title?: string;
}

/** A label longer than this wraps inside a box of this many characters, so a long recorded name never pushes the bars out of their column. */
const LONG_LABEL = 34;

/**
 * A ranked list as a table (horizontal bars): the label, a bar and the count, one row each. The TABLE is the chart's text alternative and the bar only adds the comparison, so the bar is
 * `aria-hidden` and the count is always printed; with `total`, the share of the total follows the count. The bars share one scale, the largest row's count; a count of 0 has no bar.
 */
export const RankedBars: React.FC<{ name: string; rows: readonly RankedRow[]; total?: number }> = ({ name, rows, total }) => {
  if (rows.length === 0) return null;
  const top = Math.max(...rows.map((row) => row.count));
  return (
    <table className="w-full border-collapse text-xs">
      <caption className="sr-only">{name}</caption>
      <thead className="sr-only">
        <tr>
          <th scope="col">Name</th>
          <th scope="col">Share of the largest</th>
          <th scope="col">Count</th>
        </tr>
      </thead>
      <tbody>
        {rows.map((row) => (
          <tr key={row.key} title={row.title}>
            <th scope="row" className="w-px py-0.5 pr-3 text-left align-middle font-normal text-slate-900 dark:text-slate-100 max-[479px]:w-[56%] max-[479px]:whitespace-normal">
              <span className={nodeText(row.label).length > LONG_LABEL ? 'inline-block w-[30ch] whitespace-normal align-middle leading-snug max-[479px]:w-auto' : 'whitespace-nowrap max-[479px]:whitespace-normal'}>
                {row.label}
              </span>
            </th>
            <td aria-hidden="true" className="py-0.5 align-middle">
              {row.count > 0 && <i className="dv-edge block h-2.5 rounded-r-[3px]" style={{ width: `${barWidth(row.count, top)}%`, background: row.tone ?? 'var(--dv-bar)' }} />}
            </td>
            <td className="w-px whitespace-nowrap py-0.5 pl-2.5 text-right align-middle font-semibold text-slate-900 dark:text-slate-100">
              {formatCount(row.count)}
              {total !== undefined && <span className="ml-1.5 text-caption font-normal text-slate-600 dark:text-slate-400">{percentWords(row.count, total)}</span>}
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  );
};
