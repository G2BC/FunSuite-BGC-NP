import React, { useMemo } from 'react';
import { useBgcData } from '../../context/BgcDataContext';
import type { ConsolidatedBGC } from '../../types/bgc';
import { annotationCell, bgcAnnotateStates } from '../../utils/annotationRecord';
import { AnnotationRoleSwatch } from '../annotation/AnnotationBadges';

/**
 * BGC Annotate's summary of one cluster in the Overview set of the cluster table (T806, mock-up `a3`): the genes and the roles that hold one, each as a swatch and its words with its count, running on
 * so a cluster with a few roles is two lines (`components/annotation/BgcAnnotateCell.tsx` is the chip form the dashboard's top hits keep). The view is the same, `annotationCell` of
 * `utils/annotationRecord.ts`: a cluster with no summary draws NOTHING, unless the dataset records that reconciliation, which writes the summaries, FAILED: then the short recorded cause.
 */
export const ClusterAnnotateCell: React.FC<{ bgc: ConsolidatedBGC }> = ({ bgc }) => {
  const { report, servedSampleId } = useBgcData();
  const states = useMemo(() => bgcAnnotateStates(report?.metadata, servedSampleId !== null), [report?.metadata, servedSampleId]);
  const cell = annotationCell(bgc, states);
  if (cell.state !== 'annotated') {
    if (cell.failure === null) return null;
    return (
      <span data-testid="bgc-annotate-cell" data-state="reconciliation_failed" className="inline-block max-w-[16rem] text-caption font-semibold text-rose-900 dark:text-rose-200 [overflow-wrap:anywhere] whitespace-normal">
        {cell.failure}
      </span>
    );
  }
  return (
    <div data-testid="bgc-annotate-cell" data-state="annotated" className="space-y-0.5 whitespace-normal">
      <p className="text-caption font-semibold text-slate-900 dark:text-slate-100">{cell.genesWords}</p>
      <ul className="flex flex-wrap gap-x-3 gap-y-0.5 list-none text-caption text-slate-700 dark:text-slate-300">
        {cell.roles.map((role) => (
          <li key={role.key} className="inline-flex items-baseline gap-1 whitespace-nowrap">
            <AnnotationRoleSwatch role={role.key} />
            <span className="font-mono font-semibold text-slate-900 dark:text-slate-100">{role.count}</span>
          </li>
        ))}
      </ul>
    </div>
  );
};
