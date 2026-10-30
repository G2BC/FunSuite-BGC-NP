import React from 'react';
import { SearchX } from 'lucide-react';
import { useBgcData } from '../../context/BgcDataContext';
import { hasToolRuns, toolRunRows } from '../../utils/toolRuns';
import { ToolRunsList } from './ToolRunsList';
import { MiningStatesPanel } from './MiningToolStates';
import { WholeSequenceRuleLine } from './WholeSequenceNote';

/**
 * Shown by every page that lists, draws or scores BGCs when a dataset IS loaded (it has a sample
 * id) but no mining tool called a BGC in it: a starfish-only run, a small genome or a slice
 * (T140). A page shows it instead of its "No Consolidated Dataset Loaded" screen, which reads as a
 * failed run and, for this sample, is false. It states what the report records and nothing else:
 * the sample, the tools that reported (`tools_detected`), and what this page therefore has nothing
 * to show. No count or placeholder is invented. When the report records what each tool produced
 * (`metadata.tool_runs`, T141) the tools are listed with it, so "CASSIS ran and gave 0 predictions"
 * (with the run's notes) is not mistaken for a tool that never ran; a report written before T141
 * keeps the plain list of names.
 */
export const NoBgcNotice: React.FC<{
  navigate: (route: string) => void;
  /** Completes "so there is nothing to ...": what this page would have done with a BGC. */
  nothingTo: string;
}> = ({ navigate, nothingTo }) => {
  const { report } = useBgcData();
  const tools = report.tools_detected ?? [];
  const detailed = hasToolRuns(report);
  return (
    <section
      aria-labelledby="zero-bgc-heading"
      className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-dark-900 p-6 space-y-3 shadow-sm"
    >
      <h2
        id="zero-bgc-heading"
        className="flex items-center gap-2 text-lg font-bold text-slate-900 dark:text-white tracking-tight"
      >
        <SearchX className="w-5 h-5 shrink-0 text-cyan-700 dark:text-cyan-300" aria-hidden="true" />
        <span className="min-w-0 break-words [overflow-wrap:anywhere]">No consolidated BGCs in {report.sample_id}</span>
      </h2>
      <p id="zero-bgc-tools" className="text-sm text-slate-700 dark:text-slate-300 leading-relaxed">
        The run finished and this dataset is loaded, but no mining tool called a candidate BGC in this
        genome, so there is nothing to {nothingTo}.{' '}
        {detailed ? (
          'Tools that reported, with what each one produced:'
        ) : (
          <>
            Tools that reported:{' '}
            <span className="font-mono">{tools.length > 0 ? tools.join(', ') : 'none'}</span>.
          </>
        )}
      </p>
      {detailed && <ToolRunsList rows={toolRunRows(report)} labelledBy="zero-bgc-tools" />}
      {/* T589: a Gene Prediction input the whole-sequence rule made no BGC for says why, in the record's words */}
      <WholeSequenceRuleLine />
      {/* T431: the tools that did not run, or were not asked for, with the reason the dataset recorded (the MIBiG search and BiG-SCAPE
          have nothing to search or cluster when no tool called a BGC, and say so) */}
      <MiningStatesPanel
        report={report}
        heading="Mining tools that gave this dataset nothing, and why"
        kinds={['failed', 'not_found', 'skipped', 'not_requested', 'not_in_report']}
      />
      <button
        type="button"
        onClick={() => navigate('#/')}
        className="inline-flex items-center gap-2 px-4 py-2 rounded-lg border border-slate-500 dark:border-slate-500 bg-white dark:bg-dark-900 hover:border-cyan-500 text-sm font-semibold text-slate-900 dark:text-slate-100 transition cursor-pointer focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:outline-none"
      >
        <span>Back to Home &rarr;</span>
      </button>
    </section>
  );
};
