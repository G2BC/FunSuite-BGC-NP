/**
 * FunSuite-BGC-NP REST API Client
 * Interacts with the Python multi-threaded backend server.
 */

import { AnnotationExportsResponse, BgcContextRowsResponse, BgcGeneEvidenceRowsResponse, ConsolidatedSampleReport, StepStatus } from '../types/bgc';
import { PREDATES_FIVE_STEPS, predatesFiveSteps, readStages, type StageInfo, type StepId } from '../utils/steps';
import type { HostContext } from '../utils/hostContext';
import { parseOpenedFolder, parseResultsFolders, type OpenedFolder, type ResultsFolder } from '../utils/resultsFolders';
import { rulesDocumentSource, type RulesDocumentSource } from '../utils/rulesDocument';

export interface StagedUploadResult {
  success: boolean;
  sample_name: string;
  staging_dir: string;
  filename: string;
  detected_format: string;
  size_bytes: number;
  files: string[];
}

/**
 * CASSIS anchor genes: IDs typed by the user. SMIPS lists no anchor in BGC Mining since decision 41 (T316): it runs in
 * BGC Annotate on the proteins of the consolidated BGCs.
 */
export type CassisAnchorSource = 'ids';

export interface PipelineStartOptions {
  sample_name: string;
  input_folder: string;
  tools?: string;
  cpus?: number;
  skip_corefinder?: boolean;
  skip_bigscape?: boolean;
  skip_mibig_blast?: boolean;
  // The launcher names inputs by kind only: the server resolves every location itself and
  // refuses a request that names a tool installation or a path (T70).
  cassis_anchor_source?: CassisAnchorSource;
  cassis_anchors?: string[];
  // icsBGC's anchor scan alone (T71): true skips cassis.pl and leaves every locus with
  // boundary_method = not_computed. Off unless the user ticks it; never a MEME location.
  icsbgc_skip_cassis?: boolean;
  // Deep-PK (T95, decision 15): true sends the unique predicted SMILES of Bioactivity & Properties to the Deep-PK
  // server (University of Queensland). Off unless the user ticks the box; a JSON boolean only,
  // and never an endpoint or a cache path.
  deeppk?: boolean;
  // CHAMOIS (T101, decision 15): true runs the upstream chamois predict in Chemical Classification, locally (nothing is
  // sent anywhere), to predict ChemOnt classes from each region's genes. Off unless the user ticks the
  // box; a JSON boolean only, and never a binary, environment or path.
  chamois?: boolean;
  // PARAS (T243): true asks upstream PARAS's standard model about the A domains of Chemical Structure, run locally (nothing is sent
  // anywhere). ON when absent since T453 (board decision 56), so the launcher sends `false` when its box is unticked; a JSON boolean
  // only, never a model, environment or path.
  paras?: boolean;
  // CUPP (T394, decision 42; decision 38's opt-in pattern): true adds BGC Annotate's `cupp` annotator (CUPP 4.0.0 with its 2023.1
  // library, run locally: nothing is sent anywhere) to the job's annotators. Off unless the user ticks the box; a JSON boolean
  // only, never a binary, library or path.
  cupp?: boolean;
  /**
   * The structure search (T287 split (b)): true adds BGC Annotate's opt-in `structure_search` annotator (Baktfold: ProstT5 on the CPU and Foldseek against Swiss-Prot, AFDBClusters, PDB
   * and CATH, local; a class and a name at E4, never a role). `structure_search_scope` is the proteins it covers: `all` (the server's default, not sent) or `dark` (only the proteins the
   * job's InterProScan rows leave unnamed); the server refuses a scope without the box.
   */
  structure_search?: boolean;
  structure_search_scope?: 'all' | 'dark';
  // eggNOG-mapper's opt-in sensitive search (T594, the user's decision of 2026-10-30): true searches DIAMOND's sensitive sensitivity with --iterate instead of
  // its default one. BGC Annotate always searches the Fungi-only database, so there is no option for the whole one. Off unless the user ticks the box; a
  // JSON boolean only, never a database, binary or path.
  eggnog_sensitive?: boolean;
  // HIT-EC (T497, board decision 58): BGC Annotate's `ec_predictor_hitec` annotator (HIT-EC 2.0.0, run locally: nothing is sent
  // anywhere). ON when absent, so the launcher sends `false` when its box is unticked; a JSON boolean only, never a model, environment
  // or path.
  hitec?: boolean;
  // ConTP (T540, the user's answers of 2026-10-29): BGC Annotate's `contp` annotator (ConTP 1.0.0, a non-commercial licence, run locally:
  // nothing is sent anywhere). ON when absent, so the launcher sends `false` when its box is unticked (T541); a JSON boolean only, never a model, environment or path.
  contp?: boolean;
  // DeepTMHMM2 in BGC Annotate's InterProScan run (T655, the user's decision of 2026-11-01): `false` leaves it out of the run (it is the run's critical path on an engine that
  // emulates its image). ON when absent, so the launcher sends `false` when its box is unticked; a JSON boolean only, never a member list, image or path.
  deeptmhmm2?: boolean;
  // The host context (T677 D2, board decision 79): where the host of the organism lives, a string of `HostContext` only, never inferred. `unknown` (nothing
  // declared) when absent, so the launcher sends a value only when the person picks `plant`, `animal` or `both`; the server refuses any other string.
  host_context?: HostContext;
  // Opt-in Gene Prediction (T553, board decision 65, T542 D2): true runs `funsuite gene-prediction` before BGC Mining on the staged genome (one
  // small sequence). Off unless the user ticks the box; a JSON boolean only. The two fields below belong to it and the server refuses them without it.
  gene_prediction?: boolean;
  // The strategy that runs (one that can run now: `GET /api/pipeline/gene-prediction` lists them); the decided default `combined` has no runner until
  // T559, so a request that names none is refused with the reason, never run with another predictor.
  gene_prediction_strategy?: string;
  // How the host genome's gene models are had: `ncbi` (default; fetched at run time), `offline` (the server's cache only), `file` (an uploaded GFF3,
  // `uploadHostModels`) or `none`. A name, never a path.
  gene_prediction_host_models?: HostModelsMode;
}

