import React from 'react';
import { Info } from 'lucide-react';

// starfish runs on one genome here (T30, decision 7): it reports candidate captains, never
// Starship elements. These exports keep the wording identical in every mobilome view (T78).

/** The one empty state for element boundaries, DR/TIR, target sites, cargo, naves and haplotypes. */
export const SINGLE_GENOME_NOT_COMPUTED =
  'Not computed. starfish delimits Starship elements by finding the same site empty in another genome; FunSuite analyses one genome.';

/** Label of a `starfish_captains` record wherever it is shown. */
export const CAPTAIN_LABEL = 'Candidate captain (starfish Gene Finder)';

// Shown for a captain whose `captain_family` is null (no YRsuperfams profile hit), and the captains of a contig in coordinate order: both are
// `utils/starshipMachinery.ts`'s since T629 (the Starship Machinery tab, `StarshipMachineryTab.tsx`, replaced this file's tab); the other views import them from here.
export { NO_FAMILY_HIT, captainsOnContig } from '../../utils/starshipMachinery';

// The run state of starfish and its sentences are the one reader's, `utils/toolStates.ts` (T431): the views below and the tile, chart,
// cells and tracks of the other pages all ask it. They are re-exported so the import paths of those views stay as they were.
export { STARFISH_RUN_STATE_TEXT, starfishRunState, starfishRan } from '../../utils/toolStates';
export type { StarfishRunState } from '../../utils/toolStates';

export const ElementNotComputed: React.FC<{ what: string; compact?: boolean }> = ({ what, compact = false }) => (
  <div
    role="note"
    className={`flex items-start gap-3 rounded-xl border border-dashed border-slate-300 dark:border-slate-700 bg-slate-50 dark:bg-dark-950/40 ${
      compact ? 'px-3 py-2' : 'p-4'
    }`}
  >
    <Info className="w-4 h-4 mt-0.5 shrink-0 text-slate-600 dark:text-slate-400" aria-hidden="true" />
    <p className="text-xs leading-relaxed text-slate-700 dark:text-slate-300">
      <span className="font-semibold text-slate-900 dark:text-slate-100">{what}: </span>
      {SINGLE_GENOME_NOT_COMPUTED}
    </p>
  </div>
);
