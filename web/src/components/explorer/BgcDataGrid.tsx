import React from 'react';
import { ArrowUpRight, FileJson } from 'lucide-react';
import { ConsolidatedBGC } from '../../types/bgc';
import { ConsensusCell } from '../common/WholeSequenceNote';
import { AnchorOnlyNote } from '../common/AnchorOnlyNote';
import { SplitFromTag } from '../common/SplitFromNote';
import { splitLabel } from '../../utils/bgcSplit';
import { wholeSequenceLabel } from '../../utils/wholeSequence';
import { BgcAnnotateCell } from '../annotation/BgcAnnotateCell';
import { ExplorerStatesNote, NoGcfCell, NoQedCell, ReferenceFamilyCell, explorerColumns } from '../common/MiningToolStates';
import { annotateColumnShown } from '../../utils/annotationRecord';
import { KnownClusterCell } from '../common/KnownClusterCell';
import { topBioactivityScore } from '../../utils/bioactivityScores';
import { bioactivityToolState, toolRowId } from '../../utils/toolStates';
import { formatBp } from '../../utils/coordinateMath';
import { useBgcData } from '../../context/BgcDataContext';
import { WithheldValue } from '../common/PartialStructure';
import { withheldReason } from '../../utils/structureCompleteness';
import { bgcLinkProps, clickedControl } from '../../utils/openBgc';
import { pageShown } from '../../utils/explorerFilters';
import { useViewChoices } from '../../utils/useViewChoices';

interface BgcDataGridProps {
  bgcs?: ConsolidatedBGC[];
  onInspectBgc: (bgcId: string) => void;
}

const PAGER_CLASS =
  'inline-flex min-h-6 items-center px-2.5 py-1 rounded-lg border text-slate-700 dark:text-slate-200 no-underline focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:outline-none';

/** Previous or Next: a real link to the address of the other page, or, at the end of the list, the same word dashed and `aria-disabled` (no link to follow, no wrap-around). */
const PagerLink: React.FC<{ name: string; label: string; href: string | null }> = ({ name, label, href }) =>
  href !== null ? (
    <a href={href} aria-label={name} className={`${PAGER_CLASS} border-slate-300 dark:border-slate-700 bg-white dark:bg-dark-800 hover:bg-slate-100 dark:hover:bg-dark-750 cursor-pointer`}>
      {label}
    </a>
  ) : (
    <span role="link" aria-disabled="true" aria-label={name} className={`${PAGER_CLASS} border-dashed border-slate-500 dark:border-slate-400 text-slate-600 dark:text-slate-400 cursor-not-allowed`}>
      {label}
    </span>
  );

