import React from 'react';
import { TIER_CONFIG } from '../../utils/colorScales';
import { ToolEvidence } from '../../types/bgc';
import { evidenceBasis } from '../../utils/boundaryProvenance';

interface ConsensusBadgeProps {
  tier: string;
  toolPredictions?: ToolEvidence[];
  showToolList?: boolean;
}

export const ConsensusBadge: React.FC<ConsensusBadgeProps> = ({
  tier,
  toolPredictions = [],
}) => {
  const cfg = TIER_CONFIG[tier] || TIER_CONFIG.Low;
  // The tier counts distinct tools, anchor-only ones included (the consolidation does not tell them
  // apart). The badge keeps that count and says how many of those tools only located a gene (T125).
  const basis = evidenceBasis(toolPredictions);
  const count = basis.tools.length;
  const anchorOnly = basis.anchorOnlyTools.length;
  const anchorOnlyTitle = `${basis.anchorOnlyTools.join(', ')}: anchor gene only, no cluster boundary computed. The tier counts distinct tools, these included.`;

  return (
    <div className="inline-block">
      <span
        className={`inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-md text-xs font-semibold border ${cfg.badgeBg} ${cfg.text} ${cfg.border}`}
      >
        {count > 0 && <span>{count} tool{count > 1 ? 's' : ''}</span>}
        <span className={`text-xs px-1.5 py-0.5 rounded ${cfg.pillBg} ${cfg.pillText} uppercase tracking-wider font-bold`}>
          {tier}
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
