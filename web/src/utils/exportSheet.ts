/**
 * The pure half of the figure exporter (`exportUtils.ts`, T165): what the white export sheet needs of a text
 * colour, and where the lines of the sheet's header go. Nothing here touches the DOM, so `node:test` runs it.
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
