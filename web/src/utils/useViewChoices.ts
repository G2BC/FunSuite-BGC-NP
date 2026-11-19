import { useCallback, useMemo, useSyncExternalStore } from 'react';
import { currentHash, replaceHash, subscribeToHash } from './hashRoute';
import { choiceNumber, choiceOf, parseViewRoute, routeWithQuery } from './viewRoute';
import type { ChoiceName, ChoicePatch, ViewQuery } from './viewRoute';

/**
 * What a view reads and writes of its address (T799): the choices inside the place the address names (`utils/viewRoute.ts` `CHOICE_SPECS`).
 *
 * - `choice(name)` is the value the view shows (the address's, or the name's default when it holds none or one the name does not allow);
 * - `hrefWith(patch)` is the address of THIS place with `patch` applied: what a switch, a pager and a link to a filtered table link to (a value that is the default leaves the name out, so the
 *   default option links to the plain address of the place);
 * - `replace(patch)` changes the address WITHOUT a history entry: what typing, a list's choice and the opening of a gene's evidence do.
 *
 * The route is read from the browser (`utils/hashRoute.ts`), so every component that asks sees the same one, and a Back or a Forward changes what they show.
 */
export interface ViewChoices {
  /** The address now. */
  route: string;
  /** The query of the address, as written (a name this app does not know included). */
  query: ViewQuery;
  choice: (name: ChoiceName) => string;
  number: (name: 'score' | 'page') => number;
  hrefWith: (patch: ChoicePatch) => string;
  replace: (patch: ChoicePatch) => void;
}

export function useViewChoices(): ViewChoices {
  const route = useSyncExternalStore(subscribeToHash, currentHash, currentHash);
  const query = useMemo<ViewQuery>(() => parseViewRoute(route)?.query ?? {}, [route]);
  const choice = useCallback((name: ChoiceName) => choiceOf(query, name), [query]);
  const number = useCallback((name: 'score' | 'page') => choiceNumber(query, name), [query]);
  const hrefWith = useCallback((patch: ChoicePatch) => routeWithQuery(route, patch), [route]);
  // read the address when the change is made, not when the component last rendered: two changes made in one event (a filter and the page that depends on it) must not undo each other
  const replace = useCallback((patch: ChoicePatch) => replaceHash(routeWithQuery(currentHash(), patch)), []);
  return useMemo(() => ({ route, query, choice, number, hrefWith, replace }), [route, query, choice, number, hrefWith, replace]);
}
