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
} from 'lucide-react';

interface ToolSpec {
  name: string;
  step: string;
  category: string;
  methodology: string;
  role: string;
  citation: string;
  doi: string;
  doiUrl: string;
}

export const AboutPipelinePage: React.FC<{ navigate?: (route: string) => void }> = () => {
  const [searchQuery, setSearchQuery] = useState('');
  const [categoryFilter, setCategoryFilter] = useState('ALL');

  const TOOLS_DATA: ToolSpec[] = [
    // STEP 1 TOOLS
    {
      name: 'antiSMASH 8.0',
      step: 'Step 1',
      category: 'BGC Identification',
      methodology: 'Profile HMMs, Rule Engine & ClusterBlast',
      role: 'Primary core BGC identification tuned for fungal models with automated Pfam/NRPS-PKS domain prediction and KnownClusterBlast similarity.',
      citation: 'Blin et al. (2024) Nucleic Acids Res.',
      doi: '10.1093/nar/gkae304',
      doiUrl: 'https://doi.org/10.1093/nar/gkae304',
    },
    {
      name: 'f-BGM',
      step: 'Step 1',
      category: 'BGC Identification',
      methodology: 'Fungal Deep Learning (f-DLC & f-ESM2)',
      role: 'Deep-learning classifier specifically trained on fungal genomic repertoires to capture atypical or non-canonical BGCs.',
      citation: 'Zhang et al. (2023) Brief. Bioinform.',
      doi: '10.1093/bib/bbad191',
      doiUrl: 'https://doi.org/10.1093/bib/bbad191',
    },
    {
      name: 'CoreFinder',
      step: 'Step 1',
      category: 'Core Enzyme Classification',
      methodology: 'ESM-2 + RoBERTa Transformer Token Classifier',
      role: 'Post-consolidation token classification identifying core biosynthetic enzymes, tailoring enzymes, and border delimiters across fungal BGCs.',
      citation: 'Navarro-Muñoz et al. (2024) Bioinformatics',
      doi: '10.1093/bioinformatics/btae641',
      doiUrl: 'https://doi.org/10.1093/bioinformatics/btae641',
    },
    {
      name: 'TOUCAN',
      step: 'Step 1',
      category: 'BGC Identification',
      methodology: 'Supervised Sliding-Window ML on Pfam Profiles',
      role: 'Supervised machine learning (Random Forest, MLP, Logit) trained on fungal genomic data detecting co-occurring Pfam domains.',
      citation: 'Vesth et al. (2018) Nucleic Acids Res.',
      doi: '10.1093/nar/gky851',
      doiUrl: 'https://doi.org/10.1093/nar/gky851',
    },
    {
      name: 'funbgcex',
      step: 'Step 1',
      category: 'BGC Identification',
      methodology: 'Curated FunBGCs Database & Domain-Less HMMs',
      role: 'Extracts fungal BGCs encoding novel enzymes that lack detectable Pfam domains and escape canonical rule-based detectors.',
      citation: 'Matsuda et al. (2024) Brief. Bioinform.',
      doi: '10.1093/bib/bbae491',
      doiUrl: 'https://doi.org/10.1093/bib/bbae491',
    },
    {
      name: 'ICS BGC Finder',
      step: 'Step 1',
      category: 'BGC Identification',
      methodology: 'Promoter-Motif & Syntenic Pipeline',
      role: 'Purpose-built discovery pipeline for isocyanide synthase (ICS - PF05141) BGCs, a chemically unique class not covered by standard rules.',
      citation: 'Nickles et al. (2023) J. Nat. Prod.',
      doi: '10.1021/acs.jnatprod.2c00918',
      doiUrl: 'https://doi.org/10.1021/acs.jnatprod.2c00918',
    },
    {
      name: 'CASSIS & SMIPS',
      step: 'Step 1',
      category: 'Border Delimitation',
      methodology: 'Promoter-Motif Analysis & Island-Gap Heuristics',
      role: 'Determines precise fungal BGC physical boundaries by identifying shared transcription-factor binding motifs and anchor enzyme signatures.',
      citation: 'Wolf et al. (2016) Nucleic Acids Res.',
      doi: '10.1093/nar/gkw367',
      doiUrl: 'https://doi.org/10.1093/nar/gkw367',
    },
    {
      name: 'Starfish (Starships)',
      step: 'Step 1',
      category: 'Mobilome & HGT',
      methodology: 'Captain Profile HMMs & TIR/TSD Repeat Scans',
      role: 'Detects fungal giant mobile elements (Starships) and flags cargo BGCs mobilized by horizontal gene transfer.',
      citation: 'Gluck-Thaler et al. (2022) PNAS',
      doi: '10.1073/pnas.2215682120',
      doiUrl: 'https://doi.org/10.1073/pnas.2215682120',
    },
    {
      name: 'comBGC',
      step: 'Step 1',
      category: 'Consensus Merging',
      methodology: 'Sweeping Window Consensus Engine',
      role: 'Synthesizes multi-tool predictions into a unified, non-redundant consensus BGC database with calculated consensus tiers (High, Medium, Low).',
      citation: 'Pfeiffer et al. (2022) Bioinformatics',
      doi: '10.1093/bioinformatics/btac585',
      doiUrl: 'https://doi.org/10.1093/bioinformatics/btac585',
    },
    {
      name: 'BiG-SCAPE 2.0',
      step: 'Step 1',
      category: 'GCF Clustering',
      methodology: 'Biosynthetic Gene Similarity Distance Networks',
      role: 'Calculates pairwise distances across BGC domain architectures to group clusters into Gene Cluster Families (GCFs) linked to MIBiG.',
      citation: 'Navarro-Muñoz et al. (2020) Nat. Chem. Biol.',
      doi: '10.1038/s41589-019-0400-9',
      doiUrl: 'https://doi.org/10.1038/s41589-019-0400-9',
    },

    // STEP 2 TOOLS
    {
      name: 'MASPR',
      step: 'Step 2',
      category: 'Structure Prediction',
      methodology: 'Meta ESM-2 150M Transformer Embeddings',
      role: 'Predicts NRPS Adenylation (A) domain amino acid substrate specificities across 40 substrate classes with calibrated deep learning confidence.',
      citation: 'Shi et al. (2024) J. Chem. Inf. Model.',
      doi: '10.1021/acs.jcim.4c00084',
      doiUrl: 'https://doi.org/10.1021/acs.jcim.4c00084',
    },
    {
      name: 'RAIChU',
      step: 'Step 2',
      category: 'Structure Prediction',
      methodology: 'Reaction Assessment by In Silico Chemical Understanding',
      role: 'Simulates collinear enzymatic assembly, tailoring reactions, and thioesterase macrocyclization to synthesize 2D SMILES and publication SVG diagrams.',
      citation: 'The Dragon Master & Medema (2024) J. Cheminform.',
      doi: '10.1186/s13321-024-00898-x',
      doiUrl: 'https://doi.org/10.1186/s13321-024-00898-x',
    },
    {
      name: 'Fungal RiPP Engine',
      step: 'Step 2',
      category: 'Structure Prediction',
      methodology: '6-Frame smORF Scanning & Tailoring Peptidase Cleavage',
      role: 'Native fungal RiPP precursor hunter identifying core peptides (MSDIN amatoxins/phallotoxins, dikaritins, borosins) with RAIChU cyclic SMILES synthesis.',
      citation: 'Tietz et al. (2017) Nat. Chem. Biol.',
      doi: '10.1038/nchembio.2319',
      doiUrl: 'https://doi.org/10.1038/nchembio.2319',
    },
    {
      name: 'BGC-MAP',
      step: 'Step 2',
      category: 'Structure Matching',
      methodology: 'ESM-2 650M Cross-Modal Attention Ensemble',
      role: 'Cross-modal 9-model neural ensemble scoring the match probability P(SMILES | BGC) between candidate chemical structures and cluster sequences.',
      citation: 'EvoCatalysis (2026) J. Chem. Inf. Model.',
      doi: '10.1021/acs.jcim.5c02082',
      doiUrl: 'https://doi.org/10.1021/acs.jcim.5c02082',
    },

    // STEP 3 TOOLS
    {
      name: 'ClassyFire',
      step: 'Step 3',
      category: 'Chemical Classification',
      methodology: 'ChemOnt Rule-Based Chemical Ontology',
      role: 'Assigns hierarchical chemical taxonomies (Kingdom, Superclass, Class, Subclass) from predicted SMILES structures.',
      citation: 'Djoumbou Feunang et al. (2016) J. Cheminform.',
      doi: '10.1186/s13321-016-0174-y',
      doiUrl: 'https://doi.org/10.1186/s13321-016-0174-y',
    },
    {
      name: 'NPClassifier',
      step: 'Step 3',
      category: 'Chemical Classification',
      methodology: 'Graph Neural Network Natural Product Taxonomy',
      role: 'Deep-learning structural classifier mapping candidate natural product SMILES onto biosynthetic pathways, superclasses, and classes.',
      citation: 'Kim et al. (2021) J. Nat. Prod.',
      doi: '10.1021/acs.jnatprod.1c00399',
      doiUrl: 'https://doi.org/10.1021/acs.jnatprod.1c00399',
    },
    {
      name: 'BGC-MAC',
      step: 'Step 3',
      category: 'Biosynthetic Classification',
      methodology: 'ESM-2 650M Multi-Attention Biosynthetic Ensemble',
      role: 'Predicts 6 primary biosynthetic classes (NRP, Polyketide, Terpene, RiPP, Saccharide, Other) directly from regional BGC sequence representations.',
      citation: 'EvoCatalysis (2026) J. Chem. Inf. Model.',
      doi: '10.1021/acs.jcim.5c02082',
      doiUrl: 'https://doi.org/10.1021/acs.jcim.5c02082',
    },

    // STEP 4 TOOLS
    {
      name: 'ADMET-AI',
      step: 'Step 4',
      category: 'ADMET & Drug-likeness',
      methodology: 'Message Passing Chemprop Graph Neural Network',
      role: 'High-throughput chemical profiling calculating 41 ADMET pharmacokinetic and toxicity properties from 2D molecular graphs.',
      citation: 'Swanson et al. (2024) J. Chem. Inf. Model.',
      doi: '10.1021/acs.jcim.3c01747',
      doiUrl: 'https://doi.org/10.1021/acs.jcim.3c01747',
    },
    {
      name: 'Deep-PK',
      step: 'Step 4',
      category: 'Pharmacokinetics & Toxicity',
      methodology: 'Deep Graph Convolutional Neural Networks',
      role: 'Evaluates absorption, distribution, metabolism, excretion, and toxicity parameters with calibrated uncertainty estimation.',
      citation: 'BioSig (2024) Bioinformatics',
      doi: '10.1093/bioinformatics/btae120',
      doiUrl: 'https://doi.org/10.1093/bioinformatics/btae120',
    },
    {
      name: 'Riedling et al. Model',
      step: 'Step 4',
      category: 'Fungal Bioactivity',
      methodology: 'Fungal-Adapted Machine Learning Classifier',
      role: 'Predicts secondary metabolite bioactivity propensities specifically calibrated to fungal evolutionary and ecological contexts.',
      citation: 'Riedling et al. (2023) J. Nat. Prod.',
      doi: '10.1021/acs.jnatprod.3c00427',
      doiUrl: 'https://doi.org/10.1021/acs.jnatprod.3c00427',
    },
  ];

  const filteredTools = TOOLS_DATA.filter((tool) => {
    const matchesSearch =
      tool.name.toLowerCase().includes(searchQuery.toLowerCase()) ||
      tool.methodology.toLowerCase().includes(searchQuery.toLowerCase()) ||
      tool.role.toLowerCase().includes(searchQuery.toLowerCase()) ||
      tool.citation.toLowerCase().includes(searchQuery.toLowerCase());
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
          Detailed technical specifications, biological rationale, and academic literature citations for all tools integrated into the four-step fungal discovery workflow.
        </p>
      </div>

      {/* 4-STEP VERTICAL WORKFLOW TIMELINE */}
      <div className="space-y-6">
        <h2 className="text-xl font-bold text-slate-900 dark:text-slate-100 flex items-center gap-2">
          <Layers className="w-5 h-5 text-emerald-600 dark:text-emerald-400" aria-hidden="true" />
          <span>Sequential 4-Step Pipeline Architecture</span>
        </h2>

        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-6">
          {/* STEP 1 CARD */}
          <div className="p-6 rounded-2xl bg-white dark:bg-dark-900 border border-slate-200 dark:border-cyan-500/40 space-y-4 shadow-md dark:shadow-xl relative overflow-hidden">
            <div className="flex items-center justify-between">
              <span className="text-xs font-mono font-bold px-2.5 py-1 rounded bg-slate-100 dark:bg-dark-950 text-cyan-700 dark:text-cyan-400 border border-slate-300 dark:border-cyan-800">
                STEP 1
              </span>
              <Dna className="w-5 h-5 text-cyan-600 dark:text-cyan-400" aria-hidden="true" />
            </div>
            <div>
              <h3 className="text-base font-bold text-slate-900 dark:text-slate-100">BGC Mining &amp; Annotation</h3>
              <p className="text-xs text-slate-600 dark:text-slate-400 mt-1">Multi-Tool Discovery, Border Consolidation &amp; GCFs</p>
            </div>
            <div className="text-xs text-slate-700 dark:text-slate-300 leading-relaxed space-y-2">
              <p>
                Deploys a multi-model ensemble combining profile HMMs (<strong className="text-cyan-700 dark:text-cyan-300">antiSMASH 8</strong>), fungal transformers (<strong className="text-cyan-700 dark:text-cyan-300">f-BGM</strong>), novel domain mining (<strong className="text-cyan-700 dark:text-cyan-300">funbgcex</strong>), and promoter motifs (<strong className="text-cyan-700 dark:text-cyan-300">CASSIS</strong>, <strong className="text-cyan-700 dark:text-cyan-300">ICS BGC</strong>).
              </p>
              <p>
                Mobile cargo BGCs are flagged by <strong className="text-cyan-700 dark:text-cyan-300">Starfish</strong>, unified via <strong className="text-cyan-700 dark:text-cyan-300">comBGC</strong>, and clustered into GCFs with <strong className="text-cyan-700 dark:text-cyan-300">BiG-SCAPE 2.0</strong>.
              </p>
            </div>
            <div className="pt-2 border-t border-slate-200 dark:border-slate-800 text-caption font-mono text-cyan-700 dark:text-cyan-400 font-semibold">
              Outputs: Consolidated BGCs &amp; GCF Networks
            </div>
          </div>

          {/* STEP 2 CARD */}
          <div className="p-6 rounded-2xl bg-white dark:bg-dark-900 border border-slate-200 dark:border-emerald-500/40 space-y-4 shadow-md dark:shadow-xl relative overflow-hidden">
            <div className="flex items-center justify-between">
              <span className="text-xs font-mono font-bold px-2.5 py-1 rounded bg-slate-100 dark:bg-dark-950 text-emerald-700 dark:text-emerald-400 border border-slate-300 dark:border-emerald-800">
                STEP 2
              </span>
              <Binary className="w-5 h-5 text-emerald-600 dark:text-emerald-400" aria-hidden="true" />
            </div>
            <div>
              <h3 className="text-base font-bold text-slate-900 dark:text-slate-100">Chemical Structure Prediction</h3>
              <p className="text-xs text-slate-600 dark:text-slate-400 mt-1">Tractability Gate, RAIChU &amp; BGC-MAP</p>
            </div>
            <div className="text-xs text-slate-700 dark:text-slate-300 leading-relaxed space-y-2">
              <p>
                The <strong className="text-emerald-700 dark:text-emerald-300">Tractability Gate</strong> filters collinear assembly-line enzymes (NRPS, Type I PKS, Hybrids) and RiPP precursor smORFs into deterministic structure generation.
              </p>
              <p>
                Specificities predicted by <strong className="text-emerald-700 dark:text-emerald-300">MASPR</strong> and <strong className="text-emerald-700 dark:text-emerald-300">antiSMASH</strong> feed into <strong className="text-emerald-700 dark:text-emerald-300">RAIChU</strong> to synthesize 2D SMILES and vector SVGs, validated by <strong className="text-emerald-700 dark:text-emerald-300">BGC-MAP</strong> cross-modal matching.
              </p>
            </div>
            <div className="pt-2 border-t border-slate-200 dark:border-slate-800 text-caption font-mono text-emerald-700 dark:text-emerald-400 font-semibold">
              Outputs: 2D SMILES, Cyclic Scaffolds &amp; SVG Diagrams
            </div>
          </div>

          {/* STEP 3 CARD */}
          <div className="p-6 rounded-2xl bg-white dark:bg-dark-900 border border-slate-200 dark:border-purple-500/40 space-y-4 shadow-md dark:shadow-xl relative overflow-hidden">
            <div className="flex items-center justify-between">
              <span className="text-xs font-mono font-bold px-2.5 py-1 rounded bg-slate-100 dark:bg-dark-950 text-purple-700 dark:text-purple-400 border border-slate-300 dark:border-purple-800">
                STEP 3
              </span>
              <Layers className="w-5 h-5 text-purple-600 dark:text-purple-400" aria-hidden="true" />
            </div>
            <div>
              <h3 className="text-base font-bold text-slate-900 dark:text-slate-100">Chemical Classification</h3>
              <p className="text-xs text-slate-600 dark:text-slate-400 mt-1">Dual SMILES &amp; BGC Sequence Taxonomy</p>
            </div>
            <div className="text-xs text-slate-700 dark:text-slate-300 leading-relaxed space-y-2">
              <p>
                From predicted SMILES: <strong className="text-purple-700 dark:text-purple-300">ClassyFire</strong> assigns ChemOnt chemical ontology, and <strong className="text-purple-700 dark:text-purple-300">NPClassifier</strong> predicts natural product pathways and superclasses.
              </p>
              <p>
                Directly from BGC sequences: <strong className="text-purple-700 dark:text-purple-300">BGC-MAC</strong> uses a 9-model multi-attention ensemble to evaluate 6 primary biosynthetic classes, bypassing SMILES limitations for iterative clusters.
              </p>
            </div>
            <div className="pt-2 border-t border-slate-200 dark:border-slate-800 text-caption font-mono text-purple-700 dark:text-purple-400 font-semibold">
              Outputs: Hierarchical Taxonomy &amp; Biosynthetic Classes
            </div>
          </div>

          {/* STEP 4 CARD */}
          <div className="p-6 rounded-2xl bg-white dark:bg-dark-900 border border-slate-200 dark:border-amber-500/40 space-y-4 shadow-md dark:shadow-xl relative overflow-hidden">
            <div className="flex items-center justify-between">
              <span className="text-xs font-mono font-bold px-2.5 py-1 rounded bg-slate-100 dark:bg-dark-950 text-amber-700 dark:text-amber-400 border border-slate-300 dark:border-amber-800">
                STEP 4
              </span>
              <Activity className="w-5 h-5 text-amber-600 dark:text-amber-400" aria-hidden="true" />
            </div>
            <div>
              <h3 className="text-base font-bold text-slate-900 dark:text-slate-100">Bioactivity &amp; Properties</h3>
              <p className="text-xs text-slate-600 dark:text-slate-400 mt-1">ADMET-AI, Deep-PK &amp; Fungal Propensities</p>
            </div>
            <div className="text-xs text-slate-700 dark:text-slate-300 leading-relaxed space-y-2">
              <p>
                <strong className="text-amber-700 dark:text-amber-300">ADMET-AI</strong> and <strong className="text-amber-700 dark:text-amber-300">Deep-PK</strong> calculate 40+ physicochemical, pharmacokinetic, and toxicity metrics (MW, LogP, TPSA, QED, Lipinski Rule of 5).
              </p>
              <p>
                The <strong className="text-amber-700 dark:text-amber-300">Riedling et al. Model</strong> scores bioactivity propensities across antibacterial, antifungal, cytotoxic, and antiviral spectra tailored to fungal secondary metabolism.
              </p>
            </div>
            <div className="pt-2 border-t border-slate-200 dark:border-slate-800 text-caption font-mono text-amber-700 dark:text-amber-400 font-semibold">
              Outputs: Prioritized Chemical Catalog &amp; Activity Radar
            </div>
          </div>
        </div>
      </div>

      {/* INTERACTIVE TOOL MATRIX WITH SCIENTIFIC DOIS */}
      <div className="space-y-4 pt-4">
        <div className="flex flex-col md:flex-row items-start md:items-center justify-between gap-4">
          <div>
            <h2 className="text-xl font-bold text-slate-900 dark:text-slate-100 flex items-center gap-2">
              <Cpu className="w-5 h-5 text-cyan-600 dark:text-cyan-400" aria-hidden="true" />
              <span>Integrated Tool Encyclopedia &amp; Literature Citations</span>
            </h2>
            <p className="text-xs text-slate-600 dark:text-slate-400">
              Search by tool name, method, or biological role. Every tool links directly to its peer-reviewed publication DOI.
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
                className="w-full bg-white dark:bg-dark-900 border border-slate-300 dark:border-slate-800 rounded-xl pl-9 pr-3 py-1.5 text-xs text-slate-900 dark:text-slate-200 focus-visible:ring-2 focus-visible:ring-cyan-500 focus-visible:outline-hidden"
              />
            </div>

            {/* Step Filter Dropdown */}
            <select
              value={categoryFilter}
              onChange={(e) => setCategoryFilter(e.target.value)}
              aria-label="Filter tools by pipeline stage"
              className="bg-white dark:bg-dark-900 border border-slate-300 dark:border-slate-800 rounded-xl px-3 py-1.5 text-xs text-slate-900 dark:text-slate-200 focus-visible:ring-2 focus-visible:ring-cyan-500 focus-visible:outline-hidden cursor-pointer"
            >
              <option value="ALL">All Stages ({TOOLS_DATA.length} Tools)</option>
              <option value="Step 1">Step 1: Mining &amp; Annotation</option>
              <option value="Step 2">Step 2: Structure Prediction</option>
              <option value="Step 3">Step 3: Chemical Classification</option>
              <option value="Step 4">Step 4: Bioactivity &amp; ADMET</option>
            </select>
          </div>
        </div>

        {/* TOOL TABLE */}
        <div className="bg-white dark:bg-dark-900 border border-slate-200 dark:border-slate-800 rounded-2xl overflow-hidden shadow-xl">
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs text-slate-700 dark:text-slate-300">
              <thead className="bg-slate-100 dark:bg-dark-950 text-slate-700 dark:text-slate-400 uppercase font-mono border-b border-slate-200 dark:border-slate-800">
                <tr>
                  <th scope="col" className="px-5 py-3.5">Tool Name</th>
                  <th scope="col" className="px-4 py-3.5">Stage</th>
                  <th scope="col" className="px-4 py-3.5">Methodology</th>
                  <th scope="col" className="px-5 py-3.5 w-2/5">Biosynthetic Function &amp; Role</th>
                  <th scope="col" className="px-5 py-3.5">Peer-Reviewed Literature DOI</th>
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
                        {tool.step}
                      </span>
                    </td>
                    <td className="px-4 py-4 text-slate-600 dark:text-slate-400 font-mono text-caption">
                      {tool.methodology}
                    </td>
                    <td className="px-5 py-4 text-slate-700 dark:text-slate-300 leading-relaxed">
                      {tool.role}
                    </td>
                    <td className="px-5 py-4 whitespace-nowrap">
                      <a
                        href={tool.doiUrl}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-slate-100 dark:bg-dark-950 border border-slate-300 dark:border-slate-800 text-cyan-700 hover:text-cyan-800 dark:text-cyan-400 dark:hover:text-cyan-300 hover:border-cyan-500 font-mono text-caption transition shadow-xs focus-visible:ring-2 focus-visible:ring-cyan-500 focus-visible:outline-hidden"
                      >
                        <span>{tool.citation}</span>
                        <ExternalLink className="w-3 h-3 text-slate-500 group-hover:text-cyan-600 dark:group-hover:text-cyan-400 transition" aria-hidden="true" />
                      </a>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      </div>

      {/* SCIENTIFIC FOUNDATIONS SECTION */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-6 pt-4 border-t border-slate-200 dark:border-slate-800">
        <div className="bg-white dark:bg-dark-900 border border-slate-200 dark:border-slate-800 rounded-2xl p-5 space-y-2 shadow-sm">
          <h3 className="text-sm font-bold text-emerald-700 dark:text-emerald-400">1. Structural Tractability</h3>
          <p className="text-xs text-slate-600 dark:text-slate-400 leading-relaxed">
            Non-iterative collinear assembly lines (NRPS, modular Type I PKS) and RiPP precursor smORFs follow deterministic logic modeled by MASPR and RAIChU. Iterative HR-PKS and NR-PKS pathways recycle active sites and are classified at the scaffold/vector level.
          </p>
        </div>

        <div className="bg-white dark:bg-dark-900 border border-slate-200 dark:border-slate-800 rounded-2xl p-5 space-y-2 shadow-sm">
          <h3 className="text-sm font-bold text-purple-700 dark:text-purple-400">2. Vector-Based Classification</h3>
          <p className="text-xs text-slate-600 dark:text-slate-400 leading-relaxed">
            BGC-MAC operates directly on regional BGC sequence representations via ESM-2 650M layer 33 embeddings, enabling accurate natural product classification even for clusters where full 2D chemical structure synthesis cannot be resolved.
          </p>
        </div>

        <div className="bg-white dark:bg-dark-900 border border-slate-200 dark:border-slate-800 rounded-2xl p-5 space-y-2 shadow-sm">
          <h3 className="text-sm font-bold text-amber-700 dark:text-amber-400">3. Fungal Bioactivity Triage</h3>
          <p className="text-xs text-slate-600 dark:text-slate-400 leading-relaxed">
            Translational triage applies the Riedling et al. predictive model trained directly on fungal evolutionary regimes, prioritizing candidate natural products with high antifungal, antibacterial, or cytotoxic potential.
          </p>
        </div>
      </div>
    </div>
  );
};
