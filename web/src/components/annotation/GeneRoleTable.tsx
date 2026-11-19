import React, { useEffect, useRef, useState } from 'react';
import { ChevronDown, ChevronRight, ListTree, Search } from 'lucide-react';
import type { GeneFeature } from '../../types/bgc';
import {
  corefinderCell,
  corefinderHeading,
  geneAnnotation,
  geneCharacterizedReferences,
  geneColumns,
  geneProduct,
  geneProductMatches,
  geneSecretion,
  geneSelfResistance,
  geneSymbol,
  geneVirulence,
  TM_NOT_ASSESSED_CAPTION,
  type AnnotateStatesView,
  type CorefinderLabels,
  type GenePlacement,
  type GeneScope,
  type GeneSummaryView,
  type SecretionRecordView,
} from '../../utils/annotationRecord';
import type { CaptainWords } from '../../utils/captainOrientation';
import { geneRole } from '../../utils/geneColour';
import { strandMark } from '../../utils/geneStrand';
import { bgcLinkProps } from '../../utils/openBgc';
import { geneDetectorSupport, geneModelFlag } from '../../utils/sequenceGenes';
import { useBgcGeneEvidenceRows } from '../../utils/useBgcGeneEvidenceRows';
import { AnnotationRoleChip, EvidenceLevelBadge, SecretionChip } from './AnnotationBadges';
import { AnnotationEvidenceDrawer } from './AnnotationEvidenceDrawer';
import { LocalizationCell } from './LocalizationSecretion';
import { ResistanceCell } from './ResistanceCandidates';
import { VirulenceCell } from './VirulenceAxis';

/**
 * Every gene of a BGC with BGC Annotate's summary of it (T281, spec §2.2; T629, board decision 73: the old "Gene & Domain Features" tab is merged into this table).
 * One row per gene in the cluster's order, five columns of data and no explanation: the gene (locus tag, name, coordinates and strand), its product (BGC Annotate's, with
 * its source under it, else the input file's label), role and evidence level in one cell, protein class and catalytic integrity in one cell (integrity whenever a residue check
 * assessed it), and localization and classical secretion in one cell. A column no gene has a value for is not drawn, and a value a gene has none of is not written: there is
 * no "None recorded", no "Not run" and no legend (a failed annotator is the one line the tab draws above the card). Flags and conflicts are in the gene's evidence drawer.
 * A gene's "Evidence" button opens the drawer of what that summary rests on, below the table (a row spanning a table that scrolls sideways would run past a phone's screen,
 * T236). The open gene is the page's one gene selection (T193): the track outlines it and the table marks it too, and a gene picked on the track is the open one when this tab
 * is shown. A gene BGC Annotate has no summary of keeps the BGC Mining tools' role (its source under it) and the input file's product label. Every value is the summary's
 * (`utils/annotationRecord.ts`). The rows behind a gene's evidence ids are not in the dataset: opening the first gene asks the server for the rows of the whole cluster
 * (`utils/useBgcGeneEvidenceRows.ts`, T352), and the drawer says loading, the server's refusal, "opened from a file" or shows the gene's rows.
 */

/**
 * What the table is the genes of: a BGC (the BGC page's tab, the default), with Gene Prediction the genes no BGC lists (T614) or every gene Gene Prediction kept (T640), both on
 * BGC Annotate's step page. The rows, the columns, the evidence drawer and the hook are the same for all; only the nouns differ. CoreFinder's label is a column (its run's scope in the heading, once) when the caller passes `corefinder` (a Gene Prediction dataset: CoreFinder read the whole sequence, so every gene carries a label of its own, a gene of a BGC too).
 */
export interface GeneTableSubject {
  testId: string;
  heading: string;
  /** "Genes of this cluster", the region's and the caption's noun phrase. */
  genes: string;
}

export const CLUSTER_GENES_SUBJECT: GeneTableSubject = {
  testId: 'gene-role-table',
  heading: 'Gene table',
  genes: 'Genes of this cluster',
};

export const OUTSIDE_GENES_SUBJECT: GeneTableSubject = {
  testId: 'outside-genes-table',
  heading: 'Gene table',
  genes: 'Genes outside every BGC',
};

export const ALL_GENES_SUBJECT: GeneTableSubject = {
  testId: 'all-genes-table',
  heading: 'All genes',
  genes: 'Every gene Gene Prediction kept',
};

