import React, { useRef } from 'react';
import { FileDown } from 'lucide-react';
import { getGenePredictionFileUrl } from '../../services/api';
import { FILES_DIR, FILES_NOT_SERVED, FILES_NOT_SERVED_VIEW, type FilesView } from '../../utils/genePredictionFiles';
import { GENE_PREDICTION, stepTitle } from '../../utils/steps';
import { ExportDownloadLink } from '../common/AnnotationExports';
import { RowsStateNote } from '../annotation/RowsStateNote';

/**
 * Gene Prediction's files as downloads (T553): the annotated GenBank BGC Mining reads, the GFF3, the proteins, the rejected models and the report. Everything
 * shown is the server's listing (`utils/genePredictionFiles.ts`, `GET /api/results/gene-prediction-files`): a file is offered because it is listed,
 * with the size the server gives; until the listing is in, when the server refused (its words) or when the dataset was opened from a file, the
 * section says which and offers nothing. A download is a plain link: the server answers with an attachment, so the page does not navigate.
 */
export const GenePredictionFilesCard: React.FC<{ sampleId: string | null; view: FilesView; onRetry: () => void }> = ({ sampleId, view, onRetry }) => {
  const sectionRef = useRef<HTMLElement>(null);
  // "Ask the server again" is not drawn once the listing is being asked for again, which would drop the focus on the body (WCAG 2.2 SC 2.4.3): the
  // section, a `tabIndex={-1}` target named by its heading that stays mounted through every state, takes it (as the annotation exports do).
  const askAgain = () => {
    onRetry();
    sectionRef.current?.focus();
  };
  const shown = sampleId === null ? FILES_NOT_SERVED_VIEW : view;
  return (
    <section
      ref={sectionRef}
      aria-labelledby="gene-prediction-files-heading"
      tabIndex={-1}
      data-testid="gene-prediction-files"
      className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white/95 dark:bg-dark-900/90 shadow-sm p-4 sm:p-6 space-y-4 scroll-m-4 focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:ring-offset-2 dark:focus-visible:ring-offset-dark-900 focus-visible:outline-none"
    >
      <div className="space-y-1.5">
        <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
          <FileDown className="w-5 h-5 shrink-0 text-cyan-700 dark:text-cyan-400" aria-hidden="true" />
          <h3 id="gene-prediction-files-heading" className="text-base font-bold text-slate-900 dark:text-white tracking-tight">
            Annotated GenBank, GFF3 and proteins
          </h3>
        </div>
        <p className="text-xs text-slate-600 dark:text-slate-400 [overflow-wrap:anywhere]">
          {stepTitle(GENE_PREDICTION)} writes its files into <span className="font-mono">{FILES_DIR}/</span> of the sample&apos;s results. The GenBank is the
          input record with the predicted genes added: it is the file BGC Mining reads when a job asks for the step.
        </p>
      </div>
      {shown.state === 'listed' && sampleId !== null ? (
        <ul className="space-y-4 list-none">
          {shown.files.map((file) => (
            <li key={file.role} className="flex flex-wrap items-start justify-between gap-x-4 gap-y-2" data-testid="gene-prediction-file-row">
              <div className="min-w-0 flex-1 basis-64 space-y-0.5">
                <p className="text-xs font-semibold text-slate-900 dark:text-slate-100">{file.label}</p>
                {file.meaning && <p className="text-caption text-slate-600 dark:text-slate-400 [overflow-wrap:anywhere]">{file.meaning}</p>}
              </div>
              <div className="min-w-0 max-w-full">
                <ExportDownloadLink href={getGenePredictionFileUrl(sampleId, file.role)} name={file.name} size={file.size} />
              </div>
            </li>
          ))}
        </ul>
      ) : (
        <RowsStateNote
          state={shown.state === 'listed' ? 'not_served' : shown.state}
          note={shown.state === 'listed' ? FILES_NOT_SERVED : shown.note}
          testId="gene-prediction-files-empty"
          onRetry={askAgain}
        />
      )}
    </section>
  );
};
