import React, { useRef } from 'react';
import { PackageOpen } from 'lucide-react';
import { getFinalOutputBgcUrl, getFinalOutputFileUrl } from '../../services/api';
import {
  FINAL_BGC_GENBANK_ABSENT,
  FINAL_BGC_GENBANK_LABEL,
  FINAL_BGC_GENBANK_SIZE,
  FINAL_DIR,
  FINAL_NOT_SERVED,
  FINAL_NOT_SERVED_VIEW,
  finalHasGenbank,
  type FinalView,
} from '../../utils/finalOutputFiles';
import { ExportDownloadLink } from './AnnotationExports';
import { RowsStateNote } from '../annotation/RowsStateNote';

/**
 * The sample's final output as downloads (T621): the merged JSON, the whole sequence as GenBank and GFF3 and the TSV tables of `h_final_output/`.
 * Everything shown is the server's listing (`utils/finalOutputFiles.ts`, `GET /api/results/final-output`): a file is offered because it is listed, with the
 * size the server gives; until the listing is in, when the server refused (its words: a 404 names the command that writes the folder) or when the dataset
 * was opened from a file, the section says which and offers nothing. A download is a plain link: the server answers with an attachment.
 */
export const FinalOutputCard: React.FC<{ sampleId: string | null; view: FinalView; onRetry: () => void }> = ({ sampleId, view, onRetry }) => {
  const sectionRef = useRef<HTMLElement>(null);
  // "Ask the server again" is not drawn once the listing is asked for again, which would drop the focus on the body (WCAG 2.2 SC 2.4.3): the section, a
  // `tabIndex={-1}` target named by its heading that stays mounted through every state, takes it.
  const askAgain = () => {
    onRetry();
    sectionRef.current?.focus();
  };
  const shown = sampleId === null ? FINAL_NOT_SERVED_VIEW : view;
  return (
    <section
      ref={sectionRef}
      aria-labelledby="final-output-heading"
      tabIndex={-1}
      data-testid="final-output"
      className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white/95 dark:bg-dark-900/90 shadow-sm p-4 sm:p-6 space-y-4 scroll-m-4 focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:ring-offset-2 dark:focus-visible:ring-offset-dark-900 focus-visible:outline-none"
    >
      <div className="space-y-1.5">
        <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
          <PackageOpen className="w-5 h-5 shrink-0 text-cyan-700 dark:text-cyan-400" aria-hidden="true" />
          <h3 id="final-output-heading" className="text-base font-bold text-slate-900 dark:text-white tracking-tight">
            Final output
          </h3>
        </div>
        <p className="text-xs text-slate-600 dark:text-slate-400 [overflow-wrap:anywhere]">
          The deliverables of the sample are in <span className="font-mono">{FINAL_DIR}/</span> of its results: the merged report of every step that ran, the whole
          sequence as GenBank and GFF3 and the tables, written once after the last step.
        </p>
      </div>
      {shown.state === 'listed' && sampleId !== null ? (
        <ul className="space-y-4 list-none">
          {shown.files.map((file) => (
            <li key={file.name} className="flex flex-wrap items-start justify-between gap-x-4 gap-y-2" data-testid="final-output-row">
              <div className="min-w-0 flex-1 basis-64 space-y-0.5">
                <p className="text-xs font-semibold text-slate-900 dark:text-slate-100">{file.label}</p>
                {file.meaning && <p className="text-caption text-slate-600 dark:text-slate-400 [overflow-wrap:anywhere]">{file.meaning}</p>}
              </div>
              <div className="min-w-0 max-w-full">
                <ExportDownloadLink href={getFinalOutputFileUrl(sampleId, file.name)} name={file.name} size={file.size} />
              </div>
            </li>
          ))}
        </ul>
      ) : (
        <RowsStateNote
          state={shown.state === 'listed' ? 'not_served' : shown.state}
          note={shown.state === 'listed' ? FINAL_NOT_SERVED : shown.note}
          testId="final-output-empty"
          onRetry={askAgain}
        />
      )}
    </section>
  );
};

/**
 * One cluster's GenBank on its BGC page (T623, D-O5): the final GenBank sliced to the cluster's region on request, so no per-cluster file is stored. A plain link
 * when the listing holds the whole-sequence GenBank, otherwise the state the listing is in (loading, the server's words, "opened from a file", or that none is listed).
 */
export const FinalBgcGenbankLink: React.FC<{ sampleId: string | null; bgcId: string; view: FinalView }> = ({ sampleId, bgcId, view }) => {
  const shown = sampleId === null ? FINAL_NOT_SERVED_VIEW : view;
  return (
    <div
      data-testid="final-bgc-genbank"
      data-state={shown.state}
      className="flex flex-wrap items-center gap-x-3 gap-y-2 rounded-2xl border border-slate-200 dark:border-slate-800 bg-white/95 dark:bg-dark-900/90 shadow-sm px-4 py-3 text-xs text-slate-700 dark:text-slate-300"
    >
      <span className="font-semibold text-slate-900 dark:text-slate-100">{FINAL_BGC_GENBANK_LABEL}</span>
      {shown.state === 'listed' && sampleId !== null ? (
        finalHasGenbank(shown) ? (
          <ExportDownloadLink href={getFinalOutputBgcUrl(sampleId, bgcId)} name={`${sampleId}_${bgcId}.gbk`} size={FINAL_BGC_GENBANK_SIZE} />
        ) : (
          <span className="min-w-0 [overflow-wrap:anywhere]">{FINAL_BGC_GENBANK_ABSENT}</span>
        )
      ) : shown.state === 'listed' ? null : (
        <span role={shown.state === 'loading' ? 'status' : shown.state === 'error' ? 'alert' : undefined} className="min-w-0 [overflow-wrap:anywhere]">
          {shown.note}
        </span>
      )}
    </div>
  );
};