/** A table of genes: a BGC, the genes no BGC lists (`outsideBgcGenes`) or every gene (`stepZeroGenes`, which adds the `placement` of each gene: its BGCs and the key of its evidence rows). */
export type GeneTableScope = Omit<GeneScope, 'genes'> & { consolidated_id: string; genes: readonly GeneFeature[]; placement?: GenePlacement };

/** The part of a gene's summary the merged class cell shows: the class, its subclass and, where a residue check assessed it, the catalytic integrity. */
const integrityShown = (gene: GeneSummaryView): boolean => gene.integrity.state === 'value' && gene.integrity.value.assessed === true;

export const GeneRoleTable: React.FC<{
  bgc: GeneTableScope;
  subject?: GeneTableSubject;
  states: AnnotateStatesView;
  /** The words the dataset speaks of a starfish YR call in (`captainWords(report)`, T634): the class of such a gene is a captain on a Starship sequence, a candidate captain on a genome. */
  captain: CaptainWords;
  /** The run's record of the secretion calibration (`metadata.reconciliation.secretion`), for the open gene's drawer. */
  secretion: SecretionRecordView;
  servedSampleId: string | null;
  selectedGene: GeneFeature | null;
  onSelectGene: (gene: GeneFeature | null) => void;
  /** CoreFinder's labels (`corefinderLabels(...)`): given, each gene shows its label in a CoreFinder column whose heading says the scope of the run; `null` / absent for a genome. */
  corefinder?: CorefinderLabels | null;
  /** Makes a BGC id of the BGC column a button (the step page opens the BGC on its BGC Annotate tab); without it the ids are text. */
  /** The BGC ids of a gene are links to the cluster's BGC Annotate tab (T794); left out, they are plain text. */
  linkBgcs?: boolean;
}> = ({ bgc, subject = CLUSTER_GENES_SUBJECT, states, captain, secretion, servedSampleId, selectedGene, onSelectGene, corefinder = null, linkBgcs = false }) => {
  const genes = bgc.genes || [];
  const [searchTerm, setSearchTerm] = useState('');
  const columns = geneColumns(bgc, states);
  // the merged cells: a column is drawn when some gene has a value in either half of it
  const showClass = columns.proteinClass.shown || columns.integrity.shown;
  const showWhere = columns.localization.shown || columns.secretion.shown;
  // T687: the virulence column is drawn when some gene has a claim on the axis (a candidate, a supported or a tested negative association, or an effector candidate)
  const showVirulence = columns.virulenceColumn.shown;
  // T695: the resistance column is drawn when some gene is a self-resistance candidate or has a bacterial AMR profile (a co-location and a test that is not assessable are the drawer's)
  const showResistance = columns.resistanceColumn.shown;
  const openTag = selectedGene && genes.some((g) => g.locus_tag === selectedGene.locus_tag) ? selectedGene.locus_tag : null;
  const openGene = openTag ? genes.find((g) => g.locus_tag === openTag) ?? null : null;
  const openView = openGene ? geneAnnotation(openGene, bgc, captain) : null;
  // a table of every gene asks the rows under the open gene's own BGC (or the genes outside every BGC): one request answers for all the genes of that key
  const evidenceScope = bgc.placement && openGene ? bgc.placement.evidenceScope(openGene.locus_tag) : bgc;
  const { rows: evidence, retry: retryEvidence } = useBgcGeneEvidenceRows(evidenceScope, servedSampleId, openView?.state === 'annotated');
  const buttons = useRef(new Map<string, HTMLButtonElement>());
  const drawerRef = useRef<HTMLElement>(null);
  // The drawer is revealed when a gene is opened from here, never at mount (coming back to the tab does not move the page). Opened
  // by a key (a button's click event with `detail` 0), it takes the focus, as the GCF drawer does (T215): revealing it with the focus
  // left on the button scrolled the button off the top of the screen (measured, 1280 and 390 px). Opened by a pointer, the focus
  // stays on the button and the drawer is scrolled into view.
  const opened = useRef<'key' | 'pointer' | null>(null);
  useEffect(() => {
    const how = opened.current;
    if (!how || !openTag) return;
    opened.current = null;
    if (how === 'key') drawerRef.current?.focus();
    else drawerRef.current?.scrollIntoView({ block: 'nearest' });
  }, [openTag]);
  const drawerId = 'annotation-evidence-drawer';
  // "Ask the server again" leaves the page when the rows are asked for again (its refusal gives way to "loading"), which would drop the focus
  // on the body: the drawer, which stays through every state, takes it (the drawer's own focus target, as when a key opened it).
  const askAgain = () => {
    retryEvidence();
    drawerRef.current?.focus();
  };

  const toggle = (gene: GeneFeature, event: React.MouseEvent<HTMLButtonElement>) => {
    opened.current = openTag === gene.locus_tag ? null : event.detail === 0 ? 'key' : 'pointer';
    onSelectGene(openTag === gene.locus_tag ? null : gene);
  };
  const close = () => {
    const tag = openTag;
    onSelectGene(null);
    if (tag) buttons.current.get(tag)?.focus();
  };

  // A cluster with no gene record has no table: one line (a plain sentence, not a card with only a title).
  if (genes.length === 0) {
    return (
      <p data-testid="no-genes" className="text-xs text-slate-700 dark:text-slate-300 [overflow-wrap:anywhere]">
        No gene records for {bgc.consolidated_id}.
      </p>
    );
  }

  const term = searchTerm.trim().toLowerCase();
  const shownGenes = term === '' ? genes : genes.filter((g) => g.locus_tag.toLowerCase().includes(term) || (g.gene_name && g.gene_name.toLowerCase().includes(term)) || geneProductMatches(g, term));
  const placement = bgc.placement;
  // CoreFinder's label is a column of its own, its scope said once in the heading (T772b)
  const showCorefinder = corefinder !== null && genes.some((g) => corefinderCell(g, corefinder) !== null);
  const columnCount = 3 + (placement ? 1 : 0) + (showCorefinder ? 1 : 0) + (showClass ? 1 : 0) + (showVirulence ? 1 : 0) + (showResistance ? 1 : 0) + (showWhere ? 1 : 0);

  return (
    <section
      aria-labelledby={`${subject.testId}-heading`}
      data-testid={subject.testId}
      className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white/95 dark:bg-dark-900/90 shadow-sm p-4 sm:p-6 space-y-4"
    >
      <div className="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-3">
        <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
          <ListTree className="w-4 h-4 shrink-0 text-cyan-700 dark:text-cyan-400" aria-hidden="true" />
          <h4 id={`${subject.testId}-heading`} className="text-sm font-bold text-slate-800 dark:text-slate-100">
            {subject.heading}
          </h4>
          <span className="px-2 py-0.5 rounded-full text-caption font-semibold bg-slate-100 dark:bg-dark-800 text-slate-700 dark:text-slate-300 border border-slate-300 dark:border-slate-600">
            {shownGenes.length} {shownGenes.length === 1 ? 'gene' : 'genes'}
          </span>
        </div>
        <div className="relative w-full sm:w-72 sm:shrink-0">
          <Search className="w-3.5 h-3.5 text-slate-600 dark:text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" aria-hidden="true" />
          <input
            type="text"
            placeholder="Search locus tag, gene name, product..."
            aria-label="Search locus tag, gene name, product"
            value={searchTerm}
            onChange={(e) => setSearchTerm(e.target.value)}
            className="w-full pl-9 pr-3 py-1.5 rounded-lg bg-slate-100 dark:bg-dark-950 border border-slate-300 dark:border-slate-600 text-xs text-slate-900 dark:text-slate-200 focus:outline-none focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus:border-cyan-700 dark:focus:border-cyan-400 placeholder-slate-600 dark:placeholder-slate-400"
          />
        </div>
      </div>

      <div
        role="region"
        aria-label={`${subject.genes} with their product, role, evidence level, protein class, catalytic integrity, localization and secretion (scrolls on a narrow screen)`}
        tabIndex={0}
        className="overflow-auto max-h-[32rem] rounded-lg border border-slate-200 dark:border-slate-800 px-3 py-1 focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:outline-none"
      >
        <table className={`w-full text-left text-xs border-collapse ${columnCount > 3 ? (showVirulence && showResistance ? 'min-w-[68rem]' : showVirulence || showResistance ? 'min-w-[56rem]' : 'min-w-[44rem]') : 'min-w-[30rem]'}`}>
          <caption className="sr-only">{subject.genes} with the product, role, evidence level, protein class, catalytic integrity, localization and classical-secretion class BGC Annotate decided for each</caption>
          <thead>
            <tr className="border-b border-slate-200 dark:border-slate-800 text-slate-600 dark:text-slate-400 font-semibold uppercase tracking-wider text-caption">
              <th scope="col" className="py-2 pr-3">Gene</th>
              {placement && <th scope="col" className="py-2 pr-3">BGC</th>}
              <th scope="col" className="py-2 pr-3">Product</th>
              <th scope="col" className="py-2 pr-3">Role and level</th>
              {showCorefinder && <th scope="col" className="py-2 pr-3">{corefinderHeading(corefinder)}</th>}
              {showClass && <th scope="col" className="py-2 pr-3">Protein class and integrity</th>}
              {showVirulence && <th scope="col" className="py-2 pr-3">Virulence</th>}
              {showResistance && <th scope="col" className="py-2 pr-3">Resistance</th>}
              {showWhere && <th scope="col" className="py-2">Localization and secretion</th>}
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100 dark:divide-slate-800/60 align-top">
            {shownGenes.length === 0 && (
              <tr>
                <td colSpan={columnCount} className="py-4 text-slate-700 dark:text-slate-300">
                  No gene matches &ldquo;{searchTerm}&rdquo;.
                </td>
              </tr>
            )}
            {shownGenes.map((gene) => {
              const view = geneAnnotation(gene, bgc, captain);
              const isOpen = openTag === gene.locus_tag;
              const product = geneProduct(gene);
              const symbol = geneSymbol(gene);
              const mining = view.state === 'annotated' ? null : geneRole(gene, bgc);
              return (
                <tr key={gene.locus_tag} data-testid="gene-role-row">
                  <th
                    scope="row"
                    className={`py-2.5 pr-3 pl-2 text-left font-normal min-w-[11.5rem] ${
                      isOpen ? 'shadow-[inset_4px_0_0_0_theme(colors.cyan.700)] dark:shadow-[inset_4px_0_0_0_theme(colors.cyan.500)]' : ''
                    }`}
                  >
                    <div className="font-mono font-bold text-cyan-800 dark:text-cyan-300 break-all">{gene.locus_tag}</div>
                    {symbol && (
                      <div className="text-caption text-slate-600 dark:text-slate-400 break-all">
                        <i data-testid="gene-name">{symbol.name}</i>
                        {symbol.sourceWords && <span data-testid="gene-name-source" className="block break-normal">{symbol.sourceWords}</span>}
                      </div>
                    )}
                    <div data-testid="gene-coordinates" className="font-mono text-caption text-slate-600 dark:text-slate-400 whitespace-nowrap">
                      {gene.start.toLocaleString()}–{gene.end.toLocaleString()} ({strandMark(gene.strand)})
                    </div>
                    {view.state === 'annotated' && (
                      <div className="mt-1.5">
                        <button
                          type="button"
                          ref={(el) => {
                            if (el) buttons.current.set(gene.locus_tag, el);
                            else buttons.current.delete(gene.locus_tag);
                          }}
                          aria-expanded={isOpen}
                          aria-controls={isOpen ? drawerId : undefined}
                          aria-label={`Evidence of ${gene.locus_tag}: ${isOpen ? 'close' : 'open'} what its summary rests on`}
                          onClick={(event) => toggle(gene, event)}
                          className="inline-flex items-center gap-1 px-2 py-0.5 rounded text-caption font-semibold bg-slate-100 dark:bg-dark-800 hover:bg-slate-200 dark:hover:bg-dark-700 text-slate-700 dark:text-slate-300 border border-slate-300 dark:border-slate-600 transition-colors cursor-pointer focus:outline-none focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400"
                        >
                          <span>Evidence</span>
                          {isOpen ? <ChevronDown className="w-3 h-3" aria-hidden="true" /> : <ChevronRight className="w-3 h-3" aria-hidden="true" />}
                        </button>
                      </div>
                    )}
                  </th>
                  {placement && (
                    <td data-testid="gene-bgc" className="py-2.5 pr-3 min-w-[8rem] text-slate-800 dark:text-slate-200 [overflow-wrap:anywhere]">
                      <BgcIds ids={placement.bgcIds(gene.locus_tag)} link={linkBgcs} />
                    </td>
                  )}
                  <td className="py-2.5 pr-3 min-w-[12rem] max-w-xs text-slate-800 dark:text-slate-200 [overflow-wrap:anywhere]">
                    <div data-testid="gene-product-name">{product.name}</div>
                    {product.state === 'recorded' && product.kind !== 'none' && (
                      <div data-testid="gene-product-source" className="mt-0.5 text-caption text-slate-600 dark:text-slate-400">
                        {product.sourceShort}
                      </div>
                    )}
                  </td>
                  <td className="py-2.5 pr-3 min-w-[9rem]">
                    {view.state === 'annotated' ? (
                      <div className="flex flex-wrap items-center gap-1.5">
                        <AnnotationRoleChip role={view.gene.role} />
                        <EvidenceLevelBadge level={view.gene.level} />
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
                  {showCorefinder && (
                    <td data-testid="gene-corefinder" className="py-2.5 pr-3 min-w-[7rem] text-slate-800 dark:text-slate-200 [overflow-wrap:anywhere]">
                      {corefinderCell(gene, corefinder)}
                    </td>
                  )}
                  {showClass && (
                    <td className="py-2.5 pr-3 min-w-[11rem] text-slate-800 dark:text-slate-200 [overflow-wrap:anywhere]">
                      {view.state === 'annotated' && (
                        <>
                          {view.gene.classWord !== null && <div>{view.gene.classWord}</div>}
                          {view.gene.subclass && <div className="font-mono text-caption text-slate-600 dark:text-slate-400 break-all">{view.gene.subclass}</div>}
                          {integrityShown(view.gene) && view.gene.integrity.state === 'value' && (
                            <div data-testid="gene-integrity" className={view.gene.integrity.value.degraded ? 'text-caption font-semibold text-amber-900 dark:text-amber-200' : 'text-caption text-slate-700 dark:text-slate-300'}>
                              Integrity: {view.gene.integrity.value.word}
                            </div>
                          )}
                        </>
                      )}
                    </td>
                  )}
                  {showVirulence && (
                    <td className="py-2.5 pr-3 min-w-[11rem] text-slate-800 dark:text-slate-200 [overflow-wrap:anywhere]">
                      {view.state === 'annotated' && <VirulenceCell view={geneVirulence(view.gene)} />}
                    </td>
                  )}
                  {showResistance && (
                    <td className="py-2.5 pr-3 min-w-[12rem] text-slate-800 dark:text-slate-200 [overflow-wrap:anywhere]">
                      {view.state === 'annotated' && <ResistanceCell view={geneSelfResistance(view.gene)} />}
                    </td>
                  )}
                  {showWhere && (
                    <td className="py-2.5 min-w-[10rem] text-slate-800 dark:text-slate-200 [overflow-wrap:anywhere]">
                      {view.state === 'annotated' && <WhereCell gene={view.gene} states={states} record={secretion} />}
                    </td>
                  )}
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>

      {openGene && openView?.state === 'annotated' && (
        <AnnotationEvidenceDrawer
          ref={drawerRef}
          id={drawerId}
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
          onRetryEvidence={askAgain}
          onClose={close}
        />
      )}
    </section>
  );
};

/** The BGCs that list a gene ("none": it lies in no BGC); a link that opens the BGC where the page offers it. */
const BgcIds: React.FC<{ ids: readonly string[]; link: boolean }> = ({ ids, link }) => {
  if (ids.length === 0) return <span>none</span>;
  return (
    <div className="flex flex-col items-start gap-0.5">
      {ids.map((id) =>
        link ? (
          <a
            key={id}
            {...bgcLinkProps(id, 'annotate')}
            aria-label={`Open ${id} on its BGC Annotate tab`}
            className="inline-flex items-center min-h-6 px-1 -mx-1 rounded-sm font-mono font-bold underline underline-offset-2 text-left text-cyan-800 hover:text-cyan-950 dark:text-cyan-300 dark:hover:text-cyan-200 cursor-pointer [overflow-wrap:anywhere] focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:outline-none"
          >
            {id}
          </a>
        ) : (
          <span key={id} className="font-mono font-bold [overflow-wrap:anywhere]">
            {id}
          </span>
        ),
      )}
    </div>
  );
};

/** Where the protein goes: the localization call, the transmembrane count and the classical-secretion class, each only where the summary has a value for it. */
const WhereCell: React.FC<{ gene: GeneSummaryView; states: AnnotateStatesView; record: SecretionRecordView }> = ({ gene, states, record }) => {
  const secretion = geneSecretion(gene, states, record);
  return (
    <>
      {gene.localization.state === 'value' && <LocalizationCell gene={gene} states={states} />}
      {gene.tmCount.state === 'value' && (
        <div className="text-caption text-slate-600 dark:text-slate-400">
          {gene.tmCount.value} TM {gene.tmCount.value === 1 ? 'segment' : 'segments'}
        </div>
      )}
      {gene.tmCount.state === 'not_assessed' && gene.tmCount.flagged && <div className="text-caption text-slate-600 dark:text-slate-400">{TM_NOT_ASSESSED_CAPTION}</div>}
      {secretion.state === 'value' && (
        <div className="mt-1">
          <SecretionChip klass={secretion.secretion.klass} word={secretion.secretion.word} meaning={secretion.secretion.meaning} />
        </div>
      )}
    </>
  );
};
