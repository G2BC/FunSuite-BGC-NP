import React, { useState, useEffect } from 'react';
import { Atom, Sparkles, Filter, Shield, Compass, Cpu, Layers, Binary, Activity } from 'lucide-react';
import { useBgcData } from '../context/BgcDataContext';
import { TractabilityFunnel } from '../components/discovery/TractabilityFunnel';
import { MoleculeGallery } from '../components/discovery/MoleculeGallery';
import { ChemicalSpaceScatter } from '../components/discovery/ChemicalSpaceScatter';
import { GenomeBioactivityRadar } from '../components/discovery/GenomeBioactivityRadar';
import { BgcMacEnsembleChart } from '../components/discovery/BgcMacEnsembleChart';

interface DiscoveryPageProps {
  navigate: (route: string) => void;
  stepFocus?: 2 | 3 | 4 | 'all';
}

export const DiscoveryPage: React.FC<DiscoveryPageProps> = ({ navigate, stepFocus = 'all' }) => {
  const { report, setSelectedBgcId } = useBgcData();
  const [activeStep, setActiveStep] = useState<2 | 3 | 4 | 'all'>(stepFocus);
  const [activeStage, setActiveStage] = useState<string | null>(null);

  useEffect(() => {
    setActiveStep(stepFocus);
  }, [stepFocus]);

  const bgcs = report.bgcs || [];

  // Filter based on active funnel stage
  const filteredBgcs = bgcs.filter((b) => {
    if (!activeStage || activeStage === 'all') return true;
    if (activeStage === 'tier_a') {
      return b.structure_prediction?.tractability_tier === 'Tier A';
    }
    if (activeStage === 'smiles') {
      return !!b.structure_prediction?.predicted_structure_smiles;
    }
    if (activeStage === 'druglike') {
      const qed = b.bioactivity_properties?.qed;
      return qed !== undefined && qed !== null && qed >= 0.5;
    }
    if (activeStage === 'bioactive') {
      const bp = b.bioactivity_properties;
      if (!bp) return false;
      return (
        (bp.antibacterial_score ?? 0) >= 0.6 ||
        (bp.antifungal_score ?? 0) >= 0.6 ||
        (bp.cytotoxic_anticancer_score ?? 0) >= 0.6 ||
        (bp.antiviral_score ?? 0) >= 0.6 ||
        (bp.immunosuppressive_score ?? 0) >= 0.6
      );
    }
    return true;
  });

  const handleInspectBgc = (id: string) => {
    setSelectedBgcId(id);
    navigate(`#/bgcs/${id}`);
  };

  const synthesizedCount = bgcs.filter(
    (b) => b.structure_prediction?.predicted_structure_smiles
  ).length;

  return (
    <div className="space-y-6">
      {/* Studio Hero Banner */}
      <div className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-gradient-to-r from-slate-900 via-dark-900 to-slate-950 p-6 sm:p-8 text-white relative overflow-hidden shadow-lg">
        <div className="absolute top-0 right-0 w-96 h-96 bg-cyan-500/10 rounded-full blur-3xl pointer-events-none" />
        <div className="relative z-10 flex flex-col md:flex-row md:items-center justify-between gap-6">
          <div className="max-w-2xl">
            <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-cyan-500/20 border border-cyan-400/40 text-cyan-300 text-xs font-bold uppercase tracking-wider mb-3">
              <Sparkles className="w-3.5 h-3.5" />
              <span>Downstream Discovery & Chemoinformatics Studio</span>
            </div>
            <h1 className="text-2xl sm:text-3xl font-black tracking-tight text-white">
              Natural Products & Chemical Space
            </h1>
            <p className="text-sm text-slate-300 mt-2 leading-relaxed">
              Synthesizing algorithmic chemical structures (Step 2), categorizing chemotaxonomies (Step 3), and evaluating therapeutic bioactivity and ADMET profiles (Step 4) across{' '}
              <span className="font-semibold text-cyan-300 italic">
                {report.organism || report.sample_id}
              </span>.
            </p>
          </div>

          <div className="flex items-center gap-3 shrink-0">
            <div className="p-4 rounded-xl bg-white/5 border border-white/10 text-center min-w-28">
              <div className="text-2xl font-black font-mono text-cyan-400">
                {synthesizedCount}
              </div>
              <div className="text-3xs uppercase font-bold text-slate-400 mt-0.5">
                2D Structures
              </div>
            </div>

            <div className="p-4 rounded-xl bg-white/5 border border-white/10 text-center min-w-28">
              <div className="text-2xl font-black font-mono text-emerald-400">
                {bgcs.length}
              </div>
              <div className="text-3xs uppercase font-bold text-slate-400 mt-0.5">
                Total BGCs
              </div>
            </div>
          </div>
        </div>
      </div>

      {/* SEQUENTIAL STEP TAB CONTROLS */}
      <div className="flex items-center gap-2 overflow-x-auto bg-slate-100 dark:bg-dark-900 p-1.5 rounded-2xl border border-slate-200 dark:border-slate-800">
        <button
          onClick={() => setActiveStep('all')}
          className={`px-4 py-2 rounded-xl text-xs font-bold transition flex items-center gap-2 whitespace-nowrap cursor-pointer ${
            activeStep === 'all'
              ? 'bg-cyan-500 text-slate-950 shadow-md font-extrabold'
              : 'text-slate-400 hover:text-white hover:bg-dark-800'
          }`}
        >
          <Sparkles className="w-3.5 h-3.5" />
          <span>All Downstream Stages (Overview)</span>
        </button>

        <button
          onClick={() => setActiveStep(2)}
          className={`px-4 py-2 rounded-xl text-xs font-bold transition flex items-center gap-2 whitespace-nowrap cursor-pointer ${
            activeStep === 2
              ? 'bg-emerald-500 text-slate-950 shadow-md font-extrabold'
              : 'text-slate-400 hover:text-white hover:bg-dark-800'
          }`}
        >
          <Binary className="w-3.5 h-3.5" />
          <span>Step 2: Structures & RiPPs</span>
          <span className="px-1.5 py-0.2 rounded-full text-[10px] bg-dark-950/60 font-mono">
            {synthesizedCount}
          </span>
        </button>

        <button
          onClick={() => setActiveStep(3)}
          className={`px-4 py-2 rounded-xl text-xs font-bold transition flex items-center gap-2 whitespace-nowrap cursor-pointer ${
            activeStep === 3
              ? 'bg-purple-500 text-white shadow-md font-extrabold'
              : 'text-slate-400 hover:text-white hover:bg-dark-800'
          }`}
        >
          <Layers className="w-3.5 h-3.5" />
          <span>Step 3: Chemotaxonomy (BGC-MAC)</span>
        </button>

        <button
          onClick={() => setActiveStep(4)}
          className={`px-4 py-2 rounded-xl text-xs font-bold transition flex items-center gap-2 whitespace-nowrap cursor-pointer ${
            activeStep === 4
              ? 'bg-amber-500 text-slate-950 shadow-md font-extrabold'
              : 'text-slate-400 hover:text-white hover:bg-dark-800'
          }`}
        >
          <Activity className="w-3.5 h-3.5" />
          <span>Step 4: Bioactivity & ADMET</span>
        </button>
      </div>

      {/* STEP 2 VIEW: Tractability & Chemical Structure Synthesis */}
      {(activeStep === 'all' || activeStep === 2) && (
        <div className="space-y-6">
          <div className="flex items-center justify-between">
            <h2 className="text-sm font-bold text-slate-300 uppercase tracking-wider flex items-center gap-2">
              <Binary className="w-4 h-4 text-emerald-400" />
              <span>Step 2 &bull; Biological Tractability & Chemical Synthesis</span>
            </h2>
            <span className="text-xs text-slate-500 font-mono">MASPR &bull; RAIChU &bull; BGC-MAP</span>
          </div>

          <TractabilityFunnel
            bgcs={bgcs}
            activeStage={activeStage}
            onSelectStage={setActiveStage}
          />
        </div>
      )}

      {/* STEP 3 & 4 ANALYTICS TRIO */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-stretch">
        {(activeStep === 'all' || activeStep === 4) && (
          <div className={activeStep === 4 ? 'lg:col-span-6' : 'lg:col-span-5'}>
            <ChemicalSpaceScatter bgcs={bgcs} onInspectBgc={handleInspectBgc} />
          </div>
        )}

        {(activeStep === 'all' || activeStep === 4) && (
          <div className={activeStep === 4 ? 'lg:col-span-6' : 'lg:col-span-4'}>
            <GenomeBioactivityRadar bgcs={bgcs} />
          </div>
        )}

        {(activeStep === 'all' || activeStep === 3) && (
          <div className={activeStep === 3 ? 'lg:col-span-12' : 'lg:col-span-3'}>
            <BgcMacEnsembleChart bgcs={bgcs} />
          </div>
        )}
      </div>

      {/* STEP 2 2D MOLECULE GALLERY */}
      {(activeStep === 'all' || activeStep === 2) && (
        <MoleculeGallery bgcs={filteredBgcs} onInspectBgc={handleInspectBgc} />
      )}
    </div>
  );
};
