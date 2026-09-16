import React, { useState, useRef } from 'react';
import {
  UploadCloud,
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
  Cpu,
  FileCode,
  Archive,
  Sliders,
  Check,
  RotateCcw,
} from 'lucide-react';
import { useBgcData, RecentProject } from '../context/BgcDataContext';
import { uploadGenomeFile, startPipeline, StagedUploadResult } from '../services/api';

interface HomePageProps {
  navigate: (route: string) => void;
}

const ALLOWED_STEP1_EXTENSIONS = [
  '.gbk',
  '.gbff',
  '.gb',
  '.genbank',
  '.fasta',
  '.fna',
  '.fa',
  '.gff',
  '.gff3',
  '.zip',
  '.tar.gz',
  '.tgz',
];

const isAllowedStep1 = (filename: string): boolean => {
  const fn = filename.toLowerCase();
  if (fn.endsWith('.tar.gz') || fn.endsWith('.tgz')) return true;
  return ALLOWED_STEP1_EXTENSIONS.some((ext) => fn.endsWith(ext));
};

export const HomePage: React.FC<HomePageProps> = ({ navigate }) => {
  const {
    loadSampleById,
    recentProjects,
    loadRecentProject,
    removeRecentProject,
    clearRecentProjects,
  } = useBgcData();

  const [isDragging, setIsDragging] = useState(false);
  const [uploadError, setUploadError] = useState<string | null>(null);
  const [isUploading, setIsUploading] = useState(false);
  const [isLaunching, setIsLaunching] = useState(false);
  const [stagedInfo, setStagedInfo] = useState<StagedUploadResult | null>(null);
  const [sampleName, setSampleName] = useState<string>('');
  const [selectedTools, setSelectedTools] = useState<string>('antismash,corefinder');
  const [cpus, setCpus] = useState<number>(8);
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

    // Strict Step 1 Validation
    if (!isAllowedStep1(file.name)) {
      setUploadError(
        `Invalid file format "${file.name}". Step 1 requires genome sequences in GenBank (.gbk, .gbff, .gb), ` +
          `FASTA (.fasta, .fna, .fa) with optional GFF (.gff, .gff3), or a compressed archive (.zip, .tar.gz). ` +
          `JSON reports cannot be used to start the genome mining pipeline.`
      );
      return;
    }

    setIsUploading(true);
    try {
      const staged = await uploadGenomeFile(file);
      setStagedInfo(staged);
      setSampleName(staged.sample_name);
      setUploadError(null);
    } catch (err: unknown) {
      setUploadError(err instanceof Error ? err.message : 'Error uploading genome input file to backend.');
      setStagedInfo(null);
    } finally {
      setIsUploading(false);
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

  const handleStartPipeline = async () => {
    if (!stagedInfo) return;
    setIsLaunching(true);
    setUploadError(null);

    try {
      const finalSampleName = sampleName.trim() || stagedInfo.sample_name;
      const res = await startPipeline({
        sample_name: finalSampleName,
        input_folder: stagedInfo.staging_dir,
        tools: selectedTools,
        cpus: cpus,
      });

      // Save active session markers
      sessionStorage.setItem('funsuite_active_job_id', res.job_id);
      sessionStorage.setItem('funsuite_active_sample_name', res.sample_name);

      // Redirect immediately to featured progress telemetry page
      navigate('#/progress');
    } catch (err: unknown) {
      setUploadError(err instanceof Error ? err.message : 'Failed to trigger pipeline execution on backend.');
      setIsLaunching(false);
    }
  };

  const handleSelectRecent = async (proj: RecentProject) => {
    try {
      await loadRecentProject(proj);
      navigate('#/dashboard');
    } catch (err: unknown) {
      setUploadError(err instanceof Error ? err.message : 'Error opening recent project');
    }
  };

  const PIPELINE_STAGES = [
    {
      step: 'Step 1',
      title: 'BGC Mining & Mobilome',
      badge: 'Mining & GCFs',
      color: 'border-cyan-500/40 text-cyan-400 bg-cyan-950/20',
      icon: Dna,
      tools: 'antiSMASH 8, f-BGM, CoreFinder, TOUCAN, funbgcex, CASSIS, SMIPS, Starfish, comBGC, BiG-SCAPE 2',
      desc: 'Multi-model cluster discovery, boundary delimitation, giant Starship mobilome cargo linking, and BiG-SCAPE GCF family clustering.',
    },
    {
      step: 'Step 2',
      title: 'Chemical Structure Prediction',
      badge: 'Tractability & Synthesis',
      color: 'border-emerald-500/40 text-emerald-400 bg-emerald-950/20',
      icon: Binary,
      tools: 'Tractability Gate, MASPR (ESM-2), RiPP Hunter, RAIChU Enzymatic Synthesis, BGC-MAP',
      desc: 'Collinear tractability gating, deep A-domain substrate inference, RiPP smORF precursor cleavage, 2D SMILES synthesis, and BGC-MAP cross-modal matching.',
    },
    {
      step: 'Step 3',
      title: 'Chemical Classification',
      badge: 'Taxonomy & Embeddings',
      color: 'border-purple-500/40 text-purple-400 bg-purple-950/20',
      icon: Layers,
      tools: 'ClassyFire (ChemOnt), NPClassifier Pathways, BGC-MAC Attention Ensemble',
      desc: 'Hierarchical chemical ontologies, natural product pathway mapping, and regional 6-class deep multi-attention ensemble classification.',
    },
    {
      step: 'Step 4',
      title: 'Bioactivity & ADMET',
      badge: 'Translational Triage',
      color: 'border-amber-500/40 text-amber-400 bg-amber-950/20',
      icon: Activity,
      tools: 'ADMET-AI Suite, Deep-PK Clearance & Cytotoxicity, Riedling Fungal Bioactivity Radar',
      desc: 'Physicochemical drug-likeness (MW, LogP, TPSA, QED, Lipinski Rule of 5), excretion profiling, and fungal evolutionary therapeutic radars.',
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
            A unified client-server biotechnology studio for fungal natural product discovery: upload a raw fungal genome to launch multi-model mining (Step 1), algorithmic chemical structure prediction (Step 2), natural product taxonomy (Step 3), and translational bioactivity scoring (Step 4).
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
              <span>Live Execution Telemetry</span>
            </button>
          </div>
        </div>
      </div>

      {/* DRAG & DROP UPLOAD ZONE (STRICT STEP 1 FORMATS ONLY) */}
      <div className="space-y-4">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2">
          <h2 className="text-lg font-bold text-slate-100 flex items-center gap-2">
            <UploadCloud className="w-5 h-5 text-cyan-400" />
            <span>Upload Genome Sequence to Start Pipeline (Step 1)</span>
          </h2>
          <span className="text-xs text-slate-400">
            Accepts <code className="text-cyan-400 font-mono">.gbk</code>, <code className="text-cyan-400 font-mono">.gbff</code>, <code className="text-cyan-400 font-mono">.fasta</code>, <code className="text-cyan-400 font-mono">.gff</code>, or <code className="text-cyan-400 font-mono">.zip</code>
          </span>
        </div>

        {!stagedInfo ? (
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
              accept=".gbk,.gbff,.gb,.genbank,.fasta,.fna,.fa,.gff,.gff3,.zip,.tar.gz,.tgz"
              className="hidden"
            />

            <div className="flex flex-col items-center justify-center space-y-4 max-w-md mx-auto">
              <div className="w-16 h-16 sm:w-20 sm:h-20 rounded-3xl bg-gradient-to-tr from-cyan-600/20 to-purple-600/20 border border-cyan-500/30 flex items-center justify-center text-cyan-400 group-hover:scale-110 group-hover:text-cyan-300 transition-all duration-300 shadow-lg shadow-cyan-500/10">
                <UploadCloud className="w-8 h-8 sm:w-10 sm:h-10 animate-pulse" />
              </div>

              <div className="space-y-1.5">
                <h3 className="text-base sm:text-lg font-bold text-slate-100">
                  Drag & drop your genome sequence file here, or browse files
                </h3>
                <p className="text-xs sm:text-sm text-slate-400">
                  Select a GenBank record (<span className="font-mono text-cyan-400">.gbk / .gbff</span>), FASTA + GFF pair (<span className="font-mono text-cyan-400">.fasta / .gff</span>), or a compressed <span className="font-mono text-cyan-400">.zip</span> archive.
                </p>
              </div>

              <div className="flex flex-wrap items-center justify-center gap-2 text-[11px] font-mono text-slate-400 bg-dark-950/80 px-3 py-1.5 rounded-full border border-slate-800">
                <Dna className="w-3.5 h-3.5 text-cyan-400" />
                <span>Strict Step 1 Verification</span>
                <span className="text-slate-600">&bull;</span>
                <span className="text-slate-400">No runtime downloads</span>
              </div>
            </div>

            {isUploading && (
              <div className="absolute inset-0 bg-dark-950/80 backdrop-blur-xs rounded-3xl flex items-center justify-center gap-3 text-cyan-400 font-semibold text-sm">
                <div className="w-5 h-5 border-2 border-cyan-400 border-t-transparent rounded-full animate-spin"></div>
                <span>Uploading and staging genome in backend...</span>
              </div>
            )}
          </div>
        ) : (
          /* STAGED GENOME CONFIGURATION CARD */
          <div className="bg-dark-900/90 border-2 border-cyan-500/50 rounded-3xl p-6 sm:p-8 shadow-2xl shadow-cyan-500/10 space-y-6">
            <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 pb-4 border-b border-slate-800">
              <div className="flex items-center gap-3.5">
                <div className="w-12 h-12 rounded-2xl bg-cyan-500/20 border border-cyan-400/40 flex items-center justify-center text-cyan-400 shrink-0">
                  {stagedInfo.filename.endsWith('.zip') ? (
                    <Archive className="w-6 h-6" />
                  ) : (
                    <Dna className="w-6 h-6" />
                  )}
                </div>
                <div>
                  <div className="flex items-center gap-2">
                    <h3 className="text-base font-bold text-white">{stagedInfo.filename}</h3>
                    <span className="px-2 py-0.5 rounded-full text-[10px] font-mono font-bold bg-cyan-950 border border-cyan-800 text-cyan-300">
                      {stagedInfo.detected_format}
                    </span>
                  </div>
                  <p className="text-xs text-slate-400 font-mono mt-0.5">
                    {(stagedInfo.size_bytes / (1024 * 1024)).toFixed(2)} MB &bull; Staged into backend sandbox &bull; {stagedInfo.files.length} file(s)
                  </p>
                </div>
              </div>

              <button
                onClick={() => setStagedInfo(null)}
                className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-dark-800 hover:bg-rose-950/40 text-slate-300 hover:text-rose-300 border border-slate-700 hover:border-rose-800 text-xs font-semibold transition cursor-pointer self-start sm:self-auto"
              >
                <RotateCcw className="w-3.5 h-3.5" />
                <span>Replace File</span>
              </button>
            </div>

            {/* PIPELINE PARAMETERS */}
            <div className="grid grid-cols-1 md:grid-cols-3 gap-5">
              {/* Sample Identifier */}
              <div className="space-y-1.5">
                <label className="text-xs font-bold text-slate-300 flex items-center gap-1.5">
                  <span>Sample Identifier</span>
                </label>
                <input
                  type="text"
                  value={sampleName}
                  onChange={(e) => setSampleName(e.target.value)}
                  className="w-full bg-dark-950 border border-slate-700 rounded-xl px-3.5 py-2 text-xs font-mono text-cyan-300 focus:outline-hidden focus:border-cyan-500"
                  placeholder="e.g. Penicillium_ucsense_S1M29"
                />
                <p className="text-[10px] text-slate-500">Directory name for results and consolidated JSON.</p>
              </div>

              {/* Tool Selection Preset */}
              <div className="space-y-1.5">
                <label className="text-xs font-bold text-slate-300 flex items-center gap-1.5">
                  <Sliders className="w-3.5 h-3.5 text-emerald-400" />
                  <span>Step 1 Mining Suite</span>
                </label>
                <select
                  value={selectedTools}
                  onChange={(e) => setSelectedTools(e.target.value)}
                  className="w-full bg-dark-950 border border-slate-700 rounded-xl px-3.5 py-2 text-xs text-slate-200 focus:outline-hidden focus:border-cyan-500 cursor-pointer"
                >
                  <option value="antismash,corefinder">antiSMASH 8 + CoreFinder (Recommended)</option>
                  <option value="all">All 8 Mining Tools (Ensemble & Consensus)</option>
                  <option value="antismash">antiSMASH 8 only (Fast)</option>
                  <option value="antismash,fbgm,corefinder,cassis,starfish">Ensemble Deep Mining (f-BGM + CASSIS + Starfish)</option>
                </select>
                <p className="text-[10px] text-slate-500">Steps 2, 3, and 4 will automatically run downstream.</p>
              </div>

              {/* CPU Cores */}
              <div className="space-y-1.5">
                <div className="flex items-center justify-between">
                  <label className="text-xs font-bold text-slate-300 flex items-center gap-1.5">
                    <Cpu className="w-3.5 h-3.5 text-purple-400" />
                    <span>Parallel CPU Threads</span>
                  </label>
                  <span className="text-xs font-mono font-bold text-cyan-400">{cpus} Cores</span>
                </div>
                <input
                  type="range"
                  min={1}
                  max={32}
                  step={1}
                  value={cpus}
                  onChange={(e) => setCpus(Number(e.target.value))}
                  className="w-full accent-cyan-400 cursor-pointer"
                />
                <div className="flex justify-between text-[10px] text-slate-500 font-mono">
                  <span>1 Core</span>
                  <span>16 Cores</span>
                  <span>32 Cores</span>
                </div>
              </div>
            </div>

            {/* ACTION BANNER */}
            <div className="pt-2 flex flex-col sm:flex-row items-center justify-between gap-4 bg-dark-950/60 p-4 rounded-2xl border border-slate-800">
              <div className="flex items-center gap-3">
                <div className="w-2.5 h-2.5 rounded-full bg-emerald-400 animate-pulse"></div>
                <div className="text-xs text-slate-300">
                  Ready to execute <strong className="text-white">Steps 1, 2, 3, and 4</strong> sequentially on the backend.
                </div>
              </div>

              <button
                onClick={handleStartPipeline}
                disabled={isLaunching}
                className="w-full sm:w-auto inline-flex items-center justify-center gap-2.5 px-6 py-3 rounded-xl bg-gradient-to-r from-cyan-500 via-emerald-500 to-purple-600 hover:from-cyan-400 hover:to-purple-500 text-slate-950 font-black text-xs sm:text-sm shadow-xl shadow-cyan-500/25 transition-all transform hover:-translate-y-0.5 cursor-pointer disabled:opacity-50 disabled:cursor-not-allowed"
              >
                {isLaunching ? (
                  <>
                    <div className="w-4 h-4 border-2 border-slate-950 border-t-transparent rounded-full animate-spin"></div>
                    <span>Initializing Engine...</span>
                  </>
                ) : (
                  <>
                    <Play className="w-4 h-4 fill-slate-950" />
                    <span>Start Pipeline Execution (Steps 1–4) &rarr;</span>
                  </>
                )}
              </button>
            </div>
          </div>
        )}

        {/* ERROR MESSAGE ALERT */}
        {uploadError && (
          <div className="p-4 bg-rose-950/40 border border-rose-800/80 rounded-2xl flex items-start gap-3 text-rose-300 text-xs">
            <AlertCircle className="w-5 h-5 shrink-0 text-rose-400 mt-0.5" />
            <div className="space-y-1">
              <div className="font-bold text-rose-200">Validation Notice</div>
              <p className="leading-relaxed">{uploadError}</p>
            </div>
          </div>
        )}
      </div>

      {/* PIPELINE ARCHITECTURE SHOWCASE */}
      <div className="space-y-4">
        <h3 className="text-xs font-bold uppercase tracking-wider text-slate-400">
          Automated 4-Step Pipeline Execution Chain
        </h3>
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4">
          {PIPELINE_STAGES.map((st) => {
            const Icon = st.icon;
            return (
              <div
                key={st.step}
                className={`rounded-2xl border p-4.5 space-y-2.5 transition-all ${st.color}`}
              >
                <div className="flex items-center justify-between">
                  <span className="text-[10px] font-mono font-bold uppercase px-2 py-0.5 rounded-md bg-dark-900/80 border border-white/10">
                    {st.step}
                  </span>
                  <Icon className="w-4 h-4" />
                </div>
                <div>
                  <h4 className="text-sm font-bold text-white">{st.title}</h4>
                  <div className="text-[11px] font-medium text-slate-300 mt-0.5">{st.badge}</div>
                </div>
                <p className="text-2xs text-slate-400 leading-relaxed">{st.desc}</p>
                <div className="text-3xs font-mono text-slate-400/90 pt-1 border-t border-white/5 truncate">
                  {st.tools}
                </div>
              </div>
            );
          })}
        </div>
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
                className="text-slate-400 hover:text-rose-400 text-xs flex items-center gap-1 transition"
              >
                <Trash2 className="w-3 h-3" />
                <span>Clear</span>
              </button>
            )}
          </div>

          {recentProjects.length === 0 ? (
            <div className="p-6 rounded-xl bg-dark-950/50 border border-dashed border-slate-800 text-center space-y-1">
              <Clock className="w-5 h-5 text-slate-500 mx-auto" />
              <p className="text-xs text-slate-400">No recent projects yet</p>
              <p className="text-[11px] text-slate-500">Uploaded genome datasets will be cached here.</p>
            </div>
          ) : (
            <div className="space-y-2 max-h-48 overflow-y-auto pr-1 scrollbar-thin">
              {recentProjects.map((p) => (
                <div
                  key={p.id}
                  className="p-2.5 rounded-xl bg-dark-950 border border-slate-800/80 hover:border-slate-700 flex items-center justify-between group transition"
                >
                  <div
                    onClick={() => handleSelectRecent(p)}
                    className="cursor-pointer flex-1 min-w-0"
                  >
                    <div className="text-xs font-semibold text-slate-200 group-hover:text-cyan-400 transition truncate">
                      {p.name}
                    </div>
                    <div className="text-[10px] text-slate-500 font-mono flex items-center gap-2">
                      <span>{p.bgcCount} BGCs</span>
                      <span>&bull;</span>
                      <span>{p.timestamp}</span>
                    </div>
                  </div>
                  <button
                    onClick={(e) => {
                      e.stopPropagation();
                      removeRecentProject(p.id);
                    }}
                    className="p-1.5 text-slate-500 hover:text-rose-400 transition cursor-pointer"
                  >
                    <Trash2 className="w-3.5 h-3.5" />
                  </button>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  );
};
