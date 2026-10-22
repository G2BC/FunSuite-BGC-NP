import React, { useState, useEffect } from 'react';
import {
  ChevronLeft,
  ChevronRight,
  Sparkles,
  Layers,
  Award,
  Table,
  ArrowLeft,
  Atom,
  Compass,
  Shield,
  Activity,
  ClipboardList,
} from 'lucide-react';
import { useBgcData } from '../context/BgcDataContext';
import { ADomainFeature, GeneFeature } from '../types/bgc';
import { knownClusterHit } from '../utils/novelty';
import { OrganismPanel } from '../components/common/OrganismPanel';
import { NoBgcNotice } from '../components/common/NoBgcNotice';
import { GenomicTrackCanvas } from '../components/visualizer/GenomicTrackCanvas';
import { CassisBoundariesCard } from '../components/inspector/CassisBoundariesCard';
import { MobilomeDeepDive } from '../components/inspector/MobilomeDeepDive';
import { ToolConsensusMatrix } from '../components/inspector/ToolConsensusMatrix';
import { SyntenyTab } from '../components/inspector/SyntenyTab';
import { GeneFeatureTable } from '../components/inspector/GeneFeatureTable';
import { ChemicalStructureViewer } from '../components/structure/ChemicalStructureViewer';
import { AssemblyRibbon } from '../components/structure/AssemblyRibbon';
import { CatalyticDomainTable } from '../components/structure/CatalyticDomainTable';
import { RippPrecursorViewer } from '../components/structure/RippPrecursorViewer';
import { ChemicalStructureRoutingPanel } from '../components/structure/ChemicalStructureRoutingPanel';
import { BgcMapScorecard } from '../components/structure/BgcMapScorecard';
import { ChemotaxonomyTree } from '../components/classification/ChemotaxonomyTree';
import { ChamoisClassesCard } from '../components/classification/ChamoisClassesCard';
import { BgcMacProbabilityBar } from '../components/classification/BgcMacProbabilityBar';
import { BioactivityRadar } from '../components/bioactivity/BioactivityRadar';
import { PhysicochemicalMetrics } from '../components/bioactivity/PhysicochemicalMetrics';
import { LipinskiAuditCard } from '../components/bioactivity/LipinskiAuditCard';
import { MechanismTargetChips } from '../components/bioactivity/MechanismTargetChips';
import { DeepPkProfileCard } from '../components/bioactivity/DeepPkProfileCard';
import { noEngineWords } from '../utils/chemicalStructureRecord';
import { BGC_ANNOTATE, BIOACTIVITY_PROPERTIES, CHEMICAL_CLASSIFICATION, CHEMICAL_STRUCTURE, stepLabel } from '../utils/steps';
import { BgcAnnotationPanel } from '../components/annotation/BgcAnnotationPanel';
import { firstDrawableCalls } from '../utils/firstDrawableCall';
import { hasStructure } from '../utils/structureRoute';
import { withheldReason } from '../utils/structureCompleteness';
import { revealFocused } from '../utils/focusScroll';
import { bgcRoute, type BgcTabId } from '../utils/bgcRoute';

interface VisualizerPageProps {
  bgcId?: string;
  /** The tab the route names (`#/bgcs/<id>?tab=<tab>`, `utils/bgcRoute.ts`, T351): the page opens on it; null/absent: its usual tab. */
  tab?: BgcTabId | null;
  navigate: (route: string) => void;
}

// The tab ids are the route's (`BGC_TAB_IDS`, in the order the tabs are listed below: bgcRoute.test.mjs compares the two).
type TabId = BgcTabId;

interface TabItem {
  id: TabId;
  label: string;
  icon: React.ComponentType<{ className?: string }>;
  count?: number;
  highlight?: boolean;
}

