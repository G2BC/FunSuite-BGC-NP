import React from 'react';
import { TIER_CONFIG, formatToolDisplayName } from '../../utils/colorScales';
import { ToolEvidence } from '../../types/bgc';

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
  const toolNames = Array.from(
    new Set(toolPredictions.map((t) => formatToolDisplayName(t.tool_name)))
  );
  const count = toolNames.length;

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
    </div>
  );
};
