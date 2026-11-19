/**
 * The geometry of the radar of section 7 (T802; the function `radar` of `docs/redesign/tools/build_sections.py`): each compound is a polygon over shared axes that run from the middle (0) to the
 * ring (100), here the percentile of each property among DrugBank's approved drugs. A fixed box of 360 by 224 units; the first axis points up and the others follow clockwise.
 * The labels of the axes are written as HTML at the place this module gives (a percentage of the box), so a label is never scaled with the drawing: SVG text in a drawing that scales
 * shrinks below the 12.33 px floor of the type scale.
 *
 * Pure: no rendering, so `radarGeometry.test.mjs` runs it without a browser.
 */

export const RADAR_WIDTH = 360;
export const RADAR_HEIGHT = 224;
const CX = 180;
const CY = 112;
/** The radius of the ring (value 100), in box units. */
export const RADAR_RADIUS = 78;
/** The rings of the grid, in percentile. */
export const RADAR_RINGS: readonly number[] = [25, 50, 75, 100];
/** Where a label stands, as a share of the radius (past the ring). */
const LABEL_RADIUS = 122;

export interface RadarPoint {
  x: number;
  y: number;
}

/** The point of axis `index` of `count` at `value` (0 to 100 of the radius), in box units. */
export function radarPoint(index: number, count: number, value: number): RadarPoint {
  const angle = -Math.PI / 2 + (2 * Math.PI * index) / count;
  return { x: CX + (Math.cos(angle) * RADAR_RADIUS * value) / 100, y: CY + (Math.sin(angle) * RADAR_RADIUS * value) / 100 };
}

/** The polygon of a compound: one point for each axis. */
export function radarPolygon(values: readonly number[]): RadarPoint[] {
  return values.map((value, index) => radarPoint(index, values.length, Math.min(100, Math.max(0, value))));
}

/** The points of a ring of the grid. */
export const radarRing = (level: number, count: number): RadarPoint[] => Array.from({ length: count }, (_, index) => radarPoint(index, count, level));

export interface RadarLabel {
  /** The place of the label as a percentage of the box. */
  left: number;
  top: number;
  /** Which edge of the label stands at that place: `middle` for an axis near the vertical, else the side the axis leans to. */
  anchor: 'start' | 'middle' | 'end';
}

/** The label of each axis. */
export function radarLabels(count: number): RadarLabel[] {
  return Array.from({ length: count }, (_, index) => {
    const { x, y } = radarPoint(index, count, LABEL_RADIUS);
    return { left: (x / RADAR_WIDTH) * 100, top: (y / RADAR_HEIGHT) * 100, anchor: Math.abs(x - CX) < 12 ? 'middle' : x > CX ? 'start' : 'end' };
  });
}

/** The points of a polygon as an SVG `points` attribute. */
export const pointsAttribute = (points: readonly RadarPoint[]): string => points.map((p) => `${p.x.toFixed(1)},${p.y.toFixed(1)}`).join(' ');
