import React, { useId } from 'react';
import { Info } from 'lucide-react';
import {
  ANNOTATE_STATES_NOT_RECORDED,
  annotatorNotRun,
  annotatorStateGroups,
  annotatorTools,
  hasAnnotateStatesToSay,
  optInLeftOut,
  splitNotRun,
  type AnnotateStatesView,
  type AnnotatorStateGroup,
} from '../../utils/annotationRecord';
import { ToolStateChip } from '../common/ToolStateNote';

/**
 * How BGC Annotate's run ended, said in the web (T432, board decision 52: "when a tool as ClassyFire is not able to run, this information must
 * be shown in the web interface; do not show empty frontend components"). The annotators that failed, the ones the run did not list and the
 * tools of an annotator that ran without them are named with a state word and the reason the report records, unchanged, once
 * (`utils/annotationRecord.ts` `bgcAnnotateStates` reads the dataset's `metadata.bgc_annotate`); an opt-in annotator the run did not ask for
 * (CUPP) is one plain line, never a row. Nothing is drawn when there is nothing to say.
 */

const BOX = 'rounded-xl border border-dashed border-slate-400 dark:border-slate-600 bg-slate-50 dark:bg-dark-950/40 px-3 py-2 text-xs leading-relaxed text-slate-700 dark:text-slate-300 [overflow-wrap:anywhere]';
const FAILED_ROW = 'border-l-2 border-rose-700 dark:border-rose-400 pl-2 text-rose-900 dark:text-rose-200';

const GroupRow: React.FC<{ group: AnnotatorStateGroup }> = ({ group }) => {
  const failed = group.kind === 'failed';
  return (
    <li data-state={group.kind} data-annotators={group.members.map((m) => m.annotator).join(' ')} className={`space-y-0.5 ${failed ? FAILED_ROW : ''}`}>
      <p className="flex flex-wrap items-center gap-x-2 gap-y-1">
        <ToolStateChip kind={group.kind} word={failed ? 'Failed' : 'Not requested'} />
        <span className="font-mono font-semibold text-slate-900 dark:text-slate-100">{group.members.map((m) => m.label).join(', ')}</span>
      </p>
      <p data-testid="annotator-state-reason">{group.reason}</p>
    </li>
  );
};

/**
 * The statement about the annotators of a run: one row per state and reason (failures first), then a failed reconciliation (which leaves no
 * summary), the summaries the merge could not place, and the opt-in annotators left out as one plain line. `null` when the dataset records no
 * tool run (the caller says what it said before) and when there is nothing to say.
 */
export const AnnotatorStatesPanel: React.FC<{ states: AnnotateStatesView; heading: string; as?: 'h3' | 'h4' | 'h5' }> = ({ states, heading, as: Heading = 'h4' }) => {
  const headingId = useId();
  if (states.state !== 'recorded' || !hasAnnotateStatesToSay(states)) return null;
  const groups = annotatorStateGroups(states);
  const optIn = optInLeftOut(states);
  const rows = groups.length > 0 || states.reconciliation.state === 'failed' || states.notPlaced !== null;
  return (
    <section aria-labelledby={headingId} data-testid="annotator-states" className={BOX}>
      {rows && (
        <>
          <Heading id={headingId} className="text-xs font-semibold text-slate-900 dark:text-slate-100">
            {heading}
          </Heading>
          <ul className="mt-1.5 space-y-2 list-none">
            {groups.map((group) => (
              <GroupRow key={`${group.kind}-${group.reason}`} group={group} />
            ))}
            {states.reconciliation.state === 'failed' && (
              <li data-state="failed" data-annotators="annotation_reconcile" className={`space-y-0.5 ${FAILED_ROW}`}>
                <p className="flex flex-wrap items-center gap-x-2 gap-y-1">
                  <ToolStateChip kind="failed" word="Failed" />
                  <span className="font-mono font-semibold text-slate-900 dark:text-slate-100">annotation_reconcile</span>
                </p>
                <p data-testid="annotator-state-reason">{states.reconciliation.reason}</p>
              </li>
            )}
            {states.notPlaced !== null && (
              <li data-state="not_placed" className="space-y-0.5">
                <p data-testid="annotator-state-reason">{states.notPlaced.words}</p>
              </li>
            )}
          </ul>
        </>
      )}
      {!rows && (
        <Heading id={headingId} className="sr-only">
          {heading}
        </Heading>
      )}
      {optIn.length > 0 && (
        <p data-testid="annotator-opt-in-line" className={rows ? 'mt-2 pt-2 border-t border-slate-200 dark:border-slate-700' : ''}>
          <span className="font-semibold text-slate-900 dark:text-slate-100">Not requested (opt-in): </span>
          {optIn.map((entry) => `${entry.annotator} (${entry.tool})`).join(', ')}. The run did not ask for {optIn.length === 1 ? 'it' : 'them'}, so no result is shown. The report records:{' '}
          {optIn.map((entry) => entry.reason).join(' ')}
        </p>
      )}
    </section>
  );
};

/**
 * The BGC Annotate tab's one statement about the run (T629, board decision 73: "a tool that failed keeps one short line"): the annotators that FAILED, one line
 * for each reason, and a failed reconciliation. Annotators that were not requested, the opt-in ones left out and tools that were not installed are not
 * said here: the tab shows data. `null` when nothing failed or the dataset records no tool run.
 */
