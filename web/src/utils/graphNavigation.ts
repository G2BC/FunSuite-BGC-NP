/**
 * Arrow-key movement between the nodes of a drawn graph (T125), for a roving tabindex: one node is
 * the tab stop and the arrows move the focus to the neighbour on that side; and the test of whether an
 * overlay lies over the ring of the node that took the focus (T225). Pure, so it is unit-tested in
 * `node:test`.
 */
export interface PlacedNode {
  id: string;
  x: number;
  y: number;
}

/** A rectangle in CSS px of the page, as `getBoundingClientRect` reads it (a `DOMRect` fits). */
export interface PageRect {
  left: number;
  top: number;
  right: number;
  bottom: number;
}

/** A disc in CSS px of the page: its centre and its radius. */
export interface PageDisc {
  x: number;
  y: number;
  r: number;
}

/**
 * Whether a disc and a rectangle share any area (T225): the keyboard focus ring of a node, reach included, and the HTML details drawer
 * that lies over the figure. The distance from the disc's centre to the rectangle (0 inside it) is less than the radius; a disc that only
 * touches the rectangle's edge does not overlap it, and a rectangle with no area (a drawer that is not laid out) overlaps nothing.
 */
export function discOverlapsRect(disc: PageDisc, rect: PageRect): boolean {
  if (!(rect.right > rect.left) || !(rect.bottom > rect.top)) return false;
  const dx = Math.max(rect.left - disc.x, 0, disc.x - rect.right);
  const dy = Math.max(rect.top - disc.y, 0, disc.y - rect.bottom);
  return Math.hypot(dx, dy) < disc.r;
}

/** Unit direction of each arrow in SVG space (y grows downwards). */
const ARROWS: Record<string, readonly [number, number]> = {
  ArrowRight: [1, 0],
  ArrowLeft: [-1, 0],
  ArrowDown: [0, 1],
  ArrowUp: [0, -1],
};

export const GRAPH_NAVIGATION_KEYS: readonly string[] = [...Object.keys(ARROWS), 'Home', 'End'];

/**
 * The id the focus moves to when `key` is pressed on `currentId`, or `null` when it stays.
 *
 * Arrows pick the nearest node inside the 90 degree cone that opens in the arrow's direction;
 * when that cone is empty they take the nearest node anywhere on that side, a sideways offset
 * counting double. There is no wrap-around: at the edge of the graph the focus stays. `Home` and
 * `End` go to the first and last node of `nodes` (the draw order). Ties go to the earlier node.
 */
export function nextNodeId(nodes: readonly PlacedNode[], currentId: string, key: string): string | null {
  if (nodes.length === 0) return null;
  if (key === 'Home') return nodes[0].id === currentId ? null : nodes[0].id;
  if (key === 'End') {
    const last = nodes[nodes.length - 1];
    return last.id === currentId ? null : last.id;
  }
  const direction = ARROWS[key];
  if (!direction) return null;
  const current = nodes.find((node) => node.id === currentId);
  if (!current) return nodes[0].id;

  let cone: { id: string; distance: number } | null = null;
  let side: { id: string; cost: number } | null = null;
  for (const node of nodes) {
    if (node.id === currentId) continue;
    const dx = node.x - current.x;
    const dy = node.y - current.y;
    const along = dx * direction[0] + dy * direction[1];
    if (along <= 0) continue;
    const across = Math.abs(dx * direction[1] - dy * direction[0]);
    if (along >= across) {
      const distance = Math.hypot(dx, dy);
      if (cone === null || distance < cone.distance) cone = { id: node.id, distance };
    }
    const cost = along + 2 * across;
    if (side === null || cost < side.cost) side = { id: node.id, cost };
  }
  return cone?.id ?? side?.id ?? null;
}
