import React from 'react';
import { Layers, CheckCircle2 } from 'lucide-react';
import { ConsolidatedBGC } from '../../types/bgc';
import { TOOL_COLORS } from '../../utils/colorScales';
import { formatCoords, formatBp } from '../../utils/coordinateMath';

export const ToolConsensusMatrix: React.FC<{ bgc: ConsolidatedBGC }> = ({ bgc }) => {
  const preds = bgc.tool_predictions || [];

  return (
    <div className="rounded-2xl border border-slate-800 bg-dark-900/80 p-5 shadow-lg backdrop-blur-sm space-y-4">
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-2">
          <Layers className="w-4 h-4 text-cyan-400" />
          <h4 className="text-sm font-semibold text-slate-200">Ensemble Tool Consensus Breakdown</h4>
        </div>
        <span className="text-xs text-slate-400">
          {preds.length} raw prediction interval{preds.length > 1 ? 's' : ''} contributed to consensus
        </span>
      </div>

      <div className="overflow-x-auto">
        <table className="w-full text-left text-xs">
          <thead>
            <tr className="border-b border-slate-800 text-slate-400 font-semibold uppercase tracking-wider text-[10px]">
              <th className="pb-2.5 pl-2">Tool Name</th>
              <th className="pb-2.5">Original Cluster ID</th>
              <th className="pb-2.5">Detected Class</th>
              <th className="pb-2.5">Predicted Coordinates</th>
              <th className="pb-2.5">Length</th>
              <th className="pb-2.5">Confidence Score</th>
              <th className="pb-2.5">Agreement with Consensus</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-800/60">
            {preds.map((p, idx) => {
              const toolColor = TOOL_COLORS[p.tool_name] || '#38bdf8';
              const pSpan = Math.abs(p.end - p.start + 1);
              const maxSpan = Math.abs(bgc.max_end - bgc.max_start + 1);
              const overlapPct = Math.round((Math.min(p.end, bgc.max_end) - Math.max(p.start, bgc.max_start)) / maxSpan * 100);

              return (
                <tr key={idx} className="hover:bg-dark-800/50 transition-colors">
                  <td className="py-3 pl-2">
                    <div className="flex items-center gap-2 font-medium text-slate-200">
                      <span className="w-2.5 h-2.5 rounded-full" style={{ backgroundColor: toolColor }} />
                      <span>{p.tool_name}</span>
                    </div>
                  </td>
                  <td className="py-3 font-mono text-slate-300 text-[11px]">
                    {p.original_id}
                  </td>
                  <td className="py-3">
                    <span className="px-2 py-0.5 rounded bg-dark-800 border border-slate-700 text-slate-300 font-medium">
                      {p.raw_class}
                    </span>
                  </td>
                  <td className="py-3 font-mono text-slate-300 text-[11px]">
                    {formatCoords(p.start, p.end)}
                  </td>
                  <td className="py-3 font-mono text-cyan-400">
                    {formatBp(pSpan)}
                  </td>
                  <td className="py-3 font-mono">
                    {p.score !== undefined && p.score !== null ? (
                      <span className="text-emerald-400 font-bold">{p.score.toFixed(3)}</span>
                    ) : (
                      <span className="text-slate-500 italic">Rule-based</span>
                    )}
                  </td>
                  <td className="py-3">
                    <div className="flex items-center gap-2">
                      <div className="w-16 bg-dark-950 h-1.5 rounded-full overflow-hidden border border-slate-800">
                        <div
                          className="h-full bg-cyan-500 rounded-full"
                          style={{ width: `${Math.max(10, overlapPct)}%` }}
                        />
                      </div>
                      <span className="text-[11px] font-mono text-slate-400">{overlapPct}% span</span>
                    </div>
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
