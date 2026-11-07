// T209: which pointer the genomic track's drag pan answers and when it stops (utils/trackPointer), as a pure rule checked without a browser (the
// view a drag gives is `panView`, tested in trackLayout.test.mjs). The oracle is a table of named situations written down by hand (a mouse, a finger, a second finger, a
// pen, a device that names no type), not a second copy of the function; invariants run over the whole product of phases x pointer types x ids x
// holders, and then, to prove the oracle can fail, over mutated copies of the module (each mutant must disagree with the table somewhere).
import { after, describe, it } from 'node:test';
import assert from 'node:assert';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

import { trackPointerAction } from '../utils/trackPointer.ts';

const input = (phase, pointerType, pointerId, activeId) => ({ phase, pointerType, pointerId, activeId });

// name, input, the action. `holder` is the pointer id that holds the drag (null: none), the mouse is pointer 1, fingers are 2 and 3, the pen 4.
const SITUATIONS = [
  ['a mouse button goes down with nothing dragging: the drag starts', input('down', 'mouse', 1, null), 'start'],
  ['a mouse button goes down again while the mouse holds the drag (an up that never came): the drag starts again', input('down', 'mouse', 1, 1), 'start'],
  ['the mouse moves while it holds the drag: pan', input('move', 'mouse', 1, 1), 'pan'],
  ['the mouse moves with no drag: nothing', input('move', 'mouse', 1, null), 'ignore'],
  ['the mouse button goes up while it holds the drag: the drag ends', input('up', 'mouse', 1, 1), 'end'],
  ['the mouse button goes up with no drag: nothing', input('up', 'mouse', 1, null), 'ignore'],
  ['the mouse leaves the box while it holds the drag: the drag ends (as mouseleave did)', input('leave', 'mouse', 1, 1), 'end'],
  ['the mouse leaves with no drag: nothing', input('leave', 'mouse', 1, null), 'ignore'],
  ['a finger lands with nothing dragging: the drag starts', input('down', 'touch', 2, null), 'start'],
  ['the finger that holds the drag moves: pan', input('move', 'touch', 2, 2), 'pan'],
  ['a finger moves with no drag: nothing', input('move', 'touch', 2, null), 'ignore'],
  ['another finger moves while the first holds the drag: nothing', input('move', 'touch', 3, 2), 'ignore'],
  ['a second finger lands while the first holds the drag (a pinch is the browser\'s): the drag ends, it does not start another', input('down', 'touch', 3, 2), 'end'],
  ['the finger that holds the drag lifts: the drag ends', input('up', 'touch', 2, 2), 'end'],
  ['another finger lifts while the first holds the drag: nothing', input('up', 'touch', 3, 2), 'ignore'],
  ['the browser cancels the holder (the finger turned into a page scroll or a pinch): the drag ends', input('cancel', 'touch', 2, 2), 'end'],
  ['the browser cancels another finger: nothing', input('cancel', 'touch', 3, 2), 'ignore'],
  ['a cancel with no drag: nothing', input('cancel', 'touch', 2, null), 'ignore'],
  ['the holding finger sends a leave (after its up, or while captured): nothing, the up and the cancel end the drag', input('leave', 'touch', 2, 2), 'ignore'],
  ['a pen goes down: the drag starts', input('down', 'pen', 4, null), 'start'],
  ['the pen moves while it holds the drag: pan', input('move', 'pen', 4, 4), 'pan'],
  ['the pen leaves the box while it holds the drag: the drag ends (a pen is not captured)', input('leave', 'pen', 4, 4), 'end'],
  ['the mouse moves while the pen holds the drag: nothing', input('move', 'mouse', 1, 4), 'ignore'],
  ['the mouse goes down while the pen holds the drag: the drag ends', input('down', 'mouse', 1, 4), 'end'],
  ['the mouse leaves the box while the pen holds the drag: nothing, the pen\'s drag goes on', input('leave', 'mouse', 1, 4), 'ignore'],
  ['a device that names no type goes down and leaves: read as a mouse (leave ends the drag)', input('leave', '', 5, 5), 'end'],
  ['a device that names no type moves while it holds the drag: pan', input('move', '', 5, 5), 'pan'],
  ['the pointer id 0 holds the drag (a falsy id is still an id)', input('move', 'touch', 0, 0), 'pan'],
  ['the pointer id 0 is a second pointer when another holds the drag', input('down', 'touch', 0, 2), 'end'],
  ['an event phase the rule does not know: nothing', input('wheel', 'mouse', 1, 1), 'ignore'],
];

const PHASES = ['down', 'move', 'up', 'cancel', 'leave'];
const TYPES = ['mouse', 'touch', 'pen', ''];
const IDS = [0, 1, 2, 3];
const HOLDERS = [null, 0, 1, 2, 3];

function disagreements(fn) {
  return SITUATIONS.filter(([, event, want]) => fn(event) !== want).map(([name, , want]) => `${name}: wanted ${want}`);
}

