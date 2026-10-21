import React from 'react';
import { type LucideIcon, Dna, Home, LayoutDashboard, Atom, TableProperties, Binary, Network, Activity, BookOpen, HelpCircle, Sun, Moon, Layers, ScrollText } from 'lucide-react';
import { useBgcData } from '../../context/BgcDataContext';
import { useTheme } from '../../context/ThemeContext';
import { getPipelineStatus } from '../../services/api';
import { revealFocused } from '../../utils/focusScroll';
import { useHeightVariable } from '../../utils/useHeightVariable';
import { stepLabel, stepOfRoute, stepRoute, stepsWithPages, type StepId } from '../../utils/steps';

// The icon of each step page's tab: the label is the catalogue's badge and title (utils/steps.ts, T253).
const STEP_ICONS: Record<StepId, LucideIcon> = {
  'bgc-mining': LayoutDashboard,
  'bgc-annotate': ScrollText,
  'chemical-structure': Binary,
  'chemical-classification': Layers,
  'bioactivity-properties': Atom,
};

interface NavbarProps {
  currentRoute: string;
  navigate: (route: string) => void;
}

export const Navbar: React.FC<NavbarProps> = ({ currentRoute, navigate }) => {
  const { report, selectedBgcId } = useBgcData();
  const { theme, toggleTheme } = useTheme();
  const [isJobExecuting, setIsJobExecuting] = React.useState<boolean>(false);
  const headerRef = React.useRef<HTMLElement>(null);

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

  // The step pages — visible only when a run is loaded. Ids, labels and routes are the catalogue's (utils/steps.ts, T253): a
  // step with no page of its own (BGC Annotate, until card T351) has no tab.
  const dashboardItems = stepsWithPages().map((step) => ({
    id: step.id,
    label: stepLabel(step.id),
    icon: STEP_ICONS[step.id],
    path: stepRoute(step.id) ?? '#/',
  }));

  // Additional page items — visible only when a run is loaded
  const additionalItems = [
    { id: 'explorer', label: 'BGC Explorer', icon: TableProperties, path: '#/bgcs' },
    {
      id: 'visualizer',
      label: 'BGC Visualizer',
      icon: Dna,
      path: selectedBgcId ? `#/bgcs/${selectedBgcId}` : '#/visualizer',
    },
    { id: 'network', label: 'GCF Network', icon: Network, path: '#/gcf-network' },
  ];

  // "About Pipeline" and "How to Use" are the header's right-hand buttons from `md` (768 px); below it the header
  // is two compact rows and they are the last two tabs of the strip, so a phone still reaches both pages (T154).
  const infoItems = [
    { id: 'about', label: 'About Pipeline', icon: BookOpen, path: '#/pipeline' },
    { id: 'help', label: 'How to Use', icon: HelpCircle, path: '#/help' },
  ];

  const isPipelineActive = currentRoute === '#/pipeline';
  const isHelpActive = currentRoute === '#/help';

  const getIsActive = (id: string, path: string): boolean => {
    if (id === 'home') return currentRoute === '#/' || currentRoute === '';
    // A step's tab is current on its page, the BGC Mining one on `#/dashboard` too.
    const stepOfPage = stepOfRoute(currentRoute);
    if (stepOfPage !== null || dashboardItems.some((item) => item.id === id)) return stepOfPage === id;
    if (id === 'explorer') return currentRoute === '#/bgcs';
    if (id === 'visualizer') return currentRoute.startsWith('#/bgcs/') || currentRoute === '#/visualizer';
    return currentRoute.startsWith(path);
  };

  const renderNavButton = (item: { id: string; label: string; icon: LucideIcon; path: string }, extraClass = '') => {
    const Icon = item.icon;
    const isActive = getIsActive(item.id, item.path);
    return (
      <button
        type="button"
        key={item.id}
        onClick={() => navigate(item.path)}
        onFocus={revealFocused}
        className={`flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-nav font-bold transition-all whitespace-nowrap cursor-pointer scroll-m-1.5 focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:ring-offset-2 dark:focus-visible:ring-offset-dark-900 focus-visible:outline-none ${extraClass} ${
          isActive
            ? 'bg-cyan-600 text-slate-950 dark:bg-cyan-400 dark:text-slate-950 shadow-md shadow-cyan-500/25 border border-cyan-700 dark:border-cyan-400'
            : 'text-slate-700 dark:text-slate-300 hover:text-slate-950 dark:hover:text-white hover:bg-slate-200/70 dark:hover:bg-dark-800'
        }`}
        aria-current={isActive ? 'page' : undefined}
      >
        <Icon className={`w-3.5 h-3.5 ${isActive ? 'text-slate-950' : 'text-slate-600 dark:text-slate-400'}`} aria-hidden="true" />
        <span>{item.label}</span>
      </button>
    );
  };

  return (
    <header ref={headerRef} className="sticky [@media(max-height:500px)]:static top-0 z-40 w-full border-b border-slate-200 dark:border-slate-800/80 bg-white/95 dark:bg-dark-950/95 backdrop-blur-md shadow-sm">
      {/* LINE 1: Brand + top-right utility links */}
      <div className="border-b border-slate-200/80 dark:border-slate-800/60">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-1.5 md:py-3 flex items-center justify-between gap-2 md:gap-4">
          {/* Brand Logo & Platform Title */}
          <button
            type="button"
            className="flex items-center gap-2 sm:gap-2.5 md:gap-3.5 cursor-pointer group text-left focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:outline-none rounded-xl p-0.5"
            onClick={() => navigate('#/')}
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
                <span className="hidden sm:inline text-caption font-mono font-bold px-2 py-0.5 rounded-md bg-emerald-100 text-emerald-800 border border-emerald-300 dark:bg-emerald-950/70 dark:text-emerald-400 dark:border-emerald-800">
                  v0.6
                </span>
              </div>
              <p className="hidden md:block text-sm font-medium text-slate-600 dark:text-slate-400 mt-0.5">
                End-to-End Fungal Genome Mining &amp; NP Discovery Platform
              </p>
            </div>
          </button>

          {/* Top-right: Execution pill (if running) + About Pipeline + How to Use + divider + Theme toggle */}
          <div className="flex items-center gap-2 shrink-0">
            {isJobExecuting && (
              <button
                type="button"
                onClick={() => navigate('#/progress')}
                className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-cyan-100 text-cyan-900 border border-cyan-400 dark:bg-cyan-950/80 dark:border-cyan-500/60 dark:text-cyan-300 text-xs font-mono font-bold running-halo hover:bg-cyan-200 dark:hover:bg-cyan-900/80 cursor-pointer shadow-md shadow-cyan-500/20 focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:outline-none"
                title="Pipeline is currently executing — click to view live telemetry"
                aria-label="Executing Steps: the pipeline is running, open the live progress"
              >
                <Activity className="w-3.5 h-3.5 text-cyan-700 dark:text-cyan-400" aria-hidden="true" />
                <span className="hidden lg:inline">
                  Executing Steps <span aria-hidden="true">&rarr;</span>
                </span>
              </button>
            )}

            <button
              type="button"
              onClick={() => navigate('#/pipeline')}
              className={`hidden md:flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-semibold transition-all cursor-pointer border focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:outline-none ${
                isPipelineActive
                  ? 'bg-cyan-500/15 text-cyan-700 dark:text-cyan-300 border-cyan-700 dark:border-cyan-500'
                  : 'text-slate-700 dark:text-slate-300 hover:text-slate-950 dark:hover:text-white hover:bg-slate-100 dark:hover:bg-dark-800 border-transparent'
              }`}
              title="About Pipeline"
            >
              <BookOpen className="w-3.5 h-3.5" aria-hidden="true" />
              <span>About Pipeline</span>
            </button>

            <button
              type="button"
              onClick={() => navigate('#/help')}
              className={`hidden md:flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-semibold transition-all cursor-pointer border focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:outline-none ${
                isHelpActive
                  ? 'bg-cyan-500/15 text-cyan-700 dark:text-cyan-300 border-cyan-700 dark:border-cyan-500'
                  : 'text-slate-700 dark:text-slate-300 hover:text-slate-950 dark:hover:text-white hover:bg-slate-100 dark:hover:bg-dark-800 border-transparent'
              }`}
              title="How to Use"
            >
              <HelpCircle className="w-3.5 h-3.5" aria-hidden="true" />
              <span>How to Use</span>
            </button>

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
        <nav aria-label="Main Pipeline Navigation" className="flex items-center gap-1 overflow-x-auto bg-slate-100 dark:bg-dark-900/90 p-1 rounded-xl border border-slate-200/80 dark:border-slate-800/80">
          {/* Home — always visible */}
          {renderNavButton(homeItem)}

          {/* Dashboard steps — visible only when a run is loaded */}
          {hasActiveRun && (
            <>
              <div className="w-px h-5 bg-slate-300 dark:bg-slate-700 mx-0.5 shrink-0" aria-hidden="true" />
              {dashboardItems.map((item) => renderNavButton(item))}
            </>
          )}

          {/* Additional pages — visible only when a run is loaded */}
          {hasActiveRun && (
            <>
              <div className="w-px h-5 bg-slate-300 dark:bg-slate-700 mx-0.5 shrink-0" aria-hidden="true" />
              {additionalItems.map((item) => renderNavButton(item))}
            </>
          )}

          {/* About / How to Use as the last tabs of the strip, below `md` only */}
          <div className="w-px h-5 bg-slate-300 dark:bg-slate-700 mx-0.5 shrink-0 md:hidden" aria-hidden="true" />
          {infoItems.map((item) => renderNavButton(item, 'md:hidden'))}
        </nav>
      </div>
    </header>
  );
};
