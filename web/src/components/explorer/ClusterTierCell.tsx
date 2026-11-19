import React from 'react';
import type { ConsolidatedBGC } from '../../types/bgc';
import { evidenceBasis } from '../../utils/boundaryProvenance';
import { tierView } from '../../utils/evidenceTier';
import { wholeSequenceView } from '../../utils/wholeSequence';
import { WholeSequenceBadge } from '../common/WholeSequenceNote';

/**
 * The evidence tier of a cluster in the Overview set of the cluster table (T806, mock-up `a3`): the word as the report recorded it and, under it, how it was counted, as plain text (`ConsensusBadge`
 * is the chip the dashboard's top hits and the network's drawer draw). The reader is the same, `tierView` of `utils/evidenceTier.ts`: the word is a code printed as it is, an older report's tool-count
 * word is shown as recorded, and a whole-sequence cluster (no detector called it) is the badge that says so, never a tier.
 */
export const ClusterTierCell: React.FC<{ bgc: ConsolidatedBGC }> = ({ bgc }) => {
  if (wholeSequenceView(bgc) !== null) return <WholeSequenceBadge bgc={bgc} />;
  const view = tierView(bgc);
  const basis = evidenceBasis(bgc.tool_predictions);
  const count = basis.tools.length;
  const anchorOnly = basis.anchorOnlyTools.length;
  const counted = view.kind === 'evidence' ? view.countWords : count > 0 ? `${count} tool${count > 1 ? 's' : ''}` : null;
  return (
    <div className="inline-block" title={view.title} data-testid="cluster-tier">
      <span className="block font-mono text-xs font-semibold text-slate-900 dark:text-slate-100">{view.code === '' ? 'tier not recorded' : view.code}</span>
      {counted !== null && <span className="block text-caption text-slate-700 dark:text-slate-300">{counted}</span>}
      {anchorOnly > 0 && !basis.allAnchorOnly && (
        <span className="mt-1 block max-w-[14rem] whitespace-normal text-caption text-slate-700 dark:text-slate-300" title={`${basis.anchorOnlyTools.join(', ')}: anchor gene only, no cluster boundary computed.`}>
          {`${anchorOnly} of ${count} anchor-only: no boundary computed`}
        </span>
      )}
    </div>
  );
};
