import React, { useMemo } from 'react';
import { Info } from 'lucide-react';
import { useBgcData } from '../context/BgcDataContext';
import type { GeneFeature } from '../types/bgc';
import { AnnotationExportsCard } from '../components/common/AnnotationExports';
import { GeneCountShortfall } from '../components/genes/GeneCountShortfall';
import { StarshipGenesFilters, GenesPager } from '../components/genes/StarshipGenesFilters';
import { StarshipGenesTable } from '../components/genes/StarshipGenesTable';
import { CorefinderSequenceNote } from '../components/genes/CorefinderSequenceNote';
import { bgcAnnotateStates, secretionRecord } from '../utils/annotationRecord';
import { sampleNameOfKey } from '../utils/resultsFolders';
import { sampleDisplayFields } from '../utils/sampleKey';
import { geneCountView } from '../utils/sequenceGenes';
import { shownGenes, starshipGenesView, type GenesTable } from '../utils/starshipGenes';
import { useAnnotationExports } from '../utils/useAnnotationExports';
import { useSelectedGene } from '../utils/useSelectedGene';
import { useViewChoices } from '../utils/useViewChoices';

/**
 * The Starship's `Genes` view, `#/s/<sample>/all/genes` (T803, `docs/redesign/proposal.md` §6.4 and §6.5, mock-up `a7`): every gene Gene Prediction kept, in one table, in place of the two
 * gene tables the sequence had (BGC Mining's, under the whole-sequence track, and BGC Annotate's, with the roles and the evidence). The heading carries the sequence, its organism and length and
 * how many genes there are; under it the filter and the table (`components/genes/`). The choices inside the view are the address's (`utils/viewRoute.ts`): the filter `q`, the table `genes`
 * (every gene, or the ones no cluster lists), the page `page` and the open gene `gene` (the dashboard's map links each flag here with the gene in it). `utils/starshipGenes.ts` decides the rows,
 * the columns and the page; a shortfall of the genes (a gene with no summary, no CoreFinder label or missing from the written files) is the only thing said beside the table, in the degraded lines of
 * `GeneCountShortfall`, and CoreFinder says something only where it was skipped or failed (decision 73: data first, no explanation of a rule). After the table, the annotated TSV, GFF3 and GenBank of
 * BGC Annotate are a strip of the view (T808: the home of the whole-sample BGC Annotate page's downloads; `AnnotationExportsCard`, the one the Clusters view's annotation set draws).
 */
const NOTE_CLASSES = 'flex items-start gap-2 rounded-2xl border border-dashed border-slate-400 dark:border-slate-600 bg-slate-50 dark:bg-dark-950/40 p-4';

