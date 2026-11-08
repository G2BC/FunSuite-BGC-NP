import React from 'react';
import { AlertTriangle } from 'lucide-react';
import type { StructureCompleteness } from '../../types/bgc';
import { PARTIAL_STRUCTURE_MEANING } from '../../utils/structureCompleteness';
import { RuleLink } from './RuleLink';

/**
 * Notice above a structure that is a fragment (T113): the flag and its recorded reason; what it means, what the step did about it and whose check it is are its tooltip
 * (T769). A note, not an alert: nothing failed, the value was withheld on purpose.
 */
export const PartialStructureNotice: React.FC<{
  completeness: StructureCompleteness;
  consequence: string;
}> = ({ completeness, consequence }) => (
  <div
    role="note"
    data-testid="partial-structure-notice"
    className="flex items-start gap-2 rounded-xl border border-amber-300 dark:border-amber-800 bg-amber-50 dark:bg-amber-950/30 px-3 py-2"
  >
    <AlertTriangle className="w-4 h-4 mt-0.5 shrink-0 text-amber-700 dark:text-amber-300" aria-hidden="true" />
    <div className="min-w-0 space-y-1 text-xs leading-relaxed text-amber-900 dark:text-amber-200">
      {/* T769: the flag is the line and the recorded reason its detail; what a partial structure is, what was withheld from it and whose check it is (rule CS-8) are the tooltip */}
      <p title={`${PARTIAL_STRUCTURE_MEANING} ${consequence} Flag set by FunSuite, not by RAIChU: ${completeness.method}, atoms counted by ${completeness.toolkit}.`}>
        <span className="font-semibold">Partial structure. </span>
        {completeness.reason ? <span className="break-words">{completeness.reason}.</span> : null}{' '}
        <RuleLink id="CS-8" />
      </p>
    </div>
  </div>
);

/**
 * A value a consumer withheld for a partial structure: the word for sighted users, the recorded
 * reason as the tooltip and for screen readers. Never a number, never a zero.
 */
export const WithheldValue: React.FC<{ reason: string; label?: string }> = ({ reason, label = 'Withheld' }) => (
  <span className="text-caption text-amber-800 dark:text-amber-300" title={`${label}: ${reason}`}>
    {label}
    <span className="sr-only">: {reason}</span>
  </span>
);

/**
 * One line above a sample-level table (T113): how many structures are partial and what that means
 * for the cells below. Nothing is rendered when none is partial.
 */
export const PartialStructureSummary: React.FC<{
  partial: number;
  total: number;
  /** What `total` counts, e.g. "clusters with a predicted structure". */
  totalLabel?: string;
  consequence: string;
}> = ({ partial, total, totalLabel = 'clusters', consequence }) => {
  if (partial === 0) return null;
  return (
    <div
      role="note"
      data-testid="partial-structure-summary"
      className="flex items-start gap-2 rounded-xl border border-amber-300 dark:border-amber-800 bg-amber-50 dark:bg-amber-950/30 px-3 py-2"
    >
      <AlertTriangle className="w-4 h-4 mt-0.5 shrink-0 text-amber-700 dark:text-amber-300" aria-hidden="true" />
      <p className="text-xs leading-relaxed text-amber-900 dark:text-amber-200">
        {/* T630 (board decision 73): the count is the line; what a partial structure is, and what it is withheld from, is the tooltip */}
        <span className="font-semibold" title={`${PARTIAL_STRUCTURE_MEANING} ${consequence}`}>
          {partial} of {total} {totalLabel} {partial === 1 ? 'has a partial structure' : 'have partial structures'}.
        </span>{' '}
        <RuleLink id="CS-8" />
      </p>
    </div>
  );
};
