import { describe, it, after } from 'node:test';
import assert from 'node:assert';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

import * as focus from '../utils/modalFocus.ts';

// T415: the completion dialog is a native modal <dialog>; `utils/modalFocus.ts` holds the two decisions it makes about the keyboard
// focus, pure so that they run without a browser: where Tab and Shift+Tab go inside it (the browser leaves a modal dialog for its own
// chrome after the last control, so the dialog wraps), and whether the focus goes back to the element that had it before it opened.
// The file checks the module three ways: a hand-written table, a sampler over random dialogs, and mutants of the module itself.

const here = path.dirname(fileURLToPath(import.meta.url));

/** Everything the battery expects of a copy of the module; returns what it got wrong (empty for the real one). */
function battery(mod) {
  const wrong = [];
  const check = (name, fn) => {
    try {
      fn();
    } catch (error) {
      wrong.push(`${name}: ${String(error.message).split('\n')[0]}`);
    }
  };

  check('Tab on the last control wraps to the first, Shift+Tab on the first wraps to the last', () => {
    assert.strictEqual(mod.tabWrap(4, 3, false), 'first');
    assert.strictEqual(mod.tabWrap(4, 0, true), 'last');
  });

  check('Tab and Shift+Tab in the middle are the browser\'s own step', () => {
    for (const index of [0, 1, 2]) assert.strictEqual(mod.tabWrap(4, index, false), null, `Tab from ${index}`);
    for (const index of [1, 2, 3]) assert.strictEqual(mod.tabWrap(4, index, true), null, `Shift+Tab from ${index}`);
  });

  check('the heading (focus on no tabbable control): Shift+Tab goes to the last control, Tab to the first', () => {
    assert.strictEqual(mod.tabWrap(4, -1, true), 'last');
    assert.strictEqual(mod.tabWrap(4, -1, false), 'first');
  });

  check('a dialog with one control keeps the focus on it both ways', () => {
    assert.strictEqual(mod.tabWrap(1, 0, false), 'first');
    assert.strictEqual(mod.tabWrap(1, 0, true), 'last');
  });

  check('a dialog with no tabbable control wraps nothing', () => {
    assert.strictEqual(mod.tabWrap(0, -1, false), null);
    assert.strictEqual(mod.tabWrap(0, -1, true), null);
    assert.strictEqual(mod.tabWrap(-3, 0, false), null);
  });

  check('over random dialogs the walk never leaves the controls and a full lap returns to where it began', () => {
    // simulate the browser's Tab inside a dialog of `count` controls, with the wrap deciding at the ends
    let seed = 20261022;
    const random = () => {
      seed = (seed * 1664525 + 1013904223) >>> 0;
      return seed / 2 ** 32;
    };
    for (let trial = 0; trial < 400; trial += 1) {
      const count = 1 + Math.floor(random() * 9);
      const shift = random() < 0.5;
      let index = Math.floor(random() * (count + 1)) - 1; // -1: the heading
      const first = index;
      const seen = new Set();
      for (let step = 0; step < count * 3 + 2; step += 1) {
        const wrap = mod.tabWrap(count, index, shift);
        if (wrap === 'first') index = 0;
        else if (wrap === 'last') index = count - 1;
        else index = shift ? index - 1 : index + 1; // the browser's own step, which stays inside by the rule above
        assert.ok(index >= 0 && index < count, `the focus left a ${count}-control dialog (${shift ? 'Shift+Tab' : 'Tab'} from ${first}, step ${step})`);
        seen.add(index);
      }
      assert.strictEqual(seen.size, count, `every control of a ${count}-control dialog is reached in a lap`);
    }
  });

  const opener = (over = {}) => ({ isConnected: true, isDocument: false, disabled: false, ...over });
  check('the focus returns to a control that is still in the page', () => {
    assert.strictEqual(mod.returnsToOpener(opener()), true);
  });
  check('the focus does not return to a control the page replaced while the dialog was open', () => {
    assert.strictEqual(mod.returnsToOpener(opener({ isConnected: false })), false);
  });
  check('the focus does not return to <body>, <html> or a disabled control, and nothing is no opener', () => {
    assert.strictEqual(mod.returnsToOpener(opener({ isDocument: true })), false);
    assert.strictEqual(mod.returnsToOpener(opener({ disabled: true })), false);
    assert.strictEqual(mod.returnsToOpener(null), false);
    assert.strictEqual(mod.returnsToOpener(undefined), false);
  });
  return wrong;
}

describe('The focus decisions of a modal dialog (T415)', () => {
  it('pass every check of the battery', () => {
    assert.deepStrictEqual(battery(focus), []);
  });
});

describe('The battery can fail: mutated copies of utils/modalFocus.ts disagree with it (T415)', () => {
  const source = fs.readFileSync(path.join(here, '..', 'utils', 'modalFocus.ts'), 'utf-8');
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'funsuite-modalfocus-'));
  after(() => fs.rmSync(dir, { recursive: true, force: true }));
  let n = 0;
  const load = async (from, to) => {
    assert.ok(source.includes(from), `mutation anchor missing: ${from} (utils/modalFocus.ts no longer has this shape)`);
    const folder = path.join(dir, `m${n++}`);
    fs.mkdirSync(folder);
    fs.writeFileSync(path.join(folder, 'modalFocus.ts'), source.replace(from, to));
    return import(pathToFileURL(path.join(folder, 'modalFocus.ts')).href);
  };
  const MUTANTS = [
    ['Tab on the last control does not wrap', "return index < 0 || index === count - 1 ? 'first' : null;", "return index < 0 ? 'first' : null;"],
    ['Tab on the last control goes to the last', "return index < 0 || index === count - 1 ? 'first' : null;", "return index < 0 || index === count - 1 ? 'last' : null;"],
    ['Tab from the heading is left to the browser', "return index < 0 || index === count - 1 ? 'first' : null;", "return index === count - 1 ? 'first' : null;"],
    ['Shift+Tab on the first control does not wrap', "return index <= 0 ? 'last' : null;", "return index < 0 ? 'last' : null;"],
    ['Shift+Tab from the heading leaves the dialog backwards', "return index <= 0 ? 'last' : null;", "return index === 0 ? 'last' : null;"],
    ['Shift+Tab always wraps', "return index <= 0 ? 'last' : null;", "return 'last';"],
    ['Tab always wraps', "return index < 0 || index === count - 1 ? 'first' : null;", "return 'first';"],
    ['the two keys are swapped', "if (shift) return index <= 0 ? 'last' : null;", "if (!shift) return index <= 0 ? 'last' : null;"],
    ['an empty dialog wraps', 'if (count <= 0) return null;', ''],
    ['the focus returns to a control that left the page', 'opener.isConnected && ', ''],
    ['the focus returns to <body>', '!opener.isDocument && ', ''],
    ['the focus returns to a disabled control', ' && !opener.disabled', ''],
    ['the focus returns to nothing', 'return !!opener && ', 'return '],
  ];
  for (const [name, from, to] of MUTANTS) {
    it(`notices: ${name}`, async () => {
      const mod = await load(from, to);
      let found;
      try {
        found = battery(mod);
      } catch (error) {
        found = [`the checks stopped: ${error.message}`];
      }
      assert.ok(found.length > 0, `the mutant "${name}" passed every check`);
    });
  }
});
