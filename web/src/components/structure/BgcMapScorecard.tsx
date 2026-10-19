import React from 'react';
import { Target, CheckCircle2, AlertCircle, Info } from 'lucide-react';
import type { NoEngineWords } from '../../utils/chemicalStructureRecord';

interface BgcMapScorecardProps {
  score?: number | null;
  bgcId: string;
  /** `metadata.withheld.bgc_map` of the Chemical Structure record: why BGC-MAP was not run (a partial structure, T113). */
  withheldReason?: string | null;
  /**
   * The words for a record the Chemical Structure step ran no structure engine for (`noEngineWords`, T203, T244: in its route's word), or null: there was
   * no structure for BGC-MAP to score. Required: a caller that forgets it fails the type check.
   */
  noEngine: NoEngineWords | null;
}

export const BgcMapScorecard: React.FC<BgcMapScorecardProps> = ({ score, bgcId, withheldReason, noEngine }) => {
  const hasScore = score !== null && score !== undefined;
  const pct = hasScore ? Math.round(score * 100) : 0;

  // Rating color & label
  let ratingLabel = 'Putative Alignment';
  let ratingColor = 'text-amber-700 dark:text-amber-400';
  let ringColor = '#f59e0b';
  let badgeBg = 'bg-amber-50 dark:bg-amber-950/60 border-amber-200 dark:border-amber-800 text-amber-700 dark:text-amber-300';

  if (score && score >= 0.7) {
    ratingLabel = 'High Cross-Modal Alignment';
    ratingColor = 'text-emerald-700 dark:text-emerald-400';
    ringColor = '#10b981';
    badgeBg = 'bg-emerald-50 dark:bg-emerald-950/60 border-emerald-200 dark:border-emerald-800 text-emerald-700 dark:text-emerald-300';
  } else if (score && score >= 0.4) {
    ratingLabel = 'Moderate Cross-Modal Alignment';
    ratingColor = 'text-cyan-700 dark:text-cyan-400';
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
            {hasScore && (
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
            )}
          </svg>

          <div className="absolute flex flex-col items-center justify-center text-center">
            <span className="text-xl font-black text-slate-800 dark:text-slate-100 font-mono">
              {hasScore ? `${pct}%` : withheldReason || noEngine ? '—' : 'N/A'}
            </span>
            <span className="text-caption uppercase tracking-wider text-slate-500 dark:text-slate-400 font-bold">
              Score
            </span>
          </div>
        </div>

        {/* Evaluation Summary */}
        <div className="flex-1 space-y-2">
          <div className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg text-xs font-bold border ${badgeBg}`}>
            {score && score >= 0.4 ? <CheckCircle2 className="w-3.5 h-3.5" /> : <AlertCircle className="w-3.5 h-3.5" />}
            <span>{hasScore ? ratingLabel : withheldReason ? 'Not Scored' : noEngine ? 'Not Run' : 'Not Evaluated'}</span>
          </div>

          {!hasScore && withheldReason ? (
            <p className="text-xs text-slate-700 dark:text-slate-300 leading-relaxed break-words" data-testid="bgc-map-withheld">
              BGC-MAP was not run on this structure: {withheldReason}.
            </p>
          ) : !hasScore && noEngine ? (
            <p className="text-xs text-slate-700 dark:text-slate-300 leading-relaxed break-words" data-testid="bgc-map-bypassed">
              {noEngine.bgcMap}
            </p>
          ) : (
            <p className="text-xs text-slate-500 dark:text-slate-400 leading-relaxed">
              Multi-attention ensemble probability score validating congruence between the BGC gene sequence and synthesized chemical structure.
            </p>
          )}
        </div>
      </div>
    </div>
  );
};