export const BgcDataGrid: React.FC<BgcDataGridProps> = ({ bgcs, onInspectBgc }) => {
  const { filteredBgcs, report } = useBgcData();
  const effectiveBgcs = bgcs || filteredBgcs || report.bgcs || [];
  // The page of the table is the address's `page` (T799): Back and Forward step through the pages, a reload keeps it, and a filter that shortens the list leaves no page past its end
  // (the page asked for is kept inside the pages there are, and a change of filter drops it).
  const { number, hrefWith } = useViewChoices();
  const pageSize = 15;
  const { page, totalPages } = pageShown(number('page'), effectiveBgcs.length, pageSize);
  const paginatedBgcs = effectiveBgcs.slice((page - 1) * pageSize, page * pageSize);

  const handleExportClusterJson = (bgc: ConsolidatedBGC, e: React.MouseEvent) => {
    e.stopPropagation();
    const dataStr = 'data:text/json;charset=utf-8,' + encodeURIComponent(JSON.stringify(bgc, null, 2));
    const downloadAnchor = document.createElement('a');
    downloadAnchor.setAttribute('href', dataStr);
    downloadAnchor.setAttribute('download', `${bgc.consolidated_id}.json`);
    document.body.appendChild(downloadAnchor);
    downloadAnchor.click();
    downloadAnchor.remove();
  };

  // The optional columns (T431, decision 52): a column whose tool gave no cluster a value is not drawn, and the note above the table says
  // which tool and why (the recorded reason); the other cells of a drawn column carry their tool's state word, never a bare dash.
  const columns = explorerColumns(report);
  // BGC Annotate's column is drawn only when some row has something to say (T755): the helper is the one decision of the four tables that list clusters
  const showAnnotate = annotateColumnShown(effectiveBgcs, report.metadata);
  // T772b (the user's request of 2026-11-08): four columns of this table are gone (the nearest candidate captain, the structure route, the structure and BGC-MAP's score); their values
  // are on the Starship Machinery tab, the Chemical Structure tab and the Chemical Structure step page
  const columnCount = 11 - (columns.gcf ? 0 : 1) - (columns.reference ? 0 : 1) - (columns.qed ? 0 : 1) - (columns.topBioactivity ? 0 : 1) - (showAnnotate ? 0 : 1);

  return (
    <div className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white/90 dark:bg-dark-900/80 shadow-sm dark:shadow-lg backdrop-blur-sm overflow-hidden flex flex-col">
      {/* T431: the columns this table does not draw, and why (nothing for a dataset whose every optional column is drawn) */}
      <ExplorerStatesNote report={report} />
      <div className="overflow-x-auto flex-1">
        <table className="w-full text-left text-xs sm:text-sm">
          <thead>
            <tr className="border-b border-slate-200 dark:border-slate-800 bg-slate-50 dark:bg-dark-950/60 text-slate-600 dark:text-slate-400 font-semibold uppercase tracking-wider text-xs">
              <th scope="col" className="py-3.5 pl-4">Cluster ID</th>
              <th scope="col" className="py-3.5">Biosynthetic Class</th>
              {columns.qed && <th scope="col" className="py-3.5">QED</th>}
              {columns.topBioactivity && <th scope="col" className="py-3.5">Top Bioactivity</th>}
              <th scope="col" className="py-3.5">Coordinates & Length</th>
              <th scope="col" className="py-3.5">Consensus Tier</th>
              {showAnnotate && <th scope="col" className="py-3.5 px-3">BGC Annotate</th>}
              <th scope="col" className="py-3.5">Curated reference match</th>
              {columns.gcf && <th scope="col" className="py-3.5">GCF ID</th>}
              {columns.reference && <th scope="col" className="py-3.5 pr-3">MIBiG reference family</th>}
              <th scope="col" className="py-3.5 text-right pr-4">Actions</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100 dark:divide-slate-800/60">
            {paginatedBgcs.length === 0 ? (
              <tr>
                <td colSpan={columnCount} className="py-12 text-center text-slate-500 dark:text-slate-400 italic">
                  No biosynthetic gene clusters match the active filters.
                </td>
              </tr>
            ) : (
              paginatedBgcs.map((bgc) => {
                const lengthBp = Math.abs(bgc.max_end - bgc.max_start + 1);
                const topBio = topBioactivityScore(bgc.bioactivity_properties);

                return (
                  <tr
                    key={bgc.consolidated_id}
                    onClick={(e) => {
                      // a click anywhere on the row opens the cluster; the keyboard and the middle button have the row's one link, the cluster id (T794)
                      if (!clickedControl(e)) onInspectBgc(bgc.consolidated_id);
                    }}
                    className="hover:bg-slate-50 dark:hover:bg-dark-800/60 transition-colors group cursor-pointer"
                  >
                    {/* Cluster ID: the row's link, named as the row was (the class and the split are part of the name) */}
                    <td className="py-3.5 pl-4 font-mono font-semibold text-cyan-700 dark:text-cyan-300 group-hover:underline whitespace-nowrap">
                      <a
                        {...bgcLinkProps(bgc.consolidated_id)}
                        aria-label={`Inspect BGC ${bgc.consolidated_id}, ${bgc.consensus_class}${wholeSequenceLabel(bgc)}${splitLabel(bgc)}`}
                        className="rounded-sm focus-visible:-outline-offset-2"
                      >
                        {bgc.consolidated_id}
                      </a>
                      <SplitFromTag bgc={bgc} />
                    </td>

                    {/* Class */}
                    <td className="py-3.5 whitespace-nowrap">
                      <span className="px-2.5 py-0.5 rounded-md bg-slate-100 dark:bg-dark-800 border border-slate-200 dark:border-slate-700 text-slate-800 dark:text-slate-200 font-medium text-xs">
                        {bgc.consensus_class}
                      </span>
                    </td>

                    {/* QED: ADMET-AI's value, the withheld reason, or the tool's state word (T431) */}
                    {columns.qed && (
                      <td className="py-3.5 whitespace-nowrap font-mono text-caption">
                        {bgc.bioactivity_properties?.qed !== null &&
                        bgc.bioactivity_properties?.qed !== undefined ? (
                          <span className="font-bold text-slate-700 dark:text-slate-300">
                            {bgc.bioactivity_properties.qed.toFixed(2)}
                          </span>
                        ) : withheldReason(bgc.bioactivity_properties, 'admet_ai') ? (
                          <WithheldValue reason={withheldReason(bgc.bioactivity_properties, 'admet_ai') ?? ''} />
                        ) : (
                          <NoQedCell bgc={bgc} />
                        )}
                      </td>
                    )}

                    {/* Top Bioactivity: a column only when some cluster has a score (T431) */}
                    {columns.topBioactivity && (
                      <td className="py-3.5 whitespace-nowrap text-caption">
                        {topBio ? (
                          <span className="px-2 py-0.5 rounded bg-emerald-50 dark:bg-emerald-950/50 border border-emerald-200 dark:border-emerald-800 text-emerald-700 dark:text-emerald-300 font-semibold">
                            {topBio.short} ({(topBio.val * 100).toFixed(0)}%)
                          </span>
                        ) : (
                          <span className="italic text-slate-700 dark:text-slate-300" aria-describedby={toolRowId('bioactivity_properties', 'bioactivity_scores')}>
                            {bioactivityToolState(bgc.bioactivity_properties, 'bioactivity_scores').word}
                          </span>
                        )}
                      </td>
                    )}

                    {/* Coordinates & Length */}
                    <td className="py-3.5 text-slate-700 dark:text-slate-300 font-mono text-xs whitespace-nowrap">
                      <div className="font-semibold text-slate-900 dark:text-slate-200 flex items-center gap-1.5">
                        <span>{bgc.scaffold}</span>
                        <span className="text-cyan-700 dark:text-cyan-400 font-bold">[{formatBp(lengthBp)}]</span>
                      </div>
                      <div className="text-slate-500 dark:text-slate-400">
                        {bgc.max_start.toLocaleString()} – {bgc.max_end.toLocaleString()} bp
                      </div>
                      <AnchorOnlyNote predictions={bgc.tool_predictions} />
                    </td>

                    {/* Consensus Tier */}
                    <td className="py-3.5 whitespace-nowrap">
                      <ConsensusCell bgc={bgc} />
                    </td>

                    {/* BGC Annotate (T368): the cluster's summary in a cell, from the same view as its tab */}
                    {showAnnotate && (
                      <td className="py-3.5 px-3 align-top">
                        <BgcAnnotateCell bgc={bgc} />
                      </td>
                    )}

                    {/* MIBiG reference match (T503): the status of the hit, and the hit as evidence beneath it */}
                    <td className="py-3.5 whitespace-nowrap text-xs">
                      <KnownClusterCell bgc={bgc} report={report} />
                    </td>

                    {/* GCF ID: a column only when BiG-SCAPE ran (T431); a singleton is "Unclustered" */}
                    {columns.gcf && (
                      <td className="py-3.5 font-mono whitespace-nowrap text-xs">
                        {bgc.gcf_id ? (
                          <span className="inline-flex items-center px-2 py-0.5 rounded-md text-xs font-mono font-semibold bg-purple-500/10 text-purple-700 dark:text-purple-300 border border-purple-500/30">
                            {bgc.gcf_id}
                          </span>
                        ) : (
                          <NoGcfCell report={report} />
                        )}
                      </td>
                    )}

                    {/* MIBiG reference family (T451): the entries in the BiG-SCAPE family of the BGC; the column of a run that compared with MIBiG */}
                    {columns.reference && (
                      <td className="py-3.5 pr-3 align-top">
                        <ReferenceFamilyCell report={report} bgc={bgc} />
                      </td>
                    )}

                    {/* Actions */}
                    <td className="py-3.5 text-right pr-4 whitespace-nowrap">
                      <div className="inline-flex items-center gap-1.5" onClick={(e) => e.stopPropagation()}>
                        <button
                          type="button"
                          onClick={(e) => handleExportClusterJson(bgc, e)}
                          className="p-1.5 rounded-lg bg-slate-100 dark:bg-dark-800 border border-slate-300 dark:border-slate-700 text-slate-700 dark:text-slate-300 hover:text-purple-600 dark:hover:text-purple-400 transition-colors cursor-pointer focus:outline-none focus-visible:ring-2 focus-visible:ring-purple-500 dark:focus-visible:ring-purple-400"
                          title={`Export ${bgc.consolidated_id} JSON`}
                          aria-label={`Export ${bgc.consolidated_id} JSON`}
                        >
                          <FileJson className="w-3.5 h-3.5" />
                        </button>

                        <a
                          {...bgcLinkProps(bgc.consolidated_id)}
                          className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg bg-cyan-500/10 hover:bg-cyan-500/20 text-cyan-800 dark:text-cyan-300 border border-cyan-500/30 font-medium transition-colors cursor-pointer text-xs focus:outline-none focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400"
                          aria-label={`Inspect ${bgc.consolidated_id}`}
                        >
                          <span>Inspect</span>
                          <ArrowUpRight className="w-3.5 h-3.5" />
                        </a>
                      </div>
                    </td>
                  </tr>
                );
              })
            )}
          </tbody>
        </table>
      </div>

      {/* Pagination Footer */}
      {totalPages > 1 && (
        <div className="flex items-center justify-between px-4 py-3 border-t border-slate-200 dark:border-slate-800/80 bg-slate-50 dark:bg-dark-950/40 text-xs text-slate-600 dark:text-slate-400">
          <div>
            Page <span className="text-slate-900 dark:text-slate-200 font-bold">{page}</span> of{' '}
            <span className="text-slate-900 dark:text-slate-200 font-bold">{totalPages}</span>
          </div>
          <div className="flex items-center gap-1">
            <PagerLink name="Previous page" label="Previous" href={page > 1 ? hrefWith({ page: page - 1 }) : null} />
            <PagerLink name="Next page" label="Next" href={page < totalPages ? hrefWith({ page: page + 1 }) : null} />
          </div>
        </div>
      )}
    </div>
  );
};
