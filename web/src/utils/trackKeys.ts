// T189 / T206: which key the genomic track's window-level handler answers, and where. Pure functions (a key event described as
// plain data in, an action or null out), so the rule is tested without a browser (web/src/tests/trackKeys.test.mjs) and the canvas
// does not decide anything about a key itself (frontendGuidelines.test.mjs fails a handler that does).
//
// WCAG 2.2 SC 2.1.1 (Keyboard) and SC 2.1.4 (Character Key Shortcuts). The handler used to read every key anywhere on the BGC
// page: Space took the activation key from every focused button (an inspector tab did not select, a zoom button reset the view
// instead of zooming) and from the page's own scrolling, Ctrl / Cmd + `=` (the browser's page zoom) zoomed the track, and
// `+ = - _ 0` and the arrows acted whatever had the focus, including the page's text field and its scroll regions (T189). Then it
// still acted with nothing focused (the page's body), so a dictated "zero" or "minus" zoomed the track while the person was
// reading elsewhere: SC 2.1.4 asks for a shortcut that is off, remappable or active only while its component has the focus (T206).
// The rule now:
//   - A key with Ctrl, Meta or Alt is the browser's or the system's: never an action (and the handler never calls
//     `preventDefault()`).
//   - Space and Enter are not track keys. A focused control owns them (a button activates, a gene arrow selects) and, on the page
//     itself, Space scrolls: reset is the `0` key and the Reset button.
//   - `+ = - _ 0` and Left / Right (previous / next BGC) act only while the focus is inside the track's card, the card itself
//     included (it takes the focus when it is clicked: `tabIndex={-1}`, so a click or a drag on the canvas, which is no focusable
//     element, leaves the focus on the card and not on <main>, the skip link's target, which is outside it). With nothing focused,
//     or the focus anywhere else on the page, they do nothing. Not on a control whose own use of the key they would take either (a
//     text field, a select, a slider; for the arrows also a tab, a radio, a menu item, an option, a grid cell: a widget that moves
//     along its items with them).
//   - A key that something has already handled (`defaultPrevented`) or that belongs to an input method (`isComposing`) is left.
// The focused gene arrow keeps its own keys: it stops Left / Right / Home / End / Enter / Space from reaching the window.

// camelCase on purpose: a string `zoom-in` is a class of a Tailwind plugin the project does not install, which the class scan of
// frontendGuidelines.test.mjs (T155 / T163) reads out of every string literal of the app.
export type TrackKeyAction = 'zoomIn' | 'zoomOut' | 'reset' | 'prev' | 'next';

/** Where a key was pressed, as plain data (`keyTargetOf` reads it from the event's target). */
export interface KeyTarget {
  /** The target is inside the track's card (the card itself counts). */
  inTrackCard: boolean;
  /** Lower-case tag name, '' for the document. */
  tag: string;
  /** The first token of the `role` attribute, lower case, or null. */
  role: string | null;
  /** The target is a contenteditable host or sits in one. */
  editable: boolean;
}

export interface TrackKeyEvent {
  key: string;
  ctrlKey: boolean;
  metaKey: boolean;
  altKey: boolean;
  isComposing?: boolean;
  defaultPrevented?: boolean;
  target: KeyTarget;
}

// `Map`, not an object: a key named `constructor` or `toString` must not find a function on a prototype.
const ACTION_OF_KEY: ReadonlyMap<string, TrackKeyAction> = new Map([
  ['+', 'zoomIn'],
  ['=', 'zoomIn'],
  ['-', 'zoomOut'],
  ['_', 'zoomOut'],
  ['0', 'reset'],
  ['ArrowLeft', 'prev'],
  ['ArrowRight', 'next'],
]);

// Elements and roles that take every one of these keys for themselves (typing, type-ahead, a slider's value) ...
const TYPING_TAGS: ReadonlySet<string> = new Set(['input', 'textarea', 'select']);
const TYPING_ROLES: ReadonlySet<string> = new Set(['textbox', 'searchbox', 'combobox', 'spinbutton', 'listbox', 'slider']);
// ... and widgets that move between their items with the arrow keys (the ARIA authoring patterns for tabs, radio groups, menus,
// listboxes, trees and grids), which also keep Left / Right.
const ARROW_ROLES: ReadonlySet<string> = new Set([
  'tab',
  'radio',
  'menuitem',
  'menuitemcheckbox',
  'menuitemradio',
  'option',
  'treeitem',
  'gridcell',
  'separator',
]);

/** True when the target uses `key` for itself, so the track must not take it. */
export function targetOwnsKey(target: KeyTarget, key: string): boolean {
  if (target.editable || TYPING_TAGS.has(target.tag) || (target.role !== null && TYPING_ROLES.has(target.role))) return true;
  return (key === 'ArrowLeft' || key === 'ArrowRight') && target.role !== null && ARROW_ROLES.has(target.role);
}

/** The action a key press means for the track, or null when the track must leave it alone. */
export function trackKeyAction(event: TrackKeyEvent): TrackKeyAction | null {
  if (event.ctrlKey || event.metaKey || event.altKey) return null;
  if (event.isComposing || event.defaultPrevented) return null;
  const action = ACTION_OF_KEY.get(event.key);
  if (action === undefined) return null;
  if (targetOwnsKey(event.target, event.key)) return null;
  return event.target.inTrackCard ? action : null;
}

/**
 * Describes where a key was pressed. The one place that reads an element: tag, role and editability are attributes of the
 * target itself (a focused control is its own target), the card is asked by `contains`. A key with nothing focused has the body,
 * the root element or the document for its target, none of which is in the card.
 */
export function keyTargetOf(target: EventTarget | null, card: Node | null): KeyTarget {
  const el = (target ?? {}) as { tagName?: unknown; getAttribute?: (name: string) => string | null; isContentEditable?: unknown };
  const role = typeof el.getAttribute === 'function' ? (el.getAttribute('role') ?? '').trim().toLowerCase().split(/\s+/)[0] : '';
  return {
    inTrackCard: card !== null && target !== null && card.contains(target as Node),
    tag: typeof el.tagName === 'string' ? el.tagName.toLowerCase() : '',
    role: role ? role : null,
    editable: el.isContentEditable === true,
  };
}