/** The ways the host genome's gene models are had (`gene_prediction_job.HOST_MODES`). */
export type HostModelsMode = 'ncbi' | 'offline' | 'file' | 'none';

/** What the server can run for the tools whose inputs or modes the launcher collects (T70, T71). */
export interface LauncherToolAvailability {
  cassis: { ready: boolean; errors: string[] };
  /**
   * BGC Annotate's InterProScan and SMIPS (decision 41, T316), which every job runs on the proteins of the consolidated BGCs:
   * the install with every member, its images in a container engine that answers, Nextflow, and smips.pl.
   */
  bgc_annotate: { ready: boolean; errors: string[] };
  /**
   * The same checks for the InterProScan run that leaves DeepTMHMM2 out (T655: the launcher's DeepTMHMM2 box unticked): its data, image and the 8 GB
   * the container engine needs for it are not demanded of such a job.
   */
  bgc_annotate_without_deeptmhmm2: { ready: boolean; errors: string[] };
  /** icsBGC's two modes: every anchor delimited by cassis.pl, or the PF05141 anchor scan alone. */
  icsbgc: {
    delimit_ready: boolean;
    delimit_errors: string[];
    anchor_scan_ready: boolean;
    anchor_scan_errors: string[];
  };
  /** Deep-PK's offline checks (settings, cache folder, rdkit); the service itself is never contacted. */
  deeppk: { ready: boolean; errors: string[] };
  /** CHAMOIS's local checks (the chamois binary, its packages and bundled model); nothing is sent anywhere. */
  chamois: { ready: boolean; errors: string[] };
  /** PARAS's local checks (its helper environment, programs, packages and the pinned model files); nothing is sent anywhere. */
  paras: { ready: boolean; errors: string[] };
  /**
   * CUPP's local checks (T394: BGC Annotate's opt-in annotator; its installation, every pinned file at its pinned size, and this
   * platform's binary answering its pinned version); nothing is downloaded or sent anywhere.
   */
  cupp: { ready: boolean; errors: string[] };
  /**
   * The structure search's local checks (T287 split (b): BGC Annotate's opt-in `structure_search` annotator; Baktfold's 52 database files and ProstT5 at their pinned sizes, its helper
   * environment, and the label tables built from its database); nothing is downloaded or sent anywhere.
   */
  structure_search: { ready: boolean; errors: string[] };
  /**
   * HIT-EC's local checks (T497: BGC Annotate's `ec_predictor_hitec` annotator; its helper environment's packages at their pinned
   * versions and the checkpoint and code files at their pinned size and sha256); nothing is downloaded or sent anywhere.
   */
  hitec: { ready: boolean; errors: string[] };
  /**
   * ConTP's local checks (T540: BGC Annotate's `contp` annotator; its helper environment's packages at their pinned versions, the ten
   * files at their pinned size and sha256 and ESM-2 650M's two files in torch's hub cache); nothing is downloaded or sent anywhere.
   */
  contp: { ready: boolean; errors: string[] };
  /**
   * Opt-in Gene Prediction (T553): the pre-flight of the predictors that can run now (geneml, tiberius) and of minimap2, which the host-genome models need
   * (a mode other than `none`). Absent from a server that predates T553. Nothing is downloaded or sent anywhere by the check.
   */
  gene_prediction?: Record<string, { ready: boolean; errors: string[] }>;
}

