import React from 'react';
import { ArrowUpRight } from 'lucide-react';
import { RESISTANCE_CLARIFICATION, RESISTANCE_HEADING, SUMMARY_LISTS_NO_GENE_CELL, annotationAbsenceNote, splitNotRun, type AnnotateStatesView, type OverviewRow } from '../../utils/annotationRecord';
import { BGC_ANNOTATE, stepTitle } from '../../utils/steps';
import { AnnotationRoleChip, EvidenceLevelBadge } from './AnnotationBadges';
import { FamilyList, IntegrityWords, unknownWords } from './BgcAnnotationCard';
import { LevelsWithoutDonors } from './DonorIndependence';

/**
 * One row per BGC of the dataset with BGC Annotate's summary of it (T351, spec §2.2, data dictionary §8.E): its genes per role
 * and per evidence level, the catalytic-integrity and unknown-role shares, the transcription-factor and transporter families and
 * the annotators that ran. Every value is the summary's (`utils/annotationRecord.ts` makes the rows; the cells are the BGC page's
 * tab, `BgcAnnotationCard`, in a row). A cluster with no summary, or the summary of a run that ran no annotator, says so in one
 * cell, in the words of that tab, and shows no role, level or count. The cluster's id is a button that opens the BGC page on its
 * BGC Annotate tab, where the genes and the evidence behind each role are.
 */

/** A cluster whose summary lists no gene has no role and no level to show: the cell says so in words, never a dash standing for nothing. */
const NO_GENE = <span className="text-slate-700 dark:text-slate-300">{SUMMARY_LISTS_NO_GENE_CELL}</span>;

const Count: React.FC<{ children: React.ReactNode }> = ({ children }) => (
  <span className="font-mono text-xs font-semibold text-slate-900 dark:text-slate-100">{children}</span>
);

