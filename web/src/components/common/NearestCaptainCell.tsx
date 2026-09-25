import React from 'react';
import { ConsolidatedBGC } from '../../types/bgc';
import { useBgcData } from '../../context/BgcDataContext';
import { NO_FAMILY_HIT, STARFISH_RUN_STATE_TEXT, starfishRunState } from '../inspector/MobilomeDeepDive';

// "Nearest candidate captain" table cell (T83). Distance and side come from consolidation
// (funsuite-heuristic:captain-proximity, T77); a single-genome run gives no element, so the cell
// never says a BGC is linked to one. It replaced StarshipBadge.

/** Where the BGC lies relative to the captain, on the captain's strand. */
const SIDE_SHORT = {
  '3prime': '3′ of captain',
  '5prime': '5′ of captain',
  overlaps: 'overlaps captain',
} as const;

export const NearestCaptainCell: React.FC<{ bgc: ConsolidatedBGC }> = ({ bgc }) => {
  const { report } = useBgcData();
  const nearest = bgc.mobilome?.nearest_captain ?? null;

  if (!nearest) {
    const runState = starfishRunState(report);
    const reason =
      runState === 'captains' ? `No candidate captain on contig ${bgc.scaffold}.` : STARFISH_RUN_STATE_TEXT[runState];
    return (
      <span className="text-slate-600 dark:text-slate-400" title={reason}>
        <span aria-hidden="true">—</span>
        <span className="sr-only">{reason}</span>
      </span>
    );
  }

  return (
    <span
      className="inline-flex items-center gap-2"
      title={`Nearest candidate captain ${nearest.gene_id} (${nearest.captain_family ?? NO_FAMILY_HIT}); method: ${nearest.method}`}
    >
      <span className="font-mono text-xs text-slate-900 dark:text-slate-200">
        {nearest.distance_bp.toLocaleString()} bp · {SIDE_SHORT[nearest.bgc_side]}
      </span>
      <span className="px-2 py-0.5 rounded-full border text-caption font-semibold bg-amber-50 dark:bg-amber-950/60 text-amber-800 dark:text-amber-300 border-amber-600 dark:border-amber-500">
        FunSuite heuristic: distance only
      </span>
    </span>
  );
};