export interface PipelineStartResult {
  success: boolean;
  job_id: string;
  sample_name: string;
  status: string;
  message: string;
}

export interface ToolTelemetry {
  id: string;
  name: string;
  /** The stage the card belongs to: a step id (T253). Its badge and title are the catalogue's (`utils/steps.ts`). */
  stage: StepId;
  /** `stopped`: a cancel of the job terminated the subprocess that ran the card (T305); its `logSnippet` says so. */
  status: 'pending' | 'running' | 'completed' | 'bypassed' | 'failed' | 'stopped';
  /**
   * The card's own run time. Empty for the cards of a stage that runs as one process (every stage but BGC Mining):
   * the stage's time is in `JobState.stage_durations`, never repeated on each card (T122).
   */
  duration?: string;
  /** The real file or folder the card produced, as the runner wrote it (absolute); empty until then. */
  outputArtifact?: string;
  logSnippet?: string;
  /** An opt-in tool (CHAMOIS, Deep-PK): it runs only when the launcher's box was ticked. */
  optIn?: boolean;
}

/**
 * The cards and stages every job has (`GET /api/pipeline/tools`, T122, T253): what the progress page shows
 * before a job exists. The same list a job is built from, so the page keeps none of its own; the stages are
 * the five steps, read through `readStages()` (`utils/steps.ts`).
 */
export interface PipelineCatalogue {
  /** `5` (`utils/steps.ts` `PIPELINE_LAYOUT`); a server that predates the five-step layout sends none. */
  pipeline_layout?: number;
  tools: Pick<ToolTelemetry, 'id' | 'name' | 'stage' | 'optIn'>[];
  stages: StageInfo[];
}

/** What the job record keeps of the Gene Prediction request (T553; `gene_prediction_job.GenePredictionRequest.as_record`). */
export interface GenePredictionJobRecord {
  requested: true;
  strategy: string;
  host_models: HostModelsMode;
  offline: boolean;
  host_models_file: string | null;
  max_sequence_bp: number;
  policy_version: string;
}

export interface JobState {
  id: string;
  sample_name: string;
  input_path: string;
  output_dir: string;
  status: 'pending' | 'running' | 'completed' | 'failed' | 'cancelled';
  /**
   * `5` for a job of the five-step layout (decision 39). A server that predates the renumbering sends no such key: the
   * page reads it through `predatesFiveSteps()` before anything else and shows `PREDATES_FIVE_STEPS` instead of its stages.
   */
  pipeline_layout: number;
  /**
   * The stages running now (step ids, in the order they started): two at once while BGC Annotate and Chemical Structure
   * run side by side. A failed or cancelled job keeps the stages it stopped in; a completed one has none.
   */
  running_stages: StepId[];
  progress_percent: number;
  created_at: string;
  duration: string;
  /** Why the job failed (`status: 'failed'`); `null` otherwise. */
  error_message: string | null;
  results_path: string | null;
  /**
   * Problems a job survived (T116): it finished and its results are in the dataset, but something
   * they should hold is missing or was not saved (a RAIChU diagram that exists and cannot be read,
   * the run logs that could not be written). A job whose step results did not reach the dataset
   * is `failed` with its `error_message`, not `completed` with a warning.
   */
  warnings: string[];
  /**
   * How long each stage that ended took, keyed by its step id: a stage that finished, or the one the job stopped in (it
   * stays in `running_stages`). A stage still running is absent.
   */
  stage_durations: Partial<Record<StepId, string>>;
  /**
   * The status level each stage ended with (T452, `StepStatus`): the one its report records, or `failed` with the reason when the step
   * stopped before it wrote a report. A stage that has not ended, or whose report records none, is absent: the page says "not
   * recorded" (read through `utils/stepStatus.ts`, which also reads a server that predates T452, and sends none, as "not recorded").
   */
  stage_status: Partial<Record<StepId, StepStatus>>;
  /**
   * Opt-in Gene Prediction as this job was asked for it (T553; `GenePredictionRequest.as_record()`): the strategy, how the host genome's models are had and
   * the size limit; `null` when the box was not ticked. Absent from a server that predates T553. Read by `utils/progressCards.ts` only.
   */
  gene_prediction?: GenePredictionJobRecord | null;
  /** The opt-in stages this job was asked to run (step ids): `['gene-prediction']` when its box was ticked. Absent from a server that predates T553. */
  requested_stages?: StepId[];
  tools: ToolTelemetry[];
  total_logs: number;
}

