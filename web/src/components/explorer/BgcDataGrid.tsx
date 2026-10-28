import React, { useState } from 'react';
import {
  ArrowUpRight,
  FileJson,
  Atom,
  Target,
  CheckCircle2,
} from 'lucide-react';
import { ConsolidatedBGC } from '../../types/bgc';
import { BgcMapCaveat } from '../common/BgcMapCaveat';
import { ConsensusBadge } from '../common/ConsensusBadge';
import { AnchorOnlyNote } from '../common/AnchorOnlyNote';
import { NearestCaptainCell } from '../common/NearestCaptainCell';
import { SplitFromTag } from '../common/SplitFromNote';
import { splitLabel } from '../../utils/bgcSplit';
import { BgcAnnotateCell } from '../annotation/BgcAnnotateCell';
import { ExplorerStatesNote, NoGcfCell, NoMibigHitCell, NoQedCell, ReferenceFamilyCell, explorerColumns } from '../common/MiningToolStates';
import { topBioactivityScore } from '../../utils/bioactivityScores';
import { bioactivityToolState, toolRowId } from '../../utils/toolStates';
import { formatBp } from '../../utils/coordinateMath';
import { mibigHitScore, mibigHitScoreLabel } from '../../utils/mibigScore';
import { knownClusterHit } from '../../utils/novelty';
import { funbgcsEntryOf } from '../../utils/funbgcs';
import { FunbgcsEntryChip } from '../common/FunbgcsEntry';
import { useBgcData } from '../../context/BgcDataContext';
import { WithheldValue } from '../common/PartialStructure';
import { ToolStateInline } from '../common/ToolStateNote';
import { structureToolState } from '../../utils/toolStates';
import { RouteNotRecordedNote, StructureRouteBadge } from '../common/StructureRoute';
import { routeGroups } from '../../utils/structureRoute';
import { isPartialStructure, withheldReason } from '../../utils/structureCompleteness';

interface BgcDataGridProps {
  bgcs?: ConsolidatedBGC[];
  onInspectBgc: (bgcId: string) => void;
}

