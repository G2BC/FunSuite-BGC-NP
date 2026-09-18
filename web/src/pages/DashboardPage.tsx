import React from 'react';
import { LayoutDashboard } from 'lucide-react';
import { KpiBanner } from '../components/dashboard/KpiBanner';
import { ClassDistribution } from '../components/dashboard/ClassDistribution';
import { ToolOverlapMatrix } from '../components/dashboard/ToolOverlapMatrix';
import { MobilomeRadar } from '../components/dashboard/MobilomeRadar';
import { TopHitsTable } from '../components/dashboard/TopHitsTable';
import { useBgcData } from '../context/BgcDataContext';

export const DashboardPage: React.FC<{ navigate: (route: string) => void }> = ({ navigate }) => {
  const { report, setSelectedBgcId, setClassFilter } = useBgcData();
  const bgcs = report.bgcs || [];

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
            <span>Go to Home (Upload & Execute) &rarr;</span>
          </button>
        </div>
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
