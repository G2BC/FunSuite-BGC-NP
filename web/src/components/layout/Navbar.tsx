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

interface NavbarProps {
  currentRoute: string;
  navigate: (route: string) => void;
}

export const Navbar: React.FC<NavbarProps> = ({ currentRoute, navigate }) => {
  const { report, activeSampleName, selectedBgcId } = useBgcData();
  const { theme, toggleTheme } = useTheme();

  const navItems = [
    { id: 'home', label: 'Home', icon: Home, path: '#/' },
    { id: 'progress', label: 'Progress', icon: Activity, path: '#/progress' },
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
    { id: 'pipeline', label: 'About Pipeline', icon: BookOpen, path: '#/pipeline' },
    { id: 'help', label: 'How to Use', icon: HelpCircle, path: '#/help' },
  ];

  // Compute dynamic subtitle based on current route
  const getSubtitle = () => {
    if (currentRoute === '#/' || currentRoute === '') return 'End-to-End Fungal Genome Mining & NP Discovery Platform';
    if (currentRoute === '#/progress') return 'Live Pipeline Execution Runtime & Tool Telemetry Monitor';
    if (currentRoute === '#/dashboard' || currentRoute === '#/step1') return 'Step 1: BGC Mining Overview & Population Metrics';
    if (currentRoute === '#/step2' || currentRoute === '#/structures') return 'Step 2: Chemical Structure Prediction, RAIChU Synthesis & RiPPs';
    if (currentRoute === '#/step3' || currentRoute === '#/classification') return 'Step 3: Chemical Taxonomy & BGC-MAC Attention Ensemble';
    if (currentRoute === '#/step4' || currentRoute === '#/bioactivity') return 'Step 4: ADMET Drug-Likeness & Fungal Bioactivity Profiling';
    if (currentRoute === '#/discovery') return 'Unified Natural Products Chemical Space & Molecule Gallery';
    if (currentRoute === '#/bgcs') return 'BGC Explorer & Multi-Tool Consensus Data Grid';
    if (currentRoute.startsWith('#/bgcs/')) return 'Genomic Track Canvas & Synteny Inspector';
    if (currentRoute === '#/gcf-network') return 'BiG-SCAPE Gene Cluster Family Network';
    if (currentRoute === '#/pipeline') return 'Architecture, Tool Specifications & Scientific DOIs';
    if (currentRoute === '#/help') return 'Front-End User Guide & Biological Glossary';
    return 'End-to-End Fungal Biosynthetic Discovery Studio';
  };

  return (
    <header className="sticky top-0 z-40 w-full border-b border-slate-200 dark:border-slate-800/80 bg-white/95 dark:bg-dark-950/95 backdrop-blur-md shadow-xs">
      {/* LINE 1: Platform Identity */}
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
              <p className="text-xs sm:text-sm font-medium text-slate-500 dark:text-slate-400 flex items-center gap-1.5 mt-0.5">
                <span>End-to-End Fungal Genome Mining & NP Discovery Platform</span>
              </p>
            </div>
          </div>

          {/* Subtitle (dynamic, right-aligned) */}
          <p className="hidden md:block text-xs text-slate-400 dark:text-slate-500 font-medium italic text-right max-w-xs">
            {getSubtitle()}
          </p>
        </div>
      </div>

      {/* LINE 2: Navigation + Theme Toggle */}
      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-2 flex flex-col md:flex-row items-stretch md:items-center justify-between gap-3">
        {/* Navigation Tabs */}
        <nav className="flex items-center gap-1 overflow-x-auto bg-slate-100 dark:bg-dark-900/90 p-1 rounded-xl border border-slate-200/80 dark:border-slate-800/80 scrollbar-none">
          {navItems.map((item) => {
            const Icon = item.icon;
            let isActive = false;

            if (item.id === 'home') {
              isActive = currentRoute === '#/' || currentRoute === '';
            } else if (item.id === 'progress') {
              isActive = currentRoute === '#/progress';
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

        {/* Theme Toggle only */}
        <div className="flex items-center justify-end gap-2 sm:gap-3">
          <button
            onClick={toggleTheme}
            className="p-1.5 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-dark-800 hover:bg-slate-100 dark:hover:bg-dark-750 text-slate-700 dark:text-slate-300 hover:text-amber-500 dark:hover:text-amber-400 transition-colors shadow-xs cursor-pointer shrink-0"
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
    </header>
  );
};
