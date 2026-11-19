import React from 'react';
import type { MachineryView } from '../../../utils/starshipDashboard';
import { ChartScroller } from '../charts/ChartScroller';
import { StateMark } from './StateMark';

/**
 * Starfish's six gene families as a checklist by state (T801; the function `machinery_matrix` of `docs/redesign/tools/build_visual.py`, rule GP-12): a row for each family, one mark for each of its
 * loci in the column of the state of the gene on it, and the number of loci at the end (a family with none says "no locus"). The mark is a shape and the column has the state's word, so a state is
 * never told by colour alone; the count of each cell is its screen-reader text. A state no locus has is not a column.
 */
export const MachineryTable: React.FC<{ view: MachineryView }> = ({ view }) => (
  <ChartScroller label="Machinery by family and state">
    <table className="w-full min-w-[300px] border-collapse text-xs">
      <caption className="sr-only">Loci of each starfish gene family by the state of the gene on them; one mark is one locus</caption>
      <thead>
        <tr>
          <td />
          {view.states.map((state) => (
            <th key={state.state} scope="col" className="py-1 pr-2 text-left align-middle text-caption font-medium text-slate-900 dark:text-slate-100">
              <span className="inline-flex items-center gap-1">
                <StateMark state={state.state} />
                {state.word}
              </span>
            </th>
          ))}
          <th scope="col" className="py-1 text-right text-caption font-medium text-slate-900 dark:text-slate-100">
            Loci
          </th>
        </tr>
      </thead>
      <tbody>
        {view.rows.map((row) => (
          <tr key={row.family} className={row.loci === 0 ? 'text-slate-600 dark:text-slate-400' : 'text-slate-900 dark:text-slate-100'}>
            <th scope="row" className={`py-[5px] pr-2 text-left align-middle ${row.loci === 0 ? 'font-normal' : 'font-medium'}`}>
              {row.words}
            </th>
            {view.states.map((state) => {
              const loci = row.states.find((entry) => entry.state === state.state)?.loci ?? 0;
              return (
                <td key={state.state} className="py-[5px] pr-2 align-middle">
                  <span className="inline-flex items-center gap-[3px]">
                    {Array.from({ length: loci }, (_, i) => (
                      <StateMark key={i} state={state.state} size={16} />
                    ))}
                  </span>
                  {loci > 0 && <span className="sr-only">{loci}</span>}
                </td>
              );
            })}
            <td className="whitespace-nowrap py-[5px] text-right align-middle font-mono">{row.loci === 0 ? 'no locus' : row.loci}</td>
          </tr>
        ))}
      </tbody>
    </table>
  </ChartScroller>
);
