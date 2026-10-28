import React, { useId } from 'react';
import { Info } from 'lucide-react';
import type { ConsolidatedBGC, ConsolidatedSampleReport } from '../../types/bgc';
import { ToolStateChip } from './ToolStateNote';
import { TOOL_NOTES_SHOWN } from '../../utils/toolRuns';
import { topBioactivityScore } from '../../utils/bioactivityScores';
import { noReferenceFamilyWords, readBigscapeMetadata, referenceFamilyView, referenceRun, singleGenomeRun } from '../../utils/bigscapeNetwork';
import {
  MINING_CHIP_TONE,
  MINING_NOT_IN_REPORT_TEXT,
  MINING_NOT_REQUESTED_TEXT,
  NO_REASON_RECORDED,
  bioactivityToolState,
  stateText,
  miningNotInReport,
  miningNotRequested,
  miningRowId,
  miningRows,
  miningStates,
  noGcfWords,
  noMibigHitWords,
  starfishRan,
  starfishRunState,
  STARFISH_RUN_STATE_TEXT,
  summarizeStep,
  summaryWord,
  toolRowId,
  toolsWithoutCallHere,
  type MiningStateKind,
  type MiningToolId,
  type MiningToolState,
  type ToolStateKind,
  type ToolSummary,
} from '../../utils/toolStates';

/**
 * How the BGC Mining pages say which tool ran, did not run or was not asked for (T431, decision 52: "when a tool is not able to run,
 * this information must be shown in the web interface; do not show empty frontend components"). The states are `utils/toolStates.ts`'s
 * (`miningStates`: the nine tools of the step, each in one of seven states with the reason the dataset recorded); nothing here reads a
 * report field. A tool that produced something is a row; a tool the run did not ask for, or that the report cannot be known to have been
 * asked for, is one plain line and never a card, a tile, a chart, a track or a column (the views that drew them check `starfishRan` etc.
 * first and draw nothing). The class strings are the ones of `ToolStateNote.tsx` (the Chemical Classification and Bioactivity &
 * Properties pages say the same thing the same way).
 */

const BOX = 'rounded-xl border px-3 py-2 text-xs leading-relaxed [overflow-wrap:anywhere]';
const NEUTRAL_BOX = `${BOX} border-dashed border-slate-300 dark:border-slate-700 bg-slate-50 dark:bg-dark-950/40 text-slate-700 dark:text-slate-300`;
const FAILED_ROW = 'border-l-2 border-rose-700 dark:border-rose-400 pl-2 text-rose-900 dark:text-rose-200';
const DISCLOSURE =
  'cursor-pointer rounded text-cyan-700 dark:text-cyan-300 underline focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:outline-none';

const names = (states: readonly { label: string }[]): string => states.map((s) => s.label).join(', ');

/**
 * The plain lines for the tools that gave the page nothing and are not a failure: the ones the job did not ask for, and the ones the
 * report cannot say anything about. A sentence, never a frame. Nothing is drawn when there are none.
 */
export const MiningStateLines: React.FC<{ states: readonly MiningToolState[]; className?: string }> = ({ states, className = '' }) => {
  const notRequested = miningNotRequested(states);
  const notInReport = miningNotInReport(states);
  if (notRequested.length === 0 && notInReport.length === 0) return null;
  return (
    <div data-testid="mining-state-lines" className={`space-y-1 text-xs text-slate-700 dark:text-slate-300 [overflow-wrap:anywhere] ${className}`}>
      {notRequested.length > 0 && (
        <p data-testid="mining-not-requested-line">
          <span className="font-semibold text-slate-900 dark:text-slate-100">Not requested: </span>
          {names(notRequested)}. {MINING_NOT_REQUESTED_TEXT.replace(/\bit\b/, notRequested.length === 1 ? 'it' : 'them')}
        </p>
      )}
      {notInReport.length > 0 && (
        <p data-testid="mining-not-in-report-line">
          <span className="font-semibold text-slate-900 dark:text-slate-100">Not in this report: </span>
          {names(notInReport)}. {MINING_NOT_IN_REPORT_TEXT.replace(/\bit\b/, notInReport.length === 1 ? 'it' : 'them')}
        </p>
      )}
    </div>
  );
};

