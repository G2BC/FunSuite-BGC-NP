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
} from 'lucide-react';
import { useBgcData } from '../context/BgcDataContext';

interface ToolStatus {
  id: string;
  name: string;
  step: number;
  stageName: string;
  status: 'completed' | 'running' | 'pending' | 'bypassed';
  duration: string;
  outputArtifact: string;
  logSnippet: string;
}

export const ProgressPage: React.FC<{ navigate: (route: string) => void }> = ({ navigate }) => {
  const { activeSampleName } = useBgcData();
  const [isRunning, setIsRunning] = useState<boolean>(true);
  const [activeStepIndex, setActiveStepIndex] = useState<number>(4); // default: fully completed view
  const [logLines, setLogLines] = useState<string[]>([]);
  const consoleRef = useRef<HTMLDivElement>(null);

  const ALL_TOOLS: ToolStatus[] = [
    // STEP 1
    {
      id: 'antismash',
      name: 'antiSMASH 8.0',
      step: 1,
      stageName: 'Step 1: BGC Mining',
      status: 'completed',
      duration: '4m 12s',
      outputArtifact: 'antismash/*.region*.gbk, *.genomic.json',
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
      id: 'corefinder',
      name: 'CoreFinder (ESM-2/RoBERTa)',
      step: 1,
      stageName: 'Step 1: BGC Mining',
      status: 'completed',
      duration: '54s',
      outputArtifact: 'corefinder/corefinder_tokens.tsv',
      logSnippet: '[CoreFinder] Tagged 112 core biosynthetic enzyme tokens across 46 clusters.',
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

  useEffect(() => {
    // Generate initial live console log simulation
    const logs = [
      `[FunSuite-BGC-NP] Initializing orchestrator for sample: ${activeSampleName}`,
      `[Pre-flight] Verifying offline models, databases, and dependencies... All valid.`,
      `[Step 1] Launching multi-tool mining ensemble: antiSMASH 8, f-BGM, TOUCAN, funbgcex, CASSIS, SMIPS, ICS BGC, Starfish.`,
      `[Step 1] comBGC consolidated 46 BGCs. BiG-SCAPE grouped clusters into 38 GCFs.`,
      `[Step 2] Tractability Gate evaluated: 14 Tier A eligible clusters routed to MASPR & RAIChU.`,
      `[Step 2] BGC-MAP computed cross-modal bidirectional attention matching.`,
      `[Step 3] ClassyFire, NPClassifier, and BGC-MAC classified chemical structures and vectors.`,
      `[Step 4] ADMET-AI and Riedling et al. bioactivity models generated translational triage catalog.`,
      `[Complete] End-to-end execution finished successfully. Outputs ready for visualization.`,
    ];
    setLogLines(logs);
  }, [activeSampleName]);

  const stepCounts = {
    step1: ALL_TOOLS.filter((t) => t.step === 1),
    step2: ALL_TOOLS.filter((t) => t.step === 2),
    step3: ALL_TOOLS.filter((t) => t.step === 3),
    step4: ALL_TOOLS.filter((t) => t.step === 4),
  };

  return (
    <div className="space-y-8 pb-16">
      {/* HEADER BAR */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 border-b border-slate-800 pb-6">
        <div>
          <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-purple-950/60 border border-purple-800/80 text-purple-300 text-xs font-mono font-semibold">
            <Cpu className="w-3.5 h-3.5 text-purple-400" />
            <span>Execution Runtime Monitor</span>
          </div>
          <h1 className="text-2xl sm:text-4xl font-extrabold text-white tracking-tight mt-2">
            Pipeline Execution Progress
          </h1>
          <p className="text-xs sm:text-sm text-slate-400">
            Real-time tool execution tracking, artifact generation, and stdout telemetry across all 4 stages for <span className="font-mono text-cyan-400 font-bold">{activeSampleName}</span>.
          </p>
        </div>

        <div className="flex items-center gap-2">
          <button
            onClick={() => navigate('#/dashboard')}
            className="inline-flex items-center gap-2 px-4 py-2 rounded-xl bg-cyan-500 hover:bg-cyan-400 text-slate-950 font-bold text-xs shadow-lg shadow-cyan-500/20 transition cursor-pointer"
          >
            <span>View Results in Dashboard</span>
            <ArrowRight className="w-4 h-4" />
          </button>
        </div>
      </div>

      {/* OVERALL STAGE STEPPER */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        {[
          { step: 1, title: 'Step 1: BGC Mining', count: stepCounts.step1.length, duration: '9m 53s' },
          { step: 2, title: 'Step 2: Structure Prediction', count: stepCounts.step2.length, duration: '3m 41s' },
          { step: 3, title: 'Step 3: Classification', count: stepCounts.step3.length, duration: '1m 30s' },
          { step: 4, title: 'Step 4: Bioactivity & ADMET', count: stepCounts.step4.length, duration: '1m 17s' },
        ].map((st) => (
          <div
            key={st.step}
            className={`p-4 rounded-2xl border transition-all ${
              activeStepIndex >= st.step
                ? 'bg-dark-900 border-emerald-500/50 shadow-md shadow-emerald-500/10'
                : 'bg-dark-950 border-slate-800 opacity-60'
            }`}
          >
            <div className="flex items-center justify-between mb-2">
              <span className="text-[10px] font-mono font-bold px-2 py-0.5 rounded bg-dark-950 border border-slate-800 text-slate-300">
                STAGE {st.step}
              </span>
              <div className="flex items-center gap-1.5 text-emerald-400 text-xs font-semibold">
                <CheckCircle2 className="w-4 h-4" />
                <span>Completed</span>
              </div>
            </div>

            <div className="font-bold text-xs sm:text-sm text-slate-100">{st.title}</div>
            <div className="flex items-center justify-between text-[11px] text-slate-400 mt-2">
              <span>{st.count} tools executed</span>
              <span className="font-mono text-slate-500 flex items-center gap-1">
                <Clock className="w-3 h-3" />
                {st.duration}
              </span>
            </div>
          </div>
        ))}
      </div>

      {/* TOOL EXECUTION GRID */}
      <div className="space-y-4">
        <h2 className="text-lg font-bold text-slate-100 flex items-center gap-2">
          <Activity className="w-5 h-5 text-cyan-400" />
          <span>Stage & Tool Execution Telemetry</span>
        </h2>

        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
          {ALL_TOOLS.map((tool) => (
            <div
              key={tool.id}
              className="bg-dark-900 border border-slate-800 rounded-2xl p-4 flex flex-col justify-between space-y-3 shadow-md hover:border-slate-700 transition"
            >
              <div>
                <div className="flex items-center justify-between mb-1.5">
                  <span className="text-[10px] font-mono text-slate-400">{tool.stageName}</span>
                  <span className="inline-flex items-center gap-1 text-[10px] font-semibold px-2 py-0.5 rounded-full bg-emerald-950 text-emerald-300 border border-emerald-800">
                    <Check className="w-3 h-3 text-emerald-400" />
                    <span>Done</span>
                  </span>
                </div>

                <h3 className="font-bold text-sm text-slate-100">{tool.name}</h3>
                <p className="text-xs text-slate-400 mt-1 font-mono text-[11px] leading-relaxed">
                  {tool.logSnippet}
                </p>
              </div>

              <div className="pt-2 border-t border-slate-800/80 flex items-center justify-between text-[10px] font-mono text-slate-500">
                <span className="truncate max-w-[180px]" title={tool.outputArtifact}>
                  {tool.outputArtifact}
                </span>
                <span className="text-slate-400 font-semibold">{tool.duration}</span>
              </div>
            </div>
          ))}
        </div>
      </div>

      {/* LIVE CONSOLE LOG VIEWER */}
      <div className="space-y-3">
        <div className="flex items-center justify-between">
          <h2 className="text-base font-bold text-slate-100 flex items-center gap-2">
            <Terminal className="w-4 h-4 text-purple-400" />
            <span>Standard Out / Runtime Log Console</span>
          </h2>
          <span className="text-[11px] font-mono text-slate-500">UTF-8 &bull; PAGER=cat</span>
        </div>

        <div
          ref={consoleRef}
          className="bg-black border border-slate-800 rounded-2xl p-4 font-mono text-xs text-emerald-400 leading-relaxed max-h-60 overflow-y-auto space-y-1 shadow-inner"
        >
          {logLines.map((line, idx) => (
            <div key={idx} className="flex items-start gap-2">
              <span className="text-slate-600 select-none">&gt;</span>
              <span className={idx === logLines.length - 1 ? 'text-cyan-300 font-bold' : 'text-slate-300'}>
                {line}
              </span>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
};

