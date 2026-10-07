// T189 / T206: which key the genomic track answers, and where (utils/trackKeys), as a pure rule checked without a browser.
// The oracle below is a table written down by hand, target by target ("does this place let `+ = - _ 0` through, and does it let
// the arrows through"), not a second copy of the function; it is run over keys x modifier combinations x input-method and
// already-handled flags x every kind of place a key can be pressed, and then, to prove the oracle can fail, over mutated copies
// of the module (each mutant must disagree with the table somewhere). Since T206 the track answers only inside its card: a key
// with nothing focused (the body, the root element, the document) is the page's, WCAG 2.2 SC 2.1.4.
import { after, describe, it } from 'node:test';
import assert from 'node:assert';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

import { keyTargetOf, targetOwnsKey, trackKeyAction } from '../utils/trackKeys.ts';

const target = (over) => ({ inTrackCard: false, tag: 'div', role: null, editable: false, ...over });
// Nothing focused: the key's target is the body, the root element or the document, none of them in the card.
const page = (tag) => target({ tag });
const card = (tag, role = null, over = {}) => target({ inTrackCard: true, tag, role, ...over });
const outside = (tag, role = null, over = {}) => target({ tag, role, ...over });

// name, target, lets `+ = - _ 0` through, lets Left / Right through. "Through" means the track acts: only inside the track's card
// (the card itself included), and never on a place that uses the key for itself.
const PLACES = [
  ['nothing focused: body', page('body'), false, false],
  ['nothing focused: root element', page('html'), false, false],
  ['nothing focused: the document', page(''), false, false],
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

  it('acts only in the card: with nothing focused the character keys and the arrows belong to the page (SC 2.1.4)', () => {
    const press = (t, key) => trackKeyAction({ key, ctrlKey: false, metaKey: false, altKey: false, target: t });
    for (const t of [page('body'), page('html'), page('')]) {
      for (const key of ['+', '=', '-', '_', '0', 'ArrowLeft', 'ArrowRight']) assert.strictEqual(press(t, key), null, `${t.tag || 'document'} ${key}`);
    }
    assert.strictEqual(press(card('div'), '+'), 'zoomIn', 'the card itself, which a click focuses');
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
  const cardEl = element('DIV');
  const inside = element('BUTTON', { role: 'tab' });
  const cardNode = { contains: (n) => n === cardEl || n === inside };

  it('lower-cases the tag and takes the first token of the role', () => {
    assert.deepStrictEqual(keyTargetOf(inside, cardNode), { inTrackCard: true, tag: 'button', role: 'tab', editable: false });
    assert.strictEqual(keyTargetOf(element('DIV', { role: '  Menuitem  Button' }), null).role, 'menuitem');
    assert.strictEqual(keyTargetOf(element('DIV', { role: '' }), null).role, null);
    assert.strictEqual(keyTargetOf(element('DIV'), null).role, null);
  });

  it('puts the page itself outside the card: the body, the root element, the document, and no target at all', () => {
    for (const t of [body, root, doc, null]) assert.strictEqual(keyTargetOf(t, cardNode).inTrackCard, false);
    assert.strictEqual(keyTargetOf(inside, cardNode).inTrackCard, true);
    // `isPage` is gone with the body case (T206): a target is in the card or it is not.
    assert.ok(!('isPage' in keyTargetOf(body, cardNode)));
  });

  it('asks the card whether the target is inside it, the card itself included, and never when there is no card', () => {
    assert.strictEqual(keyTargetOf(cardEl, cardNode).inTrackCard, true);
    assert.strictEqual(keyTargetOf(element('A'), cardNode).inTrackCard, false);
    assert.strictEqual(keyTargetOf(inside, null).inTrackCard, false);
    assert.strictEqual(keyTargetOf(null, cardNode).inTrackCard, false);
  });

  it('reads editability and tolerates a target that is no element', () => {
    assert.strictEqual(keyTargetOf(element('DIV', {}, { isContentEditable: true }), null).editable, true);
    assert.strictEqual(keyTargetOf(element('DIV', {}, { isContentEditable: false }), null).editable, false);
    assert.deepStrictEqual(keyTargetOf(doc, null), { inTrackCard: false, tag: '', role: null, editable: false });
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
    ['the keys act wherever the focus is', 'return event.target.inTrackCard ? action : null;', 'return action;'],
    ['the keys act only outside the card', 'return event.target.inTrackCard ? action : null;', 'return event.target.inTrackCard ? null : action;'],
    // The body case of T189, back: nothing focused counts again (the body, the root element and the document are the tags '' / html / body).
    ['the body counts again (nothing focused acts)', 'return event.target.inTrackCard ? action : null;', "return event.target.inTrackCard || ['', 'html', 'body'].includes(event.target.tag) ? action : null;"],
    ['the body counts again for the arrows only', 'return event.target.inTrackCard ? action : null;', "return event.target.inTrackCard || (event.target.tag === 'body' && event.key.startsWith('Arrow')) ? action : null;"],
    ['the page\'s <main> counts as the card', 'return event.target.inTrackCard ? action : null;', "return event.target.inTrackCard || event.target.tag === 'main' ? action : null;"],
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

  // keyTargetOf is the other half of the rule (where a key was pressed): a few places, each with the answer it must give.
  const element = (tagName, attrs = {}) => ({ tagName, getAttribute: (n) => (n in attrs ? attrs[n] : null) });
  const cardEl = element('DIV');
  const inner = element('BUTTON');
  const cardNode = { contains: (n) => n === cardEl || n === inner };
  const TARGET_CASES = [
    ['the card itself', cardEl, cardNode, true],
    ['a control inside the card', inner, cardNode, true],
    ['the body', element('BODY'), cardNode, false],
    ['the root element', element('HTML'), cardNode, false],
    ['the document', {}, cardNode, false],
    ['no target', null, cardNode, false],
    ['a control outside the card', element('A'), cardNode, false],
    ['a control when there is no card', inner, null, false],
  ];
  const targetDisagreements = (fn) => TARGET_CASES.filter(([, t, c, want]) => fn(t, c).inTrackCard !== want).map(([name]) => name);
  it('keyTargetOf agrees with the places above', () => assert.deepStrictEqual(targetDisagreements(keyTargetOf), []));
  const TARGET_MUTANTS = [
    ['a target with no card is in the card', 'inTrackCard: card !== null && target !== null && card.contains(target as Node),', 'inTrackCard: card === null || target === null || card.contains(target as Node),'],
    ['no target is in the card', 'inTrackCard: card !== null && target !== null && card.contains(target as Node),', 'inTrackCard: card !== null && (target === null || card.contains(target as Node)),'],
    ['every target is in the card', 'inTrackCard: card !== null && target !== null && card.contains(target as Node),', 'inTrackCard: card !== null,'],
    ['the card is never asked', 'inTrackCard: card !== null && target !== null && card.contains(target as Node),', 'inTrackCard: false,'],
    ['the page is in the card', 'inTrackCard: card !== null && target !== null && card.contains(target as Node),', "inTrackCard: card !== null && (target === null || (target as { tagName?: string }).tagName === undefined || card.contains(target as Node)),"],
  ];
  for (const [name, from, to] of TARGET_MUTANTS) {
    it(`keyTargetOf fails when ${name}`, async () => {
      const mutant = await load(from, to);
      assert.ok(targetDisagreements(mutant.keyTargetOf).length > 0, `the cases did not notice: ${name}`);
    });
  }
});
