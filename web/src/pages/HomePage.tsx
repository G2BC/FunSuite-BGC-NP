import React, { useState, useRef } from 'react';
import {
  UploadCloud,
  Dna,
  Binary,
  Layers,
  Activity,
  AlertCircle,
  Play,
  Cpu,
  Archive,
  Sliders,
  RotateCcw,
  Database,
} from 'lucide-react';
import { useBgcData } from '../context/BgcDataContext';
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

const PIPELINE_STEPS = [
  {
    step: 'Step 1',
    title: 'BGC Mining & Mobilome',
    icon: Dna,
    color: 'border-cyan-500/40 text-cyan-400',
    desc: 'Multi-model cluster discovery, Starship mobilome linking & BiG-SCAPE GCF clustering.',
  },
  {
    step: 'Step 2',
    title: 'Structure Prediction',
    icon: Binary,
    color: 'border-emerald-500/40 text-emerald-400',
    desc: 'Tractability gating, MASPR A-domain inference, RiPP precursor cleavage & RAIChU 2D synthesis.',
  },
  {
    step: 'Step 3',
    title: 'Chemical Classification',
    icon: Layers,
    color: 'border-purple-500/40 text-purple-400',
    desc: 'ClassyFire ChemOnt hierarchy, NPClassifier pathways & BGC-MAC 6-class attention ensemble.',
  },
  {
    step: 'Step 4',
    title: 'Bioactivity & ADMET',
    icon: Activity,
    color: 'border-amber-500/40 text-amber-400',
    desc: 'Physicochemical drug-likeness (MW, LogP, QED), Deep-PK cytotoxicity & fungal bioactivity radar.',
  },
];

