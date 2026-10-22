/**
 * The two decisions a modal dialog makes about the keyboard focus, pure so that `modalFocus.test.mjs` runs them without a browser
 * (T415, WCAG 2.2 SC 2.4.3 Focus Order, APG "Dialog (Modal)"): where Tab and Shift+Tab go inside the dialog, and where the focus
 * goes when it closes. The DOM half (finding the tabbable controls, calling `focus()`) is `useModalDialog.ts`.
 */

export type TabWrap = 'first' | 'last' | null;

/**
 * Where Tab (`shift` false) or Shift+Tab (`shift` true) goes when the dialog's `count` tabbable controls are in the order the
 * browser walks them and the focus is on control `index` (-1: the focus is on the dialog's heading, which takes the focus
 * when it opens but is no tab stop, or anywhere else in the dialog that is not a tabbable control). `'first'` / `'last'`: wrap
 * to that control; `null`: the browser's own step stays inside the dialog (everything outside it is inert), so it is left alone.
 * Tab from the heading is the browser's own step to the first control, so wrapping it to `'first'` changes nothing; Shift+Tab
 * from the heading would leave the dialog backwards, so it goes to the last control.
 */
export function tabWrap(count: number, index: number, shift: boolean): TabWrap {
  if (count <= 0) return null;
  if (shift) return index <= 0 ? 'last' : null;
  return index < 0 || index === count - 1 ? 'first' : null;
}

/** What `returnFocusTo` needs to know about the element that had the focus when the dialog opened. */
export interface FocusOpener {
  /** The element is still in the document (a button the page replaced while the dialog was open is not). */
  isConnected: boolean;
  /** `<body>` or `<html>`: the focus was on nothing in particular. */
  isDocument: boolean;
  disabled: boolean;
}

/**
 * Does the focus go back to the element that had it before the dialog opened? Only an element that is still in the document, is
 * a control that can take the focus and is neither the page nor disabled: otherwise (a poll opened the dialog while the focus
 * was on `<body>`, or the focused button was replaced by the completed job's buttons) it goes to the page's `<main>`.
 */
export function returnsToOpener(opener: FocusOpener | null | undefined): boolean {
  return !!opener && opener.isConnected && !opener.isDocument && !opener.disabled;
}
