import React from 'react';
import { ConsolidatedBGC } from '../../types/bgc';
import { useBgcData } from '../../context/BgcDataContext';
import { NO_FAMILY_HIT, captainsOnContig } from '../inspector/MobilomeDeepDive';
import { STARFISH_CELL_WORDS, STARFISH_RUN_STATE_TEXT, miningRowId, starfishRunState } from '../../utils/toolStates';
import {
  CAPTAIN_SIDE_SHORT,
  captainBadge,
  captainNoneWithin,
  captainOrientation,
  captainThresholdBp,
  formatBpCount,
  orientationDetail,
} from '../../utils/captainOrientation';
import { CaptainOrientationChip } from './CaptainOrientationChip';

// "Nearest candidate captain" table cell (T83, T193). Distance, side and orientation come from consolidation
// (funsuite-heuristic:captain-proximity, T77, T192); a single-genome run gives no element, so the cell never says a BGC is
// linked to one. It replaced StarshipBadge. The orientation chip comes first: a captain oriented like the BGC's first gene is
// the state a reader looks for, so it is the one drawn apart (a filled chip), and a table of BGCs shows at a glance which have
// one. When no captain lies within the report's distance threshold the cell says so, with the number.

export const NearestCaptainCell: React.FC<{ bgc: ConsolidatedBGC }> = ({ bgc }) => {
  const { report } = useBgcData();
  const nearest = bgc.mobilome?.nearest_captain ?? null;

  if (!nearest) {
    const runState = starfishRunState(report);
    if (runState === 'captains') {
      const none = captainNoneWithin(captainThresholdBp(report.metadata), captainsOnContig(report, bgc.scaffold).length, bgc.scaffold);
      return (
        <span className="text-xs text-slate-600 dark:text-slate-400" title={none.text}>
          <span aria-hidden="true">{none.short}</span>
          <span className="sr-only">{none.text}</span>
        </span>
      );
    }
    // starfish gave no candidate captain, or the report holds none: the cell says the state in words (T431) and points at the page's
    // statement of the tool, instead of a bare dash.
    const reason = STARFISH_RUN_STATE_TEXT[runState];
    const word = STARFISH_CELL_WORDS[runState];
    return (
      <span className="text-xs italic text-slate-700 dark:text-slate-300" title={reason} aria-describedby={miningRowId('starfish')}>
        {word}
      </span>
    );
  }

  const orientation = captainOrientation(nearest);
  return (
    <div
      className="flex flex-col items-start gap-1 max-w-[14rem]"
      title={`Nearest candidate captain ${nearest.gene_id} (${nearest.captain_family ?? NO_FAMILY_HIT}); ${orientationDetail(nearest)}; method: ${nearest.method}`}
    >
      <CaptainOrientationChip orientation={orientation} />
      <span className="font-mono text-xs text-slate-900 dark:text-slate-200">
        {formatBpCount(nearest.distance_bp)} · {CAPTAIN_SIDE_SHORT[nearest.bgc_side]}
      </span>
      <span className="px-2 py-0.5 rounded-2xl border text-caption font-semibold whitespace-normal bg-amber-50 dark:bg-amber-950/60 text-amber-800 dark:text-amber-300 border-amber-600 dark:border-amber-500">
        {captainBadge(nearest)}
      </span>
    </div>
  );
};
