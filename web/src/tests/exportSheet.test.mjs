// T165: the pure half of the figure exporter. The export sheet is white whatever the theme of the page it is taken
// from, so a text that a dark page draws light (`dark:fill-slate-200`) must not reach the file light. The browser half
// (capturing the figure's styles in the light theme) is checked by rendering; here the colours the exporter writes,
// the string pass over the serialized file and the header's line breaks are checked without a browser. The fixture
// colours are the real `dark:fill-*` tokens of the figures that mount an ExportButton, read from their sources.
// T177 adds where the figure sits on the sheet: `fitFigureOnSheet` is checked against a brute-force oracle, and the
// builder's use of it (and `drawnTextExtent`'s rules, which need a browser to run) by scanning `exportUtils.ts`.
// T202 adds the frame the three figures that follow the screen are exported at (`utils/exportFrame`): the reference scale, the
// reference canvases and the view the track's reference instance draws, as pure functions.
import { describe, it, after } from 'node:test';
import assert from 'node:assert';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { createRequire } from 'node:module';
import { fileURLToPath, pathToFileURL } from 'node:url';

import {
  HEADER_GAP,
  ON_SHAPE_ATTRIBUTE,
  EDGE_CLEARANCE,
  contrastOnSheet,
  fitFigureOnSheet,
  isHitTarget,
  isInteractionClass,
  isTintedSurface,
  layoutHeader,
  legibleOnSheet,
  legibleTextOnSheet,
  mergeExtents,
  minimumContrast,
  onSheet,
  parseCssColor,
  projectedXExtent,
  stripInteractiveScaffolding,
  withoutInteractionClasses,
  wrapText,
} from '../utils/exportSheet.ts';
import { REFERENCE_PX_PER_UNIT, referenceView } from '../utils/exportFrame.ts';
import { CANVAS_MAX_WIDTH, TRACK_REFERENCE_WIDTH, bpToCanvasX, canvasWidthFor } from '../utils/trackLayout.ts';
import { SCATTER_ASPECT, SCATTER_MAX_WIDTH, SCATTER_REFERENCE_WIDTH, scatterCanvasFor } from '../utils/scatterLayout.ts';
import { SVG_TEXT_PX, svgTextMetrics } from '../utils/svgText.ts';

const here = path.dirname(fileURLToPath(import.meta.url));
const webDir = path.resolve(here, '..', '..');
const src = (rel) => fs.readFileSync(path.join(webDir, 'src', rel), 'utf-8');

const hexToRgb = (hex) => [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16));
const luminance = ([r, g, b]) => {
  const lin = (v) => {
    const c = v / 255;
    return c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4;
  };
  return 0.2126 * lin(r) + 0.7152 * lin(g) + 0.0722 * lin(b);
};
const ratio = (a, b) => {
  const [hi, lo] = [luminance(hexToRgb(a)), luminance(hexToRgb(b))].sort((x, y) => y - x);
  return (hi + 0.05) / (lo + 0.05);
};
const rgbText = ([r, g, b]) => `rgb(${r}, ${g}, ${b})`;

/** The fill of every `<text>`/`<tspan>` of a serialized SVG, in order (`#rrggbb` or the original spelling). */
const fillsOf = (svg) => Array.from(svg.matchAll(/<(?:text|tspan)\b[^>]*>/g)).map((m) => /\sfill="([^"]*)"/.exec(m[0])?.[1] ?? null);

describe('parseCssColor reads the colours the browser and the figures write (T165)', () => {
  it('reads computed rgb()/rgba(), hex, names, and refuses what it cannot', () => {
    assert.deepStrictEqual(parseCssColor('rgb(241, 245, 249)'), { r: 241, g: 245, b: 249, a: 1 });
    assert.deepStrictEqual(parseCssColor('rgba(15, 23, 42, 0.5)'), { r: 15, g: 23, b: 42, a: 0.5 });
    assert.deepStrictEqual(parseCssColor('rgb(15 23 42 / 50%)'), { r: 15, g: 23, b: 42, a: 0.5 });
    assert.deepStrictEqual(parseCssColor('#fff'), { r: 255, g: 255, b: 255, a: 1 });
    assert.deepStrictEqual(parseCssColor('#0F172A'), { r: 15, g: 23, b: 42, a: 1 });
    assert.strictEqual(parseCssColor('#0f172a80')?.a.toFixed(2), '0.50');
    assert.deepStrictEqual(parseCssColor('white'), { r: 255, g: 255, b: 255, a: 1 });
    assert.strictEqual(parseCssColor('none')?.a, 0);
    assert.strictEqual(parseCssColor('url(#gradient)'), null);
    assert.strictEqual(parseCssColor('currentColor'), null);
    assert.strictEqual(parseCssColor(null), null);
    assert.strictEqual(parseCssColor('rgb(1, 2)'), null);
  });

  it('shows a translucent fill as it lands on the white sheet', () => {
    assert.strictEqual(onSheet({ r: 0, g: 0, b: 0, a: 1 }), '#000000');
    assert.strictEqual(onSheet({ r: 0, g: 0, b: 0, a: 1 }, 0.5), '#808080');
    assert.strictEqual(onSheet({ r: 0, g: 0, b: 0, a: 0 }), '#ffffff');
    assert.ok(contrastOnSheet({ r: 15, g: 23, b: 42, a: 1 }) > 16);
    assert.ok(Math.abs(contrastOnSheet({ r: 255, g: 255, b: 255, a: 1 }) - 1) < 1e-9);
  });

  it('calls a surface tinted when it is neither near white nor transparent', () => {
    for (const fill of ['rgb(6, 182, 212)', '#64748b', 'rgb(99, 102, 241)']) assert.strictEqual(isTintedSurface(fill), true, fill);
    for (const fill of ['rgb(255, 255, 255)', '#f8fafc', 'none', 'transparent', 'rgba(0, 0, 0, 0)', 'url(#g)', null]) {
      assert.strictEqual(isTintedSurface(fill), false, String(fill));
    }
  });
});

describe('legibleOnSheet gives a text the least change that reaches WCAG 2.x on white (T165)', () => {
  it('leaves a legible colour alone and replaces a light one', () => {
    assert.strictEqual(legibleOnSheet({ r: 15, g: 23, b: 42, a: 1 }, 1, 4.5), null);
    assert.strictEqual(legibleOnSheet({ r: 100, g: 116, b: 139, a: 1 }, 1, 4.5), null, 'slate-500 is 4.76:1');
    assert.strictEqual(legibleOnSheet({ r: 241, g: 245, b: 249, a: 1 }, 1, 4.5), '#0f172a', 'slate-100: the primary ink');
    assert.strictEqual(legibleOnSheet({ r: 255, g: 255, b: 255, a: 1 }, 1, 4.5), '#0f172a');
    assert.strictEqual(legibleOnSheet({ r: 148, g: 163, b: 184, a: 1 }, 1, 4.5), '#475569', 'slate-400: the secondary ink');
  });

  it('keeps the hue of a coloured text and darkens it until it reaches the ratio', () => {
    for (const hex of ['#22d3ee', '#d8b4fe', '#34d399', '#fbbf24', '#f472b6', '#818cf8']) {
      const [r, g, b] = hexToRgb(hex);
      const fixed = legibleOnSheet({ r, g, b, a: 1 }, 1, 4.5);
      assert.ok(fixed, `${hex} fails on white and is replaced`);
      assert.ok(ratio(fixed, '#ffffff') >= 4.5, `${hex} -> ${fixed}`);
      const [fr, fg, fb] = hexToRgb(fixed);
      // darker, same ordering of the channels: still the same hue family
      assert.ok(fr <= r && fg <= g && fb <= b, `${hex} -> ${fixed} is darker`);
      assert.strictEqual(Math.sign(g - r), Math.sign(fg - fr), `${hex} -> ${fixed} keeps its hue`);
    }
  });

  it('judges what the sheet shows: a half-transparent dark text is a mid-grey', () => {
    // #0f172a at 40 % opacity on white is 3.0:1 and fails 4.5:1
    assert.ok(contrastOnSheet({ r: 15, g: 23, b: 42, a: 1 }, 0.4) < 4.5);
    assert.ok(legibleOnSheet({ r: 15, g: 23, b: 42, a: 1 }, 0.4, 4.5));
  });

  it('asks 3:1 only of large text', () => {
    assert.strictEqual(minimumContrast(12.33, '600'), 4.5);
    assert.strictEqual(minimumContrast(21.33, '800'), 3, 'the title is large bold text');
    assert.strictEqual(minimumContrast(15.33, '500'), 4.5);
    assert.strictEqual(minimumContrast(18.66, 'bold'), 3);
    assert.strictEqual(minimumContrast(18.66, '700'), 3);
    assert.strictEqual(minimumContrast(24, '400'), 3);
    assert.strictEqual(minimumContrast(18.66, '400'), 4.5);
  });
});

