import React, { useId } from 'react';
import { DONOR_INDEPENDENCE_WORDS, donorIndependenceLine, type BgcSummaryView, type DonorIndependenceView } from '../../utils/annotationRecord';
import { EvidenceLevelBadge } from './AnnotationBadges';

/**
 * The run's E1 genes and how many of them stay E1 when the hits to references of the genome's own strain or species are left out (T535 item 4, T437, board decision 56). The numbers are the
 * run's (`metadata.reconciliation.donor_independence`) and the cluster's (`level_counts_independent`), read by `utils/annotationRecord.ts` alone. Board decision 73: the line is data; what the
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

/**
 * A cluster's genes per evidence level when those hits are left out, under its genes per level (the step page's table): the levels that hold a gene, as the first list shows them.
 * A cluster whose summary records none (a gene not assessed, or a report written before T437) draws nothing: the run's line above the table says "not assessed" / "not recorded".
 */
export const LevelsWithoutDonors: React.FC<{ summary: Pick<BgcSummaryView, 'levelsWithoutDonors'> }> = ({ summary }) => {
  const levels = summary.levelsWithoutDonors?.filter((level) => level.count > 0) ?? [];
  if (levels.length === 0) return null;
  return (
    <div className="mt-1.5 space-y-1" data-testid="bgc-annotate-levels-without-donors">
      <span className="block text-caption font-semibold text-slate-700 dark:text-slate-300 [overflow-wrap:anywhere]">{DONOR_INDEPENDENCE_WORDS}</span>
      <ul className="flex flex-wrap gap-x-3 gap-y-1.5 list-none">
        {levels.map((level) => (
          <li key={level.key} className="inline-flex items-baseline gap-1.5">
            <EvidenceLevelBadge level={level.key} />
            <span className="font-mono text-xs font-semibold text-slate-900 dark:text-slate-100">{level.count}</span>
          </li>
        ))}
      </ul>
    </div>
  );
};
