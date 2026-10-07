/**
 * Where the labels of a figure's marks go, when a label is a box of its own size that must not cover a mark or another label
 * (T187). Pure: marks and sizes in, boxes out, so the rule is tested without a browser (web/src/tests/labelPlacement.test.mjs).
 * The 1-D rule of the Track (`utils/trackLabels`: right or left of a marker) has no counterpart here because the GCF network is
 * 2-D: a family label may sit anywhere around its circle.
 *
 * Everything is in one unit, the figure's drawing units; a caller that writes its sizes in CSS px (a label's box from
 * `utils/svgText` `monoTextBox`, the gap, the clearance) multiplies them by `svgTextMetrics(...).unitsPerPx` before it asks.
 *
 * A label NAMES an `anchor` disc and keeps `gap` from it. Its candidate boxes are the ones that touch that distance, one per
 * direction around the anchor, the preferred `towards` first and then the neighbouring directions alternately, each one a first
 * time at the gap and then further out (`reach`: multiples of the label's height, a line by default); a box that overruns the
 * bounds is slid back inside them, by no more than leaves it within a line of where it was (a circle outside the bounds gets no
 * label). The first candidate that is free wins, where free means: inside the bounds, `gap` from its
 * anchor, `clearance` from every disc (a node) and every box (a label placed before it, a fixed one) and, if it can be had, not
 * over a `soft` disc (another family's circle: a label may cross one when nothing else is free, never a node). A label that has
 * no free candidate gets `null` and is not drawn, unless it is `force`d (the label of the family or node the person is pointing
 * at): then it takes the candidate that covers the least (the deepest overlap with a disc or a box, summed), the earliest of
 * equals, because an active state must read.
 *
 * Requests are placed in the order given, each against the boxes before it, so the answer does not depend on hover state when
 * the caller lists the resting labels first and the active ones in a second call.
 */

export interface Rect {
  x1: number;
  y1: number;
  x2: number;
  y2: number;
}

export interface Disc {
  x: number;
  y: number;
  r: number;
}

export interface LabelRequest {
  id: string;
  /** The label's box, halo included (`monoTextBox`). */
  width: number;
  height: number;
  /** What the label names: it keeps `gap` from this disc. */
  anchor: Disc;
  /** The direction tried first, in radians (y is down: -PI / 2 is above the anchor). */
  towards: number;
  /** Draw the label even when nothing is free (see above). */
  force?: boolean;
}

export interface PlacementOptions {
  /** The area every label must stay inside (the figure's visible window). */
  bounds: Rect;
  /** Marks no label may cover (the nodes). */
  discs: ReadonlyArray<Disc>;
  /** Labels already placed, or any fixed box, that no label may cover. */
  boxes?: ReadonlyArray<Rect>;
  /** Marks a label avoids when it can (the other families' circles), and crosses when it cannot. */
  soft?: ReadonlyArray<Disc>;
  /** Distance kept from the label's own anchor. */
  gap: number;
  /** Distance kept from every disc and box. */
  clearance: number;
  /** How many directions are tried around an anchor. Default 16. */
  directions?: number;
  /**
   * How far from the anchor's gap a label may go, in multiples of its own height, tried in this order and each one only after
   * every direction at the one before failed. Default `[0, 1]`: at the gap, then a line further out. A label that names one
   * node the person points at (the only one of its kind on the figure) can afford more.
   */
  reach?: ReadonlyArray<number>;
}

/** The distance from the point to the rectangle (0 inside it). */
export const distanceToRect = (rect: Rect, x: number, y: number): number =>
  Math.hypot(Math.max(rect.x1 - x, 0, x - rect.x2), Math.max(rect.y1 - y, 0, y - rect.y2));

/** True when the rectangle is at least `clearance` from the disc's edge. */
export const rectClearsDisc = (rect: Rect, disc: Disc, clearance: number): boolean =>
  distanceToRect(rect, disc.x, disc.y) >= disc.r + clearance - 1e-9;

/** True when the two rectangles are at least `clearance` apart along an axis. */
export const rectsClear = (a: Rect, b: Rect, clearance: number): boolean =>
  a.x2 + clearance <= b.x1 + 1e-9 ||
  b.x2 + clearance <= a.x1 + 1e-9 ||
  a.y2 + clearance <= b.y1 + 1e-9 ||
  b.y2 + clearance <= a.y1 + 1e-9;

const around = (x: number, y: number, width: number, height: number): Rect => ({
  x1: x - width / 2,
  x2: x + width / 2,
  y1: y - height / 2,
  y2: y + height / 2,
});