export const StarshipGenesPage: React.FC<{ headingId: string }> = ({ headingId }) => {
  const { report, servedSampleId } = useBgcData();
  const { choice, number, query, hrefWith, replace } = useViewChoices();
  // every hook runs before the early returns below (a reload renders once without the dataset and again with it, error #310, T83)
  const view = useMemo(() => starshipGenesView(report), [report]);
  const states = useMemo(() => bgcAnnotateStates(report.metadata, servedSampleId !== null), [report.metadata, servedSampleId]);
  const secretion = useMemo(() => secretionRecord(report.metadata), [report.metadata]);
  const countLine = useMemo(() => geneCountView(report)?.line ?? null, [report]);
  const [selectedGene] = useSelectedGene(view.state === 'genes' ? view.scope.genes : []);
  // the annotated TSV, GFF3 and GenBank of BGC Annotate: a strip of this view (proposal §6.5, as the Clusters view's annotation set draws it after its table)
  const { exports: annotatedExports, retry: retryExports } = useAnnotationExports(servedSampleId, view.state === 'genes' && view.rows.length > 0);

  const name = sampleNameOfKey(servedSampleId ?? report.sample_id ?? '') || report.sample_id || '';
  const { organism, strain } = sampleDisplayFields(report);

  if (view.state !== 'genes') {
    return (
      <div className="space-y-3" data-testid="starship-genes-page">
        <h1 id={headingId} tabIndex={-1} className="text-base font-semibold text-slate-900 dark:text-slate-100">
          Genes
        </h1>
        <div role="note" data-testid="starship-genes-note" className={NOTE_CLASSES}>
          <Info className="w-4 h-4 mt-0.5 shrink-0 text-slate-600 dark:text-slate-400" aria-hidden="true" />
          <p className="min-w-0 text-xs leading-relaxed text-slate-700 dark:text-slate-300 [overflow-wrap:anywhere]">
            {view.state === 'not_recorded' ? view.note : `${name || 'This sample'} lists no genes of a Gene Prediction sequence.`}
          </p>
        </div>
      </div>
    );
  }

  const table: GenesTable = choice('genes') === 'outside' ? 'outside' : 'all';
  const named = Object.prototype.hasOwnProperty.call(query, 'page') ? number('page') : null;
  const shown = shownGenes(view.rows, { table, q: choice('q'), page: named, gene: choice('gene') });
  const total = view.rows.length;
  // The page shown is kept in the address by a choice of gene: an address that names a gene and no page shows the gene's page, so opening and closing a gene must not send the table to page 1
  // (a page the address leaves out is page 1, and page 1 is the default the address does not spell). A change of page or of table closes the evidence: the gene belongs to the page it was opened on.
  const selectGene = (gene: GeneFeature | null) => replace({ gene: gene === null ? null : gene.locus_tag, page: shown.page });

  return (
    <div className="space-y-3" data-testid="starship-genes-page">
      <div className="flex flex-wrap items-baseline gap-x-4 gap-y-1" data-testid="starship-genes-head">
        <h1 id={headingId} tabIndex={-1} className="text-base font-semibold text-slate-900 dark:text-slate-100">
          Genes
        </h1>
        <span className="min-w-0 font-mono text-xs text-slate-700 dark:text-slate-300 [overflow-wrap:anywhere]" data-testid="starship-genes-sample">
          {name}
        </span>
        {(organism !== '' || strain !== '') && (
          <span className="min-w-0 text-xs text-slate-600 dark:text-slate-400 [overflow-wrap:anywhere]" data-testid="starship-genes-organism">
            {organism !== '' && <i>{organism}</i>}
            {organism !== '' && strain !== '' && ' '}
            {strain}
          </span>
        )}
        {view.lengthBp !== null && (
          <span className="text-xs text-slate-600 dark:text-slate-400" data-testid="starship-genes-length">
            {view.lengthBp.toLocaleString('en-US')} bp
          </span>
        )}
        <span className="text-xs text-slate-600 dark:text-slate-400" data-testid="starship-genes-count" title={countLine ?? undefined}>
          {total.toLocaleString('en-US')} {total === 1 ? 'gene' : 'genes'}
        </span>
      </div>

      <GeneCountShortfall />
      <CorefinderSequenceNote view={view.corefinder} />

      {total === 0 ? (
        <p data-testid="no-genes" className="text-xs text-slate-700 dark:text-slate-300 [overflow-wrap:anywhere]">
          No gene records for {name}.
        </p>
      ) : (
        <>
          <StarshipGenesFilters
            q={choice('q')}
            onQuery={(q) => replace({ q, page: null })}
            table={table}
            allCount={total}
            outsideCount={view.outsideCount}
            shown={shown}
            // a choice of table drops the open gene and the page: they belong to the table they were chosen in
            hrefOfTable={(next) => hrefWith({ genes: next === 'all' ? null : next, gene: null, page: null })}
            hrefOfPage={(page) => hrefWith({ page, gene: null })}
          />
          <StarshipGenesTable
            view={view}
            shown={shown}
            states={states}
            secretion={secretion}
            servedSampleId={servedSampleId}
            selectedGene={selectedGene}
            onSelectGene={selectGene}
            hrefOfGene={(tag) => hrefWith({ gene: tag, page: shown.page })}
          />
          <GenesPager shown={shown} hrefOfPage={(page) => hrefWith({ page, gene: null })} label="Pages of genes, below the table" />
          <AnnotationExportsCard sampleId={servedSampleId} view={annotatedExports} onRetry={retryExports} />
        </>
      )}
    </div>
  );
};
