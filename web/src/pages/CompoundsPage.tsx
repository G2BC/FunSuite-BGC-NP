import React, { useMemo } from 'react';
import { FlaskConical, Loader2, RotateCcw } from 'lucide-react';
import { CompoundCard } from '../components/compounds/CompoundCard';
import { CompoundFilters } from '../components/compounds/CompoundFilters';
import { ChemicalSpaceScatter } from '../components/discovery/ChemicalSpaceScatter';
import { GenomeBioactivityRadar } from '../components/discovery/GenomeBioactivityRadar';
import { CompoundLegend } from '../components/dashboard/charts/CompoundLegend';
import { Panel } from '../components/dashboard/Panel';
import { NoBgcNotice } from '../components/common/NoBgcNotice';
import { NoDatasetScreen } from '../components/common/NoDatasetScreen';
import { RuleLink } from '../components/common/RuleLink';
import { StepStatusPanel } from '../components/common/StepStatusNote';
import { useBgcData } from '../context/BgcDataContext';
import { STEREO_FREE_CLASS_TEXT } from '../utils/classyfireMatch';
import { CLEARED_COMPOUND_FILTERS, COMPOUNDS_TITLE, compoundsView } from '../utils/compoundsView';
import { BIOACTIVITY_PROPERTIES, CHEMICAL_CLASSIFICATION, CHEMICAL_STRUCTURE } from '../utils/steps';
import { useViewChoices } from '../utils/useViewChoices';

/**
 * The view `Compounds` of a genome, `#/s/<sample>/all/compounds` (T807, `docs/redesign/proposal.md` §6.1 and §6.5; the one view of the redesign with no approved mock-up, so this layout is its own,
 * built from the parts the app already has). It is offered only for a sample in which some cluster holds a predicted structure or a curated compound (`utils/viewMenu.ts`), and it is the whole-sample
 * list of them: the page's heading with the sample and how many compounds there are, the filters (a list for each facet that can change the list: the biosynthetic class, the basis of the structure of record,
 * the structure route and the curated match's label and source), the chemical-space scatter (and, where a predictor scored them, the bioactivity radar) and a card for each compound.
 *
 * The cards are the genome dashboard's, with the cluster each compound comes from, its classes and its properties, so a compound has the same name, drawing and mark here as there
 * (`utils/compoundsView.ts`). The scatter and the radar are the components the Chemical Structure and Bioactivity & Properties pages had, with every rule they have (one reference frame for their export,
 * the focus ring in its own layer, the pathway colours); they follow the filters, so one filter is one page. Beside the cards is said only what is wrong: the steps that ended degraded or failed.
 * With a scatter or a radar the page has two columns from 1100 px (the plots at 30 rem, the cards beside them) and one below it; without, the cards use the whole width. The plots' column keeps its
 * place beside the cards while they scroll where the window holds it (`COMPOUNDS_STICKY_QUERY`, the stylesheet's `.compounds-space`): it stands in its own column, so it covers no card and needs no scroll padding.
 */
