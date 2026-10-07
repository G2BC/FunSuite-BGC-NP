// T189: which key the genomic track answers, and where (utils/trackKeys), as a pure rule checked without a browser.
// The oracle below is a table written down by hand, target by target ("does this place let `+ = - _ 0` through, and does it let
// the arrows through"), not a second copy of the function; it is run over keys x modifier combinations x input-method and
// already-handled flags x every kind of place a key can be pressed, and then, to prove the oracle can fail, over mutated copies
// of the module (each mutant must disagree with the table somewhere).
import { after, describe, it } from 'node:test';
import assert from 'node:assert';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

import { keyTargetOf, targetOwnsKey, trackKeyAction } from '../utils/trackKeys.ts';

const target = (over) => ({ isPage: false, inTrackCard: false, tag: 'div', role: null, editable: false, ...over });
const page = (tag) => target({ isPage: true, tag });
const card = (tag, role = null, over = {}) => target({ inTrackCard: true, tag, role, ...over });
const outside = (tag, role = null, over = {}) => target({ tag, role, ...over });

// name, target, lets `+ = - _ 0` through, lets Left / Right through. "Through" means the track acts: only on the page itself or
// inside the track's card, and never on a place that uses the key for itself.
const PLACES = [
  ['page: body', page('body'), true, true],
  ['page: root element', page('html'), true, true],
  ['page: the document', page(''), true, true],
  ['card: the card itself', card('div'), true, true],
  ['card: the canvas svg', card('svg'), true, true],
  ['card: a gene arrow (role=button)', card('g', 'button'), true, true],
  ['card: a button', card('button'), true, true],
  ['card: a link', card('a'), true, true],
  ['card: a text field', card('input'), false, false],
  ['card: a textarea', card('textarea'), false, false],
  ['card: a select', card('select'), false, false],
  ['card: a contenteditable host', card('div', null, { editable: true }), false, false],
  ['card: role=textbox', card('div', 'textbox'), false, false],
  ['card: role=searchbox', card('div', 'searchbox'), false, false],
  ['card: role=combobox', card('div', 'combobox'), false, false],
  ['card: role=spinbutton', card('div', 'spinbutton'), false, false],
  ['card: role=listbox', card('div', 'listbox'), false, false],
  ['card: role=slider', card('div', 'slider'), false, false],
  ['card: role=tab', card('button', 'tab'), true, false],
  ['card: role=radio', card('div', 'radio'), true, false],
  ['card: role=menuitem', card('div', 'menuitem'), true, false],
  ['card: role=menuitemcheckbox', card('div', 'menuitemcheckbox'), true, false],
  ['card: role=menuitemradio', card('div', 'menuitemradio'), true, false],
  ['card: role=option', card('div', 'option'), true, false],
  ['card: role=treeitem', card('div', 'treeitem'), true, false],
  ['card: role=gridcell', card('div', 'gridcell'), true, false],
  ['card: role=separator', card('div', 'separator'), true, false],
  ['outside: a button', outside('button'), false, false],
  ['outside: an inspector tab', outside('button', 'tab'), false, false],
  ['outside: Prev / Next BGC', outside('button'), false, false],
  ['outside: a table row', outside('tr', 'row'), false, false],
  ['outside: a scroll region', outside('div', 'region'), false, false],
  ['outside: a link', outside('a'), false, false],
  ['outside: main (tabindex -1)', outside('main'), false, false],
  ['outside: a div with a tab stop', outside('div'), false, false],
  ['outside: a text field', outside('input'), false, false],
  ['outside: a select', outside('select'), false, false],
  ['outside: a contenteditable host', outside('div', null, { editable: true }), false, false],
  ['outside: role=slider', outside('div', 'slider'), false, false],
];

const KEYS = ['+', '=', '-', '_', '0', ' ', 'Enter', 'ArrowLeft', 'ArrowRight', 'ArrowUp', 'ArrowDown', 'Home', 'End', 'Escape', 'Tab', 'a', '1', ')', 'Process', 'Dead', 'constructor', '__proto__', 'toString', ''];
const ACTION = { '+': 'zoomIn', '=': 'zoomIn', '-': 'zoomOut', _: 'zoomOut', 0: 'reset', ArrowLeft: 'prev', ArrowRight: 'next' };
const ARROWS = new Set(['ArrowLeft', 'ArrowRight']);
const MODIFIERS = [0, 1, 2, 3, 4, 5, 6, 7].map((n) => ({ ctrlKey: !!(n & 1), metaKey: !!(n & 2), altKey: !!(n & 4) }));

// The table's answer.
function expected(key, mods, flags, [, , chars, arrows]) {
  if (mods.ctrlKey || mods.metaKey || mods.altKey) return null;
  if (flags.isComposing || flags.defaultPrevented) return null;
  if (!Object.hasOwn(ACTION, key)) return null;
  return (ARROWS.has(key) ? arrows : chars) ? ACTION[key] : null;
}