export const BgcAnnotateTable: React.FC<{ rows: OverviewRow[]; states: AnnotateStatesView; onOpen: (bgcId: string) => void; resistanceSurfaced: boolean }> = ({ rows, states, onOpen, resistanceSurfaced }) => {
  // A cluster with no summary says so in a note under its id, as wide as the scroller shows (never wider than the page): the scroller is a
  // size container ONLY while such a note exists, as in the assembly table's note (T239), so a table of annotated clusters is as it was.
  const hasNote = rows.some((row) => row.state !== 'annotated');
  // T630 (board decision 73): the annotators that ran are a method list, not data; the column is drawn only when some cluster has an annotator that FAILED
  const failedOf = (row: OverviewRow): string[] => (row.state === 'annotated' ? splitNotRun(states, row.summary.annotatorsNotRun).failed : []);
  const showAnnotators = rows.some((row) => failedOf(row).length > 0);
  // T695: the resistance candidates of each cluster (the genes that pass the two-allele test); the column is drawn only when some cluster has one
  const candidatesOf = (row: OverviewRow) => (row.state === 'annotated' && row.summary.resistanceBlock.state === 'assessed' ? row.summary.resistanceBlock.candidates : []);
  // T696: and only while the release gate is open (the column is the cross-cluster comparison the gate is about)
  const showResistance = resistanceSurfaced && rows.some((row) => candidatesOf(row).length > 0);
  const columnCount = 7 + (showResistance ? 1 : 0) + (showAnnotators ? 1 : 0);
  return (
    <div
      role="region"
      aria-label="Every cluster with its genes per role and per evidence level, catalytic integrity, unknown-role share and transcription-factor and transporter families (scrolls on a narrow screen)"
      tabIndex={0}
      className={`overflow-x-auto rounded-lg border border-slate-200 dark:border-slate-800 px-3 py-1 focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:outline-none${hasNote ? ' [container-type:inline-size]' : ''}`}
    >
      {showResistance && (
        <span id="bgc-annotate-resistance-description" className="sr-only">
          {RESISTANCE_CLARIFICATION}
        </span>
      )}
      <table className="w-full min-w-[64rem] text-left text-xs border-collapse">
        <caption className="sr-only">
          The clusters of this sample with the role and evidence level BGC Annotate decided for their genes, their catalytic integrity,
          unknown-role share and transcription-factor and transporter families; each cluster opens on its BGC Annotate tab
        </caption>
        <thead>
          <tr className="border-b border-slate-200 dark:border-slate-800 text-slate-600 dark:text-slate-400 font-semibold uppercase tracking-wider text-caption">
            <th scope="col" className="py-2 pr-3">Cluster</th>
            <th scope="col" className="py-2 pr-3">Genes per role</th>
            <th scope="col" className="py-2 pr-3">Genes per evidence level</th>
            <th scope="col" className="py-2 pr-3">Catalytic integrity</th>
            <th scope="col" className="py-2 pr-3">Genes of unknown role</th>
            <th scope="col" className="py-2 pr-3">Transcription-factor families</th>
            <th scope="col" className="py-2 pr-3">Transporter families (TCDB)</th>
            {showResistance && (
              <th scope="col" className="py-2 pr-3" title={RESISTANCE_CLARIFICATION} aria-describedby="bgc-annotate-resistance-description">
                {RESISTANCE_HEADING}
              </th>
            )}
            {showAnnotators && <th scope="col" className="py-2">Failed annotators</th>}
          </tr>
        </thead>
        <tbody className="divide-y divide-slate-100 dark:divide-slate-800/60 align-top">
          {rows.map((row) => (
            <tr key={row.bgcId} data-testid="bgc-annotate-row">
              <th scope="row" colSpan={row.state === 'annotated' ? 1 : columnCount} className="py-2.5 pr-3 pl-2 text-left font-normal min-w-[12rem]">
                <button
                  type="button"
                  onClick={() => onOpen(row.bgcId)}
                  aria-label={`Open ${row.bgcId} on its ${stepTitle(BGC_ANNOTATE)} tab`}
                  className="inline-flex min-h-[24px] items-center gap-1 rounded text-left font-mono font-bold text-cyan-800 dark:text-cyan-300 hover:underline cursor-pointer focus:outline-none focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400"
                >
                  <span className="min-w-0 [overflow-wrap:anywhere]">{row.bgcId}</span>
                  <ArrowUpRight className="w-3.5 h-3.5 shrink-0" aria-hidden="true" />
                </button>
                <div className="mt-0.5 text-caption text-slate-600 dark:text-slate-400 [overflow-wrap:anywhere]">
                  {row.consensusClass || <span className="italic">Class not recorded</span>}
                  {row.state === 'annotated' && (
                    <>
                      {' · '}
                      {row.summary.genes} {row.summary.genes === 1 ? 'gene' : 'genes'}
                    </>
                  )}
                </div>
                {row.state !== 'annotated' && (
                  <p
                    className="mt-1.5 w-[min(44rem,calc(100cqw_-_1rem))] text-slate-700 dark:text-slate-300 [overflow-wrap:anywhere]"
                    data-testid="bgc-annotate-row-note"
                  >
                    <span className="font-semibold text-slate-900 dark:text-slate-100">Not computed: </span>
                    {annotationAbsenceNote(states, row.state, row.note)}
                  </p>
                )}
              </th>
              {row.state === 'annotated' && (
                <>
                  <td className="py-2.5 pr-3 min-w-[13rem]" data-testid="bgc-annotate-roles">
                    {row.summary.roles.length === 0 ? (
                      NO_GENE
                    ) : (
                      <ul className="flex flex-wrap gap-x-3 gap-y-1.5 list-none">
                        {row.summary.roles.map((role) => (
                          <li key={role.key} className="inline-flex items-baseline gap-1.5">
                            <AnnotationRoleChip role={role.key} />
                            <Count>{role.count}</Count>
                          </li>
                        ))}
                      </ul>
                    )}
                  </td>
                  <td className="py-2.5 pr-3 min-w-[11rem]" data-testid="bgc-annotate-levels">
                    {row.summary.levels.every((level) => level.count === 0) ? (
                      NO_GENE
                    ) : (
                      <ul className="flex flex-wrap gap-x-3 gap-y-1.5 list-none">
                        {row.summary.levels
                          .filter((level) => level.count > 0)
                          .map((level) => (
                            <li key={level.key} className="inline-flex items-baseline gap-1.5">
                              <EvidenceLevelBadge level={level.key} />
                              <Count>{level.count}</Count>
                            </li>
                          ))}
                      </ul>
                    )}
                    {/* T535: the same levels without the hits to references of the same strain or species (T437); nothing where the cluster records none */}
                    <LevelsWithoutDonors summary={row.summary} />
                  </td>
                  <td className="py-2.5 pr-3 min-w-[11rem] text-slate-800 dark:text-slate-200 [overflow-wrap:anywhere]">
                    <IntegrityWords integrity={row.summary.integrity} states={states} />
                  </td>
                  <td className="py-2.5 pr-3 min-w-[10rem] text-slate-800 dark:text-slate-200 [overflow-wrap:anywhere]">{unknownWords(row.summary.unknown)}</td>
                  <td className="py-2.5 pr-3 min-w-[12rem]">
                    <FamilyList view={row.summary.tfFamilies} what="a transcription-factor family" states={states} />
                  </td>
                  <td className="py-2.5 pr-3 min-w-[12rem]">
                    <FamilyList view={row.summary.tcFamilies} what="a TCDB transporter family" states={states} />
                  </td>
                  {showResistance && (
                    <td className="py-2.5 pr-3 min-w-[10rem] font-mono text-caption text-slate-800 dark:text-slate-200 [overflow-wrap:anywhere]" data-testid="bgc-annotate-resistance">
                      {candidatesOf(row)
                        .map((candidate) => candidate.locusTag)
                        .join(', ')}
                    </td>
                  )}
                  {showAnnotators && (
                    <td className="py-2.5 min-w-[12rem] space-y-1 text-caption" data-testid="bgc-annotate-annotators">
                      <p className="font-semibold text-rose-800 dark:text-rose-300 [overflow-wrap:anywhere]" data-testid="bgc-annotate-not-run" data-word="Failed">
                        <span className="font-mono">{failedOf(row).join(', ')}</span>
                      </p>
                    </td>
                  )}
                </>
              )}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
};
