import React, { useState, useRef, useEffect, useMemo } from 'react';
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
  ScrollText,
  Sprout,
} from 'lucide-react';
import { useBgcData } from '../context/BgcDataContext';
import { briefAvailability } from '../utils/availabilityReasons';
import { licensedToolsInUse } from '../utils/licensedTools';
import {
  uploadGenomeFile,
  uploadHostModels,
  startPipeline,
  fetchGenePredictionOptions,
  fetchLauncherToolAvailability,
  fetchServerCpus,
  fetchServerEnvWarning,
  fetchServerLicensedTools,
  type LicensedToolUse,
  StagedUploadResult,
  LauncherToolAvailability,
  PipelineStartOptions,
  type HostModelsMode,
} from '../services/api';
import { NETWORK_NOTE, ONE_SEQUENCE_SENTENCE, OPT_IN_SENTENCE } from '../utils/genePrediction';
import { CANDIDATE_CAPTAIN_WORDS, CAPTAIN_WORDS } from '../utils/captainOrientation';
import { DEFAULT_HOST_CONTEXT, HOST_CONTEXTS, HOST_CONTEXT_WORDS, readHostContext, type HostContext } from '../utils/hostContext';
import {
  BIGSCAPE_WITH_STEP_0_NOTE,
  COREFINDER_WITH_STEP_0_NOTE,
  FASTA_ALONE_NOTE,
  STARFISH_WITH_STEP_0_NOTE,
  defaultStrategyOption,
  fastaWithoutGff,
  initialStrategy,
  launcherBlocker,
  limitWords,
  readOptions,
  runnableStrategies,
  sampleNameProblem,
  type GenePredictionOptions,
} from '../utils/genePredictionLauncher';
import {
  BGC_ANNOTATE,
  BGC_MINING,
  BIOACTIVITY_PROPERTIES,
  CHEMICAL_CLASSIFICATION,
  CHEMICAL_STRUCTURE,
  GENE_PREDICTION,
  STEPS,
  stepBadge,
  stepLabel,
  stepTitle,
  type StepId,
} from '../utils/steps';

interface HomePageProps {
  navigate: (route: string) => void;
}

// The extensions of a BGC Mining upload, by kind: the same table as BGC_MINING_EXTENSION_GROUPS in
// src/funsuite_bgc_np/server/app.py (a frontend test compares the two), so the file picker, the
// check below and the refusal text are all built from one list.
const BGC_MINING_EXTENSION_GROUPS = {
  genbank: ['.gbk', '.gbff', '.gb', '.genbank'],
  fasta: ['.fasta', '.fna', '.fa'],
  gff: ['.gff', '.gff3'],
  archive: ['.zip', '.tar.gz', '.tgz'],
};

const ALLOWED_BGC_MINING_EXTENSIONS = [
  ...BGC_MINING_EXTENSION_GROUPS.genbank,
  ...BGC_MINING_EXTENSION_GROUPS.fasta,
  ...BGC_MINING_EXTENSION_GROUPS.gff,
  ...BGC_MINING_EXTENSION_GROUPS.archive,
];

function isAllowedBgcMining(filename: string): boolean {
  const lower = filename.toLowerCase();
  return ALLOWED_BGC_MINING_EXTENSIONS.some((ext) => lower.endsWith(ext));
}

function bgcMiningRejectionMessage(filename: string): string {
  const g = BGC_MINING_EXTENSION_GROUPS;
  return (
    `Invalid format "${filename}". ${stepTitle(BGC_MINING)} requires genome sequences in GenBank (${g.genbank.join(', ')}), ` +
    `FASTA (${g.fasta.join(', ')}) with optional GFF (${g.gff.join(', ')}), ` +
    `or a compressed archive (${g.archive.join(', ')}). ` +
    `Raw JSON reports cannot be used to start genome mining.`
  );
}

// What each step of the pipeline does, for the launcher's overview; its badge and title are the catalogue's (utils/steps.ts,
// T253), in the catalogue's order. One short line each, of similar length (T630, board decision 73): the cards of the grid have one
// size, and the long accounts of what a step runs are the About page's.
const STEP_OVERVIEW: Record<StepId, { icon: typeof Dna; color: string; desc: string }> = {
  [GENE_PREDICTION]: {
    icon: Sprout,
    color: 'border-teal-500/40 text-teal-700 dark:text-teal-400',
    desc: 'Opt-in: predicts the intact genes of one genomic sequence, such as a Starship.',
  },
  [BGC_MINING]: {
    icon: Dna,
    color: 'border-cyan-500/40 text-cyan-700 dark:text-cyan-400',
    desc: 'Multi-tool cluster discovery, starfish Starship captain search and BiG-SCAPE families.',
  },
  [BGC_ANNOTATE]: {
    icon: ScrollText,
    color: 'border-slate-500/40 text-slate-600 dark:text-slate-400',
    desc: 'Role and evidence level of every BGC gene from references, orthology, domains and transporters.',
  },
  [CHEMICAL_STRUCTURE]: {
    icon: Binary,
    color: 'border-emerald-500/40 text-emerald-700 dark:text-emerald-400',
    desc: 'Structure routing, A-domain substrate calls, RiPP precursors and RAIChU 2D structures.',
  },
  [CHEMICAL_CLASSIFICATION]: {
    icon: Layers,
    color: 'border-purple-500/40 text-purple-600 dark:text-purple-400',
    desc: 'NPClassifier and ClassyFire classes of the predicted structures, and the MIBiG hit class.',
  },
  [BIOACTIVITY_PROPERTIES]: {
    icon: Activity,
    color: 'border-amber-500/40 text-amber-700 dark:text-amber-400',
    desc: 'Molecular weight and ADMET-AI properties of the predicted structures; Deep-PK is opt-in.',
  },
};

interface BgcMiningToolDef {
  id: string;
  name: string;
  badge: string;
  desc: string;
  disabled?: boolean;
  /** Selectable only when the server's pre-flight checks for the tool pass (T70). */
  gated?: boolean;
}

// InterProScan and SMIPS are no BGC Mining engines (decision 41, T316): every job's BGC Annotate runs them on the proteins
// of the consolidated BGCs, so they have no card here (the BGC Annotate note below says whether this server can run them).
const BGC_MINING_TOOL_DEFINITIONS: BgcMiningToolDef[] = [
  {
    id: 'antismash',
    name: 'antiSMASH 8.0',
    badge: 'Core Engine (Mandatory)',
    desc: 'Profile HMM secondary metabolite cluster detection & core enzyme rule engine.',
    disabled: true,
  },
  {
    id: 'starfish',
    name: 'starfish',
    badge: 'Candidate captains (Optional)',
    desc: 'Finds and classifies candidate Starship captains in one genome (starfish Gene Finder). Element boundaries need other genomes and are not computed.',
  },
  {
    id: 'funbgcex',
    name: 'funbgcex',
    badge: 'Domain-Less',
    desc: 'Non-canonical enzyme motif detection for atypical biosynthetic clusters.',
  },
  {
    id: 'icsbgc',
    name: 'icsBGC',
    badge: 'Isocyanide Synthases',
    desc: "PF05141 anchor-gene scan for isocyanide synthases; each anchor is delimited by the upstream cassis.pl (MEME/FIMO required), except one antiSMASH's own CASSIS already delimited (an antiSMASH core gene, when antiSMASH runs), which keeps antiSMASH's borders; or, if you ask for the anchor scan only, each is kept as the anchor gene alone with no boundaries.",
  },
  {
    id: 'fbgm',
    name: 'f-BGM',
    badge: 'Deep Learning',
    desc: 'Deep learning protein representations (ESM-2) for fungal genome window mining.',
  },
  {
    id: 'cassis',
    name: 'CASSIS',
    badge: 'Cluster Borders',
    desc: "Upstream cassis.pl (MEME/FIMO promoter motifs) delimits the cluster around each anchor gene, one run per anchor, except antiSMASH core genes antiSMASH's own CASSIS already delimited. Needs the anchor gene IDs you give.",
    gated: true,
  },
  {
    id: 'corefinder',
    name: 'CoreFinder',
    badge: 'Transformer / RoBERTa (Optional)',
    desc: 'Language model token classifier predicting core biosynthetic enzymes (post-consolidation).',
  },
];

const GATED_TOOL_IDS = new Set(BGC_MINING_TOOL_DEFINITIONS.filter((t) => t.gated).map((t) => t.id));

/** The tools a job runs unless the user changes them (the launcher's first state and its Defaults button). */
const DEFAULT_SELECTED_TOOLS: Record<string, boolean> = {
  antismash: true,
  starfish: false,
  funbgcex: true,
  icsbgc: true,
  fbgm: false,
  cassis: false,
  corefinder: false,
};

