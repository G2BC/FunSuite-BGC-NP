import React, { useMemo, useState } from 'react';
import { Info, Rows3 } from 'lucide-react';
import type { GeneFeature } from '../../types/bgc';
import { useBgcData } from '../../context/BgcDataContext';
import {
  bgcAnnotateStates,
  secretionRecord,
  type CorefinderSequenceView,
  type OutsideGenesView,
} from '../../utils/annotationRecord';
import { captainWords } from '../../utils/captainOrientation';
import { BGC_ANNOTATE, GENE_PREDICTION, stepTitle } from '../../utils/steps';
import { GeneRoleTable, OUTSIDE_GENES_SUBJECT } from './GeneRoleTable';

/**
 * The genes no BGC lists (T614, `docs/bgc_annotate.md` §1): with Gene Prediction, BGC Annotate annotates every protein Gene Prediction kept, the genes of the BGCs and the rest. A
 * gene of the rest is annotated like any other (role, level, evidence, flags) but has no BGC and so no BGC context; this section lists them on the BGC Annotate
 * step page, with the same table, evidence drawer and server endpoint as the genes of a cluster (`GeneRoleTable`), and says what CoreFinder did on the sequence
 * (it always runs with Gene Prediction: it labels every protein, and a sequence with more than 127 CDS is skipped with the reason recorded). Every word is the record's
 * (`utils/annotationRecord.ts` `outsideBgcGenes`, the one reader): a dataset that did not come through Gene Prediction draws nothing, one whose BGC Mining report predates
 * the record says so, and nothing is inferred from the genes of the BGCs.
 */

const NOTE_CLASSES =
  'flex items-start gap-2 rounded-2xl border border-dashed border-slate-400 dark:border-slate-600 bg-slate-50 dark:bg-dark-950/40 p-4';

/** What CoreFinder did on the Gene Prediction sequence, in the dataset's own words. */
export const CorefinderSequenceNote: React.FC<{ view: CorefinderSequenceView }> = ({ view }) => {
  if (view.state === 'not_recorded') {
    return (
      <p className="text-xs text-slate-700 dark:text-slate-300 [overflow-wrap:anywhere]" data-testid="outside-genes-corefinder">
        The dataset records no CoreFinder run over the sequence, so no gene below carries a CoreFinder label.
      </p>
    );
  }
  if (view.state === 'ran') {
    return (
      <p className="text-xs text-slate-700 dark:text-slate-300 [overflow-wrap:anywhere]" data-testid="outside-genes-corefinder">
        {view.words}.
      </p>
    );
  }
  return (
    <p className="text-xs text-amber-900 dark:text-amber-200 [overflow-wrap:anywhere]" data-testid="outside-genes-corefinder">
      <span className="font-semibold">{view.state === 'skipped' ? 'CoreFinder was not run on the sequence: ' : 'CoreFinder failed on the sequence: '}</span>
      {view.reason}
    </p>
  );
};

export const OutsideGenesSection: React.FC<{ view: OutsideGenesView }> = ({ view }) => {
  const { report, servedSampleId } = useBgcData();
  const states = useMemo(() => bgcAnnotateStates(report.metadata, servedSampleId !== null), [report.metadata, servedSampleId]);
  const secretion = useMemo(() => secretionRecord(report.metadata), [report.metadata]);
  const [selectedGene, setSelectedGene] = useState<GeneFeature | null>(null);

  if (view.state === 'not_applicable') return null;
  if (view.state === 'not_recorded' || view.state === 'none') {
    return (
      <section aria-labelledby="outside-genes-heading" data-testid="outside-genes-section" className="space-y-3">
        <h3 id="outside-genes-heading" className="text-sm font-bold text-slate-800 dark:text-slate-100">
          Genes outside every BGC
        </h3>
        <div role="note" data-testid="outside-genes-note" className={NOTE_CLASSES}>
          <Info className="w-4 h-4 mt-0.5 shrink-0 text-slate-600 dark:text-slate-400" aria-hidden="true" />
          <p className="min-w-0 text-xs leading-relaxed text-slate-700 dark:text-slate-300 [overflow-wrap:anywhere]">{view.note}</p>
        </div>
        {view.state === 'none' && <CorefinderSequenceNote view={view.corefinder} />}
      </section>
    );
  }
  return (
    <section aria-labelledby="outside-genes-heading" data-testid="outside-genes-section" className="space-y-4">
      <div className="space-y-1.5">
        <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
          <Rows3 className="w-5 h-5 shrink-0 text-cyan-700 dark:text-cyan-400" aria-hidden="true" />
          <h3 id="outside-genes-heading" className="text-lg font-bold text-slate-900 dark:text-slate-100 tracking-tight">
            Genes outside every BGC ({view.count})
          </h3>
        </div>
        <p className="text-xs text-slate-600 dark:text-slate-400 [overflow-wrap:anywhere]">
          When the genes come from {stepTitle(GENE_PREDICTION)}, {stepTitle(BGC_ANNOTATE)} annotates every protein it kept, not only the genes of the BGCs. These genes lie in no BGC, so
          each is decided on its own evidence: it has no BGC context (no edge of a BGC, no partner gene, no detector vote of a BGC). Open a gene to see the evidence
          behind its role.
        </p>
        <CorefinderSequenceNote view={view.corefinder} />
      </div>
      <GeneRoleTable
        bgc={view.scope}
        subject={OUTSIDE_GENES_SUBJECT}
        states={states}
        captain={captainWords(report)}
        secretion={secretion}
        servedSampleId={servedSampleId}
        selectedGene={selectedGene}
        onSelectGene={setSelectedGene}
      />
    </section>
  );
};
