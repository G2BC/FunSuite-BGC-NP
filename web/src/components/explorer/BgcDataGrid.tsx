import React, { useRef } from 'react';
import { ConsolidatedBGC } from '../../types/bgc';
import { ClusterTierCell } from './ClusterTierCell';
import { AnchorOnlyNote } from '../common/AnchorOnlyNote';
import { ClusterAnnotateCell } from './ClusterAnnotateCell';
import { NoGcfCell, ReferenceFamilyCell, explorerColumns } from '../common/MiningToolStates';
import { annotateColumnShown } from '../../utils/annotationRecord';
import { KnownClusterCell } from '../common/KnownClusterCell';
import { formatBp } from '../../utils/coordinateMath';
import { useBgcData } from '../../context/BgcDataContext';
import { clickedControl } from '../../utils/openBgc';
import { CLUSTERS_TABLE_WIDE_QUERY, CLUSTER_PAGE_SIZE, COLUMN_SET_WORDS, clusterPage, columnSetOf } from '../../utils/clusterTable';
import { useHeightVariable } from '../../utils/useHeightVariable';
import { useMediaMatch } from '../../utils/useMediaMatch';
import { useViewChoices } from '../../utils/useViewChoices';
import { ClusterAnnotationRows } from './ClusterAnnotationTable';
import { ClusterChemistryRows } from './ClusterChemistryTable';
import { Breakable } from '../common/Breakable';
import { CELL, CELL_BASE, ClusterClassCell, ClusterIdCell, ClusterPager, ExportCluster, HEAD_CELL, NUMBER_CELL, type ColumnSetProps } from './ClusterTableParts';

interface BgcDataGridProps {
  bgcs?: ConsolidatedBGC[];
  onInspectBgc: (bgcId: string) => void;
}

/** The empty row's sentence: a filter that leaves no cluster (the table is never drawn for a dataset with no cluster at all). */
const NO_MATCH = 'No biosynthetic gene clusters match the active filters.';

/**
 * The Overview set of the cluster table (T806, mock-up `a3`): the fields of the BGC Explorer in a denser layout, so a genome's clusters fit the page at 1280 px with no sideways scroll. The
 * cluster, its class (a swatch and its word), where it lies and how long it is, the evidence tier as recorded and how it was counted, BGC Annotate's summary, the curated reference match, the
 * GCF id where BiG-SCAPE ran or the MIBiG reference family where it compared with MIBiG, and a button to export the cluster. A column no cluster has a value for is not drawn (T431,
 * `explorerColumns`, `annotateColumnShown`), and a cell with no value prints its tool's state word, never a bare dash. QED and the top bioactivity are the Chemistry set's.
 */
const OverviewRows: React.FC<ColumnSetProps> = ({ page, all, onInspectBgc, headRef }) => {
  const { report } = useBgcData();
  const columns = explorerColumns(report);
  // BGC Annotate's column is drawn only when some row has something to say (T755): the one decision of the tables that list clusters
  const showAnnotate = annotateColumnShown(all, report.metadata);
  const columnCount = 7 + (showAnnotate ? 1 : 0) + (columns.gcf ? 1 : 0) + (columns.reference ? 1 : 0);
  return (
    <>
      <thead ref={headRef}>
        <tr>
          <th scope="col" className={`${HEAD_CELL} pl-2`}>Cluster ID</th>
          <th scope="col" className={HEAD_CELL}>Biosynthetic class</th>
          <th scope="col" className={HEAD_CELL}>Coordinates (bp)</th>
          <th scope="col" className={`${HEAD_CELL} text-right`}>Length</th>
          <th scope="col" className={HEAD_CELL}>Consensus tier</th>
          {showAnnotate && <th scope="col" className={HEAD_CELL}>BGC Annotate</th>}
          <th scope="col" className={HEAD_CELL}>Curated reference match</th>
          {columns.gcf && <th scope="col" className={HEAD_CELL}>GCF ID</th>}
          {columns.reference && <th scope="col" className={HEAD_CELL}>MIBiG reference family</th>}
          <th scope="col" className={`${HEAD_CELL} text-right pr-2`}>
            <span className="sr-only">Export</span>
          </th>
        </tr>
      </thead>
      <tbody>
        {page.length === 0 && (
          <tr>
            <td colSpan={columnCount} className={`${CELL} py-10 text-center text-slate-700 dark:text-slate-300`}>
              {NO_MATCH}
            </td>
          </tr>
        )}
        {page.map((bgc) => {
          const lengthBp = Math.abs(bgc.max_end - bgc.max_start + 1);
          return (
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

              {/* Coordinates: the scaffold, then the span */}
              <td className={`${CELL_BASE} font-mono text-xs`}>
                <div className="text-slate-900 dark:text-slate-100 break-words">
                  <Breakable text={bgc.scaffold} />
                </div>
                <div className="text-caption text-slate-600 dark:text-slate-400 whitespace-nowrap">
                  {bgc.max_start.toLocaleString()} – {bgc.max_end.toLocaleString()}
                </div>
                <AnchorOnlyNote predictions={bgc.tool_predictions} />
              </td>

              <td className={`${NUMBER_CELL} text-xs text-slate-900 dark:text-slate-100`}>{formatBp(lengthBp)}</td>

              {/* Consensus tier: the recorded word and how it was counted */}
              <td className={`${CELL_BASE} whitespace-nowrap`}>
                <ClusterTierCell bgc={bgc} />
              </td>

              {/* BGC Annotate (T368): the cluster's summary in a cell, from the same view as its tab */}
              {showAnnotate && (
                <td className={`${CELL_BASE} min-w-[14rem]`}>
                  <ClusterAnnotateCell bgc={bgc} />
                </td>
              )}

              {/* The curated reference match (T503, T524): the status, the reference that names the BGC and the hit as evidence beneath it */}
              <td className={`${CELL_BASE} text-xs`}>
                <KnownClusterCell bgc={bgc} report={report} />
              </td>

              {/* GCF ID: a column only when BiG-SCAPE ran with more than one genome (T431); a singleton is "Unclustered" */}
              {columns.gcf && (
                <td className={`${CELL} font-mono text-xs`}>
                  {bgc.gcf_id ? (
                    <span className="inline-flex items-center px-2 py-0.5 rounded-md text-xs font-mono font-semibold bg-purple-500/10 text-purple-700 dark:text-purple-300 border border-purple-500/30">{bgc.gcf_id}</span>
                  ) : (
                    <NoGcfCell report={report} />
                  )}
                </td>
              )}

              {/* MIBiG reference family (T451): the entries in the BiG-SCAPE family of the BGC; the column of a run that compared with MIBiG */}
              {columns.reference && (
                <td className={CELL}>
                  <ReferenceFamilyCell report={report} bgc={bgc} />
                </td>
              )}

              <td className={`${CELL_BASE} text-right pr-2 whitespace-nowrap`}>
                <ExportCluster bgc={bgc} />
              </td>
            </tr>
          );
        })}
      </tbody>
    </>
  );
};

