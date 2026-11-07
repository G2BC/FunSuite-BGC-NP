import React from 'react';
import type { StructureScopeView } from '../../utils/structureCompleteness';

/**
 * The chip that says what a predicted structure, the classes computed from it or its properties are OF (T454, board decision 56 Q9.2): a "Core scaffold" is the
 * product of the scaffold-forming enzymes alone, with no tailoring modelled, so it is not the final metabolite. Data first (decision 73): the label is the chip and
 * the sentence is its tooltip and its screen-reader description. `utils/structureCompleteness.ts` (`structureScope`, `bgcStructureScope`) decides whether there is
 * anything to say: a record with no scope (no SMILES, or a report written before T454) gets `null` and nothing is drawn.
 */
export const StructureScopeChip: React.FC<{ view: StructureScopeView | null }> = ({ view }) => {
  if (!view) return null;
  return (
    <span
      data-testid="structure-scope-chip"
      title={view.meaning}
      className="inline-flex max-w-full items-center rounded-xl border border-slate-500 dark:border-slate-400 bg-slate-50 dark:bg-dark-800 px-2 py-0.5 text-caption font-semibold whitespace-nowrap text-slate-800 dark:text-slate-200"
    >
      {view.label}
      <span className="sr-only">: {view.meaning}</span>
    </span>
  );
};