export interface PipelineStatusResult {
  status: string;
  job: JobState | null;
}

export interface PipelineLogsResult {
  job_id: string | null;
  offset: number;
  lines: string[];
  total_logs: number;
  status: string;
  progress_percent?: number;
  running_stages?: StepId[];
}

export interface SampleItem {
  id: string;
  name: string;
  organism?: string;
  strain?: string;
  path: string;
  is_bundled: boolean;
  /** True when the sample's consolidated JSON cannot be read (T116); `error` says why. */
  unreadable?: boolean;
  error?: string | null;
  /** A sample of an opened results folder (T759): the folder's id and path, the sample's place in it, and whether this version loads it. */
  folder?: string;
  folder_path?: string;
  relative?: string;
  loadable?: boolean;
}

const BASE_URL = '';

/**
 * The `error` the server put in the body of a failed request (`{"error": ..., "status": ...}`), or
 * `null` when the body is not that (an empty or non-JSON body, a proxy's HTML page).
 */
export async function responseErrorMessage(res: Response): Promise<string | null> {
  try {
    const data = await res.json();
    return typeof data?.error === 'string' && data.error.trim() ? data.error : null;
  } catch {
    return null;
  }
}

/**
 * Check backend health
 */
export async function checkServerHealth(): Promise<boolean> {
  try {
    const res = await fetch(`${BASE_URL}/api/health`);
    if (!res.ok) return false;
    const data = await res.json();
    return data.status === 'healthy';
  } catch {
    return false;
  }
}

/**
 * The number of CPUs the server may give one job, from `GET /api/health` (`cpus`): the launcher's
 * slider maximum and its default. `null` when the server does not answer or reports no positive
 * whole number: the launcher then names no thread count and the server uses every CPU it has.
 */
export async function fetchServerCpus(): Promise<number | null> {
  try {
    const res = await fetch(`${BASE_URL}/api/health`);
    if (!res.ok) return null;
    const data = await res.json();
    return Number.isInteger(data.cpus) && data.cpus >= 1 ? data.cpus : null;
  } catch {
    return null;
  }
}

/**
 * What `GET /api/health` says about the environment this server runs in (`env_warning`): the
 * `FUNSUITE_*` variables `funsuite setup` stores that this process lacks, with the exact remedy.
 * `null` when none is missing, when the server does not answer, or when it reports no text.
 */
export async function fetchServerEnvWarning(): Promise<string | null> {
  try {
    const res = await fetch(`${BASE_URL}/api/health`);
    if (!res.ok) return null;
    const data = await res.json();
    return typeof data.env_warning === 'string' && data.env_warning.trim() ? data.env_warning : null;
  } catch {
    return null;
  }
}

/**
 * One licensed tool as `GET /api/health` reports it (`licensed_tools`, T668): SignalP 6, DeepLoc 2.1 and Phobius are the user's choice at
 * `funsuite setup`. `used` says whether this installation uses the tool; `choice` how that is known (`chosen`, `declined`, `installed_copy` and
 * `explicit_dir`: an installation made before T668 with no recorded choice, `undecided`, `unreadable`).
 */
export interface LicensedToolUse {
  tool: string;
  label: string;
  licensor: string;
  used: boolean;
  choice: string;
  installed: boolean;
  decided_at: string | null;
}

/** The licensed tools this installation uses, from `GET /api/health`. `null` when the server does not answer or reports none. */
export async function fetchServerLicensedTools(): Promise<LicensedToolUse[] | null> {
  try {
    const res = await fetch(`${BASE_URL}/api/health`);
    if (!res.ok) return null;
    const data = await res.json();
    return Array.isArray(data.licensed_tools) ? (data.licensed_tools as LicensedToolUse[]) : null;
  } catch {
    return null;
  }
}

