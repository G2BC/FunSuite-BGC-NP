import React, { useId } from 'react';
import { Info } from 'lucide-react';
import {
  DEFAULT_ON_TOOLS,
  OPT_IN_HOW_TO,
  OPT_IN_TOOLS,
  TOOL_LABELS,
  TOOL_STATE_WORDS,
  ToolState,
  ToolReason,
  ToolStateGroup,
  ToolStateKind,
  ToolStep,
  ToolSummary,
  groupSameStates,
  notRequestedOptIns,
  stateText,
  stepNotRun,
  summaryWord,
  toolRowId,
  unansweredStates,
} from '../../utils/toolStates';

/**
 * The way every result component says a tool did not give it anything (T429, decision 52). A component with nothing to show is never
 * drawn empty: the view says the tool's name, a state word and the reason the producer recorded, in the record's own words
 * (`utils/toolStates.ts`). A tool that was not run is a plain statement, not a frame with nothing in it; an opt-in tool the run did not
 * ask for draws no component at all, only one plain line naming it.
 */

const BOX = 'rounded-xl border px-3 py-2 text-xs leading-relaxed [overflow-wrap:anywhere]';
const NEUTRAL_BOX = `${BOX} border-dashed border-slate-300 dark:border-slate-700 bg-slate-50 dark:bg-dark-950/40 text-slate-700 dark:text-slate-300`;
/** The row of a failed tool inside a neutral box: a rose edge and rose text, the rest of the box stays calm. */
const FAILED_ROW = 'border-l-2 border-rose-700 dark:border-rose-400 pl-2 text-rose-900 dark:text-rose-200';

/** The chip of a state word: a box with its own border, never colour alone (the word is the state). */
const CHIP_TONE: Record<ToolStateKind, string> = {
  failed: 'border-rose-700 dark:border-rose-400 bg-rose-100 dark:bg-rose-950/60 text-rose-900 dark:text-rose-200',
  skipped: 'border-slate-500 dark:border-slate-400 bg-white dark:bg-dark-900 text-slate-800 dark:text-slate-200',
  no_answer: 'border-amber-700 dark:border-amber-400 bg-amber-50 dark:bg-amber-950/60 text-amber-900 dark:text-amber-200',
  not_run: 'border-amber-700 dark:border-amber-400 bg-amber-50 dark:bg-amber-950/60 text-amber-900 dark:text-amber-200',
  withheld: 'border-slate-500 dark:border-slate-400 bg-white dark:bg-dark-900 text-slate-800 dark:text-slate-200',
  no_input: 'border-slate-500 dark:border-slate-400 bg-white dark:bg-dark-900 text-slate-800 dark:text-slate-200',
  not_computed: 'border-slate-500 dark:border-slate-400 bg-white dark:bg-dark-900 text-slate-800 dark:text-slate-200',
  not_requested: 'border-slate-500 dark:border-slate-400 bg-white dark:bg-dark-900 text-slate-800 dark:text-slate-200',
  answered: 'border-emerald-700 dark:border-emerald-400 bg-emerald-50 dark:bg-emerald-950/60 text-emerald-900 dark:text-emerald-200',
};

export const ToolStateChip: React.FC<{ kind: ToolStateKind | 'partial'; word: string }> = ({ kind, word }) => (
  <span
    className={`inline-flex items-center rounded-xl border px-2 py-0.5 text-caption font-semibold whitespace-nowrap ${
      kind === 'partial' ? CHIP_TONE.no_answer : CHIP_TONE[kind]
    }`}
    data-state-word={kind}
  >
    {word}
  </span>
);

const statusSuffix = (httpStatus: number | null): React.ReactNode =>
  httpStatus !== null ? <span className="ml-1.5 text-caption font-mono">(HTTP {httpStatus})</span> : null;

/**
 * The plain line that names the opt-in tools a run did not ask for (CHAMOIS, Deep-PK) and how to ask for one; a tool that is ON by default
 * (PARAS, T453) and that the run left out is a second sentence, "Turned off (on by default)", never "opt-in". Nothing is drawn when there
 * are none. It is a sentence, never a component with a frame: a tool left out is a choice, not a failure.
 */