export const AnnotatorFailures: React.FC<{ states: AnnotateStatesView; reconciliation?: boolean }> = ({ states, reconciliation = true }) => {
  if (states.state !== 'recorded') return null;
  const failed = annotatorStateGroups(states).filter((group) => group.kind === 'failed');
  const reconcileFailed = reconciliation && states.reconciliation.state === 'failed';
  if (failed.length === 0 && !reconcileFailed) return null;
  return (
    <ul data-testid="annotator-failures" aria-label="Annotators that failed" className="space-y-1.5 list-none text-xs [overflow-wrap:anywhere]">
      {failed.map((group) => (
        <li key={group.reason} data-state="failed" data-annotators={group.members.map((m) => m.annotator).join(' ')} className={FAILED_ROW}>
          <span className="font-semibold">Failed:</span> <span className="font-mono font-semibold">{group.members.map((m) => m.label).join(', ')}</span>
          {' '}
          <span data-testid="annotator-state-reason">{group.reason}</span>
        </li>
      ))}
      {reconcileFailed && states.reconciliation.state === 'failed' && (
        <li data-state="failed" data-annotators="annotation_reconcile" className={FAILED_ROW}>
          <span className="font-semibold">Failed:</span> <span className="font-mono font-semibold">annotation_reconcile</span>{' '}
          <span data-testid="annotator-state-reason">{states.reconciliation.reason}</span>
        </li>
      )}
    </ul>
  );
};

/** The sentence under a statement that has no tool-run record to read (a sample with no BGC Annotate report, or a file written before the record): no cause is named. */
export const AnnotatorStatesNotRecorded: React.FC = () => (
  <p data-testid="annotator-states-not-recorded" className="flex items-start gap-2 text-xs text-slate-700 dark:text-slate-300 [overflow-wrap:anywhere]">
    <Info className="w-4 h-4 mt-0.5 shrink-0 text-slate-600 dark:text-slate-400" aria-hidden="true" />
    <span>{ANNOTATE_STATES_NOT_RECORDED}</span>
  </p>
);

/**
 * What a cell, a card or a drawer says for an annotator that did not search the gene or cluster it is about: its recorded state word and the
 * annotator, and with `detail` the reason the report records for each of its tools that did not run. A dataset that records no state for it
 * gets `fallback` (what the view said before): no cause is named.
 */
export const AnnotatorNotRun: React.FC<{
  states: AnnotateStatesView;
  annotator: string;
  /** `gene` or `cluster`: what a state of "ran, but not here" is about. */
  unit: 'gene' | 'cluster';
  detail?: boolean;
  fallback: React.ReactNode;
}> = ({ states, annotator, unit, detail = false, fallback }) => {
  const view = annotatorNotRun(states, annotator);
  if (view.state === 'not_recorded') return <>{fallback}</>;
  const searched = view.kind === 'ran' || view.kind === 'partial';
  return (
    <span data-testid="annotator-not-run" data-state={view.kind} className="text-slate-700 dark:text-slate-300">
      <span className={`font-semibold ${view.kind === 'failed' ? 'text-rose-800 dark:text-rose-300' : 'text-slate-900 dark:text-slate-100'}`}>{view.word}</span>
      {': '}
      <span className="font-mono">{annotator}</span>
      {detail && (
        <>
          {searched ? ` ran on the sample but searched no ${unit} here.` : '.'}
          {view.reasons.map((entry) => (
            <span key={`${entry.tool}-${entry.reason}`} className="block text-caption text-slate-700 dark:text-slate-300">
              {entry.tool}: {entry.reason}
            </span>
          ))}
        </>
      )}
    </span>
  );
};

/**
 * The annotators a cluster's summary does not list as having searched it (T432): the ones that failed, the ones the run did not list and the
 * ones that ran on the sample but searched nothing here, each with its recorded state word (the reasons are said once, above the table). The
 * opt-in `cupp` left out is the page's one plain line, not this cell's. An annotator the dataset records no state for is "Not run", as before.
 */
export const NotRunLines: React.FC<{ names: readonly string[]; states: AnnotateStatesView }> = ({ names, states }) => {
  const split = splitNotRun(states, names);
  const line = (word: string, ids: string[], tone = 'text-slate-700 dark:text-slate-300') =>
    ids.length === 0 ? null : (
      <p className={`${tone} [overflow-wrap:anywhere]`} data-testid="bgc-annotate-not-run" data-word={word}>
        {word}: <span className="font-mono">{ids.join(', ')}</span>
      </p>
    );
  return (
    <>
      {line('Failed', split.failed, 'font-semibold text-rose-800 dark:text-rose-300')}
      {line('Not requested', split.notRequested)}
      {line('Not searched', split.notSearched)}
      {line('Not run', split.unlisted)}
    </>
  );
};


/**
 * The state of each tool of one annotator that has a part in a value the gene lacks (T432): the localization annotator's SignalP, DeepTMHMM2,
 * Phobius, PTS rules and DeepLoc, each as ran (with the proteins it found a row for) or with the reason the report records. `null` when the
 * dataset records no run of the annotator: the caller then says what it said before.
 */
export const AnnotatorToolStates: React.FC<{ states: AnnotateStatesView; annotator: string }> = ({ states, annotator }) => {
  const tools = annotatorTools(states, annotator);
  if (tools === null || tools.length === 0) return null;
  return (
    <ul data-testid="annotator-tool-states" aria-label={`The tools of ${annotator}`} className="mt-1 space-y-0.5 list-none">
      {tools.map((tool) => (
        <li key={tool.tool} data-state={tool.status} className="text-caption text-slate-700 dark:text-slate-300 [overflow-wrap:anywhere]">
          <span className="font-mono font-semibold text-slate-900 dark:text-slate-100">{tool.tool}</span>{' '}
          <span className={tool.status === 'failed' ? 'font-semibold text-rose-800 dark:text-rose-300' : 'font-semibold'}>{tool.word}</span>
          {tool.status === 'done' ? (tool.rowsWords ? `: ${tool.rowsWords}.` : '.') : `: ${tool.reason ?? ''}`}
        </li>
      ))}
    </ul>
  );
};
