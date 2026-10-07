import { useLayoutEffect, useState } from 'react';
import type { RefObject } from 'react';

/**
 * The width, in CSS px, of the box of the element in `ref` (its layout box, fractional: `getBoundingClientRect().width`), kept
 * current with a ResizeObserver; `null` until it has been read, which happens before the browser paints (a layout effect), so a
 * figure that is drawn at the width of its box never shows a frame drawn at another one (T197: the genomic track's canvas is as
 * wide as its card, up to 980 units, so one unit is one CSS px and its texts keep their size). Read from an element whose own width does
 * not depend on what is drawn in it (the Track's `<svg width="100%">`), or the width would follow the drawing.
 */
export function useElementWidth(ref: RefObject<Element | null>): number | null {
  const [width, setWidth] = useState<number | null>(null);
  useLayoutEffect(() => {
    const element = ref.current;
    if (!element) return undefined;
    const measure = () => {
      const measured = element.getBoundingClientRect().width;
      if (measured > 0) setWidth(measured);
    };
    measure();
    if (typeof ResizeObserver === 'undefined') return undefined;
    const observer = new ResizeObserver(measure);
    observer.observe(element);
    return () => observer.disconnect();
  }, [ref]);
  return width;
}
