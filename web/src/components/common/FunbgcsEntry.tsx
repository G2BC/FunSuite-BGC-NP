import React from 'react';
import { ExternalLink } from 'lucide-react';
import {
  FUNBGCS_ENTRY_LABEL,
  funbgcsEntryTitle,
  funbgcsEntryUrl,
  type FunbgcsEntryView,
} from '../../utils/funbgcs';

/**
 * FunBGCeX's own "Similar BGC" of a BGC (T134): an entry of the FunBGCs database, shown apart from
 * the MIBiG hit and never labelled MIBiG. Data comes from `funbgcsEntryOf()` (utils/funbgcs).
 */

/** Compact tag for a table cell: the entry's id, with the full statement as its tooltip. */
export const FunbgcsEntryChip: React.FC<{ view: FunbgcsEntryView }> = ({ view }) => (
  <span
    className="inline-flex items-center gap-1 px-1.5 py-0.5 rounded border border-slate-500 dark:border-slate-500 bg-slate-50 dark:bg-dark-800 text-caption text-slate-700 dark:text-slate-300 cursor-help"
    title={funbgcsEntryTitle(view.entry)}
  >
    <span>FunBGCs</span>
    <span className="font-mono font-semibold">{view.entry.accession}</span>
  </span>
);

/** The entry with its FunBGCs page link (as FunBGCeX's own report links it), score and provenance. */
export const FunbgcsEntryCard: React.FC<{ view: FunbgcsEntryView }> = ({ view }) => {
  const { entry, fromMibigField } = view;
  const url = funbgcsEntryUrl(entry.accession);
  const headingId = `funbgcs-entry-${entry.accession}`;
  return (
    <section
      aria-labelledby={headingId}
      className="rounded-2xl border border-slate-300 dark:border-slate-700 bg-white/80 dark:bg-dark-900/80 p-5 space-y-3"
    >
      <div className="flex flex-wrap items-center gap-2">
        <h4 id={headingId} className="text-sm font-semibold text-slate-800 dark:text-slate-200">
          FunBGCeX Similar BGC (FunBGCs database)
        </h4>
        <span className="px-2 py-0.5 rounded-full border border-slate-500 dark:border-slate-500 bg-slate-50 dark:bg-dark-800 text-caption font-medium text-slate-700 dark:text-slate-300">
          {FUNBGCS_ENTRY_LABEL}, not a MIBiG hit
        </span>
      </div>

      <dl className="grid grid-cols-1 sm:grid-cols-[auto_1fr] gap-x-4 gap-y-1 text-xs">
        <dt className="text-slate-600 dark:text-slate-400">Entry</dt>
        <dd className="font-mono font-semibold text-slate-800 dark:text-slate-200">
          {url ? (
            <a
              href={url}
              target="_blank"
              rel="noreferrer"
              className="inline-flex items-center gap-1 text-cyan-700 dark:text-cyan-300 underline hover:text-cyan-900 dark:hover:text-cyan-200 focus:outline-hidden focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 rounded"
              aria-label={`${entry.accession}, entry of the FunBGCs database (opens in a new tab)`}
            >
              <span>{entry.accession}</span>
              <ExternalLink className="w-3.5 h-3.5" aria-hidden="true" />
            </a>
          ) : (
            entry.accession
          )}
        </dd>
        <dt className="text-slate-600 dark:text-slate-400">Metabolite</dt>
        <dd className="text-slate-800 dark:text-slate-200">{entry.description || 'not reported'}</dd>
        <dt className="text-slate-600 dark:text-slate-400">FunBGCeX similarity score</dt>
        <dd className="font-mono text-slate-800 dark:text-slate-200">
          {typeof entry.similarity === 'number' ? entry.similarity : 'not reported'}
        </dd>
        <dt className="text-slate-600 dark:text-slate-400">Provenance</dt>
        <dd className="font-mono text-slate-800 dark:text-slate-200">{entry.method ?? 'not declared'}</dd>
      </dl>

      <p className="text-xs text-slate-600 dark:text-slate-400">
        FunBGCeX compares each BGC with the FunBGCs database it ships (average identity of the genes hit x genes
        hit / genes of the entry). The entry is FunBGCeX&apos;s own match, not a MIBiG reference cluster, and it does
        not make the BGC a known cluster here.
        {fromMibigField &&
          ' This report was written before FunSuite kept the entry in its own field: it is stored in mibig_top_hit and is read here as the FunBGCs entry it is. Consolidate the sample again to have the MIBiG search cover the BGC.'}
      </p>
    </section>
  );
};
