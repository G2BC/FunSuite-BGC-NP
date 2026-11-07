// T209: which pointer the genomic track's drag pan answers, and when it stops. A pure function (a pointer event described as plain data in,
// an action out), so the rule is tested without a browser (web/src/tests/trackPointer.test.mjs) and the canvas decides nothing about a pointer
// itself (frontendGuidelines.test.mjs fails a handler that does).
//
// Until T209 the pan listened to mouse events only: a finger drag emits no `mousemove` while it moves, so on a phone the drag scrolled the page and the
// track could be zoomed with its buttons and sought with a tap on the minimap but not panned. The pan now listens to Pointer Events, which the mouse, a
// finger and a pen all send, and the box says what the browser may keep for itself (`touch-action: pan-y pinch-zoom`, the classes in
// GenomicTrackCanvas): a vertical drag still scrolls the page and the page's own pinch-zoom still works (WCAG 2.2 SC 1.4.4 asks for it), while a
// horizontal drag, which the browser would not use over this box, reaches the handlers and pans the view. The rule:
//   - One pointer holds the drag. The mouse starts it with any button, as the mouse events did; a touch or a pen starts it where it lands.
//   - A second pointer that goes down while one drags (a second finger: the start of a pinch the browser takes) ends the drag; it never starts one.
//   - Only the pointer that holds the drag pans it. A move of another pointer, or of any pointer when none holds the drag, is nothing.
//   - Pointer-up or pointer-cancel of the holder ends the drag (the browser cancels a finger that turned into a page scroll or a pinch).
//   - The mouse leaving the box ends its drag, as `mouseleave` did, and so does a pen's. A finger does not need to: a touch pointer is captured by the
//     element it landed on, so it sends no leave while it drags and a leave after its up or cancel changes nothing.
// The pan itself is `panView` of utils/trackLayout.ts: the view moves by the drag's distance in canvas px, one for one (T197).

export type PointerPhase = 'down' | 'move' | 'up' | 'cancel' | 'leave';

/** What the handler does with the event. */
export type TrackPointerAction = 'start' | 'pan' | 'end' | 'ignore';

/** A pointer event as plain data (`PointerEvent.pointerType` and `.pointerId`, the phase it came with, and who holds the drag now). */
export interface TrackPointerInput {
  phase: PointerPhase;
  /** `mouse`, `touch` or `pen`; any other value (the empty string of an unknown device) is read as a mouse. */
  pointerType: string;
  pointerId: number;
  /** The `pointerId` that holds the drag, or null when none does. */
  activeId: number | null;
}

export function trackPointerAction(input: TrackPointerInput): TrackPointerAction {
  const { phase, pointerType, pointerId, activeId } = input;
  const holds = activeId !== null && activeId === pointerId;
  switch (phase) {
    case 'down':
      // another pointer is already dragging: a second finger ends the drag (a pinch is the browser's), it does not take it over
      if (activeId !== null && !holds) return 'end';
      return 'start';
    case 'move':
      return holds ? 'pan' : 'ignore';
    case 'up':
    case 'cancel':
      return holds ? 'end' : 'ignore';
    case 'leave':
      // a finger's leave comes after its up or cancel (it is captured while it drags): nothing to end that is not ended
      return holds && pointerType !== 'touch' ? 'end' : 'ignore';
    default:
      return 'ignore';
  }
}
