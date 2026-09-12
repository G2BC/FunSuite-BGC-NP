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
    <div className="group relative inline-block">
      <span
        className={`inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-md text-xs font-semibold border ${cfg.badgeBg} ${cfg.text} ${cfg.border}`}
      >
        <span>comBGC {count > 0 ? `${count} tools` : tier}</span>
        <span className="text-xs px-1.5 py-0.2 rounded bg-black/20 dark:bg-black/40 uppercase tracking-wider font-bold">
          {tier}
        </span>
      </span>

      {count > 0 && (
        <div className="absolute bottom-full left-1/2 -translate-x-1/2 mb-1.5 hidden group-hover:block z-50 pointer-events-none">
          <div className="rounded-xl bg-white dark:bg-dark-900 border border-slate-200 dark:border-slate-700 px-3 py-2 shadow-2xl text-xs text-slate-800 dark:text-slate-200 whitespace-nowrap">
            <div className="font-semibold text-cyan-600 dark:text-cyan-400 mb-1.5">
              {count} Supporting Tool{count > 1 ? 's' : ''}:
            </div>
            <div className="flex flex-wrap gap-1 max-w-xs">
              {toolNames.map((name) => (
                <span
                  key={name}
                  className="px-2 py-0.5 rounded bg-slate-100 dark:bg-dark-800 border border-slate-200 dark:border-slate-700 text-slate-700 dark:text-slate-300 font-medium"
                >
                  {name}
                </span>
              ))}
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
