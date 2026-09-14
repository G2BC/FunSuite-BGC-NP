/**
 * Publication-quality exporter for SVGs and high-resolution (300+ DPI) PNG images.
 * Guarantees pure white background (#ffffff) and complete encapsulation of:
 * - Figure title
 * - Descriptive subtitles, coordinates, and metrics
 * - Full color-coded legends
 * - High-contrast, dark typography on white background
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

/**
 * Normalizes an SVG element for white background presentation by:
 * 1. Removing/replacing dark backgrounds (#06090e, #0a0f18, etc.) with #ffffff
 * 2. Transforming white/light text into dark slate (#0f172a / #334155)
 * 3. Transforming dark ruler/grid lines into subtle neutral lines (#cbd5e1)
 */
function prepareSvgForWhiteBackground(svg: SVGSVGElement): void {
  // 1. Remove/replace dark background rects
  const rects = svg.querySelectorAll('rect');
  rects.forEach((rect) => {
    const fill = (rect.getAttribute('fill') || '').toLowerCase().trim();
    if (
      fill === '#06090e' ||
      fill === '#0a0f18' ||
      fill === '#020617' ||
      fill === '#000000' ||
      fill.startsWith('rgba(6,') ||
      fill.startsWith('rgba(10,') ||
      fill === '#141e30'
    ) {
      rect.setAttribute('fill', '#ffffff');
    }
  });

  // 2. Adjust text fills for high contrast on white
  const texts = svg.querySelectorAll('text');
  texts.forEach((text) => {
    const fill = (text.getAttribute('fill') || '').toLowerCase().trim();
    const className = text.getAttribute('class') || '';

    // Check if text is inside a colored CDS arrow or colored badge
    const parent = text.parentElement;
    const isInsideColoredArrow =
      parent &&
      parent.querySelector('path[fill]:not([fill="#ffffff"]):not([fill="#06090e"]):not([fill="#0a0f18"])');

    if (!isInsideColoredArrow) {
      if (
        fill === '#ffffff' ||
        fill === '#fff' ||
        fill === 'white' ||
        className.includes('fill-white') ||
        className.includes('text-white') ||
        className.includes('fill-slate-100') ||
        className.includes('fill-slate-200')
      ) {
        text.setAttribute('fill', '#0f172a');
        text.classList.remove('fill-white', 'text-white', 'fill-slate-100', 'fill-slate-200');
      } else if (
        className.includes('fill-slate-300') ||
        className.includes('fill-slate-400') ||
        className.includes('fill-slate-500')
      ) {
        text.setAttribute('fill', '#334155');
        text.classList.remove('fill-slate-300', 'fill-slate-400', 'fill-slate-500');
      }
    }
  });

  // 3. Adjust lines and grid borders
  const lines = svg.querySelectorAll('line');
  lines.forEach((line) => {
    const stroke = (line.getAttribute('stroke') || '').toLowerCase().trim();
    if (stroke === '#1e293b' || stroke === '#334155' || stroke === '#0f172a' || stroke === '#141e30') {
      line.setAttribute('stroke', '#cbd5e1');
    }
  });
}

/**
 * Builds a composite SVG document with white background, title, subtitle, and legend.
 */
