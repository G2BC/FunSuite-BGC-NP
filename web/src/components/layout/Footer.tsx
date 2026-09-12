import React from 'react';
import { Dna, ShieldCheck } from 'lucide-react';
import { useBgcData } from '../../context/BgcDataContext';

export const Footer: React.FC = () => {
  const { report, activeSampleName } = useBgcData();

  return (
    <footer className="mt-16 border-t border-slate-800/80 bg-dark-950/80 py-8 text-xs text-slate-500">
      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 flex flex-col md:flex-row items-center justify-between gap-4">
        <div className="flex items-center gap-3">
          <div className="w-6 h-6 rounded-lg bg-cyan-600/20 border border-cyan-500/30 flex items-center justify-center">
            <Dna className="w-3.5 h-3.5 text-cyan-400" />
          </div>
          <div>
            <span className="font-semibold text-slate-300">FungiBGC-View</span> — Consolidated Fungal Genome Mining
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-4 text-[11px] text-slate-400 font-mono">
          <span>Sample: <strong className="text-slate-200">{activeSampleName}</strong></span>
          <span>•</span>
          <span>BGCs: <strong className="text-cyan-400">{report.total_consolidated_bgcs}</strong></span>
          <span>•</span>
          <span>Tools: <strong className="text-slate-200">antiSMASH 8.0, CoreFinder, f-BGM, TOUCAN, FunBGCeX, SMIPS, CASSIS, ICSBGC, starfish</strong></span>
        </div>
      </div>
    </footer>
  );
};
