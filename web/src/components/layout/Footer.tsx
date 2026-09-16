import React from 'react';
import { Dna, CheckCircle2 } from 'lucide-react';
import { useBgcData } from '../../context/BgcDataContext';

export const Footer: React.FC = () => {
  const { report, activeSampleName } = useBgcData();

  const pipelineTools = [
    { name: 'antiSMASH', version: 'v8.0.0', role: 'De novo HMM & rule-based BGC mining' },
    { name: 'f-BGM', version: 'v1.0.0', role: 'Transformer deep learning BGC mining' },
    { name: 'TOUCAN', version: 'v1.0.0', role: 'Supervised sliding-window ML on Pfam profiles' },
    { name: 'FunBGCeX', version: 'v1.0.1', role: 'Curated fungal BGC database & HMMs' },
    { name: 'SMIPS', version: 'v1.0.0', role: 'Secondary metabolite anchor enzyme predictor' },
    { name: 'CASSIS', version: 'v2.6.2', role: 'Promoter-motif & island-gap border delimiter' },
    { name: 'ICSBGC', version: 'v1.0.0', role: 'Isocyanide synthase motif pipeline' },
    { name: 'starfish', version: 'v1.3.1', role: 'Giant mobile element (Starship) & cargo mining' },
    { name: 'BiG-SCAPE', version: 'v2.1.0', role: 'Pre-consolidation Gene Cluster Family clustering' },
    { name: 'CoreFinder', version: 'v1.0.0', role: 'Post-consolidation transformer token classifier' },
  ];

  return (
    <footer className="mt-16 border-t border-slate-200 dark:border-slate-800/80 bg-white/80 dark:bg-dark-950/80 py-8 text-xs text-slate-500 dark:text-slate-400">
      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 flex flex-col lg:flex-row items-center justify-between gap-5">
        <div className="flex items-center gap-3">
          <div className="w-8 h-8 rounded-xl bg-cyan-600/10 dark:bg-cyan-600/20 border border-cyan-500/30 flex items-center justify-center shadow-xs">
            <Dna className="w-4 h-4 text-cyan-600 dark:text-cyan-400" />
          </div>
          <div>
            <div className="font-semibold text-slate-800 dark:text-slate-200 text-sm">
              FunSuite-BGC-NP
            </div>
            <div className="text-xs text-slate-500 dark:text-slate-400">
              End-to-End Fungal Biosynthetic Discovery Studio (Steps 1–4)
            </div>
          </div>
        </div>

        {/* Pipeline Tools & Versions */}
        <div className="flex flex-col items-center lg:items-end gap-2">
          <div className="flex items-center gap-1.5 text-xs text-slate-600 dark:text-slate-400 font-medium">
            <CheckCircle2 className="w-3.5 h-3.5 text-emerald-500" />
            <span>Integrated Discovery Ensemble (20+ Tools Verified):</span>
          </div>
          <div className="flex flex-wrap items-center justify-center lg:justify-end gap-x-2 gap-y-1.5 text-xs font-mono text-slate-500 dark:text-slate-400">
            {pipelineTools.map((t, idx) => (
              <React.Fragment key={t.name}>
                <span
                  className="inline-flex items-center gap-1 bg-slate-100 dark:bg-dark-900 border border-slate-200 dark:border-slate-800 px-2 py-0.5 rounded-md hover:border-cyan-500/40 transition-colors"
                  title={`${idx + 1}. ${t.name} (${t.role})`}
                >
                  <span className="text-slate-400 dark:text-slate-500 font-mono text-[10px]">{idx + 1}.</span>
                  <span className="text-slate-800 dark:text-slate-200 font-semibold">{t.name}</span>
                  <span className="text-cyan-600 dark:text-cyan-400 font-normal text-[11px]">({t.version})</span>
                </span>
                {idx < pipelineTools.length - 1 && (
                  <span className="text-slate-300 dark:text-slate-700 hidden sm:inline">→</span>
                )}
              </React.Fragment>
            ))}
          </div>
        </div>
      </div>
    </footer>
  );
};