export const VisualizerPage: React.FC<VisualizerPageProps> = ({ bgcId, tab: routeTab = null, navigate }) => {
  const { report, selectedBgc, setSelectedBgcId } = useBgcData();

  const bgcs = report.bgcs || [];
  const currentBgc = (bgcId && bgcs.find((b) => b.consolidated_id === bgcId)) || selectedBgc || bgcs[0];

  useEffect(() => {
    if (bgcId && currentBgc && currentBgc.consolidated_id !== selectedBgc?.consolidated_id) {
      setSelectedBgcId(bgcId);
    }
  }, [bgcId]);

  // Every hook runs before the early return below: a reload of #/bgcs/<id> renders once without
  // the dataset and again with it, and React needs the same hooks both times (error #310, T83).
  // `null` means no tab picked yet: the default below then follows the BGC on screen.
  // A tab named by the route (`?tab=`) is where the page opens, and again when the route names a tab while the page is already open
  // (a link, or the browser's Back); Prev / Next BGC go to a route with no tab and keep the tab the person is on.
  const [activeTab, setActiveTab] = useState<TabId | null>(routeTab);
  useEffect(() => {
    if (routeTab) setActiveTab(routeTab);
  }, [routeTab]);
  const [selectedGene, setSelectedGene] = useState<GeneFeature | null>(null);
  // The domain picked in the assembly ribbon or in the catalytic domain table (T175): one id shared by both, so a module and
  // its row are selected together whichever was clicked. A domain id belongs to one BGC, so the selection ends with it.
  const [selectedDomainId, setSelectedDomainId] = useState<string | null>(null);
  useEffect(() => {
    setSelectedDomainId(null);
  }, [currentBgc?.consolidated_id]);
  const selectDomain = (domain: ADomainFeature) => setSelectedDomainId(domain.domain_id);

  // A dataset is loaded but no tool called a BGC, so there is none to open: say so (T140). The
  // message below stays for a session with no dataset at all.
  if (bgcs.length === 0 && report.sample_id) {
    return (
      <div className="space-y-6">
        <OrganismPanel />
        <NoBgcNotice navigate={navigate} nothingTo="show here" />
      </div>
    );
  }

  if (!currentBgc) {
    return (
      <div className="py-20 text-center text-slate-500 dark:text-slate-400">
        <p>No biosynthetic gene cluster selected.</p>
        <button
          type="button"
          onClick={() => navigate('#/bgcs')}
          className="mt-4 px-4 py-2 rounded-xl bg-cyan-700 hover:bg-cyan-800 text-white text-xs sm:text-sm font-semibold cursor-pointer focus:outline-none focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:ring-offset-2 dark:focus-visible:ring-offset-dark-900"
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
      navigate(bgcRoute(prevBgc.consolidated_id));
    }
  };

  const handleNext = () => {
    if (nextBgc) {
      setSelectedBgcId(nextBgc.consolidated_id);
      navigate(bgcRoute(nextBgc.consolidated_id));
    }
  };

  // A gene picked on the track, or by the Mobilome tab's first-gene link, is the page's one gene selection (T193): it opens in the
  // gene panel.
  const selectGeneAndShow = (gene: GeneFeature) => {
    setSelectedGene(gene);
    setActiveTab('genes');
  };
  // T281: the gene panel's way to the evidence of a gene's BGC Annotate summary, the same one selection on the BGC Annotate tab.
  const showGeneAnnotation = (gene: GeneFeature) => {
    setSelectedGene(gene);
    setActiveTab('annotate');
  };

  const hasChemicalData =
    !!currentBgc.structure_prediction ||
    !!currentBgc.chemical_classification ||
    !!currentBgc.bioactivity_properties;
  // T231: the Chemical Structure tab is marked when the Chemical Structure step holds a structure for the cluster (an Assembled record with a SMILES); a Partial
  // record is not "Tier A" any more, it holds building blocks only.
  const structureHeld = hasStructure(currentBgc.structure_prediction);
  // T203: the empty domain list and monomers of a record the Chemical Structure step ran no structure engine for are "The Chemical Structure step did not look", not "none
  // found": its words (`noEngineWords`, built on `isBypassed()`, the one definition; T244: in the route's word, "bypassed" for an
  // older report) go down to the three components that would otherwise word an empty list as a finding.
  const noEngine = noEngineWords(currentBgc.structure_prediction);
  // T239: the A domains whose module took the first call RAIChU can draw and not the tool's top call, read once and handed to the
  // two views that print each side of it (the ribbon the call drawn, the table the top call).
  const firstDrawable = firstDrawableCalls(currentBgc.structure_prediction);
  const qed = currentBgc.bioactivity_properties?.qed;
  const shownTab: TabId = activeTab ?? (hasChemicalData ? 'structure' : 'genes');

  const tabs: TabItem[] = [
    // T281: BGC Annotate first, in the order of the steps; the tab shown first is unchanged (below).
    {
      id: 'annotate',
      label: stepLabel(BGC_ANNOTATE),
      icon: ClipboardList,
    },
    {
      id: 'structure',
      label: stepLabel(CHEMICAL_STRUCTURE),
      icon: Atom,
      count: noEngine ? undefined : currentBgc.structure_prediction?.a_domains?.length,
      highlight: structureHeld,
    },
    {
      id: 'classification',
      label: stepLabel(CHEMICAL_CLASSIFICATION),
      icon: Compass,
    },
    {
      id: 'bioactivity',
      label: stepLabel(BIOACTIVITY_PROPERTIES),
      icon: Shield,
      highlight: qed !== null && qed !== undefined && qed >= 0.5,
    },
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
    },
    {
      id: 'consensus',
      label: 'Tool Consensus Matrix',
      icon: Layers,
      count: currentBgc.tool_predictions.length,
    },
    {
      id: 'synteny',
      label: 'MIBiG Synteny',
      icon: Award,
      highlight: knownClusterHit(currentBgc) !== null,
    },
  ];

  return (
    <div className="space-y-6">
      {/* Organism / taxonomy panel */}
      <OrganismPanel />

      {/* Top Header & Breadcrumbs */}
      <div className="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-3">
        <div className="flex min-w-0 items-center gap-3">
          <button
            type="button"
            onClick={() => navigate('#/bgcs')}
            className="p-1.5 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-dark-900 text-slate-700 dark:text-slate-300 hover:text-cyan-700 dark:hover:text-cyan-400 hover:border-cyan-500/40 transition-colors shadow-sm cursor-pointer focus:outline-none focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400"
            title="Back to Explorer"
            aria-label="Back to BGC Explorer"
          >
            <ArrowLeft className="w-4 h-4" />
          </button>
          {/* A recorded id and an uploaded sample name break anywhere, and the id drops under "BGC Explorer /" when the two do not
              fit one line, so the row never sets the page width (T247: 2 px past a 320 px window in desktop emulation). */}
          <div className="min-w-0">
            <div className="flex flex-wrap items-center gap-x-2 gap-y-0">
              <span className="text-xs text-slate-600 dark:text-slate-400">BGC Explorer</span>
              <span className="text-slate-500 dark:text-slate-400" aria-hidden="true">/</span>
              <span className="min-w-0 text-xs font-mono text-cyan-700 dark:text-cyan-300 font-semibold [overflow-wrap:anywhere]">{currentBgc.consolidated_id}</span>
            </div>
            <div className="text-xs text-slate-600 dark:text-slate-400 font-medium [overflow-wrap:anywhere]">
              Cluster {currentIndex + 1} of {bgcs.length} in {report.sample_id}
            </div>
          </div>
        </div>

        {/* Previous / Next Cluster Switcher: never squeezed by a long id beside it (the id breaks instead). */}
        <div className="flex shrink-0 items-center gap-2 self-end sm:self-auto">
          <button
            type="button"
            disabled={!prevBgc}
            onClick={handlePrev}
            aria-label="Prev BGC: open the previous cluster"
            className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-dark-900 hover:bg-slate-50 dark:hover:bg-dark-850 text-slate-700 dark:text-slate-200 text-xs sm:text-sm font-medium disabled:opacity-40 disabled:cursor-not-allowed transition-colors shadow-sm cursor-pointer focus:outline-none focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400"
          >
            <ChevronLeft className="w-3.5 h-3.5" />
            <span>Prev BGC</span>
          </button>
          <button
            type="button"
            disabled={!nextBgc}
            onClick={handleNext}
            aria-label="Next BGC"
            className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-dark-900 hover:bg-slate-50 dark:hover:bg-dark-850 text-slate-700 dark:text-slate-200 text-xs sm:text-sm font-medium disabled:opacity-40 disabled:cursor-not-allowed transition-colors shadow-sm cursor-pointer focus:outline-none focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400"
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
        onSelectGene={selectGeneAndShow}
        onPrevBgc={handlePrev}
        onNextBgc={handleNext}
      />

      {/* T318: the CASSIS predictions of the BGC's borders, of both implementations; drawn only when the BGC has the list, collapsed until opened */}
      <CassisBoundariesCard key={currentBgc.consolidated_id} bgc={currentBgc} onSelectGene={selectGeneAndShow} />

      {/* Inspection Tabs Navigation */}
      <div
        role="tablist"
        aria-label="BGC inspection tabs"
        className="flex items-center gap-2 border-b border-slate-200 dark:border-slate-800 pb-1 overflow-x-auto"
      >
        {tabs.map((tab) => {
          const Icon = tab.icon;
          const isActive = shownTab === tab.id;

          return (
            <button
              type="button"
              role="tab"
              aria-selected={isActive}
              key={tab.id}
              onClick={() => setActiveTab(tab.id)}
              onFocus={revealFocused}
              className={`flex items-center gap-2 px-4 py-2 rounded-t-xl text-xs sm:text-sm font-semibold transition-all whitespace-nowrap scroll-m-1.5 cursor-pointer focus:outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:-outline-offset-2 ${
                isActive
                  ? 'bg-white dark:bg-dark-850 text-cyan-700 dark:text-cyan-300 border-t-2 border-t-cyan-700 dark:border-t-cyan-500 border-x border-slate-200 dark:border-slate-800 shadow-sm'
                  : 'text-slate-600 dark:text-slate-400 hover:text-slate-900 dark:hover:text-slate-200 hover:bg-slate-100 dark:hover:bg-dark-900'
              } ${tab.highlight ? 'text-amber-700 dark:text-amber-400' : ''}`}
            >
              <Icon className={`w-4 h-4 ${tab.highlight ? 'text-amber-700 dark:text-amber-400' : ''}`} />
              <span>{tab.label}</span>
              {tab.count !== undefined && (
                <span className="text-xs px-2 py-0.5 rounded-full bg-slate-100 dark:bg-dark-950 border border-slate-200 dark:border-slate-800 text-slate-600 dark:text-slate-400 font-mono">
                  {tab.count}
                </span>
              )}
            </button>
          );
        })}
      </div>

      {/* Active Tab Content */}
      <div>
        {shownTab === 'annotate' && (
          <BgcAnnotationPanel bgc={currentBgc} selectedGene={selectedGene} onSelectGene={setSelectedGene} />
        )}

        {shownTab === 'structure' && (
          <div className="space-y-6">
            <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
              <div className="lg:col-span-7">
                <ChemicalStructureViewer
                  prediction={currentBgc.structure_prediction}
                  bgcId={currentBgc.consolidated_id}
                />
              </div>
              <div className="lg:col-span-5 space-y-6">
                <BgcMapScorecard
                  score={currentBgc.structure_prediction?.bgc_map_match_score}
                  bgcId={currentBgc.consolidated_id}
                  withheldReason={withheldReason(currentBgc.structure_prediction, 'bgc_map')}
                  noEngine={noEngine}
                />
                {currentBgc.structure_prediction && (
                  <RippPrecursorViewer prediction={currentBgc.structure_prediction} />
                )}
              </div>
            </div>

            {/* T236: the cores and their routes and reasons, the analog hit and antiSMASH's core structure (a route-bearing record only) */}
            <ChemicalStructureRoutingPanel key={currentBgc.consolidated_id} prediction={currentBgc.structure_prediction} />

            {currentBgc.structure_prediction?.predicted_monomer_sequence && (
              <AssemblyRibbon
                monomers={currentBgc.structure_prediction.predicted_monomer_sequence}
                domains={currentBgc.structure_prediction.a_domains || []}
                selectedDomainId={selectedDomainId}
                onSelectDomain={selectDomain}
                noEngine={noEngine}
                firstDrawable={firstDrawable}
              />
            )}

            {currentBgc.structure_prediction?.a_domains && (
              <CatalyticDomainTable
                domains={currentBgc.structure_prediction.a_domains}
                selectedDomainId={selectedDomainId}
                onSelectDomain={selectDomain}
                noEngine={noEngine}
                firstDrawable={firstDrawable}
              />
            )}
          </div>
        )}

        {shownTab === 'classification' && (
          <div className="space-y-6">
            <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
              <div className="lg:col-span-7">
                <ChemotaxonomyTree
                  classification={currentBgc.chemical_classification}
                  consensusClass={currentBgc.consensus_class}
                />
              </div>
              <div className="lg:col-span-5">
                <BgcMacProbabilityBar
                  classification={currentBgc.chemical_classification}
                  consensusClass={currentBgc.consensus_class}
                />
              </div>
            </div>
            {/* CHAMOIS (T101, local, opt-in): ChemOnt classes from the genes, apart from ClassyFire's labels */}
            <ChamoisClassesCard classification={currentBgc.chemical_classification} />
          </div>
        )}

        {shownTab === 'bioactivity' && (
          <div className="space-y-6">
            <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
              <div className="lg:col-span-5">
                <BioactivityRadar
                  bioactivity={currentBgc.bioactivity_properties}
                  bgcId={currentBgc.consolidated_id}
                />
              </div>
              <div className="lg:col-span-7 space-y-6">
                <PhysicochemicalMetrics bioactivity={currentBgc.bioactivity_properties} />
                <LipinskiAuditCard bioactivity={currentBgc.bioactivity_properties} />
                <MechanismTargetChips bioactivity={currentBgc.bioactivity_properties} />
              </div>
            </div>
            <DeepPkProfileCard bioactivity={currentBgc.bioactivity_properties} />
          </div>
        )}

        {shownTab === 'genes' && (
          <GeneFeatureTable
            bgc={currentBgc}
            selectedGene={selectedGene}
            onSelectGene={setSelectedGene}
            onShowAnnotation={showGeneAnnotation}
          />
        )}

        {shownTab === 'mobilome' && <MobilomeDeepDive bgc={currentBgc} onSelectGene={selectGeneAndShow} />}

        {shownTab === 'consensus' && <ToolConsensusMatrix bgc={currentBgc} />}

        {shownTab === 'synteny' && <SyntenyTab bgc={currentBgc} />}
      </div>
    </div>
  );
};
