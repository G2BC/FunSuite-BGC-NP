import React, { useState } from 'react';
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
} from 'lucide-react';
import { revealFocused } from '../utils/focusScroll';
import { BGC_MAP_TRAINING_CAVEAT } from '../utils/bgcMapCaveat';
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

type IntegrationStatus = 'wrapped' | 'heuristic' | 'not integrated';

interface ToolSpec {
  name: string;
  /** The pipeline step the tool runs in: its badge and title are the catalogue's (utils/steps.ts, T253). */
  step: StepId;
  category: string;
  methodology: string;
  role: string;
  /** wrapped: the upstream tool runs; heuristic: FunSuite code stands in; not integrated: nothing runs. */
  status: IntegrationStatus;
  statusNote: string;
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

export const AboutPipelinePage: React.FC<{ navigate?: (route: string) => void }> = () => {
  const [searchQuery, setSearchQuery] = useState('');
  const [categoryFilter, setCategoryFilter] = useState<StepId | 'ALL'>('ALL');

  // Every DOI below was resolved against the Crossref API (T21); the citation string is the
  // author-year of the record the DOI returns. Keep this list in sync with the
  // "Tool integration status & references" table in README.md.
  const TOOLS_DATA: ToolSpec[] = [
    // BGC MINING TOOLS
    {
      name: 'antiSMASH 8',
      step: BGC_MINING,
      category: 'BGC Identification',
      methodology: 'Profile HMMs, Rule Engine & ClusterBlast',
      role: 'Primary rule-based BGC identification with fungal taxon settings, Pfam/NRPS-PKS domain annotation and KnownClusterBlast similarity.',
      status: 'wrapped',
      statusNote: 'Upstream antiSMASH 8 CLI runs in its own environment.',
      citation: 'Blin et al. (2025) Nucleic Acids Res.',
      doi: '10.1093/nar/gkaf334',
    },
    {
      name: 'f-BGM',
      step: BGC_MINING,
      category: 'BGC Identification',
      methodology: 'Fungal Deep Learning (f-DLC & f-ESM2)',
      role: 'Deep-learning classifier trained on fungal genomes to capture atypical or non-canonical BGCs.',
      status: 'wrapped',
      statusNote: 'Upstream f-bgm.py runs on the Figshare models fetched at setup.',
      citation: 'Zhou et al. (2025) bioRxiv preprint',
      doi: '10.1101/2025.07.08.662937',
    },
    {
      name: 'CoreFinder (BGC-Finder)',
      step: BGC_MINING,
      category: 'Core Enzyme Classification',
      methodology: 'ESM-2 + RoBERTa Transformer Token Classifier',
      role: 'Optional post-consolidation gene-role classification (core, tailoring, regulatory, transport) across consolidated BGCs.',
      status: 'wrapped',
      statusNote: 'Upstream source and Hugging Face weights; off by default (--run-corefinder).',
      citation: 'Kang et al. (2025) bioRxiv preprint',
      doi: '10.1101/2025.04.29.651206',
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
    },
    {
      name: 'icsbgc (Fungal_ICSBGCs)',
      step: BGC_MINING,
      category: 'BGC Identification',
      methodology: 'PF05141 anchor-gene scan (pyhmmer) + upstream cassis.pl per anchor (MEME/FIMO)',
      role: "Isocyanide synthase (PF05141) clusters, which antiSMASH detects only as an ICS-TauD fusion or an ICS beside NRPS domains: the scan finds every ICS anchor gene and cassis.pl delimits the cluster around it with the Fungal_ICSBGCs cut-offs, unless antiSMASH's own CASSIS already delimited it.",
      status: 'wrapped',
      statusNote: 'The first three steps of the upstream workflow: PF05141 scan, one cassis.pl run per anchor, borders from the first row of its prediction table (boundary_method: upstream:cassis@<commit>); an anchor that is an antiSMASH core gene of a CASSIS run keeps antiSMASH\'s borders instead (upstream:antismash-cassis@<version>, a recorded deviation, T260). Its fourth (BiG-SCAPE --anchorfile) is not wired; --skip-cassis keeps anchor-only loci (not_computed).',
      citation: 'Nickles et al. (2023) Nucleic Acids Res.',
      doi: '10.1093/nar/gkad573',
    },
    {
      name: 'CASSIS & SMIPS',
      step: BGC_MINING,
      category: 'Border Delimitation',
      methodology: 'Promoter-motif islands (MEME/FIMO) around anchor genes; anchor enzymes from InterProScan domains',
      role: 'CASSIS delimits fungal BGC borders from shared promoter motifs around the anchor genes you give; SMIPS calls the anchor-enzyme type of the BGC genes.',
      status: 'wrapped',
      statusNote: "CASSIS: the upstream cassis.pl (T32) runs once per anchor gene you give (from the launcher, T70), and not on an antiSMASH core gene antiSMASH's own CASSIS already delimited (T260); consolidation reads the cluster it reports into cassis_boundaries and a CASSIS evidence record (T33). SMIPS: the upstream smips.pl (T35) is no BGC Mining tool since decision 41: BGC Annotate runs it on the InterProScan run of the BGC proteins, and its anchor calls are evidence of the BGC genes (it adds no BGC).",
      citation: 'Wolf et al. (2016) Bioinformatics',
      doi: '10.1093/bioinformatics/btv713',
    },
    {
      name: 'Starfish',
      step: BGC_MINING,
      category: 'Mobilome',
      methodology: 'starfish Gene Finder (annotate → consolidate → sketch) + captain-family hmmsearch against YRsuperfams.p1-512.hmm',
      role: 'Finds and classifies candidate Starship captains (tyrosine-recombinase genes) in one genome, with their sketch neighbourhoods. Element boundaries need other genomes and are not computed.',
      status: 'wrapped',
      statusNote: 'Upstream starfish 1.1.0 (linux-64) runs through subprocess from its helper env (FUNSUITE_STARFISH_ENV); run for real on Af293 in a linux/amd64 container, not yet on native Linux. Single-genome scope: captains on a Starship sequence (Gene Prediction\u2019s output) and candidate captains in a whole genome, their family and sketch neighbourhood only. Each BGC\u2019s distance to a captain is a FunSuite heuristic (funsuite-heuristic:captain-proximity), never a Starship link.',
      citation: 'Gluck-Thaler & Vogan (2024) Nucleic Acids Res.',
      doi: '10.1093/nar/gkae327',
    },
    {
      name: 'MIBiG DIAMOND search',
      step: BGC_MINING,
      category: 'Homology Scoring',
      methodology: 'DIAMOND search against the MIBiG KnownClusterBlast database, ranked with antiSMASH 8.0.4 KnownClusterBlast scoring (upstream:antismash-kcb-algorithm@8.0.4)',
      role: 'Ranks MIBiG reference clusters for every candidate BGC that its own tool left without a MIBiG hit, before consolidation.',
      status: 'wrapped',
      statusNote: 'Real DIAMOND blastp with antiSMASH\'s search options. The scoring (hits, core genes, synteny, similarity) is antiSMASH\'s KnownClusterBlast code ported line by line, not run from antiSMASH; it reproduces antiSMASH\'s own ranking on all 44 regions of A. fumigatus Af293.',
      citation: 'Blin et al. (2025) Nucleic Acids Res.',
      doi: '10.1093/nar/gkaf334',
    },
    {
      name: 'BiG-SCAPE 2',
      step: BGC_MINING,
      category: 'GCF Clustering',
      methodology: 'Biosynthetic Gene Similarity Distance Networks',
      role: 'Calculates pairwise distances across BGC domain architectures and compares them with the MIBiG 4.0 entries: a single genome reports each BGC\'s MIBiG reference family, and Gene Cluster Families (GCFs) are reserved for a run of two or more genomes.',
      status: 'wrapped',
      statusNote: 'Upstream bigscape CLI runs in its own environment.',
      citation: 'Navarro-Muñoz et al. (2020) Nat. Chem. Biol.',
      doi: '10.1038/s41589-019-0400-9',
    },
    {
      name: 'FunSuite Consensus Merger',
      step: BGC_MINING,
      category: 'Consolidation',
      methodology: 'Interval sweep over overlapping tool predictions',
      role: 'Merges overlapping candidate loci into consensus BGCs and gives each an evidence tier from the detector types behind its core genes; recorded as funsuite-heuristic:consensus-sweep and funsuite-heuristic:evidence-tier.',
      status: 'heuristic',
      statusNote: 'In-house code; not an external tool.',
      citation: null,
      doi: null,
    },

    // BGC ANNOTATE TOOLS: the transporter vote (T747, T540: the user's answers of 2026-10-29; docs/bgc_annotate.md section 30)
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
    },

    // BGC ANNOTATE TOOLS: the virulence axis (T687, board decision 79; docs/bgc_annotate.md section 32)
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
    },
    {
      name: 'Virulence families (annotator virulence_families)',
      step: BGC_ANNOTATE,
      category: 'Virulence Families',
      methodology: 'Curated lookup of effector- and virulence-associated Pfam, InterPro and MEROPS families over the domain and peptidase rows the same run already holds; no search of its own',
      role: 'Says a protein carries a family curated as effector-specific, virulence-associated or context-only, with the family\'s host track. The role of the family is a property of its entry, not a function of the protein. Recorded beside the role.',
      status: 'heuristic',
      statusNote: 'FunSuite code over a curated table (funsuite-heuristic) with a primary reference and DOI for each of its entries, in the resource file; it runs no tool and downloads nothing. The table is proposed, for the PI to review.',
      citation: null,
      doi: null,
    },
    {
      name: 'TargetP 2.0 (tool id targetp)',
      step: BGC_ANNOTATE,
      category: 'Secretion',
      methodology: 'targetp -org non-pl on the BGC proteins, run by the localization annotator as its own process',
      role: 'Calls a signal peptide (SP) beside SignalP 6: the secretion class reads both, and the class gates the strength of an effector-specific family, never its existence.',
      status: 'wrapped',
      statusNote: 'Licensed and optional: DTU Health Tech\'s academic licence, installed from your own copy only if you choose it at funsuite setup; never shipped or downloaded. Without it every other tool still runs.',
      citation: 'Almagro Armenteros et al. (2019) Life Sci. Alliance',
      doi: '10.26508/lsa.201900429',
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
    },
    {
      name: 'FunVFPred',
      step: BGC_ANNOTATE,
      category: 'Virulence Prediction',
      methodology: 'UniRep embeddings and a random forest trained on virulence factors of Candida species',
      role: 'Animal track (host context animal or both), at E5 until calibrated locally. It is the one predictor aimed at that track and was trained on Candida, not on Pezizomycotina. A prediction never sets a role.',
      status: 'wrapped',
      statusNote: 'FunVFPred in its own PyTorch environment, run on every BGC protein when you declare an animal or both host; under a plant or undeclared host it is not requested. The licence of its trained forest is not reviewed yet.',
      citation: 'Kaur et al. (2026) iScience',
      doi: '10.1016/j.isci.2026.117217',
    },
    {
      name: 'Virulence axis (policy P19)',
      step: BGC_ANNOTATE,
      category: 'Reconciliation',
      methodology: 'Rule over the rows of PHI-base, the virulence families, the classifiers and the Starship position; correlated sources count once',
      role: 'Writes one statement per gene beside its role: supported, candidate, tested negative or none, with the level and the kinds of evidence, and the plant track\'s Effector candidate. It changes no role, class, EC number or evidence level.',
      status: 'heuristic',
      statusNote: 'funsuite-heuristic:virulence-axis. A gene is supported only when a curated row backs it and the release gate (the calibration measurements) is open for the declared host: the PHI-base and EffectorP measurements are recorded, so a plant host can reach it; an animal, both or undeclared host also waits for the FunVFPred measurement, and a gene that would be supported is a candidate and says why.',
      citation: null,
      doi: null,
    },

