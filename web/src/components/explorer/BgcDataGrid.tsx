import React, { useState } from 'react';
import { ArrowUpRight, Copy, Check, Download, FileJson } from 'lucide-react';
import { ConsensusBadge } from '../common/ConsensusBadge';
import { StarshipBadge } from '../common/StarshipBadge';
import { formatCoords, formatBp } from '../../utils/coordinateMath';
import { ConsolidatedBGC } from '../../types/bgc';
import { useBgcData } from '../../context/BgcDataContext';

export const BgcDataGrid: React.FC<{ onInspectBgc: (id: string) => void }> = ({ onInspectBgc }) => {
  const { filteredBgcs } = useBgcData();
  const [copiedId, setCopiedId] = useState<string | null>(null);
  const [page, setPage] = useState(1);
  const pageSize = 15;

  const totalPages = Math.ceil(filteredBgcs.length / pageSize) || 1;
  const paginatedBgcs = filteredBgcs.slice((page - 1) * pageSize, page * pageSize);

  const handleCopyCoords = (bgc: ConsolidatedBGC, e: React.MouseEvent) => {
    e.stopPropagation();
    const str = `${bgc.scaffold}:${bgc.max_start}-${bgc.max_end}`;
    navigator.clipboard.writeText(str);
    setCopiedId(bgc.consolidated_id);
    setTimeout(() => setCopiedId(null), 1500);
  };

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

  return (
    <div className="rounded-2xl border border-slate-800 bg-dark-900/80 shadow-lg backdrop-blur-sm overflow-hidden flex flex-col">
      <div className="overflow-x-auto flex-1">
        <table className="w-full text-left text-xs">
          <thead>
            <tr className="border-b border-slate-800 bg-dark-950/60 text-slate-400 font-semibold uppercase tracking-wider text-[10px]">
              <th className="py-3 pl-4">Cluster ID</th>
              <th className="py-3">Biosynthetic Class</th>
              <th className="py-3">Coordinates & Length</th>
              <th className="py-3">Consensus Tier</th>
              <th className="py-3">Starship Mobilome</th>
              <th className="py-3">CASSIS Refinement</th>
              <th className="py-3">Top MIBiG Hit</th>
              <th className="py-3">GCF ID</th>
              <th className="py-3 text-right pr-4">Actions</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-800/60">
            {paginatedBgcs.length === 0 ? (
              <tr>
                <td colSpan={9} className="py-12 text-center text-slate-400 italic">
                  No biosynthetic gene clusters match the active filters.
                </td>
              </tr>
            ) : (
              paginatedBgcs.map((bgc) => {
                const isCopied = copiedId === bgc.consolidated_id;
                const sim = bgc.mibig_top_hit?.similarity || 0;
                const lengthBp = Math.abs(bgc.max_end - bgc.max_start + 1);

                return (
                  <tr
                    key={bgc.consolidated_id}
                    onClick={() => onInspectBgc(bgc.consolidated_id)}
                    className="hover:bg-dark-800/60 transition-colors group cursor-pointer"
                  >
                    {/* Cluster ID */}
                    <td className="py-3.5 pl-4 font-mono font-medium text-cyan-300 group-hover:underline whitespace-nowrap">
                      {bgc.consolidated_id}
                    </td>

                    {/* Class */}
                    <td className="py-3.5 whitespace-nowrap">
                      <span className="px-2.5 py-0.5 rounded-md bg-dark-800 border border-slate-700 text-slate-200 font-medium">
                        {bgc.consensus_class}
                      </span>
                    </td>

                    {/* Coordinates */}
                    <td className="py-3.5 text-slate-300 font-mono text-[11px] whitespace-nowrap">
                      <div className="font-semibold text-slate-200">{bgc.scaffold}</div>
                      <div className="text-slate-400">
                        {bgc.max_start.toLocaleString()} – {bgc.max_end.toLocaleString()} bp{' '}
                        <span className="text-cyan-400 font-bold">[{formatBp(lengthBp)}]</span>
                      </div>
                    </td>

                    {/* Consensus Tier */}
                    <td className="py-3.5 whitespace-nowrap">
                      <ConsensusBadge tier={bgc.consensus_tier} toolPredictions={bgc.tool_predictions} />
                    </td>

                    {/* Starship Mobilome */}
                    <td className="py-3.5 whitespace-nowrap">
                      <StarshipBadge mobilome={bgc.mobilome} size="sm" />
                    </td>

                    {/* CASSIS Refinement */}
                    <td className="py-3.5 whitespace-nowrap font-mono text-[11px]">
                      {bgc.cassis_boundaries ? (
                        <span
                          className="px-2 py-0.5 rounded bg-rose-500/10 text-rose-300 border border-rose-500/20"
                          title={`Refined co-regulated island: ${bgc.cassis_boundaries[0].toLocaleString()} - ${bgc.cassis_boundaries[1].toLocaleString()} bp`}
                        >
                          Refined [{formatBp(bgc.cassis_boundaries[1] - bgc.cassis_boundaries[0])}]
                        </span>
                      ) : (
                        <span className="text-slate-500 italic">Default</span>
                      )}
                    </td>

                    {/* MIBiG Hit */}
                    <td className="py-3.5 max-w-xs">
                      {bgc.mibig_top_hit ? (
                        <div className="space-y-1">
                          <div className="text-slate-200 font-medium truncate">
                            {bgc.mibig_top_hit.compound || bgc.mibig_top_hit.description}
                          </div>
                          <div className="flex items-center gap-2">
                            <div className="w-16 bg-dark-950 h-1.5 rounded-full overflow-hidden border border-slate-800">
                              <div
                                className="h-full bg-gradient-to-r from-cyan-500 to-indigo-500 rounded-full"
                                style={{ width: `${sim}%` }}
                              />
                            </div>
                            <span className="font-mono text-[10px] text-slate-400">{sim}%</span>
                          </div>
                        </div>
                      ) : (
                        <span className="text-slate-500 italic">Novel candidate</span>
                      )}
                    </td>

                    {/* GCF ID */}
                    <td className="py-3.5 font-mono text-slate-400 whitespace-nowrap">
                      {bgc.gcf_id || 'GCF_Unclustered'}
                    </td>

                    {/* Actions */}
                    <td className="py-3.5 text-right pr-4 whitespace-nowrap">
                      <div className="inline-flex items-center gap-1.5" onClick={(e) => e.stopPropagation()}>
                        <button
                          onClick={(e) => handleCopyCoords(bgc, e)}
                          className="p-1.5 rounded-lg bg-dark-800 border border-slate-700 text-slate-300 hover:text-cyan-400 hover:border-cyan-500/40 transition-colors"
                          title="Copy genomic coordinates"
                        >
                          {isCopied ? <Check className="w-3.5 h-3.5 text-emerald-400" /> : <Copy className="w-3.5 h-3.5" />}
                        </button>

                        <button
                          onClick={(e) => handleExportClusterJson(bgc, e)}
                          className="p-1.5 rounded-lg bg-dark-800 border border-slate-700 text-slate-300 hover:text-purple-400 hover:border-purple-500/40 transition-colors"
                          title="Export cluster JSON"
                        >
                          <FileJson className="w-3.5 h-3.5" />
                        </button>

                        <button
                          onClick={() => onInspectBgc(bgc.consolidated_id)}
                          className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg bg-cyan-500/10 hover:bg-cyan-500/20 text-cyan-300 border border-cyan-500/30 font-medium transition-colors"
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

      {/* Pagination Footer */}
      {totalPages > 1 && (
        <div className="flex items-center justify-between px-4 py-3 border-t border-slate-800/80 bg-dark-950/40 text-xs text-slate-400">
          <div>
            Page <span className="text-slate-200 font-bold">{page}</span> of{' '}
            <span className="text-slate-200 font-bold">{totalPages}</span>
          </div>
          <div className="flex items-center gap-1">
            <button
              disabled={page <= 1}
              onClick={() => setPage((p) => Math.max(1, p - 1))}
              className="px-2.5 py-1 rounded-lg border border-slate-700 bg-dark-800 text-slate-200 disabled:opacity-40 disabled:cursor-not-allowed hover:bg-dark-750"
            >
              Previous
            </button>
            <button
              disabled={page >= totalPages}
              onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
              className="px-2.5 py-1 rounded-lg border border-slate-700 bg-dark-800 text-slate-200 disabled:opacity-40 disabled:cursor-not-allowed hover:bg-dark-750"
            >
              Next
            </button>
          </div>
        </div>
      )}
    </div>
  );
};
