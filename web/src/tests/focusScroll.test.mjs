import { describe, it } from 'node:test';
import assert from 'node:assert';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

import * as focus from '../utils/focusScroll.ts';

// T161, T797: `utils/focusScroll.ts` keeps a keyboard-focused control inside the scroller that cuts it (`revealFocused`, with `scroll-m-1.5` on the control). The rule that brought the current
// tab into the navigation strip when its page loaded (`revealInStrip`, T351) went with the strip: the view menu never scrolls (`utils/viewMenu.ts`, `viewMenu.test.mjs`).

const here = path.dirname(fileURLToPath(import.meta.url));
const source = fs.readFileSync(path.join(here, '..', 'utils', 'focusScroll.ts'), 'utf-8');

/** A fake focus event: the element reports whether the focus is a keyboard's and records the scroll it was asked for. */
const eventOf = (focusVisible) => {
  const scrolls = [];
  const currentTarget = { matches: (selector) => selector === ':focus-visible' && focusVisible, scrollIntoView: (options) => scrolls.push(options) };
  return { event: { currentTarget }, scrolls };
};

describe('A keyboard-focused control is brought into the scroller that cuts it (T161), and the navigation has no strip to reveal a tab in (T797)', () => {
  it('scrolls the control nearest, on both axes, for the keyboard only', () => {
    const keyboard = eventOf(true);
    focus.revealFocused(keyboard.event);
    assert.deepStrictEqual(keyboard.scrolls, [{ block: 'nearest', inline: 'nearest' }]);
    const pointer = eventOf(false);
    focus.revealFocused(pointer.event);
    assert.deepStrictEqual(pointer.scrolls, [], 'a click focuses the element too, and moves nothing');
    assert.match(source, /if \(el\.matches\(':focus-visible'\)\) el\.scrollIntoView\(\{ block: 'nearest', inline: 'nearest' \}\);/);
  });

  it('keeps no rule for a strip that is not there: the strip\'s reveal, its margin constant and its scroll are gone', () => {
    assert.deepStrictEqual(Object.keys(focus), ['revealFocused']);
    assert.doesNotMatch(source.replace(/\/\*[\s\S]*?\*\//g, ''), /revealInStrip|stripScrollFor|STRIP_REVEAL_MARGIN_PX|scrollLeft/);
  });
});
