/**
 * Publication-quality SVG/PNG exporter for FunSuite-BGC-Map.
 *
 * Key design (T165: an export is the same figure whatever the theme of the page it is taken from):
 * 1.  withLightTheme()        — runs a reader with the page in its LIGHT theme: a `dark:fill-*` class is a
 *     class on `<html class="dark">`, so the figure's computed fills are the light ones only while that
 *     class is off. It is switched off and back on inside one task (no frame is painted between) with
 *     transitions frozen, so the page does not flash.
 *
 * 2.  inlineComputedStyles()  — walks the LIVE figure and its clone in step and stamps the light-theme
 *     fill/stroke/font-* the browser resolved on the CLONE as inline attributes (Tailwind classes are not
 *     in the exported file, which has no stylesheet). The live figure is not touched.
 *
 * 3.  markTextsOnShapes()     — a text drawn over a tinted shape (a gene arrow, a bar) keeps the ink its
 *     producer chose against that shape; every other text is checked against the white sheet by
 *     legibleTextOnSheet() (utils/exportSheet.ts, pure and unit-tested) when the file is serialized.
 *
 * 4.  drawnTextExtent()      — the x range of the text the live figure draws, which an `overflow-visible` SVG
 *     (the radars' axis labels) can place outside its own box; fitFigureOnSheet() (utils/exportSheet.ts, pure and
 *     unit-tested, T177) turns it into where the figure sits on the sheet and how wide the sheet is, so the
 *     sheet's edge does not cut a label.
 *
 * 5.  buildPublicationSvgDocument() — composes a fixed-width SVG with title, tag, subtitle, watermark, defs
 *     (gradients, clipPaths), content, and a properly-spaced legend grid.
 *
 * 6.  exportSvg / exportPng — top-level entry points called by ExportButton.
 *
 * What the exporter is given to read (T202): the live `<svg>` of a figure drawn in fixed units, or, for a figure whose layout follows
 * the window (the GCF network, the genomic track, the chemical-space scatter), the `<svg>` of its REFERENCE instance, mounted off screen by
 * `ExportButton` for the length of this synchronous call (components/common/ReferenceFrame, utils/exportFrame) and laid out at one frame,
 * so the file is the same from every window. Nothing here knows which: both are an `<svg>` in the document with computed styles to read.
 * `exportPng` builds its whole sheet before it returns its promise, which is why the instance can be released before the image loads.
 */

import {
  ON_SHAPE_ATTRIBUTE,
  fitFigureOnSheet,
  isTintedSurface,
  layoutHeader,
  legibleTextOnSheet,
  mergeExtents,
  projectedXExtent,
  stripInteractiveScaffolding,
} from './exportSheet.ts';
import type { Extent, HeaderRole } from './exportSheet.ts';
import { BGC_MINING, stepBadge, stepTitle } from './steps.ts';

export interface LegendItem {
  label: string;
  color: string;
  badge?: string | number;
  shape?: 'circle' | 'rect' | 'line';
}

export interface FigureExportOptions {
  title?: string;
  subtitle?: string;
  metadata?: string;
  legend?: LegendItem[];
  filename?: string;
  dpiMultiplier?: number;
}

// ---------------------------------------------------------------------------
// 1. Read the figure's styles in the light theme
// ---------------------------------------------------------------------------

/**
 * Runs `read` with the page in its light theme and restores it. Tailwind's `dark:` variants hang off
 * `<html class="dark">`, so a figure's computed fills are its light ones only while that class is off.
 * Everything happens inside one task, so no frame shows the light theme; CSS transitions and animations
 * are frozen for the swap (and for the restore) so that nothing starts fading back when the page returns
 * to dark. A page that is already light is read as it is.
 */
export function withLightTheme<T>(read: () => T): T {
  const root = document.documentElement;
  if (!root.classList.contains('dark')) return read();
  const freeze = document.createElement('style');
  freeze.textContent = '*,*::before,*::after{transition:none !important;animation:none !important}';
  document.head.appendChild(freeze);
  root.classList.remove('dark');
  try {
    return read();
  } finally {
    root.classList.add('dark');
    // Resolve the restored theme while the transitions are still off, then let them back.
    void root.offsetHeight;
    freeze.remove();
  }
}

