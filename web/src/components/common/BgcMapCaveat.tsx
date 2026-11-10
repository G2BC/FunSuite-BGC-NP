import React from 'react';
import { Info } from 'lucide-react';
import { BGC_MAP_TRAINING_CAVEAT } from '../../utils/bgcMapCaveat';
import { RuleLink } from './RuleLink';

/**
 * The training-set caveat of BGC-MAP, drawn beside every place the web shows a BGC-MAP score (the user's decision of 2026-10-28, card
 * T455). It prints the one sentence of `utils/bgcMapCaveat.ts` and nothing else, so it is never empty; a view draws it only when it
 * draws a score.
 */
export const BgcMapCaveat: React.FC<{ className?: string }> = ({ className = '' }) => (
  <p
    role="note"
    data-testid="bgc-map-caveat"
    className={`flex items-start gap-1.5 text-caption leading-relaxed text-slate-700 dark:text-slate-300 ${className}`}
  >
    <Info className="w-3.5 h-3.5 mt-0.5 shrink-0 text-slate-600 dark:text-slate-400" aria-hidden="true" />
    <span className="min-w-0 [overflow-wrap:anywhere]">{BGC_MAP_TRAINING_CAVEAT} <RuleLink id="CS-12" /></span>
  </p>
);
