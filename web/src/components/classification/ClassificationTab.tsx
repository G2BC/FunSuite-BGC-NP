import React from 'react';
import { ConsolidatedBGC } from '../../types/bgc';
import { ToolStatesList } from '../common/ToolStateNote';
import { ChemotaxonomyTree } from './ChemotaxonomyTree';
import { ChamoisClassesCard } from './ChamoisClassesCard';
import { ClassificationFacts } from './ClassificationFacts';
import { CuratedCompoundClasses } from './CuratedCompoundClasses';
import { curatedClassificationView } from '../../utils/curatedClassification';
import { bgcToolStates } from '../../utils/toolStates';

/**
 * The Chemical Classification tab of one cluster (T429, decision 52; T629, decision 73: data first). A card is drawn for a tool that answered and for nothing
 * else: a tree with no label and a CHAMOIS block that did not run are never drawn. A tool that FAILED keeps one short line (`ToolStatesList`); tools that were
 * skipped, not asked for or gave no answer are not listed, and no paragraph explains a partial structure. A cluster with nothing to show says one line.
 */
export const ClassificationTab: React.FC<{ bgc: ConsolidatedBGC }> = ({ bgc }) => {
  const cc = bgc.chemical_classification;
  const states = bgcToolStates(bgc, 'chemical_classification');
  const answered = (tool: string): boolean => states.some((s) => s.tool === tool && s.kind === 'answered');
  const showTree = answered('classyfire') || answered('npclassifier');
  const curated = curatedClassificationView(cc);
  const nothing = curated === null && states.every((s) => s.kind !== 'answered' && s.kind !== 'failed');
  return (
    <div className="space-y-6" data-testid="classification-tab">
      {/* the curated compounds of a cluster whose structure of record is curated (T603): one row each, the class set, the benchmark */}
      <CuratedCompoundClasses view={curatedClassificationView(cc)} />
      {showTree && <ChemotaxonomyTree classification={cc} consensusClass={bgc.consensus_class} />}
      {/* CHAMOIS (T101, local, opt-in): ChemOnt classes from the genes, apart from ClassyFire's labels; only when it answered */}
      <ChamoisClassesCard classification={cc} />
      <ClassificationFacts classification={cc} />
      <ToolStatesList states={states} heading="Tools that gave this cluster no result" />
      {nothing && (
        <p data-testid="classification-nothing" className="text-xs text-slate-700 dark:text-slate-300">
          No Chemical Classification result for this cluster.
        </p>
      )}
    </div>
  );
};