describe('legibleTextOnSheet: no light text reaches the white sheet, whichever theme the page was in (T165)', () => {
  // Every `dark:fill-*` colour of the figures that have an ExportButton: on a dark page the browser resolves them
  // to the fill that the exporter stamps on the text, and before T165 they travelled to the white sheet as they were.
  const exportables = [];
  const walk = (dir) => {
    for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
      const full = path.join(dir, entry.name);
      if (entry.isDirectory()) walk(full);
      else if (entry.name.endsWith('.tsx') && fs.readFileSync(full, 'utf-8').includes('<ExportButton')) exportables.push(full);
    }
  };
  walk(path.join(webDir, 'src', 'components'));

  const colors = createRequire(import.meta.url)('tailwindcss/colors');
  const darkFills = (async () => {
    const config = (await import(pathToFileURL(path.join(webDir, 'tailwind.config.js')).href)).default;
    const custom = config.theme?.extend?.colors ?? {};
    const found = new Map();
    for (const file of exportables) {
      for (const m of fs.readFileSync(file, 'utf-8').matchAll(/dark:fill-([a-z]+)-(\d{2,3})\b/g)) {
        const hex = colors[m[1]]?.[m[2]] ?? custom[m[1]]?.[m[2]];
        if (typeof hex === 'string') found.set(`dark:fill-${m[1]}-${m[2]}`, hex);
      }
    }
    return found;
  })();

  it('finds the exportable figures and their dark fills', async () => {
    // T808 retired three exportable figures with the whole-sample pages that drew them (the class donut, the detector overlap matrix and the Mobilome radar): nine files became seven
    assert.ok(exportables.length >= 7, `ExportButton users: ${exportables.map((f) => path.basename(f)).join(', ')}`);
    const fills = await darkFills;
    assert.ok(fills.size >= 4, `dark:fill-* classes in the figures: ${[...fills.keys()].join(', ')}`);
    // the light ones are the failures this card is about
    assert.ok([...fills.values()].some((hex) => ratio(hex, '#ffffff') < 3), 'some dark fill is light on white');
  });

  it('turns every dark-page fill into one that reaches 4.5:1 on the sheet, as a text and as a tspan', async () => {
    const fills = await darkFills;
    const texts = [...fills.entries()].map(
      ([cls, hex]) => `<text x="1" y="2" class="fill-slate-700 ${cls}" fill="${rgbText(hexToRgb(hex))}" font-size="12.33" font-weight="600">${cls}</text>`,
    );
    const tspans = [...fills.values()].map((hex) => `<text fill="#0f172a"><tspan fill="${rgbText(hexToRgb(hex))}">a</tspan></text>`);
    const svg = `<svg xmlns="http://www.w3.org/2000/svg"><g>${texts.join('')}${tspans.join('')}</g></svg>`;
    const out = legibleTextOnSheet(svg);
    const fixed = fillsOf(out);
    assert.strictEqual(fixed.length, texts.length + tspans.length * 2);
    for (const fill of fixed) {
      const hex = fill?.startsWith('rgb') ? `#${[...fill.matchAll(/\d+/g)].map((n) => Number(n[0]).toString(16).padStart(2, '0')).join('')}` : fill;
      assert.ok(ratio(hex, '#ffffff') >= 4.5, `${fill} is ${ratio(hex, '#ffffff').toFixed(2)}:1 on white`);
    }
    // nothing else of the markup changed: same elements, same coordinates
    assert.strictEqual(out.replace(/ fill="[^"]*"/g, ''), svg.replace(/ fill="[^"]*"/g, ''));
  });

  it('keeps a legible text byte for byte, and a text drawn on a tinted shape as drawn, minus the marker', () => {
    const legible = '<text x="1" y="2" fill="rgb(15, 23, 42)" font-size="12.33">ok</text><text fill="#475569" opacity="1">ok</text>';
    assert.strictEqual(legibleTextOnSheet(legible), legible);
    const onArrow = `<text ${ON_SHAPE_ATTRIBUTE}="1" x="5" fill="rgb(255, 255, 255)" font-size="12.33">AFUA_6G13920</text>`;
    const out = legibleTextOnSheet(onArrow);
    assert.strictEqual(out, '<text x="5" fill="rgb(255, 255, 255)" font-size="12.33">AFUA_6G13920</text>');
    assert.ok(!out.includes(ON_SHAPE_ATTRIBUTE));
    // a text that is not on a shape and is white is turned dark
    assert.strictEqual(
      legibleTextOnSheet('<text x="5" fill="rgb(255, 255, 255)" font-size="12.33">Total</text>'),
      '<text x="5" fill="#0f172a" font-size="12.33">Total</text>',
    );
  });

  it('follows the paint the browser would use: an inline style, an opacity, and the size of the text', () => {
    // the style wins over the attribute, so both are rewritten
    const styled = legibleTextOnSheet('<text fill="rgb(226, 232, 240)" style="stroke: none; fill: rgb(226, 232, 240); font-size: 12px" font-size="12.33">a</text>');
    assert.match(styled, / fill="#0f172a"/);
    assert.match(styled, /style="stroke: none; fill: #0f172a; font-size: 12px"/);
    // an opacity that dims a dark fill below 4.5:1 is dropped together with the colour that is replaced
    const dim = legibleTextOnSheet('<text fill="rgb(15, 23, 42)" opacity="0.4" font-size="12.33">a</text>');
    assert.match(dim, / opacity="1"/);
    assert.match(dim, / fill="#[0-9a-f]{6}"/);
    // slate-400 is 2.56:1: replaced for small text and for large text alike
    const slate400 = 'rgb(148, 163, 184)';
    for (const size of ['12.33', '24']) {
      const t = `<text fill="${slate400}" font-size="${size}">a</text>`;
      assert.notStrictEqual(legibleTextOnSheet(t), t, `slate-400 at ${size} px`);
    }
    // a 3.68:1 cyan-600 passes as large text and fails as small text
    const cyan600 = 'rgb(8, 145, 178)';
    assert.strictEqual(legibleTextOnSheet(`<text fill="${cyan600}" font-size="24" font-weight="400">a</text>`), `<text fill="${cyan600}" font-size="24" font-weight="400">a</text>`);
    assert.notStrictEqual(legibleTextOnSheet(`<text fill="${cyan600}" font-size="12.33">a</text>`), `<text fill="${cyan600}" font-size="12.33">a</text>`);
    // paints the pass cannot read are left alone
    for (const fill of ['url(#g)', 'currentColor', 'none']) {
      const t = `<text fill="${fill}" font-size="12">a</text>`;
      assert.strictEqual(legibleTextOnSheet(t), t);
    }
    // other elements are not texts
    const shapes = '<rect fill="rgb(255, 255, 255)"/><path fill="#fff"/><textPath fill="#fff"/>';
    assert.strictEqual(legibleTextOnSheet(shapes), shapes);
  });
});

