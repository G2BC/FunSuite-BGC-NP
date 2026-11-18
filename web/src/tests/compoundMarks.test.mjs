// T800: the mark of each compound (`utils/compoundMarks.ts`; the function `compound_marks` of `docs/redesign/tools/build_sections.py`). Up to six compounds each have their own colour and one of
// three shapes; with more, the colour says the kind (curated compound, predicted core scaffold) and the shape says which compound of that kind (eight shapes to a kind); a kind with more than
// eight keeps ONE mark. Read here without a browser at 0, 1, 3, 6, 7, 11 and 20 compounds, with the boundary cases between, and with mutants of the module's source.
import { after, describe, it } from 'node:test';
import assert from 'node:assert';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

import * as marks from '../utils/compoundMarks.ts';

const here = path.dirname(fileURLToPath(import.meta.url));

/** A list of kinds: `kinds(4, 3)` is four curated compounds and then three predicted. */
const kinds = (curated, predicted) => [...Array(curated).fill('curated'), ...Array(predicted).fill('predicted')];
/** Every compound's mark as `shape/tone`. */
const identity = (m, list) => m.compoundMarks(list).map((spec) => `${spec.shape}/${spec.tone}`);

describe('the mark of each compound (T800)', () => {
  it('has no mark for no compound', () => {
    assert.deepStrictEqual(marks.compoundMarks([]), []);
    assert.deepStrictEqual(marks.compoundKeys([]), []);
  });

  it('gives one compound its own colour and the first shape', () => {
    assert.deepStrictEqual(marks.compoundMarks(['curated']), [{ shape: 'circle', tone: 'var(--dv-compound-1)', kind: 'curated', mode: 'own', shared: false }]);
  });

  it('gives three compounds three shapes and three colours', () => {
    const list = marks.compoundMarks(kinds(2, 1));
    assert.deepStrictEqual(list.map((m) => m.shape), ['circle', 'square', 'diamond']);
    assert.deepStrictEqual(list.map((m) => m.tone), ['var(--dv-compound-1)', 'var(--dv-compound-2)', 'var(--dv-compound-3)']);
    assert.ok(list.every((m) => m.mode === 'own' && !m.shared));
  });

  it('gives six compounds six different marks: two rounds of the three shapes, six colours', () => {
    const list = identity(marks, kinds(3, 3));
    assert.strictEqual(new Set(list).size, 6, 'the six marks are all different');
    assert.strictEqual(new Set(marks.compoundMarks(kinds(3, 3)).map((m) => m.tone)).size, 6, 'six colours');
    assert.deepStrictEqual(marks.compoundMarks(kinds(3, 3)).map((m) => m.shape), ['circle', 'square', 'diamond', 'circle', 'square', 'diamond']);
    assert.deepStrictEqual(marks.compoundKeys(kinds(3, 3)), [], 'with six or fewer the colour needs no legend: each compound is named where it is drawn');
  });

  it('turns to the kind at seven compounds: the colour says curated or predicted, the shape which compound of the kind', () => {
    const list = marks.compoundMarks(kinds(4, 3));
    assert.deepStrictEqual(list.map((m) => m.tone), [...Array(4).fill('var(--dv-curated)'), ...Array(3).fill('var(--dv-predicted)')]);
    assert.deepStrictEqual(list.map((m) => m.shape), ['circle', 'square', 'diamond', 'triangle', 'circle', 'square', 'diamond']);
    assert.ok(list.every((m) => m.mode === 'kind' && !m.shared));
    assert.deepStrictEqual(marks.compoundKeys(kinds(4, 3)).map((k) => [k.kind, k.words, k.count, k.tone]), [
      ['curated', 'Curated compound', 4, 'var(--dv-curated)'],
      ['predicted', 'Predicted core scaffold', 3, 'var(--dv-predicted)'],
    ]);
  });

  it('keeps the order of the compounds: the kind of the first compound is the kind of the first mark', () => {
    const mixed = ['predicted', 'curated', 'predicted', 'curated', 'predicted', 'curated', 'predicted'];
    const list = marks.compoundMarks(mixed);
    assert.deepStrictEqual(list.map((m) => m.kind), mixed);
    assert.deepStrictEqual(list.map((m) => m.shape), ['circle', 'circle', 'square', 'square', 'diamond', 'diamond', 'triangle']);
  });

  it('draws eleven compounds with eight shapes to a kind and no shape repeated inside a kind', () => {
    const list = marks.compoundMarks(kinds(6, 5));
    for (const kind of ['curated', 'predicted']) {
      const shapes = list.filter((m) => m.kind === kind).map((m) => m.shape);
      assert.strictEqual(new Set(shapes).size, shapes.length, `${kind}: every compound its own shape`);
    }
    assert.deepStrictEqual(marks.compoundKeys(kinds(6, 5)).map((k) => k.count), [6, 5]);
  });

  it('gives a kind of exactly eight compounds its eight shapes, and a kind of nine one mark', () => {
    const eight = marks.compoundMarks(kinds(8, 2));
    assert.deepStrictEqual(eight.filter((m) => m.kind === 'curated').map((m) => m.shape), ['circle', 'square', 'diamond', 'triangle', 'triangle-down', 'cross', 'ring', 'frame']);
    assert.ok(eight.every((m) => !m.shared));
    const nine = marks.compoundMarks(kinds(9, 1));
    assert.ok(nine.filter((m) => m.kind === 'curated').every((m) => m.shape === 'circle' && m.shared), 'nine curated compounds keep one mark, a circle');
    assert.ok(nine.filter((m) => m.kind === 'predicted').every((m) => m.shape === 'circle' && !m.shared), 'the other kind still has its own shapes');
  });

  it('draws twenty compounds: a kind with more than eight keeps one mark, each kind its own', () => {
    const both = marks.compoundMarks(kinds(10, 10));
    assert.ok(both.filter((m) => m.kind === 'curated').every((m) => m.shape === 'circle' && m.shared && m.tone === 'var(--dv-curated)'));
    assert.ok(both.filter((m) => m.kind === 'predicted').every((m) => m.shape === 'diamond' && m.shared && m.tone === 'var(--dv-predicted)'));
    assert.deepStrictEqual(new Set(identity(marks, kinds(10, 10))).size, 2, 'two marks for twenty compounds: nothing is drawn twice with two meanings');
    const split = marks.compoundMarks(kinds(8, 12));
    assert.strictEqual(new Set(split.filter((m) => m.kind === 'curated').map((m) => m.shape)).size, 8, 'eight curated keep eight shapes');
    assert.ok(split.filter((m) => m.kind === 'predicted').every((m) => m.shared && m.shape === 'diamond'), 'twelve predicted keep one');
  });

  it('names a mark by its compound and what the colour and the shape say', () => {
    const [own] = marks.compoundMarks(['curated']);
    assert.strictEqual(marks.compoundMarkName('gliotoxin', own), 'gliotoxin (circle)');
    const crowded = marks.compoundMarks(kinds(10, 0));
    assert.strictEqual(marks.compoundMarkName('compound 3', crowded[2]), 'compound 3: curated compound, one mark for all of its kind');
    const kind = marks.compoundMarks(kinds(7, 0));
    assert.strictEqual(marks.compoundMarkName('compound 4', kind[3]), 'compound 4: curated compound, triangle');
  });

  it('is pure: the same kinds give the same marks, in any number of calls', () => {
    const list = kinds(5, 4);
    assert.deepStrictEqual(marks.compoundMarks(list), marks.compoundMarks(list));
    assert.deepStrictEqual(list, kinds(5, 4), 'the input is not changed');
  });
});

