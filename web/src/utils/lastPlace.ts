/**
 * The place of the results this browser tab last showed (T795, `docs/redesign/proposal.md` §6.6).
 *
 * The address names the sample, the cluster and the view, so the app keeps nothing of them between pages except one thing: the address of the last place it showed. It is kept in the
 * tab's session storage (it ends with the tab) and read for two things only: the Home page's link back to the results that were open, and the old addresses of the app, which
 * name no sample (`#/bgcs/<id>`, `#/visualizer`, the step pages) and so are sent to the sample the tab was last looking at, and `#/visualizer` to the cluster it showed.
 * It replaces the session entry that held the sample alone (`funsuite_active_sample`, which the pipeline's own pages still write when a job starts, because a job's sample is
 * known before it has an address).
 *
 * The storage is passed in, so `lastPlace.test.mjs` runs it without a browser. A storage that refuses (a private window, a full quota) remembers nothing and says nothing:
 * the app then has no "last place", which is the state of a new tab.
 */
import { parseViewRoute, SAMPLE_ROUTE_PREFIX } from './viewRoute.ts';
import type { ViewRoute } from './viewRoute.ts';

/** The session-storage key of the last place's address. */
export const LAST_PLACE_KEY = 'funsuite_last_results_route';

/** The part of `Storage` this file uses. */
export interface PlaceStorage {
  getItem(key: string): string | null;
  setItem(key: string, value: string): void;
  removeItem(key: string): void;
}

/** Remembers `address` as the last place shown. Only the address of a place in the results is kept (anything else is left as it was). */
export function rememberPlace(storage: PlaceStorage, address: string): void {
  if (!address.startsWith(SAMPLE_ROUTE_PREFIX)) return;
  try {
    storage.setItem(LAST_PLACE_KEY, address);
  } catch {
    // nothing is remembered: the next page has no "last place"
  }
}

/** The place the tab last showed, or `null` (none remembered, or what was kept is not the address of a place that names a sample). */
export function recallPlace(storage: PlaceStorage): ViewRoute | null {
  let kept: string | null = null;
  try {
    kept = storage.getItem(LAST_PLACE_KEY);
  } catch {
    return null;
  }
  if (kept === null) return null;
  const route = parseViewRoute(kept);
  return route !== null && route.sample !== '' ? route : null;
}

/** Forgets the last place (the sample it names was removed, or no longer exists). */
export function forgetPlace(storage: PlaceStorage): void {
  try {
    storage.removeItem(LAST_PLACE_KEY);
  } catch {
    // nothing to forget
  }
}
