import React from 'react';
import { ConsolidatedBGC } from '../../types/bgc';
import { ToolStatesList } from '../common/ToolStateNote';
import { ChamoisClassesCard } from './ChamoisClassesCard';
import { ClassificationFacts } from './ClassificationFacts';
import { CompoundClassesTable } from './CompoundClassesTable';
import { classificationTableView, clusterClassesView } from '../../utils/curatedClassification';
import { bgcToolStates } from '../../utils/toolStates';

/**
 * The Chemical Classification tab of one cluster (T429, decision 52; T629, decision 73: data first; T770: one table). A table of the classes of the compounds of the structure of
 * record (NP-Classifier and ClassyFire, one row for each compound), the cluster's own classes once, and CHAMOIS' ChemOnt classes at probability >= 0.9; a tool that FAILED keeps
 * one short line (`ToolStatesList`); tools that were skipped, not asked for or gave no answer are not listed, and no sentence repeats what a table says. A cluster with nothing to
 * show says one line.
 */
export const ClassificationTab: React.FC<{ bgc: ConsolidatedBGC }> = ({ bgc }) => {
  const cc = bgc.chemical_classification;
  const states = bgcToolStates(bgc, 'chemical_classification');
  const answered = (tool: string): boolean => states.some((s) => s.tool === tool && s.kind === 'answered');
  const table = classificationTableView(cc);
  const nothing = table === null && clusterClassesView(cc).length === 0 && !answered('chamois') && states.every((s) => s.kind !== 'failed');
  return (
    <div className="space-y-6" data-testid="classification-tab">
      <CompoundClassesTable view={table} />
      <ClassificationFacts classification={cc} />
      <ChamoisClassesCard classification={cc} />
      <ToolStatesList states={states} heading="Tools that gave this cluster no result" />
      {nothing && (
        <p data-testid="classification-nothing" className="text-xs text-slate-700 dark:text-slate-300">
          No Chemical Classification result for this cluster.
        </p>
      )}
    </div>
  );
};
