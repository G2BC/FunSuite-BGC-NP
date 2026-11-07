/**
 * The pure half of the figure exporter (`exportUtils.ts`, T165, T177): what the white export sheet needs of a text
 * colour, where the lines of the sheet's header go, and where the figure sits on the sheet and how wide the sheet is
 * (`fitFigureOnSheet`). Nothing here touches the DOM, so `node:test` runs it.
 *
 * The exporter captures a figure's styles in the LIGHT theme (so a `dark:fill-slate-200` label is the slate it
 * is on a light page) and then makes sure no text is lighter than the sheet allows: a fill that fails WCAG 2.x
 * on white (4.5:1, or 3:1 for large text) is replaced by the nearest legible one, unless the text sits on a
 * tinted shape of its own (a gene arrow, a bar), whose ink was chosen against that shape by its producer.
 */
import { contrastRatio } from './colorScales.ts';

export const SHEET_BACKGROUND = '#ffffff';
/** slate-900: the sheet's primary text. */
export const SHEET_INK = '#0f172a';
/** slate-600: the sheet's secondary text (7.58:1 on white). */
export const SHEET_MUTED_INK = '#475569';
/** The attribute the exporter writes on a text that sits on a tinted shape; `legibleTextOnSheet` reads and removes it. */
export const ON_SHAPE_ATTRIBUTE = 'data-on-shape';

export interface Rgba {
  r: number;
  g: number;
  b: number;
  /** 0..1 */
  a: number;
}

const clampByte = (v: number): number => Math.max(0, Math.min(255, Math.round(v)));
const hex2 = (v: number): string => clampByte(v).toString(16).padStart(2, '0');
const toHex = (r: number, g: number, b: number): string => `#${hex2(r)}${hex2(g)}${hex2(b)}`;

/**
 * A CSS colour as the browser writes it for a computed `fill` (`rgb(1, 2, 3)`, `rgba(1, 2, 3, 0.5)`, the
 * space-separated `rgb(1 2 3 / 50%)`) or as a figure spells it (`#abc`, `#aabbcc`, `#aabbccdd`, `white`,
 * `black`, `transparent`, `none`). `null` for anything else (`url(#gradient)`, `currentColor`, ...).
 */
export function parseCssColor(value: string | null | undefined): Rgba | null {
  if (!value) return null;
  const v = value.trim().toLowerCase();
  if (v === 'none' || v === 'transparent') return { r: 0, g: 0, b: 0, a: 0 };
  if (v === 'white') return { r: 255, g: 255, b: 255, a: 1 };
  if (v === 'black') return { r: 0, g: 0, b: 0, a: 1 };
  const hex = v.match(/^#([0-9a-f]{3,8})$/);
  if (hex) {
    let h = hex[1];
    if (h.length === 3 || h.length === 4) h = [...h].map((c) => c + c).join('');
    if (h.length !== 6 && h.length !== 8) return null;
    const n = (i: number) => parseInt(h.slice(i, i + 2), 16);
    return { r: n(0), g: n(2), b: n(4), a: h.length === 8 ? n(6) / 255 : 1 };
  }
  const fn = v.match(/^rgba?\(\s*([^)]*)\)$/);
  if (fn) {
    const parts = fn[1].split(/[\s,/]+/).filter(Boolean);
    if (parts.length < 3) return null;
    const channel = (p: string) => (p.endsWith('%') ? (parseFloat(p) * 255) / 100 : parseFloat(p));
    const [r, g, b] = parts.slice(0, 3).map(channel);
    const alpha = parts[3] === undefined ? 1 : parts[3].endsWith('%') ? parseFloat(parts[3]) / 100 : parseFloat(parts[3]);
    if ([r, g, b, alpha].some((n) => Number.isNaN(n))) return null;
    return { r: clampByte(r), g: clampByte(g), b: clampByte(b), a: Math.max(0, Math.min(1, alpha)) };
  }
  return null;
}

/** The colour a fill of `opacity` (and its own alpha) shows on the white sheet, as `#rrggbb`. */
export function onSheet(color: Rgba, opacity = 1): string {
  const alpha = color.a * opacity;
  const mix = (c: number) => c * alpha + 255 * (1 - alpha);
  return toHex(mix(color.r), mix(color.g), mix(color.b));
}

