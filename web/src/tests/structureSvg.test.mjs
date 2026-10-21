// T245: antiSMASH's core structure of each hint is drawn by PIKAChU in the Chemical Structure step and shown in the hint block at its own size, its smallest
// text at the 12.33 px floor of AGENTS.md (`drawingBox` of `utils/structureSvg.ts`). These are its oracles, checked on the drawings
// The Chemical Structure step wrote for the demo (PIKAChU 1.1.6 `svg_from_smiles`: atom labels 8 units, subscripts 6, a `viewBox` wider than `width`),
// and mutants of the module.
// T246: every structure drawing is shown as an <img> whose `src` is `structureImageSrc(markup)` (an SVG image runs no script), RAIChU's
// in the box the injected <svg> had (`naturalSize`). Their oracles and mutants are here too; the wiring is pinned by frontendGuidelines.
import { after, describe, it } from 'node:test';
import assert from 'node:assert';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

import { drawingBox, naturalSize, STRUCTURE_IMAGE_PREFIX, structureImageSrc } from '../utils/structureSvg.ts';
import { SVG_TEXT_PX } from '../utils/svgText.ts';

const here = path.dirname(fileURLToPath(import.meta.url));

// The whole drawing of the demo's BGC_009 (`chemical_structure/hints/BGC_009_NC_007199.1_hint_1.svg`, `C([*])C(-O)`), and the root and font sizes
// of two others: BGC_007 (a whole tetrapeptide) and BGC_008 (a fragment with an NH2 subscript), as PIKAChU wrote them.
const BGC_009 = "<svg width=\"68\" height=\"98\" viewBox=\"8 1 76 99\" xmlns=\"http://www.w3.org/2000/svg\"><g id=\"unlabeled\">\n<g id=\"atom_C_0\">\n<line x1=\"38.0\" y1=\"56.0\" x2=\"42.0\" y2=\"62.5\" stroke-width=\"1\" stroke=\"black\"/>\n<line x1=\"38.0\" y1=\"56.0\" x2=\"41.5\" y2=\"49.5\" stroke-width=\"1\" stroke=\"black\"/>\n</g>\n<g id=\"atom_*_1\">\n<line x1=\"44.0\" y1=\"65.75\" x2=\"42.0\" y2=\"62.5\" stroke-width=\"1\" stroke=\"black\"/>\n<g id=\"atom_*_1_text\">\n<text x=\"46\" y=\"69\" text-anchor=\"middle\" font-family=\"verdana\" fill=\"black\" font-size=\"8\"><tspan y=\"69\" dy=\"0.35em\">*</tspan></text>\n</g>\n</g>\n<g id=\"atom_C_2\">\n<line x1=\"45.0\" y1=\"43.0\" x2=\"41.5\" y2=\"49.5\" stroke-width=\"1\" stroke=\"black\"/>\n<line x1=\"45.0\" y1=\"43.0\" x2=\"41.5\" y2=\"37.0\" stroke-width=\"1\" stroke=\"black\"/>\n</g>\n<g id=\"atom_O_3\">\n<line x1=\"39.75\" y1=\"34.0\" x2=\"41.5\" y2=\"37.0\" stroke-width=\"1\" stroke=\"black\"/>\n<g id=\"atom_O_3_text\">\n<text x=\"38\" y=\"31\" text-anchor=\"middle\" font-family=\"verdana\" fill=\"black\" font-size=\"8\"><tspan y=\"31\" dy=\"0.35em\">O</tspan></text>\n<text x=\"32.0\" y=\"31.0\" text-anchor=\"middle\" font-family=\"verdana\" fill=\"black\" font-size=\"8\"><tspan y=\"31.0\" dy=\"0.35em\">H</tspan></text>\n</g>\n</g>\n</g>\n</svg>";
const withRoot = (root, sizes) => `${root}<g>${sizes.map((s) => `<text x="1" y="1" font-size="${s}"><tspan>N</tspan></text>`).join('')}</g></svg>`;
const BGC_007 = withRoot('<svg width="112" height="258" viewBox="1 1 113 259" xmlns="http://www.w3.org/2000/svg">', [8, 8, 6]);
const BGC_008 = withRoot('<svg width="143" height="219" viewBox="1 1 144 220" xmlns="http://www.w3.org/2000/svg">', [8, 6, 8]);

