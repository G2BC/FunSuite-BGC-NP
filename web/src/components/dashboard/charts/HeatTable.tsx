import React from 'react';
import { HEAT_CLASS, formatCount, heatStep, percentWords, shareOf } from '../../../utils/chartGeometry';
import { nodeText } from './nodeText';
import { ChartScroller } from './ChartScroller';

export interface HeatRow {
  readonly key: string;
  readonly label: React.ReactNode;
  /** One count for each column. */
  readonly values: readonly number[];
}

export interface HeatColumn {
  readonly key: string;
  readonly label: React.ReactNode;
}

/**
 * A heat table: one row for each item and one column for each reading, each cell its COUNT shaded by its share of its row (five steps, `dv-heat-0` to `-4`, each holding its text at 4.5:1 in both
 * themes). The count is printed in every cell, so the shade only adds the comparison; a cell with no count is left blank, not a 0. The column heads are written upright to keep the table narrow.
 * It scrolls inside its own region where the panel is narrower than the table; `stretch` makes it as wide as the panel, its columns sharing the width (a table of few columns in a wide panel).
 */
export const HeatTable: React.FC<{ caption: string; rows: readonly HeatRow[]; cols: readonly HeatColumn[]; stretch?: boolean }> = ({ caption, rows, cols, stretch = false }) => {
  if (rows.length === 0 || cols.length === 0) return null;
  const head = Math.min(220, Math.max(...cols.map((col) => nodeText(col.label).length)) * 7 + 14);
  return (
    <ChartScroller label={caption}>
      <table className={`table-fixed border-separate border-spacing-0.5 text-xs${stretch ? ' w-full' : ''}`} style={{ minWidth: 168 + 28 * cols.length }}>
        <caption className="sr-only">{caption}</caption>
        <thead>
          <tr>
            <td className="w-[168px]" />
            {cols.map((col) => (
              <th key={col.key} scope="col" className="p-0 align-bottom font-medium text-slate-900 dark:text-slate-100" style={{ height: head }}>
                <span className="dv-upright mx-auto block w-[18px]">{col.label}</span>
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((row) => {
            const total = row.values.reduce((sum, n) => sum + (n > 0 ? n : 0), 0);
            return (
              <tr key={row.key}>
                <th scope="row" className="p-0 pr-2 text-left font-normal text-slate-900 [overflow-wrap:anywhere] dark:text-slate-100">
                  {row.label}
                </th>
                {cols.map((col, c) => {
                  const n = row.values[c] ?? 0;
                  if (!(n > 0)) return <td key={col.key} className="h-[30px] p-0" />;
                  return (
                    <td
                      key={col.key}
                      className={`dv-edge ${HEAT_CLASS[heatStep(shareOf(n, total))]} h-[30px] rounded-[3px] p-0 text-center font-mono text-caption font-medium`}
                      title={`${nodeText(col.label)}: ${formatCount(n)} (${percentWords(n, total)} of the row)`}
                    >
                      {formatCount(n)}
                    </td>
                  );
                })}
              </tr>
            );
          })}
        </tbody>
      </table>
    </ChartScroller>
  );
};