/**
 * The running version, its licence and where its source is offered (AGPL-3.0 section 13), from
 * `GET /api/health`. `null` when the server does not answer or gives no http(s) source address.
 */
export interface ServerInfo {
  version: string;
  commit: string | null;
  license: string;
  source_url: string;
}

export async function fetchServerInfo(): Promise<ServerInfo | null> {
  try {
    const res = await fetch(`${BASE_URL}/api/health`);
    if (!res.ok) return null;
    const data = await res.json();
    // The address goes into an href: only a web address is accepted, never javascript: or data:.
    if (typeof data.source_url !== 'string' || !/^https?:\/\//i.test(data.source_url)) return null;
    return {
      version: typeof data.version === 'string' ? data.version : '',
      commit: typeof data.commit === 'string' ? data.commit : null,
      license: typeof data.license === 'string' ? data.license : '',
      source_url: data.source_url,
    };
  } catch {
    return null;
  }
}

/**
 * Upload a genome file or archive with strict BGC Mining validation
 */
export async function uploadGenomeFile(file: File): Promise<StagedUploadResult> {
  const formData = new FormData();
  formData.append('file', file, file.name);

  const res = await fetch(`${BASE_URL}/api/upload`, {
    method: 'POST',
    body: formData,
  });

  const data = await res.json();
  if (!res.ok) {
    throw new Error(data.error || `Upload failed with status ${res.status}`);
  }

  return data as StagedUploadResult;
}

/**
 * Readiness of the tools the launcher offers or every job needs (CASSIS, icsBGC, BGC Annotate's InterProScan and SMIPS,
 * Deep-PK, CHAMOIS, PARAS, CUPP) on the server, from the checks a job's pre-flight runs
 */
export async function fetchLauncherToolAvailability(): Promise<LauncherToolAvailability> {
  const res = await fetch(`${BASE_URL}/api/tools/availability`);
  if (!res.ok) {
    throw new Error(`Failed to check the server's tool installation (HTTP ${res.status})`);
  }
  const data = await res.json();
  return data.tools as LauncherToolAvailability;
}

/**
 * What the launcher is told about opt-in Gene Prediction (T553; `GET /api/pipeline/gene-prediction`): the size limit this server applies, the strategies and
 * whether each can run now, the ways to have the host-genome models and the network note. Returned as received; `utils/genePredictionLauncher.ts`
 * reads it. A server that predates T553 answers 404, which is an error here (the launcher then offers no Gene Prediction box and says why).
 */
export async function fetchGenePredictionOptions(signal?: AbortSignal): Promise<unknown> {
  const res = await fetch(`${BASE_URL}/api/pipeline/gene-prediction`, { signal });
  if (!res.ok) {
    const reason = await responseErrorMessage(res);
    throw new Error(reason ?? `HTTP ${res.status} from the server for its Gene Prediction options.`);
  }
  return res.json();
}

/**
 * Store a host-model file (a GFF3 in the coordinates of the sequence) for the genome already staged as `stagedSample` (T553;
 * `POST /api/upload-host-models`). The server keeps it under its own name, outside the staged genome's folder, and a start request refers to it by
 * the mode `file`, never by a path.
 */
export async function uploadHostModels(stagedSample: string, file: File): Promise<{ filename: string; size_bytes: number }> {
  const formData = new FormData();
  formData.append('file', file, file.name);
  const res = await fetch(`${BASE_URL}/api/upload-host-models?${new URLSearchParams({ sample: stagedSample })}`, { method: 'POST', body: formData });
  const data = await res.json();
  if (!res.ok) {
    throw new Error(data.error || `The host-model upload failed with status ${res.status}`);
  }
  return data as { filename: string; size_bytes: number };
}

/**
 * Gene Prediction's files of a sample (T553; `GET /api/results/gene-prediction-files`): the annotated GenBank, the GFF3, the proteins, the rejected models and the
 * report that are in its `gene_prediction/` folder. Returned as received; `utils/genePredictionFiles.ts` words it. An error carries the server's
 * own reason (a 404 says Gene Prediction has not run on the sample) and a cancelled request (`signal`) throws an AbortError.
 */
export async function fetchGenePredictionFiles(sampleId: string, signal?: AbortSignal): Promise<unknown> {
  const res = await fetch(`${BASE_URL}/api/results/gene-prediction-files?${new URLSearchParams({ sample: sampleId })}`, { signal });
  if (!res.ok) {
    const reason = await responseErrorMessage(res);
    throw new Error(reason ?? `HTTP ${res.status} from the server for the Gene Prediction files of sample ${sampleId}.`);
  }
  return res.json();
}

/** The address that downloads one of Gene Prediction's files by its role (`genbank`, `gff3`, `proteins`, `rejected`, `report`). A plain link: the server answers with an attachment. */
export function getGenePredictionFileUrl(sampleId: string, role: string): string {
  return `${BASE_URL}/api/results/gene-prediction-files?${new URLSearchParams({ sample: sampleId, file: role })}`;
}

/** The address of one BGC's GenBank, cut on request from the sample's final GenBank (T623, D-O5; `bgc` is the BGC's id, the `region_id` of the file). A plain link. */
export function getFinalOutputBgcUrl(sampleId: string, bgcId: string): string {
  return `${BASE_URL}/api/results/final-output?${new URLSearchParams({ sample: sampleId, bgc: bgcId })}`;
}

/**
 * The final output of a sample (T621; `GET /api/results/final-output`): the files of `h_final_output/` that its manifest lists. Returned as received;
 * `utils/finalOutputFiles.ts` words it. An error carries the server's own reason (a 404 names `funsuite export`) and a cancelled request throws an AbortError.
 */
export async function fetchFinalOutputFiles(sampleId: string, signal?: AbortSignal): Promise<unknown> {
  const res = await fetch(`${BASE_URL}/api/results/final-output?${new URLSearchParams({ sample: sampleId })}`, { signal });
  if (!res.ok) {
    const reason = await responseErrorMessage(res);
    throw new Error(reason ?? `HTTP ${res.status} from the server for the final output of sample ${sampleId}.`);
  }
  return res.json();
}

/**
 * One TSV of the final output read as text (T629: the Starship summary the Starship Machinery tab words; `GET /api/results/final-output?file=`, a file of the
 * manifest the server checks by its bytes). The server sends an attachment, which `fetch` reads as it would any body. An error carries the server's own reason;
 * a cancelled request throws an AbortError.
 */
export async function fetchFinalOutputText(sampleId: string, name: string, signal?: AbortSignal): Promise<string> {
  const res = await fetch(getFinalOutputFileUrl(sampleId, name), { signal });
  if (!res.ok) {
    const reason = await responseErrorMessage(res);
    throw new Error(reason ?? `HTTP ${res.status} from the server for ${name} of sample ${sampleId}.`);
  }
  return res.text();
}

/** The address that downloads one file of the final output by its name in the listing. A plain link: the server answers with an attachment. */
export function getFinalOutputFileUrl(sampleId: string, name: string): string {
  return `${BASE_URL}/api/results/final-output?${new URLSearchParams({ sample: sampleId, file: name })}`;
}

/** Where the server answers with the document; the address of a request that takes no parameter. */
export const RULES_DOCUMENT_URL = '/api/docs/features-and-rules';

/**
 * The features and rules document of the version the server runs (T772a; `GET /api/docs/features-and-rules`): its Markdown text and the code it belongs to (the
 * version and commit the server sends in headers). The address takes no parameter. An error carries the server's own sentence (a 404 says the document is not
 * part of this installation) and a cancelled request throws an AbortError.
 */
export async function fetchRulesDocument(signal?: AbortSignal): Promise<{ text: string; source: RulesDocumentSource }> {
  const res = await fetch(`${BASE_URL}${RULES_DOCUMENT_URL}`, { signal });
  if (!res.ok) {
    const reason = await responseErrorMessage(res);
    throw new Error(reason ?? `HTTP ${res.status} from the server for the features and rules document.`);
  }
  return { text: await res.text(), source: rulesDocumentSource(res.headers) };
}

/**
 * Launch a web job: every pipeline step the server runs
 */
export async function startPipeline(options: PipelineStartOptions): Promise<PipelineStartResult> {
  const res = await fetch(`${BASE_URL}/api/pipeline/start`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(options),
  });

  const data = await res.json();
  if (!res.ok) {
    throw new Error(data.error || `Failed to start pipeline: ${res.statusText}`);
  }

  return data as PipelineStartResult;
}

