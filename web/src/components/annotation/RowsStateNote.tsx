import React from 'react';
import { RotateCw } from 'lucide-react';

/**
 * What a section of evidence rows says while it has no row to show (T350, T352): the rows are on their way (`loading`, a status), the
 * server refused or could not be read (`error`, an alert in the server's own words, with a button to ask again), the dataset was opened
 * from a file so there is no sample to ask (`not_served`) or the run recorded none (`none`). The one place the state is drawn, in both
 * themes, for the BGC-level rows (`BgcEvidenceRows`) and a gene's rows (`AnnotationEvidenceDrawer`); nothing is invented in its place.
 */
export const RowsStateNote: React.FC<{
  state: 'loading' | 'error' | 'not_served' | 'none';
  note: string;
  testId: string;
  onRetry?: () => void;
}> = ({ state, note, testId, onRetry }) => (
  <div className="space-y-2">
    <p
      data-testid={testId}
      data-state={state}
      role={state === 'loading' ? 'status' : state === 'error' ? 'alert' : undefined}
      className={`rounded-xl border p-4 text-xs [overflow-wrap:anywhere] ${
        state === 'error'
          ? 'bg-rose-50 dark:bg-rose-950/30 border-rose-700 dark:border-rose-500 text-rose-900 dark:text-rose-200'
          : 'bg-slate-50 dark:bg-dark-950/60 border-slate-200 dark:border-slate-800 text-slate-700 dark:text-slate-300'
      }`}
    >
      {note}
    </p>
    {state === 'error' && onRetry && (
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
);
