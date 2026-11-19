// T802: the geometry of the radar of section 7 (`utils/radarGeometry.ts`): hand-computed points, the ring, the labels around the drawing, and mutants of the module's source.
import { describe, it } from 'node:test';
import assert from 'node:assert';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

import * as radar from '../utils/radarGeometry.ts';

const here = path.dirname(fileURLToPath(import.meta.url));
const near = (a, b, message) => assert.ok(Math.abs(a - b) < 1e-9, `${message}: ${a} against ${b}`);

describe('the radar\'s points (T802)', () => {
  it('axis 0 points up, the others follow clockwise, 100 reaches the ring and 0 the middle', () => {
    const top = radar.radarPoint(0, 4, 100);
    near(top.x, 180, 'x of the top');
    near(top.y, 112 - radar.RADAR_RADIUS, 'y of the top');
    const right = radar.radarPoint(1, 4, 100);
    near(right.x, 180 + radar.RADAR_RADIUS, 'x of the right axis');
    near(right.y, 112, 'y of the right axis');
    const bottom = radar.radarPoint(2, 4, 50);
    near(bottom.y, 112 + radar.RADAR_RADIUS / 2, 'a value of 50 is half the radius');
    const middle = radar.radarPoint(3, 4, 0);
    assert.deepStrictEqual([middle.x, middle.y], [180, 112]);
  });

  it('a polygon has a point for each axis and a value outside 0 to 100 is held to the ring or the middle', () => {
    const polygon = radar.radarPolygon([50, 150, -20, 100, 0, 10, 90]);
    assert.strictEqual(polygon.length, 7);
    const distance = (p) => Math.hypot(p.x - 180, p.y - 112);
    near(distance(polygon[1]), radar.RADAR_RADIUS, 'a value of 150 stops at the ring');
    near(distance(polygon[2]), 0, 'a negative value stops at the middle');
    near(distance(polygon[0]), radar.RADAR_RADIUS / 2, 'a value of 50');
  });

  it('a ring has as many points as axes, all at the same distance, and the grid has four rings', () => {
    assert.deepStrictEqual(radar.RADAR_RINGS, [25, 50, 75, 100]);
    const ring = radar.radarRing(75, 7);
    assert.strictEqual(ring.length, 7);
    for (const p of ring) near(Math.hypot(p.x - 180, p.y - 112), radar.RADAR_RADIUS * 0.75, 'a ring point');
  });

  it('the polygon\'s points attribute is the points to one decimal, joined by spaces', () => {
    assert.strictEqual(radar.pointsAttribute([{ x: 1, y: 2.25 }, { x: 3.04, y: 4 }]), '1.0,2.3 3.0,4.0');
  });
});

describe('the labels around the radar (T802)', () => {
  it('stand past the ring, as a percentage of the box, anchored by the side the axis leans to', () => {
    const labels = radar.radarLabels(7);
    assert.strictEqual(labels.length, 7);
    assert.strictEqual(labels[0].anchor, 'middle');
    assert.ok(labels[0].top < 100 * (112 - radar.RADAR_RADIUS) / radar.RADAR_HEIGHT, 'the first label is above the ring');
    assert.deepStrictEqual(labels.map((l) => l.anchor), ['middle', 'start', 'start', 'start', 'end', 'end', 'end']);
    for (const l of labels) assert.ok(l.left >= 0 && l.left <= 100 && l.top >= 0 && l.top <= 100, `a label inside the box: ${l.left}, ${l.top}`);
  });
});

describe('mutants of utils/radarGeometry.ts are caught (T802)', () => {
  const source = fs.readFileSync(path.join(here, '..', 'utils', 'radarGeometry.ts'), 'utf-8');
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'radar-mutants-'));
  let n = 0;
  const probe = (m) => {
    const out = [];
    const p = m.radarPoint(1, 4, 100);
    out.push(Math.round(p.x), Math.round(p.y), Math.round(m.radarPoint(0, 7, 50).y));
    out.push(JSON.stringify(m.radarPolygon([150, -5, 20]).map((q) => [Math.round(q.x), Math.round(q.y)])));
    out.push(JSON.stringify(m.radarLabels(7).map((l) => l.anchor)));
    out.push(m.pointsAttribute([{ x: 1, y: 2.25 }]));
    return JSON.stringify(out);
  };
  const base = probe(radar);
  const MUTANTS = [
    ['the first axis points to the right', 'const angle = -Math.PI / 2 +', 'const angle = 0 +'],
    ['the axes run anticlockwise', '(2 * Math.PI * index) / count', '-(2 * Math.PI * index) / count'],
    ['a value is not held to the ring', 'Math.min(100, Math.max(0, value))', 'value'],
    ['the radius is 50 units', 'RADAR_RADIUS = 78', 'RADAR_RADIUS = 50'],
    ['the label anchors are all the middle', "Math.abs(x - CX) < 12 ? 'middle' : x > CX ? 'start' : 'end'", "'middle'"],
    ['the points have two decimals', 'p.x.toFixed(1)', 'p.x.toFixed(2)'],
  ];
  for (const [name, from, to] of MUTANTS) {
    it(`fails when ${name}`, async () => {
      assert.ok(source.includes(from), `mutation anchor missing: ${from}`);
      const file = path.join(dir, `m${(n += 1)}.ts`);
      fs.writeFileSync(file, source.replace(from, to));
      const mutant = await import(pathToFileURL(file).href);
      assert.notStrictEqual(probe(mutant), base, `${name}: no test notices`);
    });
  }
});
