import React, { useId } from 'react';
import { AlertTriangle, CheckCircle2, XCircle, type LucideIcon } from 'lucide-react';
import type { ConsolidatedSampleReport, StepStatus, StepStatusLevel } from '../../types/bgc';
import type { StepId } from '../../utils/steps';
import { stepTitle } from '../../utils/steps';
import {
  caveatLines,
  missingToolLines,
  restLines,
  stepStatusOf,
  type StepToolLine,
} from '../../utils/stepStatus';

/**
 * The status level of a step, said where the step's results are shown (T452, `utils/stepStatus.ts` is the one reader): `Complete`, `Degraded`
 * or `Failed`, with the tools that lack a result, how many items, and the reasons the step recorded, verbatim. A step that records no level (a
 * report written before it) gets one plain sentence saying so; a level is never inferred. The word is the state: the icon is decorative and the
 * chip has its own border, so it never relies on colour alone. A REST service's result is labelled non-reproducible (decision 52 and Q9.4).
 */

const LEVEL_ICONS: Record<StepStatusLevel, { Icon: LucideIcon; icon: string }> = {
  complete: { Icon: CheckCircle2, icon: 'text-emerald-700 dark:text-emerald-400' },
  degraded: { Icon: AlertTriangle, icon: 'text-amber-700 dark:text-amber-400' },
  failed: { Icon: XCircle, icon: 'text-rose-700 dark:text-rose-400' },
};

/** The chip of a level: border, fill and text pairs hold 4.5:1 / 3:1 in both themes (the pairs of `ToolStateChip`). */
const LEVEL_CHIP: Record<StepStatusLevel, string> = {
  complete: 'border-emerald-700 dark:border-emerald-400 bg-emerald-50 dark:bg-emerald-950/60 text-emerald-900 dark:text-emerald-200',
  degraded: 'border-amber-700 dark:border-amber-400 bg-amber-50 dark:bg-amber-950/60 text-amber-900 dark:text-amber-200',
  failed: 'border-rose-700 dark:border-rose-400 bg-rose-100 dark:bg-rose-950/60 text-rose-900 dark:text-rose-200',
};

const LEVEL_BOX: Record<StepStatusLevel, string> = {
  complete: 'border-emerald-300 dark:border-emerald-800 bg-white dark:bg-dark-900/60',
  degraded: 'border-amber-500 dark:border-amber-600 bg-amber-50/60 dark:bg-amber-950/20',
  failed: 'border-rose-500 dark:border-rose-600 bg-rose-50 dark:bg-rose-950/20',
};

const WORDS: Record<StepStatusLevel, string> = { complete: 'Complete', degraded: 'Degraded', failed: 'Failed' };

/** The level as a word in a box of its own; `compact` drops the icon (inside a stage card). */
export const StepStatusChip: React.FC<{ level: StepStatusLevel; compact?: boolean }> = ({ level, compact = false }) => {
  const { Icon, icon } = LEVEL_ICONS[level];
  return (
    <span
      data-testid="step-status-chip"
      data-level={level}
      className={`inline-flex items-center gap-1 rounded-xl border px-2 py-0.5 text-caption font-semibold whitespace-nowrap ${LEVEL_CHIP[level]}`}
    >
      {!compact && <Icon className={`w-3.5 h-3.5 ${icon}`} aria-hidden="true" />}
      {WORDS[level]}
    </span>
  );
};

const ToolRow: React.FC<{ line: StepToolLine; showCounts: boolean; reasons: boolean }> = ({ line, showCounts, reasons }) => (
  <li data-tool={line.tool} data-state={line.state} className={line.state === 'failed' ? 'border-l-2 border-rose-700 dark:border-rose-400 pl-2' : 'border-l-2 border-amber-700 dark:border-amber-400 pl-2'}>
    <p className="flex flex-wrap items-center gap-x-2 gap-y-1">
      <span className="font-semibold text-slate-900 dark:text-slate-100">{line.label}</span>
      <span className="text-caption font-semibold rounded-xl border border-slate-500 dark:border-slate-400 px-2 py-0.5 text-slate-800 dark:text-slate-200">{line.word}</span>
      {line.required && <span className="text-caption text-slate-700 dark:text-slate-300">required by the step</span>}
      {line.counts && <span data-testid="step-tool-counts">{line.counts}</span>}
    </p>
    {reasons && line.reasons.length > 0 && (
      <ul className="mt-0.5 space-y-0.5" data-testid="step-tool-reasons">
        {line.reasons.map((reason) => (
          <li key={`${reason.text}|${reason.httpStatus ?? ''}`} className="[overflow-wrap:anywhere]">
            {reason.text}
            {reason.httpStatus !== null && <span className="ml-1.5 text-caption font-mono">(HTTP {reason.httpStatus})</span>}
            {showCounts && reason.count > 0 && <span className="ml-1.5 text-caption text-slate-700 dark:text-slate-300">for {reason.count} item(s)</span>}
          </li>
        ))}
      </ul>
    )}
  </li>
);

