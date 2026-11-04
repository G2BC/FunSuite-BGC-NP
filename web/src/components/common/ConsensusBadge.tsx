import React from 'react';
import { TIER_CONFIG } from '../../utils/colorScales';
import { ConsolidatedBGC } from '../../types/bgc';
import { evidenceBasis } from '../../utils/boundaryProvenance';
import { tierView } from '../../utils/evidenceTier';

interface ConsensusBadgeProps {
  bgc: ConsolidatedBGC;
  showToolList?: boolean;
}

export const ConsensusBadge: React.FC<ConsensusBadgeProps> = ({ bgc }) => {
  // The evidence tier as the report recorded it (T443 d): the word is a code and is printed as it is, never recomputed here.
  const view = tierView(bgc);
  // A word with no colour pair of its own (no_detector, a word this build does not know) takes the neutral slate pair.
  const cfg = TIER_CONFIG[view.code] || TIER_CONFIG.anchor_only;
  // The badge keeps the count of distinct tools and says how many of those tools only located a gene (T125). An evidence tier counts detector
  // types, so its badge names those; the tool count is the badge of a report written before the evidence tier.
  const toolPredictions = bgc.tool_predictions;
  const basis = evidenceBasis(toolPredictions);
  const count = basis.tools.length;
  const anchorOnly = basis.anchorOnlyTools.length;
  const anchorOnlyTitle = `${basis.anchorOnlyTools.join(', ')}: anchor gene only, no cluster boundary computed.`;
  const counted = view.kind === 'evidence' ? view.countWords : count > 0 ? `${count} tool${count > 1 ? 's' : ''}` : null;

  return (
    <div className="inline-block">
      <span
        title={view.title}
        className={`inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-md text-xs font-semibold border ${cfg.badgeBg} ${cfg.text} ${cfg.border}`}
      >
        {counted !== null && <span>{counted}</span>}
        <span className={`text-xs px-1.5 py-0.5 rounded ${cfg.pillBg} ${cfg.pillText} tracking-wider font-bold`}>
          {view.code === '' ? 'tier not recorded' : view.code}
        </span>
      </span>
      {anchorOnly > 0 && (
        <span
          className="mt-1 block max-w-[14rem] whitespace-normal text-caption text-slate-700 dark:text-slate-300"
          title={anchorOnlyTitle}
        >
          {basis.allAnchorOnly
            ? 'anchor-only evidence: no boundary computed'
            : `${anchorOnly} of ${count} anchor-only: no boundary computed`}
        </span>
      )}
    </div>
  );
};
