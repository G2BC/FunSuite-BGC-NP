/**
 * The arithmetic of the dashboard's chart parts (T800; `components/dashboard/charts/`): what a chart computes from counts before it draws, kept pure so a test checks it without a
 * browser. The ideas are those of `docs/redesign/tools/build_sections.py` and `build_visual.py` (`donut`, `rings`, `columns`, `xy`, `spans`, `icicle`, `heatmap`, `cross_table`), written for the
 * project's tokens. Nothing here draws, rounds a count or invents a value: a count of zero is a zero and a part with none is not a part.
 */

/** A count as a person reads it: 1,685. */
export const formatCount = (n: number): string => (Number.isInteger(n) ? n.toLocaleString('en-US') : String(n));

/** The share of a whole; 0 when the whole is 0 (never NaN or infinity). */
export const shareOf = (part: number, whole: number): number => (whole > 0 && part > 0 ? part / whole : 0);

/** A share as a whole percentage: `12%`. */
export const percentWords = (part: number, whole: number): string => `${Math.round(shareOf(part, whole) * 100)}%`;

/** The width of a bar as a percentage of the largest, at least `floor` for a count above zero (a bar the eye can see) and 0 for none. */
export function barWidth(count: number, top: number, floor = 1.5): number {
  if (!(count > 0) || !(top > 0)) return 0;
  return Math.min(100, Math.max(floor, (count / top) * 100));
}

/** The counts as words for an accessible name: `Terpene 22, PKS 14`. */
export const partsWords = (parts: readonly { label: string; count: number }[]): string => parts.map((p) => `${p.label} ${formatCount(p.count)}`).join(', ');

// ------------------------------------------------------------------------------------------------------------------------------
// Shaded cells
// ------------------------------------------------------------------------------------------------------------------------------

export type HeatStep = 0 | 1 | 2 | 3 | 4;

/**
 * The class of each shade, spelled whole: Tailwind keeps a class of the `components` layer only when its full name is written somewhere in a source, so a class built as `dv-heat-${step}`
 * would be dropped from the stylesheet and the cells would have no shade.
 */
export const HEAT_CLASS: readonly string[] = ['dv-heat-0', 'dv-heat-1', 'dv-heat-2', 'dv-heat-3', 'dv-heat-4'];

/** The upper bounds of the shades 1 to 3 of a row's share; above the last bound is the darkest shade. A share of 0 is the palest shade and a cell with no count is not drawn. */
export const HEAT_BOUNDS: readonly [number, number, number] = [0.15, 0.35, 0.6];

/**
 * The step a cell of a table of counts is shaded at, from its share of its row. Five steps, not a continuous ramp: each step has its own text colour (`dv-heat-0` to `-4`), and
 * the colour of a step holds 4.5:1 with its text in both themes, which a ramp mixed in the browser cannot promise at the one cell where dark and light text trade places.
 */
export function heatStep(share: number): HeatStep {
  if (!(share > 0)) return 0;
  if (share <= HEAT_BOUNDS[0]) return 1;
  if (share <= HEAT_BOUNDS[1]) return 2;
  if (share <= HEAT_BOUNDS[2]) return 3;
  return 4;
}

/**
 * The shade of a cell that holds a value between a floor and 1 (a probability that counts from the floor): the stretch from the floor to 1 is the share, so a value at the floor takes the palest
 * step and one near 1 the darkest (T805: the CHAMOIS table of a genome). A value under the floor has no cell.
 */
export function shadeAbove(value: number, floor: number): HeatStep {
  if (!(value >= floor) || !(floor < 1)) return 0;
  return heatStep((value - floor) / (1 - floor));
}

// ------------------------------------------------------------------------------------------------------------------------------
// Donut and rings
// ------------------------------------------------------------------------------------------------------------------------------

export interface DonutSector {
  /** The index of the part in the counts given. */
  readonly index: number;
  readonly share: number;
  /** The path of the annular sector. */
  readonly d: string;
  /** A whole ring (one part) needs the even-odd rule to leave the hole. */
  readonly evenOdd: boolean;
}

export interface DonutGeometry {
  readonly size: number;
  readonly centre: number;
  readonly outer: number;
  readonly inner: number;
  /** The empty angle between two sectors, in degrees. */
  readonly gapDegrees: number;
}

