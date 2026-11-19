import React, { useState, useEffect } from 'react';
import { useBgcData } from '../context/BgcDataContext';
import { ADomainFeature, GeneFeature } from '../types/bgc';
import { NoBgcNotice } from '../components/common/NoBgcNotice';
import { ClusterHeading } from '../components/visualizer/ClusterHeading';
import { ClusterTrack } from '../components/visualizer/ClusterTrack';
import { CassisBoundariesCard } from '../components/inspector/CassisBoundariesCard';
import { StarshipMachineryTab } from '../components/inspector/StarshipMachineryTab';
import { ToolConsensusMatrix } from '../components/inspector/ToolConsensusMatrix';
import { SyntenyTab } from '../components/inspector/SyntenyTab';
import { ChemicalStructureTab } from '../components/structure/ChemicalStructureTab';
import { ClassificationTab } from '../components/classification/ClassificationTab';
import { BioactivityTab } from '../components/bioactivity/BioactivityTab';
import { BgcAnnotationPanel } from '../components/annotation/BgcAnnotationPanel';
import { selectionForRoute } from '../utils/bgcRoute';
import type { BgcTabId } from '../utils/bgcRoute';
import { bgcLinkProps, bgcOpener, viewLinkProps } from '../utils/openBgc';
import { CLUSTER_VIEW_OF_TAB, routeWithQuery } from '../utils/viewRoute';
import { useSelectedGene } from '../utils/useSelectedGene';
import { viewTitle } from '../utils/viewMenu';

interface VisualizerPageProps {
  /** The cluster the address names (`#/s/<sample>/<cluster>/<view>`, `utils/viewRoute.ts`, T795). */
  bgcId?: string;
  /** The view of the cluster the address names, as the tab it was (`utils/viewRoute.ts` `TAB_OF_CLUSTER_VIEW`); absent: BGC Mining's. A click on another view changes the address. */
  tab?: BgcTabId | null;
  navigate: (route: string) => void;
  /** The id the app names the top heading of a place by (`App.tsx`): this page draws its own visible one, the cluster's id, and the app draws none (T798). */
  headingId: string;
}

// The view shown is the address's, as the tab id it was (`utils/bgcRoute.ts` `BGC_TAB_IDS`, `utils/viewRoute.ts` `TAB_OF_CLUSTER_VIEW`); the views and their links are the view menu's (T797,
// `components/layout/ViewMenu.tsx`), in the second row of the header, and this page draws the content of the one the address names.
type TabId = BgcTabId;

export const VisualizerPage: React.FC<VisualizerPageProps> = ({ bgcId, tab: routeTab = null, navigate, headingId }) => {
  const { report, selectedBgc, setSelectedBgcId } = useBgcData();

  const bgcs = report.bgcs || [];
  const currentBgc = (bgcId && bgcs.find((b) => b.consolidated_id === bgcId)) || selectedBgc || bgcs[0];

  // The address decides the selection (T739): when the route changes, and when the dataset does (a reload of a cluster's address renders this page before
  // the dataset arrives, and the dataset's loader then selects its first cluster, which a link that names no cluster would open).
  useEffect(() => {
    const wanted = selectionForRoute(bgcId, (report.bgcs || []).map((b) => b.consolidated_id), selectedBgc?.consolidated_id);
    if (wanted !== null) setSelectedBgcId(wanted);
  }, [bgcId, report.bgcs]);

  // The view shown is the address's (T795): a click on another view changes the address, and a reload, Back and Forward restore it. The page opens on BGC Mining's
  // view when the address names none.
  const shownTab: TabId = routeTab ?? 'consensus';
  // The gene whose evidence is open is the address's `gene` (T799): chosen on the track or in BGC Annotate's table, kept by a reload and a copied link, and dropped by a link to another cluster.
  const [selectedGene, setSelectedGene] = useSelectedGene(currentBgc?.genes ?? []);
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

  // The track's Left / Right keys go to the other cluster's address in the view the person is on, and leave the window where it is: they are on this page
  // already and read the next cluster in the same place (`bgcLanding`, utils/openBgc.ts, T456). The links that do the same are in the context bar (T796:
  // Prev and Next of the clusters); the keys have no address, so they call the opener.
  const openBgc = bgcOpener(navigate, setSelectedBgcId);
  const handlePrev = () => {
    if (prevBgc) openBgc(prevBgc.consolidated_id, shownTab);
  };

  const handleNext = () => {
    if (nextBgc) openBgc(nextBgc.consolidated_id, shownTab);
  };

  // A gene picked on the track, or by the Starship Machinery tab's first-gene link, is the page's one gene selection (T193): it opens on
  // BGC Annotate's view, which holds the gene table and the open gene's evidence (T629: the former gene-features tab is merged into it).
  // (From another view the gene is part of the address of BGC Annotate's view, a place of its own: one history entry; there the choice replaces the entry it came from.)
  const selectGeneAndShow = (gene: GeneFeature) => {
    if (shownTab !== 'annotate') navigate(routeWithQuery(bgcLinkProps(currentBgc.consolidated_id, 'annotate').href, { gene: gene.locus_tag }));
    else setSelectedGene(gene);
  };

  return (
    <div className="space-y-3">
      {/* The cluster's id, class, tier, place and gene count are said once, here (T798: the page's one top heading; the context bar says the sample, the cluster picker its place among the clusters);
          the track's card no longer repeats them. The context bar's Prev and Next step, and so do the track's Left / Right keys while the focus is in the full track. */}
      <ClusterHeading bgc={currentBgc} headingId={headingId} />

      {/* A one-row gene strip, or the full three-track figure when the person asks (components/visualizer/ClusterTrack) */}
      <ClusterTrack bgc={currentBgc} selectedGene={selectedGene} onSelectGene={selectGeneAndShow} onPrevBgc={handlePrev} onNextBgc={handleNext} />

      {/* The title of the view the address names, then its content; the views themselves are the header's view menu (T797) */}
      <section aria-labelledby="cluster-view-title" className="space-y-2 pt-2">
        <h2 id="cluster-view-title" className="text-sm font-semibold text-slate-900 dark:text-slate-100">
          {viewTitle(CLUSTER_VIEW_OF_TAB[shownTab])}
        </h2>
        <div>
          {shownTab === 'consensus' && (
            <div className="space-y-6">
              <ToolConsensusMatrix bgc={currentBgc} />
              {/* T318: the CASSIS predictions of the BGC's borders, of both implementations; they belong to BGC Mining (T798); drawn only when the BGC has the list, collapsed until opened */}
              <CassisBoundariesCard key={currentBgc.consolidated_id} bgc={currentBgc} onSelectGene={selectGeneAndShow} />
            </div>
          )}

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

          {/* A genome's cluster only: a Starship's machinery is on its dashboard, and the address of this view for a Starship opens the dashboard (`decideRoute`, T797) */}
          {shownTab === 'mobilome' && <StarshipMachineryTab bgc={currentBgc} onSelectGene={selectGeneAndShow} />}

          {shownTab === 'synteny' && <SyntenyTab bgc={currentBgc} />}
        </div>
      </section>
    </div>
  );
};
