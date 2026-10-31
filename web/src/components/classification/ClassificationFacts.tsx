import React from 'react';
import { ChemicalClassification } from '../../types/bgc';
import { mibigClassEntry, mibigClassLabel } from '../../utils/curatedClassification';

/**
 * The two values of the Chemical Classification record that are not a tool's taxonomy and that have a value (T429): the class of the BGC
 * Mining MIBiG hit, copied verbatim, and the scaffold family. A tile exists only for a value the record holds; when there is none the
 * component draws nothing and the tab lists the missing one with the reason the record gives (`ToolStatesList`).
 */
export const ClassificationFacts: React.FC<{ classification?: ChemicalClassification | null }> = ({ classification }) => {
  const facts: Array<{ label: string; value: string; tone: string }> = [];
  if (classification?.mibig_chemical_class) {
    facts.push({
      label: mibigClassLabel(classification),
      value: mibigClassEntry(classification) ? `${classification.mibig_chemical_class} (${mibigClassEntry(classification)})` : classification.mibig_chemical_class,
      tone: 'text-cyan-700 dark:text-cyan-400',
    });
  }
  if (classification?.scaffold_family) {
    facts.push({ label: 'Structural Scaffold Topology', value: classification.scaffold_family, tone: 'text-slate-800 dark:text-slate-100' });
  }
  if (facts.length === 0) return null;
  return (
    <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
      {facts.map((fact) => (
        <div key={fact.label} className="p-4 rounded-xl bg-slate-50 dark:bg-dark-950/40 border border-slate-200 dark:border-slate-800">
          <div className="text-caption uppercase tracking-wider text-slate-500 dark:text-slate-400 font-bold mb-1">{fact.label}</div>
          <div className={`text-sm font-bold font-mono break-words [overflow-wrap:anywhere] ${fact.tone}`}>{fact.value}</div>
        </div>
      ))}
    </div>
  );
};