export const DONUT: DonutGeometry = { size: 140, centre: 70, outer: 64, inner: 44, gapDegrees: 1.2 };

const num = (x: number): string => (Math.round(x * 100) / 100).toString();

/** The sectors of a donut, clockwise from the top, one for each count above zero. No sector for a count of 0, none at all for a total of 0. */
export function donutSectors(counts: readonly number[], geometry: DonutGeometry = DONUT): DonutSector[] {
  const total = counts.reduce((sum, n) => sum + (n > 0 ? n : 0), 0);
  if (!(total > 0)) return [];
  const { centre: c, outer: R, inner: r, gapDegrees } = geometry;
  const point = (radius: number, degrees: number): string => {
    const angle = ((degrees - 90) * Math.PI) / 180;
    return `${num(c + Math.cos(angle) * radius)} ${num(c + Math.sin(angle) * radius)}`;
  };
  const present = counts.filter((n) => n > 0).length;
  const sectors: DonutSector[] = [];
  let start = 0;
  counts.forEach((n, index) => {
    if (!(n > 0)) return;
    const sweep = (n / total) * 360;
    if (present === 1) {
      const d = `M ${num(c)} ${num(c - R)} A ${R} ${R} 0 1 1 ${num(c)} ${num(c + R)} A ${R} ${R} 0 1 1 ${num(c)} ${num(c - R)} Z M ${num(c)} ${num(c - r)} A ${r} ${r} 0 1 0 ${num(c)} ${num(c + r)} A ${r} ${r} 0 1 0 ${num(c)} ${num(c - r)} Z`;
      sectors.push({ index, share: 1, d, evenOdd: true });
    } else {
      const gap = sweep > gapDegrees * 2 ? gapDegrees : 0;
      const a0 = start + gap / 2;
      const a1 = start + sweep - gap / 2;
      const large = a1 - a0 > 180 ? 1 : 0;
      const d = `M ${point(R, a0)} A ${R} ${R} 0 ${large} 1 ${point(R, a1)} L ${point(r, a1)} A ${r} ${r} 0 ${large} 0 ${point(r, a0)} Z`;
      sectors.push({ index, share: n / total, d, evenOdd: false });
    }
    start += sweep;
  });
  return sectors;
}

export interface RingArc {
  readonly index: number;
  readonly radius: number;
  readonly circumference: number;
  /** The length of the arc: the largest count fills three quarters of its circle, the others in proportion. */
  readonly dash: number;
}

/** How many rings a picture of a ranking holds. */
export const MAX_RINGS = 8;

/** The concentric arcs of a ranking, the first (the largest) outside. At most eight; a count of 0 has no arc. */
export function ringArcs(counts: readonly number[]): RingArc[] {
  const shown = counts.slice(0, MAX_RINGS);
  const top = Math.max(0, ...shown);
  if (!(top > 0)) return [];
  const arcs: RingArc[] = [];
  shown.forEach((n, index) => {
    if (!(n > 0)) return;
    const radius = 62 - index * 7.5;
    const circumference = 2 * Math.PI * radius;
    arcs.push({ index, radius, circumference, dash: (n / top) * circumference * 0.75 });
  });
  return arcs;
}

// ------------------------------------------------------------------------------------------------------------------------------
// Axes: a scatter and a sequence
// ------------------------------------------------------------------------------------------------------------------------------

export interface NiceScale {
  readonly max: number;
  readonly ticks: readonly number[];
}

/**
 * An axis from 0 to a round maximum at or above `value`, with a tick at every step of 1, 2 or 5 times a power of ten, at most `maxIntervals` of them. A value of 0 or less (or one that is not a number) is a unit
 * axis (0 and 1): a scale must have a length.
 */
export function niceScale(value: number, maxIntervals = 5): NiceScale {
  const top = value > 0 && Number.isFinite(value) ? value : 1;
  let step = 1;
  for (let power = 0.001; ; power *= 10) {
    const found = [1, 2, 5, 10].map((m) => m * power).find((s) => Math.ceil(top / s) <= maxIntervals);
    if (found !== undefined) {
      step = found;
      break;
    }
  }
  const intervals = Math.max(1, Math.ceil(top / step - 1e-9));
  const ticks: number[] = [];
  for (let i = 0; i <= intervals; i += 1) ticks.push(Math.round(i * step * 1e6) / 1e6);
  return { max: ticks[ticks.length - 1], ticks };
}

