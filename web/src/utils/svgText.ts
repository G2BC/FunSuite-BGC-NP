/**
 * The size of a text drawn in an SVG figure that is scaled to its container (T187). Pure: the scale comes in, the sizes in
 * drawing units go out, so the rule is tested without a browser (web/src/tests/svgText.test.mjs).
 *
 * A figure drawn in a `viewBox` inside a `width="100%"` (or `w-full`) SVG shrinks with the page: the GCF network's 1100-unit
 * canvas is drawn at 0.89 at 1280 px and 0.27 at 390 px, and a `fontSize="12.33"` written in drawing units rendered at 10.99
 * and 3.34 CSS px, under the 12.33 px floor of `AGENTS.md`, which the guideline test could not see because it read the
 * attribute and not what the screen shows. A text keeps its size in CSS px by being drawn at `SVG_TEXT_PX / pxPerUnit` units,
 * where `pxPerUnit` is the figure's MEASURED scale (`utils/useSvgPxPerUnit`, the `a` of the SVG's screen matrix), never an
 * assumed one. Everything that places the text (its box, the gaps around it, the halo under its letters) is then written in
 * CSS px too and turned into units with `unitsPerPx`, so a label that has room at one width has the same room at another.
 *
 * `svgTextMetrics(pxPerUnit)` is what a figure calls once per render and passes to its placement: the T187 GCF network
 * (`utils/labelPlacement`) and, in card T197, the genomic track, whose canvas constants (`MONO_CHAR_WIDTH` and the box
 * heights) are the same quantities written for a scale of 1.
 */

/** The floor of `AGENTS.md` for SVG text, in CSS px (`--fs-caption`). */
export const SVG_TEXT_PX = 12.33;
/** The advance of a monospace character, in em (JetBrains Mono, Menlo and Courier New all draw 0.6). */
export const MONO_ADVANCE_EM = 0.6;
/** The height of the box a line of text is placed in, in em: the glyphs of a `dominantBaseline="central"` text sit inside it. */
export const SVG_LINE_EM = 1.2;
/** The width, in CSS px, of the stroke painted under the letters (`paintOrder="stroke fill"`) so a label reads over a line or a circle. */
export const SVG_HALO_PX = 3;

export interface SvgTextMetrics {
  /** The `fontSize` of a `<text>`, in drawing units: `fontPx` CSS px at this scale. */
  fontSize: number;
  /** The advance of one character of a monospace text, in drawing units. */
  charWidth: number;
  /** The height of the box one line of text is placed in, in drawing units. */
  lineHeight: number;
  /** The `strokeWidth` of the halo under the letters, in drawing units. */
  halo: number;
  /** One CSS px, in drawing units (`1 / pxPerUnit`): gaps and clearances are written in px and multiplied by it. */
  unitsPerPx: number;
}

/**
 * The metrics of a text drawn at `fontPx` CSS px (never below `SVG_TEXT_PX`) in a figure whose scale is `pxPerUnit` CSS px per
 * drawing unit. A scale that is not a positive finite number (a figure not yet measured) is read as 1.
 */
export function svgTextMetrics(pxPerUnit: number, fontPx: number = SVG_TEXT_PX): SvgTextMetrics {
  const scale = Number.isFinite(pxPerUnit) && pxPerUnit > 0 ? pxPerUnit : 1;
  const font = Math.max(fontPx, SVG_TEXT_PX);
  const unitsPerPx = 1 / scale;
  return {
    fontSize: font * unitsPerPx,
    charWidth: font * MONO_ADVANCE_EM * unitsPerPx,
    lineHeight: font * SVG_LINE_EM * unitsPerPx,
    halo: SVG_HALO_PX * unitsPerPx,
    unitsPerPx,
  };
}

/** The box a one-line monospace text takes, halo included, in drawing units: what a placement keeps clear. */
export function monoTextBox(text: string, metrics: SvgTextMetrics): { width: number; height: number } {
  return {
    width: Array.from(text).length * metrics.charWidth + metrics.halo,
    height: metrics.lineHeight + metrics.halo,
  };
}

/** The CSS px a `fontSize` written in drawing units renders at in a figure of scale `pxPerUnit`: what the floor is judged on. */
export const renderedTextPx = (fontSizeUnits: number, pxPerUnit: number): number => fontSizeUnits * pxPerUnit;