export const CompoundsPage: React.FC<{ headingId: string }> = ({ headingId }) => {
  const { report, isLoading, servedSampleId } = useBgcData();
  const { query, replace } = useViewChoices();
  const bgcs = report.bgcs || [];
  // every hook runs before the early returns below (a reload renders once without the dataset and again with it, error #310, T83)
  const view = useMemo(() => compoundsView(report, query, servedSampleId), [report, query, servedSampleId]);

  if (isLoading) {
    return (
      <div className="py-24 max-w-2xl mx-auto text-center space-y-4">
        <div className="w-16 h-16 rounded-3xl bg-cyan-500/10 dark:bg-cyan-500/20 text-cyan-700 dark:text-cyan-400 flex items-center justify-center mx-auto border border-cyan-500/30 shadow-xl animate-pulse">
          <Loader2 className="w-8 h-8 animate-spin" aria-hidden="true" />
        </div>
        <h2 className="text-xl font-bold text-slate-900 dark:text-slate-100 tracking-tight">Loading Consolidated Dataset…</h2>
        <p className="text-caption text-slate-600 dark:text-slate-400 font-mono">Fetching multi-omics BGC annotations, chemical structures, and bioactivities.</p>
      </div>
    );
  }
  // A dataset is loaded but no tool called a BGC: there is nothing to draw a structure of (T140).
  if (bgcs.length === 0 && report.sample_id) {
    return (
      <div className="space-y-6">
        <NoBgcNotice nothingTo="draw a compound of" />
      </div>
    );
  }
  if (bgcs.length === 0) return <NoDatasetScreen icon={FlaskConical} to="browse the compounds of a genome" />;

  const { head, shown, marks } = view;
  const twoColumns = view.scatter || view.radar;
  const stereoFree = shown.some((entry) => entry.stereoFree);

  return (
    <div className="space-y-3" data-testid="compounds-page">
      <div className="flex flex-wrap items-baseline gap-x-4 gap-y-1" data-testid="compounds-head">
        <h1 id={headingId} tabIndex={-1} className="text-base font-semibold text-slate-900 dark:text-slate-100">
          {COMPOUNDS_TITLE}
        </h1>
        <span className="min-w-0 font-mono text-xs text-slate-700 dark:text-slate-300 [overflow-wrap:anywhere]" data-testid="compounds-sample">
          {head.sample}
        </span>
        {(head.organism !== '' || head.strain !== '') && (
          <span className="min-w-0 text-xs text-slate-600 dark:text-slate-400 [overflow-wrap:anywhere]" data-testid="compounds-organism">
            {head.organism !== '' && <i>{head.organism}</i>}
            {head.organism !== '' && head.strain !== '' && ' '}
            {head.strain}
          </span>
        )}
        {head.figures.map((figure) => (
          <span key={figure} className="text-xs text-slate-600 dark:text-slate-400">
            {figure}
          </span>
        ))}
      </div>

      <CompoundFilters view={view} />

      {view.all.length === 0 && (
        <p role="note" data-testid="compounds-none" className="text-xs text-slate-700 dark:text-slate-300">
          No cluster of this dataset holds a compound with a structure to draw.
        </p>
      )}

      {view.all.length > 0 && shown.length === 0 && (
        <div className="flex flex-wrap items-center gap-x-3 gap-y-1" data-testid="compounds-no-match">
          <p role="note" className="text-xs text-slate-700 dark:text-slate-300">
            No compound matches the filters.
          </p>
          <button
            type="button"
            onClick={() => replace(CLEARED_COMPOUND_FILTERS)}
            className="inline-flex min-h-6 items-center gap-1.5 rounded-md px-1.5 text-xs text-slate-700 dark:text-slate-300 hover:text-cyan-700 dark:hover:text-cyan-300 transition-colors cursor-pointer focus:outline-none focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400"
          >
            <RotateCcw className="w-3.5 h-3.5" aria-hidden="true" />
            <span>Reset Filters</span>
          </button>
        </div>
      )}

      {shown.length > 0 && (
        <div className={`grid items-start gap-3 ${twoColumns ? 'min-[1100px]:grid-cols-[minmax(0,30rem)_minmax(0,1fr)]' : ''}`} data-testid="compounds-layout" data-columns={twoColumns ? 'two' : 'one'}>
          {twoColumns && (
            <div className="compounds-space min-w-0 space-y-3" data-sticky={view.radar ? 'false' : 'true'} data-testid="compounds-space">
              {view.scatter && <ChemicalSpaceScatter bgcs={view.clusters} />}
              {view.radar && <GenomeBioactivityRadar bgcs={view.clusters} />}
            </div>
          )}
          <div className="grid min-w-0 grid-cols-12" data-testid="compounds-gallery">
          <Panel title="Structures of record" rule={<RuleLink id="CJ-1" />} span={12}>
            <ul aria-label="Compounds" data-testid="compound-grid" className="m-0 grid list-none grid-cols-[repeat(auto-fill,minmax(12.5rem,1fr))] gap-2.5 p-0">
              {shown.map((entry) => (
                <CompoundCard key={entry.key} entry={entry} mark={marks[entry.index]} />
              ))}
            </ul>
            {view.legend && <CompoundLegend names={view.all.map((entry) => entry.name)} marks={marks} kinds={view.kinds} label="What the colour of a card says" />}
            {stereoFree && (
              <p data-testid="compounds-stereo-free-note" className="m-0 mt-2 text-caption text-amber-900 dark:text-amber-200 [overflow-wrap:anywhere]">
                <span aria-hidden="true">†</span> {STEREO_FREE_CLASS_TEXT}
              </p>
            )}
          </Panel>
          </div>
        </div>
      )}

      {/* what is wrong, for the steps this view reads, said after the data: a failed tool is one line, and nothing else is said (decision 73) */}
      <StepStatusPanel report={report} step={CHEMICAL_STRUCTURE} reasons={false} />
      <StepStatusPanel report={report} step={CHEMICAL_CLASSIFICATION} reasons={false} />
      <StepStatusPanel report={report} step={BIOACTIVITY_PROPERTIES} reasons={false} />
    </div>
  );
};
