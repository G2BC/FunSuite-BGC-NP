import React, { useMemo } from 'react';
import { TableProperties, Loader2 } from 'lucide-react';
import { FacetedFilters } from '../components/explorer/FacetedFilters';
import { BgcDataGrid } from '../components/explorer/BgcDataGrid';
import { useBgcData } from '../context/BgcDataContext';
import { NoBgcNotice } from '../components/common/NoBgcNotice';
import { NoDatasetScreen } from '../components/common/NoDatasetScreen';
import { StepStatusPanel } from '../components/common/StepStatusNote';
import { ExplorerStatesNote } from '../components/common/MiningToolStates';
import { AnnotationNotComputed } from '../components/annotation/BgcAnnotationPanel';
import { AnnotatorStatesPanel } from '../components/annotation/AnnotatorStates';
import { AnnotationExportsCard } from '../components/common/AnnotationExports';
import { annotationAbsenceNote, annotationOverview, bgcAnnotateStates } from '../utils/annotationRecord';
import { columnSetOf, tableFacts } from '../utils/clusterTable';
import { useAnnotationExports } from '../utils/useAnnotationExports';
import { useViewChoices } from '../utils/useViewChoices';
import { bgcOpener } from '../utils/openBgc';
import { BGC_ANNOTATE, BIOACTIVITY_PROPERTIES, CHEMICAL_CLASSIFICATION, CHEMICAL_STRUCTURE } from '../utils/steps';

/**
 * The view `Clusters` of a genome, `#/s/<sample>/all/clusters` (T806, `docs/redesign/proposal.md` §6.3 and §6.5, mock-ups `a3` and `a10`): ONE table of its clusters in place of the four the app had (the BGC
 * Explorer, the BGC Annotate page, the Chemical Classification page and the Bioactivity & Properties page). The heading carries the sample, its organism and strain and how many clusters and scaffolds
 * there are; under it the filters (with the switch between the three sets of columns, `Overview`, `Annotation` and `Chemistry`, which is the address's `columns`) and the table, fifty rows a page with the
 * page in the address. Beside the table is said only what is wrong, for the set shown: the columns whose tool failed (Overview and Chemistry), the annotators that failed (Annotation) and the steps
 * that ended degraded or failed. The Annotation set also offers the annotated TSV, GFF3 and GenBank, and says once, instead of the table, that no cluster has a BGC Annotate summary.
 */
export const ExplorerPage: React.FC<{ navigate: (route: string) => void; headingId: string }> = ({ navigate, headingId }) => {
  const { report, setSelectedBgcId, isLoading, servedSampleId } = useBgcData();
  const { query } = useViewChoices();
  const set = columnSetOf(query);
  const bgcs = report.bgcs || [];
  // every hook runs before the early returns below (a reload renders once without the dataset and again with it, error #310, T83)
  const overview = useMemo(() => annotationOverview(bgcs), [bgcs]);
  const states = useMemo(() => bgcAnnotateStates(report.metadata, servedSampleId !== null), [report.metadata, servedSampleId]);
  const { exports: annotatedExports, retry: retryExports } = useAnnotationExports(servedSampleId, bgcs.length > 0 && set === 'annotation');

  if (isLoading) {
    return (
      <div className="py-24 max-w-2xl mx-auto text-center space-y-4">
        <div className="w-16 h-16 rounded-3xl bg-cyan-500/10 dark:bg-cyan-500/20 text-cyan-700 dark:text-cyan-400 flex items-center justify-center mx-auto border border-cyan-500/30 shadow-xl animate-pulse">
          <Loader2 className="w-8 h-8 animate-spin" aria-hidden="true" />
        </div>
        <h2 className="text-xl font-bold text-slate-900 dark:text-white tracking-tight">Loading Consolidated Dataset…</h2>
        <p className="text-caption text-slate-600 dark:text-slate-400 font-mono">Fetching multi-omics BGC annotations, chemical structures, and bioactivities.</p>
      </div>
    );
  }

  // A dataset is loaded but no tool called a BGC: say so instead of the "no dataset" screen below (T140).
  if (bgcs.length === 0 && report.sample_id) {
    return (
      <div className="space-y-6">
        <NoBgcNotice nothingTo="list, filter or inspect" />
      </div>
    );
  }

  if (bgcs.length === 0) return <NoDatasetScreen icon={TableProperties} to="search, filter, and inspect biosynthetic gene clusters across genomic scaffolds and consensus tiers" />;

  const handleInspectBgc = bgcOpener(navigate, setSelectedBgcId);
  const facts = tableFacts(report, servedSampleId);

  return (
    <div className="space-y-3" data-testid="clusters-page">
      <div className="flex flex-wrap items-baseline gap-x-4 gap-y-1" data-testid="clusters-head">
        <h1 id={headingId} tabIndex={-1} className="text-base font-semibold text-slate-900 dark:text-slate-100">
          Clusters
        </h1>
        <span className="min-w-0 font-mono text-xs text-slate-700 dark:text-slate-300 [overflow-wrap:anywhere]" data-testid="clusters-sample">
          {facts.sample}
        </span>
        {(facts.organism !== '' || facts.strain !== '') && (
          <span className="min-w-0 text-xs text-slate-600 dark:text-slate-400 [overflow-wrap:anywhere]" data-testid="clusters-organism">
            {facts.organism !== '' && <i>{facts.organism}</i>}
            {facts.organism !== '' && facts.strain !== '' && ' '}
            {facts.strain}
          </span>
        )}
        <span className="text-xs text-slate-600 dark:text-slate-400" data-testid="clusters-count">
          {facts.clusters}
        </span>
        {facts.scaffolds !== null && <span className="text-xs text-slate-600 dark:text-slate-400">{facts.scaffolds}</span>}
      </div>

      <FacetedFilters />

      {/* what is wrong, for the set shown: a failed tool is one line, and nothing else is said (decision 73) */}
      {set === 'overview' && <ExplorerStatesNote report={report} set="overview" />}
      {set === 'annotation' && (
        <>
          <StepStatusPanel report={report} step={BGC_ANNOTATE} reasons={false} />
          <AnnotatorStatesPanel states={states} heading="Annotators that did not run, or ran without all their tools" as="h3" />
        </>
      )}
      {set === 'chemistry' && (
        <>
          <ExplorerStatesNote report={report} set="chemistry" />
          <StepStatusPanel report={report} step={CHEMICAL_STRUCTURE} reasons={false} />
          <StepStatusPanel report={report} step={CHEMICAL_CLASSIFICATION} reasons={false} />
          <StepStatusPanel report={report} step={BIOACTIVITY_PROPERTIES} reasons={false} />
        </>
      )}

      {set === 'annotation' && overview.state !== 'rows' ? (
        <AnnotationNotComputed note={annotationAbsenceNote(states, overview.state, overview.note)} command states={states} />
      ) : (
        <BgcDataGrid onInspectBgc={handleInspectBgc} />
      )}

      {set === 'annotation' && <AnnotationExportsCard sampleId={servedSampleId} view={annotatedExports} onRetry={retryExports} />}
    </div>
  );
};
