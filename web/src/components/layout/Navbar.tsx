import React from 'react';
import {
  Dna,
  Home,
  LayoutDashboard,
  Atom,
  TableProperties,
  Binary,
  Network,
  Activity,
  BookOpen,
  HelpCircle,
  Sun,
  Moon,
  Layers,
} from 'lucide-react';
import { useBgcData } from '../../context/BgcDataContext';
import { useTheme } from '../../context/ThemeContext';
import { getPipelineStatus } from '../../services/api';

interface NavbarProps {
  currentRoute: string;
  navigate: (route: string) => void;
}

export const Navbar: React.FC<NavbarProps> = ({ currentRoute, navigate }) => {
  const { selectedBgcId } = useBgcData();
  const { theme, toggleTheme } = useTheme();
  const [isJobExecuting, setIsJobExecuting] = React.useState<boolean>(false);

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

  // Core pipeline navigation tabs only (Progress is shown only during execution)
  const navItems = [
    { id: 'home', label: 'Home', icon: Home, path: '#/' },
    { id: 'step1', label: 'Step 1: Mining', icon: LayoutDashboard, path: '#/dashboard' },
    { id: 'step2', label: 'Step 2: Structures', icon: Binary, path: '#/step2' },
    { id: 'step3', label: 'Step 3: Classification', icon: Layers, path: '#/step3' },
    { id: 'step4', label: 'Step 4: Bioactivity', icon: Atom, path: '#/step4' },
    { id: 'explorer', label: 'BGC Explorer', icon: TableProperties, path: '#/bgcs' },
    {
      id: 'visualizer',
      label: 'Visualizer',
      icon: Dna,
      path: selectedBgcId ? `#/bgcs/${selectedBgcId}` : '#/visualizer',
    },
    { id: 'network', label: 'GCF Network', icon: Network, path: '#/gcf-network' },
  ];

  const isPipelineActive = currentRoute === '#/pipeline';
  const isHelpActive = currentRoute === '#/help';

  return (
    <header className="sticky top-0 z-40 w-full border-b border-slate-200 dark:border-slate-800/80 bg-white/95 dark:bg-dark-950/95 backdrop-blur-md shadow-xs">
      {/* LINE 1: Brand + top-right utility links */}
      <div className="border-b border-slate-200/80 dark:border-slate-800/60">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-2.5 sm:py-3 flex items-center justify-between gap-4">
          {/* Brand Logo & Platform Title */}
          <div
            className="flex items-center gap-3.5 cursor-pointer group"
            onClick={() => navigate('#/')}
          >
            <div className="w-11 h-11 sm:w-12 sm:h-12 rounded-2xl bg-gradient-to-tr from-cyan-600 via-indigo-600 to-purple-600 flex items-center justify-center shadow-md shadow-cyan-500/20 border border-cyan-400/40 group-hover:scale-105 transition-transform">
              <Dna className="w-6 h-6 sm:w-7 sm:h-7 text-white animate-spin-slow" />
            </div>
            <div>
              <div className="flex items-center gap-2.5 flex-wrap">
                <h1 className="text-2xl sm:text-3xl font-extrabold tracking-tight bg-gradient-to-r from-slate-900 via-indigo-950 to-cyan-600 dark:from-white dark:via-slate-100 dark:to-cyan-300 bg-clip-text text-transparent">
                  FunSuite-BGC-NP
                </h1>
                <span className="text-[10px] font-mono font-bold px-2 py-0.5 rounded-md bg-emerald-950/70 text-emerald-400 border border-emerald-800">
                  v0.6
                </span>
              </div>
              <p className="text-xs sm:text-sm font-medium text-slate-500 dark:text-slate-400 mt-0.5">
                End-to-End Fungal Genome Mining &amp; NP Discovery Platform
              </p>
            </div>
          </div>

          {/* Top-right: Execution pill (if running) + About Pipeline + How to Use + divider + Theme toggle */}
          <div className="flex items-center gap-2 shrink-0">
            {isJobExecuting && (
              <button
                onClick={() => navigate('#/progress')}
                className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-cyan-950/80 border border-cyan-500/60 text-cyan-300 text-xs font-mono font-bold animate-pulse hover:bg-cyan-900/80 cursor-pointer shadow-md shadow-cyan-500/20"
                title="Pipeline is currently executing — click to view live telemetry"
              >
                <Activity className="w-3.5 h-3.5 text-cyan-400" />
                <span>Executing Steps &rarr;</span>
              </button>
            )}

            <button
              onClick={() => navigate('#/pipeline')}
              className={`hidden sm:flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-semibold transition-all cursor-pointer border ${
                isPipelineActive
                  ? 'bg-cyan-500/15 text-cyan-600 dark:text-cyan-400 border-cyan-500/40'
                  : 'text-slate-600 dark:text-slate-400 hover:text-slate-900 dark:hover:text-white hover:bg-slate-100 dark:hover:bg-dark-800 border-transparent'
              }`}
              title="About Pipeline"
            >
              <BookOpen className="w-3.5 h-3.5" />
              <span>About Pipeline</span>
            </button>

            <button
              onClick={() => navigate('#/help')}
              className={`hidden sm:flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-semibold transition-all cursor-pointer border ${
                isHelpActive
                  ? 'bg-cyan-500/15 text-cyan-600 dark:text-cyan-400 border-cyan-500/40'
                  : 'text-slate-600 dark:text-slate-400 hover:text-slate-900 dark:hover:text-white hover:bg-slate-100 dark:hover:bg-dark-800 border-transparent'
              }`}
              title="How to Use"
            >
              <HelpCircle className="w-3.5 h-3.5" />
              <span>How to Use</span>
            </button>

            <div className="w-px h-5 bg-slate-200 dark:bg-slate-700 hidden sm:block mx-1" />

            <button
              onClick={toggleTheme}
              className="p-1.5 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-dark-800 hover:bg-slate-100 dark:hover:bg-dark-750 text-slate-700 dark:text-slate-300 hover:text-amber-500 dark:hover:text-amber-400 transition-colors shadow-xs cursor-pointer"
              title={theme === 'dark' ? 'Switch to Light Mode' : 'Switch to Dark Mode'}
              aria-label="Toggle Dark/Light Mode"
            >
              {theme === 'dark' ? (
                <Sun className="w-4 h-4 text-amber-400 animate-spin-slow" />
              ) : (
                <Moon className="w-4 h-4 text-indigo-600" />
              )}
            </button>
          </div>
        </div>
      </div>

      {/* LINE 2: Core pipeline navigation tabs */}
      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-2">
        <nav className="flex items-center gap-1 overflow-x-auto bg-slate-100 dark:bg-dark-900/90 p-1 rounded-xl border border-slate-200/80 dark:border-slate-800/80 scrollbar-none">
          {navItems.map((item) => {
            const Icon = item.icon;
            let isActive = false;

            if (item.id === 'home') {
              isActive = currentRoute === '#/' || currentRoute === '';
            } else if (item.id === 'step1') {
              isActive = currentRoute === '#/dashboard' || currentRoute === '#/step1';
            } else if (item.id === 'step2') {
              isActive = currentRoute === '#/step2' || currentRoute === '#/structures';
            } else if (item.id === 'step3') {
              isActive = currentRoute === '#/step3' || currentRoute === '#/classification';
            } else if (item.id === 'step4') {
              isActive = currentRoute === '#/step4' || currentRoute === '#/bioactivity';
            } else if (item.id === 'explorer') {
              isActive = currentRoute === '#/bgcs';
            } else if (item.id === 'visualizer') {
              isActive = currentRoute.startsWith('#/bgcs/') || currentRoute === '#/visualizer';
            } else {
              isActive = currentRoute.startsWith(item.path);
            }

            return (
              <button
                key={item.id}
                onClick={() => navigate(item.path)}
                className={`flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-bold transition-all whitespace-nowrap cursor-pointer ${
                  isActive
                    ? 'bg-cyan-500 text-slate-950 dark:bg-cyan-400 dark:text-slate-950 shadow-md shadow-cyan-500/25 border border-cyan-400'
                    : 'text-slate-700 dark:text-slate-300 hover:text-slate-950 dark:hover:text-white hover:bg-slate-200/70 dark:hover:bg-dark-800'
                }`}
              >
                <Icon className={`w-3.5 h-3.5 ${isActive ? 'text-slate-950' : 'text-slate-500 dark:text-slate-400'}`} />
                <span>{item.label}</span>
              </button>
            );
          })}
        </nav>
      </div>
    </header>
  );
};
