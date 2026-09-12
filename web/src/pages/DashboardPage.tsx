import React from 'react';
import { KpiBanner } from '../components/dashboard/KpiBanner';
import { ClassDistribution } from '../components/dashboard/ClassDistribution';
import { ToolOverlapMatrix } from '../components/dashboard/ToolOverlapMatrix';
import { MobilomeRadar } from '../components/dashboard/MobilomeRadar';
import { TopHitsTable } from '../components/dashboard/TopHitsTable';
import { useBgcData } from '../context/BgcDataContext';

export const DashboardPage: React.FC<{ navigate: (route: string) => void }> = ({ navigate }) => {
  const { setSelectedBgcId, setClassFilter } = useBgcData();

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