/** The px the smallest text of `svg` is drawn at, in the box, with SVG's default `preserveAspectRatio` (meet: the smaller of the two scales). */
function smallestTextPx(svg, box) {
  const vb = svg.match(/viewBox="([^"]*)"/)[1].split(/\s+/).map(Number);
  const sizes = [...svg.matchAll(/font-size="([\d.]+)"/g)].map((m) => Number(m[1]));
  return Math.min(...sizes) * Math.min(box.width / vb[2], box.height / vb[3]);
}

function battery(box) {
  const fail = [];
  const check = (name, ok, detail = '') => { if (!ok) fail.push(`${name}${detail ? `: ${detail}` : ''}`); };
  for (const [name, svg, smallest] of [['BGC_009', BGC_009, 8], ['BGC_007', BGC_007, 6], ['BGC_008', BGC_008, 6]]) {
    const b = box(svg);
    check(`${name} has a box`, b !== null);
    if (!b) continue;
    check(`${name} scale`, Math.abs(b.scale - SVG_TEXT_PX / smallest) < 1e-9, JSON.stringify(b));
    const px = smallestTextPx(svg, b);
    check(`${name} smallest text at the floor`, px >= SVG_TEXT_PX - 1e-9 && px < SVG_TEXT_PX + 0.01, `${px}`);
  }
  // the numbers of the real drawing: 76 x 99 units at 1.54125 (8-unit labels), rounded up to the hundredth
  const real = box(BGC_009);
  check('BGC_009 box', real && real.width === 117.14 && real.height === 152.59, JSON.stringify(real));
  // a drawing whose text is already at or above the floor is never shrunk, nor grown
  check('large text: 1:1', JSON.stringify(box(withRoot('<svg viewBox="0 0 50 40">', [14]))) === JSON.stringify({ width: 50, height: 40, scale: 1 }));
  check('no text: 1:1', JSON.stringify(box('<svg viewBox="0 0 50 40"><line x1="0"/></svg>')) === JSON.stringify({ width: 50, height: 40, scale: 1 }));
  // no viewBox: the width and height attributes (pt read as numbers, as the browser would size the box)
  check('no viewBox', JSON.stringify(box(withRoot('<svg width="20" height="10">', [6.165]))) === JSON.stringify({ width: 40, height: 20, scale: 2 }));
  check('a broken viewBox falls back to the attributes', JSON.stringify(box(withRoot('<svg width="20pt" height="10pt" viewBox="0 0 x 4">', [12.33]))) === JSON.stringify({ width: 20, height: 10, scale: 1 }));
  // nothing to size
  for (const odd of ['', '<g/>', '<svg/>', '<svg viewBox="0 0 0 10"/>', '<svg width="0" height="5"/>']) check(`no box for ${JSON.stringify(odd)}`, box(odd) === null, JSON.stringify(box(odd)));
  // the attribute is read on the root only, and font-size only as an attribute
  check('a nested svg is not the root', JSON.stringify(box('<svg viewBox="0 0 10 10"><svg viewBox="0 0 99 99"/></svg>')) === JSON.stringify({ width: 10, height: 10, scale: 1 }));
  return fail;
}

// The root of RAIChU's matplotlib drawing of the demo's BGC_008 and the characters of its body that an unencoded URL would mangle.
const RAICHU_ROOT = '<svg xmlns:xlink="http://www.w3.org/1999/xlink" width="255.580759pt" height="275.33162pt" viewBox="0 0 255.580759 275.33162" xmlns="http://www.w3.org/2000/svg" version="1.1">';
const RAICHU_LIKE = [
  '<?xml version="1.0" encoding="utf-8" standalone="no"?>\n<!DOCTYPE svg PUBLIC "-//W3C//DTD SVG 1.1//EN"\n  "http://www.w3.org/Graphics/SVG/1.1/DTD/svg11.dtd">\n',
  RAICHU_ROOT,
  '<defs><style type="text/css">*{stroke-linejoin: round; stroke-linecap: butt}</style></defs>',
  '<path d="M 0 275.33162 L 255.580759 0 z" style="fill: #ffffff"/><g clip-path="url(#p17a9aebb41)">',
  '<a xlink:href="N_7" target="_blank"><use xlink:href="#DejaVuSans-31" transform="scale(0.1)"/></a></g></svg>',
].join('');

