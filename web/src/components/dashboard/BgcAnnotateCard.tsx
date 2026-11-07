import React, { useMemo } from 'react';
import { ArrowUpRight, ClipboardList } from 'lucide-react';
import { useBgcData } from '../../context/BgcDataContext';
import { annotationAbsenceNote, annotationSample, bgcAnnotateStates, donorIndependence, overviewWords } from '../../utils/annotationRecord';
import { BGC_ANNOTATE, stepLabel, stepTitle } from '../../utils/steps';
import { AnnotationNotComputed } from '../annotation/BgcAnnotationPanel';
import { AnnotatorStatesPanel } from '../annotation/AnnotatorStates';
import { DonorIndependenceLine } from '../annotation/DonorIndependence';
import { AnnotationRoleChip, EvidenceLevelBadge } from '../annotation/AnnotationBadges';

/**
 * BGC Annotate's results on the dashboard (T368, board decision 42 C223): the sample's clusters added up, in the words of the step page
 * (`utils/annotationRecord.ts` `annotationSample`, built on the same `annotationOverview`): how many clusters have a summary, their genes
 * per role and per evidence level, the genes of unknown role and the catalytic-integrity share where that annotator ran, and the way to
 * the step page, which lists the clusters one by one. T630 (board decision 73): no method sentence ("decided by reconciliation from ..."), and only a failed annotator is said. A sample with no summary, or from a run that ran no annotator, says so in the step
 * page's sentences and adds up nothing: an absent annotation is never drawn as a finding.
 */
export const BgcAnnotateCard: React.FC<{ onOpenStep: () => void }> = ({ onOpenStep }) => {
  const { report, servedSampleId } = useBgcData();
  const sample = annotationSample(report.bgcs || []);
  // how the run ended, per annotator (T432): the annotators that failed or were not requested are named here too, with the reasons the report records
  const states = useMemo(() => bgcAnnotateStates(report.metadata, servedSampleId !== null), [report.metadata, servedSampleId]);
  // the run's E1 genes and how many stay E1 without the same-strain and same-species donors (T535): the run's own record, read by the one reader
  const donors = useMemo(() => donorIndependence(report.metadata), [report.metadata]);
  return (
    <section
      aria-labelledby="dashboard-annotate-heading"
      data-testid="dashboard-annotate"
      className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white/95 dark:bg-dark-900/80 p-5 shadow-sm dark:shadow-lg backdrop-blur-sm space-y-4"
    >
      <div className="flex flex-wrap items-center justify-between gap-x-4 gap-y-2">
        <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
          <ClipboardList className="w-4 h-4 shrink-0 text-cyan-700 dark:text-cyan-400" aria-hidden="true" />
          <h3 id="dashboard-annotate-heading" className="text-sm font-semibold text-slate-900 dark:text-slate-100">
            {stepLabel(BGC_ANNOTATE)}
          </h3>
        </div>
        <button
          type="button"
          onClick={onOpenStep}
          className="inline-flex min-h-[24px] items-center gap-1 px-2.5 py-1 rounded-lg bg-cyan-500/10 hover:bg-cyan-500/20 text-cyan-800 dark:text-cyan-300 border border-cyan-700 dark:border-cyan-500 font-medium transition-colors cursor-pointer text-xs focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:outline-none"
        >
          <span>Open {stepTitle(BGC_ANNOTATE)}</span>
          <ArrowUpRight className="w-3.5 h-3.5" aria-hidden="true" />
        </button>
      </div>

      {sample.state !== 'totals' ? (
        <>
          <p className="text-xs text-slate-700 dark:text-slate-300 [overflow-wrap:anywhere]" data-testid="dashboard-annotate-counts">
            {overviewWords(sample.counts)}
          </p>
          <AnnotationNotComputed note={annotationAbsenceNote(states, sample.state, sample.note)} command states={states} />
        </>
      ) : (
        <>
          <p className="text-xs text-slate-700 dark:text-slate-300 [overflow-wrap:anywhere]" data-testid="dashboard-annotate-counts">
            {overviewWords(sample.counts)} {sample.totals.genes} {sample.totals.genes === 1 ? 'gene' : 'genes'} in the clusters with a summary.
          </p>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-5">
            {sample.totals.roles.length > 0 && (
              <div className="space-y-2" data-testid="dashboard-annotate-roles">
                <h4 className="text-caption font-bold uppercase tracking-wider text-slate-600 dark:text-slate-400">Genes per role</h4>
                <ul className="flex flex-wrap gap-x-3 gap-y-1.5 list-none">
                  {sample.totals.roles.map((role) => (
                    <li key={role.key} className="inline-flex items-baseline gap-1.5">
                      <AnnotationRoleChip role={role.key} />
                      <span className="font-mono text-xs font-semibold text-slate-900 dark:text-slate-100">{role.count}</span>
                    </li>
                  ))}
                </ul>
              </div>
            )}
            {sample.totals.levels.some((level) => level.count > 0) && (
              <div className="space-y-2" data-testid="dashboard-annotate-levels">
                <h4 className="text-caption font-bold uppercase tracking-wider text-slate-600 dark:text-slate-400">Genes per evidence level</h4>
                <ul className="flex flex-wrap gap-x-3 gap-y-1.5 list-none">
                  {sample.totals.levels
                    .filter((level) => level.count > 0)
                    .map((level) => (
                      <li key={level.key} className="inline-flex items-baseline gap-1.5">
                        <EvidenceLevelBadge level={level.key} />
                        <span className="font-mono text-xs font-semibold text-slate-900 dark:text-slate-100">{level.count}</span>
                      </li>
                    ))}
                </ul>
              </div>
            )}
          </div>
          <div className="space-y-1 text-xs text-slate-800 dark:text-slate-200 [overflow-wrap:anywhere]">
            <DonorIndependenceLine view={donors} testId="dashboard-annotate-donors" />
            {sample.totals.unknown !== null && (
              <p data-testid="dashboard-annotate-unknown">
                <span className="font-semibold">Genes of unknown role:</span> {sample.totals.unknown.words}
              </p>
            )}
            {sample.totals.integrity !== null && (
              <p data-testid="dashboard-annotate-integrity">
                <span className="font-semibold">Catalytic integrity:</span> {sample.totals.integrity.words} competent
              </p>
            )}
          </div>
          <AnnotatorStatesPanel states={states} heading="Annotators that did not run, or ran without all their tools" as="h4" />
        </>
      )}
    </section>
  );
};
