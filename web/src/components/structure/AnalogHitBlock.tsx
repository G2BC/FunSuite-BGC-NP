import React from 'react';
import { Library } from 'lucide-react';
import type { TierAStructurePrediction } from '../../types/bgc';
import { analogHits } from '../../utils/structureRoute';
import { bgcLinkProps } from '../../utils/openBgc';
import { RuleLink } from '../common/RuleLink';

/**
 * The closest characterised cluster of the BGC, as ONE line (T772b, the user's answer of 2026-11-08): the database, accession and name of each reference the record names (the MIBiG
 * KnownClusterBlast top hit and/or FunBGCeX's Similar BGC), and a link to the BGC's synteny tab, which draws the genes and holds each reference's own record. No sub-card, no
 * similarity number (the synteny tab has it) and no explanation of what a reference is (the line links rule CS-9, which holds that). Nothing is shown for a record without a route
 * (an older report) or without a hit.
 */
export const AnalogHitBlock: React.FC<{ prediction?: TierAStructurePrediction | null; bgcId: string }> = ({ prediction, bgcId }) => {
  const view = analogHits(prediction);
  if (!view || view.state !== 'hits') return null;
  return (
    <p data-testid="analog-hit" className="flex flex-wrap items-baseline gap-x-2 gap-y-1 text-xs text-slate-800 dark:text-slate-200 [overflow-wrap:anywhere]">
      <Library className="w-4 h-4 shrink-0 self-center text-indigo-700 dark:text-indigo-400" aria-hidden="true" />
      <span className="font-bold text-slate-800 dark:text-slate-100">Closest characterised cluster</span>
      {view.hits.map((hit, index) => (
        <span key={index} data-testid="analog-hit-entry">
          <span>{hit.database}</span> <span className="font-mono font-semibold">{hit.accession ?? 'accession not recorded'}</span>
          {hit.name !== null && <span> {hit.name}</span>}
        </span>
      ))}
      <a
        data-testid="analog-hit-synteny-link"
        {...bgcLinkProps(bgcId, 'synteny')}
        className="font-semibold text-cyan-700 hover:text-cyan-800 dark:text-cyan-400 dark:hover:text-cyan-300 underline underline-offset-2 rounded-sm focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:outline-none"
      >
        Synteny
      </a>
      <RuleLink id="CS-9" />
    </p>
  );
};