const INLINE_PROPS = [
  'fill',
  'stroke',
  'font-family',
  'font-size',
  'font-weight',
  'font-style',
  'text-anchor',
  'dominant-baseline',
  'opacity',
  'stroke-width',
  'stroke-dasharray',
  'stroke-linecap',
  'stroke-linejoin',
] as const;

/**
 * Stamp every meaningful computed style of the LIVE SVG `live` as an inline attribute on its clone `copy`
 * (same structure: the clone is taken first). The live figure is left as it is, so the page does not keep
 * a stale `fill` attribute that a later theme switch would not override.
 */
export function inlineComputedStyles(live: SVGElement, copy: SVGElement): void {
  const walk = (from: Element, to: Element) => {
    if (!(from instanceof SVGElement) || !(to instanceof SVGElement)) return;

    // Skip <defs>, <title>, <desc> — their children don't need style inlining
    const tag = from.tagName.toLowerCase();
    if (tag === 'defs' || tag === 'title' || tag === 'desc' || tag === 'style') return;

    // A stroke that keeps its width in screen px (`vector-effect="non-scaling-stroke"`: the selected gene's outline, the
    // halo of the selected node, T181) must not keep it in the file: shown at twice its size the figure's outline stayed
    // 2 px wide (measured), and a figure placed in a paper is always scaled. The stamped `stroke-width` is the width the live
    // figure drew, which the file reads in its own units, as it has always done.
    to.removeAttribute('vector-effect');

    try {
      const cs = window.getComputedStyle(from);
      for (const prop of INLINE_PROPS) {
        const val = cs.getPropertyValue(prop);
        if (val && val !== 'none' && val !== '' && val !== 'normal') {
          to.setAttribute(prop, val);
        }
      }
    } catch {
      // getComputedStyle can throw for detached / foreign elements — ignore
    }

    for (let i = 0; i < from.children.length && i < to.children.length; i += 1) {
      walk(from.children[i], to.children[i]);
    }
  };

  walk(live, copy);
}

// ---------------------------------------------------------------------------
// 2. Which texts sit on a shape of their own
// ---------------------------------------------------------------------------

const PAINTED_SHAPES = 'text, rect, path, polygon, circle, ellipse';
const UNPAINTED_CONTAINERS = 'defs, clipPath, mask, pattern, marker, symbol';

/** The element's box in screen coordinates (its own transform and every ancestor's applied), or null when it has none. */
function screenBox(el: SVGGraphicsElement): { x1: number; y1: number; x2: number; y2: number } | null {
  try {
    const m = el.getScreenCTM();
    const b = el.getBBox();
    if (!m || (b.width === 0 && b.height === 0)) return null;
    const xs: number[] = [];
    const ys: number[] = [];
    for (const [x, y] of [[b.x, b.y], [b.x + b.width, b.y], [b.x, b.y + b.height], [b.x + b.width, b.y + b.height]]) {
      xs.push(m.a * x + m.c * y + m.e);
      ys.push(m.b * x + m.d * y + m.f);
    }
    return { x1: Math.min(...xs), y1: Math.min(...ys), x2: Math.max(...xs), y2: Math.max(...ys) };
  } catch {
    return null;
  }
}

/**
 * Marks (`data-on-shape`) every text of the clone whose centre lies inside a tinted shape that is painted
 * before it: a gene arrow, a tool bar, a coloured badge. Its producer chose its ink against that shape
 * (`readableTextColor`), so the sheet check must not turn it dark. `live` and `copy` are walked in step,
 * and the class of every text is dropped (the file carries no stylesheet, the fills are inline).
 */
function markTextsOnShapes(live: SVGSVGElement, copy: SVGSVGElement): void {
  const liveNodes = Array.from(live.querySelectorAll<SVGGraphicsElement>(PAINTED_SHAPES));
  const copyNodes = Array.from(copy.querySelectorAll(PAINTED_SHAPES));
  if (liveNodes.length !== copyNodes.length) return;
  const shapes: Array<{ x1: number; y1: number; x2: number; y2: number }> = [];
  liveNodes.forEach((node, i) => {
    if (node.closest(UNPAINTED_CONTAINERS)) return;
    const box = screenBox(node);
    if (!box) return;
    if (node.tagName.toLowerCase() !== 'text') {
      if (isTintedSurface(copyNodes[i].getAttribute('fill'))) shapes.push(box);
      return;
    }
    const cx = (box.x1 + box.x2) / 2;
    const cy = (box.y1 + box.y2) / 2;
    const onShape = shapes.some((s) => cx >= s.x1 && cx <= s.x2 && cy >= s.y1 && cy <= s.y2);
    if (onShape) {
      copyNodes[i].setAttribute(ON_SHAPE_ATTRIBUTE, '1');
      copyNodes[i].querySelectorAll('tspan').forEach((t) => t.setAttribute(ON_SHAPE_ATTRIBUTE, '1'));
    }
  });
  copy.querySelectorAll('text').forEach((text) => text.removeAttribute('class'));
}

