import React from 'react';
import { type LucideIcon, Dna, Home, TableProperties, Network, Activity, ArrowLeft, ChevronRight, Sun, Moon } from 'lucide-react';
import { useBgcData } from '../../context/BgcDataContext';
import { useTheme } from '../../context/ThemeContext';
import { getPipelineStatus } from '../../services/api';
import { revealFocused, revealInStrip } from '../../utils/focusScroll';
import { useHeightVariable } from '../../utils/useHeightVariable';
import { useBarTightness } from '../../utils/useBarTightness';
import { hasGenePrediction } from '../../utils/genePrediction';
import { backLink, backLinkName, buildTrail, sampleGroups, sampleStepName, clusterStepName } from '../../utils/contextBar';
import { recallPlace } from '../../utils/lastPlace';
import { bgcLinkProps, getLinkedSample, pageLinkProps } from '../../utils/openBgc';
import { sampleDisplayFields } from '../../utils/sampleKey';
import { sampleKind } from '../../utils/sampleKind';
import { parseLegacyRoute, stripTabOfPlace } from '../../utils/sampleViews';
import { GENE_PREDICTION, stepLabel, stepsWithPages } from '../../utils/steps';
import { TAB_OF_CLUSTER_VIEW, parseViewRoute, wholeSampleRoute, wholeSampleViewOfStep } from '../../utils/viewRoute';
import { ClusterPicker } from './ClusterPicker';
import { Stepper } from './Picker';
import type { StepLink } from './Picker';
import { SamplePicker } from './SamplePicker';

interface NavbarProps {
  currentRoute: string;
}

/** The mark of the wordmark: three shapes, as the approved mock-ups draw it (`docs/redesign/mockups/`). */
const BrandMark: React.FC = () => (
  <svg width="22" height="22" viewBox="0 0 22 22" aria-hidden="true" className="block shrink-0">
    <path d="M1 5h7l3 3-3 3H1z" fill="#0e7490" />
    <path d="M21 11h-7l-3 3 3 3h7z" fill="#6366f1" />
    <path d="M13 5h5l2 3-2 3h-5z" fill="#94a3b8" />
  </svg>
);

/** The level separator of the path: decorative, the controls and their names say the levels. */
const Crumb: React.FC = () => <ChevronRight className="h-3 w-3 shrink-0 text-slate-600 dark:text-slate-400" aria-hidden="true" />;

const BAR_LINK_CLASS =
  'inline-flex min-h-7 items-center rounded-md px-2 py-1 text-xs font-medium whitespace-nowrap no-underline cursor-pointer focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:outline-none';

