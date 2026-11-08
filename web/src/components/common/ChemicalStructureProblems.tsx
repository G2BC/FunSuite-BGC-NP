import React from 'react';
import { AlertTriangle } from 'lucide-react';
import type { ChemicalStructureProblem } from '../../utils/chemicalStructureProblems';

/**
 * What the Chemical Structure step could not read, parse or draw for this BGC (T115), with the reason it recorded. The
 * prediction is still shown: a note says what is missing or was replaced, it does not hide the result. T769: the heading is the count, not a sentence.
 */
export const ChemicalStructureProblemsNotice: React.FC<{ problems: ChemicalStructureProblem[] }> = ({ problems }) => {
  if (problems.length === 0) return null;
  return (
    <div
      role="note"
      data-testid="chemical-structure-problems-notice"
      className="flex items-start gap-2 rounded-xl border border-amber-300 dark:border-amber-800 bg-amber-50 dark:bg-amber-950/30 px-3 py-2"
    >
      <AlertTriangle className="w-4 h-4 mt-0.5 shrink-0 text-amber-700 dark:text-amber-300" aria-hidden="true" />
      <div className="min-w-0 space-y-1 text-xs leading-relaxed text-amber-900 dark:text-amber-200">
        <p className="font-semibold">
          {problems.length} {problems.length === 1 ? 'problem' : 'problems'} recorded
        </p>
        <ul className="list-disc pl-4 space-y-0.5">
          {problems.map((problem, idx) => (
            <li key={`${problem.stage}-${idx}`} className="break-words">
              <span className="font-semibold">{problem.label}: </span>
              {problem.message}
            </li>
          ))}
        </ul>
      </div>
    </div>
  );
};
