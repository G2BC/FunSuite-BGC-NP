import React, { useState, useRef } from 'react';
import {
  UploadCloud,
  FileJson,
  Dna,
  Binary,
  Layers,
  Sparkles,
  Activity,
  ArrowRight,
  Database,
  History,
  Trash2,
  CheckCircle2,
  AlertCircle,
  Clock,
  Play,
  Network,
  BookOpen,
} from 'lucide-react';
import { useBgcData, RecentProject } from '../context/BgcDataContext';

interface HomePageProps {
  navigate: (route: string) => void;
}

export const HomePage: React.FC<HomePageProps> = ({ navigate }) => {
  const {
    loadCustomJson,
    loadSampleById,
    recentProjects,
    loadRecentProject,
    removeRecentProject,
    clearRecentProjects,
    report,
  } = useBgcData();

  const [isDragging, setIsDragging] = useState(false);
  const [uploadError, setUploadError] = useState<string | null>(null);
  const [isProcessing, setIsProcessing] = useState(false);
  const fileInputRef = useRef<HTMLInputElement>(null);

  const handleDragOver = (e: React.DragEvent<HTMLDivElement>) => {
    e.preventDefault();
    e.stopPropagation();
    setIsDragging(true);
  };

  const handleDragLeave = (e: React.DragEvent<HTMLDivElement>) => {
    e.preventDefault();
    e.stopPropagation();
    setIsDragging(false);
  };

  const processFile = async (file: File) => {
    setUploadError(null);
    setIsProcessing(true);

    if (!file.name.endsWith('.json') && !file.type.includes('json') && !file.name.endsWith('.gbk') && !file.name.endsWith('.gbff')) {
      setUploadError('Please provide a valid FunSuite consolidated JSON output (*.json) or GenBank file.');
      setIsProcessing(false);
      return;
    }

    try {
      await loadCustomJson(file);
      setIsProcessing(false);
      navigate('#/dashboard');
    } catch (err: unknown) {
      setUploadError(err instanceof Error ? err.message : 'Error reading pipeline file');
      setIsProcessing(false);
    }
  };

  const handleDrop = async (e: React.DragEvent<HTMLDivElement>) => {
    e.preventDefault();
    e.stopPropagation();
    setIsDragging(false);

    if (e.dataTransfer.files && e.dataTransfer.files.length > 0) {
      await processFile(e.dataTransfer.files[0]);
    }
  };

  const handleFileInputChange = async (e: React.ChangeEvent<HTMLInputElement>) => {
    if (e.target.files && e.target.files.length > 0) {
      await processFile(e.target.files[0]);
    }
  };

  const handleSelectRecent = async (proj: RecentProject) => {
    setIsProcessing(true);
    try {
      await loadRecentProject(proj);
      navigate('#/dashboard');
    } finally {
      setIsProcessing(false);
    }
  };

  const PIPELINE_STAGES = [
    {
      step: 'Step 1',
      title: 'BGC Mining & Annotation',
      badge: 'Mining & GCFs',
      color: 'border-cyan-500/40 text-cyan-400 bg-cyan-950/20 hover:border-cyan-400',
      icon: Dna,
      tools: 'antiSMASH 8, f-BGM, CoreFinder, TOUCAN, funbgcex, CASSIS, SMIPS, icsbgc, Starfish, comBGC, BiG-SCAPE 2.0',
      desc: 'Ensemble border identification, Pfam/CAZyme functional annotation, Starship mobile element detection, and MIBiG/BiG-SCAPE network clustering.',
    },
    {
      step: 'Step 2',
      title: 'Chemical Structure Prediction',
      badge: 'Tractability & Synthesis',
      color: 'border-emerald-500/40 text-emerald-400 bg-emerald-950/20 hover:border-emerald-400',
      icon: Binary,
      tools: 'Tractability Gate, MASPR (ESM-2), AntiSmashHarvester, RiPP Hunter, RAIChU, BGC-MAP',
      desc: 'Biological tractability gate (NRPS, PKS, Hybrids, RiPPs), substrate specificity inference, 2D SMILES enzymatic synthesis, and BGC-MAP cross-modal matching.',
    },
    {
      step: 'Step 3',
      title: 'Chemical Classification',
      badge: 'Taxonomy & Embeddings',
      color: 'border-purple-500/40 text-purple-400 bg-purple-950/20 hover:border-purple-400',
      icon: Layers,
      tools: 'ClassyFire (ChemOnt), NPClassifier, BGC-MAC Attention Ensemble, MIBiG Mapping',
      desc: 'Chemical ontologies and 6-class deep multi-attention ensemble classifying candidate natural products from SMILES and regional BGC protein representations.',
    },
    {
      step: 'Step 4',
      title: 'Bioactivity & Properties',
      badge: 'Translational Triage',
      color: 'border-amber-500/40 text-amber-400 bg-amber-950/20 hover:border-amber-400',
      icon: Activity,
      tools: 'ADMET-AI, Deep-PK, Riedling et al. Fungal Model, SwissADME, MeFSAT',
      desc: 'Comprehensive ADMET profiling (MW, LogP, TPSA, QED, Lipinski Rule of 5) and therapeutic bioactivity scoring adapted to fungal evolutionary contexts.',
    },
  ];

  return (
    <div className="space-y-10 pb-12">
      {/* HERO BANNER */}
      <div className="relative overflow-hidden rounded-3xl bg-gradient-to-b from-dark-900 via-dark-900 to-dark-950 border border-slate-800 p-8 sm:p-12 shadow-2xl">
        <div className="absolute top-0 right-0 w-96 h-96 bg-cyan-500/10 rounded-full blur-3xl pointer-events-none -mr-20 -mt-20"></div>
        <div className="absolute bottom-0 left-0 w-96 h-96 bg-purple-500/10 rounded-full blur-3xl pointer-events-none -ml-20 -mb-20"></div>

        <div className="relative z-10 max-w-3xl space-y-4">
          <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-cyan-950/60 border border-cyan-800/80 text-cyan-300 text-xs font-mono font-semibold tracking-wide">
            <Sparkles className="w-3.5 h-3.5 text-cyan-400" />
            <span>End-to-End Fungal Biosynthetic Discovery Suite</span>
          </div>

          <h1 className="text-3xl sm:text-5xl font-extrabold tracking-tight text-white leading-tight">
            FunSuite<span className="text-transparent bg-clip-text bg-gradient-to-r from-cyan-400 via-emerald-400 to-purple-400">-BGC-NP</span>
          </h1>

          <p className="text-sm sm:text-base text-slate-300 leading-relaxed max-w-2xl">
            A unified biotechnology studio for comprehensive fungal secondary metabolism: seamlessly bridging multi-model genome mining (Step 1), algorithmic chemical structure prediction (Step 2), natural product taxonomy (Step 3), and translational bioactivity scoring (Step 4).
          </p>

          <div className="pt-2 flex flex-wrap items-center gap-3">
            <button
              onClick={() => navigate('#/dashboard')}
              className="inline-flex items-center gap-2 px-5 py-2.5 rounded-xl bg-cyan-500 hover:bg-cyan-400 text-slate-950 font-bold text-xs sm:text-sm shadow-lg shadow-cyan-500/25 transition-all transform hover:-translate-y-0.5 cursor-pointer"
            >
              <span>Explore Current Dataset</span>
              <ArrowRight className="w-4 h-4" />
            </button>
            <button
              onClick={() => navigate('#/pipeline')}
              className="inline-flex items-center gap-2 px-4 py-2.5 rounded-xl bg-dark-800 hover:bg-dark-750 text-slate-200 border border-slate-700 font-semibold text-xs sm:text-sm transition-all cursor-pointer"
            >
              <BookOpen className="w-4 h-4 text-slate-400" />
              <span>Pipeline Architecture & DOIs</span>
            </button>
            <button
              onClick={() => navigate('#/progress')}
              className="inline-flex items-center gap-2 px-4 py-2.5 rounded-xl bg-purple-950/50 hover:bg-purple-900/50 text-purple-200 border border-purple-800/60 font-semibold text-xs sm:text-sm transition-all cursor-pointer"
            >
              <Play className="w-4 h-4 text-purple-400" />
              <span>Execution Monitor</span>
            </button>
          </div>
        </div>
      </div>

      {/* DRAG & DROP UPLOAD ZONE */}
      <div className="space-y-4">
        <div className="flex items-center justify-between">
          <h2 className="text-lg font-bold text-slate-100 flex items-center gap-2">
            <UploadCloud className="w-5 h-5 text-cyan-400" />
            <span>Ingest Sample Dataset</span>
          </h2>
          <span className="text-xs text-slate-400">
            Accepts <code className="text-cyan-400 font-mono">fungi_bgc_consolidated.json</code> or FunSuite stage reports
          </span>
        </div>

        <div
          onDragOver={handleDragOver}
          onDragLeave={handleDragLeave}
          onDrop={handleDrop}
          onClick={() => fileInputRef.current?.click()}
          className={`relative group cursor-pointer border-2 border-dashed rounded-3xl p-10 sm:p-14 text-center transition-all duration-300 ${
            isDragging
              ? 'border-cyan-400 bg-cyan-950/30 scale-[1.01] shadow-2xl shadow-cyan-500/20'
              : 'border-slate-700/80 bg-dark-900/60 hover:border-cyan-500/80 hover:bg-dark-850/80 shadow-xl'
          }`}
        >
          <input
            type="file"
            ref={fileInputRef}
            onChange={handleFileInputChange}
            accept=".json"
            className="hidden"
          />

          <div className="flex flex-col items-center justify-center space-y-4 max-w-md mx-auto">
            <div className="w-16 h-16 sm:w-20 sm:h-20 rounded-3xl bg-gradient-to-tr from-cyan-600/20 to-purple-600/20 border border-cyan-500/30 flex items-center justify-center text-cyan-400 group-hover:scale-110 group-hover:text-cyan-300 transition-all duration-300 shadow-lg shadow-cyan-500/10">
              <UploadCloud className="w-8 h-8 sm:w-10 sm:h-10 animate-pulse" />
            </div>

            <div className="space-y-1.5">
              <h3 className="text-base sm:text-lg font-bold text-slate-100">
                Drag & drop your dataset archive here, or browse files
              </h3>
              <p className="text-xs sm:text-sm text-slate-400">
                Upload <span className="font-mono text-cyan-400">fungi_bgc_consolidated.json</span> from Step 1, or downstream Step 2/3/4 prediction reports.
              </p>
            </div>

            <div className="flex items-center gap-2 text-[11px] font-mono text-slate-500 bg-dark-950/80 px-3 py-1 rounded-full border border-slate-800">
              <FileJson className="w-3.5 h-3.5 text-slate-400" />
              <span>Full client-side ingestion &bull; Zero external cloud transmission</span>
            </div>
          </div>

          {isProcessing && (
            <div className="absolute inset-0 bg-dark-950/80 backdrop-blur-xs rounded-3xl flex items-center justify-center gap-3 text-cyan-400 font-semibold text-sm">
              <div className="w-5 h-5 border-2 border-cyan-400 border-t-transparent rounded-full animate-spin"></div>
              <span>Parsing and validating dataset schemas...</span>
            </div>
          )}
        </div>

        {uploadError && (
          <div className="p-4 bg-rose-950/40 border border-rose-800/80 rounded-2xl flex items-center gap-3 text-rose-300 text-xs">
            <AlertCircle className="w-5 h-5 shrink-0 text-rose-400" />
            <span>{uploadError}</span>
          </div>
        )}
      </div>

      {/* QUICK LOADERS & RECENT PROJECTS SECTION */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
        {/* Bundled Demo Datasets */}
        <div className="lg:col-span-5 bg-dark-900/80 border border-slate-800 rounded-2xl p-5 space-y-4">
          <div className="flex items-center justify-between border-b border-slate-800 pb-3">
            <div className="flex items-center gap-2">
              <Database className="w-4 h-4 text-emerald-400" />
              <h3 className="text-xs font-bold uppercase tracking-wider text-slate-200">
                Pre-loaded Benchmark Genomes
              </h3>
            </div>
            <span className="text-[11px] text-slate-400 font-mono">2 Datasets</span>
          </div>

          <div className="space-y-2.5">
            <div
              onClick={() => {
                loadSampleById('GCA_014839625.1');
                navigate('#/dashboard');
              }}
              className="p-3 rounded-xl bg-dark-950 border border-slate-800 hover:border-cyan-500/60 hover:bg-dark-850 cursor-pointer transition flex items-center justify-between group"
            >
              <div>
                <div className="text-xs font-bold text-slate-100 group-hover:text-cyan-300 transition">
                  Penicillium ucsense S1M29
                </div>
                <div className="text-[11px] text-slate-400 font-mono">
                  GCA_014839625.1 &bull; 46 BGCs &bull; Ascomycota
                </div>
              </div>
              <span className="text-xs text-cyan-400 font-semibold px-2.5 py-1 rounded-lg bg-cyan-950/60 border border-cyan-800">
                Load &rarr;
              </span>
            </div>

            <div
              onClick={() => {
                loadSampleById('Palbidus_MPD161');
                navigate('#/dashboard');
              }}
              className="p-3 rounded-xl bg-dark-950 border border-slate-800 hover:border-emerald-500/60 hover:bg-dark-850 cursor-pointer transition flex items-center justify-between group"
            >
              <div>
                <div className="text-xs font-bold text-slate-100 group-hover:text-emerald-300 transition">
                  Pleurotus albidus MPD161
                </div>
                <div className="text-[11px] text-slate-400 font-mono">
                  Palbidus_MPD161 &bull; 38 BGCs &bull; Basidiomycota
                </div>
              </div>
              <span className="text-xs text-emerald-400 font-semibold px-2.5 py-1 rounded-lg bg-emerald-950/60 border border-emerald-800">
                Load &rarr;
              </span>
            </div>
          </div>
        </div>

        {/* Local Storage Recent Projects */}
        <div className="lg:col-span-7 bg-dark-900/80 border border-slate-800 rounded-2xl p-5 space-y-4">
          <div className="flex items-center justify-between border-b border-slate-800 pb-3">
            <div className="flex items-center gap-2">
              <History className="w-4 h-4 text-purple-400" />
              <h3 className="text-xs font-bold uppercase tracking-wider text-slate-200">
                Recent Projects (Local Storage)
              </h3>
            </div>
            {recentProjects.length > 0 && (
              <button
                onClick={clearRecentProjects}
                className="text-[11px] text-slate-500 hover:text-rose-400 transition cursor-pointer"
              >
                Clear History
              </button>
            )}
          </div>

          {recentProjects.length === 0 ? (
            <div className="py-6 text-center text-xs text-slate-500">
              No recent datasets loaded yet. Drag and drop your JSON above.
            </div>
          ) : (
            <div className="space-y-2 max-h-52 overflow-y-auto pr-1">
              {recentProjects.map((proj) => (
                <div
                  key={proj.id}
                  className="p-2.5 rounded-xl bg-dark-950 border border-slate-800/80 hover:border-purple-500/50 flex items-center justify-between text-xs transition"
                >
                  <div
                    onClick={() => handleSelectRecent(proj)}
                    className="flex-1 cursor-pointer pr-2"
                  >
                    <div className="font-bold text-slate-200 hover:text-purple-300 flex items-center gap-2">
                      <span>{proj.name}</span>
                      <span className="text-[10px] font-mono px-1.5 py-0.5 rounded bg-dark-800 text-slate-400 border border-slate-700">
                        {proj.bgcCount} BGCs
                      </span>
                    </div>
                    <div className="text-[10px] text-slate-500 flex items-center gap-2 mt-0.5">
                      <Clock className="w-3 h-3" />
                      <span>{proj.timestamp}</span>
                    </div>
                  </div>

                  <button
                    onClick={(e) => {
                      e.stopPropagation();
                      removeRecentProject(proj.id);
                    }}
                    className="text-slate-600 hover:text-rose-400 p-1.5 rounded transition cursor-pointer"
                    title="Remove from history"
                  >
                    <Trash2 className="w-3.5 h-3.5" />
                  </button>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>

      {/* 4-STAGE PIPELINE ORIENTATION BANNER */}
      <div className="space-y-4">
        <div className="flex items-center justify-between">
          <div>
            <h2 className="text-lg font-bold text-slate-100 flex items-center gap-2">
              <Layers className="w-5 h-5 text-emerald-400" />
              <span>Pipeline Architecture & Workflow Stages</span>
            </h2>
            <p className="text-xs text-slate-400">
              Four sequential stages orchestrating 20+ specialized bioinformatics engines
            </p>
          </div>
          <button
            onClick={() => navigate('#/pipeline')}
            className="text-xs font-semibold text-cyan-400 hover:text-cyan-300 inline-flex items-center gap-1 cursor-pointer"
          >
            <span>Full Tool Matrix & DOIs</span>
            <ArrowRight className="w-3.5 h-3.5" />
          </button>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4">
          {PIPELINE_STAGES.map((st, idx) => {
            const Icon = st.icon;
            return (
              <div
                key={idx}
                onClick={() => navigate('#/pipeline')}
                className={`p-5 rounded-2xl border transition-all cursor-pointer flex flex-col justify-between ${st.color} hover:shadow-xl hover:-translate-y-1 duration-200`}
              >
                <div>
                  <div className="flex items-center justify-between mb-3">
                    <span className="text-[10px] font-mono font-bold px-2 py-0.5 rounded bg-dark-950 border border-slate-800 text-slate-300">
                      {st.step}
                    </span>
                    <span className="text-[10px] font-semibold px-2 py-0.5 rounded bg-dark-900 text-slate-300">
                      {st.badge}
                    </span>
                  </div>

                  <div className="flex items-center gap-2.5 mb-2">
                    <div className="p-2 rounded-xl bg-dark-950 border border-slate-800">
                      <Icon className="w-5 h-5" />
                    </div>
                    <h3 className="font-bold text-sm text-slate-100">{st.title}</h3>
                  </div>

                  <p className="text-xs text-slate-300 leading-relaxed mb-3">{st.desc}</p>
                </div>

                <div className="pt-3 border-t border-slate-800/80">
                  <div className="text-[10px] uppercase font-bold text-slate-400 mb-1">
                    Integrated Tools
                  </div>
                  <div className="text-[11px] font-mono text-slate-300 leading-tight">
                    {st.tools}
                  </div>
                </div>
              </div>
            );
          })}
        </div>
      </div>
    </div>
  );
};