export const HomePage: React.FC<HomePageProps> = ({ navigate }) => {
  const { loadSampleById, availableSamples } = useBgcData();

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
    if (!isAllowedStep1(file.name)) {
      setUploadError(
        `Invalid format "${file.name}". Step 1 requires genome sequences in GenBank (.gbk, .gbff), ` +
          `FASTA (.fasta, .fna, .fa) with optional GFF (.gff, .gff3), or a compressed archive (.zip, .tar.gz). ` +
          `Raw JSON reports cannot be used to start genome mining.`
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
      sessionStorage.setItem('funsuite_active_job_id', res.job_id);
      sessionStorage.setItem('funsuite_active_sample_name', res.sample_name);
      navigate('#/progress');
    } catch (err: unknown) {
      setUploadError(err instanceof Error ? err.message : 'Failed to trigger pipeline execution on backend.');
      setIsLaunching(false);
    }
  };

  return (
    <div>
      {/* ── MAIN CANVAS: Hero + Upload merged ── */}
      <div className="relative overflow-hidden rounded-3xl bg-gradient-to-br from-dark-900 via-dark-900 to-dark-950 border border-slate-800 shadow-2xl">
        {/* Ambient glows */}
        <div className="absolute top-0 right-0 w-[36rem] h-[36rem] bg-cyan-500/8 rounded-full blur-3xl pointer-events-none -mr-32 -mt-32" />
        <div className="absolute bottom-0 left-0 w-[28rem] h-[28rem] bg-purple-500/8 rounded-full blur-3xl pointer-events-none -ml-24 -mb-24" />

        <div className="relative z-10 p-6 sm:p-8 lg:p-10 grid grid-cols-1 lg:grid-cols-2 gap-8 lg:gap-12 items-stretch">

          {/* LEFT — Identity + Pipeline steps */}
          <div className="flex flex-col gap-6">
            {/* Identity */}
            <div className="space-y-3">
              <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-cyan-950/70 border border-cyan-800/80 text-cyan-300 text-[11px] font-mono font-semibold tracking-wide">
                <span className="w-1.5 h-1.5 rounded-full bg-cyan-400 animate-pulse" />
                End-to-End Fungal Biosynthetic Discovery Suite
              </div>

              <h1 className="text-3xl sm:text-4xl font-extrabold tracking-tight text-white leading-tight">
                FunSuite<span className="text-transparent bg-clip-text bg-gradient-to-r from-cyan-400 via-emerald-400 to-purple-400">-BGC-NP</span>
              </h1>

              <p className="text-sm text-slate-300 leading-relaxed max-w-md">
                Upload a raw fungal genome to launch automated multi-model BGC mining, algorithmic chemical structure prediction, natural product taxonomy, and translational bioactivity scoring — all in a single 4-step pipeline.
              </p>
            </div>

            {/* Automated 4-step chain */}
            <div className="grid grid-cols-2 gap-2.5">
              {PIPELINE_STEPS.map((st) => {
                const Icon = st.icon;
                return (
                  <div
                    key={st.step}
                    className={`rounded-xl border bg-dark-950/60 p-3 space-y-1.5 ${st.color}`}
                  >
                    <div className="flex items-center justify-between">
                      <span className="text-[10px] font-mono font-bold uppercase px-1.5 py-0.5 rounded bg-dark-900/80 border border-white/10 text-slate-300">
                        {st.step}
                      </span>
                      <Icon className="w-3.5 h-3.5" />
                    </div>
                    <div className="text-xs font-bold text-white leading-tight">{st.title}</div>
                    <p className="text-[10px] text-slate-400 leading-relaxed">{st.desc}</p>
                  </div>
                );
              })}
            </div>

          </div>

          {/* RIGHT — Upload zone / staged config / completed runs */}
          <div className="flex flex-col gap-4">
            {!stagedInfo ? (
              <>
                <div
                  onDragOver={handleDragOver}
                  onDragLeave={handleDragLeave}
                  onDrop={handleDrop}
                  onClick={() => fileInputRef.current?.click()}
                  className={`relative group cursor-pointer border-2 border-dashed rounded-2xl p-5 text-center transition-all duration-300 ${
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
                  <div className="flex flex-col items-center justify-center space-y-2.5 max-w-sm mx-auto">
                    <div className="w-11 h-11 rounded-xl bg-gradient-to-tr from-cyan-600/20 to-purple-600/20 border border-cyan-500/30 flex items-center justify-center text-cyan-400 group-hover:scale-110 group-hover:text-cyan-300 transition-all duration-300 shadow-lg shadow-cyan-500/10">
                      <UploadCloud className="w-6 h-6 animate-pulse" />
                    </div>
                    <div className="space-y-1">
                      <h3 className="text-sm font-bold text-slate-100">
                        Drag &amp; drop or browse
                      </h3>
                      <p className="text-xs text-slate-400">
                        GenBank (<span className="font-mono text-cyan-400">.gbk / .gbff</span>), FASTA + GFF3 (<span className="font-mono text-cyan-400">.fasta / .gff3</span>), or archive (<span className="font-mono text-cyan-400">.zip</span>)
                      </p>
                    </div>
                  </div>

                  {isUploading && (
                    <div className="absolute inset-0 bg-dark-950/80 backdrop-blur-xs rounded-2xl flex items-center justify-center gap-3 text-cyan-400 font-semibold text-sm">
                      <div className="w-5 h-5 border-2 border-cyan-400 border-t-transparent rounded-full animate-spin" />
                      <span>Uploading and staging genome…</span>
                    </div>
                  )}
                </div>

                {/* Completed runs — below drop zone */}
                <div className="bg-dark-950/60 border border-slate-800 rounded-2xl p-4 space-y-2.5 flex-1">
                  <div className="flex items-center gap-2 pb-2 border-b border-slate-800">
                    <Database className="w-3.5 h-3.5 text-cyan-400" />
                    <span className="text-[11px] font-bold uppercase tracking-wider text-slate-300">
                      Completed Runs
                    </span>
                    <span className="ml-auto text-[10px] font-mono text-slate-500">{availableSamples.length} dataset{availableSamples.length !== 1 ? 's' : ''}</span>
                  </div>
                  {availableSamples.length === 0 ? (
                    <p className="text-[11px] text-slate-500 text-center py-3">No processed runs yet — upload a genome above.</p>
                  ) : (
                    <div className="space-y-1.5 max-h-40 overflow-y-auto scrollbar-thin pr-1">
                      {availableSamples.map((s) => (
                        <div
                          key={s.id}
                          onClick={() => { loadSampleById(s.id); navigate('#/dashboard'); }}
                          className="flex items-center justify-between p-2.5 rounded-xl bg-dark-900 border border-slate-800 hover:border-cyan-500/60 hover:bg-dark-850 cursor-pointer transition group"
                        >
                          <div className="min-w-0 pr-2">
                            <div className="text-xs font-semibold text-slate-200 group-hover:text-cyan-300 transition truncate font-mono">
                              {s.id}
                            </div>
                            {(s.organism || s.strain) && (
                              <div className="text-[10px] text-slate-400 truncate mt-0.5">
                                (<em className="text-slate-300">{s.organism}</em>
                                {s.organism && s.strain && ' '}
                                {s.strain && <span>{s.strain}</span>})
                              </div>
                            )}
                          </div>
                          <span className="text-[10px] text-cyan-400 font-mono shrink-0">Load →</span>
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              </>
            ) : (
              /* STAGED GENOME CONFIGURATION CARD */
              <div className="bg-dark-900/90 border-2 border-cyan-500/50 rounded-2xl p-5 shadow-2xl shadow-cyan-500/10 space-y-5">
                {/* File header */}
                <div className="flex items-center justify-between gap-3 pb-3 border-b border-slate-800">
                  <div className="flex items-center gap-3">
                    <div className="w-10 h-10 rounded-xl bg-cyan-500/20 border border-cyan-400/40 flex items-center justify-center text-cyan-400 shrink-0">
                      {stagedInfo.filename.endsWith('.zip') ? <Archive className="w-5 h-5" /> : <Dna className="w-5 h-5" />}
                    </div>
                    <div>
                      <div className="flex items-center gap-2">
                        <span className="text-sm font-bold text-white">{stagedInfo.filename}</span>
                        <span className="px-1.5 py-0.5 rounded text-[10px] font-mono font-bold bg-cyan-950 border border-cyan-800 text-cyan-300">
                          {stagedInfo.detected_format}
                        </span>
                      </div>
                      <p className="text-[11px] text-slate-400 font-mono">
                        {(stagedInfo.size_bytes / (1024 * 1024)).toFixed(2)} MB &bull; {stagedInfo.files.length} file(s)
                      </p>
                    </div>
                  </div>
                  <button
                    onClick={() => setStagedInfo(null)}
                    className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg bg-dark-800 hover:bg-rose-950/40 text-slate-400 hover:text-rose-300 border border-slate-700 hover:border-rose-800 text-xs font-medium transition cursor-pointer"
                  >
                    <RotateCcw className="w-3 h-3" />
                    Replace
                  </button>
                </div>

                {/* Parameters */}
                <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
                  <div className="space-y-1">
                    <label className="text-xs font-bold text-slate-300">Sample ID</label>
                    <input
                      type="text"
                      value={sampleName}
                      onChange={(e) => setSampleName(e.target.value)}
                      className="w-full bg-dark-950 border border-slate-700 rounded-lg px-3 py-1.5 text-xs font-mono text-cyan-300 focus:outline-hidden focus:border-cyan-500"
                      placeholder="e.g. Penicillium_ucsense_S1"
                    />
                  </div>
                  <div className="space-y-1">
                    <label className="text-xs font-bold text-slate-300 flex items-center gap-1">
                      <Sliders className="w-3 h-3 text-emerald-400" /> Mining Suite
                    </label>
                    <select
                      value={selectedTools}
                      onChange={(e) => setSelectedTools(e.target.value)}
                      className="w-full bg-dark-950 border border-slate-700 rounded-lg px-3 py-1.5 text-xs text-slate-200 focus:outline-hidden focus:border-cyan-500 cursor-pointer"
                    >
                      <option value="antismash,corefinder">antiSMASH + CoreFinder (Recommended)</option>
                      <option value="all">All 8 Mining Tools (Ensemble)</option>
                      <option value="antismash">antiSMASH only (Fast)</option>
                      <option value="antismash,fbgm,corefinder,cassis,starfish">Deep Mining (f-BGM + CASSIS)</option>
                    </select>
                  </div>
                  <div className="space-y-1">
                    <div className="flex items-center justify-between">
                      <label className="text-xs font-bold text-slate-300 flex items-center gap-1">
                        <Cpu className="w-3 h-3 text-purple-400" /> CPU Threads
                      </label>
                      <span className="text-xs font-mono font-bold text-cyan-400">{cpus}</span>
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
                  </div>
                </div>

                {/* Launch */}
                <div className="flex items-center justify-between gap-4 bg-dark-950/60 p-3 rounded-xl border border-slate-800">
                  <div className="flex items-center gap-2 text-xs text-slate-300">
                    <div className="w-2 h-2 rounded-full bg-emerald-400 animate-pulse" />
                    Ready to execute <strong className="text-white">Steps 1 → 4</strong> sequentially
                  </div>
                  <button
                    onClick={handleStartPipeline}
                    disabled={isLaunching}
                    className="inline-flex items-center gap-2 px-5 py-2.5 rounded-xl bg-gradient-to-r from-cyan-500 via-emerald-500 to-purple-600 hover:from-cyan-400 hover:to-purple-500 text-slate-950 font-black text-xs shadow-xl shadow-cyan-500/25 transition-all transform hover:-translate-y-0.5 cursor-pointer disabled:opacity-50 disabled:cursor-not-allowed whitespace-nowrap"
                  >
                    {isLaunching ? (
                      <>
                        <div className="w-3.5 h-3.5 border-2 border-slate-950 border-t-transparent rounded-full animate-spin" />
                        Initializing…
                      </>
                    ) : (
                      <>
                        <Play className="w-3.5 h-3.5 fill-slate-950" />
                        Start Pipeline (Steps 1–4) →
                      </>
                    )}
                  </button>
                </div>
              </div>
            )}

            {/* Error alert */}
            {uploadError && (
              <div className="p-4 bg-rose-950/40 border border-rose-800/80 rounded-xl flex items-start gap-3 text-rose-300 text-xs">
                <AlertCircle className="w-4 h-4 shrink-0 text-rose-400 mt-0.5" />
                <div>
                  <div className="font-bold text-rose-200 mb-1">Validation Notice</div>
                  <p className="leading-relaxed">{uploadError}</p>
                </div>
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  );
};
