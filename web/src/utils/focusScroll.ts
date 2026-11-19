import type { FocusEvent } from 'react';

/**
 * Keeps a keyboard-focused control wholly inside the scroller that cuts it, with room for its ring (T161).
 *
 * Chrome treats an element as visible once 32 px of it are inside a scroller and does not move it when it takes the
 * focus, so a link at the end of a table that scrolls sideways, or a module at the edge of the assembly ribbon, stays
 * partly outside the scroller and its ring is cut with it. Put this on `onFocus` of such a control and give the control
 * `scroll-m-1.5` (6 px): the scroll margin is what leaves room for the 4 px of ring and offset inside the edge. Only the
 * keyboard moves anything: a click focuses the element too, and `:focus-visible` is false then.
 *
 * The navigation no longer has a strip that scrolls sideways (T797: the view menu puts what does not fit into `More`, `utils/viewMenu.ts`), so the rule that brought the
 * current tab into the strip when its page loaded (`revealInStrip`, T351) went with it.
 */
export function revealFocused(event: FocusEvent<HTMLElement>): void {
  const el = event.currentTarget;
  if (el.matches(':focus-visible')) el.scrollIntoView({ block: 'nearest', inline: 'nearest' });
}