describe('the sheet\'s own texts are legible on it (T165)', () => {
  const code = src('utils/exportUtils.ts');

  it('writes every text of its header, legend and footer at 4.5:1 or better on the surface it sits on', () => {
    const SHEET = '#ffffff';
    const LEGEND_BOX = '#f8fafc';
    const texts = [
      ['titleText', SHEET],
      ['watermark', SHEET],
      ['subText', SHEET],
      ['legendLabel', LEGEND_BOX],
      ['labelEl', LEGEND_BOX],
      ['creditText', SHEET],
    ];
    for (const [name, surface] of texts) {
      const fills = Array.from(code.matchAll(new RegExp(`${name}\\.setAttribute\\('fill', '(#[0-9a-fA-F]{6})'\\)`, 'g'))).map((m) => m[1]);
      assert.ok(fills.length > 0, `${name} sets a fill`);
      for (const fill of fills) assert.ok(ratio(fill, surface) >= 4.5, `${name} ${fill} is ${ratio(fill, surface).toFixed(2)}:1 on ${surface}`);
    }
    // the colours that were 3.68:1 (watermark) and 2.56:1 (credit) before this card
    assert.ok(ratio('#0891b2', SHEET) < 4.5 && ratio('#94a3b8', SHEET) < 4.5);
    assert.ok(!/'#0891b2'|'#94a3b8'/.test(code), 'neither low-contrast colour is written any more');
  });

  it('captures the figure in the light theme on a clone and never stamps the live figure', () => {
    assert.match(code, /export function withLightTheme<T>\(read: \(\) => T\): T/);
    assert.match(code, /root\.classList\.remove\('dark'\)[\s\S]*finally \{[\s\S]*root\.classList\.add\('dark'\)/, 'the dark class goes back in a finally');
    assert.match(code, /void root\.offsetHeight;\s*\n\s*freeze\.remove\(\)/, 'the restored theme is resolved while transitions are still frozen');
    assert.match(code, /transition:none !important;animation:none !important/);
    assert.match(code, /function lightThemeClone\(live: SVGSVGElement\)[\s\S]*live\.cloneNode\(true\)[\s\S]*withLightTheme\(\(\) => \{[\s\S]*inlineComputedStyles\(live, copy\)/);
    assert.match(code, /export function inlineComputedStyles\(live: SVGElement, copy: SVGElement\)/);
    assert.doesNotMatch(code, /inlineComputedStyles\(svgElement\)/, 'the single-argument form stamped the live figure');
    const stamp = code.slice(code.indexOf('export function inlineComputedStyles'), code.indexOf('// 2. Which texts sit on a shape of their own'));
    assert.match(stamp, /\bto\.setAttribute\(prop, val\)/, 'the computed style is stamped on the clone');
    assert.doesNotMatch(stamp, /\b(?:from|live)\.setAttribute\(/, 'and never on the live figure');
    assert.match(code, /const clonedInner = lightThemeClone\(svgElement\)/);
    assert.strictEqual((code.match(/serializeSheet\(publicationDoc\)/g) ?? []).length, 2, 'SVG and PNG go through the same string pass');
    assert.doesNotMatch(code, /new XMLSerializer\(\)\.serializeToString\(publicationDoc\)/);
    assert.match(code, /function serializeSheet\(doc: SVGSVGElement\): string \{\s*return legibleTextOnSheet\(new XMLSerializer\(\)\.serializeToString\(doc\)\);\s*\}/, 'the string pass runs on every serialized sheet');
    assert.match(code, /markTextsOnShapes\(live, copy\)/, 'texts over a tinted shape are marked before the pass');
  });
});

describe('the sheet\'s header wraps a long title and keeps the tag clear of it (T165)', () => {
  const measure = (text, role) => text.length * { title: 12, tag: 7, subtitle: 8 }[role];
  const TAG = 'FunSuite-BGC-Map Synteny';
  const WIDTH = 1200;

  it('keeps a short title on one line with the tag beside it', () => {
    const layout = layoutHeader({ title: 'Gene Cluster Family (GCF) Network', subtitle: 'BiG-SCAPE 2.0.3 families', tag: TAG }, WIDTH, measure);
    assert.deepStrictEqual(layout.titleLines, ['Gene Cluster Family (GCF) Network']);
    assert.strictEqual(layout.tagOnOwnLine, false);
    assert.deepStrictEqual(layout.subtitleLines, ['BiG-SCAPE 2.0.3 families']);
  });

  it('gives the tag its own line when the first title line would run under it', () => {
    // 87 characters at 12 px: 1044 px, and 1044 + 24 + 168 is wider than the 1200 px of the sheet
    const title = 'MIBiG Synteny: BGC_007_NC_007199.1 vs BGC0002162.3 (sesterfisherol/sesterfisheric acid)';
    const layout = layoutHeader({ title, tag: TAG }, WIDTH, measure);
    assert.strictEqual(layout.titleLines.length, 1);
    assert.strictEqual(layout.tagOnOwnLine, true);
    assert.ok(measure(layout.titleLines[0], 'title') + HEADER_GAP + measure(TAG, 'tag') > WIDTH);
  });

  it('wraps a title and a subtitle wider than the sheet at spaces, never losing a character', () => {
    const title = 'MIBiG Synteny: BGC_007_NC_007199.1 vs BGC0002162.3 (sesterfisherol/sesterfisheric acid/compound 6/compound 7a/compound 5/compound 8)';
    const subtitle = Array(30).fill('reference positions not recorded').join(' ');
    const layout = layoutHeader({ title, subtitle, tag: TAG }, WIDTH, measure);
    assert.ok(layout.titleLines.length >= 2);
    assert.strictEqual(layout.titleLines.join(' '), title);
    assert.ok(layout.subtitleLines.length >= 2);
    assert.strictEqual(layout.subtitleLines.join(' '), subtitle);
    for (const line of layout.titleLines) assert.ok(measure(line, 'title') <= WIDTH, line);
    for (const line of layout.subtitleLines) assert.ok(measure(line, 'subtitle') <= WIDTH, line);
  });

  it('breaks a word that is wider than a whole line by itself', () => {
    const word = 'x'.repeat(250);
    const lines = wrapText(`${word} end`, WIDTH, (s) => measure(s, 'title'));
    assert.strictEqual(lines.join(' ').replace(/\s+/g, ''), `${word}end`, 'every character is kept');
    for (const line of lines) assert.ok(measure(line, 'title') <= WIDTH);
    assert.deepStrictEqual(wrapText('', WIDTH, (s) => s.length), ['']);
  });

  it('is used by the builder for the title, the tag and the subtitle', () => {
    const code = src('utils/exportUtils.ts');
    assert.match(code, /layoutHeader\(\{ title, subtitle, tag: tagText \}, totalWidth - padX \* 2, headerMeasurer\(\)\)/);
    assert.match(code, /header\.titleLines\.forEach/);
    assert.match(code, /header\.subtitleLines\.forEach/);
    assert.match(code, /header\.tagOnOwnLine/);
  });
});

describe('fitFigureOnSheet sizes the sheet from what the figure draws, not from its box (T177)', () => {
  const PADDING = 48;
  const MIN = 1200;
  const SLACK = PADDING - EDGE_CLEARANCE; // how far past the padded area a drawing may lie before it is too close to the edge
  const fit = (boxWidth, drawn, minContentWidth = MIN, padding = PADDING) => fitFigureOnSheet({ boxWidth, minContentWidth, padding, drawn });
  // what the sheet was before T177: the box alone sized it, and the figure always sat on the padding
  const before = (boxWidth, minContentWidth = MIN, padding = PADDING) => {
    const contentWidth = Math.max(boxWidth, minContentWidth);
    return { shift: 0, contentWidth, sheetWidth: contentWidth + padding * 2 };
  };

  it('moves the radar right by the part of its label left of the box (measured on the real figures)', () => {
    // BioactivityRadar: a 280 px box whose text spans -50.61 .. 302.29 (rendered, light and dark page)
    const radar = fit(280, { min: -50.61, max: 302.29 });
    assert.deepStrictEqual(radar, { shift: 51, contentWidth: 1200, sheetWidth: 1296 });
    assert.ok(PADDING + radar.shift - 50.61 >= PADDING, 'the label lands on the padding: it began 2.6 px left of the sheet edge');
    // GenomeBioactivityRadar: a 260 px box, text -49.2 .. 280.88
    assert.deepStrictEqual(fit(260, { min: -49.2, max: 280.88 }), { shift: 50, contentWidth: 1200, sheetWidth: 1296 });
  });

  it('leaves a figure that fits exactly as it was: the measured text extents of the nine figures and of the Track\'s view states', () => {
    // [box width, text min, text max] as rendered on the demo sample at 1280 px: the Track, the synteny figure, the
    // three dashboard figures, the scatter, the GCF network ...
    for (const [box, min, max] of [
      [980, 12, 945.44],
      [640, 28.59, 624],
      [260, 88.2, 171.8],
      [448, 11.81, 425.69],
      [500, 26, 352.7],
      [500, 0.61, 481.1],
      [500, -0.52, 481.1], // the same scatter at a 390 px window: an em box, not ink
      [1100, 422.48, 771.77],
      // ... and Track view states whose ruler's first and last labels stick out of the canvas without reaching the sheet's edge
      [980, -12.64, 991.57], // BGC_001 default view
      [980, -30.22, 1008.82], // BGC_001 zoomed in once: 17.8 px from the sheet's edge
      [980, -33.31, 975.05], // BGC_003 zoomed in four times: the widest overhang short of the edge's clearance
      [980, 12, 1035.77], // BGC_007 zoomed in six times: 56 px right of the canvas, inside the 1200 px minimum
    ]) {
      assert.deepStrictEqual(fit(box, { min, max }), before(box), `box ${box}, text ${min}..${max}`);
    }
  });

  it('moves the one Track view state whose label the sheet cuts, and only that one', () => {
    // BGC_009 zoomed in six times: "AFUA_6G13900" spans -66.61 .. (it was cut 18.6 px left of the sheet on the base build)
    assert.deepStrictEqual(fit(980, { min: -66.61, max: 972.21 }), { shift: 67, contentWidth: 1200, sheetWidth: 1296 });
  });

  it('is the old sheet when the drawing is unknown or has no finite extent', () => {
    for (const drawn of [null, { min: Number.NaN, max: 10 }, { min: 0, max: Number.POSITIVE_INFINITY }, { min: Number.NEGATIVE_INFINITY, max: 5 }]) {
      assert.deepStrictEqual(fit(280, drawn), before(280));
    }
  });

  it('widens the sheet only when the area between the paddings cannot hold the shifted figure and its right overhang', () => {
    // a 1500 px figure with a label 60 px right of its box and 40 px left of it: shifted by 40, 1600 px of content
    assert.deepStrictEqual(fit(1500, { min: -40, max: 1560 }), { shift: 40, contentWidth: 1600, sheetWidth: 1696 });
    // a label right of a narrow box stays inside the 1200 px minimum: the width does not change
    assert.strictEqual(fit(280, { min: 20, max: 700 }).contentWidth, 1200);
    // the shifted box itself (a background rectangle) must still end inside the content area
    assert.strictEqual(fit(1195, { min: -40, max: 1100 }).contentWidth, 1200, 'shifted 40 px, its right edge is 13 px from the sheet\'s edge: held');
    assert.strictEqual(fit(1195, { min: -45, max: 1100 }).contentWidth, 1240, 'shifted 45 px, it would be 8 px from the edge: widened');
  });

  it('is the minimum change: it starts one pixel past the clearance, in whole pixels rounded up', () => {
    assert.strictEqual(fit(280, { min: -SLACK, max: 100 }).shift, 0, 'EDGE_CLEARANCE px from the sheet\'s edge is not too close');
    assert.strictEqual(fit(280, { min: -SLACK - 0.01, max: 100 }).shift, SLACK + 1);
    assert.strictEqual(fit(280, { min: -50.01, max: 100 }).shift, 51);
    assert.strictEqual(fit(280, { min: -51, max: 100 }).shift, 51);
    assert.strictEqual(fit(1200, { min: 0, max: 1200 + SLACK }).contentWidth, 1200);
    assert.strictEqual(fit(1200, { min: 0, max: 1200 + SLACK + 0.01 }).contentWidth, 1237);
  });

  it('brute force: nothing drawn is ever outside the sheet, nothing the sheet holds ever moves, nothing moves twice', () => {
    // mulberry32: a fixed seed, so a failure reproduces
    let seed = 20261002;
    const random = () => {
      seed = (seed + 0x6d2b79f5) | 0;
      let t = Math.imul(seed ^ (seed >>> 15), 1 | seed);
      t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
      return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
    };
    const between = (lo, hi) => lo + (hi - lo) * random();
    let moved = 0;
    let widened = 0;
    let unchanged = 0;
    for (let i = 0; i < 20000; i += 1) {
      const boxWidth = between(20, 3000);
      const minContentWidth = random() < 0.5 ? MIN : between(0, 400);
      const padding = random() < 0.7 ? PADDING : between(EDGE_CLEARANCE, 120);
      const slack = padding - EDGE_CLEARANCE;
      // a drawing: sometimes inside the box, sometimes far out on either side
      const min = random() < 0.4 ? between(0, boxWidth) : between(-600, boxWidth);
      const max = random() < 0.4 ? between(min, boxWidth) : between(min, boxWidth + 600);
      const got = fit(boxWidth, { min, max }, minContentWidth, padding);
      const place = (x) => padding + got.shift + x; // a figure x on the sheet
      const base = Math.max(boxWidth, minContentWidth);

      assert.ok(Number.isInteger(got.shift) && got.shift >= 0, `shift ${got.shift}`);
      assert.strictEqual(got.sheetWidth, got.contentWidth + padding * 2);
      assert.ok(got.contentWidth >= base);
      // 1. nothing drawn is outside the sheet: every point of the drawing and the box keeps EDGE_CLEARANCE from both edges
      for (const x of [min, max, (min + max) / 2, 0, boxWidth]) {
        assert.ok(place(x) >= EDGE_CLEARANCE - 1e-9, `x ${x} is ${place(x)} from the left edge`);
        assert.ok(place(x) <= got.sheetWidth - EDGE_CLEARANCE + 1e-9, `x ${x} at ${place(x)} of ${got.sheetWidth}`);
      }
      // 2. a drawing the sheet already holds (EDGE_CLEARANCE or more from both edges, the box in its place) is the sheet it always was
      const held = min >= -slack && max <= base + slack;
      if (held) {
        assert.deepStrictEqual(got, before(boxWidth, minContentWidth, padding));
        unchanged += 1;
      } else {
        moved += got.shift > 0 ? 1 : 0;
        widened += got.contentWidth > base ? 1 : 0;
      }
      // 3. minimal: the shift is exactly the overhang on the left once it is too close to the edge, and zero before
      assert.strictEqual(got.shift, min < -slack ? Math.ceil(-min) : 0);
      // 4. a moved figure's drawing lands on the padding; a widened sheet's right end lands on it too
      if (got.shift > 0) assert.ok(place(min) >= padding - 1e-9, 'a moved drawing lands on the padding');
      if (got.contentWidth > base) assert.ok(Math.abs(place(Math.max(max, boxWidth)) - (got.sheetWidth - padding)) < 1, 'a widened sheet ends on the padding');
      // 5. idempotent: the figure as placed (drawing shifted by `shift`) needs no further move
      assert.strictEqual(fit(boxWidth, { min: min + got.shift, max: max + got.shift }, minContentWidth, padding).shift, 0, 'a second fit does not move it again');
    }
    // the generator reached every branch (a vacuous oracle would pass anything)
    assert.ok(unchanged > 1000 && moved > 1000 && widened > 100, `unchanged ${unchanged}, moved ${moved}, widened ${widened}`);
  });

  it('is monotone: a drawing that reaches further left never moves the figure less, one that reaches further right never makes the sheet narrower', () => {
    for (let box = 50; box <= 2500; box += 275) {
      let lastShift = 0;
      for (let out = 0; out <= 400; out += 7) {
        const shift = fit(box, { min: -out, max: box }).shift;
        assert.ok(shift >= lastShift, `box ${box}, ${out} px left of it`);
        lastShift = shift;
      }
      let lastWidth = 0;
      for (let out = 0; out <= 3000; out += 37) {
        const width = fit(box, { min: 0, max: box + out }).sheetWidth;
        assert.ok(width >= lastWidth, `box ${box}, ${out} px right of it`);
        lastWidth = width;
      }
    }
  });
});

describe('projectedXExtent and mergeExtents turn text boxes into one x range (T177)', () => {
  const box = { x: 10, y: 20, width: 100, height: 14 };
  const identity = { a: 1, b: 0, c: 0, d: 1, e: 0, f: 0 };

  it('applies a translation and a scale to the box', () => {
    assert.deepStrictEqual(projectedXExtent(box, identity), { min: 10, max: 110 });
    assert.deepStrictEqual(projectedXExtent(box, { ...identity, e: -60 }), { min: -50, max: 50 });
    assert.deepStrictEqual(projectedXExtent(box, { ...identity, a: 2, e: 5 }), { min: 25, max: 225 });
  });

  it('takes all four corners, so a rotated text and a mirrored axis count', () => {
    // rotate(-90): x' = y, y' = -x: the text's height becomes its x range (the scatter's y-axis title)
    const rotated = projectedXExtent(box, { a: 0, b: -1, c: 1, d: 0, e: 0, f: 0 });
    assert.deepStrictEqual(rotated, { min: 20, max: 34 });
    // a negative scale puts the box's right edge on the left
    assert.deepStrictEqual(projectedXExtent(box, { ...identity, a: -1, e: 0 }), { min: -110, max: -10 });
    // 45 degrees: the diagonal is wider than the box
    const c = Math.SQRT1_2;
    const slanted = projectedXExtent(box, { a: c, b: c, c: -c, d: c, e: 0, f: 0 });
    assert.ok(slanted.max - slanted.min > 100 * c);
  });

  it('merges ranges, and starts from nothing', () => {
    assert.deepStrictEqual(mergeExtents(null, { min: 3, max: 4 }), { min: 3, max: 4 });
    assert.deepStrictEqual(mergeExtents({ min: 3, max: 4 }, { min: -2, max: 3.5 }), { min: -2, max: 4 });
    assert.deepStrictEqual(mergeExtents({ min: -5, max: 40 }, { min: 0, max: 10 }), { min: -5, max: 40 });
  });
});

describe('the builder places the figure from what it draws, and measures only what the page shows (T177)', () => {
  const code = src('utils/exportUtils.ts');
  const measure = code.slice(code.indexOf('export function drawnTextExtent'), code.indexOf('/** A copy of the live figure carrying'));

  it('sizes the sheet and shifts the body from fitFigureOnSheet, with the same padding and minimum width as before', () => {
    assert.match(code, /const padX = 48;/);
    assert.match(code, /const MIN_WIDTH = 1200;/);
    assert.match(code, /fitFigureOnSheet\(\{ boxWidth: rawW, minContentWidth: MIN_WIDTH, padding: padX, drawn: drawnTextExtent\(svgElement\) \}\)/);
    assert.match(code, /const totalWidth = fit\.sheetWidth;/);
    assert.match(code, /bodyGroup\.setAttribute\('transform', `translate\(\$\{padX \+ fit\.shift\}, \$\{contentStartY\}\)`\)/);
    assert.doesNotMatch(code, /Math\.max\(rawW, MIN_WIDTH\)/, 'the box no longer sizes the sheet by itself');
  });

  it('measures the live figure in its user units, from text only, and writes nothing on it', () => {
    assert.ok(measure.length > 200, 'drawnTextExtent is found');
    assert.match(measure, /getScreenCTM\(\)/);
    assert.match(measure, /toFigure\.multiply\(m\)/, 'the text box is taken to the root figure\'s user space');
    assert.match(measure, /querySelectorAll<SVGTextContentElement>\('text'\)/, 'only texts are measured: a zoomed track\'s gene arrows spill far past its canvas');
    assert.doesNotMatch(measure, /querySelectorAll\([^)]*(?:rect|path|circle|polygon|line)/, 'no mark widens the sheet');
    assert.doesNotMatch(measure, /\.setAttribute\(|\.removeAttribute\(|\.classList\.|\.style\./, 'reading only: the live figure gets no attribute, class or style');
  });

  it('leaves out what the page does not draw: no display, hidden, opacity 0, a clip path, an unpainted container, a clipping viewport', () => {
    assert.match(measure, /overflowX !== 'visible'\) return null/, 'a figure whose own viewport clips draws nothing outside its box');
    assert.match(measure, /visibility === 'hidden'/);
    assert.match(measure, /style\.display === 'none'/);
    assert.match(measure, /style\.opacity === '0'/);
    assert.match(measure, /style\.clipPath !== 'none'/, 'Track 3\'s bars are clipped to the data area and the export keeps the clip');
    assert.match(measure, /text\.closest\(UNPAINTED_CONTAINERS\)/);
  });

  it('is the one place the sheet width comes from: the PNG export goes through the same builder', () => {
    assert.strictEqual((code.match(/buildPublicationSvgDocument\(svgElement, options\)/g) ?? []).length, 2, 'SVG and PNG');
    assert.strictEqual((code.match(/export function drawnTextExtent\(live: SVGSVGElement\)/g) ?? []).length, 1, 'defined once');
    assert.strictEqual((code.match(/drawn: drawnTextExtent\(svgElement\)/g) ?? []).length, 1, 'called once, by the builder');
  });
});

describe('the frame the figures that follow the screen are exported at (T202)', () => {
  it('is one reference scale: a unit is a CSS px, so a text is its 12.33 units and the file shown at 100 % shows 12.33 px text', () => {
    assert.strictEqual(REFERENCE_PX_PER_UNIT, 1);
    const metrics = svgTextMetrics(REFERENCE_PX_PER_UNIT);
    assert.strictEqual(metrics.fontSize, SVG_TEXT_PX);
    assert.strictEqual(metrics.fontSize, 12.33, 'the size the exports had before the figures followed the screen');
    assert.strictEqual(metrics.unitsPerPx, 1);
    assert.strictEqual(metrics.halo, 3);
    // the live scale of a phone-width window would have made it 45.51 units (the GCF network, T187: 12.33 / 0.2709)
    assert.ok(svgTextMetrics(0.2709).fontSize > 45 && svgTextMetrics(0.2709).fontSize < 46);
  });

  it('is the canvas each figure had before it followed the screen: the track\'s 980 units, the scatter\'s 500 x 280', () => {
    assert.strictEqual(TRACK_REFERENCE_WIDTH, 980);
    assert.strictEqual(TRACK_REFERENCE_WIDTH, CANVAS_MAX_WIDTH, 'the width a card of 980 px or more draws, so the export from a desktop window is what the page showed');
    assert.strictEqual(canvasWidthFor(TRACK_REFERENCE_WIDTH), 980);
    assert.deepStrictEqual(scatterCanvasFor(SCATTER_REFERENCE_WIDTH), { width: 500, height: 280 }, 'the 500 x 280 viewBox the scatter always had');
    assert.strictEqual(SCATTER_ASPECT, 280 / 500);
    assert.ok(SCATTER_REFERENCE_WIDTH <= SCATTER_MAX_WIDTH);
    // the reference canvas is whole units on the layout grid, so its drawing is at scale exactly 1 in a box of that size
    for (const { width, height } of [scatterCanvasFor(SCATTER_REFERENCE_WIDTH)]) {
      assert.ok(Number.isInteger(width) && Number.isInteger(height * 64));
    }
  });

  it('draws the page\'s default view as the reference canvas\'s default view, and a view the person moved as it is', () => {
    const live = { start: 1000, end: 91000 };
    const reference = { start: 400, end: 90400 };
    assert.deepStrictEqual(referenceView({ start: 1000, end: 91000 }, live, reference), reference, 'the default view follows the canvas (its left buffer depends on its width)');
    assert.deepStrictEqual(referenceView({ start: 20000, end: 50000 }, live, reference), { start: 20000, end: 50000 }, 'a zoomed or panned view keeps its bp range');
    assert.deepStrictEqual(referenceView({ start: 1000, end: 50000 }, live, reference), { start: 1000, end: 50000 }, 'one bound is not the default view');
    assert.deepStrictEqual(referenceView({ start: 20000, end: 91000 }, live, reference), { start: 20000, end: 91000 });
    // a view that is the default one at EVERY window gives the same reference view: the export does not depend on the window's standard
    for (const standard of [{ start: 0, end: 80000 }, { start: 300, end: 85000 }, { start: 9000, end: 99000 }]) {
      assert.deepStrictEqual(referenceView({ ...standard }, standard, reference), reference);
    }
    // the answers are copies: the page's state object is never handed to the reference instance
    const view = { start: 5, end: 9 };
    assert.notStrictEqual(referenceView(view, live, reference), view);
    assert.notStrictEqual(referenceView(live, live, reference), reference);
  });

  it('maps bp to canvas x over the view and the canvas width, whichever canvas it is asked for', () => {
    const view = { start: 1000, end: 3000 };
    assert.strictEqual(bpToCanvasX(view, 980, 1000), 0);
    assert.strictEqual(bpToCanvasX(view, 980, 3000), 980);
    assert.strictEqual(bpToCanvasX(view, 980, 2000), 490);
    assert.strictEqual(bpToCanvasX(view, 300, 2000), 150, 'the same view on a narrower canvas');
    assert.strictEqual(bpToCanvasX(view, 980, 0), -490, 'left of the view: outside the canvas, never clamped');
    assert.strictEqual(bpToCanvasX({ start: 5, end: 5 }, 100, 6), 100, 'a view is at least 1 bp long');
    // the same view on two canvases is the same drawing, scaled: x / width does not depend on the width
    for (const bp of [1000, 1234, 2500, 3000, 4100]) {
      assert.ok(Math.abs(bpToCanvasX(view, 980, bp) / 980 - bpToCanvasX(view, 321, bp) / 321) < 1e-12);
    }
  });
});

// ---- T223: the page's interactive scaffolding stays out of the file ----------------------------------------------------------
// Measured on the base (headless Chrome 157, the GCF network of a 2-node tree, the scatter of 9 points, the Track of BGC_007): the file held
// every node's transparent hit circle (`fill="rgba(0, 0, 0, 0)"`, r 12.5), a `tabindex` and `role="button"` on each node, point and gene, an
// `aria-expanded` on each node and the classes `cursor-pointer svg-own-focus-ring`. The rules are pure over a minimal element, so a plain
// object stands in for the SVG element here.

/** A minimal element: tag, attributes in the order given, children. `remove()` takes it out of its parent. */
function el(tagName, attributes = {}, children = []) {
  const attrs = new Map(Object.entries(attributes));
  const node = {
    tagName,
    parent: null,
    children,
    getAttribute: (name) => (attrs.has(name) ? attrs.get(name) : null),
    setAttribute: (name, value) => void attrs.set(name, String(value)),
    removeAttribute: (name) => void attrs.delete(name),
    remove: () => {
      node.parent.children.splice(node.parent.children.indexOf(node), 1);
    },
    attrs: () => Object.fromEntries(attrs),
  };
  for (const child of children) child.parent = node;
  return node;
}
const walkAll = (node, out = []) => {
  out.push(node);
  for (const child of node.children) walkAll(child, out);
  return out;
};

/** The figure of the GCF network as the live page draws it, after the exporter stamped the computed styles: a node with its hit circle. */
function networkFigure() {
  const nodeA = el('g', { role: 'button', tabindex: '0', 'aria-expanded': 'false', 'aria-controls': 'drawer', 'aria-label': 'BGC_001 in family FAM_00010', class: 'cursor-pointer svg-own-focus-ring' }, [
    el('circle', { r: '12.5', fill: 'rgba(0, 0, 0, 0)' }),
    el('circle', { r: '9', fill: 'rgb(59, 130, 246)', stroke: 'rgb(255, 255, 255)' }),
  ]);
  const edge = el('line', { stroke: 'rgb(148, 163, 184)' }, [el('title', {}, [])]);
  const defs = el('defs', {}, [el('clipPath', { id: 'clip' }, [el('rect', { fill: 'rgba(0, 0, 0, 0)', width: '10', height: '10' })])]);
  return el('svg', { viewBox: '0 0 100 100' }, [defs, edge, nodeA]);
}

function strippingBattery(strip, helpers) {
  const wrong = [];
  const check = (name, fn) => {
    try {
      fn();
    } catch (error) {
      wrong.push(`${name}: ${error.message.split('\n')[0]}`);
    }
  };
  check('the node loses its tab stop, button role, disclosure state and interaction classes, and keeps its name', () => {
    const root = networkFigure();
    assert.strictEqual(strip(root), 1);
    const node = root.children[2];
    assert.deepStrictEqual(node.attrs(), { role: 'img', 'aria-label': 'BGC_001 in family FAM_00010' });
    assert.strictEqual(node.children.length, 1, 'the hit circle goes, the painted one stays');
    assert.strictEqual(node.children[0].getAttribute('fill'), 'rgb(59, 130, 246)');
  });
  check('a button with no name loses the role and a name-less element keeps no role', () => {
    const root = el('svg', {}, [el('g', { role: 'button', tabindex: '0' }, [el('circle', { fill: 'red' })]), el('g', { role: 'img', 'aria-label': 'x' }, [el('circle', { fill: 'red' })])]);
    strip(root);
    assert.deepStrictEqual(root.children[0].attrs(), {});
    assert.deepStrictEqual(root.children[1].attrs(), { role: 'img', 'aria-label': 'x' });
  });
  check('the text alternatives stay: a <title> child, an aria-label, and a transparent shape that carries one', () => {
    const labelled = el('circle', { fill: 'rgba(0, 0, 0, 0)', 'aria-label': 'a label' });
    const titled = el('rect', { fill: 'transparent' }, [el('title')]);
    const root = el('svg', {}, [el('g', {}, [el('title'), labelled, titled])]);
    assert.strictEqual(strip(root), 0);
    assert.strictEqual(walkAll(root).length, 6);
  });
  check('only a leaf shape that paints nothing is a hit target', () => {
    const shape = (attrs, children = []) => el('circle', attrs, children);
    assert.strictEqual(helpers.isHitTarget(shape({ fill: 'rgba(0, 0, 0, 0)' })), true);
    assert.strictEqual(helpers.isHitTarget(shape({ fill: 'transparent' })), true);
    assert.strictEqual(helpers.isHitTarget(shape({ fill: 'none' })), true);
    assert.strictEqual(helpers.isHitTarget(shape({ fill: 'rgba(0, 0, 0, 0)', stroke: 'none' })), true);
    assert.strictEqual(helpers.isHitTarget(shape({ fill: 'rgba(0, 0, 0, 0)', stroke: 'rgba(1, 2, 3, 0)' })), true);
    assert.strictEqual(helpers.isHitTarget(shape({ fill: 'rgb(1, 2, 3)', opacity: '0' })), true);
    assert.strictEqual(helpers.isHitTarget(shape({ fill: 'rgba(0, 0, 0, 0.08)' })), false, 'a tint paints');
    assert.strictEqual(helpers.isHitTarget(shape({ fill: 'rgba(0, 0, 0, 0)', stroke: 'rgb(0, 0, 0)' })), false, 'a stroke paints');
    assert.strictEqual(helpers.isHitTarget(shape({ fill: 'rgba(0, 0, 0, 0)', stroke: 'rgb(1, 2, 3)', opacity: '0.5' })), false);
    assert.strictEqual(helpers.isHitTarget(shape({})), false, 'no fill attribute is the default black');
    assert.strictEqual(helpers.isHitTarget(shape({ stroke: 'none' })), false);
    assert.strictEqual(helpers.isHitTarget(shape({ fill: 'rgba(0, 0, 0, 0)', id: 'clip-source' })), false, 'something may refer to it');
    assert.strictEqual(helpers.isHitTarget(shape({ fill: 'rgba(0, 0, 0, 0)' }, [el('title')])), false);
    assert.strictEqual(helpers.isHitTarget(el('text', { fill: 'rgba(0, 0, 0, 0)' })), false, 'a text is never a hit target');
    assert.strictEqual(helpers.isHitTarget(el('g', { fill: 'rgba(0, 0, 0, 0)' })), false);
    assert.strictEqual(helpers.isHitTarget(el('rect', { fill: 'rgba(0, 0, 0, 0)' })), true);
    assert.strictEqual(helpers.isHitTarget(el('path', { fill: 'rgba(0, 0, 0, 0)' })), true);
    assert.strictEqual(helpers.isHitTarget(el('line', { stroke: 'rgb(1, 1, 1)' })), false);
  });
  check('the geometry of a clip path, a mask or a defs is not a hit target', () => {
    const root = networkFigure();
    strip(root);
    const clip = root.children[0].children[0];
    assert.strictEqual(clip.children.length, 1, 'the transparent rect of the clip path stays');
    for (const container of ['mask', 'pattern', 'marker', 'symbol', 'clipPath']) {
      const r = el('svg', {}, [el(container, {}, [el('circle', { fill: 'transparent' })])]);
      assert.strictEqual(strip(r), 0, container);
    }
    assert.strictEqual(strip(el('svg', {}, [el('defs', {}, [el('rect', { fill: 'transparent' })])])), 0, 'a shape directly in defs');
  });
  check('the interaction classes go and the others stay', () => {
    assert.strictEqual(withoutInteractionClasses('cursor-pointer svg-own-focus-ring'), null);
    assert.strictEqual(withoutInteractionClasses('fill-slate-500 cursor-pointer'), 'fill-slate-500');
    assert.strictEqual(withoutInteractionClasses('origin-center [transform-box:fill-box] hover:scale-[1.3] focus-visible:scale-[1.3] transition-transform duration-150 motion-reduce:transition-none svg-own-focus-ring cursor-pointer'), null);
    assert.strictEqual(withoutInteractionClasses('group font-mono'), 'font-mono');
    assert.strictEqual(withoutInteractionClasses('group-focus-visible:opacity-100 stroke-cyan-700'), 'stroke-cyan-700');
    assert.strictEqual(withoutInteractionClasses(null), null);
    assert.strictEqual(withoutInteractionClasses(''), null);
    for (const kept of ['font-mono', 'fill-rose-700', 'dark:fill-rose-400', 'stroke-focus', 'select-none', 'origin']) assert.strictEqual(helpers.isInteractionClass(kept), false, kept);
    for (const gone of ['cursor-pointer', 'cursor-grab', 'transition', 'transition-transform', 'duration-150', 'ease-in', 'origin-center', 'hover:fill-red-500', 'focus:outline-none', 'focus-visible:ring-2', 'active:scale-95', 'group', 'group-hover:x', 'motion-reduce:x', 'svg-own-focus-ring', '[transform-box:fill-box]']) assert.strictEqual(helpers.isInteractionClass(gone), true, gone);
    const root = el('svg', {}, [el('g', { class: 'font-mono cursor-pointer' }), el('g', { class: 'cursor-pointer' }), el('g', { class: 'font-mono' })]);
    strip(root);
    assert.deepStrictEqual(root.children.map((c) => c.getAttribute('class')), ['font-mono', null, 'font-mono']);
  });
  check('a nested hit target is found, every one is counted, and the figure keeps its painted shapes in order', () => {
    const root = el('svg', {}, [
      el('g', {}, [el('circle', { fill: 'transparent' }), el('circle', { fill: 'transparent' }), el('g', {}, [el('circle', { fill: 'transparent' }), el('rect', { fill: 'rgb(1, 2, 3)' })])]),
      el('circle', { fill: 'rgba(0, 0, 0, 0)' }),
    ]);
    assert.strictEqual(strip(root), 4);
    assert.deepStrictEqual(walkAll(root).map((n) => n.tagName), ['svg', 'g', 'g', 'rect']);
  });
  check('the root keeps its own attributes but the interaction ones, and is never removed', () => {
    const root = el('svg', { viewBox: '0 0 1 1', tabindex: '0', role: 'button', class: 'w-full overflow-visible' });
    assert.strictEqual(strip(root), 0);
    assert.deepStrictEqual(root.attrs(), { viewBox: '0 0 1 1', class: 'w-full overflow-visible' });
  });
  check('aria-pressed, aria-haspopup and tabindex -1 go too; aria-hidden and aria-label stay', () => {
    const root = el('svg', {}, [el('g', { 'aria-pressed': 'true', 'aria-haspopup': 'dialog', tabindex: '-1', 'aria-hidden': 'true', 'aria-label': 'n' })]);
    strip(root);
    assert.deepStrictEqual(root.children[0].attrs(), { 'aria-hidden': 'true', 'aria-label': 'n' });
  });
  return wrong;
}

describe('the sheet is rasterised with exact glyph outlines, so the PNG of one sheet is one file (T224)', () => {
  // T224: the PNG draws the sheet through an <img> at 4x. Measured in headless Chrome 157 (fresh processes started in parallel beside two CPU
  // burners, each making its FIRST PNG export of the Track and of the scatter): without `text-rendering="geometricPrecision"` on the sheet
  // 3 of 9 Track PNGs and 2 of 6 scatter PNGs were a second file whose only difference was the title's glyph spacing (rows 165 to 248 of the
  // 4x image, 1,410 and 4,659 pixels, largest channel difference 85 and 92); with it, 21 of 21 PNGs of each figure were one file.
  const code = src('utils/exportUtils.ts');
  const body = code.slice(code.indexOf('export function buildPublicationSvgDocument('), code.indexOf('// 5. '));

  it('puts text-rendering="geometricPrecision" on the root of the sheet, once, for the SVG and the PNG alike', () => {
    assert.strictEqual((body.match(/doc\.setAttribute\('text-rendering', 'geometricPrecision'\);/g) ?? []).length, 1);
    assert.match(body, /doc\.setAttribute\('viewBox', `0 0 \$\{totalWidth\} \$\{totalHeight\}`\);\s*(?:\/\/[^\n]*\n\s*)*doc\.setAttribute\('text-rendering', 'geometricPrecision'\);/);
    assert.match(code, /serializeSheet\(publicationDoc\)/);
    // a text of the sheet never turns it off for itself
    assert.doesNotMatch(code, /setAttribute\('text-rendering', '(?:optimizeSpeed|optimizeLegibility|auto)'\)/);
  });

  it('flags a sheet without the attribute or with another value (the scan itself)', () => {
    const has = (text) => /doc\.setAttribute\('text-rendering', 'geometricPrecision'\);/.test(text);
    assert.strictEqual(has(body), true);
    assert.strictEqual(has(body.replace("'geometricPrecision'", "'optimizeLegibility'")), false);
    assert.strictEqual(has(body.replace("doc.setAttribute('text-rendering', 'geometricPrecision');", '')), false);
  });
});

describe('the exporter strips the page\'s tab stops, button roles, hit circles and interaction classes from the clone (T223)', () => {
  it('does so on the clone, keeping the text alternatives and the painted figure', () => {
    assert.deepStrictEqual(strippingBattery(stripInteractiveScaffolding, { isHitTarget, isInteractionClass, withoutInteractionClasses }), []);
  });

  it('is applied once, to the clone, after its styles are stamped and its on-shape marks are made, and never to the live figure', () => {
    const code = src('utils/exportUtils.ts');
    const clone = code.slice(code.indexOf('function lightThemeClone('), code.indexOf('// 3. Copy SVG <defs>'));
    assert.match(clone, /withLightTheme\(\(\) => \{\s*inlineComputedStyles\(live, copy\);\s*markTextsOnShapes\(live, copy\);\s*\}\);\s*(?:\/\/[^\n]*\n\s*)*stripInteractiveScaffolding\(copy\);\s*return copy;/);
    assert.strictEqual((code.match(/stripInteractiveScaffolding\(/g) ?? []).length, 1, 'one call, in lightThemeClone: every figure goes through it');
    assert.doesNotMatch(code, /stripInteractiveScaffolding\((?:live|svgElement)\)/);
  });
});

describe('The battery can fail: mutated copies of the scaffolding rules disagree with it (T223)', () => {
  const source = src('utils/exportSheet.ts');
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'funsuite-export-sheet-'));
  after(() => fs.rmSync(dir, { recursive: true, force: true }));
  let n = 0;
  const load = async (from, to) => {
    assert.ok(source.includes(from), `mutation anchor missing: ${from} (utils/exportSheet.ts no longer has this shape)`);
    const file = path.join(dir, `mutant-${n++}.ts`);
    // the module's sibling import is reached by file URL
    fs.writeFileSync(file, source.replace(from, to).replace("from './colorScales.ts'", `from '${pathToFileURL(path.join(here, '..', 'utils', 'colorScales.ts')).href}'`));
    return import(pathToFileURL(file).href);
  };
  const MUTANTS = [
    ['the tab stop stays', "['tabindex', 'aria-expanded'", "['aria-expanded'"],
    ['the disclosure state stays', "'aria-expanded', 'aria-controls'", "'aria-controls'"],
    ['the disclosure target stays', "'aria-controls', 'aria-haspopup'", "'aria-haspopup'"],
    ['the popup state stays', "'aria-haspopup', 'aria-pressed'", "'aria-pressed'"],
    ['the toggle state stays', ", 'aria-pressed'];", '];'],
    ['a named button keeps its role', "if (element.getAttribute('aria-label') !== null) element.setAttribute('role', 'img');", "if (element.getAttribute('aria-label') !== null) element.setAttribute('role', 'button');"],
    ['a button loses its name', "if (element.getAttribute('aria-label') !== null) element.setAttribute('role', 'img');\n      else element.removeAttribute('role');", "element.removeAttribute('role');\n      element.removeAttribute('aria-label');"],
    ['a button with no name keeps the role', "else element.removeAttribute('role');", ''],
    ['the interaction classes stay', 'if (kept === null) element.removeAttribute', 'if (false) element.removeAttribute'],
    ['every class goes', "const kept = withoutInteractionClasses(classes);", "const kept = null as string | null;"],
    ['the cursor class stays', '/^(?:cursor-|transition', '/^(?:transition'],
    ['the focus ring class stays', "token === 'svg-own-focus-ring' ||", ''],
    ['the hover variant stays', '|hover:|', '|'],
    ['the transform box stays', "token.startsWith('[transform-box:')", 'false'],
    ['a font class goes', "token === 'group' ||", "token === 'group' || token === 'font-mono' ||"],
    ['a text is a hit target', "const SHAPE_TAGS = new Set(['circle',", "const SHAPE_TAGS = new Set(['text', 'circle',"],
    ['a group is a hit target', "const SHAPE_TAGS = new Set(['circle',", "const SHAPE_TAGS = new Set(['g', 'circle',"],
    ['a shape with a title is a hit target', 'element.children.length > 0 || element.getAttribute', 'element.getAttribute'],
    ['a labelled shape is a hit target', "|| element.getAttribute('aria-label') !== null", ''],
    ['a shape with an id is a hit target', "|| element.getAttribute('id') !== null", ''],
    ['a shape with no fill is a hit target', "if (fill === null || !paintsNothing(fill)) return false;", "if (fill !== null && !paintsNothing(fill)) return false;"],
    ['a tint is a hit target', 'colour !== null && colour.a === 0', 'colour !== null && colour.a < 0.5'],
    ['a stroked shape is a hit target', 'return stroke === null || paintsNothing(stroke);', 'return true;'],
    ['a stroke of none paints', "return stroke === null || paintsNothing(stroke);", "return stroke === null;"],
    ['an opacity of zero is ignored', "if (opacity !== null && Number.parseFloat(opacity) === 0) return true;", ''],
    ['an opacity of half is invisible', "Number.parseFloat(opacity) === 0) return true;", "Number.parseFloat(opacity) < 1) return true;"],
    ['the geometry of a clip path is stripped', "const inside = inGeometry || GEOMETRY_CONTAINERS.has(element.tagName.toLowerCase());", 'const inside = false;'],
    ['the geometry of defs is stripped', "new Set(['defs', 'clippath', 'mask', 'pattern', 'marker', 'symbol'])", "new Set(['clippath', 'mask', 'pattern', 'marker', 'symbol'])"],
    ['the geometry of a mask is stripped', "'clippath', 'mask', 'pattern'", "'clippath', 'pattern'"],
    ['a nested hit target is missed', 'else visit(child, inside);', 'else if (child.children.length === 0) {} else visit(child, inside);'],
    ['the hit targets are not removed', 'hit.remove();\n      removed += 1;', 'removed += 1;'],
    ['the count is wrong', 'hit.remove();\n      removed += 1;', 'hit.remove();'],
    ['only the first hit target goes', 'for (const hit of hits) {', 'for (const hit of hits.slice(0, 1)) {'],
    ['the root is stripped of its role only', 'visit(root, false);', 'for (const child of Array.from(root.children)) visit(child, false);'],
  ];
  for (const [name, from, to] of MUTANTS) {
    it(`fails when ${name}`, async () => {
      const mutant = await load(from, to);
      let noticed;
      try {
        noticed = strippingBattery(mutant.stripInteractiveScaffolding, mutant).length > 0;
      } catch {
        noticed = true;
      }
      assert.ok(noticed, `the battery did not notice: ${name}`);
    });
  }
});
