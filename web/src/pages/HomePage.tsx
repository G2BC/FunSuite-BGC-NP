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
} from 'lucide-react';
import { useBgcData } from '../context/BgcDataContext';
import { briefAvailability } from '../utils/availabilityReasons';
import {
  uploadGenomeFile,
  startPipeline,
  fetchLauncherToolAvailability,
  fetchServerCpus,
  fetchServerEnvWarning,
  uploadInterproscanTsv,
  StagedUploadResult,
  LauncherToolAvailability,
  InterproscanTsvUploadResult,
  PipelineStartOptions,
  SmipsInput,
  CassisAnchorSource,
} from '../services/api';
import {
  BGC_ANNOTATE,
  BGC_MINING,
  BIOACTIVITY_PROPERTIES,
  CHEMICAL_CLASSIFICATION,
  CHEMICAL_STRUCTURE,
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
// T253), in the catalogue's order.
const STEP_OVERVIEW: Record<StepId, { icon: typeof Dna; color: string; desc: string }> = {
  [BGC_MINING]: {
    icon: Dna,
    color: 'border-cyan-500/40 text-cyan-700 dark:text-cyan-400',
    desc: 'Multi-model cluster discovery, starfish candidate captains & BiG-SCAPE GCF clustering.',
  },
  [BGC_ANNOTATE]: {
    icon: ScrollText,
    color: 'border-slate-500/40 text-slate-600 dark:text-slate-400',
    desc: `Annotates every gene of each consolidated BGC (role, evidence level, integrity), beside ${stepTitle(CHEMICAL_STRUCTURE)}. No annotator is built yet: a job's report says that none ran.`,
  },
  [CHEMICAL_STRUCTURE]: {
    icon: Binary,
    color: 'border-emerald-500/40 text-emerald-700 dark:text-emerald-400',
    desc: 'Structure routing, Stachelhaus-NN A-domain code matching, RiPP precursor cleavage & RAIChU 2D synthesis.',
  },
  [CHEMICAL_CLASSIFICATION]: {
    icon: Layers,
    color: 'border-purple-500/40 text-purple-600 dark:text-purple-400',
    desc: 'BGC-MAC 6-class attention ensemble, NPClassifier (local) and ClassyFire ChemOnt (REST) taxonomies of predicted SMILES, MIBiG-hit class & FunSuite rule-based class; CHAMOIS ChemOnt classes from the BGC genes only if you opt in (local).',
  },
  [BIOACTIVITY_PROPERTIES]: {
    icon: Activity,
    color: 'border-amber-500/40 text-amber-700 dark:text-amber-400',
    desc: 'PIKAChU molecular weight and ADMET-AI logP, TPSA, QED and Lipinski per predicted structure; Deep-PK pharmacokinetics and toxicity only if you opt in (external server). Bioactivity scores are not computed: no predictor is wired.',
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

const BGC_MINING_TOOL_DEFINITIONS: BgcMiningToolDef[] = [
  {
    id: 'interproscan',
    name: 'InterProScan 6',
    badge: 'Protein Annotation',
    desc: 'InterProScan 6.0.3.0 once over every protein of the genome with every member installed on this server, GO terms and pathways; SMIPS reads it. Its deep-learning members take hours per thousand proteins. Needs the server\'s container engine.',
    gated: true,
  },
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
    id: 'smips',
    name: 'SMIPS',
    badge: 'Anchor Genes',
    desc: 'Upstream smips.pl on InterProScan 6 domains: PKS, NRPS, DMATS and hybrid anchor genes (single-gene loci). Reads the InterProScan run of this job, or an InterProScan TSV you upload.',
    gated: true,
  },
  {
    id: 'cassis',
    name: 'CASSIS',
    badge: 'Cluster Borders',
    desc: "Upstream cassis.pl (MEME/FIMO promoter motifs) delimits the cluster around each anchor gene, one run per anchor, except antiSMASH core genes antiSMASH's own CASSIS already delimited. Needs anchor genes: those SMIPS lists, or IDs you give.",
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
  interproscan: true,
  antismash: true,
  starfish: false,
  funbgcex: true,
  icsbgc: true,
  fbgm: false,
  smips: true,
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
  // InterProScan and SMIPS are default tools (T256, decisions 32 and 35): both stay locked, so out of the run, on a
  // server whose InterProScan is not ready, and the card says why.
  const [selectedTools, setSelectedTools] = useState<Record<string, boolean>>(DEFAULT_SELECTED_TOOLS);
  const fileInputRef = useRef<HTMLInputElement>(null);

  // SMIPS and CASSIS (T70): selectable only when the server's own pre-flight passes, and started
  // only with their inputs. The launcher sends input kinds, never a path or a tool location.
  const [serverAvailability, setAvailability] = useState<LauncherToolAvailability | null>(null);
  // With the server warning above, each card keeps its tool's own first sentence (utils/availabilityReasons.ts).
  const availability = useMemo(() => briefAvailability(serverAvailability, envWarning), [serverAvailability, envWarning]);
  const [availabilityError, setAvailabilityError] = useState<string | null>(null);
  const [smipsInput, setSmipsInput] = useState<SmipsInput>('interproscan');
  const [tsvUpload, setTsvUpload] = useState<InterproscanTsvUploadResult | null>(null);
  const [tsvError, setTsvError] = useState<string | null>(null);
  const [isUploadingTsv, setIsUploadingTsv] = useState(false);
  const [cassisAnchorSource, setCassisAnchorSource] = useState<CassisAnchorSource>('smips');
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
  // PARAS (T243): a fourth A-domain predictor of Chemical Structure, local (nothing is sent anywhere), opt-in like CHAMOIS: the box
  // starts unticked for every job and the Defaults button and a replaced genome untick it. The web job asks the standard
  // model only (the all-substrates model needs about 7.3 GB of memory and is a command-line choice).
  const [paras, setParas] = useState<boolean>(false);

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

  // What this server can run (SMIPS, CASSIS, icsBGC, Deep-PK, CHAMOIS) is asked for when the page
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
        if (cancelled) return;
        setAvailability(result);
        // Default SMIPS input: the job's InterProScan run when this server can make it, else an uploaded TSV.
        setSmipsInput(result.smips.interproscan_ready ? 'interproscan' : 'uploaded_tsv');
      })
      .catch((err: unknown) => {
        if (!cancelled) {
          setAvailabilityError(err instanceof Error ? err.message : "Could not check this server's CASSIS/SMIPS/icsBGC installation.");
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
    if (id === 'interproscan') {
      return availability.interproscan.ready ? null : availability.interproscan.errors[0] ?? 'InterProScan is not ready on this server.';
    }
    if (id === 'smips') {
      return availability.smips.tsv_ready ? null : availability.smips.tsv_errors[0] ?? 'SMIPS is not ready on this server.';
    }
    return null;
  };

  /** A tool is part of the run only while it is ticked and, if gated, not locked. */
  const isSelected = (id: string): boolean =>
    !!selectedTools[id] && !(GATED_TOOL_IDS.has(id) && gatedToolLock(id) !== null);

  const cassisAnchorIds = cassisAnchorText.split(/[\s,;]+/).filter(Boolean);

  /** What still blocks the launch for the selected SMIPS / CASSIS inputs or icsBGC mode, or null. */
  const anchorToolsBlocker = ((): string | null => {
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
    // PARAS: ticked, it must pass the server's local pre-flight (the job would fail before BGC Mining).
    if (paras && availability && !availability.paras.ready) {
      return `PARAS: this server cannot run it: ${availability.paras.errors[0] ?? 'its pre-flight failed.'} Untick "Add PARAS substrate calls for the A domains" or run 'funsuite setup --tools paras' on the server.`;
    }
    // CHAMOIS: ticked, it must pass the server's local pre-flight (the job would fail before BGC Mining).
    if (chamois && availability && !availability.chamois.ready) {
      return `CHAMOIS: this server cannot run it: ${availability.chamois.errors[0] ?? 'its pre-flight failed.'} Untick "Predict ChemOnt classes from the BGC sequence with CHAMOIS" or run 'funsuite setup --tools chamois' on the server.`;
    }
    if (isSelected('smips')) {
      if (smipsInput === 'interproscan' && !availability?.smips.interproscan_ready) {
        return 'InterProScan is not ready on this server: upload an InterProScan TSV for SMIPS instead.';
      }
      if (smipsInput === 'interproscan' && !isSelected('interproscan')) {
        return 'SMIPS reads the InterProScan run of this job: select InterProScan too, or upload an InterProScan TSV for SMIPS.';
      }
      if (smipsInput === 'uploaded_tsv' && !tsvUpload) {
        return 'Upload the InterProScan TSV that SMIPS should read.';
      }
    }
    if (isSelected('cassis')) {
      if (cassisAnchorSource === 'smips' && !isSelected('smips')) {
        return 'CASSIS takes its anchors from SMIPS: select SMIPS too, or give anchor gene IDs.';
      }
      if (cassisAnchorSource === 'ids' && cassisAnchorIds.length === 0) {
        return 'Give at least one CASSIS anchor gene ID (locus tag of the genome annotation).';
      }
    }
    return null;
  })();

  const handleTsvChange = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files && e.target.files.length > 0 ? e.target.files[0] : null;
    if (!file || !stagedInfo) return;
    setTsvError(null);
    setTsvUpload(null);
    setIsUploadingTsv(true);
    try {
      setTsvUpload(await uploadInterproscanTsv(stagedInfo.sample_name, file));
    } catch (err: unknown) {
      setTsvError(err instanceof Error ? err.message : 'InterProScan TSV upload failed.');
    } finally {
      setIsUploadingTsv(false);
    }
  };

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
      setTsvUpload(null);
      setTsvError(null);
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
      if (isSelected('smips')) options.smips_input = smipsInput;
      if (isSelected('icsbgc')) options.icsbgc_skip_cassis = icsbgcAnchorScanOnly;
      // Sent only when ticked: an unticked box leaves the server's default (nothing is sent).
      if (deeppk) options.deeppk = true;
      if (chamois) options.chamois = true;
      if (paras) options.paras = true;
      if (isSelected('cassis')) {
        options.cassis_anchor_source = cassisAnchorSource;
        if (cassisAnchorSource === 'ids') options.cassis_anchors = cassisAnchorIds;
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
                {/* Identity */}
                <div className="space-y-1.5">
                  <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-cyan-100 border border-cyan-300 text-cyan-800 dark:bg-cyan-950/70 dark:border-cyan-800/80 dark:text-cyan-300 text-caption font-mono font-semibold tracking-wide">
                    <span className="w-1.5 h-1.5 rounded-full bg-cyan-500 animate-pulse" />
                    End-to-End Fungal Biosynthetic Discovery Suite
                  </div>

                  <h1 className="text-2xl sm:text-3xl font-extrabold tracking-tight text-slate-900 dark:text-white leading-tight">
                    FunSuite<span className="text-transparent bg-clip-text bg-gradient-to-r from-cyan-600 via-emerald-600 to-purple-600 dark:from-cyan-400 dark:via-emerald-400 dark:to-purple-400">-BGC-NP</span>
                  </h1>

                  <p className="text-xs text-slate-600 dark:text-slate-300 leading-relaxed max-w-xl">
                    Upload a raw fungal genome to launch automated multi-model BGC mining, algorithmic chemical structure prediction, natural product taxonomy, and translational bioactivity scoring — all in one pipeline.
                  </p>
                </div>

                {/* The pipeline's steps, in the catalogue's order (utils/steps.ts) */}
                <div className="grid grid-cols-2 gap-2">
                  {STEPS.map((st) => {
                    const { icon: Icon, color, desc } = STEP_OVERVIEW[st.id];
                    return (
                      <div
                        key={st.id}
                        className={`rounded-xl border bg-slate-50 dark:bg-dark-950/60 p-2.5 space-y-1 ${color}`}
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

                {/* Completed runs — below drop zone */}
                <div className="bg-slate-50 dark:bg-dark-950/60 border border-slate-200 dark:border-slate-800 rounded-2xl p-2.5 space-y-1.5 flex-1">
                  <div className="flex items-center gap-2 pb-1.5 border-b border-slate-200 dark:border-slate-800">
                    <Database className="w-3.5 h-3.5 text-cyan-600 dark:text-cyan-400" aria-hidden="true" />
                    <span className="text-caption font-bold uppercase tracking-wider text-slate-700 dark:text-slate-300">
                      Completed Runs
                    </span>
                    <span className="ml-auto text-caption font-mono text-slate-600 dark:text-slate-400">{availableSamples.length} dataset{availableSamples.length !== 1 ? 's' : ''}</span>
                  </div>
                  {availableSamples.length === 0 ? (
                    <p className="text-caption text-slate-600 dark:text-slate-400 text-center py-2.5">No processed runs yet — upload a genome above.</p>
                  ) : (
                    <div className="space-y-1.5 max-h-32 sm:max-h-36 overflow-y-auto pr-1">
                      {availableSamples.map((s) => (
                        <button
                          type="button"
                          key={s.id}
                          onClick={async () => {
                            await loadSampleById(s.id);
                            navigate('#/dashboard');
                          }}
                          className="w-full text-left flex items-center justify-between p-2 rounded-xl bg-white dark:bg-dark-900 border border-slate-200 dark:border-slate-800 hover:border-cyan-500 hover:bg-cyan-50/50 dark:hover:bg-dark-850 cursor-pointer transition group focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:outline-none focus-visible:-outline-offset-2"
                          aria-label={
                            s.unreadable
                              ? `Sample ${s.id} cannot be read: ${s.error}. Open it to see the reason.`
                              : `Load completed run for sample ${s.id}`
                          }
                        >
                          <div className="min-w-0 pr-2">
                            <div className="text-xs font-semibold text-slate-800 dark:text-slate-200 group-hover:text-cyan-700 dark:group-hover:text-cyan-300 transition truncate font-mono">
                              {s.id}
                            </div>
                            {s.unreadable && (
                              <div className="text-caption text-rose-800 dark:text-rose-300 break-words mt-0.5">
                                <span className="font-bold">Unreadable dataset:</span> {s.error}
                              </div>
                            )}
                            {!s.unreadable && (s.organism || s.strain) && (
                              <div className="text-caption text-slate-600 dark:text-slate-400 truncate mt-0.5">
                                (<em className="text-slate-700 dark:text-slate-300">{s.organism}</em>
                                {s.organism && s.strain && ' '}
                                {s.strain && <span>{s.strain}</span>})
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
                    setTsvUpload(null);
                    setTsvError(null);
                    setDeeppk(false);
                    setChamois(false);
                    setParas(false);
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
                        setParas(false);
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
                          interproscan: true,
                          antismash: true,
                          starfish: true,
                          funbgcex: true,
                          icsbgc: true,
                          fbgm: true,
                          smips: true,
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
                    const isLocked = !!tool.disabled || lockReason !== null;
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
                          className="mt-0.5 w-4 h-4 rounded border-slate-300 dark:border-slate-700 focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:outline-none accent-cyan-700 dark:accent-cyan-500 disabled:cursor-not-allowed"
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
                              {tool.badge}
                            </span>
                          </div>
                          <p className="text-caption text-slate-600 dark:text-slate-400 leading-snug">{tool.desc}</p>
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
                    <label htmlFor="icsbgc-anchor-scan-only" className="flex items-start gap-2 text-xs text-slate-800 dark:text-slate-200 cursor-pointer">
                      <input
                        id="icsbgc-anchor-scan-only"
                        type="checkbox"
                        checked={icsbgcAnchorScanOnly}
                        onChange={(e) => setIcsbgcAnchorScanOnly(e.target.checked)}
                        aria-describedby="icsbgc-mode-status"
                        className="mt-0.5 w-4 h-4 rounded border-slate-400 dark:border-slate-600 accent-cyan-700 dark:accent-cyan-500 focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:outline-none"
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

                {/* SMIPS & CASSIS inputs (T70): nothing starts without them */}
                {(isSelected('smips') || isSelected('cassis')) && (
                  <section
                    aria-labelledby="anchor-tools-heading"
                    className="space-y-3 p-3.5 rounded-2xl bg-slate-50 dark:bg-dark-950/60 border border-slate-200 dark:border-slate-800"
                  >
                    <h4 id="anchor-tools-heading" className="text-xs font-bold text-slate-900 dark:text-white">
                      SMIPS &amp; CASSIS inputs
                    </h4>

                    {isSelected('smips') && (
                      <fieldset className="space-y-2">
                        <legend className="text-caption font-bold uppercase tracking-wider text-slate-700 dark:text-slate-300 mb-1.5">
                          SMIPS: InterProScan domains of the proteome
                        </legend>
                        <label className="flex items-start gap-2 text-xs text-slate-800 dark:text-slate-200 cursor-pointer">
                          <input
                            type="radio"
                            name="smips-input"
                            value="interproscan"
                            checked={smipsInput === 'interproscan'}
                            disabled={!availability?.smips.interproscan_ready}
                            onChange={() => setSmipsInput('interproscan')}
                            className="mt-0.5 w-4 h-4 border-slate-400 dark:border-slate-600 accent-cyan-700 dark:accent-cyan-500 focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:outline-none disabled:cursor-not-allowed"
                          />
                          <span>
                            Read the InterProScan run of this job (the InterProScan tool above; offline, every protein of the genome)
                            {availability && !availability.smips.interproscan_ready && (
                              <span className="block mt-0.5 text-caption text-rose-700 dark:text-rose-300 break-words">
                                Not ready: {availability.smips.interproscan_errors[0] ?? 'InterProScan pre-flight failed.'}
                              </span>
                            )}
                          </span>
                        </label>
                        <label className="flex items-start gap-2 text-xs text-slate-800 dark:text-slate-200 cursor-pointer">
                          <input
                            type="radio"
                            name="smips-input"
                            value="uploaded_tsv"
                            checked={smipsInput === 'uploaded_tsv'}
                            onChange={() => setSmipsInput('uploaded_tsv')}
                            className="mt-0.5 w-4 h-4 border-slate-400 dark:border-slate-600 accent-cyan-700 dark:accent-cyan-500 focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:outline-none disabled:cursor-not-allowed"
                          />
                          <span>Use an InterProScan TSV computed for this genome&apos;s proteins (IDs = locus tags)</span>
                        </label>
                        {smipsInput === 'uploaded_tsv' && (
                          <div className="pl-6 space-y-1.5">
                            <label htmlFor="smips-tsv-input" className="block text-caption font-semibold text-slate-700 dark:text-slate-300">
                              InterProScan TSV file (.tsv)
                            </label>
                            <input
                              id="smips-tsv-input"
                              type="file"
                              accept=".tsv"
                              onChange={handleTsvChange}
                              disabled={isUploadingTsv}
                              className="block w-full text-caption text-slate-700 dark:text-slate-300 file:mr-3 file:px-3 file:py-1.5 file:rounded-lg file:border file:border-slate-300 dark:file:border-slate-700 file:bg-white dark:file:bg-dark-900 file:text-slate-800 dark:file:text-slate-200 file:font-semibold rounded-lg focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:outline-none"
                            />
                            {isUploadingTsv && (
                              <p className="text-caption text-slate-600 dark:text-slate-400" role="status">Uploading and checking the TSV…</p>
                            )}
                            {tsvUpload && (
                              <p className="text-caption text-emerald-800 dark:text-emerald-300" role="status">
                                {tsvUpload.filename}: {tsvUpload.rows} row(s) for {tsvUpload.proteins} protein(s)
                              </p>
                            )}
                            {tsvError && (
                              <p className="text-caption text-rose-700 dark:text-rose-300 break-words" role="alert">{tsvError}</p>
                            )}
                          </div>
                        )}
                      </fieldset>
                    )}

                    {isSelected('cassis') && (
                      <fieldset className="space-y-2">
                        <legend className="text-caption font-bold uppercase tracking-wider text-slate-700 dark:text-slate-300 mb-1.5">
                          CASSIS: anchor genes (one cassis.pl run each)
                        </legend>
                        <label className="flex items-start gap-2 text-xs text-slate-800 dark:text-slate-200 cursor-pointer">
                          <input
                            type="radio"
                            name="cassis-anchor-source"
                            value="smips"
                            checked={cassisAnchorSource === 'smips'}
                            onChange={() => setCassisAnchorSource('smips')}
                            className="mt-0.5 w-4 h-4 border-slate-400 dark:border-slate-600 accent-cyan-700 dark:accent-cyan-500 focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:outline-none disabled:cursor-not-allowed"
                          />
                          <span>
                            The anchors SMIPS lists in this run (PKS, NRPS, hybrids, DMATS; SMIPS runs first)
                            {!isSelected('smips') && (
                              <span className="block mt-0.5 text-caption text-amber-800 dark:text-amber-300">Select SMIPS above to use this.</span>
                            )}
                          </span>
                        </label>
                        <label className="flex items-start gap-2 text-xs text-slate-800 dark:text-slate-200 cursor-pointer">
                          <input
                            type="radio"
                            name="cassis-anchor-source"
                            value="ids"
                            checked={cassisAnchorSource === 'ids'}
                            onChange={() => setCassisAnchorSource('ids')}
                            className="mt-0.5 w-4 h-4 border-slate-400 dark:border-slate-600 accent-cyan-700 dark:accent-cyan-500 focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:outline-none disabled:cursor-not-allowed"
                          />
                          <span>Anchor gene IDs I give</span>
                        </label>
                        {cassisAnchorSource === 'ids' && (
                          <div className="pl-6 space-y-1">
                            <label htmlFor="cassis-anchor-ids" className="block text-caption font-semibold text-slate-700 dark:text-slate-300">
                              Anchor gene IDs (locus tags; separated by commas, spaces or new lines)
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
                        )}
                        <p className="text-caption text-amber-800 dark:text-amber-300 leading-snug">
                          cassis.pl runs MEME and FIMO once per anchor gene; with the anchors SMIPS finds in a whole genome, CASSIS can take hours.
                        </p>
                      </fieldset>
                    )}
                  </section>
                )}

                {/* Chemical Structure option (T243): PARAS adds a fourth A-domain predictor, locally; optional, so opt-in */}
                <section
                  aria-labelledby="paras-option-heading"
                  className="space-y-2 p-3.5 rounded-2xl bg-slate-50 dark:bg-dark-950/60 border border-slate-200 dark:border-slate-800"
                >
                  <h4 id="paras-option-heading" className="text-xs font-bold text-slate-900 dark:text-white">
                    {stepLabel(CHEMICAL_STRUCTURE)} &mdash; optional A-domain predictor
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
                    <span>Add PARAS substrate calls for the A domains (runs locally, sends nothing anywhere)</span>
                  </label>
                  <div id="paras-status" role="status" className="pl-6 space-y-1 text-caption leading-snug break-words">
                    {paras ? (
                      <p className="text-slate-700 dark:text-slate-300">
                        The Chemical Structure step will ask PARAS (standard model, 37 substrates) about the whole proteins whose A domains the structure route lets
                        a predictor read, in one local run of about 1 GB of memory. Its call is recorded after antiSMASH&apos;s call and the
                        Stachelhaus-NN match, with its own number (the share of its trees that vote for the substrate) and its top 5; a drawn
                        structure takes it only where no earlier call can be drawn.
                      </p>
                    ) : (
                      <p className="text-slate-700 dark:text-slate-300">
                        Off by default: PARAS does not run. The Chemical Structure step then records antiSMASH&apos;s and the Stachelhaus-NN calls only, and the
                        PARAS card says &quot;not requested&quot;.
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
                      className="mt-0.5 w-4 h-4 rounded border-slate-400 dark:border-slate-600 accent-cyan-700 dark:accent-cyan-500 focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:outline-none"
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
                        Off by default: CHAMOIS does not run. The Chemical Classification step then reports BGC-MAC, NPClassifier and ClassyFire only, and the CHAMOIS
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
                      className="mt-0.5 w-4 h-4 rounded border-slate-400 dark:border-slate-600 accent-cyan-700 dark:accent-cyan-500 focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:outline-none"
                    />
                    <span>Predict pharmacokinetics/toxicity with Deep-PK (sends predicted structures to an external server)</span>
                  </label>
                  <div id="deeppk-status" role="status" className="pl-6 space-y-1 text-caption leading-snug break-words">
                    {deeppk ? (
                      <p className="text-amber-800 dark:text-amber-300">
                        The Bioactivity &amp; Properties step will send this sample&apos;s unique predicted SMILES to the Deep-PK server at the University of Queensland
                        (biosig.lab.uq.edu.au/deeppk), which deletes stored data 7 days after the results are ready. If the service cannot be
                        reached the job fails at that step.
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
                    <span>
                      FunSuite consensus merging and BiG-SCAPE 2.0 Gene Cluster Family (GCF) distance networking execute automatically across all candidate clusters post-discovery.
                    </span>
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