/**
 * The cards and stages every job has, from the server (`GET /api/pipeline/tools`)
 */
export async function getPipelineCatalogue(): Promise<PipelineCatalogue> {
  const res = await fetch(`${BASE_URL}/api/pipeline/tools`);
  if (!res.ok) {
    throw new Error(`Failed to fetch the pipeline's tool list: HTTP ${res.status}`);
  }
  const data = await res.json();
  // A server that predates the five-step layout sends numbered `steps` and no layout: the one message (decision 39).
  if (data && typeof data === 'object' && predatesFiveSteps(data)) throw new Error(PREDATES_FIVE_STEPS);
  if (!Array.isArray(data?.tools)) {
    throw new Error("The server's tool list is not in the expected shape (tools and stages).");
  }
  return { pipeline_layout: data.pipeline_layout, tools: data.tools, stages: readStages(data.stages) };
}

/**
 * Retrieve current pipeline telemetry status
 */
export async function getPipelineStatus(jobId?: string): Promise<PipelineStatusResult> {
  const query = jobId ? `?job_id=${encodeURIComponent(jobId)}` : '';
  const res = await fetch(`${BASE_URL}/api/pipeline/status${query}`);
  if (!res.ok) {
    throw new Error(`Failed to fetch pipeline status: ${res.statusText}`);
  }
  return (await res.json()) as PipelineStatusResult;
}

