import React from 'react';
import { Target, Crosshair, Sparkles } from 'lucide-react';
import { BioactivityProperties } from '../../types/bgc';

interface MechanismTargetChipsProps {
  bioactivity?: BioactivityProperties | null;
}

export const MechanismTargetChips: React.FC<MechanismTargetChipsProps> = ({ bioactivity }) => {
  const targets = bioactivity?.predicted_targets || [];

  if (targets.length === 0) return null;

  return (
    <div className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white/95 dark:bg-dark-900/90 p-5 shadow-xs">
      <div className="flex items-center gap-2 mb-3">
        <Crosshair className="w-4 h-4 text-cyan-600 dark:text-cyan-400" />
        <h4 className="text-sm font-bold text-slate-800 dark:text-slate-100">
          Predicted Cellular & Macromolecular Targets
        </h4>
        <span className="px-2 py-0.5 rounded-full text-xs font-semibold bg-cyan-50 dark:bg-cyan-950/60 text-cyan-700 dark:text-cyan-300 border border-cyan-200 dark:border-cyan-800 ml-auto">
          {targets.length} {targets.length === 1 ? 'Target' : 'Targets'}
        </span>
      </div>

      <div className="flex items-center gap-2 flex-wrap">
        {targets.map((target, idx) => (
          <div
            key={idx}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-slate-50 dark:bg-dark-950 border border-slate-200 dark:border-slate-800 text-xs font-semibold text-slate-700 dark:text-slate-200 shadow-2xs hover:border-cyan-500/50 transition-colors"
          >
            <Sparkles className="w-3 h-3 text-cyan-600 dark:text-cyan-500 shrink-0" />
            <span>{target}</span>
          </div>
        ))}
      </div>
    </div>
  );
};