/**
 * The x range, in the live figure's own user units (the units its children are drawn in, which the sheet keeps),
 * of the text it draws, or null when it draws none or its viewport clips (then nothing lies outside the box).
 *
 * Only text counts (T177). A text is information: cut by the sheet's edge it is lost (the radars' "Immunosuppressive
 * (41%)" is drawn 50 px left of its 280 px box by an `overflow-visible` SVG). A mark outside the box is the figure's
 * own spill and stays as it is: a Track zoomed in three times draws gene arrows from x = -433 to 1336 on a 980-unit
 * canvas (card T178 is to clip them), and `getBBox` of the whole figure, which ignores clip paths, reads -449..1461 there and
 * -1735..2791 after six zooms. The sheet has always cut that spill at its edge, so sizing it from the marks would make
 * the export 2000 to 4600 px wide instead of 1296. For the same reason a text that is not drawn is left out: one
 * under `display: none`, `visibility: hidden`, `opacity: 0` or a clip path (Track 3's bars are clipped to its data
 * area, and the export copies the clip path, so they stay clipped).
 *
 * A mark's stroke or glow (the track's 6 px drop-shadow on the selected gene reaches about 18 px) is not measured
 * either: it belongs to a mark, and inside the box it lies in the sheet's 48 px padding.
 */
export function drawnTextExtent(live: SVGSVGElement): Extent | null {
  const root = live.getScreenCTM();
  if (!root || getComputedStyle(live).overflowX !== 'visible') return null;
  const toFigure = root.inverse();
  const isDrawn = (text: Element): boolean => {
    if (getComputedStyle(text).visibility === 'hidden') return false;
    for (let node: Element | null = text; node && node !== live; node = node.parentElement) {
      const style = getComputedStyle(node);
      if (style.display === 'none' || style.opacity === '0' || style.clipPath !== 'none') return false;
    }
    return true;
  };
  let extent: Extent | null = null;
  for (const text of Array.from(live.querySelectorAll<SVGTextContentElement>('text'))) {
    if (text.closest(UNPAINTED_CONTAINERS) || !isDrawn(text)) continue;
    try {
      const m = text.getScreenCTM();
      const box = text.getBBox();
      if (!m || (box.width === 0 && box.height === 0)) continue;
      extent = mergeExtents(extent, projectedXExtent(box, toFigure.multiply(m)));
    } catch {
      // a text that has no box (detached, not rendered) draws nothing
    }
  }
  return extent;
}

/** A copy of the live figure carrying its light-theme styles inline and the on-shape marks. */
function lightThemeClone(live: SVGSVGElement): SVGSVGElement {
  const copy = live.cloneNode(true) as SVGSVGElement;
  withLightTheme(() => {
    inlineComputedStyles(live, copy);
    markTextsOnShapes(live, copy);
  });
  // The page's tab stops, button roles, hit circles and interaction classes mean nothing in a file (T223); the clone only, after the
  // styles and the on-shape marks that walk the live figure and its clone in step.
  stripInteractiveScaffolding(copy);
  return copy;
}

// ---------------------------------------------------------------------------
// 3. Copy SVG <defs> into composite document
// ---------------------------------------------------------------------------

function copyDefs(src: SVGSVGElement, dst: SVGSVGElement): void {
  const defs = src.querySelector('defs');
  if (!defs) return;
  const dstDefs = document.createElementNS('http://www.w3.org/2000/svg', 'defs');
  for (const child of Array.from(defs.children)) {
    dstDefs.appendChild(child.cloneNode(true));
  }
  dst.insertBefore(dstDefs, dst.firstChild);
}

// ---------------------------------------------------------------------------
// 3b. Header measuring and serialization
// ---------------------------------------------------------------------------

