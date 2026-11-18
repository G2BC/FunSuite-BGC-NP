import React, { useState, useEffect, useRef, useCallback } from 'react';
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
  MinusCircle,
} from 'lucide-react';
import { useBgcData } from '../context/BgcDataContext';
import { sampleNameOfKey } from '../utils/resultsFolders';
import {
  getPipelineStatus,
  getPipelineLogs,
  getPipelineCatalogue,
  stopPipeline,
  getResultsDownloadUrl,
  PipelineCatalogue,
  ToolTelemetry,
  JobState,
} from '../services/api';
import {
  artifactLabel,
  cardContext as contextOfCards,
  cardDetail,
  cardStatusLabel,
  followedStage,
  sampleResultsDir,
  sideBySideNote,
  stageCards,
  stageRequested,
  stageRuns,
  stageState,
  stageSummary,
  STAGE_NOT_REQUESTED,
  STAGE_NOT_RUN,
  type StageState,
} from '../utils/progressCards';
import { PREDATES_FIVE_STEPS, predatesFiveSteps, stageColumns, type StageInfo } from '../utils/steps';
import { CompletionResults } from '../components/common/CompletionResults';
import { completionHeading, endedHeading, failedCardCount, isEndedStatus } from '../utils/completionSummary';
import { degradedStageCount, stageStatusOf } from '../utils/stepStatus';
import { StageStatusLine, StepStatusChip } from '../components/common/StepStatusNote';
import { GenePredictionRequestNote } from '../components/genePrediction/GenePredictionNotes';
import { GENE_PREDICTION } from '../utils/steps';
import { useModalDialog } from '../utils/useModalDialog';
import { pageLinkProps } from '../utils/openBgc';
import { wholeSampleRoute } from '../utils/viewRoute';

// No list of tools lives in this page (T122). Before a job exists the cards come from the server's
// own list (`GET /api/pipeline/tools`), the one a job is built from; once a job exists they are the
// job's. The page can therefore neither name an output file no code writes nor drift from the
// server's cards.

// The id of the completion dialog's heading: the dialog is named by it (`aria-labelledby`), and the heading takes the focus when it opens (T415).
const COMPLETION_TITLE_ID = 'completion-dialog-title';
// The id of the heading of the summary panel of a cancelled or failed job (T415): the panel is named by it.
const ENDED_TITLE_ID = 'ended-job-title';

