import React from 'react';
import { ConsolidatedBGC } from '../../types/bgc';
import { ToolStatesList } from '../common/ToolStateNote';
import { BioactivityRadar } from './BioactivityRadar';
import { PhysicochemicalMetrics } from './PhysicochemicalMetrics';
import { LipinskiAuditCard } from './LipinskiAuditCard';
import { MechanismTargetChips } from './MechanismTargetChips';
import { DeepPkProfileCard } from './DeepPkProfileCard';
import { CuratedCompoundProfiles } from './CuratedCompoundProfiles';
import { curatedProfileView } from '../../utils/curatedProfile';
import { bgcToolStates } from '../../utils/toolStates';

/**
 * The Bioactivity & Properties tab of one cluster (T429, decision 52; T629, decision 73: data first). A card is drawn for a tool that answered and for nothing
 * else: a radar with no score, six "N/A" tiles, a drug-likeness card with no QED and a Deep-PK block that did not run are never drawn. A tool that FAILED
 * (PIKAChU, ADMET-AI, Deep-PK, the bioactivity scores) keeps one short line (`ToolStatesList`); tools that were skipped, not asked for or gave no answer are not
 * listed, and no paragraph explains a partial structure. A cluster with nothing to show says one line.
 */
export const BioactivityTab: React.FC<{ bgc: ConsolidatedBGC }> = ({ bgc }) => {
  const bp = bgc.bioactivity_properties;
  const states = bgcToolStates(bgc, 'bioactivity_properties');
  const answered = (tool: string): boolean => states.some((s) => s.tool === tool && s.kind === 'answered');
  const curated = curatedProfileView(bp);
  const nothing = curated === null && states.every((s) => s.kind !== 'answered' && s.kind !== 'failed');
  const showRadar = answered('bioactivity_scores');
  const showProperties = answered('pikachu') || answered('admet_ai');
  const showTargets = Array.isArray(bp?.predicted_targets) && (bp?.predicted_targets?.length ?? 0) > 0;
  return (
    <div className="space-y-6" data-testid="bioactivity-tab">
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
      {nothing && (
        <p data-testid="bioactivity-nothing" className="text-xs text-slate-700 dark:text-slate-300">
          No Bioactivity &amp; Properties result for this cluster.
        </p>
      )}
    </div>
  );
};
