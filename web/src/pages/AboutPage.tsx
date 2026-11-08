import React, { useState } from 'react';
import type { LucideIcon } from 'lucide-react';
import {
  Layers,
  Dna,
  Binary,
  Activity,
  ExternalLink,
  Search,
  BookOpen,
  Cpu,
  SlidersHorizontal,
  ScrollText,
  Sprout,
  ShieldCheck,
  Scale,
  Gauge,
  Bug,
} from 'lucide-react';
import { revealFocused } from '../utils/focusScroll';
import { BGC_MAP_TRAINING_CAVEAT } from '../utils/bgcMapCaveat';
import { EVIDENCE_LEVELS, LEVEL_NAMES, ANNOTATION_ROLES, ROLE_WORDS } from '../utils/annotationRecord';
import type { AnnotationRole } from '../types/bgc';
import { STRUCTURE_ROUTES, ROUTE_WORDS } from '../utils/structureRoute';
import { TIER_WORDS } from '../utils/evidenceTier';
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

type IntegrationStatus = 'wrapped' | 'heuristic' | 'not integrated';

interface ToolSpec {
  name: string;
  /** The tool's version as FunSuite pins it, or null when the entry is a FunSuite rule or several tools. */
  version: string | null;
  /** The pipeline step the tool runs in: its badge and title are the catalogue's (utils/steps.ts). */
  step: StepId;
  category: string;
  methodology: string;
  role: string;
  /** wrapped: the upstream tool runs; heuristic: FunSuite code stands in; not integrated: nothing runs. */
  status: IntegrationStatus;
  statusNote: string;
  /** What limits its use (a licence, a data term), or null when the entry names none. */
  limit: string | null;
  /** Author-year string of the paper the DOI resolves to; null when FunSuite code has no upstream publication. */
  citation: string | null;
  doi: string | null;
}

const STATUS_BADGE: Record<IntegrationStatus, string> = {
  wrapped:
    'bg-emerald-50 dark:bg-emerald-950/60 text-emerald-800 dark:text-emerald-300 border-emerald-300 dark:border-emerald-800',
  heuristic:
    'bg-amber-50 dark:bg-amber-950/60 text-amber-800 dark:text-amber-300 border-amber-300 dark:border-amber-800',
  'not integrated':
    'bg-slate-100 dark:bg-dark-950 text-slate-700 dark:text-slate-300 border-slate-300 dark:border-slate-700',
};

/** The colours of one step's panel; whole class names, so the stylesheet keeps them. */
interface StepTone {
  border: string;
  badge: string;
  icon: string;
  strong: string;
  outputs: string;
}

const TONES: Record<'teal' | 'cyan' | 'slate' | 'emerald' | 'purple' | 'amber', StepTone> = {
  teal: {
    border: 'border-slate-200 dark:border-teal-500/40',
    badge: 'text-teal-700 dark:text-teal-400 border-slate-300 dark:border-teal-800',
    icon: 'text-teal-700 dark:text-teal-400',
    strong: 'text-teal-700 dark:text-teal-300',
    outputs: 'text-teal-700 dark:text-teal-400',
  },
  cyan: {
    border: 'border-slate-200 dark:border-cyan-500/40',
    badge: 'text-cyan-700 dark:text-cyan-400 border-slate-300 dark:border-cyan-800',
    icon: 'text-cyan-700 dark:text-cyan-400',
    strong: 'text-cyan-700 dark:text-cyan-300',
    outputs: 'text-cyan-700 dark:text-cyan-400',
  },
  slate: {
    border: 'border-slate-200 dark:border-slate-600',
    badge: 'text-slate-700 dark:text-slate-300 border-slate-300 dark:border-slate-700',
    icon: 'text-slate-600 dark:text-slate-400',
    strong: 'text-slate-900 dark:text-slate-100',
    outputs: 'text-slate-700 dark:text-slate-300',
  },
  emerald: {
    border: 'border-slate-200 dark:border-emerald-500/40',
    badge: 'text-emerald-700 dark:text-emerald-400 border-slate-300 dark:border-emerald-800',
    icon: 'text-emerald-700 dark:text-emerald-400',
    strong: 'text-emerald-700 dark:text-emerald-300',
    outputs: 'text-emerald-700 dark:text-emerald-400',
  },
  purple: {
    border: 'border-slate-200 dark:border-purple-500/40',
    badge: 'text-purple-700 dark:text-purple-400 border-slate-300 dark:border-purple-800',
    icon: 'text-purple-700 dark:text-purple-400',
    strong: 'text-purple-700 dark:text-purple-300',
    outputs: 'text-purple-700 dark:text-purple-400',
  },
  amber: {
    border: 'border-slate-200 dark:border-amber-500/40',
    badge: 'text-amber-700 dark:text-amber-400 border-slate-300 dark:border-amber-800',
    icon: 'text-amber-700 dark:text-amber-400',
    strong: 'text-amber-700 dark:text-amber-300',
    outputs: 'text-amber-700 dark:text-amber-400',
  },
};

interface StepCardProps {
  step: StepId;
  tone: StepTone;
  Icon: LucideIcon;
  subtitle: string;
  outputs: string;
  children: React.ReactNode;
}

/** One step of the pipeline: its badge and title are the catalogue's, the body is the page's. */
const StepCard: React.FC<StepCardProps> = ({ step, tone, Icon, subtitle, outputs, children }) => (
  <div className={`p-6 rounded-2xl bg-white dark:bg-dark-900 border ${tone.border} space-y-4 shadow-md dark:shadow-xl relative overflow-hidden`} data-testid={`about-step-${step}`}>
    <div className="flex items-center justify-between">
      <span className={`text-xs font-mono font-bold uppercase px-2.5 py-1 rounded bg-slate-100 dark:bg-dark-950 border ${tone.badge}`}>
        {stepBadge(step)}
      </span>
      <Icon className={`w-5 h-5 ${tone.icon}`} aria-hidden="true" />
    </div>
    <div>
      <h3 className="text-base font-bold text-slate-900 dark:text-slate-100">{stepTitle(step)}</h3>
      <p className="text-xs text-slate-600 dark:text-slate-400 mt-1">{subtitle}</p>
    </div>
    <div className="text-xs text-slate-700 dark:text-slate-300 leading-relaxed space-y-2">{children}</div>
    <div className={`pt-2 border-t border-slate-200 dark:border-slate-800 text-caption font-mono font-semibold [overflow-wrap:anywhere] ${tone.outputs}`}>
      Outputs: {outputs}
    </div>
  </div>
);

/** What each evidence level takes, in a few words (the level names are the vocabulary's, through the reader). */
const LEVEL_TAKES: Readonly<Record<(typeof EVIDENCE_LEVELS)[number], string>> = {
  E1: 'A hit to a protein with experimental evidence of its function, at the identity and coverage the rule sets, class-consistent, with no catalytic site lost. The only path to a reaction class.',
  E2: 'A family or subfamily from a specialised classifier or curated model, and the catalytic sites verified (integrity competent).',
  E3: 'A domain or family assignment, orthology, a reference hit below the E1 thresholds, or a transcription-factor known-ortholog match.',
  E4: 'Machine-learning, structural or heuristic evidence only, or a reference hit under the E3 identity.',
  E5: 'No row, or only rows that never inform a role.',
};

/** What each role means, in a few words (the role names are the vocabulary's, through the reader). */
const ROLE_TAKES: Readonly<Record<AnnotationRole, string>> = {
  scaffold_biosynthesis: 'Builds the core scaffold: core enzymes and RiPP precursors.',
  tailoring: 'Modifies the scaffold.',
  precursor_biosynthesis: 'Makes a building block the scaffold enzyme uses.',
  activation_processing: 'Activates an enzyme or processes a precursor.',
  transport: 'Moves the product or an intermediate. Needs a transport vote (TCDB, ConTP or a Pfam transporter family) and a transmembrane segment; a topology no source assessed keeps the role, flagged.',
  regulation: 'A transcription-factor call or a known-regulator match.',
  resistance_immunity: 'Comes only from a confirmed E1 reference whose own role is resistance; no duplication, co-location or resistance-profile signal gives it.',
  other_enzymatic: 'An enzymatic class with no biosynthetic role above.',
  starship_machinery: 'A gene of one of the six starfish families on a Starship sequence.',
  te_derived: 'A transposable-element-derived gene.',
  housekeeping_likely: 'A primary-metabolism gene at the edge of a BGC.',
  unknown_conserved: 'Has a family or orthology assignment but no class that gives a role.',
  unknown: 'No informative evidence (E5).',
};

/** The six statements about what the pipeline never claims; each is a rule of docs/features_and_rules.md. */
const NEVER_CLAIMS: ReadonlyArray<{ title: string; text: string }> = [
  {
    title: 'Similarity is not identification',
    text: 'A match to a reference cluster is a statement about gene content and gene order. It names a BGC only under the rules that make a hit eligible, and every view says matches, analogue or related.',
  },
  {
    title: 'No match is not novelty',
    text: 'FunSuite makes no novelty claim. A cluster with no reference match is reported so only when the search ran; a cluster that was not searched has no statement.',
  },
  {
    title: 'A predicted structure is a prediction',
    text: 'Only a collinear NRPS that passes every gate is assembled. A fragment is shown and never scored, and where a curated structure applies the prediction is kept as a benchmark.',
  },
  {
    title: "Virulence and resistance sit beside a gene's role",
    text: 'They never set a role, protein class, EC number or evidence level, and no computed signal gives the role resistance / immunity.',
  },
  {
    title: 'Not assessed is not negative',
    text: 'A value that could not be computed is null with a reason, never 0 or "none found". A tool that did not run is told apart from a tool that found nothing.',
  },
  {
    title: 'A label is not a function',
    text: "A phenotype, a pathway membership or a localisation does not transfer a reaction, an EC number or a name. A protein name in the input is an identity label, never evidence.",
  },
];

