import { useCallback, useLayoutEffect, useRef } from 'react';
import type { KeyboardEvent, RefObject, SyntheticEvent } from 'react';
import { returnsToOpener, tabWrap } from './modalFocus';

/**
 * A native `<dialog>` opened with `showModal()` (T415, board decision 49, WCAG 2.2 SC 2.1.2 / 2.4.3 / 2.4.11, APG "Dialog (Modal)").
 *
 * Why the native element and not an ARIA `div`: `showModal()` puts the dialog in the top layer, above the sticky header and any
 * z-index (so T170's `scroll-padding-top` for the header does not apply to it and a control in it is never behind the header),
 * makes everything outside it inert (the browser does what `inert` on the page behind would, the skip link, the navbar and the
 * footer included, which a `div` rendered inside `<main>` could not do without a portal and an inert sibling per landmark), gives
 * it the dialog role and the modal state, and closes it on Escape. What the element does not do is decided here:
 *
 * - the focus moves to the heading when it opens (`titleRef`; the page gives it `tabIndex={-1}`). The dialog opens on a poll, not
 *   on a click, so the first control (Close) would take an Enter or Space the person was pressing for something else, and a long
 *   dialog starts at its beginning, which a screen reader reads from the name;
 * - Tab and Shift+Tab wrap inside it (`tabWrap`), because the browser leaves a modal dialog for its own chrome after the last
 *   control (what the person sees: the focus vanishes into the address bar);
 * - Escape (the `cancel` event) is handled here, not by the element, so that Escape, the Close button and a page that closes it
 *   all go through `close` and the focus goes back in one place;
 * - when it closes, the focus goes back to the element that had it before it opened if that element is still in the document
 *   (`returnsToOpener`), else to the page's `<main id="main-content">`, the skip link's target, without scrolling the page.
 */
const TABBABLE = 'a[href], button, input, select, textarea, summary, [tabindex]';

/** The controls of `root` the Tab key stops on, in the order the browser walks them (DOM order, no positive tabindex). */
export function tabbableIn(root: HTMLElement): HTMLElement[] {
  return [...root.querySelectorAll<HTMLElement>(TABBABLE)].filter(
    (el) => el.tabIndex >= 0 && !(el as HTMLButtonElement).disabled && !el.closest('[inert]') && el.getClientRects().length > 0,
  );
}

export interface ModalDialog {
  dialogRef: RefObject<HTMLDialogElement>;
  /** The element that takes the focus when the dialog opens: the heading, which is the dialog's name. */
  titleRef: RefObject<HTMLHeadingElement>;
  onCancel: (event: SyntheticEvent<HTMLDialogElement>) => void;
  onKeyDown: (event: KeyboardEvent<HTMLDialogElement>) => void;
}

/** `open` is the page's state; the dialog element is rendered only while it is true. `close` is what Escape and Close call. */
export function useModalDialog(open: boolean, close: () => void): ModalDialog {
  const dialogRef = useRef<HTMLDialogElement>(null);
  const titleRef = useRef<HTMLHeadingElement>(null);
  const openerRef = useRef<HTMLElement | null>(null);
  const wasOpen = useRef(false);

  // A layout effect: the dialog is modal and focused before the first frame in which it exists is painted, and the focus is back on
  // the page before the frame in which it is gone. React's development double-invoke finds it open the second time and leaves it be.
  useLayoutEffect(() => {
    if (open) {
      wasOpen.current = true;
      const dialog = dialogRef.current;
      if (dialog && !dialog.open) {
        openerRef.current = document.activeElement instanceof HTMLElement ? document.activeElement : null;
        dialog.showModal();
        titleRef.current?.focus();
      }
      return;
    }
    if (!wasOpen.current) return;
    wasOpen.current = false;
    const opener = openerRef.current;
    openerRef.current = null;
    const isDocument = opener === document.body || opener === document.documentElement;
    if (opener && returnsToOpener({ isConnected: opener.isConnected, isDocument, disabled: (opener as HTMLButtonElement).disabled === true })) {
      opener.focus();
    } else {
      document.getElementById('main-content')?.focus({ preventScroll: true });
    }
  }, [open]);

  const onCancel = useCallback(
    (event: SyntheticEvent<HTMLDialogElement>) => {
      event.preventDefault();
      close();
    },
    [close],
  );

  const onKeyDown = useCallback((event: KeyboardEvent<HTMLDialogElement>) => {
    if (event.key !== 'Tab' || event.altKey || event.ctrlKey || event.metaKey) return;
    const dialog = dialogRef.current;
    if (!dialog) return;
    const controls = tabbableIn(dialog);
    const active = document.activeElement instanceof HTMLElement ? document.activeElement : null;
    const wrap = tabWrap(controls.length, active ? controls.indexOf(active) : -1, event.shiftKey);
    if (wrap === null) return;
    event.preventDefault();
    controls[wrap === 'first' ? 0 : controls.length - 1]?.focus();
  }, []);

  return { dialogRef, titleRef, onCancel, onKeyDown };
}
