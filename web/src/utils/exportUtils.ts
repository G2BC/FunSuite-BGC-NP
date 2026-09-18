/**
 * Publication-quality SVG/PNG exporter for FunSuite-BGC-Map.
 *
 * Key design:
 * 1.  inlineComputedStyles()  — walks every descendant of the live SVG and
 *     stamps the browser-resolved fill/stroke/font-* as inline attributes
 *     BEFORE cloning.  This is the only reliable way to capture Tailwind
 *     dark-mode class values (dark:fill-white, dark:fill-slate-200 …) which
 *     are computed by the browser but are NOT written as inline attrs and
 *     are therefore lost when the element is cloned and serialized.
 *
 * 2.  normalizeLightTheme()   — after inlining, sweeps the cloned tree and
 *     converts any remaining dark-palette fills / strokes to the light
 *     publication palette (white bg → #ffffff, white text → #0f172a, etc.).
 *
 * 3.  buildPublicationSvgDocument() — composes a fixed-1920px-wide SVG with
 *     title, subtitle, watermark, defs (gradients, clipPaths), content, and
 *     a properly-spaced legend grid.
 *
 * 4.  exportSvg / exportPng — top-level entry points called by ExportButton.
 */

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
// Palette constants
// ---------------------------------------------------------------------------
const DARK_BG_FILLS = new Set([
  '#06090e', '#0a0f18', '#020617', '#000000', '#0f172a',
  '#141e30', '#0d1117', '#111827', '#1e293b', '#070d14',
]);

const DARK_TEXT_FILLS = new Set([
  '#ffffff', '#fff', 'white', '#f8fafc', '#f1f5f9', '#e2e8f0', '#cbd5e1',
]);

const MID_TEXT_FILLS = new Set([
  '#94a3b8', '#7f8ea3', '#64748b', '#6b7280',
]);

// ---------------------------------------------------------------------------
// 1. Inline computed styles onto every SVG descendant
// ---------------------------------------------------------------------------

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
 * Walk a *live* SVG element and stamp every meaningful computed style as an
 * inline attribute.  Must be called BEFORE cloneNode() so the browser styles
 * are still accessible.
 */
export function inlineComputedStyles(root: SVGElement): void {
  const walk = (el: Element) => {
    if (!(el instanceof SVGElement)) return;

    // Skip <defs>, <title>, <desc> — their children don't need style inlining
    const tag = el.tagName.toLowerCase();
    if (tag === 'defs' || tag === 'title' || tag === 'desc' || tag === 'style') return;

    try {
      const cs = window.getComputedStyle(el);
      for (const prop of INLINE_PROPS) {
        const val = cs.getPropertyValue(prop);
        if (val && val !== 'none' && val !== '' && val !== 'normal') {
          // Prefer camelCase attribute names for SVG
          el.setAttribute(prop, val);
        }
      }
    } catch {
      // getComputedStyle can throw for detached / foreign elements — ignore
    }

    for (const child of Array.from(el.children)) {
      walk(child);
    }
  };

  walk(root);
}

// ---------------------------------------------------------------------------
// 2. Normalize a cloned SVG tree to a clean light palette
// ---------------------------------------------------------------------------