describe('The track pans with the pointer that holds the drag, and a second pointer ends it (T209)', () => {
  it('agrees with the table of situations', () => {
    assert.deepStrictEqual(disagreements(trackPointerAction), []);
    assert.deepStrictEqual([...new Set(SITUATIONS.map((s) => s[2]))].sort(), ['end', 'ignore', 'pan', 'start']);
  });

  it('keeps its invariants over phases x pointer types x ids x holders (brute force)', () => {
    let seen = 0;
    for (const phase of PHASES) for (const pointerType of TYPES) for (const pointerId of IDS) for (const activeId of HOLDERS) {
      const got = trackPointerAction({ phase, pointerType, pointerId, activeId });
      const holds = activeId !== null && activeId === pointerId;
      const where = `${phase} ${JSON.stringify(pointerType)} #${pointerId} holder ${activeId}`;
      seen++;
      // only a pointer-down starts a drag, and only with no other pointer holding one
      if (got === 'start') assert.ok(phase === 'down' && (activeId === null || holds), where);
      if (phase === 'down') assert.strictEqual(got, activeId !== null && !holds ? 'end' : 'start', where);
      // only the holder pans, and only by moving
      if (got === 'pan') assert.ok(phase === 'move' && holds, where);
      if (phase === 'move') assert.strictEqual(got, holds ? 'pan' : 'ignore', where);
      // a drag ends by its holder's up or cancel, by the leave of a pointer that is not a touch, or by another pointer going down: never by a move
      if (got === 'end') assert.ok(phase !== 'move', where);
      if (phase === 'up' || phase === 'cancel') assert.strictEqual(got, holds ? 'end' : 'ignore', where);
      if (phase === 'leave') assert.strictEqual(got, holds && pointerType !== 'touch' ? 'end' : 'ignore', where);
      // with no drag nothing but a pointer-down does anything
      if (activeId === null && phase !== 'down') assert.strictEqual(got, 'ignore', where);
    }
    assert.strictEqual(seen, PHASES.length * TYPES.length * IDS.length * HOLDERS.length);
  });
});

describe('The oracle can fail: mutated copies of utils/trackPointer.ts disagree with it (T209)', () => {
  const source = fs.readFileSync(path.join(path.dirname(fileURLToPath(import.meta.url)), '..', 'utils', 'trackPointer.ts'), 'utf-8');
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'funsuite-trackpointer-'));
  after(() => fs.rmSync(dir, { recursive: true, force: true }));
  let n = 0;
  const load = async (from, to) => {
    assert.ok(source.includes(from), `mutation anchor missing: ${from} (utils/trackPointer.ts no longer has this shape: the test above says why)`);
    const file = path.join(dir, `mutant-${n++}.ts`);
    fs.writeFileSync(file, source.replace(from, to));
    return import(pathToFileURL(file).href);
  };

  const MUTANTS = [
    ['a second pointer going down does not end the drag', "if (activeId !== null && !holds) return 'end';", ''],
    ['a second pointer going down is ignored', "if (activeId !== null && !holds) return 'end';", "if (activeId !== null && !holds) return 'ignore';"],
    ['a second pointer going down takes the drag over', "if (activeId !== null && !holds) return 'end';", "if (activeId !== null && !holds) return 'start';"],
    ['a pointer going down never starts a drag', "      return 'start';", "      return 'ignore';"],
    ['any pointer pans a drag it does not hold', "return holds ? 'pan' : 'ignore';", "return activeId !== null ? 'pan' : 'ignore';"],
    ['a pointer pans with no drag at all', "return holds ? 'pan' : 'ignore';", "return 'pan';"],
    ['a move never pans', "return holds ? 'pan' : 'ignore';", "return 'ignore';"],
    ['the up of another pointer ends the drag', "case 'up':\n    case 'cancel':\n      return holds ? 'end' : 'ignore';", "case 'up':\n    case 'cancel':\n      return activeId !== null ? 'end' : 'ignore';"],
    ['the up of the holder does not end the drag', "case 'up':\n    case 'cancel':\n      return holds ? 'end' : 'ignore';", "case 'cancel':\n      return holds ? 'end' : 'ignore';\n    case 'up':\n      return 'ignore';"],
    ['a cancel does not end the drag', "    case 'up':\n    case 'cancel':", "    case 'up':"],
    ['a leave never ends a drag', "return holds && pointerType !== 'touch' ? 'end' : 'ignore';", "return 'ignore';"],
    ['the leave of a finger ends its drag', "return holds && pointerType !== 'touch' ? 'end' : 'ignore';", "return holds ? 'end' : 'ignore';"],
    ['the leave of a pen does not end its drag', "return holds && pointerType !== 'touch' ? 'end' : 'ignore';", "return holds && pointerType === 'mouse' ? 'end' : 'ignore';"],
    ['the leave of a device with no type does not end its drag', "return holds && pointerType !== 'touch' ? 'end' : 'ignore';", "return holds && ['mouse', 'pen'].includes(pointerType) ? 'end' : 'ignore';"],
    ['a leave of another pointer ends the drag', "return holds && pointerType !== 'touch' ? 'end' : 'ignore';", "return activeId !== null && pointerType !== 'touch' ? 'end' : 'ignore';"],
    ['a falsy id is no id (pointer 0 never holds)', 'const holds = activeId !== null && activeId === pointerId;', 'const holds = !!activeId && activeId === pointerId;'],
    ['an unknown phase does something', "    default:\n      return 'ignore';", "    default:\n      return 'end';"],
  ];
  for (const [name, from, to] of MUTANTS) {
    it(`fails when ${name}`, async () => {
      const mutant = await load(from, to);
      assert.ok(disagreements(mutant.trackPointerAction).length > 0, `the oracle did not notice: ${name}`);
    });
  }
});