/**
 * Retrieve streaming logs starting from offset
 */
export async function getPipelineLogs(jobId?: string, offset: number = 0): Promise<PipelineLogsResult> {
  const params = new URLSearchParams();
  if (jobId) params.append('job_id', jobId);
  params.append('offset', String(offset));

  const res = await fetch(`${BASE_URL}/api/pipeline/logs?${params.toString()}`);
  if (!res.ok) {
    throw new Error(`Failed to fetch logs: ${res.statusText}`);
  }
  return (await res.json()) as PipelineLogsResult;
}

/**
 * Stop / Cancel running pipeline job
 */
export async function stopPipeline(jobId?: string): Promise<boolean> {
  const res = await fetch(`${BASE_URL}/api/pipeline/stop`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ job_id: jobId }),
  });
  if (!res.ok) return false;
  const data = await res.json();
  return data.success === true;
}

/**
 * List the processed samples found under the server's results root (no bundled datasets)
 */
export async function fetchSamplesList(): Promise<SampleItem[]> {
  const res = await fetch(`${BASE_URL}/api/samples`);
  if (!res.ok) return [];
  const data = await res.json();
  return data.samples || [];
}

/**
 * The results folders the user opened on the Home page (T759; `GET /api/results/folders`). `null` when the server does not offer them: it refuses
 * (403) unless it listens on a loopback address, and a server that does not answer, or answers something else, offers nothing either.
 */
export async function fetchResultsFolders(): Promise<ResultsFolder[] | null> {
  try {
    const res = await fetch(`${BASE_URL}/api/results/folders`);
    if (!res.ok) return null;
    return parseResultsFolders(await res.json());
  } catch {
    return null;
  }
}

/** Open (or open again, which scans it again) the folder at `path` on the server's machine. A refusal throws the server's sentence. */
export async function openResultsFolder(path: string): Promise<OpenedFolder> {
  const res = await fetch(`${BASE_URL}/api/results/folders`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ path }),
  });
  if (!res.ok) {
    const reason = await responseErrorMessage(res);
    throw new Error(reason ?? `HTTP ${res.status} from the server while opening the folder.`);
  }
  const opened = parseOpenedFolder(await res.json());
  if (!opened) throw new Error('The server replied with something that is not an opened folder.');
  return opened;
}

/** Forget an opened folder (the server's entry only; no file of the folder is touched). A refusal throws the server's sentence. */
export async function removeResultsFolder(id: string): Promise<void> {
  const res = await fetch(`${BASE_URL}/api/results/folders/remove`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ id }),
  });
  if (!res.ok) {
    const reason = await responseErrorMessage(res);
    throw new Error(reason ?? `HTTP ${res.status} from the server while removing the folder.`);
  }
}

/**
 * Fetch the consolidated dataset for one sample. The server matches `sample` against the exact
 * results directory name and answers 404 otherwise; there is no "active/latest run" fallback.
 */
