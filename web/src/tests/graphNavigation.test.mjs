// T225: whether an overlay lies over the keyboard focus ring of a node (utils/graphNavigation `discOverlapsRect`), as a pure rule checked
// without a browser. The GCF network closes its details drawer when a node takes a keyboard focus that the drawer covers; the drawer is a
// rectangle (a `getBoundingClientRect`) and the ring a disc (the node's centre and the ring's reach in CSS px). The oracle below is a table of
// cases written down by hand, then a brute-force sampler (does any point of the disc lie strictly inside the rectangle?) over random layouts,
// and then, to prove both can fail, mutated copies of the module (each mutant must disagree with them somewhere).
import { after, describe, it } from 'node:test';
import assert from 'node:assert';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

import { discOverlapsRect } from '../utils/graphNavigation.ts';

const rect = (left, top, right, bottom) => ({ left, top, right, bottom });
const disc = (x, y, r) => ({ x, y, r });

// name, disc, rectangle, overlaps. The rectangle is 100 px wide and 60 px high (the drawer, in miniature).
const R = rect(100, 50, 200, 110);
const CASES = [
  ['the disc lies wholly inside the rectangle', disc(150, 80, 10), R, true],
  ['the disc is centred inside and reaches past every edge', disc(150, 80, 500), R, true],
  ['the centre is inside the rectangle, the radius is tiny', disc(150, 80, 0.5), R, true],
  ['the disc is far to the left', disc(20, 80, 10), R, false],
  ['the disc is far to the right', disc(300, 80, 10), R, false],
  ['the disc is far above', disc(150, -40, 10), R, false],
  ['the disc is far below', disc(150, 300, 10), R, false],
  ['the disc reaches 1 px into the rectangle from the left', disc(91, 80, 10), R, true],
  ['the disc reaches 1 px into the rectangle from the right', disc(209, 80, 10), R, true],
  ['the disc reaches 1 px into the rectangle from above', disc(150, 41, 10), R, true],
  ['the disc reaches 1 px into the rectangle from below', disc(150, 119, 10), R, true],
  ['the disc stops 1 px short of the left edge', disc(89, 80, 10), R, false],
  ['the disc stops 1 px short of the bottom edge', disc(150, 121, 10), R, false],
  ['the disc only touches the left edge', disc(90, 80, 10), R, false],
  ['the disc only touches the top edge', disc(150, 40, 10), R, false],
  ['the disc only touches the right edge', disc(210, 80, 10), R, false],
  ['the disc only touches the bottom edge', disc(150, 120, 10), R, false],
  // the corner: the bounding square of the disc reaches the rectangle but the disc does not (centre 8 px out on both axes, 11.3 px from the corner)
  ['the disc is diagonal to a corner, farther than its radius (its bounding square would overlap)', disc(92, 42, 10), R, false],
  ['the disc is diagonal to a corner, nearer than its radius', disc(94, 44, 10), R, true],
  ['the disc is diagonal to the opposite corner, nearer than its radius', disc(206, 116, 10), R, true],
  ['the disc touches a corner at exactly its radius (6 px and 8 px out: 10 px from the corner)', disc(94, 42, 10), R, false],
  ['a disc with no radius overlaps nothing, not even from inside', disc(150, 80, 0), R, false],
  ['a negative radius overlaps nothing', disc(150, 80, -5), R, false],
  ['a rectangle with no width overlaps nothing', disc(100, 80, 50), rect(100, 50, 100, 110), false],
  ['a rectangle with no height overlaps nothing', disc(150, 50, 50), rect(100, 50, 200, 50), false],
  ['an inverted rectangle overlaps nothing', disc(150, 80, 50), rect(200, 110, 100, 50), false],
  ['the page may have negative coordinates (scrolled)', disc(-45, -30, 10), rect(-60, -50, -30, -10), true],
  ['a fractional layout is read as it is', disc(99.5, 80, 0.75), rect(100.25, 50, 200, 110), false],
  ['a fractional layout: reaches in by a quarter pixel', disc(99.5, 80, 1), rect(100.25, 50, 200, 110), true],
];