const SANS = 'Inter, ui-sans-serif, system-ui, -apple-system, sans-serif';
const HEADER_FONTS: Record<HeaderRole, { font: string; size: number; spacing: number }> = {
  title: { font: `800 21.33px ${SANS}`, size: 21.33, spacing: -0.3 },
  tag: { font: `600 12.33px ${SANS}`, size: 12.33, spacing: 0 },
  subtitle: { font: `500 15.33px ${SANS}`, size: 15.33, spacing: 0 },
};

/**
 * Widths of the header's lines as the page's own canvas measures them, plus 4 % because the file may be
 * opened where Inter is not installed. Without a canvas the estimate is 0.6 em per character.
 */
function headerMeasurer(): (text: string, role: HeaderRole) => number {
  const ctx = document.createElement('canvas').getContext('2d');
  return (text, role) => {
    const spec = HEADER_FONTS[role];
    if (!ctx) return text.length * spec.size * 0.6;
    ctx.font = spec.font;
    return ctx.measureText(text).width * 1.04 + spec.spacing * text.length;
  };
}

/** The sheet as text: the file of the SVG export and the source of the PNG, with every text checked against the white sheet. */
function serializeSheet(doc: SVGSVGElement): string {
  return legibleTextOnSheet(new XMLSerializer().serializeToString(doc));
}

// ---------------------------------------------------------------------------
// 4. Build composite publication SVG
// ---------------------------------------------------------------------------

