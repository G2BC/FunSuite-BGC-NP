import React, { useRef, useState } from 'react';
import { Archive, ChevronDown, ChevronRight, Download, FileDown } from 'lucide-react';
import { getAnnotationExportUrl } from '../../services/api';
import {
  ARCHIVE_WORDS,
  EXPORTS_DIR,
  EXPORTS_NOT_SERVED,
  EXPORTS_NOT_SERVED_VIEW,
  genbankOf,
  sizeWords,
  type ExportFileView,
  type ExportsView,
} from '../../utils/annotationExports';
import { BGC_ANNOTATE, stepTitle } from '../../utils/steps';
import { RowsStateNote } from '../annotation/RowsStateNote';

/**
 * BGC Annotate's annotated exports as downloads (T368, board decision 51, data dictionary §8.N). `consolidated/` stays as BGC Mining wrote it
 * (Chemical Structure and BGC Annotate read it), so the TSV, GFF3 and GenBank that carry the summaries are the copies BGC Annotate writes in
 * `bgc_annotate/exports/` (T280): the step page offers them, and a cluster's tab offers its own GenBank. Everything shown is the server's
 * listing (`utils/annotationExports.ts`, `GET /api/results/annotation-exports`): a file is offered because it is listed, with the size the
 * server gives, and until the listing is in, when the server refused (its words) or when the dataset was opened from a file the section
 * says which and offers nothing. A download is a plain link: the server answers with an attachment, so the page does not navigate.
 */

const LINK_CLASS =
  'inline-flex max-w-full min-h-[24px] items-center gap-1.5 px-2.5 py-1 rounded-md text-xs font-semibold bg-slate-100 dark:bg-dark-800 hover:bg-slate-200 dark:hover:bg-dark-700 text-slate-900 dark:text-slate-100 border border-slate-500 dark:border-slate-400 transition-colors cursor-pointer focus:outline-none focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400';

/** A download link: its visible text is the file's name and size, which is also its accessible name. */
export const ExportDownloadLink: React.FC<{ href: string; name: string; size: string; icon?: 'file' | 'archive' }> = ({ href, name, size, icon = 'file' }) => (
  <a href={href} download className={LINK_CLASS} data-testid="annotation-export-link">
    {icon === 'archive' ? <Archive className="w-3.5 h-3.5 shrink-0" aria-hidden="true" /> : <Download className="w-3.5 h-3.5 shrink-0" aria-hidden="true" />}
    <span className="min-w-0 font-mono [overflow-wrap:anywhere]">{name}</span>
    <span className="shrink-0 font-normal text-slate-700 dark:text-slate-300">({size})</span>
  </a>
);

const Row: React.FC<{ label: string; meaning: string; children: React.ReactNode }> = ({ label, meaning, children }) => (
  <li className="flex flex-wrap items-start justify-between gap-x-4 gap-y-2" data-testid="annotation-export-row">
    <div className="min-w-0 flex-1 basis-64 space-y-0.5">
      <p className="text-xs font-semibold text-slate-900 dark:text-slate-100">{label}</p>
      <p className="text-caption text-slate-600 dark:text-slate-400 [overflow-wrap:anywhere]">{meaning}</p>
    </div>
    <div className="min-w-0 max-w-full">{children}</div>
  </li>
);

/** The cluster GenBank files, behind a button: a genome has dozens, and the ZIP holds them all. */
const GenbankList: React.FC<{ sampleId: string; files: ExportFileView[] }> = ({ sampleId, files }) => {
  const [open, setOpen] = useState(false);
  return (
    <div className="space-y-2">
      <button
        type="button"
        aria-expanded={open}
        aria-controls="annotation-genbank-list"
        onClick={() => setOpen((value) => !value)}
        className="inline-flex max-w-full items-center gap-1.5 px-2.5 py-1 rounded-md text-xs font-semibold bg-slate-100 dark:bg-dark-800 hover:bg-slate-200 dark:hover:bg-dark-700 text-slate-800 dark:text-slate-200 border border-slate-500 dark:border-slate-400 transition-colors cursor-pointer focus:outline-none focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400"
      >
        {open ? <ChevronDown className="w-3.5 h-3.5 shrink-0" aria-hidden="true" /> : <ChevronRight className="w-3.5 h-3.5 shrink-0" aria-hidden="true" />}
        <span>
          {open ? 'Hide' : 'Show'} the {files.length} GenBank {files.length === 1 ? 'file' : 'files'}
        </span>
      </button>
      {open && (
        <ul id="annotation-genbank-list" className="space-y-1.5 list-none">
          {files.map((entry) => (
            <li key={entry.file}>
              <ExportDownloadLink href={getAnnotationExportUrl(sampleId, entry.file)} name={entry.base} size={entry.size} />
            </li>
          ))}
        </ul>
      )}
    </div>
  );
};

