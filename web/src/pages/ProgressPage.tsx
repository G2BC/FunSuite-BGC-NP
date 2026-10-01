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
    status: 'pending',
    outputArtifact: 'antismash/*.region*.gbk',
  },
  {
    id: 'fbgm',
    name: 'f-BGM (Deep Learning)',
    step: 1,
    stageName: 'Step 1: BGC Mining',
    status: 'pending',
    outputArtifact: 'fbgm/fbgm_predictions.json',
  },
  {
    id: 'funbgcex',
    name: 'funbgcex (Domain-Less)',
    step: 1,
    stageName: 'Step 1: BGC Mining',
    status: 'pending',
    outputArtifact: 'funbgcex/funbgcex_clusters.json',
  },
  {
    id: 'smips',
    name: 'SMIPS (anchor genes from InterProScan domains)',
    step: 1,
    stageName: 'Step 1: BGC Mining',
    status: 'pending',
    outputArtifact: 'smips/<sample>_smips_anchors.txt',
  },
  {
    id: 'cassis',
    name: 'CASSIS (cluster borders around anchor genes)',
    step: 1,
    stageName: 'Step 1: BGC Mining',
    status: 'pending',
    outputArtifact: 'cassis/<sample>_cassis_runs.json',
  },
  {
    id: 'starfish',
    name: 'starfish (candidate captains, one genome)',
    step: 1,
    stageName: 'Step 1: BGC Mining',
    status: 'pending',
    outputArtifact: 'starfish/funsuite_starfish_run.json',
  },
  {
    id: 'icsbgc',
    // Every anchor delimited by cassis.pl, or the anchor scan alone (T71); the server fills the
    // card with the loci counted per boundary_method from <sample>_ics_summary.json.
    name: 'icsBGC (PF05141 anchors; cassis.pl borders or anchor scan only)',
    step: 1,
    stageName: 'Step 1: BGC Mining',
    status: 'pending',
    outputArtifact: 'icsbgc/<sample>_ics_summary.json',
  },
  {
    id: 'consensus',
    name: 'FunSuite Consensus Merger (FunSuite heuristic)',
    step: 1,
    stageName: 'Step 1: BGC Mining',
    status: 'pending',
    outputArtifact: 'consolidated/fungi_bgc_consolidated.json',
  },
  {
    id: 'bigscape',
    name: 'BiG-SCAPE 2.0 (GCF Networks)',
    step: 1,
    stageName: 'Step 1: BGC Mining',
    status: 'pending',
    outputArtifact: 'bigscape/Network_Annotations_Full.tsv',
  },
  {
    id: 'corefinder',
    name: 'CoreFinder (ESM-2/RoBERTa)',
    step: 1,
    stageName: 'Step 1: BGC Mining',
    status: 'pending',
    outputArtifact: 'corefinder/corefinder_tokens.tsv',
  },

  // STEP 2
  {
    id: 'tractability',
    name: 'Tractability Gate (FunSuite rule)',
    step: 2,
    stageName: 'Step 2: Structure Prediction',
    status: 'pending',
    outputArtifact: 'structures/tractability_audit.json',
  },
  {
    id: 'stachelhaus_nn',
    name: 'Stachelhaus-NN (A-domain code matcher, FunSuite heuristic)',
    step: 2,
    stageName: 'Step 2: Structure Prediction',
    status: 'pending',
    outputArtifact: 'structures/stachelhaus_nn_predictions.tsv',
  },
  {
    id: 'ripp',
    name: 'Fungal RiPP Precursor Hunter',
    step: 2,
    stageName: 'Step 2: Structure Prediction',
    status: 'pending',
    outputArtifact: 'structures/ripp_precursors.json',
  },
  {
    id: 'raichu',
    name: 'RAIChU Enzymatic Synthesis',
    step: 2,
    stageName: 'Step 2: Structure Prediction',
    status: 'pending',
    outputArtifact: 'structures/raichu/*.svg, step2_predictions.json',
  },
  {
    id: 'bgcmap',
    name: 'BGC-MAP Cross-Modal Match',
    step: 2,
    stageName: 'Step 2: Structure Prediction',
    status: 'pending',
    outputArtifact: 'structures/bgc_map_rankings.tsv',
  },

  // STEP 3
  {
    id: 'bgcmac',
    name: 'BGC-MAC (Biosynthetic Ensemble)',
    step: 3,
    stageName: 'Step 3: Chemical Classification',
    status: 'pending',
    outputArtifact: 'classification/chemical_classification.tsv',
  },
  // CHAMOIS (T51) is opt-in (T101): its card reads "not requested" (bypassed) unless the launcher's
  // box was ticked, so no card may claim it ran when it did not (T11). It runs locally: nothing is
  // sent anywhere. Its artifact is the Step 3 report, which holds the `chamois` blocks.
  {
    id: 'chamois',
    name: 'CHAMOIS (ChemOnt classes from the BGC genes, local; optional)',
    step: 3,
    stageName: 'Step 3: Chemical Classification',
    status: 'pending',
    outputArtifact: 'classification/step3_classification.json',
  },

  // STEP 4: PIKAChU (molecular weight from the predicted SMILES) and ADMET-AI (T40: the
  // upstream admet_predict command per unique SMILES). Deep-PK (T91) is opt-in (T95): its card
  // reads "not requested" (bypassed) unless the launcher's box was ticked, so no card may claim
  // it ran when nothing was sent (T11). Its artifact is the Step 4 report, which holds the answers.
  {
    id: 'pikachu',
    name: 'PIKAChU (molecular weight from SMILES)',
    step: 4,
    stageName: 'Step 4: Bioactivity & Properties',
    status: 'pending',
    outputArtifact: 'bioactivity/bioactivity_predictions.tsv',
  },
  {
    id: 'admet_ai',
    name: 'ADMET-AI (physicochemical & ADMET endpoints from SMILES)',
    step: 4,
    stageName: 'Step 4: Bioactivity & Properties',
    status: 'pending',
    outputArtifact: 'bioactivity/admet_ai/admet_ai_predictions.csv',
  },
  {
    id: 'deeppk',
    name: 'Deep-PK (pharmacokinetics & toxicity, external server; optional)',
    step: 4,
    stageName: 'Step 4: Bioactivity & Properties',
    status: 'pending',
    outputArtifact: 'bioactivity/step4_bioactivity.json',
  },
];

