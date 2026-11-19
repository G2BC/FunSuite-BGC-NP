import React from 'react';
import { LayoutDashboard, Loader2 } from 'lucide-react';
import { KpiBanner } from '../components/dashboard/KpiBanner';
import { ClassDistribution } from '../components/dashboard/ClassDistribution';
import { ToolOverlapMatrix } from '../components/dashboard/ToolOverlapMatrix';
import { MobilomeRadar } from '../components/dashboard/MobilomeRadar';
import { TopHitsTable } from '../components/dashboard/TopHitsTable';
import { BgcAnnotateCard } from '../components/dashboard/BgcAnnotateCard';
import { SequenceGenesSection } from '../components/dashboard/SequenceGenesSection';
import { NoBgcNotice } from '../components/common/NoBgcNotice';
import { MiningStatesPanel } from '../components/common/MiningToolStates';
import { StepStatusPanel } from '../components/common/StepStatusNote';
import { FinalOutputCard } from '../components/common/FinalOutputCard';
import { useFinalOutputFiles } from '../utils/useFinalOutputFiles';
import { starfishRunState } from '../utils/toolStates';
import { useBgcData } from '../context/BgcDataContext';
import { isStarship } from '../utils/sampleKind';
import { sampleNameOfKey } from '../utils/resultsFolders';
import { BGC_MINING } from '../utils/steps';
import { bgcOpener, pageLinkProps, viewLinkProps } from '../utils/openBgc';
import { wholeSampleRoute } from '../utils/viewRoute';