/** The step page's section: the listing's files, the GenBank files and the ZIP, or why there is nothing to offer. */
export const AnnotationExportsCard: React.FC<{ sampleId: string | null; view: ExportsView; onRetry: () => void }> = ({ sampleId, view, onRetry }) => {
  const sectionRef = useRef<HTMLElement>(null);
  // "Ask the server again" is not drawn once the listing is being asked for again, which would drop the focus on the body (WCAG 2.2 SC 2.4.3):
  // the section, a `tabIndex={-1}` target named by its heading that stays mounted through every state, takes it (as BgcEvidenceRows does, T412).
  const askAgain = () => {
    onRetry();
    sectionRef.current?.focus();
  };
  // a listing needs the sample it names a download of: without one the dataset was opened from a file
  const shown = sampleId === null ? EXPORTS_NOT_SERVED_VIEW : view;
  return (
    <section
      ref={sectionRef}
      aria-labelledby="bgc-annotate-exports-heading"
      tabIndex={-1}
      data-testid="annotation-exports"
      className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white/95 dark:bg-dark-900/90 shadow-sm p-4 sm:p-6 space-y-4 scroll-m-4 focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:ring-offset-2 dark:focus-visible:ring-offset-dark-900 focus-visible:outline-none"
    >
      <div className="space-y-1.5">
        <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
          <FileDown className="w-5 h-5 shrink-0 text-cyan-700 dark:text-cyan-400" aria-hidden="true" />
          <h3 id="bgc-annotate-exports-heading" className="text-base font-bold text-slate-900 dark:text-white tracking-tight">
            Annotated TSV, GFF3 and GenBank
          </h3>
        </div>
        <p className="text-xs text-slate-600 dark:text-slate-400 [overflow-wrap:anywhere]">
          {stepTitle(BGC_ANNOTATE)} writes its summaries into copies of the consolidation&apos;s files, in <span className="font-mono">{EXPORTS_DIR}/</span> of the
          sample&apos;s results. The files in <span className="font-mono">consolidated/</span> stay as BGC Mining wrote them (Chemical Structure and{' '}
          {stepTitle(BGC_ANNOTATE)} read them), so these are the annotated outputs.
        </p>
      </div>

      {shown.state === 'listed' && sampleId !== null ? (
        <ul className="space-y-4 list-none">
          {shown.files.map((entry) => (
            <Row key={entry.file} label={entry.label} meaning={entry.meaning}>
              <ExportDownloadLink href={getAnnotationExportUrl(sampleId, entry.file)} name={entry.base} size={entry.size} />
            </Row>
          ))}
          {shown.genbank.length > 0 && (
            <Row
              label={`${shown.genbank[0].label} (${shown.genbank.length} ${shown.genbank.length === 1 ? 'file' : 'files'}, ${sizeWords(shown.genbank.reduce((sum, entry) => sum + entry.bytes, 0))})`}
              meaning={shown.genbank[0].meaning}
            >
              <GenbankList sampleId={sampleId} files={shown.genbank} />
            </Row>
          )}
          <Row label={ARCHIVE_WORDS} meaning={`Every file listed here (${shown.files.length + shown.genbank.length}), each under the sample's name.`}>
            <ExportDownloadLink href={getAnnotationExportUrl(sampleId, shown.archive)} name={shown.archive} size={sizeWords(shown.bytes)} icon="archive" />
          </Row>
        </ul>
      ) : (
        <RowsStateNote
          state={shown.state === 'listed' ? 'not_served' : shown.state}
          note={shown.state === 'listed' ? EXPORTS_NOT_SERVED : shown.note}
          testId="annotation-exports-empty"
          onRetry={askAgain}
        />
      )}
    </section>
  );
};

/**
 * A cluster's own annotated GenBank on its BGC Annotate tab: the link when the listing holds it, otherwise why not (loading, the
 * server's words, "opened from a file", or that BGC Annotate wrote none for this cluster). Compact: one line.
 */
export const ClusterGenbankDownload: React.FC<{ sampleId: string | null; bgcId: string; view: ExportsView }> = ({ sampleId, bgcId, view }) => {
  const shown = sampleId === null ? EXPORTS_NOT_SERVED_VIEW : view;
  const entry = genbankOf(shown, bgcId);
  return (
    <div
      data-testid="cluster-genbank-download"
      data-state={shown.state}
      className="flex flex-wrap items-center gap-x-3 gap-y-2 rounded-2xl border border-slate-200 dark:border-slate-800 bg-white/95 dark:bg-dark-900/90 shadow-sm px-4 py-3 text-xs text-slate-700 dark:text-slate-300"
    >
      <span className="font-semibold text-slate-900 dark:text-slate-100">Annotated GenBank of this cluster</span>
      {shown.state === 'listed' && sampleId !== null ? (
        entry !== null ? (
          <ExportDownloadLink href={getAnnotationExportUrl(sampleId, entry.file)} name={entry.base} size={entry.size} />
        ) : (
          <span className="min-w-0 [overflow-wrap:anywhere]">BGC Annotate wrote no GenBank for this cluster: {EXPORTS_DIR}/clusters/ does not list one.</span>
        )
      ) : shown.state === 'listed' ? null : (
        <span role={shown.state === 'loading' ? 'status' : shown.state === 'error' ? 'alert' : undefined} className="min-w-0 [overflow-wrap:anywhere]">
          {shown.note}
        </span>
      )}
    </div>
  );
};
