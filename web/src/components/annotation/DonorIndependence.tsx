import React, { useId } from 'react';
import { donorIndependenceLine, type DonorIndependenceView } from '../../utils/annotationRecord';

/**
 * The run's E1 genes and how many of them stay E1 when the hits to references of the genome's own strain or species are left out (T535 item 4, T437, board decision 56). The numbers are the
 * run's (`metadata.reconciliation.donor_independence`), read by `utils/annotationRecord.ts` alone. Drawn by the dashboard's BGC Annotate card; the BGC Annotate step page draws one set of level counts only (T772b). Board decision 73: the line is data; what the
 * second number is, and why a run could not assess it, are the tooltip (with the same words in an `sr-only` description), never a sentence of the page.
 */
export const DonorIndependenceLine: React.FC<{ view: DonorIndependenceView; testId: string }> = ({ view, testId }) => {
  const descriptionId = useId();
  const line = donorIndependenceLine(view);
  if (line === null) return null;
  return (
    <p data-testid={testId} data-state={view.state}>
      <span title={line.title} aria-describedby={descriptionId} className="text-xs text-slate-800 dark:text-slate-200 [overflow-wrap:anywhere]">
        {line.words}
      </span>
      <span id={descriptionId} className="sr-only">
        {line.title}
      </span>
    </p>
  );
};