export const NotRequestedLine: React.FC<{ tools: readonly { tool: ToolState['tool']; label: string }[]; className?: string }> = ({ tools, className = '' }) => {
  if (tools.length === 0) return null;
  const turnedOff = tools.filter((t) => DEFAULT_ON_TOOLS.has(t.tool));
  const optIn = tools.filter((t) => !DEFAULT_ON_TOOLS.has(t.tool));
  return (
    <>
      {optIn.length > 0 && (
        <p data-testid="not-requested-line" className={`text-xs text-slate-700 dark:text-slate-300 [overflow-wrap:anywhere] ${className}`}>
          <span className="font-semibold text-slate-900 dark:text-slate-100">Not requested (opt-in): </span>
          {optIn.map((t) => t.label).join(', ')}. The run did not ask for {optIn.length === 1 ? 'it' : 'them'}, so no result is shown.
          {optIn.map((t) => (OPT_IN_HOW_TO[t.tool] ? ` To add ${optIn.length === 1 ? 'it' : t.label}, ${OPT_IN_HOW_TO[t.tool]}.` : '')).join('')}
        </p>
      )}
      {turnedOff.length > 0 && (
        <p data-testid="turned-off-line" className={`text-xs text-slate-700 dark:text-slate-300 [overflow-wrap:anywhere] ${optIn.length > 0 ? 'mt-1.5' : className}`}>
          <span className="font-semibold text-slate-900 dark:text-slate-100">Turned off (on by default): </span>
          {turnedOff.map((t) => t.label).join(', ')}. No result is shown for {turnedOff.length === 1 ? 'it' : 'them'}.
          {turnedOff.map((t) => (OPT_IN_HOW_TO[t.tool] ? ` To use ${turnedOff.length === 1 ? 'it' : t.label}, ${OPT_IN_HOW_TO[t.tool]}.` : '')).join('')}
        </p>
      )}
    </>
  );
};

/**
 * What one cluster's tab lists for the tools that gave it nothing (the tab draws a card only for a tool that has a result): one box,
 * one row per tool with its name, the state word and the recorded reason, then the plain line of the opt-in tools not requested.
 * `null` when every tool answered or was an opt-in left out.
 */
export const ToolStatesList: React.FC<{ states: readonly ToolState[]; heading: string; groupSame?: boolean }> = ({ states, heading, groupSame = false }) => {
  const headingId = useId();
  // T430: with `groupSame`, tools that share a state word and a reason are ONE row naming them together ("RAIChU, BGC-MAP: Not asked. The
  // Class only route runs no structure engine."), so a reason a route gives to three tools is not said three times.
  const unanswered = unansweredStates(states);
  const rows = groupSame
    ? groupSameStates(unanswered)
    : unanswered.map((row) => ({ tools: [row.tool], label: row.label, kind: row.kind, word: row.word, reason: row.reason, httpStatus: row.httpStatus }));
  const optIns = notRequestedOptIns(states);
  if (rows.length === 0 && optIns.length === 0) return null;
  return (
    <section aria-labelledby={headingId} data-testid="tool-states-list" className={NEUTRAL_BOX}>
      {rows.length > 0 && (
        <>
          <h4 id={headingId} className="text-xs font-semibold text-slate-900 dark:text-slate-100">
            {heading}
          </h4>
          <ul className="mt-1.5 space-y-2">
            {rows.map((row) => {
              const text = stateText(row);
              return (
                <li
                  key={row.tools.join(' ')}
                  data-tool={row.tools.join(' ')}
                  data-state={row.kind}
                  className={row.kind === 'failed' ? FAILED_ROW : undefined}
                >
                  <p className="flex flex-wrap items-center gap-x-2 gap-y-1">
                    <span className="font-semibold text-slate-900 dark:text-slate-100">{row.label}</span>
                    <ToolStateChip kind={row.kind} word={row.word} />
                  </p>
                  {text && (
                    <p className="mt-0.5" data-testid="tool-state-reason">
                      {text}
                      {statusSuffix(row.httpStatus)}
                    </p>
                  )}
                </li>
              );
            })}
          </ul>
        </>
      )}
      {rows.length === 0 && (
        <h4 id={headingId} className="sr-only">
          {heading}
        </h4>
      )}
      <NotRequestedLine tools={optIns} className={rows.length > 0 ? 'mt-2 pt-2 border-t border-slate-200 dark:border-slate-700' : ''} />
    </section>
  );
};

