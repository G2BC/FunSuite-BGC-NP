import React from 'react';
import { Cpu, Layers } from 'lucide-react';
import { ConsolidatedBGC } from '../../types/bgc';
import { CHEMICAL_CLASSIFICATION, stepBadge } from '../../utils/steps';

interface BgcMacEnsembleChartProps {
  bgcs: ConsolidatedBGC[];
}

const CLASS_COLORS: Record<string, string> = {
  NRP: 'bg-purple-500',
  Polyketide: 'bg-blue-500',
  Terpene: 'bg-emerald-500',
  RiPP: 'bg-pink-500',
  Saccharide: 'bg-amber-500',
  Other: 'bg-slate-500 dark:bg-slate-400',
};

export const BgcMacEnsembleChart: React.FC<BgcMacEnsembleChartProps> = ({ bgcs }) => {
  const counts: Record<string, number> = {
    NRP: 0,
    Polyketide: 0,
    Terpene: 0,
    RiPP: 0,
    Saccharide: 0,
    Other: 0,
  };

  let totalScored = 0;
  bgcs.forEach((b) => {
    const pred = b.chemical_classification?.bgc_mac_prediction;
    if (pred && counts[pred] !== undefined) {
      counts[pred]++;
      totalScored++;
    }
  });

  return (
    <div className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white/95 dark:bg-dark-900/90 p-5 shadow-sm flex flex-col justify-between h-full">
      <div className="flex items-center justify-between pb-3 border-b border-slate-100 dark:border-slate-800">
        <div className="flex items-center gap-2">
          <Cpu className="w-4 h-4 text-cyan-600 dark:text-cyan-400" />
          <h4 className="text-sm font-bold text-slate-800 dark:text-slate-100">
            BGC-MAC Deep Learning Distribution
          </h4>
        </div>
        <span className="text-caption font-mono text-slate-500 dark:text-slate-400 uppercase tracking-wider">
          {totalScored} Clusters
        </span>
      </div>

      {totalScored > 0 ? (
        <div className="py-3 space-y-3">
          {/* Stacked bar */}
          <div className="h-3.5 w-full rounded-full bg-slate-100 dark:bg-dark-800 border border-slate-200 dark:border-slate-700/60 overflow-hidden flex shadow-inner">
            {Object.entries(counts).map(([cls, count]) => {
              if (count === 0) return null;
              const pct = (count / totalScored) * 100;
              return (
                <div
                  key={cls}
                  style={{ width: `${pct}%` }}
                  title={`${cls}: ${count} (${pct.toFixed(0)}%)`}
                  className={`h-full ${CLASS_COLORS[cls]} transition-all`}
                />
              );
            })}
          </div>

          {/* Grid of badges */}
          <div className="grid grid-cols-2 sm:grid-cols-3 gap-2">
            {Object.entries(counts).map(([cls, count]) => {
              const pct = totalScored > 0 ? ((count / totalScored) * 100).toFixed(0) : '0';
              return (
                <div
                  key={cls}
                  className="p-2 rounded-lg bg-slate-50 dark:bg-dark-950/60 border border-slate-200/60 dark:border-slate-800/60 flex items-center justify-between text-xs"
                >
                  <div className="flex items-center gap-1.5">
                    <span className={`w-2 h-2 rounded-full ${CLASS_COLORS[cls]}`} />
                    <span className="font-semibold text-slate-700 dark:text-slate-300">{cls}</span>
                  </div>
                  <span className="font-mono text-caption text-slate-600 dark:text-slate-400">
                    {count} ({pct}%)
                  </span>
                </div>
              );
            })}
          </div>
        </div>
      ) : (
        <div className="p-8 text-center text-xs text-slate-500 dark:text-slate-400 italic">
          No BGC-MAC attention predictions recorded for this dataset.
        </div>
      )}

      <div className="pt-2 border-t border-slate-100 dark:border-slate-800 text-caption text-slate-500 dark:text-slate-400 flex items-center justify-between">
        <span>Attention Transformer Ensemble</span>
        <span className="font-semibold text-cyan-700 dark:text-cyan-400">{stepBadge(CHEMICAL_CLASSIFICATION)} Classifier</span>
      </div>
    </div>
  );
};

