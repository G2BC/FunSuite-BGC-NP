import React, { useMemo } from 'react';
import { useBgcData } from '../../context/BgcDataContext';
import { clickedControl } from '../../utils/openBgc';
import { RESISTANCE_CLARIFICATION, RESISTANCE_HEADING, SUMMARY_LISTS_NO_GENE_CELL, annotationAbsenceNote, bgcAnnotateStates, overviewRow, resistanceRun, type OverviewRow } from '../../utils/annotationRecord';
import { annotationColumns, failedAnnotatorsOf, resistanceCandidatesOf } from '../../utils/clusterTable';
import { AnnotationRoleSwatch, EvidenceLevelBadge } from '../annotation/AnnotationBadges';
import { FamilyList, IntegrityWords, unknownWords } from '../annotation/BgcAnnotationCard';
import { CELL, CELL_BASE, ClusterClassCell, ClusterIdCell, HEAD_CELL, type ColumnSetProps } from './ClusterTableParts';

/**
 * The Annotation set of the cluster table (T806, `docs/redesign/proposal.md` §6.5): what the BGC Annotate page's table said of each cluster, in the same table as the others. The cluster and its class
 * stay the first two columns; then its genes per role and per evidence level, the integrity-check and unknown-role shares, the transcription-factor and transporter families (each drawn only when some cluster has a value for it), the resistance
 * candidates while the release gate is open and some cluster has one, and the annotators that FAILED, drawn only when some cluster lists one (the ones that ran are a method list, not data: T630).
 * Every value is the summary's (`utils/annotationRecord.ts`). A cluster with no summary, or one from a run that ran no annotator, says so in one cell, in the words of its tab, and shows no role, level or count.
 * Where NO cluster has a summary the page draws that statement once instead of the table (`pages/ExplorerPage.tsx`).
 */

/** A cluster whose summary lists no gene has no role and no level to show: the cell says so in words, never a dash standing for nothing. */
const NO_GENE = <span className="text-slate-700 dark:text-slate-300">{SUMMARY_LISTS_NO_GENE_CELL}</span>;

const Count: React.FC<{ children: React.ReactNode }> = ({ children }) => <span className="font-mono text-caption font-semibold text-slate-900 dark:text-slate-100">{children}</span>;

export const ClusterAnnotationRows: React.FC<ColumnSetProps> = ({ page, all, onInspectBgc, headRef }) => {
  const { report, servedSampleId } = useBgcData();
  const states = useMemo(() => bgcAnnotateStates(report.metadata, servedSampleId !== null), [report.metadata, servedSampleId]);
  const resistanceRecord = useMemo(() => resistanceRun(report.metadata), [report.metadata]);
  const surfaced = resistanceRecord.state === 'recorded' && resistanceRecord.surfaced;
  // the optional columns are decided over every cluster the table lists, on every page: a column does not come and go with the page
  const columns = useMemo(() => annotationColumns(all.map(overviewRow), states, surfaced), [all, states, surfaced]);
  const rows = page.map((bgc) => ({ bgc, row: overviewRow(bgc) }));
  const columnCount = 4 + [columns.integrity, columns.unknown, columns.tfFamilies, columns.tcFamilies, columns.resistanceCandidates, columns.failedAnnotators].filter(Boolean).length;
  return (
    <>
      <thead ref={headRef}>
        <tr>
          <th scope="col" className={`${HEAD_CELL} pl-2`}>Cluster ID</th>
          <th scope="col" className={HEAD_CELL}>Biosynthetic class</th>
          <th scope="col" className={HEAD_CELL}>Genes per role</th>
          <th scope="col" className={HEAD_CELL}>Genes per evidence level</th>
          {columns.integrity && <th scope="col" className={HEAD_CELL}>Integrity check</th>}
          {columns.unknown && <th scope="col" className={HEAD_CELL}>Genes of unknown role</th>}
          {columns.tfFamilies && <th scope="col" className={HEAD_CELL}>Transcription-factor families</th>}
          {columns.tcFamilies && <th scope="col" className={HEAD_CELL}>Transporter families (TCDB)</th>}
          {columns.resistanceCandidates && (
            <th scope="col" className={HEAD_CELL} title={RESISTANCE_CLARIFICATION}>
              {RESISTANCE_HEADING}
            </th>
          )}
          {columns.failedAnnotators && <th scope="col" className={HEAD_CELL}>Failed annotators</th>}
        </tr>
      </thead>
      <tbody>
        {rows.length === 0 && (
          <tr>
            <td colSpan={columnCount} className={`${CELL} py-10 text-center text-slate-700 dark:text-slate-300`}>
              No biosynthetic gene clusters match the active filters.
            </td>
          </tr>
        )}
        {rows.map(({ bgc, row }) => (
          <tr
            key={bgc.consolidated_id}
            data-testid="cluster-row"
            onClick={(e) => {
              // a click anywhere on the row opens the cluster; the keyboard and the middle button have the row's one link, the cluster id (T794)
              if (!clickedControl(e)) onInspectBgc(bgc.consolidated_id);
            }}
            className="hover:bg-slate-50 dark:hover:bg-dark-800/60 transition-colors cursor-pointer"
          >
            <ClusterIdCell bgc={bgc} />
            <ClusterClassCell bgc={bgc} />
            {row.state !== 'annotated' ? (
              <td colSpan={columnCount - 2} className={CELL} data-testid="bgc-annotate-row-note">
                <span className="font-semibold text-slate-900 dark:text-slate-100">Not computed: </span>
                {annotationAbsenceNote(states, row.state, row.note)}
              </td>
            ) : (
              <AnnotatedCells row={row} states={states} columns={columns} metadata={report.metadata} />
            )}
          </tr>
        ))}
      </tbody>
    </>
  );
};

