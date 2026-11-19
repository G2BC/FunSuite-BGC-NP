/**
 * The address the browser shows, as the app reads and rewrites it (T799). The app routes by `location.hash` (no router library); `App.tsx` listens to `hashchange` and a link changes the
 * address by itself. This file is what the rest of the app shares:
 *
 * - `currentHash()` and `subscribeToHash(listener)` make the address an external store, so a component can read the query of the place it is in (`utils/useViewChoices.ts`) without the page
 *   passing it down, and `BgcDataContext`'s filters are read from the same place.
 * - `replaceHash(route)` changes the address WITHOUT adding an entry to the browser's history, and tells every listener, because `history.replaceState` fires no `hashchange`: typing in a
 *   filter, choosing in a list and opening a gene's evidence replace the entry they came from, so Back leaves the page and does not step through every letter typed.
 *
 * A choice among a few named options (a switch, the page of a table) is a link instead (`components/common/SegmentedControl.tsx`): the browser adds the entry, and Back and Forward step
 * through the choices. The server render of the tests has no window: it reads the route `setRenderedRoute` gave it (the same seam as `utils/openBgc.ts` `setLinkedSample`).
 */

/** The route a render without a window (the server render of the tests) sees: Home. */
let renderedRoute = '#/';

/** For the server render of the tests only: the address the components under test are rendered at. */
export function setRenderedRoute(route: string): void {
  renderedRoute = route;
}

/** The address now: the browser's `location.hash`, `#/` when it is empty; with no window at all (the server render of the tests), the route `setRenderedRoute` gave. */
export const currentHash = (): string => (typeof window === 'undefined' ? renderedRoute : window.location.hash || '#/');

/** Calls `listener` whenever the address changes (a link, Back or Forward, `replaceHash`); returns the function that stops it. */
export function subscribeToHash(listener: () => void): () => void {
  if (typeof window === 'undefined') return () => undefined;
  window.addEventListener('hashchange', listener);
  return () => window.removeEventListener('hashchange', listener);
}

/**
 * Replaces the address with `route` in the browser's history, and tells the listeners (`hashchange` is not fired by `history.replaceState`, so the event is made here: the app's own
 * listener, which sets the route it renders, and `subscribeToHash`'s hear it). Nothing happens when the address already is `route`.
 */
export function replaceHash(route: string): void {
  if (typeof window === 'undefined' || window.location.hash === route) return;
  const oldURL = window.location.href;
  window.history.replaceState(window.history.state, '', route);
  window.dispatchEvent(new HashChangeEvent('hashchange', { oldURL, newURL: window.location.href }));
}
