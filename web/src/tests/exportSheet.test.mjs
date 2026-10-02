// T165: the pure half of the figure exporter. The export sheet is white whatever the theme of the page it is taken
// from, so a text that a dark page draws light (`dark:fill-slate-200`) must not reach the file light. The browser half
// (capturing the figure's styles in the light theme) is checked by rendering; here the colours the exporter writes,
// the string pass over the serialized file and the header's line breaks are checked without a browser. The fixture
// colours are the real `dark:fill-*` tokens of the figures that mount an ExportButton, read from their sources.
import { describe, it } from 'node:test';
import assert from 'node:assert';
import fs from 'node:fs';
import path from 'node:path';
import { createRequire } from 'node:module';
import { fileURLToPath, pathToFileURL } from 'node:url';

import {
  HEADER_GAP,
  ON_SHAPE_ATTRIBUTE,
  contrastOnSheet,
  isTintedSurface,
  layoutHeader,
  legibleOnSheet,
  legibleTextOnSheet,
  minimumContrast,
  onSheet,
  parseCssColor,
  wrapText,
} from '../utils/exportSheet.ts';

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
    assert.ok(exportables.length >= 9, `ExportButton users: ${exportables.map((f) => path.basename(f)).join(', ')}`);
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
