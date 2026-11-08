import React from 'react';
import { ArrowUpRight } from 'lucide-react';
import type { GalleryEntry } from '../../utils/structureGallery';

type NoStructureEntry = Extract<GalleryEntry, { kind: 'none' }>;

/**
 * The clusters a chosen route (or "all clusters") holds that have no structure to draw, one compact row each (T768, the review of 2026-11-08): the cluster, its class,
 * the route's word and the producer's short reason, and a button to its page. The route filter used to choose such a cluster and then say that nothing was chosen.
 * A table in a labelled scroll region; nothing is drawn for no row.
 */
export const ClustersWithoutStructure: React.FC<{ entries: NoStructureEntry[]; onInspectBgc: (id: string) => void }> = ({ entries, onInspectBgc }) => {
  if (entries.length === 0) return null;
  const showReason = entries.some((entry) => entry.why !== null);
  return (
    <div
      role="region"
      aria-label="Clusters without a structure (scrolls sideways on a narrow screen)"
      tabIndex={0}
      className="overflow-x-auto rounded-lg border border-slate-200 dark:border-slate-800 px-3 py-1 focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:outline-none"
    >
      <table className="w-full min-w-[42rem] text-left text-xs border-collapse" data-testid="gallery-no-structure">
        <caption className="sr-only">Clusters of the chosen group that hold no structure: the class, the structure route and the reason the Chemical Structure step recorded</caption>
        <thead>
          <tr className="border-b border-slate-200 dark:border-slate-800 text-slate-600 dark:text-slate-400 font-semibold uppercase tracking-wider text-caption">
            <th scope="col" className="py-2 pr-3">Cluster</th>
            <th scope="col" className="py-2 pr-3">Class</th>
            <th scope="col" className={showReason ? 'py-2 pr-3' : 'py-2'}>Route</th>
            {showReason && <th scope="col" className="py-2">Reason</th>}
          </tr>
        </thead>
        <tbody className="divide-y divide-slate-100 dark:divide-slate-800/60 align-top">
          {entries.map(({ bgc, word, why }) => (
            <tr key={bgc.consolidated_id}>
              <th scope="row" className="py-2 pr-3 text-left font-normal whitespace-nowrap">
                <button
                  type="button"
                  onClick={() => onInspectBgc(bgc.consolidated_id)}
                  aria-label={`Inspect cluster ${bgc.consolidated_id}`}
                  className="inline-flex items-center gap-1 rounded font-mono font-bold text-cyan-700 dark:text-cyan-400 hover:underline cursor-pointer focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:outline-none"
                >
                  <span>{bgc.consolidated_id}</span>
                  <ArrowUpRight className="w-3 h-3 shrink-0" aria-hidden="true" />
                </button>
              </th>
              <td className="py-2 pr-3">
                <span className="px-2 py-0.5 rounded-md text-caption font-semibold bg-slate-100 dark:bg-dark-800 text-slate-800 dark:text-slate-200">{bgc.consensus_class}</span>
              </td>
              <td className={`${showReason ? 'py-2 pr-3' : 'py-2'} font-semibold text-slate-900 dark:text-slate-100 whitespace-nowrap`}>{word}</td>
              {showReason && <td className="py-2 min-w-[16rem] text-slate-800 dark:text-slate-200 [overflow-wrap:anywhere]">{why}</td>}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
};
