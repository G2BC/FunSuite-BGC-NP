import { SVG_TEXT_PX } from './svgText.ts';

/**
 * The structure drawings of Step 2 are matplotlib SVG written by RAIChU / PIKAChU, and the backend wraps every atom label in
 * `<a xlink:href="N_7" target="_blank">` (an atom id for an interactive viewer). In this app those links go nowhere (`/N_7`),
 * have no accessible name and each one is a Tab stop with a 2 px outline around a 3-10 px glyph: 148 of them across the pages of
 * the demo sample, tiny rings drawn over the artwork that read below 3:1 where they cross a bond or reach the edge of the
 * `<svg>` (T173). The drawing is a picture, so the anchors become plain groups before it is injected: nothing is drawn
 * differently, nothing is a stop, and the SVG that is downloaded stays the file the backend wrote.
 */
export function withoutAtomLinks(svg: string): string {
  // `<a\b` is the element only: `<animate>`, `<altGlyph>` and the like have no word boundary after the `a`.
  return svg.replace(/<a\b[^>]*>/g, '<g>').replace(/<\/a>/g, '</g>');
}

/** One attribute of the root `<svg>` element of a drawing, as written. */
function rootAttribute(root: string, name: string): string | null {
  const match = root.match(new RegExp(`\\s${name}="([^"]*)"`));
  return match ? match[1] : null;
}

/**
 * The CSS px box that shows a generated structure drawing at its own size, with its smallest text at the 12.33 px floor of AGENTS.md
 * (T245: antiSMASH's core structure drawn by PIKAChU, whose atom labels are 8 units and whose subscripts 6 units in its own
 * `viewBox`). The drawing is scaled so that its smallest `font-size` is `SVG_TEXT_PX` px, never shrunk below its own size, and the
 * box is the `viewBox` (PIKAChU's root `width`/`height` do not match it) times that scale, rounded up, so `preserveAspectRatio`
 * never draws it smaller. A wide drawing is then wider than a phone's card and sits in a scroll region (T154), never shrunk.
 * `null` when the markup has no root `<svg>` or no size. Pure: reads the markup, draws nothing.
 */
export function drawingBox(svg: string): { width: number; height: number; scale: number } | null {
  const root = svg.match(/<svg\b[^>]*>/);
  if (!root) return null;
  const viewBox = (rootAttribute(root[0], 'viewBox') ?? '').trim().split(/[\s,]+/).map(Number);
  let [width, height] = viewBox.length === 4 && viewBox.every(Number.isFinite) ? [viewBox[2], viewBox[3]] : [NaN, NaN];
  if (!(width > 0 && height > 0)) {
    width = parseFloat(rootAttribute(root[0], 'width') ?? '');
    height = parseFloat(rootAttribute(root[0], 'height') ?? '');
  }
  if (!(width > 0 && height > 0)) return null;
  const sizes = [...svg.matchAll(/\sfont-size="([0-9]*\.?[0-9]+)"/g)].map((m) => Number(m[1])).filter((size) => size > 0);
  const scale = sizes.length === 0 ? 1 : Math.max(1, SVG_TEXT_PX / Math.min(...sizes));
  const up = (value: number) => Math.ceil(value * scale * 100) / 100;
  return { width: up(width), height: up(height), scale };
}