export const Navbar: React.FC<NavbarProps> = ({ currentRoute }) => {
  const { report, selectedBgcId, servedSampleId, availableSamples, resultsFolders } = useBgcData();
  // The strip's links are built for the sample the page shows (`App.tsx` tells `utils/openBgc.ts` which: the address's, else the one the app holds) and its current tab is the place
  // the address names (T795). TEMPORARY: the strip is replaced by the view menu (T797).
  const sample = getLinkedSample();
  const place = parseViewRoute(currentRoute);
  const { theme, toggleTheme } = useTheme();
  const [isJobExecuting, setIsJobExecuting] = React.useState<boolean>(false);
  const headerRef = React.useRef<HTMLElement>(null);
  const barRef = React.useRef<HTMLDivElement>(null);
  const trailRef = React.useRef<HTMLElement>(null);
  const stripRef = React.useRef<HTMLElement>(null);
  // Every tab of the strip and every control of the bar that opens a page is a real link (T794) and a plain click on it opens its page at the top (T734,
  // `utils/openBgc.ts`: the one place the window is scrolled); the theme switch and the two pickers' buttons are the controls that stay buttons.

  // The header's height (it changes with the width, the wrapped rows and the running-job item) is the page's `scroll-padding-top` (index.css) while the header is sticky: a control
  // that takes the keyboard focus is scrolled to just below it, never under it (T170).
  useHeightVariable(headerRef, '--header-height');
  // The wordmark gives way when the path of the bar is squeezed (T796): a measurement of the bar, written as its `data-tight` attribute.
  useBarTightness(barRef, trailRef);

  React.useEffect(() => {
    let isMounted = true;
    const checkStatus = async () => {
      try {
        const res = await getPipelineStatus();
        if (isMounted) {
          setIsJobExecuting(res.job?.status === 'running');
        }
      } catch {
        if (isMounted) setIsJobExecuting(false);
      }
    };
    checkStatus();
    const timer = setInterval(checkStatus, 2500);
    return () => {
      isMounted = false;
      clearInterval(timer);
    };
  }, []);

  /**
   * True when a completed run is loaded: one with BGC data, or one in which no tool called a BGC
   * (it still has a sample id). Each page then says what it has for that dataset (T140), so the
   * links stay; without them a zero-BGC dataset left only "Home" in the navigation.
   */
  const hasActiveRun = (Array.isArray(report.bgcs) && report.bgcs.length > 0) || !!report.sample_id;

  // ---- the context bar: one control for each level of the place the address names (T796, `utils/contextBar.ts`) -------------------------------------------------------------
  const groups = React.useMemo(() => sampleGroups(availableSamples, resultsFolders), [availableSamples, resultsFolders]);
  const askedSample = place !== null ? place.sample : '';
  const held = askedSample !== '' && servedSampleId === askedSample;
  const trail = React.useMemo(() => {
    if (place === null) return null;
    return buildTrail({
      place: { sample: place.sample, cluster: place.cluster, view: place.view },
      groups,
      held: held ? { kind: sampleKind(report), bgcs: report.bgcs ?? [], ...sampleDisplayFields(report) } : null,
    });
  }, [place?.sample, place?.cluster, place?.view, groups, held, report]);
  // A page that names no sample (Home, About, How to Use, the rules, Progress) has the bar alone and, when results were open in this browser tab, one link back to them (`proposal.md` §6.9).
  const back = place === null && parseLegacyRoute(currentRoute) === null ? backLink(recallPlace(sessionStorage)) : null;

  const stepOf = (link: StepLink['link'], name: string): StepLink => ({ link, name });

  // ---- the strip -----------------------------------------------------------------------------------------------------------------------------------------------------------
  // Always-visible home item
  const homeItem = { id: 'home', label: 'Home', icon: Home, path: '#/' };

  // The step pages — visible only when a run is loaded. Ids, labels and routes are the catalogue's (utils/steps.ts, T253): the five
  // steps, since BGC Annotate has a page (T351), and a step the catalogue gives no page would have no tab. A step tab carries NO icon
  // (T303, decision 42): its label already opens with the badge that names the step (`stepLabel`), and the icon and its gap were
  // 20 px of a strip that the longer five-step labels had made scroll at 1366 and 1440 px. With the fifth tab the strip is about
  // 1,321 px wide in its 1,214 px box and scrolls sideways at every desktop width: the user's decision of 2026-10-22 (board
  // decision 50) is to accept that, not to drop the other icons or tighten the gaps. What keeps every tab reachable is T180's
  // `revealFocused` and `scroll-m-1.5` on each tab, and the current page's tab being brought into the strip (below).
  // Opt-in Gene Prediction (T553) has a tab only for a dataset that records it: most runs do not ask for it, and the strip scrolls already. The
  // page itself (`#/gene-prediction`) answers for a dataset that holds no Gene Prediction record.
  const hasStepZero = hasGenePrediction(report);
  const runSample = sample ?? '';
  const dashboardItems = stepsWithPages()
    .filter((step) => step.id !== GENE_PREDICTION || hasStepZero)
    .map((step) => ({
      id: step.id as string,
      label: stepLabel(step.id),
      path: wholeSampleRoute(runSample, wholeSampleViewOfStep(step.id)),
    }));

  // Additional page items — visible only when a run is loaded
  const additionalItems = [
    { id: 'explorer', label: 'BGC Explorer', icon: TableProperties, path: wholeSampleRoute(runSample, 'clusters') },
    // With a selected cluster the tab links to its page (`utils/openBgc.ts`, T456), from the top like every tab of the strip (T734); with none it links
    // to the old address of the visualizer, which `utils/sampleViews.ts` sends to the dashboard.
    {
      id: 'visualizer',
      label: 'BGC Visualizer',
      icon: Dna,
      path: '#/visualizer',
      bgcId: selectedBgcId ?? undefined,
    },
    { id: 'network', label: 'GCF Network', icon: Network, path: wholeSampleRoute(runSample, 'gcf-network') },
  ];

  const isPipelineActive = currentRoute === '#/pipeline';
  const isHelpActive = currentRoute === '#/help';

  const currentTab = place !== null && place.view !== null ? stripTabOfPlace({ cluster: place.cluster, view: place.view, query: place.query }) : null;
  const getIsActive = (id: string): boolean => {
    if (id === 'home') return currentRoute === '#/' || currentRoute === '';
    return currentTab === id;
  };

  // The strip scrolls sideways at every width now (the fifth step tab), and Chrome does not scroll a tab the page makes current into
  // view: on `#/bgc-annotate` at 320 px, or `#/gcf-network` at 390 px, the current tab would start out of sight (T351). Whenever the
  // current tab CHANGES (a page of another tab opens, or the run loads and its tabs appear) the strip scrolls itself, and nothing else,
  // to the tab with `aria-current`; moving between the clusters of the BGC page leaves the current tab as it is, so a strip the person
  // has scrolled is not moved back.
  const activeTabId = [homeItem, ...dashboardItems, ...additionalItems].find((item) => getIsActive(item.id))?.id ?? null;
  React.useLayoutEffect(() => {
    const strip = stripRef.current;
    const current = strip?.querySelector<HTMLElement>('[aria-current="page"]');
    if (strip && current) revealInStrip(strip, current);
  }, [activeTabId, hasActiveRun]);

  // A tab's icon is optional: the four step tabs have none (T303). Every tab of the strip takes `px-2` (8 px a side).
  const renderNavLink = (item: { id: string; label: string; icon?: LucideIcon; path: string; bgcId?: string }, extraClass = '') => {
    const Icon = item.icon;
    const isActive = getIsActive(item.id);
    const link = item.bgcId ? bgcLinkProps(item.bgcId, undefined, { from: 'strip' }) : pageLinkProps(item.path);
    return (
      <a
        key={item.id}
        {...link}
        onFocus={revealFocused}
        className={`flex items-center gap-1.5 px-2 py-1.5 rounded-lg text-nav font-bold transition-all whitespace-nowrap cursor-pointer scroll-m-1.5 focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:ring-offset-2 dark:focus-visible:ring-offset-dark-900 focus-visible:outline-none ${extraClass} ${
          isActive
            ? 'bg-cyan-600 text-slate-950 dark:bg-cyan-400 dark:text-slate-950 shadow-md shadow-cyan-500/25 border border-cyan-700 dark:border-cyan-400'
            : 'text-slate-700 dark:text-slate-300 hover:text-slate-950 dark:hover:text-white hover:bg-slate-200/70 dark:hover:bg-dark-800'
        }`}
        aria-current={isActive ? 'page' : undefined}
      >
        {Icon && <Icon className={`w-3.5 h-3.5 ${isActive ? 'text-slate-950' : 'text-slate-600 dark:text-slate-400'}`} aria-hidden="true" />}
        <span>{item.label}</span>
      </a>
    );
  };

  return (
    <header
      ref={headerRef}
      className="sticky top-0 z-40 w-full border-b border-slate-200 bg-white dark:border-slate-800 dark:bg-dark-900 max-[1099px]:relative [@media(max-height:500px)]:relative"
    >
      {/* THE CONTEXT BAR: the wordmark, the sample, the scope, the cluster, the running job and the application's own pages (T796). It is the first row of the header on every page. */}
      <div className="border-b border-slate-200 dark:border-slate-800">
        <div ref={barRef} className="ctx-bar relative mx-auto max-w-7xl px-4 sm:px-6 lg:px-8">
          <a
            {...pageLinkProps('#/')}
            className="ctx-brand flex shrink-0 items-center gap-2 rounded-md p-1 text-sm font-semibold whitespace-nowrap text-slate-900 no-underline dark:text-slate-100 focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:outline-none"
            aria-label="FunSuite-BGC-NP: Home, start a job or open results"
          >
            <BrandMark />
            <span className="ctx-wordmark">FunSuite-BGC-NP</span>
          </a>

          {(trail !== null || back !== null) && <span className="ctx-sep h-6 w-px shrink-0 bg-slate-300 dark:bg-slate-700" aria-hidden="true" />}

          {trail !== null && (
            <nav ref={trailRef} className="ctx-trail" aria-label={trail.showClusterPicker || trail.unofferedCurrent !== null ? 'Sample and cluster' : 'Sample and scope'}>
              <SamplePicker current={trail.sample} groups={groups} />
              {trail.sampleSteps !== null && (
                <Stepper
                  previous={stepOf(
                    trail.sampleSteps.previous === null ? null : pageLinkProps(wholeSampleRoute(trail.sampleSteps.previous.key, 'dashboard')),
                    sampleStepName('previous', trail.sampleSteps.previous),
                  )}
                  next={stepOf(
                    trail.sampleSteps.next === null ? null : pageLinkProps(wholeSampleRoute(trail.sampleSteps.next.key, 'dashboard')),
                    sampleStepName('next', trail.sampleSteps.next),
                  )}
                />
              )}
              {trail.scope !== null && (
                <>
                  <Crumb />
                  {trail.scope.link !== null ? (
                    <a
                      {...pageLinkProps(trail.scope.link)}
                      className={`${BAR_LINK_CLASS} text-slate-700 hover:bg-slate-100 hover:text-slate-950 dark:text-slate-300 dark:hover:bg-dark-800 dark:hover:text-white`}
                    >
                      {trail.scope.words}
                    </a>
                  ) : (
                    <span aria-current="true" className="inline-flex min-h-7 items-center whitespace-nowrap px-2 py-1 text-xs font-bold text-slate-900 shadow-[inset_0_-2px_0_0_theme(colors.cyan.700)] dark:text-slate-100 dark:shadow-[inset_0_-2px_0_0_theme(colors.cyan.400)]">
                      {trail.scope.words}
                    </span>
                  )}
                </>
              )}
              {trail.scope !== null && trail.showClusterPicker && (
                <>
                  <Crumb />
                  <ClusterPicker sample={trail.sample.key} entries={trail.clusters} current={trail.current} view={trail.view} />
                  {trail.clusterSteps !== null && trail.current !== null && (
                    <Stepper
                      previous={stepOf(
                        trail.clusterSteps.previous === null ? null : bgcLinkProps(trail.clusterSteps.previous.id, TAB_OF_CLUSTER_VIEW[trail.view], { sample: trail.sample.key }),
                        clusterStepName('previous', trail.clusterSteps.previous),
                      )}
                      next={stepOf(
                        trail.clusterSteps.next === null ? null : bgcLinkProps(trail.clusterSteps.next.id, TAB_OF_CLUSTER_VIEW[trail.view], { sample: trail.sample.key }),
                        clusterStepName('next', trail.clusterSteps.next),
                      )}
                    />
                  )}
                </>
              )}
              {trail.unofferedCurrent !== null && (
                <>
                  <Crumb />
                  <span aria-current="true" className="inline-flex min-h-7 min-w-0 items-center px-2 py-1 font-mono text-xs font-bold text-slate-900 [overflow-wrap:anywhere] dark:text-slate-100">
                    {trail.unofferedCurrent}
                  </span>
                </>
              )}
            </nav>
          )}

          {back !== null && (
            <a
              {...pageLinkProps(back.href)}
              aria-label={backLinkName(back)}
              className="ctx-back inline-flex min-w-0 items-center gap-2 rounded-md px-2 py-1.5 text-xs font-semibold text-cyan-700 no-underline dark:text-cyan-400 focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:outline-none"
            >
              <ArrowLeft className="h-3 w-3 shrink-0" aria-hidden="true" />
              <span className="min-w-0 truncate">
                Back to {back.cluster !== null && <><span className="font-mono">{back.cluster}</span> · </>}
                {back.view}
                <span className="font-normal text-slate-600 dark:text-slate-400"> in <span className="font-mono">{back.sample}</span></span>
              </span>
            </a>
          )}

          <span className="ctx-spacer min-w-0 flex-1" aria-hidden="true" />

          {isJobExecuting && (
            <a
              {...pageLinkProps('#/progress')}
              className="ctx-job inline-flex h-7 shrink-0 items-center gap-1.5 rounded-md border border-cyan-700 bg-cyan-100 px-2.5 text-xs font-bold whitespace-nowrap text-cyan-900 no-underline running-halo hover:bg-cyan-200 dark:border-cyan-400 dark:bg-cyan-950/80 dark:text-cyan-300 dark:hover:bg-cyan-900/80 cursor-pointer focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:outline-none"
              title="Pipeline is currently executing — click to view live telemetry"
              aria-label="Executing Steps: the pipeline is running, open the live progress"
            >
              <Activity className="h-3.5 w-3.5 shrink-0 text-cyan-700 dark:text-cyan-400" aria-hidden="true" />
              <span className="ctx-job-label">Executing Steps</span>
            </a>
          )}

          <nav aria-label="Application" className="flex shrink-0 items-center gap-1">
            {/* From 1280 to 1535 px the page says "About" alone; from 1536 px, and always for a screen reader, it is the whole name (`proposal.md` decision 2). */}
            <a
              {...pageLinkProps('#/pipeline')}
              className={`${BAR_LINK_CLASS} ${
                isPipelineActive
                  ? 'font-bold text-slate-900 shadow-[inset_0_-2px_0_0_theme(colors.cyan.700)] dark:text-slate-100 dark:shadow-[inset_0_-2px_0_0_theme(colors.cyan.400)]'
                  : 'text-slate-700 hover:bg-slate-100 hover:text-slate-950 dark:text-slate-300 dark:hover:bg-dark-800 dark:hover:text-white'
              }`}
              aria-label="About FunSuite-BGC-NP"
              aria-current={isPipelineActive ? 'page' : undefined}
            >
              <span className="2xl:hidden">About</span>
              <span className="hidden 2xl:inline">About FunSuite-BGC-NP</span>
            </a>
            <a
              {...pageLinkProps('#/help')}
              className={`${BAR_LINK_CLASS} ${
                isHelpActive
                  ? 'font-bold text-slate-900 shadow-[inset_0_-2px_0_0_theme(colors.cyan.700)] dark:text-slate-100 dark:shadow-[inset_0_-2px_0_0_theme(colors.cyan.400)]'
                  : 'text-slate-700 hover:bg-slate-100 hover:text-slate-950 dark:text-slate-300 dark:hover:bg-dark-800 dark:hover:text-white'
              }`}
              aria-current={isHelpActive ? 'page' : undefined}
            >
              How to Use
            </a>
            <button
              type="button"
              onClick={toggleTheme}
              className="flex h-8 w-8 shrink-0 items-center justify-center rounded-md border border-slate-500 bg-white text-slate-700 cursor-pointer hover:bg-slate-100 hover:text-amber-700 dark:border-slate-400 dark:bg-dark-900 dark:text-slate-300 dark:hover:bg-dark-800 dark:hover:text-amber-400 focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:outline-none"
              title={theme === 'dark' ? 'Switch to Light Mode' : 'Switch to Dark Mode'}
              aria-label={theme === 'dark' ? 'Switch to Light Mode' : 'Switch to Dark Mode'}
            >
              {theme === 'dark' ? (
                <Sun className="h-4 w-4 text-amber-700 dark:text-amber-400" aria-hidden="true" />
              ) : (
                <Moon className="h-4 w-4 text-indigo-600 dark:text-indigo-400" aria-hidden="true" />
              )}
            </button>
          </nav>
        </div>
      </div>

      {/* THE STRIP: TEMPORARY, replaced by the view menu (T797). It keeps today's pages reachable until the dashboards and the lists exist. */}
      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-1 md:py-2">
        <nav ref={stripRef} aria-label="Main Pipeline Navigation" className="flex items-center gap-1 overflow-x-auto bg-slate-100 dark:bg-dark-900/90 p-1 rounded-xl border border-slate-200/80 dark:border-slate-800/80">
          {/* Home — always visible */}
          {renderNavLink(homeItem)}

          {/* Dashboard steps — visible only when a run is loaded */}
          {hasActiveRun && runSample !== '' && (
            <>
              <div className="w-px h-5 bg-slate-300 dark:bg-slate-700 mx-0.5 shrink-0" aria-hidden="true" />
              {dashboardItems.map((item) => renderNavLink(item))}
            </>
          )}

          {/* Additional pages — visible only when a run is loaded */}
          {hasActiveRun && runSample !== '' && (
            <>
              <div className="w-px h-5 bg-slate-300 dark:bg-slate-700 mx-0.5 shrink-0" aria-hidden="true" />
              {additionalItems.map((item) => renderNavLink(item))}
            </>
          )}
        </nav>
      </div>
    </header>
  );
};
