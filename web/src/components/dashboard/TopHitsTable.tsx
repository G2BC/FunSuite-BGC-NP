import React from 'react';
import { ArrowUpRight, Award, Sparkles } from 'lucide-react';
import { ConsensusBadge } from '../common/ConsensusBadge';
import { StarshipBadge } from '../common/StarshipBadge';
import { formatCoords } from '../../utils/coordinateMath';
import { useBgcData } from '../../context/BgcDataContext';

export const TopHitsTable: React.FC<{ onInspectBgc: (id: string) => void }> = ({ onInspectBgc }) => {
  const { report } = useBgcData();
  const bgcs = report.bgcs || [];

  // Sort by combination of MIBiG similarity, consensus tier, and starship link
  const topHits = [...bgcs]
    .sort((a, b) => {
      const aScore =
        (a.consensus_tier === 'High' ? 100 : a.consensus_tier === 'Medium' ? 50 : 10) +
        (a.mobilome.is_starship_linked ? 50 : 0) +
        (a.mibig_top_hit?.similarity || 0);
      const bScore =
        (b.consensus_tier === 'High' ? 100 : b.consensus_tier === 'Medium' ? 50 : 10) +
        (b.mobilome.is_starship_linked ? 50 : 0) +
        (b.mibig_top_hit?.similarity || 0);
      return bScore - aScore;
    })
    .slice(0, 5);

  return (
    <div className="rounded-2xl border border-slate-800 bg-dark-900/80 p-5 shadow-lg backdrop-blur-sm">
      <div className="flex items-center justify-between mb-4">
        <div className="flex items-center gap-2">
          <Award className="w-4 h-4 text-cyan-400" />
          <h3 className="text-sm font-semibold text-slate-200">High-Priority Candidate Clusters</h3>
        </div>
        <span className="text-xs text-slate-400">Top prioritized BGCs by consensus & novelty</span>
      </div>

      <div className="overflow-x-auto">
        <table className="w-full text-left text-xs">
          <thead>
            <tr className="border-b border-slate-800 text-slate-400 font-semibold uppercase tracking-wider text-[10px]">
              <th className="pb-2.5 pl-2">Cluster ID</th>
              <th className="pb-2.5">Class</th>
              <th className="pb-2.5">Coordinates</th>
              <th className="pb-2.5">Consensus</th>
              <th className="pb-2.5">Mobilome (Starship)</th>
              <th className="pb-2.5">Top MIBiG Hit</th>
              <th className="pb-2.5 text-right pr-2">Action</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-800/60">
            {topHits.map((bgc) => {
              const sim = bgc.mibig_top_hit?.similarity || 0;
              return (
                <tr
                  key={bgc.consolidated_id}
                  className="hover:bg-dark-800/60 transition-colors group cursor-pointer"
                  onClick={() => onInspectBgc(bgc.consolidated_id)}
                >
                  <td className="py-3 pl-2 font-mono font-medium text-cyan-300 group-hover:underline">
                    {bgc.consolidated_id}
                  </td>
                  <td className="py-3">
                    <span className="px-2 py-0.5 rounded bg-dark-800 border border-slate-700 text-slate-200 font-medium">
                      {bgc.consensus_class}
                    </span>
                  </td>
                  <td className="py-3 text-slate-400 font-mono text-[11px]">
                    <div className="text-slate-300 font-semibold">{bgc.scaffold}</div>
                    <div>{formatCoords(bgc.max_start, bgc.max_end)}</div>
                  </td>
                  <td className="py-3">
                    <ConsensusBadge tier={bgc.consensus_tier} toolPredictions={bgc.tool_predictions} />
                  </td>
                  <td className="py-3">
                    <StarshipBadge mobilome={bgc.mobilome} size="sm" />
                  </td>
                  <td className="py-3">
                    {bgc.mibig_top_hit ? (
                      <div className="space-y-1">
                        <div className="text-slate-200 font-medium truncate max-w-xs">
                          {bgc.mibig_top_hit.compound || bgc.mibig_top_hit.description}
                        </div>
                        <div className="flex items-center gap-2">
                          <div className="w-20 bg-dark-950 h-1.5 rounded-full overflow-hidden border border-slate-800">
                            <div
                              className="h-full bg-gradient-to-r from-cyan-500 to-indigo-500 rounded-full"
                              style={{ width: `${sim}%` }}
                            />
                          </div>
                          <span className="font-mono text-[10px] text-slate-400">{sim}% match</span>
                        </div>
                      </div>
                    ) : (
                      <span className="text-slate-500 italic">No MIBiG match (Novel candidate)</span>
                    )}
                  </td>
                  <td className="py-3 text-right pr-2">
                    <button
                      onClick={(e) => {
                        e.stopPropagation();
                        onInspectBgc(bgc.consolidated_id);
                      }}
                      className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg bg-cyan-500/10 hover:bg-cyan-500/20 text-cyan-300 border border-cyan-500/30 text-xs font-medium transition-colors"
                    >
                      <span>Inspect</span>
                      <ArrowUpRight className="w-3.5 h-3.5" />
                    </button>
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </div>
  );
};
