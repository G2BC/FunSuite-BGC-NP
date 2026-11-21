import { describe, it } from 'node:test';
import assert from 'node:assert';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

import * as colours from '../utils/colorScales.ts';
import { ANNOTATION_ROLES } from '../utils/annotationRecord.ts';

// T827 (the user's decision of 2026-11-21): the twenty role fills of `ANNOTATION_ROLE_COLORS` are told apart by colour, not by a hair of it. The distance is CIEDE2000 (CIE 2001, Sharma, Wu and Dalal's
// formulation), computed here from the rendered sRGB fills (D65), never from a hex string; the helper is written out in this test, and checked first against the 34 pairs of Sharma, Wu and Dalal's published
// test data, so a slip in the formula cannot let a bad palette through.
//
// What the palette must hold, per role (a mutant of each is run below):
//   - every two fills are at least MIN_DELTA_E apart (the palette's nearest pair is about 16.3; the pairs that sat close before, 8.9 to 12.9, were stress resistance with regulation, meiotic drive with transport, DNA and
//     chromatin with tailoring, other cellular with unknown conserved, and signaling with transport at 15.7);
//   - the ink `readableTextColor` gives holds 4.5:1 on the fill (the chip's words);
//   - the swatch outline holds 3:1 in both themes: the darker `border` against white, slate-50 and slate-100 in the light theme (5:1 in fact), and the fill against dark-950, dark-900 and dark-800 in the dark one,
//     where the darker outline cannot (the mark is the fill there, as `RoleSwatch` draws it);
//   - the outline is darker than the fill, so it reads as an edge.

const MIN_DELTA_E = 16;
const here = path.dirname(fileURLToPath(import.meta.url));
const config = fs.readFileSync(path.join(here, '..', '..', 'tailwind.config.js'), 'utf-8');
const darkSurface = (n) => /** @type {RegExpExecArray} */ (new RegExp(`${n}: '(#[0-9a-fA-F]{6})'`).exec(config))[1].toLowerCase();
const LIGHT_SURFACES = ['#ffffff', '#f8fafc', '#f1f5f9'];
const DARK_SURFACES = [darkSurface(950), darkSurface(900), darkSurface(800)];

const rgbOf = (hex) => [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16));
const linear = (v) => {
  const c = v / 255;
  return c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4;
};
/** CIE L*a*b* (D65 white) of an `#rrggbb` colour. */
function lab(hex) {
  const [r, g, b] = rgbOf(hex).map(linear);
  const x = (0.4124564 * r + 0.3575761 * g + 0.1804375 * b) / 0.95047;
  const y = 0.2126729 * r + 0.7151522 * g + 0.072175 * b;
  const z = (0.0193339 * r + 0.119192 * g + 0.9503041 * b) / 1.08883;
  const f = (t) => (t > 216 / 24389 ? Math.cbrt(t) : (24389 / 27 * t + 16) / 116);
  return [116 * f(y) - 16, 500 * (f(x) - f(y)), 200 * (f(y) - f(z))];
}
const deg = (rad) => (rad * 180) / Math.PI;
const rad = (d) => (d * Math.PI) / 180;

