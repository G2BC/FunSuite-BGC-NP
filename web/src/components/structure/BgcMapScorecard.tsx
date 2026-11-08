import React from 'react';
import { Target } from 'lucide-react';
import { BgcMapCaveat } from '../common/BgcMapCaveat';

interface BgcMapScorecardProps {
  /** The BGC-MAP match probability BGC-MAP produced for the structure. */
  score?: number | null;
}

/**
 * The BGC-MAP cross-modal match of a structure (upstream BGC-MAP), drawn ONLY for a score BGC-MAP produced (T430, decision 52): a gauge with
 * "N/A" in it, a "Not Evaluated" badge and a static description are not drawn for a BGC-MAP that was skipped, failed, was not asked (a route that
 * holds no structure, a partial structure) or has no structure to score. What BGC-MAP did for the cluster, and why, is a row of the tab's
 * `ToolStatesList` (`utils/toolStates.ts`), with the reason the Chemical Structure step recorded.
 */
export const BgcMapScorecard: React.FC<BgcMapScorecardProps> = ({ score }) => {
  if (score === null || score === undefined) return null;
  const pct = Math.round(score * 100);

  // T769: no rating word and no colour by threshold: the score is BGC-MAP's probability as it gave it, and its correctness has not been measured (the caveat below, rule CS-12)
  const ringColor = '#0891b2';

  // Radial progress circumference (r = 38 => circumference ~ 238.76)
  const radius = 38;
  const circumference = 2 * Math.PI * radius;
  const strokeDashoffset = circumference - (pct / 100) * circumference;

  return (
    <div className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white/95 dark:bg-dark-900/90 p-5 shadow-sm flex flex-col justify-between">
      <div className="flex items-center justify-between pb-3 border-b border-slate-100 dark:border-slate-800">
        <div className="flex items-center gap-2">
          <Target className="w-4 h-4 text-cyan-600 dark:text-cyan-400" />
          <h4 className="text-sm font-bold text-slate-800 dark:text-slate-100">
            BGC-MAP Cross-Modal Match
          </h4>
        </div>
        <span className="text-caption font-mono text-slate-500 dark:text-slate-400 uppercase tracking-wider">
          P(Structure | BGC)
        </span>
      </div>

      <div className="py-4 flex items-center justify-center gap-4">
        {/* Circular Progress Gauge */}
        <div className="relative flex items-center justify-center">
          <svg className="w-24 h-24 transform -rotate-90" viewBox="0 0 96 96">
            <circle
              cx="48"
              cy="48"
              r={radius}
              stroke="currentColor"
              strokeWidth="8"
              fill="transparent"
              className="text-slate-200 dark:text-slate-800"
            />
            <circle
              cx="48"
              cy="48"
              r={radius}
              stroke={ringColor}
              strokeWidth="8"
              fill="transparent"
              strokeDasharray={circumference}
              strokeDashoffset={strokeDashoffset}
              strokeLinecap="round"
              className="transition-all duration-1000 ease-out"
            />
          </svg>

          <div className="absolute flex flex-col items-center justify-center text-center">
            <span className="text-xl font-black text-slate-800 dark:text-slate-100 font-mono">{pct}%</span>
            <span className="text-caption uppercase tracking-wider text-slate-500 dark:text-slate-400 font-bold">
              Score
            </span>
          </div>
        </div>

      </div>
      {/* the user's decision of 2026-10-28 (T455): the score is never shown without what is known of its correctness */}
      <BgcMapCaveat className="pt-3 border-t border-slate-100 dark:border-slate-800" />
    </div>
  );
};