    // BGC ANNOTATE TOOLS: the resistance submodule (T695, board decision 79; docs/bgc_annotate.md section 33). Self-resistance of a cluster is not antifungal susceptibility of a strain.
    {
      name: 'HMMER 3.4 (pyhmmer; annotator self_resistance)',
      step: BGC_ANNOTATE,
      category: 'Resistance Candidates',
      methodology: 'hmmsearch of the BUSCO profiles of the sample\'s lineage against the whole proteome of the assembly, in process with pyhmmer; the dataset\'s own per-marker score cutoffs and length rule decide a match',
      role: 'Finds every copy of a conserved single-copy marker, so a gene of a cluster that has a second copy outside every cluster can be reported as a self-resistance candidate. It names no function.',
      status: 'wrapped',
      statusNote: 'HMMER 3.4\'s C code runs unmodified through pyhmmer, in the root environment: no environment of its own and no download of its own. Only the rule around it is FunSuite code.',
      citation: 'Eddy (2011) PLoS Comput. Biol.',
      doi: '10.1371/journal.pcbi.1002195',
    },
    {
      name: 'BUSCO odb12.2 lineage datasets (setup tool busco_lineages)',
      step: BGC_ANNOTATE,
      category: 'Resistance Candidates',
      methodology: 'Eight datasets of the BUSCO data server (the kingdom Fungi as the fallback, Ascomycota, Basidiomycota, four Pezizomycotina classes and Agaricales), version 2026-05-13; the most specific one on the sample\'s lineage is searched',
      role: 'Supplies the conserved single-copy markers and their score cutoffs. A marker is a proxy for essentiality, not essentiality, and its OrthoDB description describes the marker\'s group, never the function of a gene.',
      status: 'heuristic',
      statusNote: 'BUSCO\'s own program is not run: its profiles and cutoffs are read unchanged (CC BY-ND 4.0, downloaded at funsuite setup, never edited or shipped) and searched with HMMER; the duplicated-gene rule is FunSuite\'s. A Gene Prediction run needs none of them.',
      citation: 'Tegenfeldt et al. (2025) Nucleic Acids Res.',
      doi: '10.1093/nar/gkae987',
    },
    {
      name: 'Self-resistance candidates (annotator self_resistance, policy P6)',
      step: BGC_ANNOTATE,
      category: 'Resistance Candidates',
      methodology: 'Two-allele test: a gene of a cluster that is a conserved single-copy marker with a further copy outside every cluster is a candidate (E3 at most); a curated panel of 12 target families adds the documented configurations of a matched family',
      role: 'Flags a cluster and lists the candidate genes with their marker, copy counts and distance to the cluster\'s boundary. Recorded beside the role: it sets no role, protein class or level. Self-resistance candidates concern a cluster\'s own product. They are not antifungal-susceptibility predictions and say nothing about clinical resistance.',
      status: 'heuristic',
      statusNote: 'funsuite-heuristic:two-allele-core-duplication; the constants were measured on three Eurotiomycetes genomes with antiSMASH as the only detector and kept (T696), the cluster-level candidates are shown only while the release gate is open (it is closed until the error rate of the criterion is approved), and the panel of target families is proposed, for the PI to review. No horizontal-transfer criterion. A Gene Prediction single sequence holds no second allele: the test is not assessable for it, which is not a negative.',
      citation: 'Jenkinson et al. (2023) J. Ind. Microbiol. Biotechnol.',
      doi: '10.1093/jimb/kuad045',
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
    },
    {
      name: 'FunARTS',
      step: BGC_ANNOTATE,
      category: 'Resistance Candidates',
      methodology: 'Target-directed genome mining of fungal genomes: core-gene duplication, proximity to a cluster and known-resistance models',
      role: 'Not used: FunSuite builds the duplicated-core-gene criterion natively on HMMER 3.4 and the BUSCO odb12.2 datasets and reads the known-resistance models antiSMASH already runs.',
      status: 'not integrated',
      statusNote: 'Not integrated (board decision 79): its known-resistance criterion is the bacterial Resfams set, which antiSMASH already runs, and as a runtime it pins antiSMASH 6.1.1 in a 6.6 GB linux/amd64-only image whose reference bundle has no published checksum.',
      citation: 'Yilmaz et al. (2023) Nucleic Acids Res.',
      doi: '10.1093/nar/gkad386',
    },