/** CIEDE2000 between two L*a*b* triples (Sharma, Wu and Dalal 2005, equations 1 to 22 of their paper). */
function ciede2000([L1, a1, b1], [L2, a2, b2]) {
  const C1 = Math.hypot(a1, b1);
  const C2 = Math.hypot(a2, b2);
  const Cbar = (C1 + C2) / 2;
  const G = 0.5 * (1 - Math.sqrt(Cbar ** 7 / (Cbar ** 7 + 25 ** 7)));
  const a1p = (1 + G) * a1;
  const a2p = (1 + G) * a2;
  const C1p = Math.hypot(a1p, b1);
  const C2p = Math.hypot(a2p, b2);
  const hue = (b, a) => (b === 0 && a === 0 ? 0 : (deg(Math.atan2(b, a)) + 360) % 360);
  const h1p = hue(b1, a1p);
  const h2p = hue(b2, a2p);
  const dLp = L2 - L1;
  const dCp = C2p - C1p;
  let dhp = 0;
  if (C1p * C2p !== 0) {
    dhp = h2p - h1p;
    if (dhp > 180) dhp -= 360;
    else if (dhp < -180) dhp += 360;
  }
  const dHp = 2 * Math.sqrt(C1p * C2p) * Math.sin(rad(dhp / 2));
  const Lbp = (L1 + L2) / 2;
  const Cbp = (C1p + C2p) / 2;
  let hbp = h1p + h2p;
  if (C1p * C2p !== 0) {
    if (Math.abs(h1p - h2p) <= 180) hbp /= 2;
    else hbp = hbp < 360 ? (hbp + 360) / 2 : (hbp - 360) / 2;
  }
  const T = 1 - 0.17 * Math.cos(rad(hbp - 30)) + 0.24 * Math.cos(rad(2 * hbp)) + 0.32 * Math.cos(rad(3 * hbp + 6)) - 0.2 * Math.cos(rad(4 * hbp - 63));
  const dTheta = 30 * Math.exp(-(((hbp - 275) / 25) ** 2));
  const Rc = 2 * Math.sqrt(Cbp ** 7 / (Cbp ** 7 + 25 ** 7));
  const Sl = 1 + (0.015 * (Lbp - 50) ** 2) / Math.sqrt(20 + (Lbp - 50) ** 2);
  const Sc = 1 + 0.045 * Cbp;
  const Sh = 1 + 0.015 * Cbp * T;
  const Rt = -Math.sin(rad(2 * dTheta)) * Rc;
  const l = dLp / Sl;
  const c = dCp / Sc;
  const h = dHp / Sh;
  return Math.sqrt(l * l + c * c + h * h + Rt * c * h);
}

const deltaE = (a, b) => ciede2000(lab(a), lab(b));

function luminance(hex) {
  const [r, g, b] = rgbOf(hex).map(linear);
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
}
const contrast = (a, b) => {
  const [hi, lo] = [luminance(a), luminance(b)].sort((x, y) => y - x);
  return (hi + 0.05) / (lo + 0.05);
};