/** Every disagreement between `fn` and the table over the whole product (an empty list is agreement). */
function disagreements(fn) {
  const out = [];
  for (const place of PLACES) {
    for (const key of KEYS) {
      for (const mods of MODIFIERS) {
        for (const flags of [{}, { isComposing: true }, { defaultPrevented: true }, { isComposing: false, defaultPrevented: false }]) {
          const got = fn({ key, ...mods, ...flags, target: place[1] });
          const want = expected(key, mods, flags, place);
          if (got !== want) out.push(`${place[0]} | ${JSON.stringify(key)} | ${JSON.stringify(mods)} | ${JSON.stringify(flags)}: got ${got}, wanted ${want}`);
        }
      }
    }
  }
  return out;
}

describe('The track answers a key only where the track owns it (T189)', () => {
  it('agrees with the table over keys x modifiers x flags x places (brute force)', () => {
    const wrong = disagreements(trackKeyAction);
    assert.deepStrictEqual(wrong.slice(0, 5), [], `${wrong.length} disagreements`);
    // The product is not trivial: both kinds of answer occur.
    const answers = new Set();
    for (const place of PLACES) for (const key of KEYS) answers.add(trackKeyAction({ key, ctrlKey: false, metaKey: false, altKey: false, target: place[1] }));
    assert.deepStrictEqual([...answers].map(String).sort(), ['next', 'null', 'prev', 'reset', 'zoomIn', 'zoomOut']);
  });

  it('never reads Space or Enter, anywhere: a focused control owns them and the page scrolls with Space', () => {
    for (const [, place] of PLACES) {
      for (const key of [' ', 'Enter']) assert.strictEqual(trackKeyAction({ key, ctrlKey: false, metaKey: false, altKey: false, target: place }), null);
    }
  });

  it('leaves the browser\'s zoom shortcuts (Ctrl / Cmd / Alt with = - 0 +) alone on every place', () => {
    for (const [, place] of PLACES) {
      for (const key of ['=', '+', '-', '_', '0', 'ArrowLeft', 'ArrowRight']) {
        for (const mods of [{ ctrlKey: true }, { metaKey: true }, { altKey: true }, { ctrlKey: true, altKey: true }]) {
          assert.strictEqual(trackKeyAction({ key, ctrlKey: false, metaKey: false, altKey: false, ...mods, target: place }), null);
        }
      }
    }
  });

  it('keeps the shortcuts of the focus on the page and in the card, and takes them from nowhere else', () => {
    const press = (t, key) => trackKeyAction({ key, ctrlKey: false, metaKey: false, altKey: false, target: t });
    assert.strictEqual(press(page('body'), '+'), 'zoomIn');
    assert.strictEqual(press(card('button'), '-'), 'zoomOut');
    assert.strictEqual(press(card('g', 'button'), '0'), 'reset');
    assert.strictEqual(press(card('div'), 'ArrowRight'), 'next');
    assert.strictEqual(press(outside('button', 'tab'), '+'), null);
    assert.strictEqual(press(outside('div', 'region'), 'ArrowRight'), null);
    assert.strictEqual(press(outside('input'), '='), null);
  });

  it('exposes what a target owns: typing places own every shortcut key, widgets that move by arrows own the arrows', () => {
    assert.strictEqual(targetOwnsKey(card('input'), '+'), true);
    assert.strictEqual(targetOwnsKey(card('div', null, { editable: true }), '0'), true);
    assert.strictEqual(targetOwnsKey(card('div', 'tab'), 'ArrowLeft'), true);
    assert.strictEqual(targetOwnsKey(card('div', 'tab'), '+'), false);
    assert.strictEqual(targetOwnsKey(card('button'), 'ArrowLeft'), false);
  });
});

