import React, { useState } from 'react';
import { ChevronDown, ChevronRight, RotateCw, Rows3 } from 'lucide-react';
import type { ContextRowsView } from '../../utils/annotationRecord';
import { EvidenceRowsTable } from './EvidenceRowsTable';

/**
 * The BGC-level evidence rows of one BGC (T281, spec §3.2, data dictionary §8.E `context_rows`): what an annotator found about
 * the cluster as a whole (antiSMASH's ClusterBlast, KnownClusterBlast and ClusterCompare hits, CASSIS motifs, the BiG-SCAPE
 * family, the MIBiG and FunBGCs hits, CoreFinder's product class, the captain proximity), grouped by annotator and feature
 * type, each group behind a button: a cluster carries up to a few hundred such rows. antiSMASH's TFBS hits are not rows since
 * T370 (bacterial PWMs); a report written before still carries them, and they are shown as recorded. The rows are not in the
 * dataset (T350): the page asks the server for them (`utils/useBgcContextRows.ts`), and until they are in, when the server
 * refused (its words, with a button to ask again), when the dataset was opened from a file or when the run recorded none, the
 * section says which and shows no row.
 */
export const BgcEvidenceRows: React.FC<{ rows: ContextRowsView; onRetry: () => void }> = ({ rows, onRetry }) => {
  const [open, setOpen] = useState<ReadonlySet<string>>(new Set());
  const toggle = (key: string) =>
    setOpen((previous) => {
      const next = new Set(previous);
      if (next.has(key)) next.delete(key);
      else next.add(key);
      return next;
    });
  return (
    <section
      aria-labelledby="bgc-evidence-rows-heading"
      data-testid="bgc-evidence-rows"
      className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white/95 dark:bg-dark-900/90 shadow-sm p-4 sm:p-6 space-y-4"
    >
      <div className="space-y-1">
        <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
          <Rows3 className="w-4 h-4 shrink-0 text-cyan-700 dark:text-cyan-400" aria-hidden="true" />
          <h4 id="bgc-evidence-rows-heading" className="text-sm font-bold text-slate-800 dark:text-slate-100">
            Evidence about the cluster as a whole
          </h4>
          {rows.state === 'rows' && (
            <span className="px-2 py-0.5 rounded-full text-caption font-semibold bg-slate-100 dark:bg-dark-800 text-slate-700 dark:text-slate-300 border border-slate-300 dark:border-slate-600">
              {rows.total} {rows.total === 1 ? 'row' : 'rows'}
            </span>
          )}
        </div>
        <p className="text-xs text-slate-600 dark:text-slate-400">
          BGC-level rows: what the annotators recorded about the cluster, not about one of its genes.
        </p>
      </div>

      {rows.state !== 'rows' ? (
        <div className="space-y-2">
          <p
            data-testid="bgc-evidence-rows-empty"
            data-state={rows.state}
            role={rows.state === 'loading' ? 'status' : rows.state === 'error' ? 'alert' : undefined}
            className={`rounded-xl border p-4 text-xs [overflow-wrap:anywhere] ${
              rows.state === 'error'
                ? 'bg-rose-50 dark:bg-rose-950/30 border-rose-700 dark:border-rose-500 text-rose-900 dark:text-rose-200'
                : 'bg-slate-50 dark:bg-dark-950/60 border-slate-200 dark:border-slate-800 text-slate-700 dark:text-slate-300'
            }`}
          >
            {rows.note}
          </p>
          {rows.state === 'error' && (
            <button
              type="button"
              onClick={onRetry}
              className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-md text-xs font-semibold bg-slate-100 dark:bg-dark-800 hover:bg-slate-200 dark:hover:bg-dark-700 text-slate-800 dark:text-slate-200 border border-slate-300 dark:border-slate-600 transition-colors cursor-pointer focus:outline-none focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400"
            >
              <RotateCw className="w-3.5 h-3.5 shrink-0" aria-hidden="true" />
              <span>Ask the server again</span>
            </button>
          )}
        </div>
      ) : (
        <ul className="space-y-2 list-none">
          {rows.groups.map((group) => {
            const key = `${group.annotator}/${group.featureType}`;
            const isOpen = open.has(key);
            const id = `bgc-evidence-group-${group.annotator}-${group.featureType}`;
            return (
              <li key={key} className="space-y-2">
                <button
                  type="button"
                  aria-expanded={isOpen}
                  aria-controls={id}
                  onClick={() => toggle(key)}
                  className="inline-flex max-w-full items-center gap-1.5 px-2.5 py-1 rounded-md text-xs font-semibold bg-slate-100 dark:bg-dark-800 hover:bg-slate-200 dark:hover:bg-dark-700 text-slate-800 dark:text-slate-200 border border-slate-300 dark:border-slate-600 transition-colors cursor-pointer focus:outline-none focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400"
                >
                  {isOpen ? <ChevronDown className="w-3.5 h-3.5 shrink-0" aria-hidden="true" /> : <ChevronRight className="w-3.5 h-3.5 shrink-0" aria-hidden="true" />}
                  <span className="min-w-0 font-mono [overflow-wrap:anywhere]">
                    {group.annotator} · {group.featureType}
                  </span>
                  <span className="shrink-0 font-normal text-slate-600 dark:text-slate-400">
                    ({group.rows.length} {group.rows.length === 1 ? 'row' : 'rows'})
                  </span>
                </button>
                {isOpen && (
                  <div id={id}>
                    <EvidenceRowsTable rows={group.rows} label={`${group.featureType} rows of ${group.annotator} for this cluster`} />
                  </div>
                )}
              </li>
            );
          })}
        </ul>
      )}
    </section>
  );
};