/** At most this many distinct recorded reasons of a failure or a skip are shown at once at page level; the others sit in a disclosure. */
export const MAX_VISIBLE_GROUPS = 2;
/** At most this many cluster ids follow a reason before the rest sit in a disclosure. */
export const MAX_VISIBLE_IDS = 3;

const clusters = (n: number): string => `${n} cluster${n === 1 ? '' : 's'}`;

const DISCLOSURE =
  'cursor-pointer rounded text-cyan-700 dark:text-cyan-300 underline focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:outline-none';

/** The clusters a reason is about: the first few, the rest behind a disclosure. Only when it is not the whole sample. */
const ClusterIds: React.FC<{ ids: readonly string[] }> = ({ ids }) => {
  const shown = ids.slice(0, MAX_VISIBLE_IDS);
  const rest = ids.slice(MAX_VISIBLE_IDS);
  return (
    <div className="text-caption text-slate-700 dark:text-slate-300 font-mono">
      {shown.join(', ')}
      {rest.length > 0 && (
        <>
          {' '}
          <details className="inline">
            <summary className={`inline ${DISCLOSURE}`}>and {rest.length} more</summary>
            <span className="[overflow-wrap:anywhere]">{rest.join(', ')}</span>
          </details>
        </>
      )}
    </div>
  );
};

const ReasonText: React.FC<{ reason: ToolReason; kind: ToolStateKind }> = ({ reason, kind }) => {
  const text = stateText({ kind, reason: reason.reason });
  if (!text) return null;
  return (
    <p data-testid="tool-state-reason">
      {text}
      {statusSuffix(reason.httpStatus)}
    </p>
  );
};

/**
 * One state of a tool over the sample: the word, how many clusters, and the recorded reason said once. A failure or a skip keeps each of its
 * reasons; the states that are not a problem (Not asked, No input, Not computed) fold their reasons into one line, the several behind a
 * disclosure. The cluster ids are named only when the state is not the whole sample's.
 */
const GroupLine: React.FC<{ group: ToolStateGroup; tool: ToolState['tool']; total: number; showWord: boolean }> = ({ group, tool, total, showWord }) => {
  const failed = group.kind === 'failed';
  const single = group.reasons.length === 1;
  return (
    <li
      data-tool={tool}
      data-state={group.kind}
      className={`space-y-0.5 ${failed ? FAILED_ROW : ''}`}
    >
      <p className="flex flex-wrap items-baseline gap-x-2 gap-y-0.5">
        {showWord && <ToolStateChip kind={group.kind} word={TOOL_STATE_WORDS[group.kind]} />}
        <span className="font-semibold text-slate-900 dark:text-slate-100">{clusters(group.bgcIds.length)}</span>
      </p>
      {single ? (
        <ReasonText reason={group.reasons[0]} kind={group.kind} />
      ) : (
        <details>
          <summary className={`${DISCLOSURE} min-h-6 w-fit py-0.5`}>
            {group.reasons.length} recorded reasons ({group.reasons.map((r) => r.bgcIds.length).join(' + ')} clusters)
          </summary>
          <ul className="mt-1 space-y-1">
            {group.reasons.map((reason, index) => (
              <li key={index}>
                <ReasonText reason={reason} kind={group.kind} />
                <ClusterIds ids={reason.bgcIds} />
              </li>
            ))}
          </ul>
        </details>
      )}
      {single && group.bgcIds.length < total && <ClusterIds ids={group.bgcIds} />}
    </li>
  );
};

