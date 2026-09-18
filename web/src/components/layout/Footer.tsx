import React from 'react';
import { Dna } from 'lucide-react';

export const Footer: React.FC = () => {
  return (
    <footer className="mt-4 border-t border-slate-200 dark:border-slate-800/80 bg-white/80 dark:bg-dark-950/80 py-4 text-xs text-slate-600 dark:text-slate-400">
      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 flex flex-col sm:flex-row items-center justify-between gap-4">
        <div className="flex items-center gap-3">
          <div className="w-8 h-8 rounded-xl bg-cyan-600/10 dark:bg-cyan-600/20 border border-cyan-500/30 flex items-center justify-center shadow-xs">
            <Dna className="w-4 h-4 text-cyan-600 dark:text-cyan-400" aria-hidden="true" />
          </div>
          <div>
            <div className="font-semibold text-slate-900 dark:text-slate-200 text-sm">
              FunSuite-BGC-NP
            </div>
            <div className="text-xs text-slate-600 dark:text-slate-400">
              End-to-End Fungal Genome Mining &amp; NP Discovery Platform
            </div>
          </div>
        </div>

        <div className="text-xs text-slate-600 dark:text-slate-400 font-mono text-right">
          Steps 1–4 &bull; BGC Mining · Structure Prediction · Classification · Bioactivity
        </div>
      </div>
    </footer>
  );
};
