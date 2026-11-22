import React, { useEffect, useRef } from 'react';
import type { GeneFeature } from '../../types/bgc';
import {
  geneAnnotation,
  geneCharacterizedReferences,
  geneColumns,
  geneProduct,
  geneSelfResistance,
  geneSymbol,
  geneVirulence,
  integrityLine,
  VIRULENCE_COLUMN_TITLE,
  type AnnotateStatesView,
  type GeneSummaryView,
  type SecretionRecordView,
} from '../../utils/annotationRecord';
import { geneRole } from '../../utils/geneColour';
import { strandMark } from '../../utils/geneStrand';
import { bgcLinkProps, isPlainLeftClick } from '../../utils/openBgc';
import { geneDetectorSupport, geneModelFlag } from '../../utils/sequenceGenes';
import { GENES_TABLE_WIDE_QUERY, columnWidths, genesTableCaption, shortClusterId, weakModelWords, type GenesColumn, type ShownGenes, type StarshipGeneRow, type StarshipGenesView } from '../../utils/starshipGenes';
import { useBgcGeneEvidenceRows } from '../../utils/useBgcGeneEvidenceRows';
import { useHeightVariable } from '../../utils/useHeightVariable';
import { useMediaMatch } from '../../utils/useMediaMatch';
import { AnnotationEvidenceDrawer } from '../annotation/AnnotationEvidenceDrawer';
import { GeneSubclass } from '../annotation/FamilyNames';
import { AnnotationRoleChip, EvidenceLevelBadge } from '../annotation/AnnotationBadges';
import { WhereCell } from '../annotation/GeneRoleTable';
import { ResistanceCell } from '../annotation/ResistanceCandidates';
import { VirulenceCell } from '../annotation/VirulenceAxis';
import { ComponentStateChip } from '../genePrediction/StarshipComponentsSection';

/**
 * The Starship's gene table (T803, mock-up `a7`): every gene Gene Prediction kept, one row each, in coordinate order, with the words the two gene tables of the sequence used (BGC Mining's and
 * BGC Annotate's) and nothing else: the gene (locus tag, name, coordinates and strand, and the flag on a weak model), its product, role and evidence level, protein class and integrity,
 * localization and classical secretion, the cluster a detector called and the detectors that put the gene in it, CoreFinder's label, and the Starship captain, component or domain on it. A column that no
 * gene has a value for is not drawn, and the cluster column exists only when a detector called a cluster. `utils/starshipGenes.ts` decides the rows, the columns and the page; the cells are the
 * annotation readers' (`utils/annotationRecord.ts`) drawn as BGC Annotate's cluster table draws them.
 *
 * THE GENE'S EVIDENCE is the address's `gene` (T799): the locus tag is a link to the address with the gene in it, a plain click opens the evidence without a history entry (Back leaves the page,
 * it does not close a drawer) and a modified click opens the address in another tab. The evidence opens ABOVE the table, where a table of up to a hundred rows keeps it in view (BGC Annotate's
 * cluster table has it below, where a table of a few dozen rows is short); its rows are the server's, asked for the gene's own cluster (`useBgcGeneEvidenceRows`, T352). Opened by a key it takes the focus,
 * opened by a pointer it is scrolled into view, and closing it gives the focus back to the gene's link.
 *
 * THE HEADER STICKS where the page has room for it (a window 1280 px wide and 501 px high, `GENES_TABLE_WIDE_QUERY`, which is also `index.css`'s): the scroll region then has no sideways scroll (the
 * table fits) and is no tab stop, and `useHeightVariable` writes the header row's height for the page's scroll padding, so a gene link that takes the focus is not left under it. Below that window
 * the table scrolls sideways in a labelled, focusable region and its header scrolls with it.
 */