export const HomePage: React.FC<HomePageProps> = ({ navigate }) => {
  const { loadSampleById, availableSamples } = useBgcData();

  const [isDragging, setIsDragging] = useState(false);
  const [uploadError, setUploadError] = useState<string | null>(null);
  const [isUploading, setIsUploading] = useState(false);
  const [isLaunching, setIsLaunching] = useState(false);
  const [stagedInfo, setStagedInfo] = useState<StagedUploadResult | null>(null);
  const [sampleName, setSampleName] = useState<string>('');
  // The launcher's thread count: the server's CPU count is both its maximum and its default (every
  // available CPU); null while the server has not answered or when it reports none.
  const [serverCpus, setServerCpus] = useState<number | null>(null);
  const [cpus, setCpus] = useState<number | null>(null);
  const [cpusChecked, setCpusChecked] = useState<boolean>(false);
  // The FUNSUITE_* variables `funsuite setup` stored that this server's shell lacks, with the remedy
  // (from GET /api/health): without them the tools below are reported as missing.
  const [envWarning, setEnvWarning] = useState<string | null>(null);
  // The licensed tools (SignalP 6, DeepLoc 2.1, Phobius) this installation uses: the user's choice at `funsuite setup`, from GET /api/health (T668).
  const [licensedTools, setLicensedTools] = useState<LicensedToolUse[] | null>(null);
  const licensedInUse = useMemo(() => licensedToolsInUse(licensedTools), [licensedTools]);
  const [selectedTools, setSelectedTools] = useState<Record<string, boolean>>(DEFAULT_SELECTED_TOOLS);
  const fileInputRef = useRef<HTMLInputElement>(null);

  // CASSIS (T70): selectable only when the server's own pre-flight passes, and started only with its
  // anchor gene IDs. The launcher sends input kinds, never a path or a tool location.
  const [serverAvailability, setAvailability] = useState<LauncherToolAvailability | null>(null);
  // With the server warning above, each card keeps its tool's own first sentence (utils/availabilityReasons.ts).
  const availability = useMemo(() => briefAvailability(serverAvailability, envWarning), [serverAvailability, envWarning]);
  const [availabilityError, setAvailabilityError] = useState<string | null>(null);
  const [cassisAnchorText, setCassisAnchorText] = useState<string>('');
  // icsBGC (T71): cassis.pl delimits every anchor unless the user explicitly asks for the anchor
  // scan alone. Off by default: a server without the CASSIS stack blocks the launch instead of
  // silently dropping the boundaries.
  const [icsbgcAnchorScanOnly, setIcsbgcAnchorScanOnly] = useState<boolean>(false);
  // Deep-PK (T95, decision 15): an external server receives the predicted structures, so the box
  // starts unticked for every job and the Defaults button and a replaced genome untick it again.
  const [deeppk, setDeeppk] = useState<boolean>(false);
  // CHAMOIS (T101, decision 15): optional and local (nothing is sent anywhere), still opt-in: the
  // box starts unticked for every job and the Defaults button and a replaced genome untick it.
  const [chamois, setChamois] = useState<boolean>(false);
  // PARAS (T243): an A-domain predictor of Chemical Structure, local (nothing is sent anywhere). ON BY DEFAULT since T453 (board decision 56:
  // FunSuite is a fungal pipeline and PARAS reached about 70 % observed accuracy on fungal A domains): the box starts ticked for every
  // job and the Defaults button and a replaced genome tick it again; unticked, the job is sent `paras: false` (the server's default is on).
  // The web job asks the standard model only (the all-substrates model needs about 7.3 GB of memory and is a command-line choice).
  const [paras, setParas] = useState<boolean>(true);
  // CUPP (T394, decision 42): BGC Annotate's opt-in CAZyme annotator, local (nothing is sent anywhere): the box starts unticked for
  // every job and the Defaults button and a replaced genome untick it. It loads a 1.8 GB library whole (about 11 GB of memory).
  const [cupp, setCupp] = useState<boolean>(false);
  // eggNOG-mapper's opt-in sensitive search (T594, the user's decision of 2026-10-30): BGC Annotate always searches the Fungi-only DIAMOND database,
  // by default at DIAMOND's default sensitivity; ticked, the job is sent `eggnog_sensitive: true` (the sensitive sensitivity with --iterate, slower).
  // The box starts unticked for every job and the Defaults button and a replaced genome untick it. There is no box for the whole eggNOG database.
  const [eggnogSensitive, setEggnogSensitive] = useState<boolean>(false);
  // HIT-EC (T497, board decision 58): BGC Annotate's EC-number predictor, local (nothing is sent anywhere). ON BY DEFAULT (an EC consensus
  // needs a third independent method family): the box starts ticked for every job and the Defaults button and a replaced genome tick it
  // again; unticked, the job is sent `hitec: false` (the server's default is on), as PARAS's box is.
  const [hitec, setHitec] = useState<boolean>(true);
  // ConTP (T541, T540: the user's answers of 2026-10-29): BGC Annotate's transporter annotator, local (nothing is sent anywhere), under a non-commercial licence. ON BY
  // DEFAULT (the KOfam precedent): the box starts ticked for every job and the Defaults button and a replaced genome tick it again; unticked, the job is sent
  // `contp: false` (the server's default is on), as HIT-EC's box is. A server where `funsuite setup --tools contp` was not run, or whose user does not accept the
  // licence, would fail the pre-flight of a job that asks for it: the box is the way out.
  const [contp, setContp] = useState<boolean>(true);
  // DeepTMHMM2 in BGC Annotate's InterProScan run (T655, the user's decision of 2026-11-01): the transmembrane-topology member, local (nothing is sent anywhere), and the
  // run's critical path on an engine that emulates its image. ON BY DEFAULT: the box starts ticked for every job and the Defaults button and a replaced genome tick it
  // again; unticked, the job is sent `deeptmhmm2: false` (the server's default is on), as HIT-EC's box is.
  const [deeptmhmm2, setDeeptmhmm2] = useState<boolean>(true);
  // The host context (T677 D2, board decision 79): where the host of the organism lives. Never inferred, so it starts at `unknown` (nothing declared) for every job
  // and the Defaults button and a replaced genome return to it; the job is sent `host_context` only when the person picks another value.
  const [hostContext, setHostContext] = useState<HostContext>(DEFAULT_HOST_CONTEXT);
  // Opt-in Gene Prediction (T553, board decision 65, T542 D2): the box starts UNTICKED for every job (the CHAMOIS pattern, decision 15), so a
  // job that does not tick it runs exactly as before. Everything it shows about the step comes from the server (the size limit, the strategies that can
  // run, the ways to have the host genome's models, the note on NCBI): the page keeps no number and no predictor of its own. Ticked, the person
  // chooses the strategy when the decided default cannot run (the server runs exactly the one it is sent), how the host genome's models are had, and
  // for `file` uploads the GFF3 as soon as it is chosen, so a refusal is read before Start.
  const [genePrediction, setGenePrediction] = useState<boolean>(false);
  const [gpOptions, setGpOptions] = useState<GenePredictionOptions | null>(null);
  const [gpOptionsError, setGpOptionsError] = useState<string | null>(null);
  const [gpStrategy, setGpStrategy] = useState<string | null>(null);
  const [gpHostMode, setGpHostMode] = useState<HostModelsMode>('ncbi');
  const [gpHostUpload, setGpHostUpload] = useState<{ state: 'idle' | 'uploading' | 'done' | 'error'; filename: string | null; message: string | null }>({
    state: 'idle',
    filename: null,
    message: null,
  });

  useEffect(() => {
    const controller = new AbortController();
    fetchGenePredictionOptions(controller.signal)
      .then((raw) => setGpOptions(readOptions(raw)))
      .catch((err: unknown) => {
        if (!controller.signal.aborted) setGpOptionsError(err instanceof Error ? err.message : "Could not read the server's Gene Prediction options.");
      });
    return () => controller.abort();
  }, []);

  useEffect(() => {
    let cancelled = false;
    fetchServerCpus().then((count) => {
      if (cancelled) return;
      setServerCpus(count);
      setCpus(count);
      setCpusChecked(true);
    });
    return () => {
      cancelled = true;
    };
  }, []);

  useEffect(() => {
    let cancelled = false;
    fetchServerEnvWarning().then((warning) => {
      if (!cancelled) setEnvWarning(warning);
    });
    return () => {
      cancelled = true;
    };
  }, []);

  useEffect(() => {
    let cancelled = false;
    fetchServerLicensedTools().then((rows) => {
      if (!cancelled) setLicensedTools(rows);
    });
    return () => {
      cancelled = true;
    };
  }, []);

  // What this server can run (CASSIS, icsBGC, BGC Annotate's InterProScan and SMIPS, Deep-PK, CHAMOIS, PARAS, CUPP, HIT-EC) is asked for
  // when the page
  // opens, beside the CPU count and the environment warning, not once a genome is staged: the checks
  // are the job pre-flight's own and take a moment on a full installation, so asking late left the
  // cards on "Checking this server's installation…" while the user was already choosing tools (T140).
  // The answer lives as long as this page; coming back to Home after a job mounts it again and asks
  // again, and a check that failed is asked again when a genome is staged.
  const [availabilityAttempt, setAvailabilityAttempt] = useState(0);
  useEffect(() => {
    let cancelled = false;
    setAvailabilityError(null);
    fetchLauncherToolAvailability()
      .then((result) => {
        if (!cancelled) setAvailability(result);
      })
      .catch((err: unknown) => {
        if (!cancelled) {
          setAvailabilityError(err instanceof Error ? err.message : "Could not check this server's tool installation.");
        }
      });
    return () => {
      cancelled = true;
    };
  }, [availabilityAttempt]);

  const isConfiguring = stagedInfo !== null;
  useEffect(() => {
    if (isConfiguring && availabilityError !== null) setAvailabilityAttempt((n) => n + 1);
  }, [isConfiguring]);

  /** Why a gated tool cannot be selected on this server, or null when it can. */
  const gatedToolLock = (id: string): string | null => {
    if (availabilityError) return availabilityError;
    if (!availability) return "Checking this server's installation…";
    if (id === 'cassis') {
      return availability.cassis.ready ? null : availability.cassis.errors[0] ?? 'CASSIS is not ready on this server.';
    }
    return null;
  };

  /** A tool is part of the run only while it is ticked and, if gated, not locked. CoreFinder is part of every run with Gene Prediction (T614: always with Gene Prediction). */
  const isSelected = (id: string): boolean =>
    (id === 'corefinder' && genePrediction) || (!!selectedTools[id] && !(GATED_TOOL_IDS.has(id) && gatedToolLock(id) !== null));

  const cassisAnchorIds = cassisAnchorText.split(/[\s,;]+/).filter(Boolean);

  /** What still blocks the launch (BGC Annotate's InterProScan, the CASSIS anchors, the icsBGC mode, an opt-in box), or null. */
  // The strategy the box runs: the person's choice, else the decided default when the server says it can run (never a predictor picked for them).
  const gpEffectiveStrategy = gpStrategy ?? (gpOptions ? initialStrategy(gpOptions) : null);
  const gpChoice = { strategy: gpEffectiveStrategy, hostMode: gpHostMode, hostFileName: gpHostUpload.state === 'done' ? gpHostUpload.filename : null };
  const gpSampleName = (sampleName.trim() || stagedInfo?.sample_name) ?? '';
  // the noun of a starfish YR call follows the input (T634, board decision 74): a captain on a Starship sequence (Gene Prediction ticked), a candidate captain in a whole genome
  const starfishWords = genePrediction ? CAPTAIN_WORDS : CANDIDATE_CAPTAIN_WORDS;
  const genePredictionBlocker = ((): string | null => {
    if (!genePrediction) return null;
    if (gpOptions === null) return gpOptionsError ? `${stepTitle(GENE_PREDICTION)}: ${gpOptionsError}` : `Reading the server's ${stepTitle(GENE_PREDICTION)} options…`;
    if (gpHostMode === 'file' && gpHostUpload.state === 'uploading') return 'Uploading the host-model file…';
    return sampleNameProblem(gpSampleName) ?? launcherBlocker(gpOptions, availability, gpChoice);
  })();

  // The InterProScan run this job will make (T655): the server checks it with DeepTMHMM2 and without, so an unticked box is not blocked by what only DeepTMHMM2 needs.
  const interproscanAvailability = availability ? (deeptmhmm2 ? availability.bgc_annotate : availability.bgc_annotate_without_deeptmhmm2) : null;

  const anchorToolsBlocker = ((): string | null => {
    // Opt-in Gene Prediction runs first: what blocks it is said first.
    if (genePredictionBlocker) return genePredictionBlocker;
    // BGC Annotate runs InterProScan and SMIPS on the BGC proteins in every job (decision 41): the job would stop at its pre-flight.
    if (interproscanAvailability && !interproscanAvailability.ready) {
      return `${stepTitle(BGC_ANNOTATE)}: InterProScan and SMIPS cannot run on this server: ${interproscanAvailability.errors[0] ?? 'their pre-flight failed.'} Every job runs them on the BGC proteins; run 'funsuite setup --tools interproscan,smips' on the server, or start its container engine.`;
    }
    // icsBGC: the mode asked for must pass the server's pre-flight (the job would fail there).
    if (isSelected('icsbgc') && availability) {
      if (!icsbgcAnchorScanOnly && !availability.icsbgc.delimit_ready) {
        return 'icsBGC: cassis.pl cannot delimit clusters on this server. Tick "Anchor scan only (no cassis.pl)" or deselect icsBGC.';
      }
      if (icsbgcAnchorScanOnly && !availability.icsbgc.anchor_scan_ready) {
        return "icsBGC: the PF05141 anchor scan is not ready on this server. Deselect icsBGC or run 'funsuite setup' on the server.";
      }
    }
    // Deep-PK: ticked, it must pass the server's offline pre-flight (the job would fail at Bioactivity & Properties).
    if (deeppk && availability && !availability.deeppk.ready) {
      return `Deep-PK: this server cannot run it: ${availability.deeppk.errors[0] ?? 'its pre-flight failed.'} Untick "Predict pharmacokinetics/toxicity with Deep-PK" or run 'funsuite setup' on the server.`;
    }
    // PARAS: ticked (the default), it must pass the server's local pre-flight (the job would fail before BGC Mining).
    if (paras && availability && !availability.paras.ready) {
      return `PARAS: this server cannot run it: ${availability.paras.errors[0] ?? 'its pre-flight failed.'} Untick "Ask PARAS for substrate calls on the A domains" or run 'funsuite setup --tools paras' on the server.`;
    }
    // HIT-EC: ticked (the default), it must pass the server's local pre-flight (the job would stop there, before BGC Mining).
    if (hitec && availability && !availability.hitec.ready) {
      return `HIT-EC: this server cannot run it: ${availability.hitec.errors[0] ?? 'its pre-flight failed.'} Untick "Predict EC numbers with HIT-EC" or run 'funsuite setup --tools hitec' on the server.`;
    }
    // ConTP: ticked (the default), it must pass the server's local pre-flight (the job would stop there, before BGC Mining).
    if (contp && availability && !availability.contp.ready) {
      return `ConTP: this server cannot run it: ${availability.contp.errors[0] ?? 'its pre-flight failed.'} Untick "Vote for transporters with ConTP" or run 'funsuite setup --tools contp' on the server.`;
    }
    // CUPP: ticked, it must pass the server's local pre-flight (the job would fail before BGC Mining).
    if (cupp && availability && !availability.cupp.ready) {
      return `CUPP: this server cannot run it: ${availability.cupp.errors[0] ?? 'its pre-flight failed.'} Untick "Add CUPP groups for the CAZymes" or run 'funsuite setup --tools cupp' on the server.`;
    }
    // CHAMOIS: ticked, it must pass the server's local pre-flight (the job would fail before BGC Mining).
    if (chamois && availability && !availability.chamois.ready) {
      return `CHAMOIS: this server cannot run it: ${availability.chamois.errors[0] ?? 'its pre-flight failed.'} Untick "Predict ChemOnt classes from the BGC sequence with CHAMOIS" or run 'funsuite setup --tools chamois' on the server.`;
    }
    if (isSelected('cassis') && cassisAnchorIds.length === 0) {
      return 'Give at least one CASSIS anchor gene ID (locus tag of the genome annotation).';
    }
    return null;
  })();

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
    if (!isAllowedBgcMining(file.name)) {
      setUploadError(bgcMiningRejectionMessage(file.name));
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

  const resetGenePrediction = () => {
    setGenePrediction(false);
    setGpStrategy(null);
    setGpHostMode(gpOptions?.hostDefault ?? 'ncbi');
    setGpHostUpload({ state: 'idle', filename: null, message: null });
  };

  // A host-model file is stored by the server for the staged genome as soon as it is chosen: a refusal (a name that is not a GFF3, a file over
  // the limit) is read here, not after the job started.
  const handleHostFile = async (file: File | undefined) => {
    if (!file || !stagedInfo) return;
    setGpHostUpload({ state: 'uploading', filename: file.name, message: null });
    try {
      const stored = await uploadHostModels(stagedInfo.sample_name, file);
      setGpHostUpload({ state: 'done', filename: stored.filename, message: null });
    } catch (err: unknown) {
      setGpHostUpload({ state: 'error', filename: null, message: err instanceof Error ? err.message : 'The host-model upload failed.' });
    }
  };

  const handleStartPipeline = async () => {
    if (!stagedInfo || anchorToolsBlocker) return;
    setIsLaunching(true);
    setUploadError(null);
    try {
      const finalSampleName = sampleName.trim() || stagedInfo.sample_name;
      const activeToolsList = Object.keys(selectedTools).filter((id) => isSelected(id));

      const options: PipelineStartOptions = {
        sample_name: finalSampleName,
        input_folder: stagedInfo.staging_dir,
        tools: activeToolsList.join(','),
      };
      // No thread count is named when the server reported none: it then uses every CPU it has.
      if (cpus !== null) options.cpus = cpus;
      if (isSelected('icsbgc')) options.icsbgc_skip_cassis = icsbgcAnchorScanOnly;
      // The opt-in tools are sent only when ticked: an unticked box leaves the server's default (nothing is sent). PARAS is the
      // other way round (T453): the server's default is ON, so an unticked box is sent as `paras: false`; HIT-EC is sent only as
      // `hitec: false` (T497).
      if (deeppk) options.deeppk = true;
      if (chamois) options.chamois = true;
      options.paras = paras;
      if (cupp) options.cupp = true;
      // eggNOG-mapper's sensitive search is opt-in too (T594): sent only when ticked.
      if (eggnogSensitive) options.eggnog_sensitive = true;
      // HIT-EC is on by default on the server too (T497): only an unticked box is sent.
      if (!hitec) options.hitec = false;
      // ConTP is on by default on the server too (T541): only an unticked box is sent.
      if (!contp) options.contp = false;
      // DeepTMHMM2 is on by default on the server too (T655): only an unticked box is sent.
      if (!deeptmhmm2) options.deeptmhmm2 = false;
      // The host context is sent only when one is declared (T677): the server's default is `unknown`.
      if (hostContext !== DEFAULT_HOST_CONTEXT) options.host_context = hostContext;
      // Opt-in Gene Prediction (T553): sent only when ticked, with the strategy the person chose (or the default the server said can run) and how the host
      // genome's models are had. The server refuses a strategy that cannot run, with the reason; the page names no path.
      if (genePrediction && gpEffectiveStrategy !== null) {
        options.gene_prediction = true;
        options.gene_prediction_strategy = gpEffectiveStrategy;
        options.gene_prediction_host_models = gpHostMode;
      }
      if (isSelected('cassis')) {
        options.cassis_anchor_source = 'ids';
        options.cassis_anchors = cassisAnchorIds;
      }
      const res = await startPipeline(options);
      sessionStorage.setItem('funsuite_active_job_id', res.job_id);
      sessionStorage.setItem('funsuite_active_sample_name', res.sample_name);
      sessionStorage.setItem('funsuite_active_sample', res.sample_name);
      sessionStorage.setItem('funsuite_active_job_status', 'running');
      sessionStorage.setItem('funsuite_active_job_progress', '0');
      navigate('#/progress');
    } catch (err: unknown) {
      setUploadError(err instanceof Error ? err.message : 'Failed to trigger pipeline execution on backend.');
      setIsLaunching(false);
    }
  };

  return (
    <div>
      {/* ── MAIN CANVAS ── */}
      <div className="relative overflow-hidden rounded-3xl bg-white dark:bg-gradient-to-br dark:from-dark-900 dark:via-dark-900 dark:to-dark-950 border border-slate-200 dark:border-slate-800 shadow-xl dark:shadow-2xl">
        {/* Ambient glows */}
        <div className="absolute top-0 right-0 w-[36rem] h-[36rem] bg-cyan-500/10 dark:bg-cyan-500/[0.08] rounded-full blur-3xl pointer-events-none -mr-32 -mt-32" />
        <div className="absolute bottom-0 left-0 w-[28rem] h-[28rem] bg-purple-500/10 dark:bg-purple-500/[0.08] rounded-full blur-3xl pointer-events-none -ml-24 -mb-24" />

        <div className="relative z-10 p-4 sm:p-5 lg:px-8 lg:py-5">
          {envWarning && (
            <div
              className="mb-4 p-4 bg-amber-50 border border-amber-400 text-amber-950 dark:bg-amber-950/40 dark:border-amber-700/80 dark:text-amber-200 rounded-xl flex items-start gap-3 text-xs"
              role="alert"
              data-testid="server-env-warning"
            >
              <AlertCircle className="w-4 h-4 shrink-0 text-amber-700 dark:text-amber-400 mt-0.5" aria-hidden="true" />
              <div className="min-w-0">
                <div className="font-bold text-amber-950 dark:text-amber-100 mb-1">
                  This server was started from a shell that does not have the variables funsuite setup stored
                </div>
                <p className="leading-relaxed break-words">{envWarning}</p>
              </div>
            </div>
          )}
          {!stagedInfo ? (
            /* 2-COLUMN VIEW: HERO / STEPS + UPLOAD DROPZONE / COMPLETED RUNS */
            <div className="grid grid-cols-1 lg:grid-cols-2 gap-5 lg:gap-8 items-stretch">
              {/* LEFT — Identity + Pipeline steps */}
              <div className="flex flex-col gap-3">
                {/* Identity: the name and one line of what it does (the navbar carries the tagline) */}
                <div className="space-y-1.5">
                  <h1 className="text-2xl sm:text-3xl font-extrabold tracking-tight text-slate-900 dark:text-white leading-tight">
                    FunSuite<span className="text-transparent bg-clip-text bg-gradient-to-r from-cyan-600 via-emerald-600 to-purple-600 dark:from-cyan-400 dark:via-emerald-400 dark:to-purple-400">-BGC-NP</span>
                  </h1>

                  <p className="text-xs text-slate-600 dark:text-slate-300 leading-relaxed max-w-xl">
                    Upload a fungal genome to run BGC mining, annotation, structure prediction, chemical classification and bioactivity scoring in one pipeline.
                  </p>
                </div>

                {/* The pipeline's steps, in the catalogue's order (utils/steps.ts) */}
                <div className="grid grid-cols-2 auto-rows-fr gap-2" data-testid="step-cards">
                  {STEPS.map((st) => {
                    const { icon: Icon, color, desc } = STEP_OVERVIEW[st.id];
                    return (
                      <div
                        key={st.id}
                        data-step-card={st.id}
                        className={`h-full rounded-xl border bg-slate-50 dark:bg-dark-950/60 p-2.5 space-y-1 ${color}`}
                      >
                        <div className="flex items-center justify-between">
                          <span className="text-caption font-mono font-bold uppercase px-1.5 py-0.5 rounded bg-slate-200 dark:bg-dark-900/80 border border-slate-300 dark:border-white/10 text-slate-700 dark:text-slate-300">
                            {stepBadge(st.id)}
                          </span>
                          <Icon className="w-3.5 h-3.5" aria-hidden="true" />
                        </div>
                        <div className="text-xs font-bold text-slate-900 dark:text-white leading-tight">{stepTitle(st.id)}</div>
                        <p className="text-caption text-slate-600 dark:text-slate-400 leading-snug">{desc}</p>
                      </div>
                    );
                  })}
                </div>
              </div>

              {/* RIGHT — Upload zone + completed runs */}
              <div className="flex flex-col gap-2.5">
                <div
                  onDragOver={handleDragOver}
                  onDragLeave={handleDragLeave}
                  onDrop={handleDrop}
                  onClick={() => fileInputRef.current?.click()}
                  className={`relative group cursor-pointer border-2 border-dashed rounded-2xl py-3 px-4 text-center transition-all duration-300 ${
                    isDragging
                      ? 'border-cyan-700 dark:border-cyan-500 bg-cyan-50/80 dark:bg-cyan-950/30 scale-[1.01] shadow-xl shadow-cyan-500/10'
                      : 'border-slate-300 dark:border-slate-700/80 bg-slate-50/80 dark:bg-dark-900/60 hover:border-cyan-500 dark:hover:border-cyan-500/80 hover:bg-slate-100/80 dark:hover:bg-dark-850/80 shadow-md'
                  }`}
                  role="button"
                  tabIndex={0}
                  aria-label="Upload genome sequence file via drag and drop or browsing"
                  onKeyDown={(e) => {
                    if (e.key === 'Enter' || e.key === ' ') {
                      e.preventDefault();
                      fileInputRef.current?.click();
                    }
                  }}
                >
                  <input
                    type="file"
                    ref={fileInputRef}
                    onChange={handleFileInputChange}
                    accept={ALLOWED_BGC_MINING_EXTENSIONS.join(',')}
                    className="hidden"
                    aria-label="Select genome sequence file"
                  />
                  <div className="flex flex-col items-center justify-center space-y-1.5 max-w-sm mx-auto">
                    <div className="w-10 h-10 rounded-xl bg-gradient-to-tr from-cyan-600/15 to-purple-600/15 border border-cyan-500/30 flex items-center justify-center text-cyan-800 dark:text-cyan-400 group-hover:scale-110 transition-all duration-300 shadow-sm">
                      <UploadCloud className="w-5 h-5 animate-pulse" aria-hidden="true" />
                    </div>
                    <div className="space-y-0.5">
                      <h3 className="text-sm font-bold text-slate-900 dark:text-slate-100">
                        Drag &amp; drop or browse
                      </h3>
                      <p className="text-xs text-slate-600 dark:text-slate-400">
                        GenBank (<span className="font-mono text-cyan-700 dark:text-cyan-400 font-semibold">.gbk / .gbff</span>), FASTA + GFF3 (<span className="font-mono text-cyan-700 dark:text-cyan-400 font-semibold">.fasta / .gff3</span>), or archive (<span className="font-mono text-cyan-700 dark:text-cyan-400 font-semibold">.zip</span>)
                      </p>
                    </div>
                  </div>

                  {isUploading && (
                    <div className="absolute inset-0 bg-white/90 dark:bg-dark-950/80 backdrop-blur-sm rounded-2xl flex items-center justify-center gap-3 text-cyan-700 dark:text-cyan-400 font-semibold text-sm">
                      <div className="w-5 h-5 border-2 border-cyan-500 border-t-transparent rounded-full animate-spin" />
                      <span>Uploading and staging genome…</span>
                    </div>
                  )}
                </div>

                {/* Completed runs, below the drop zone. From lg up the box takes the height the left column gives the row (basis 0, so its own rows
                    never stretch the page) and the list fills it with whole one-line rows, scrolling inside only when the runs do not fit (T630). */}
                <div
                  data-testid="completed-runs"
                  className="bg-slate-50 dark:bg-dark-950/60 border border-slate-200 dark:border-slate-800 rounded-2xl p-2.5 flex flex-col gap-1.5 lg:grow lg:basis-0 lg:min-h-0"
                >
                  <div className="flex items-center gap-2 pb-1.5 border-b border-slate-200 dark:border-slate-800 shrink-0">
                    <Database className="w-3.5 h-3.5 text-cyan-600 dark:text-cyan-400" aria-hidden="true" />
                    <span className="text-caption font-bold uppercase tracking-wider text-slate-700 dark:text-slate-300">
                      Completed Runs
                    </span>
                    <span className="ml-auto text-caption font-mono text-slate-600 dark:text-slate-400">{availableSamples.length} dataset{availableSamples.length !== 1 ? 's' : ''}</span>
                  </div>
                  {availableSamples.length === 0 ? (
                    <p className="text-caption text-slate-600 dark:text-slate-400 text-center py-2.5">No processed runs yet — upload a genome above.</p>
                  ) : (
                    <div
                      data-testid="completed-runs-list"
                      role="group"
                      aria-label="Completed runs"
                      className="space-y-1 max-h-72 lg:max-h-none lg:grow lg:basis-0 lg:min-h-0 overflow-y-auto pr-1"
                    >
                      {availableSamples.map((s) => (
                        <button
                          type="button"
                          key={s.id}
                          onClick={async () => {
                            await loadSampleById(s.id);
                            navigate('#/dashboard');
                          }}
                          className="w-full text-left flex items-center gap-2 min-h-8 px-2 py-1 rounded-xl bg-white dark:bg-dark-900 border border-slate-200 dark:border-slate-800 hover:border-cyan-500 hover:bg-cyan-50/50 dark:hover:bg-dark-850 cursor-pointer transition group focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:outline-none focus-visible:-outline-offset-2"
                          aria-label={
                            s.unreadable
                              ? `Sample ${s.id} cannot be read: ${s.error}. Open it to see the reason.`
                              : `Load completed run for sample ${s.id}`
                          }
                        >
                          <div className="min-w-0 flex-1">
                            <div className="flex items-baseline gap-x-2 min-w-0">
                              <span className="text-xs font-semibold text-slate-800 dark:text-slate-200 group-hover:text-cyan-700 dark:group-hover:text-cyan-300 transition shrink-0 font-mono">
                                {s.id}
                              </span>
                              {!s.unreadable && (s.organism || s.strain) && (
                                <span className="text-caption text-slate-600 dark:text-slate-400 truncate min-w-0">
                                  (<em className="text-slate-700 dark:text-slate-300">{s.organism}</em>
                                  {s.organism && s.strain && ' '}
                                  {s.strain && <span>{s.strain}</span>})
                                </span>
                              )}
                            </div>
                            {s.unreadable && (
                              <div className="text-caption text-rose-800 dark:text-rose-300 break-words [overflow-wrap:anywhere]">
                                <span className="font-bold">Unreadable dataset:</span> {s.error}
                              </div>
                            )}
                          </div>
                          <span
                            className={`text-caption font-mono shrink-0 font-bold ${
                              s.unreadable ? 'text-rose-800 dark:text-rose-300' : 'text-cyan-700 dark:text-cyan-400'
                            }`}
                          >
                            {s.unreadable ? 'Details →' : 'Load →'}
                          </span>
                        </button>
                      ))}
                    </div>
                  )}
                </div>
              </div>
            </div>
          ) : (
            /* WHOLE CANVAS VIEW: PIPELINE CONFIGURATION SCREEN */
            <div className="space-y-4">
              {/* Top Banner: Staged File Overview & Replace Action */}
              <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 pb-3 border-b border-slate-200 dark:border-slate-800">
                <div className="flex items-center gap-3">
                  <div className="w-10 h-10 rounded-2xl bg-gradient-to-tr from-cyan-600/15 to-purple-600/15 border border-cyan-500/30 flex items-center justify-center text-cyan-800 dark:text-cyan-400 shrink-0 shadow-sm">
                    {stagedInfo.filename.endsWith('.zip') || stagedInfo.filename.endsWith('.tar.gz') ? (
                      <Archive className="w-5 h-5" aria-hidden="true" />
                    ) : (
                      <Dna className="w-5 h-5" aria-hidden="true" />
                    )}
                  </div>
                  <div>
                    <div className="flex items-center gap-2 flex-wrap">
                      <span className="text-sm font-bold text-slate-900 dark:text-white font-mono">{stagedInfo.filename}</span>
                      <span className="px-2 py-0.5 rounded-md text-caption font-mono font-bold bg-cyan-100 border border-cyan-300 text-cyan-800 dark:bg-cyan-950 dark:border-cyan-800 dark:text-cyan-300">
                        {stagedInfo.detected_format}
                      </span>
                    </div>
                    <p className="text-xs text-slate-600 dark:text-slate-400 font-mono mt-0.5">
                      {(stagedInfo.size_bytes / (1024 * 1024)).toFixed(2)} MB &bull; {stagedInfo.files.length} sequence file(s) staged
                    </p>
                  </div>
                </div>

                <button
                  type="button"
                  onClick={() => {
                    setStagedInfo(null);
                    setDeeppk(false);
                    setChamois(false);
                    setParas(true);
                    setCupp(false);
                    setHitec(true);
                    setContp(true);
                    setEggnogSensitive(false);
                    setDeeptmhmm2(true);
                    setHostContext(DEFAULT_HOST_CONTEXT);
                    resetGenePrediction();
                  }}
                  className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-slate-100 hover:bg-rose-100 text-slate-700 hover:text-rose-700 border border-slate-300 hover:border-rose-400 dark:bg-dark-800 dark:hover:bg-rose-950/40 dark:text-slate-300 dark:hover:text-rose-300 dark:border-slate-700 dark:hover:border-rose-800 text-xs font-semibold transition cursor-pointer self-start sm:self-center focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:outline-none"
                >
                  <RotateCcw className="w-3.5 h-3.5" aria-hidden="true" />
                  <span>Replace Input Genome</span>
                </button>
              </div>

              {/* Parameters Row */}
              <div className="grid grid-cols-1 md:grid-cols-2 gap-4 bg-slate-50 dark:bg-dark-950/50 p-3.5 rounded-xl border border-slate-200 dark:border-slate-800">
                <div className="space-y-1.5">
                  <label htmlFor="sample-id-input" className="text-xs font-bold text-slate-800 dark:text-slate-200">
                    Sample Identifier
                  </label>
                  <input
                    id="sample-id-input"
                    type="text"
                    value={sampleName}
                    onChange={(e) => setSampleName(e.target.value)}
                    className="w-full bg-white dark:bg-dark-900 border border-slate-300 dark:border-slate-700 rounded-xl px-3.5 py-2 text-xs font-mono text-cyan-800 dark:text-cyan-300 focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:outline-none transition"
                    placeholder="e.g. Penicillium_ucsense_S1"
                  />
                  <p className="text-caption text-slate-600 dark:text-slate-400">
                    Sample name for results hierarchy, consolidated reports, and output directory structure.
                  </p>
                </div>

                <div className="space-y-1.5">
                  <div className="flex items-center justify-between">
                    <label htmlFor="cpu-threads-slider" className="text-xs font-bold text-slate-800 dark:text-slate-200 flex items-center gap-1.5">
                      <Cpu className="w-3.5 h-3.5 text-purple-600 dark:text-purple-400" aria-hidden="true" /> Parallel CPU Threads
                    </label>
                    <span className="text-xs font-mono font-bold px-2 py-0.5 rounded bg-purple-100 border border-purple-300 text-purple-800 dark:bg-purple-950/70 dark:border-purple-800 dark:text-purple-300">
                      {cpus !== null ? `${cpus} of ${serverCpus} Threads` : 'All available'}
                    </span>
                  </div>
                  <input
                    id="cpu-threads-slider"
                    type="range"
                    min={1}
                    max={serverCpus ?? 1}
                    step={1}
                    value={cpus ?? 1}
                    disabled={serverCpus === null}
                    onChange={(e) => setCpus(Number(e.target.value))}
                    aria-label="Parallel CPU Threads"
                    className="w-full accent-cyan-700 dark:accent-cyan-500 cursor-pointer mt-2 disabled:cursor-not-allowed disabled:opacity-60 focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:outline-none"
                  />
                  <p className="text-caption text-slate-600 dark:text-slate-400" role="status">
                    {serverCpus !== null
                      ? `Every CPU this server may use is allocated by default (${serverCpus}); lower the slider to leave cores free. Threads reach each tool's own parallelism option (HMMER, DIAMOND, BiG-SCAPE, torch); memory does not grow with the thread count.`
                      : cpusChecked
                        ? 'The server did not report its CPU count, so no thread count is sent: the job uses every CPU the server has.'
                        : "Reading the server's CPU count…"}
                  </p>
                </div>
              </div>

              {/* Opt-in Gene Prediction (T553, board decision 65): Gene Prediction runs first, on one small sequence, only when this box is ticked (the CHAMOIS
                  pattern, decision 15). The limit, the strategies and the note on NCBI are the server's own words (GET /api/pipeline/gene-prediction). */}
              <section
                aria-labelledby="gene-prediction-option-heading"
                className="space-y-2 p-3.5 rounded-2xl bg-slate-50 dark:bg-dark-950/60 border border-slate-200 dark:border-slate-800"
              >
                <h4 id="gene-prediction-option-heading" className="text-xs font-bold text-slate-900 dark:text-white">
                  {stepLabel(GENE_PREDICTION)} &mdash; opt-in, before {stepTitle(BGC_MINING)}
                </h4>
                <label htmlFor="gene-prediction-opt-in" className="flex items-start gap-2 min-h-6 py-0.5 text-xs text-slate-800 dark:text-slate-200 cursor-pointer">
                  <input
                    id="gene-prediction-opt-in"
                    type="checkbox"
                    checked={genePrediction}
                    onChange={(e) => setGenePrediction(e.target.checked)}
                    aria-describedby="gene-prediction-status"
                    className="mt-0.5 w-4 h-4 shrink-0 rounded border-slate-400 dark:border-slate-600 accent-cyan-700 dark:accent-cyan-500 focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:outline-none"
                  />
                  <span>Predict the genes of the sequence first with {stepTitle(GENE_PREDICTION)} (opt-in)</span>
                </label>
                <div id="gene-prediction-status" role="status" className="pl-6 space-y-1 text-caption leading-snug break-words">
                  <p className="text-slate-700 dark:text-slate-300">
                    {ONE_SEQUENCE_SENTENCE}
                    {gpOptions ? ` The size limit is ${limitWords(gpOptions)} (set by this server).` : ''} Only intact protein-coding genes are kept.{' '}
                    {genePrediction
                      ? `${stepTitle(BGC_MINING)} then reads the predicted genes, not the genes your file may have.`
                      : `${OPT_IN_SENTENCE} Unticked, ${stepTitle(BGC_MINING)} reads the genes your genome file already has.`}
                  </p>
                  {stagedInfo && fastaWithoutGff(stagedInfo.files) && !genePrediction && <p className="text-amber-900 dark:text-amber-200">{FASTA_ALONE_NOTE}</p>}
                  {genePrediction && (
                    <p className="text-slate-700 dark:text-slate-300" data-testid="starfish-always-with-step-0">
                      {STARFISH_WITH_STEP_0_NOTE}
                    </p>
                  )}
                  <p className="text-slate-700 dark:text-slate-300">{gpOptions ? gpOptions.networkNote : NETWORK_NOTE}</p>
                  {gpOptionsError && !gpOptions && (
                    <p className="text-rose-700 dark:text-rose-300">
                      This server did not give its {stepTitle(GENE_PREDICTION)} options: {gpOptionsError} Without them the box cannot start a job.
                    </p>
                  )}
                  {!gpOptions && !gpOptionsError && <p className="text-slate-600 dark:text-slate-400">Reading this server&apos;s {stepTitle(GENE_PREDICTION)} options…</p>}
                </div>

                {genePrediction && gpOptions && (
                  <div className="pl-6 space-y-3" data-testid="gene-prediction-choices">
                    <div className="space-y-1">
                      <label htmlFor="gene-prediction-strategy" className="block text-xs font-semibold text-slate-900 dark:text-white">
                        Strategy
                      </label>
                      <select
                        id="gene-prediction-strategy"
                        value={gpEffectiveStrategy ?? ''}
                        onChange={(e) => setGpStrategy(e.target.value === '' ? null : e.target.value)}
                        aria-describedby="gene-prediction-strategy-help"
                        className="max-w-full bg-white dark:bg-dark-900 border border-slate-400 dark:border-slate-600 rounded-xl px-3 py-1.5 text-xs text-slate-900 dark:text-slate-100 focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:outline-none"
                      >
                        {gpEffectiveStrategy === null && <option value="">Choose a strategy…</option>}
                        {runnableStrategies(gpOptions).map((strategy) => (
                          <option key={strategy.id} value={strategy.id}>
                            {strategy.label}
                            {strategy.kind === 'default' ? ' (the decided default)' : strategy.kind === 'variant' ? ' (EVidenceModeler as the consensus)' : ' (single predictor, for tests and comparison)'}
                          </option>
                        ))}
                      </select>
                      <div id="gene-prediction-strategy-help" className="space-y-1 text-caption leading-snug break-words">
                        {(() => {
                          const chosen = gpOptions.strategies.find((strategy) => strategy.id === gpEffectiveStrategy);
                          const preferred = defaultStrategyOption(gpOptions);
                          return (
                            <>
                              {chosen && chosen.help && <p className="text-slate-700 dark:text-slate-300">{chosen.help}</p>}
                              {preferred && !preferred.runnable && (
                                <p className="text-amber-900 dark:text-amber-200" data-testid="gene-prediction-default-unavailable">
                                  The decided default, {preferred.label}, cannot run on this server yet: {preferred.reason ?? 'the server gives no reason.'}
                                </p>
                              )}
                            </>
                          );
                        })()}
                      </div>
                    </div>

                    <fieldset className="space-y-1">
                      <legend className="text-xs font-semibold text-slate-900 dark:text-white">Host-genome gene models</legend>
                      {gpOptions.hostModes.map((mode) => (
                        <div key={mode.id}>
                          <label htmlFor={`gene-prediction-host-${mode.id}`} className="flex items-start gap-2 min-h-6 py-0.5 text-xs text-slate-800 dark:text-slate-200 cursor-pointer">
                            <input
                              id={`gene-prediction-host-${mode.id}`}
                              type="radio"
                              name="gene-prediction-host-models"
                              value={mode.id}
                              checked={gpHostMode === mode.id}
                              onChange={() => setGpHostMode(mode.id)}
                              aria-describedby={`gene-prediction-host-${mode.id}-help`}
                              className="mt-0.5 w-4 h-4 shrink-0 border-slate-400 dark:border-slate-600 accent-cyan-700 dark:accent-cyan-500 focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:outline-none"
                            />
                            <span>{mode.label}</span>
                          </label>
                          <p id={`gene-prediction-host-${mode.id}-help`} className="pl-6 text-caption leading-snug text-slate-600 dark:text-slate-400 break-words">
                            {mode.help}
                          </p>
                        </div>
                      ))}
                    </fieldset>

                    {gpHostMode === 'file' && (
                      <div className="space-y-1">
                        <label htmlFor="gene-prediction-host-file" className="block text-xs font-semibold text-slate-900 dark:text-white">
                          Host-model file ({gpOptions.uploadExtensions.join(', ')}, up to {(gpOptions.maxUploadBytes / 1024 ** 2).toFixed(0)} MiB)
                        </label>
                        <input
                          id="gene-prediction-host-file"
                          type="file"
                          accept={gpOptions.uploadExtensions.join(',')}
                          onChange={(e) => handleHostFile(e.target.files?.[0])}
                          aria-describedby="gene-prediction-host-file-status"
                          className="block max-w-full text-xs text-slate-800 dark:text-slate-200 file:mr-3 file:rounded-lg file:border file:border-slate-400 dark:file:border-slate-500 file:bg-white dark:file:bg-dark-800 file:px-3 file:py-1 file:text-xs file:font-semibold file:text-slate-900 dark:file:text-slate-100 focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:outline-none"
                        />
                        <p id="gene-prediction-host-file-status" role="status" className="text-caption leading-snug break-words">
                          {gpHostUpload.state === 'uploading' ? (
                            <span className="text-slate-700 dark:text-slate-300">Uploading {gpHostUpload.filename}…</span>
                          ) : gpHostUpload.state === 'done' ? (
                            <span className="text-emerald-800 dark:text-emerald-300">The server holds {gpHostUpload.filename} for this genome.</span>
                          ) : gpHostUpload.state === 'error' ? (
                            <span className="text-rose-700 dark:text-rose-300">{gpHostUpload.message}</span>
                          ) : (
                            <span className="text-slate-600 dark:text-slate-400">
                              The GFF3 must be in the coordinates of the sequence (its seqid is the record id). It is stored by the server, outside the genome&apos;s
                              folder.
                            </span>
                          )}
                        </p>
                      </div>
                    )}
                  </div>
                )}
              </section>

              {/* BGC Mining Tool Selection (Checkboxes) */}
              <div className="space-y-3">
                <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2">
                  <div>
                    <h3 className="text-sm font-bold text-slate-900 dark:text-white flex items-center gap-2">
                      <Sliders className="w-4 h-4 text-emerald-600 dark:text-emerald-400" aria-hidden="true" />
                      {stepLabel(BGC_MINING)} Engines
                    </h3>
                    <p className="text-xs text-slate-600 dark:text-slate-400 mt-0.5">
                      Select mining engines to execute. The FunSuite Consensus Merger merges consensus coordinates across all active tools.
                    </p>
                  </div>
                  <div className="flex items-center gap-2">
                    <button
                      type="button"
                      onClick={() => {
                        setSelectedTools(DEFAULT_SELECTED_TOOLS);
                        setIcsbgcAnchorScanOnly(false);
                        setDeeppk(false);
                        setChamois(false);
                        setParas(true);
                        setCupp(false);
                        setHitec(true);
                        setContp(true);
                        setEggnogSensitive(false);
                        setDeeptmhmm2(true);
                        setHostContext(DEFAULT_HOST_CONTEXT);
                        resetGenePrediction();
                      }}
                      className="text-caption font-mono font-semibold text-cyan-700 dark:text-cyan-400 hover:underline cursor-pointer focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:outline-none rounded px-1"
                    >
                      Defaults
                    </button>
                    <span className="text-slate-400 dark:text-slate-500" aria-hidden="true">&bull;</span>
                    <button
                      type="button"
                      onClick={() =>
                        setSelectedTools({
                          antismash: true,
                          starfish: true,
                          funbgcex: true,
                          icsbgc: true,
                          fbgm: true,
                          cassis: false,
                          corefinder: true,
                        })
                      }
                      className="text-caption font-mono font-semibold text-slate-600 dark:text-slate-400 hover:text-slate-900 dark:hover:text-slate-200 hover:underline cursor-pointer focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:outline-none rounded px-1"
                    >
                      Select All
                    </button>
                  </div>
                </div>

                <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
                  {BGC_MINING_TOOL_DEFINITIONS.map((tool) => {
                    const lockReason = tool.gated ? gatedToolLock(tool.id) : null;
                    // CoreFinder is ticked and fixed while Gene Prediction is (T614): it always runs with Gene Prediction
                    const alwaysWithGenePrediction = tool.id === 'corefinder' && genePrediction;
                    const isLocked = !!tool.disabled || lockReason !== null || alwaysWithGenePrediction;
                    // T162: the native checkbox below (accent-cyan-700 / dark cyan-500, with its check mark) is what tells a checked
                    // option from an unchecked one; the tinted card and its cyan-400 edge repeat it and stay under 3:1 on purpose.
                    const isChecked = isSelected(tool.id);
                    return (
                      <label
                        key={tool.id}
                        className={`relative flex items-start gap-3 p-3.5 rounded-2xl border transition-all select-none ${
                          isChecked
                            ? 'bg-cyan-50/70 border-cyan-400 dark:bg-cyan-950/25 dark:border-cyan-500/50 shadow-sm'
                            : 'bg-white dark:bg-dark-950/40 border-slate-200 dark:border-slate-800 hover:border-slate-300 dark:hover:border-slate-700 hover:bg-slate-50 dark:hover:bg-dark-900/50'
                        } ${isLocked ? 'cursor-default' : 'cursor-pointer'}`}
                      >
                        <input
                          type="checkbox"
                          checked={isChecked}
                          disabled={isLocked}
                          onChange={(e) => {
                            if (!isLocked) {
                              setSelectedTools((prev) => ({
                                ...prev,
                                [tool.id]: e.target.checked,
                              }));
                            }
                          }}
                          className="mt-0.5 w-4 h-4 shrink-0 rounded border-slate-300 dark:border-slate-700 focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:outline-none accent-cyan-700 dark:accent-cyan-500 disabled:cursor-not-allowed"
                        />
                        <div className="flex-1 min-w-0">
                          <div className="flex items-center gap-1.5 flex-wrap mb-1">
                            <span className="text-xs font-bold text-slate-900 dark:text-white leading-none">{tool.name}</span>
                            <span
                              className={`text-caption font-mono font-bold px-1.5 py-0.5 rounded border ${
                                tool.disabled
                                   ? 'bg-cyan-100 text-cyan-800 border-cyan-300 dark:bg-cyan-950 dark:text-cyan-300 dark:border-cyan-800'
                                  : isChecked
                                  ? 'bg-emerald-100 text-emerald-800 border-emerald-300 dark:bg-emerald-950 dark:text-emerald-300 dark:border-emerald-800'
                                  : 'bg-slate-100 text-slate-700 border-slate-200 dark:bg-dark-900 dark:text-slate-400 dark:border-slate-800'
                              }`}
                            >
                              {tool.id === 'starfish' ? `${starfishWords.Plural} (Optional)` : tool.badge}
                            </span>
                          </div>
                          <p className="text-caption text-slate-600 dark:text-slate-400 leading-snug">
                            {tool.id === 'starfish'
                              ? `Finds and classifies ${starfishWords.plural} of Starships in ${starfishWords.starship ? 'the sequence' : 'one genome'} (starfish Gene Finder). Element boundaries need other genomes and are not computed.`
                              : tool.desc}
                          </p>
                          {alwaysWithGenePrediction && (
                            <p className="mt-1.5 text-caption text-slate-700 dark:text-slate-300 leading-snug break-words" data-testid="corefinder-always-with-step-0">
                              {COREFINDER_WITH_STEP_0_NOTE}
                            </p>
                          )}
                          {tool.gated && lockReason !== null && (
                            <p className="mt-1.5 text-caption text-rose-700 dark:text-rose-300 leading-snug break-words">
                              Not available on this server: {lockReason}
                            </p>
                          )}
                        </div>
                      </label>
                    );
                  })}
                </div>

                {/* icsBGC mode (T71): cassis.pl boundaries by default, the anchor scan alone only on request */}
                {isSelected('icsbgc') && (
                  <section
                    aria-labelledby="icsbgc-mode-heading"
                    className="space-y-2 p-3.5 rounded-2xl bg-slate-50 dark:bg-dark-950/60 border border-slate-200 dark:border-slate-800"
                  >
                    <h4 id="icsbgc-mode-heading" className="text-xs font-bold text-slate-900 dark:text-white">
                      icsBGC cluster boundaries
                    </h4>
                    <label htmlFor="icsbgc-anchor-scan-only" className="flex items-start gap-2 min-h-6 py-0.5 text-xs text-slate-800 dark:text-slate-200 cursor-pointer">
                      <input
                        id="icsbgc-anchor-scan-only"
                        type="checkbox"
                        checked={icsbgcAnchorScanOnly}
                        onChange={(e) => setIcsbgcAnchorScanOnly(e.target.checked)}
                        aria-describedby="icsbgc-mode-status"
                        className="mt-0.5 w-4 h-4 shrink-0 rounded border-slate-400 dark:border-slate-600 accent-cyan-700 dark:accent-cyan-500 focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:outline-none"
                      />
                      <span>
                        Anchor scan only (no cassis.pl): each locus is the PF05141 anchor gene alone and its cluster boundaries are not computed (<span className="font-mono">boundary_method = not_computed</span>).
                      </span>
                    </label>
                    <p id="icsbgc-mode-status" className="pl-6 text-caption leading-snug break-words" role="status">
                      {icsbgcAnchorScanOnly ? (
                        availability && !availability.icsbgc.anchor_scan_ready ? (
                          <span className="text-rose-700 dark:text-rose-300">
                            The anchor scan is not ready on this server: {availability.icsbgc.anchor_scan_errors[0] ?? 'icsBGC pre-flight failed.'}
                          </span>
                        ) : (
                          <span className="text-amber-800 dark:text-amber-300">
                            cassis.pl will not run: the icsBGC loci will be single anchor genes, never delimited clusters.
                          </span>
                        )
                      ) : availabilityError ? (
                        <span className="text-slate-600 dark:text-slate-400">
                          Could not check this server&apos;s cassis.pl installation; the job&apos;s pre-flight still verifies it.
                        </span>
                      ) : !availability ? (
                        <span className="text-slate-600 dark:text-slate-400">Checking whether cassis.pl can run on this server…</span>
                      ) : availability.icsbgc.delimit_ready ? (
                        <span className="text-emerald-800 dark:text-emerald-300">
                          cassis.pl is ready on this server and delimits every anchor (MEME/FIMO; minutes per anchor gene).
                        </span>
                      ) : (
                        <span className="text-rose-700 dark:text-rose-300">
                          cassis.pl cannot run on this server: {availability.icsbgc.delimit_errors[0] ?? 'icsBGC pre-flight failed.'}
                        </span>
                      )}
                    </p>
                  </section>
                )}

                {/* CASSIS inputs (T70): nothing starts without its anchor gene IDs */}
                {isSelected('cassis') && (
                  <section
                    aria-labelledby="anchor-tools-heading"
                    className="space-y-3 p-3.5 rounded-2xl bg-slate-50 dark:bg-dark-950/60 border border-slate-200 dark:border-slate-800"
                  >
                    <h4 id="anchor-tools-heading" className="text-xs font-bold text-slate-900 dark:text-white">
                      CASSIS inputs
                    </h4>
                    <div className="space-y-1">
                      <label htmlFor="cassis-anchor-ids" className="block text-caption font-semibold text-slate-700 dark:text-slate-300">
                        CASSIS anchor gene IDs, one cassis.pl run each (locus tags; separated by commas, spaces or new lines)
                      </label>
                      <textarea
                        id="cassis-anchor-ids"
                        rows={3}
                        value={cassisAnchorText}
                        onChange={(e) => setCassisAnchorText(e.target.value)}
                        className="w-full bg-white dark:bg-dark-900 border border-slate-400 dark:border-slate-600 rounded-xl px-3 py-2 text-xs font-mono text-slate-900 dark:text-slate-100 focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:outline-none"
                        placeholder="e.g. AFUA_5G02660, AFUA_6G09660"
                      />
                      <p className="text-caption text-slate-600 dark:text-slate-400">{cassisAnchorIds.length} anchor gene(s)</p>
                    </div>
                    <p className="text-caption text-amber-800 dark:text-amber-300 leading-snug">
                      cassis.pl runs MEME and FIMO once per anchor gene (about 40 minutes per anchor upstream).
                    </p>
                  </section>
                )}

                {/* BGC Annotate (decision 41, T316): every job runs InterProScan and SMIPS on the BGC proteins; no box, a status */}
                <section
                  aria-labelledby="bgc-annotate-interproscan-heading"
                  className="space-y-2 p-3.5 rounded-2xl bg-slate-50 dark:bg-dark-950/60 border border-slate-200 dark:border-slate-800"
                >
                  <h4 id="bgc-annotate-interproscan-heading" className="text-xs font-bold text-slate-900 dark:text-white">
                    {stepLabel(BGC_ANNOTATE)} &mdash; InterProScan and SMIPS on the BGC proteins
                  </h4>
                  <p className="text-caption text-slate-700 dark:text-slate-300 leading-snug">
                    Every job runs InterProScan 6 with every member installed on this server (the deep-learning ones included; DeepTMHMM2 only while its box below is ticked), GO terms and
                    pathways, and then SMIPS, on the proteins of the consolidated BGCs only, inside {stepTitle(BGC_ANNOTATE)}: measured at
                    about 80 minutes for 177 proteins on a laptop, half of it in the deep-learning members, and more for more proteins. A re-run
                    searches only proteins it has not seen. Their calls are evidence of the BGC genes; SMIPS adds no BGC.
                  </p>
                  <p id="bgc-annotate-interproscan-status" role="status" className="text-caption leading-snug break-words">
                    {availabilityError ? (
                      <span className="text-slate-600 dark:text-slate-400">
                        Could not check this server&apos;s InterProScan installation; the job&apos;s pre-flight still verifies it.
                      </span>
                    ) : !availability ? (
                      <span className="text-slate-600 dark:text-slate-400">Checking whether InterProScan can run on this server…</span>
                    ) : interproscanAvailability?.ready ? (
                      <span className="text-emerald-800 dark:text-emerald-300">InterProScan and SMIPS are ready on this server.</span>
                    ) : (
                      <span className="text-rose-700 dark:text-rose-300">
                        Not ready on this server: {interproscanAvailability?.errors[0] ?? 'their pre-flight failed.'}
                      </span>
                    )}
                  </p>
                  {licensedInUse && (
                    <p id="licensed-tools-status" className="text-caption leading-snug break-words text-slate-700 dark:text-slate-300">
                      {licensedInUse.sentence}
                    </p>
                  )}
                </section>

                {/* BGC Annotate option (T655): DeepTMHMM2 is the InterProScan member that sets the run's time; on by default, so the box is ticked */}
                <section
                  aria-labelledby="deeptmhmm2-option-heading"
                  className="space-y-2 p-3.5 rounded-2xl bg-slate-50 dark:bg-dark-950/60 border border-slate-200 dark:border-slate-800"
                >
                  <h4 id="deeptmhmm2-option-heading" className="text-xs font-bold text-slate-900 dark:text-white">
                    {stepLabel(BGC_ANNOTATE)} &mdash; DeepTMHMM2 in the InterProScan run
                  </h4>
                  <label htmlFor="deeptmhmm2-opt-in" className="flex items-start gap-2 min-h-6 py-0.5 text-xs text-slate-800 dark:text-slate-200 cursor-pointer">
                    <input
                      id="deeptmhmm2-opt-in"
                      type="checkbox"
                      checked={deeptmhmm2}
                      onChange={(e) => setDeeptmhmm2(e.target.checked)}
                      aria-describedby="deeptmhmm2-status"
                      className="mt-0.5 w-4 h-4 shrink-0 rounded border-slate-400 dark:border-slate-600 accent-cyan-700 dark:accent-cyan-500 focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:outline-none"
                    />
                    <span>Run DeepTMHMM2 (on by default; transmembrane topology; runs locally, sends nothing anywhere; the slowest InterProScan member by far)</span>
                  </label>
                  <div id="deeptmhmm2-status" role="status" className="pl-6 space-y-1 text-caption leading-snug break-words">
                    {deeptmhmm2 ? (
                      <p className="text-slate-700 dark:text-slate-300">
                        InterProScan runs DeepTMHMM2 with its other members. Measured on an Apple-silicon laptop, where its amd64 image runs under
                        emulation, one CPU a protein: about 20 s a protein, while every other member finished within about 9 minutes. It needs a
                        container engine with 8 GB of memory.
                      </p>
                    ) : (
                      <p className="text-slate-700 dark:text-slate-300">
                        Unticked: the job runs every other InterProScan member installed on this server and leaves DeepTMHMM2 out (the job is sent with
                        DeepTMHMM2 turned off, and its 8 GB engine memory is not required). No DeepTMHMM2 topology is made: a gene&apos;s transmembrane
                        count is not assessed unless Phobius ran, a transporter family of a membrane class stays capped and flagged, and the job&apos;s
                        parameters record it.
                      </p>
                    )}
                  </div>
                </section>

                {/* BGC Annotate option (T497, decision 58): HIT-EC predicts EC numbers from the sequence, locally; on by default, so the box is ticked */}
                <section
                  aria-labelledby="hitec-option-heading"
                  className="space-y-2 p-3.5 rounded-2xl bg-slate-50 dark:bg-dark-950/60 border border-slate-200 dark:border-slate-800"
                >
                  <h4 id="hitec-option-heading" className="text-xs font-bold text-slate-900 dark:text-white">
                    {stepLabel(BGC_ANNOTATE)} &mdash; EC-number predictor
                  </h4>
                  <label htmlFor="hitec-opt-in" className="flex items-start gap-2 min-h-6 py-0.5 text-xs text-slate-800 dark:text-slate-200 cursor-pointer">
                    <input
                      id="hitec-opt-in"
                      type="checkbox"
                      checked={hitec}
                      onChange={(e) => setHitec(e.target.checked)}
                      aria-describedby="hitec-status"
                      className="mt-0.5 w-4 h-4 shrink-0 rounded border-slate-400 dark:border-slate-600 accent-cyan-700 dark:accent-cyan-500 focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:outline-none"
                    />
                    <span>Predict EC numbers with HIT-EC (on by default; runs locally on the CPU, sends nothing anywhere; a 445 MB model, minutes)</span>
                  </label>
                  <div id="hitec-status" role="status" className="pl-6 space-y-1 text-caption leading-snug break-words">
                    {hitec ? (
                      <p className="text-slate-700 dark:text-slate-300">
                        {stepTitle(BGC_ANNOTATE)} will run HIT-EC 2.0.0 once on every protein of the consolidated BGCs, on this server: nothing is
                        uploaded. It predicts each protein&apos;s EC numbers from the sequence alone (a complete number where the model is sure, a
                        partial one such as 3.2.-.- where it is sure of the first fields only). It is machine-learning evidence (level E4) that
                        only votes: a gene keeps an EC number only where at least two independent methods agree, and these rows never set a
                        gene&apos;s role or level. Measured on a laptop with 4 CPUs: about 15 minutes for 1,000 proteins and about 2 GB of memory
                        at most; more proteins take longer.
                      </p>
                    ) : (
                      <p className="text-slate-700 dark:text-slate-300">
                        Unticked: HIT-EC does not run for this job (the job is sent with HIT-EC turned off). {stepTitle(BGC_ANNOTATE)} then runs
                        its other annotators, the EC-number consensus has one method family fewer, and its tab lists{' '}
                        <span className="font-mono">ec_predictor_hitec</span> among the annotators not requested.
                      </p>
                    )}
                    {availabilityError ? (
                      <p className="text-slate-600 dark:text-slate-400">
                        Could not check this server&apos;s HIT-EC installation; the job&apos;s pre-flight still verifies it.
                      </p>
                    ) : !availability ? (
                      <p className="text-slate-600 dark:text-slate-400">Checking whether HIT-EC can run on this server…</p>
                    ) : availability.hitec.ready ? (
                      <p className="text-emerald-800 dark:text-emerald-300">
                        Ready on this server (its environment, packages and the checksummed model files were checked locally).
                      </p>
                    ) : (
                      <p className="text-rose-700 dark:text-rose-300">
                        Not ready on this server: {availability.hitec.errors[0] ?? 'HIT-EC pre-flight failed.'}
                        {hitec ? " Ticked, the job would stop at its pre-flight: untick the box or run 'funsuite setup --tools hitec' on the server." : ''}
                      </p>
                    )}
                  </div>
                </section>

                {/* BGC Annotate option (T541, T540): ConTP is a second vote that a protein is a transporter, locally, under a non-commercial licence; on by default, so the box is ticked */}
                <section
                  aria-labelledby="contp-option-heading"
                  className="space-y-2 p-3.5 rounded-2xl bg-slate-50 dark:bg-dark-950/60 border border-slate-200 dark:border-slate-800"
                >
                  <h4 id="contp-option-heading" className="text-xs font-bold text-slate-900 dark:text-white">
                    {stepLabel(BGC_ANNOTATE)} &mdash; transporter vote
                  </h4>
                  <label htmlFor="contp-opt-in" className="flex items-start gap-2 min-h-6 py-0.5 text-xs text-slate-800 dark:text-slate-200 cursor-pointer">
                    <input
                      id="contp-opt-in"
                      type="checkbox"
                      checked={contp}
                      onChange={(e) => setContp(e.target.checked)}
                      aria-describedby="contp-status"
                      className="mt-0.5 w-4 h-4 shrink-0 rounded border-slate-400 dark:border-slate-600 accent-cyan-700 dark:accent-cyan-500 focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:outline-none"
                    />
                    <span>Vote for transporters with ConTP (on by default; runs locally, sends nothing anywhere; non-commercial licence)</span>
                  </label>
                  <div id="contp-status" role="status" className="pl-6 space-y-1 text-caption leading-snug break-words">
                    <p className="text-slate-700 dark:text-slate-300">
                      ConTP is under the &quot;ConTP Research and Non-Commercial License&quot;: it permits research, teaching and internal evaluation and does
                      not permit commercial use without the written authorisation of the copyright holder (the notice is in NOTICE and is printed by{' '}
                      <span className="font-mono">funsuite setup</span>).
                    </p>
                    {contp ? (
                      <p className="text-slate-700 dark:text-slate-300">
                        {stepTitle(BGC_ANNOTATE)} will run ConTP 1.0.0 once on every protein of the consolidated BGCs, on this server: nothing is
                        uploaded. It names the nearest of 1,064 TC prototypes and the substrates of each protein within a distance of 0.55 of its
                        prototype (a FunSuite rule, provisional; ConTP has no &quot;not a transporter&quot; answer). A call is a vote for the role
                        transport beside a TCDB call and a Pfam transporter family: it never sets a level, never creates a role, and a protein still
                        needs a transmembrane segment that a topology source assessed.
                      </p>
                    ) : (
                      <p className="text-slate-700 dark:text-slate-300">
                        Unticked: ConTP does not run for this job (the job is sent with ConTP turned off). {stepTitle(BGC_ANNOTATE)} then runs its
                        other annotators, a transporter needs a TCDB call or a Pfam transporter family for its role, and its tab lists{' '}
                        <span className="font-mono">contp</span> among the annotators not requested.
                      </p>
                    )}
                    {availabilityError ? (
                      <p className="text-slate-600 dark:text-slate-400">
                        Could not check this server&apos;s ConTP installation; the job&apos;s pre-flight still verifies it.
                      </p>
                    ) : !availability ? (
                      <p className="text-slate-600 dark:text-slate-400">Checking whether ConTP can run on this server…</p>
                    ) : availability.contp.ready ? (
                      <p className="text-emerald-800 dark:text-emerald-300">
                        Ready on this server (its environment, packages and the checksummed model files were checked locally).
                      </p>
                    ) : (
                      <p className="text-rose-700 dark:text-rose-300">
                        Not ready on this server: {availability.contp.errors[0] ?? 'ConTP pre-flight failed.'}
                        {contp ? " Ticked, the job would stop at its pre-flight: untick the box or run 'funsuite setup --tools contp' on the server." : ''}
                      </p>
                    )}
                  </div>
                </section>

                {/* BGC Annotate option (T394, decision 42): CUPP adds CAZy groups from conserved peptide patterns, locally; optional, so opt-in */}
                <section
                  aria-labelledby="cupp-option-heading"
                  className="space-y-2 p-3.5 rounded-2xl bg-slate-50 dark:bg-dark-950/60 border border-slate-200 dark:border-slate-800"
                >
                  <h4 id="cupp-option-heading" className="text-xs font-bold text-slate-900 dark:text-white">
                    {stepLabel(BGC_ANNOTATE)} &mdash; optional CAZyme annotator
                  </h4>
                  <label htmlFor="cupp-opt-in" className="flex items-start gap-2 min-h-6 py-0.5 text-xs text-slate-800 dark:text-slate-200 cursor-pointer">
                    <input
                      id="cupp-opt-in"
                      type="checkbox"
                      checked={cupp}
                      onChange={(e) => setCupp(e.target.checked)}
                      aria-describedby="cupp-status"
                      className="mt-0.5 w-4 h-4 shrink-0 rounded border-slate-400 dark:border-slate-600 accent-cyan-700 dark:accent-cyan-500 focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:outline-none"
                    />
                    <span>Add CUPP groups for the CAZymes (CUPP 4.0.0, runs locally, sends nothing anywhere; about 40 s and 11 GB of memory)</span>
                  </label>
                  <div id="cupp-status" role="status" className="pl-6 space-y-1 text-caption leading-snug break-words">
                    {cupp ? (
                      <p className="text-slate-700 dark:text-slate-300">
                        {stepTitle(BGC_ANNOTATE)} will run CUPP (the CUPP 2023 release, its 2023.1 library) once on the proteins of the consolidated BGCs, on
                        this server: nothing is uploaded. It names the CUPP group, CAZy family, subfamily and EC numbers of each domain it marks
                        significant, as evidence of the gene (level E3); its CAZy family gives the gene a CAZy class only where dbCAN or
                        eggNOG-mapper names the same family. CUPP reads its 1.8 GB library whole, so it needs about 11 GB of memory while it
                        runs, whatever the number of proteins.
                      </p>
                    ) : (
                      <p className="text-slate-700 dark:text-slate-300">
                        Off by default: CUPP does not run. {stepTitle(BGC_ANNOTATE)} then runs its default annotators only, and its tab lists{' '}
                        <span className="font-mono">cupp</span> among the annotators not run on a cluster.
                      </p>
                    )}
                    {availabilityError ? (
                      <p className="text-slate-600 dark:text-slate-400">
                        Could not check this server&apos;s CUPP installation; the job&apos;s pre-flight still verifies it.
                      </p>
                    ) : !availability ? (
                      <p className="text-slate-600 dark:text-slate-400">Checking whether CUPP can run on this server…</p>
                    ) : availability.cupp.ready ? (
                      <p className="text-emerald-800 dark:text-emerald-300">
                        Ready on this server (its installation and this platform&apos;s binary were checked locally).
                      </p>
                    ) : (
                      <p className="text-rose-700 dark:text-rose-300">
                        Not ready on this server: {availability.cupp.errors[0] ?? 'CUPP pre-flight failed.'}
                      </p>
                    )}
                  </div>
                </section>

                {/* BGC Annotate option (T594): eggNOG-mapper's search is always of the Fungi-only database; the box asks for its slower, more sensitive setting */}
                <section
                  aria-labelledby="eggnog-option-heading"
                  className="space-y-2 p-3.5 rounded-2xl bg-slate-50 dark:bg-dark-950/60 border border-slate-200 dark:border-slate-800"
                >
                  <h4 id="eggnog-option-heading" className="text-xs font-bold text-slate-900 dark:text-white">
                    {stepLabel(BGC_ANNOTATE)} &mdash; eggNOG-mapper search
                  </h4>
                  <label htmlFor="eggnog-sensitive-opt-in" className="flex items-start gap-2 min-h-6 py-0.5 text-xs text-slate-800 dark:text-slate-200 cursor-pointer">
                    <input
                      id="eggnog-sensitive-opt-in"
                      type="checkbox"
                      checked={eggnogSensitive}
                      onChange={(e) => setEggnogSensitive(e.target.checked)}
                      aria-describedby="eggnog-sensitive-status"
                      className="mt-0.5 w-4 h-4 shrink-0 rounded border-slate-400 dark:border-slate-600 accent-cyan-700 dark:accent-cyan-500 focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:outline-none"
                    />
                    <span>Search eggNOG at DIAMOND&apos;s sensitive setting (slower; finds the weakest seed orthologs; still the Fungi-only database)</span>
                  </label>
                  <div id="eggnog-sensitive-status" role="status" className="pl-6 space-y-1 text-caption leading-snug break-words">
                    {eggnogSensitive ? (
                      <p className="text-slate-700 dark:text-slate-300">
                        {stepTitle(BGC_ANNOTATE)} will search the Fungi-only database with eggNOG-mapper&apos;s sensitive setting (DIAMOND{' '}
                        <span className="font-mono">--sensitive --iterate</span>): several times the CPU of the default setting, and the job&apos;s
                        parameters record it.
                      </p>
                    ) : (
                      <p className="text-slate-700 dark:text-slate-300">
                        Default: {stepTitle(BGC_ANNOTATE)} searches the Fungi-only database (the proteins eggNOG 7 places under Fungi, derived at setup) at
                        DIAMOND&apos;s default setting: a fraction of the CPU that the whole database at the sensitive setting needed.
                      </p>
                    )}
                    <p className="text-slate-700 dark:text-slate-300">
                      Either way the whole eggNOG database is not searched: function that eggNOG would transfer from a non-fungal ortholog is not
                      found, and an E-value is that of the smaller database.
                    </p>
                  </div>
                </section>

                {/* BGC Annotate option (T677, decision 79): the host context, a sample-level input the annotators whose positive class needs a host read */}
                <section
                  aria-labelledby="host-context-option-heading"
                  className="space-y-2 p-3.5 rounded-2xl bg-slate-50 dark:bg-dark-950/60 border border-slate-200 dark:border-slate-800"
                >
                  <h4 id="host-context-option-heading" className="text-xs font-bold text-slate-900 dark:text-white">
                    {stepLabel(BGC_ANNOTATE)} &mdash; host context
                  </h4>
                  <label htmlFor="host-context-select" className="block text-xs font-semibold text-slate-900 dark:text-white">
                    Where the host of this organism lives
                  </label>
                  <select
                    id="host-context-select"
                    value={hostContext}
                    onChange={(e) => setHostContext(readHostContext(e.target.value) ?? DEFAULT_HOST_CONTEXT)}
                    aria-describedby="host-context-status"
                    className="max-w-full bg-white dark:bg-dark-900 border border-slate-500 dark:border-slate-400 rounded-xl px-3 py-1.5 text-xs text-slate-900 dark:text-slate-100 focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:outline-none"
                  >
                    {HOST_CONTEXTS.map((value) => (
                      <option key={value} value={value}>
                        {HOST_CONTEXT_WORDS[value]}
                      </option>
                    ))}
                  </select>
                  <p id="host-context-status" role="status" className="text-caption leading-snug break-words text-slate-700 dark:text-slate-300">
                    {hostContext === DEFAULT_HOST_CONTEXT
                      ? "Never inferred from the genome. Annotators whose positive class needs a declared host record that they were not requested, and the job's parameters record the choice."
                      : `The job is sent the host context "${hostContext}" and records it. Annotators whose positive class fits ${hostContext === 'both' ? 'a plant or an animal host' : `a ${hostContext} host`} may run.`}
                  </p>
                </section>

                {/* Chemical Structure option (T243): PARAS is an A-domain predictor, locally; on by default since T453, so the box is ticked */}
                <section
                  aria-labelledby="paras-option-heading"
                  className="space-y-2 p-3.5 rounded-2xl bg-slate-50 dark:bg-dark-950/60 border border-slate-200 dark:border-slate-800"
                >
                  <h4 id="paras-option-heading" className="text-xs font-bold text-slate-900 dark:text-white">
                    {stepLabel(CHEMICAL_STRUCTURE)} &mdash; A-domain predictor
                  </h4>
                  <label htmlFor="paras-opt-in" className="flex items-start gap-2 min-h-6 py-0.5 text-xs text-slate-800 dark:text-slate-200 cursor-pointer">
                    <input
                      id="paras-opt-in"
                      type="checkbox"
                      checked={paras}
                      onChange={(e) => setParas(e.target.checked)}
                      aria-describedby="paras-status"
                      className="mt-0.5 w-4 h-4 shrink-0 rounded border-slate-400 dark:border-slate-600 accent-cyan-700 dark:accent-cyan-500 focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:outline-none"
                    />
                    <span>Ask PARAS for substrate calls on the A domains (on by default; runs locally, sends nothing anywhere)</span>
                  </label>
                  <div id="paras-status" role="status" className="pl-6 space-y-1 text-caption leading-snug break-words">
                    {paras ? (
                      <p className="text-slate-700 dark:text-slate-300">
                        The Chemical Structure step will ask PARAS (standard model, 37 substrates) about the whole proteins whose A domains the structure route lets
                        a predictor read, in one local run of about 1 GB of memory. Its call comes first (before antiSMASH&apos;s call, the
                        Stachelhaus-NN match and MASPR&apos;s) while the share of its trees that vote for the substrate is at or above a
                        provisional 0.60; below it the other predictors come first. Each A domain records the substrate called and the one
                        drawn, and why.
                      </p>
                    ) : (
                      <p className="text-slate-700 dark:text-slate-300">
                        Unticked: PARAS does not run for this job (the job is sent with PARAS turned off). The Chemical Structure step then records
                        antiSMASH&apos;s and the Stachelhaus-NN calls only, and the PARAS card says &quot;not requested&quot;.
                      </p>
                    )}
                    {availabilityError ? (
                      <p className="text-slate-600 dark:text-slate-400">
                        Could not check this server&apos;s PARAS environment; the job&apos;s pre-flight still verifies it.
                      </p>
                    ) : !availability ? (
                      <p className="text-slate-600 dark:text-slate-400">Checking whether PARAS can run on this server…</p>
                    ) : availability.paras.ready ? (
                      <p className="text-emerald-800 dark:text-emerald-300">
                        Ready on this server (its environment, programs and the checksummed models were checked locally).
                      </p>
                    ) : (
                      <p className="text-rose-700 dark:text-rose-300">
                        Not ready on this server: {availability.paras.errors[0] ?? 'PARAS pre-flight failed.'}
                      </p>
                    )}
                  </div>
                </section>

                {/* Chemical Classification option (T101): CHAMOIS predicts ChemOnt classes from the BGC genes, locally; optional, so opt-in */}
                <section
                  aria-labelledby="chamois-option-heading"
                  className="space-y-2 p-3.5 rounded-2xl bg-slate-50 dark:bg-dark-950/60 border border-slate-200 dark:border-slate-800"
                >
                  <h4 id="chamois-option-heading" className="text-xs font-bold text-slate-900 dark:text-white">
                    {stepLabel(CHEMICAL_CLASSIFICATION)} &mdash; optional prediction from the genes
                  </h4>
                  <label htmlFor="chamois-opt-in" className="flex items-start gap-2 min-h-6 py-0.5 text-xs text-slate-800 dark:text-slate-200 cursor-pointer">
                    <input
                      id="chamois-opt-in"
                      type="checkbox"
                      checked={chamois}
                      onChange={(e) => setChamois(e.target.checked)}
                      aria-describedby="chamois-status"
                      className="mt-0.5 w-4 h-4 shrink-0 rounded border-slate-400 dark:border-slate-600 accent-cyan-700 dark:accent-cyan-500 focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:outline-none"
                    />
                    <span>Predict ChemOnt classes from the BGC sequence with CHAMOIS (runs locally, sends nothing anywhere)</span>
                  </label>
                  <div id="chamois-status" role="status" className="pl-6 space-y-1 text-caption leading-snug break-words">
                    {chamois ? (
                      <p className="text-slate-700 dark:text-slate-300">
                        The Chemical Classification step will run the upstream CHAMOIS command on each BGC&apos;s antiSMASH region (a region shared by several BGCs is
                        predicted once), on this server: nothing is uploaded and no external service is called. It typically takes a few
                        seconds per sample.
                      </p>
                    ) : (
                      <p className="text-slate-700 dark:text-slate-300">
                        Off by default: CHAMOIS does not run. The Chemical Classification step then reports NPClassifier and ClassyFire only, and the CHAMOIS
                        card says &quot;not requested&quot;.
                      </p>
                    )}
                    {availabilityError ? (
                      <p className="text-slate-600 dark:text-slate-400">
                        Could not check this server&apos;s CHAMOIS environment; the job&apos;s pre-flight still verifies it.
                      </p>
                    ) : !availability ? (
                      <p className="text-slate-600 dark:text-slate-400">Checking whether CHAMOIS can run on this server…</p>
                    ) : availability.chamois.ready ? (
                      <p className="text-emerald-800 dark:text-emerald-300">
                        Ready on this server (the chamois command, its packages and its bundled model were checked locally).
                      </p>
                    ) : (
                      <p className="text-rose-700 dark:text-rose-300">
                        Not ready on this server: {availability.chamois.errors[0] ?? 'CHAMOIS pre-flight failed.'}
                      </p>
                    )}
                  </div>
                </section>

                {/* Bioactivity & Properties option (T95): Deep-PK sends the predicted structures to an external server, so it is opt-in */}
                <section
                  aria-labelledby="deeppk-option-heading"
                  className="space-y-2 p-3.5 rounded-2xl bg-slate-50 dark:bg-dark-950/60 border border-slate-200 dark:border-slate-800"
                >
                  <h4 id="deeppk-option-heading" className="text-xs font-bold text-slate-900 dark:text-white">
                    {stepLabel(BIOACTIVITY_PROPERTIES)} &mdash; optional external prediction
                  </h4>
                  <label htmlFor="deeppk-opt-in" className="flex items-start gap-2 min-h-6 py-0.5 text-xs text-slate-800 dark:text-slate-200 cursor-pointer">
                    <input
                      id="deeppk-opt-in"
                      type="checkbox"
                      checked={deeppk}
                      onChange={(e) => setDeeppk(e.target.checked)}
                      aria-describedby="deeppk-status"
                      className="mt-0.5 w-4 h-4 shrink-0 rounded border-slate-400 dark:border-slate-600 accent-cyan-700 dark:accent-cyan-500 focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:outline-none"
                    />
                    <span>Predict pharmacokinetics/toxicity with Deep-PK (sends predicted structures to an external server)</span>
                  </label>
                  <div id="deeppk-status" role="status" className="pl-6 space-y-1 text-caption leading-snug break-words">
                    {deeppk ? (
                      <p className="text-amber-800 dark:text-amber-300">
                        The Bioactivity &amp; Properties step will send this sample&apos;s unique predicted SMILES to the Deep-PK server at the University of Queensland
                        (biosig.lab.uq.edu.au/deeppk), which deletes stored data 7 days after the results are ready. If the service cannot be
                        reached, the Deep-PK card says it failed and why, and the step still reports ADMET-AI and PIKAChU.
                      </p>
                    ) : (
                      <p className="text-slate-700 dark:text-slate-300">
                        Off by default: nothing is sent to Deep-PK. The Bioactivity &amp; Properties step then reports ADMET-AI and PIKAChU only, and the Deep-PK card
                        says &quot;not requested&quot;.
                      </p>
                    )}
                    {availabilityError ? (
                      <p className="text-slate-600 dark:text-slate-400">
                        Could not check this server&apos;s Deep-PK settings; the job&apos;s pre-flight still verifies them.
                      </p>
                    ) : !availability ? (
                      <p className="text-slate-600 dark:text-slate-400">Checking whether Deep-PK can run on this server…</p>
                    ) : availability.deeppk.ready ? (
                      <p className="text-emerald-800 dark:text-emerald-300">
                        Ready on this server (settings, cache folder and rdkit checked offline; the service is contacted only if you tick this box).
                      </p>
                    ) : (
                      <p className="text-rose-700 dark:text-rose-300">
                        Not ready on this server: {availability.deeppk.errors[0] ?? 'Deep-PK pre-flight failed.'}
                      </p>
                    )}
                  </div>
                </section>

                {/* FunSuite Consensus & BiG-SCAPE 2.0 Automatic Stage Notice */}
                <div className="flex items-start gap-3 p-3.5 rounded-2xl bg-slate-50 dark:bg-dark-950/60 border border-slate-200 dark:border-slate-800 text-slate-700 dark:text-slate-300 text-caption">
                  <Layers className="w-4 h-4 text-cyan-600 dark:text-cyan-400 shrink-0 mt-0.5" aria-hidden="true" />
                  <div className="leading-relaxed">
                    <strong className="text-slate-900 dark:text-white font-semibold">Post-Mining Consolidation &amp; Networking:</strong>{' '}
                    {genePrediction ? (
                      <span data-testid="bigscape-never-with-step-0">
                        FunSuite consensus merging executes automatically across all candidate clusters post-discovery. {BIGSCAPE_WITH_STEP_0_NOTE}
                      </span>
                    ) : (
                      <span>
                        FunSuite consensus merging and BiG-SCAPE 2.0 Gene Cluster Family (GCF) distance networking execute automatically across all candidate clusters post-discovery.
                      </span>
                    )}
                  </div>
                </div>
              </div>

              {/* Bottom Launch Bar */}
              <div className="flex flex-col sm:flex-row sm:items-center justify-end gap-3 pt-3 border-t border-slate-200 dark:border-slate-800">
                {anchorToolsBlocker && (
                  <p className="text-caption text-amber-800 dark:text-amber-300 sm:mr-auto" role="status">
                    {anchorToolsBlocker}
                  </p>
                )}
                <button
                  type="button"
                  onClick={handleStartPipeline}
                  disabled={isLaunching || anchorToolsBlocker !== null}
                  className="inline-flex items-center gap-2.5 px-8 py-3 rounded-2xl bg-gradient-to-r from-cyan-500 via-emerald-500 to-purple-400 hover:from-cyan-400 hover:to-purple-500 text-slate-950 font-black text-sm shadow-xl shadow-cyan-500/25 transition-all transform hover:-translate-y-0.5 cursor-pointer disabled:opacity-50 disabled:cursor-not-allowed whitespace-nowrap focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:ring-offset-2 dark:focus-visible:ring-offset-dark-900 focus-visible:outline-none"
                >
                  {isLaunching ? (
                    <>
                      <div className="w-4 h-4 border-2 border-slate-950 border-t-transparent rounded-full animate-spin" />
                      Initializing…
                    </>
                  ) : (
                    <>
                      <Play className="w-4 h-4 fill-slate-950" aria-hidden="true" />
                      Start Pipeline
                    </>
                  )}
                </button>
              </div>
            </div>
          )}

          {/* Error alert */}
          {uploadError && (
            <div className="mt-4 p-4 bg-rose-50 border border-rose-200 text-rose-800 dark:bg-rose-950/40 dark:border-rose-800/80 dark:text-rose-300 rounded-xl flex items-start gap-3 text-xs" role="alert">
              <AlertCircle className="w-4 h-4 shrink-0 text-rose-600 dark:text-rose-400 mt-0.5" aria-hidden="true" />
              <div>
                <div className="font-bold text-rose-900 dark:text-rose-200 mb-1">Validation Notice</div>
                <p className="leading-relaxed">{uploadError}</p>
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
};
