import React, { useEffect, useRef } from 'react';
import { ChevronDown, ChevronRight, ListTree } from 'lucide-react';
import type { GeneFeature } from '../../types/bgc';
import {
  annotatorState,
  geneAbsenceNote,
  geneAnnotation,
  geneColumns,
  geneCorefinderLabel,
  geneProduct,
  TM_NOT_ASSESSED_CAPTION,
  type AnnotateStatesView,
  type GeneColumnState,
  type GeneScope,
  type GeneSummaryView,
  type SecretionRecordView,
} from '../../utils/annotationRecord';
import { useBgcGeneEvidenceRows } from '../../utils/useBgcGeneEvidenceRows';
import { AnnotationRoleChip, EvidenceLevelBadge } from './AnnotationBadges';
import { AnnotationEvidenceDrawer } from './AnnotationEvidenceDrawer';
import { AnnotatorNotRun } from './AnnotatorStates';
import { LocalizationCell, SecretionCell } from './LocalizationSecretion';

/**
 * Every gene of a BGC with BGC Annotate's summary of it (T281, spec §2.2): its role, protein class, evidence level, catalytic
 * integrity, localization and flags, one row per gene in the cluster's order. A gene's "Evidence" button opens the drawer of
 * what that summary rests on, below the table (a row spanning a table that scrolls sideways would run past a phone's screen,
 * T236). The open gene is the page's one gene selection (T193): the track outlines it and the gene table marks it too, and a
 * gene picked on the track or in the gene table is the open one when this tab is shown again. Every value is the summary's
 * (`utils/annotationRecord.ts`). The rows behind a gene's evidence ids are not in the dataset: opening the first gene asks the server for
 * the rows of the whole cluster (`utils/useBgcGeneEvidenceRows.ts`, T352), and the drawer says loading, the server's refusal, "opened
 * from a file" or shows the gene's rows.
 */

/**
 * What the table is the genes of, in words: a BGC (the BGC page's tab, the default) or, with Gene Prediction, the genes no BGC lists (T614, BGC Annotate's step page). The
 * rows, the columns, the evidence drawer and the hook are the same for both; only the nouns differ, and the second also shows CoreFinder's label under a gene (CoreFinder
 * read the whole sequence, so those genes carry a label of its own).
 */
export interface GeneTableSubject {
  testId: string;
  heading: string;
  /** "Genes of this cluster", the region's and the caption's noun phrase. */
  genes: string;
  /** "No gene of this cluster", the lead of a column note. */
  noGene: string;
  /** "any gene of this cluster", the end of the note under the flags column. */
  anyGene: string;
  corefinderLabel: boolean;
}

export const CLUSTER_GENES_SUBJECT: GeneTableSubject = {
  testId: 'gene-role-table',
  heading: 'Each gene: role, class, level and integrity',
  genes: 'Genes of this cluster',
  noGene: 'No gene of this cluster',
  anyGene: 'any gene of this cluster',
  corefinderLabel: false,
};

export const OUTSIDE_GENES_SUBJECT: GeneTableSubject = {
  testId: 'outside-genes-table',
  heading: 'Each gene outside every BGC: role, class, level and integrity',
  genes: 'Genes outside every BGC',
  noGene: 'No gene outside every BGC',
  anyGene: 'any gene outside every BGC',
  corefinderLabel: true,
};

/** A table of genes: a BGC, or the genes no BGC lists (`outsideBgcGenes`). */
export type GeneTableScope = Omit<GeneScope, 'genes'> & { consolidated_id: string; genes: readonly GeneFeature[] };

/**
 * A value only one annotator sets, in a column that some gene has a value for: the value; a visible "None recorded" where the annotator searched
 * the gene and recorded none (never a bare dash); and, where the annotator did not search the gene, its recorded state (T432: Failed, Not
 * requested, Not searched), or "Not run" when the dataset records none.
 */
