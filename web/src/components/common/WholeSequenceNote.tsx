import React from 'react';
import { ConsolidatedBGC } from '../../types/bgc';
import { wholeSequenceView, wholeSequenceRuleNote } from '../../utils/wholeSequence';
import { useBgcData } from '../../context/BgcDataContext';
import { ConsensusBadge } from './ConsensusBadge';

/**
 * The BGC page's note for a BGC that is the whole Gene Prediction sequence, made by a FunSuite rule because no BGC Mining tool called a BGC (T589):
 * why, what it spans and the rule's version, all as the report recorded them (`utils/wholeSequence.ts` reads the record). A BGC a detector
 * called, and a report written before the rule, draw nothing (decision 52: no empty component).
 */
export function WholeSequenceNote({ bgc }: { bgc: ConsolidatedBGC }) {
  const view = wholeSequenceView(bgc);
  if (view === null) return null;
  return (
    <p
      role="note"
      data-testid="whole-sequence-note"
      className="mt-1 max-w-3xl text-xs leading-relaxed text-slate-700 dark:text-slate-300 [overflow-wrap:anywhere]"
    >
      <span className="font-semibold">{view.heading}</span> {view.rest}
    </p>
  );
}

/**
 * The Explorer's and the dashboard's badge in place of the consensus tier of a whole-sequence BGC: no detector called it, so a tier (the
 * agreement of tools) would say what is not true. Nothing for a detected BGC.
 */
export function WholeSequenceBadge({ bgc }: { bgc: ConsolidatedBGC }) {
  const view = wholeSequenceView(bgc);
  if (view === null) return null;
  return (
    <span
      data-testid="whole-sequence-badge"
      title={view.rest}
      className="inline-flex max-w-[14rem] items-center whitespace-normal rounded-md border border-dashed border-slate-500 dark:border-slate-400 bg-white dark:bg-dark-900 px-2.5 py-0.5 text-xs font-semibold text-slate-900 dark:text-slate-100 [overflow-wrap:anywhere]"
    >
      {view.tag}
    </span>
  );
}

/** The zero-BGC notice's line for a Gene Prediction input the whole-sequence rule made no BGC for (switched off, or more than one sequence). */
export function WholeSequenceRuleLine() {
  const { report } = useBgcData();
  const note = wholeSequenceRuleNote(report.metadata);
  if (note === null) return null;
  return (
    <p data-testid="whole-sequence-rule-note" className="text-sm text-slate-700 dark:text-slate-300 leading-relaxed [overflow-wrap:anywhere]">
      {note}
    </p>
  );
}

/** The Consensus Tier cell of a table row: the tier badge of a BGC the detectors called, `WholeSequenceBadge` for one made by the whole-sequence rule (no tier: nothing predicted it). */
export function ConsensusCell({ bgc }: { bgc: ConsolidatedBGC }) {
  if (wholeSequenceView(bgc) !== null) return <WholeSequenceBadge bgc={bgc} />;
  return <ConsensusBadge tier={bgc.consensus_tier} toolPredictions={bgc.tool_predictions} />;
}
