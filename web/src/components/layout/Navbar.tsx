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
} from 'lucide-react';
import { useBgcData } from '../../context/BgcDataContext';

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
  const fileInputRef = useRef<HTMLInputElement>(null);

  const starshipCount = report.bgcs.filter((b) => b.mobilome.is_starship_linked).length;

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

  return (
    <header className="sticky top-0 z-40 w-full border-b border-slate-800/80 bg-dark-950/80 backdrop-blur-md">
      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 h-16 flex items-center justify-between gap-4">
        {/* Logo & Platform Name */}
        <div className="flex items-center gap-3 cursor-pointer" onClick={() => navigate('#/')}>
          <div className="w-10 h-10 rounded-xl bg-gradient-to-tr from-cyan-600 via-indigo-600 to-purple-600 flex items-center justify-center shadow-lg shadow-cyan-500/20 border border-cyan-400/30">
            <Dna className="w-6 h-6 text-white animate-spin-slow" />
          </div>
          <div>
            <div className="flex items-center gap-2">
              <span className="text-lg font-bold tracking-tight bg-gradient-to-r from-white via-slate-100 to-cyan-300 bg-clip-text text-transparent">
                FungiBGC-View
              </span>
              <span className="text-[10px] font-semibold px-1.5 py-0.5 rounded bg-cyan-500/10 text-cyan-400 border border-cyan-500/20 uppercase tracking-wider">
                Consolidated
              </span>
            </div>
            <div className="text-[11px] text-slate-400 font-mono flex items-center gap-1.5">
              <span>Step 1 Consensus Platform</span>
            </div>
          </div>
        </div>

        {/* Navigation Tabs */}
        <nav className="hidden md:flex items-center gap-1 bg-dark-900/90 p-1 rounded-xl border border-slate-800/80">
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
                className={`flex items-center gap-2 px-3.5 py-1.5 rounded-lg text-xs font-medium transition-all ${
                  isActive
                    ? 'bg-gradient-to-r from-cyan-500/20 to-indigo-500/20 text-cyan-300 border border-cyan-500/30 shadow-sm'
                    : 'text-slate-400 hover:text-slate-200 hover:bg-dark-800'
                }`}
              >
                <Icon className={`w-3.5 h-3.5 ${isActive ? 'text-cyan-400' : 'text-slate-400'}`} />
                <span>{item.label}</span>
              </button>
            );
          })}
        </nav>

        {/* Right side: Sample Selector & Upload */}
        <div className="flex items-center gap-2.5">
          {/* Sample Selector Dropdown */}
          <div className="relative group">
            <select
              value={availableSamples.find((s) => activeSampleName.includes(s.id))?.id || ''}
              onChange={(e) => loadSampleById(e.target.value)}
              className="appearance-none bg-dark-900 border border-slate-700/80 rounded-lg pl-3 pr-8 py-1.5 text-xs text-slate-200 focus:outline-none focus:border-cyan-500 cursor-pointer font-medium hover:bg-dark-850"
            >
              {availableSamples.map((s) => (
                <option key={s.id} value={s.id}>
                  {s.name}
                </option>
              ))}
            </select>
            <ChevronDown className="w-3.5 h-3.5 text-slate-400 absolute right-2.5 top-1/2 -translate-y-1/2 pointer-events-none" />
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
            className="hidden sm:inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-slate-700 bg-dark-800 hover:bg-dark-750 text-slate-200 text-xs font-medium transition-colors hover:border-cyan-500/40"
            title="Upload any fungi_bgc_consolidated.json"
          >
            <Upload className="w-3.5 h-3.5 text-cyan-400" />
            <span>Load JSON</span>
          </button>

          {/* Sample Quick Metrics Pill */}
          <div className="hidden lg:flex items-center gap-2 pl-2 border-l border-slate-800">
            <span className="text-xs font-mono text-slate-300">
              <span className="text-cyan-400 font-bold">{report.total_consolidated_bgcs}</span> BGCs
            </span>
            {starshipCount > 0 && (
              <span className="inline-flex items-center gap-1 text-[11px] font-mono px-2 py-0.5 rounded-full bg-amber-500/15 text-amber-300 border border-amber-500/30">
                <Sparkles className="w-2.5 h-2.5 text-amber-400" />
                {starshipCount} Starship
              </span>
            )}
          </div>
        </div>
      </div>
    </header>
  );
};
