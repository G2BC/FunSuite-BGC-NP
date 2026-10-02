import React from 'react';
import { ArrowRight, Dna, Layers, Zap } from 'lucide-react';
import { ADomainFeature } from '../../types/bgc';

interface AssemblyRibbonProps {
  monomers: string[];
  domains: ADomainFeature[];
  onSelectDomain?: (domain: ADomainFeature) => void;
  selectedDomainId?: string | null;
}

export const AssemblyRibbon: React.FC<AssemblyRibbonProps> = ({
  monomers,
  domains,
  onSelectDomain,
  selectedDomainId,
}) => {
  if (!monomers || monomers.length === 0) {
    return (
      <div className="p-4 rounded-xl bg-slate-50 dark:bg-dark-950/60 border border-slate-200 dark:border-slate-800 text-xs text-slate-500 dark:text-slate-400 italic text-center">
        No collinear assembly monomers predicted for this cluster.
      </div>
    );
  }

  return (
    <div className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white/95 dark:bg-dark-900/90 p-5 shadow-sm">
      <div className="flex items-center justify-between mb-4">
        <div className="flex items-center gap-2">
          <Layers className="w-4 h-4 text-cyan-600 dark:text-cyan-400" />
          <h4 className="text-sm font-bold text-slate-800 dark:text-slate-100">
            Collinear Assembly-Line Ribbon
          </h4>
          <span className="px-2 py-0.5 rounded-full text-xs font-semibold bg-cyan-50 dark:bg-cyan-950/60 text-cyan-700 dark:text-cyan-300 border border-cyan-200 dark:border-cyan-800">
            {monomers.length} {monomers.length === 1 ? 'Monomer' : 'Monomers'}
          </span>
        </div>
        <span className="text-xs text-slate-600 dark:text-slate-400">
          Click any module to inspect catalytic specificity
        </span>
      </div>

      {/* Assembly Flow Chain */}
      <div className="overflow-x-auto pb-3 pt-1">
        <div className="flex items-center gap-2 min-w-max">
          {/* Initiation Cap */}
          <div className="flex flex-col items-center px-3 py-2 rounded-xl bg-slate-100 dark:bg-dark-800 border border-slate-200 dark:border-slate-700 text-xs font-semibold text-slate-600 dark:text-slate-300">
            <span className="text-caption uppercase tracking-wider text-slate-600 dark:text-slate-400">Loading</span>
            <span>Initiation</span>
          </div>

          <ArrowRight className="w-4 h-4 text-slate-500 dark:text-slate-400 shrink-0" aria-hidden="true" />

          {/* Monomer & Domain Nodes */}
          {monomers.map((monomer, idx) => {
            const domain = domains[idx];
            // T162: the selected module's cue is its border (cyan-700 / dark cyan-500); the ring-cyan-400/40 halo beside it is
            // decoration. Only ChemicalDiscoveryCockpit passes a selection: VisualizerPage does not (card T175).
            const isSelected = domain && domain.domain_id === selectedDomainId;
            const domainType = domain?.domain_type || (monomer.includes('CoA') ? 'AT' : 'A');

            return (
              <React.Fragment key={idx}>
                <div
                  role="button"
                  tabIndex={0}
                  aria-label={`Module ${idx + 1}: ${domainType} domain, monomer ${monomer}`}
                  onClick={() => domain && onSelectDomain && onSelectDomain(domain)}
                  onKeyDown={(e) => {
                    if (e.key === 'Enter' || e.key === ' ') {
                      e.preventDefault();
                      domain && onSelectDomain && onSelectDomain(domain);
                    }
                  }}
                  className={`group relative flex flex-col items-center p-3 rounded-xl border transition-all cursor-pointer focus:outline-none focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 ${
                    isSelected
                      ? 'bg-cyan-50 dark:bg-cyan-950/80 border-cyan-700 dark:border-cyan-500 shadow-md scale-102 ring-2 ring-cyan-400/40'
                      : 'bg-white dark:bg-dark-950/70 border-slate-200 dark:border-slate-800 hover:border-cyan-400 dark:hover:border-cyan-600 hover:bg-slate-50 dark:hover:bg-dark-900'
                  }`}
                >
                  {/* Module Number & Type Badge */}
                  <div className="flex items-center gap-1.5 mb-1.5">
                    <span className="text-caption font-bold text-slate-500 dark:text-slate-400">
                      #{idx + 1}
                    </span>
                    <span
                      className={`px-1.5 py-0.5 rounded text-caption font-bold ${
                        domainType === 'A'
                          ? 'bg-purple-100 dark:bg-purple-950/80 text-purple-700 dark:text-purple-300 border border-purple-200 dark:border-purple-800'
                          : 'bg-blue-100 dark:bg-blue-950/80 text-blue-700 dark:text-blue-300 border border-blue-200 dark:border-blue-800'
                      }`}
                    >
                      {domainType} Domain
                    </span>
                  </div>

                  {/* Monomer Substrate */}
                  <div className="font-mono font-bold text-xs sm:text-sm text-slate-800 dark:text-slate-100 group-hover:text-cyan-700 dark:group-hover:text-cyan-300">
                    {monomer}
                  </div>

                  {/* Locus Tag or Confidence */}
                  <div className="text-caption text-slate-600 dark:text-slate-400 mt-1 flex items-center gap-1 font-mono">
                    <Dna className="w-2.5 h-2.5" />
                    <span>{domain?.locus_tag || `mod_${idx + 1}`}</span>
                    {domain?.confidence !== undefined && domain.confidence !== null && (
                      <span className="text-emerald-700 dark:text-emerald-400 font-semibold ml-1">
                        ({(domain.confidence > 1 ? 1 : domain.confidence * 100).toFixed(0)}%)
                      </span>
                    )}
                  </div>
                </div>

                {/* Arrow */}
                {idx < monomers.length - 1 && (
                  <ArrowRight className="w-4 h-4 text-cyan-600 shrink-0" />
                )}
              </React.Fragment>
            );
          })}

          <ArrowRight className="w-4 h-4 text-slate-500 dark:text-slate-400 shrink-0" aria-hidden="true" />

          {/* Termination Cap */}
          <div className="flex flex-col items-center px-3 py-2 rounded-xl bg-emerald-50 dark:bg-emerald-950/60 border border-emerald-200 dark:border-emerald-800 text-xs font-semibold text-emerald-700 dark:text-emerald-300">
            <span className="text-caption uppercase tracking-wider text-emerald-700 dark:text-emerald-500">Release</span>
            <span>TE / Cyclization</span>
          </div>
        </div>
      </div>
    </div>
  );
};

