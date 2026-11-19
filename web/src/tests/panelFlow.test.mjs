// T800: the flow of a section's panels (`utils/panelFlow.ts`; the function `flow` of `docs/redesign/tools/build_sections.py`). A panel asks for 1 to 12 of the twelve columns of its section; a panel with no
// body is left out, a row that does not fill is stretched, and one small panel left alone after a row of three small ones is paired with the third of them. Read here without a browser: a table of
// the cases the mock-ups meet (each expected row is what the Python function gives for the same spans: it was run on every case), the invariants over 2,000 random lists, and mutants of the module's source.
import { after, describe, it } from 'node:test';
import assert from 'node:assert';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

import * as flow from '../utils/panelFlow.ts';

const here = path.dirname(fileURLToPath(import.meta.url));

/** The spans a list of spans is drawn at, row by row: `[[4, 4], [12]]`. */
const rowsOf = (m, spans, isEmpty) => {
  const placed = m.flowPanels(spans.map((span, id) => (span === null ? null : { id, span })), isEmpty);
  const rows = [];
  for (const p of placed) (rows[p.row] ??= []).push(p.span);
  return rows;
};

// Each case: the spans asked for and the spans drawn, row by row. They are the values the Python function `flow` returns for the same spans (run on each case when the table was written).
const CASES = [
  ['nothing', [], []],
  ['one small panel fills the row', [4], [[12]]],
  ['two small panels share it', [4, 4], [[6, 6]]],
  ['three small panels fill it', [4, 4, 4], [[4, 4, 4]]],
  ['a fourth small panel alone is paired with the third: two rows of two', [4, 4, 4, 4], [[6, 6], [6, 6]]],
  ['seven small panels: the same rule at the second row', [4, 4, 4, 4, 4, 4, 4], [[4, 4, 4], [6, 6], [6, 6]]],
  ['five small panels: two in the last row stay two', [4, 4, 4, 4, 4], [[4, 4, 4], [6, 6]]],
  ['a 5 and a 4: the three missing columns go to the first, the second, the first', [5, 4], [[7, 5]]],
  ['a 7 and a 5 fill the row', [7, 5], [[7, 5]]],
  ['an 8 and a 4', [8, 4], [[8, 4]]],
  ['a 7 and a 4 leave one column, which the first takes', [7, 4], [[8, 4]]],
  ['a whole row', [12], [[12]]],
  ['two halves', [6, 6], [[6, 6]]],
  ['four of 3 fill the row', [3, 3, 3, 3], [[3, 3, 3, 3]]],
  ['a wide panel alone after three small ones is not paired', [4, 4, 4, 6], [[4, 4, 4], [12]]],
  ['a panel of 3 alone after three of 4 is small enough to be paired', [4, 4, 4, 3], [[6, 6], [7, 5]]],
  ['a panel of 5 alone after three of 4 is not small', [4, 4, 4, 5], [[4, 4, 4], [12]]],
  ['three of 4 and then three of 3: no pairing, the second row is full', [4, 4, 4, 3, 3, 3], [[4, 4, 4], [4, 4, 4]]],
  ['three panels that are not all of 4 and a small one alone: not paired', [4, 4, 3, 4], [[5, 4, 3], [12]]],
];

describe('the flow of the panels of a section (T800)', () => {
  for (const [name, spans, expected] of CASES) {
    it(name, () => assert.deepStrictEqual(rowsOf(flow, spans), expected));
  }

  it('leaves out a panel that is not one, and a panel with no body, before it places anything', () => {
    assert.deepStrictEqual(rowsOf(flow, [4, null, 4]), [[6, 6]]);
    assert.deepStrictEqual(rowsOf(flow, [null, 4, null]), [[12]]);
    const placed = flow.flowPanels([{ id: 'a', span: 4, body: 'x' }, { id: 'b', span: 4, body: null }, false, undefined, { id: 'c', span: 4, body: 'y' }, { id: 'd', span: 4, body: '' }, { id: 'e', span: 4, body: 'z' }, { id: 'f', span: 4, body: 'w' }], (p) => flow.isBlank(p.body));
    // four panels are left: three of 4 and a fourth alone, so the third and the fourth share the second row
    assert.deepStrictEqual(placed.map((p) => [p.item.id, p.span, p.row]), [['a', 6, 0], ['c', 6, 0], ['e', 6, 1], ['f', 6, 1]], 'a panel with no body leaves no hole in a row');
  });

  it('keeps the order the panels are given in', () => {
    const placed = flow.flowPanels([{ id: 'a', span: 7 }, { id: 'b', span: 7 }, { id: 'c', span: 4 }, { id: 'd', span: 4 }, { id: 'e', span: 4 }]);
    assert.deepStrictEqual(placed.map((p) => p.item.id), ['a', 'b', 'c', 'd', 'e']);
    assert.deepStrictEqual(placed.map((p) => p.row), [0, 1, 1, 2, 2], 'a 7 and a 7 do not fit one row; the first 4 joins the second 7; the last two 4s share a row');
  });

  it('refuses a span a grid cannot hold', () => {
    for (const bad of [0, 13, -1, 4.5, NaN]) assert.throws(() => flow.flowPanels([{ span: bad }]), RangeError, `span ${bad}`);
  });

  it('knows a blank body from a body', () => {
    for (const blank of [null, undefined, false, true, '', '   ', [], [null, false, ''], [[], [null]]]) assert.strictEqual(flow.isBlank(blank), true, JSON.stringify(blank));
    for (const body of ['x', 0, 12, { type: 'div' }, [null, 'x'], [[], { type: 'p' }]]) assert.strictEqual(flow.isBlank(body), false, JSON.stringify(body));
  });

  it('holds its invariants over 2,000 random lists of panels (a seeded generator)', () => {
    let seed = 20261118;
    const next = (n) => {
      seed = (seed * 1664525 + 1013904223) % 4294967296;
      return 1 + (seed % n);
    };
    const SPANS = [3, 4, 4, 4, 5, 6, 7, 8, 9, 12];
    for (let i = 0; i < 2000; i += 1) {
      const items = Array.from({ length: next(9) }, (_, k) => ({ id: k, span: SPANS[next(SPANS.length) - 1], gone: next(5) === 1 }));
      const placed = flow.flowPanels(items, (p) => p.gone);
      const kept = items.filter((p) => !p.gone);
      assert.deepStrictEqual(placed.map((p) => p.item.id), kept.map((p) => p.id), 'every panel with a body, once, in order');
      const sums = new Map();
      for (const p of placed) {
        assert.ok(p.span >= p.item.span && p.span <= 12, 'a panel is drawn at least as wide as it asked and never wider than the grid');
        sums.set(p.row, (sums.get(p.row) ?? 0) + p.span);
      }
      for (const [row, sum] of sums) assert.strictEqual(sum, 12, `row ${row} fills the twelve columns`);
      assert.deepStrictEqual([...sums.keys()], [...Array(sums.size).keys()], 'rows are numbered from 0 with no gap');
    }
  });
});

