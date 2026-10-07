// T189: which key the genomic track's window-level handler answers, and where. Pure functions (a key event described as plain
// data in, an action or null out), so the rule is tested without a browser (web/src/tests/trackKeys.test.mjs) and the canvas
// does not decide anything about a key itself (frontendGuidelines.test.mjs fails a handler that does).
//
// WCAG 2.2 SC 2.1.1 (Keyboard) and SC 2.1.4 (Character Key Shortcuts). The handler lives on `window`, because a track that was
// clicked or dragged leaves the focus on the page's body, where an element handler never hears it. It used to read every key
// anywhere on the BGC page: Space took the activation key from every focused button (an inspector tab did not select, a zoom
// button reset the view instead of zooming) and from the page's own scrolling, Ctrl / Cmd + `=` (the browser's page zoom)
// zoomed the track, and `+ = - _ 0` and the arrows acted whatever had the focus, including the page's text field and its
// scroll regions. The rule now:
//   - A key with Ctrl, Meta or Alt is the browser's or the system's: never an action (and the handler never calls
//     `preventDefault()`).
//   - Space and Enter are not track keys. A focused control owns them (a button activates, a gene arrow selects) and, on the page
//     itself, Space scrolls: reset is the `0` key and the Reset button.
//   - `+ = - _ 0` and Left / Right (previous / next BGC) act only while the focus is inside the track's card or on the page
//     itself (nothing focused: the body or the root element), never on a control outside the card, and not on a control whose
//     own use of the key they would take (a text field, a select, a slider; for the arrows also a tab, a radio, a menu item,
//     an option, a grid cell: a widget that moves along its items with them).
//   - A key that something has already handled (`defaultPrevented`) or that belongs to an input method (`isComposing`) is left.
// The focused gene arrow keeps its own keys: it stops Left / Right / Home / End / Enter / Space from reaching the window.

// camelCase on purpose: a string `zoom-in` is a class of a Tailwind plugin the project does not install, which the class scan of
// frontendGuidelines.test.mjs (T155 / T163) reads out of every string literal of the app.
export type TrackKeyAction = 'zoomIn' | 'zoomOut' | 'reset' | 'prev' | 'next';

/** Where a key was pressed, as plain data (`keyTargetOf` reads it from the event's target). */
export interface KeyTarget {
  /** Nothing has the focus: the event's target is the document, its root element or the body. */
  isPage: boolean;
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
  return event.target.isPage || event.target.inTrackCard ? action : null;
}

/** The page's own targets, as the handler sees them when nothing has the focus. Read when called, never at import. */
const pageTargets = (): readonly unknown[] => [document, document.documentElement, document.body];

/**
 * Describes where a key was pressed. The one place that reads an element: tag, role and editability are attributes of the
 * target itself (a focused control is its own target), the card is asked by `contains`. `page` is the list of targets that
 * mean "nothing has the focus" (the document, its root element and the body in a browser; a test passes its own).
 */
export function keyTargetOf(target: EventTarget | null, card: Node | null, page: readonly unknown[] = pageTargets()): KeyTarget {
  const el = (target ?? {}) as { tagName?: unknown; getAttribute?: (name: string) => string | null; isContentEditable?: unknown };
  const role = typeof el.getAttribute === 'function' ? (el.getAttribute('role') ?? '').trim().toLowerCase().split(/\s+/)[0] : '';
  return {
    isPage: target === null || page.includes(target),
    inTrackCard: card !== null && target !== null && card.contains(target as Node),
    tag: typeof el.tagName === 'string' ? el.tagName.toLowerCase() : '',
    role: role ? role : null,
    editable: el.isContentEditable === true,
  };
}
