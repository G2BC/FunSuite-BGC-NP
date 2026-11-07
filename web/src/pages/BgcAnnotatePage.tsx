import React, { useMemo } from 'react';
import { ClipboardList } from 'lucide-react';
import { useBgcData } from '../context/BgcDataContext';
import { OrganismPanel } from '../components/common/OrganismPanel';
import { NoBgcNotice } from '../components/common/NoBgcNotice';
import { NoDatasetScreen } from '../components/common/NoDatasetScreen';
import { AnnotationNotComputed } from '../components/annotation/BgcAnnotationPanel';
import { GeneCountLine, StepZeroGenesSection } from '../components/annotation/AllGenesSection';
import { BgcAnnotateTable } from '../components/annotation/BgcAnnotateTable';
import { AnnotatorStatesPanel } from '../components/annotation/AnnotatorStates';
import { DonorIndependenceLine } from '../components/annotation/DonorIndependence';
import { ResistanceRunLine } from '../components/annotation/ResistanceCandidates';
import { VirulenceRunLine } from '../components/annotation/VirulenceAxis';
import { StepStatusPanel } from '../components/common/StepStatusNote';
import { AnnotationExportsCard } from '../components/common/AnnotationExports';
import { annotationAbsenceNote, annotationOverview, bgcAnnotateStates, donorIndependence, outsideBgcGenes, overviewWords, resistanceRun, virulenceRun } from '../utils/annotationRecord';
import { bgcRoute } from '../utils/bgcRoute';
import { readsStepZeroOutput } from '../utils/genePrediction';
import { useAnnotationExports } from '../utils/useAnnotationExports';
import { BGC_ANNOTATE, stepLabel, stepTitle } from '../utils/steps';

/**
 * The BGC Annotate step page, `#/bgc-annotate` (T351, `docs/pipeline_five_steps.md` §3.8): one row per cluster of the loaded
 * dataset with BGC Annotate's summary of it, each opening the BGC page on its BGC Annotate tab (`#/bgcs/<id>?tab=annotate`, where
 * the genes and the evidence behind each role are). It shows only what the dataset holds: when no cluster has a summary, or the
 * run ran no annotator, it says which, in the words of the BGC page's tab (`utils/annotationRecord.ts`, the one reader of the
 * records), and lists nothing; a cluster with no summary among clusters that have one says so in its own row. With Gene Prediction the genes no BGC lists
 * are annotated too, and a section below the table lists them (T614, `OutsideGenesSection`). The annotators that
 * failed, the ones the run did not list and the tools of an annotator that ran without them are named once, above the table, with the
 * reason the report records (T432, board decision 52: the dataset's `metadata.bgc_annotate`, read by the same helper).
 */
export const BgcAnnotatePage: React.FC<{ navigate: (route: string) => void }> = ({ navigate }) => {
  const { report, setSelectedBgcId, servedSampleId } = useBgcData();
  const bgcs = report.bgcs || [];
  // every hook runs before the early returns below (a reload renders once without the dataset and again with it, error #310, T83)
  const overview = useMemo(() => annotationOverview(bgcs), [bgcs]);
  // how the run ended, per annotator (T432): the dataset's own record, read by the one reader
  const states = useMemo(() => bgcAnnotateStates(report.metadata, servedSampleId !== null), [report.metadata, servedSampleId]);
  // the declared host context and the genes with a claim on the virulence axis (T687): the run's own record, read by the one reader
  const virulence = useMemo(() => virulenceRun(report.metadata), [report.metadata]);
  // the run's E1 genes and how many stay E1 without the same-strain and same-species donors (T535): the run's own record, read by the one reader
  const donors = useMemo(() => donorIndependence(report.metadata), [report.metadata]);
  // the number of self-resistance candidates of the run, or that the test is not assessable for the input (T695): the run's own record, read by the one reader
  const resistance = useMemo(() => resistanceRun(report.metadata), [report.metadata]);
  const { exports: annotatedExports, retry: retryExports } = useAnnotationExports(servedSampleId, bgcs.length > 0);
  // With Gene Prediction the genes no BGC lists are annotated too (T614): the dataset's record of them, read by the one reader
  const outside = useMemo(() => outsideBgcGenes(report, readsStepZeroOutput(report)), [report]);

  const openBgc = (bgcId: string) => {
    setSelectedBgcId(bgcId);
    navigate(bgcRoute(bgcId, 'annotate'));
    // A row is far down this page and a route change keeps the scroll position, so the BGC page would open that far down its own
    // content (measured: 1,345 to 1,959 px for the ninth row): it opens at its top, with the track and its tabs in view.
    window.scrollTo({ top: 0 });
  };

  // A dataset is loaded but no tool called a BGC: there is no cluster to list (T140).
  if (bgcs.length === 0 && report.sample_id) {
    return (
      <div className="space-y-6">
        <OrganismPanel />
        <NoBgcNotice navigate={navigate} nothingTo="annotate or list" />
        <GeneCountLine />
        <StepZeroGenesSection outside={outside} onOpenBgc={openBgc} />
      </div>
    );
  }

  if (bgcs.length === 0) {
    return <NoDatasetScreen navigate={navigate} icon={ClipboardList} to={`see ${stepTitle(BGC_ANNOTATE)}'s summary of each cluster`} />;
  }

  return (
    <div className="space-y-6" data-testid="bgc-annotate-page">
      <OrganismPanel />

      <section
        aria-labelledby="bgc-annotate-page-heading"
        className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white/95 dark:bg-dark-900/90 shadow-sm p-4 sm:p-6 space-y-4"
      >
        <div className="space-y-1.5">
          <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
            <ClipboardList className="w-5 h-5 shrink-0 text-cyan-700 dark:text-cyan-400" aria-hidden="true" />
            <h2 id="bgc-annotate-page-heading" className="text-lg font-bold text-slate-900 dark:text-white tracking-tight">
              {stepLabel(BGC_ANNOTATE)}
            </h2>
          </div>
          {/* T630 (board decision 73): the counts only; the account of what the step decides is the About page's, and the method sentence is gone */}
          <p className="text-xs text-slate-700 dark:text-slate-300 [overflow-wrap:anywhere]" data-testid="bgc-annotate-counts">
            {overviewWords(overview.counts)}
          </p>
          <GeneCountLine />
          <DonorIndependenceLine view={donors} testId="bgc-annotate-donors" />
          <VirulenceRunLine run={virulence} />
          <ResistanceRunLine run={resistance} />
        </div>

        {/* the annotators' failures and their reasons are said once, by the panel below the status */}
        <StepStatusPanel report={report} step={BGC_ANNOTATE} reasons={false} />

        {overview.state === 'rows' ? (
          <>
            <AnnotatorStatesPanel states={states} heading="Annotators that did not run, or ran without all their tools" as="h3" />
            <BgcAnnotateTable rows={overview.rows} states={states} onOpen={openBgc} resistanceSurfaced={resistance.state === 'recorded' && resistance.surfaced} />
          </>
        ) : (
          <AnnotationNotComputed note={annotationAbsenceNote(states, overview.state, overview.note)} command states={states} />
        )}
      </section>

      <StepZeroGenesSection outside={outside} onOpenBgc={openBgc} />

      <AnnotationExportsCard sampleId={servedSampleId} view={annotatedExports} onRetry={retryExports} />
    </div>
  );
};
