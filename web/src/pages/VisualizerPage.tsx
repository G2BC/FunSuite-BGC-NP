import React, { useState, useEffect } from 'react';
import {
  ChevronLeft,
  ChevronRight,
  Sparkles,
  Layers,
  Award,
  Table,
  ArrowLeft,
} from 'lucide-react';
import { useBgcData } from '../context/BgcDataContext';
import { GeneFeature } from '../types/bgc';
import { GenomicTrackCanvas } from '../components/visualizer/GenomicTrackCanvas';
import { MobilomeDeepDive } from '../components/inspector/MobilomeDeepDive';
import { ToolConsensusMatrix } from '../components/inspector/ToolConsensusMatrix';
import { SyntenyTab } from '../components/inspector/SyntenyTab';
import { GeneFeatureTable } from '../components/inspector/GeneFeatureTable';

interface VisualizerPageProps {
  bgcId?: string;
  navigate: (route: string) => void;
}

export const VisualizerPage: React.FC<VisualizerPageProps> = ({ bgcId, navigate }) => {
  const { report, selectedBgc, setSelectedBgcId } = useBgcData();
  const [activeTab, setActiveTab] = useState<'mobilome' | 'consensus' | 'synteny' | 'genes'>('genes');
  const [selectedGene, setSelectedGene] = useState<GeneFeature | null>(null);

  const bgcs = report.bgcs || [];
  const currentBgc = (bgcId && bgcs.find((b) => b.consolidated_id === bgcId)) || selectedBgc || bgcs[0];

  useEffect(() => {
    if (bgcId && currentBgc && currentBgc.consolidated_id !== selectedBgc?.consolidated_id) {
      setSelectedBgcId(bgcId);
    }
  }, [bgcId]);

  if (!currentBgc) {
    return (
      <div className="py-20 text-center text-slate-400">
        <p>No biosynthetic gene cluster selected.</p>
        <button
          onClick={() => navigate('#/bgcs')}
          className="mt-4 px-4 py-2 rounded-xl bg-cyan-600 hover:bg-cyan-500 text-white text-xs font-semibold"
        >
          Return to BGC Explorer
        </button>
      </div>
    );
  }

  const currentIndex = bgcs.findIndex((b) => b.consolidated_id === currentBgc.consolidated_id);
  const prevBgc = currentIndex > 0 ? bgcs[currentIndex - 1] : null;
  const nextBgc = currentIndex < bgcs.length - 1 ? bgcs[currentIndex + 1] : null;

  const handlePrev = () => {
    if (prevBgc) {
      setSelectedBgcId(prevBgc.consolidated_id);
      navigate(`#/bgcs/${prevBgc.consolidated_id}`);
    }
  };

  const handleNext = () => {
    if (nextBgc) {
      setSelectedBgcId(nextBgc.consolidated_id);
      navigate(`#/bgcs/${nextBgc.consolidated_id}`);
    }
  };

  const isStarshipLinked = currentBgc.mobilome && currentBgc.mobilome.is_starship_linked;

  const tabs = [
    {
      id: 'genes',
      label: 'Gene & Domain Features',
      icon: Table,
      count: currentBgc.genes.length,
    },
    {
      id: 'mobilome',
      label: 'starfish Mobilome Deep-Dive',
      icon: Sparkles,
      highlight: isStarshipLinked,
    },
    {
      id: 'consensus',
      label: 'Tool Consensus Matrix',
      icon: Layers,
      count: currentBgc.tool_predictions.length,
    },
    {
      id: 'synteny',
      label: 'MIBiG KnownClusterBlast Synteny',
      icon: Award,
      highlight: !!currentBgc.mibig_top_hit,
    },
  ];

  return (
    <div className="space-y-6">
      {/* Top Header & Breadcrumbs */}
      <div className="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-3">
        <div className="flex items-center gap-3">
          <button
            onClick={() => navigate('#/bgcs')}
            className="p-1.5 rounded-lg border border-slate-700 bg-dark-900 text-slate-300 hover:text-cyan-400 hover:border-cyan-500/40 transition-colors"
            title="Back to Explorer"
          >
            <ArrowLeft className="w-4 h-4" />
          </button>
          <div>
            <div className="flex items-center gap-2">
              <span className="text-xs text-slate-400">BGC Explorer</span>
              <span className="text-slate-600">/</span>
              <span className="text-xs font-mono text-cyan-300 font-semibold">{currentBgc.consolidated_id}</span>
            </div>
            <div className="text-xs text-slate-400 font-medium">
              Cluster {currentIndex + 1} of {bgcs.length} in {report.sample_id}
            </div>
          </div>
        </div>

        {/* Previous / Next Cluster Switcher */}
        <div className="flex items-center gap-2 self-end sm:self-auto">
          <button
            disabled={!prevBgc}
            onClick={handlePrev}
            className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg border border-slate-700 bg-dark-900 hover:bg-dark-850 text-slate-200 text-xs font-medium disabled:opacity-30 disabled:cursor-not-allowed transition-colors"
          >
            <ChevronLeft className="w-3.5 h-3.5" />
            <span>Prev BGC</span>
          </button>
          <button
            disabled={!nextBgc}
            onClick={handleNext}
            className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg border border-slate-700 bg-dark-900 hover:bg-dark-850 text-slate-200 text-xs font-medium disabled:opacity-30 disabled:cursor-not-allowed transition-colors"
          >
            <span>Next BGC</span>
            <ChevronRight className="w-3.5 h-3.5" />
          </button>
        </div>
      </div>

      {/* Multi-Track Interactive SVG Canvas */}
      <GenomicTrackCanvas
        bgc={currentBgc}
        selectedGene={selectedGene}
        onSelectGene={(gene) => {
          setSelectedGene(gene);
          setActiveTab('genes');
        }}
        onPrevBgc={handlePrev}
        onNextBgc={handleNext}
      />

      {/* Inspection Tabs Navigation */}
      <div className="flex items-center gap-2 border-b border-slate-800 pb-1 overflow-x-auto">
        {tabs.map((tab) => {
          const Icon = tab.icon;
          const isActive = activeTab === tab.id;

          return (
            <button
              key={tab.id}
              onClick={() => setActiveTab(tab.id as any)}
              className={`flex items-center gap-2 px-4 py-2 rounded-t-xl text-xs font-semibold transition-all whitespace-nowrap ${
                isActive
                  ? 'bg-dark-850 text-cyan-300 border-t-2 border-t-cyan-400 border-x border-slate-800 shadow-md'
                  : 'text-slate-400 hover:text-slate-200 hover:bg-dark-900'
              } ${tab.highlight ? 'text-amber-400' : ''}`}
            >
              <Icon className={`w-3.5 h-3.5 ${tab.highlight ? 'text-amber-400' : ''}`} />
              <span>{tab.label}</span>
              {tab.count !== undefined && (
                <span className="text-[10px] px-1.5 py-0.2 rounded bg-dark-950 border border-slate-800 text-slate-400 font-mono">
                  {tab.count}
                </span>
              )}
            </button>
          );
        })}
      </div>

      {/* Active Tab Content */}
      <div>
        {activeTab === 'genes' && (
          <GeneFeatureTable
            bgc={currentBgc}
            selectedGene={selectedGene}
            onSelectGene={setSelectedGene}
          />
        )}
        {activeTab === 'mobilome' && <MobilomeDeepDive bgc={currentBgc} />}
        {activeTab === 'consensus' && <ToolConsensusMatrix bgc={currentBgc} />}
        {activeTab === 'synteny' && <SyntenyTab bgc={currentBgc} />}
      </div>
    </div>
  );
};
