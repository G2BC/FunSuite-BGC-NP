import React, { useMemo } from 'react';
import { useBgcData } from '../../context/BgcDataContext';
import type { ConsolidatedBGC } from '../../types/bgc';
import { annotationCell, bgcAnnotateStates } from '../../utils/annotationRecord';
import { BGC_ANNOTATE, stepTitle } from '../../utils/steps';
import { AnnotationRoleChip } from './AnnotationBadges';

/**
 * BGC Annotate's summary of one cluster in the cell of a table that lists clusters (T368, board decision 42 C223: its results reach the
 * pages that show the pipeline's results): the BGC Explorer, the dashboard's top hits and the Chemical Classification and Bioactivity &
 * Properties tables; the GCF network's drawer says the same in a row of its own (`BgcAnnotateRow`, `BgcAnnotateLine`). The cell is the
 * cluster's tab in small: its genes, the roles that hold one (the coloured chips, each with its count) and the share of genes of unknown
 * role. Every word is `utils/annotationRecord.ts`'s `annotationCell`. Data first (T436 item 1, board decisions 73 and 84): a cluster with no
 * summary draws NOTHING, no "Not computed" sentence and no role or count (an absent annotation is never drawn as a finding), unless the dataset
 * records that reconciliation, which writes the summaries, FAILED: then the cell is the short recorded cause (`failure`). The full sentence is
 * on the cluster's BGC Annotate tab and the step page.
 */
const FAILURE_CLASSES = 'text-caption font-semibold text-rose-900 dark:text-rose-200 [overflow-wrap:anywhere] whitespace-normal';

/** The run's record of how BGC Annotate ended (`metadata.bgc_annotate`), for the cell: the only state a cluster with no summary still names. */
function useAnnotateStates() {
  const { report, servedSampleId } = useBgcData();
  return useMemo(() => bgcAnnotateStates(report?.metadata, servedSampleId !== null), [report?.metadata, servedSampleId]);
}

export const BgcAnnotateCell: React.FC<{ bgc: ConsolidatedBGC }> = ({ bgc }) => {
  const cell = annotationCell(bgc, useAnnotateStates());
  if (cell.state !== 'annotated') {
    if (cell.failure === null) return null;
    return (
      <span data-testid="bgc-annotate-cell" data-state="reconciliation_failed" className={`inline-block min-w-[12rem] max-w-[16rem] ${FAILURE_CLASSES}`}>
        {cell.failure}
      </span>
    );
  }
  return (
    <div data-testid="bgc-annotate-cell" data-state="annotated" className="min-w-[12rem] max-w-[18rem] space-y-1 whitespace-normal">
      <p className="text-caption font-semibold text-slate-900 dark:text-slate-100">{cell.genesWords}</p>
      <ul className="flex flex-wrap gap-x-2 gap-y-1 list-none">
        {cell.roles.map((role) => (
          <li key={role.key} className="inline-flex items-baseline gap-1">
            <AnnotationRoleChip role={role.key} />
            <span className="font-mono text-caption font-semibold text-slate-900 dark:text-slate-100">{role.count}</span>
          </li>
        ))}
      </ul>
      {cell.unknownWords !== null && <p className="text-caption text-slate-700 dark:text-slate-300 [overflow-wrap:anywhere]">{cell.unknownWords}</p>}
    </div>
  );
};

/** The same summary as one line of text, for a drawer that has room for no chips: the genes and the unknown share, or the failure's cause, else nothing. */
export const BgcAnnotateLine: React.FC<{ bgc: ConsolidatedBGC }> = ({ bgc }) => {
  const cell = annotationCell(bgc, useAnnotateStates());
  if (cell.state !== 'annotated') {
    if (cell.failure === null) return null;
    return (
      <span data-testid="bgc-annotate-line" data-state="reconciliation_failed" className={`text-right ${FAILURE_CLASSES}`}>
        {cell.failure}
      </span>
    );
  }
  return (
    <span data-testid="bgc-annotate-line" data-state="annotated" className="text-right text-slate-700 dark:text-slate-300 [overflow-wrap:anywhere]">
      <span className="font-mono font-semibold text-slate-900 dark:text-slate-100">{cell.genesWords}</span>
      {cell.unknownWords !== null && <span className="block text-caption">{cell.unknownWords}</span>}
    </span>
  );
};

/** The GCF drawer's row: the step's name and the line, drawn only when the line has something to say (a row with a label and no value is an empty row). */
export const BgcAnnotateRow: React.FC<{ bgc: ConsolidatedBGC }> = ({ bgc }) => {
  const cell = annotationCell(bgc, useAnnotateStates());
  if (cell.state !== 'annotated' && cell.failure === null) return null;
  return (
    <div className="flex justify-between items-start py-0.5 gap-2" data-testid="gcf-drawer-annotate">
      <span className="text-slate-600 dark:text-slate-400 shrink-0">{stepTitle(BGC_ANNOTATE)}:</span>
      <BgcAnnotateLine bgc={bgc} />
    </div>
  );
};
