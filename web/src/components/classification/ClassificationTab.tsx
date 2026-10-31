import React from 'react';
import { ConsolidatedBGC } from '../../types/bgc';
import { PartialStructureNotice } from '../common/PartialStructure';
import { ToolStatesList } from '../common/ToolStateNote';
import { ChemotaxonomyTree } from './ChemotaxonomyTree';
import { ChamoisClassesCard } from './ChamoisClassesCard';
import { ClassificationFacts } from './ClassificationFacts';
import { CuratedCompoundClasses } from './CuratedCompoundClasses';
import { curatedClassificationView } from '../../utils/curatedClassification';
import { PARTIAL_STRUCTURE_CONSEQUENCE, partialStructure } from '../../utils/structureCompleteness';
import { bgcToolStates } from '../../utils/toolStates';

/**
 * The Chemical Classification tab of one cluster (T429, decision 52). A card is drawn for a tool that answered and for nothing else: a
 * tree with no label and a CHAMOIS block that did not run are never drawn. Every tool that gave the
 * cluster nothing is listed ONCE, in one box, with its name, a state word (Failed, Skipped, Not asked, ...) and the reason the Chemical
 * Classification step recorded for this cluster; an opt-in tool the run did not ask for (CHAMOIS) is one plain line.
 */
export const ClassificationTab: React.FC<{ bgc: ConsolidatedBGC }> = ({ bgc }) => {
  const cc = bgc.chemical_classification;
  const states = bgcToolStates(bgc, 'chemical_classification');
  const answered = (tool: string): boolean => states.some((s) => s.tool === tool && s.kind === 'answered');
  const showTree = answered('classyfire') || answered('npclassifier');
  const partial = partialStructure(cc);
  return (
    <div className="space-y-6" data-testid="classification-tab">
      {partial && <PartialStructureNotice completeness={partial} consequence={PARTIAL_STRUCTURE_CONSEQUENCE.chemicalClassification} />}
      {/* the curated compounds of a cluster whose structure of record is curated (T603): one row each, the class set, the benchmark */}
      <CuratedCompoundClasses view={curatedClassificationView(cc)} />
      {showTree && <ChemotaxonomyTree classification={cc} consensusClass={bgc.consensus_class} />}
      {/* CHAMOIS (T101, local, opt-in): ChemOnt classes from the genes, apart from ClassyFire's labels; only when it answered */}
      <ChamoisClassesCard classification={cc} />
      <ClassificationFacts classification={cc} />
      <ToolStatesList states={states} heading="Tools that gave this cluster no result" />
    </div>
  );
};
