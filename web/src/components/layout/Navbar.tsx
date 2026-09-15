import React, { useRef } from 'react';
import {
  Dna,
  LayoutDashboard,
  TableProperties,
  Binary,
  Network,
  Upload,
  Sparkles,
  ChevronDown,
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
  const {
    report,
    activeSampleName,
    availableSamples,
    loadSampleById,
    loadCustomJson,
    selectedBgcId,
  } = useBgcData();
  const { theme, toggleTheme } = useTheme();
  const fileInputRef = useRef<HTMLInputElement>(null);

  const starshipCount = report.bgcs.filter((b) => b.mobilome?.is_starship_linked).length;
  const uniqueScaffolds = Array.from(new Set(report.bgcs.map((b) => b.scaffold))).length;

  const handleFileChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (file) {
      loadCustomJson(file);
    }
  };

  const navItems = [
    { id: 'dashboard', label: 'Dashboard', icon: LayoutDashboard, path: '#/' },
    { id: 'explorer', label: 'BGC Explorer', icon: TableProperties, path: '#/bgcs' },
    {
      id: 'visualizer',
      label: 'Visualizer',
      icon: Binary,
      path: selectedBgcId ? `#/bgcs/${selectedBgcId}` : '#/bgcs',
    },
    { id: 'network', label: 'GCF Network', icon: Network, path: '#/gcf-network' },
  ];

  const species =
    report.organism ||
    report.species ||
    (report.metadata?.organism as string) ||
    (report.metadata?.species as string) ||
    (activeSampleName.includes('Palbidus')
      ? 'Pleurotus albidus'
      : activeSampleName.includes('GCA_014839625')
      ? 'Penicillium ucsense'
      : 'Fungal Species');

  const strain =
    report.strain ||
    (report.metadata?.strain as string) ||
    (activeSampleName.includes('Palbidus')
      ? 'MPD161'
      : activeSampleName.includes('GCA_014839625')
      ? 'S1M29'
      : '');

  const taxonomy =
    (report.taxonomy && report.taxonomy.length > 0 ? report.taxonomy : null) ||
    (report.metadata?.taxonomy as string[]) ||
    (activeSampleName.includes('Palbidus')
      ? [
          'Eukaryota',
          'Fungi',
          'Dikarya',
          'Basidiomycota',
          'Agaricomycotina',
          'Agaricomycetes',
          'Agaricales',
          'Pleurotaceae',
          'Pleurotus',
          'Pleurotus albidus',
        ]
      : [
          'Eukaryota',
          'Fungi',
          'Dikarya',
          'Ascomycota',
          'Pezizomycotina',
          'Eurotiomycetes',
          'Eurotiomycetidae',
          'Eurotiales',
          'Aspergillaceae',
          'Penicillium',
          'Penicillium ucsense',
        ]);

  return (
    <header className="sticky top-0 z-40 w-full border-b border-slate-200 dark:border-slate-800/80 bg-white/90 dark:bg-dark-950/90 backdrop-blur-md shadow-xs">
      {/* LINE 1: Static Information & Platform Identity */}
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
                  FunSuite-BGC-Map
                </h1>
              </div>
              <p className="text-xs sm:text-sm font-medium text-slate-500 dark:text-slate-400 flex items-center gap-1.5 mt-0.5">
                <span>Step 1 BGC Mining (Identification & Annotation)</span>
              </p>
            </div>
          </div>

          {/* Active Dataset Summary & Taxonomy Pill */}
          <div className="hidden sm:flex items-center gap-3 bg-slate-100/90 dark:bg-dark-900/90 border border-slate-200 dark:border-slate-800 px-3.5 py-1.5 rounded-xl shadow-xs">
            {/* Species / Strain with Taxonomy Tooltip */}
            <div className="relative group/tax">
              <div className="flex items-center gap-1.5 text-xs text-slate-600 dark:text-slate-300 font-mono cursor-help">
                <Layers className="w-3.5 h-3.5 text-cyan-600 dark:text-cyan-400" />
                <span className="font-semibold text-slate-900 dark:text-white italic">{species}</span>
                <span className="text-slate-500 dark:text-slate-400">{strain}</span>
              </div>

              {/* Taxonomy Popover Tooltip */}
              <div className="absolute left-0 top-full mt-2 hidden group-hover/tax:block w-72 p-3 bg-slate-900 dark:bg-dark-900 text-white rounded-xl shadow-2xl border border-slate-700 text-xs z-50 animate-in fade-in duration-150">
                <div className="font-bold text-cyan-400 mb-1 border-b border-slate-700 pb-1 flex items-center justify-between">
                  <span>Taxonomy Information</span>
                  <span className="font-mono text-[10px] text-slate-400">{strain}</span>
                </div>
                <div className="font-mono text-[11px] text-slate-300 leading-relaxed break-words">
                  {taxonomy.join(' > ')}
                </div>
                {report.tax_id && (
                  <div className="mt-1.5 pt-1 border-t border-slate-800 text-[10px] text-slate-400 font-mono">
                    NCBI Taxonomy ID: <span className="text-cyan-400 font-semibold">{report.tax_id}</span>
                  </div>
                )}
              </div>
            </div>

            <span className="text-slate-300 dark:text-slate-700">|</span>

            {/* Clean BGC Counter */}
            <div className="text-xs font-mono text-slate-600 dark:text-slate-300">
              <span className="text-cyan-600 dark:text-cyan-400 font-bold">{report.total_consolidated_bgcs}</span> BGCs
              <span className="text-slate-400 dark:text-slate-500 text-[11px] ml-1">({uniqueScaffolds} scaffolds)</span>
            </div>

            {starshipCount > 0 && (
              <>
                <span className="text-slate-300 dark:text-slate-700">|</span>
                <span className="inline-flex items-center gap-1 text-xs font-mono px-2.5 py-0.5 rounded-full bg-amber-500/15 text-amber-700 dark:text-amber-300 border border-amber-500/30 font-medium">
                  <Sparkles className="w-3 h-3 text-amber-500 dark:text-amber-400" />
                  {starshipCount} Starship
                </span>
              </>
            )}
          </div>
        </div>
      </div>

      {/* LINE 2: User-Interactive Options & Navigation */}
      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-2 flex items-center justify-between gap-4">
        {/* Navigation Tabs with High Contrast Dark Mode Active State */}
        <nav className="flex items-center gap-1.5 bg-slate-100 dark:bg-dark-900/90 p-1 rounded-xl border border-slate-200/80 dark:border-slate-800/80">
          {navItems.map((item) => {
            const Icon = item.icon;
            const isActive =
              item.id === 'dashboard'
                ? currentRoute === '#/' || currentRoute === ''
                : currentRoute.startsWith(item.path);

            return (
              <button
                key={item.id}
                onClick={() => navigate(item.path)}
                className={`flex items-center gap-2 px-3.5 py-1.5 rounded-lg text-xs sm:text-sm font-bold transition-all cursor-pointer ${
                  isActive
                    ? 'bg-cyan-600 text-white dark:bg-cyan-400 dark:text-slate-950 shadow-md shadow-cyan-500/20 border border-cyan-500 dark:border-cyan-400'
                    : 'text-slate-700 dark:text-slate-300 hover:text-slate-950 dark:hover:text-white hover:bg-slate-200/70 dark:hover:bg-dark-800'
                }`}
              >
                <Icon className={`w-4 h-4 ${isActive ? 'text-white dark:text-slate-950' : 'text-slate-500 dark:text-slate-400'}`} />
                <span>{item.label}</span>
              </button>
            );
          })}
        </nav>

        {/* Interactive Controls: Sample Selector, Load JSON & Theme Toggle */}
        <div className="flex items-center gap-2 sm:gap-3">
          {/* Sample Selector Dropdown */}
          <div className="relative group">
            <select
              value={availableSamples.find((s) => activeSampleName.includes(s.id))?.id || ''}
              onChange={(e) => loadSampleById(e.target.value)}
              className="appearance-none bg-slate-100 dark:bg-dark-900 border border-slate-300 dark:border-slate-700/80 rounded-lg pl-3 pr-8 py-1.5 text-xs sm:text-sm text-slate-800 dark:text-slate-200 focus:outline-hidden focus:border-cyan-500 cursor-pointer font-medium hover:bg-slate-200/70 dark:hover:bg-dark-850 transition-colors shadow-xs"
              title="Select Sample Dataset"
            >
              {availableSamples.map((s) => (
                <option key={s.id} value={s.id}>
                  {s.name}
                </option>
              ))}
            </select>
            <ChevronDown className="w-4 h-4 text-slate-500 dark:text-slate-400 absolute right-2.5 top-1/2 -translate-y-1/2 pointer-events-none" />
          </div>

          {/* Upload JSON */}
          <input
            type="file"
            ref={fileInputRef}
            onChange={handleFileChange}
            accept=".json"
            className="hidden"
          />
          <button
            onClick={() => fileInputRef.current?.click()}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-dark-800 hover:bg-slate-100 dark:hover:bg-dark-750 text-slate-700 dark:text-slate-200 text-xs sm:text-sm font-medium transition-colors hover:border-cyan-500 shadow-xs"
            title="Upload any fungi_bgc_consolidated.json"
          >
            <Upload className="w-3.5 h-3.5 text-cyan-600 dark:text-cyan-400" />
            <span className="hidden xs:inline">Load JSON</span>
          </button>

          {/* Dark / Light Mode Toggle */}
          <button
            onClick={toggleTheme}
            className="p-1.5 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-dark-800 hover:bg-slate-100 dark:hover:bg-dark-750 text-slate-700 dark:text-slate-300 hover:text-amber-500 dark:hover:text-amber-400 transition-colors shadow-xs"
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