/** WCAG 2.x contrast of a text colour (and its opacity) against the white sheet. */
export function contrastOnSheet(color: Rgba, opacity = 1): number {
  return contrastRatio(onSheet(color, opacity), SHEET_BACKGROUND);
}

/**
 * True for a fill that tints the surface a label sits on: any shape that is not (nearly) white and not
 * transparent. A label drawn over one keeps the ink its producer chose against that shape.
 */
export function isTintedSurface(fill: string | null | undefined): boolean {
  const color = parseCssColor(fill);
  return !!color && color.a > 0.05 && contrastOnSheet(color) > 1.2;
}

/** WCAG's "large text": 24 px, or 18.66 px and bold. It needs 3:1 instead of 4.5:1. */
export function minimumContrast(fontSize: number, fontWeight: string | number | null | undefined): number {
  const bold = fontWeight === 'bold' || Number(fontWeight) >= 700;
  return fontSize >= 24 || (fontSize >= 18.66 && bold) ? 3 : 4.5;
}

const luminanceOf = ({ r, g, b }: { r: number; g: number; b: number }): number => {
  const lin = (v: number) => {
    const c = v / 255;
    return c <= 0.03928 ? c / 12.92 : Math.pow((c + 0.055) / 1.055, 2.4);
  };
  return 0.2126 * lin(r) + 0.7152 * lin(g) + 0.0722 * lin(b);
};

/**
 * The fill a text must take to reach `minimum`:1 on the white sheet, or `null` when its colour already does.
 * A near-grey text (white, slate-100 ... slate-400: the primary and secondary text of a dark page) becomes the
 * sheet's primary ink when it was light and the secondary ink when it was mid-grey; a coloured text keeps its
 * hue and is darkened, in steps of 5 % towards black, until it reaches the ratio.
 */
export function legibleOnSheet(color: Rgba, opacity: number, minimum: number): string | null {
  if (contrastOnSheet(color, opacity) >= minimum) return null;
  const shown = parseCssColor(onSheet(color, opacity)) as Rgba;
  const spread = Math.max(shown.r, shown.g, shown.b) - Math.min(shown.r, shown.g, shown.b);
  if (spread < 40) return luminanceOf(shown) > 0.5 ? SHEET_INK : SHEET_MUTED_INK;
  for (let step = 1; step <= 20; step += 1) {
    const keep = 1 - step * 0.05;
    const darker = toHex(shown.r * keep, shown.g * keep, shown.b * keep);
    if (contrastRatio(darker, SHEET_BACKGROUND) >= minimum) return darker;
  }
  return SHEET_INK;
}

const attributeOf = (tag: string, name: string): string | null => {
  const found = tag.match(new RegExp(`\\s${name}="([^"]*)"`));
  return found ? found[1] : null;
};

const withAttribute = (tag: string, name: string, value: string): string => {
  const own = new RegExp(`(\\s${name}=")[^"]*(")`);
  return own.test(tag) ? tag.replace(own, (_match, open: string, close: string) => open + value + close) : tag;
};

const STYLE_FILL = /(^|;)(\s*fill\s*:\s*)([^;]+)/;

/**
 * Every `<text>` and `<tspan>` of a serialized SVG is legible on the white sheet: its fill (the `fill`
 * attribute and an inline `style="fill: ..."`, whichever the browser would paint) reaches WCAG 2.x on
 * white at its own size, else it is replaced by `legibleOnSheet`. A text marked `data-on-shape` sits on a
 * tinted shape and is left as drawn; the marker is removed from the output either way.
 */
export function legibleTextOnSheet(svg: string): string {
  const marker = new RegExp(`\\s${ON_SHAPE_ATTRIBUTE}="[^"]*"`);
  return svg.replace(/<(?:text|tspan)\b[^>]*>/g, (tag) => {
    const onShape = marker.test(tag);
    const clean = tag.replace(marker, '');
    if (onShape) return clean;

    const style = attributeOf(clean, 'style');
    const styleFill = style?.match(STYLE_FILL)?.[3].trim() ?? null;
    const color = parseCssColor(styleFill ?? attributeOf(clean, 'fill'));
    if (!color || color.a === 0) return clean;

    const sizeText = attributeOf(clean, 'font-size');
    const size = sizeText === null || Number.isNaN(parseFloat(sizeText)) ? 16 : parseFloat(sizeText);
    const opacityText = attributeOf(clean, 'opacity');
    const opacity = opacityText === null || Number.isNaN(parseFloat(opacityText)) ? 1 : parseFloat(opacityText);
    const fixed = legibleOnSheet(color, opacity, minimumContrast(size, attributeOf(clean, 'font-weight')));
    if (fixed === null) return clean;

    let out = withAttribute(clean, 'fill', fixed);
    if (opacityText !== null) out = withAttribute(out, 'opacity', '1');
    if (style !== null && styleFill !== null) {
      out = withAttribute(out, 'style', style.replace(STYLE_FILL, (_match, lead: string, key: string) => lead + key + fixed));
    }
    return out;
  });
}

