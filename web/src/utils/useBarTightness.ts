import { useEffect, useLayoutEffect, useRef } from 'react';
import type { RefObject } from 'react';
import { rowOverflows } from './contextBar';

/**
 * Tells the context bar when its path is squeezed (T796, `docs/redesign/proposal.md` §6.7): what gives way first is the label of the running job, then the wordmark, then the ids. The
 * wordmark is hidden below 1280 px by CSS; at 1280 px and wider it gives way here, by a MEASUREMENT of the bar and never by the length of an id: the bar's `data-tight` attribute is set
 * when the last item of its path (`trail`) ends beyond the path's own edge, which is what happens when the pickers have reached their least width (`index.css`, `.ctx-pick`) and the
 * bar is still too short. The attribute is written on the element and not rendered by React, so no render loop and no frame is drawn between the reading and the writing.
 *
 * It runs after every render of the bar (the ids, the neighbours and the job pill change its width) and whenever the bar's own width changes.
 */
export function useBarTightness(bar: RefObject<HTMLElement | null>, trail: RefObject<HTMLElement | null>): void {
  const measureRef = useRef<() => void>(() => undefined);
  measureRef.current = () => {
    const barElement = bar.current;
    if (barElement === null) return;
    barElement.removeAttribute('data-tight');
    const path = trail.current;
    const last = path?.lastElementChild;
    if (!path || !last) return;
    if (rowOverflows(last.getBoundingClientRect().right, path.getBoundingClientRect().right)) barElement.setAttribute('data-tight', '');
  };

  useLayoutEffect(() => {
    measureRef.current();
  });

  useEffect(() => {
    const barElement = bar.current;
    if (barElement === null || typeof ResizeObserver === 'undefined') return undefined;
    const observer = new ResizeObserver(() => measureRef.current());
    observer.observe(barElement);
    return () => observer.disconnect();
  }, [bar]);
}