const NotesList: React.FC<{ state: MiningToolState }> = ({ state }) => {
  const shown = state.notes.slice(0, TOOL_NOTES_SHOWN);
  const hidden = state.notes.slice(TOOL_NOTES_SHOWN);
  if (shown.length === 0) return null;
  return (
    <>
      <ul className="mt-1 ml-5 list-disc space-y-0.5 text-xs text-slate-700 dark:text-slate-300 [overflow-wrap:anywhere]">
        {shown.map((note, index) => (
          <li key={index}>{note}</li>
        ))}
      </ul>
      {hidden.length > 0 && (
        <details className="mt-1 ml-5 text-xs text-slate-700 dark:text-slate-300">
          <summary className={`${DISCLOSURE} min-h-6 w-fit py-0.5 font-semibold`}>
            {hidden.length} more note{hidden.length === 1 ? '' : 's'} for {state.label}
          </summary>
          <ul className="mt-1 ml-5 list-disc space-y-0.5 [overflow-wrap:anywhere]">
            {hidden.map((note, index) => (
              <li key={index}>{note}</li>
            ))}
          </ul>
        </details>
      )}
    </>
  );
};

/** One tool: its name, the state word, what it produced, and the sentence the record gives. */
const MiningRow: React.FC<{ state: MiningToolState }> = ({ state }) => (
  <li id={miningRowId(state.tool)} data-tool={state.tool} data-state={state.kind} className={`min-w-0 scroll-mt-24 ${state.kind === 'failed' ? FAILED_ROW : ''}`}>
    <p className="flex flex-wrap items-center gap-x-2 gap-y-1">
      <span className="font-semibold text-slate-900 dark:text-slate-100">{state.label}</span>
      <ToolStateChip kind={MINING_CHIP_TONE[state.kind]} word={state.word} />
      {state.produced && <span className="text-slate-700 dark:text-slate-300">{state.produced}</span>}
    </p>
    {state.reason && (
      <p className="mt-0.5" data-testid="tool-state-reason">
        {state.reason}
      </p>
    )}
    <NotesList state={state} />
  </li>
);

/**
 * The page's statement of the BGC Mining tools (the Dashboard; the notice of a dataset with no BGC): one row per tool that ran, failed,
 * was skipped or was asked for and gave nothing, each with what it produced and the sentence the dataset recorded, then the plain lines
 * of the tools it did not ask for or does not record. `kinds` keeps the rows of those states only (the notice of a dataset with no BGC
 * lists the tools that did not run under the list of those that did); `tools` keeps those tools.
 */
export const MiningStatesPanel: React.FC<{
  report: ConsolidatedSampleReport;
  heading: string;
  kinds?: readonly MiningStateKind[];
  tools?: readonly MiningToolId[];
  className?: string;
}> = ({ report, heading, kinds, tools, className = '' }) => {
  const headingId = useId();
  const all = miningStates(report).filter((s) => (tools ? tools.includes(s.tool) : true));
  const rows = miningRows(all).filter((s) => (kinds ? kinds.includes(s.kind) : true));
  const lines = all.filter((s) => (kinds ? kinds.includes(s.kind) : true));
  if (rows.length === 0 && miningNotRequested(lines).length === 0 && miningNotInReport(lines).length === 0) return null;
  return (
    <section aria-labelledby={headingId} data-testid="mining-states-panel" className={`${NEUTRAL_BOX} ${className}`}>
      <h3 id={headingId} className="text-xs font-semibold text-slate-900 dark:text-slate-100">
        {heading}
      </h3>
      {rows.length > 0 && (
        <ul className="mt-1.5 grid grid-cols-1 gap-x-8 gap-y-2.5 md:grid-cols-2">
          {rows.map((state) => (
            <MiningRow key={state.tool} state={state} />
          ))}
        </ul>
      )}
      <MiningStateLines states={lines} className={rows.length > 0 ? 'mt-2 border-t border-slate-200 pt-2 dark:border-slate-700' : 'mt-1.5'} />
    </section>
  );
};

/**
 * A table cell or a tile subtext whose tool gave nothing: the state's word, with the recorded reason as the title and in the accessible
 * name. The reason is said in full by the page's own statement (`aria-describedby` its row, when the page has one).
 */
export const MiningStateWord: React.FC<{ word: string; reason: string; describedBy?: string; italic?: boolean }> = ({ word, reason, describedBy, italic = true }) => (
  <span
    className={`text-slate-700 dark:text-slate-300 ${italic ? 'italic' : ''}`}
    title={reason}
    aria-describedby={describedBy}
    data-mining-word=""
  >
    {word}
  </span>
);

