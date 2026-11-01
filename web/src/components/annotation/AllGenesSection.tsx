import React, { useMemo, useState } from 'react';
import { Rows3 } from 'lucide-react';
import type { GeneFeature } from '../../types/bgc';
import { useBgcData } from '../../context/BgcDataContext';
import { bgcAnnotateStates, corefinderLabels, secretionRecord, stepZeroGenes, type OutsideGenesView } from '../../utils/annotationRecord';
import { captainWords } from '../../utils/captainOrientation';
import { readsStepZeroOutput } from '../../utils/genePrediction';
import { coverageShortfall } from '../../utils/geneCoverage';
import { geneCountView } from '../../utils/sequenceGenes';
import { useFinalOutputFiles } from '../../utils/useFinalOutputFiles';
import { useGeneCoverage } from '../../utils/useGeneCoverage';
import { ALL_GENES_SUBJECT, GeneRoleTable, OUTSIDE_GENES_SUBJECT } from './GeneRoleTable';
import { CorefinderSequenceNote, OutsideGenesSection } from './OutsideGenesSection';

/**
 * The genes of a Gene Prediction sequence on BGC Annotate's step page (T640; the user's requirement of 2026-11-01: every gene shown on the BGC Mining and
 * BGC Annotate pages). `GeneCountLine` is the line at the top of the page that reconciles the counts (the genes Gene Prediction kept, the genes BGC Annotate annotated, the genes CoreFinder
 * labelled), with a degraded line naming the locus tags of a shortfall. `StepZeroGenesSection` lists the genes below the clusters' table: one "All genes" table, every gene in coordinate
 * order with the BGC it lies in (a link to its BGC Annotate tab, or "none"), CoreFinder's label under each gene, and the same evidence drawer and server endpoint as a cluster's genes
 * (`GeneRoleTable`); beside it a switch to the genes no BGC lists (T614), when there are genes of both kinds. A dataset that did not come from Gene Prediction draws nothing,
 * and one whose BGC Mining report predates the record of the genes outside the BGCs keeps its note. The values are read by `utils/annotationRecord.ts` `stepZeroGenes` and
 * `utils/sequenceGenes.ts` `geneCountView`; nothing is computed here.
 */

export const GeneCountLine: React.FC = () => {
  const { report, servedSampleId } = useBgcData();
  const view = useMemo(() => geneCountView(report), [report]);
  // what only the written files say (T638): the exporter's own sentence when genes.tsv, the GenBank or the GFF3 lack a gene, asked only for a Gene Prediction dataset
  const finalOutput = useFinalOutputFiles(view === null ? null : servedSampleId);
  const exported = coverageShortfall(useGeneCoverage(servedSampleId, finalOutput.files, view !== null));
  if (view === null) return null;
  const warnings = exported === null ? view.warnings : [...view.warnings, exported];
  return (
    <div data-testid="gene-count" className="space-y-1">
      <p data-testid="gene-count-line" className="text-xs text-slate-700 dark:text-slate-300 [overflow-wrap:anywhere]">
        {view.line}
      </p>
      {warnings.map((warning) => (
        <p key={warning} role="alert" data-testid="gene-count-shortfall" className="text-xs font-semibold text-amber-900 dark:text-amber-200 [overflow-wrap:anywhere]">
          {warning}
        </p>
      ))}
    </div>
  );
};

type Which = 'all' | 'outside';

const SWITCH_BUTTON =
  'min-h-6 px-3 py-1 rounded-xl border text-xs font-semibold text-slate-900 dark:text-slate-100 transition-colors cursor-pointer focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:outline-none';

export const StepZeroGenesSection: React.FC<{ outside: OutsideGenesView; onOpenBgc: (bgcId: string) => void }> = ({ outside, onOpenBgc }) => {
  const { report, servedSampleId } = useBgcData();
  const fromGenePrediction = readsStepZeroOutput(report);
  const all = useMemo(() => stepZeroGenes(report, fromGenePrediction), [report, fromGenePrediction]);
  const states = useMemo(() => bgcAnnotateStates(report.metadata, servedSampleId !== null), [report.metadata, servedSampleId]);
  const secretion = useMemo(() => secretionRecord(report.metadata), [report.metadata]);
  const labels = useMemo(() => corefinderLabels(report.metadata, fromGenePrediction), [report.metadata, fromGenePrediction]);
  const [which, setWhich] = useState<Which>('all');
  const [selectedGene, setSelectedGene] = useState<GeneFeature | null>(null);

  // not a Gene Prediction dataset (nothing), a report that predates the genes outside the BGCs (its note), or every gene outside a BGC (that list is the whole sequence)
  if (all.state !== 'genes' || (outside.state === 'genes' && all.inBgcs === 0)) return <OutsideGenesSection view={outside} />;

  const both = outside.state === 'genes';
  const shown: Which = both ? which : 'all';
  const choose = (next: Which) => {
    setWhich(next);
    setSelectedGene(null);
  };
  const switchButton = (id: Which, label: string) => (
    <button
      key={id}
      type="button"
      aria-pressed={shown === id}
      onClick={() => choose(id)}
      className={`${SWITCH_BUTTON} ${
        shown === id
          ? 'bg-cyan-50 dark:bg-cyan-950/40 border-cyan-700 dark:border-cyan-500 ring-2 ring-cyan-700 dark:ring-cyan-500 focus-visible:ring-offset-2 dark:focus-visible:ring-offset-dark-900'
          : 'bg-white dark:bg-dark-900 border-slate-500 dark:border-slate-500 hover:border-slate-700 dark:hover:border-slate-300'
      }`}
    >
      {label}
    </button>
  );

  return (
    <section aria-labelledby="step-zero-genes-heading" data-testid="step-zero-genes-section" className="space-y-4">
      <div className="space-y-1.5">
        <div className="flex flex-wrap items-center justify-between gap-x-4 gap-y-2">
          <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
            <Rows3 className="w-5 h-5 shrink-0 text-cyan-700 dark:text-cyan-400" aria-hidden="true" />
            <h3 id="step-zero-genes-heading" className="text-lg font-bold text-slate-900 dark:text-slate-100 tracking-tight">
              Genes
            </h3>
          </div>
          {both && (
            <div role="group" aria-label="Genes shown" data-testid="step-zero-genes-switch" className="flex flex-wrap items-center gap-2">
              {switchButton('all', `All genes (${all.genes.length})`)}
              {switchButton('outside', `Outside every BGC (${all.outside})`)}
            </div>
          )}
        </div>
        <CorefinderSequenceNote view={all.corefinder} />
      </div>
      {shown === 'all' ? (
        <GeneRoleTable
          bgc={all.scope}
          subject={ALL_GENES_SUBJECT}
          states={states}
          captain={captainWords(report)}
          secretion={secretion}
          servedSampleId={servedSampleId}
          selectedGene={selectedGene}
          onSelectGene={setSelectedGene}
          corefinder={labels}
          onOpenBgc={onOpenBgc}
        />
      ) : (
        outside.state === 'genes' && (
          <GeneRoleTable
            bgc={outside.scope}
            subject={OUTSIDE_GENES_SUBJECT}
            states={states}
            captain={captainWords(report)}
            secretion={secretion}
            servedSampleId={servedSampleId}
            selectedGene={selectedGene}
            onSelectGene={setSelectedGene}
            corefinder={labels}
          />
        )
      )}
    </section>
  );
};