/**
 * The page's statement for a step (the Chemical Classification and Bioactivity & Properties pages): one row per tool with its state word
 * over the whole sample and the reasons the records recorded, said ONCE (a tool whose service was down for every cluster is one row, not
 * a repeat in every table row), then the plain line of the opt-in tools the run did not ask for. A table cell whose tool has no value prints
 * only the state word and points here (`aria-describedby` the row's `toolRowId`). When the step wrote no record for any cluster, one
 * statement says the step has no results.
 */
export const ToolStatesPanel: React.FC<{ step: ToolStep; summaries: readonly ToolSummary[]; heading: string; stepTitle: string }> = ({ step, summaries, heading, stepTitle }) => {
  const headingId = useId();
  if (summaries.length === 0) return null;
  if (stepNotRun(summaries)) {
    return (
      <section aria-labelledby={headingId} data-testid="tool-states-panel" data-step={step} className={`${NEUTRAL_BOX} flex items-start gap-2`}>
        <Info className="w-4 h-4 mt-0.5 shrink-0 text-slate-600 dark:text-slate-400" aria-hidden="true" />
        <div className="min-w-0 space-y-1">
          <h3 id={headingId} className="text-xs font-semibold text-slate-900 dark:text-slate-100">
            {stepTitle} has no results for this sample
          </h3>
          <p>
            No cluster has a {stepTitle} record: the step has not run on this sample, or it did not finish. The records give no other reason.
          </p>
        </div>
      </section>
    );
  }
  const rows = summaries.filter((s) => !(OPT_IN_TOOLS.has(s.tool) && s.overall === 'not_requested'));
  const optIns = summaries.filter((s) => OPT_IN_TOOLS.has(s.tool) && s.overall === 'not_requested');
  return (
    <section aria-labelledby={headingId} data-testid="tool-states-panel" data-step={step} className={NEUTRAL_BOX}>
      <h3 id={headingId} className="text-xs font-semibold text-slate-900 dark:text-slate-100">
        {heading}
      </h3>
      <ul className="mt-1.5 space-y-2.5">
        {rows.map((summary) => {
          const visible = summary.groups.slice(0, MAX_VISIBLE_GROUPS);
          const more = summary.groups.slice(MAX_VISIBLE_GROUPS);
          return (
            <li key={summary.tool} id={toolRowId(step, summary.tool)} data-tool={summary.tool} data-state={summary.overall} className="space-y-1 scroll-mt-24">
              <p className="flex flex-wrap items-center gap-x-2 gap-y-1">
                <span className="font-semibold text-slate-900 dark:text-slate-100">{summary.label}</span>
                <ToolStateChip kind={summary.overall} word={summaryWord(summary)} />
                {summary.counts.answered > 0 && (
                  <span className="text-slate-700 dark:text-slate-300">
                    answered for {summary.counts.answered} of {summary.asked} {summary.asked === 1 ? 'cluster' : 'clusters'} it was asked about
                  </span>
                )}
              </p>
              {summary.groups.length > 0 && (
                <ul className="space-y-1.5 border-l-2 border-slate-300 dark:border-slate-700 pl-3">
                  {visible.map((group, index) => (
                    <GroupLine key={`${group.kind}-${index}`} group={group} tool={summary.tool} total={summary.total} showWord={!(summary.groups.length === 1 && summary.groups[0].kind === summary.overall)} />
                  ))}
                  {more.length > 0 && (
                    <li>
                      <details>
                        <summary className={`${DISCLOSURE} min-h-6 w-fit py-0.5`}>
                          {more.length} more state{more.length === 1 ? '' : 's'} of {summary.label}
                        </summary>
                        <ul className="mt-1.5 space-y-1.5">
                          {more.map((group, index) => (
                            <GroupLine key={`${group.kind}-more-${index}`} group={group} tool={summary.tool} total={summary.total} showWord={!(summary.groups.length === 1 && summary.groups[0].kind === summary.overall)} />
                          ))}
                        </ul>
                      </details>
                    </li>
                  )}
                </ul>
              )}
            </li>
          );
        })}
      </ul>
      <NotRequestedLine tools={optIns} className="mt-2 pt-2 border-t border-slate-200 dark:border-slate-700" />
    </section>
  );
};