describe('A disc overlaps a rectangle when they share area (T225)', () => {
  for (const [name, d, r, expected] of CASES) {
    it(name, () => assert.strictEqual(discOverlapsRect(d, r), expected));
  }

  it('is symmetric under moving the page: shifting both by the same offset changes nothing', () => {
    for (const [name, d, r, expected] of CASES) {
      for (const [dx, dy] of [[0, 0], [37.5, -12], [-400, 900]]) {
        const moved = discOverlapsRect(disc(d.x + dx, d.y + dy, d.r), rect(r.left + dx, r.top + dy, r.right + dx, r.bottom + dy));
        assert.strictEqual(moved, expected, `${name} moved by ${dx}, ${dy}`);
      }
    }
  });

  // An independent oracle: sample the disc on a polar grid (rings of points, 1 px apart) and ask whether any sample lies strictly inside
  // the rectangle. It can only miss an overlap thinner than the grid, so cases whose exact distance to the rectangle is within 1.5 px of
  // the radius are left to the table above.
  const sampledOverlap = (d, r) => {
    if (!(r.right > r.left && r.bottom > r.top) || !(d.r > 0)) return false;
    const inside = (x, y) => x > r.left && x < r.right && y > r.top && y < r.bottom;
    if (inside(d.x, d.y)) return true;
    for (let ring = d.r; ring > 0; ring -= 0.5) {
      const steps = Math.max(8, Math.ceil((2 * Math.PI * ring) / 0.5));
      for (let k = 0; k < steps; k += 1) {
        const a = (2 * Math.PI * k) / steps;
        if (inside(d.x + ring * Math.cos(a), d.y + ring * Math.sin(a))) return true;
      }
    }
    return false;
  };
  const exactDistance = (d, r) => Math.hypot(Math.max(r.left - d.x, 0, d.x - r.right), Math.max(r.top - d.y, 0, d.y - r.bottom));

  // A fixed-seed generator (mulberry32): the layouts are the same on every run.
  const random = (() => {
    let a = 0x225;
    return () => {
      a = (a + 0x6d2b79f5) | 0;
      let t = Math.imul(a ^ (a >>> 15), 1 | a);
      t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
      return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
    };
  })();
  const layouts = [];
  for (let i = 0; i < 600; i += 1) {
    const left = Math.round(random() * 250);
    const top = Math.round(random() * 250);
    const r = rect(left, top, left + 40 + Math.round(random() * 220), top + 40 + Math.round(random() * 220));
    const d = disc(Math.round(random() * 450 * 4) / 4, Math.round(random() * 450 * 4) / 4, 4 + Math.round(random() * 90 * 4) / 4);
    layouts.push([d, r]);
  }
  const disagreements = (fn) => layouts.filter(([d, r]) => Math.abs(exactDistance(d, r) - d.r) > 1.5 && fn(d, r) !== sampledOverlap(d, r));

  it('agrees with a sampler of the disc on 600 random layouts, a good share of them overlapping and a good share not', () => {
    const decided = layouts.filter(([d, r]) => Math.abs(exactDistance(d, r) - d.r) > 1.5);
    const overlapping = decided.filter(([d, r]) => sampledOverlap(d, r)).length;
    assert.ok(decided.length >= 450, `most layouts are decided by the sampler (${decided.length})`);
    assert.ok(overlapping >= 100 && decided.length - overlapping >= 100, `the layouts cover both answers (${overlapping} overlap, ${decided.length - overlapping} do not)`);
    assert.deepStrictEqual(disagreements(discOverlapsRect), []);
  });

  describe('The oracle can fail: mutated copies of utils/graphNavigation.ts disagree with it (T225)', () => {
    const source = fs.readFileSync(path.join(path.dirname(fileURLToPath(import.meta.url)), '..', 'utils', 'graphNavigation.ts'), 'utf-8');
    const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'funsuite-graphnavigation-'));
    after(() => fs.rmSync(dir, { recursive: true, force: true }));
    let n = 0;
    const load = async (from, to) => {
      assert.ok(source.includes(from), `mutation anchor missing: ${from} (utils/graphNavigation.ts no longer has this shape: the test above says why)`);
      const file = path.join(dir, `mutant-${n++}.ts`);
      fs.writeFileSync(file, source.replace(from, to));
      return import(pathToFileURL(file).href);
    };
    const tableDisagreements = (fn) => CASES.filter(([, d, r, expected]) => fn(d, r) !== expected);

    const MUTANTS = [
      ['a touching disc overlaps', 'return Math.hypot(dx, dy) < disc.r;', 'return Math.hypot(dx, dy) <= disc.r;'],
      ['the distance is the larger of the two axes (the disc becomes its bounding square)', 'return Math.hypot(dx, dy) < disc.r;', 'return Math.max(dx, dy) < disc.r;'],
      ['the distance is the sum of the two axes (a diamond)', 'return Math.hypot(dx, dy) < disc.r;', 'return dx + dy < disc.r;'],
      ['the horizontal distance is lost', 'const dx = Math.max(rect.left - disc.x, 0, disc.x - rect.right);', 'const dx = 0;'],
      ['the vertical distance is lost', 'const dy = Math.max(rect.top - disc.y, 0, disc.y - rect.bottom);', 'const dy = 0;'],
      ['a point to the right of the rectangle counts as left of it', 'const dx = Math.max(rect.left - disc.x, 0, disc.x - rect.right);', 'const dx = Math.max(rect.left - disc.x, 0);'],
      ['a point below the rectangle counts as above it', 'const dy = Math.max(rect.top - disc.y, 0, disc.y - rect.bottom);', 'const dy = Math.max(rect.top - disc.y, 0);'],
      ['a point inside the rectangle has a negative distance', 'const dx = Math.max(rect.left - disc.x, 0, disc.x - rect.right);', 'const dx = Math.max(rect.left - disc.x, disc.x - rect.right);'],
      ['a rectangle with no area counts', 'if (!(rect.right > rect.left) || !(rect.bottom > rect.top)) return false;', ''],
      ['a rectangle with no width counts', '!(rect.right > rect.left) ||', '!(rect.right >= rect.left) ||'],
      ['a rectangle with no height counts', '|| !(rect.bottom > rect.top)', '|| !(rect.bottom >= rect.top)'],
      ['the rectangle is read with its sides swapped', 'disc.x - rect.right', 'disc.x - rect.left'],
    ];
    for (const [name, from, to] of MUTANTS) {
      it(`fails when ${name}`, async () => {
        const mutant = await load(from, to);
        assert.ok(
          tableDisagreements(mutant.discOverlapsRect).length > 0 || disagreements(mutant.discOverlapsRect).length > 0,
          `neither the table nor the sampler noticed: ${name}`
        );
      });
    }
  });
});
