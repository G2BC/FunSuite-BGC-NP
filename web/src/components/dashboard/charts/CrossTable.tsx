import React from 'react';
import { HEAT_CLASS, formatCount, heatStep, percentWords, shareOf } from '../../../utils/chartGeometry';
import { nodeText } from './nodeText';
import { ChartScroller } from './ChartScroller';

export interface CrossRow {
  readonly key: string;
  readonly label: React.ReactNode;
}

/**
 * The same items counted by TWO readings (secretion class by number of membrane helices, evidence level by role): the cell of a row and a column is how many items have both, shaded by
 * its share of its row, with the total of each row at the end of it and the total of each column and of all at the foot. The cells are counts, so a person reads the table and the shade only
 * compares; a cell with no item is blank. `values[r][c]` is the count of row r and column c.
 */
export const CrossTable: React.FC<{
  caption: string;
  corner: React.ReactNode;
  rows: readonly CrossRow[];
  cols: readonly CrossRow[];
  values: readonly (readonly number[])[];
}> = ({ caption, corner, rows, cols, values }) => {
  if (rows.length === 0 || cols.length === 0) return null;
  const at = (r: number, c: number): number => values[r]?.[c] ?? 0;
  const rowTotal = (r: number): number => cols.reduce((sum, _col, c) => sum + at(r, c), 0);
  const colTotal = (c: number): number => rows.reduce((sum, _row, r) => sum + at(r, c), 0);
  const total = rows.reduce((sum, _row, r) => sum + rowTotal(r), 0);
  const headClass = 'whitespace-nowrap px-0.5 pb-0.5 text-center align-bottom text-caption font-medium text-slate-600 dark:text-slate-400';
  const totalClass = 'px-0.5 text-right font-mono text-caption font-semibold leading-[28px] text-slate-600 dark:text-slate-400';
  return (
    <ChartScroller label={caption}>
      <table className="w-full min-w-[300px] border-separate border-spacing-0.5 text-xs">
        <caption className="sr-only">{caption}</caption>
        <thead>
          <tr>
            <th scope="col" className="px-0.5 pb-0.5 text-left align-bottom text-caption font-medium leading-tight text-slate-600 dark:text-slate-400">
              {corner}
            </th>
            {cols.map((col) => (
              <th key={col.key} scope="col" className={headClass}>
                {col.label}
              </th>
            ))}
            <th scope="col" className={`${headClass} !text-right`}>
              All
            </th>
          </tr>
        </thead>
        <tbody>
          {rows.map((row, r) => (
            <tr key={row.key}>
              <th scope="row" className="px-0.5 text-left text-caption font-normal leading-tight text-slate-900 dark:text-slate-100">
                {row.label}
              </th>
              {cols.map((col, c) => {
                const n = at(r, c);
                if (!(n > 0)) return <td key={col.key} className="h-[28px] min-w-[28px] p-0" />;
                return (
                  <td
                    key={col.key}
                    className={`dv-edge ${HEAT_CLASS[heatStep(shareOf(n, rowTotal(r)))]} h-[28px] min-w-[28px] rounded-[3px] p-0 text-center font-mono text-caption font-medium leading-[28px]`}
                    title={`${nodeText(row.label)}, ${nodeText(col.label)}: ${formatCount(n)} (${percentWords(n, rowTotal(r))} of the row)`}
                  >
                    {formatCount(n)}
                  </td>
                );
              })}
              <td className={totalClass}>{formatCount(rowTotal(r))}</td>
            </tr>
          ))}
        </tbody>
        <tfoot>
          <tr>
            <th scope="row" className="px-0.5 text-left text-caption font-normal text-slate-900 dark:text-slate-100">
              All
            </th>
            {cols.map((col, c) => (
              <td key={col.key} className={totalClass}>
                {formatCount(colTotal(c))}
              </td>
            ))}
            <td className={totalClass}>{formatCount(total)}</td>
          </tr>
        </tfoot>
      </table>
    </ChartScroller>
  );
};
