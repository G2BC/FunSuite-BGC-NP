import React from 'react';
import type { ConsolidatedBGC } from '../../types/bgc';
import { annotationCell } from '../../utils/annotationRecord';
import { AnnotationRoleChip } from './AnnotationBadges';

/**
 * BGC Annotate's summary of one cluster in the cell of a table that lists clusters (T368, board decision 42 C223: its results reach the
 * pages that show the pipeline's results): the BGC Explorer, the dashboard's top hits and the Chemical Classification table; the GCF
 * network's drawer says the same in a row of its own (`BgcAnnotateLine`). The cell is the cluster's tab in small: its genes, the roles
 * that hold one (the coloured chips, each with its count) and the share of genes of unknown role. Every word is
 * `utils/annotationRecord.ts`'s `annotationCell`: a cluster with no summary, or one from a run that ran no annotator, says "Not computed"
 * and why in a few words and shows no role and no count (an absent annotation is never drawn as a finding); its full sentence is on the
 * cluster's BGC Annotate tab and the step page.
 */
export const BgcAnnotateCell: React.FC<{ bgc: ConsolidatedBGC }> = ({ bgc }) => {
  const cell = annotationCell(bgc);
  if (cell.state !== 'annotated') {
    return (
      <span data-testid="bgc-annotate-cell" data-state={cell.state} className="inline-block max-w-[16rem] italic text-caption text-slate-600 dark:text-slate-400 [overflow-wrap:anywhere] whitespace-normal">
        {cell.word}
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

/** The same summary as one line of text, for a drawer that has room for no chips: the genes and the unknown share, or why there is none. */
export const BgcAnnotateLine: React.FC<{ bgc: ConsolidatedBGC }> = ({ bgc }) => {
  const cell = annotationCell(bgc);
  return (
    <span data-testid="bgc-annotate-line" data-state={cell.state} className="text-right text-slate-700 dark:text-slate-300 [overflow-wrap:anywhere]">
      {cell.state === 'annotated' ? (
        <>
          <span className="font-mono font-semibold text-slate-900 dark:text-slate-100">{cell.genesWords}</span>
          {cell.unknownWords !== null && <span className="block text-caption">{cell.unknownWords}</span>}
        </>
      ) : (
        <span className="italic">{cell.word}</span>
      )}
    </span>
  );
};
