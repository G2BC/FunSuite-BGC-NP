import React from 'react';
import { Cpu, CheckCircle2, AlertCircle } from 'lucide-react';
import { ChemicalClassification } from '../../types/bgc';

interface BgcMacProbabilityBarProps {
  classification?: ChemicalClassification | null;
  consensusClass: string;
}

const CLASS_PALETTE: Record<string, { bg: string; text: string; bar: string }> = {
  NRP: { bg: 'bg-purple-100 dark:bg-purple-950/80', text: 'text-purple-700 dark:text-purple-300', bar: 'bg-purple-500' },
  Polyketide: { bg: 'bg-blue-100 dark:bg-blue-950/80', text: 'text-blue-700 dark:text-blue-300', bar: 'bg-blue-500' },
  Terpene: { bg: 'bg-emerald-100 dark:bg-emerald-950/80', text: 'text-emerald-700 dark:text-emerald-300', bar: 'bg-emerald-500' },
  RiPP: { bg: 'bg-pink-100 dark:bg-pink-950/80', text: 'text-pink-700 dark:text-pink-300', bar: 'bg-pink-500' },
  Saccharide: { bg: 'bg-amber-100 dark:bg-amber-950/80', text: 'text-amber-700 dark:text-amber-300', bar: 'bg-amber-500' },
  Other: { bg: 'bg-slate-100 dark:bg-slate-800', text: 'text-slate-700 dark:text-slate-300', bar: 'bg-slate-400' },
};

export const BgcMacProbabilityBar: React.FC<BgcMacProbabilityBarProps> = ({
  classification,
  consensusClass,
}) => {
  const probs = classification?.bgc_mac_probabilities || {};
  const topClass = classification?.bgc_mac_prediction || 'N/A';
  const hasData = Object.keys(probs).length > 0;

  const sortedClasses = Object.entries(probs).sort((a, b) => b[1] - a[1]);

  return (
    <div className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white/95 dark:bg-dark-900/90 p-5 shadow-sm space-y-4">
      <div className="flex items-center justify-between pb-3 border-b border-slate-100 dark:border-slate-800">
        <div className="flex items-center gap-2">
          <Cpu className="w-4 h-4 text-cyan-600 dark:text-cyan-400" />
          <h4 className="text-sm font-bold text-slate-800 dark:text-slate-100">
            BGC-MAC Deep Learning Attention Ensemble
          </h4>
        </div>
        <span className="text-caption font-mono text-slate-500 dark:text-slate-400 uppercase tracking-wider">
          6-Class Attention Network
        </span>
      </div>

      {hasData ? (
        <>
          {/* Top Prediction Pill & Agreement Status */}
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2">
              <span className="text-xs text-slate-500 dark:text-slate-400">Predicted Class:</span>
              <span
                className={`px-3 py-1 rounded-lg text-xs font-bold ${
                  CLASS_PALETTE[topClass]?.bg || 'bg-slate-100 text-slate-800'
                } ${CLASS_PALETTE[topClass]?.text || 'text-slate-800'}`}
              >
                {topClass}
              </span>
            </div>

            {/* Agreement Indicator */}
            {consensusClass && topClass !== 'N/A' && (
              <div className="flex items-center gap-1.5 text-xs">
                {consensusClass.toLowerCase().includes(topClass.toLowerCase()) ||
                topClass.toLowerCase().includes(consensusClass.toLowerCase()) ? (
                  <span className="inline-flex items-center gap-1 text-emerald-700 dark:text-emerald-400 font-semibold">
                    <CheckCircle2 className="w-3.5 h-3.5" />
                    <span>Concurs with BGC Mining consensus ({consensusClass})</span>
                  </span>
                ) : (
                  <span className="inline-flex items-center gap-1 text-amber-700 dark:text-amber-400 font-medium">
                    <AlertCircle className="w-3.5 h-3.5" />
                    <span>Cross-modal divergence from BGC Mining consensus ({consensusClass})</span>
                  </span>
                )}
              </div>
            )}
          </div>

          {/* Stacked Probability Bar */}
          <div className="h-3 w-full rounded-full bg-slate-100 dark:bg-dark-800 overflow-hidden flex shadow-inner">
            {sortedClasses.map(([cls, p]) => {
              if (p <= 0.005) return null;
              return (
                <div
                  key={cls}
                  style={{ width: `${(p * 100).toFixed(1)}%` }}
                  title={`${cls}: ${(p * 100).toFixed(1)}%`}
                  className={`h-full ${CLASS_PALETTE[cls]?.bar || 'bg-slate-400'} transition-all`}
                />
              );
            })}
          </div>

          {/* Grid of Individual Class Probabilities */}
          <div className="grid grid-cols-2 sm:grid-cols-3 gap-2.5 pt-1">
            {sortedClasses.map(([cls, p]) => (
              <div
                key={cls}
                className="p-2.5 rounded-xl bg-slate-50 dark:bg-dark-950/60 border border-slate-200/60 dark:border-slate-800/60 flex items-center justify-between"
              >
                <div className="flex items-center gap-1.5">
                  <span
                    className={`w-2 h-2 rounded-full ${
                      CLASS_PALETTE[cls]?.bar || 'bg-slate-400'
                    }`}
                  />
                  <span className="text-xs font-semibold text-slate-700 dark:text-slate-300">
                    {cls}
                  </span>
                </div>
                <span className="text-xs font-mono font-bold text-slate-800 dark:text-slate-100">
                  {(p * 100).toFixed(1)}%
                </span>
              </div>
            ))}
          </div>
        </>
      ) : (
        <div className="p-6 text-center text-xs text-slate-500 dark:text-slate-400 italic">
          BGC-MAC deep learning attention probabilities not computed for this cluster.
        </div>
      )}
    </div>
  );
};

