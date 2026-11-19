import { useSyncExternalStore } from 'react';

/**
 * Whether the window matches the media query `query` now, and again whenever that changes (T803). A render with no window (the server render of the tests) answers `false`. The one use is
 * the Starship's gene table, whose scroll region is a tab stop only where it can scroll sideways (`utils/starshipGenes.ts` `GENES_TABLE_WIDE_QUERY`, the query `index.css` sticks its header in).
 */
export function useMediaMatch(query: string): boolean {
  const subscribe = (listener: () => void): (() => void) => {
    if (typeof window === 'undefined' || typeof window.matchMedia !== 'function') return () => undefined;
    const list = window.matchMedia(query);
    list.addEventListener('change', listener);
    return () => list.removeEventListener('change', listener);
  };
  const read = (): boolean => typeof window !== 'undefined' && typeof window.matchMedia === 'function' && window.matchMedia(query).matches;
  return useSyncExternalStore(subscribe, read, () => false);
}
