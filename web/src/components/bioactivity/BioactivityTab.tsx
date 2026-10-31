import React from 'react';
import { ConsolidatedBGC } from '../../types/bgc';
import { PartialStructureNotice } from '../common/PartialStructure';
import { ToolStatesList } from '../common/ToolStateNote';
import { BioactivityRadar } from './BioactivityRadar';
import { PhysicochemicalMetrics } from './PhysicochemicalMetrics';
import { LipinskiAuditCard } from './LipinskiAuditCard';
import { MechanismTargetChips } from './MechanismTargetChips';
import { DeepPkProfileCard } from './DeepPkProfileCard';
import { CuratedCompoundProfiles } from './CuratedCompoundProfiles';
import { curatedProfileView } from '../../utils/curatedProfile';
import { PARTIAL_STRUCTURE_CONSEQUENCE, partialStructure } from '../../utils/structureCompleteness';
import { bgcToolStates } from '../../utils/toolStates';

/**
 * The Bioactivity & Properties tab of one cluster (T429, decision 52). A card is drawn for a tool that answered and for nothing else: a
 * radar with no score, six "N/A" tiles, a drug-likeness card with no QED and a Deep-PK block that did not run are never drawn. Every
 * tool that gave the cluster nothing (PIKAChU, ADMET-AI, Deep-PK, the bioactivity scores) is listed ONCE, in one box, with its name, a
 * state word (Failed, Skipped, Not asked, Not computed, ...) and the reason the Bioactivity & Properties step recorded for this cluster;
 * Deep-PK, which the run has to ask for, is one plain line when it was not requested.
 */
export const BioactivityTab: React.FC<{ bgc: ConsolidatedBGC }> = ({ bgc }) => {
  const bp = bgc.bioactivity_properties;
  const states = bgcToolStates(bgc, 'bioactivity_properties');
  const answered = (tool: string): boolean => states.some((s) => s.tool === tool && s.kind === 'answered');
  const partial = partialStructure(bp);
  const showRadar = answered('bioactivity_scores');
  const showProperties = answered('pikachu') || answered('admet_ai');
  const showTargets = Array.isArray(bp?.predicted_targets) && (bp?.predicted_targets?.length ?? 0) > 0;
  return (
    <div className="space-y-6" data-testid="bioactivity-tab">
      {partial && <PartialStructureNotice completeness={partial} consequence={PARTIAL_STRUCTURE_CONSEQUENCE.bioactivityProperties} />}
      {/* the curated compounds of a cluster whose structure of record is curated (T604): one row each, the curated observations beside the predictions, the benchmark */}
      <CuratedCompoundProfiles view={curatedProfileView(bp)} bgcId={bgc.consolidated_id} />
      {(showRadar || showProperties || showTargets) && (
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
          {showRadar && (
            <div className={showProperties || showTargets ? 'lg:col-span-5' : 'lg:col-span-12'}>
              <BioactivityRadar bioactivity={bp} bgcId={bgc.consolidated_id} />
            </div>
          )}
          {(showProperties || showTargets) && (
            <div className={`${showRadar ? 'lg:col-span-7' : 'lg:col-span-12'} space-y-6`}>
              <PhysicochemicalMetrics bioactivity={bp} />
              <LipinskiAuditCard bioactivity={bp} />
              <MechanismTargetChips bioactivity={bp} />
            </div>
          )}
        </div>
      )}
      <DeepPkProfileCard bioactivity={bp} />
      <ToolStatesList states={states} heading="Tools that gave this cluster no result" />
    </div>
  );
};