/**
 * A table cell whose tool gave this row nothing (T429): the state word alone, never the long reason (it is said once, in the page's
 * `ToolStatesPanel`), pointing at that row (`aria-describedby`), so a screen reader hears the word and then the page's statement.
 */
export const ToolStateCell: React.FC<{ state: ToolState; step: ToolStep }> = ({ state, step }) => (
  <span
    data-state-cell={state.kind}
    aria-describedby={toolRowId(step, state.tool)}
    className={`text-caption whitespace-nowrap ${
      state.kind === 'failed' ? 'font-semibold text-rose-800 dark:text-rose-300' : 'text-slate-700 dark:text-slate-300'
    }`}
  >
    {state.word}
  </span>
);

/**
 * A table cell or a tile that has no value, away from a page statement (T430): the Explorer has no `ToolStatesPanel` to point at, so the
 * cell prints the state word and carries the recorded reason itself, as the tooltip and as text for a screen reader (the pattern of
 * `WithheldValue`). Never a dash or "N/A" standing for a tool.
 */
export const ToolStateInline: React.FC<{ state: Pick<ToolState, 'kind' | 'word' | 'reason'> }> = ({ state }) => {
  const text = stateText(state);
  return (
    <span
      data-state-cell={state.kind}
      title={text ? `${state.word}: ${text}` : state.word}
      className={state.kind === 'failed' ? 'font-sans text-caption font-semibold text-rose-800 dark:text-rose-300' : 'font-sans text-caption text-slate-700 dark:text-slate-300'}
    >
      {state.word}
      {text && <span className="sr-only">: {text}</span>}
    </span>
  );
};

/**
 * What a funnel stage card says in place of a count of zero when the tool behind it gave the sample nothing (T430): the tool's name, its state
 * word over the sample and the reasons the records recorded, in their own words, the first few; a stage never prints "0 of N" for a tool that
 * did not run. The page's `ToolStatesPanel` has the whole account.
 */
export const StageToolState: React.FC<{ summary: ToolSummary }> = ({ summary }) => (
  <div data-testid="stage-tool-state" data-tool={summary.tool} data-state={summary.overall} className="space-y-1 text-xs leading-relaxed text-slate-700 dark:text-slate-300 [overflow-wrap:anywhere]">
    <p className="flex flex-wrap items-center gap-x-2 gap-y-1">
      <span className="font-semibold text-slate-900 dark:text-slate-100">{summary.label}</span>
      <ToolStateChip kind={summary.overall} word={summaryWord(summary)} />
    </p>
    {summary.groups.slice(0, MAX_VISIBLE_GROUPS).map((group, index) => (
      <ReasonText key={`${group.kind}-${index}`} reason={group.reasons[0]} kind={group.kind} />
    ))}
  </div>
);

/**
 * The evidence a record holds none of (the closest characterised cluster, antiSMASH's core structure hint, FunBGCeX's RiPP call) as ONE plain
 * line, never a frame with a sentence in it (T430). The producer records the same empty list whether the search found nothing or could not
 * run (T434 asks for a record field that tells them apart), so the line says exactly that: nothing is recorded, and the record does not say why.
 */
export const NothingRecordedLine: React.FC<{ what: readonly string[]; className?: string }> = ({ what, className = '' }) => {
  if (what.length === 0) return null;
  return (
    <p data-testid="nothing-recorded-line" className={`text-xs text-slate-700 dark:text-slate-300 [overflow-wrap:anywhere] ${className}`}>
      <span className="font-semibold text-slate-900 dark:text-slate-100">Nothing recorded: </span>
      {what.join(', ')}. The record holds none and does not say whether the search found none or could not run.
    </p>
  );
};
