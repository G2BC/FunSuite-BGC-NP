import React from 'react';
import { Info } from 'lucide-react';
import type { ConsolidatedBGC, GeneFeature } from '../../types/bgc';
import { BGC_ANNOTATE_COMMAND, bgcAnnotation } from '../../utils/annotationRecord';
import { BgcAnnotationCard } from './BgcAnnotationCard';
import { GeneRoleTable } from './GeneRoleTable';
import { BgcEvidenceRows } from './BgcEvidenceRows';

/**
 * The BGC Annotate tab of the BGC page (T281): BGC Annotate's summary of the cluster, every gene with its role and the evidence
 * behind it, and the evidence about the cluster as a whole. When the dataset holds no summary for the cluster, or the run ran no
 * annotator, the tab says which and shows nothing else: an absent annotation is never drawn as a finding (no placeholder role,
 * level or count).
 */

/** The not-computed state of the tab, in both themes. */
export const AnnotationNotComputed: React.FC<{ note: string; command?: boolean }> = ({ note, command = false }) => (
  <div
    role="note"
    data-testid="annotation-not-computed"
    className="flex items-start gap-2 rounded-2xl border border-dashed border-slate-400 dark:border-slate-600 bg-slate-50 dark:bg-dark-950/40 p-4"
  >
    <Info className="w-4 h-4 mt-0.5 shrink-0 text-slate-600 dark:text-slate-400" aria-hidden="true" />
    <div className="min-w-0 space-y-1.5 text-xs leading-relaxed text-slate-700 dark:text-slate-300">
      <p className="[overflow-wrap:anywhere]">
        <span className="font-semibold text-slate-900 dark:text-slate-100">Not computed: </span>
        {note}
      </p>
      {command && (
        <p className="[overflow-wrap:anywhere]">
          Run it on the sample with <code className="font-mono text-slate-900 dark:text-slate-100 [overflow-wrap:anywhere]">{BGC_ANNOTATE_COMMAND}</code>, then reload the
          sample.
        </p>
      )}
    </div>
  </div>
);

export const BgcAnnotationPanel: React.FC<{
  bgc: ConsolidatedBGC;
  selectedGene: GeneFeature | null;
  onSelectGene: (gene: GeneFeature | null) => void;
}> = ({ bgc, selectedGene, onSelectGene }) => {
  const view = bgcAnnotation(bgc);
  if (view.state !== 'annotated') {
    return (
      <div data-testid="bgc-annotation-panel" className="space-y-6">
        <AnnotationNotComputed note={view.note} command />
      </div>
    );
  }
  return (
    <div data-testid="bgc-annotation-panel" className="space-y-6">
      <BgcAnnotationCard summary={view.summary} />
      <GeneRoleTable bgc={bgc} contextRows={view.summary.contextRows} selectedGene={selectedGene} onSelectGene={onSelectGene} />
      <BgcEvidenceRows rows={view.summary.contextRows} />
    </div>
  );
};