describe('mutants of utils/panelFlow.ts are noticed', () => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'panel-flow-'));
  after(() => fs.rmSync(dir, { recursive: true, force: true }));
  const source = fs.readFileSync(path.join(here, '..', 'utils', 'panelFlow.ts'), 'utf-8');
  let n = 0;
  const load = async (from, to) => {
    assert.ok(source.includes(from), `mutation anchor missing: ${from}`);
    const file = path.join(dir, `flow-mutant-${n++}.ts`);
    fs.writeFileSync(file, source.replace(from, to));
    return import(pathToFileURL(file).href);
  };
  /** What is wrong with a module, by the table above (empty = right). */
  const wrong = (m) => {
    const found = [];
    for (const [name, spans, expected] of CASES) {
      try {
        if (JSON.stringify(rowsOf(m, spans)) !== JSON.stringify(expected)) found.push(name);
      } catch {
        found.push(`${name} (throws)`);
      }
    }
    if (JSON.stringify(rowsOf(m, [4, null, 4])) !== '[[6,6]]') found.push('a left-out panel');
    // the paired panel is the THIRD of the row above, with the lone one: the ids say which
    const ids = m.flowPanels([0, 1, 2, 3].map((id) => ({ id, span: 4 }))).map((p) => `${p.item.id}@${p.row}`).join(' ');
    if (ids !== '0@0 1@0 2@1 3@1') found.push(`the pairing keeps the panels in order (${ids})`);
    if (JSON.stringify(rowsOf(m, [4, 4, 4], () => true)) !== '[]') found.push('every panel empty');
    try {
      m.flowPanels([{ span: 13 }]);
      found.push('a span over 12 is accepted');
    } catch {
      /* refused */
    }
    return found;
  };
  it('the real module is right', () => assert.deepStrictEqual(wrong(flow), []));
  const MUTANTS = [
    ['a row is never stretched', 'for (let i = 0; i < missing; i += 1) spans[i % spans.length] += 1;', ''],
    ['the whole missing width goes to the first panel', 'spans[i % spans.length] += 1;', 'spans[0] += 1;'],
    ['a panel that exactly fills the row starts the next one', '> FLOW_COLUMNS) {\n      rows.push(row);', '>= FLOW_COLUMNS) {\n      rows.push(row);'],
    ['a lone small panel is never paired', 'above.length === 3 &&', 'above.length === 99 &&'],
    ['any row of three is paired, not only three small panels', 'above.every((x) => x.span === SMALL_PANEL_SPAN)', 'true'],
    ['a lone panel of any width is paired', 'rows[i][0].span <= SMALL_PANEL_SPAN &&', ''],
    ['the paired panel is the first of the row above, not the last', 'rows[i] = [above[2], rows[i][0]];', 'rows[i] = [above[0], rows[i][0]];'],
    ['the empty panels are not left out', 'if (isEmpty(entry)) continue;', ''],
    ['a span over twelve is accepted', 'entry.span > FLOW_COLUMNS', 'entry.span > 99'],
    ['the grid has eleven columns', 'export const FLOW_COLUMNS = 12;', 'export const FLOW_COLUMNS = 11;'],
    ['a blank string is a body', "return body.trim() === '';", 'return body === "";'],
    ['an array of blanks is a body', 'return body.every(isBlank);', 'return body.length === 0;'],
  ];
  for (const [name, from, to] of MUTANTS) {
    it(`the table catches: ${name}`, async () => {
      let found;
      try {
        found = wrong(await load(from, to));
      } catch (error) {
        found = [`the mutant does not run: ${error.message}`];
      }
      // the two body checks live in `isBlank`, which the cases above reach through the left-out panel and `flowPanels` only when a caller passes it: check them directly
      if (found.length === 0) {
        const m = await load(from, to);
        if (m.isBlank('  ') !== true || m.isBlank(['', null]) !== true || m.isBlank([null, 'x']) !== false) found = ['isBlank'];
      }
      assert.ok(found.length > 0, `the mutant "${name}" is not noticed`);
    });
  }
});