/** What is wrong with a palette (empty = fine); run on the real one and on every mutant. */
function paletteProblems(palette, readableInk) {
  const wrong = [];
  const roles = Object.keys(palette);
  for (let i = 0; i < roles.length; i += 1) {
    for (let j = i + 1; j < roles.length; j += 1) {
      const d = deltaE(palette[roles[i]].bg, palette[roles[j]].bg);
      if (d < MIN_DELTA_E) wrong.push(`${roles[i]} ${palette[roles[i]].bg} and ${roles[j]} ${palette[roles[j]].bg} are ${d.toFixed(1)} apart (CIEDE2000), under ${MIN_DELTA_E}`);
    }
  }
  for (const [role, fill] of Object.entries(palette)) {
    if (contrast(readableInk(fill.bg), fill.bg) < 4.5) wrong.push(`${role}: the ink on ${fill.bg} holds ${contrast(readableInk(fill.bg), fill.bg).toFixed(2)}:1, under 4.5`);
    for (const surface of LIGHT_SURFACES) if (contrast(fill.border, surface) < 3) wrong.push(`${role}: the outline ${fill.border} holds ${contrast(fill.border, surface).toFixed(2)}:1 on ${surface}, under 3`);
    for (const surface of DARK_SURFACES) if (contrast(fill.bg, surface) < 3) wrong.push(`${role}: the fill ${fill.bg} holds ${contrast(fill.bg, surface).toFixed(2)}:1 on ${surface}, under 3`);
    if (luminance(fill.border) >= luminance(fill.bg)) wrong.push(`${role}: the outline ${fill.border} is not darker than the fill ${fill.bg}`);
    if (!/^#[0-9a-f]{6}$/.test(fill.bg) || !/^#[0-9a-f]{6}$/.test(fill.border)) wrong.push(`${role}: a colour is not a lower-case #rrggbb`);
  }
  return wrong;
}

describe('CIEDE2000 helper of this test: Sharma, Wu and Dalal\'s published data (their table 1, pairs 1 to 34) and its symmetries', () => {
  // the first column is the L*a*b* of the pair, the last the published distance; the 34 pairs of the paper
  const SHARMA = [
    [[50.0, 2.6772, -79.7751], [50.0, 0.0, -82.7485], 2.0425], [[50.0, 3.1571, -77.2803], [50.0, 0.0, -82.7485], 2.8615],
    [[50.0, 2.8361, -74.02], [50.0, 0.0, -82.7485], 3.4412], [[50.0, -1.3802, -84.2814], [50.0, 0.0, -82.7485], 1.0],
    [[50.0, -1.1848, -84.8006], [50.0, 0.0, -82.7485], 1.0], [[50.0, -0.9009, -85.5211], [50.0, 0.0, -82.7485], 1.0],
    [[50.0, 0.0, 0.0], [50.0, -1.0, 2.0], 2.3669], [[50.0, -1.0, 2.0], [50.0, 0.0, 0.0], 2.3669],
    [[50.0, 2.49, -0.001], [50.0, -2.49, 0.0009], 7.1792], [[50.0, 2.49, -0.001], [50.0, -2.49, 0.001], 7.1792],
    [[50.0, 2.49, -0.001], [50.0, -2.49, 0.0011], 7.2195], [[50.0, 2.49, -0.001], [50.0, -2.49, 0.0012], 7.2195],
    [[50.0, -0.001, 2.49], [50.0, 0.0009, -2.49], 4.8045], [[50.0, -0.001, 2.49], [50.0, 0.001, -2.49], 4.8045],
    [[50.0, -0.001, 2.49], [50.0, 0.0011, -2.49], 4.7461], [[50.0, 2.5, 0.0], [50.0, 0.0, -2.5], 4.3065],
    [[50.0, 2.5, 0.0], [73.0, 25.0, -18.0], 27.1492], [[50.0, 2.5, 0.0], [61.0, -5.0, 29.0], 22.8977],
    [[50.0, 2.5, 0.0], [56.0, -27.0, -3.0], 31.903], [[50.0, 2.5, 0.0], [58.0, 24.0, 15.0], 19.4535],
    [[50.0, 2.5, 0.0], [50.0, 3.1736, 0.5854], 1.0], [[50.0, 2.5, 0.0], [50.0, 3.2972, 0.0], 1.0],
    [[50.0, 2.5, 0.0], [50.0, 1.8634, 0.5757], 1.0], [[50.0, 2.5, 0.0], [50.0, 3.2592, 0.335], 1.0],
    [[60.2574, -34.0099, 36.2677], [60.4626, -34.1751, 39.4387], 1.2644], [[63.0109, -31.0961, -5.8663], [62.8187, -29.7946, -4.0864], 1.263],
    [[61.2901, 3.7196, -5.3901], [61.4292, 2.248, -4.962], 1.8731], [[35.0831, -44.1164, 3.7933], [35.0232, -40.0716, 1.5901], 1.8645],
    [[22.7233, 20.0904, -46.694], [23.0331, 14.973, -42.5619], 2.0373], [[36.4612, 47.858, 18.3852], [36.2715, 50.5065, 21.2231], 1.4146],
    [[90.8027, -2.0831, 1.441], [91.1528, -1.6435, 0.0447], 1.4441], [[90.9257, -0.5406, -0.9208], [88.6381, -0.8985, -0.7239], 1.5381],
    [[6.7747, -0.2908, -2.4247], [5.8714, -0.0985, -2.2286], 0.6377], [[2.0776, 0.0795, -1.135], [0.9033, -0.0636, -0.5514], 0.9082],
  ];
  it('reproduces every published distance to four decimals', () => {
    for (const [a, b, expected] of SHARMA) {
      const got = ciede2000(a, b);
      assert.ok(Math.abs(got - expected) < 5e-5, `${a} ${b}: expected ${expected}, got ${got.toFixed(5)}`);
    }
  });
  it('is symmetric and zero for the same colour; white and black are the whole scale apart', () => {
    assert.strictEqual(deltaE('#6366f1', '#6366f1'), 0);
    assert.ok(Math.abs(deltaE('#6366f1', '#f59e0b') - deltaE('#f59e0b', '#6366f1')) < 1e-9);
    assert.ok(deltaE('#ffffff', '#000000') > 90);
    assert.ok(Math.abs(lab('#ffffff')[0] - 100) < 1e-3 && Math.abs(lab('#000000')[0]) < 1e-9);
  });
});

describe('The twenty role fills of ANNOTATION_ROLE_COLORS are told apart (T827)', () => {
  const palette = colours.ANNOTATION_ROLE_COLORS;
  it('holds one fill for each role of the vocabulary, in its order', () => {
    assert.deepStrictEqual(Object.keys(palette), [...ANNOTATION_ROLES]);
    assert.strictEqual(Object.keys(palette).length, 20);
  });
  it(`has every pair of fills at least ${MIN_DELTA_E} apart in CIEDE2000, a readable ink, an outline of 3:1 in both themes and an outline darker than the fill`, () => {
    assert.deepStrictEqual(paletteProblems(palette, colours.readableTextColor), []);
  });
  it('keeps the colours the roles had where nothing close forced a change, and the hues of the BGC Mining twins', () => {
    // the Tailwind 500s of these seven are unchanged since T281 and T826 (the captain\'s purple is the track\'s marker colour)
    for (const [role, hex] of Object.entries({ transport: '#f59e0b', regulation: '#10b981', resistance_immunity: '#ec4899', virulence: '#dc2626', starship_machinery: '#9333ea', housekeeping_likely: '#84cc16', unknown_conserved: '#94a3b8' })) {
      assert.strictEqual(palette[role].bg, hex, role);
    }
    // a twin may move in lightness or chroma but keeps its hue: within 8 CIEDE2000 of the colour it had
    for (const [role, old] of Object.entries({ scaffold_biosynthesis: '#6366f1', tailoring: '#06b6d4', unknown: '#64748b' })) {
      assert.ok(deltaE(palette[role].bg, old) < 8, `${role} is ${deltaE(palette[role].bg, old).toFixed(1)} from ${old}`);
    }
  });
  it('gives each role of the five that sat close to another a colour of its own (the pairs of 8.9 to 15.7 before are 16 or more now)', () => {
    const before = {
      stress_resistance: ['#22c55e', 'regulation'],
      meiotic_drive: ['#eab308', 'transport'],
      dna_chromatin: ['#0ea5e9', 'tailoring'],
      other_cellular: ['#a8a29e', 'unknown_conserved'],
      signaling: ['#f97316', 'transport'],
    };
    for (const [role, [oldHex, neighbour]] of Object.entries(before)) {
      assert.ok(deltaE(oldHex, palette[neighbour].bg) < MIN_DELTA_E, `${role} was ${deltaE(oldHex, palette[neighbour].bg).toFixed(1)} from ${neighbour} (the card's pair)`);
      assert.ok(deltaE(palette[role].bg, palette[neighbour].bg) >= MIN_DELTA_E, `${role} is ${deltaE(palette[role].bg, palette[neighbour].bg).toFixed(1)} from ${neighbour} now`);
    }
  });
  it('can fail: each rule is caught on a mutated palette', () => {
    const clone = () => JSON.parse(JSON.stringify(palette));
    const mutants = [
      ['two roles the same colour', (p) => { p.signaling = { ...p.transport }; }],
      ['signaling back to the orange that sat 15.7 from amber', (p) => { p.signaling.bg = '#f97316'; p.signaling.border = '#c2410c'; p.transport.bg = '#f59e0b'; p.meiotic_drive.bg = '#f5a50b'; }],
      ['other cellular back to a second grey', (p) => { p.other_cellular.bg = '#a8a29e'; p.other_cellular.border = '#57534e'; }],
      ['DNA and chromatin back to sky beside cyan', (p) => { p.dna_chromatin.bg = '#0ea5e9'; p.dna_chromatin.border = '#0369a1'; }],
      ['stress resistance back to green beside emerald', (p) => { p.stress_resistance.bg = '#22c55e'; p.stress_resistance.border = '#15803d'; }],
      ['an outline lighter than the fill', (p) => { p.virulence.border = '#fca5a5'; }],
      ['an outline under 3:1 on white', (p) => { p.virulence.border = '#f87171'; }],
      ['a fill under 3:1 on the lightest dark surface', (p) => { p.dna_chromatin.bg = '#0b5c78'; p.dna_chromatin.border = '#06334a'; }],
      ['an upper-case hex', (p) => { p.tailoring.bg = '#06B7D8'; }],
    ];
    for (const [name, change] of mutants) {
      const mutated = clone();
      change(mutated);
      assert.ok(paletteProblems(mutated, colours.readableTextColor).length > 0, `the palette check must catch "${name}"`);
    }
    // an ink that is not readable is caught too
    assert.ok(paletteProblems(palette, () => '#94a3b8').length > 0, 'an unreadable ink');
  });
});
