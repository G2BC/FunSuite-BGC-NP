import React, { useEffect, useRef } from 'react';
import { ChevronDown, ChevronRight, ListTree } from 'lucide-react';
import type { ConsolidatedBGC, GeneFeature } from '../../types/bgc';
import { geneAnnotation, type GeneSummaryView } from '../../utils/annotationRecord';
import { useBgcGeneEvidenceRows } from '../../utils/useBgcGeneEvidenceRows';
import { AnnotationRoleChip, EvidenceLevelBadge } from './AnnotationBadges';
import { AnnotationEvidenceDrawer } from './AnnotationEvidenceDrawer';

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

const NONE = (
  <>
    <span aria-hidden="true">—</span>
    <span className="sr-only">none</span>
  </>
);

const OneValue: React.FC<{ view: GeneSummaryView['integrity'] | GeneSummaryView['localization']; children?: React.ReactNode }> = ({ view, children }) =>
  view.state === 'not_run' ? <span className="text-slate-600 dark:text-slate-400">Not run</span> : view.state === 'none' ? NONE : <>{children}</>;

export const GeneRoleTable: React.FC<{
  bgc: ConsolidatedBGC;
  servedSampleId: string | null;
  selectedGene: GeneFeature | null;
  onSelectGene: (gene: GeneFeature | null) => void;
}> = ({ bgc, servedSampleId, selectedGene, onSelectGene }) => {
  const genes = bgc.genes || [];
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
      aria-labelledby="gene-role-table-heading"
      data-testid="gene-role-table"
      className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white/95 dark:bg-dark-900/90 shadow-sm p-4 sm:p-6 space-y-4"
    >
      <div className="space-y-1">
        <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
          <ListTree className="w-4 h-4 shrink-0 text-cyan-700 dark:text-cyan-400" aria-hidden="true" />
          <h4 id="gene-role-table-heading" className="text-sm font-bold text-slate-800 dark:text-slate-100">
            Each gene: role, class, level and integrity
          </h4>
        </div>
        <p className="text-xs text-slate-600 dark:text-slate-400">
          Open a gene&apos;s evidence to see the summary reconciliation wrote, its flags and conflicts, and the annotators that searched it.
        </p>
      </div>

      <div
        role="region"
        aria-label="Genes of this cluster with their role, protein class, evidence level, integrity, localization and flags (scrolls on a narrow screen)"
        tabIndex={0}
        className="overflow-auto max-h-[32rem] rounded-lg border border-slate-200 dark:border-slate-800 px-3 py-1 focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:outline-none"
      >
        <table className="w-full min-w-[54rem] text-left text-xs border-collapse">
          <caption className="sr-only">
            The genes of this cluster with the role, protein class, evidence level, catalytic integrity, localization, transmembrane
            segments and flags BGC Annotate decided for each
          </caption>
          <thead>
            <tr className="border-b border-slate-200 dark:border-slate-800 text-slate-600 dark:text-slate-400 font-semibold uppercase tracking-wider text-caption">
              <th scope="col" className="py-2 pr-3">Gene</th>
              <th scope="col" className="py-2 pr-3">Role</th>
              <th scope="col" className="py-2 pr-3">Protein class</th>
              <th scope="col" className="py-2 pr-3">Level</th>
              <th scope="col" className="py-2 pr-3">Integrity</th>
              <th scope="col" className="py-2 pr-3">Localization</th>
              <th scope="col" className="py-2">Flags</th>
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
                    <td colSpan={6} className="py-2.5 text-slate-700 dark:text-slate-300 [overflow-wrap:anywhere]" data-testid="gene-role-row-note">
                      {view.note}
                    </td>
                  ) : (
                    <>
                      <td className="py-2.5 pr-3 min-w-[9rem]">
                        <AnnotationRoleChip role={view.gene.role} />
                      </td>
                      <td className="py-2.5 pr-3 min-w-[11rem] text-slate-800 dark:text-slate-200 [overflow-wrap:anywhere]">
                        {view.gene.classWord ?? NONE}
                        {view.gene.subclass && <div className="font-mono text-caption text-slate-600 dark:text-slate-400 break-all">{view.gene.subclass}</div>}
                      </td>
                      <td className="py-2.5 pr-3 min-w-[7rem]">
                        <EvidenceLevelBadge level={view.gene.level} />
                        {view.gene.levelName && <div className="mt-0.5 text-caption text-slate-600 dark:text-slate-400">{view.gene.levelName}</div>}
                      </td>
                      <td className="py-2.5 pr-3 text-slate-800 dark:text-slate-200">
                        <OneValue view={view.gene.integrity}>{view.gene.integrity.state === 'value' ? view.gene.integrity.value.word : null}</OneValue>
                      </td>
                      <td className="py-2.5 pr-3 min-w-[8rem] text-slate-800 dark:text-slate-200 [overflow-wrap:anywhere]">
                        <OneValue view={view.gene.localization}>{view.gene.localization.state === 'value' ? view.gene.localization.value : null}</OneValue>
                        {view.gene.tmCount.state === 'value' && (
                          <div className="text-caption text-slate-600 dark:text-slate-400">
                            {view.gene.tmCount.value} TM {view.gene.tmCount.value === 1 ? 'segment' : 'segments'}
                          </div>
                        )}
                      </td>
                      <td className="py-2.5 min-w-[13rem]">
                        {view.gene.flags.length === 0 && view.gene.conflicts.length === 0 ? (
                          NONE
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
          evidence={evidence}
          onRetryEvidence={askAgain}
          onClose={close}
        />
      )}
    </section>
  );
};