export async function fetchSampleResults(sampleId: string): Promise<ConsolidatedSampleReport> {
  const id = (sampleId || '').trim();
  if (!id) {
    throw new Error('fetchSampleResults requires an explicit sample id');
  }
  const res = await fetch(`${BASE_URL}/api/results?sample=${encodeURIComponent(id)}`);
  if (!res.ok) {
    const reason = await responseErrorMessage(res);
    throw new Error(reason ?? `Failed to fetch results for sample ${id} (HTTP ${res.status})`);
  }
  return (await res.json()) as ConsolidatedSampleReport;
}

/**
 * Fetch one BGC's BGC-level evidence rows (T350, decision 42): the dataset `fetchSampleResults` gives holds BGC Annotate's
 * summaries and not these rows. `sampleId` is the results directory the dataset was served for, `bgcId` a BGC of it. A refusal
 * throws the server's own words (`{"error": ...}`), a cancelled request (`signal`) throws an AbortError.
 */
export async function fetchBgcContextRows(sampleId: string, bgcId: string, signal?: AbortSignal): Promise<BgcContextRowsResponse> {
  const query = `sample=${encodeURIComponent(sampleId)}&bgc=${encodeURIComponent(bgcId)}`;
  const res = await fetch(`${BASE_URL}/api/results/annotation-context?${query}`, { signal });
  if (!res.ok) {
    const reason = await responseErrorMessage(res);
    throw new Error(reason ?? `The server answered HTTP ${res.status} for the evidence rows of ${bgcId} of sample ${sampleId}.`);
  }
  return (await res.json()) as BgcContextRowsResponse;
}

/**
 * Fetch the gene evidence rows behind the summaries of one BGC's genes (T352, decision 42): the rows of
 * `bgc_annotate/evidence/<annotator>.tsv` that each gene's summary cites, in one answer for the BGC. The call is made like
 * `fetchBgcContextRows`: `sampleId` is the results directory the dataset was served for, a refusal throws the server's own words
 * and a cancelled request (`signal`) throws an AbortError.
 */
export async function fetchBgcGeneEvidenceRows(sampleId: string, bgcId: string, signal?: AbortSignal): Promise<BgcGeneEvidenceRowsResponse> {
  const query = `sample=${encodeURIComponent(sampleId)}&bgc=${encodeURIComponent(bgcId)}`;
  const res = await fetch(`${BASE_URL}/api/results/annotation-evidence?${query}`, { signal });
  if (!res.ok) {
    const reason = await responseErrorMessage(res);
    throw new Error(reason ?? `The server answered HTTP ${res.status} for the gene evidence rows of ${bgcId} of sample ${sampleId}.`);
  }
  return (await res.json()) as BgcGeneEvidenceRowsResponse;
}

/**
 * Build URL to download complete results and execution logs as a ZIP archive
 */
export function getResultsDownloadUrl(sampleName: string, jobId?: string): string {
  const params = new URLSearchParams();
  if (sampleName) params.append('sample', sampleName);
  if (jobId) params.append('job_id', jobId);
  return `${BASE_URL}/api/results/download?${params.toString()}`;
}

/**
 * Fetch the listing of BGC Annotate's exports (T368, board decision 51): the annotated TSV, GFF3 and GenBank files in the sample's
 * `bgc_annotate/exports/`, which carry the summaries (`consolidated/` is BGC Mining's and is not rewritten). The call is made like
 * `fetchBgcContextRows`: `sampleId` is the results directory the dataset was served for, a refusal throws the server's own words
 * (a 404 says BGC Annotate has not run or had no summary to export) and a cancelled request (`signal`) throws an AbortError.
 */
export async function fetchAnnotationExports(sampleId: string, signal?: AbortSignal): Promise<AnnotationExportsResponse> {
  const res = await fetch(`${BASE_URL}/api/results/annotation-exports?sample=${encodeURIComponent(sampleId)}`, { signal });
  if (!res.ok) {
    const reason = await responseErrorMessage(res);
    throw new Error(reason ?? `The server answered HTTP ${res.status} for the annotated exports of sample ${sampleId}.`);
  }
  return (await res.json()) as AnnotationExportsResponse;
}

/**
 * The address that downloads one of BGC Annotate's exports (`file` is a name of the listing: a flat file, `clusters/<id>.gbk` or the
 * listing's `archive`). A plain link: the server answers with an attachment, so the page does not navigate.
 */
export function getAnnotationExportUrl(sampleId: string, file: string): string {
  return `${BASE_URL}/api/results/annotation-exports?sample=${encodeURIComponent(sampleId)}&file=${encodeURIComponent(file)}`;
}
