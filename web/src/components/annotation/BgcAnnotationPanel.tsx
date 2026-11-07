import React, { useMemo } from 'react';
import { Info } from 'lucide-react';
import type { ConsolidatedBGC, GeneFeature } from '../../types/bgc';
import { useBgcData } from '../../context/BgcDataContext';
import {
  ANNOTATE_STATES_NOT_RECORDED_VIEW,
  BGC_ANNOTATE_COMMAND,
  annotationAbsenceNote,
  bgcAnnotateStates,
  resistanceGate,
  bgcAnnotation,
  corefinderLabels,
  secretionRecord,
  type AnnotateStatesView,
  type BgcSummaryView,
} from '../../utils/annotationRecord';
import { captainWords } from '../../utils/captainOrientation';
import { readsStepZeroOutput } from '../../utils/genePrediction';
import { useBgcContextRows } from '../../utils/useBgcContextRows';
import { useAnnotationExports } from '../../utils/useAnnotationExports';
import { ClusterGenbankDownload } from '../common/AnnotationExports';
import { FinalBgcGenbankLink } from '../common/FinalOutputCard';
import { useFinalOutputFiles } from '../../utils/useFinalOutputFiles';
import { BgcAnnotationCard } from './BgcAnnotationCard';
import { GeneRoleTable } from './GeneRoleTable';
import { BgcEvidenceRows } from './BgcEvidenceRows';
import { AnnotatorFailures, AnnotatorStatesPanel } from './AnnotatorStates';

/**
 * The BGC Annotate tab of the BGC page (T281): BGC Annotate's summary of the cluster, every gene with its role and the evidence
 * behind it, and the evidence about the cluster as a whole. When the dataset holds no summary for the cluster, or the run ran no
 * annotator, the tab says which and shows nothing else: an absent annotation is never drawn as a finding (no placeholder role,
 * level or count). The cluster's own evidence rows are not in the dataset (T350): the tab asks the server for them when it shows
 * an annotated cluster (`utils/useBgcContextRows.ts`) and its rows section says loading, the server's refusal, none or the rows.
 */

/**
 * The not-computed state of the step's page (the dashboard's card draws nothing for it since T755), in both themes. With `states` (the dataset's record of how the run ended, T432) it also names the
 * annotators that failed or were not requested, with the reason the report records, once, under the note. (The BGC page's tab draws `ClusterNotComputed`: T629.)
 */
export const AnnotationNotComputed: React.FC<{ note: string; command?: boolean; states?: AnnotateStatesView }> = ({
  note,
  command = false,
  states = ANNOTATE_STATES_NOT_RECORDED_VIEW,
}) => (
  <div className="space-y-3">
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
    <AnnotatorStatesPanel states={states} heading="Annotators that did not run, or ran without all their tools" />
  </div>
);

/**
 * The BGC page's tab, for a cluster with no BGC Annotate summary: one short line (T629: no command, no list of annotators; a failure is `AnnotatorFailures`' line). */
export const ClusterNotComputed: React.FC<{ note: string }> = ({ note }) => (
  <div
    role="note"
    data-testid="annotation-not-computed"
    className="flex items-start gap-2 rounded-2xl border border-dashed border-slate-400 dark:border-slate-600 bg-slate-50 dark:bg-dark-950/40 p-4"
  >
    <Info className="w-4 h-4 mt-0.5 shrink-0 text-slate-600 dark:text-slate-400" aria-hidden="true" />
    <p className="min-w-0 text-xs leading-relaxed text-slate-700 dark:text-slate-300 [overflow-wrap:anywhere]">
      <span className="font-semibold text-slate-900 dark:text-slate-100">Not computed: </span>
      {note}
    </p>
  </div>
);

/** An annotated cluster: its summary, its genes and the rows the server gives for it (the hook runs only for such a cluster). */
const AnnotatedPanel: React.FC<{
  bgc: ConsolidatedBGC;
  summary: BgcSummaryView;
  selectedGene: GeneFeature | null;
  onSelectGene: (gene: GeneFeature | null) => void;
}> = ({ bgc, summary, selectedGene, onSelectGene }) => {
  const { servedSampleId, report } = useBgcData();
  const states = useMemo(() => bgcAnnotateStates(report.metadata, servedSampleId !== null), [report.metadata, servedSampleId]);
  const secretion = useMemo(() => secretionRecord(report.metadata), [report.metadata]);
  // T696: the cluster's resistance-candidate block is drawn only while the release gate is open
  const resistanceSurfaced = useMemo(() => resistanceGate(report.metadata).surfaced, [report.metadata]);
  const { rows, retry } = useBgcContextRows(bgc, servedSampleId);
  // with Gene Prediction CoreFinder labels every gene, a gene of a BGC too (T640); a genome's table keeps what it was
  const corefinder = useMemo(() => corefinderLabels(report.metadata, readsStepZeroOutput(report)), [report]);
  const { exports: annotatedExports } = useAnnotationExports(servedSampleId);
  const finalOutput = useFinalOutputFiles(servedSampleId);
  return (
    <div data-testid="bgc-annotation-panel" className="space-y-6">
      <AnnotatorFailures states={states} />
      <ClusterGenbankDownload sampleId={servedSampleId} bgcId={bgc.consolidated_id} view={annotatedExports} />
      <FinalBgcGenbankLink sampleId={servedSampleId} bgcId={bgc.consolidated_id} view={finalOutput.files} />
      <BgcAnnotationCard summary={summary} resistanceSurfaced={resistanceSurfaced} />
      <GeneRoleTable bgc={bgc} states={states} captain={captainWords(report)} secretion={secretion} servedSampleId={servedSampleId} selectedGene={selectedGene} onSelectGene={onSelectGene} corefinder={corefinder} />
      <BgcEvidenceRows rows={rows} states={states} onRetry={retry} />
    </div>
  );
};

export const BgcAnnotationPanel: React.FC<{
  bgc: ConsolidatedBGC;
  selectedGene: GeneFeature | null;
  onSelectGene: (gene: GeneFeature | null) => void;
}> = ({ bgc, selectedGene, onSelectGene }) => {
  const { report, servedSampleId } = useBgcData();
  const states = useMemo(() => bgcAnnotateStates(report.metadata, servedSampleId !== null), [report.metadata, servedSampleId]);
  const secretion = useMemo(() => secretionRecord(report.metadata), [report.metadata]);
  const corefinder = useMemo(() => corefinderLabels(report.metadata, readsStepZeroOutput(report)), [report]);
  const view = bgcAnnotation(bgc);
  if (view.state !== 'annotated') {
    // No summary of the cluster: the one line that says why, a failure's line, and the genes with the BGC Mining tools' role (the gene table of the old
    // "Gene & Domain Features" tab lives here now, so a cluster BGC Annotate gave no summary still lists its genes).
    return (
      <div data-testid="bgc-annotation-panel" className="space-y-6">
        <ClusterNotComputed note={annotationAbsenceNote(states, view.state, view.note)} />
        <AnnotatorFailures states={states} reconciliation={false} />
        <GeneRoleTable bgc={bgc} states={states} captain={captainWords(report)} secretion={secretion} servedSampleId={servedSampleId} selectedGene={selectedGene} onSelectGene={onSelectGene} corefinder={corefinder} />
      </div>
    );
  }
  return <AnnotatedPanel bgc={bgc} summary={view.summary} selectedGene={selectedGene} onSelectGene={onSelectGene} />;
};