// The opt-in tools (CHAMOIS, T101; Deep-PK, T95) and how the completion text names them.
const OPTIONAL_TOOL_LABELS: Record<string, string> = {
  chamois: 'CHAMOIS ChemOnt classes from the BGC genes',
  deeppk: 'Deep-PK pharmacokinetic and toxicity endpoints',
};

// The problems a finished job survived (T116), one per line: the same text is in the job log.
const JobWarningList: React.FC<{ warnings: string[] }> = ({ warnings }) => (
  <ul className="list-disc pl-5 space-y-1 text-caption font-mono text-amber-900 dark:text-amber-200 break-words [overflow-wrap:anywhere]">
    {warnings.map((warning) => (
      <li key={warning}>{warning}</li>
    ))}
  </ul>
);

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
          if (job.sample_name) {
            sessionStorage.setItem('funsuite_active_sample', job.sample_name);
            sessionStorage.setItem('funsuite_active_sample_name', job.sample_name);
          }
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
              sessionStorage.setItem('funsuite_active_sample', job.sample_name);
              sessionStorage.setItem('funsuite_active_sample_name', job.sample_name);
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
    if (!activeJobId) return;
    setIsStopping(true);
    try {
      await stopPipeline(activeJobId);
      setJobStatus('cancelled');
      sessionStorage.setItem('funsuite_active_job_status', 'cancelled');
    } catch {
      // ignore
    } finally {
      setIsStopping(false);
    }
  };

  const handleCopyLogs = () => {
    if (logLines.length === 0) return;
    navigator.clipboard.writeText(logLines.join('\n'));
    setCopiedLogs(true);
    setTimeout(() => setCopiedLogs(false), 2000);
  };

  const handleDownloadZip = () => {
    const sample = activeJob?.sample_name || activeSampleName || 'sample';
    const url = getResultsDownloadUrl(sample, activeJob?.id);
    const a = document.createElement('a');
    a.href = url;
    a.download = `${sample}_results_and_logs.zip`;
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
  };

  const handleViewResults = async () => {
    const sampleId =
      activeJob?.sample_name ||
      activeSampleName ||
      sessionStorage.getItem('funsuite_active_sample') ||
      sessionStorage.getItem('funsuite_active_sample_name') ||
      '';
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
      tools: 'antiSMASH 8, f-BGM, FunBGCeX, icsbgc (PF05141 anchor scan, cassis.pl borders), FunSuite Consensus Merger (heuristic), MIBiG DIAMOND search (KnownClusterBlast scoring), BiG-SCAPE 2, CoreFinder (optional), starfish (optional: candidate captains in one genome, no element boundaries), SMIPS (optional: InterProScan domains, server install or uploaded TSV), CASSIS (optional: cassis.pl per anchor gene, from SMIPS or given IDs)',
      color: 'cyan',
    },
    {
      step: 2,
      title: 'Chemical Structure Prediction',
      badge: 'Step 2',
      tools: 'Tractability Gate, Stachelhaus-NN code matcher, RiPP Hunter, RAIChU Enzymatic Synthesis, BGC-MAP',
      color: 'emerald',
    },
    {
      step: 3,
      title: 'Chemical Classification',
      badge: 'Step 3',
      tools: 'BGC-MAC Multi-Attention Ensemble, MIBiG-hit class, FunSuite rule-based class, CHAMOIS (optional, local: ChemOnt classes from the BGC genes)',
      color: 'purple',
    },
    {
      step: 4,
      title: 'Bioactivity & Properties',
      badge: 'Step 4',
      tools: 'ADMET-AI physicochemical & ADMET profile, PIKAChU molecular weight, Deep-PK (optional, external server); no bioactivity-propensity predictor is wired',
      color: 'amber',
    },
  ];

  const currentStepTools = tools.filter((t) => t.step === activeStepIndex);
  // The opt-in tools the job asked for and that completed are named in the completion text; a tool that
  // did not run is never implied by the fixed sentence above it.
  const optionalToolsRan = tools
    .filter((t) => t.id in OPTIONAL_TOOL_LABELS && t.status === 'completed')
    .map((t) => OPTIONAL_TOOL_LABELS[t.id]);
  const sampleDisplayName = activeJob?.sample_name || activeSampleName;
  // A completed job with warnings is never shown as a clean success (T116): its results are in the
  // dataset, but something they should hold is missing or was not saved, and the warnings say what.
  const jobWarnings = activeJob?.warnings ?? [];
  const hasWarnings = jobWarnings.length > 0;
  const warningCount = `${jobWarnings.length} warning${jobWarnings.length === 1 ? '' : 's'}`;
  const completionTone = hasWarnings
    ? {
        frame: 'border-amber-500/70 shadow-amber-500/20',
        icon: 'bg-amber-100 dark:bg-amber-500/20 border-amber-400 dark:border-amber-500/40 text-amber-800 dark:text-amber-300',
        badge: 'bg-amber-100 dark:bg-amber-950 border-amber-400 dark:border-amber-800 text-amber-900 dark:text-amber-300',
      }
    : {
        frame: 'border-emerald-500/60 shadow-emerald-500/20',
        icon: 'bg-emerald-100 dark:bg-emerald-500/20 border-emerald-300 dark:border-emerald-500/40 text-emerald-700 dark:text-emerald-400',
        badge: 'bg-emerald-100 dark:bg-emerald-950 border-emerald-300 dark:border-emerald-800 text-emerald-800 dark:text-emerald-400',
      };

  return (
    <div className="space-y-8 pb-12">
      {/* COMPLETION ALERT MODAL */}
      {showCompletionAlert && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/70 backdrop-blur-sm animate-in fade-in duration-200">
          <div className={`relative w-full max-w-lg max-h-[90vh] overflow-y-auto rounded-3xl bg-white dark:bg-dark-900 border-2 p-6 sm:p-8 shadow-2xl space-y-6 ${completionTone.frame}`}>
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
              <div className={`w-12 h-12 rounded-2xl border flex items-center justify-center shrink-0 shadow-sm ${completionTone.icon}`}>
                {hasWarnings ? (
                  <AlertCircle className="w-7 h-7" aria-hidden="true" />
                ) : (
                  <CheckCircle2 className="w-7 h-7" aria-hidden="true" />
                )}
              </div>
              <div>
                <div className={`inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full border text-caption font-mono font-bold uppercase tracking-wider mb-1 ${completionTone.badge}`}>
                  {hasWarnings ? 'Pipeline Complete With Warnings' : 'Pipeline Complete'}
                </div>
                <h2 className="text-xl sm:text-2xl font-black text-slate-900 dark:text-white tracking-tight">
                  {hasWarnings ? `Execution Finished With ${warningCount}` : 'Execution Finished Successfully!'}
                </h2>
                <p className="text-xs text-slate-600 dark:text-slate-400 mt-1 font-mono">
                  Sample: <strong className="text-cyan-700 dark:text-cyan-300">{sampleDisplayName}</strong>
                </p>
              </div>
            </div>

            {/* Content Box */}
            <div className="p-4 rounded-2xl bg-slate-50 dark:bg-dark-950/80 border border-slate-200 dark:border-slate-800 space-y-2.5 text-xs text-slate-700 dark:text-slate-300">
              <p className="leading-relaxed">
                All <strong>4 pipeline steps</strong> have completed: BGC coordinates consolidated, 2D RAIChU chemical structures synthesized, BGC-MAC biosynthetic classes predicted, and PIKAChU molecular weights computed for the predicted SMILES.
              </p>
              {optionalToolsRan.length > 0 && (
                <p className="leading-relaxed">
                  The optional tools you asked for also ran: {optionalToolsRan.join('; ')}.
                </p>
              )}
              {hasWarnings && (
                <div className="space-y-1.5">
                  <p className="leading-relaxed font-bold text-amber-900 dark:text-amber-200">
                    The run finished, but {warningCount} need{jobWarnings.length === 1 ? 's' : ''} your attention:
                  </p>
                  <JobWarningList warnings={jobWarnings} />
                </div>
              )}
              <div className="flex items-center gap-2 pt-1 text-caption font-mono text-emerald-700 dark:text-emerald-400 font-semibold">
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
              <span>Pipeline Execution Monitor</span>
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
            {jobStatus === 'completed' && hasWarnings && (
              <span className="px-2.5 py-0.5 rounded-full text-xs font-mono font-bold bg-amber-100 text-amber-900 border border-amber-400 dark:bg-amber-950/80 dark:text-amber-300 dark:border-amber-700">
                {warningCount}
              </span>
            )}
          </div>

          <h1 className="text-xl sm:text-2xl font-black text-slate-900 dark:text-white tracking-tight">
            Sample:{' '}
            <span className="text-cyan-600 dark:text-cyan-400 font-mono">
              {sampleDisplayName || 'Standby (Ready for Execution)'}
            </span>
          </h1>
          <p className="text-xs text-slate-600 dark:text-slate-400 font-mono">
            Full 4-Step Pipeline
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

      {/* FAILURE BANNER: why the job failed, not only the last red line of the log */}
      {jobStatus === 'failed' && activeJob?.error_message && (
        <div
          role="alert"
          className="p-5 rounded-2xl bg-rose-50 dark:bg-rose-950/40 border-2 border-rose-400 dark:border-rose-500/50 flex items-start gap-3.5 shadow-md shadow-rose-500/10"
        >
          <div className="w-10 h-10 rounded-xl bg-rose-100 dark:bg-rose-500/20 border border-rose-300 dark:border-rose-500/40 flex items-center justify-center text-rose-700 dark:text-rose-300 shrink-0">
            <AlertCircle className="w-5 h-5" aria-hidden="true" />
          </div>
          <div className="min-w-0">
            <h3 className="text-sm font-bold text-rose-900 dark:text-rose-200">The pipeline failed</h3>
            <p className="text-xs text-rose-900 dark:text-rose-200 mt-1 font-mono whitespace-pre-wrap break-words [overflow-wrap:anywhere] max-h-48 overflow-y-auto">
              {activeJob.error_message}
            </p>
          </div>
        </div>
      )}

      {/* OVERALL COMPLETION BANNER: amber, with the warnings, when the run finished with any */}
      {jobStatus === 'completed' && (
        <div
          role="status"
          className={`p-5 rounded-2xl border-2 flex flex-col sm:flex-row items-start sm:items-center justify-between gap-4 shadow-md ${
            hasWarnings
              ? 'bg-amber-50 dark:bg-amber-950/40 border-amber-500 dark:border-amber-500/50 shadow-amber-500/10'
              : 'bg-emerald-50 dark:bg-emerald-950/40 border-emerald-400 dark:border-emerald-500/50 shadow-emerald-500/10'
          }`}
        >
          <div className="flex items-start sm:items-center gap-3.5 min-w-0">
            <div className={`w-10 h-10 rounded-xl border flex items-center justify-center shrink-0 ${completionTone.icon}`}>
              {hasWarnings ? (
                <AlertCircle className="w-5 h-5" aria-hidden="true" />
              ) : (
                <CheckCircle className="w-5 h-5" aria-hidden="true" />
              )}
            </div>
            <div className="min-w-0">
              <h3
                className={`text-sm font-bold ${
                  hasWarnings ? 'text-amber-900 dark:text-amber-200' : 'text-emerald-900 dark:text-emerald-200'
                }`}
              >
                {hasWarnings
                  ? `All 4 Pipeline Steps Ran, With ${warningCount}`
                  : 'All 4 Pipeline Steps Completed Successfully!'}
              </h3>
              <p className="text-xs text-slate-700 dark:text-slate-300 mt-0.5">
                {hasWarnings
                  ? 'Their results are in the consolidated dataset, but something they should hold is missing or was not saved:'
                  : 'Consolidated dataset generated with 2D RAIChU chemical structures, BGC-MAC biosynthetic class predictions, and PIKAChU molecular weights.'}
              </p>
              {hasWarnings && (
                <div className="mt-1.5">
                  <JobWarningList warnings={jobWarnings} />
                </div>
              )}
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
                <span className="text-caption font-mono font-bold uppercase px-2 py-0.5 rounded-md bg-slate-100 dark:bg-dark-950 border border-slate-300 dark:border-slate-800 text-slate-700 dark:text-slate-300">
                  {s.badge}
                </span>
                {isPassed ? (
                  <CheckCircle2 className="w-4 h-4 text-emerald-600 dark:text-emerald-400" aria-hidden="true" />
                ) : isCurrent ? (
                  <Loader2 className="w-4 h-4 text-cyan-600 dark:text-cyan-400 animate-spin" aria-hidden="true" />
                ) : (
                  <Clock className="w-4 h-4 text-slate-500 dark:text-slate-400" aria-hidden="true" />
                )}
              </div>
              <div className="text-xs font-bold text-slate-900 dark:text-white">{s.title}</div>
              <div className="text-caption text-slate-600 dark:text-slate-400 truncate mt-1">{s.tools}</div>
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
                  : tool.status === 'failed'
                  ? 'bg-rose-50 dark:bg-rose-950/30 border-rose-400 dark:border-rose-700'
                  : 'bg-slate-50 dark:bg-dark-950/40 border-slate-200 dark:border-slate-800'
              }`}
            >
              <div className="flex items-center justify-between mb-1.5">
                <div className="flex items-center gap-2">
                  <span className="text-xs font-bold text-slate-900 dark:text-slate-100">{tool.name}</span>
                </div>
                <div className="flex items-center gap-2">
                  {tool.duration && (
                    <span className="text-caption font-mono text-slate-600 dark:text-slate-500">{tool.duration}</span>
                  )}
                  <span
                    className={`px-2 py-0.5 rounded-md text-caption font-mono font-bold uppercase ${
                      tool.status === 'completed'
                        ? 'bg-emerald-100 text-emerald-800 border border-emerald-300 dark:bg-emerald-950 dark:text-emerald-400 dark:border-emerald-800'
                        : tool.status === 'running'
                        ? 'bg-cyan-100 text-cyan-800 border border-cyan-300 dark:bg-cyan-950 dark:text-cyan-400 dark:border-cyan-800'
                        : tool.status === 'failed'
                        ? 'bg-rose-100 text-rose-900 border border-rose-400 dark:bg-rose-950 dark:text-rose-300 dark:border-rose-700'
                        : 'bg-slate-100 text-slate-700 border border-slate-200 dark:bg-dark-900 dark:text-slate-400 dark:border-slate-800'
                    }`}
                  >
                    {tool.status}
                  </span>
                </div>
              </div>

              <div
                className={`text-caption font-mono leading-relaxed break-words ${
                  tool.status === 'failed'
                    ? 'text-rose-800 dark:text-rose-300 font-semibold'
                    : 'text-slate-600 dark:text-slate-400'
                }`}
                role={tool.status === 'failed' ? 'alert' : undefined}
              >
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
              className={`text-caption font-mono px-2 py-1 rounded-md border transition cursor-pointer focus-visible:ring-2 focus-visible:ring-cyan-500 focus-visible:outline-hidden ${
                autoScroll
                  ? 'bg-cyan-950 border-cyan-800 text-cyan-300'
                  : 'bg-slate-200 dark:bg-dark-800 border-slate-300 dark:border-slate-700 text-slate-600 dark:text-slate-400'
              }`}
            >
              Autoscroll: {autoScroll ? 'ON' : 'OFF'}
            </button>
            <button
              type="button"
              onClick={handleCopyLogs}
              className="p-1 rounded-md bg-slate-200 hover:bg-slate-300 dark:bg-dark-800 dark:hover:bg-dark-750 border border-slate-300 dark:border-slate-700 text-slate-600 dark:text-slate-400 hover:text-slate-900 dark:hover:text-slate-200 transition cursor-pointer focus-visible:ring-2 focus-visible:ring-cyan-500 focus-visible:outline-hidden"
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
            <div className="text-slate-500 dark:text-slate-400 italic">No logs recorded yet. Waiting for tool progress...</div>
          ) : (
            logLines.map((line, idx) => (
              <div
                key={idx}
                className={
                  line.includes('WARNING') || line.includes('warning(s)')
                    ? 'text-amber-300'
                    : line.includes('ERROR') || line.includes('error')
                    ? 'text-rose-400'
                    : line.includes('✓') || line.includes('Completed') || line.includes('completed')
                    ? 'text-emerald-400'
                    : line.includes('▶ STEP')
                    ? 'text-cyan-300 font-bold'
                    : 'text-slate-300 dark:text-slate-400'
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

