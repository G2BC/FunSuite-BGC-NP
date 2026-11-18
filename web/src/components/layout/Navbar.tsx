import React from 'react';
import { type LucideIcon, Dna, Home, TableProperties, Network, Activity, BookOpen, HelpCircle, Sun, Moon } from 'lucide-react';
import { useBgcData } from '../../context/BgcDataContext';
import { useTheme } from '../../context/ThemeContext';
import { getPipelineStatus } from '../../services/api';
import { revealFocused, revealInStrip } from '../../utils/focusScroll';
import { useHeightVariable } from '../../utils/useHeightVariable';
import { hasGenePrediction } from '../../utils/genePrediction';
import { bgcLinkProps, getLinkedSample, pageLinkProps } from '../../utils/openBgc';
import { stripTabOfPlace } from '../../utils/sampleViews';
import { GENE_PREDICTION, stepLabel, stepsWithPages } from '../../utils/steps';
import { parseViewRoute, wholeSampleRoute, wholeSampleViewOfStep } from '../../utils/viewRoute';

interface NavbarProps {
  currentRoute: string;
}

export const Navbar: React.FC<NavbarProps> = ({ currentRoute }) => {
  const { report, selectedBgcId } = useBgcData();
  // The strip's links are built for the sample the page shows (`App.tsx` tells `utils/openBgc.ts` which: the address's, else the one the app holds) and its current tab is the place
  // the address names (T795). TEMPORARY: the strip is replaced by the view menu (T797).
  const sample = getLinkedSample();
  const place = parseViewRoute(currentRoute);
  const { theme, toggleTheme } = useTheme();
  const [isJobExecuting, setIsJobExecuting] = React.useState<boolean>(false);
  const headerRef = React.useRef<HTMLElement>(null);
  const stripRef = React.useRef<HTMLElement>(null);
  // Every tab of the strip and every button of the header that opens a page is a real link (T794) and a plain click on it opens its page at the top (T734,
  // `utils/openBgc.ts`: the one place the window is scrolled); the theme switch is the one button that stays.

  // The header's height (it changes with the width, the wrapped rows and the running-job pill) is the page's
  // `scroll-padding-top` (index.css): a control that takes the keyboard focus is scrolled to just below it, never under it (T170).
  useHeightVariable(headerRef, '--header-height');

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

  // "About FunSuite-BGC-NP" and "How to Use" are the header's right-hand buttons from `md` (768 px); below it the header
  // is two compact rows and they are the last two tabs of the strip, so a phone still reaches both pages.
  const infoItems = [
    { id: 'about', label: 'About FunSuite-BGC-NP', icon: BookOpen, path: '#/pipeline' },
    { id: 'help', label: 'How to Use', icon: HelpCircle, path: '#/help' },
  ];

  const isPipelineActive = currentRoute === '#/pipeline';
  const isHelpActive = currentRoute === '#/help';

  const currentTab = place !== null && place.view !== null ? stripTabOfPlace({ cluster: place.cluster, view: place.view, query: place.query }) : null;
  const getIsActive = (id: string): boolean => {
    if (id === 'home') return currentRoute === '#/' || currentRoute === '';
    if (id === 'about') return isPipelineActive;
    if (id === 'help') return isHelpActive;
    return currentTab === id;
  };

  // The strip scrolls sideways at every width now (the fifth step tab), and Chrome does not scroll a tab the page makes current into
  // view: on `#/bgc-annotate` at 320 px, or `#/gcf-network` at 390 px, the current tab would start out of sight (T351). Whenever the
  // current tab CHANGES (a page of another tab opens, or the run loads and its tabs appear) the strip scrolls itself, and nothing else,
  // to the tab with `aria-current`; moving between the clusters of the BGC page leaves the current tab as it is, so a strip the person
  // has scrolled is not moved back.
  const activeTabId = [homeItem, ...dashboardItems, ...additionalItems, ...infoItems].find((item) => getIsActive(item.id))?.id ?? null;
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
    <header ref={headerRef} className="sticky [@media(max-height:500px)]:static top-0 z-40 w-full border-b border-slate-200 dark:border-slate-800/80 bg-white/95 dark:bg-dark-950/95 backdrop-blur-md shadow-sm">
      {/* LINE 1: Brand + top-right utility links */}
      <div className="border-b border-slate-200/80 dark:border-slate-800/60">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-1.5 md:py-3 flex items-center justify-between gap-2 md:gap-4">
          {/* Brand Logo & Platform Title */}
          <a
            {...pageLinkProps('#/')}
            className="flex items-center gap-2 sm:gap-2.5 md:gap-3.5 cursor-pointer group text-left focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:outline-none rounded-xl p-0.5"
            aria-label="FunSuite-BGC-NP Home"
          >
            <div className="w-9 h-9 md:w-12 md:h-12 rounded-xl md:rounded-2xl bg-gradient-to-tr from-cyan-600 via-indigo-600 to-purple-600 flex items-center justify-center shadow-md shadow-cyan-500/20 border border-cyan-400/40 group-hover:scale-105 transition-transform">
              <Dna className="w-5 h-5 md:w-7 md:h-7 text-white animate-spin-slow" aria-hidden="true" />
            </div>
            <div>
              <div className="flex items-center gap-2.5 flex-wrap">
                <span className="text-base min-[360px]:text-lg sm:text-xl md:text-3xl font-extrabold tracking-tight bg-gradient-to-r from-slate-900 via-indigo-950 to-cyan-600 dark:from-white dark:via-slate-100 dark:to-cyan-300 bg-clip-text text-transparent">
                  FunSuite-BGC-NP
                </span>
              </div>
              <p className="hidden md:block text-sm font-medium text-slate-600 dark:text-slate-400 mt-0.5">
                End-to-End Fungal Genome Mining &amp; NP Discovery Platform
              </p>
            </div>
          </a>

          {/* Top-right: Execution pill (if running) + About FunSuite-BGC-NP + How to Use + divider + Theme toggle */}
          <div className="flex items-center gap-2 shrink-0">
            {isJobExecuting && (
              <a
                {...pageLinkProps('#/progress')}
                className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-cyan-100 text-cyan-900 border border-cyan-400 dark:bg-cyan-950/80 dark:border-cyan-500/60 dark:text-cyan-300 text-xs font-mono font-bold running-halo hover:bg-cyan-200 dark:hover:bg-cyan-900/80 cursor-pointer shadow-md shadow-cyan-500/20 focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:outline-none"
                title="Pipeline is currently executing — click to view live telemetry"
                aria-label="Executing Steps: the pipeline is running, open the live progress"
              >
                <Activity className="w-3.5 h-3.5 text-cyan-700 dark:text-cyan-400" aria-hidden="true" />
                <span className="hidden lg:inline">
                  Executing Steps <span aria-hidden="true">&rarr;</span>
                </span>
              </a>
            )}

            <a
              {...pageLinkProps('#/pipeline')}
              className={`hidden md:flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-semibold transition-all cursor-pointer border focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:outline-none ${
                isPipelineActive
                  ? 'bg-cyan-500/15 text-cyan-700 dark:text-cyan-300 border-cyan-700 dark:border-cyan-500'
                  : 'text-slate-700 dark:text-slate-300 hover:text-slate-950 dark:hover:text-white hover:bg-slate-100 dark:hover:bg-dark-800 border-transparent'
              }`}
              title="About FunSuite-BGC-NP"
              aria-label="About FunSuite-BGC-NP"
            >
              <BookOpen className="w-3.5 h-3.5" aria-hidden="true" />
              {/* From 768 to 1023 px the button says "About" alone: the brand's tagline wraps already there, and the whole name would add a line to the header. */}
              <span className="lg:hidden">About</span>
              <span className="hidden lg:inline">About FunSuite-BGC-NP</span>
            </a>

            <a
              {...pageLinkProps('#/help')}
              className={`hidden md:flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-semibold transition-all cursor-pointer border focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:outline-none ${
                isHelpActive
                  ? 'bg-cyan-500/15 text-cyan-700 dark:text-cyan-300 border-cyan-700 dark:border-cyan-500'
                  : 'text-slate-700 dark:text-slate-300 hover:text-slate-950 dark:hover:text-white hover:bg-slate-100 dark:hover:bg-dark-800 border-transparent'
              }`}
              title="How to Use"
            >
              <HelpCircle className="w-3.5 h-3.5" aria-hidden="true" />
              <span>How to Use</span>
            </a>

            <div className="w-px h-5 bg-slate-200 dark:bg-slate-700 hidden md:block mx-1" aria-hidden="true" />

            <button
              type="button"
              onClick={toggleTheme}
              className="p-2 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-dark-800 hover:bg-slate-100 dark:hover:bg-dark-750 text-slate-700 dark:text-slate-300 hover:text-amber-700 dark:hover:text-amber-400 transition-colors shadow-sm cursor-pointer min-w-[36px] min-h-[36px] flex items-center justify-center focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:outline-none"
              title={theme === 'dark' ? 'Switch to Light Mode' : 'Switch to Dark Mode'}
              aria-label={theme === 'dark' ? 'Switch to Light Mode' : 'Switch to Dark Mode'}
            >
              {theme === 'dark' ? (
                <Sun className="w-4 h-4 text-amber-700 dark:text-amber-400 animate-spin-slow" aria-hidden="true" />
              ) : (
                <Moon className="w-4 h-4 text-indigo-600 dark:text-indigo-400" aria-hidden="true" />
              )}
            </button>
          </div>
        </div>
      </div>

      {/* LINE 2: Core pipeline navigation tabs */}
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

          {/* About / How to Use as the last tabs of the strip, below `md` only */}
          <div className="w-px h-5 bg-slate-300 dark:bg-slate-700 mx-0.5 shrink-0 md:hidden" aria-hidden="true" />
          {infoItems.map((item) => renderNavLink(item, 'md:hidden'))}
        </nav>
      </div>
    </header>
  );
};
