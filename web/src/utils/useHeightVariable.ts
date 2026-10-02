import { useLayoutEffect } from 'react';
import type { RefObject } from 'react';

/**
 * Keeps the CSS variable `name` equal to the border-box height of the element in `source`, on the element in `target` or,
 * with no target, on the root element, and removes it on unmount (T170).
 *
 * A sticky bar covers whatever the browser scrolls to the edge of its scroller, so the scroller's `scroll-padding-top` has to
 * be the bar's height; the height changes with the width, the wrapped rows and the content, so it is measured with a
 * ResizeObserver (the border box: a 1 px border is part of the bar) and never typed. The page's header writes
 * `--header-height` on the root (read by `index.css`); the gene table's header row writes `--thead-height` on its scroller.
 */
export function useHeightVariable(
  source: RefObject<HTMLElement | null>,
  name: string,
  target?: RefObject<HTMLElement | null>,
): void {
  useLayoutEffect(() => {
    const measured = source.current;
    const owner = target ? target.current : document.documentElement;
    if (!measured || !owner) return undefined;
    const publish = () => owner.style.setProperty(name, `${measured.getBoundingClientRect().height}px`);
    publish();
    const observer = new ResizeObserver(publish);
    observer.observe(measured, { box: 'border-box' });
    return () => {
      observer.disconnect();
      owner.style.removeProperty(name);
    };
  }, [source, name, target]);
}
