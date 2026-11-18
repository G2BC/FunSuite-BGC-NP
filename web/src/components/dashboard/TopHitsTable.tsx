import React from 'react';
import { Award, ArrowUpRight } from 'lucide-react';
import { ConsolidatedBGC } from '../../types/bgc';
import { ConsensusCell } from '../common/WholeSequenceNote';
import { AnchorOnlyNote } from '../common/AnchorOnlyNote';
import { NearestCaptainCell } from '../common/NearestCaptainCell';
import { BgcAnnotateCell } from '../annotation/BgcAnnotateCell';
import { annotateColumnShown } from '../../utils/annotationRecord';
import { formatBp } from '../../utils/coordinateMath';
import { starfishRan, starfishRunState } from '../../utils/toolStates';
import { captainWords } from '../../utils/captainOrientation';
import { tierRank } from '../../utils/evidenceTier';
import { KnownClusterCell } from '../common/KnownClusterCell';
import { useBgcData } from '../../context/BgcDataContext';
import { bgcLinkProps, clickedControl } from '../../utils/openBgc';

interface TopHitsTableProps {
  bgcs?: ConsolidatedBGC[];
  onInspectBgc: (bgcId: string) => void;
}

export const TopHitsTable: React.FC<TopHitsTableProps> = ({ bgcs, onInspectBgc }) => {
  const { report } = useBgcData();
  const allBgcs = bgcs || report.bgcs || [];
  // The captain column is drawn when starfish ran (T431); otherwise the Dashboard's statement of the mining tools names it.
  const showCaptain = starfishRan(starfishRunState(report));

  // Sort prioritized: evidence tier (more detector types first), then length
  const topHits = [...allBgcs]
    .sort((a, b) => {
      const aRank = tierRank(a);
      const bRank = tierRank(b);
      if (bRank !== aRank) return bRank - aRank;
      return (b.max_end - b.max_start) - (a.max_end - a.max_start);
    })
    .slice(0, 7);
  // BGC Annotate's column is drawn only when one of these rows has something to say (T755)
  const showAnnotate = annotateColumnShown(topHits, report.metadata);
  const columnCount = 6 + (showCaptain ? 1 : 0) + (showAnnotate ? 1 : 0);

  return (
    <div className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white/95 dark:bg-dark-900/80 p-5 shadow-sm dark:shadow-lg backdrop-blur-sm flex flex-col">
      <div className="flex items-center justify-between mb-4">
        <div className="flex items-center gap-2">
          <Award className="w-4 h-4 text-cyan-600 dark:text-cyan-400" aria-hidden="true" />
          <h3 className="text-sm font-semibold text-slate-900 dark:text-slate-100">
            High-Priority Candidate Clusters
          </h3>
        </div>
        <span className="text-xs text-slate-600 dark:text-slate-400">
          Top 7 by consensus tier, then length
        </span>
      </div>

      <div
        role="region"
        aria-label="High-priority candidate clusters (scrolls sideways on a narrow screen)"
        tabIndex={0}
        className="overflow-x-auto focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:outline-none"
      >
        <table className="w-full text-left text-xs sm:text-sm">
          <thead>
            <tr className="border-b border-slate-200 dark:border-slate-800 text-slate-600 dark:text-slate-400 font-semibold uppercase tracking-wider text-xs">
              <th scope="col" className="pb-3 pl-2">Cluster ID</th>
              <th scope="col" className="pb-3">Class</th>
              <th scope="col" className="pb-3">Coordinates &amp; Length</th>
              <th scope="col" className="pb-3">Consensus Tier</th>
              {showAnnotate && <th scope="col" className="pb-3 px-3">BGC Annotate</th>}
              {showCaptain && <th scope="col" className="pb-3">Nearest {captainWords(report).singular}</th>}
              <th scope="col" className="pb-3">Curated reference match</th>
              <th scope="col" className="pb-3 text-right pr-2">Action</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100 dark:divide-slate-800/60">
            {topHits.length === 0 ? (
              <tr>
                <td colSpan={columnCount} className="py-8 text-center text-slate-500 dark:text-slate-400 italic">
                  No candidate clusters available.
                </td>
              </tr>
            ) : (
              topHits.map((bgc) => {
              const lengthBp = Math.abs(bgc.max_end - bgc.max_start + 1);
              return (
                <tr
                  key={bgc.consolidated_id}
                  className="hover:bg-slate-50 dark:hover:bg-dark-800/60 transition-colors group cursor-pointer"
                  onClick={(e) => {
                    // a click anywhere on the row opens the cluster; the keyboard and the middle button have the link of the last cell (T794)
                    if (!clickedControl(e)) onInspectBgc(bgc.consolidated_id);
                  }}
                >
                  <td className="py-3 pl-2 font-mono font-semibold text-cyan-700 dark:text-cyan-300 group-hover:underline whitespace-nowrap">
                    {bgc.consolidated_id}
                  </td>
                  <td className="py-3 whitespace-nowrap">
                    <span className="px-2.5 py-0.5 rounded-md bg-slate-100 dark:bg-dark-800 border border-slate-200 dark:border-slate-700 text-slate-800 dark:text-slate-200 font-medium text-xs">
                      {bgc.consensus_class}
                    </span>
                  </td>
                  <td className="py-3 text-slate-600 dark:text-slate-400 font-mono text-xs whitespace-nowrap">
                    <div className="text-slate-900 dark:text-slate-200 font-semibold flex items-center gap-1.5">
                      <span>{bgc.scaffold}</span>
                      <span className="text-cyan-700 dark:text-cyan-400 font-bold">[{formatBp(lengthBp)}]</span>
                    </div>
                    <div className="text-slate-600 dark:text-slate-400">
                      {bgc.max_start.toLocaleString()} – {bgc.max_end.toLocaleString()} bp
                    </div>
                    <AnchorOnlyNote predictions={bgc.tool_predictions} />
                  </td>
                  <td className="py-3 whitespace-nowrap">
                    <ConsensusCell bgc={bgc} />
                  </td>
                  {showAnnotate && (
                    <td className="py-3 px-3 align-top">
                      <BgcAnnotateCell bgc={bgc} />
                    </td>
                  )}
                  {showCaptain && (
                    <td className="py-3 whitespace-nowrap">
                      <NearestCaptainCell bgc={bgc} />
                    </td>
                  )}
                  <td className="py-3 whitespace-nowrap text-xs">
                    <KnownClusterCell bgc={bgc} report={report} />
                  </td>
                  <td className="py-3 text-right pr-2 whitespace-nowrap">
                    <a
                      {...bgcLinkProps(bgc.consolidated_id)}
                      aria-label={`View candidate cluster ${bgc.consolidated_id}`}
                      className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg bg-cyan-500/10 hover:bg-cyan-500/20 text-cyan-800 dark:text-cyan-300 border border-cyan-500/30 font-medium transition-colors cursor-pointer text-xs focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:outline-none"
                    >
                      <span>View</span>
                      <ArrowUpRight className="w-3.5 h-3.5" aria-hidden="true" />
                    </a>
                  </td>
                </tr>
              );
            })
          )}
        </tbody>
        </table>
      </div>
    </div>
  );
};