/**
 * The cell of a cluster with no MIBiG hit: "Novel candidate" when the search was made (or the report cannot say), the search's state when
 * it was skipped. `pointToPage` (default) makes a skipped search point at the row of the page's statement of the mining tools; a page
 * that has none (the network's drawer) passes false.
 */
export const NoMibigHitCell: React.FC<{ report: ConsolidatedSampleReport; pointToPage?: boolean }> = ({ report, pointToPage = true }) => {
  const words = noMibigHitWords(report);
  return <MiningStateWord word={words.word} reason={words.title} describedBy={!words.searched && pointToPage ? miningRowId('mibig_blast') : undefined} />;
};

/** The cell of a cluster with no GCF id: "Unclustered" when BiG-SCAPE ran, the state of the run otherwise. */
export const NoGcfCell: React.FC<{ report: ConsolidatedSampleReport; pointToPage?: boolean }> = ({ report, pointToPage = true }) => {
  const words = noGcfWords(report);
  return <MiningStateWord word={words.word} reason={words.title} describedBy={!words.ran && pointToPage ? miningRowId('bigscape') : undefined} />;
};

/**
 * The cell of the Explorer's "MIBiG reference family" column (T451): the MIBiG entries in the BiG-SCAPE family of the BGC, each with the
 * distance BiG-SCAPE wrote for the pair (or "in family" where the entry is in the family through another record) and the family id; the
 * first two, then a count. A BGC with none says "None" or "Not recorded" with the recorded sentence, never a blank.
 */
export const ReferenceFamilyCell: React.FC<{ report: ConsolidatedSampleReport; bgc: ConsolidatedBGC }> = ({ report, bgc }) => {
  const family = referenceFamilyView(bgc);
  if (!family) {
    const words = noReferenceFamilyWords(readBigscapeMetadata(report));
    return <MiningStateWord word={words.word} reason={words.title} describedBy={undefined} />;
  }
  const shown = family.entries.slice(0, 2);
  const more = family.entries.length - shown.length;
  return (
    <div className="flex flex-col items-start gap-1" data-testid="reference-family-cell">
      <ul className="space-y-0.5">
        {shown.map((entry) => (
          <li key={entry.accession} className="text-xs text-slate-800 dark:text-slate-200 [overflow-wrap:anywhere]">
            <span className="font-mono font-semibold">{entry.accession}</span>{' '}
            <span className="text-slate-700 dark:text-slate-300">
              {entry.distance !== null ? `distance ${entry.distance.toFixed(2)}` : 'in family'} · {entry.familyId}
            </span>
          </li>
        ))}
      </ul>
      {more > 0 && <span className="text-xs text-slate-700 dark:text-slate-300">and {more} more at cutoff {family.cutoff}</span>}
    </div>
  );
};

// ---------------------------------------------------------------------------------------------------------------------
// The Explorer: columns it does not draw, and cells that carry a state word
// ---------------------------------------------------------------------------------------------------------------------

/** What the Explorer table decides from the dataset: which of its optional columns it draws. One place, so the head, the rows and the note agree. */
export function explorerColumns(report: ConsolidatedSampleReport): { captain: boolean; gcf: boolean; reference: boolean; qed: boolean; topBioactivity: boolean } {
  const bgcs = report.bgcs ?? [];
  const gcfRan = miningStates(report).find((s) => s.tool === 'bigscape')?.kind === 'ran';
  const run = readBigscapeMetadata(report);
  return {
    captain: starfishRan(starfishRunState(report)),
    // One genome writes no gcf_id (T451): the GCF ID column is replaced by the MIBiG reference family column
    gcf: gcfRan === true && singleGenomeRun(run) === null,
    reference: referenceRun(run) !== null,
    qed: bgcs.some((b) => typeof b.bioactivity_properties?.qed === 'number'),
    topBioactivity: bgcs.some((b) => topBioactivityScore(b.bioactivity_properties) !== null),
  };
}

interface ColumnNote {
  key: string;
  column: string;
  tool: string;
  /** The chip's tone (a `ToolStateKind`, or `partial`) and word. */
  tone: ToolStateKind | 'partial';
  word: string;
  reason: string | null;
  /** The id a cell that prints only the state word points to. */
  id: string;
}

