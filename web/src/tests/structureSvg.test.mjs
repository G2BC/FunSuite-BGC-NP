// T245: antiSMASH's core structure of each hint is drawn by PIKAChU in Step 2 and shown in the hint block at its own size, its smallest
// text at the 12.33 px floor of AGENTS.md (`drawingBox` of `utils/structureSvg.ts`). These are its oracles, checked on the drawings
// Step 2 wrote for the demo (PIKAChU 1.1.6 `svg_from_smiles`: atom labels 8 units, subscripts 6, a `viewBox` wider than `width`),
// and mutants of the module.
import { after, describe, it } from 'node:test';
import assert from 'node:assert';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

import { drawingBox, withoutAtomLinks } from '../utils/structureSvg.ts';
import { SVG_TEXT_PX } from '../utils/svgText.ts';

const here = path.dirname(fileURLToPath(import.meta.url));

// The whole drawing of the demo's BGC_009 (`structures/hints/BGC_009_NC_007199.1_hint_1.svg`, `C([*])C(-O)`), and the root and font sizes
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

describe('a drawing of antiSMASH\'s core structure is shown at its own size, its smallest text at 12.33 px (T245)', () => {
  it('sizes the real drawings and the odd ones', () => {
    assert.deepStrictEqual(battery(drawingBox), []);
  });

  it('turns no link of a PIKAChU drawing into anything: there is none, and the drawing is unchanged', () => {
    assert.doesNotMatch(BGC_009, /<a\b/);
    assert.strictEqual(withoutAtomLinks(BGC_009), BGC_009);
    assert.strictEqual((BGC_009.match(/>\*<\/tspan>/g) ?? []).length, 1, 'the wildcard atom is drawn as a * label');
  });
});

describe('the battery can fail: mutated copies of utils/structureSvg.ts disagree with it (T245)', () => {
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
  ];
  for (const [name, from, to] of MUTANTS) {
    it(`fails when ${name}`, async () => {
      assert.ok(source.includes(from), `mutation anchor missing: ${from}`);
      const file = path.join(dir, `mutant-${n++}.ts`);
      fs.writeFileSync(file, source.replace("from './svgText.ts'", `from '${svgText}'`).replace(from, to));
      const mutant = await import(pathToFileURL(file).href);
      let noticed;
      try {
        noticed = battery(mutant.drawingBox).length > 0;
      } catch {
        noticed = true;
      }
      assert.ok(noticed, `the battery did not notice: ${name}`);
    });
  }
});
