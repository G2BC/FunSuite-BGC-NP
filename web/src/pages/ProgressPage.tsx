import React, { useState, useEffect, useRef } from 'react';
import {
  Play,
  Pause,
  RotateCcw,
  CheckCircle2,
  Clock,
  Terminal,
  Activity,
  Sparkles,
  Layers,
  ArrowRight,
  ShieldCheck,
  Cpu,
  Check,
  Loader2,
  StopCircle,
  Copy,
  Download,
  AlertCircle,
  CheckCircle,
  X,
  FileArchive,
} from 'lucide-react';
import { useBgcData } from '../context/BgcDataContext';
import {
  getPipelineStatus,
  getPipelineLogs,
  stopPipeline,
  getResultsDownloadUrl,
  ToolTelemetry,
  JobState,
} from '../services/api';

const DEFAULT_TOOLS: ToolTelemetry[] = [
  // STEP 1
  {
    id: 'antismash',
    name: 'antiSMASH 8.0',
    step: 1,
    stageName: 'Step 1: BGC Mining',
    status: 'completed',
    duration: '4m 12s',
    outputArtifact: 'antismash/*.region*.gbk',
    logSnippet: '[antiSMASH] Identified 46 candidate regions on scaffold WIWV01000001-000232.',
  },
  {
    id: 'fbgm',
    name: 'f-BGM (Deep Learning)',
    step: 1,
    stageName: 'Step 1: BGC Mining',
    status: 'completed',
    duration: '1m 45s',
    outputArtifact: 'fbgm/fbgm_predictions.json',
    logSnippet: '[f-BGM] Evaluated 18,400 windows with f-ESM2 deep learning representations.',
  },
  {
    id: 'toucan',
    name: 'TOUCAN (Supervised ML)',
    step: 1,
    stageName: 'Step 1: BGC Mining',
    status: 'completed',
    duration: '38s',
    outputArtifact: 'toucan/toucan_candidates.bed',
    logSnippet: '[TOUCAN] Multi-layer perceptron Pfam window scanner completed.',
  },
  {
    id: 'funbgcex',
    name: 'funbgcex (Domain-Less)',
    step: 1,
    stageName: 'Step 1: BGC Mining',
    status: 'completed',
    duration: '42s',
    outputArtifact: 'funbgcex/funbgcex_clusters.json',
    logSnippet: '[funbgcex] Queried 12 non-canonical enzyme motifs against FunBGCs.',
  },
  {
    id: 'cassis',
    name: 'CASSIS & SMIPS',
    step: 1,
    stageName: 'Step 1: BGC Mining',
    status: 'completed',
    duration: '1m 15s',
    outputArtifact: 'cassis/cassis_boundaries.gff3',
    logSnippet: '[CASSIS] Delimited promoter motifs and predicted precise island-gap borders.',
  },
  {
    id: 'starfish',
    name: 'Starfish (Mobilome/HGT)',
    step: 1,
    stageName: 'Step 1: BGC Mining',
    status: 'completed',
    duration: '22s',
    outputArtifact: 'starfish/starfish_elements.tsv',
    logSnippet: '[Starfish] Discovered 4 Starship giant mobile elements; 3 BGCs mobilized as cargo.',
  },
  {
    id: 'icsbgc',
    name: 'icsBGC (Isocyanide Synthases)',
    step: 1,
    stageName: 'Step 1: BGC Mining',
    status: 'completed',
    duration: '28s',
    outputArtifact: 'icsbgc/icsbgc_predictions.tsv',
    logSnippet: '[icsBGC] Discovered PF05141 isocyanide synthase promoter motifs and boundaries.',
  },
  {
    id: 'combgc',
    name: 'comBGC Consensus Merger',
    step: 1,
    stageName: 'Step 1: BGC Mining',
    status: 'completed',
    duration: '18s',
    outputArtifact: 'consolidated/fungi_bgc_consolidated.json',
    logSnippet: '[comBGC] Merged multi-tool coordinates into 46 consensus clusters.',
  },
  {
    id: 'bigscape',
    name: 'BiG-SCAPE 2.0 (GCF Networks)',
    step: 1,
    stageName: 'Step 1: BGC Mining',
    status: 'completed',
    duration: '1m 08s',
    outputArtifact: 'bigscape/Network_Annotations_Full.tsv',
    logSnippet: '[BiG-SCAPE] Clustered 46 BGCs into 38 Gene Cluster Families (cutoff c=0.30).',
  },
  {
    id: 'corefinder',
    name: 'CoreFinder (ESM-2/RoBERTa)',
    step: 1,
    stageName: 'Step 1: BGC Mining',
    status: 'completed',
    duration: '54s',
    outputArtifact: 'corefinder/corefinder_tokens.tsv',
    logSnippet: '[CoreFinder] Tagged 112 core biosynthetic enzyme tokens across 46 clusters.',
  },

  // STEP 2
  {
    id: 'tractability',
    name: 'Tractability Gate',
    step: 2,
    stageName: 'Step 2: Structure Prediction',
    status: 'completed',
    duration: '4s',
    outputArtifact: 'structures/tractability_audit.json',
    logSnippet: '[Tractability Gate] 14 Tier A eligible (NRPS/PKS/RiPP); 32 non-collinear bypassed.',
  },
  {
    id: 'maspr',
    name: 'MASPR (ESM-2 A-Domains)',
    step: 2,
    stageName: 'Step 2: Structure Prediction',
    status: 'completed',
    duration: '1m 24s',
    outputArtifact: 'structures/maspr_predictions.tsv',
    logSnippet: '[MASPR] Inferred 28 A-domain amino acid substrate specificities.',
  },
  {
    id: 'ripp',
    name: 'Fungal RiPP Precursor Hunter',
    step: 2,
    stageName: 'Step 2: Structure Prediction',
    status: 'completed',
    duration: '15s',
    outputArtifact: 'structures/ripp_precursors.json',
    logSnippet: '[RiPP Hunter] Identified MSDIN amatoxin smORF and prolyl macrocyclase cleavage.',
  },
  {
    id: 'raichu',
    name: 'RAIChU Enzymatic Synthesis',
    step: 2,
    stageName: 'Step 2: Structure Prediction',
    status: 'completed',
    duration: '48s',
    outputArtifact: 'structures/raichu/*.svg, step2_predictions.json',
    logSnippet: '[RAIChU] Synthesized 14 2D SMILES and rendered publication-quality vector SVGs.',
  },
  {
    id: 'bgcmap',
    name: 'BGC-MAP Cross-Modal Match',
    step: 2,
    stageName: 'Step 2: Structure Prediction',
    status: 'completed',
    duration: '1m 10s',
    outputArtifact: 'structures/bgc_map_rankings.tsv',
    logSnippet: '[BGC-MAP] 9-model ensemble scored P(SMILES | BGC) across candidate structures.',
  },

  // STEP 3
  {
    id: 'classyfire',
    name: 'ClassyFire (ChemOnt)',
    step: 3,
    stageName: 'Step 3: Chemical Classification',
    status: 'completed',
    duration: '12s',
    outputArtifact: 'classification/classyfire.json',
    logSnippet: '[ClassyFire] Assigned ChemOnt Superclass and Class to predicted SMILES.',
  },
  {
    id: 'npclassifier',
    name: 'NPClassifier',
    step: 3,
    stageName: 'Step 3: Chemical Classification',
    status: 'completed',
    duration: '16s',
    outputArtifact: 'classification/npclassifier.json',
    logSnippet: '[NPClassifier] Deep graph classifier resolved natural product pathways.',
  },
  {
    id: 'bgcmac',
    name: 'BGC-MAC (Biosynthetic Ensemble)',
    step: 3,
    stageName: 'Step 3: Chemical Classification',
    status: 'completed',
    duration: '1m 02s',
    outputArtifact: 'classification/chemical_classification.tsv',
    logSnippet: '[BGC-MAC] Multi-attention ensemble predicted 6-class biosynthetic probabilities.',
  },

  // STEP 4
  {
    id: 'admet',
    name: 'ADMET-AI Suite',
    step: 4,
    stageName: 'Step 4: Bioactivity & Properties',
    status: 'completed',
    duration: '32s',
    outputArtifact: 'bioactivity/admet_properties.json',
    logSnippet: '[ADMET-AI] Screened 41 pharmacokinetic metrics (LogP, TPSA, QED, Lipinski).',
  },
  {
    id: 'deeppk',
    name: 'Deep-PK GNN',
    step: 4,
    stageName: 'Step 4: Bioactivity & Properties',
    status: 'completed',
    duration: '26s',
    outputArtifact: 'bioactivity/deeppk_predictions.tsv',
    logSnippet: '[Deep-PK] Predicted excretion clearance and organ cytotoxicity profiles.',
  },
  {
    id: 'riedling',
    name: 'Riedling et al. Fungal Model',
    step: 4,
    stageName: 'Step 4: Bioactivity & Properties',
    status: 'completed',
    duration: '19s',
    outputArtifact: 'bioactivity/step4_bioactivity.json',
    logSnippet: '[Riedling Model] Scored antifungal, antibacterial, and cytotoxic propensities.',
  },
];

