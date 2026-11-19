import React from 'react';

export interface LollipopRow {
  readonly key: string;
  readonly name: string;
  /** 0 to 1. */
  readonly value: number;
  /** The row reaches the floor: it counts. */
  readonly counts: boolean;
}

/**
 * A ranked list of probabilities on a scale of 0 to 1 with a line at the floor a class counts from (CHAMOIS: 0.9; T802, the function `lollipop` of the mock-up tool): the name, a bar and the
 * probability as a number, the classes that count in bold. The table is the chart's text alternative; the bar is decoration and the number is always printed.
 */
export const Lollipop: React.FC<{ name: string; rows: readonly LollipopRow[]; floor: number }> = ({ name, rows, floor }) => {
  if (rows.length === 0) return null;
  return (
    <table className="w-full border-collapse text-xs">
      <caption className="sr-only">{name}</caption>
      <thead className="sr-only">
        <tr>
          <th scope="col">Class</th>
          <th scope="col">Probability</th>
          <th scope="col">Value</th>
        </tr>
      </thead>
      <tbody>
        {rows.map((row) => (
          <tr key={row.key}>
            <th scope="row" className={`py-px pr-3 text-left text-slate-900 [overflow-wrap:anywhere] dark:text-slate-100 ${row.counts ? 'font-semibold' : 'font-normal'}`}>
              {row.name}
            </th>
            <td aria-hidden="true" className="relative w-[40%] py-px align-middle max-[479px]:w-[28%]">
              <span className="relative block h-2.5 rounded bg-slate-100 dark:bg-dark-800">
                <i className="dv-edge absolute inset-y-0 left-0 block rounded" style={{ width: `${Math.min(100, Math.max(0, row.value * 100))}%`, background: row.counts ? 'var(--dv-bar)' : 'var(--dv-tone-3)' }} />
                <i className="absolute inset-y-[-2px] w-0.5 bg-slate-900 dark:bg-slate-100" style={{ left: `${floor * 100}%` }} />
              </span>
            </td>
            <td className="w-px whitespace-nowrap py-px pl-2.5 text-right font-mono font-semibold text-slate-900 dark:text-slate-100">{row.value.toFixed(2)}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
};
