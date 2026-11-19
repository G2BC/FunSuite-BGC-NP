import React, { useMemo } from 'react';
import { useBgcData } from '../../context/BgcDataContext';
import { coverageShortfall } from '../../utils/geneCoverage';
import { geneCountView } from '../../utils/sequenceGenes';
import { useFinalOutputFiles } from '../../utils/useFinalOutputFiles';
import { useGeneCoverage } from '../../utils/useGeneCoverage';

/**
 * A shortfall of the genes of a Gene Prediction sequence, said as the degraded lines it is (T640, T803; the user's requirement of 2026-11-01: every gene Gene Prediction kept is annotated and listed):
 * a gene BGC Annotate has no summary of, a gene CoreFinder gave no label, a count that does not add up, and, from the written files, a gene the final output's `genes.tsv`, GenBank or GFF3 lacks
 * (`utils/geneCoverage.ts`). Amber, never a failure; nothing at all when every gene is accounted for (the page's count says how many there are, and the reconciling sentence is the count's tooltip).
 * `utils/sequenceGenes.ts` `geneCountView` words the dataset's own counts; the exporter's sentence is read through the one helper.
 */
export const GeneCountShortfall: React.FC = () => {
  const { report, servedSampleId } = useBgcData();
  const view = useMemo(() => geneCountView(report), [report]);
  // what only the written files say (T638): the exporter's own sentence when genes.tsv, the GenBank or the GFF3 lack a gene, asked only for a Gene Prediction dataset
  const finalOutput = useFinalOutputFiles(view === null ? null : servedSampleId);
  const exported = coverageShortfall(useGeneCoverage(servedSampleId, finalOutput.files, view !== null));
  if (view === null) return null;
  const warnings = exported === null ? view.warnings : [...view.warnings, exported];
  if (warnings.length === 0) return null;
  return (
    <div data-testid="gene-count-shortfalls" className="space-y-1">
      {warnings.map((warning) => (
        <p key={warning} role="alert" data-testid="gene-count-shortfall" className="text-xs font-semibold text-amber-900 dark:text-amber-200 [overflow-wrap:anywhere]">
          {warning}
        </p>
      ))}
    </div>
  );
};
