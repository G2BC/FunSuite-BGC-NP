import React from 'react';
import { FolderSearch } from 'lucide-react';
import { useBgcData } from '../../context/BgcDataContext';
import { pageLinkProps } from '../../utils/openBgc';
import { splitSampleKey } from '../../utils/resultsFolders';
import { RunRow } from './RunRow';

/**
 * The page of an address that names no sample the app can show (T795, `docs/redesign/proposal.md` §6.6 and §6.9): the address names none (an old address in a tab that showed no
 * results), or names one the server holds no results for, or whose dataset it could not read. It says which, in the server's own words when it has some, and lists the samples the
 * server has as links to their dashboards, so the way on is one click. It is no results page: it has no navigation strip of the run and never shows a launcher by accident.
 */
export const NoSamplePage: React.FC<{ asked: string; reason: string }> = ({ asked, reason }) => {
  const { availableSamples } = useBgcData();
  return (
    <section aria-labelledby="no-sample-heading" data-testid="no-sample-page" className="py-12 max-w-2xl mx-auto space-y-5">
      <div className="flex items-start gap-3">
        <div className="w-12 h-12 shrink-0 rounded-2xl bg-rose-500/10 text-rose-700 dark:text-rose-400 flex items-center justify-center border border-rose-500/20">
          <FolderSearch className="w-6 h-6" aria-hidden="true" />
        </div>
        <div className="min-w-0 space-y-1.5">
          <h1 id="no-sample-heading" className="text-xl font-bold text-slate-900 dark:text-white tracking-tight">
            No results at this address
          </h1>
          {asked !== '' && (
            <p className="text-xs text-slate-700 dark:text-slate-300 break-words [overflow-wrap:anywhere]">
              The address asks for the sample <span className="font-mono font-semibold">{splitSampleKey(asked).name}</span>.
            </p>
          )}
          <p className="text-xs text-slate-600 dark:text-slate-400 break-words [overflow-wrap:anywhere]">{reason}</p>
        </div>
      </div>

      <div>
        <a
          {...pageLinkProps('#/')}
          className="inline-flex items-center gap-2 px-4 py-2 rounded-xl bg-white border border-slate-300 hover:bg-slate-100 text-xs font-semibold text-slate-800 dark:bg-dark-800 dark:border-slate-700 dark:hover:bg-dark-750 dark:text-slate-200 cursor-pointer focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:outline-none"
        >
          <span>Go to Home &rarr;</span>
        </a>
      </div>

      {availableSamples.length > 0 && (
        <div className="pt-4 border-t border-slate-200 dark:border-slate-800 space-y-2">
          <h2 className="text-sm font-bold text-slate-900 dark:text-white">Samples this server has</h2>
          <div
            role="region"
            aria-label="Samples this server has (scrolls when long)"
            tabIndex={0}
            className="space-y-1 max-h-72 overflow-y-auto pr-1 focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:outline-none"
          >
            {availableSamples.map((s) => (
              <RunRow key={s.id} sample={s} label={splitSampleKey(s.id).name} from={s.folderPath} />
            ))}
          </div>
        </div>
      )}
    </section>
  );
};
