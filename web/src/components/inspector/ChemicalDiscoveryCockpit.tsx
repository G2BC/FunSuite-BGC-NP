import React, { useState } from 'react';
import {
  Atom,
  Compass,
  Shield,
  Layers,
  Sparkles,
  ExternalLink,
  HelpCircle,
  AlertTriangle,
} from 'lucide-react';
import { ConsolidatedBGC } from '../../types/bgc';
import { ChemicalStructureViewer } from '../structure/ChemicalStructureViewer';
import { AssemblyRibbon } from '../structure/AssemblyRibbon';
import { CatalyticDomainTable } from '../structure/CatalyticDomainTable';
import { RippPrecursorViewer } from '../structure/RippPrecursorViewer';
import { BgcMapScorecard } from '../structure/BgcMapScorecard';
import { ChemotaxonomyTree } from '../classification/ChemotaxonomyTree';
import { BgcMacProbabilityBar } from '../classification/BgcMacProbabilityBar';
import { ChamoisClassesCard } from '../classification/ChamoisClassesCard';
import { BioactivityRadar } from '../bioactivity/BioactivityRadar';
import { PhysicochemicalMetrics } from '../bioactivity/PhysicochemicalMetrics';
import { LipinskiAuditCard } from '../bioactivity/LipinskiAuditCard';
import { MechanismTargetChips } from '../bioactivity/MechanismTargetChips';
import { DeepPkProfileCard } from '../bioactivity/DeepPkProfileCard';
import { withheldReason } from '../../utils/structureCompleteness';

interface ChemicalDiscoveryCockpitProps {
  bgc: ConsolidatedBGC;
}

export const ChemicalDiscoveryCockpit: React.FC<ChemicalDiscoveryCockpitProps> = ({ bgc }) => {
  const [selectedDomainId, setSelectedDomainId] = useState<string | null>(null);

  const sp = bgc.structure_prediction;
  const cc = bgc.chemical_classification;
  const bp = bgc.bioactivity_properties;

  const isTierA = sp?.tractability_tier === 'Tier A';
  const isBypassed = sp?.tractability_tier === 'Bypassed';

  return (
    <div className="space-y-6">
      {/* Tractability Gate Executive Callout */}
      {isBypassed && (
        <div className="p-4 rounded-2xl border border-amber-200 dark:border-amber-800/80 bg-amber-50/50 dark:bg-amber-950/20 flex items-start gap-3">
          <AlertTriangle className="w-5 h-5 text-amber-600 dark:text-amber-400 shrink-0 mt-0.5" />
          <div className="text-xs text-amber-800 dark:text-amber-200 leading-relaxed">
            <span className="font-bold text-sm block mb-0.5">
              Tractability Gate: Bypassed Non-Collinear Pathway
            </span>
            This BGC belongs to the <span className="font-mono font-bold">{bgc.consensus_class}</span> class. Unlike modular bacterial NRPS/PKS assembly lines, fungal iterative synthases (such as HR-PKS, NR-PKS, and terpene cyclases) repeatedly reuse their catalytic pockets, preventing deterministic collinear structure prediction from sequence domain order alone.
          </div>
        </div>
      )}

      {/* Row 1: 2D Chemical Structure & Collinear Assembly / BGC-MAP */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
        {/* Left: 2D Chemical Structure Studio */}
        <div className="lg:col-span-7">
          <ChemicalStructureViewer prediction={sp} bgcId={bgc.consolidated_id} />
        </div>

        {/* Right: BGC-MAP Scorecard & RiPP Precursor */}
        <div className="lg:col-span-5 space-y-6">
          <BgcMapScorecard
            score={sp?.bgc_map_match_score}
            bgcId={bgc.consolidated_id}
            withheldReason={withheldReason(sp, 'bgc_map')}
          />

          {sp && <RippPrecursorViewer prediction={sp} />}
        </div>
      </div>

      {/* Row 2: Collinear Assembly Ribbon */}
      {sp && sp.predicted_monomer_sequence && sp.predicted_monomer_sequence.length > 0 && (
        <AssemblyRibbon
          monomers={sp.predicted_monomer_sequence}
          domains={sp.a_domains || []}
          selectedDomainId={selectedDomainId}
          onSelectDomain={(d) => setSelectedDomainId(d.domain_id)}
        />
      )}

      {/* Row 3: Catalytic Domain Specificity Table (each domain's producer: antiSMASH, Stachelhaus-NN, MASPR or an external file) */}
      {sp && sp.a_domains && sp.a_domains.length > 0 && (
        <CatalyticDomainTable
          domains={sp.a_domains}
          selectedDomainId={selectedDomainId}
          onSelectDomain={(d) => setSelectedDomainId(d.domain_id)}
        />
      )}

      {/* Row 4: Step 3 Chemotaxonomy Tree & BGC-MAC Attention Ensemble */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
        <div className="lg:col-span-7">
          <ChemotaxonomyTree
            classification={cc}
            consensusClass={bgc.consensus_class}
          />
        </div>
        <div className="lg:col-span-5">
          <BgcMacProbabilityBar
            classification={cc}
            consensusClass={bgc.consensus_class}
          />
        </div>
      </div>

      {/* Row 4b: CHAMOIS (local, opt-in): ChemOnt classes from the genes, or why there are none */}
      <ChamoisClassesCard classification={cc} />

      {/* Row 5: Step 4 Bioactivity & ADMET Profiling */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
        {/* Left: 5-Axis Bioactivity Radar */}
        <div className="lg:col-span-5">
          <BioactivityRadar
            bioactivity={bp}
            bgcId={bgc.consolidated_id}
          />
        </div>

        {/* Right: Physicochemical KPIs & Lipinski Audit */}
        <div className="lg:col-span-7 space-y-6">
          <PhysicochemicalMetrics bioactivity={bp} />
          <LipinskiAuditCard bioactivity={bp} />
          <MechanismTargetChips bioactivity={bp} />
        </div>
      </div>

      {/* Row 6: Deep-PK (external server, opt-in): its own endpoints, or why there are none */}
      <DeepPkProfileCard bioactivity={bp} />
    </div>
  );
};