const AnnotatedCells: React.FC<{ row: Extract<OverviewRow, { state: 'annotated' }>; states: ReturnType<typeof bgcAnnotateStates>; columns: ReturnType<typeof annotationColumns>; metadata: unknown }> = ({ row, states, columns, metadata }) => {
  const { summary } = row;
  return (
    <>
      <td className={`${CELL_BASE} min-w-[14rem]`} data-testid="bgc-annotate-roles">
        {summary.roles.length === 0 ? (
          NO_GENE
        ) : (
          <>
            <p className="mb-1 text-caption font-semibold text-slate-900 dark:text-slate-100">
              {summary.genes} {summary.genes === 1 ? 'gene' : 'genes'}
            </p>
            <ul className="flex flex-wrap gap-x-3 gap-y-0.5 list-none text-caption text-slate-700 dark:text-slate-300">
              {summary.roles.map((role) => (
                <li key={role.key} className="inline-flex items-baseline gap-1 whitespace-nowrap">
                  <AnnotationRoleSwatch role={role.key} />
                  <Count>{role.count}</Count>
                </li>
              ))}
            </ul>
          </>
        )}
      </td>
      <td className={`${CELL_BASE} min-w-[7rem]`} data-testid="bgc-annotate-levels">
        {summary.levels.every((level) => level.count === 0) ? (
          NO_GENE
        ) : (
          <ul className="flex flex-wrap gap-x-3 gap-y-1.5 list-none">
            {summary.levels
              .filter((level) => level.count > 0)
              .map((level) => (
                <li key={level.key} className="inline-flex items-baseline gap-1.5">
                  <EvidenceLevelBadge level={level.key} />
                  <Count>{level.count}</Count>
                </li>
              ))}
          </ul>
        )}
      </td>
      {columns.integrity && (
        <td className={CELL}>
          <IntegrityWords integrity={summary.integrity} states={states} />
        </td>
      )}
      {columns.unknown && (
        <td className={CELL}>
          <span className="whitespace-nowrap">{unknownWords(summary.unknown)}</span>
        </td>
      )}
      {columns.tfFamilies && (
        <td className={CELL_BASE}>
          <FamilyList view={summary.tfFamilies} what="a transcription-factor family" states={states} metadata={metadata} kind="tf_family" />
        </td>
      )}
      {columns.tcFamilies && (
        <td className={CELL_BASE}>
          <FamilyList view={summary.tcFamilies} what="a TCDB transporter family" states={states} metadata={metadata} kind="tc_family" />
        </td>
      )}
      {columns.resistanceCandidates && (
        <td className={`${CELL} font-mono text-caption`} data-testid="bgc-annotate-resistance">
          {resistanceCandidatesOf(row).join(', ')}
        </td>
      )}
      {columns.failedAnnotators && (
        <td className={`${CELL} text-caption`} data-testid="bgc-annotate-annotators">
          {failedAnnotatorsOf(row, states).length > 0 && (
            <p className="font-semibold text-rose-800 dark:text-rose-300" data-testid="bgc-annotate-not-run" data-word="Failed">
              <span className="font-mono">{failedAnnotatorsOf(row, states).join(', ')}</span>
            </p>
          )}
        </td>
      )}
    </>
  );
};
