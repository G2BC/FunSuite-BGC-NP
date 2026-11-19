import React from 'react';
import type { LucideIcon } from 'lucide-react';
import { useBgcData } from '../../context/BgcDataContext';
import { sampleNameOfKey } from '../../utils/resultsFolders';
import { pageLinkProps } from '../../utils/openBgc';
import { wholeSampleRoute } from '../../utils/viewRoute';

/**
 * "No Consolidated Dataset Loaded": what a page shows when no dataset is open at all (no sample id), with the way to Home and the
 * processed samples the server lists. The Dashboard, Explorer and Discovery pages each spell this screen out; a page added later
 * (BGC Annotate's, T351) uses this one. A dataset that IS loaded but holds no BGC is `NoBgcNotice`'s case, not this one's.
 */
export const NoDatasetScreen: React.FC<{
  icon: LucideIcon;
  /** Completes "To ...": what the person wants to do with a dataset. */
  to: string;
}> = ({ icon: Icon, to }) => {
  const { availableSamples } = useBgcData();
  return (
    <div className="py-16 max-w-2xl mx-auto text-center space-y-6">
      <div className="w-20 h-20 rounded-3xl bg-cyan-500/10 dark:bg-cyan-500/20 text-cyan-700 dark:text-cyan-500 flex items-center justify-center mx-auto border border-cyan-500/30 shadow-xl">
        <Icon className="w-10 h-10" aria-hidden="true" />
      </div>
      <div className="space-y-2">
        <h2 className="text-2xl font-black text-slate-900 dark:text-white tracking-tight">No Consolidated Dataset Loaded</h2>
        <p className="text-sm text-slate-600 dark:text-slate-400 leading-relaxed max-w-lg mx-auto">
          To {to}, please upload a fungal genome sequence or launch the pipeline from the Home page.
        </p>
      </div>
      <div>
        <a
          {...pageLinkProps('#/')}
          className="inline-flex items-center gap-2 px-6 py-3 rounded-xl bg-gradient-to-r from-cyan-500 to-indigo-400 hover:from-cyan-400 hover:to-indigo-500 text-slate-950 font-black text-sm shadow-lg shadow-cyan-500/25 transition cursor-pointer focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:ring-offset-2 dark:focus-visible:ring-offset-dark-900 focus-visible:outline-none"
        >
          <span>Go to Home (Upload &amp; Execute) &rarr;</span>
        </a>
      </div>

      {availableSamples.length > 0 && (
        <div className="pt-6 border-t border-slate-200 dark:border-slate-800 space-y-3">
          <p className="text-xs font-semibold text-slate-700 dark:text-slate-300">Or load an available processed dataset:</p>
          <div className="flex flex-wrap items-center justify-center gap-2.5">
            {availableSamples.map((s) => (
              <a
                key={s.id}
                {...pageLinkProps(wholeSampleRoute(s.id, 'dashboard'))}
                className={`inline-flex max-w-full items-center gap-2 px-4 py-2.5 rounded-xl bg-white dark:bg-dark-900 border border-slate-300 dark:border-slate-700 hover:border-cyan-500 hover:bg-cyan-50/50 dark:hover:bg-dark-800 text-xs font-mono font-bold text-slate-900 dark:text-slate-100 transition cursor-pointer shadow-sm focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:outline-none${s.unreadable ? ' flex-wrap' : ''}`}
              >
                <span className="text-cyan-700 dark:text-cyan-400 max-w-full break-words">{sampleNameOfKey(s.id)}</span>
                {s.organism && (
                  <span className="font-sans font-normal text-slate-600 dark:text-slate-400 max-w-full break-words">
                    ({s.organism})
                  </span>
                )}
                <span className="inline-flex max-w-full items-center gap-2">
                  {s.unreadable && (
                    <span className="font-sans font-normal text-rose-800 dark:text-rose-300 min-w-0 [overflow-wrap:anywhere] text-left">
                      (unreadable: {s.error})
                    </span>
                  )}
                  <span className="text-cyan-700 dark:text-cyan-400 font-bold">&rarr;</span>
                </span>
              </a>
            ))}
          </div>
        </div>
      )}
    </div>
  );
};
