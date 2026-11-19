import React from 'react';
import { HEAT_CLASS, shadeAbove } from '../../../utils/chartGeometry';
import { MATRIX_LABEL_PX, clusterMatrixMinWidth } from '../../../utils/tableWidths';
import { ChartKeys } from './ChartKeys';
import type { ChartKey } from './ChartKeys';
import { ChartScroller } from './ChartScroller';
import { CHART_LINK } from './chartLink';

export interface MatrixColumn {
  readonly key: string;
  /** The item's id, written upright over the column (or in the title of its band, where there are too many columns for an id each). */
  readonly id: string;
  /** Where the column goes: a column that names a cluster is a link to it. */
  readonly href: string;
  /** What the column's band is, in words, for the title and the accessible name. */
  readonly title: string;
  /** The tone of the band under the column's head. */
  readonly band: string;
}

export interface MatrixRow {
  readonly key: string;
  readonly name: string;
  /** How many columns have a value in the row, printed in the last column. */
  readonly count: number;
  /** One value for each column, `null` where the column has none. */
  readonly cells: readonly (number | null)[];
}

/**
 * A table of one row for each class and one column for each cluster (T805; the `heat mini banded` table of `docs/redesign/tools/build_sections.py`): a filled cell is a class the tool called
 * for the cluster, shaded by its probability from the floor (the palest step) to 1 (the darkest), and every filled cell holds its number for a screen reader and its tooltip. With more
 * columns than `bandedAbove` the head of a column is a band of the colour of its cluster's class, a link named by the cluster, and the legend names the bands; with fewer it is the cluster's id written upright. The
 * table scrolls inside its own labelled region where the panel is narrower than the table. The last column counts the clusters of the row.
 */
export const ClusterMatrix: React.FC<{
  caption: string;
  columns: readonly MatrixColumn[];
  rows: readonly MatrixRow[];
  floor: number;
  banded: boolean;
  bandKeys?: readonly ChartKey[];
  /** The word over the last column. */
  countHead?: string;
}> = ({ caption, columns, rows, floor, banded, bandKeys = [], countHead = 'Clusters' }) => {
  if (columns.length === 0 || rows.length === 0) return null;
  const head = Math.min(120, Math.max(...columns.map((col) => col.id.length)) * 7.4 + 12);
  return (
    <div>
      <ChartScroller label={caption}>
        <div className="p-1">
          <table className="w-full table-fixed border-separate border-spacing-[2px] text-xs" style={{ minWidth: clusterMatrixMinWidth(columns.length, banded) }}>
            <caption className="sr-only">{caption}</caption>
            <thead>
              <tr>
                <td style={{ width: MATRIX_LABEL_PX }} />
                {columns.map((col) => (
                  <th key={col.key} scope="col" className="p-0 align-bottom font-normal" style={banded ? undefined : { height: head }} title={`${col.id}: ${col.title}`}>
                    {banded ? (
                      <a
                        href={col.href}
                        aria-label={`${col.id}, ${col.title}`}
                        className="dv-edge mx-auto block h-2.5 w-full rounded-[2px] focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:outline-none"
                        style={{ background: col.band }}
                      />
                    ) : (
                      <a href={col.href} className={`${CHART_LINK} dv-upright mx-auto block w-[18px] font-mono text-caption`}>
                        {col.id}
                      </a>
                    )}
                  </th>
                ))}
                <th scope="col" className="w-14 p-0 pl-1 text-right align-bottom text-caption font-medium text-slate-600 dark:text-slate-400">
                  {countHead}
                </th>
              </tr>
            </thead>
            <tbody>
              {rows.map((row) => (
                <tr key={row.key}>
                  <th scope="row" className="p-0 pr-2 text-left font-normal text-slate-900 [overflow-wrap:anywhere] dark:text-slate-100">
                    {row.name}
                  </th>
                  {columns.map((col, c) => {
                    const value = row.cells[c];
                    if (value === null || value === undefined) return <td key={col.key} className="h-[18px] rounded-[3px] bg-slate-100 p-0 dark:bg-slate-800" />;
                    return (
                      <td key={col.key} className={`dv-edge ${HEAT_CLASS[shadeAbove(value, floor)]} h-[18px] rounded-[3px] p-0`} title={`${col.id}, ${row.name}: ${value.toFixed(2)}`}>
                        <span className="sr-only">{value.toFixed(2)}</span>
                      </td>
                    );
                  })}
                  <td className="p-0 pl-1 text-right font-mono text-caption font-medium text-slate-900 dark:text-slate-100">{row.count}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </ChartScroller>
      <ChartKeys keys={bandKeys} label={`Key of the bands: ${caption}`} />
    </div>
  );
};