// The state of a stage, in words, for a screen reader: the button shows it by its icon (T253).
const STAGE_STATE_WORDS: Record<StageState, string> = {
  finished: 'finished',
  running: 'running',
  stopped: 'stopped when the job ended',
  waiting: 'not started',
  'not-run': 'not run in a web job',
  'not-requested': 'not requested (opt-in)',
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
  // The server's own list of cards and stages, read once (T122).
  const [catalogue, setCatalogue] = useState<PipelineCatalogue | null>(null);
  const [catalogueError, setCatalogueError] = useState<string | null>(null);
  // The first answer about the job has arrived (cards are not worded before it), the server did not
  // answer the last poll, and the server has no job of the id this tab remembers (a restart).
  const [telemetryChecked, setTelemetryChecked] = useState<boolean>(false);
  const [serverUnreachable, setServerUnreachable] = useState<boolean>(false);
  const [unknownJob, setUnknownJob] = useState<boolean>(false);
  // The server sent a job (or a list of stages) written before the five-step layout (decision 39): none of its stages is drawn.
  const [predatesLayout, setPredatesLayout] = useState<boolean>(false);
  // The stage whose cards are shown: the one the job is in, until the reader picks another (T122).
  const [viewedStage, setViewedStage] = useState<string | null>(null);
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
  // The completion dialog is a native modal <dialog> (T415): the hook opens it, moves the focus in, wraps Tab and hands the focus back.
  const dismissCompletionAlert = useCallback(() => setShowCompletionAlert(false), []);
  const modal = useModalDialog(showCompletionAlert, dismissCompletionAlert);

  const consoleRef = useRef<HTMLDivElement>(null);
  const logOffsetRef = useRef<number>(0);
  const completedHandledRef = useRef<boolean>(false);
  const pollIntervalRef = useRef<ReturnType<typeof setInterval> | null>(null);
  // `navigate` is a new function on every render of the app, and a silent load of the finished sample
  // re-renders it: as a dependency of the polling effect it restarted the poll, which loaded the sample
  // again, without end (thousands of /api/results requests, the stage the reader picked reset each time).
  // The poll reads the current one through a ref instead (T122).
  const navigateRef = useRef(navigate);
  navigateRef.current = navigate;
  // The stage of the job the view last followed: the view moves with the job to its next stage and
  // otherwise stays on the stage the reader picked (it used to be reset on every 1.5 s poll).
  const lastFollowedStageRef = useRef<string | null>(null);

  // The server's own list of cards and stages, read once: what the page shows before a job exists
  // and the stage titles and descriptions while one runs.
  useEffect(() => {
    let isMounted = true;
    getPipelineCatalogue()
      .then((list) => {
        if (isMounted) setCatalogue(list);
      })
      .catch((err: unknown) => {
        if (isMounted) {
          const message = err instanceof Error ? err.message : "The server's tool list could not be read.";
          if (message === PREDATES_FIVE_STEPS) setPredatesLayout(true);
          else setCatalogueError(message);
        }
      });
    return () => {
      isMounted = false;
    };
  }, []);

  // Poll Backend REST API for live job telemetry
  useEffect(() => {
    let isMounted = true;

    const fetchTelemetry = async () => {
      try {
        const statusRes = await getPipelineStatus(activeJobId || undefined);
        if (!isMounted) return;
        setTelemetryChecked(true);
        setServerUnreachable(false);

        if (statusRes.job && predatesFiveSteps(statusRes.job)) {
          // A job recorded by a server that predates the five-step layout (no `pipeline_layout`, decision 39): its stages
          // are numbered the old way, so none is drawn; the page says so once, forgets the job and stops polling.
          setPredatesLayout(true);
          setJobStatus('idle');
          setProgressPercent(0);
          for (const key of ['funsuite_active_job_id', 'funsuite_active_job_status', 'funsuite_active_job_progress']) {
            sessionStorage.removeItem(key);
          }
          if (pollIntervalRef.current) {
            clearInterval(pollIntervalRef.current);
            pollIntervalRef.current = null;
          }
        } else if (statusRes.job) {
          const job = statusRes.job;
          setActiveJob(job);
          if (job.sample_name) {
            sessionStorage.setItem('funsuite_active_sample', job.sample_name);
            sessionStorage.setItem('funsuite_active_sample_name', job.sample_name);
          }
          setJobStatus(job.status);
          sessionStorage.setItem('funsuite_active_job_status', job.status);
          setProgressPercent(job.progress_percent || 0);
          sessionStorage.setItem('funsuite_active_job_progress', String(job.progress_percent || 0));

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
        } else if (!activeJobId) {
          // If no job is active or running, redirect to home (page only shown during execution)
          navigateRef.current('#/');
        } else {
          // This tab remembers a job the server does not have (it was restarted since): the page
          // must not go on calling it "running", with the progress the tab remembers. It says so,
          // and forgets the job.
          setUnknownJob(true);
          setJobStatus('idle');
          setProgressPercent(0);
          for (const key of ['funsuite_active_job_id', 'funsuite_active_job_status', 'funsuite_active_job_progress']) {
            sessionStorage.removeItem(key);
          }
          if (pollIntervalRef.current) {
            clearInterval(pollIntervalRef.current);
            pollIntervalRef.current = null;
          }
        }
      } catch {
        // The server did not answer: the page says so while it has no job state to show.
        if (isMounted) {
          setTelemetryChecked(true);
          setServerUnreachable(true);
        }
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
  }, [activeJobId, loadSampleById]);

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
    a.download = `${sampleNameOfKey(sample)}_results_and_logs.zip`; // the key of a sample of an opened folder carries the folder id: the file is named by the sample
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
  };

  // The results of the job's sample are a link to the sample's dashboard (T795: the sample is read from the address, and the app loads it); a job that names no sample goes to the old
  // address of the dashboard, which is sent to the sample this tab last showed, else says the address names none.
  const resultsSampleId =
    activeJob?.sample_name ||
    activeSampleName ||
    sessionStorage.getItem('funsuite_active_sample') ||
    sessionStorage.getItem('funsuite_active_sample_name') ||
    '';
  const resultsRoute = resultsSampleId === '' ? '#/dashboard' : wholeSampleRoute(resultsSampleId, 'dashboard');

  // The cards: the job's own once the server has a job, else the server's list of cards, none of
  // them started (T122). The stages, their badges, titles and descriptions come from the same list (T253).
  const hasJob = activeJob !== null;
  const cards: ToolTelemetry[] =
    activeJob && activeJob.tools.length > 0
      ? activeJob.tools
      : (catalogue?.tools ?? []).map((tool) => ({ ...tool, status: 'pending' as const }));
  const stages: StageInfo[] = catalogue?.stages ?? [];
  const cardContext = contextOfCards(activeJob, jobStatus, stages);
  const stageTime = (stage: string): string | undefined => activeJob?.stage_durations?.[stage as StageInfo['id']];
  const resultsDir = activeJob ? sampleResultsDir(activeJob.output_dir, activeJob.sample_name) : null;
  // A step a web job does not run (no card and nothing else, from the server's catalogue) is named, never implied; every
  // step has a card since BGC Annotate's runner joined the job (T266).
  // The steps this job was asked to run: every analysis step, and an opt-in one (Gene Prediction, T553) only when its box was ticked. An opt-in step nobody
  // asked for is named, never counted as a step that did not run.
  const stagesAsked = stages.filter((stage) => stageRequested(stage, activeJob));
  const stagesNotAsked = stages.filter((stage) => !stageRequested(stage, activeJob));
  const stagesNotRun = stagesAsked.filter((stage) => !stageRuns(stage, cards));
  const stagesRun = stagesAsked.length - stagesNotRun.length;

  // The view follows the job to the stage it is in and otherwise stays on the stage the reader picked.
  const followed = followedStage(activeJob, stages);
  useEffect(() => {
    if (followed !== lastFollowedStageRef.current) {
      lastFollowedStageRef.current = followed;
      setViewedStage(followed);
    }
  }, [followed]);
  const shownStage = stages.find((stage) => stage.id === (viewedStage ?? followed)) ?? null;
  const shownCards = shownStage ? stageCards(shownStage, cards) : [];
  const sampleDisplayName = activeJob?.sample_name || sampleNameOfKey(activeSampleName);
  // A completed job with warnings is never shown as a clean success (T116): its results are in the
  // dataset, but something they should hold is missing or was not saved, and the warnings say what.
  const jobWarnings = activeJob?.warnings ?? [];
  const hasWarnings = jobWarnings.length > 0;
  const warningCount = `${jobWarnings.length} warning${jobWarnings.length === 1 ? '' : 's'}`;
  // A completed job is headed from its cards too (T415): a card the runner set `failed` under a job that completed (RAIChU failed on
  // every BGC, BiG-SCAPE produced no result) is never worded under a success heading. The amber tone is the warnings' own.
  const heading = completionHeading(jobWarnings.length, failedCardCount(cards), degradedStageCount(activeJob));
  const needsAttention = heading.tone === 'attention';
  const completionTone = needsAttention
    ? {
        frame: 'border-amber-500/70 shadow-amber-500/20',
        icon: 'bg-amber-100 dark:bg-amber-500/20 border-amber-400 dark:border-amber-500/40 text-amber-800 dark:text-amber-300',
        badge: 'bg-amber-100 dark:bg-amber-950 border-amber-400 dark:border-amber-800 text-amber-900 dark:text-amber-300',
        title: 'text-amber-900 dark:text-amber-200',
      }
    : {
        frame: 'border-emerald-500/60 shadow-emerald-500/20',
        icon: 'bg-emerald-100 dark:bg-emerald-500/20 border-emerald-300 dark:border-emerald-500/40 text-emerald-700 dark:text-emerald-400',
        badge: 'bg-emerald-100 dark:bg-emerald-950 border-emerald-300 dark:border-emerald-800 text-emerald-800 dark:text-emerald-400',
        title: 'text-slate-900 dark:text-white',
      };
  // A job that ended without completing is summarised from the same record (T415): cancelled is amber like its pill, failed is rose.
  const endedStatus = activeJob && isEndedStatus(activeJob.status) ? activeJob.status : null;
  const endedTone =
    endedStatus === 'failed'
      ? {
          frame: 'bg-rose-50 dark:bg-rose-950/40 border-rose-400 dark:border-rose-500/50 shadow-rose-500/10',
          icon: 'bg-rose-100 dark:bg-rose-500/20 border-rose-300 dark:border-rose-500/40 text-rose-700 dark:text-rose-300',
          title: 'text-rose-900 dark:text-rose-200',
        }
      : {
          frame: 'bg-amber-50 dark:bg-amber-950/40 border-amber-500 dark:border-amber-500/50 shadow-amber-500/10',
          icon: 'bg-amber-100 dark:bg-amber-500/20 border-amber-400 dark:border-amber-500/40 text-amber-800 dark:text-amber-300',
          title: 'text-amber-900 dark:text-amber-200',
        };

  return (
    <div className="space-y-8 pb-12">
      {/* COMPLETION ALERT MODAL: a native modal <dialog> (T415). showModal() puts it in the top layer and makes the page behind inert; the
          hook moves the focus to the heading, wraps Tab, closes on Escape and hands the focus back. The Close button is in the header and the
          two actions under the title; none of them scrolls, and only the list of what the job produced does (the layout of the structure
          viewer's Fullscreen dialog, T219). In a window under 500 px high (the app's one short-window query, the sticky header's too) the
          fixed part is compact (T421): no decorative icon, p-4, gap-2, the actions in one row that wraps, py-2 buttons, a list that may
          shrink to min-h-16, and a dialog that may take the window less 1rem, so that Close and the actions are in view at 640 x 360 and
          568 x 320 (before, the fixed part and the list's 96 px did not fit in 288 px: the dialog scrolled as a whole and took Close with it).
          Below that line (a window under about 260 px high, or 340 px at 360 px wide, which 400 % zoom of a laptop window reaches) the fixed part still
          does not fit and the dialog scrolls as a whole, as the UA's overflow:auto lets it; the header row (badge and Close) is then pinned, so Close is
          in view at any scroll position, and scroll-padding keeps a focused control from ending under it (T729). */}
      {showCompletionAlert && (
        <dialog
          ref={modal.dialogRef}
          aria-labelledby={COMPLETION_TITLE_ID}
          aria-modal="true"
          onCancel={modal.onCancel}
          onKeyDown={modal.onKeyDown}
          className={`m-auto w-[calc(100%-2rem)] max-w-lg max-h-[90dvh] [@media(max-height:500px)]:max-h-[calc(100dvh-1rem)] scroll-pt-24 [@media(max-height:500px)]:scroll-pt-[4.5rem] scroll-pb-4 p-0 rounded-3xl bg-white dark:bg-dark-900 text-slate-900 dark:text-white border-2 shadow-2xl open:flex open:flex-col backdrop:bg-black/70 backdrop:backdrop-blur-sm ${completionTone.frame}`}
        >
          {/* Header icon, status badge & Close button: the one part pinned when the dialog scrolls as a whole (T729). It is a direct child of the
              dialog, which is the scroller then, so it keeps its place for the whole scroll and Close is in view at any height. */}
          <div className="sticky top-0 z-10 flex shrink-0 items-center gap-3 bg-white dark:bg-dark-900 px-6 pt-6 sm:px-8 sm:pt-8 [@media(max-height:500px)]:px-4 [@media(max-height:500px)]:pt-4">
            <div className={`w-12 h-12 rounded-2xl border flex items-center justify-center shrink-0 shadow-sm [@media(max-height:500px)]:hidden ${completionTone.icon}`}>
              {needsAttention ? (
                <AlertCircle className="w-7 h-7" aria-hidden="true" />
              ) : (
                <CheckCircle2 className="w-7 h-7" aria-hidden="true" />
              )}
            </div>
            <div className="min-w-0 flex-1">
              <div className={`inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-xl border text-caption font-mono font-bold uppercase tracking-wider ${completionTone.badge}`}>
                {heading.badge}
              </div>
            </div>
            <button
              type="button"
              onClick={dismissCompletionAlert}
              className="shrink-0 p-2 rounded-xl text-slate-600 dark:text-slate-400 hover:text-slate-900 dark:hover:text-white hover:bg-slate-100 dark:hover:bg-dark-800 transition cursor-pointer focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:outline-none"
              title="Dismiss alert"
              aria-label="Dismiss completion alert"
            >
              <X className="w-5 h-5" aria-hidden="true" />
            </button>
          </div>

          <div className="flex min-h-0 flex-1 flex-col gap-4 sm:gap-6 px-6 pt-4 sm:px-8 sm:pt-6 [@media(max-height:500px)]:gap-2 [@media(max-height:500px)]:px-4 [@media(max-height:500px)]:pt-2 after:block after:h-2 after:shrink-0 after:content-['']">
            {/* Title: the dialog's name, and where the focus lands when it opens */}
            <div className="shrink-0 min-w-0">
              <h2
                id={COMPLETION_TITLE_ID}
                ref={modal.titleRef}
                tabIndex={-1}
                className={`text-xl sm:text-2xl font-black tracking-tight [overflow-wrap:anywhere] rounded-md focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:outline-none ${completionTone.title}`}
              >
                {heading.dialog}
              </h2>
              <p className="text-xs text-slate-600 dark:text-slate-400 mt-1 font-mono [overflow-wrap:anywhere]">
                Sample: <strong className="text-cyan-700 dark:text-cyan-300">{sampleDisplayName}</strong>
              </p>
            </div>

            {/* Actions: before the list of what the job produced, so they stay in view when the list scrolls (T304) */}
            <div className="flex shrink-0 flex-col sm:flex-row items-stretch sm:items-center gap-3 [@media(max-height:500px)]:flex-row [@media(max-height:500px)]:flex-wrap [@media(max-height:500px)]:gap-2">
              <button
                type="button"
                onClick={handleDownloadZip}
                className="flex-1 [@media(max-height:500px)]:flex-auto inline-flex items-center justify-center gap-2 px-5 py-3 [@media(max-height:500px)]:py-2 rounded-xl bg-gradient-to-r from-emerald-500 via-teal-500 to-cyan-500 hover:from-emerald-400 hover:to-cyan-400 text-slate-950 font-black text-xs sm:text-sm shadow-xl shadow-emerald-500/25 transition cursor-pointer transform hover:-translate-y-0.5 focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:ring-offset-2 dark:focus-visible:ring-offset-dark-900 focus-visible:outline-none"
              >
                <Download className="w-4 h-4" aria-hidden="true" />
                <span>Download Results &amp; Logs (.zip)</span>
              </button>

              <a
                {...pageLinkProps(resultsRoute)}
                className="inline-flex items-center justify-center gap-1.5 px-4 py-3 [@media(max-height:500px)]:py-2 rounded-xl bg-slate-100 hover:bg-slate-200 text-slate-800 dark:bg-dark-800 dark:hover:bg-dark-750 dark:text-slate-200 dark:hover:text-white border border-slate-300 dark:border-slate-700 text-xs font-bold transition cursor-pointer focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:outline-none"
              >
                <span>Explore Results &rarr;</span>
              </a>
            </div>

            {/* Content Box: the one part that scrolls, a labelled region with a tab stop (T154) */}
            <div
              role="region"
              aria-label="What the job produced (scrolls when long)"
              tabIndex={0}
              className="min-h-24 [@media(max-height:500px)]:min-h-16 overflow-y-auto p-4 rounded-2xl bg-slate-50 dark:bg-dark-950/80 border border-slate-200 dark:border-slate-800 space-y-2.5 text-xs text-slate-700 dark:text-slate-300 focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:outline-none"
            >
              {/* What the job produced: the steps its record shows as finished and the tool cards' own lines (T304). */}
              <CompletionResults stages={stages} job={activeJob} tools={cards} />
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
          </div>
        </dialog>
      )}

      {/* HEADER & RUNTIME STATUS BANNER */}
      <div className="flex flex-col md:flex-row md:flex-wrap md:items-center justify-between gap-4 p-6 rounded-3xl bg-white dark:bg-gradient-to-r dark:from-dark-900 dark:via-dark-900 dark:to-dark-950 border border-slate-200 dark:border-slate-800 shadow-xl">
        <div className="space-y-1.5 min-w-0">
          <div className="flex flex-wrap items-center gap-x-2.5 gap-y-1.5">
            <div className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full bg-cyan-100 dark:bg-cyan-950/60 border border-cyan-300 dark:border-cyan-800/80 text-cyan-800 dark:text-cyan-300 text-xs font-mono font-semibold">
              <Activity className="w-3.5 h-3.5 text-cyan-600 dark:text-cyan-400" aria-hidden="true" />
              <span>Pipeline Execution Monitor</span>
            </div>
            <span
              className={`px-2.5 py-0.5 rounded-full text-xs font-mono font-bold uppercase ${
                jobStatus === 'completed'
                  ? 'bg-emerald-100 text-emerald-800 border border-emerald-300 dark:bg-emerald-950/80 dark:text-emerald-300 dark:border-emerald-800'
                  : jobStatus === 'running'
                  ? 'bg-cyan-100 text-cyan-800 border border-cyan-300 dark:bg-cyan-950/80 dark:text-cyan-300 dark:border-cyan-800 running-halo'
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

          <h1 className="text-xl sm:text-2xl font-black text-slate-900 dark:text-white tracking-tight [overflow-wrap:anywhere]">
            Sample:{' '}
            <span className="text-cyan-700 dark:text-cyan-400 font-mono">
              {sampleDisplayName || 'Standby (Ready for Execution)'}
            </span>
          </h1>
          {stages.length > 0 && (
            <p className="text-xs text-slate-600 dark:text-slate-400 font-mono">
              {stagesRun} of {stagesAsked.length} pipeline steps run in a web job
              {stagesNotAsked.length > 0 ? ` (${stagesNotAsked.map((stage) => stage.title).join(', ')}: not requested, opt-in)` : ''}
            </p>
          )}
        </div>

        {/* Global Progress & Actions */}
        <div className="flex flex-wrap items-center gap-3">
          <div className="px-4 py-2.5 rounded-2xl bg-slate-50 dark:bg-dark-950 border border-slate-200 dark:border-slate-800 text-center min-w-28">
            <div className="text-xs text-slate-600 dark:text-slate-400 font-mono">Overall Progress</div>
            <div className="text-xl font-mono font-black text-cyan-700 dark:text-cyan-400">{progressPercent}%</div>
          </div>

          {jobStatus === 'idle' && (
            <a
              {...pageLinkProps('#/')}
              className="inline-flex items-center gap-2 px-5 py-2.5 rounded-xl bg-gradient-to-r from-cyan-500 to-indigo-500 hover:from-cyan-400 hover:to-indigo-400 text-slate-950 font-black text-xs sm:text-sm shadow-lg shadow-cyan-500/25 transition cursor-pointer focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:ring-offset-2 dark:focus-visible:ring-offset-dark-900 focus-visible:outline-none"
            >
              <span>Start Pipeline on Home &rarr;</span>
            </a>
          )}

          {jobStatus === 'running' && (
            <button
              type="button"
              onClick={handleStopPipeline}
              disabled={isStopping}
              className="inline-flex items-center gap-2 px-4 py-2.5 rounded-xl bg-rose-100 hover:bg-rose-200 text-rose-800 border border-rose-300 dark:bg-rose-950/50 dark:hover:bg-rose-900/60 dark:text-rose-300 dark:border-rose-800 text-xs font-bold transition cursor-pointer focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:outline-none"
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
                className="inline-flex items-center gap-2 px-4 py-2.5 rounded-xl bg-gradient-to-r from-emerald-500 to-teal-500 hover:from-emerald-400 hover:to-teal-400 text-slate-950 font-black text-xs sm:text-sm shadow-lg shadow-emerald-500/25 transition cursor-pointer focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:ring-offset-2 dark:focus-visible:ring-offset-dark-900 focus-visible:outline-none"
                title="Download results and logs zip"
              >
                <Download className="w-4 h-4" aria-hidden="true" />
                <span>Download .zip</span>
              </button>
              <a
                {...pageLinkProps(resultsRoute)}
                className="inline-flex items-center gap-2 px-4 py-2.5 rounded-xl bg-gradient-to-r from-cyan-500 to-emerald-500 hover:from-cyan-400 hover:to-emerald-400 text-slate-950 font-black text-xs sm:text-sm shadow-lg shadow-cyan-500/25 transition cursor-pointer transform hover:-translate-y-0.5 focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:ring-offset-2 dark:focus-visible:ring-offset-dark-900 focus-visible:outline-none"
              >
                <span>View Results &rarr;</span>
              </a>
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
            <p
              role="region"
              aria-label="Error message of the failed job (scrolls when long)"
              tabIndex={0}
              className="text-xs text-rose-900 dark:text-rose-200 mt-1 font-mono whitespace-pre-wrap break-words [overflow-wrap:anywhere] max-h-48 overflow-y-auto rounded-md focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:outline-none"
            >
              {activeJob.error_message}
            </p>
          </div>
        </div>
      )}

      {/* ENDED JOB SUMMARY (T415): a job that was cancelled or failed says which steps finished and what its cards recorded before it
          ended, in the same words as the completed job's; no popup, the error banner above and the pill and cards stay as they were */}
      {endedStatus && (
        <div role="status" aria-labelledby={ENDED_TITLE_ID} className={`p-5 rounded-2xl border-2 flex items-start gap-3.5 shadow-md ${endedTone.frame}`}>
          <div className={`w-10 h-10 rounded-xl border flex items-center justify-center shrink-0 ${endedTone.icon}`}>
            {endedStatus === 'failed' ? (
              <AlertCircle className="w-5 h-5" aria-hidden="true" />
            ) : (
              <StopCircle className="w-5 h-5" aria-hidden="true" />
            )}
          </div>
          <div className="min-w-0 flex-1 space-y-2">
            <h3 id={ENDED_TITLE_ID} className={`text-sm font-bold [overflow-wrap:anywhere] ${endedTone.title}`}>
              {endedHeading(endedStatus)}
            </h3>
            <div className="text-xs text-slate-700 dark:text-slate-300">
              <CompletionResults stages={stages} job={activeJob} tools={cards} />
            </div>
          </div>
        </div>
      )}

      {/* OVERALL COMPLETION BANNER: amber, with the warnings, when the run finished with any */}
      {jobStatus === 'completed' && (
        <div
          role="status"
          className={`p-5 rounded-2xl border-2 flex flex-col sm:flex-row items-start sm:items-center justify-between gap-4 shadow-md ${
            needsAttention
              ? 'bg-amber-50 dark:bg-amber-950/40 border-amber-500 dark:border-amber-500/50 shadow-amber-500/10'
              : 'bg-emerald-50 dark:bg-emerald-950/40 border-emerald-400 dark:border-emerald-500/50 shadow-emerald-500/10'
          }`}
        >
          <div className="flex items-start sm:items-center gap-3.5 min-w-0">
            <div className={`w-10 h-10 rounded-xl border flex items-center justify-center shrink-0 ${completionTone.icon}`}>
              {needsAttention ? (
                <AlertCircle className="w-5 h-5" aria-hidden="true" />
              ) : (
                <CheckCircle className="w-5 h-5" aria-hidden="true" />
              )}
            </div>
            <div className="min-w-0">
              <h3
                className={`text-sm font-bold [overflow-wrap:anywhere] ${
                  needsAttention ? 'text-amber-900 dark:text-amber-200' : 'text-emerald-900 dark:text-emerald-200'
                }`}
              >
                {heading.banner}
              </h3>
              {(hasWarnings || activeJob?.results_path) && (
                <p className="text-xs text-slate-700 dark:text-slate-300 mt-0.5">
                  {hasWarnings
                    ? 'Their results are in the merged dataset, but something they should hold is missing or was not saved:'
                    : 'The job wrote its merged dataset.'}
                </p>
              )}
              {hasWarnings && (
                <div className="mt-1.5">
                  <JobWarningList warnings={jobWarnings} />
                </div>
              )}
              <div className="mt-2 text-xs text-slate-700 dark:text-slate-300">
                <CompletionResults stages={stages} job={activeJob} tools={cards} />
              </div>
            </div>
          </div>
          <div className="flex items-center gap-2.5 shrink-0">
            <button
              type="button"
              onClick={handleDownloadZip}
              className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-gradient-to-r from-emerald-500 to-teal-500 hover:from-emerald-400 hover:to-teal-400 text-slate-950 text-xs font-black transition cursor-pointer shadow-md shadow-emerald-500/20 focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:ring-offset-2 dark:focus-visible:ring-offset-dark-900 focus-visible:outline-none"
            >
              <Download className="w-3.5 h-3.5" aria-hidden="true" />
              <span>Download Results &amp; Logs (.zip)</span>
            </button>
            <a
              {...pageLinkProps(resultsRoute)}
              className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-slate-100 hover:bg-slate-200 text-slate-800 dark:bg-dark-800 dark:hover:bg-dark-750 dark:text-slate-200 dark:hover:text-white border border-slate-300 dark:border-slate-700 text-xs font-bold transition cursor-pointer focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:outline-none"
            >
              <span>Explore Dataset</span>
              <ArrowRight className="w-3.5 h-3.5" aria-hidden="true" />
            </a>
          </div>
        </div>
      )}

      {/* PIPELINE PROGRESS BAR */}
      <div className="space-y-2">
        <div className="flex items-center justify-between text-xs font-mono">
          <span className="text-slate-600 dark:text-slate-400">Execution Progress</span>
          <span className="text-cyan-700 dark:text-cyan-400 font-bold">{progressPercent}%</span>
        </div>
        <div className="w-full h-3 bg-slate-200 dark:bg-dark-950 rounded-full overflow-hidden border border-slate-300 dark:border-slate-800 p-0.5">
          <div
            className="h-full bg-gradient-to-r from-cyan-500 via-emerald-500 to-purple-500 rounded-full transition-all duration-500"
            style={{ width: `${progressPercent}%` }}
          />
        </div>
      </div>

      {/* A job this tab remembers and the server does not have (a restart): said, not shown as running */}
      {unknownJob && (
        <div
          role="status"
          className="p-5 rounded-2xl bg-amber-50 dark:bg-amber-950/40 border-2 border-amber-500 dark:border-amber-500/50 flex flex-col sm:flex-row items-start sm:items-center justify-between gap-4 shadow-md shadow-amber-500/10"
        >
          <div className="flex items-start gap-3.5 min-w-0">
            <div className="w-10 h-10 rounded-xl border flex items-center justify-center shrink-0 bg-amber-100 dark:bg-amber-500/20 border-amber-400 dark:border-amber-500/40 text-amber-800 dark:text-amber-300">
              <AlertCircle className="w-5 h-5" aria-hidden="true" />
            </div>
            <div className="min-w-0">
              <h3 className="text-sm font-bold text-amber-900 dark:text-amber-200">The server has no record of this job</h3>
              <p className="text-xs text-slate-700 dark:text-slate-300 mt-0.5 break-words [overflow-wrap:anywhere]">
                Job {activeJobId} is not on the server any more (it was probably restarted since), so nothing is shown as
                running. A finished run stays listed under Completed Runs on the Home page.
              </p>
            </div>
          </div>
          <div className="flex items-center gap-2.5 shrink-0 max-w-full sm:max-w-[50%]">
            {sampleDisplayName && (
              <a
                {...pageLinkProps(resultsRoute)}
                className="inline-flex items-center gap-1.5 min-w-0 px-4 py-2 rounded-xl bg-slate-100 hover:bg-slate-200 text-slate-800 dark:bg-dark-800 dark:hover:bg-dark-750 dark:text-slate-200 dark:hover:text-white border border-slate-300 dark:border-slate-700 text-xs font-bold transition cursor-pointer focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:outline-none"
              >
                <span className="min-w-0 [overflow-wrap:anywhere]">Open results of {sampleDisplayName}</span>
                <ArrowRight className="w-3.5 h-3.5" aria-hidden="true" />
              </a>
            )}
          </div>
        </div>
      )}

      {/* A job, or a list of stages, written by a server that predates the five-step layout: the one message (decision 39) */}
      {predatesLayout ? (
        <div
          role="status"
          className="p-5 rounded-2xl bg-amber-50 dark:bg-amber-950/40 border-2 border-amber-500 dark:border-amber-500/50 flex items-start gap-3.5 shadow-md shadow-amber-500/10"
        >
          <div className="w-10 h-10 rounded-xl border flex items-center justify-center shrink-0 bg-amber-100 dark:bg-amber-500/20 border-amber-400 dark:border-amber-500/40 text-amber-800 dark:text-amber-300">
            <AlertCircle className="w-5 h-5" aria-hidden="true" />
          </div>
          <p className="min-w-0 text-xs font-semibold text-amber-900 dark:text-amber-200 break-words [overflow-wrap:anywhere]">
            {PREDATES_FIVE_STEPS}
          </p>
        </div>
      ) : !catalogue ? (
        <div
          role={catalogueError ? 'alert' : 'status'}
          className={`p-5 rounded-2xl border-2 text-xs break-words [overflow-wrap:anywhere] ${
            catalogueError
              ? 'bg-rose-50 dark:bg-rose-950/40 border-rose-400 dark:border-rose-500/50 text-rose-900 dark:text-rose-200'
              : 'bg-slate-50 dark:bg-dark-950/60 border-slate-200 dark:border-slate-800 text-slate-700 dark:text-slate-300'
          }`}
        >
          {catalogueError
            ? `The list of pipeline stages could not be read from the server: ${catalogueError}`
            : 'Reading the list of pipeline stages from the server...'}
        </div>
      ) : (
        <>
          {/* THE STAGES, from the server's catalogue (T253): one button per pipeline step, in columns by when they can start, so
              the steps that start together (BGC Annotate and Chemical Structure, after BGC Mining) stand side by side, under a
              sentence that says so. */}
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-3">
            {stageColumns(stages).map((column) => {
              const note = sideBySideNote(column, stages);
              const noteId = `stage-group-${column[0].id}`;
              const buttons = column.map((s) => {
                const state = stageState(s, activeJob, cards);
                const isViewed = shownStage?.id === s.id;
                const isPassed = state === 'finished';
                const isRunning = state === 'running';
                const isStopped = state === 'stopped';
                const isNotRun = state === 'not-run' || state === 'not-requested';
                // A stage that has not started (no job yet, or a later stage of a running one), and one a web job does not run,
                // is an outline with muted text and an icon, never a faded card: the opacity of an element blends its text, icon
                // and ring with the page (2.8:1 for the tool names, 2.3:1 for the clock at opacity-60; T157).
                const isPending = !isPassed && !isRunning && !isStopped;
                const took = stageTime(s.id);
                const levelRecorded = stageStatusOf(activeJob, s.id);

                return (
                  <button
                    type="button"
                    key={s.id}
                    onClick={() => setViewedStage(s.id)}
                    aria-pressed={isViewed}
                    className={`text-left p-4 rounded-2xl border transition-all cursor-pointer focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:outline-none ${
                      isViewed
                        ? 'bg-white dark:bg-dark-850 border-cyan-700 dark:border-cyan-500 shadow-md shadow-cyan-500/10'
                        : isPending
                        ? 'bg-slate-50 dark:bg-dark-950/60 border-dashed border-slate-500'
                        : 'bg-white dark:bg-dark-900/80 border-slate-200 dark:border-slate-800 hover:border-slate-300 dark:hover:border-slate-700'
                    }`}
                  >
                    <div className="flex items-center justify-between mb-2">
                      <span
                        className={`text-caption font-mono font-bold uppercase px-2 py-0.5 rounded-md bg-slate-100 dark:bg-dark-950 border border-slate-300 dark:border-slate-800 ${
                          isPending ? 'text-slate-600 dark:text-slate-400' : 'text-slate-700 dark:text-slate-300'
                        }`}
                      >
                        {s.badge}
                      </span>
                      {isPassed ? (
                        <CheckCircle2 className="w-4 h-4 text-emerald-600 dark:text-emerald-400" aria-hidden="true" />
                      ) : isRunning ? (
                        <Loader2 className="w-4 h-4 text-cyan-600 dark:text-cyan-400 animate-spin" aria-hidden="true" />
                      ) : isStopped ? (
                        <AlertCircle className="w-4 h-4 text-rose-700 dark:text-rose-400" aria-hidden="true" />
                      ) : isNotRun ? (
                        <MinusCircle className="w-4 h-4 text-slate-500 dark:text-slate-400" aria-hidden="true" />
                      ) : (
                        <Clock className="w-4 h-4 text-slate-500 dark:text-slate-400" aria-hidden="true" />
                      )}
                    </div>
                    <div
                      className={`text-xs font-bold ${
                        isPending ? 'text-slate-700 dark:text-slate-300' : 'text-slate-900 dark:text-white'
                      }`}
                    >
                      {s.title}
                    </div>
                    <div className="text-caption text-slate-600 dark:text-slate-400 truncate mt-1">{stageSummary(s, cards, activeJob)}</div>
                    {took && (
                      <div className="text-caption font-mono text-slate-700 dark:text-slate-300 mt-1">Stage time {took}</div>
                    )}
                    {/* T452: the level the step recorded when it ended (complete, degraded or failed), never one made up for a step that recorded none */}
                    {(isPassed || isStopped) && levelRecorded && (
                      <div className="mt-1.5">
                        <StepStatusChip level={levelRecorded.level} compact />
                      </div>
                    )}
                    {hasJob && <span className="sr-only">{`, ${STAGE_STATE_WORDS[state]}${levelRecorded ? `, ${levelRecorded.level}` : ''}`}</span>}
                  </button>
                );
              });
              return note ? (
                <div
                  key={column[0].id}
                  role="group"
                  aria-labelledby={noteId}
                  className="flex flex-col gap-2 p-2 rounded-2xl border border-slate-300 dark:border-slate-700 bg-slate-100 dark:bg-dark-900/60"
                >
                  <p id={noteId} className="px-1 text-caption font-semibold text-slate-700 dark:text-slate-300">
                    {note}
                  </p>
                  {buttons}
                </div>
              ) : (
                <div key={column[0].id} className="flex flex-col gap-3">
                  {buttons}
                </div>
              );
            })}
          </div>

          {/* ACTIVE STAGE TOOL MATRIX */}
          <div className="bg-white dark:bg-dark-900/80 border border-slate-200 dark:border-slate-800 rounded-3xl p-6 space-y-4 shadow-xl">
            <div className="flex flex-wrap items-center justify-between gap-x-4 gap-y-1 border-b border-slate-200 dark:border-slate-800 pb-3">
              <div className="flex items-center gap-2">
                <Layers className="w-4 h-4 text-cyan-600 dark:text-cyan-400" aria-hidden="true" />
                <h3 className="text-sm font-bold text-slate-900 dark:text-white">
                  {shownStage?.title} &bull; Individual Tool Telemetry
                </h3>
              </div>
              <span className="text-xs text-slate-600 dark:text-slate-400 font-mono">
                {shownCards.length} tool(s) registered
                {shownStage && stageTime(shownStage.id) ? ` \u00b7 stage time ${stageTime(shownStage.id)}` : ''}
              </span>
            </div>

            {telemetryChecked && hasJob && shownStage && stageRequested(shownStage, activeJob) && stageRuns(shownStage, cards) && (
              <StageStatusLine
                title={shownStage.title}
                status={stageStatusOf(activeJob, shownStage.id)}
                finished={stageState(shownStage, activeJob, cards) === 'finished' && activeJob?.status === 'completed'}
              />
            )}

            {!telemetryChecked ? (
              <p role="status" className="text-xs text-slate-700 dark:text-slate-300">
                Reading the job from the server...
              </p>
            ) : serverUnreachable && !hasJob ? (
              <p role="alert" className="text-xs font-semibold text-rose-800 dark:text-rose-300">
                The server did not answer, so the state of the job is not known. The cards appear when it does.
              </p>
            ) : shownStage && !stageRequested(shownStage, activeJob) ? (
              <p className="text-xs text-slate-700 dark:text-slate-300">{STAGE_NOT_REQUESTED}</p>
            ) : shownStage && !stageRuns(shownStage, cards) ? (
              <p className="text-xs text-slate-700 dark:text-slate-300">{STAGE_NOT_RUN}</p>
            ) : (
              <>
              {shownStage?.id === GENE_PREDICTION && <GenePredictionRequestNote request={activeJob?.gene_prediction ?? null} />}
              <div className="grid grid-cols-1 md:grid-cols-2 gap-3.5">
                {shownCards.map((tool) => {
                  const output = artifactLabel(tool.outputArtifact, resultsDir);
                  return (
                    <div
                      key={tool.id}
                      className={`p-3.5 rounded-xl border transition-all ${
                        tool.status === 'completed'
                          ? 'bg-emerald-50/40 dark:bg-dark-950 border-emerald-200 dark:border-emerald-900/60'
                          : tool.status === 'running'
                          ? 'bg-cyan-50/60 dark:bg-cyan-950/20 border-cyan-400 dark:border-cyan-500/60 running-halo'
                          : tool.status === 'failed'
                          ? 'bg-rose-50 dark:bg-rose-950/30 border-rose-400 dark:border-rose-700'
                          : 'bg-slate-50 dark:bg-dark-950/40 border-slate-200 dark:border-slate-800'
                      }`}
                    >
                      <div className="flex items-center justify-between gap-2 mb-1.5">
                        <div className="flex items-center gap-2 min-w-0">
                          <span className="text-xs font-bold text-slate-900 dark:text-slate-100 break-words [overflow-wrap:anywhere]">{tool.name}</span>
                        </div>
                        <div className="flex items-center gap-2 shrink-0">
                          {tool.duration && (
                            <span className="text-caption font-mono text-slate-700 dark:text-slate-400">{tool.duration}</span>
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
                            {cardStatusLabel(tool, cardContext)}
                          </span>
                        </div>
                      </div>

                      <div
                        className={`text-caption font-mono leading-relaxed break-words [overflow-wrap:anywhere] ${
                          tool.status === 'failed'
                            ? 'text-rose-800 dark:text-rose-300 font-semibold'
                            : 'text-slate-600 dark:text-slate-400'
                        }`}
                        role={tool.status === 'failed' ? 'alert' : undefined}
                      >
                        {cardDetail(tool, cardContext)}
                      </div>
                      {output && (
                        <div className="mt-1.5 text-caption font-mono leading-relaxed text-slate-700 dark:text-slate-300 break-words [overflow-wrap:anywhere]">
                          <span className="font-bold">Output:</span> {output}
                        </div>
                      )}
                    </div>
                  );
                })}
              </div>
              </>
            )}
          </div>
        </>
      )}

      {/* LIVE STREAMING TERMINAL CONSOLE */}
      <div className="focus-on-dark bg-slate-950 border border-slate-800 rounded-3xl overflow-hidden shadow-2xl">
        <div className="bg-slate-900 px-4 py-2.5 border-b border-slate-800 flex flex-wrap items-center justify-between gap-x-3 gap-y-2">
          <div className="flex min-w-0 items-center gap-2">
            <Terminal className="w-4 h-4 shrink-0 text-cyan-400" aria-hidden="true" />
            <span className="text-xs font-mono font-bold text-slate-200">
              Live Pipeline Execution Logs (PipelineReporter)
            </span>
          </div>

          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={() => setAutoScroll(!autoScroll)}
              className={`text-caption font-mono whitespace-nowrap px-2 py-1 rounded-md border transition cursor-pointer focus-visible:ring-2 focus-visible:ring-cyan-400 focus-visible:outline-none ${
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
              className="p-1 rounded-md bg-slate-200 hover:bg-slate-300 dark:bg-dark-800 dark:hover:bg-dark-750 border border-slate-300 dark:border-slate-700 text-slate-600 dark:text-slate-400 hover:text-slate-900 dark:hover:text-slate-200 transition cursor-pointer focus-visible:ring-2 focus-visible:ring-cyan-400 focus-visible:outline-none"
              title="Copy terminal logs"
              aria-label="Copy terminal logs"
            >
              {copiedLogs ? <Check className="w-3.5 h-3.5 text-emerald-400" aria-hidden="true" /> : <Copy className="w-3.5 h-3.5" aria-hidden="true" />}
            </button>
          </div>
        </div>

        <div
          ref={consoleRef}
          role="region"
          aria-label="Live pipeline execution logs (scrolls)"
          tabIndex={0}
          className="p-4 font-mono text-xs text-slate-300 bg-black/40 h-80 overflow-y-auto space-y-1 focus-visible:-outline-offset-2"
        >
          {logLines.length === 0 ? (
            <div className="text-slate-400 italic">No logs recorded yet. Waiting for tool progress...</div>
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