export function buildPublicationSvgDocument(
  svgElement: SVGSVGElement,
  options: FigureExportOptions = {}
): SVGSVGElement {
  const { title, subtitle, metadata, legend = [] } = options;

  // Determine source dimensions
  const vb = svgElement.viewBox?.baseVal;
  const bbox = svgElement.getBoundingClientRect();
  const rawW =
    vb && vb.width > 0
      ? vb.width
      : Math.max(bbox.width || 800, parseInt(svgElement.getAttribute('width') || '800', 10));
  const rawH =
    vb && vb.height > 0
      ? vb.height
      : Math.max(bbox.height || 400, parseInt(svgElement.getAttribute('height') || '400', 10));

  const padX = 36;
  const padTop = 28;
  const padBottom = 28;

  const contentW = Math.max(rawW, 850);
  const totalWidth = contentW + padX * 2;

  // Header height
  let headerHeight = 0;
  if (title || subtitle) {
    headerHeight = 24 + (title ? 28 : 0) + (subtitle ? 24 : 0) + 16;
  }

  // Legend calculation
  let legendBoxHeight = 0;
  if (legend.length > 0) {
    const itemsPerRow = Math.max(1, Math.floor((totalWidth - padX * 2 - 40) / 165));
    const numRows = Math.ceil(legend.length / itemsPerRow);
    legendBoxHeight = 36 + numRows * 26 + 10;
  }

  const contentStartY = padTop + headerHeight;
  const legendStartY = contentStartY + rawH + 24;
  const footerCreditHeight = 28;

  const totalHeight =
    legendStartY + (legendBoxHeight > 0 ? legendBoxHeight + 16 : 0) + footerCreditHeight + padBottom;

  // Create composite SVG
  const doc = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
  doc.setAttribute('xmlns', 'http://www.w3.org/2000/svg');
  doc.setAttribute('xmlns:xlink', 'http://www.w3.org/1999/xlink');
  doc.setAttribute('width', String(totalWidth));
  doc.setAttribute('height', String(totalHeight));
  doc.setAttribute('viewBox', `0 0 ${totalWidth} ${totalHeight}`);

  // Add clean font style
  const style = document.createElementNS('http://www.w3.org/2000/svg', 'style');
  style.textContent = `
    text { font-family: Inter, system-ui, -apple-system, sans-serif; }
    .font-mono { font-family: "JetBrains Mono", Menlo, monospace; }
  `;
  doc.appendChild(style);

  // Background rect (pure white #ffffff)
  const bgRect = document.createElementNS('http://www.w3.org/2000/svg', 'rect');
  bgRect.setAttribute('x', '0');
  bgRect.setAttribute('y', '0');
  bgRect.setAttribute('width', '100%');
  bgRect.setAttribute('height', '100%');
  bgRect.setAttribute('fill', '#ffffff');
  doc.appendChild(bgRect);

  // Header section
  let yCursor = padTop;
  if (title) {
    yCursor += 22;
    const titleText = document.createElementNS('http://www.w3.org/2000/svg', 'text');
    titleText.setAttribute('x', String(padX));
    titleText.setAttribute('y', String(yCursor));
    titleText.setAttribute('font-size', '20');
    titleText.setAttribute('font-weight', '800');
    titleText.setAttribute('fill', '#0f172a');
    titleText.textContent = title;
    doc.appendChild(titleText);

    // Platform watermark on top right
    const metaText = document.createElementNS('http://www.w3.org/2000/svg', 'text');
    metaText.setAttribute('x', String(totalWidth - padX));
    metaText.setAttribute('y', String(yCursor - 2));
    metaText.setAttribute('text-anchor', 'end');
    metaText.setAttribute('font-size', '11');
    metaText.setAttribute('font-weight', '600');
    metaText.setAttribute('fill', '#0891b2');
    metaText.textContent = metadata || 'FunSuite-BGC-Map • Step 1 BGC Mining';
    doc.appendChild(metaText);
  }

  if (subtitle) {
    yCursor += 22;
    const subText = document.createElementNS('http://www.w3.org/2000/svg', 'text');
    subText.setAttribute('x', String(padX));
    subText.setAttribute('y', String(yCursor));
    subText.setAttribute('font-size', '12');
    subText.setAttribute('font-weight', '500');
    subText.setAttribute('fill', '#475569');
    subText.textContent = subtitle;
    doc.appendChild(subText);
  }

  if (title || subtitle) {
    yCursor += 14;
    const headerLine = document.createElementNS('http://www.w3.org/2000/svg', 'line');
    headerLine.setAttribute('x1', String(padX));
    headerLine.setAttribute('y1', String(yCursor));
    headerLine.setAttribute('x2', String(totalWidth - padX));
    headerLine.setAttribute('y2', String(yCursor));
    headerLine.setAttribute('stroke', '#e2e8f0');
    headerLine.setAttribute('stroke-width', '1.5');
    doc.appendChild(headerLine);
  }

  // Clone and prepare inner SVG
  const clonedInner = svgElement.cloneNode(true) as SVGSVGElement;
  prepareSvgForWhiteBackground(clonedInner);

  // Place inner SVG content inside group
  const bodyGroup = document.createElementNS('http://www.w3.org/2000/svg', 'g');
  bodyGroup.setAttribute('transform', `translate(${padX}, ${contentStartY})`);

  while (clonedInner.firstChild) {
    bodyGroup.appendChild(clonedInner.firstChild);
  }
  doc.appendChild(bodyGroup);

  // Legend section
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

    const legendTitle = document.createElementNS('http://www.w3.org/2000/svg', 'text');
    legendTitle.setAttribute('x', String(padX + 16));
    legendTitle.setAttribute('y', String(legendStartY + 20));
    legendTitle.setAttribute('font-size', '10');
    legendTitle.setAttribute('font-weight', '700');
    legendTitle.setAttribute('fill', '#64748b');
    legendTitle.setAttribute('letter-spacing', '0.08em');
    legendTitle.textContent = 'LEGEND';
    doc.appendChild(legendTitle);

    const startItemX = padX + 16;
    const startItemY = legendStartY + 38;
    const itemsPerRow = Math.max(1, Math.floor((totalWidth - padX * 2 - 32) / 165));

    legend.forEach((item, idx) => {
      const row = Math.floor(idx / itemsPerRow);
      const col = idx % itemsPerRow;
      const ix = startItemX + col * 165;
      const iy = startItemY + row * 24;

      const swatch = document.createElementNS('http://www.w3.org/2000/svg', 'rect');
      swatch.setAttribute('x', String(ix));
      swatch.setAttribute('y', String(iy - 10));
      swatch.setAttribute('width', '12');
      swatch.setAttribute('height', '12');
      swatch.setAttribute('rx', '3');
      swatch.setAttribute('fill', item.color);
      doc.appendChild(swatch);

      const label = document.createElementNS('http://www.w3.org/2000/svg', 'text');
      label.setAttribute('x', String(ix + 18));
      label.setAttribute('y', String(iy));
      label.setAttribute('font-size', '11');
      label.setAttribute('font-weight', '600');
      label.setAttribute('fill', '#1e293b');
      label.textContent = item.badge !== undefined ? `${item.label} (${item.badge})` : item.label;
      doc.appendChild(label);
    });
  }

  // Footer credit / date
  const creditY = totalHeight - padBottom + 12;
  const creditText = document.createElementNS('http://www.w3.org/2000/svg', 'text');
  creditText.setAttribute('x', String(totalWidth / 2));
  creditText.setAttribute('y', String(creditY));
  creditText.setAttribute('text-anchor', 'middle');
  creditText.setAttribute('font-size', '10');
  creditText.setAttribute('font-weight', '500');
  creditText.setAttribute('fill', '#94a3b8');
  creditText.textContent = `FunSuite-BGC-Map Fungal BGC Mining Platform • ${
    new Date().toISOString().split('T')[0]
  }`;
  doc.appendChild(creditText);

  return doc;
}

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
    console.error('Failed to export SVG:', err);
  }
}

export function exportPng(
  svgElement: SVGSVGElement,
  filename: string = 'funsuite_bgc_map_figure_300dpi.png',
  options: FigureExportOptions = {},
  dpiMultiplier: number = 4 // 4x multiplier produces 300+ DPI
): Promise<void> {
  return new Promise((resolve, reject) => {
    try {
      const publicationDoc = buildPublicationSvgDocument(svgElement, options);
      const totalWidth = parseInt(publicationDoc.getAttribute('width') || '1000', 10);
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

        // Enable high-quality image smoothing
        ctx.imageSmoothingEnabled = true;
        ctx.imageSmoothingQuality = 'high';

        // Pure white background
        ctx.fillStyle = '#ffffff';
        ctx.fillRect(0, 0, canvas.width, canvas.height);

        ctx.drawImage(img, 0, 0, canvas.width, canvas.height);
        URL.revokeObjectURL(url);

        canvas.toBlob((blob) => {
          if (!blob) {
            reject(new Error('Canvas toBlob failed'));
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
        reject(e);
      };
      img.src = url;
    } catch (err) {
      reject(err);
    }
  });
}
