import React from 'react';
import { ConsolidatedBGC } from '../../types/bgc';
import { ToolStatesList } from '../common/ToolStateNote';
import { BioactivityRadar } from './BioactivityRadar';
import { MechanismTargetChips } from './MechanismTargetChips';
import { CompoundPropertiesTable } from './CompoundPropertiesTable';
import { DeepPkProfileCard } from './DeepPkProfileCard';
import { profileTableView } from '../../utils/curatedProfile';
import { bgcToolStates } from '../../utils/toolStates';

/**
 * The Bioactivity & Properties tab of one cluster (T429, decision 52; T629, decision 73: data first; T770: tables). The local properties of the compounds of the structure of
 * record in one table (a row for each compound), the bioactivity scores and predicted targets of a predicted structure where the tool answered, and every Deep-PK endpoint of
 * the same compounds in its own categories. A tool that FAILED keeps one short line (`ToolStatesList`); tools that were skipped, not asked for or gave no answer are not listed,
 * and no sentence repeats what a table says. A cluster with nothing to show says one line.
 */
export const BioactivityTab: React.FC<{ bgc: ConsolidatedBGC }> = ({ bgc }) => {
  const bp = bgc.bioactivity_properties;
  const states = bgcToolStates(bgc, 'bioactivity_properties');
  const answered = (tool: string): boolean => states.some((s) => s.tool === tool && s.kind === 'answered');
  const view = profileTableView(bp);
  const showRadar = answered('bioactivity_scores');
  const showTargets = Array.isArray(bp?.predicted_targets) && (bp?.predicted_targets?.length ?? 0) > 0;
  const nothing = view === null && !showRadar && !showTargets && states.every((s) => s.kind !== 'failed');
  return (
    <div className="space-y-6" data-testid="bioactivity-tab">
      <CompoundPropertiesTable view={view} bgcId={bgc.consolidated_id} />
      {(showRadar || showTargets) && (
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
          {showRadar && (
            <div className={showTargets ? 'lg:col-span-5' : 'lg:col-span-12'}>
              <BioactivityRadar bioactivity={bp} bgcId={bgc.consolidated_id} />
            </div>
          )}
          {showTargets && (
            <div className={showRadar ? 'lg:col-span-7' : 'lg:col-span-12'}>
              <MechanismTargetChips bioactivity={bp} />
            </div>
          )}
        </div>
      )}
      <DeepPkProfileCard view={view} />
      <ToolStatesList states={states} heading="Tools that gave this cluster no result" />
      {nothing && (
        <p data-testid="bioactivity-nothing" className="text-xs text-slate-700 dark:text-slate-300">
          No Bioactivity &amp; Properties result for this cluster.
        </p>
      )}
    </div>
  );
};
