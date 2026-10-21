import { SVG_TEXT_PX } from './svgText.ts';

/** What every `src` of a structure drawing starts with (T246): an SVG image, its markup percent-encoded after the comma. */
export const STRUCTURE_IMAGE_PREFIX = 'data:image/svg+xml;charset=utf-8,';

/**
 * The `src` of the `<img>` that shows a structure drawing of the Chemical Structure step (T246): RAIChU's product on the structure canvas and in the molecule
 * gallery, PIKAChU's drawing of antiSMASH's core structure in the hint block. Those drawings are SVG files of the results tree that the
 * server embeds in the report it serves (`raichu_product_svg_content`, the `svg_content` of each antiSMASH hint), so a file planted in a
 * shared, downloaded or edited tree reaches the page as it was written. Injected into the page as markup (`dangerouslySetInnerHTML`, until T246)
 * such a file ran script in the page of the unauthenticated local server (measured in headless Chrome 155: `<image onerror>`,
 * `<animate onbegin>`, a `<foreignObject>` holding an `<img onerror>` or an `<iframe srcdoc>` with a script, `onclick` / `onmouseover`
 * on a shape, an upper-case `<A href="javascript:...">` that the case-sensitive `withoutAtomLinks` of T173 let through), fetched what its
 * `<image href>` named, and its `<style>` applied to the whole page (RAIChU's own matplotlib
 * `*{stroke-linejoin: round; stroke-linecap: butt}` squared the line ends of every icon and reached the figures exported from that page).
 *
 * An SVG shown by `<img>` is an image document: it runs no script, fetches no other resource and follows no link, whatever the file says,
 * and its style stays inside it. Its atom links (RAIChU wraps every atom label in `<a xlink:href="N_7" target="_blank">`) are inert there:
 * no Tab stop and no ring over the artwork, which `withoutAtomLinks` did for the injected copy (T173). A `data:` URL, not a `blob:` one: a
 * blob URL carries the page's origin, so a drawing opened in a tab of its own ("Open image in new tab") would be a document of the app's
 * origin, while a `data:` URL never is. The whole markup is percent-encoded (`encodeURIComponent`): a `#` left as it is starts the URL's
 * fragment and cuts the file there (RAIChU's drawing of the demo's BGC_008 holds 184 of them and was then no image at all, measured with
 * `encodeURI` and with no encoding), and a `%` would be read as an escape. Pure: the string in, the URL out.
 */
export function structureImageSrc(svg: string): string {
  return STRUCTURE_IMAGE_PREFIX + encodeURIComponent(svg);
}

/** The CSS px in one of the absolute units an SVG root's `width` / `height` can be written in (CSS Values 4); no unit is px. */
const CSS_PX_PER_UNIT: Readonly<Record<string, number>> = {
  '': 1,
  px: 1,
  pt: 96 / 72,
  pc: 16,
  in: 96,
  cm: 96 / 2.54,
  mm: 96 / 25.4,
  q: 96 / 101.6,
};

/** One attribute of the root `<svg>` element of a drawing, as written. */
function rootAttribute(root: string, name: string): string | null {
  const match = root.match(new RegExp(`\\s${name}="([^"]*)"`));
  return match ? match[1] : null;
}

/** An absolute length (`255.580759pt`, `98`, `12px`) in CSS px; `null` for a relative, unknown, zero or missing one. */
function absoluteLength(value: string | null): number | null {
  const match = (value ?? '').trim().match(/^([0-9]*\.?[0-9]+(?:e[+-]?[0-9]+)?)([a-z]*)$/i);
  if (!match) return null;
  const perUnit = CSS_PX_PER_UNIT[match[2].toLowerCase()];
  const px = Number(match[1]) * (perUnit ?? NaN);
  return px > 0 && Number.isFinite(px) ? px : null;
}

/**
 * The size, in CSS px, a drawing is drawn at when nothing sizes it: its root `<svg>`'s `width` and `height` (RAIChU's matplotlib drawing
 * writes `width="255.580759pt"`, 340.77 px). The structure canvas and the molecule gallery give their `<img>` this box (T246) with
 * `max-width: 100%` and `object-fit: contain`, which is the box the injected `<svg>` had: as wide as the drawing or the card, whichever is
 * narrower, as high as the drawing, the drawing scaled to fit and centred in it. So the page does not move where the card is narrower
 * than the drawing (at 390 px the canvas is 274 px wide and the drawing 340.77), and the box is laid out before the image is decoded.
 * `null` when the markup has no root `<svg>` or a width or height that is relative, missing or zero: the `<img>` then takes the image's
 * own size. Pure: reads the markup, draws nothing.
 */
export function naturalSize(svg: string): { width: number; height: number } | null {
  const root = svg.match(/<svg\b[^>]*>/);
  if (!root) return null;
  const width = absoluteLength(rootAttribute(root[0], 'width'));
  const height = absoluteLength(rootAttribute(root[0], 'height'));
  return width !== null && height !== null ? { width, height } : null;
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
