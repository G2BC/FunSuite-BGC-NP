import React from 'react';
import type { CaptainsView } from '../../../utils/genomeBgcPrediction';
import { bgcLinkProps } from '../../../utils/openBgc';
import { formatCount } from '../../../utils/chartGeometry';
import { ChartScroller } from '../charts/ChartScroller';
import { CHART_LINK } from '../charts/chartLink';

/**
 * The starfish calls of a genome, each with the nearest cluster on its contig (T804; the function `captains_table` of `docs/redesign/tools/build_dashboards.py`, rule BM-14): the gene and its family, the contig
 * with the span and the strand, and the nearest cluster the report records a distance for, as a link to the cluster's Starship Machinery view with the distance, the side and the orientation the producer
 * recorded (`utils/starshipMachinery.ts`; the browser computes none). A call with no cluster on its contig has an empty cell. Under the table, how many clusters have a captain within the distance the report
 * was consolidated with, said only where the report records that distance.
 */
export const CaptainsTable: React.FC<{ view: CaptainsView }> = ({ view }) => (
  <div>
    <ChartScroller label={view.title}>
      <table className="w-full min-w-[320px] border-collapse text-xs">
        <caption className="sr-only">{view.title} found by starfish, each with the nearest cluster on its contig</caption>
        <thead>
          <tr>
            {['Gene and family', 'Contig', 'Nearest cluster on the contig'].map((heading) => (
              <th key={heading} scope="col" className="px-1.5 pb-1 text-left align-bottom text-caption font-medium text-slate-600 dark:text-slate-400">
                {heading}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {view.rows.map((row) => (
            <tr key={row.geneId} className="border-t border-slate-200 align-top dark:border-slate-800">
              <td className="whitespace-nowrap px-1.5 py-1.5 font-mono text-slate-900 dark:text-slate-100">
                {row.geneId}
                <span className="block text-caption text-slate-600 dark:text-slate-400">{row.family}</span>
              </td>
              <td className="px-1.5 py-1.5 font-mono text-slate-900 [overflow-wrap:anywhere] dark:text-slate-100">
                {row.contig}
                <span className="block whitespace-nowrap text-caption text-slate-600 dark:text-slate-400">
                  {row.span}
                  {row.strand}
                </span>
              </td>
              <td className="px-1.5 py-1.5 text-slate-900 dark:text-slate-100">
                {row.nearest !== null && (
                  <>
                    <a {...bgcLinkProps(row.nearest.clusterId, 'mobilome')} className={`font-mono ${CHART_LINK}`}>
                      {row.nearest.shortId}
                    </a>
                    <span className="block whitespace-nowrap text-caption text-slate-600 dark:text-slate-400">{row.nearest.view.distance}</span>
                    {[row.nearest.view.side, row.nearest.view.orientation.state === 'same' || row.nearest.view.orientation.state === 'opposite' ? row.nearest.view.orientation.chipText : null]
                      .filter((words): words is string => words !== null)
                      .map((words) => (
                        <span key={words} className="block text-caption text-slate-600 dark:text-slate-400">
                          {words}
                        </span>
                      ))}
                  </>
                )}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </ChartScroller>
    {view.reach !== null && view.within !== null && (
      <p className="m-0 mt-1.5 flex items-baseline justify-between gap-3 border-t border-slate-200 pt-1.5 text-xs text-slate-600 dark:border-slate-800 dark:text-slate-400">
        <span>Clusters with one within {formatCount(view.reach)} bp</span>
        <b className="font-semibold text-slate-900 dark:text-slate-100">{formatCount(view.within)}</b>
      </p>
    )}
  </div>
);