export const AboutPage: React.FC<{ navigate?: (route: string) => void }> = () => {
  const [searchQuery, setSearchQuery] = useState('');
  const [categoryFilter, setCategoryFilter] = useState<StepId | 'ALL'>('ALL');

  // Every DOI below was resolved against the Crossref API; the citation string is the author-year of the record the DOI
  // returns. The same list, with the reference of every tool, is docs/tools.md.
  const TOOLS_DATA: ToolSpec[] = [
    // GENE PREDICTION TOOLS (opt-in)
    {
      name: 'geneML',
      step: GENE_PREDICTION,
      category: 'Ab Initio Gene Prediction',
      methodology: 'Neural gene finder on TensorFlow',
      role: 'One of the five predictors: proposes candidate gene models for the one guarded sequence, one process per sequence.',
      status: 'wrapped',
      statusNote: 'Upstream geneml as its own process, in its own environment (GPL-3.0-only).',
      citation: 'Vader et al. (2026) bioRxiv preprint',
      doi: '10.64898/2026.05.18.725946',
      version: '1.3.2',
      limit: null,
    },
    {
      name: 'Tiberius',
      step: GENE_PREDICTION,
      category: 'Ab Initio Gene Prediction',
      methodology: 'Deep-learning gene finder on TensorFlow',
      role: 'Proposes candidate gene models on the fungal weights; always run on the weights funsuite setup installs, never on a download made during a run.',
      status: 'wrapped',
      statusNote: 'Upstream tiberius.main as its own process (MIT). The weights state no licence, so they are downloaded at setup and never shipped.',
      citation: 'Gabriel et al. (2024) Bioinformatics',
      doi: '10.1093/bioinformatics/btae685',
      version: 'v2.0.9',
      limit: null,
    },
    {
      name: 'Vipsania',
      step: GENE_PREDICTION,
      category: 'Ab Initio Gene Prediction',
      methodology: 'Deep-learning gene finder on TensorFlow',
      role: 'Proposes candidate gene models on the model of the clade Fungi.',
      status: 'wrapped',
      statusNote: 'Upstream vipsania annotate as its own process (MIT). The weights state no licence, so they are downloaded at setup and never shipped.',
      citation: 'Krieg et al. (2026) bioRxiv preprint',
      doi: '10.64898/2026.08.26.747235',
      version: '1.1.0',
      limit: null,
    },
    {
      name: 'Helixer',
      step: GENE_PREDICTION,
      category: 'Ab Initio Gene Prediction',
      methodology: 'Deep-learning gene finder on TensorFlow, with a post-processing program',
      role: 'Proposes candidate gene models on the fungal model of Zenodo record 10836346 (CC BY 4.0).',
      status: 'wrapped',
      statusNote: 'Upstream Helixer.py and helixer_post_bin as their own processes (GPL-3.0).',
      citation: 'Holst et al. (2025) Nat. Methods',
      doi: '10.1038/s41592-025-02939-1',
      version: 'v0.3.7 with HelixerPost v0.3.0',
      limit: null,
    },
    {
      name: 'ANNEVO',
      step: GENE_PREDICTION,
      category: 'Ab Initio Gene Prediction',
      methodology: 'Evolution-aware deep-learning gene finder on PyTorch',
      role: 'Proposes candidate gene models on its fungal model.',
      status: 'wrapped',
      statusNote: 'Upstream annotation.py as its own process. Installed by default after a printed notice; funsuite setup --skip annevo opts out, and the combined strategies then leave it out without a failure.',
      citation: 'Zhang et al. (2026) Nat. Methods',
      doi: '10.1038/s41592-026-03036-7',
      version: 'v2.3.2',
      limit: 'Non-commercial licence: academic institutions and non-profit organisations, non-commercial research.',
    },
    {
      name: 'MetaEuk',
      step: GENE_PREDICTION,
      category: 'Protein Evidence',
      methodology: 'Exon-aware protein search against the OrthoDB v13.0 Pezizomycotina partition and a light set (Swiss-Prot Fungi and the Ascomycota proteins of MIBiG 5.0rc1)',
      role: 'Aligns reference proteins to the sequence. Evidence only: it writes no gene.',
      status: 'wrapped',
      statusNote: 'Upstream metaeuk modules as its own process (GPL-3.0), against the database funsuite setup builds.',
      citation: 'Levy Karin et al. (2020) Microbiome',
      doi: '10.1186/s40168-020-00808-x',
      version: '7-bba0d80',
      limit: null,
    },
    {
      name: 'miniprot',
      step: GENE_PREDICTION,
      category: 'Protein Evidence',
      methodology: 'Spliced protein-to-genome alignment',
      role: 'Aligns the evidence proteins; an alignment is intact without a frameshift or an in-frame stop. Sites of a called lesion flag a model and never drop one. Evidence only: it writes no gene.',
      status: 'wrapped',
      statusNote: 'Upstream miniprot as its own process (MIT).',
      citation: 'Li (2023) Bioinformatics',
      doi: '10.1093/bioinformatics/btad014',
      version: '0.18',
      limit: null,
    },
    {
      name: 'TSEBRA',
      step: GENE_PREDICTION,
      category: 'Gene Model Combination',
      methodology: 'Transcript selector guided by the protein-alignment hints',
      role: 'Chooses among the predictors’ intact models (the default strategy, combined).',
      status: 'wrapped',
      statusNote: 'Upstream tsebra.py as its own process (Artistic-2.0).',
      citation: 'Gabriel et al. (2021) BMC Bioinformatics',
      doi: '10.1186/s12859-021-04482-0',
      version: '1.1.2.5',
      limit: null,
    },
    {
      name: 'EVidenceModeler',
      step: GENE_PREDICTION,
      category: 'Gene Model Combination',
      methodology: 'Weighted evidence consensus',
      role: 'The alternative to TSEBRA (strategy combined_evm).',
      status: 'wrapped',
      statusNote: 'Upstream EvmUtils programs as their own processes (BSD-3-Clause); the command list runs with xargs.',
      citation: 'Haas et al. (2008) Genome Biol.',
      doi: '10.1186/gb-2008-9-1-r7',
      version: '2.1.0',
      limit: null,
    },
    {
      name: 'minimap2 with GenomeTools',
      step: GENE_PREDICTION,
      category: 'Host Genome Models',
      methodology: 'Whole-sequence alignment to the host assembly, then gt gff3validator on the lifted models',
      role: 'Places the sequence on the assembly of its host and lifts the host’s gene models, only when the host is of the same species and strain. The host’s models are fetched from NCBI while the step runs (cached, recorded; --offline makes no request): the one place a step uses the network.',
      status: 'wrapped',
      statusNote: 'Upstream minimap2 and gt as their own processes.',
      citation: 'Li (2018) Bioinformatics',
      doi: '10.1093/bioinformatics/bty191',
      version: '2.31 and 1.6.6',
      limit: null,
    },
    {
      name: 'Intact-model gate and host curation (Gene Prediction)',
      step: GENE_PREDICTION,
      category: 'Gene Model Curation',
      methodology: 'Rules over the candidate models: ATG start, in-frame stop, no internal stop, introns of at least 20 nt that are GT-AG, GC-AG or AT-AC',
      role: 'Keeps only intact models, one representative transcript per gene, and lists every rejection with the first rule broken. Where the host’s annotation disagrees with the predictions, the protein evidence decides.',
      status: 'heuristic',
      statusNote: 'FunSuite code; every kept model records its support and its flags.',
      citation: null,
      doi: null,
      version: null,
      limit: null,
    },

    // BGC MINING TOOLS
    {
      name: 'antiSMASH 8',
      step: BGC_MINING,
      category: 'BGC Identification',
      methodology: 'Profile HMMs, Rule Engine & ClusterBlast',
      role: 'Primary rule-based BGC identification with fungal taxon settings, Pfam/NRPS-PKS domain annotation and KnownClusterBlast similarity.',
      status: 'wrapped',
      statusNote: 'Upstream antiSMASH 8 CLI runs in its own environment, profile full (10 of its 13 analysis toggles; the three bacterial-only ones are left out) with CASSIS. Mandatory.',
      citation: 'Blin et al. (2025) Nucleic Acids Res.',
      doi: '10.1093/nar/gkaf334',
      version: '8.0.4',
      limit: null,
    },
    {
      name: 'f-BGM',
      step: BGC_MINING,
      category: 'BGC Identification',
      methodology: 'Fungal Deep Learning (f-DLC & f-ESM2)',
      role: 'Deep-learning classifier trained on fungal genomes to capture atypical or non-canonical BGCs.',
      status: 'wrapped',
      statusNote: 'Upstream f-bgm.py runs on the Figshare models fetched at setup. Optional. "No BGC identified" is an answer, not a failure; on a Gene Prediction input a call no other detector supports and that holds no core enzyme is kept as evidence and is not made a BGC.',
      citation: 'Zhou et al. (2025) bioRxiv preprint',
      doi: '10.1101/2025.07.08.662937',
      version: null,
      limit: null,
    },
    {
      name: 'CoreFinder (BGC-Finder)',
      step: BGC_MINING,
      category: 'Core Enzyme Classification',
      methodology: 'ESM-2 + RoBERTa Transformer Token Classifier',
      role: 'Gene labels (core, tailoring, other) and a product class, after consolidation. Its class replaces Other only when it labelled a gene of the BGC biosynthetic. For a BGC no detector called, its answer is evidence only.',
      status: 'wrapped',
      statusNote: 'Upstream source and Hugging Face weights; off by default (--run-corefinder). With a Gene Prediction input it always runs, over each whole sequence.',
      citation: 'Kang et al. (2025) bioRxiv preprint',
      doi: '10.1101/2025.04.29.651206',
      version: null,
      limit: null,
    },
    {
      name: 'FunBGCeX',
      step: BGC_MINING,
      category: 'BGC Identification',
      methodology: 'Curated FunBGCs Database, Profile HMMs & DIAMOND',
      role: 'Extracts fungal BGCs, including clusters whose core enzymes lack detectable Pfam domains, against the curated FunBGCs database.',
      status: 'wrapped',
      statusNote: 'Upstream funbgcex package runs in its own environment.',
      citation: 'Tang & Matsuda (2024) Nat. Commun.',
      doi: '10.1038/s41467-024-48771-7',
      version: '1.0.1',
      limit: null,
    },
    {
      name: 'icsbgc (Fungal_ICSBGCs)',
      step: BGC_MINING,
      category: 'BGC Identification',
      methodology: 'PF05141 anchor-gene scan (pyhmmer) + upstream cassis.pl per anchor (MEME/FIMO)',
      role: "Isocyanide synthase (PF05141) clusters, which antiSMASH detects only as an ICS-TauD fusion or an ICS beside NRPS domains: the scan finds every ICS anchor gene and cassis.pl delimits the cluster around it with the Fungal_ICSBGCs cut-offs, unless antiSMASH's own CASSIS already delimited it.",
      status: 'wrapped',
      statusNote: "The first three steps of the upstream workflow: PF05141 scan, one cassis.pl run per anchor, borders from the first row of its prediction table (boundary_method: upstream:cassis@<commit>); an anchor that is an antiSMASH core gene of a CASSIS run keeps antiSMASH's borders instead (upstream:antismash-cassis@<version>, a recorded deviation). Its fourth step (BiG-SCAPE --anchorfile) is not wired; --skip-cassis keeps anchor-only loci (not_computed).",
      citation: 'Nickles et al. (2023) Nucleic Acids Res.',
      doi: '10.1093/nar/gkad573',
      version: null,
      limit: null,
    },
    {
      name: 'CASSIS & SMIPS',
      step: BGC_MINING,
      category: 'Border Delimitation',
      methodology: 'Promoter-motif islands (MEME/FIMO) around anchor genes; anchor enzymes from InterProScan domains',
      role: 'CASSIS delimits fungal BGC borders from shared promoter motifs around the anchor genes you give; SMIPS calls the anchor-enzyme type of the BGC genes.',
      status: 'wrapped',
      statusNote: "CASSIS: the upstream cassis.pl runs once per anchor gene you give (the launcher's box), and not on an antiSMASH core gene whose borders antiSMASH's own CASSIS already delimited; consolidation reads the cluster it reports into cassis_boundaries and a CASSIS evidence record. SMIPS: the upstream smips.pl is no BGC Mining tool: BGC Annotate runs it on the InterProScan run of the BGC proteins, and its anchor calls are evidence of the BGC genes (it adds no BGC).",
      citation: 'Wolf et al. (2016) Bioinformatics',
      doi: '10.1093/bioinformatics/btv713',
      version: null,
      limit: 'MEME Suite 4.11.2 (used by CASSIS): educational, research and non-profit use without fee.',
    },
    {
      name: 'MEME Suite',
      step: BGC_MINING,
      category: 'Border Delimitation',
      methodology: 'Motif discovery (meme) and motif scanning (fimo)',
      role: 'The one MEME of every CASSIS run: cassis.pl, and antiSMASH’s own CASSIS through --executable-paths.',
      status: 'wrapped',
      statusNote: 'Upstream meme and fimo in a helper environment; the pre-flight refuses any other version.',
      citation: 'Bailey et al. (2015) Nucleic Acids Res.',
      doi: '10.1093/nar/gkv416',
      version: '4.11.2',
      limit: 'Educational, research and non-profit use only.',
    },
    {
      name: 'Starfish',
      step: BGC_MINING,
      category: 'Mobilome',
      methodology: 'starfish Gene Finder (annotate → consolidate → sketch) + captain-family hmmsearch against YRsuperfams.p1-512.hmm',
      role: 'Finds and classifies Starship captains (tyrosine-recombinase genes) in one sequence or genome, with their sketch neighbourhoods. Element boundaries need other genomes and are not computed.',
      status: 'wrapped',
      statusNote: 'Upstream starfish 1.1.0 (the linux-64 package; on macOS its recipe replayed) runs through subprocess from its helper env. In Gene Prediction it always runs, on six families, and BGC Mining then skips it; on a whole genome here it is optional and its calls are candidate captains. Each BGC’s distance to a captain is a FunSuite heuristic (funsuite-heuristic:captain-proximity), never a Starship link.',
      citation: 'Gluck-Thaler & Vogan (2024) Nucleic Acids Res.',
      doi: '10.1093/nar/gkae327',
      version: '1.1.0',
      limit: null,
    },
    {
      name: 'MIBiG DIAMOND search',
      step: BGC_MINING,
      category: 'Homology Scoring',
      methodology: "DIAMOND search against the MIBiG 5.0rc1 (a pre-release) KnownClusterBlast database, ranked with antiSMASH 8.0.4's KnownClusterBlast scoring (upstream:antismash-kcb-algorithm@8.0.4)",
      role: 'Ranks MIBiG reference clusters for every candidate BGC whose own tool gave no MIBiG hit (antiSMASH regions keep antiSMASH’s own KnownClusterBlast hit), before consolidation. A hit names the BGC only when four checks pass: the size of the reference, a core gene among the pairs, the coverage of the BGC’s core extent and the one-to-one similarity.',
      status: 'wrapped',
      statusNote: "Real DIAMOND blastp with antiSMASH's search options. The scoring (hits, core genes, synteny, similarity) is antiSMASH's KnownClusterBlast code ported line by line, not run from antiSMASH; it reproduces antiSMASH's own ranking on all 44 regions of A. fumigatus Af293.",
      citation: 'Blin et al. (2025) Nucleic Acids Res.',
      doi: '10.1093/nar/gkaf334',
      version: null,
      limit: null,
    },
    {
      name: 'BiG-SCAPE 2',
      step: BGC_MINING,
      category: 'GCF Clustering',
      methodology: 'Biosynthetic Gene Similarity Distance Networks',
      role: "Calculates pairwise distances across BGC domain architectures and compares them with the MIBiG 4.0 entries: a single genome reports each BGC's MIBiG reference family, and Gene Cluster Families (GCFs) are reserved for a run of two or more genomes.",
      status: 'wrapped',
      statusNote: 'Upstream bigscape CLI runs in its own environment with fixed seeds. It is never run on a Gene Prediction input.',
      citation: 'Navarro-Muñoz et al. (2020) Nat. Chem. Biol.',
      doi: '10.1038/s41589-019-0400-9',
      version: '2.0.3',
      limit: null,
    },
    {
      name: 'FunSuite Consensus Merger',
      step: BGC_MINING,
      category: 'Consolidation',
      methodology: 'Interval sweep over overlapping tool predictions',
      role: 'Merges overlapping candidate loci into consensus BGCs, gives each a core extent, splits a BGC that holds independent anchors, and assigns an evidence tier from the detector types behind its core genes; recorded as funsuite-heuristic:consensus-sweep and funsuite-heuristic:evidence-tier.',
      status: 'heuristic',
      statusNote: 'In-house code; not an external tool.',
      citation: null,
      doi: null,
      version: null,
      limit: null,
    },

    // BGC ANNOTATE TOOLS: domains, signals and topology
    {
      name: 'InterProScan 6 (annotator interproscan_ingest)',
      step: BGC_ANNOTATE,
      category: 'Domains & Families',
      methodology: 'Every installed member (CATH-Gene3D, CDD, Pfam, PANTHER, PIRSF, SUPERFAMILY and more) with GO terms and pathways, on the proteins of the consolidated BGCs only',
      role: 'Domains, families, sites, GO terms and pathways, and the transmembrane topology of DeepTMHMM2 (on by default; the launcher’s box leaves it out). The signal peptides and topologies of the licensed tools below come through the same run.',
      status: 'wrapped',
      statusNote: 'Upstream pipeline run by Nextflow in containers (Docker, Podman or Apptainer), or natively on Linux x86-64; SMIPS reads the same run. A GO term is checked against the Gene Ontology release 2026-08-05.',
      citation: 'Blum et al. (2026) Bioinformatics Advances',
      doi: '10.1093/bioadv/vbag141',
      version: '6.0.3.0',
      limit: 'The members keep their own terms: PROSITE is CC BY-NC-ND 4.0, SMART is free to academics only, DeepTMHMM2 is free for academic use.',
    },
    {
      name: 'SignalP 6 (tool id signalp6)',
      step: BGC_ANNOTATE,
      category: 'Secretion',
      methodology: 'Signal-peptide prediction, run as an InterProScan member',
      role: 'Signal peptides, the first half of the classical-secretion class. A hint (E4) that sets no role and no level.',
      status: 'wrapped',
      statusNote: 'Licensed and optional: installed from your own copy only if you choose it at funsuite setup; never shipped or downloaded. Without it every other tool still runs.',
      citation: 'Teufel et al. (2022) Nat. Biotechnol.',
      doi: '10.1038/s41587-021-01156-3',
      version: '6.0, fast model',
      limit: 'DTU Health Tech academic licence.',
    },
    {
      name: 'Phobius (tool id phobius)',
      step: BGC_ANNOTATE,
      category: 'Topology',
      methodology: 'Joint prediction of transmembrane helices and signal peptides, run as an InterProScan member',
      role: 'The second source of transmembrane segments: a protein DeepTMHMM2 gave no full-length topology takes Phobius’s count, else its count is not assessed, never 0.',
      status: 'wrapped',
      statusNote: 'Licensed and optional: installed from your own copy only if you choose it at funsuite setup; never shipped or downloaded.',
      citation: 'Käll et al. (2004) J. Mol. Biol.',
      doi: '10.1016/j.jmb.2004.03.016',
      version: '1.01',
      limit: 'Academic licence (Stockholm University), for private study, education or non-profit research.',
    },
    {
      name: 'DeepLoc 2.1 (tool id deeploc2)',
      step: BGC_ANNOTATE,
      category: 'Localization',
      methodology: 'ESM-1b embeddings and a neural classifier of subcellular location',
      role: 'Where a protein goes, one row for each location called; a call from under half of the protein is marked partial. It says where a protein goes, never what it does.',
      status: 'wrapped',
      statusNote: 'Licensed and optional: installed from your own copy only if you choose it at funsuite setup; run by a local driver with no network. The Accurate model is refused.',
      citation: 'Ødum et al. (2024) Nucleic Acids Res.',
      doi: '10.1093/nar/gkae237',
      version: '2.1, Fast model',
      limit: 'DTU Health Tech academic licence.',
    },
    {
      name: 'TargetP 2.0 (tool id targetp)',
      step: BGC_ANNOTATE,
      category: 'Secretion',
      methodology: 'targetp -org non-pl on the BGC proteins, run by the localization annotator as its own process',
      role: 'Calls a signal peptide (SP) beside SignalP 6: the secretion class reads both, and the class gates the strength of an effector-specific family, never its existence.',
      status: 'wrapped',
      statusNote: 'Licensed and optional: DTU Health Tech\'s academic licence, installed from your own copy only if you choose it at funsuite setup; never shipped or downloaded. Without it every other tool still runs. Its Linux build runs natively on Linux x86-64 and, on macOS, in a pinned container with the network off.',
      citation: 'Almagro Armenteros et al. (2019) Life Sci. Alliance',
      doi: '10.26508/lsa.201900429',
      version: '2.0',
      limit: 'DTU Health Tech academic licence.',
    },
    {
      name: 'Transcription factors (annotator transcription_factors)',
      step: BGC_ANNOTATE,
      category: 'Regulation',
      methodology: 'Rules over the InterProScan matches of a curated list of DNA-binding and regulator domains, and a DIAMOND search against 60 known fungal regulators',
      role: 'A transcription-factor call or a known-ortholog match gives the role regulation; a known-ortholog match is E3, never E2.',
      status: 'heuristic',
      statusNote: 'Rules are FunSuite code (funsuite-heuristic:tf-domain-list, tf-candidate); the known-regulator search is upstream DIAMOND, unchanged. The domain list is data, proposed for the PI to review.',
      citation: 'Shelest (2017) Front. Genet.',
      doi: '10.3389/fgene.2017.00053',
      version: null,
      limit: null,
    },

    // BGC ANNOTATE TOOLS: references, orthology and families
    {
      name: 'Characterized references (annotator reference_homology)',
      step: BGC_ANNOTATE,
      category: 'Characterized References',
      methodology: 'DIAMOND blastp against four reference databases: MIBiG 5.0rc1 (a pre-release; fungal entries), MITE 1.32, Swiss-Prot Fungi 2026_03 and FunBGCs',
      role: 'One row for each hit to a protein with a known function, with the reference’s evidence; a hit to a reference with experimental evidence at the set identity and coverage is an E1 candidate. From the same rows it derives the similarity of each BGC to every fungal MIBiG and FunBGCs entry.',
      status: 'wrapped',
      statusNote: 'Upstream DIAMOND in funsuite-mibig-blast against databases built at setup. A reaction class, an EC number and a product name transfer only from a shown activity; each hit records the taxon relation of its reference to the genome.',
      citation: 'Buchfink et al. (2021) Nat. Methods',
      doi: '10.1038/s41592-021-01101-x',
      version: 'DIAMOND 2.2.8',
      limit: null,
    },
    {
      name: 'eggNOG-mapper (annotator eggnog_mapper)',
      step: BGC_ANNOTATE,
      category: 'Orthology',
      methodology: 'emapper.py with DIAMOND against the Fungi-only protein database derived at setup from eggNOG 7',
      role: 'Orthologous groups, KEGG orthologs, COG categories, GO terms, EC numbers and CAZy families, all E3. Function eggNOG would transfer from a non-fungal ortholog is not found.',
      status: 'wrapped',
      statusNote: 'Upstream emapper.py as its own process. A pre-release by upstream’s own word, labelled so wherever it is recorded. Opt-in sensitive search: the launcher’s box or --eggnog-sensitive.',
      citation: 'Cantalapiedra et al. (2021) Mol. Biol. Evol.',
      doi: '10.1093/molbev/msab293',
      version: '3.0.0-beta6 (pre-release), eggNOG 7',
      limit: 'The eggNOG 7 data state no licence; never shipped or redistributed.',
    },
    {
      name: 'KofamScan (annotator kofamscan)',
      step: BGC_ANNOTATE,
      category: 'Orthology',
      methodology: 'exec_annotation of every KOfam profile (HMMER 3.4) at each KO’s own score threshold',
      role: 'A hit above its KO’s threshold is a KEGG ortholog (E3); every other hit is a candidate that informs no level. Only a KO KofamScan supports moves a role.',
      status: 'wrapped',
      statusNote: 'Upstream exec_annotation as its own process (MIT).',
      citation: 'Aramaki et al. (2020) Bioinformatics',
      doi: '10.1093/bioinformatics/btz859',
      version: '1.3.0, KOfam release 2026-09-01',
      limit: 'The KOfam files are KEGG data: commercial users need KEGG’s authorisation.',
    },
    {
      name: 'run_dbcan (annotator dbcan)',
      step: BGC_ANNOTATE,
      category: 'CAZymes',
      methodology: 'Three methods (CAZy DIAMOND, dbCAN HMM, dbCAN-sub HMM) on the BGC proteins',
      role: 'A CAZy family when at least two of the three methods name it (dbCAN’s own recommendation), and a subfamily with its substrates; a family only one method names is an E4 candidate.',
      status: 'wrapped',
      statusNote: 'Upstream run_dbcan as its own process. The databases state no licence and are never redistributed.',
      citation: 'Zheng et al. (2023) Nucleic Acids Res.',
      doi: '10.1093/nar/gkad328',
      version: '5.2.9, database db_v5-2-9_5-5-2026',
      limit: null,
    },
    {
      name: 'CUPP (annotator cupp)',
      step: BGC_ANNOTATE,
      category: 'CAZymes',
      methodology: 'Conserved unique peptide patterns against the CAZy library',
      role: 'A CUPP group, family and subfamily as evidence of the gene (E3); its family is one vote of the CAZy consensus. Off by default.',
      status: 'wrapped',
      statusNote: 'Opt-in: the launcher’s box or --cupp. The authors’ prebuilt cupp binary (x86-64; under Rosetta 2 on Apple silicon), about 11 GB of memory while it runs.',
      citation: 'Barrett & Lange (2019) Biotechnol. Biofuels',
      doi: '10.1186/s13068-019-1436-5',
      version: '4.0.0, 2023.1 library',
      limit: null,
    },
    {
      name: 'MEROPS (annotator merops)',
      step: BGC_ANNOTATE,
      category: 'Peptidases',
      methodology: 'DIAMOND blastp against the peptidase and inhibitor units of MEROPS (5,098 units of 365 families)',
      role: 'The peptidase family, clan and catalytic type of the best hit (E3); a hit covering under half of its unit counts at most E4 and names no class, and a non-peptidase homologue or an inhibitor gives no peptidase class.',
      status: 'wrapped',
      statusNote: 'Upstream DIAMOND in funsuite-mibig-blast against a database built at setup.',
      citation: 'Rawlings et al. (2018) Nucleic Acids Res.',
      doi: '10.1093/nar/gkx1134',
      version: '12.5',
      limit: 'GNU Library General Public License; flagged for the public-release licence review.',
    },
    {
      name: 'TCDB (annotator tcdb)',
      step: BGC_ANNOTATE,
      category: 'Transporters',
      methodology: 'DIAMOND blastp against the 24,279 proteins of the Transporter Classification Database',
      role: 'A TC family and subfamily (E3) and the substrates of the best hit (E4). A row votes for the role transport only for the solute-transport subclasses; the role also needs a transmembrane segment.',
      status: 'wrapped',
      statusNote: 'Upstream DIAMOND in funsuite-mibig-blast. TCDB has no numbered release, so its files are pinned by size and sha256 with that date.',
      citation: 'Saier et al. (2021) Nucleic Acids Res.',
      doi: '10.1093/nar/gkaa1004',
      version: 'as of 2026-11-04',
      limit: 'The text of TCDB is under CC BY-SA 3.0 and the GNU FDL; flagged for the public-release licence review.',
    },
    {
      name: 'ConTP 1.0.0 (annotator contp)',
      step: BGC_ANNOTATE,
      category: 'Transporter Prediction',
      methodology: 'ESM-2 650M embedding of each BGC protein and ConTP\'s own released model: the nearest of 1,064 TC prototypes and the substrates of its class, run locally on the Apple GPU, CUDA or the CPU',
      role: 'A vote, beside a TCDB call and a Pfam transporter family, for the role transport of a gene that already has a transport class or reference. It has no "not a transporter" output, so a protein is called only within a set distance of its prototype; it sets no role and no evidence level alone.',
      status: 'wrapped',
      statusNote: 'Upstream ConTP v1.0.0 (its own model code and released checkpoints) in its own environment; downloaded by funsuite setup after a printed notice, never shipped. Under the ConTP Research and Non-Commercial License: research, teaching and internal evaluation are permitted, commercial use is not without the authors\' authorisation. On by default; the launcher\'s box "Vote for transporters with ConTP" leaves it out.',
      citation: 'Feng et al. (2026) Commun. Biol.',
      doi: '10.1038/s42003-026-11044-8',
      version: '1.0.0',
      limit: 'Non-commercial research licence.',
    },
    {
      name: 'Catalytic integrity (annotator catalytic_integrity)',
      step: BGC_ANNOTATE,
      category: 'Integrity',
      methodology: 'Cited residue rules on HMMER’s hmmalign (pyhmmer) of the Pfam domains of the InterProScan run; antiSMASH’s active-site finder for KS, AT, ACP and TE domains',
      role: 'Whether the catalytic sites of a domain are intact: competent, degraded, truncated model, not assessed or not applicable. A degraded domain blocks E1; E2 needs competent.',
      status: 'heuristic',
      statusNote: 'The rules are FunSuite data, each with its reference (M-CSA and UniProt features); the alignment is HMMER’s own.',
      citation: 'Eddy (2011) PLoS Comput. Biol.',
      doi: '10.1371/journal.pcbi.1002195',
      version: null,
      limit: null,
    },
    {
      name: 'P450 groups (annotator p450)',
      step: BGC_ANNOTATE,
      category: 'Cytochrome P450',
      methodology: 'PANTHER family from InterProScan; MMseqs2 clusters at 40 % and 55 % identity; reference rules for CYP51 / CYP61',
      role: 'A P450’s clade, project group, housekeeping class (CYP51 / CYP61, or a self-resistance CYP51 of the cluster) and fusion to a reductase or peroxidase domain. It names no CYP and claims no reaction.',
      status: 'wrapped',
      statusNote: 'Upstream MMseqs2 as its own process; the grouping and housekeeping rules are FunSuite code.',
      citation: 'Steinegger & Söding (2017) Nat. Biotechnol.',
      doi: '10.1038/nbt.3988',
      version: 'MMseqs2 18.8cc5c',
      limit: null,
    },
    {
      name: 'HIT-EC (annotator ec_predictor_hitec)',
      step: BGC_ANNOTATE,
      category: 'EC Prediction',
      methodology: 'Deep-learning model on the sequence alone; one sigmoid for each EC class at the four levels of the hierarchy',
      role: 'A machine-learning EC prediction (E4) that only votes: a gene keeps an EC number only where at least two independent method families agree.',
      status: 'wrapped',
      statusNote: 'Upstream model with the released checkpoint (445 MB), on the CPU, in its own environment. On by default; the launcher’s box leaves it out.',
      citation: 'Dumontet et al. (2026) Nat. Commun.',
      doi: '10.1038/s41467-026-68727-3',
      version: '2.0.0',
      limit: null,
    },
    {
      name: 'EC consensus and ENZYME checks (policy P17)',
      step: BGC_ANNOTATE,
      category: 'EC Numbers',
      methodology: 'An EC is kept when two independent method families support it: orthology (eggNOG-mapper, KofamScan), the best Swiss-Prot Fungi hit cut to the depth its taxon relation allows, HIT-EC, and the CAZy families',
      role: 'Every other proposed EC stays a vote. An accepted EC is rejected when no class the gene reaches at E3 or stronger fits its prefix, when a catalytic domain of that class is degraded, or when ENZYME lists it as deleted or transferred.',
      status: 'heuristic',
      statusNote: 'FunSuite rule over the pinned ExPASy ENZYME release (no tool runs); provisional until calibrated on held-out genomes.',
      citation: 'Bairoch (2000) Nucleic Acids Res.',
      doi: '10.1093/nar/28.1.304',
      version: 'ENZYME release 04-Nov-2026',
      limit: null,
    },
    {
      name: 'Curated match (annotator curated_match)',
      step: BGC_ANNOTATE,
      category: 'Curated References',
      methodology: 'A rule over the entry-similarity rows of MIBiG 5.0rc1 (a pre-release) and FunBGCs and the KnownClusterBlast hit rows; the taxon relation is read by NCBI taxon id',
      role: 'Labels the match of a BGC to each curated record S1 (same cluster), S2 (orthologous cluster, an analogue, not claimed identical), S3 (related, partial) or S4 (weak), and stores what the entries curate: compounds, modules, gene functions and references. S3 and S4 propagate names and classes only. There is no novelty claim.',
      status: 'heuristic',
      statusNote: 'FunSuite rule (funsuite-heuristic:curated-match); no tool and no search of its own. Every threshold is provisional until measured under leave-own-species-out.',
      citation: null,
      doi: null,
      version: null,
      limit: null,
    },
    {
      name: 'Product names (policy P18)',
      step: BGC_ANNOTATE,
      category: 'Naming',
      methodology: 'A ladder: Starship component, enzyme name of the accepted EC, curated name of a syntenic ortholog, core architecture, confirmed Swiss-Prot reference, family, KO definition, InterPro name',
      role: 'A gene keeps the input’s product when the input annotated it informatively; otherwise the first rung that yields a clean name; a gene no rung names has no predicted name. No role, class, level, flag or conflict reads a name.',
      status: 'heuristic',
      statusNote: 'FunSuite rule over data tables that are not yet reviewed by the PI.',
      citation: null,
      doi: null,
      version: null,
      limit: null,
    },

    // BGC ANNOTATE TOOLS: the virulence axis (docs/bgc_annotate.md, the virulence section)
    {
      name: 'PHI-base 4.19 (annotator phibase)',
      step: BGC_ANNOTATE,
      category: 'Virulence Phenotypes',
      methodology: 'DIAMOND blastp (ultra-sensitive) of each BGC protein against the PHI-base 4.19 proteins, kept in a plant-host and an animal-host partition; the host context you declare chooses the partitions',
      role: 'A hit transfers the virulence phenotype of a mutant in a stated pathogen and host (reduced virulence, loss of pathogenicity, increased virulence, effector, tested negative), never a function. A tested negative is evidence against. Recorded beside the role: it sets no role and no level.',
      status: 'wrapped',
      statusNote: 'Upstream DIAMOND runs in funsuite-mibig-blast against the pinned PHI-base release, downloaded by funsuite setup; the levels (E2 to E4, never E1) follow floors measured on the proteins of PHI-base itself, by host track, phenotype class and relation of the pathogens; the levels are FunSuite rules, not a PHI-base assertion.',
      citation: 'Urban et al. (2025) Nucleic Acids Res.',
      doi: '10.1093/nar/gkae1084',
      version: '4.19',
      limit: null,
    },
    {
      name: 'Virulence families (annotator virulence_families)',
      step: BGC_ANNOTATE,
      category: 'Virulence Families',
      methodology: 'Curated lookup of effector- and virulence-associated Pfam, InterPro and MEROPS families over the domain and peptidase rows the same run already holds; no search of its own',
      role: "Says a protein carries a family curated as effector-specific, virulence-associated or context-only, with the family's host track. The role of the family is a property of its entry, not a function of the protein. Recorded beside the role.",
      status: 'heuristic',
      statusNote: 'FunSuite code over a curated table (funsuite-heuristic) with a primary reference and DOI for each of its entries, in the resource file; it runs no tool and downloads nothing. The table is proposed, for the PI to review.',
      citation: null,
      doi: null,
      version: null,
      limit: null,
    },
    {
      name: 'EffectorP 3.0',
      step: BGC_ANNOTATE,
      category: 'Effector Prediction',
      methodology: 'Machine-learning prediction of apoplastic and cytoplasmic effectors among fungal and oomycete secretomes; plant-pathogen trained',
      role: 'Plant track only (host context plant or both), capped at E4, with its level raised only to a measured constant. A prediction never sets a role.',
      status: 'wrapped',
      statusNote: 'EffectorP 3.0 and WEKA 3.8.4 in their own environment, run on every BGC protein when you declare a plant host; under an animal or undeclared host it is not requested.',
      citation: 'Sperschneider & Dodds (2022) Mol. Plant-Microbe Interact.',
      doi: '10.1094/MPMI-08-21-0201-R',
      version: '3.0 with WEKA 3.8.4',
      limit: "GPL-3.0 with CSIRO's warranty terms; WEKA is GPL.",
    },
    {
      name: 'FunVFPred',
      step: BGC_ANNOTATE,
      category: 'Virulence Prediction',
      methodology: 'UniRep embeddings and a random forest trained on virulence factors of Candida species',
      role: 'Animal track (host context animal or both), at E5 until calibrated locally. It is the one predictor aimed at that track and was trained on Candida, not on Pezizomycotina. A prediction never sets a role.',
      status: 'wrapped',
      statusNote: 'FunVFPred in its own PyTorch environment, run on every BGC protein when you declare an animal or both host; under a plant or undeclared host it is not requested. FunSuite retrains the forest at setup from the authors’ MIT-licensed training matrix, because the authors’ trained file states no licence.',
      citation: 'Kaur et al. (2026) iScience',
      doi: '10.1016/j.isci.2026.117217',
      version: 'commit 1909ded',
      limit: null,
    },
    {
      name: 'Virulence axis (policy P19)',
      step: BGC_ANNOTATE,
      category: 'Reconciliation',
      methodology: 'Rule over the rows of PHI-base, the virulence families, the classifiers and the Starship position; correlated sources count once',
      role: "Writes one statement per gene beside its role: supported, candidate, tested negative or none, with the level and the kinds of evidence, and the plant track's Effector candidate. It changes no role, class, EC number or evidence level.",
      status: 'heuristic',
      statusNote: 'funsuite-heuristic:virulence-axis. A gene is supported only when a curated row backs it and the release gate (the calibration measurements) is open for the declared host: the PHI-base, EffectorP and FunVFPred measurements are recorded, so the gate is open under every host. A gene that would be supported while the gate is closed is a candidate and says why.',
      citation: null,
      doi: null,
      version: null,
      limit: null,
    },

    // BGC ANNOTATE TOOLS: the resistance track. Self-resistance of a cluster is not antifungal susceptibility of a strain.
    {
      name: 'HMMER 3.4 (pyhmmer; annotator self_resistance)',
      step: BGC_ANNOTATE,
      category: 'Resistance Candidates',
      methodology: "hmmsearch of the BUSCO profiles of the sample's lineage against the whole proteome of the assembly, in process with pyhmmer; the dataset's own per-marker score cutoffs and length rule decide a match",
      role: "Finds every copy of a conserved single-copy marker, so a gene of a cluster that has a second copy outside every cluster can be reported as a self-resistance candidate. It names no function.",
      status: 'wrapped',
      statusNote: "HMMER 3.4's C code runs unmodified through pyhmmer, in the root environment: no environment of its own and no download of its own. Only the rule around it is FunSuite code.",
      citation: 'Eddy (2011) PLoS Comput. Biol.',
      doi: '10.1371/journal.pcbi.1002195',
      version: '3.4',
      limit: null,
    },
    {
      name: 'BUSCO odb12.2 lineage datasets (setup tool busco_lineages)',
      step: BGC_ANNOTATE,
      category: 'Resistance Candidates',
      methodology: "Eight datasets of the BUSCO data server (the kingdom Fungi as the fallback, Ascomycota, Basidiomycota, four Pezizomycotina classes and Agaricales); the most specific one on the sample's lineage is searched",
      role: "Supplies the conserved single-copy markers and their score cutoffs. A marker is a proxy for essentiality, not essentiality, and its OrthoDB description describes the marker's group, never the function of a gene.",
      status: 'heuristic',
      statusNote: "BUSCO's own program is not run: its profiles and cutoffs are read unchanged (CC BY-ND 4.0, downloaded at funsuite setup, never edited or shipped) and searched with HMMER; the duplicated-gene rule is FunSuite's. A Gene Prediction run needs none of them.",
      citation: 'Tegenfeldt et al. (2025) Nucleic Acids Res.',
      doi: '10.1093/nar/gkae987',
      version: 'odb12.2, 2026-05-13',
      limit: 'CC BY-ND 4.0: nothing is edited, recombined or shipped.',
    },
    {
      name: 'Self-resistance candidates (annotator self_resistance, policy P6)',
      step: BGC_ANNOTATE,
      category: 'Resistance Candidates',
      methodology: 'Two-allele test: a gene of a cluster that is a conserved single-copy marker with a further copy outside every cluster is a candidate (E3 at most); a curated panel of 12 target families adds the documented configurations of a matched family',
      role: "Flags a cluster and lists the candidate genes with their marker, copy counts and distance to the cluster's boundary. Recorded beside the role: it sets no role, protein class or level. Self-resistance candidates concern a cluster's own product. They are not antifungal-susceptibility predictions and say nothing about clinical resistance.",
      status: 'heuristic',
      statusNote: 'funsuite-heuristic:two-allele-core-duplication; the constants were measured on three Eurotiomycetes genomes with antiSMASH as the only detector and kept, the cluster-level candidates are shown only while the release gate is open (it is closed until the error rate of the criterion is approved), and the panel of target families is proposed, for the PI to review. A candidate’s place relative to the core extent is a field, not a rule. No horizontal-transfer criterion. A Gene Prediction single sequence whose BGC genes carry a marker copy holds no second allele: the test is not assessable for it, which is not a negative.',
      citation: 'Jenkinson et al. (2023) J. Ind. Microbiol. Biotechnol.',
      doi: '10.1093/jimb/kuad045',
      version: null,
      limit: null,
    },
    {
      name: 'Resfams (antiSMASH\'s resistance models)',
      step: BGC_ANNOTATE,
      category: 'Resistance Candidates',
      methodology: 'The 123 clinical antimicrobial-resistance profiles of Resfams that antiSMASH 8 already runs on every cluster, read from its output',
      role: 'A hit is recorded as a match to a bacterial AMR profile at E5: a resemblance that informs no level and sets no role. The profile set is bacterial.',
      status: 'wrapped',
      statusNote: 'Run by antiSMASH, not by FunSuite; FunSuite reads the hit and caps the generic rows antiSMASH writes for it at E5.',
      citation: 'Gibson et al. (2015) ISME J.',
      doi: '10.1038/ismej.2014.106',
      version: null,
      limit: null,
    },
    {
      name: 'FunARTS',
      step: BGC_ANNOTATE,
      category: 'Resistance Candidates',
      methodology: 'Target-directed genome mining of fungal genomes: core-gene duplication, proximity to a cluster and known-resistance models',
      role: 'Not used: FunSuite builds the duplicated-core-gene criterion natively on HMMER 3.4 and the BUSCO odb12.2 datasets and reads the known-resistance models antiSMASH already runs.',
      status: 'not integrated',
      statusNote: 'Not integrated: its known-resistance criterion is the bacterial Resfams set, which antiSMASH already runs, and as a runtime it pins antiSMASH 6.1.1 in a 6.6 GB linux/amd64-only image whose reference bundle has no published checksum.',
      citation: 'Yilmaz et al. (2023) Nucleic Acids Res.',
      doi: '10.1093/nar/gkad386',
      version: null,
      limit: null,
    },

    // CHEMICAL STRUCTURE TOOLS
    {
      name: 'Structure routing (gates G1 to G6)',
      step: CHEMICAL_STRUCTURE,
      category: 'Structure Routing',
      methodology: 'Rules over the routing evidence harvested from files BGC Mining already wrote: the class of each core enzyme, the A-T modules counted by two sources, the iterative-NRPS signature, completeness, substrates and class conflicts',
      role: `Gives each core, and so each cluster, one route: ${STRUCTURE_ROUTES.map((route) => ROUTE_WORDS[route]).join(', ')}. The locus takes the worst route of its scaffold-forming cores, and a structure engine runs only for an Assembled locus.`,
      status: 'heuristic',
      statusNote: 'FunSuite code with a recorded reason for every route; a label with no row in the approved mapping is Needs review, never a guess. Nothing is read from BGC Annotate.',
      citation: null,
      doi: null,
      version: null,
      limit: null,
    },
    {
      name: 'Stachelhaus-NN (tool id: stachelhaus_nn)',
      step: CHEMICAL_STRUCTURE,
      category: 'Structure Prediction',
      methodology: 'Nearest-neighbour Stachelhaus code matching',
      role: 'Assigns NRPS A-domain substrates by exact or minimum-Hamming-distance match of the 10-residue Stachelhaus code against the 2293-record reference table published with MASPR, which funsuite setup downloads (sha256-checked); method funsuite-heuristic:stachelhaus-nn.',
      status: 'heuristic',
      statusNote: 'The reference table is published with MASPR, which declares no licence, so it is downloaded at setup rather than shipped; the MASPR predictor itself is wrapped separately (below) and never credited for these values.',
      citation: 'Reference table from MASPR: Adduri et al. (2025) bioRxiv preprint',
      doi: '10.1101/2025.01.13.632878',
      version: null,
      limit: null,
    },
    {
      name: 'MASPR (tool id: maspr)',
      step: CHEMICAL_STRUCTURE,
      category: 'Structure Prediction',
      methodology: 'ESM-2 650M embeddings of the Stachelhaus residues, upstream maspr_server.py predictor',
      role: 'Predicts NRPS A-domain substrates by calling the unmodified upstream predictor (the route function of maspr_server.py, once per gene) in a local batch driver run with the funsuite-maspr helper environment: no server and no network port. Method upstream:maspr@<commit>. Upstream returns a ranking, so confidence is always null.',
      status: 'wrapped',
      statusNote: 'Engine maspr, or funsuite maspr predictions fed to the ensemble with --maspr-output. Not run by web jobs, which use the ensemble engine, so the progress page has no MASPR panel. x86-64 aden_predict binaries only.',
      citation: 'Adduri et al. (2025) bioRxiv preprint',
      doi: '10.1101/2025.01.13.632878',
      version: null,
      limit: null,
    },
    {
      name: 'PARAS / PARASECT (tool id: paras)',
      step: CHEMICAL_STRUCTURE,
      category: 'Structure Prediction',
      methodology: 'Random forests on the 34-residue A-domain active-site signature (upstream parasect.api)',
      role: 'A-domain predictor, on by default: asked about the whole proteins whose A domains the structure route lets a predictor read, in one local batch driver run in the funsuite-paras environment on the models funsuite setup installs (no network). Its call is recorded in each domain’s predictor calls with its own number and its type (PARAS: the share of 1000 trees that vote for the substrate, not a calibrated probability) and its alternatives (a vote fraction of 0.05 or more, at most 3; the top 5 stays in the record). The structure uses the call the order PARAS, antiSMASH, Stachelhaus-NN, MASPR chooses, PARAS first while its vote fraction is at or above a provisional 0.60; each A domain records the substrate called, the one drawn and why. Method upstream:paras@2.0.2-zenodo-18682178.',
      status: 'wrapped',
      statusNote: 'On by default: funsuite chemical-structure --no-paras, chemical_structure.paras.enabled: false in Snakemake, or the launcher’s PARAS box unticked turns it off (--paras-model for PARASECT or the all-substrates model; the launcher offers the standard model only). Also standalone as funsuite paras.',
      citation: 'Terlouw et al. (2026) JACS Au',
      doi: '10.1021/jacsau.5c01636',
      version: '2.0.2',
      limit: null,
    },
    {
      name: 'RAIChU',
      step: CHEMICAL_STRUCTURE,
      category: 'Structure Prediction',
      methodology: 'Reaction Analysis through Illustrating Chemical Units',
      role: 'Draws the collinear assembly line as 2D SMILES and SVG diagrams from the module architecture and the substrate calls it is given.',
      status: 'wrapped',
      statusNote: 'Upstream raichu runs in its own environment. RAIChU performs only the reactions it is given, and FunSuite declares no tailoring reaction and no macrocyclisation, because no tool here localises those atoms. A module no predictor called keeps RAIChU’s wildcard sentinel instead of a substituted monomer. Because no tailoring is modelled, every assembled structure is a core scaffold (the Core scaffold chip), and the classes and properties computed from it are those of the scaffold; a structure with no wildcard atom is not thereby the final metabolite.',
      citation: 'Terlouw et al. (2024) J. Cheminform.',
      doi: '10.1186/s13321-024-00898-x',
      version: '1.0.2',
      limit: null,
    },
    {
      name: 'Fungal RiPP precursor hunter',
      step: CHEMICAL_STRUCTURE,
      category: 'Structure Prediction',
      methodology: '6-frame smORF scanning & regex cleavage hypotheses (unbenchmarked)',
      role: 'FunSuite precursor-peptide hunter proposing MSDIN, dikaritin and borosin core peptides; the family and leader/core boundary are hypotheses, and RAIChU assembles only the linear core peptide.',
      status: 'heuristic',
      statusNote: 'In-house regex code with no upstream tool behind it and no benchmark; every value is labelled funsuite-heuristic:ripp-hunter (unbenchmarked).',
      citation: null,
      doi: null,
      version: null,
      limit: null,
    },
    {
      name: 'BGC-MAP',
      step: CHEMICAL_STRUCTURE,
      category: 'Structure Matching',
      methodology: 'ESM-2 650M Cross-Modal Attention Ensemble',
      role: 'Cross-modal 9-model ensemble scoring the match probability P(SMILES | BGC) between candidate structures and cluster sequences.',
      status: 'wrapped',
      statusNote: `${BGC_MAP_TRAINING_CAVEAT} Upstream checkpoints fetched at setup run in the bgc_mac_map environment. A structure with a wildcard atom (an unassigned module, flagged partial by the Chemical Structure step) is a fragment and is not scored: its value stays null with the reason recorded.`,
      citation: 'Lu et al. (2026) J. Chem. Inf. Model.',
      doi: '10.1021/acs.jcim.5c02082',
      version: null,
      limit: null,
    },

    // CHEMICAL CLASSIFICATION TOOLS
    {
      name: 'Curated join (funsuite curated-join)',
      step: CHEMICAL_CLASSIFICATION,
      category: 'Structure of Record',
      methodology: 'A rule over the curated-match label of BGC Annotate and the structure of Chemical Structure; it starts after both steps end',
      role: 'Gives each BGC a structure of record: the curated structures for an S1 match, the curated analogue for an S2 match (not claimed identical), else the prediction, with the reason. A superseded prediction is kept as a benchmark; where the curated A-domain architecture matched, a re-assembly with MIBiG’s substrates is a ranked alternative, never the headline.',
      status: 'heuristic',
      statusNote: 'FunSuite code; the re-assembly runs RAIChU unchanged. Chemical Structure itself never reads BGC Annotate.',
      citation: null,
      doi: null,
      version: null,
      limit: null,
    },
    {
      name: 'CHAMOIS',
      step: CHEMICAL_CLASSIFICATION,
      category: 'Chemical Classification',
      methodology: 'Pfam domain content of the BGC genes to ChemOnt class probabilities (539 classes; upstream chamois predict --cds, model and Pfam HMMs inside the package); needs no predicted structure',
      role: "Optional and opt-in. Predicts the ChemOnt classes of each BGC region from its genes and lists every class above upstream's 0.5 call with its probability, in the chamois block, beside ClassyFire's labels and never merged with them (ClassyFire classifies the predicted SMILES); method upstream:chamois@0.2.2.",
      status: 'wrapped',
      statusNote: 'Off unless you ask for it: tick the CHAMOIS box in the launcher, run funsuite chemical-classification --chamois, or set chemical_classification.chamois.enabled: true. It runs locally: the upstream chamois command (GPL-3.0-or-later, run as a separate program in its own environment, workflow/envs/chamois.yaml; its model and Pfam HMMs ship inside the package) reads each antiSMASH region; nothing is sent anywhere. A BGC antiSMASH did not predict has no region and is skipped, not failed. A run without it says "not requested" and leaves every chamois block null.',
      citation: 'Larralde & Zeller (2025) bioRxiv',
      doi: '10.1101/2025.03.13.642868',
      version: '0.2.2',
      limit: null,
    },
    {
      name: 'ClassyFire',
      step: CHEMICAL_CLASSIFICATION,
      category: 'Chemical Classification',
      methodology: 'ChemOnt Rule-Based Chemical Ontology (ClassyFire REST service)',
      role: 'Assigns the ChemOnt hierarchy (Kingdom, Superclass, Class, Subclass, each with its chemont_id) to each predicted SMILES: RDKit InChIKey, entity lookup on the Fiehn HTTPS mirror then the Wishart origin, query submission on a miss; method upstream:classyfire@2.1.',
      status: 'wrapped',
      statusNote: 'The public ClassyFire services answer; nothing is computed locally. A BGC without SMILES, a skipped run, or a structure ClassyFire does not hold or cannot classify leaves the classyfire_* fields null (not_computed) with the reason recorded in the report. A partial structure (a SMILES with a wildcard atom for an unassigned module) is never looked up or submitted: the fields stay null and the record says why. The Fiehn mirror keeps one entity per skeleton: when no host holds the entity of a stereoisomer, the answer for the structure without its stereochemistry is accepted and flagged (matched_on stereo_free_inchikey, both InChIKeys kept), and the Chemical Classification views say so. Every answer is non-reproducible and carries the hash of the response FunSuite received. A curated compound is a published compound and may be sent; a superseded prediction is never sent.',
      citation: 'Djoumbou Feunang et al. (2016) J. Cheminform.',
      doi: '10.1186/s13321-016-0174-y',
      version: null,
      limit: 'Commercial use of the ClassyFire data needs the authors’ permission.',
    },
    {
      name: 'NPClassifier',
      step: CHEMICAL_CLASSIFICATION,
      category: 'Chemical Classification',
      methodology: 'Deep Neural Network Natural Product Taxonomy (upstream NP-Classifier, run locally)',
      role: "Maps each predicted SMILES onto natural product pathways, superclasses and classes by calling upstream NP-Classifier's own function (its three Keras models, loaded once in a local driver process of the funsuite-npclassifier environment: no service, no network); method upstream:npclassifier@<commit>-zenodo-5068687.",
      status: 'wrapped',
      statusNote: "Upstream's code and models run on this machine (installed by funsuite setup, pinned commit and Zenodo record); FunSuite computes nothing of its own. A BGC without SMILES, a skipped run, a SMILES upstream raises on or a driver failure leaves the npclassifier_* fields null (not_computed) with the reason recorded in the report. A partial structure (a SMILES with a wildcard atom for an unassigned module) is never classified: the fields stay null and the record says why.",
      citation: 'Kim et al. (2021) J. Nat. Prod.',
      doi: '10.1021/acs.jnatprod.1c00399',
      version: null,
      limit: null,
    },
    {
      name: 'MIBiG class and rule-based class',
      step: CHEMICAL_CLASSIFICATION,
      category: 'Chemical Classification',
      methodology: 'The class of the best MIBiG hit, copied; and a string rule over the consensus class (NRP, Polyketide, Polyketide+NRP, Terpene, Alkaloid)',
      role: 'Cluster-level classes that need no structure. The MIBiG class is copied only when the hit may name the BGC; in a joined run it is the class of the S1 or S2 donor entry. The rule never inspects monomers or SMILES.',
      status: 'heuristic',
      statusNote: 'FunSuite code (funsuite-heuristic:class-rule); not_computed where the rule does not fire.',
      citation: null,
      doi: null,
      version: null,
      limit: null,
    },

    // BIOACTIVITY & PROPERTIES TOOLS
    {
      name: 'PIKAChU',
      step: BIOACTIVITY_PROPERTIES,
      category: 'Molecular Properties',
      methodology: 'SMILES parsing & average molecular mass',
      role: 'Parses each predicted SMILES and reports its average molecular mass (method upstream:pikachu-chem@<version>); draws the core-structure hints of antiSMASH.',
      status: 'wrapped',
      statusNote: 'Upstream pikachu-chem package. No mass is computed for a partial structure (a wildcard atom): a fragment has no molecular weight.',
      citation: 'Terlouw et al. (2022) J. Cheminform.',
      doi: '10.1186/s13321-022-00616-5',
      version: null,
      limit: null,
    },
    {
      name: 'ADMET-AI',
      step: BIOACTIVITY_PROPERTIES,
      category: 'ADMET & Drug-likeness',
      methodology: 'Chemprop message-passing GNN ensembles (TDC ADMET data) + RDKit physicochemical block',
      role: 'Fills logP, TPSA, HBD/HBA, QED and Lipinski violations from the upstream admet_predict command (upstream:admet-ai@2.0.1); stereo centres, PAINS/BRENK/NIH alerts, the 41 TDC ADMET endpoints and DrugBank percentiles are kept in metadata.admet_ai.',
      status: 'wrapped',
      statusNote: 'Upstream admet_predict CLI (admet_ai 2.0.1, weights inside the wheel) in its own environment (workflow/envs/admet_ai.yaml); null for a SMILES RDKit rejects, for a partial structure (a wildcard atom: it is not profiled) or when run with --skip-admet-ai. Deep-PK (below) is a separate, opt-in producer with its own deeppk block. No bioactivity-propensity model is wired.',
      citation: 'Swanson et al. (2024) Bioinformatics',
      doi: '10.1093/bioinformatics/btae416',
      version: '2.0.1',
      limit: null,
    },
    {
      name: 'Deep-PK',
      step: BIOACTIVITY_PROPERTIES,
      category: 'ADMET & Drug-likeness',
      methodology: 'Graph neural networks and graph-based signatures, 73 pharmacokinetic and toxicity endpoints (web service; no code or weights are published)',
      role: 'Optional and opt-in. Returns its own prediction, probability and interpretation for each endpoint (Absorption, Distribution, Metabolism, Excretion, Toxicity, General Properties) in the deeppk block, beside the ADMET-AI values and never over them; method upstream:deep-pk@<retrieval date>.',
      status: 'wrapped',
      statusNote: 'Off unless you ask for it: tick the Deep-PK box in the launcher, run funsuite bioactivity-properties --deeppk, or set deeppk.enabled: true. The unique predicted SMILES are then sent to the Deep-PK server at the University of Queensland (biosig.lab.uq.edu.au/deeppk), which deletes stored data 7 days after the results are ready. Nothing is computed locally; a run without it says "not requested" and leaves every deeppk block null. A partial structure (a wildcard atom) is never sent, even when Deep-PK is requested.',
      citation: 'Myung, de Sá & Ascher (2024) Nucleic Acids Res.',
      doi: '10.1093/nar/gkae254',
      version: null,
      limit: null,
    },
  ];

  const filteredTools = TOOLS_DATA.filter((tool) => {
    const q = searchQuery.toLowerCase();
    const matchesSearch =
      tool.name.toLowerCase().includes(q) ||
      (tool.version ?? '').toLowerCase().includes(q) ||
      tool.methodology.toLowerCase().includes(q) ||
      tool.role.toLowerCase().includes(q) ||
      tool.status.toLowerCase().includes(q) ||
      (tool.limit ?? '').toLowerCase().includes(q) ||
      (tool.citation ?? '').toLowerCase().includes(q);
    const matchesCat = categoryFilter === 'ALL' || tool.step === categoryFilter;
    return matchesSearch && matchesCat;
  });

  return (
    <div className="space-y-10 pb-16">
      {/* HEADER SECTION */}
      <div className="border-b border-slate-200 dark:border-slate-800 pb-6 space-y-3">
        <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-cyan-100 dark:bg-cyan-950/60 border border-cyan-300 dark:border-cyan-800/80 text-cyan-800 dark:text-cyan-300 text-xs font-mono font-semibold">
          <BookOpen className="w-3.5 h-3.5 text-cyan-600 dark:text-cyan-400" aria-hidden="true" />
          <span>Scientific Documentation &amp; Methodology</span>
        </div>
        <h1 className="text-3xl sm:text-4xl font-extrabold text-slate-900 dark:text-white tracking-tight">
          About FunSuite-BGC-NP
        </h1>
        <p className="text-sm text-slate-600 dark:text-slate-400 max-w-3xl leading-relaxed">
          A pipeline for fungal biosynthetic gene cluster (BGC) discovery and for the prediction of what a cluster makes. It wraps published tools, runs them unchanged as separate processes and records for every value which tool, version and database produced it; a value FunSuite computes itself is labelled <code className="font-mono">funsuite-heuristic:&lt;name&gt;</code>. It is a hypothesis generator. Every rule is stated in <code className="font-mono [overflow-wrap:anywhere]">docs/features_and_rules.md</code>.
        </p>
      </div>

      {/* WHAT IT NEVER CLAIMS */}
      <section aria-labelledby="about-never-heading" className="space-y-4">
        <h2 id="about-never-heading" className="text-xl font-bold text-slate-900 dark:text-slate-100 flex items-center gap-2">
          <ShieldCheck className="w-5 h-5 text-emerald-600 dark:text-emerald-400" aria-hidden="true" />
          <span>What It Never Claims</span>
        </h2>
        <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-4">
          {NEVER_CLAIMS.map((claim) => (
            <div key={claim.title} className="bg-white dark:bg-dark-900 border border-slate-200 dark:border-slate-800 rounded-2xl p-5 space-y-2 shadow-sm">
              <h3 className="text-sm font-bold text-slate-900 dark:text-slate-100">{claim.title}</h3>
              <p className="text-xs text-slate-600 dark:text-slate-400 leading-relaxed">{claim.text}</p>
            </div>
          ))}
        </div>
      </section>

      {/* THE STEPS, in the catalogue's order (utils/steps.ts): badge and title from the catalogue */}
      <section aria-labelledby="about-steps-heading" className="space-y-6">
        <h2 id="about-steps-heading" className="text-xl font-bold text-slate-900 dark:text-slate-100 flex items-center gap-2">
          <Layers className="w-5 h-5 text-emerald-600 dark:text-emerald-400" aria-hidden="true" />
          <span>The Steps</span>
        </h2>
        <p className="text-xs text-slate-700 dark:text-slate-300 leading-relaxed max-w-4xl">
          {stepTitle(GENE_PREDICTION)} is opt-in and comes first, for a sequence with no gene models. {stepTitle(BGC_MINING)} follows. {stepTitle(BGC_ANNOTATE)} and {stepTitle(CHEMICAL_STRUCTURE)} both start after it and run side by side, and neither reads the other. The curated join waits for both, then {stepTitle(CHEMICAL_CLASSIFICATION)} and {stepTitle(BIOACTIVITY_PROPERTIES)} follow. Each step ends complete, degraded or failed, and says which tools lack a result.
        </p>

        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
          <StepCard step={GENE_PREDICTION} tone={TONES.teal} Icon={Sprout} subtitle="Opt-in: the intact genes of one genomic sequence" outputs="GenBank, GFF3, proteins, a report">
            <p>
              Predicts the protein-coding genes of <strong className={TONES.teal.strong}>one small sequence</strong>, typically a Starship, that has no gene models, and keeps only intact ones. The input is exactly one record of at most 1,192,580 bp; a whole genome or a file with several records is refused.
            </p>
            <p>
              Five predictors (<strong className={TONES.teal.strong}>geneML</strong>, <strong className={TONES.teal.strong}>Tiberius</strong>, <strong className={TONES.teal.strong}>Vipsania</strong>, <strong className={TONES.teal.strong}>Helixer</strong>, <strong className={TONES.teal.strong}>ANNEVO</strong>) propose models; <strong className={TONES.teal.strong}>MetaEuk</strong> and <strong className={TONES.teal.strong}>miniprot</strong> align reference proteins as evidence; <strong className={TONES.teal.strong}>TSEBRA</strong> chooses; the models of the host genome (same species and strain) can curate the result. <strong className={TONES.teal.strong}>starfish</strong> always runs here and names the captains of the six Starship families.
            </p>
          </StepCard>

          <StepCard step={BGC_MINING} tone={TONES.cyan} Icon={Dna} subtitle="Multi-tool discovery, consensus merging & reference families" outputs="consolidated BGCs, reference families">
            <p>
              Combines profile HMMs (<strong className={TONES.cyan.strong}>antiSMASH 8</strong>), fungal deep learning (<strong className={TONES.cyan.strong}>f-BGM</strong>), curated-database mining (<strong className={TONES.cyan.strong}>FunBGCeX</strong>) and the PF05141 anchor scan for isocyanide synthases (<strong className={TONES.cyan.strong}>icsbgc</strong>, each anchor delimited by the upstream cassis.pl). <strong className={TONES.cyan.strong}>CASSIS</strong> delimits the cluster around each anchor gene you give. <strong className={TONES.cyan.strong}>Starfish</strong> names candidate captains in a whole genome (optional).
            </p>
            <p>
              The FunSuite Consensus Merger (an in-house interval sweep, <code className="font-mono">funsuite-heuristic:consensus-sweep</code>) merges overlapping predictions into consensus BGCs, each with a core extent, an evidence tier and a class, and splits a locus that holds independent anchors. Each BGC is searched against MIBiG and compared with <strong className={TONES.cyan.strong}>BiG-SCAPE 2</strong>: one genome reports a MIBiG reference family for each BGC, and families of clusters (GCFs) need two or more genomes. <strong className={TONES.cyan.strong}>CoreFinder</strong> is optional.
            </p>
          </StepCard>

          <StepCard step={BGC_ANNOTATE} tone={TONES.slate} Icon={ScrollText} subtitle="Roles, evidence levels & integrity per gene" outputs="bgc_annotate.json, evidence/*.tsv, exports/">
            <p>
              Gives every gene of each consolidated BGC (no flank genes) one role, one evidence level from E1 to E5, an integrity verdict for its catalytic sites, a product name and a template summary; gives each BGC counts and a curated-match label. It starts after {stepTitle(BGC_MINING)} and runs beside {stepTitle(CHEMICAL_STRUCTURE)}.
            </p>
            <p>
              <strong className={TONES.slate.strong}>Annotators</strong> each write evidence rows and decide nothing but their own level hint: the antiSMASH harvest and the consolidation context; InterProScan 6 with every member installed, and SMIPS, on the proteins of the BGCs only; characterized references (MIBiG, MITE, Swiss-Prot Fungi, FunBGCs); orthology and KEGG (eggNOG-mapper, KofamScan); CAZymes (run_dbcan, opt-in CUPP); peptidases (MEROPS); transporters (DIAMOND against TCDB, and the nearest TC prototype of ConTP 1.0.0, run locally: a vote for the role transport that sets no level); localization and secretion; transcription factors; the integrity of catalytic sites; cytochrome P450 groups; EC numbers (HIT-EC); the virulence and resistance blocks; and the curated match. <strong className={TONES.slate.strong}>Reconciliation</strong> then applies the policies as data and turns the rows into the decisions, the same way every time.
            </p>
          </StepCard>

          <StepCard step={CHEMICAL_STRUCTURE} tone={TONES.emerald} Icon={Binary} subtitle="Structure routing, A-domain substrates, RAIChU & BGC-MAP" outputs="2D SMILES, core scaffolds & SVG diagrams">
            <p>
              The <strong className={TONES.emerald.strong}>structure route</strong> of each core enzyme decides what runs: only a collinear NRPS that passes every gate is Assembled; NRPS-like enzymes and fungal RiPP precursors are Partial and report building blocks without a structure; iterative and hybrid polyketide synthases are Homology analog (the closest characterised cluster is recorded); terpene synthases and the other routes are Class only.
            </p>
            <p>
              Substrates of the A domains come from <strong className={TONES.emerald.strong}>PARAS</strong> (on by default, first while its vote fraction is at or above a provisional 0.60), antiSMASH, the Stachelhaus-NN code matcher (a FunSuite heuristic) and, with the maspr engine, <strong className={TONES.emerald.strong}>MASPR</strong>; each A domain records the substrate called and the one drawn. <strong className={TONES.emerald.strong}>RAIChU</strong> synthesizes the 2D SMILES and vector SVGs, and <strong className={TONES.emerald.strong}>BGC-MAP</strong> scores the match of the structure to the cluster.
            </p>
          </StepCard>

          <StepCard step={CHEMICAL_CLASSIFICATION} tone={TONES.purple} Icon={Layers} subtitle="Structure of record, NPClassifier, ClassyFire & cluster classes" outputs="class labels & the structure of record">
            <p>
              The <strong className={TONES.purple.strong}>curated join</strong> runs first, once both earlier steps have ended: where a BGC&apos;s match to a curated record is S1 or S2, the curated structures (S2: as an analogue, not claimed identical) are the structure of record and the prediction is kept as a benchmark; otherwise the prediction stands.
            </p>
            <p>
              <strong className={TONES.purple.strong}>NPClassifier</strong> (run locally) and <strong className={TONES.purple.strong}>ClassyFire</strong> (a REST service; the answers are not reproducible) classify each whole structure, curated compounds included; a fragment is never classified. The MIBiG-hit class (copied only when the hit may name the BGC) and a FunSuite string rule give a class for every cluster. <strong className={TONES.purple.strong}>CHAMOIS</strong> is optional: it predicts ChemOnt classes from the genes, locally.
            </p>
          </StepCard>

          <StepCard step={BIOACTIVITY_PROPERTIES} tone={TONES.amber} Icon={Activity} subtitle="Molecular weight, ADMET-AI & optional Deep-PK" outputs="molecular weight & properties per structure">
            <p>
              <strong className={TONES.amber.strong}>PIKAChU</strong> parses each structure and reports its average molecular mass; <strong className={TONES.amber.strong}>ADMET-AI</strong> fills logP, TPSA, HBD/HBA, QED and Lipinski violations and keeps its 41 TDC ADMET endpoints. Each curated compound is profiled the same way and shown beside MIBiG&apos;s curated bioactivities.
            </p>
            <p>
              <strong className={TONES.amber.strong}>Deep-PK</strong> is optional: only if you ask for it are the structures sent to its external server (University of Queensland), and its 73 endpoints then appear beside ADMET-AI&apos;s. Rotatable bonds and the bioactivity propensity scores are <code className="font-mono">null</code> (<code className="font-mono">not_computed</code>): no tool produces them.
            </p>
          </StepCard>
        </div>

        <p className="text-xs text-slate-700 dark:text-slate-300 leading-relaxed max-w-4xl">
          When the steps end, the merged report is written (BGC Mining&apos;s report with every step&apos;s results in it; the web app serves it) and the final output folder: the report as JSON, the annotated GenBank and GFF3, and TSV summaries of the BGCs, the compounds, the genes, the genome and the Starship, with a README and a manifest of every file&apos;s size and sha256. Each run records the FunSuite version and commit that made it.
        </p>
      </section>

      {/* EVIDENCE LEVELS, ROLES, TIERS AND ROUTES */}
      <section aria-labelledby="about-vocabulary-heading" className="space-y-4">
        <h2 id="about-vocabulary-heading" className="text-xl font-bold text-slate-900 dark:text-slate-100 flex items-center gap-2">
          <Gauge className="w-5 h-5 text-cyan-600 dark:text-cyan-400" aria-hidden="true" />
          <span>Evidence Levels, Roles and Tiers</span>
        </h2>
        <div className="grid grid-cols-1 xl:grid-cols-2 gap-6">
          <div className="bg-white dark:bg-dark-900 border border-slate-200 dark:border-slate-800 rounded-2xl overflow-hidden shadow-sm">
            <div role="region" aria-label="Evidence levels of a gene (scrolls sideways on a narrow screen)" tabIndex={0} className="overflow-x-auto focus-visible:-outline-offset-2">
              <table className="w-full text-left text-xs text-slate-700 dark:text-slate-300">
                <caption className="sr-only">Evidence levels of a gene</caption>
                <thead className="bg-slate-100 dark:bg-dark-950 text-slate-700 dark:text-slate-400 uppercase font-mono border-b border-slate-200 dark:border-slate-800">
                  <tr>
                    <th scope="col" className="px-4 py-3">Level</th>
                    <th scope="col" className="px-4 py-3">Name</th>
                    <th scope="col" className="px-4 py-3">What it takes</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-200 dark:divide-slate-800/60">
                  {EVIDENCE_LEVELS.map((level) => (
                    <tr key={level}>
                      <th scope="row" className="px-4 py-3 font-mono font-bold text-slate-900 dark:text-slate-100 whitespace-nowrap">{level}</th>
                      <td className="px-4 py-3 text-slate-900 dark:text-slate-100">{LEVEL_NAMES[level]}</td>
                      <td className="px-4 py-3 leading-relaxed">{LEVEL_TAKES[level]}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>

          <div className="bg-white dark:bg-dark-900 border border-slate-200 dark:border-slate-800 rounded-2xl overflow-hidden shadow-sm">
            <div role="region" aria-label="Roles of a gene (scrolls sideways on a narrow screen)" tabIndex={0} className="overflow-x-auto focus-visible:-outline-offset-2">
              <table className="w-full text-left text-xs text-slate-700 dark:text-slate-300">
                <caption className="sr-only">Roles of a gene</caption>
                <thead className="bg-slate-100 dark:bg-dark-950 text-slate-700 dark:text-slate-400 uppercase font-mono border-b border-slate-200 dark:border-slate-800">
                  <tr>
                    <th scope="col" className="px-4 py-3">Role</th>
                    <th scope="col" className="px-4 py-3">Meaning</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-200 dark:divide-slate-800/60">
                  {ANNOTATION_ROLES.map((role) => (
                    <tr key={role}>
                      <th scope="row" className="px-4 py-2.5 font-semibold text-slate-900 dark:text-slate-100 whitespace-nowrap">{ROLE_WORDS[role]}</th>
                      <td className="px-4 py-2.5 leading-relaxed">{ROLE_TAKES[role]}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </div>
        <p className="text-xs text-slate-700 dark:text-slate-300 leading-relaxed max-w-4xl">
          A role comes only from evidence at E3 or stronger; weaker evidence is support and never a role alone. The level is the strongest evidence after every cap, and only reconciliation assigns it. A BGC&apos;s evidence tier is read from the detector types behind the genes of its core, not from a count of tools:
        </p>
        <dl className="grid grid-cols-1 md:grid-cols-2 gap-x-6 gap-y-3 max-w-5xl" data-testid="about-tiers">
          {Object.entries(TIER_WORDS).map(([word, entry]) => (
            <div key={word} className="space-y-0.5">
              <dt className="text-xs font-mono font-semibold text-slate-900 dark:text-slate-100">{word}</dt>
              <dd className="text-xs text-slate-600 dark:text-slate-400 leading-relaxed">{entry.meaning}</dd>
            </div>
          ))}
        </dl>
      </section>

      {/* THE HOST TRACKS: VIRULENCE AND RESISTANCE */}
      <section aria-labelledby="about-tracks-heading" className="space-y-4">
        <h2 id="about-tracks-heading" className="text-xl font-bold text-slate-900 dark:text-slate-100 flex items-center gap-2">
          <Bug className="w-5 h-5 text-rose-600 dark:text-rose-400" aria-hidden="true" />
          <span>Virulence and Resistance, Beside the Role</span>
        </h2>
        <div className="grid grid-cols-1 xl:grid-cols-2 gap-6">
          <div className="bg-white dark:bg-dark-900 border border-slate-200 dark:border-slate-800 rounded-2xl p-5 space-y-2 shadow-sm">
            <h3 className="text-sm font-bold text-rose-700 dark:text-rose-400">Virulence: Two Host Tracks</h3>
            <p className="text-xs text-slate-600 dark:text-slate-400 leading-relaxed">
              Virulence is a statement recorded beside a gene&apos;s role, never a role: the gene keeps its role, class, EC numbers and evidence level whatever it says. Plant and animal hosts are different tracks, and the host context of the sample (plant, animal, both, or not declared) is a value you give; FunSuite never infers it from the organism. A tool that needs a declared host is not requested under an undeclared one, and the host context shown on the {stepTitle(BGC_ANNOTATE)} page lists, as a tooltip, the tools that were not requested with the reason the report records.
            </p>
            <p className="text-xs text-slate-600 dark:text-slate-400 leading-relaxed">
              No validated host-matched effector predictor exists for human or animal-pathogenic fungi: on the animal track the evidence shown is curated-reference (PHI-base) and family evidence. A PHI-base hit is the phenotype of a mutant in a stated pathogen and host; a tested negative is evidence against, shown with its species and PubMed id. The Effector candidate chip exists on the plant track only. A Starship position says a gene or cluster lies within an element of the sequence analysed, and nothing about how it got there.
            </p>
          </div>
          <div className="bg-white dark:bg-dark-900 border border-slate-200 dark:border-slate-800 rounded-2xl p-5 space-y-2 shadow-sm">
            <h3 className="text-sm font-bold text-purple-700 dark:text-purple-400">Resistance: Self-Resistance Is Not Antifungal Susceptibility</h3>
            <p className="text-xs text-slate-600 dark:text-slate-400 leading-relaxed">
              A Resistance candidates list on the {stepTitle(BGC_ANNOTATE)} page is a hypothesis about a cluster: a conserved single-copy gene of the cluster that has a second copy outside every cluster, which is how a cluster can protect its producer from its own product. It is recorded beside the role and sets no role, protein class or evidence level. Self-resistance candidates concern a cluster&apos;s own product. They are not antifungal-susceptibility predictions and say nothing about clinical resistance, and FunSuite does not annotate how a strain responds to antifungal drugs: it calls no CYP51A, FKS1 or other marker of a strain.
            </p>
            <p className="text-xs text-slate-600 dark:text-slate-400 leading-relaxed">
              The test needs the second copy to be in the sequence analysed, so a Gene Prediction single sequence whose clusters hold a copy of such a gene is not assessable, because the second copy would be in the host genome: the step page shows &quot;not assessable&quot; where a genome shows a count, because undefined is not negative. A genome with no candidate shows 0, and so does a single sequence whose clusters hold no copy of such a gene, since the test cannot fire on it whatever the host genome holds. A BUSCO marker is a proxy for essentiality, not essentiality. A documented target family is a configuration documented elsewhere (the compound, the species, the kind of evidence and the reference), never the mode of action of this cluster&apos;s product. A match to a bacterial AMR profile (Resfams) is a resemblance to a bacterial model and informs no level. Efflux pumps are annotated as transport.
            </p>
          </div>
        </div>
      </section>

      {/* WEB RUNS SET NO THRESHOLD, AND EACH JOB RECORDS THE ONES IT USED */}
      <section aria-labelledby="web-thresholds-heading" className="space-y-4">
        <h2
          id="web-thresholds-heading"
          className="text-xl font-bold text-slate-900 dark:text-slate-100 flex items-center gap-2"
        >
          <SlidersHorizontal className="w-5 h-5 text-cyan-600 dark:text-cyan-400" aria-hidden="true" />
          <span>Thresholds: the web app runs the documented defaults</span>
        </h2>
        <div className="p-6 rounded-2xl bg-white dark:bg-dark-900 border border-slate-200 dark:border-slate-800 shadow-sm space-y-3 text-xs text-slate-700 dark:text-slate-300 leading-relaxed">
          <p>
            The launcher cannot set a threshold. Every web job runs each tool on its documented default: the BiG-SCAPE cutoff and classify mode, the MIBiG E-value, the consensus overlap and tier limits, the farthest a starfish captain may lie from a BGC, the f-BGM, FunBGCeX, CASSIS and icsBGC cut-offs, the evidence-level and curated-match numbers of {stepTitle(BGC_ANNOTATE)}, and the service settings of {stepTitle(CHEMICAL_CLASSIFICATION)} and {stepTitle(BIOACTIVITY_PROPERTIES)}. The launcher has no control for them and the server reads none from a request. Many are provisional: the best current choice, to be re-measured on held-out genomes before a claim rests on it.
          </p>
          <p>
            Each job says which values it used. The report a web job writes holds them in <code className="font-mono">metadata.parameters</code> (the merged dataset and the final output carry them), and the job log lists them after the pre-flight (the <code className="font-mono">[parameters]</code> lines). Results made by <code className="font-mono">funsuite bgc-mining</code> or Snakemake carry a shorter record of what their consolidation was asked (the BGC Mining part only: the tools asked for, the MIBiG search, BiG-SCAPE and CoreFinder, and the consolidation&apos;s numbers), and results written before this record existed do not carry it: their thresholds are the command line and <code className="font-mono">config/config.yaml</code>.
          </p>
          <p>
            The candidate-captain distance is one of them: a starfish captain is reported as a BGC&apos;s nearest only within{' '}
            <code className="font-mono">metadata.captain_max_distance_bp</code> of it (default 1,000 bp, inclusive), which every dataset records whichever path wrote it. The BGC Explorer and the BGC page say that number when a BGC has no captain within it. Set another with <code className="font-mono">funsuite consolidate --captain-max-distance-bp BP</code> (or <code className="font-mono">funsuite bgc-mining</code>).
          </p>
          <p>
            To use another value, run the command line and open its results here:
          </p>
          <code className="block px-3 py-2 rounded-lg bg-slate-100 dark:bg-dark-950 border border-slate-300 dark:border-slate-800 font-mono text-caption text-slate-800 dark:text-slate-200 whitespace-pre-wrap [overflow-wrap:anywhere]">
            funsuite bgc-mining data/genomes/&lt;sample&gt; --bigscape-cutoff 0.5 --mibig-evalue 1e-10 --output-dir results{'\n'}funsuite view results
          </code>
        </div>
      </section>

      {/* LICENCES THAT LIMIT USE */}
      <section aria-labelledby="about-licences-heading" className="space-y-4">
        <h2 id="about-licences-heading" className="text-xl font-bold text-slate-900 dark:text-slate-100 flex items-center gap-2">
          <Scale className="w-5 h-5 text-amber-700 dark:text-amber-400" aria-hidden="true" />
          <span>Licences That Limit Use</span>
        </h2>
        <div className="p-6 rounded-2xl bg-white dark:bg-dark-900 border border-slate-200 dark:border-slate-800 shadow-sm space-y-3 text-xs text-slate-700 dark:text-slate-300 leading-relaxed">
          <p>
            FunSuite-BGC-NP is licensed AGPL-3.0-or-later, and the web app offers its own source (the footer, the health endpoint and the start-up banner carry the address). Every third-party tool, model and database keeps its own licence and is installed by <code className="font-mono">funsuite setup</code>, not shipped. The ones that limit use are named in the Licence column of the table below; the full list is <code className="font-mono [overflow-wrap:anywhere]">docs/third_party_licenses.md</code>.
          </p>
          <ul className="list-disc pl-5 space-y-1.5 text-slate-600 dark:text-slate-400">
            <li>
              <strong className="text-slate-900 dark:text-slate-200">SignalP 6, DeepLoc 2.1, TargetP 2.0 and Phobius</strong> are academic-licence programs. You choose which to use when <code className="font-mono">funsuite setup</code> asks, and give the files of your own copy; they are installed unmodified, never downloaded. A tool you did not choose is &quot;not chosen at setup&quot; and every other tool still runs.
            </li>
            <li>
              <strong className="text-slate-900 dark:text-slate-200">ANNEVO and ConTP</strong> have non-commercial licences, printed before their download; <code className="font-mono">funsuite setup --skip annevo</code> opts out of ANNEVO, and the launcher&apos;s box leaves ConTP out of a run.
            </li>
            <li>
              <strong className="text-slate-900 dark:text-slate-200">KOfam</strong> is KEGG data: commercial users need KEGG&apos;s authorisation. <strong className="text-slate-900 dark:text-slate-200">MEME Suite</strong> (CASSIS) and several members of InterProScan limit use to education, research and non-profit work.
            </li>
          </ul>
        </div>
      </section>

      {/* INTERACTIVE TOOL MATRIX WITH SCIENTIFIC DOIS */}
      <div className="space-y-4 pt-4">
        <div className="flex flex-col md:flex-row items-start md:items-center justify-between gap-4">
          <div>
            <h2 className="text-xl font-bold text-slate-900 dark:text-slate-100 flex items-center gap-2">
              <Cpu className="w-5 h-5 text-cyan-600 dark:text-cyan-400" aria-hidden="true" />
              <span>Tool Encyclopedia, Integration Status &amp; References</span>
            </h2>
            <p className="text-xs text-slate-600 dark:text-slate-400">
              Search by tool name, version, method, role, licence or status. Each row states whether the upstream tool runs (wrapped), FunSuite code stands in for it (heuristic) or nothing runs (not integrated), and links to the publication or preprint its DOI resolves to.
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-3 w-full md:w-auto">
            {/* Search Input */}
            <div className="relative flex-1 md:w-64">
              <Search className="w-4 h-4 absolute left-3 top-1/2 -translate-y-1/2 text-slate-500" aria-hidden="true" />
              <input
                type="text"
                placeholder="Search tools, methods..."
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                aria-label="Search tools and methodologies"
                className="w-full bg-white dark:bg-dark-900 border border-slate-300 dark:border-slate-800 rounded-xl pl-9 pr-3 py-1.5 text-xs text-slate-900 dark:text-slate-200 focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:outline-none"
              />
            </div>

            {/* Step Filter Dropdown */}
            <select
              value={categoryFilter}
              onChange={(e) => setCategoryFilter(e.target.value as StepId | 'ALL')}
              aria-label="Filter tools by pipeline stage"
              className="bg-white dark:bg-dark-900 border border-slate-300 dark:border-slate-800 rounded-xl px-3 py-1.5 text-xs text-slate-900 dark:text-slate-200 focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:outline-none cursor-pointer"
            >
              <option value="ALL">All Stages ({TOOLS_DATA.length} Tools)</option>
              {STEPS.filter((s) => TOOLS_DATA.some((tool) => tool.step === s.id)).map((s) => (
                <option key={s.id} value={s.id}>
                  {stepLabel(s.id)}
                </option>
              ))}
            </select>
          </div>
        </div>

        {/* TOOL TABLE */}
        <div className="bg-white dark:bg-dark-900 border border-slate-200 dark:border-slate-800 rounded-2xl overflow-hidden shadow-xl">
          <div
            role="region"
            aria-label="Tool encyclopedia: integration status and references (scrolls sideways on a narrow screen)"
            tabIndex={0}
            className="overflow-x-auto focus-visible:-outline-offset-2"
          >
            <table className="w-full text-left text-xs text-slate-700 dark:text-slate-300">
              <thead className="bg-slate-100 dark:bg-dark-950 text-slate-700 dark:text-slate-400 uppercase font-mono border-b border-slate-200 dark:border-slate-800">
                <tr>
                  <th scope="col" className="px-5 py-3.5">Tool Name</th>
                  <th scope="col" className="px-4 py-3.5">Stage</th>
                  <th scope="col" className="px-4 py-3.5">Integration</th>
                  <th scope="col" className="px-4 py-3.5">Methodology</th>
                  <th scope="col" className="px-5 py-3.5 w-2/5">Biosynthetic Function &amp; Role</th>
                  <th scope="col" className="px-5 py-3.5">Reference (DOI)</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-200 dark:divide-slate-800/60">
                {filteredTools.map((tool, idx) => (
                  <tr key={idx} className="hover:bg-slate-50 dark:hover:bg-dark-850/60 transition group">
                    <td className="px-5 py-4 align-top">
                      <div className="font-bold text-slate-900 dark:text-slate-100 whitespace-nowrap">{tool.name}</div>
                      {tool.version && (
                        <div className="mt-1 font-mono text-caption text-slate-600 dark:text-slate-400" data-testid="tool-version">
                          {tool.version}
                        </div>
                      )}
                      {tool.limit && (
                        <div className="mt-1.5 text-caption text-amber-900 dark:text-amber-200 leading-snug max-w-[14rem] whitespace-normal" data-testid="tool-licence-limit">
                          Licence: {tool.limit}
                        </div>
                      )}
                    </td>
                    <td className="px-4 py-4 whitespace-nowrap font-mono align-top">
                      <span className="px-2 py-0.5 rounded-md bg-slate-100 dark:bg-dark-950 text-slate-700 dark:text-slate-300 border border-slate-300 dark:border-slate-800">
                        {stepBadge(tool.step)}
                      </span>
                    </td>
                    <td className="px-4 py-4 align-top">
                      <span
                        className={`inline-block px-2 py-0.5 rounded-md border text-caption font-semibold whitespace-nowrap ${STATUS_BADGE[tool.status]}`}
                      >
                        {tool.status}
                      </span>
                      <p className="mt-1.5 text-caption text-slate-600 dark:text-slate-400 leading-snug max-w-[16rem]">
                        {tool.statusNote}
                      </p>
                    </td>
                    <td className="px-4 py-4 text-slate-600 dark:text-slate-400 font-mono text-caption align-top">
                      {tool.methodology}
                    </td>
                    <td className="px-5 py-4 text-slate-700 dark:text-slate-300 leading-relaxed align-top">
                      {tool.role}
                    </td>
                    <td className="px-5 py-4 align-top">
                      {tool.doi && tool.citation ? (
                        <a
                          href={`https://doi.org/${tool.doi}`}
                          target="_blank"
                          rel="noopener noreferrer"
                          onFocus={revealFocused}
                          className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-slate-100 dark:bg-dark-950 border border-slate-300 dark:border-slate-800 text-cyan-700 hover:text-cyan-800 dark:text-cyan-400 dark:hover:text-cyan-300 hover:border-cyan-500 font-mono text-caption transition shadow-sm scroll-m-1.5 focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:outline-none"
                        >
                          <span>{tool.citation}</span>
                          <ExternalLink className="w-3 h-3 text-slate-500 group-hover:text-cyan-600 dark:group-hover:text-cyan-400 transition" aria-hidden="true" />
                        </a>
                      ) : (
                        <span className="text-caption text-slate-600 dark:text-slate-400">
                          FunSuite code; no upstream publication
                        </span>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      </div>
    </div>
  );
};
