import React from 'react';
import type { GoEnrichmentView } from '../../../utils/goTerms';
import { GO_P_STEPS } from '../../../utils/goTerms';
import { ChartScroller } from './ChartScroller';

const DOT_TONES: Readonly<Record<1 | 2 | 3 | 4, string>> = { 1: 'var(--dv-p-1)', 2: 'var(--dv-p-2)', 3: 'var(--dv-p-3)', 4: 'var(--dv-p-4)' };

const Dot: React.FC<{ step: 1 | 2 | 3 | 4; size: number }> = ({ step, size }) => (
  <i aria-hidden="true" className="dv-edge inline-block flex-none rounded-full align-middle" style={{ width: size, height: size, background: DOT_TONES[step] }} />
);

/**
 * The GO terms over-represented among the genes of the clusters of each class, against the genes of all clusters (T804; the function `go_item` of `docs/redesign/tools/build_sections.py`, rule BA-23): a column for
 * each class with a term, a row for each of its lead terms. A cell is a circle whose size is the number of genes of the class that carry the term, printed beside it, and whose shade is the adjusted p-value
 * (four steps, named in the key under the table); a cell with no circle is a term the class does not over-represent. The pipeline did the test: this draws what it recorded. The aspect of a term is its
 * abbreviation, with its name in the tooltip, so no cue is a colour alone.
 */
export const GoEnrichment: React.FC<{ view: GoEnrichmentView; classTone: (classWord: string) => string }> = ({ view, classTone }) => {
  if (view.groups.length === 0 || view.rows.length === 0) return null;
  const caption = 'GO terms over-represented among the genes of the clusters of each class: the number of genes of the class that carry the term, and the adjusted p-value in the title of the cell';
  return (
    <div>
      <ChartScroller label="GO terms over-represented in the clusters of each class">
        <table className="w-full min-w-[640px] border-separate border-spacing-y-0.5 text-xs">
          <caption className="sr-only">{caption}</caption>
          <thead>
            <tr>
              <th scope="col" className="px-1.5 pb-1 text-left align-bottom text-caption font-semibold text-slate-900 dark:text-slate-100">
                GO term
              </th>
              {view.groups.map((group) => (
                <th key={group.group} scope="col" className="whitespace-nowrap px-1.5 pb-1 text-center align-bottom text-caption font-semibold text-slate-900 dark:text-slate-100" title={`${group.annotated.toLocaleString('en-US')} genes with a term in ${group.clusters.toLocaleString('en-US')} clusters`}>
                  <span className="dv-key mr-1.5" style={{ '--c': classTone(group.group) } as React.CSSProperties} aria-hidden="true" />
                  {group.group}
                  <span className="block font-normal text-slate-600 dark:text-slate-400">{group.annotated.toLocaleString('en-US')} genes</span>
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {view.rows.map((row) => (
              <tr key={row.id} className="odd:bg-slate-50 dark:odd:bg-dark-800/60">
                <th scope="row" className="px-1.5 py-0.5 text-left font-normal text-slate-900 dark:text-slate-100">
                  <span className="dv-id mr-2 inline-block whitespace-nowrap rounded px-1.5 font-mono text-caption font-semibold leading-[19px]" style={{ '--c': 'var(--dv-family-other)' } as React.CSSProperties}>
                    {row.id}
                  </span>
                  <span className="font-medium">{row.name}</span>
                  <abbr title={row.long} className="ml-1.5 rounded border border-slate-500 px-0.5 text-caption text-slate-600 no-underline dark:border-slate-400 dark:text-slate-400">
                    {row.short}
                  </abbr>
                </th>
                {row.cells.map((cell, i) => (
                  <td key={view.groups[i].group} title={cell?.title} className="h-[30px] whitespace-nowrap px-1.5 py-0.5 align-middle">
                    {cell !== null && (
                      <span className="inline-flex items-center gap-1.5">
                        <Dot step={cell.step} size={cell.size} />
                        <span className="font-mono text-caption font-medium text-slate-600 dark:text-slate-400">{cell.genes}</span>
                        <span className="sr-only">{cell.title}</span>
                      </span>
                    )}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </ChartScroller>
      <ul aria-label="Key: adjusted p-value and circle size" className="m-0 mt-2 flex list-none flex-wrap gap-x-3.5 gap-y-0.5 p-0 text-caption text-slate-600 dark:text-slate-400">
        <li>Adjusted p</li>
        {[...GO_P_STEPS].reverse().map((step) => (
          <li key={step.step} className="inline-flex items-center gap-1.5">
            <Dot step={step.step} size={12} />
            {step.words}
          </li>
        ))}
        <li>the circle grows with the number of genes, which is printed beside it</li>
      </ul>
    </div>
  );
};