/**
 * The cluster table (T806): one table of the genome's clusters with three sets of columns, chosen by the address's `columns` (`utils/clusterTable.ts`, the filters' switch). The clusters are the
 * filters' (`filteredBgcs`), fifty a page with the page in the address (T799: a filter that shortens the list leaves no page past its end, and the pager follows the page SHOWN).
 *
 * THE HEADER STICKS where the page has room for it (a window 1280 px wide and 501 px high, `CLUSTERS_TABLE_WIDE_QUERY`, which is also `index.css`'s): the scroll region then has no sideways scroll
 * (the table fits) and is no tab stop, and `useHeightVariable` writes the header row's height for the page's scroll padding, so a link that takes the focus is not left under it. Below that
 * window the table scrolls sideways in a labelled, focusable region and its header scrolls with it.
 */
export const BgcDataGrid: React.FC<BgcDataGridProps> = ({ bgcs, onInspectBgc }) => {
  const { filteredBgcs, report } = useBgcData();
  const all = bgcs || filteredBgcs || report.bgcs || [];
  const { query, number, hrefWith } = useViewChoices();
  const set = columnSetOf(query);
  const page = clusterPage(number('page'), all.length);
  const shown = page.first === 0 ? [] : all.slice(page.first - 1, page.last);

  const head = useRef<HTMLTableSectionElement>(null);
  useHeightVariable(head, '--thead-height');
  const sideways = !useMediaMatch(CLUSTERS_TABLE_WIDE_QUERY);

  const props: ColumnSetProps = { page: shown, all, onInspectBgc, headRef: head };
  return (
    <section aria-label="Clusters" className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white/95 dark:bg-dark-900/90 shadow-sm">
      <div
        role="region"
        aria-label={`Cluster table, ${COLUMN_SET_WORDS[set]} columns (scrolls sideways on a narrow screen)`}
        tabIndex={sideways ? 0 : undefined}
        data-testid="cluster-table-region"
        className="clusters-region rounded-2xl px-3 focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:outline-none"
      >
        <table data-testid="cluster-table" data-columns={set} className="w-full border-separate border-spacing-0 text-left text-xs">
          <caption className="sr-only">The clusters of this genome with the {COLUMN_SET_WORDS[set]} columns; each cluster's id opens its page</caption>
          {set === 'annotation' ? <ClusterAnnotationRows {...props} /> : set === 'chemistry' ? <ClusterChemistryRows {...props} /> : <OverviewRows {...props} />}
        </table>
      </div>
      <ClusterPager page={page} count={all.length} pageSize={CLUSTER_PAGE_SIZE} hrefOfPage={(next) => hrefWith({ page: next })} />
    </section>
  );
};