export function buildPublicationSvgDocument(
  svgElement: SVGSVGElement,
  options: FigureExportOptions = {}
): SVGSVGElement {
  const { title, subtitle, metadata, legend = [] } = options;

  // --- Determine source dimensions ---
  const vb = svgElement.viewBox?.baseVal;
  const bbox = svgElement.getBoundingClientRect();
  const rawW =
    vb && vb.width > 0
      ? vb.width
      : Math.max(bbox.width || 900, parseInt(svgElement.getAttribute('width') || '900', 10));
  const rawH =
    vb && vb.height > 0
      ? vb.height
      : Math.max(bbox.height || 400, parseInt(svgElement.getAttribute('height') || '400', 10));

  // --- Layout constants ---
  const padX = 48;
  const padTop = 32;
  const padBottom = 32;
  const MIN_WIDTH = 1200;
  // The sheet is sized from what the figure draws, not from its box (T177): the radars' axis labels lie outside it.
  const fit = fitFigureOnSheet({ boxWidth: rawW, minContentWidth: MIN_WIDTH, padding: padX, drawn: drawnTextExtent(svgElement) });
  const totalWidth = fit.sheetWidth;

  // --- Header: the title and the subtitle wrap to the sheet; a title too long to share its line with
  // the tag leaves the tag a line of its own (T165: it used to run under the tag) ---
  const tagText = metadata || `FunSuite-BGC-Map • ${stepBadge(BGC_MINING)} ${stepTitle(BGC_MINING)}`;
  const header = layoutHeader({ title, subtitle, tag: tagText }, totalWidth - padX * 2, headerMeasurer());
  const TITLE_LINE = 26;
  const TAG_LINE = 18;
  const SUBTITLE_LINE = 20;
  let headerHeight = 0;
  if (title || subtitle) {
    headerHeight =
      28 +
      (title ? 32 : 0) +
      (subtitle ? 22 : 0) +
      20 +
      Math.max(0, header.titleLines.length - 1) * TITLE_LINE +
      (header.tagOnOwnLine ? TAG_LINE : 0) +
      Math.max(0, header.subtitleLines.length - 1) * SUBTITLE_LINE;
  }

  // --- Legend sizing: auto-column width from label length ---
  let legendBoxHeight = 0;
  let itemsPerRow = 1;
  let colW = 160;
  if (legend.length > 0) {
    const maxLabelChars = Math.max(...legend.map((l) => {
      const txt = l.badge !== undefined ? `${l.label} (${l.badge})` : l.label;
      return txt.length;
    }));
    colW = Math.max(140, maxLabelChars * 7 + 36);
    const availW = totalWidth - padX * 2 - 40;
    itemsPerRow = Math.max(1, Math.floor(availW / colW));
    const numRows = Math.ceil(legend.length / itemsPerRow);
    legendBoxHeight = 48 + numRows * 30 + 12;
  }

  const contentStartY = padTop + headerHeight;
  const legendStartY = contentStartY + rawH + 28;
  const footerHeight = 32;

  const totalHeight =
    legendStartY + (legendBoxHeight > 0 ? legendBoxHeight + 18 : 0) + footerHeight + padBottom;

  // --- Create composite SVG ---
  const doc = document.createElementNS('http://www.w3.org/2000/svg', 'svg') as SVGSVGElement;
  doc.setAttribute('xmlns', 'http://www.w3.org/2000/svg');
  doc.setAttribute('xmlns:xlink', 'http://www.w3.org/1999/xlink');
  doc.setAttribute('width', String(totalWidth));
  doc.setAttribute('height', String(totalHeight));
  doc.setAttribute('viewBox', `0 0 ${totalWidth} ${totalHeight}`);
  // Glyph outlines at the exact size, never hinted advances (T224): the PNG draws this sheet through an <img> at 4x, and without it the header's
  // title came out in one of two spacings, which one depending on the load of the browser process (measured in Chrome 157: the first PNG export of
  // a fresh process under load differed in 3 of 9 tracks and 2 of 6 scatters; with this attribute 21 of 21 of each were one file).
  doc.setAttribute('text-rendering', 'geometricPrecision');

  // Embedded font style
  const style = document.createElementNS('http://www.w3.org/2000/svg', 'style');
  style.textContent = `
    text { font-family: Inter, ui-sans-serif, system-ui, -apple-system, sans-serif; }
    .font-mono, text.mono { font-family: "JetBrains Mono", "Fira Mono", Menlo, monospace; }
  `;
  doc.appendChild(style);

  // Pure white background
  const bgRect = document.createElementNS('http://www.w3.org/2000/svg', 'rect');
  bgRect.setAttribute('x', '0');
  bgRect.setAttribute('y', '0');
  bgRect.setAttribute('width', '100%');
  bgRect.setAttribute('height', '100%');
  bgRect.setAttribute('fill', '#ffffff');
  doc.appendChild(bgRect);

  // --- Header ---
  let yCursor = padTop;

  if (title) {
    header.titleLines.forEach((line, i) => {
      yCursor += i === 0 ? 26 : TITLE_LINE;
      const titleText = document.createElementNS('http://www.w3.org/2000/svg', 'text');
      titleText.setAttribute('x', String(padX));
      titleText.setAttribute('y', String(yCursor));
      titleText.setAttribute('font-size', '21.33');
      titleText.setAttribute('font-weight', '800');
      titleText.setAttribute('fill', '#0f172a');
      titleText.setAttribute('letter-spacing', '-0.3');
      titleText.textContent = line;
      doc.appendChild(titleText);
    });

    // Watermark: top right of the first title line, or a line of its own under a long title.
    // #0e7490 (cyan-700) is 5.36:1 on the white sheet; the old #0891b2 was 3.68:1.
    if (header.tagOnOwnLine) yCursor += TAG_LINE;
    const watermark = document.createElementNS('http://www.w3.org/2000/svg', 'text');
    watermark.setAttribute('x', String(totalWidth - padX));
    watermark.setAttribute('y', String(header.tagOnOwnLine ? yCursor : padTop + 24));
    watermark.setAttribute('text-anchor', 'end');
    watermark.setAttribute('font-size', '12.33');
    watermark.setAttribute('font-weight', '600');
    watermark.setAttribute('fill', '#0e7490');
    watermark.textContent = tagText;
    doc.appendChild(watermark);
  }

  if (subtitle) {
    header.subtitleLines.forEach((line, i) => {
      yCursor += i === 0 ? 22 : SUBTITLE_LINE;
      const subText = document.createElementNS('http://www.w3.org/2000/svg', 'text');
      subText.setAttribute('x', String(padX));
      subText.setAttribute('y', String(yCursor));
      subText.setAttribute('font-size', '15.33');
      subText.setAttribute('font-weight', '500');
      subText.setAttribute('fill', '#475569');
      subText.textContent = line;
      doc.appendChild(subText);
    });
  }

  if (title || subtitle) {
    yCursor += 18;
    const headerLine = document.createElementNS('http://www.w3.org/2000/svg', 'line');
    headerLine.setAttribute('x1', String(padX));
    headerLine.setAttribute('y1', String(yCursor));
    headerLine.setAttribute('x2', String(totalWidth - padX));
    headerLine.setAttribute('y2', String(yCursor));
    headerLine.setAttribute('stroke', '#e2e8f0');
    headerLine.setAttribute('stroke-width', '1.5');
    doc.appendChild(headerLine);
  }

  // --- Inner SVG content: a clone carrying the figure's light-theme styles ---
  const clonedInner = lightThemeClone(svgElement);
  copyDefs(clonedInner, doc);

  const bodyGroup = document.createElementNS('http://www.w3.org/2000/svg', 'g');
  bodyGroup.setAttribute('transform', `translate(${padX + fit.shift}, ${contentStartY})`);

  // Move all children (skip <defs> since we already copied them)
  Array.from(clonedInner.children).forEach((child) => {
    if (child.tagName.toLowerCase() !== 'defs') {
      bodyGroup.appendChild(child.cloneNode(true));
    }
  });
  doc.appendChild(bodyGroup);

  // --- Legend ---
  if (legend.length > 0) {
    const legendBox = document.createElementNS('http://www.w3.org/2000/svg', 'rect');
    legendBox.setAttribute('x', String(padX));
    legendBox.setAttribute('y', String(legendStartY));
    legendBox.setAttribute('width', String(totalWidth - padX * 2));
    legendBox.setAttribute('height', String(legendBoxHeight));
    legendBox.setAttribute('rx', '10');
    legendBox.setAttribute('fill', '#f8fafc');
    legendBox.setAttribute('stroke', '#e2e8f0');
    legendBox.setAttribute('stroke-width', '1');
    doc.appendChild(legendBox);

    const legendLabel = document.createElementNS('http://www.w3.org/2000/svg', 'text');
    legendLabel.setAttribute('x', String(padX + 18));
    legendLabel.setAttribute('y', String(legendStartY + 22));
    legendLabel.setAttribute('font-size', '12.33');
    legendLabel.setAttribute('font-weight', '700');
    legendLabel.setAttribute('fill', '#64748b');
    legendLabel.setAttribute('letter-spacing', '0.08em');
    legendLabel.textContent = 'LEGEND';
    doc.appendChild(legendLabel);

    const startItemX = padX + 18;
    const startItemY = legendStartY + 44;

    legend.forEach((item, idx) => {
      const row = Math.floor(idx / itemsPerRow);
      const col = idx % itemsPerRow;
      const ix = startItemX + col * colW;
      const iy = startItemY + row * 30;

      if (item.shape === 'line') {
        const lineEl = document.createElementNS('http://www.w3.org/2000/svg', 'line');
        lineEl.setAttribute('x1', String(ix));
        lineEl.setAttribute('y1', String(iy - 5));
        lineEl.setAttribute('x2', String(ix + 20));
        lineEl.setAttribute('y2', String(iy - 5));
        lineEl.setAttribute('stroke', item.color);
        lineEl.setAttribute('stroke-width', '3');
        lineEl.setAttribute('stroke-linecap', 'round');
        doc.appendChild(lineEl);
      } else if (item.shape === 'circle') {
        const circEl = document.createElementNS('http://www.w3.org/2000/svg', 'circle');
        circEl.setAttribute('cx', String(ix + 6));
        circEl.setAttribute('cy', String(iy - 5));
        circEl.setAttribute('r', '6');
        circEl.setAttribute('fill', item.color);
        doc.appendChild(circEl);
      } else {
        const swatch = document.createElementNS('http://www.w3.org/2000/svg', 'rect');
        swatch.setAttribute('x', String(ix));
        swatch.setAttribute('y', String(iy - 12));
        swatch.setAttribute('width', '14');
        swatch.setAttribute('height', '14');
        swatch.setAttribute('rx', '3');
        swatch.setAttribute('fill', item.color);
        doc.appendChild(swatch);
      }

      const labelText = item.badge !== undefined ? `${item.label} (${item.badge})` : item.label;
      const labelEl = document.createElementNS('http://www.w3.org/2000/svg', 'text');
      labelEl.setAttribute('x', String(ix + (item.shape === 'line' ? 26 : 22)));
      labelEl.setAttribute('y', String(iy));
      labelEl.setAttribute('font-size', '12.33');
      labelEl.setAttribute('font-weight', '600');
      labelEl.setAttribute('fill', '#1e293b');
      labelEl.textContent = labelText;
      doc.appendChild(labelEl);
    });
  }

  // --- Footer credit ---
  const creditY = totalHeight - padBottom + 14;
  const creditLine = document.createElementNS('http://www.w3.org/2000/svg', 'line');
  creditLine.setAttribute('x1', String(padX));
  creditLine.setAttribute('y1', String(creditY - 18));
  creditLine.setAttribute('x2', String(totalWidth - padX));
  creditLine.setAttribute('y2', String(creditY - 18));
  creditLine.setAttribute('stroke', '#f1f5f9');
  creditLine.setAttribute('stroke-width', '1');
  doc.appendChild(creditLine);

  const creditText = document.createElementNS('http://www.w3.org/2000/svg', 'text');
  creditText.setAttribute('x', String(totalWidth / 2));
  creditText.setAttribute('y', String(creditY));
  creditText.setAttribute('text-anchor', 'middle');
  creditText.setAttribute('font-size', '12.33');
  creditText.setAttribute('font-weight', '500');
  creditText.setAttribute('fill', '#64748b'); // slate-500, 4.76:1 on white (slate-400 was 2.56:1)
  creditText.textContent = `FunSuite-BGC-Map • Fungal Genome Mining Platform • ${new Date().toISOString().split('T')[0]}`;
  doc.appendChild(creditText);

  return doc;
}

