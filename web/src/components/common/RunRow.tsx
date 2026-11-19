import React from 'react';
import type { AvailableSample } from '../../context/BgcDataContext';
import { pageLinkProps } from '../../utils/openBgc';
import { wholeSampleRoute } from '../../utils/viewRoute';

/**
 * One completed run of the Home page's list: a whole one-line LINK to the sample's dashboard (T795: the sample is read from the address, so opening it is navigation, and the row is a real
 * `<a href>` that opens in a new tab with the middle button) with the sample's name, its organism and strain and an arrow (T630).
 * The server's own runs and the runs of an opened results folder (T759) are drawn by this one row; `label` is what the row prints (the sample's
 * name: a sample of an opened folder is keyed `<folder id>/<name>`, and the key is never shown) and `from` the folder it came from, said in the
 * accessible name. A run the server could not read (`unreadable`) is the same row and says why.
 */
export const RunRow: React.FC<{ sample: AvailableSample; label: string; from?: string }> = ({ sample: s, label, from }) => (
  <a
    {...pageLinkProps(wholeSampleRoute(s.id, 'dashboard'))}
    className="w-full text-left flex items-center gap-2 min-h-8 px-2 py-1 rounded-xl bg-white dark:bg-dark-900 border border-slate-200 dark:border-slate-800 hover:border-cyan-500 hover:bg-cyan-50/50 dark:hover:bg-dark-850 cursor-pointer transition group focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:outline-none focus-visible:-outline-offset-2"
    aria-label={
      s.unreadable
        ? `Sample ${label} cannot be read: ${s.error}. Open it to see the reason.`
        : `Load completed run for sample ${label}${from ? ` from ${from}` : ''}`
    }
  >
    <div className="min-w-0 flex-1">
      <div className="flex items-baseline gap-x-2 min-w-0">
        <span className="text-xs font-semibold text-slate-800 dark:text-slate-200 group-hover:text-cyan-700 dark:group-hover:text-cyan-300 transition shrink-0 font-mono">
          {label}
        </span>
        {!s.unreadable && (s.organism || s.strain) && (
          <span className="text-caption text-slate-600 dark:text-slate-400 truncate min-w-0">
            (<em className="text-slate-700 dark:text-slate-300">{s.organism}</em>
            {s.organism && s.strain && ' '}
            {s.strain && <span>{s.strain}</span>})
          </span>
        )}
      </div>
      {s.unreadable && (
        <div className="text-caption text-rose-800 dark:text-rose-300 break-words [overflow-wrap:anywhere]">
          <span className="font-bold">Unreadable dataset:</span> {s.error}
        </div>
      )}
    </div>
    <span
      className={`text-caption font-mono shrink-0 font-bold ${
        s.unreadable ? 'text-rose-800 dark:text-rose-300' : 'text-cyan-700 dark:text-cyan-400'
      }`}
    >
      {s.unreadable ? 'Details →' : 'Load →'}
    </span>
  </a>
);