/** Where a value is along an axis, as a percentage of its length, held to 0 to 100. */
export const percentAlong = (value: number, max: number): number => (max > 0 ? Math.min(100, Math.max(0, (value / max) * 100)) : 0);

const SPAN_STEPS_BP = [100, 200, 500, 1000, 2000, 5000, 10_000, 20_000, 25_000, 50_000, 100_000, 200_000];

/** The distance between the ticks of a sequence's ruler: the least round step that gives `maxTicks` ticks or fewer (12 by default; the chart of a panel asks for 6, so its labels never touch). */
export function spanTickStep(spanBp: number, maxTicks = 12): number {
  return SPAN_STEPS_BP.find((step) => spanBp / step <= maxTicks) ?? 500_000;
}

export interface SpanTick {
  readonly position: number;
  readonly label: string;
  /** Percent of the axis. */
  readonly left: number;
}

/** The ticks of a sequence's ruler between two 1-based positions, `5 kb` or `500 bp` where the step is under a kilobase. */
export function spanTicks(low: number, high: number, maxTicks = 12): SpanTick[] {
  if (!(high > low)) return [];
  const step = spanTickStep(high - low, maxTicks);
  const ticks: SpanTick[] = [];
  for (let position = Math.ceil(low / step) * step; position <= high; position += step) {
    ticks.push({ position, label: step < 1000 ? `${formatCount(position)} bp` : `${Number((position / 1000).toFixed(3))} kb`, left: ((position - low) / (high - low)) * 100 });
  }
  return ticks;
}

/** A span on that axis: where it starts and how wide it is, in percent, at least 0.6 wide (a span of one base is still a mark). */
export function spanBox(start: number, end: number, low: number, high: number): { left: number; width: number } {
  const length = high - low;
  if (!(length > 0)) return { left: 0, width: 0 };
  return { left: Math.min(100, Math.max(0, ((start - low) / length) * 100)), width: Math.max(0.6, ((end - start) / length) * 100) };
}

// ------------------------------------------------------------------------------------------------------------------------------
// Icicle
// ------------------------------------------------------------------------------------------------------------------------------

export interface IcicleBlock {
  /** The names from the top of the hierarchy to this block. Empty for a gap: a path that stops above this level. */
  readonly path: readonly string[];
  /** How many paths run through it: its share of the height. */
  readonly weight: number;
}

/**
 * A hierarchy as columns, one for each level. `paths` are the names from the top down, one path for each item (a compound, a gene); a name that is null or blank ends the path. Every column
 * adds up to the same weight, so a block stands level with its parent: where a path stops above a level the column holds a gap of that weight. Sorted by names, so the same items
 * give the same picture.
 */
export function icicleColumns(paths: readonly (readonly (string | null | undefined)[])[]): IcicleBlock[][] {
  const cleaned = paths
    .map((path) => {
      const out: string[] = [];
      for (const name of path) {
        if (name === null || name === undefined || String(name).trim() === '') break;
        out.push(String(name));
      }
      return out;
    })
    .filter((path) => path.length > 0)
    .sort((a, b) => {
      for (let i = 0; i < Math.min(a.length, b.length); i += 1) if (a[i] !== b[i]) return a[i] < b[i] ? -1 : 1;
      return a.length - b.length;
    });
  const depth = cleaned.reduce((most, path) => Math.max(most, path.length), 0);
  const columns: IcicleBlock[][] = [];
  for (let level = 0; level < depth; level += 1) {
    const blocks: IcicleBlock[] = [];
    let last: { key: string; block: { path: string[]; weight: number } } | null = null;
    for (const path of cleaned) {
      const prefix = path.slice(0, level + 1);
      const key = path.length > level ? JSON.stringify(prefix) : `gap`;
      if (last !== null && last.key === key) {
        last.block.weight += 1;
      } else {
        const block = { path: path.length > level ? prefix : [], weight: 1 };
        blocks.push(block);
        last = { key, block };
      }
    }
    columns.push(blocks);
  }
  return columns;
}

/** The most blocks any column holds that are not gaps: what sets the height of an icicle. */
export const icicleBusiest = (columns: readonly (readonly IcicleBlock[])[]): number => columns.reduce((most, blocks) => Math.max(most, blocks.filter((b) => b.path.length > 0).length), 0);