const HEAD_CELL = 'border-b border-slate-200 dark:border-slate-800 bg-white dark:bg-dark-900 py-2 pr-3 text-left text-caption font-semibold text-slate-600 dark:text-slate-400';
const CELL_BASE = 'border-b border-slate-100 dark:border-slate-800/60 py-2.5 pr-3 align-top text-slate-800 dark:text-slate-200';
const CELL = `${CELL_BASE} [overflow-wrap:anywhere]`;
const DRAWER_ID = 'annotation-evidence-drawer';

const integrityShown = (gene: GeneSummaryView): boolean => gene.integrity.state === 'value' && gene.integrity.value.assessed === true;

export const StarshipGenesTable: React.FC<{
  view: Extract<StarshipGenesView, { state: 'genes' }>;
  shown: ShownGenes;
  states: AnnotateStatesView;
  secretion: SecretionRecordView;
  /** The dataset's metadata (`report.metadata`): the evidence drawer names the open gene's family from it (`utils/familyNames.ts`). */
  metadata: unknown;
  servedSampleId: string | null;
  /** The gene whose evidence is open (the address's `gene`), or `null`. */
  selectedGene: GeneFeature | null;
  onSelectGene: (gene: GeneFeature | null) => void;
  /** The address of this place with the gene `tag` open, or with none open (`null`): what the gene's link links to. */
  hrefOfGene: (tag: string | null) => string;
}> = ({ view, shown, states, secretion, metadata, servedSampleId, selectedGene, onSelectGene, hrefOfGene }) => {
  const { scope, captainWords } = view;
  const columns = geneColumns(scope, states);
  // the merged cells: a column is drawn when some gene has a value in either half of it
  const showClass = columns.proteinClass.shown || columns.integrity.shown;
  const showWhere = columns.localization.shown || columns.secretion.shown;
  const showVirulence = columns.virulenceColumn.shown;
  const showResistance = columns.resistanceColumn.shown;
  const openTag = selectedGene?.locus_tag ?? null;
  const openGene = openTag === null ? null : (scope.genes.find((gene) => gene.locus_tag === openTag) ?? null);
  const openView = openGene ? geneAnnotation(openGene, scope, captainWords) : null;
  // the rows are asked under the open gene's own BGC (or the genes outside every BGC): one request answers for every gene of that key
  const evidenceScope = openGene ? scope.placement.evidenceScope(openGene.locus_tag) : scope;
  const { rows: evidence, retry: retryEvidence } = useBgcGeneEvidenceRows(evidenceScope, servedSampleId, openView?.state === 'annotated');

  const links = useRef(new Map<string, HTMLAnchorElement>());
  const drawerRef = useRef<HTMLElement>(null);
  // The drawer is revealed when a gene is opened from here, never at mount (coming back to the page does not move it). Opened by a key (a click event with `detail` 0) it takes the focus, as the cluster
  // table's does (T215); opened by a pointer, the focus stays on the link and the drawer is scrolled into view.
  const opened = useRef<'key' | 'pointer' | null>(null);
  useEffect(() => {
    const how = opened.current;
    if (!how || !openTag) return;
    opened.current = null;
    if (how === 'key') drawerRef.current?.focus();
    else drawerRef.current?.scrollIntoView({ block: 'nearest' });
  }, [openTag]);
  // "Ask the server again" is not drawn once the rows are asked for again (its refusal gives way to "loading"), which would drop the focus on the body: the drawer, which stays, takes it
  const askAgain = () => {
    retryEvidence();
    drawerRef.current?.focus();
  };
  const close = () => {
    const tag = openTag;
    onSelectGene(null);
    if (tag) links.current.get(tag)?.focus();
  };
  const toggle = (gene: GeneFeature, event: React.MouseEvent<HTMLAnchorElement>) => {
    // a modified click is the browser's (a new tab opens the address); the plain one opens the evidence here, with no history entry
    if (!isPlainLeftClick(event)) return;
    event.preventDefault();
    opened.current = openTag === gene.locus_tag ? null : event.detail === 0 ? 'key' : 'pointer';
    onSelectGene(openTag === gene.locus_tag ? null : gene);
  };

  // the header row sticks where the page has room (index.css `.genes-region`): the page's scroll padding takes its height, so a focused link is not left under it
  const head = useRef<HTMLTableSectionElement>(null);
  useHeightVariable(head, '--thead-height');
  const sideways = !useMediaMatch(GENES_TABLE_WIDE_QUERY);

  // the columns drawn, in order: their number is the width of a row of one cell, and their shares make the fixed layout of the wide window fit (`columnWidths`)
  const drawn: GenesColumn[] = ['gene', 'product', 'role'];
  if (showClass) drawn.push('class');
  if (showWhere) drawn.push('where');
  if (showVirulence) drawn.push('virulence');
  if (showResistance) drawn.push('resistance');
  if (view.showClusterColumn) drawn.push('cluster');
  if (view.showCorefinderColumn) drawn.push('corefinder');
  if (view.showStarshipColumn) drawn.push('starship');
  const columnCount = drawn.length;
  const widths = columnWidths(drawn);

  return (
    <div className="space-y-3">
      {openGene && openView?.state === 'annotated' && (
        <AnnotationEvidenceDrawer
          ref={drawerRef}
          id={DRAWER_ID}
          gene={openView.gene}
          symbol={geneSymbol(openGene)}
          references={geneCharacterizedReferences(openGene)}
          place={`${openGene.start.toLocaleString()}–${openGene.end.toLocaleString()} (${strandMark(openGene.strand)}, ${(openGene.end - openGene.start + 1).toLocaleString()} bp)`}
          productView={geneProduct(openGene)}
          detectorSupport={geneDetectorSupport(openGene)}
          modelFlag={geneModelFlag(openGene)}
          evidence={evidence}
          states={states}
          secretion={secretion}
          metadata={metadata}
          onRetryEvidence={askAgain}
          onClose={close}
        />
      )}

      <section aria-label="Genes" className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white/95 dark:bg-dark-900/90 shadow-sm">
        <div
          role="region"
          aria-label="Gene table: every gene Gene Prediction kept, in coordinate order"
          tabIndex={sideways ? 0 : undefined}
          data-testid="starship-genes-region"
          className="genes-region rounded-2xl px-3 focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:outline-none"
        >
          <table data-testid="starship-genes-table" className="w-full min-w-[62rem] border-separate border-spacing-0 text-left text-xs">
            <caption className="sr-only">{genesTableCaption(drawn)}</caption>
            <colgroup>
              {drawn.map((column) => (
                <col key={column} className="genes-col" style={{ '--genes-col': `${widths[column]}%` } as React.CSSProperties} />
              ))}
            </colgroup>
            <thead ref={head}>
              <tr>
                <th scope="col" className={`${HEAD_CELL} pl-2`}>Gene</th>
                <th scope="col" className={HEAD_CELL}>Product</th>
                <th scope="col" className={HEAD_CELL}>Role and level</th>
                {showClass && <th scope="col" className={HEAD_CELL}>Protein class and integrity</th>}
                {showWhere && <th scope="col" className={HEAD_CELL}>Localization and secretion</th>}
                {showVirulence && <th scope="col" className={HEAD_CELL} title={VIRULENCE_COLUMN_TITLE}>Virulence</th>}
                {showResistance && <th scope="col" className={HEAD_CELL}>Resistance</th>}
                {view.showClusterColumn && <th scope="col" className={HEAD_CELL}>Cluster and detectors</th>}
                {view.showCorefinderColumn && <th scope="col" className={HEAD_CELL}>CoreFinder</th>}
                {view.showStarshipColumn && <th scope="col" className={HEAD_CELL}>Starship</th>}
              </tr>
            </thead>
            <tbody>
              {shown.pageRows.length === 0 && (
                <tr>
                  <td colSpan={columnCount} className={`${CELL} text-slate-700 dark:text-slate-300`}>
                    No gene matches.
                  </td>
                </tr>
              )}
              {shown.pageRows.map((row) => {
                const annotation = geneAnnotation(row.gene, scope, captainWords);
                const isOpen = openTag === row.locusTag;
                const product = geneProduct(row.gene);
                const symbol = geneSymbol(row.gene);
                const mining = annotation.state === 'annotated' ? null : geneRole(row.gene, scope);
                return (
                  <tr key={row.locusTag} data-testid="starship-gene-row" className="hover:bg-slate-50 dark:hover:bg-dark-800/40">
                    <th
                      scope="row"
                      className={`${CELL} pl-2 text-left font-normal min-w-[11.5rem] ${
                        isOpen ? 'shadow-[inset_4px_0_0_0_theme(colors.cyan.700)] dark:shadow-[inset_4px_0_0_0_theme(colors.cyan.500)]' : ''
                      }`}
                    >
                      {annotation.state === 'annotated' ? (
                        <a
                          href={hrefOfGene(isOpen ? null : row.locusTag)}
                          ref={(el) => {
                            if (el) links.current.set(row.locusTag, el);
                            else links.current.delete(row.locusTag);
                          }}
                          aria-expanded={isOpen}
                          aria-controls={isOpen ? DRAWER_ID : undefined}
                          aria-current={isOpen ? 'true' : undefined}
                          aria-label={`${row.locusTag}: ${isOpen ? 'close' : 'open'} the evidence its summary rests on`}
                          onClick={(event) => toggle(row.gene, event)}
                          className="inline-flex min-h-6 items-center rounded-sm font-mono font-bold text-cyan-800 dark:text-cyan-300 underline-offset-2 hover:underline break-all focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:outline-none"
                        >
                          {row.locusTag}
                        </a>
                      ) : (
                        <span className="font-mono font-bold text-cyan-800 dark:text-cyan-300 break-all">{row.locusTag}</span>
                      )}
                      {symbol && (
                        <div className="text-caption text-slate-600 dark:text-slate-400 break-all">
                          <i data-testid="gene-name">{symbol.name}</i>
                          {symbol.sourceWords && <span data-testid="gene-name-source" className="block break-normal">{symbol.sourceWords}</span>}
                        </div>
                      )}
                      <div data-testid="gene-coordinates" className="font-mono text-caption text-slate-600 dark:text-slate-400 whitespace-nowrap">
                        {row.gene.start.toLocaleString()}–{row.gene.end.toLocaleString()} ({strandMark(row.gene.strand)})
                      </div>
                      {row.modelFlag && (
                        <div className="mt-1">
                          <span
                            data-testid="gene-weak-model"
                            title={row.modelFlag.code}
                            className="inline-block rounded-md border border-amber-700 dark:border-amber-500 bg-amber-50 dark:bg-amber-950/40 px-1.5 py-0.5 text-caption font-semibold text-amber-900 dark:text-amber-200"
                          >
                            {weakModelWords(row.modelFlag)}
                          </span>
                          <span className="sr-only"> ({row.modelFlag.code})</span>
                        </div>
                      )}
                    </th>
                    <td className={`${CELL} min-w-[12rem] max-w-xs`}>
                      <div data-testid="gene-product-name">{product.name}</div>
                      {product.state === 'recorded' && product.kind !== 'none' && (
                        <div data-testid="gene-product-source" className="mt-0.5 text-caption text-slate-600 dark:text-slate-400">
                          {product.sourceShort}
                        </div>
                      )}
                    </td>
                    <td className={`${CELL} min-w-[9rem]`}>
                      {annotation.state === 'annotated' ? (
                        <div className="flex flex-wrap items-center gap-1.5">
                          <AnnotationRoleChip role={annotation.gene.role} />
                          <EvidenceLevelBadge level={annotation.gene.level} role={annotation.gene.role} />
                        </div>
                      ) : (
                        mining && (
                          <>
                            <span
                              data-testid="gene-role-chip"
                              className="inline-block max-w-full px-2 py-0.5 rounded-md text-caption font-semibold shadow-sm [overflow-wrap:anywhere]"
                              style={{ backgroundColor: mining.bg, color: mining.text }}
                            >
                              {mining.label}
                            </span>
                            <div data-testid="gene-role-source" className="mt-0.5 text-caption text-slate-600 dark:text-slate-400">
                              {mining.sourceWords}
                            </div>
                          </>
                        )
                      )}
                    </td>
                    {showClass && (
                      <td className={`${CELL} min-w-[11rem]`}>
                        {annotation.state === 'annotated' && (
                          <>
                            {annotation.gene.classWord !== null && <div>{annotation.gene.classWord}</div>}
                            {annotation.gene.subclass && <GeneSubclass id={annotation.gene.subclass} metadata={metadata} />}
                            {integrityShown(annotation.gene) && annotation.gene.integrity.state === 'value' && (
                              <div data-testid="gene-integrity" className={annotation.gene.integrity.value.degraded ? 'text-caption font-semibold text-amber-900 dark:text-amber-200' : 'text-caption text-slate-700 dark:text-slate-300'}>
                                {integrityLine(annotation.gene.integrity.value)}
                              </div>
                            )}
                          </>
                        )}
                      </td>
                    )}
                    {showWhere && <td className={`${CELL} min-w-[10rem]`}>{annotation.state === 'annotated' && <WhereCell gene={annotation.gene} states={states} record={secretion} />}</td>}
                    {showVirulence && <td className={`${CELL} min-w-[11rem]`}>{annotation.state === 'annotated' && <VirulenceCell view={geneVirulence(annotation.gene)} />}</td>}
                    {showResistance && <td className={`${CELL} min-w-[12rem]`}>{annotation.state === 'annotated' && <ResistanceCell view={geneSelfResistance(annotation.gene)} />}</td>}
                    {view.showClusterColumn && (
                      <td data-testid="gene-cluster" className={`${CELL} min-w-[8rem]`}>
                        <ClusterCell row={row} />
                      </td>
                    )}
                    {view.showCorefinderColumn && (
                      <td data-testid="gene-corefinder" className={`${CELL_BASE} min-w-[7rem] font-mono [overflow-wrap:break-word]`}>
                        {row.corefinder}
                      </td>
                    )}
                    {view.showStarshipColumn && (
                      <td data-testid="gene-starship" className={`${CELL} min-w-[10rem]`}>
                        {row.marks.length > 0 && (
                          <ul className="space-y-1 list-none">
                            {row.marks.map((mark) => (
                              <li key={`${mark.kind}-${mark.text}`} data-testid="gene-starship-mark" className="space-y-1">
                                <div>{mark.text}</div>
                                {mark.state && <ComponentStateChip state={mark.state.key} word={mark.state.word} />}
                              </li>
                            ))}
                          </ul>
                        )}
                      </td>
                    )}
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  );
};

/** The clusters a detector called that list the gene (a link to the cluster's BGC Annotate view each, named by its counter) and the detectors that put the gene in it; nothing for a gene outside every cluster. */
const ClusterCell: React.FC<{ row: StarshipGeneRow }> = ({ row }) => {
  if (row.clusterIds.length === 0) return null;
  return (
    <>
      <div className="flex flex-col items-start gap-0.5">
        {row.clusterIds.map((id) => (
          <a
            key={id}
            {...bgcLinkProps(id, 'annotate')}
            title={id}
            aria-label={`Open ${id} on its BGC Annotate view`}
            className="inline-flex min-h-6 items-center rounded-sm font-mono font-bold text-cyan-800 dark:text-cyan-300 underline underline-offset-2 hover:text-cyan-950 dark:hover:text-cyan-200 cursor-pointer focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:outline-none"
          >
            {shortClusterId(id)}
          </a>
        ))}
      </div>
      {row.detectors.length > 0 && <div data-testid="gene-detectors" className="text-caption text-slate-600 dark:text-slate-400">{row.detectors.join(', ')}</div>}
    </>
  );
};