// ---------------------------------------------------------------------------
// 5. SVG export
// ---------------------------------------------------------------------------

export function exportSvg(
  svgElement: SVGSVGElement,
  filename: string = 'funsuite_bgc_map_figure.svg',
  options: FigureExportOptions = {}
): void {
  try {
    const publicationDoc = buildPublicationSvgDocument(svgElement, options);
    const svgData = serializeSheet(publicationDoc);
    const blob = new Blob([svgData], { type: 'image/svg+xml;charset=utf-8' });
    const url = URL.createObjectURL(blob);

    const link = document.createElement('a');
    link.href = url;
    link.download = filename.endsWith('.svg') ? filename : `${filename}.svg`;
    document.body.appendChild(link);
    link.click();
    document.body.removeChild(link);
    URL.revokeObjectURL(url);
  } catch (err) {
    console.error('[FunSuite Export] SVG export failed:', err);
    throw err;
  }
}

// ---------------------------------------------------------------------------
// 6. PNG export (SVG → canvas rasterization at 4× DPI)
// ---------------------------------------------------------------------------

export function exportPng(
  svgElement: SVGSVGElement,
  filename: string = 'funsuite_bgc_map_figure_300dpi.png',
  options: FigureExportOptions = {},
  dpiMultiplier: number = 4
): Promise<void> {
  return new Promise((resolve, reject) => {
    try {
      const publicationDoc = buildPublicationSvgDocument(svgElement, options);
      const totalWidth = parseInt(publicationDoc.getAttribute('width') || '1200', 10);
      const totalHeight = parseInt(publicationDoc.getAttribute('height') || '600', 10);

      const svgData = serializeSheet(publicationDoc);
      const svgBlob = new Blob([svgData], { type: 'image/svg+xml;charset=utf-8' });
      const url = URL.createObjectURL(svgBlob);

      const img = new Image();
      img.onload = () => {
        const canvas = document.createElement('canvas');
        canvas.width = Math.round(totalWidth * dpiMultiplier);
        canvas.height = Math.round(totalHeight * dpiMultiplier);
        const ctx = canvas.getContext('2d');
        if (!ctx) {
          URL.revokeObjectURL(url);
          reject(new Error('Could not create canvas 2D context'));
          return;
        }

        ctx.imageSmoothingEnabled = true;
        ctx.imageSmoothingQuality = 'high';

        // Explicit white fill before drawing
        ctx.fillStyle = '#ffffff';
        ctx.fillRect(0, 0, canvas.width, canvas.height);

        ctx.drawImage(img, 0, 0, canvas.width, canvas.height);
        URL.revokeObjectURL(url);

        canvas.toBlob((blob) => {
          if (!blob) {
            reject(new Error('Canvas toBlob() returned null'));
            return;
          }
          const downloadUrl = URL.createObjectURL(blob);
          const link = document.createElement('a');
          link.href = downloadUrl;
          link.download = filename.endsWith('.png') ? filename : `${filename}.png`;
          document.body.appendChild(link);
          link.click();
          document.body.removeChild(link);
          URL.revokeObjectURL(downloadUrl);
          resolve();
        }, 'image/png');
      };

      img.onerror = (e) => {
        URL.revokeObjectURL(url);
        reject(e instanceof Error ? e : new Error('Image load failed'));
      };

      img.src = url;
    } catch (err) {
      reject(err);
    }
  });
}
