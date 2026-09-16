import React, { useState } from 'react';
import {
  HelpCircle,
  FileJson,
  LayoutDashboard,
  TableProperties,
  Binary,
  Network,
  Download,
  Sparkles,
  ShieldCheck,
  Tag,
  Dna,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
} from 'lucide-react';

export const HelpPage: React.FC = () => {
  const [openSection, setOpenSection] = useState<string>('sec1');

  const toggleSection = (id: string) => {
    setOpenSection(openSection === id ? '' : id);
  };

  const SECTIONS = [
    {
      id: 'sec1',
      title: '1. Ingesting Data & Managing Projects',
      icon: FileJson,
      content: (
        <div className="space-y-3 text-xs text-slate-300 leading-relaxed">
          <p>
            FunSuite-BGC-NP is designed for zero-configuration, client-side data ingestion. All data processing occurs locally in your browser with no external server transmission:
          </p>
          <ul className="list-disc pl-5 space-y-1.5 text-slate-400">
            <li>
              <strong className="text-slate-200">Drag & Drop Dropzone:</strong> Drop any <code className="text-cyan-400 font-mono">fungi_bgc_consolidated.json</code> produced by Step 1, or downstream Step 2/3/4 JSON reports, directly onto the landing page.
            </li>
            <li>
              <strong className="text-slate-200">Pre-loaded Benchmark Datasets:</strong> Click either <em>Penicillium ucsense S1M29</em> (Ascomycota) or <em>Pleurotus albidus MPD161</em> (Basidiomycota) to immediately test all views.
            </li>
            <li>
              <strong className="text-slate-200">Recent Projects:</strong> Loaded datasets are automatically saved to your browser&apos;s <code className="text-purple-400 font-mono">localStorage</code>. Click any past project in the sidebar to instantaneously re-open it.
            </li>
          </ul>
        </div>
      ),
    },
    {
      id: 'sec2',
      title: '2. Dashboard & Population-Scale Analytics',
      icon: LayoutDashboard,
      content: (
        <div className="space-y-3 text-xs text-slate-300 leading-relaxed">
          <p>
            The <strong>Dashboard</strong> provides a high-level panoramic summary of the fungal genome&apos;s secondary metabolome:
          </p>
          <ul className="list-disc pl-5 space-y-1.5 text-slate-400">
            <li>
              <strong className="text-slate-200">Analytical KPI Banner:</strong> Displays total consolidated BGC count, Starship mobilome linkage count, High-Confidence consensus BGCs, and GCF family diversity.
            </li>
            <li>
              <strong className="text-slate-200">Class Distribution:</strong> Donut breakdown across secondary metabolite classes (Polyketide, NRP, Terpene, RiPP, Hybrid PKS-NRPS, Indole, Saccharide). Clicking any slice filters the BGC Explorer directly.
            </li>
            <li>
              <strong className="text-slate-200">Starship Mobilome Radar:</strong> Visualizes candidate clusters mobilized by giant mobile elements (Starships) with transposase/tyrosine recombinase Captain genes.
            </li>
            <li>
              <strong className="text-slate-200">Tool Overlap Consensus Matrix:</strong> Heatmap showing pairwise agreement between antiSMASH, f-BGM, TOUCAN, funbgcex, and other discovery engines.
            </li>
          </ul>
        </div>
      ),
    },
    {
      id: 'sec3',
      title: '3. BGC Explorer & Multi-Faceted Filtering',
      icon: TableProperties,
      content: (
        <div className="space-y-3 text-xs text-slate-300 leading-relaxed">
          <p>
            The <strong>BGC Explorer</strong> offers fine-grained tabular exploration and filtering across all predicted clusters:
          </p>
          <ul className="list-disc pl-5 space-y-1.5 text-slate-400">
            <li>
              <strong className="text-slate-200">Faceted Filters:</strong> Filter instantaneously by genomic scaffold, consensus class, comBGC tier (High, Medium, Low), Starship mobile element linkage, or minimum MIBiG homology percentage.
            </li>
            <li>
              <strong className="text-slate-200">Global Search:</strong> Search by gene name, locus tag, product, Pfam accession, CAZyme family, or GCF family ID.
            </li>
            <li>
              <strong className="text-slate-200">Action Buttons:</strong> Click <code className="text-cyan-400 font-mono">Inspect</code> on any row to open that BGC directly in the multi-track visualizer.
            </li>
          </ul>
        </div>
      ),
    },
    {
      id: 'sec4',
      title: '4. Interactive Genomic Track Visualizer',
      icon: Binary,
      content: (
        <div className="space-y-3 text-xs text-slate-300 leading-relaxed">
          <p>
            The <strong>Visualizer</strong> is an interactive SVG canvas displaying the complete genomic context of a single BGC:
          </p>
          <ul className="list-disc pl-5 space-y-1.5 text-slate-400">
            <li>
              <strong className="text-slate-200">Navigation:</strong> Use the zoom buttons (<code className="text-slate-200 font-mono">+ / -</code>) or the Mini-Map viewport brush to pan smoothly across the cluster.
            </li>
            <li>
              <strong className="text-slate-200">Gene Coding Arrows:</strong> Directional arrows represent CDS features colored strictly by functional assignment:
              <div className="flex flex-wrap gap-2 mt-2">
                <span className="px-2 py-0.5 rounded bg-indigo-950 text-indigo-300 border border-indigo-700 font-mono">Core Biosynthetic</span>
                <span className="px-2 py-0.5 rounded bg-cyan-950 text-cyan-300 border border-cyan-700 font-mono">Tailoring Enzyme</span>
                <span className="px-2 py-0.5 rounded bg-amber-950 text-amber-300 border border-amber-700 font-mono">Transporter</span>
                <span className="px-2 py-0.5 rounded bg-emerald-950 text-emerald-300 border border-emerald-700 font-mono">Regulator</span>
                <span className="px-2 py-0.5 rounded bg-pink-950 text-pink-300 border border-pink-700 font-mono">Resistance</span>
              </div>
            </li>
            <li>
              <strong className="text-slate-200">Mobilome Context:</strong> Displays Starship Terminal Inverted Repeats (TIRs), Target Site Duplications (TSDs), Captain gene locus tags, and flanking cargo boundaries.
            </li>
            <li>
              <strong className="text-slate-200">Synteny Track:</strong> Below the query track, view comparative synteny alignments against the top MIBiG validated reference cluster with percentage sequence identities.
            </li>
          </ul>
        </div>
      ),
    },
    {
      id: 'sec5',
      title: '5. Chemical Structures, Classification & Bioactivity',
      icon: Network,
      content: (
        <div className="space-y-3 text-xs text-slate-300 leading-relaxed">
          <p>
            Connecting genomic loci directly to synthesized chemical natural product scaffolds:
          </p>
          <ul className="list-disc pl-5 space-y-1.5 text-slate-400">
            <li>
              <strong className="text-slate-200">Tier A Structure Prediction:</strong> Collinear NRPS, Type I PKS, and RiPP precursor smORFs route through MASPR and RAIChU to produce 2D SMILES and publication SVG diagrams.
            </li>
            <li>
              <strong className="text-slate-200">BGC-MAP Matching:</strong> Evaluates the cross-modal attention probability <code className="text-emerald-400 font-mono">P(SMILES | BGC)</code> between candidate structures and BGC protein sequences.
            </li>
            <li>
              <strong className="text-slate-200">Chemical Ontologies:</strong> NPClassifier pathways (Alkaloid, Terpenoid, Polyketide, NRP) and ClassyFire ChemOnt hierarchy.
            </li>
            <li>
              <strong className="text-slate-200">Bioactivity & ADMET Radar:</strong> Multi-axis radar diagram displaying predicted antifungal, antibacterial, and cytotoxic propensities alongside QED drug-likeness and Lipinski compliance.
            </li>
          </ul>
        </div>
      ),
    },
    {
      id: 'sec6',
      title: '6. Exporting Publication Figures & Reports',
      icon: Download,
      content: (
        <div className="space-y-3 text-xs text-slate-300 leading-relaxed">
          <p>
            Generate high-resolution, peer-review ready assets with a single click:
          </p>
          <ul className="list-disc pl-5 space-y-1.5 text-slate-400">
            <li>
              <strong className="text-slate-200">Vector SVG Export:</strong> Click <code className="text-cyan-400 font-mono">Export SVG</code> in the Visualizer to save an infinitely scalable vector diagram of the cluster and its domain features.
            </li>
            <li>
              <strong className="text-slate-200">High-Res PNG Export:</strong> Export 300 DPI raster diagrams suitable for slides and manuscripts.
            </li>
            <li>
              <strong className="text-slate-200">Tabular Reports:</strong> Download complete cluster metadata as CSV or TSV directly from the BGC Explorer data grid.
            </li>
          </ul>
        </div>
      ),
    },
  ];

  const GLOSSARY_ITEMS = [
    {
      term: 'comBGC Consensus Tiers',
      badge: 'High / Medium / Low',
      badgeClass: 'bg-emerald-950 text-emerald-300 border-emerald-800',
      description: 'Calculated agreement tier across all mining tools. High indicates consensus support between antiSMASH and complementary tools (e.g., f-BGM, TOUCAN).',
    },
    {
      term: 'Starship Mobile Element',
      badge: 'Mobilome Linkage',
      badgeClass: 'bg-amber-950 text-amber-300 border-amber-800',
      description: 'Giant fungal mobile elements (~20–500 kb) bounded by Terminal Inverted Repeats (TIRs) and driven by a Captain recombinase gene. Often mobilizes cargo BGCs via Horizontal Gene Transfer (HGT).',
    },
    {
      term: 'Captain Gene',
      badge: 'YR / DDE / Prim-Pol',
      badgeClass: 'bg-purple-950 text-purple-300 border-purple-800',
      description: 'The master mobilization enzyme driving Starship movement, typically encoding a Tyrosine Recombinase (YR) or DDE-family transposase.',
    },
    {
      term: 'Tractability Tier A',
      badge: 'Collinear / Precursor',
      badgeClass: 'bg-emerald-950 text-emerald-300 border-emerald-800',
      description: 'Biosynthetic pathways where the sequence of catalytic domains (NRPS, modular Type I PKS) or precursor smORF codons (RiPPs) directly dictates the chemical scaffold, making deterministic SMILES synthesis tractable.',
    },
    {
      term: 'Tractability Tier B & C',
      badge: 'Iterative / Non-Modular',
      badgeClass: 'bg-slate-950 text-slate-300 border-slate-700',
      description: 'Iterative fungal HR-PKS/NR-PKS, terpenes, and alkaloids where enzymes reuse active sites non-collinearly. Classified at the scaffold hypothesis or domain vector level via BGC-MAC.',
    },
    {
      term: 'BGC-MAP Score',
      badge: 'P(SMILES | BGC) ∈ [0, 1]',
      badgeClass: 'bg-cyan-950 text-cyan-300 border-cyan-800',
      description: 'Cross-modal bidirectional attention score computed by a 9-model ensemble evaluating the likelihood that a candidate chemical structure was produced by a given BGC.',
    },
  ];

  return (
    <div className="space-y-10 pb-16">
      {/* HEADER SECTION */}
      <div className="border-b border-slate-800 pb-6 space-y-3">
        <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-emerald-950/60 border border-emerald-800/80 text-emerald-300 text-xs font-mono font-semibold">
          <HelpCircle className="w-3.5 h-3.5 text-emerald-400" />
          <span>User Guide & Reference Manual</span>
        </div>
        <h1 className="text-3xl sm:text-4xl font-extrabold text-white tracking-tight">
          How to Use FunSuite-BGC-NP
        </h1>
        <p className="text-sm text-slate-400 max-w-3xl leading-relaxed">
          A comprehensive guide for exploring fungal secondary metabolism datasets, navigating multi-track visualizers, understanding chemoinformatics predictions, and exporting publication assets.
        </p>
      </div>

      {/* ACCORDION USER GUIDE SECTIONS */}
      <div className="space-y-4">
        <h2 className="text-xl font-bold text-slate-100 flex items-center gap-2">
          <ShieldCheck className="w-5 h-5 text-cyan-400" />
          <span>Platform Operation Walkthrough</span>
        </h2>

        <div className="space-y-3">
          {SECTIONS.map((sec) => {
            const Icon = sec.icon;
            const isOpen = openSection === sec.id;
            return (
              <div
                key={sec.id}
                className="bg-dark-900 border border-slate-800 rounded-2xl overflow-hidden shadow-md transition-colors"
              >
                <button
                  onClick={() => toggleSection(sec.id)}
                  className="w-full px-6 py-4 flex items-center justify-between text-left hover:bg-dark-850/60 transition cursor-pointer"
                >
                  <div className="flex items-center gap-3">
                    <div className="p-2 rounded-xl bg-dark-950 border border-slate-800 text-cyan-400">
                      <Icon className="w-5 h-5" />
                    </div>
                    <span className="font-bold text-sm sm:text-base text-slate-100">{sec.title}</span>
                  </div>
                  {isOpen ? (
                    <ChevronUp className="w-5 h-5 text-slate-400" />
                  ) : (
                    <ChevronDown className="w-5 h-5 text-slate-400" />
                  )}
                </button>

                {isOpen && (
                  <div className="px-6 pb-6 pt-2 border-t border-slate-800/80">
                    {sec.content}
                  </div>
                )}
              </div>
            );
          })}
        </div>
      </div>

      {/* TERMINOLOGY & BADGE GLOSSARY */}
      <div className="space-y-4 pt-4">
        <h2 className="text-xl font-bold text-slate-100 flex items-center gap-2">
          <Tag className="w-5 h-5 text-purple-400" />
          <span>Terminology & Badge Glossary</span>
        </h2>
        <p className="text-xs text-slate-400">
          Standardized biological indicators and quantitative metrics used throughout the platform.
        </p>

        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
          {GLOSSARY_ITEMS.map((item, idx) => (
            <div
              key={idx}
              className="p-5 rounded-2xl bg-dark-900 border border-slate-800 space-y-2.5 shadow-md flex flex-col justify-between"
            >
              <div>
                <div className="flex items-center justify-between gap-2 mb-2">
                  <h3 className="font-bold text-xs sm:text-sm text-slate-100">{item.term}</h3>
                  <span className={`text-[10px] font-mono font-semibold px-2 py-0.5 rounded border ${item.badgeClass}`}>
                    {item.badge}
                  </span>
                </div>
                <p className="text-xs text-slate-400 leading-relaxed">{item.description}</p>
              </div>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
};

