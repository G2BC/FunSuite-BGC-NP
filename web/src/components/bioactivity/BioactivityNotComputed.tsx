import React from 'react';
import { Info } from 'lucide-react';

/** Why the five Bioactivity & Properties scores are null (T11): the one place this sentence lives. */
export const BIOACTIVITY_NOT_COMPUTED_REASON = 'no bioactivity predictor is wired';

/**
 * Bioactivity & Properties empty state for a value the JSON holds as `null` (`not_computed`), shown instead of a
 * zero radar, gauge or badge (T67). `reason` defaults to the bioactivity-score one; `inline`
 * fits a table cell or a metric tile, keeping the reason for screen readers and the tooltip.
 */
export const BioactivityNotComputed: React.FC<{ reason?: string; inline?: boolean }> = ({
  reason = BIOACTIVITY_NOT_COMPUTED_REASON,
  inline = false,
}) =>
  inline ? (
    <span className="text-caption text-slate-600 dark:text-slate-400" title={`Not computed: ${reason}`}>
      Not computed<span className="sr-only">: {reason}</span>
    </span>
  ) : (
    <div
      role="note"
      className="flex items-start gap-2 rounded-xl border border-dashed border-slate-300 dark:border-slate-700 bg-slate-50 dark:bg-dark-950/40 px-3 py-2"
    >
      <Info className="w-4 h-4 mt-0.5 shrink-0 text-slate-600 dark:text-slate-400" aria-hidden="true" />
      <p className="text-xs leading-relaxed text-slate-700 dark:text-slate-300">
        <span className="font-semibold text-slate-900 dark:text-slate-100">Not computed: </span>
        {reason}.
      </p>
    </div>
  );
