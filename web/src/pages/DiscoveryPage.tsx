import React, { useState, useEffect } from 'react';
import {
  Atom,
  Layers,
  Activity,
  ArrowUpRight,
  Loader2,
} from 'lucide-react';
import { useBgcData } from '../context/BgcDataContext';
import { OrganismPanel } from '../components/common/OrganismPanel';
import { NoBgcNotice } from '../components/common/NoBgcNotice';
import { TractabilityFunnel } from '../components/discovery/TractabilityFunnel';
import { MoleculeGallery } from '../components/discovery/MoleculeGallery';
import { ChemicalSpaceScatter } from '../components/discovery/ChemicalSpaceScatter';
import { GenomeBioactivityRadar } from '../components/discovery/GenomeBioactivityRadar';
import { BgcMacEnsembleChart } from '../components/discovery/BgcMacEnsembleChart';
import { BioactivityNotComputed } from '../components/bioactivity/BioactivityNotComputed';
import { DeepPkSampleSummary } from '../components/bioactivity/DeepPkProfileCard';
import { ChamoisSampleSummary } from '../components/classification/ChamoisClassesCard';
import { isHighBioactivity, topBioactivityScore } from '../utils/bioactivityScores';
import { PartialStructureSummary, WithheldValue } from '../components/common/PartialStructure';
import { BgcAnnotateCell } from '../components/annotation/BgcAnnotateCell';
import { PARTIAL_STRUCTURE_CONSEQUENCE, countPartialStructures, withheldReason } from '../utils/structureCompleteness';
import { matchesRouteFilter, routeFilterEmptyNote, routeFilterGroup } from '../utils/structureRoute';
import { BIOACTIVITY_PROPERTIES, CHEMICAL_CLASSIFICATION, CHEMICAL_STRUCTURE, stepBadge, stepTitle } from '../utils/steps';

/** The step the page shows (its route, `utils/steps.ts`), or every step after BGC Mining at once (`#/discovery`). */
export type DiscoveryFocus = typeof CHEMICAL_STRUCTURE | typeof CHEMICAL_CLASSIFICATION | typeof BIOACTIVITY_PROPERTIES | 'all';

interface DiscoveryPageProps {
  navigate: (route: string) => void;
  stageFocus?: DiscoveryFocus;
}

