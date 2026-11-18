import React, { useState, useEffect, useLayoutEffect, useRef } from 'react';
import {
  ChevronLeft,
  ChevronRight,
  Rocket,
  Layers,
  Award,
  ArrowLeft,
  Atom,
  Compass,
  Shield,
  Activity,
  ClipboardList,
} from 'lucide-react';
import { useBgcData } from '../context/BgcDataContext';
import { ADomainFeature, GeneFeature } from '../types/bgc';
import { knownClusterHit } from '../utils/knownCluster';
import { OrganismPanel } from '../components/common/OrganismPanel';
import { NoBgcNotice } from '../components/common/NoBgcNotice';
import { GenomicTrackCanvas } from '../components/visualizer/GenomicTrackCanvas';
import { CassisBoundariesCard } from '../components/inspector/CassisBoundariesCard';
import { StarshipMachineryTab } from '../components/inspector/StarshipMachineryTab';
import { ToolConsensusMatrix } from '../components/inspector/ToolConsensusMatrix';
import { SyntenyTab } from '../components/inspector/SyntenyTab';
import { ChemicalStructureTab } from '../components/structure/ChemicalStructureTab';
import { ClassificationTab } from '../components/classification/ClassificationTab';
import { BioactivityTab } from '../components/bioactivity/BioactivityTab';
import { BGC_ANNOTATE, BGC_MINING, BIOACTIVITY_PROPERTIES, CHEMICAL_CLASSIFICATION, CHEMICAL_STRUCTURE, stepLabel } from '../utils/steps';
import { BgcAnnotationPanel } from '../components/annotation/BgcAnnotationPanel';
import { hasStructure } from '../utils/structureRoute';
import { revealFocused, revealInStrip } from '../utils/focusScroll';
import { selectionForRoute } from '../utils/bgcRoute';
import type { BgcTabId } from '../utils/bgcRoute';
import { bgcLinkProps, bgcOpener, viewLinkProps } from '../utils/openBgc';
import { SplitFromNote } from '../components/common/SplitFromNote';
import { WholeSequenceNote } from '../components/common/WholeSequenceNote';

interface VisualizerPageProps {
  /** The cluster the address names (`#/s/<sample>/<cluster>/<view>`, `utils/viewRoute.ts`, T795). */
  bgcId?: string;
  /** The view of the cluster the address names, as the tab it was (`utils/viewRoute.ts` `TAB_OF_CLUSTER_VIEW`); absent: BGC Mining's. A click on another view changes the address. */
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

  // The address decides the selection (T739): when the route changes, and when the dataset does (a reload of a cluster's address renders this page before
  // the dataset arrives, and the dataset's loader then selects its first cluster, which the navigation strip's BGC Visualizer tab would open).
  useEffect(() => {
    const wanted = selectionForRoute(bgcId, (report.bgcs || []).map((b) => b.consolidated_id), selectedBgc?.consolidated_id);
    if (wanted !== null) setSelectedBgcId(wanted);
  }, [bgcId, report.bgcs]);