/** The rectangle slid back into `bounds`, or null when it is wider or taller than they are. */
export function slideInto(rect: Rect, bounds: Rect): Rect | null {
  const width = rect.x2 - rect.x1;
  const height = rect.y2 - rect.y1;
  if (width > bounds.x2 - bounds.x1 + 1e-9 || height > bounds.y2 - bounds.y1 + 1e-9) return null;
  const dx = rect.x1 < bounds.x1 ? bounds.x1 - rect.x1 : rect.x2 > bounds.x2 ? bounds.x2 - rect.x2 : 0;
  const dy = rect.y1 < bounds.y1 ? bounds.y1 - rect.y1 : rect.y2 > bounds.y2 ? bounds.y2 - rect.y2 : 0;
  return { x1: rect.x1 + dx, x2: rect.x2 + dx, y1: rect.y1 + dy, y2: rect.y2 + dy };
}

/**
 * The box of `width` x `height` centred on the ray from `anchor` in direction `angle`, at the least distance that leaves it
 * `gap` clear of the anchor. The distance from a point to a box that moves away along a ray never shrinks, so a bisection
 * finds the least one.
 */
function boxTouchingAnchor(anchor: Disc, angle: number, width: number, height: number, gap: number, extra: number): Rect {
  const ux = Math.cos(angle);
  const uy = Math.sin(angle);
  const need = anchor.r + gap;
  const at = (d: number) => around(anchor.x + ux * d, anchor.y + uy * d, width, height);
  let lo = 0;
  let hi = (need + width + height) * 1.5 + 1;
  for (let i = 0; i < 40; i += 1) {
    const mid = (lo + hi) / 2;
    if (distanceToRect(at(mid), anchor.x, anchor.y) >= need) hi = mid;
    else lo = mid;
  }
  return at(hi + extra);
}

/** The directions to try, as multiples of the step from `towards`: 0, +1, -1, +2, -2 ... up to a half turn. */
function directionOrder(count: number): number[] {
  const order = [0];
  for (let k = 1; k <= Math.floor(count / 2); k += 1) {
    order.push(k);
    if (k * 2 !== count) order.push(-k);
  }
  return order;
}

/** How deep the box lies in what it must keep clear of, summed: 0 for a free candidate. What a forced label minimises. */
function intrusion(rect: Rect, request: LabelRequest, discs: ReadonlyArray<Disc>, boxes: ReadonlyArray<Rect>, gap: number, clearance: number): number {
  let total = Math.max(0, request.anchor.r + gap - distanceToRect(rect, request.anchor.x, request.anchor.y));
  for (const disc of discs) total += Math.max(0, disc.r + clearance - distanceToRect(rect, disc.x, disc.y));
  for (const box of boxes) {
    const dx = Math.min(rect.x2, box.x2) - Math.max(rect.x1, box.x1) + clearance;
    const dy = Math.min(rect.y2, box.y2) - Math.max(rect.y1, box.y1) + clearance;
    if (dx > 0 && dy > 0) total += Math.min(dx, dy);
  }
  return total;
}

/**
 * One box (or null) for each request, in the order of `requests`. See the module comment for the rule; each label is placed
 * against the discs, the fixed boxes and the labels placed before it.
 */
export function placeLabels(requests: ReadonlyArray<LabelRequest>, options: PlacementOptions): Array<Rect | null> {
  const { bounds, discs, gap, clearance } = options;
  const soft = options.soft ?? [];
  const directions = options.directions ?? 16;
  const reach = options.reach ?? [0, 1];
  const step = (Math.PI * 2) / directions;
  const order = directionOrder(directions);
  const taken: Rect[] = [...(options.boxes ?? [])];

  return requests.map((request): Rect | null => {
    const { width, height, anchor } = request;
    let best: Rect | null = null;
    let bestRank = Infinity;
    let fallback: Rect | null = null;
    let fallbackCost = Infinity;
    // A line further out is tried only after every direction at the gap (a label stays next to what it names while it can).
    for (const [distanceRank, lines] of reach.entries()) {
      for (const [directionRank, k] of order.entries()) {
        const raw = boxTouchingAnchor(anchor, request.towards + k * step, width, height, gap, lines * height);
        const rect = slideInto(raw, bounds);
        // Sliding a box back into the bounds never takes it more than a line further from what it names: a label of a circle that
        // lies outside the bounds would otherwise be pushed in to the edge, far from the circle it names.
        if (!rect || distanceToRect(rect, anchor.x, anchor.y) > distanceToRect(raw, anchor.x, anchor.y) + height + 1e-9) continue;
        const cost = intrusion(rect, request, discs, taken, gap, clearance);
        if (cost < fallbackCost - 1e-9) {
          fallback = rect;
          fallbackCost = cost;
        }
        if (cost > 1e-9) continue;
        const onSoft = soft.some((disc) => !rectClearsDisc(rect, disc, 0));
        const rank = (distanceRank * 2 + (onSoft ? 1 : 0)) * 1000 + directionRank;
        if (rank < bestRank) {
          best = rect;
          bestRank = rank;
        }
      }
    }
    const chosen = best ?? (request.force ? fallback : null);
    if (chosen) taken.push(chosen);
    return chosen;
  });
}
