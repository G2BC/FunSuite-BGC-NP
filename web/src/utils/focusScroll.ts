import type { FocusEvent } from 'react';

/**
 * Keeps a keyboard-focused control wholly inside the scroller that cuts it, with room for its ring (T161).
 *
 * Chrome treats an element as visible once 32 px of it are inside a scroller and does not move it when it takes the
 * focus, so a tab at the edge of the navbar's strip, or a link at the end of a table that scrolls sideways, stays
 * partly outside the scroller and its ring is cut with it. Put this on `onFocus` of such a control and give the control
 * `scroll-m-1.5` (6 px): the scroll margin is what leaves room for the 4 px of ring and offset inside the edge. Only the
 * keyboard moves anything: a click focuses the element too, and `:focus-visible` is false then.
 */
export function revealFocused(event: FocusEvent<HTMLElement>): void {
  const el = event.currentTarget;
  if (el.matches(':focus-visible')) el.scrollIntoView({ block: 'nearest', inline: 'nearest' });
}

/** The room `revealFocused` leaves between a revealed control and its scroller's edge: `scroll-m-1.5`, 6 px. */
export const STRIP_REVEAL_MARGIN_PX = 6;

/**
 * The `scrollLeft` that puts the span `[item.left, item.right]` wholly inside a sideways scroller, `margin` px from the nearer
 * edge, moving it by the least (T351). All numbers are viewport px: the scroller's visible span starts at `strip.left` and is
 * `strip.width` wide, `strip.scrollLeft` is where it is now. A span already inside, with its margin, leaves the scroll where it
 * is; one wider than the scroller is aligned to the left edge. The result is never negative (the browser clamps the other end).
 * Pure, so `focusScroll.test.mjs` checks it without a browser.
 */
export function stripScrollFor(
  strip: { left: number; width: number; scrollLeft: number },
  item: { left: number; right: number },
  margin: number = STRIP_REVEAL_MARGIN_PX,
): number {
  const room = strip.width - 2 * margin;
  const toLeft = item.left - (strip.left + margin);
  const toRight = item.right - (strip.left + strip.width - margin);
  if (item.right - item.left > room) return Math.max(0, strip.scrollLeft + toLeft);
  if (toLeft < 0) return Math.max(0, strip.scrollLeft + toLeft);
  if (toRight > 0) return strip.scrollLeft + toRight;
  return strip.scrollLeft;
}

/**
 * Brings `item` wholly into the sideways scroller `strip` when its page loads or changes (T351): the strip of the navigation holds
 * five step tabs and four more, wider than the header at every desktop width, and Chrome does not scroll a tab the page makes
 * current into view by itself, so the current tab of a window narrower than the strip could start out of sight. Only the strip's
 * own `scrollLeft` moves (never `scrollIntoView`, which can scroll the page too), instantly: nothing animates, so there is
 * nothing to switch off under `prefers-reduced-motion`.
 */
export function revealInStrip(strip: HTMLElement, item: HTMLElement): void {
  const box = strip.getBoundingClientRect();
  const at = item.getBoundingClientRect();
  const next = stripScrollFor(
    { left: box.left + strip.clientLeft, width: strip.clientWidth, scrollLeft: strip.scrollLeft },
    { left: at.left, right: at.right },
  );
  if (next !== strip.scrollLeft) strip.scrollLeft = next;
}