const miningNote = (key: string, column: string, state: MiningToolState, reason: string | null = state.reason): ColumnNote => ({
  key,
  column,
  tool: state.label,
  tone: MINING_CHIP_TONE[state.kind],
  word: state.word,
  reason,
  id: miningRowId(state.tool),
});

const summaryNote = (key: string, column: string, summary: ToolSummary, step: 'bioactivity_properties'): ColumnNote => {
  // A column drawn for the clusters the tool answered: the note is about the others (`Value for 1 of 9 clusters`), which print the state word.
  const partial = summary.counts.answered > 0 && summary.counts.answered < summary.total;
  const reason = summaryReason(summary);
  return {
    key,
    column,
    tool: summary.label,
    tone: partial || summary.overall === 'partial' ? 'partial' : summary.overall,
    word: partial ? `Value for ${summary.counts.answered} of ${summary.total} clusters` : summaryWord(summary),
    reason: partial && reason ? `The others: ${reason}` : reason,
    id: toolRowId(step, summary.tool),
  };
};

/** The reasons of a Bioactivity & Properties tool over the sample, said once: the distinct recorded sentences, the first two in full. */
function summaryReason(summary: ToolSummary): string | null {
  const reasons = summary.groups.flatMap((g) => g.reasons.map((r) => stateText({ kind: g.kind, reason: r.reason })).filter((r): r is string => r !== null));
  const distinct = [...new Set(reasons)];
  if (distinct.length === 0) return null;
  return distinct.length <= 2 ? distinct.join('; ') : `${distinct.slice(0, 2).join('; ')} (and ${distinct.length - 2} more recorded reasons)`;
}

/**
 * Above the BGC table of the Explorer: one row for each optional column this table does not draw, or draws with a state word in some
 * cells, naming the tool, its state and the reason the dataset recorded (the cells point here with `aria-describedby`). `null` when every
 * optional column is drawn and every cell has its value, so a complete dataset shows nothing new.
 */
export const ExplorerStatesNote: React.FC<{ report: ConsolidatedSampleReport }> = ({ report }) => {
  const headingId = useId();
  const bgcs = report.bgcs ?? [];
  if (bgcs.length === 0) return null;
  const columns = explorerColumns(report);
  const mining = miningStates(report);
  const byTool = (tool: MiningToolId) => mining.find((s) => s.tool === tool) as MiningToolState;
  const notes: ColumnNote[] = [];

  const starfish = byTool('starfish');
  const starfishState = starfishRunState(report);
  if (!columns.captain) {
    notes.push(miningNote('captain', 'Nearest candidate captain', starfish, STARFISH_RUN_STATE_TEXT[starfishState as keyof typeof STARFISH_RUN_STATE_TEXT]));
  }
  const mibig = byTool('mibig_blast');
  if (mibig.kind === 'skipped' || mibig.kind === 'not_in_report') notes.push(miningNote('mibig', 'Top MIBiG Hit', mibig));
  if (!columns.gcf) {
    // One genome: the column is not drawn because BiG-SCAPE's families of one genome are not GCFs, in the producer's words (T451)
    const single = singleGenomeRun(readBigscapeMetadata(report));
    notes.push(miningNote('gcf', 'GCF ID', byTool('bigscape'), single ? (single.reason ?? NO_REASON_RECORDED) : byTool('bigscape').reason));
  }
  const bioactivity = summarizeStep(bgcs, 'bioactivity_properties');
  const admet = bioactivity.find((s) => s.tool === 'admet_ai') as ToolSummary;
  const scores = bioactivity.find((s) => s.tool === 'bioactivity_scores') as ToolSummary;
  if (admet.counts.answered < admet.total) notes.push(summaryNote('qed', 'QED', admet, 'bioactivity_properties'));
  if (!columns.topBioactivity) notes.push(summaryNote('topbio', 'Top Bioactivity', scores, 'bioactivity_properties'));
  if (notes.length === 0) return null;
  return (
    <div className="border-b border-slate-200 px-4 py-3 dark:border-slate-800">
      <section aria-labelledby={headingId} data-testid="explorer-states-note" className={NEUTRAL_BOX}>
        <h3 id={headingId} className="text-xs font-semibold text-slate-900 dark:text-slate-100">
          Columns of this table whose tool gave no value, and why
        </h3>
        <ul className="mt-1.5 space-y-2">
          {notes.map((note) => (
            <li key={note.key} id={note.id} data-column={note.key} data-state={note.tone} className="min-w-0 scroll-mt-24">
              <p className="flex flex-wrap items-center gap-x-2 gap-y-1">
                <span className="font-semibold text-slate-900 dark:text-slate-100">{note.column}</span>
                <span className="text-slate-700 dark:text-slate-300">({note.tool})</span>
                <ToolStateChip kind={note.tone} word={note.word} />
              </p>
              {note.reason && (
                <p className="mt-0.5" data-testid="tool-state-reason">
                  {note.reason}
                </p>
              )}
            </li>
          ))}
        </ul>
      </section>
    </div>
  );
};