export const DashboardPage: React.FC<{ navigate: (route: string) => void }> = ({ navigate }) => {
  const { report, setSelectedBgcId, isLoading, availableSamples, servedSampleId } = useBgcData();
  const finalOutput = useFinalOutputFiles(servedSampleId);
  const bgcs = report.bgcs || [];

  const handleInspectBgc = bgcOpener(navigate, setSelectedBgcId);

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

  // A dataset IS loaded (it has a sample id) but the mining tools called no BGC (a starfish-only run,
  // a small genome or a slice): say so (NoBgcNotice, shared with the other pages, T140), and keep the
  // candidate captains visible instead of the "no dataset" screen, which would read as a failed run
  // and hide real starfish results.
  if (bgcs.length === 0 && report.sample_id) {
    return (
      <div className="space-y-6">
        <NoBgcNotice nothingTo="classify, score or draw" />
        {/* a Gene Prediction sequence with no BGC still draws every gene it kept, on its track (T639); the table of them is the Genes view (T803) */}
        <SequenceGenesSection />
        <MobilomeRadar />
      </div>
    );
  }

  if (bgcs.length === 0) {
    return (
      <div className="py-16 max-w-2xl mx-auto text-center space-y-6">
        <div className="w-20 h-20 rounded-3xl bg-cyan-500/10 dark:bg-cyan-500/20 text-cyan-700 dark:text-cyan-500 flex items-center justify-center mx-auto border border-cyan-500/30 shadow-xl">
          <LayoutDashboard className="w-10 h-10" />
        </div>
        <div className="space-y-2">
          <h2 className="text-2xl font-black text-slate-900 dark:text-white tracking-tight">
            No Consolidated Dataset Loaded
          </h2>
          <p className="text-sm text-slate-600 dark:text-slate-400 leading-relaxed max-w-lg mx-auto">
            To explore the BGC mining overview, multi-tool consensus, and mobilome statistics, please upload a fungal genome sequence or launch the pipeline from the Home page.
          </p>
        </div>
        <div>
          <a
            {...pageLinkProps('#/')}
            className="inline-flex items-center gap-2 px-6 py-3 rounded-xl bg-gradient-to-r from-cyan-500 to-indigo-400 hover:from-cyan-400 hover:to-indigo-500 text-slate-950 font-black text-sm shadow-lg shadow-cyan-500/25 transition cursor-pointer focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:ring-offset-2 dark:focus-visible:ring-offset-dark-900 focus-visible:outline-none"
          >
            <span>Go to Home (Upload &amp; Execute) &rarr;</span>
          </a>
        </div>

        {availableSamples.length > 0 && (
          <div className="pt-6 border-t border-slate-200 dark:border-slate-800 space-y-3">
            <p className="text-xs font-semibold text-slate-700 dark:text-slate-300">
              Or load an available processed dataset:
            </p>
            <div className="flex flex-wrap items-center justify-center gap-2.5">
              {availableSamples.map((s) => (
                <a
                  key={s.id}
                  {...pageLinkProps(wholeSampleRoute(s.id, 'dashboard'))}
                  className={`inline-flex max-w-full items-center gap-2 px-4 py-2.5 rounded-xl bg-white dark:bg-dark-900 border border-slate-300 dark:border-slate-700 hover:border-cyan-500 hover:bg-cyan-50/50 dark:hover:bg-dark-800 text-xs font-mono font-bold text-slate-900 dark:text-slate-100 transition cursor-pointer shadow-sm focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:outline-none${s.unreadable ? ' flex-wrap' : ''}`}
                >
                  <span className="text-cyan-700 dark:text-cyan-400 max-w-full break-words">{sampleNameOfKey(s.id)}</span>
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
                </a>
              ))}
            </div>
          </div>
        )}
      </div>
    );
  }

  const handleSelectClass = (c: string) => {
    // A Starship has no list of clusters (`utils/viewMenu.ts`: its clusters are chosen in the picker of the context bar), so a class opens its first cluster; a genome sets the shared
    // class filter and shows its list.
    if (isStarship(report)) {
      const first = bgcs.find((bgc) => (bgc.consensus_class || 'Other') === c);
      if (first) handleInspectBgc(first.consolidated_id);
      return;
    }
    // the class is part of the address of the list (`class=`, T799): the filter is the list's own, not a state the dashboard sets on the app
    navigate(viewLinkProps('clusters', { class: c }).href);
  };

  // The candidate-captain chart is drawn when starfish gave captains (T431); without it the class chart takes the row.
  const showMobilome = starfishRunState(report) === 'captains';

  return (
    <div className="space-y-6">
      {/* Top Analytical KPI Banner */}
      <KpiBanner />

      {/* With Gene Prediction, every gene of the sequence on one track, not only the genes of the BGCs (T639), and the link to the table of them (T803): drawn for a Gene Prediction dataset alone */}
      <SequenceGenesSection />

      {/* Row 1: Donut Class Distribution & Starship Mobilome Radar */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
        <div className={showMobilome ? 'lg:col-span-7' : 'lg:col-span-12'}>
          <ClassDistribution onSelectClass={handleSelectClass} />
        </div>
        {showMobilome && (
          <div className="lg:col-span-5">
            <MobilomeRadar />
          </div>
        )}
      </div>

      {/* Row 2: Tool Consensus Overlap Matrix, then the statement of every BGC Mining tool (T431): what it produced, or why it did not
          run, in the record's words; the tools the run did not ask for are one line, never a chart, a tile or a track */}
      <div className="space-y-6">
        <ToolOverlapMatrix />
        {/* the mining tools' failures and their reasons are said once, by the panel below the status (T630) */}
        <StepStatusPanel report={report} step={BGC_MINING} reasons={false} />
        <MiningStatesPanel report={report} heading="BGC Mining tools that failed" />
      </div>

      {/* Row 3: BGC Annotate's results for the sample (T368) */}
      <div>
        <BgcAnnotateCard />
      </div>

      {/* The sample's final output as downloads (T621) */}
      <FinalOutputCard sampleId={servedSampleId} view={finalOutput.files} onRetry={finalOutput.retry} />

      {/* Row 4: Top Priority Candidate Clusters */}
      <div>
        <TopHitsTable onInspectBgc={handleInspectBgc} />
      </div>
    </div>
  );
};