/** The checks of `structureImageSrc`: an SVG image whose markup decodes back to the drawing, with nothing left that a URL reads. */
function imageBattery(src) {
  const fail = [];
  const check = (name, ok, detail = '') => { if (!ok) fail.push(`${name}${detail ? `: ${detail}` : ''}`); };
  const hostile = '<svg xmlns="http://www.w3.org/2000/svg"><image href="x" onerror="window.__probe = 1"/><script>alert(1)</script></svg>';
  const odd = '<svg viewBox="0 0 1 1">\n\t<text>100% Ala·Trp é ✓ &amp; \'quoted\' "double" ? ; / : @ = + $ , [ ] { } | \\ ^ `</text></svg>';
  for (const [name, svg] of [['BGC_009', BGC_009], ['RAIChU-like', RAICHU_LIKE], ['hostile', hostile], ['odd characters', odd], ['empty', '']]) {
    let url;
    try {
      url = src(svg);
    } catch (e) {
      check(`${name} throws`, false, String(e));
      continue;
    }
    check(`${name}: an SVG image with the charset`, typeof url === 'string' && url.startsWith(STRUCTURE_IMAGE_PREFIX) && STRUCTURE_IMAGE_PREFIX === 'data:image/svg+xml;charset=utf-8,', String(url).slice(0, 40));
    const body = String(url).slice(STRUCTURE_IMAGE_PREFIX.length);
    let decoded = null;
    try {
      decoded = decodeURIComponent(body);
    } catch {}
    check(`${name}: decodes back to the drawing, byte for byte`, decoded === svg);
    check(`${name}: only unreserved characters and escapes after the comma`, /^(?:[A-Za-z0-9\-_.!~*'()]|%[0-9A-F]{2})*$/.test(body));
    let parsed = null;
    try {
      parsed = new URL(url);
    } catch {}
    check(`${name}: a URL with no fragment to cut the file at`, parsed !== null && parsed.hash === '' && parsed.protocol === 'data:');
  }
  check('the empty drawing is the prefix alone', src('') === STRUCTURE_IMAGE_PREFIX);
  return fail;
}

/** The checks of `naturalSize`: the root's absolute width and height in CSS px, or null. */
function naturalBattery(size) {
  const fail = [];
  const check = (name, ok, detail = '') => { if (!ok) fail.push(`${name}${detail ? `: ${detail}` : ''}`); };
  const near = (got, w, h) => got !== null && Math.abs(got.width - w) < 1e-6 && Math.abs(got.height - h) < 1e-6;
  const root = (w, h) => `<svg${w === null ? '' : ` width="${w}"`}${h === null ? '' : ` height="${h}"`} viewBox="0 0 10 10"><svg width="999" height="999"/></svg>`;
  // RAIChU's root: 255.580759 pt x 275.33162 pt, which the page laid out at 340.8 x 367.1 CSS px (measured, base and branch)
  check('RAIChU pt', near(size(RAICHU_LIKE), 255.580759 * 4 / 3, 275.33162 * 4 / 3), JSON.stringify(size(RAICHU_LIKE)));
  check('PIKAChU unitless', near(size(BGC_009), 68, 98), JSON.stringify(size(BGC_009)));
  for (const [w, px] of [['10px', 10], ['1in', 96], ['2.54cm', 96], ['25.4mm', 96], ['6pc', 96], ['101.6q', 96], ['101.6Q', 96], ['72PT', 96], ['1e2', 100], ['.5', 0.5]]) {
    check(`unit ${w}`, near(size(root(w, w)), px, px), JSON.stringify(size(root(w, w))));
  }
  for (const [w, h] of [['100%', '10'], ['10', '2em'], ['auto', '10'], [null, '10'], ['10', null], ['0', '10'], ['10', '-5'], ['', '10'], ['10 px', '10'], ['1vw', '10']]) {
    check(`no size for ${w} x ${h}`, size(root(w, h)) === null, JSON.stringify(size(root(w, h))));
  }
  for (const odd of ['', '<g width="10" height="10"/>', '<svg/>']) check(`no size for ${JSON.stringify(odd)}`, size(odd) === null);
  check('the root only, not a nested <svg>', near(size('<svg width="4" height="3"><svg width="99" height="99"/></svg>'), 4, 3));
  return fail;
}

describe('a drawing of antiSMASH\'s core structure is shown at its own size, its smallest text at 12.33 px (T245)', () => {
  it('sizes the real drawings and the odd ones', () => {
    assert.deepStrictEqual(battery(drawingBox), []);
  });

});

describe('a structure drawing is an image, in the box the injected <svg> had (T246)', () => {
  it('makes an SVG image whose markup decodes back to the drawing, with no fragment that cuts it', () => {
    assert.deepStrictEqual(imageBattery(structureImageSrc), []);
  });

  it('reads the drawing\'s own size from its root, in CSS px, or nothing', () => {
    assert.deepStrictEqual(naturalBattery(naturalSize), []);
  });

  it('keeps the wildcard atom of a PIKAChU drawing, which is a * label', () => {
    assert.strictEqual((BGC_009.match(/>\*<\/tspan>/g) ?? []).length, 1);
    assert.strictEqual(decodeURIComponent(structureImageSrc(BGC_009).slice(STRUCTURE_IMAGE_PREFIX.length)), BGC_009);
  });
});

describe('the batteries can fail: mutated copies of utils/structureSvg.ts disagree with them (T245, T246)', () => {
  const source = fs.readFileSync(path.join(here, '..', 'utils', 'structureSvg.ts'), 'utf-8');
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'funsuite-structuresvg-'));
  after(() => fs.rmSync(dir, { recursive: true, force: true }));
  const svgText = pathToFileURL(path.join(here, '..', 'utils', 'svgText.ts')).href;
  let n = 0;
  const MUTANTS = [
    ['the viewBox is ignored', "viewBox.length === 4 && viewBox.every(Number.isFinite)", 'false'],
    ['the largest text is scaled to the floor', 'SVG_TEXT_PX / Math.min(...sizes)', 'SVG_TEXT_PX / Math.max(...sizes)'],
    ['a large text is shrunk', 'Math.max(1, SVG_TEXT_PX / Math.min(...sizes))', 'SVG_TEXT_PX / Math.min(...sizes)'],
    ['the box is rounded down', 'Math.ceil(value * scale * 100) / 100', 'Math.floor(value * scale * 100) / 100'],
    ['the box is not scaled', 'Math.ceil(value * scale * 100) / 100', 'Math.ceil(value * 100) / 100'],
    ['no size is a 0 box', 'if (!(width > 0 && height > 0)) return null;', ''],
    ['a font size in a style counts as none', "/\\sfont-size=\"([0-9]*\\.?[0-9]+)\"/g", "/\\sfont-weight=\"([0-9]*\\.?[0-9]+)\"/g"],
    // T246: the image
    ['the markup is encoded with encodeURI (a # is left)', 'STRUCTURE_IMAGE_PREFIX + encodeURIComponent(svg)', 'STRUCTURE_IMAGE_PREFIX + encodeURI(svg)'],
    ['the markup is not encoded', 'STRUCTURE_IMAGE_PREFIX + encodeURIComponent(svg)', 'STRUCTURE_IMAGE_PREFIX + svg'],
    ['the markup is escaped with escape()', 'STRUCTURE_IMAGE_PREFIX + encodeURIComponent(svg)', 'STRUCTURE_IMAGE_PREFIX + escape(svg)'],
    ['the image is an HTML document', "'data:image/svg+xml;charset=utf-8,'", "'data:text/html;charset=utf-8,'"],
    ['the charset is left out', "'data:image/svg+xml;charset=utf-8,'", "'data:image/svg+xml,'"],
    // T246: the natural size
    ['a point is a px', 'pt: 96 / 72,', 'pt: 1,'],
    ['an unknown unit is a px', 'const px = Number(match[1]) * (perUnit ?? NaN);', 'const px = Number(match[1]) * (perUnit ?? 1);'],
    ['a zero size is a size', 'return px > 0 && Number.isFinite(px) ? px : null;', 'return Number.isFinite(px) ? px : null;'],
    ['a missing height is no reason for null', 'return width !== null && height !== null ? { width, height } : null;', 'return width !== null ? { width, height: height ?? 0 } : null;'],
    ['the width is read for the height', "const height = absoluteLength(rootAttribute(root[0], 'height'));", "const height = absoluteLength(rootAttribute(root[0], 'width'));"],
    ['a nested <svg> is read', "const root = svg.match(/<svg\\b[^>]*>/);\n  if (!root) return null;\n  const width = absoluteLength", "const root = [...svg.matchAll(/<svg\\b[^>]*>/g)].pop();\n  if (!root) return null;\n  const width = absoluteLength"],
  ];
  for (const [name, from, to] of MUTANTS) {
    it(`fails when ${name}`, async () => {
      assert.ok(source.includes(from), `mutation anchor missing: ${from}`);
      const file = path.join(dir, `mutant-${n++}.ts`);
      fs.writeFileSync(file, source.replace("from './svgText.ts'", `from '${svgText}'`).replace(from, to));
      const mutant = await import(pathToFileURL(file).href);
      let noticed;
      try {
        noticed = battery(mutant.drawingBox).length + imageBattery(mutant.structureImageSrc).length + naturalBattery(mutant.naturalSize).length > 0;
      } catch {
        noticed = true;
      }
      assert.ok(noticed, `the battery did not notice: ${name}`);
    });
  }
});