/** The QED cell of a cluster ADMET-AI gave no value for: the state word, pointing at the Explorer note's row. */
export const NoQedCell: React.FC<{ bgc: Pick<ConsolidatedBGC, 'bioactivity_properties'> }> = ({ bgc }) => {
  const state = bioactivityToolState(bgc.bioactivity_properties, 'admet_ai');
  return <MiningStateWord word={state.word} reason={state.reason ?? NO_REASON_RECORDED} describedBy={toolRowId('bioactivity_properties', 'admet_ai')} italic={false} />;
};

// ---------------------------------------------------------------------------------------------------------------------
// The BGC page: the tools that ran in the sample and did not call this cluster
// ---------------------------------------------------------------------------------------------------------------------

/**
 * On the Tool Consensus tab, under the table of the tools that called this cluster: the tools that ran on the sample and have no
 * prediction that overlaps it (a caller that ran and called other loci, or called nothing), with what the sample's run recorded for
 * them, then the plain lines of the tools the dataset holds nothing of. `null` when every tool of the sample called this cluster and
 * the dataset holds nothing else to say.
 */
export const MiningCallsNote: React.FC<{ report: ConsolidatedSampleReport; bgc: ConsolidatedBGC }> = ({ report, bgc }) => {
  const headingId = useId();
  const silent = toolsWithoutCallHere(report, bgc);
  const states = miningStates(report);
  const lines = states.filter((s) => s.kind === 'not_requested' || s.kind === 'not_in_report');
  if (silent.length === 0 && lines.length === 0) return null;
  return (
    <section aria-labelledby={headingId} data-testid="mining-calls-note" className={NEUTRAL_BOX}>
      <h4 id={headingId} className="text-xs font-semibold text-slate-900 dark:text-slate-100">
        Mining tools that gave this cluster no prediction
      </h4>
      {silent.length > 0 && (
        <ul className="mt-1.5 space-y-1.5">
          {silent.map((state) => (
            <li key={state.tool} data-tool={state.tool} data-state="no_call_here" className="min-w-0">
              <p className="flex flex-wrap items-center gap-x-2 gap-y-1">
                <span className="font-semibold text-slate-900 dark:text-slate-100">{state.label}</span>
                <ToolStateChip kind="skipped" word="No prediction here" />
              </p>
              <p className="mt-0.5" data-testid="tool-state-reason">
                {state.kind === 'ran_empty'
                  ? 'It ran on this sample and called nothing, so it gave no prediction for any cluster.'
                  : `It ran on this sample (${state.produced ?? 'the report records no count'}); none of its predictions overlaps this cluster.`}
              </p>
            </li>
          ))}
        </ul>
      )}
      <MiningStateLines states={lines} className={silent.length > 0 ? 'mt-2 border-t border-slate-200 pt-2 dark:border-slate-700' : 'mt-1.5'} />
    </section>
  );
};


/**
 * The starfish tab of the BGC page when starfish gave no candidate captain: ONE statement (T431) in place of the three sections the
 * tab draws for captains (the nearest captain, the contig's captain table, the element context), each of which would say the same
 * sentence or nothing. `null` when starfish gave captains.
 */
export const StarfishStateStatement: React.FC<{ report: ConsolidatedSampleReport }> = ({ report }) => {
  const state = starfishRunState(report);
  if (state === 'captains') return null;
  return (
    <section aria-label="starfish mobilome" data-testid="starfish-state-statement" data-state={state} className={`${NEUTRAL_BOX} flex items-start gap-2`}>
      <Info className="mt-0.5 h-4 w-4 shrink-0 text-slate-600 dark:text-slate-400" aria-hidden="true" />
      <p className="min-w-0">
        <span className="font-semibold text-slate-900 dark:text-slate-100">starfish: </span>
        {STARFISH_RUN_STATE_TEXT[state]}
      </p>
    </section>
  );
};
