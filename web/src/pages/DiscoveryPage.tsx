import React, { useState, useEffect } from 'react';
import {
  Atom,
  Sparkles,
  Filter,
  Shield,
  Compass,
  Cpu,
  Layers,
  Binary,
  Activity,
  ArrowUpRight,
  Table,
  CheckCircle2,
} from 'lucide-react';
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

  // Empty state if no dataset loaded
  if (bgcs.length === 0) {
    return (
      <div className="py-16 max-w-2xl mx-auto text-center space-y-6">
        <div className="w-20 h-20 rounded-3xl bg-cyan-500/10 dark:bg-cyan-500/20 text-cyan-500 flex items-center justify-center mx-auto border border-cyan-500/30 shadow-xl">
          <Atom className="w-10 h-10 animate-pulse" />
        </div>
        <div className="space-y-2">
          <h2 className="text-2xl font-black text-slate-900 dark:text-white tracking-tight">
            No Consolidated Dataset Loaded
          </h2>
          <p className="text-sm text-slate-600 dark:text-slate-400 leading-relaxed max-w-lg mx-auto">
            To explore Steps 2, 3, and 4 (Chemical Structure Predictions, Chemotaxonomy Classifications, and ADMET Bioactivities), please upload a fungal genome sequence or launch the 4-step pipeline from the Home page.
          </p>
        </div>
        <div>
          <button
            type="button"
            onClick={() => navigate('#/')}
            className="inline-flex items-center gap-2 px-6 py-3 rounded-xl bg-gradient-to-r from-cyan-500 to-indigo-600 hover:from-cyan-400 hover:to-indigo-500 text-slate-950 font-black text-sm shadow-lg shadow-cyan-500/25 transition cursor-pointer focus-visible:ring-2 focus-visible:ring-cyan-500 focus-visible:outline-hidden"
          >
            <span>Go to Home (Upload & Execute) &rarr;</span>
          </button>
        </div>
      </div>
    );
  }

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

  const classifiedCount = bgcs.filter(
    (b) => b.chemical_classification && (b.chemical_classification.classyfire_class || b.chemical_classification.bgc_mac_prediction)
  ).length;

  const bioactivityCount = bgcs.filter(
    (b) => b.bioactivity_properties && b.bioactivity_properties.molecular_weight != null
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
              <div className="text-3xs uppercase font-bold text-slate-300 mt-0.5">
                2D Structures
              </div>
            </div>

            <div className="p-4 rounded-xl bg-white/5 border border-white/10 text-center min-w-28">
              <div className="text-2xl font-black font-mono text-emerald-400">
                {bgcs.length}
              </div>
              <div className="text-3xs uppercase font-bold text-slate-300 mt-0.5">
                Total BGCs
              </div>
            </div>
          </div>
        </div>
      </div>

      {/* SEQUENTIAL STEP TAB CONTROLS */}
      <div className="flex items-center gap-2 overflow-x-auto bg-slate-100 dark:bg-dark-900 p-1.5 rounded-2xl border border-slate-200 dark:border-slate-800">
        <button
          type="button"
          onClick={() => setActiveStep('all')}
          className={`px-4 py-2 rounded-xl text-xs font-bold transition flex items-center gap-2 whitespace-nowrap cursor-pointer focus-visible:ring-2 focus-visible:ring-cyan-500 focus-visible:outline-hidden ${
            activeStep === 'all'
              ? 'bg-cyan-500 text-slate-950 shadow-md font-extrabold'
              : 'text-slate-700 dark:text-slate-400 hover:text-slate-950 dark:hover:text-white hover:bg-slate-200 dark:hover:bg-dark-800'
          }`}
        >
          <Sparkles className="w-3.5 h-3.5" aria-hidden="true" />
          <span>All Downstream Stages (Overview)</span>
        </button>

        <button
          type="button"
          onClick={() => setActiveStep(2)}
          className={`px-4 py-2 rounded-xl text-xs font-bold transition flex items-center gap-2 whitespace-nowrap cursor-pointer focus-visible:ring-2 focus-visible:ring-cyan-500 focus-visible:outline-hidden ${
            activeStep === 2
              ? 'bg-emerald-500 text-slate-950 shadow-md font-extrabold'
              : 'text-slate-700 dark:text-slate-400 hover:text-slate-950 dark:hover:text-white hover:bg-slate-200 dark:hover:bg-dark-800'
          }`}
        >
          <Binary className="w-3.5 h-3.5" aria-hidden="true" />
          <span>Step 2: Structures &amp; RiPPs</span>
          <span className="px-1.5 py-0.2 rounded-full text-[10px] bg-slate-200 dark:bg-dark-950/60 font-mono text-slate-800 dark:text-slate-200">
            {synthesizedCount}
          </span>
        </button>

        <button
          type="button"
          onClick={() => setActiveStep(3)}
          className={`px-4 py-2 rounded-xl text-xs font-bold transition flex items-center gap-2 whitespace-nowrap cursor-pointer focus-visible:ring-2 focus-visible:ring-cyan-500 focus-visible:outline-hidden ${
            activeStep === 3
              ? 'bg-purple-600 text-white shadow-md font-extrabold'
              : 'text-slate-700 dark:text-slate-400 hover:text-slate-950 dark:hover:text-white hover:bg-slate-200 dark:hover:bg-dark-800'
          }`}
        >
          <Layers className="w-3.5 h-3.5" aria-hidden="true" />
          <span>Step 3: Chemotaxonomy (BGC-MAC)</span>
          <span className="px-1.5 py-0.2 rounded-full text-[10px] bg-slate-200 dark:bg-dark-950/60 font-mono text-slate-800 dark:text-slate-200">
            {classifiedCount}
          </span>
        </button>

        <button
          type="button"
          onClick={() => setActiveStep(4)}
          className={`px-4 py-2 rounded-xl text-xs font-bold transition flex items-center gap-2 whitespace-nowrap cursor-pointer focus-visible:ring-2 focus-visible:ring-cyan-500 focus-visible:outline-hidden ${
            activeStep === 4
              ? 'bg-amber-500 text-slate-950 shadow-md font-extrabold'
              : 'text-slate-700 dark:text-slate-400 hover:text-slate-950 dark:hover:text-white hover:bg-slate-200 dark:hover:bg-dark-800'
          }`}
        >
          <Activity className="w-3.5 h-3.5" aria-hidden="true" />
          <span>Step 4: Bioactivity &amp; ADMET</span>
          <span className="px-1.5 py-0.2 rounded-full text-[10px] bg-slate-200 dark:bg-dark-950/60 font-mono text-slate-800 dark:text-slate-200">
            {bioactivityCount}
          </span>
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

      {/* STEP 3 COMPREHENSIVE CHEMICAL CLASSIFICATION TABLE */}
      {(activeStep === 'all' || activeStep === 3) && (
        <div className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-dark-900/90 shadow-sm p-6 space-y-4">
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2 border-b border-slate-100 dark:border-slate-800 pb-4">
            <div className="flex items-center gap-2">
              <div className="p-2 rounded-xl bg-purple-500/10 text-purple-600 dark:text-purple-400">
                <Layers className="w-5 h-5" />
              </div>
              <div>
                <h3 className="text-base font-bold text-slate-900 dark:text-white">
                  Step 3 &bull; Chemical Classification & Chemotaxonomy
                </h3>
                <p className="text-xs text-slate-500 dark:text-slate-400">
                  ClassyFire ChemOnt hierarchy, NPClassifier pathway categorization & BGC-MAC attention scoring
                </p>
              </div>
            </div>
            <span className="text-xs font-mono text-purple-600 dark:text-purple-400 bg-purple-50 dark:bg-purple-950/60 border border-purple-200 dark:border-purple-800 px-3 py-1 rounded-full self-start sm:self-auto font-semibold">
              {classifiedCount} of {bgcs.length} Classified
            </span>
          </div>

          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs border-collapse">
              <thead>
                <tr className="border-b border-slate-200 dark:border-slate-800 text-slate-600 dark:text-slate-400 uppercase text-3xs tracking-wider">
                  <th scope="col" className="py-2.5 px-3">BGC ID</th>
                  <th scope="col" className="py-2.5 px-3">Consensus Class</th>
                  <th scope="col" className="py-2.5 px-3">ClassyFire Superclass</th>
                  <th scope="col" className="py-2.5 px-3">ClassyFire Class</th>
                  <th scope="col" className="py-2.5 px-3">NPClassifier Pathway</th>
                  <th scope="col" className="py-2.5 px-3">BGC-MAC Prediction</th>
                  <th scope="col" className="py-2.5 px-3 text-right">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 dark:divide-slate-800/60">
                {bgcs.map((b) => {
                  const cc = b.chemical_classification;
                  return (
                    <tr
                      key={b.consolidated_id}
                      className="hover:bg-slate-50/80 dark:hover:bg-dark-800/40 transition-colors"
                    >
                      <td className="py-2.5 px-3 font-mono font-bold text-cyan-700 dark:text-cyan-400">
                        {b.consolidated_id}
                      </td>
                      <td className="py-2.5 px-3">
                        <span className="px-2 py-0.5 rounded-md text-3xs font-semibold bg-slate-100 dark:bg-dark-800 text-slate-800 dark:text-slate-200">
                          {b.consensus_class}
                        </span>
                      </td>
                      <td className="py-2.5 px-3 text-slate-800 dark:text-slate-200">
                        {cc?.classyfire_superclass || '—'}
                      </td>
                      <td className="py-2.5 px-3 text-slate-800 dark:text-slate-200 font-medium">
                        {cc?.classyfire_class || '—'}
                      </td>
                      <td className="py-2.5 px-3 text-slate-800 dark:text-slate-200">
                        {cc?.npclassifier_pathway ? (
                          <span className="px-2 py-0.5 rounded-md text-3xs font-semibold bg-indigo-50 dark:bg-indigo-950/60 text-indigo-800 dark:text-indigo-300 border border-indigo-200 dark:border-indigo-800">
                            {cc.npclassifier_pathway}
                          </span>
                        ) : (
                          '—'
                        )}
                      </td>
                      <td className="py-2.5 px-3">
                        {cc?.bgc_mac_prediction ? (
                          <span className="px-2 py-0.5 rounded-md text-3xs font-bold bg-purple-50 dark:bg-purple-950/60 text-purple-800 dark:text-purple-300 border border-purple-200 dark:border-purple-800">
                            {cc.bgc_mac_prediction}
                          </span>
                        ) : (
                          '—'
                        )}
                      </td>
                      <td className="py-2.5 px-3 text-right">
                        <button
                          type="button"
                          onClick={() => handleInspectBgc(b.consolidated_id)}
                          aria-label={`Inspect ${b.consolidated_id}`}
                          className="inline-flex items-center gap-1 text-3xs font-bold text-cyan-700 dark:text-cyan-400 hover:underline cursor-pointer focus-visible:ring-2 focus-visible:ring-cyan-500 focus-visible:outline-hidden rounded px-1"
                        >
                          <span>Inspect</span>
                          <ArrowUpRight className="w-3 h-3" aria-hidden="true" />
                        </button>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* STEP 4 COMPREHENSIVE BIOACTIVITY & ADMET TABLE */}
      {(activeStep === 'all' || activeStep === 4) && (
        <div className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-dark-900/90 shadow-sm p-6 space-y-4">
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2 border-b border-slate-100 dark:border-slate-800 pb-4">
            <div className="flex items-center gap-2">
              <div className="p-2 rounded-xl bg-amber-500/10 text-amber-600 dark:text-amber-400">
                <Activity className="w-5 h-5" aria-hidden="true" />
              </div>
              <div>
                <h3 className="text-base font-bold text-slate-900 dark:text-white">
                  Step 4 &bull; Bioactivity &amp; ADMET Drug-Likeness Profiles
                </h3>
                <p className="text-xs text-slate-600 dark:text-slate-400">
                  Physicochemical parameters, Lipinski Rule of 5 violations, QED scores &amp; multi-class bioactivity radar
                </p>
              </div>
            </div>
            <span className="text-xs font-mono text-amber-700 dark:text-amber-400 bg-amber-50 dark:bg-amber-950/60 border border-amber-200 dark:border-amber-800 px-3 py-1 rounded-full self-start sm:self-auto font-semibold">
              {bioactivityCount} of {bgcs.length} Profiled
            </span>
          </div>

          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs border-collapse">
              <thead>
                <tr className="border-b border-slate-200 dark:border-slate-800 text-slate-600 dark:text-slate-400 uppercase text-3xs tracking-wider">
                  <th scope="col" className="py-2.5 px-3">BGC ID</th>
                  <th scope="col" className="py-2.5 px-3">Class</th>
                  <th scope="col" className="py-2.5 px-3">MW (Da)</th>
                  <th scope="col" className="py-2.5 px-3">LogP</th>
                  <th scope="col" className="py-2.5 px-3">TPSA (Å²)</th>
                  <th scope="col" className="py-2.5 px-3">QED</th>
                  <th scope="col" className="py-2.5 px-3">Lipinski</th>
                  <th scope="col" className="py-2.5 px-3">Top Predicted Bioactivity</th>
                  <th scope="col" className="py-2.5 px-3 text-right">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 dark:divide-slate-800/60">
                {bgcs.map((b) => {
                  const bp = b.bioactivity_properties;
                  let topBio = '—';
                  let topBioScore = 0;
                  if (bp) {
                    const bios = [
                      { l: 'Antibacterial', v: bp.antibacterial_score ?? 0 },
                      { l: 'Antifungal', v: bp.antifungal_score ?? 0 },
                      { l: 'Cytotoxic', v: bp.cytotoxic_anticancer_score ?? 0 },
                      { l: 'Antiviral', v: bp.antiviral_score ?? 0 },
                      { l: 'Immunosuppressive', v: bp.immunosuppressive_score ?? 0 },
                    ].sort((x, y) => y.v - x.v);
                    if (bios[0].v > 0) {
                      topBio = bios[0].l;
                      topBioScore = bios[0].v;
                    }
                  }

                  return (
                    <tr
                      key={b.consolidated_id}
                      className="hover:bg-slate-50/80 dark:hover:bg-dark-800/40 transition-colors"
                    >
                      <td className="py-2.5 px-3 font-mono font-bold text-cyan-700 dark:text-cyan-400">
                        {b.consolidated_id}
                      </td>
                      <td className="py-2.5 px-3">
                        <span className="px-2 py-0.5 rounded-md text-3xs font-semibold bg-slate-100 dark:bg-dark-800 text-slate-800 dark:text-slate-200">
                          {b.consensus_class}
                        </span>
                      </td>
                      <td className="py-2.5 px-3 font-mono text-slate-800 dark:text-slate-200">
                        {bp?.molecular_weight != null ? bp.molecular_weight.toFixed(1) : '—'}
                      </td>
                      <td className="py-2.5 px-3 font-mono text-slate-800 dark:text-slate-200">
                        {bp?.logp != null ? bp.logp.toFixed(2) : '—'}
                      </td>
                      <td className="py-2.5 px-3 font-mono text-slate-800 dark:text-slate-200">
                        {bp?.tpsa != null ? bp.tpsa.toFixed(1) : '—'}
                      </td>
                      <td className="py-2.5 px-3 font-mono">
                        {bp?.qed != null ? (
                          <span
                            className={`px-1.5 py-0.5 rounded-md text-3xs font-bold ${
                              bp.qed >= 0.5
                                ? 'bg-emerald-50 dark:bg-emerald-950/60 text-emerald-800 dark:text-emerald-300 border border-emerald-200 dark:border-emerald-800'
                                : 'bg-slate-100 dark:bg-dark-800 text-slate-700 dark:text-slate-400'
                            }`}
                          >
                            {bp.qed.toFixed(2)}
                          </span>
                        ) : (
                          '—'
                        )}
                      </td>
                      <td className="py-2.5 px-3">
                        {bp ? (
                          <span
                            className={`px-1.5 py-0.5 rounded-md text-3xs font-bold ${
                              bp.lipinski_violations === 0
                                ? 'bg-emerald-50 dark:bg-emerald-950/60 text-emerald-800 dark:text-emerald-300'
                                : 'bg-amber-50 dark:bg-amber-950/60 text-amber-800 dark:text-amber-300'
                            }`}
                          >
                            {bp.lipinski_violations} Violations
                          </span>
                        ) : (
                          '—'
                        )}
                      </td>
                      <td className="py-2.5 px-3">
                        {topBio !== '—' ? (
                          <div className="flex items-center gap-1.5">
                            <span className="font-semibold text-slate-900 dark:text-slate-200">
                              {topBio}
                            </span>
                            <span className="font-mono text-3xs text-cyan-700 dark:text-cyan-400 font-bold">
                              ({(topBioScore * 100).toFixed(0)}%)
                            </span>
                          </div>
                        ) : (
                          <span className="text-slate-500 dark:text-slate-400">Uncharacterized</span>
                        )}
                      </td>
                      <td className="py-2.5 px-3 text-right">
                        <button
                          type="button"
                          onClick={() => handleInspectBgc(b.consolidated_id)}
                          aria-label={`Inspect ${b.consolidated_id}`}
                          className="inline-flex items-center gap-1 text-3xs font-bold text-cyan-700 dark:text-cyan-400 hover:underline cursor-pointer focus-visible:ring-2 focus-visible:ring-cyan-500 focus-visible:outline-hidden rounded px-1"
                        >
                          <span>Inspect</span>
                          <ArrowUpRight className="w-3 h-3" aria-hidden="true" />
                        </button>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  );
};
