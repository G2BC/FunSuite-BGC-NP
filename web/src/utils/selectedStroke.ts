/**
 * The selected-state strokes of the SVG figures and the keyboard focus ring that sits outside them (T181).
 *
 * A stroke written in the figure's drawing units shrinks with the figure: the Track and the GCF network are drawn in a
 * viewBox of 980 and 1100 units inside a `width="100%"` SVG, so at 390 px they are drawn at 0.36 and 0.27, and the selected
 * gene's 2.5-unit outline was 0.9 CSS px wide, the halo of the selected node 0.5 px. At a device pixel ratio of 2 that still
 * reads; at 1 (a narrow desktop window) the outer half of the outline is under half a pixel and the pixel that carries it is
 * the gene's own fill. So the strokes that mark a selected or active state keep a width in CSS px
 * (`vectorEffect="non-scaling-stroke"`), the way `SvgFocusRing`'s have always done, and the figure's scale only decides
 * where a ring is drawn, never how wide a cue is.
 *
 * The focus ring of a selected shape sits OUTSIDE what the shape draws on its own edge. Before T181 a keyboard-focused
 * selected gene drew its ring on the arrow's own edge, exactly where the selected outline is (the ring's neutral stroke is
 * the outline's colour), so it looked like a focused unselected gene but for the glow.
 */

/** CSS px of the neutral stroke of `SvgFocusRing`, drawn under its focus-coloured one. */
export const FOCUS_RING_NEUTRAL_PX = 5;
/** CSS px of the focus-coloured stroke of `SvgFocusRing`. */
export const FOCUS_RING_COLOUR_PX = 2.5;
/** CSS px of bare canvas between what a shape draws on its own edge and the neutral stroke of its ring. */
export const FOCUS_RING_GAP_PX = 1.25;

/**
 * The stroke width, in CSS px at any figure scale, of the selected gene's outline. It is painted UNDER the arrow's fill
 * (`paintOrder="stroke"`, the fill is opaque), so only its outer half shows: a band 2 px wide outside the arrow's edge, which
 * is a whole pixel row at any offset (a 1.25 px band covered 62 % of a row at worst), and the arrow keeps every pixel of its
 * own height. Centred on the edge the outline took half its width from an arrow that is 8 px high at 390 px: at 2.5 px it left
 * about 4 px of role colour, label included.
 */
export const SELECTED_GENE_STROKE_PX = 4;
/**
 * The width, in CSS px, of the ring of the selected node's halo, of the active family's glow and circle. A 2 px line always
 * covers one whole pixel row, whatever its offset. These strokes are centred on their circle (the halo and the glow are tinted
 * discs, so no fill is painted over their inner half).
 */
export const ACTIVE_STROKE_PX = 2;
/** The width, in CSS px, of an active edge of the GCF network (a line: it has no fill to paint over). */
export const ACTIVE_EDGE_PX = 2.5;

/**
 * The distance, in CSS px, from the edge a shape's own stroke is drawn on to the centre line of the focus ring that leaves the
 * stroke visible: how far the stroke reaches outside the edge (half its width: a centred stroke, or the visible half of one
 * painted under a fill), the gap, and half the ring's neutral stroke, so that the ring's neutral stroke starts
 * `FOCUS_RING_GAP_PX` beyond the stroke's outer edge.
 */
export const ringOffsetPx = (strokePx: number): number => strokePx / 2 + FOCUS_RING_GAP_PX + FOCUS_RING_NEUTRAL_PX / 2;

/**
 * The CSS px that the ring of a shape drawn with a `strokePx` stroke reaches beyond the shape's edge, outermost pixel of its
 * neutral stroke included. `mitre` is how much further than `distance` the pushed-out outline reaches at its sharpest corner
 * (`outsetPolygonPath` mitres its corners): 1 for a circle or a box, `1 / sin(half the tip angle)` for an arrow, whose tip
 * the ring's round join then rounds by half its neutral stroke.
 */
export const ringReachPx = (strokePx: number, mitre: number = 1): number =>
  ringOffsetPx(strokePx) * mitre + FOCUS_RING_NEUTRAL_PX / 2;

export type Point = readonly [number, number];

const round = (value: number): number => Math.round(value * 1000) / 1000;

/** True when every turn of the polygon is to the same side (a zero turn, a collinear corner, is allowed). */
const isConvex = (points: ReadonlyArray<Point>): boolean => {
  let sign = 0;
  for (let i = 0; i < points.length; i += 1) {
    const [x1, y1] = points[i];
    const [x2, y2] = points[(i + 1) % points.length];
    const [x3, y3] = points[(i + 2) % points.length];
    const cross = (x2 - x1) * (y3 - y2) - (y2 - y1) * (x3 - x2);
    if (Math.abs(cross) < 1e-9) continue;
    if (sign === 0) sign = cross > 0 ? 1 : -1;
    else if (sign !== (cross > 0 ? 1 : -1)) return false;
  }
  return sign !== 0;
};

/** The rectangle around the points: what a shape that is not convex (a gene so short that its head overruns its tail) is offset from. */
const boundingBox = (points: ReadonlyArray<Point>): ReadonlyArray<Point> => {
  const xs = points.map(([x]) => x);
  const ys = points.map(([, y]) => y);
  const [x1, x2, y1, y2] = [Math.min(...xs), Math.max(...xs), Math.min(...ys), Math.max(...ys)];
  return [[x1, y1], [x2, y1], [x2, y2], [x1, y2]];
};

/**
 * The outline of a CONVEX polygon pushed outwards by `distance` (drawing units), as the `d` of a `<path>`: every edge moves
 * `distance` along its outward normal and neighbouring edges meet at their intersection (a mitred offset, so a gene
 * arrow's ring keeps the arrow's own shape). The polygon's winding does not matter. A distance of 0 is the polygon itself.
 * Used for the ring of a selected gene arrow, where `distance` is `ringOffsetPx(SELECTED_OUTLINE_PX)` divided by the figure's
 * pixels per drawing unit.
 */
export function outsetPolygonPath(points: ReadonlyArray<Point>, distance: number): string {
  if (points.length < 3) return '';
  const polygon = isConvex(points) ? points : boundingBox(points);
  const count = polygon.length;
  let area = 0;
  for (let i = 0; i < count; i += 1) {
    const [x1, y1] = polygon[i];
    const [x2, y2] = polygon[(i + 1) % count];
    area += x1 * y2 - x2 * y1;
  }
  // In a y-down system a positive shoelace sum is a clockwise polygon, whose outward normal of an edge (dx, dy) is (dy, -dx).
  const side = area >= 0 ? 1 : -1;
  const normals: Point[] = polygon.map(([x1, y1], i) => {
    const [x2, y2] = polygon[(i + 1) % count];
    const dx = x2 - x1;
    const dy = y2 - y1;
    const length = Math.hypot(dx, dy) || 1;
    return [(side * dy) / length, (-side * dx) / length];
  });
  const moved = polygon.map(([x, y], i) => {
    const [ax, ay] = normals[(i + count - 1) % count];
    const [bx, by] = normals[i];
    // the mitre of the two edges that meet here: its projection on each normal is `distance`
    const k = 1 + ax * bx + ay * by;
    const scale = distance / (k > 1e-6 ? k : 1e-6);
    return [round(x + (ax + bx) * scale), round(y + (ay + by) * scale)] as const;
  });
  return `M ${moved.map(([x, y]) => `${x} ${y}`).join(' L ')} Z`;
}