describe('keyTargetOf reads a target the way the rule needs it (T189)', () => {
  const element = (tagName, attrs = {}, extra = {}) => ({ tagName, getAttribute: (n) => (n in attrs ? attrs[n] : null), ...extra });
  const body = element('BODY');
  const root = element('HTML');
  const doc = {};
  const pageList = [doc, root, body];
  const cardEl = element('DIV');
  const inside = element('BUTTON', { role: 'tab' });
  const cardNode = { contains: (n) => n === cardEl || n === inside };

  it('lower-cases the tag and takes the first token of the role', () => {
    assert.deepStrictEqual(keyTargetOf(inside, cardNode, pageList), { isPage: false, inTrackCard: true, tag: 'button', role: 'tab', editable: false });
    assert.strictEqual(keyTargetOf(element('DIV', { role: '  Menuitem  Button' }), null, pageList).role, 'menuitem');
    assert.strictEqual(keyTargetOf(element('DIV', { role: '' }), null, pageList).role, null);
    assert.strictEqual(keyTargetOf(element('DIV'), null, pageList).role, null);
  });

  it('knows the page itself: the body, the root element, the document, and no target at all', () => {
    for (const t of [body, root, doc, null]) assert.strictEqual(keyTargetOf(t, cardNode, pageList).isPage, true);
    assert.strictEqual(keyTargetOf(inside, cardNode, pageList).isPage, false);
  });

  it('asks the card whether the target is inside it, the card itself included, and never when there is no card', () => {
    assert.strictEqual(keyTargetOf(cardEl, cardNode, pageList).inTrackCard, true);
    assert.strictEqual(keyTargetOf(element('A'), cardNode, pageList).inTrackCard, false);
    assert.strictEqual(keyTargetOf(inside, null, pageList).inTrackCard, false);
    assert.strictEqual(keyTargetOf(null, cardNode, pageList).inTrackCard, false);
  });

  it('reads editability and tolerates a target that is no element', () => {
    assert.strictEqual(keyTargetOf(element('DIV', {}, { isContentEditable: true }), null, pageList).editable, true);
    assert.strictEqual(keyTargetOf(element('DIV', {}, { isContentEditable: false }), null, pageList).editable, false);
    assert.deepStrictEqual(keyTargetOf(doc, null, pageList), { isPage: true, inTrackCard: false, tag: '', role: null, editable: false });
  });
});

describe('The oracle can fail: mutated copies of utils/trackKeys.ts disagree with it (T189)', () => {
  const source = fs.readFileSync(path.join(path.dirname(fileURLToPath(import.meta.url)), '..', 'utils', 'trackKeys.ts'), 'utf-8');
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'funsuite-trackkeys-'));
  after(() => fs.rmSync(dir, { recursive: true, force: true }));
  let n = 0;
  const load = async (from, to) => {
    assert.ok(source.includes(from), `mutation anchor missing: ${from} (utils/trackKeys.ts no longer has this shape: the test above says why)`);
    const file = path.join(dir, `mutant-${n++}.ts`);
    fs.writeFileSync(file, source.replace(from, to));
    return import(pathToFileURL(file).href);
  };

  const MUTANTS = [
    ['Ctrl is read as a shortcut', 'event.ctrlKey || event.metaKey || event.altKey', 'event.metaKey || event.altKey'],
    ['Cmd is read as a shortcut', 'event.ctrlKey || event.metaKey || event.altKey', 'event.ctrlKey || event.altKey'],
    ['Alt is read as a shortcut', 'event.ctrlKey || event.metaKey || event.altKey', 'event.ctrlKey || event.metaKey'],
    ['an input method\'s key is read', 'if (event.isComposing || event.defaultPrevented) return null;', 'if (event.defaultPrevented) return null;'],
    ['a key already handled is read', 'if (event.isComposing || event.defaultPrevented) return null;', 'if (event.isComposing) return null;'],
    ['Space resets the view', "['0', 'reset'],", "['0', 'reset'],\n  [' ', 'reset'],"],
    ['Enter resets the view', "['0', 'reset'],", "['0', 'reset'],\n  ['Enter', 'reset'],"],
    ['the keys act wherever the focus is', 'return event.target.isPage || event.target.inTrackCard ? action : null;', 'return action;'],
    ['the keys act only on the page itself', 'return event.target.isPage || event.target.inTrackCard ? action : null;', 'return event.target.isPage ? action : null;'],
    ['the keys act only inside the card', 'return event.target.isPage || event.target.inTrackCard ? action : null;', 'return event.target.inTrackCard ? action : null;'],
    ['a field keeps nothing', 'if (targetOwnsKey(event.target, event.key)) return null;', ''],
    ['a select does not own the keys', "new Set(['input', 'textarea', 'select'])", "new Set(['input', 'textarea'])"],
    ['a contenteditable host does not own the keys', 'if (target.editable || ', 'if ('],
    ['a slider does not own the keys', "'listbox', 'slider']", "'listbox']"],
    ['a tab does not own the arrows', "  'tab',\n  'radio',", "  'radio',"],
    ['a gridcell does not own the arrows', "  'gridcell',\n", ''],
    ['the arrows are every widget\'s', "return (key === 'ArrowLeft' || key === 'ArrowRight') && target.role !== null && ARROW_ROLES.has(target.role);", 'return false;'],
    ['the left arrow is next', "['ArrowLeft', 'prev'],", "['ArrowLeft', 'next'],"],
    ['= zooms out', "['=', 'zoomIn'],", "['=', 'zoomOut'],"],
    ['0 does nothing', "  ['0', 'reset'],\n", ''],
    ['an object lookup finds a prototype function', 'ACTION_OF_KEY.get(event.key)', '({ ...Object.fromEntries(ACTION_OF_KEY) })[event.key]'],
  ];
  for (const [name, from, to] of MUTANTS) {
    it(`fails when ${name}`, async () => {
      const mutant = await load(from, to);
      assert.ok(disagreements(mutant.trackKeyAction).length > 0, `the oracle did not notice: ${name}`);
    });
  }
});
