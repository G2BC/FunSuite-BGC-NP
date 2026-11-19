import React from 'react';
import { CompoundMark } from '../../common/CompoundMark';
import type { CompoundMarkSpec } from '../../../utils/compoundMarks';
import { ChartScroller } from './ChartScroller';

export interface MatrixColumn {
  readonly key: string;
  readonly label: string;
  /** The limit of the rule of five, as the number the column's head prints; `null` for a property with none. */
  readonly limit: string | null;
}

export interface MatrixRow {
  readonly key: string;
  readonly name: string;
  readonly mark: CompoundMarkSpec;
  /** One cell for each column: the bar's width in percent of the column's strip, where the limit stands, whether the value is past it and its text; `null` where the compound has no value. */
  readonly cells: readonly ({ width: number; limit: number | null; over: boolean; text: string } | null)[];
}

/**
 * One row for each compound and one strip for each property (T802; the function `property_matrix` of `docs/redesign/tools/build_sections.py`), for a page with more than four compounds, where a
 * radar and bullets would tangle. A bar past the limit of the rule of five carries a flag word in its title and a heavier edge, never colour alone; the value is always printed, and a value of 0 has no bar (a bar of no size says nothing).
 */
export const PropertyMatrix: React.FC<{ caption: string; columns: readonly MatrixColumn[]; rows: readonly MatrixRow[] }> = ({ caption, columns, rows }) => {
  if (rows.length === 0 || columns.length === 0) return null;
  return (
    <ChartScroller label={caption}>
      <table className="w-full min-w-[34rem] border-separate border-spacing-y-0.5 text-xs">
        <caption className="sr-only">{caption}</caption>
        <thead>
          <tr>
            <td />
            {columns.map((column) => (
              <th key={column.key} scope="col" className="px-1.5 pb-1 text-left align-bottom font-medium text-slate-900 dark:text-slate-100">
                {column.label}
                {column.limit !== null && <span className="block text-caption font-normal text-slate-600 dark:text-slate-400">limit {column.limit}</span>}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((row) => (
            <tr key={row.key}>
              <th scope="row" title={row.name} className="max-w-[11rem] whitespace-nowrap pr-2 text-left font-normal text-slate-900 dark:text-slate-100">
                <span className="inline-flex max-w-full items-center gap-1.5">
                  <CompoundMark spec={row.mark} />
                  <span className="overflow-hidden text-ellipsis">{row.name}</span>
                </span>
              </th>
              {row.cells.map((cell, i) => (
                <td key={columns[i].key} className="px-1.5 py-px align-middle">
                  {cell !== null && (
                    <span className="flex items-center gap-1.5">
                      <span className="relative block h-2.5 min-w-0 flex-1 rounded bg-slate-100 dark:bg-dark-800" aria-hidden="true">
                        {cell.limit !== null && <i className="absolute inset-y-[-2px] w-0.5 bg-slate-900 dark:bg-slate-100" style={{ left: `${cell.limit}%` }} />}
                        {cell.width > 0 && (
                          <i className={`dv-edge absolute inset-y-0 left-0 block rounded ${cell.over ? 'border-r-[3px] border-slate-900 dark:border-slate-100' : ''}`} style={{ width: `${cell.width}%`, background: 'var(--dv-bar)' }} title={cell.over ? 'past the limit of the rule of five' : undefined} />
                        )}
                      </span>
                      <span className="font-mono text-caption text-slate-900 dark:text-slate-100">{cell.text}</span>
                    </span>
                  )}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </ChartScroller>
  );
};