  // The view shown is the address's (T795): a click on another view changes the address, and a reload, Back and Forward restore it. The page opens on BGC Mining's
  // view when the address names none.
  const shownTab: TabId = routeTab ?? 'consensus';
  // The view the address names is brought into its strip when it changes (T795): a reload or a link opens the page on a view the strip may have scrolled out of sight at a narrow width
  // (the strip's own `scrollLeft` moves, never the page).
  const viewStripRef = useRef<HTMLElement>(null);
  useLayoutEffect(() => {
    const strip = viewStripRef.current;
    const current = strip?.querySelector<HTMLElement>('[aria-current="page"]');
    if (strip && current) revealInStrip(strip, current);
  }, [shownTab, currentBgc?.consolidated_id]);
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
        <NoBgcNotice nothingTo="show here" />
      </div>
    );
  }

  if (!currentBgc) {
    return (
      <div className="py-20 text-center text-slate-500 dark:text-slate-400">
        <p>No biosynthetic gene cluster selected.</p>
        <a
          {...viewLinkProps('clusters')}
          className="mt-4 inline-block px-4 py-2 rounded-xl bg-cyan-700 hover:bg-cyan-800 text-white text-xs sm:text-sm font-semibold cursor-pointer focus:outline-none focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:ring-offset-2 dark:focus-visible:ring-offset-dark-900"
        >
          Return to BGC Explorer
        </a>
      </div>
    );
  }

  const currentIndex = bgcs.findIndex((b) => b.consolidated_id === currentBgc.consolidated_id);
  const prevBgc = currentIndex > 0 ? bgcs[currentIndex - 1] : null;
  const nextBgc = currentIndex < bgcs.length - 1 ? bgcs[currentIndex + 1] : null;

  // Prev / Next BGC (the two links and the track's Left / Right keys) go to the other cluster's address in the view the person is on, and leave the
  // window where it is: they are on this page already and read the next cluster in the same place (`bgcLanding`, utils/openBgc.ts, T456). The links
  // are real `<a href>` (T794); the keys, which have no address, call the opener.
  const openBgc = bgcOpener(navigate, setSelectedBgcId);
  const handlePrev = () => {
    if (prevBgc) openBgc(prevBgc.consolidated_id, shownTab);
  };

  const handleNext = () => {
    if (nextBgc) openBgc(nextBgc.consolidated_id, shownTab);
  };

  // A gene picked on the track, or by the Starship Machinery tab's first-gene link, is the page's one gene selection (T193): it opens on
  // BGC Annotate's view, which holds the gene table and the open gene's evidence (T629: the former gene-features tab is merged into it).
  const selectGeneAndShow = (gene: GeneFeature) => {
    setSelectedGene(gene);
    if (shownTab !== 'annotate') navigate(bgcLinkProps(currentBgc.consolidated_id, 'annotate').href);
  };

  // T231: the Chemical Structure tab is marked when the Chemical Structure step holds a structure for the cluster (an Assembled record with a SMILES); a Partial
  // record is not "Tier A" any more, it holds building blocks only.
  const structureHeld = hasStructure(currentBgc.structure_prediction);
  const qed = currentBgc.bioactivity_properties?.qed;
  // T629 (board decision 73): the five steps in their order, then Starship Machinery and the MIBiG & FunBGCs synteny. The step labels are the
  // catalogue's (`stepLabel`), never typed here. `utils/bgcRoute.ts` `BGC_TAB_IDS` lists the same ids in the same order (bgcRoute.test.mjs).
  const tabs: TabItem[] = [
    {
      id: 'consensus',
      label: stepLabel(BGC_MINING),
      icon: Layers,
      count: currentBgc.tool_predictions.length,
    },
    {
      id: 'annotate',
      label: stepLabel(BGC_ANNOTATE),
      icon: ClipboardList,
      count: currentBgc.genes.length || undefined,
    },
    {
      id: 'structure',
      label: stepLabel(CHEMICAL_STRUCTURE),
      icon: Atom,
      // T430: a count of 0 is not drawn (a Partial or RiPP record has no A or AT domain; the tab says nothing for it)
      count: currentBgc.structure_prediction?.a_domains?.length || undefined,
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
      id: 'mobilome',
      label: 'Starship Machinery',
      icon: Rocket,
    },
    {
      id: 'synteny',
      label: 'MIBiG & FunBGCs Synteny',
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
          <a
            {...viewLinkProps('clusters')}
            className="p-1.5 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-dark-900 text-slate-700 dark:text-slate-300 hover:text-cyan-700 dark:hover:text-cyan-400 hover:border-cyan-500/40 transition-colors shadow-sm cursor-pointer focus:outline-none focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400"
            title="Back to Explorer"
            aria-label="Back to BGC Explorer"
          >
            <ArrowLeft className="w-4 h-4" />
          </a>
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
            <SplitFromNote bgc={currentBgc} />
            <WholeSequenceNote bgc={currentBgc} />
          </div>
        </div>

        {/* Previous / Next Cluster Switcher: never squeezed by a long id beside it (the id breaks instead). */}
        <div className="flex shrink-0 items-center gap-2 self-end sm:self-auto">
          {/* a link to the neighbour; with none (the first or the last cluster) the same element without an address, `aria-disabled`, which no key or click reaches */}
          <a
            {...(prevBgc ? bgcLinkProps(prevBgc.consolidated_id, shownTab) : { role: 'link', 'aria-disabled': true })}
            aria-label="Prev BGC: open the previous cluster"
            className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-dark-900 hover:bg-slate-50 dark:hover:bg-dark-850 text-slate-700 dark:text-slate-200 text-xs sm:text-sm font-medium aria-disabled:opacity-40 aria-disabled:cursor-not-allowed transition-colors shadow-sm cursor-pointer focus:outline-none focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400"
          >
            <ChevronLeft className="w-3.5 h-3.5" />
            <span>Prev BGC</span>
          </a>
          <a
            {...(nextBgc ? bgcLinkProps(nextBgc.consolidated_id, shownTab) : { role: 'link', 'aria-disabled': true })}
            aria-label="Next BGC"
            className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-dark-900 hover:bg-slate-50 dark:hover:bg-dark-850 text-slate-700 dark:text-slate-200 text-xs sm:text-sm font-medium aria-disabled:opacity-40 aria-disabled:cursor-not-allowed transition-colors shadow-sm cursor-pointer focus:outline-none focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400"
          >
            <span>Next BGC</span>
            <ChevronRight className="w-3.5 h-3.5" />
          </a>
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

      {/* The views of the cluster, each a link to its own address (T795): a click changes the address, so a reload, Back and Forward restore the view and a link can be copied */}
      <nav
        ref={viewStripRef}
        aria-label="Views of this cluster"
        className="flex items-center gap-2 border-b border-slate-200 dark:border-slate-800 pb-1 overflow-x-auto"
      >
        {tabs.map((tab) => {
          const Icon = tab.icon;
          const isActive = shownTab === tab.id;

          return (
            <a
              {...bgcLinkProps(currentBgc.consolidated_id, tab.id)}
              aria-current={isActive ? 'page' : undefined}
              key={tab.id}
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
            </a>
          );
        })}
      </nav>

      {/* Active Tab Content */}
      <div>
        {shownTab === 'consensus' && <ToolConsensusMatrix bgc={currentBgc} />}

        {shownTab === 'annotate' && (
          <BgcAnnotationPanel bgc={currentBgc} selectedGene={selectedGene} onSelectGene={setSelectedGene} />
        )}

        {/* T430: a card for a result, one list of the tools that gave this cluster nothing (components/structure/ChemicalStructureTab) */}
        {shownTab === 'structure' && (
          <ChemicalStructureTab bgc={currentBgc} selectedDomainId={selectedDomainId} onSelectDomain={selectDomain} />
        )}

        {shownTab === 'classification' && <ClassificationTab bgc={currentBgc} />}

        {/* T429: the Chemical Classification and Bioactivity & Properties tabs draw a card for a tool that answered and list every other tool
            with its state and the recorded reason (components/classification/ClassificationTab, components/bioactivity/BioactivityTab). */}
        {shownTab === 'bioactivity' && <BioactivityTab bgc={currentBgc} />}

        {shownTab === 'mobilome' && <StarshipMachineryTab bgc={currentBgc} onSelectGene={selectGeneAndShow} />}

        {shownTab === 'synteny' && <SyntenyTab bgc={currentBgc} />}
      </div>
    </div>
  );
};