    // CHEMICAL STRUCTURE TOOLS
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
    },
    {
      name: 'MASPR (tool id: maspr)',
      step: CHEMICAL_STRUCTURE,
      category: 'Structure Prediction',
      methodology: 'ESM-2 650M embeddings of the Stachelhaus residues, upstream maspr_server.py predictor',
      role: 'Predicts NRPS A-domain substrates by calling the unmodified upstream predictor (the route function of maspr_server.py, once per gene) in a local batch driver run with the funsuite-maspr helper environment: no server and no network port. Method upstream:maspr@<commit>. Upstream returns a ranking, so confidence is always null.',
      status: 'wrapped',
      statusNote: 'Engine maspr, or funsuite maspr predictions fed to the ensemble with --maspr-output (T37). Not run by web jobs, which use the ensemble engine, so the progress page has no MASPR card. x86-64 aden_predict binaries only.',
      citation: 'Adduri et al. (2025) bioRxiv preprint',
      doi: '10.1101/2025.01.13.632878',
    },
    {
      name: 'PARAS / PARASECT (tool id: paras)',
      step: CHEMICAL_STRUCTURE,
      category: 'Structure Prediction',
      methodology: 'Random forests on the 34-residue A-domain active-site signature (upstream parasect.api)',
      role: 'A-domain predictor, on by default (board decision 56): asked about the whole proteins whose A domains the structure route lets a predictor read, in one local batch driver run in the funsuite-paras environment on the models funsuite setup installs (no network). Its call is recorded in each domain\u2019s predictor calls with its own number and its type (PARAS: the share of 1000 trees that vote for the substrate, not a calibrated probability) and its alternatives (a vote fraction of 0.05 or more, at most 3; the top 5 stays in the record). The structure uses the call the order PARAS, antiSMASH, Stachelhaus-NN, MASPR chooses, PARAS first while its vote fraction is at or above a provisional 0.60; each A domain records the substrate called, the one drawn and why. Method upstream:paras@2.0.2-zenodo-18682178.',
      status: 'wrapped',
      statusNote: 'On by default: funsuite chemical-structure --no-paras, chemical_structure.paras.enabled: false in Snakemake, or the launcher\u2019s PARAS box unticked turns it off (--paras-model for PARASECT or the all-substrates model; the launcher offers the standard model only). Also standalone as funsuite paras.',
      citation: 'Terlouw et al. (2026) JACS Au',
      doi: '10.1021/jacsau.5c01636',
    },
    {
      name: 'RAIChU',
      step: CHEMICAL_STRUCTURE,
      category: 'Structure Prediction',
      methodology: 'Reaction Analysis through Illustrating Chemical Units',
      role: 'Draws the collinear assembly line as 2D SMILES and SVG diagrams from the module architecture and the substrate calls it is given.',
      status: 'wrapped',
      statusNote: 'Upstream raichu 1.0.2 runs in its own environment. RAIChU performs only the reactions it is given, and FunSuite declares no tailoring reaction and no macrocyclisation, because no tool here localises those atoms. A module no predictor called keeps RAIChU\u2019s wildcard sentinel instead of a substituted monomer. Because no tailoring is modelled, every assembled structure is a core scaffold (the Core scaffold chip), and the classes and properties computed from it are those of the scaffold; a structure with no wildcard atom is not thereby the final metabolite.',
      citation: 'Terlouw et al. (2024) J. Cheminform.',
      doi: '10.1186/s13321-024-00898-x',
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
    },

    // CHEMICAL CLASSIFICATION TOOLS
    {
      name: 'CHAMOIS',
      step: CHEMICAL_CLASSIFICATION,
      category: 'Chemical Classification',
      methodology: 'Pfam domain content of the BGC genes to ChemOnt class probabilities (539 classes; upstream chamois predict --cds, model and Pfam HMMs inside the package); needs no predicted structure',
      role: 'Optional and opt-in. Predicts the ChemOnt classes of each BGC region from its genes and lists every class above upstream\'s 0.5 call with its probability, in the chamois block, beside ClassyFire\'s labels and never merged with them (ClassyFire classifies the predicted SMILES); method upstream:chamois@0.2.2.',
      status: 'wrapped',
      statusNote: 'Off unless you ask for it: tick the CHAMOIS box in the launcher, run funsuite chemical-classification --chamois, or set chemical_classification.chamois.enabled: true. It runs locally: the upstream chamois command (GPL-3.0-or-later, run as a separate program in its own environment, workflow/envs/chamois.yaml; its model and Pfam HMMs ship inside the package) reads each antiSMASH region; nothing is sent anywhere. A run without it says "not requested" and leaves every chamois block null; a BGC without a usable region file says why.',
      citation: 'Larralde & Zeller (2025) bioRxiv',
      doi: '10.1101/2025.03.13.642868',
    },
    {
      name: 'ClassyFire',
      step: CHEMICAL_CLASSIFICATION,
      category: 'Chemical Classification',
      methodology: 'ChemOnt Rule-Based Chemical Ontology (ClassyFire REST service)',
      role: 'Assigns the ChemOnt hierarchy (Kingdom, Superclass, Class, Subclass, each with its chemont_id) to each predicted SMILES: RDKit InChIKey, entity lookup on the Fiehn HTTPS mirror then the Wishart origin, query submission on a miss; method upstream:classyfire@2.1.',
      status: 'wrapped',
      statusNote: 'The public ClassyFire services answer; nothing is computed locally. A BGC without SMILES, a skipped run, or a structure ClassyFire does not hold or cannot classify leaves the classyfire_* fields null (not_computed) with the reason recorded in the report. A partial structure (a SMILES with a wildcard atom for an unassigned module) is never looked up or submitted: the fields stay null and the record says why. The Fiehn mirror keeps one entity per skeleton: when no host holds the entity of a stereoisomer, the answer for the structure without its stereochemistry is accepted and flagged (matched_on stereo_free_inchikey, both InChIKeys kept), and the Chemical Classification views say so. Query submission follows the published API but is unverified live: the origin answered HTTP 500 to every submission on 2026-09-23.',
      citation: 'Djoumbou Feunang et al. (2016) J. Cheminform.',
      doi: '10.1186/s13321-016-0174-y',
    },
    {
      name: 'NPClassifier',
      step: CHEMICAL_CLASSIFICATION,
      category: 'Chemical Classification',
      methodology: 'Deep Neural Network Natural Product Taxonomy (upstream NP-Classifier, run locally)',
      role: 'Maps each predicted SMILES onto natural product pathways, superclasses and classes by calling upstream NP-Classifier\'s own function (its three Keras models, loaded once in a local driver process of the funsuite-npclassifier environment: no service, no network); method upstream:npclassifier@<commit>-zenodo-5068687.',
      status: 'wrapped',
      statusNote: 'Upstream\'s code and models run on this machine (installed by funsuite setup, pinned commit and Zenodo record); FunSuite computes nothing of its own. A BGC without SMILES, a skipped run, a SMILES upstream raises on or a driver failure leaves the npclassifier_* fields null (not_computed) with the reason recorded in the report. A partial structure (a SMILES with a wildcard atom for an unassigned module) is never classified: the fields stay null and the record says why.',
      citation: 'Kim et al. (2021) J. Nat. Prod.',
      doi: '10.1021/acs.jnatprod.1c00399',
    },

    // BIOACTIVITY & PROPERTIES TOOLS
    {
      name: 'PIKAChU',
      step: BIOACTIVITY_PROPERTIES,
      category: 'Molecular Properties',
      methodology: 'SMILES parsing & average molecular mass',
      role: 'Parses each predicted SMILES and reports its average molecular mass (method upstream:pikachu-chem@<version>).',
      status: 'wrapped',
      statusNote: 'Upstream pikachu-chem package. No mass is computed for a partial structure (a wildcard atom): a fragment has no molecular weight.',
      citation: 'Terlouw et al. (2022) J. Cheminform.',
      doi: '10.1186/s13321-022-00616-5',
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
    },
  ];

  const filteredTools = TOOLS_DATA.filter((tool) => {
    const matchesSearch =
      tool.name.toLowerCase().includes(searchQuery.toLowerCase()) ||
      tool.methodology.toLowerCase().includes(searchQuery.toLowerCase()) ||
      tool.role.toLowerCase().includes(searchQuery.toLowerCase()) ||
      tool.status.toLowerCase().includes(searchQuery.toLowerCase()) ||
      (tool.citation ?? '').toLowerCase().includes(searchQuery.toLowerCase());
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
          FunSuite-BGC-NP Pipeline Architecture
        </h1>
        <p className="text-sm text-slate-600 dark:text-slate-400 max-w-3xl leading-relaxed">
          Technical specifications, biological rationale and literature references for every tool of the five-step fungal discovery workflow, with an honest integration status: whether the upstream tool runs, a FunSuite heuristic stands in for it, or it is not integrated yet.
        </p>
      </div>

      {/* THE FIVE STEPS, in the catalogue's order (utils/steps.ts): badge and title from the catalogue */}
      <div className="space-y-6">
        <h2 className="text-xl font-bold text-slate-900 dark:text-slate-100 flex items-center gap-2">
          <Layers className="w-5 h-5 text-emerald-600 dark:text-emerald-400" aria-hidden="true" />
          <span>Five-Step Pipeline Architecture</span>
        </h2>

        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
          {/* BGC MINING CARD */}
          <div className="p-6 rounded-2xl bg-white dark:bg-dark-900 border border-slate-200 dark:border-cyan-500/40 space-y-4 shadow-md dark:shadow-xl relative overflow-hidden">
            <div className="flex items-center justify-between">
              <span className="text-xs font-mono font-bold uppercase px-2.5 py-1 rounded bg-slate-100 dark:bg-dark-950 text-cyan-700 dark:text-cyan-400 border border-slate-300 dark:border-cyan-800">
                {stepBadge(BGC_MINING)}
              </span>
              <Dna className="w-5 h-5 text-cyan-600 dark:text-cyan-400" aria-hidden="true" />
            </div>
            <div>
              <h3 className="text-base font-bold text-slate-900 dark:text-slate-100">{stepTitle(BGC_MINING)}</h3>
              <p className="text-xs text-slate-600 dark:text-slate-400 mt-1">Multi-Tool Discovery, Consensus Merging &amp; GCFs</p>
            </div>
            <div className="text-xs text-slate-700 dark:text-slate-300 leading-relaxed space-y-2">
              <p>
                Combines profile HMMs (<strong className="text-cyan-700 dark:text-cyan-300">antiSMASH 8</strong>), fungal deep learning (<strong className="text-cyan-700 dark:text-cyan-300">f-BGM</strong>), curated-database mining (<strong className="text-cyan-700 dark:text-cyan-300">FunBGCeX</strong>) and the PF05141 anchor scan for isocyanide synthases (<strong className="text-cyan-700 dark:text-cyan-300">icsbgc</strong>, each anchor delimited by the upstream cassis.pl). <strong className="text-cyan-700 dark:text-cyan-300">Starfish</strong> finds Starship captains (captains on a Starship sequence, candidate captains in a whole genome: no element boundaries, those need other genomes). <strong className="text-cyan-700 dark:text-cyan-300">CASSIS</strong> delimits the cluster around each anchor gene you give.
              </p>
              <p>
                Candidates are merged by the FunSuite Consensus Merger (an in-house interval sweep recorded as <code className="font-mono">funsuite-heuristic:consensus-sweep</code>, not an external tool), searched against MIBiG and clustered into GCFs with <strong className="text-cyan-700 dark:text-cyan-300">BiG-SCAPE 2</strong>; <strong className="text-cyan-700 dark:text-cyan-300">CoreFinder</strong> is optional.
              </p>
            </div>
            <div className="pt-2 border-t border-slate-200 dark:border-slate-800 text-caption font-mono text-cyan-700 dark:text-cyan-400 font-semibold">
              Outputs: Consolidated BGCs &amp; GCF Networks
            </div>
          </div>

          {/* BGC ANNOTATE CARD: every job runs its runner (T266); no annotator is built yet */}
          <div className="p-6 rounded-2xl bg-white dark:bg-dark-900 border border-slate-200 dark:border-slate-600 space-y-4 shadow-md dark:shadow-xl relative overflow-hidden">
            <div className="flex items-center justify-between">
              <span className="text-xs font-mono font-bold uppercase px-2.5 py-1 rounded bg-slate-100 dark:bg-dark-950 text-slate-700 dark:text-slate-300 border border-slate-300 dark:border-slate-700">
                {stepBadge(BGC_ANNOTATE)}
              </span>
              <ScrollText className="w-5 h-5 text-slate-600 dark:text-slate-400" aria-hidden="true" />
            </div>
            <div>
              <h3 className="text-base font-bold text-slate-900 dark:text-slate-100">{stepTitle(BGC_ANNOTATE)}</h3>
              <p className="text-xs text-slate-600 dark:text-slate-400 mt-1">Roles, Evidence Levels &amp; Integrity per Gene</p>
            </div>
            <div className="text-xs text-slate-700 dark:text-slate-300 leading-relaxed space-y-2">
              <p>
                Annotates every gene of each consolidated BGC (no flank genes): a role such as scaffold biosynthesis, tailoring, transport or regulation, an evidence level from E1 to E5 and the integrity of its catalytic sites, from the evidence of the mining tools and of annotation tools of its own. It starts after {stepTitle(BGC_MINING)} and runs beside {stepTitle(CHEMICAL_STRUCTURE)}.
              </p>
              <p>
                <strong className="text-slate-900 dark:text-slate-100">Annotators so far:</strong> every job runs <code className="font-mono">funsuite bgc-annotate</code> beside {stepTitle(CHEMICAL_STRUCTURE)}: the antiSMASH harvest, InterProScan 6 with every member installed (GO terms and pathways) and SMIPS on the proteins of the consolidated BGCs only (no genome-wide run), the consolidation context, characterized references (DIAMOND against MIBiG, MITE, Swiss-Prot Fungi and FunBGCs), orthology, KEGG, COG, GO and EC (eggNOG-mapper v3 with eggNOG 7), KEGG orthologs at each KO's own score threshold (KofamScan with the KOfam profiles), CAZyme families and subfamilies (run_dbcan, a family when two of its three methods agree), peptidase families (DIAMOND against MEROPS), transporter classes and substrates (DIAMOND against TCDB, and the nearest TC prototype of ConTP 1.0.0, run locally: a vote for the role transport that sets no level), localization, transcription factors, the integrity of catalytic sites (cited residue rules on HMM alignments) and cytochrome P450 groups (PANTHER families, project groups by MMseqs2, CYP51/CYP61 housekeeping classes, P450-reductase fusions) and EC numbers predicted from the sequence (HIT-EC 2.0.0, run locally, a vote that sets no role and no level), virulence phenotypes of PHI-base 4.19 and curated virulence families (a statement beside the role, for the host context you declare) write evidence tables; then reconciliation turns that evidence into one role, one evidence level (E1 to E5) and a template summary per gene, and counts per role and level per BGC, written in bgc_annotate.json. Its specification is <code className="font-mono [overflow-wrap:anywhere]">docs/bgc_annotate.md</code>.
              </p>
            </div>
            <div className="pt-2 border-t border-slate-200 dark:border-slate-800 text-caption font-mono text-slate-700 dark:text-slate-300 font-semibold">
              Outputs: bgc_annotate.json, evidence/*.tsv, interproscan/
            </div>
          </div>

          {/* CHEMICAL STRUCTURE CARD */}
          <div className="p-6 rounded-2xl bg-white dark:bg-dark-900 border border-slate-200 dark:border-emerald-500/40 space-y-4 shadow-md dark:shadow-xl relative overflow-hidden">
            <div className="flex items-center justify-between">
              <span className="text-xs font-mono font-bold uppercase px-2.5 py-1 rounded bg-slate-100 dark:bg-dark-950 text-emerald-700 dark:text-emerald-400 border border-slate-300 dark:border-emerald-800">
                {stepBadge(CHEMICAL_STRUCTURE)}
              </span>
              <Binary className="w-5 h-5 text-emerald-600 dark:text-emerald-400" aria-hidden="true" />
            </div>
            <div>
              <h3 className="text-base font-bold text-slate-900 dark:text-slate-100">{stepTitle(CHEMICAL_STRUCTURE)}</h3>
              <p className="text-xs text-slate-600 dark:text-slate-400 mt-1">Structure routing, Stachelhaus-NN, RAIChU &amp; BGC-MAP</p>
            </div>
            <div className="text-xs text-slate-700 dark:text-slate-300 leading-relaxed space-y-2">
              <p>
                The <strong className="text-emerald-700 dark:text-emerald-300">structure route</strong> of each core enzyme decides what runs: only a collinear NRPS goes on to structure generation; NRPS-like enzymes and fungal RiPP precursors report building blocks without a structure; polyketide synthases, terpene synthases and the other routes get none.
              </p>
              <p>
                Specificities harvested from <strong className="text-emerald-700 dark:text-emerald-300">antiSMASH</strong>, completed for unassigned A domains by the <strong className="text-emerald-700 dark:text-emerald-300">Stachelhaus-NN</strong> code matcher (a FunSuite heuristic) or, with the maspr engine, called by the upstream <strong className="text-emerald-700 dark:text-emerald-300">MASPR</strong> predictor, and read by <strong className="text-emerald-700 dark:text-emerald-300">PARAS</strong> (on by default, first in the order while its vote fraction is at or above a provisional 0.60). Each A domain records the substrate called and the one drawn; the drawn ones feed into <strong className="text-emerald-700 dark:text-emerald-300">RAIChU</strong> to synthesize 2D SMILES and vector SVGs, scored by <strong className="text-emerald-700 dark:text-emerald-300">BGC-MAP</strong> cross-modal matching.
              </p>
            </div>
            <div className="pt-2 border-t border-slate-200 dark:border-slate-800 text-caption font-mono text-emerald-700 dark:text-emerald-400 font-semibold">
              Outputs: 2D SMILES, Cyclic Scaffolds &amp; SVG Diagrams
            </div>
          </div>

          {/* CHEMICAL CLASSIFICATION CARD */}
          <div className="p-6 rounded-2xl bg-white dark:bg-dark-900 border border-slate-200 dark:border-purple-500/40 space-y-4 shadow-md dark:shadow-xl relative overflow-hidden">
            <div className="flex items-center justify-between">
              <span className="text-xs font-mono font-bold uppercase px-2.5 py-1 rounded bg-slate-100 dark:bg-dark-950 text-purple-700 dark:text-purple-400 border border-slate-300 dark:border-purple-800">
                {stepBadge(CHEMICAL_CLASSIFICATION)}
              </span>
              <Layers className="w-5 h-5 text-purple-600 dark:text-purple-400" aria-hidden="true" />
            </div>
            <div>
              <h3 className="text-base font-bold text-slate-900 dark:text-slate-100">{stepTitle(CHEMICAL_CLASSIFICATION)}</h3>
              <p className="text-xs text-slate-600 dark:text-slate-400 mt-1">MIBiG-hit Class &amp; Rule-Based Class</p>
            </div>
            <div className="text-xs text-slate-700 dark:text-slate-300 leading-relaxed space-y-2">
              <p>
                For every cluster, whether or not it has a structure: the MIBiG-hit class is copied from the {stepTitle(BGC_MINING)} top hit and a FunSuite string rule adds a coarse class label.
              </p>
              <p>
                <strong className="text-purple-700 dark:text-purple-300">NPClassifier</strong> classifies each predicted SMILES into natural-product pathway, superclass and class with upstream NP-Classifier, run locally (its three Keras models in one driver process, no service and no network; <code className="font-mono">upstream:npclassifier@&lt;commit&gt;-zenodo-5068687</code>). <strong className="text-purple-700 dark:text-purple-300">ClassyFire</strong> classifies the same SMILES into the ChemOnt kingdom, superclass, class and subclass through its REST service (RDKit InChIKey lookup on the Fiehn mirror, then the Wishart origin; <code className="font-mono">upstream:classyfire@2.1</code>), each label with its <code className="font-mono">chemont_id</code>; a structure it does not hold leaves the fields <code className="font-mono">null</code> (<code className="font-mono">not_computed</code>).
              </p>
              <p>
                <strong className="text-purple-700 dark:text-purple-300">CHAMOIS</strong> is optional and off by default: only if you ask for it does the upstream <code className="font-mono">chamois</code> command predict ChemOnt classes from the genes of each BGC region, locally (nothing is sent anywhere). Its classes appear beside ClassyFire&apos;s labels, never merged with them.
              </p>
            </div>
            <div className="pt-2 border-t border-slate-200 dark:border-slate-800 text-caption font-mono text-purple-700 dark:text-purple-400 font-semibold">
              Outputs: Biosynthetic Class Probabilities &amp; Class Labels
            </div>
          </div>

          {/* BIOACTIVITY & PROPERTIES CARD */}
          <div className="p-6 rounded-2xl bg-white dark:bg-dark-900 border border-slate-200 dark:border-amber-500/40 space-y-4 shadow-md dark:shadow-xl relative overflow-hidden">
            <div className="flex items-center justify-between">
              <span className="text-xs font-mono font-bold uppercase px-2.5 py-1 rounded bg-slate-100 dark:bg-dark-950 text-amber-700 dark:text-amber-400 border border-slate-300 dark:border-amber-800">
                {stepBadge(BIOACTIVITY_PROPERTIES)}
              </span>
              <Activity className="w-5 h-5 text-amber-700 dark:text-amber-400" aria-hidden="true" />
            </div>
            <div>
              <h3 className="text-base font-bold text-slate-900 dark:text-slate-100">{stepTitle(BIOACTIVITY_PROPERTIES)}</h3>
              <p className="text-xs text-slate-600 dark:text-slate-400 mt-1">PIKAChU Molecular Weight</p>
            </div>
            <div className="text-xs text-slate-700 dark:text-slate-300 leading-relaxed space-y-2">
              <p>
                <strong className="text-amber-700 dark:text-amber-300">PIKAChU</strong> parses each predicted SMILES and reports its average molecular mass; <strong className="text-amber-700 dark:text-amber-300">ADMET-AI</strong> (the upstream <code className="font-mono">admet_predict</code> command) fills logP, TPSA, HBD/HBA, QED and Lipinski violations and keeps its 41 TDC ADMET endpoints in <code className="font-mono">metadata.admet_ai</code>. <strong className="text-amber-700 dark:text-amber-300">Deep-PK</strong> is optional and off by default: only if you ask for it are the predicted structures sent to its external server (University of Queensland), and its 73 endpoints then appear beside ADMET-AI's, never merged.
              </p>
              <p>
                Rotatable bonds and the bioactivity propensity scores are <code className="font-mono">null</code> (<code className="font-mono">not_computed</code>): no tool produces them. The ADMET-AI fields are <code className="font-mono">null</code> too when it is skipped or cannot parse the SMILES.
              </p>
            </div>
            <div className="pt-2 border-t border-slate-200 dark:border-slate-800 text-caption font-mono text-amber-700 dark:text-amber-400 font-semibold">
              Outputs: Molecular Weight per Predicted Structure
            </div>
          </div>
        </div>
      </div>

      {/* WEB RUNS SET NO THRESHOLD, AND EACH JOB RECORDS THE ONES IT USED (T126, decision 21) */}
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
            The launcher cannot set a threshold. Every web job runs each tool on its documented default: the BiG-SCAPE cutoff and classify mode, the MIBiG E-value, the consensus overlap and tier limits, the farthest a starfish captain may lie from a BGC, the f-BGM, FunBGCeX, CASSIS and icsBGC cut-offs, and the service settings of {stepTitle(CHEMICAL_CLASSIFICATION)} and {stepTitle(BIOACTIVITY_PROPERTIES)}. The launcher has no control for them and the server reads none from a request.
          </p>
          <p>
            Each job says which values it used. The dataset a web job writes holds them in <code className="font-mono">metadata.parameters</code> of <code className="font-mono [overflow-wrap:anywhere]">results/&lt;sample&gt;/consolidated/fungi_bgc_consolidated.json</code> (also in the ZIP download), and the job log lists them after the pre-flight (the <code className="font-mono">[parameters]</code> lines). Results made by <code className="font-mono">funsuite bgc-mining</code> or Snakemake carry a shorter record of what their consolidation was asked (the BGC Mining part only: the tools asked for, the MIBiG search, BiG-SCAPE and CoreFinder, and the consolidation&apos;s numbers), and results written before this record existed do not carry it: their thresholds are the command line and <code className="font-mono">config/config.yaml</code>.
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

      {/* INTERACTIVE TOOL MATRIX WITH SCIENTIFIC DOIS */}
      <div className="space-y-4 pt-4">
        <div className="flex flex-col md:flex-row items-start md:items-center justify-between gap-4">
          <div>
            <h2 className="text-xl font-bold text-slate-900 dark:text-slate-100 flex items-center gap-2">
              <Cpu className="w-5 h-5 text-cyan-600 dark:text-cyan-400" aria-hidden="true" />
              <span>Tool Encyclopedia, Integration Status &amp; References</span>
            </h2>
            <p className="text-xs text-slate-600 dark:text-slate-400">
              Search by tool name, method, role or status. Each row states whether the upstream tool runs (wrapped), FunSuite code stands in for it (heuristic) or nothing runs (not integrated), and links to the publication or preprint its DOI resolves to.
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
                    <td className="px-5 py-4 font-bold text-slate-900 dark:text-slate-100 whitespace-nowrap">
                      {tool.name}
                    </td>
                    <td className="px-4 py-4 whitespace-nowrap font-mono">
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
                    <td className="px-4 py-4 text-slate-600 dark:text-slate-400 font-mono text-caption">
                      {tool.methodology}
                    </td>
                    <td className="px-5 py-4 text-slate-700 dark:text-slate-300 leading-relaxed">
                      {tool.role}
                    </td>
                    <td className="px-5 py-4">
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

      {/* SCIENTIFIC FOUNDATIONS SECTION */}
      <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-4 gap-6 pt-4 border-t border-slate-200 dark:border-slate-800">
        <div className="bg-white dark:bg-dark-900 border border-slate-200 dark:border-slate-800 rounded-2xl p-5 space-y-2 shadow-sm">
          <h3 className="text-sm font-bold text-emerald-700 dark:text-emerald-400">1. Structure Routing</h3>
          <p className="text-xs text-slate-600 dark:text-slate-400 leading-relaxed">
            A collinear NRPS follows deterministic logic modeled from antiSMASH specificities, the Stachelhaus-NN code matcher and RAIChU, and its route is Assembled. NRPS-like enzymes and fungal RiPP precursors are Partial (building blocks only). Iterative and hybrid polyketide synthases recycle active sites and get no assembled structure: their route is Homology analog, and the closest characterised cluster is recorded when one is found.
          </p>
        </div>

        <div className="bg-white dark:bg-dark-900 border border-slate-200 dark:border-slate-800 rounded-2xl p-5 space-y-2 shadow-sm">
          <h3 className="text-sm font-bold text-purple-700 dark:text-purple-400">2. Classification of the Predicted Structure</h3>
          <p className="text-xs text-slate-600 dark:text-slate-400 leading-relaxed">
            NPClassifier and ClassyFire classify a predicted SMILES, so only a cluster with a whole structure gets their labels. A cluster without one keeps the MIBiG-hit class and the FunSuite rule-based class, and the page says why it has no structure.
          </p>
        </div>

        <div className="bg-white dark:bg-dark-900 border border-slate-200 dark:border-slate-800 rounded-2xl p-5 space-y-2 shadow-sm">
          <h3 className="text-sm font-bold text-amber-700 dark:text-amber-400">3. Bioactivity: Not Yet Predicted</h3>
          <p className="text-xs text-slate-600 dark:text-slate-400 leading-relaxed">
            No bioactivity-propensity predictor is wired. The {stepTitle(BIOACTIVITY_PROPERTIES)} step reports the PIKAChU molecular weight and the ADMET-AI physicochemical/ADMET profile of each predicted structure, plus the Deep-PK endpoints when you opt in (they are sent to an external server); the propensity scores stay <code className="font-mono">null</code> until a real predictor is integrated.
          </p>
        </div>
        <div className="bg-white dark:bg-dark-900 border border-slate-200 dark:border-slate-800 rounded-2xl p-5 space-y-2 shadow-sm">
          <h3 className="text-sm font-bold text-rose-700 dark:text-rose-400">4. Virulence: Two Host Tracks</h3>
          <p className="text-xs text-slate-600 dark:text-slate-400 leading-relaxed">
            Virulence is a statement recorded beside a gene&apos;s role, never a role: the gene keeps its role, class, EC numbers and evidence level whatever it says. Plant and animal hosts are different tracks, and the host context of the sample (plant, animal, both, or not declared) is a value you give; FunSuite never infers it from the organism. A tool that needs a declared host is not requested under an undeclared one, and the host context shown on the {stepTitle(BGC_ANNOTATE)} page lists, as a tooltip, the tools that were not requested with the reason the report records. No validated host-matched effector predictor exists for human or animal-pathogenic fungi: on the animal track the evidence shown is curated-reference (PHI-base) and family evidence. A PHI-base hit is the phenotype of a mutant in a stated pathogen and host; a tested negative is evidence against, shown with its species and PubMed id. The Effector candidate chip exists on the plant track only. A Starship position says a gene or cluster lies within an element of the sequence analysed, and nothing about how it got there.
          </p>
        </div>
        <div className="bg-white dark:bg-dark-900 border border-slate-200 dark:border-slate-800 rounded-2xl p-5 space-y-2 shadow-sm md:col-span-2 xl:col-span-4">
          <h3 className="text-sm font-bold text-purple-700 dark:text-purple-400">5. Resistance: Self-Resistance Is Not Antifungal Susceptibility</h3>
          <p className="text-xs text-slate-600 dark:text-slate-400 leading-relaxed">
            A Resistance candidates list on the {stepTitle(BGC_ANNOTATE)} page is a hypothesis about a cluster: a conserved single-copy gene of the cluster that has a second copy outside every cluster, which is how a cluster can protect its producer from its own product. It is recorded beside the role and sets no role, protein class or evidence level. Self-resistance candidates concern a cluster&apos;s own product. They are not antifungal-susceptibility predictions and say nothing about clinical resistance, and FunSuite does not annotate how a strain responds to antifungal drugs: it calls no CYP51A, FKS1 or other marker of a strain. The test needs the second copy to be in the sequence analysed, so a Gene Prediction single sequence whose clusters hold a copy of such a gene is not assessable, because the second copy would be in the host genome: the step page shows &quot;not assessable&quot; where a genome shows a count, because undefined is not negative. A genome with no candidate shows 0, and so does a single sequence whose clusters hold no copy of such a gene, since the test cannot fire on it whatever the host genome holds. The tooltip of that value, and of the Resistance candidates heading, says so. A BUSCO marker is a proxy for essentiality, not essentiality, and its OrthoDB description describes the marker&apos;s group, never the function of the gene. A documented target family is a configuration documented elsewhere (the compound, the species, the kind of evidence and the reference), never the mode of action of this cluster&apos;s product. A match to a bacterial AMR profile (Resfams) is a resemblance to a bacterial model and informs no level. Efflux pumps are annotated as transport.
          </p>
        </div>
      </div>
    </div>
  );
};
