import React from 'react';
import { LayoutDashboard, Loader2 } from 'lucide-react';
import { KpiBanner } from '../components/dashboard/KpiBanner';
import { ClassDistribution } from '../components/dashboard/ClassDistribution';
import { ToolOverlapMatrix } from '../components/dashboard/ToolOverlapMatrix';
import { MobilomeRadar } from '../components/dashboard/MobilomeRadar';
import { TopHitsTable } from '../components/dashboard/TopHitsTable';
import { useBgcData } from '../context/BgcDataContext';

export const DashboardPage: React.FC<{ navigate: (route: string) => void }> = ({ navigate }) => {
  const { report, setSelectedBgcId, setClassFilter, isLoading, availableSamples, loadSampleById } = useBgcData();
  const bgcs = report.bgcs || [];

  if (isLoading) {
    return (
      <div className="py-24 max-w-2xl mx-auto text-center space-y-4">
        <div className="w-16 h-16 rounded-3xl bg-cyan-500/10 dark:bg-cyan-500/20 text-cyan-600 dark:text-cyan-400 flex items-center justify-center mx-auto border border-cyan-500/30 shadow-xl animate-pulse">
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
  // a small genome or a slice): say so, and keep the candidate captains visible instead of the
  // "no dataset" screen, which would read as a failed run and hide real starfish results.
  if (bgcs.length === 0 && report.sample_id) {
    const tools = report.tools_detected ?? [];
    return (
      <div className="space-y-6">
        <section
          aria-labelledby="zero-bgc-heading"
          className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-dark-900 p-6 space-y-3 shadow-xs"
        >
          <h2
            id="zero-bgc-heading"
            className="flex items-center gap-2 text-lg font-bold text-slate-900 dark:text-white tracking-tight"
          >
            <LayoutDashboard className="w-5 h-5 text-cyan-700 dark:text-cyan-300" aria-hidden="true" />
            No consolidated BGCs in {report.sample_id}
          </h2>
          <p className="text-sm text-slate-700 dark:text-slate-300 leading-relaxed">
            The run finished and this dataset is loaded, but no mining tool called a candidate BGC in this
            genome, so there is nothing to classify, score or draw. Tools that reported:{' '}
            <span className="font-mono">{tools.length > 0 ? tools.join(', ') : 'none'}</span>.
          </p>
          <button
            type="button"
            onClick={() => navigate('#/')}
            className="inline-flex items-center gap-2 px-4 py-2 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-dark-900 hover:border-cyan-500 text-sm font-semibold text-slate-900 dark:text-slate-100 transition cursor-pointer focus-visible:ring-2 focus-visible:ring-cyan-500 focus-visible:outline-hidden"
          >
            <span>Back to Home &rarr;</span>
          </button>
        </section>
        <MobilomeRadar />
      </div>
    );
  }

  if (bgcs.length === 0) {
    return (
      <div className="py-16 max-w-2xl mx-auto text-center space-y-6">
        <div className="w-20 h-20 rounded-3xl bg-cyan-500/10 dark:bg-cyan-500/20 text-cyan-500 flex items-center justify-center mx-auto border border-cyan-500/30 shadow-xl">
          <LayoutDashboard className="w-10 h-10" />
        </div>
        <div className="space-y-2">
          <h2 className="text-2xl font-black text-slate-900 dark:text-white tracking-tight">
            No Consolidated Dataset Loaded
          </h2>
          <p className="text-sm text-slate-600 dark:text-slate-400 leading-relaxed max-w-lg mx-auto">
            To explore the Step 1 BGC mining overview, multi-tool consensus, and mobilome statistics, please upload a fungal genome sequence or launch the pipeline from the Home page.
          </p>
        </div>
        <div>
          <button
            type="button"
            onClick={() => navigate('#/')}
            className="inline-flex items-center gap-2 px-6 py-3 rounded-xl bg-gradient-to-r from-cyan-500 to-indigo-600 hover:from-cyan-400 hover:to-indigo-500 text-slate-950 font-black text-sm shadow-lg shadow-cyan-500/25 transition cursor-pointer focus-visible:ring-2 focus-visible:ring-cyan-500 focus-visible:outline-hidden"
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
                  className="inline-flex items-center gap-2 px-4 py-2.5 rounded-xl bg-white dark:bg-dark-900 border border-slate-300 dark:border-slate-700 hover:border-cyan-500 hover:bg-cyan-50/50 dark:hover:bg-dark-800 text-xs font-mono font-bold text-slate-900 dark:text-slate-100 transition cursor-pointer shadow-xs focus-visible:ring-2 focus-visible:ring-cyan-500 focus-visible:outline-hidden"
                >
                  <span className="text-cyan-600 dark:text-cyan-400">{s.id}</span>
                  {s.organism && (
                    <span className="font-sans font-normal text-slate-600 dark:text-slate-400">
                      ({s.organism})
                    </span>
                  )}
                  {s.unreadable && (
                    <span className="font-sans font-normal text-rose-800 dark:text-rose-300 break-words text-left">
                      (unreadable: {s.error})
                    </span>
                  )}
                  <span className="text-cyan-600 dark:text-cyan-400 font-bold">&rarr;</span>
                </button>
              ))}
            </div>
          </div>
        )}
      </div>
    );
  }

  const handleInspectBgc = (id: string) => {
    setSelectedBgcId(id);
    navigate(`#/bgcs/${id}`);
  };

  const handleSelectClass = (c: string) => {
    setClassFilter(c);
    navigate('#/bgcs');
  };

  return (
    <div className="space-y-6">
      {/* Top Analytical KPI Banner */}
      <KpiBanner />

      {/* Row 1: Donut Class Distribution & Starship Mobilome Radar */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
        <div className="lg:col-span-7">
          <ClassDistribution onSelectClass={handleSelectClass} />
        </div>
        <div className="lg:col-span-5">
          <MobilomeRadar />
        </div>
      </div>

      {/* Row 2: Tool Consensus Overlap Matrix */}
      <div>
        <ToolOverlapMatrix />
      </div>

      {/* Row 3: Top Priority Candidate Clusters */}
      <div>
        <TopHitsTable onInspectBgc={handleInspectBgc} />
      </div>
    </div>
  );
};