export const BgcDataGrid: React.FC<BgcDataGridProps> = ({ bgcs, onInspectBgc }) => {
  const { filteredBgcs, report } = useBgcData();
  const effectiveBgcs = bgcs || filteredBgcs || report.bgcs || [];
  const [page, setPage] = useState<number>(1);
  const pageSize = 15;

  const totalPages = Math.ceil(effectiveBgcs.length / pageSize);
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
  const columnCount = 15 - (columns.captain ? 0 : 1) - (columns.gcf ? 0 : 1) - (columns.reference ? 0 : 1) - (columns.qed ? 0 : 1) - (columns.topBioactivity ? 0 : 1);

  // T231: clusters of a report written before the routing carry only the old two-way word; say so once, above the table.
  const unrouted = routeGroups(effectiveBgcs).unrouted;

  return (
    <div className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white/90 dark:bg-dark-900/80 shadow-sm dark:shadow-lg backdrop-blur-sm overflow-hidden flex flex-col">
      {unrouted > 0 && (
        <div className="px-4 py-3 border-b border-slate-200 dark:border-slate-800">
          <RouteNotRecordedNote unrouted={unrouted} />
        </div>
      )}
      {/* T431: the columns this table does not draw, and why (nothing for a dataset whose every optional column is drawn) */}
      <ExplorerStatesNote report={report} />
      <div className="overflow-x-auto flex-1">
        <table className="w-full text-left text-xs sm:text-sm">
          <thead>
            <tr className="border-b border-slate-200 dark:border-slate-800 bg-slate-50 dark:bg-dark-950/60 text-slate-600 dark:text-slate-400 font-semibold uppercase tracking-wider text-xs">
              <th scope="col" className="py-3.5 pl-4">Cluster ID</th>
              <th scope="col" className="py-3.5">Biosynthetic Class</th>
              {columns.captain && <th scope="col" className="py-3.5 px-3">Nearest candidate captain</th>}
              <th scope="col" className="py-3.5">Structure route</th>
              <th scope="col" className="py-3.5">Structure</th>
              <th scope="col" className="py-3.5">BGC-MAP</th>
              {columns.qed && <th scope="col" className="py-3.5">QED</th>}
              {columns.topBioactivity && <th scope="col" className="py-3.5">Top Bioactivity</th>}
              <th scope="col" className="py-3.5">Coordinates & Length</th>
              <th scope="col" className="py-3.5">Consensus Tier</th>
              <th scope="col" className="py-3.5 px-3">BGC Annotate</th>
              <th scope="col" className="py-3.5">Top MIBiG Hit</th>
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
                const hit = knownClusterHit(bgc);
                const funbgcs = funbgcsEntryOf(bgc);
                const sim = mibigHitScore(hit);
                const lengthBp = Math.abs(bgc.max_end - bgc.max_start + 1);
                const compoundName = hit?.compound || hit?.description || hit?.accession || 'Reference cluster';
                const topBio = topBioactivityScore(bgc.bioactivity_properties);

                return (
                  <tr
                    key={bgc.consolidated_id}
                    role="row"
                    tabIndex={0}
                    aria-label={`Inspect BGC ${bgc.consolidated_id}, ${bgc.consensus_class}${splitLabel(bgc)}`}
                    onClick={() => onInspectBgc(bgc.consolidated_id)}
                    onKeyDown={(e) => {
                      if (e.key === 'Enter' || e.key === ' ') {
                        e.preventDefault();
                        onInspectBgc(bgc.consolidated_id);
                      }
                    }}
                    className="hover:bg-slate-50 dark:hover:bg-dark-800/60 transition-colors group cursor-pointer focus-visible:-outline-offset-2"
                  >
                    {/* Cluster ID */}
                    <td className="py-3.5 pl-4 font-mono font-semibold text-cyan-700 dark:text-cyan-300 group-hover:underline whitespace-nowrap">
                      {bgc.consolidated_id}
                      <SplitFromTag bgc={bgc} />
                    </td>

                    {/* Class */}
                    <td className="py-3.5 whitespace-nowrap">
                      <span className="px-2.5 py-0.5 rounded-md bg-slate-100 dark:bg-dark-800 border border-slate-200 dark:border-slate-700 text-slate-800 dark:text-slate-200 font-medium text-xs">
                        {bgc.consensus_class}
                      </span>
                    </td>

                    {/* Nearest candidate captain: third column since T193, so the orientation chip is in the first screen of this
                        wide table (it was the tenth, 196 px of it inside the 1208 px viewport of the scroller at 1280 px) */}
                    {columns.captain && (
                      <td className="py-3.5 px-3 whitespace-nowrap">
                        <NearestCaptainCell bgc={bgc} />
                      </td>
                    )}

                    {/* Structure route (T231): the six words, or the old word of a report written before the routing */}
                    <td className="py-3.5 whitespace-nowrap">
                      {bgc.structure_prediction ? (
                        <StructureRouteBadge prediction={bgc.structure_prediction} variant="chip" />
                      ) : (
                        <span className="text-slate-600 dark:text-slate-400 italic text-caption">No Chemical Structure record</span>
                      )}
                    </td>

                    {/* Structure */}
                    <td className="py-3.5 whitespace-nowrap">
                      {bgc.structure_prediction?.predicted_structure_smiles ? (
                        isPartialStructure(bgc.structure_prediction) ? (
                          <span
                            className="inline-flex items-center gap-1 px-2 py-0.5 rounded bg-amber-50 dark:bg-amber-950/60 border border-amber-300 dark:border-amber-800 text-amber-800 dark:text-amber-300 font-mono text-caption font-semibold"
                            title={`Partial structure (a wildcard atom for an unassigned module). SMILES: ${bgc.structure_prediction.predicted_structure_smiles}`}
                          >
                            <Atom className="w-3 h-3 shrink-0" aria-hidden="true" />
                            <span>Partial model</span>
                          </span>
                        ) : (
                          <span
                            className="inline-flex items-center gap-1 px-2 py-0.5 rounded bg-cyan-50 dark:bg-cyan-950/60 border border-cyan-200 dark:border-cyan-800 text-cyan-700 dark:text-cyan-300 font-mono text-caption font-semibold"
                            title={`SMILES: ${bgc.structure_prediction.predicted_structure_smiles}`}
                          >
                            <Atom className="w-3 h-3 text-cyan-600 dark:text-cyan-500 shrink-0" />
                            <span>2D Model</span>
                          </span>
                        )
                      ) : (
                        // T430 (decision 52): the state of RAIChU for this cluster, in a word, with the recorded reason as the tooltip; never a dash
                        <ToolStateInline state={structureToolState(bgc.structure_prediction, 'raichu')!} />
                      )}
                    </td>

                    {/* BGC-MAP */}
                    <td className="py-3.5 whitespace-nowrap font-mono text-caption">
                      {bgc.structure_prediction?.bgc_map_match_score !== null &&
                      bgc.structure_prediction?.bgc_map_match_score !== undefined ? (
                        <span className="font-bold text-cyan-700 dark:text-cyan-400">
                          {(bgc.structure_prediction.bgc_map_match_score * 100).toFixed(0)}%
                        </span>
                      ) : (
                        // T430: BGC-MAP's state for this cluster (Skipped, Failed, Not asked, No input, Not run ...), its recorded reason as the tooltip
                        <ToolStateInline state={structureToolState(bgc.structure_prediction, 'bgc_map')!} />
                      )}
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
                      <ConsensusBadge tier={bgc.consensus_tier} toolPredictions={bgc.tool_predictions} />
                    </td>

                    {/* BGC Annotate (T368): the cluster's summary in a cell, from the same view as its tab */}
                    <td className="py-3.5 px-3 align-top">
                      <BgcAnnotateCell bgc={bgc} />
                    </td>

                    {/* MIBiG Hit */}
                    <td className="py-3.5 whitespace-nowrap text-xs">
                      {hit ? (
                        <div
                          className="inline-flex items-center gap-2 cursor-help"
                          title={`${compoundName}${hit.accession ? ` (${hit.accession})` : ''} • ${sim !== null ? `${sim}% ` : ''}${mibigHitScoreLabel(hit)}`}
                        >
                          {sim !== null ? (
                            <>
                              <div className="w-20 bg-slate-200 dark:bg-dark-950 h-2 rounded-full overflow-hidden border border-slate-300 dark:border-slate-800">
                                <div
                                  className="h-full bg-gradient-to-r from-cyan-500 to-indigo-500 rounded-full"
                                  style={{ width: `${Math.min(100, Math.max(0, sim))}%` }}
                                />
                              </div>
                              <span className="font-mono text-xs text-slate-600 dark:text-slate-300 font-semibold">
                                {sim}%
                              </span>
                            </>
                          ) : (
                            <span className="font-mono text-xs text-slate-600 dark:text-slate-300">{hit.accession} · score not reported</span>
                          )}
                        </div>
                      ) : (
                        <div className="flex flex-col items-start gap-1">
                          <NoMibigHitCell report={report} />
                          {funbgcs && <FunbgcsEntryChip view={funbgcs} />}
                        </div>
                      )}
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

                        <button
                          type="button"
                          onClick={() => onInspectBgc(bgc.consolidated_id)}
                          className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg bg-cyan-500/10 hover:bg-cyan-500/20 text-cyan-800 dark:text-cyan-300 border border-cyan-500/30 font-medium transition-colors cursor-pointer text-xs focus:outline-none focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400"
                          aria-label={`Inspect ${bgc.consolidated_id}`}
                        >
                          <span>Inspect</span>
                          <ArrowUpRight className="w-3.5 h-3.5" />
                        </button>
                      </div>
                    </td>
                  </tr>
                );
              })
            )}
          </tbody>
        </table>
      </div>

      {/* the user's decision of 2026-10-28 (T455): a BGC-MAP value is never shown without what is known of its correctness */}
      {effectiveBgcs.some((b) => b.structure_prediction?.bgc_map_match_score != null) && (
        <div className="px-4 py-3 border-t border-slate-200 dark:border-slate-800">
          <BgcMapCaveat />
        </div>
      )}

      {/* Pagination Footer */}
      {totalPages > 1 && (
        <div className="flex items-center justify-between px-4 py-3 border-t border-slate-200 dark:border-slate-800/80 bg-slate-50 dark:bg-dark-950/40 text-xs text-slate-600 dark:text-slate-400">
          <div>
            Page <span className="text-slate-900 dark:text-slate-200 font-bold">{page}</span> of{' '}
            <span className="text-slate-900 dark:text-slate-200 font-bold">{totalPages}</span>
          </div>
          <div className="flex items-center gap-1">
            <button
              type="button"
              disabled={page <= 1}
              onClick={() => setPage((p) => Math.max(1, p - 1))}
              className="px-2.5 py-1 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-dark-800 text-slate-700 dark:text-slate-200 disabled:opacity-40 disabled:cursor-not-allowed hover:bg-slate-100 dark:hover:bg-dark-750 cursor-pointer focus:outline-none focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400"
              aria-label="Previous page"
            >
              Previous
            </button>
            <button
              type="button"
              disabled={page >= totalPages}
              onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
              className="px-2.5 py-1 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-dark-800 text-slate-700 dark:text-slate-200 disabled:opacity-40 disabled:cursor-not-allowed hover:bg-slate-100 dark:hover:bg-dark-750 cursor-pointer focus:outline-none focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400"
              aria-label="Next page"
            >
              Next
            </button>
          </div>
        </div>
      )}
    </div>
  );
};