function isLightColor(str: string): boolean {
  if (DARK_TEXT_FILLS.has(str)) return true;
  const m = str.match(/rgba?\((\d+),\s*(\d+),\s*(\d+)/);
  if (m) {
    const r = parseInt(m[1], 10);
    const g = parseInt(m[2], 10);
    const b = parseInt(m[3], 10);
    const brightness = (r * 299 + g * 587 + b * 114) / 1000;
    return brightness > 160;
  }
  return false;
}

function normalizeLightTheme(svg: SVGSVGElement): void {
  // -- Background rects → white
  svg.querySelectorAll('rect').forEach((rect) => {
    const fill = (rect.getAttribute('fill') || '').toLowerCase().trim();
    if (DARK_BG_FILLS.has(fill) || fill.startsWith('rgba(6,') || fill.startsWith('rgba(10,')) {
      rect.setAttribute('fill', '#ffffff');
    }
  });

  // -- Text: white / light fills → dark slate
  svg.querySelectorAll('text').forEach((text) => {
    const fill = (text.getAttribute('fill') || '').toLowerCase().trim();
    const cls = text.getAttribute('class') || '';

    // Is this text inside a colored arrow / badge (keep white)?
    const parentPath = text.parentElement?.querySelector(
      'path[fill]:not([fill="#ffffff"]):not([fill="none"])'
    );
    const parentRect = text.parentElement?.querySelector(
      'rect[fill]:not([fill="#ffffff"]):not([fill="none"])'
    );
    const insideColoredShape = !!(parentPath || parentRect);

    if (!insideColoredShape) {
      if (isLightColor(fill) ||
          cls.includes('fill-white') || cls.includes('text-white') ||
          cls.includes('fill-slate-100') || cls.includes('fill-slate-200') ||
          cls.includes('fill-slate-300')) {
        text.setAttribute('fill', '#0f172a');
      } else if (MID_TEXT_FILLS.has(fill) ||
                 cls.includes('fill-slate-400') || cls.includes('fill-slate-500')) {
        text.setAttribute('fill', '#475569');
      }
    }
    // Remove dark-mode class fragments to prevent leftover rendering hints
    text.removeAttribute('class');
  });

  // -- Lines: very dark strokes → neutral
  svg.querySelectorAll('line').forEach((line) => {
    const stroke = (line.getAttribute('stroke') || '').toLowerCase().trim();
    if (DARK_BG_FILLS.has(stroke)) {
      line.setAttribute('stroke', '#e2e8f0');
    }
  });

  // -- Paths: dark fills → white, but NOT colored biosynthetic paths
  svg.querySelectorAll('path').forEach((path) => {
    const fill = (path.getAttribute('fill') || '').toLowerCase().trim();
    if (DARK_BG_FILLS.has(fill)) {
      path.setAttribute('fill', '#ffffff');
    }
  });

  // -- Circles: dark fills → white background
  svg.querySelectorAll('circle').forEach((circle) => {
    const fill = (circle.getAttribute('fill') || '').toLowerCase().trim();
    if (DARK_BG_FILLS.has(fill)) {
      circle.setAttribute('fill', '#f8fafc');
    }
  });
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
  const contentW = Math.max(rawW, MIN_WIDTH);
  const totalWidth = contentW + padX * 2;

  // --- Header ---
  let headerHeight = 0;
  if (title || subtitle) {
    headerHeight = 28 + (title ? 32 : 0) + (subtitle ? 22 : 0) + 20;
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
    yCursor += 26;
    const titleText = document.createElementNS('http://www.w3.org/2000/svg', 'text');
    titleText.setAttribute('x', String(padX));
    titleText.setAttribute('y', String(yCursor));
    titleText.setAttribute('font-size', '21.33');
    titleText.setAttribute('font-weight', '800');
    titleText.setAttribute('fill', '#0f172a');
    titleText.setAttribute('letter-spacing', '-0.3');
    titleText.textContent = title;
    doc.appendChild(titleText);

    // Watermark (top right)
    const watermark = document.createElementNS('http://www.w3.org/2000/svg', 'text');
    watermark.setAttribute('x', String(totalWidth - padX));
    watermark.setAttribute('y', String(yCursor - 2));
    watermark.setAttribute('text-anchor', 'end');
    watermark.setAttribute('font-size', '12.33');
    watermark.setAttribute('font-weight', '600');
    watermark.setAttribute('fill', '#0891b2');
    watermark.textContent = metadata || 'FunSuite-BGC-Map • Step 1 BGC Mining';
    doc.appendChild(watermark);
  }

  if (subtitle) {
    yCursor += 22;
    const subText = document.createElementNS('http://www.w3.org/2000/svg', 'text');
    subText.setAttribute('x', String(padX));
    subText.setAttribute('y', String(yCursor));
    subText.setAttribute('font-size', '15.33');
    subText.setAttribute('font-weight', '500');
    subText.setAttribute('fill', '#475569');
    subText.textContent = subtitle;
    doc.appendChild(subText);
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

  // --- Inner SVG content ---
  // Inline styles on the LIVE element before cloning
  inlineComputedStyles(svgElement);

  const clonedInner = svgElement.cloneNode(true) as SVGSVGElement;
  normalizeLightTheme(clonedInner);
  copyDefs(clonedInner, doc);

  const bodyGroup = document.createElementNS('http://www.w3.org/2000/svg', 'g');
  bodyGroup.setAttribute('transform', `translate(${padX}, ${contentStartY})`);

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
  creditText.setAttribute('fill', '#94a3b8');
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
    const svgData = new XMLSerializer().serializeToString(publicationDoc);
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

      const svgData = new XMLSerializer().serializeToString(publicationDoc);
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