export const ProgressPage: React.FC<{ navigate: (route: string) => void }> = ({ navigate }) => {
  const { activeSampleName, loadSampleById } = useBgcData();
  const [activeJobId, setActiveJobId] = useState<string | null>(() => {
    return sessionStorage.getItem('funsuite_active_job_id');
  });

  const [activeJob, setActiveJob] = useState<JobState | null>(null);
  const [tools, setTools] = useState<ToolTelemetry[]>(() =>
    DEFAULT_TOOLS.map((t) => ({ ...t, status: 'pending', duration: undefined, logSnippet: undefined }))
  );
  const [activeStepIndex, setActiveStepIndex] = useState<number>(1);
  const [progressPercent, setProgressPercent] = useState<number>(() => {
    const saved = sessionStorage.getItem('funsuite_active_job_progress');
    return saved ? Number(saved) : 0;
  });
  const [jobStatus, setJobStatus] = useState<string>(() => {
    return (
      sessionStorage.getItem('funsuite_active_job_status') ||
      (sessionStorage.getItem('funsuite_active_job_id') ? 'running' : 'idle')
    );
  });
  const [logLines, setLogLines] = useState<string[]>([]);
  const [autoScroll, setAutoScroll] = useState<boolean>(true);
  const [isStopping, setIsStopping] = useState<boolean>(false);
  const [copiedLogs, setCopiedLogs] = useState<boolean>(false);
  const [showCompletionAlert, setShowCompletionAlert] = useState<boolean>(false);
  const [hasAlerted, setHasAlerted] = useState<boolean>(false);

  const consoleRef = useRef<HTMLDivElement>(null);
  const logOffsetRef = useRef<number>(0);
  const completedHandledRef = useRef<boolean>(false);
  const pollIntervalRef = useRef<ReturnType<typeof setInterval> | null>(null);

  // Poll Backend REST API for live job telemetry
  useEffect(() => {
    let isMounted = true;

    const fetchTelemetry = async () => {
      try {
        const statusRes = await getPipelineStatus(activeJobId || undefined);
        if (!isMounted) return;

        if (statusRes.job) {
          const job = statusRes.job;
          setActiveJob(job);
          setJobStatus(job.status);
          sessionStorage.setItem('funsuite_active_job_status', job.status);
          setActiveStepIndex(job.current_step || 1);
          setProgressPercent(job.progress_percent || 0);
          sessionStorage.setItem('funsuite_active_job_progress', String(job.progress_percent || 0));

          if (job.tools && job.tools.length > 0) {
            setTools(job.tools);
          }

          // Fetch incremental logs
          const logsRes = await getPipelineLogs(job.id, logOffsetRef.current);
          if (logsRes.lines && logsRes.lines.length > 0) {
            setLogLines((prev) => [...prev, ...logsRes.lines]);
            logOffsetRef.current = logsRes.offset;
          }

          // Show completion alert when execution ends (safely triggered once per job)
          if (job.status === 'completed') {
            const alertKey = `funsuite_job_alerted_${job.id}`;
            const alreadyAlerted = sessionStorage.getItem(alertKey) === 'true';

            if (!completedHandledRef.current && !alreadyAlerted) {
              completedHandledRef.current = true;
              sessionStorage.setItem(alertKey, 'true');
              setShowCompletionAlert(true);
              setHasAlerted(true);
            } else {
              completedHandledRef.current = true;
            }

            if (job.sample_name) {
              // Silently preload in background so dataset is ready when user clicks Explore Results
              loadSampleById(job.sample_name, { silent: true }).catch(() => {});
            }

            // Stop polling once the job is completed
            if (pollIntervalRef.current) {
              clearInterval(pollIntervalRef.current);
              pollIntervalRef.current = null;
            }
          } else if (job.status === 'failed' || job.status === 'cancelled') {
            if (pollIntervalRef.current) {
              clearInterval(pollIntervalRef.current);
              pollIntervalRef.current = null;
            }
          }
        } else {
          // If no job is active or running, redirect to home (page only shown during execution)
          if (!activeJobId && isMounted) {
            navigate('#/');
          }
        }
      } catch {
        // Backend not serving a live job
      }
    };

    fetchTelemetry();
    pollIntervalRef.current = setInterval(fetchTelemetry, 1500);

    return () => {
      isMounted = false;
      if (pollIntervalRef.current) {
        clearInterval(pollIntervalRef.current);
        pollIntervalRef.current = null;
      }
    };
  }, [activeJobId, loadSampleById, navigate]);

  // Autoscroll terminal
  useEffect(() => {
    if (autoScroll && consoleRef.current) {
      consoleRef.current.scrollTop = consoleRef.current.scrollHeight;
    }
  }, [logLines, autoScroll]);

  const handleStopPipeline = async () => {
    if (!activeJob) return;
    setIsStopping(true);
    try {
      await stopPipeline(activeJob.id);
      setJobStatus('cancelled');
      sessionStorage.setItem('funsuite_active_job_status', 'cancelled');
      if (pollIntervalRef.current) {
        clearInterval(pollIntervalRef.current);
        pollIntervalRef.current = null;
      }
    } finally {
      setIsStopping(false);
    }
  };

  const handleCopyLogs = () => {
    navigator.clipboard.writeText(logLines.join('\n'));
    setCopiedLogs(true);
    setTimeout(() => setCopiedLogs(false), 2000);
  };

  const handleDownloadZip = () => {
    const sample = activeJob?.sample_name || activeSampleName;
    if (!sample) return;
    const url = getResultsDownloadUrl(sample, activeJob?.id);
    const a = document.createElement('a');
    a.href = url;
    a.download = `${sample}_results_and_logs.zip`;
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
  };

  const handleViewResults = async () => {
    const sampleId = activeJob?.sample_name || activeSampleName;
    try {
      await loadSampleById(sampleId);
    } catch {
      // ignore
    }
    navigate('#/dashboard');
  };

  const stepMeta = [
    {
      step: 1,
      title: 'BGC Mining & Mobilome',
      badge: 'Step 1',
      tools: 'antiSMASH 8, f-BGM, TOUCAN, funbgcex, CASSIS, SMIPS, Starfish, comBGC, BiG-SCAPE 2, CoreFinder (optional)',
      color: 'cyan',
    },
    {
      step: 2,
      title: 'Chemical Structure Prediction',
      badge: 'Step 2',
      tools: 'Tractability Gate, MASPR (ESM-2), RiPP Hunter, RAIChU Enzymatic Synthesis, BGC-MAP',
      color: 'emerald',
    },
    {
      step: 3,
      title: 'Chemical Classification',
      badge: 'Step 3',
      tools: 'ClassyFire (ChemOnt), NPClassifier Pathways, BGC-MAC Multi-Attention Ensemble',
      color: 'purple',
    },
    {
      step: 4,
      title: 'Bioactivity & ADMET',
      badge: 'Step 4',
      tools: 'ADMET-AI Suite, Deep-PK Clearance & Cytotoxicity, Riedling Fungal Bioactivity Radar',
      color: 'amber',
    },
  ];

  const currentStepTools = tools.filter((t) => t.step === activeStepIndex);
  const sampleDisplayName = activeJob?.sample_name || activeSampleName;

  return (
    <div className="space-y-8 pb-12">
      {/* COMPLETION ALERT MODAL */}
      {showCompletionAlert && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/70 backdrop-blur-sm animate-in fade-in duration-200">
          <div className="relative w-full max-w-lg rounded-3xl bg-white dark:bg-dark-900 border-2 border-emerald-500/60 p-6 sm:p-8 shadow-2xl shadow-emerald-500/20 space-y-6">
            {/* Close button */}
            <button
              type="button"
              onClick={() => setShowCompletionAlert(false)}
              className="absolute top-4 right-4 p-2 rounded-xl text-slate-500 dark:text-slate-400 hover:text-slate-900 dark:hover:text-white hover:bg-slate-100 dark:hover:bg-dark-800 transition cursor-pointer focus-visible:ring-2 focus-visible:ring-cyan-500 focus-visible:outline-hidden"
              title="Dismiss alert"
              aria-label="Dismiss completion alert"
            >
              <X className="w-5 h-5" aria-hidden="true" />
            </button>

            {/* Header Icon & Title */}
            <div className="flex items-start gap-4">
              <div className="w-12 h-12 rounded-2xl bg-emerald-100 dark:bg-emerald-500/20 border border-emerald-300 dark:border-emerald-500/40 flex items-center justify-center text-emerald-700 dark:text-emerald-400 shrink-0 shadow-sm">
                <CheckCircle2 className="w-7 h-7" aria-hidden="true" />
              </div>
              <div>
                <div className="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full bg-emerald-100 dark:bg-emerald-950 border border-emerald-300 dark:border-emerald-800 text-emerald-800 dark:text-emerald-400 text-[10px] font-mono font-bold uppercase tracking-wider mb-1">
                  Pipeline Complete
                </div>
                <h2 className="text-xl sm:text-2xl font-black text-slate-900 dark:text-white tracking-tight">
                  Execution Finished Successfully!
                </h2>
                <p className="text-xs text-slate-600 dark:text-slate-400 mt-1 font-mono">
                  Sample: <strong className="text-cyan-700 dark:text-cyan-300">{sampleDisplayName}</strong>
                </p>
              </div>
            </div>

            {/* Content Box */}
            <div className="p-4 rounded-2xl bg-slate-50 dark:bg-dark-950/80 border border-slate-200 dark:border-slate-800 space-y-2.5 text-xs text-slate-700 dark:text-slate-300">
              <p className="leading-relaxed">
                All <strong>4 pipeline steps</strong> have completed: BGC coordinates consolidated, 2D RAIChU chemical structures synthesized, ChemOnt taxonomies classified, and ADMET pharmacokinetic profiles scored.
              </p>
              <div className="flex items-center gap-2 pt-1 text-[11px] font-mono text-emerald-700 dark:text-emerald-400 font-semibold">
                <FileArchive className="w-4 h-4 shrink-0" aria-hidden="true" />
                <span>Full results package + complete execution logs are ready for download.</span>
              </div>
            </div>

            {/* Actions */}
            <div className="flex flex-col sm:flex-row items-stretch sm:items-center gap-3 pt-2">
              <button
                type="button"
                onClick={handleDownloadZip}
                className="flex-1 inline-flex items-center justify-center gap-2 px-5 py-3 rounded-xl bg-gradient-to-r from-emerald-500 via-teal-500 to-cyan-500 hover:from-emerald-400 hover:to-cyan-400 text-slate-950 font-black text-xs sm:text-sm shadow-xl shadow-emerald-500/25 transition cursor-pointer transform hover:-translate-y-0.5 focus-visible:ring-2 focus-visible:ring-cyan-500 focus-visible:outline-hidden"
              >
                <Download className="w-4 h-4" aria-hidden="true" />
                <span>Download Results &amp; Logs (.zip)</span>
              </button>

              <button
                type="button"
                onClick={handleViewResults}
                className="inline-flex items-center justify-center gap-1.5 px-4 py-3 rounded-xl bg-slate-100 hover:bg-slate-200 text-slate-800 dark:bg-dark-800 dark:hover:bg-dark-750 dark:text-slate-200 dark:hover:text-white border border-slate-300 dark:border-slate-700 text-xs font-bold transition cursor-pointer focus-visible:ring-2 focus-visible:ring-cyan-500 focus-visible:outline-hidden"
              >
                <span>Explore Results &rarr;</span>
              </button>
            </div>
          </div>
        </div>
      )}

      {/* HEADER & RUNTIME STATUS BANNER */}
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4 p-6 rounded-3xl bg-white dark:bg-gradient-to-r dark:from-dark-900 dark:via-dark-900 dark:to-dark-950 border border-slate-200 dark:border-slate-800 shadow-xl">
        <div className="space-y-1.5">
          <div className="flex items-center gap-2.5">
            <div className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full bg-cyan-100 dark:bg-cyan-950/60 border border-cyan-300 dark:border-cyan-800/80 text-cyan-800 dark:text-cyan-300 text-xs font-mono font-semibold">
              <Activity className="w-3.5 h-3.5 text-cyan-600 dark:text-cyan-400" aria-hidden="true" />
              <span>Pipeline Telemetry &amp; Execution Monitor</span>
            </div>
            <span
              className={`px-2.5 py-0.5 rounded-full text-xs font-mono font-bold uppercase ${
                jobStatus === 'completed'
                  ? 'bg-emerald-100 text-emerald-800 border border-emerald-300 dark:bg-emerald-950/80 dark:text-emerald-300 dark:border-emerald-800'
                  : jobStatus === 'running'
                  ? 'bg-cyan-100 text-cyan-800 border border-cyan-300 dark:bg-cyan-950/80 dark:text-cyan-300 dark:border-cyan-800 animate-pulse'
                  : jobStatus === 'cancelled'
                  ? 'bg-amber-100 text-amber-800 border border-amber-300 dark:bg-amber-950/80 dark:text-amber-300 dark:border-amber-800'
                  : jobStatus === 'idle'
                  ? 'bg-slate-100 text-slate-700 border border-slate-300 dark:bg-slate-800 dark:text-slate-300 dark:border-slate-700'
                  : 'bg-rose-100 text-rose-800 border border-rose-300 dark:bg-rose-950/80 dark:text-rose-300 dark:border-rose-800'
              }`}
            >
              {jobStatus}
            </span>
          </div>

          <h1 className="text-xl sm:text-2xl font-black text-slate-900 dark:text-white tracking-tight">
            Execution Telemetry:{' '}
            <span className="text-cyan-600 dark:text-cyan-400 font-mono">
              {sampleDisplayName || 'Standby (Ready for Execution)'}
            </span>
          </h1>
          <p className="text-xs text-slate-600 dark:text-slate-400 font-mono">
            Full 4-Step Pipeline &bull; antiSMASH 8 &bull; RAIChU SMILES/SVGs &bull; BGC-MAC &bull; ADMET-AI
          </p>
        </div>

        {/* Global Progress & Actions */}
        <div className="flex flex-wrap items-center gap-3 shrink-0">
          <div className="px-4 py-2.5 rounded-2xl bg-slate-50 dark:bg-dark-950 border border-slate-200 dark:border-slate-800 text-center min-w-28">
            <div className="text-xs text-slate-600 dark:text-slate-400 font-mono">Overall Progress</div>
            <div className="text-xl font-mono font-black text-cyan-600 dark:text-cyan-400">{progressPercent}%</div>
          </div>

          {jobStatus === 'idle' && (
            <button
              type="button"
              onClick={() => navigate('#/')}
              className="inline-flex items-center gap-2 px-5 py-2.5 rounded-xl bg-gradient-to-r from-cyan-500 to-indigo-500 hover:from-cyan-400 hover:to-indigo-400 text-slate-950 font-black text-xs sm:text-sm shadow-lg shadow-cyan-500/25 transition cursor-pointer focus-visible:ring-2 focus-visible:ring-cyan-500 focus-visible:outline-hidden"
            >
              <span>Start Pipeline on Home &rarr;</span>
            </button>
          )}

          {jobStatus === 'running' && (
            <button
              type="button"
              onClick={handleStopPipeline}
              disabled={isStopping}
              className="inline-flex items-center gap-2 px-4 py-2.5 rounded-xl bg-rose-100 hover:bg-rose-200 text-rose-800 border border-rose-300 dark:bg-rose-950/50 dark:hover:bg-rose-900/60 dark:text-rose-300 dark:border-rose-800 text-xs font-bold transition cursor-pointer focus-visible:ring-2 focus-visible:ring-cyan-500 focus-visible:outline-hidden"
            >
              <StopCircle className="w-4 h-4 text-rose-600 dark:text-rose-400" aria-hidden="true" />
              <span>{isStopping ? 'Cancelling...' : 'Cancel Job'}</span>
            </button>
          )}

          {jobStatus === 'completed' && (
            <div className="flex items-center gap-2">
              <button
                type="button"
                onClick={handleDownloadZip}
                className="inline-flex items-center gap-2 px-4 py-2.5 rounded-xl bg-gradient-to-r from-emerald-500 to-teal-500 hover:from-emerald-400 hover:to-teal-400 text-slate-950 font-black text-xs sm:text-sm shadow-lg shadow-emerald-500/25 transition cursor-pointer focus-visible:ring-2 focus-visible:ring-cyan-500 focus-visible:outline-hidden"
                title="Download results and logs zip"
              >
                <Download className="w-4 h-4" aria-hidden="true" />
                <span>Download .zip</span>
              </button>
              <button
                type="button"
                onClick={handleViewResults}
                className="inline-flex items-center gap-2 px-4 py-2.5 rounded-xl bg-gradient-to-r from-cyan-500 to-emerald-500 hover:from-cyan-400 hover:to-emerald-400 text-slate-950 font-black text-xs sm:text-sm shadow-lg shadow-cyan-500/25 transition cursor-pointer transform hover:-translate-y-0.5 focus-visible:ring-2 focus-visible:ring-cyan-500 focus-visible:outline-hidden"
              >
                <span>View Results &rarr;</span>
              </button>
            </div>
          )}
        </div>
      </div>

      {/* OVERALL COMPLETION BANNER */}
      {jobStatus === 'completed' && (
        <div className="p-5 rounded-2xl bg-emerald-50 dark:bg-emerald-950/40 border-2 border-emerald-400 dark:border-emerald-500/50 flex flex-col sm:flex-row items-start sm:items-center justify-between gap-4 shadow-md shadow-emerald-500/10">
          <div className="flex items-center gap-3.5">
            <div className="w-10 h-10 rounded-xl bg-emerald-100 dark:bg-emerald-500/20 border border-emerald-300 dark:border-emerald-500/40 flex items-center justify-center text-emerald-700 dark:text-emerald-400 shrink-0">
              <CheckCircle className="w-5 h-5" aria-hidden="true" />
            </div>
            <div>
              <h3 className="text-sm font-bold text-emerald-900 dark:text-emerald-200">
                All 4 Pipeline Steps Completed Successfully!
              </h3>
              <p className="text-xs text-slate-700 dark:text-slate-300 mt-0.5">
                Consolidated dataset generated with 2D RAIChU chemical structures, ChemOnt natural product taxonomies, and ADMET bioactivity radars.
              </p>
            </div>
          </div>
          <div className="flex items-center gap-2.5 shrink-0">
            <button
              type="button"
              onClick={handleDownloadZip}
              className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-gradient-to-r from-emerald-500 to-teal-500 hover:from-emerald-400 hover:to-teal-400 text-slate-950 text-xs font-black transition cursor-pointer shadow-md shadow-emerald-500/20 focus-visible:ring-2 focus-visible:ring-cyan-500 focus-visible:outline-hidden"
            >
              <Download className="w-3.5 h-3.5" aria-hidden="true" />
              <span>Download Results &amp; Logs (.zip)</span>
            </button>
            <button
              type="button"
              onClick={handleViewResults}
              className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-slate-100 hover:bg-slate-200 text-slate-800 dark:bg-dark-800 dark:hover:bg-dark-750 dark:text-slate-200 dark:hover:text-white border border-slate-300 dark:border-slate-700 text-xs font-bold transition cursor-pointer focus-visible:ring-2 focus-visible:ring-cyan-500 focus-visible:outline-hidden"
            >
              <span>Explore Dataset</span>
              <ArrowRight className="w-3.5 h-3.5" aria-hidden="true" />
            </button>
          </div>
        </div>
      )}

      {/* PIPELINE PROGRESS BAR */}
      <div className="space-y-2">
        <div className="flex items-center justify-between text-xs font-mono">
          <span className="text-slate-600 dark:text-slate-400">Sequential Execution Progress</span>
          <span className="text-cyan-600 dark:text-cyan-400 font-bold">{progressPercent}%</span>
        </div>
        <div className="w-full h-3 bg-slate-200 dark:bg-dark-950 rounded-full overflow-hidden border border-slate-300 dark:border-slate-800 p-0.5">
          <div
            className="h-full bg-gradient-to-r from-cyan-500 via-emerald-500 to-purple-500 rounded-full transition-all duration-500"
            style={{ width: `${progressPercent}%` }}
          />
        </div>
      </div>

      {/* 4 STAGE STEPPER BUTTONS */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
        {stepMeta.map((s) => {
          const isCurrent = activeStepIndex === s.step;
          const isPassed = activeStepIndex > s.step || jobStatus === 'completed';

          return (
            <button
              type="button"
              key={s.step}
              onClick={() => setActiveStepIndex(s.step)}
              className={`text-left p-4 rounded-2xl border transition-all cursor-pointer focus-visible:ring-2 focus-visible:ring-cyan-500 focus-visible:outline-hidden ${
                isCurrent
                  ? 'bg-white dark:bg-dark-850 border-cyan-500 shadow-md shadow-cyan-500/10'
                  : isPassed
                  ? 'bg-white dark:bg-dark-900/80 border-slate-200 dark:border-slate-800 hover:border-slate-300 dark:hover:border-slate-700'
                  : 'bg-slate-50 dark:bg-dark-950/60 border-slate-200 dark:border-slate-900 opacity-60'
              }`}
            >
              <div className="flex items-center justify-between mb-2">
                <span className="text-[10px] font-mono font-bold uppercase px-2 py-0.5 rounded-md bg-slate-100 dark:bg-dark-950 border border-slate-300 dark:border-slate-800 text-slate-700 dark:text-slate-300">
                  {s.badge}
                </span>
                {isPassed ? (
                  <CheckCircle2 className="w-4 h-4 text-emerald-600 dark:text-emerald-400" aria-hidden="true" />
                ) : isCurrent ? (
                  <Loader2 className="w-4 h-4 text-cyan-600 dark:text-cyan-400 animate-spin" aria-hidden="true" />
                ) : (
                  <Clock className="w-4 h-4 text-slate-400 dark:text-slate-600" aria-hidden="true" />
                )}
              </div>
              <div className="text-xs font-bold text-slate-900 dark:text-white">{s.title}</div>
              <div className="text-[10px] text-slate-600 dark:text-slate-400 truncate mt-1">{s.tools}</div>
            </button>
          );
        })}
      </div>

      {/* ACTIVE STAGE TOOL MATRIX */}
      <div className="bg-white dark:bg-dark-900/80 border border-slate-200 dark:border-slate-800 rounded-3xl p-6 space-y-4 shadow-xl">
        <div className="flex items-center justify-between border-b border-slate-200 dark:border-slate-800 pb-3">
          <div className="flex items-center gap-2">
            <Layers className="w-4 h-4 text-cyan-600 dark:text-cyan-400" aria-hidden="true" />
            <h3 className="text-sm font-bold text-slate-900 dark:text-white">
              {stepMeta.find((s) => s.step === activeStepIndex)?.title} &bull; Individual Tool Telemetry
            </h3>
          </div>
          <span className="text-xs text-slate-600 dark:text-slate-400 font-mono">
            {currentStepTools.length} tool(s) registered
          </span>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 gap-3.5">
          {currentStepTools.map((tool) => (
            <div
              key={tool.id}
              className={`p-3.5 rounded-xl border transition-all ${
                tool.status === 'completed'
                  ? 'bg-emerald-50/40 dark:bg-dark-950 border-emerald-200 dark:border-emerald-900/60'
                  : tool.status === 'running'
                  ? 'bg-cyan-50/60 dark:bg-cyan-950/20 border-cyan-400 dark:border-cyan-500/60 animate-pulse'
                  : 'bg-slate-50 dark:bg-dark-950/40 border-slate-200 dark:border-slate-800'
              }`}
            >
              <div className="flex items-center justify-between mb-1.5">
                <div className="flex items-center gap-2">
                  <span className="text-xs font-bold text-slate-900 dark:text-slate-100">{tool.name}</span>
                </div>
                <div className="flex items-center gap-2">
                  {tool.duration && (
                    <span className="text-[10px] font-mono text-slate-600 dark:text-slate-500">{tool.duration}</span>
                  )}
                  <span
                    className={`px-2 py-0.5 rounded-md text-[10px] font-mono font-bold uppercase ${
                      tool.status === 'completed'
                        ? 'bg-emerald-100 text-emerald-800 border border-emerald-300 dark:bg-emerald-950 dark:text-emerald-400 dark:border-emerald-800'
                        : tool.status === 'running'
                        ? 'bg-cyan-100 text-cyan-800 border border-cyan-300 dark:bg-cyan-950 dark:text-cyan-400 dark:border-cyan-800'
                        : 'bg-slate-100 text-slate-700 border border-slate-200 dark:bg-dark-900 dark:text-slate-400 dark:border-slate-800'
                    }`}
                  >
                    {tool.status}
                  </span>
                </div>
              </div>

              <div className="text-[11px] text-slate-600 dark:text-slate-400 font-mono leading-relaxed truncate">
                {tool.logSnippet || tool.outputArtifact || 'Awaiting stage execution trigger.'}
              </div>
            </div>
          ))}
        </div>
      </div>

      {/* LIVE STREAMING TERMINAL CONSOLE */}
      <div className="bg-slate-950 border border-slate-800 rounded-3xl overflow-hidden shadow-2xl">
        <div className="bg-slate-900 px-4 py-2.5 border-b border-slate-800 flex items-center justify-between">
          <div className="flex items-center gap-2">
            <Terminal className="w-4 h-4 text-cyan-400" aria-hidden="true" />
            <span className="text-xs font-mono font-bold text-slate-200">
              Live Pipeline Execution Logs (PipelineReporter)
            </span>
          </div>

          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={() => setAutoScroll(!autoScroll)}
              className={`text-[10px] font-mono px-2 py-1 rounded-md border transition cursor-pointer focus-visible:ring-2 focus-visible:ring-cyan-500 focus-visible:outline-hidden ${
                autoScroll
                  ? 'bg-cyan-950 border-cyan-800 text-cyan-300'
                  : 'bg-dark-800 border-slate-700 text-slate-400'
              }`}
            >
              Autoscroll: {autoScroll ? 'ON' : 'OFF'}
            </button>
            <button
              type="button"
              onClick={handleCopyLogs}
              className="p-1 rounded-md bg-dark-800 hover:bg-dark-750 border border-slate-700 text-slate-400 hover:text-slate-200 transition cursor-pointer focus-visible:ring-2 focus-visible:ring-cyan-500 focus-visible:outline-hidden"
              title="Copy terminal logs"
              aria-label="Copy terminal logs"
            >
              {copiedLogs ? <Check className="w-3.5 h-3.5 text-emerald-400" aria-hidden="true" /> : <Copy className="w-3.5 h-3.5" aria-hidden="true" />}
            </button>
          </div>
        </div>

        <div
          ref={consoleRef}
          className="p-4 font-mono text-xs text-slate-300 bg-black/40 h-80 overflow-y-auto space-y-1 scrollbar-thin scrollbar-thumb-slate-800"
        >
          {logLines.length === 0 ? (
            <div className="text-slate-500 italic">No logs recorded yet. Waiting for tool progress...</div>
          ) : (
            logLines.map((line, idx) => (
              <div
                key={idx}
                className={
                  line.includes('ERROR') || line.includes('error')
                    ? 'text-rose-400'
                    : line.includes('✓') || line.includes('Completed') || line.includes('completed')
                    ? 'text-emerald-400'
                    : line.includes('▶ STEP')
                    ? 'text-cyan-300 font-bold'
                    : 'text-slate-400'
                }
              >
                {line}
              </div>
            ))
          )}
        </div>
      </div>
    </div>
  );
};

