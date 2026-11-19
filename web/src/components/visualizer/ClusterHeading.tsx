import React from 'react';
import type { ConsolidatedBGC } from '../../types/bgc';
import { clusterHeadingView } from '../../utils/clusterHeading';
import { AnchorOnlyNote } from '../common/AnchorOnlyNote';
import { SplitFromNote } from '../common/SplitFromNote';
import { WholeSequenceNote } from '../common/WholeSequenceNote';

/**
 * The heading of a cluster page (T798, mock-up `a1`): the cluster's id as the page's one top heading, its class, its evidence tier, where it lies and how many genes it has, on one
 * line, and under it what is said of this cluster alone (a split, a whole-sequence BGC, an anchor-only span). `utils/clusterHeading.ts` reads the report; nothing is computed here. The track's own
 * card does not say these again. `headingId` is the id the app's place-heading logic names (`App.tsx`): the heading is where the focus goes when the page a link was on has gone.
 */
export const ClusterHeading: React.FC<{ bgc: ConsolidatedBGC; headingId: string }> = ({ bgc, headingId }) => {
  const view = clusterHeadingView(bgc);
  return (
    <div className="space-y-1" data-testid="cluster-heading">
      <div className="flex flex-wrap items-baseline gap-x-4 gap-y-1.5">
        <h1 id={headingId} tabIndex={-1} className="min-w-0 font-mono text-base font-semibold text-slate-900 dark:text-slate-100 [overflow-wrap:anywhere]">
          {view.id}
        </h1>
        <span className="inline-flex items-center gap-1.5 whitespace-nowrap text-xs font-semibold text-slate-900 dark:text-slate-100" data-testid="cluster-heading-class">
          <span
            aria-hidden="true"
            className="inline-block h-2.5 w-2.5 shrink-0 rounded-sm border-[1.5px] border-slate-700 dark:border-slate-300"
            style={{ backgroundColor: view.classColour }}
          />
          {view.className}
        </span>
        {view.tier !== null && (
          <span className="min-w-0 text-xs text-slate-600 dark:text-slate-400 [overflow-wrap:anywhere]" title={view.tier.title} data-testid="cluster-heading-tier">
            Consensus tier <span className="font-mono">{view.tier.code}</span>
            {view.tier.counted !== null && ` (${view.tier.counted})`}
          </span>
        )}
        {view.wholeSequence !== null && (
          <span className="min-w-0 text-xs text-slate-600 dark:text-slate-400 [overflow-wrap:anywhere]" title={view.wholeSequence.title} data-testid="cluster-heading-whole-sequence">
            {view.wholeSequence.tag}
          </span>
        )}
        <span className="min-w-0 font-mono text-xs text-slate-600 dark:text-slate-400 [overflow-wrap:anywhere]" data-testid="cluster-heading-location">
          {view.location}
        </span>
        <span className="min-w-0 text-xs text-slate-600 dark:text-slate-400" data-testid="cluster-heading-genes">
          {view.genes}
        </span>
      </div>
      <div className="min-w-0 space-y-1 empty:hidden">
        <AnchorOnlyNote predictions={bgc.tool_predictions} />
        <SplitFromNote bgc={bgc} />
        <WholeSequenceNote bgc={bgc} />
      </div>
    </div>
  );
};