// ---------------------------------------------------------------------------
// The sheet's header: title, tag and subtitle in lines that fit the sheet
// ---------------------------------------------------------------------------

/** What `layoutHeader` measures: the title (800, 21.33 px), the tag at the right (600, 12.33 px) and the subtitle (500, 15.33 px). */
export type HeaderRole = 'title' | 'tag' | 'subtitle';

export interface HeaderLayout {
  titleLines: string[];
  /** True when the title is too long to share its first line with the tag: the tag takes a line of its own, at the right, under the title. */
  tagOnOwnLine: boolean;
  subtitleLines: string[];
}

/** Space kept between a title and the tag that shares its line. */
export const HEADER_GAP = 24;

/**
 * `text` in lines no wider than `maxWidth` (as `widthOf` measures them): broken at spaces, and inside a word
 * that is wider than a whole line by itself (an accession list, a path), so nothing runs off the sheet.
 */
export function wrapText(text: string, maxWidth: number, widthOf: (s: string) => number): string[] {
  const lines: string[] = [];
  let line = '';
  const flush = () => {
    if (line) lines.push(line);
    line = '';
  };
  for (const word of text.split(/\s+/).filter(Boolean)) {
    const joined = line ? `${line} ${word}` : word;
    if (widthOf(joined) <= maxWidth) {
      line = joined;
      continue;
    }
    flush();
    if (widthOf(word) <= maxWidth) {
      line = word;
      continue;
    }
    for (const ch of word) {
      if (line && widthOf(line + ch) > maxWidth) flush();
      line += ch;
    }
  }
  flush();
  return lines.length > 0 ? lines : [''];
}

/**
 * The header of the sheet for a `width`-wide text area: the title and the subtitle wrapped to it, and the
 * tag beside the first title line when both fit there with `HEADER_GAP` between them, else on its own line.
 */
export function layoutHeader(
  { title, subtitle, tag }: { title?: string; subtitle?: string; tag: string },
  width: number,
  measure: (text: string, role: HeaderRole) => number,
): HeaderLayout {
  const titleLines = title ? wrapText(title, width, (s) => measure(s, 'title')) : [];
  const tagOnOwnLine =
    titleLines.length > 0 && measure(titleLines[0], 'title') + HEADER_GAP + measure(tag, 'tag') > width;
  const subtitleLines = subtitle ? wrapText(subtitle, width, (s) => measure(s, 'subtitle')) : [];
  return { titleLines, tagOnOwnLine, subtitleLines };
}

// ---------------------------------------------------------------------------
// Where the figure sits on the sheet (T177)
// ---------------------------------------------------------------------------

/** A closed range along one axis, in the figure's own user units. */
export interface Extent {
  min: number;
  max: number;
}

/** The six numbers of an SVG / DOM matrix: x' = a x + c y + e, y' = b x + d y + f. */
export interface Matrix {
  a: number;
  b: number;
  c: number;
  d: number;
  e: number;
  f: number;
}

/**
 * The least clear space (px) the sheet keeps between what a figure draws and its own edge: one em of the 12.33 px
 * text. A text that comes closer than that to the edge is cut or nearly cut and moves the figure; one that stays
 * farther from it is left where it is, so a figure the sheet already holds is placed exactly as it always was. That
 * matters because the sheet has 48 px of padding that a label can lie in without harm: 32 of the 54 view states of the
 * Track measured (9 BGCs of the demo sample x 6 zoom levels) draw a text outside the canvas, up to 67 px left and 56 px
 * right of it (the first and last ruler labels are centred on ticks at the edge, the locus tags of a cut arrow with it),
 * and only one of them, BGC_009 zoomed in six times at -66.6 px, reaches the sheet's edge. `getBBox` returns a text's em
 * box, which is taller than its glyphs and rounds with the scale the page draws the figure at (the Chemical-space
 * scatter's rotated y-axis title measures x = +0.61 at a 1280 px window and -0.52 at 390 px), and 12 px keeps such
 * noise from moving anything.
 */
