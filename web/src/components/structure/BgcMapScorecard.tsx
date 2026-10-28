import React from 'react';
import { Target, CheckCircle2, AlertCircle } from 'lucide-react';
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

  // Rating color & label
  let ratingLabel = 'Putative Alignment';
  let ringColor = '#f59e0b';
  let badgeBg = 'bg-amber-50 dark:bg-amber-950/60 border-amber-200 dark:border-amber-800 text-amber-700 dark:text-amber-300';

  if (score >= 0.7) {
    ratingLabel = 'High Cross-Modal Alignment';
    ringColor = '#10b981';
    badgeBg = 'bg-emerald-50 dark:bg-emerald-950/60 border-emerald-200 dark:border-emerald-800 text-emerald-700 dark:text-emerald-300';
  } else if (score >= 0.4) {
    ratingLabel = 'Moderate Cross-Modal Alignment';
    ringColor = '#06b6d4';
    badgeBg = 'bg-cyan-50 dark:bg-cyan-950/60 border-cyan-200 dark:border-cyan-800 text-cyan-700 dark:text-cyan-300';
  }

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

      <div className="py-4 flex items-center justify-around gap-4">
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

        {/* Evaluation Summary */}
        <div className="flex-1 space-y-2">
          <div className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg text-xs font-bold border ${badgeBg}`}>
            {score >= 0.4 ? <CheckCircle2 className="w-3.5 h-3.5" /> : <AlertCircle className="w-3.5 h-3.5" />}
            <span>{ratingLabel}</span>
          </div>
          <p className="text-xs text-slate-500 dark:text-slate-400 leading-relaxed">
            Multi-attention ensemble probability score validating congruence between the BGC gene sequence and synthesized chemical structure.
          </p>
        </div>
      </div>
      {/* the user's decision of 2026-10-28 (T455): the score is never shown without what is known of its correctness */}
      <BgcMapCaveat className="pt-3 border-t border-slate-100 dark:border-slate-800" />
    </div>
  );
};