const OneValue: React.FC<{
  view: GeneSummaryView['integrity'] | GeneSummaryView['localization'];
  states: AnnotateStatesView;
  children?: React.ReactNode;
}> = ({ view, states, children }) =>
  view.state === 'not_run' ? (
    <AnnotatorNotRun states={states} annotator={view.annotator} unit="gene" fallback={<span className="text-slate-600 dark:text-slate-400">Not run</span>} />
  ) : view.state === 'none' ? (
    <span className="text-slate-700 dark:text-slate-300">None recorded</span>
  ) : (
    <>{children}</>
  );

/**
 * One line for a column that is not drawn because no gene has a value for it (T432): an empty column is an empty component. It says why in the
 * annotator's recorded state; the reasons are in the annotators' list of the cluster's card.
 */
function columnNote(label: string, column: GeneColumnState, states: AnnotateStatesView, none: string, subject: GeneTableSubject): React.ReactNode {
  if (column.shown) return null;
  if (column.why === 'no_value') return <li key={label}>{none}</li>;
  if (column.why === 'not_recorded') return <li key={label}>{label}: {column.note}</li>;
  const entry = annotatorState(states, column.annotator);
  if (column.tool !== undefined) {
    // an annotator that ran without the tool that fills the column (SignalP of `localization`): the tool's own recorded state
    const tool = entry?.tools.find((candidate) => candidate.tool === column.tool);
    return (
      <li key={label}>
        {label}: {subject.noGene.toLowerCase()} has a class, because <span className="font-mono">{column.tool}</span> did not run
        {tool && tool.status !== 'done' ? (
          <>
            {' '}
            (<span className="font-semibold">{tool.word}</span>).
          </>
        ) : (
          '.'
        )}
      </li>
    );
  }
  return (
    <li key={label}>
      {label}: {subject.noGene.toLowerCase()} was searched by <span className="font-mono">{column.annotator}</span>
      {entry && entry.kind !== 'ran' && entry.kind !== 'partial' ? (
        <>
          {' '}
          (<span className="font-semibold">{entry.word}</span>).
        </>
      ) : (
        '.'
      )}
    </li>
  );
}