export const EDGE_CLEARANCE = 12;

/** The x range covered by the box `[x, x + width] x [y, y + height]` of an element once `m` is applied (all four corners, so a rotated text counts). */
export function projectedXExtent(box: { x: number; y: number; width: number; height: number }, m: Matrix): Extent {
  const xs = [box.x, box.x + box.width].flatMap((x) => [box.y, box.y + box.height].map((y) => m.a * x + m.c * y + m.e));
  return { min: Math.min(...xs), max: Math.max(...xs) };
}

/** The range that covers both, or `b` alone when there is no `a` yet. */
export function mergeExtents(a: Extent | null, b: Extent): Extent {
  return a === null ? b : { min: Math.min(a.min, b.min), max: Math.max(a.max, b.max) };
}

export interface SheetFit {
  /** How far right of the sheet's left padding the figure's x = 0 is placed: the part of the drawing that lies left of the box. */
  shift: number;
  /** The width of the area between the two paddings, which holds the figure, the header and the legend. */
  contentWidth: number;
  /** The width of the sheet: `contentWidth` plus the padding on both sides. */
  sheetWidth: number;
}

/**
 * Where a figure goes on the sheet, from its box and from what it draws (T177). Nothing a figure draws is cut by the
 * sheet's edge, and a figure that the sheet already holds is not moved:
 *  - a drawing that stays at least `EDGE_CLEARANCE` from both edges of the sheet, the box in its usual place with
 *    `padding` of room around it, is left alone: shift 0 and `max(boxWidth, minContentWidth)`, the sheet as it was
 *    before T177 (so is a drawing that is unknown, `null`);
 *  - a drawing that comes closer than that to the left edge moves the whole figure right by the part of it that lies
 *    left of x = 0 (whole pixels, rounded up), so its left end lands on the padding like the title and the legend:
 *    the radars' axis labels, drawn 50 px left of a 280 px box by an `overflow-visible` SVG, were cut that way;
 *  - one that comes closer to the right edge widens the sheet until its right end lands on the padding (a label right
 *    of a narrow box lies in the 1200 px minimum, so the width rarely changes).
 * The shifted box itself is held the same way, so a figure's own background rectangle is never cut either.
 */
export function fitFigureOnSheet({
  boxWidth,
  minContentWidth,
  padding,
  drawn,
}: {
  boxWidth: number;
  minContentWidth: number;
  padding: number;
  drawn: Extent | null;
}): SheetFit {
  const usable = drawn !== null && Number.isFinite(drawn.min) && Number.isFinite(drawn.max);
  // how far past the padded area a drawing may lie before it is too close to the sheet's edge
  const slack = Math.max(0, padding - EDGE_CLEARANCE);
  const base = Math.max(boxWidth, minContentWidth);
  const shift = usable && drawn.min < -slack ? Math.ceil(-drawn.min) : 0;
  const reach = Math.max(boxWidth, usable ? drawn.max : boxWidth);
  const contentWidth = shift + reach > base + slack ? shift + Math.ceil(reach) : base;
  return { shift, contentWidth, sheetWidth: contentWidth + padding * 2 };
}

// ---------------------------------------------------------------------------
// The page's interactive scaffolding stays out of the file (T223)
// ---------------------------------------------------------------------------

/**
 * The part of an element `stripInteractiveScaffolding` reads and writes; an `SVGElement` satisfies it, and so does the plain object of a
 * test (nothing here touches the DOM).
 */
export interface ScaffoldElement {
  tagName: string;
  children: ArrayLike<ScaffoldElement>;
  getAttribute(name: string): string | null;
  setAttribute(name: string, value: string): void;
  removeAttribute(name: string): void;
  remove(): void;
}

/** The attributes that only operate the page: a tab stop, and the state and target of a disclosure, a toggle or a popup. */
export const INTERACTION_ATTRIBUTES: readonly string[] = ['tabindex', 'aria-expanded', 'aria-controls', 'aria-haspopup', 'aria-pressed'];