export const DiscoveryPage: React.FC<DiscoveryPageProps> = ({ navigate, stageFocus = 'all' }) => {
  const { report, setSelectedBgcId, isLoading, availableSamples, loadSampleById } = useBgcData();
  const [focus, setFocus] = useState<DiscoveryFocus>(stageFocus);
  const [activeStage, setActiveStage] = useState<string | null>(null);

  useEffect(() => {
    setFocus(stageFocus);
  }, [stageFocus]);

  const bgcs = report.bgcs || [];

  if (isLoading) {
    return (
      <div className="py-24 max-w-2xl mx-auto text-center space-y-4">
        <div className="w-16 h-16 rounded-3xl bg-cyan-500/10 dark:bg-cyan-500/20 text-cyan-700 dark:text-cyan-400 flex items-center justify-center mx-auto border border-cyan-500/30 shadow-xl animate-pulse">
          <Loader2 className="w-8 h-8 animate-spin" aria-hidden="true" />
        </div>
        <h2 className="text-xl font-bold text-slate-900 dark:text-white tracking-tight">
          Loading Consolidated Dataset…
        </h2>
        <p className="text-caption text-slate-600 dark:text-slate-400 font-mono">
          Fetching multi-omics BGC annotations, chemical structures, and bioactivities.
        </p>
      </div>
    );
  }

  // A dataset is loaded but no tool called a BGC: there is nothing for the steps after BGC Mining to work on (T140).
  if (bgcs.length === 0 && report.sample_id) {
    return (
      <div className="space-y-6">
        <OrganismPanel />
        <NoBgcNotice navigate={navigate} nothingTo="predict a structure for, classify or score" />
      </div>
    );
  }

  // Empty state if no dataset loaded
  if (bgcs.length === 0) {
    return (
      <div className="py-16 max-w-2xl mx-auto text-center space-y-6">
        <div className="w-20 h-20 rounded-3xl bg-cyan-500/10 dark:bg-cyan-500/20 text-cyan-700 dark:text-cyan-500 flex items-center justify-center mx-auto border border-cyan-500/30 shadow-xl">
          <Atom className="w-10 h-10 animate-pulse" />
        </div>
        <div className="space-y-2">
          <h2 className="text-2xl font-black text-slate-900 dark:text-white tracking-tight">
            No Consolidated Dataset Loaded
          </h2>
          <p className="text-sm text-slate-600 dark:text-slate-400 leading-relaxed max-w-lg mx-auto">
            To explore the {stepTitle(CHEMICAL_STRUCTURE)}, {stepTitle(CHEMICAL_CLASSIFICATION)} and {stepTitle(BIOACTIVITY_PROPERTIES)} steps, please upload a fungal genome sequence or launch the pipeline from the Home page.
          </p>
        </div>
        <div>
          <button
            type="button"
            onClick={() => navigate('#/')}
            className="inline-flex items-center gap-2 px-6 py-3 rounded-xl bg-gradient-to-r from-cyan-500 to-indigo-400 hover:from-cyan-400 hover:to-indigo-500 text-slate-950 font-black text-sm shadow-lg shadow-cyan-500/25 transition cursor-pointer focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:ring-offset-2 dark:focus-visible:ring-offset-dark-900 focus-visible:outline-none"
          >
            <span>Go to Home (Upload &amp; Execute) &rarr;</span>
          </button>
        </div>

        {availableSamples.length > 0 && (
          <div className="pt-6 border-t border-slate-200 dark:border-slate-800 space-y-3">
            <p className="text-xs font-semibold text-slate-700 dark:text-slate-300">
              Or load an available processed dataset:
            </p>
            <div className="flex flex-wrap items-center justify-center gap-2.5">
              {availableSamples.map((s) => (
                <button
                  type="button"
                  key={s.id}
                  onClick={() => loadSampleById(s.id)}
                  className={`inline-flex max-w-full items-center gap-2 px-4 py-2.5 rounded-xl bg-white dark:bg-dark-900 border border-slate-300 dark:border-slate-700 hover:border-cyan-500 hover:bg-cyan-50/50 dark:hover:bg-dark-800 text-xs font-mono font-bold text-slate-900 dark:text-slate-100 transition cursor-pointer shadow-sm focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:outline-none${s.unreadable ? ' flex-wrap' : ''}`}
                >
                  <span className="text-cyan-700 dark:text-cyan-400 max-w-full break-words">{s.id}</span>
                  {s.organism && (
                    <span className="font-sans font-normal text-slate-600 dark:text-slate-400 max-w-full break-words">
                      ({s.organism})
                    </span>
                  )}
                  <span className="inline-flex max-w-full items-center gap-2">
                    {s.unreadable && (
                      <span className="font-sans font-normal text-rose-800 dark:text-rose-300 min-w-0 [overflow-wrap:anywhere] text-left">
                        (unreadable: {s.error})
                      </span>
                    )}
                    <span className="text-cyan-700 dark:text-cyan-400 font-bold">&rarr;</span>
                  </span>
                </button>
              ))}
            </div>
          </div>
        )}
      </div>
    );
  }

  // Filter based on active funnel stage
  const filteredBgcs = bgcs.filter((b) => {
    if (!activeStage || activeStage === 'all') return true;
    // T231: a structure-route chip of the funnel (the six words, or an older report's old word)
    if (routeFilterGroup(activeStage) !== null) {
      return matchesRouteFilter(b, activeStage);
    }
    if (activeStage === 'smiles') {
      return !!b.structure_prediction?.predicted_structure_smiles;
    }
    if (activeStage === 'druglike') {
      const qed = b.bioactivity_properties?.qed;
      return qed !== undefined && qed !== null && qed >= 0.5;
    }
    if (activeStage === 'bioactive') {
      return isHighBioactivity(b.bioactivity_properties);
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
    (b) =>
      b.chemical_classification &&
      (b.chemical_classification.bgc_mac_prediction ||
        b.chemical_classification.mibig_chemical_class ||
        b.chemical_classification.funsuite_rule_based_class)
  ).length;

  const bioactivityCount = bgcs.filter(
    (b) => b.bioactivity_properties && b.bioactivity_properties.molecular_weight != null
  ).length;

  // T113: structures with a wildcard atom are kept and flagged, never scored; say how many.
  const partialCount = countPartialStructures(bgcs);

  return (
    <div className="space-y-6">
      {/* Organism / taxonomy panel — shared across all steps */}
      <OrganismPanel />

      {/* CHEMICAL STRUCTURE VIEW: Structure routes & Chemical Structure Synthesis */}
      {(focus === 'all' || focus === CHEMICAL_STRUCTURE) && (
        <TractabilityFunnel
          bgcs={bgcs}
          activeStage={activeStage}
          onSelectStage={setActiveStage}
        />
      )}

      {(focus === 'all' || focus === CHEMICAL_STRUCTURE) && (
        <PartialStructureSummary
          partial={partialCount}
          total={synthesizedCount}
          totalLabel="clusters with a predicted structure"
          consequence={PARTIAL_STRUCTURE_CONSEQUENCE.chemicalStructure}
        />
      )}

      {/* CHEMICAL CLASSIFICATION & BIOACTIVITY ANALYTICS TRIO */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-stretch">
        {(focus === 'all' || focus === BIOACTIVITY_PROPERTIES) && (
          <div className={focus === BIOACTIVITY_PROPERTIES ? 'lg:col-span-6' : 'lg:col-span-5'}>
            <ChemicalSpaceScatter bgcs={bgcs} onInspectBgc={handleInspectBgc} />
          </div>
        )}

        {(focus === 'all' || focus === BIOACTIVITY_PROPERTIES) && (
          <div className={focus === BIOACTIVITY_PROPERTIES ? 'lg:col-span-6' : 'lg:col-span-4'}>
            <GenomeBioactivityRadar bgcs={bgcs} />
          </div>
        )}

        {(focus === 'all' || focus === CHEMICAL_CLASSIFICATION) && (
          <div className={focus === CHEMICAL_CLASSIFICATION ? 'lg:col-span-12' : 'lg:col-span-3'}>
            <BgcMacEnsembleChart bgcs={bgcs} />
          </div>
        )}
      </div>

      {/* CHEMICAL STRUCTURE 2D MOLECULE GALLERY */}
      {(focus === 'all' || focus === CHEMICAL_STRUCTURE) && (
        <MoleculeGallery
          bgcs={filteredBgcs}
          onInspectBgc={handleInspectBgc}
          emptyReason={routeFilterEmptyNote(activeStage, filteredBgcs.length)}
        />
      )}

      {/* CHEMICAL CLASSIFICATION TABLE */}
      {(focus === 'all' || focus === CHEMICAL_CLASSIFICATION) && (
        <div className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-dark-900/90 shadow-sm p-6 space-y-4">
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2 border-b border-slate-100 dark:border-slate-800 pb-4">
            <div className="flex items-center gap-2">
              <div className="p-2 rounded-xl bg-purple-500/10 text-purple-600 dark:text-purple-400">
                <Layers className="w-5 h-5" />
              </div>
              <div>
                <h3 className="text-base font-bold text-slate-900 dark:text-white">
                  {stepBadge(CHEMICAL_CLASSIFICATION)} &bull; {stepTitle(CHEMICAL_CLASSIFICATION)}
                </h3>
                <p className="text-xs text-slate-500 dark:text-slate-400">
                  BGC-MAC attention scoring, NPClassifier (local) and ClassyFire ChemOnt (REST) taxonomies of predicted SMILES, MIBiG-hit class &amp; FunSuite rule-based class; CHAMOIS ChemOnt classes from the BGC genes only when requested (open a cluster's {stepTitle(CHEMICAL_CLASSIFICATION)} tab)
                </p>
              </div>
            </div>
            <span className="text-xs font-mono text-purple-600 dark:text-purple-400 bg-purple-50 dark:bg-purple-950/60 border border-purple-200 dark:border-purple-800 px-3 py-1 rounded-full self-start sm:self-auto font-semibold">
              {classifiedCount} of {bgcs.length} Classified
            </span>
          </div>

          <ChamoisSampleSummary records={bgcs.map((b) => b.chemical_classification)} />
          <PartialStructureSummary
            partial={partialCount}
            total={synthesizedCount}
            totalLabel="clusters with a predicted structure"
            consequence={PARTIAL_STRUCTURE_CONSEQUENCE.chemicalClassification}
          />

          <div
            role="region"
            aria-label="Chemical classification of each predicted structure (scrolls sideways on a narrow screen)"
            tabIndex={0}
            className="overflow-x-auto focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:outline-none"
          >
            <table className="w-full text-left text-xs border-collapse">
              <thead>
                <tr className="border-b border-slate-200 dark:border-slate-800 text-slate-600 dark:text-slate-400 uppercase text-caption tracking-wider">
                  <th scope="col" className="py-2.5 px-3">BGC ID</th>
                  <th scope="col" className="py-2.5 px-3">Consensus Class</th>
                  <th scope="col" className="py-2.5 px-3">MIBiG-hit Biosynthetic Class</th>
                  <th scope="col" className="py-2.5 px-3">Rule-based Class</th>
                  <th scope="col" className="py-2.5 px-3">BGC-MAC Prediction</th>
                  <th scope="col" className="py-2.5 px-3">BGC Annotate</th>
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
                        <span className="px-2 py-0.5 rounded-md text-caption font-semibold bg-slate-100 dark:bg-dark-800 text-slate-800 dark:text-slate-200">
                          {b.consensus_class}
                        </span>
                      </td>
                      <td className="py-2.5 px-3 text-slate-800 dark:text-slate-200">
                        {cc?.mibig_chemical_class || '—'}
                      </td>
                      <td className="py-2.5 px-3 text-slate-800 dark:text-slate-200">
                        {cc?.funsuite_rule_based_class ? (
                          <span className="px-2 py-0.5 rounded-md text-caption font-semibold bg-indigo-50 dark:bg-indigo-950/60 text-indigo-800 dark:text-indigo-300 border border-indigo-200 dark:border-indigo-800">
                            {cc.funsuite_rule_based_class}
                          </span>
                        ) : (
                          '—'
                        )}
                      </td>
                      <td className="py-2.5 px-3">
                        {cc?.bgc_mac_prediction ? (
                          <span className="px-2 py-0.5 rounded-md text-caption font-bold bg-purple-50 dark:bg-purple-950/60 text-purple-800 dark:text-purple-300 border border-purple-200 dark:border-purple-800">
                            {cc.bgc_mac_prediction}
                          </span>
                        ) : (
                          '—'
                        )}
                      </td>
                      <td className="py-2.5 px-3 align-top">
                        <BgcAnnotateCell bgc={b} />
                      </td>
                      <td className="py-2.5 px-3 text-right">
                        <button
                          type="button"
                          onClick={() => handleInspectBgc(b.consolidated_id)}
                          aria-label={`Inspect ${b.consolidated_id}`}
                          className="inline-flex items-center gap-1 text-caption font-bold text-cyan-700 dark:text-cyan-400 hover:underline cursor-pointer focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:outline-none rounded px-1"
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

      {/* BIOACTIVITY & PROPERTIES TABLE */}
      {(focus === 'all' || focus === BIOACTIVITY_PROPERTIES) && (
        <div className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-dark-900/90 shadow-sm p-6 space-y-4">
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2 border-b border-slate-100 dark:border-slate-800 pb-4">
            <div className="flex items-center gap-2">
              <div className="p-2 rounded-xl bg-amber-500/10 text-amber-700 dark:text-amber-400">
                <Activity className="w-5 h-5" aria-hidden="true" />
              </div>
              <div>
                <h3 className="text-base font-bold text-slate-900 dark:text-white">
                  {stepBadge(BIOACTIVITY_PROPERTIES)} &bull; {stepTitle(BIOACTIVITY_PROPERTIES)}
                </h3>
                <p className="text-xs text-slate-600 dark:text-slate-400">
                  PIKAChU molecular weight and ADMET-AI LogP, TPSA, QED and Lipinski per predicted structure; bioactivity scores are not computed (no predictor is wired)
                </p>
              </div>
            </div>
            <span className="text-xs font-mono text-amber-700 dark:text-amber-400 bg-amber-50 dark:bg-amber-950/60 border border-amber-200 dark:border-amber-800 px-3 py-1 rounded-full self-start sm:self-auto font-semibold">
              {bioactivityCount} of {bgcs.length} Profiled
            </span>
          </div>

          <DeepPkSampleSummary records={bgcs.map((b) => b.bioactivity_properties)} />
          <PartialStructureSummary
            partial={partialCount}
            total={synthesizedCount}
            totalLabel="clusters with a predicted structure"
            consequence={`${PARTIAL_STRUCTURE_CONSEQUENCE.bioactivityProperties} Their cells read "Withheld", never 0.`}
          />

          <div
            role="region"
            aria-label="Bioactivity properties of each predicted structure (scrolls sideways on a narrow screen)"
            tabIndex={0}
            className="overflow-x-auto focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:outline-none"
          >
            <table className="w-full text-left text-xs border-collapse">
              <thead>
                <tr className="border-b border-slate-200 dark:border-slate-800 text-slate-600 dark:text-slate-400 uppercase text-caption tracking-wider">
                  <th scope="col" className="py-2.5 px-3">BGC ID</th>
                  <th scope="col" className="py-2.5 px-3">Class</th>
                  <th scope="col" className="py-2.5 px-3">MW (Da)</th>
                  <th scope="col" className="py-2.5 px-3">LogP</th>
                  <th scope="col" className="py-2.5 px-3">TPSA (Å²)</th>
                  <th scope="col" className="py-2.5 px-3">QED</th>
                  <th scope="col" className="py-2.5 px-3">Lipinski</th>
                  <th scope="col" className="py-2.5 px-3">Top Predicted Bioactivity</th>
                  <th scope="col" className="py-2.5 px-3">BGC Annotate</th>
                  <th scope="col" className="py-2.5 px-3 text-right">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 dark:divide-slate-800/60">
                {bgcs.map((b) => {
                  const bp = b.bioactivity_properties;
                  const topBio = topBioactivityScore(bp);
                  const mwWithheld = withheldReason(bp, 'molecular_weight');
                  const admetWithheld = withheldReason(bp, 'admet_ai');

                  return (
                    <tr
                      key={b.consolidated_id}
                      className="hover:bg-slate-50/80 dark:hover:bg-dark-800/40 transition-colors"
                    >
                      <td className="py-2.5 px-3 font-mono font-bold text-cyan-700 dark:text-cyan-400">
                        {b.consolidated_id}
                      </td>
                      <td className="py-2.5 px-3">
                        <span className="px-2 py-0.5 rounded-md text-caption font-semibold bg-slate-100 dark:bg-dark-800 text-slate-800 dark:text-slate-200">
                          {b.consensus_class}
                        </span>
                      </td>
                      <td className="py-2.5 px-3 font-mono text-slate-800 dark:text-slate-200">
                        {bp?.molecular_weight != null ? (
                          bp.molecular_weight.toFixed(1)
                        ) : mwWithheld ? (
                          <WithheldValue reason={mwWithheld} />
                        ) : (
                          '—'
                        )}
                      </td>
                      <td className="py-2.5 px-3 font-mono text-slate-800 dark:text-slate-200">
                        {bp?.logp != null ? (
                          bp.logp.toFixed(2)
                        ) : admetWithheld ? (
                          <WithheldValue reason={admetWithheld} />
                        ) : (
                          '—'
                        )}
                      </td>
                      <td className="py-2.5 px-3 font-mono text-slate-800 dark:text-slate-200">
                        {bp?.tpsa != null ? (
                          bp.tpsa.toFixed(1)
                        ) : admetWithheld ? (
                          <WithheldValue reason={admetWithheld} />
                        ) : (
                          '—'
                        )}
                      </td>
                      <td className="py-2.5 px-3 font-mono">
                        {bp?.qed != null ? (
                          <span
                            className={`px-1.5 py-0.5 rounded-md text-caption font-bold ${
                              bp.qed >= 0.5
                                ? 'bg-emerald-50 dark:bg-emerald-950/60 text-emerald-800 dark:text-emerald-300 border border-emerald-200 dark:border-emerald-800'
                                : 'bg-slate-100 dark:bg-dark-800 text-slate-700 dark:text-slate-400'
                            }`}
                          >
                            {bp.qed.toFixed(2)}
                          </span>
                        ) : admetWithheld ? (
                          <WithheldValue reason={admetWithheld} />
                        ) : (
                          '—'
                        )}
                      </td>
                      <td className="py-2.5 px-3">
                        {bp?.lipinski_violations != null ? (
                          <span
                            className={`px-1.5 py-0.5 rounded-md text-caption font-bold ${
                              bp.lipinski_violations === 0
                                ? 'bg-emerald-50 dark:bg-emerald-950/60 text-emerald-800 dark:text-emerald-300'
                                : 'bg-amber-50 dark:bg-amber-950/60 text-amber-800 dark:text-amber-300'
                            }`}
                          >
                            {bp.lipinski_violations} {bp.lipinski_violations === 1 ? 'Violation' : 'Violations'}
                          </span>
                        ) : admetWithheld ? (
                          <WithheldValue reason={admetWithheld} />
                        ) : (
                          '—'
                        )}
                      </td>
                      <td className="py-2.5 px-3">
                        {topBio ? (
                          <div className="flex items-center gap-1.5">
                            <span className="font-semibold text-slate-900 dark:text-slate-200">
                              {topBio.short}
                            </span>
                            <span className="font-mono text-caption text-cyan-700 dark:text-cyan-400 font-bold">
                              ({(topBio.val * 100).toFixed(0)}%)
                            </span>
                          </div>
                        ) : (
                          <BioactivityNotComputed inline />
                        )}
                      </td>
                      <td className="py-2.5 px-3 align-top">
                        <BgcAnnotateCell bgc={b} />
                      </td>
                      <td className="py-2.5 px-3 text-right">
                        <button
                          type="button"
                          onClick={() => handleInspectBgc(b.consolidated_id)}
                          aria-label={`Inspect ${b.consolidated_id}`}
                          className="inline-flex items-center gap-1 text-caption font-bold text-cyan-700 dark:text-cyan-400 hover:underline cursor-pointer focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:outline-none rounded px-1"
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
