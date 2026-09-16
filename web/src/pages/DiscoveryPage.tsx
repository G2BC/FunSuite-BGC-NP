import React, { useState } from 'react';
import { Atom, Sparkles, Filter, Shield, Compass, Cpu, Layers } from 'lucide-react';
import { useBgcData } from '../context/BgcDataContext';
import { TractabilityFunnel } from '../components/discovery/TractabilityFunnel';
import { MoleculeGallery } from '../components/discovery/MoleculeGallery';
import { ChemicalSpaceScatter } from '../components/discovery/ChemicalSpaceScatter';
import { GenomeBioactivityRadar } from '../components/discovery/GenomeBioactivityRadar';
import { BgcMacEnsembleChart } from '../components/discovery/BgcMacEnsembleChart';

interface DiscoveryPageProps {
  navigate: (route: string) => void;
}

export const DiscoveryPage: React.FC<DiscoveryPageProps> = ({ navigate }) => {
  const { report, setSelectedBgcId } = useBgcData();
  const [activeStage, setActiveStage] = useState<string | null>(null);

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

      {/* Row 1: Tractability & Discovery Funnel */}
      <TractabilityFunnel
        bgcs={bgcs}
        activeStage={activeStage}
        onSelectStage={setActiveStage}
      />

      {/* Row 2: Analytics Trio (Chemical Space Scatter, Genome Radar, BGC-MAC Ensemble) */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-stretch">
        <div className="lg:col-span-5">
          <ChemicalSpaceScatter bgcs={bgcs} onInspectBgc={handleInspectBgc} />
        </div>
        <div className="lg:col-span-4">
          <GenomeBioactivityRadar bgcs={bgcs} />
        </div>
        <div className="lg:col-span-3">
          <BgcMacEnsembleChart bgcs={bgcs} />
        </div>
      </div>

      {/* Row 3: 2D Molecule Gallery */}
      <MoleculeGallery bgcs={filteredBgcs} onInspectBgc={handleInspectBgc} />
    </div>
  );
};