/** Containers whose shapes are geometry for something else (a clip, a mask, a pattern, a marker, a symbol): never a hit target. */
const GEOMETRY_CONTAINERS = new Set(['defs', 'clippath', 'mask', 'pattern', 'marker', 'symbol']);
/** The shapes a hit target can be drawn with. */
const SHAPE_TAGS = new Set(['circle', 'rect', 'ellipse', 'path', 'polygon', 'polyline', 'line']);

/**
 * A class that only the page's pointer, keyboard or motion uses (`cursor-pointer`, the focus ring's `svg-own-focus-ring`, `hover:` /
 * `focus:` / `focus-visible:` variants, the group a ring hangs off, transitions and the transform box of a hover scale). The file
 * carries no stylesheet, so none of them does anything there; the colours and sizes the figure needs are stamped inline.
 */
export function isInteractionClass(token: string): boolean {
  return (
    /^(?:cursor-|transition|duration-|ease-|delay-|origin-|motion-reduce:|motion-safe:|hover:|focus:|focus-visible:|focus-within:|active:|group-)/.test(token) ||
    token === 'group' ||
    token === 'svg-own-focus-ring' ||
    token.startsWith('[transform-box:')
  );
}

/** The class list without its interaction classes; `null` when nothing is left (the attribute goes). */
export function withoutInteractionClasses(value: string | null | undefined): string | null {
  if (value === null || value === undefined) return null;
  const kept = value.split(/\s+/).filter((token) => token !== '' && !isInteractionClass(token));
  return kept.length === 0 ? null : kept.join(' ');
}

const paintsNothing = (value: string | null): boolean => {
  const colour = parseCssColor(value);
  return colour !== null && colour.a === 0;
};

/**
 * Whether a leaf shape is only a hit target: nothing in it paints (a `fill` that is none, `transparent` or an alpha of 0, as the exporter
 * stamps a computed `rgba(0, 0, 0, 0)`, and no stroke that paints, or an opacity of 0). A shape with no `fill` attribute is NOT one: the
 * default fill is black. A shape with a child (a `<title>`), a text alternative (`aria-label`) or an `id` (something may refer to it)
 * is not either.
 */
export function isHitTarget(element: ScaffoldElement): boolean {
  if (!SHAPE_TAGS.has(element.tagName.toLowerCase())) return false;
  if (element.children.length > 0 || element.getAttribute('aria-label') !== null || element.getAttribute('id') !== null) return false;
  const opacity = element.getAttribute('opacity');
  if (opacity !== null && Number.parseFloat(opacity) === 0) return true;
  const fill = element.getAttribute('fill');
  if (fill === null || !paintsNothing(fill)) return false;
  const stroke = element.getAttribute('stroke');
  return stroke === null || paintsNothing(stroke);
}

/**
 * Strips from a CLONE of a figure (never the page's own) what only operates the page: `tabindex`, `aria-expanded`, `aria-controls`,
 * `aria-haspopup`, `aria-pressed`, the interaction classes, `role="button"` (an element that has an `aria-label` becomes `role="img"`, so
 * its text alternative still has an element to name; one without a label loses the role), and every shape that is only a transparent hit
 * target. `<title>` and `aria-label` stay: they are the file's text alternatives. The root keeps its attributes but the same ones.
 * Returns how many hit targets it removed.
 */
export function stripInteractiveScaffolding(root: ScaffoldElement): number {
  let removed = 0;
  const visit = (element: ScaffoldElement, inGeometry: boolean): void => {
    for (const name of INTERACTION_ATTRIBUTES) element.removeAttribute(name);
    if (element.getAttribute('role') === 'button') {
      if (element.getAttribute('aria-label') !== null) element.setAttribute('role', 'img');
      else element.removeAttribute('role');
    }
    const classes = element.getAttribute('class');
    if (classes !== null) {
      const kept = withoutInteractionClasses(classes);
      if (kept === null) element.removeAttribute('class');
      else if (kept !== classes) element.setAttribute('class', kept);
    }
    const inside = inGeometry || GEOMETRY_CONTAINERS.has(element.tagName.toLowerCase());
    const hits: ScaffoldElement[] = [];
    for (const child of Array.from(element.children)) {
      if (!inside && isHitTarget(child)) hits.push(child);
      else visit(child, inside);
    }
    for (const hit of hits) {
      hit.remove();
      removed += 1;
    }
  };
  visit(root, false);
  return removed;
}
