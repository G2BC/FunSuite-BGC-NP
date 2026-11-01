// starfish runs on one genome here (T30, decision 7): it reports candidate captains, never Starship elements. T630 (board decision 73): the "Not computed. starfish
// delimits Starship elements ..." paragraph that every mobilome view drew is gone; the label below keeps the wording of a captain identical in every view (T78).

/** Label of a `starfish_captains` record wherever it is shown. */
export const CAPTAIN_LABEL = 'Candidate captain (starfish Gene Finder)';

// Shown for a captain whose `captain_family` is null (no YRsuperfams profile hit), and the captains of a contig in coordinate order: both are
// `utils/starshipMachinery.ts`'s since T629 (the Starship Machinery tab, `StarshipMachineryTab.tsx`, replaced this file's tab); the other views import them from here.
export { NO_FAMILY_HIT, captainsOnContig } from '../../utils/starshipMachinery';

// The run state of starfish and its sentences are the one reader's, `utils/toolStates.ts` (T431): the views below and the tile, chart,
// cells and tracks of the other pages all ask it. They are re-exported so the import paths of those views stay as they were.
export { STARFISH_RUN_STATE_TEXT, starfishRunState, starfishRan } from '../../utils/toolStates';
export type { StarfishRunState } from '../../utils/toolStates';