/**
 * The recorded status of a step as a statement. T630 (board decision 73: data first; a tool that failed keeps one short line): a `complete` step draws nothing
 * but the REST label of a service it used (a data qualifier, short; its full note is the tooltip), a `degraded` or `failed` step draws its chip and one row for each
 * tool that lacks a result with the counts and the reasons the step recorded, verbatim. The paragraphs that listed the tools that answered and the tools that were not
 * requested, and the summary of a complete step, are gone. `reasons={false}` leaves the reasons out where the page's own statement of the tools (`ToolStatesPanel`) says them.
 */
export const StepStatusBlock: React.FC<{ title: string; status: StepStatus; reasons?: boolean }> = ({ title, status, reasons = true }) => {
  const headingId = useId();
  const missing = missingToolLines(status);
  const rest = restLines(status);
  const caveats = caveatLines(status);
  const restBlock = rest.map((line) => (
    <p key={line.service} className="text-xs text-slate-700 dark:text-slate-300 [overflow-wrap:anywhere]" data-testid="rest-label" title={`${line.note}${line.servers ? ` Server header: ${line.servers}.` : ''}`}>
      {/* T768 (the review of 2026-11-08): one short plain line; the server's own header is in the tooltip with the full note */}
      <span className="font-semibold text-slate-900 dark:text-slate-100">{line.label}: online service, not reproducible</span> ({line.answers}
      {line.versions ? `; service version ${line.versions}` : ''})
    </p>
  ));
  if (status.level === 'complete') return rest.length === 0 ? null : <div className="space-y-1">{restBlock}</div>;
  return (
    <section
      aria-labelledby={headingId}
      data-testid="step-status"
      data-level={status.level}
      className={`rounded-xl border px-3 py-2 text-xs leading-relaxed text-slate-800 dark:text-slate-200 [overflow-wrap:anywhere] ${LEVEL_BOX[status.level]}`}
    >
      <h3 id={headingId} className="flex flex-wrap items-center gap-x-2 gap-y-1 text-xs font-semibold text-slate-900 dark:text-slate-100">
        <span>{title} status</span>
        <StepStatusChip level={status.level} />
      </h3>
      {missing.length === 0 ? (
        <p className="mt-1" data-testid="step-status-summary">
          {status.summary}
        </p>
      ) : (
        <>
          <ul className="mt-1.5 space-y-2" data-testid="step-status-missing">
            {missing.map((line) => (
              <ToolRow key={line.tool} line={line} showCounts={status.unit === 'bgc'} reasons={reasons} />
            ))}
          </ul>
          {/* what the step says about answers it counted (T462) */}
          {caveats.map((line) => (
            <p key={line.tool} className="mt-1.5" data-testid="step-status-caveat">
              {line.text}
            </p>
          ))}
        </>
      )}
      {rest.length > 0 && <div className="mt-1.5 space-y-1">{restBlock}</div>}
    </section>
  );
};

/** A step's status panel for a page of the dataset: nothing for a step that completed or records no level (T630), the recorded level and what lacks a result otherwise. */
export const StepStatusPanel: React.FC<{
  report: Pick<ConsolidatedSampleReport, 'metadata' | 'step_status'> | null | undefined;
  step: StepId;
  reasons?: boolean;
}> = ({ report, step, reasons = true }) => {
  const view = stepStatusOf(report, step);
  if (view.state === 'not_recorded') return null;
  return <StepStatusBlock title={stepTitle(step)} status={view.status} reasons={reasons} />;
};

/** The one line a job's Progress page prints for a stage that ended: the level chip and the sentence the step's log line says. */
export const StageStatusLine: React.FC<{ title: string; status: StepStatus | null; finished: boolean }> = ({ title, status, finished }) => {
  if (status === null) {
    // A stage that ended and recorded no level: say so; a stage still waiting or running has nothing to report yet.
    return finished ? (
      <p data-testid="stage-status-not-recorded" className="text-xs text-slate-700 dark:text-slate-300">
        {title} status level: not recorded for this job.
      </p>
    ) : null;
  }
  return (
    <div data-testid="stage-status" data-level={status.level} className="flex flex-wrap items-start gap-x-2 gap-y-1 text-xs text-slate-800 dark:text-slate-200">
      <span className="font-semibold text-slate-900 dark:text-slate-100">{title} status</span>
      <StepStatusChip level={status.level} />
      <span className="min-w-0 [overflow-wrap:anywhere]">{status.summary}</span>
    </div>
  );
};
