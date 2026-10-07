import { useLayoutEffect, useState } from 'react';
import type { DependencyList, RefObject } from 'react';

/**
 * The CSS pixels one drawing unit of the SVG in `svgRef` covers (the `a` of its screen matrix), measured, never assumed, and
 * kept current with a ResizeObserver: `width="100%"` and a `viewBox` make the scale depend on the width of the page, and the GCF
 * network's zoom changes its viewBox. `deps` are what must trigger a new reading besides a resize (a zoom level, whether the
 * SVG is mounted at all). `1` until the first reading, which is taken before the browser paints (a layout effect), so a figure
 * never shows a frame drawn at the wrong scale. Three things read it: the invisible hit circle of a GCF node, which stays
 * 24 CSS px across (T125), the ring of a selected shape, which is drawn outside a stroke that is a given number of CSS px
 * wide (T181, `utils/selectedStroke`), and the size of a text, which is `12.33 / pxPerUnit` units so it renders at 12.33 CSS px
 * at any width (T187, `utils/svgText`).
 */
export function useSvgPxPerUnit(svgRef: RefObject<SVGSVGElement | null>, deps: DependencyList = []): number {
  const [pxPerUnit, setPxPerUnit] = useState<number>(1);
  useLayoutEffect(() => {
    const svg = svgRef.current;
    if (!svg) return undefined;
    const measure = () => {
      const scale = svg.getScreenCTM()?.a;
      if (scale && scale > 0) setPxPerUnit(scale);
    };
    measure();
    if (typeof ResizeObserver === 'undefined') return undefined;
    const observer = new ResizeObserver(measure);
    observer.observe(svg);
    return () => observer.disconnect();
  }, [svgRef, ...deps]);
  return pxPerUnit;
}
