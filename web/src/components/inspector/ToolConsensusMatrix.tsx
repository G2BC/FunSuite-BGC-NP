import React from 'react';
import { Layers } from 'lucide-react';
import { ConsolidatedBGC } from '../../types/bgc';
import { TOOL_COLORS, formatToolDisplayName } from '../../utils/colorScales';
import { formatCoords, formatBp } from '../../utils/coordinateMath';
import { boundaryProvenance } from '../../utils/boundaryProvenance';
import { toolScoreView } from '../../utils/toolScores';
import { useBgcData } from '../../context/BgcDataContext';
import { MiningCallsNote } from '../common/MiningToolStates';

export const ToolConsensusMatrix: React.FC<{ bgc: ConsolidatedBGC }> = ({ bgc }) => {
  const preds = bgc.tool_predictions || [];
  const { report } = useBgcData();

  // No tool prediction is recorded for the cluster: no table with only its header (T431). The consolidation always records at least one, so
  // this is a record the page cannot read as a result; it says that and lists what the dataset records about the tools.
  if (preds.length === 0) {
    return (
      <div className="space-y-4">
        <p data-testid="no-tool-predictions" className="text-xs text-slate-700 dark:text-slate-300">
          No tool prediction is recorded for {bgc.consolidated_id}. The record gives no reason.
        </p>
        <MiningCallsNote report={report} bgc={bgc} />
      </div>
    );
  }

  return (
    <div className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white/90 dark:bg-dark-900/80 p-5 sm:p-6 shadow-sm dark:shadow-lg backdrop-blur-sm space-y-4">
      <div className="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-2">
        <div className="flex items-center gap-2.5">
          <div className="w-8 h-8 rounded-lg bg-cyan-500/10 dark:bg-cyan-500/20 border border-cyan-500/30 flex items-center justify-center">
            <Layers className="w-4 h-4 text-cyan-600 dark:text-cyan-400" aria-hidden="true" />
          </div>
          <h4 className="text-base font-semibold text-slate-900 dark:text-slate-100">
            Ensemble Tool Consensus Breakdown
          </h4>
        </div>
        <span className="text-xs sm:text-sm text-slate-500 dark:text-slate-400">
          {preds.length} raw prediction interval{preds.length > 1 ? 's' : ''} contributed to consensus
        </span>
      </div>

      <div
        role="region"
        aria-label={`Tool predictions that contributed to the consensus of ${bgc.consolidated_id} (scrolls sideways on a narrow screen)`}
        tabIndex={0}
        className="overflow-x-auto focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:outline-none"
      >
        <table className="w-full text-left text-xs sm:text-sm">
          <thead>
            <tr className="border-b border-slate-200 dark:border-slate-800 text-slate-600 dark:text-slate-400 font-semibold uppercase tracking-wider text-xs">
              <th scope="col" className="pb-3 pl-2">Tool Name</th>
              <th scope="col" className="pb-3">Original Cluster ID</th>
              <th scope="col" className="pb-3">Detected Class</th>
              <th scope="col" className="pb-3">Predicted Coordinates</th>
              <th scope="col" className="pb-3">Boundaries</th>
              <th scope="col" className="pb-3">Length</th>
              <th scope="col" className="pb-3 pl-3">Tool score</th>
              <th scope="col" className="pb-3">Agreement with Consensus</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100 dark:divide-slate-800/60">
            {preds.map((p, idx) => {
              const displayName = formatToolDisplayName(p.tool_name);
              const toolColor = TOOL_COLORS[displayName] || TOOL_COLORS[p.tool_name] || '#38bdf8';
              const pSpan = Math.abs(p.end - p.start + 1);
              const maxSpan = Math.abs(bgc.max_end - bgc.max_start + 1);
              const overlapPct = Math.round(
                ((Math.min(p.end, bgc.max_end) - Math.max(p.start, bgc.max_start)) / maxSpan) * 100
              );
              // What the producer recorded about this span (T71): an anchor-only locus is shown
              // as the anchor gene, never as a delimited cluster.
              const boundary = boundaryProvenance(p);
              // Each tool records its own kind of number (or none): captioned from utils/toolScores.
              const toolScore = toolScoreView(p.tool_name, p.score);

              return (
                <tr key={idx} className="hover:bg-slate-50 dark:hover:bg-dark-800/50 transition-colors">
                  <td className="py-3 pl-2">
                    <div className="flex items-center gap-2.5 font-medium text-slate-800 dark:text-slate-200">
                      <span className="w-3 h-3 rounded-full shrink-0" style={{ backgroundColor: toolColor }} />
                      <span className="font-semibold">{displayName}</span>
                    </div>
                  </td>
                  <td className="py-3 font-mono text-slate-600 dark:text-slate-300 text-xs">
                    {p.original_id}
                  </td>
                  <td className="py-3 pl-3">
                    {p.raw_class ? (
                      <span className="px-2.5 py-0.5 rounded-md bg-slate-100 dark:bg-dark-800 border border-slate-200 dark:border-slate-700 text-slate-700 dark:text-slate-300 font-medium text-xs">
                        {p.raw_class}
                      </span>
                    ) : (
                      // CASSIS reports promoter-motif borders and no product class: never an empty pill.
                      <span className="text-caption italic text-slate-600 dark:text-slate-400">Not reported</span>
                    )}
                  </td>
                  <td className="py-3 font-mono text-slate-600 dark:text-slate-300 text-xs">
                    {formatCoords(p.start, p.end)}
                  </td>
                  <td className="py-3 pr-3 text-xs align-top">
                    {boundary.kind === 'not_computed' ? (
                      <div className="space-y-1 min-w-[12rem] max-w-[18rem]">
                        <span className="inline-block px-2 py-0.5 rounded-md border font-semibold bg-amber-50 text-amber-900 border-amber-700 dark:bg-amber-950/40 dark:text-amber-200 dark:border-amber-500">
                          Not computed
                        </span>
                        <p className="text-caption text-slate-700 dark:text-slate-300 leading-snug">
                          Span is the anchor gene alone, not a delimited cluster.
                        </p>
                        {boundary.note && (
                          <p className="text-caption text-slate-600 dark:text-slate-400 leading-snug">{boundary.note}</p>
                        )}
                      </div>
                    ) : boundary.kind === 'delimited' ? (
                      <div className="space-y-1 min-w-[12rem]">
                        <span className="inline-block px-2 py-0.5 rounded-md border font-semibold bg-emerald-50 text-emerald-800 border-emerald-700 dark:bg-emerald-950/40 dark:text-emerald-300 dark:border-emerald-500">
                          Delimited
                        </span>
                        <p className="font-mono text-caption text-slate-600 dark:text-slate-400 break-words">{boundary.method}</p>
                      </div>
                    ) : (
                      <div className="space-y-1 min-w-[12rem]">
                        <span className="text-slate-700 dark:text-slate-300">
                          {boundary.scope !== undefined ? 'Whole sequence' : "Tool's own span"}
                        </span>
                        {boundary.scope !== undefined && (
                          <p className="text-caption text-slate-700 dark:text-slate-300 leading-snug">
                            The tool read the whole sequence: its answer is not a call about this BGC alone.
                          </p>
                        )}
                        <p className="font-mono text-caption text-slate-600 dark:text-slate-400 break-words">
                          {boundary.method ?? 'method not recorded'}
                        </p>
                      </div>
                    )}
                  </td>
                  <td className="py-3 font-mono text-cyan-700 dark:text-cyan-400 font-medium text-xs">
                    {formatBp(pSpan)}
                  </td>
                  <td className="py-3 pl-3 pr-3 text-xs align-top">
                    {toolScore.recorded ? (
                      <div className="space-y-0.5 min-w-[9rem] max-w-[13rem]" title={toolScore.description}>
                        <span className="font-mono font-bold text-slate-900 dark:text-slate-100">{toolScore.value}</span>
                        <p className="text-caption text-slate-600 dark:text-slate-400 leading-snug">{toolScore.label}</p>
                      </div>
                    ) : (
                      <span className="italic text-slate-600 dark:text-slate-400" title={toolScore.description}>
                        {toolScore.value}
                      </span>
                    )}
                  </td>
                  <td className="py-3">
                    <div className="flex items-center gap-2.5">
                      <div className="w-20 bg-slate-200 dark:bg-dark-950 h-2 rounded-full overflow-hidden border border-slate-300 dark:border-slate-800">
                        <div
                          className="h-full bg-cyan-500 rounded-full"
                          style={{ width: `${Math.max(10, overlapPct)}%` }}
                        />
                      </div>
                      <span className="text-xs font-mono text-slate-500 dark:text-slate-400 font-medium">
                        {overlapPct}% span
                      </span>
                    </div>
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>

      <p className="text-caption text-slate-700 dark:text-slate-300 leading-snug">
        A tool score is the number that tool itself recorded, and tools record different things: f-BGM a mean
        confidence between 0 and 1, icsBGC the HMM bit score of its PF05141 anchor gene (unbounded, not a
        probability). A tool that recorded none shows &ldquo;none recorded&rdquo;. Scores of different tools are
        not comparable and are neither sorted nor coloured on one scale.
      </p>

      {/* The tools that ran on this sample and gave this cluster no prediction, and the ones the dataset holds nothing of (T431) */}
      <MiningCallsNote report={report} bgc={bgc} />
    </div>
  );
};