describe('mutants of utils/compoundMarks.ts are noticed', () => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'compound-marks-'));
  after(() => fs.rmSync(dir, { recursive: true, force: true }));
  const source = fs.readFileSync(path.join(here, '..', 'utils', 'compoundMarks.ts'), 'utf-8');
  let n = 0;
  const load = async (from, to) => {
    assert.ok(source.includes(from), `mutation anchor missing: ${from}`);
    const file = path.join(dir, `marks-mutant-${n++}.ts`);
    fs.writeFileSync(file, source.replace(from, to));
    return import(pathToFileURL(file).href);
  };
  /** What is wrong with a module, as a list (empty = right). */
  const wrong = (m) => {
    const found = [];
    const six = m.compoundMarks(kinds(3, 3));
    if (new Set(six.map((s) => `${s.shape}/${s.tone}`)).size !== 6 || six.some((s) => s.mode !== 'own')) found.push('six compounds have six different marks of their own');
    if (six.map((s) => s.shape).join() !== 'circle,square,diamond,circle,square,diamond') found.push('the first six use three shapes in turn');
    const seven = m.compoundMarks(kinds(4, 3));
    if (seven.some((s) => s.mode !== 'kind') || seven[0].tone === seven[4].tone) found.push('seven compounds turn to the kind');
    if (seven.map((s) => s.shape).join() !== 'circle,square,diamond,triangle,circle,square,diamond') found.push('the shape counts within the kind');
    const eight = m.compoundMarks(kinds(8, 0));
    if (new Set(eight.map((s) => s.shape)).size !== 8 || eight.some((s) => s.shared)) found.push('eight of a kind have eight shapes');
    const nine = m.compoundMarks(kinds(9, 1));
    if (!nine.slice(0, 9).every((s) => s.shared && s.shape === 'circle')) found.push('nine of a kind keep one mark');
    const predicted = m.compoundMarks(kinds(1, 12)).slice(1);
    if (!predicted.every((s) => s.shared && s.shape === 'diamond')) found.push('a crowded predicted kind is a diamond');
    if (m.compoundKeys(kinds(3, 3)).length !== 0 || m.compoundKeys(kinds(4, 3)).length !== 2) found.push('the legend of the kinds is drawn from seven');
    if (m.compoundKeys(kinds(7, 0)).length !== 1) found.push('a kind with no compound has no key');
    if (m.KIND_WORDS.curated === m.KIND_WORDS.predicted) found.push('the kinds have their own words');
    return found;
  };
  it('the real module is right', () => assert.deepStrictEqual(wrong(marks), []));
  const MUTANTS = [
    ['the colours turn to the kind at six', 'export const FEW_COMPOUNDS = 6;', 'export const FEW_COMPOUNDS = 5;'],
    ['the colours turn to the kind at eight', 'export const FEW_COMPOUNDS = 6;', 'export const FEW_COMPOUNDS = 8;'],
    ['a kind keeps a shape for each of nine', 'export const SHAPES_PER_KIND: number = KIND_SHAPES.length;', 'export const SHAPES_PER_KIND: number = 9;'],
    ['a kind keeps its mark from seven', 'export const SHAPES_PER_KIND: number = KIND_SHAPES.length;', 'export const SHAPES_PER_KIND: number = 7;'],
    ['the shape counts all compounds, not the kind', 'const nth = seen[kind];', 'const nth = seen.curated + seen.predicted;'],
    ['the crowded curated mark is a diamond', "{ curated: 'circle', predicted: 'diamond' }", "{ curated: 'diamond', predicted: 'diamond' }"],
    ['the two kinds share a colour', "{ curated: 'var(--dv-curated)', predicted: 'var(--dv-predicted)' }", "{ curated: 'var(--dv-curated)', predicted: 'var(--dv-curated)' }"],
    ['the shapes of the first six repeat after two', "const OWN_SHAPES: readonly MarkShape[] = ['circle', 'square', 'diamond'];", "const OWN_SHAPES: readonly MarkShape[] = ['circle', 'square'];"],
    ['the legend of the kinds is always drawn', 'if (kinds.length <= FEW_COMPOUNDS) return [];', ''],
    ['the legend lists a kind with none', '.filter((key) => key.count > 0);', ';'],
    ['the six colours repeat', 'COMPOUND_TONES[k % COMPOUND_TONES.length]', 'COMPOUND_TONES[k % 3]'],
  ];
  for (const [name, from, to] of MUTANTS) {
    it(`the table catches: ${name}`, async () => {
      let found;
      try {
        found = wrong(await load(from, to));
      } catch (error) {
        found = [`the mutant does not run: ${error.message}`];
      }
      assert.ok(found.length > 0, `the mutant "${name}" is not noticed`);
    });
  }
});