export const GeneRoleTable: React.FC<{
  bgc: GeneTableScope;
  subject?: GeneTableSubject;
  states: AnnotateStatesView;
  /** The run's record of the secretion calibration (`metadata.reconciliation.secretion`), for the open gene's drawer. */
  secretion: SecretionRecordView;
  servedSampleId: string | null;
  selectedGene: GeneFeature | null;
  onSelectGene: (gene: GeneFeature | null) => void;
}> = ({ bgc, subject = CLUSTER_GENES_SUBJECT, states, secretion, servedSampleId, selectedGene, onSelectGene }) => {
  const genes = bgc.genes || [];
  const columns = geneColumns(bgc, states);
  // a column no gene has a value for is not drawn: the table keeps the gene, role and level, whose cells always have a word
  const shownColumns = 3 + [columns.proteinClass, columns.integrity, columns.localization, columns.secretion, columns.flags].filter((c) => c.shown).length;
  const hiddenNotes = [
    columnNote('Protein class', columns.proteinClass, states, `${subject.noGene} has a protein class in the summary.`, subject),
    columnNote('Integrity', columns.integrity, states, `${subject.noGene} has a catalytic-integrity value: the annotator searched them and recorded none.`, subject),
    columnNote('Localization', columns.localization, states, `${subject.noGene} has a localization or a transmembrane count: the annotator searched them and recorded none.`, subject),
    columnNote('Secretion', columns.secretion, states, `${subject.noGene} has a secretion class.`, subject),
    columnNote('Flags', columns.flags, states, `Reconciliation set no flag and met no conflict for ${subject.anyGene}.`, subject),
  ].filter((note) => note !== null);
  const openTag = selectedGene && genes.some((g) => g.locus_tag === selectedGene.locus_tag) ? selectedGene.locus_tag : null;
  const openGene = openTag ? genes.find((g) => g.locus_tag === openTag) ?? null : null;
  const openView = openGene ? geneAnnotation(openGene, bgc) : null;
  const { rows: evidence, retry: retryEvidence } = useBgcGeneEvidenceRows(bgc, servedSampleId, openView?.state === 'annotated');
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

  return (
    <section
      aria-labelledby={`${subject.testId}-heading`}
      data-testid={subject.testId}
      className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white/95 dark:bg-dark-900/90 shadow-sm p-4 sm:p-6 space-y-4"
    >
      <div className="space-y-1">
        <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
          <ListTree className="w-4 h-4 shrink-0 text-cyan-700 dark:text-cyan-400" aria-hidden="true" />
          <h4 id={`${subject.testId}-heading`} className="text-sm font-bold text-slate-800 dark:text-slate-100">
            {subject.heading}
          </h4>
        </div>
        <p className="text-xs text-slate-600 dark:text-slate-400">
          Open a gene&apos;s evidence to see the summary reconciliation wrote, its flags and conflicts, and the annotators that searched it.
        </p>
      </div>

      {hiddenNotes.length > 0 && (
        <ul data-testid="gene-role-hidden-columns" className="space-y-0.5 list-disc pl-5 text-xs text-slate-700 dark:text-slate-300 [overflow-wrap:anywhere]">
          {hiddenNotes}
        </ul>
      )}

      <div
        role="region"
        aria-label={`${subject.genes} with their role, protein class, evidence level, integrity, localization, secretion and flags (scrolls on a narrow screen)`}
        tabIndex={0}
        className="overflow-auto max-h-[32rem] rounded-lg border border-slate-200 dark:border-slate-800 px-3 py-1 focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:outline-none"
      >
        <table className="w-full min-w-[54rem] text-left text-xs border-collapse">
          <caption className="sr-only">
            {subject.genes} with the role, protein class, evidence level, catalytic integrity, localization, transmembrane
            segments, classical-secretion class and flags BGC Annotate decided for each
          </caption>
          <thead>
            <tr className="border-b border-slate-200 dark:border-slate-800 text-slate-600 dark:text-slate-400 font-semibold uppercase tracking-wider text-caption">
              <th scope="col" className="py-2 pr-3">Gene</th>
              <th scope="col" className="py-2 pr-3">Role</th>
              {columns.proteinClass.shown && <th scope="col" className="py-2 pr-3">Protein class</th>}
              <th scope="col" className="py-2 pr-3">Level</th>
              {columns.integrity.shown && <th scope="col" className="py-2 pr-3">Integrity</th>}
              {columns.localization.shown && <th scope="col" className="py-2 pr-3">Localization</th>}
              {columns.secretion.shown && <th scope="col" className="py-2 pr-3">Secretion</th>}
              {columns.flags.shown && <th scope="col" className="py-2">Flags</th>}
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100 dark:divide-slate-800/60 align-top">
            {genes.map((gene) => {
              const view = geneAnnotation(gene, bgc);
              const isOpen = openTag === gene.locus_tag;
              return (
                <tr key={gene.locus_tag} data-testid="gene-role-row">
                  <th
                    scope="row"
                    className={`py-2.5 pr-3 pl-2 text-left font-normal min-w-[10rem] ${
                      isOpen ? 'shadow-[inset_4px_0_0_0_theme(colors.cyan.700)] dark:shadow-[inset_4px_0_0_0_theme(colors.cyan.500)]' : ''
                    }`}
                  >
                    <div className="font-mono font-bold text-cyan-800 dark:text-cyan-300 break-all">{gene.locus_tag}</div>
                    {gene.gene_name && <div className="text-caption text-slate-600 dark:text-slate-400 break-all">{gene.gene_name}</div>}
                    {subject.corefinderLabel && geneCorefinderLabel(gene) !== null && (
                      <div className="text-caption text-slate-600 dark:text-slate-400 [overflow-wrap:anywhere]">CoreFinder: {geneCorefinderLabel(gene)}</div>
                    )}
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
                  {view.state !== 'annotated' ? (
                    <td colSpan={shownColumns - 1} className="py-2.5 text-slate-700 dark:text-slate-300 [overflow-wrap:anywhere]" data-testid="gene-role-row-note">
                      {geneAbsenceNote(states, view)}
                    </td>
                  ) : (
                    <>
                      <td className="py-2.5 pr-3 min-w-[9rem]">
                        <AnnotationRoleChip role={view.gene.role} />
                      </td>
                      {columns.proteinClass.shown && (
                        <td className="py-2.5 pr-3 min-w-[11rem] text-slate-800 dark:text-slate-200 [overflow-wrap:anywhere]">
                          {view.gene.classWord ?? <span className="text-slate-700 dark:text-slate-300">No class recorded</span>}
                          {view.gene.subclass && <div className="font-mono text-caption text-slate-600 dark:text-slate-400 break-all">{view.gene.subclass}</div>}
                        </td>
                      )}
                      <td className="py-2.5 pr-3 min-w-[7rem]">
                        <EvidenceLevelBadge level={view.gene.level} />
                        {view.gene.levelName && <div className="mt-0.5 text-caption text-slate-600 dark:text-slate-400">{view.gene.levelName}</div>}
                        {view.gene.levelIndependent?.lowered && (
                          <div className="mt-0.5 text-caption text-slate-600 dark:text-slate-400">{view.gene.levelIndependent.words}</div>
                        )}
                      </td>
                      {columns.integrity.shown && (
                        <td className="py-2.5 pr-3 text-slate-800 dark:text-slate-200">
                          <OneValue view={view.gene.integrity} states={states}>
                            {view.gene.integrity.state === 'value' ? view.gene.integrity.value.word : null}
                          </OneValue>
                        </td>
                      )}
                      {columns.localization.shown && (
                        <td className="py-2.5 pr-3 min-w-[10rem] text-slate-800 dark:text-slate-200 [overflow-wrap:anywhere]">
                          <OneValue view={view.gene.localization} states={states}>
                            <LocalizationCell gene={view.gene} states={states} />
                          </OneValue>
                          {view.gene.tmCount.state === 'value' && (
                            <div className="text-caption text-slate-600 dark:text-slate-400">
                              {view.gene.tmCount.value} TM {view.gene.tmCount.value === 1 ? 'segment' : 'segments'}
                            </div>
                          )}
                          {view.gene.tmCount.state === 'not_assessed' && view.gene.tmCount.flagged && (
                            <div className="text-caption text-slate-600 dark:text-slate-400">{TM_NOT_ASSESSED_CAPTION}</div>
                          )}
                        </td>
                      )}
                      {columns.secretion.shown && (
                        <td className="py-2.5 pr-3 min-w-[11rem] text-slate-800 dark:text-slate-200 [overflow-wrap:anywhere]">
                          <SecretionCell gene={view.gene} states={states} record={secretion} />
                        </td>
                      )}
                      {columns.flags.shown && (
                        <td className="py-2.5 min-w-[13rem]">
                          {view.gene.flags.length === 0 && view.gene.conflicts.length === 0 ? (
                            <span className="text-slate-700 dark:text-slate-300">No flag</span>
                          ) : (
                            <ul className="space-y-0.5 list-none">
                              {view.gene.flags.map((flag) => (
                                <li key={flag.flag} className="font-mono text-caption text-amber-900 dark:text-amber-200 [overflow-wrap:anywhere]">
                                  {flag.flag}
                                </li>
                              ))}
                              {view.gene.conflicts.map((conflict, index) => (
                                <li key={`c${index}`} className="text-caption text-rose-800 dark:text-rose-300">
                                  {conflict.policy} conflict
                                </li>
                              ))}
                            </ul>
                          )}
                        </td>
                      )}
                    </>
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
          name={openGene.gene_name ?? null}
          productView={geneProduct(openGene)}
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
