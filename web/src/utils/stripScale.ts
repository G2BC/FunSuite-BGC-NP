/**
 * The scale of one strip of measured values (T802; the function `strip` of `docs/redesign/tools/build_sections.py`, the `short_number` beside it). Deep-PK's regression endpoints are drawn as one
 * strip for each endpoint with one mark for each compound at its value; this module decides WHERE each mark stands and says what the scale did, and the component draws it. The rule:
 *
 *  - The strip runs from the lowest to the highest value. With five compounds or more (`MIN_FOR_BREAK`) a value more than ten median absolute deviations (`BREAK_MADS`) from the median is
 *    not part of that range: it is drawn PAST A BREAK at its end of the strip, with its number in its title, and the strip is scaled to the others. A median absolute deviation of 0 (more than
 *    half of the values equal) breaks nothing: there is no spread to measure from.
 *  - When no value was set past a break and the strip's largest absolute value is more than a thousand times (`LOG_RATIO`) its middle absolute value (at least 1), the strip is LOGARITHMIC
 *    (`sign(x) * log10(1 + |x|)`, which keeps the order, the sign and zero) and says so.
 *  - Marks that would cover each other (closer than `LANE_GAP` percent of the strip) take a lane each: the first free lane, the lowest value first.
 *  - One compound, or values that are all equal, is a strip of width 0: every mark stands at the left end (the width is taken as 1, not 0).
 *
 * A value is never changed: the numbers at the ends of the strip and in a mark's title are the service's own, and a value that is not a finite number is not a mark (it has no place on a scale).
 *
 * Pure (no React): `stripScale.test.mjs` runs it over hand-written strips (the break, the lanes, the logarithmic case, one compound, equal values), over the real Deep-PK answers of the
 * approved page and against a transcription of the mock-up tool's function.
 */

/** A value is a candidate for a break only with this many compounds. */
export const MIN_FOR_BREAK = 5;
/** How many median absolute deviations from the median a value may lie before it is set past a break. */
export const BREAK_MADS = 10;
/** The largest absolute value over the middle absolute value (at least 1) beyond which a strip is logarithmic. */
export const LOG_RATIO = 1000;
/** The least distance between two marks of one lane, in percent of the strip. */
export const LANE_GAP = 4.5;

/** One value of the strip: the compound's index in the page's list and the service's number. */
export interface StripValue {
  readonly index: number;
  readonly value: number;
}

export interface StripMark {
  readonly index: number;
  readonly value: number;
  /** 0 to 100: the place on the strip, in percent from its left end. */
  readonly left: number;
  /** 0 for the first lane; a mark that would cover another stands in the next free one. */
  readonly lane: number;
}

export interface StripBreak {
  readonly index: number;
  readonly value: number;
  /** The end of the strip the value lies past: `l` the low end, `r` the high end. */
  readonly side: 'l' | 'r';
}

export interface StripScale {
  /** The ends of the strip: the lowest and the highest value of the marks it holds (past a break the others). */
  readonly low: number;
  readonly high: number;
  readonly log: boolean;
  /** The marks on the strip, the lowest value first. */
  readonly marks: readonly StripMark[];
  /** The values set past a break, in the order given. */
  readonly beyond: readonly StripBreak[];
  /** How many lanes the marks use (at least 1). */
  readonly lanes: number;
}

/** The `q` quantile of ascending values by linear interpolation (the median is 0.5). */
export function quantile(sorted: readonly number[], q: number): number {
  const at = (sorted.length - 1) * q;
  const low = Math.floor(at);
  return sorted[low] + (sorted[Math.min(low + 1, sorted.length - 1)] - sorted[low]) * (at - low);
}

/** The scale of one strip, or `null` for a strip with no finite value. */
export function stripScale(pairs: readonly StripValue[]): StripScale | null {
  const valid = pairs.filter((pair) => Number.isFinite(pair.value));
  if (valid.length === 0) return null;
  const values = valid.map((pair) => pair.value).sort((a, b) => a - b);
  let low = values[0];
  let high = values[values.length - 1];
  const broken = new Map<number, 'l' | 'r'>();
  if (values.length >= MIN_FOR_BREAK) {
    const middle = quantile(values, 0.5);
    const spread = quantile(values.map((x) => Math.abs(x - middle)).sort((a, b) => a - b), 0.5);
    const kept = spread > 0 ? values.filter((x) => Math.abs(x - middle) <= BREAK_MADS * spread) : values;
    if (kept.length < values.length) {
      low = kept[0];
      high = kept[kept.length - 1];
      for (const pair of valid) if (pair.value < low || pair.value > high) broken.set(pair.index, pair.value < low ? 'l' : 'r');
    }
  }
  const absolute = values.map((x) => Math.abs(x)).sort((a, b) => a - b);
  const typical = absolute[Math.floor(absolute.length / 2)];
  const log = broken.size === 0 && Math.max(Math.abs(low), Math.abs(high)) > LOG_RATIO * Math.max(1, typical);
  const at = log ? (x: number): number => Math.sign(x) * Math.log10(1 + Math.abs(x)) : (x: number): number => x;
  const width = at(high) - at(low) || 1;
  const lanes: number[] = [];
  const marks: StripMark[] = [];
  for (const pair of valid.filter((p) => !broken.has(p.index)).sort((a, b) => a.value - b.value)) {
    const left = ((at(pair.value) - at(low)) / width) * 100;
    let lane = lanes.findIndex((last) => left - last >= LANE_GAP);
    if (lane === -1) {
      lane = lanes.length;
      lanes.push(left);
    }
    lanes[lane] = left;
    marks.push({ index: pair.index, value: pair.value, left, lane });
  }
  const beyond = valid.filter((pair) => broken.has(pair.index)).map((pair): StripBreak => ({ index: pair.index, value: pair.value, side: broken.get(pair.index) as 'l' | 'r' }));
  return { low, high, log, marks, beyond, lanes: Math.max(1, lanes.length) };
}

/** A measured value in at most six characters, for the ends of a strip (Deep-PK answers values of any size for a structure far from its training set). */
export function shortNumber(x: number): string {
  if (Math.abs(x) >= 1e6) {
    const [mantissa, exponent] = x.toExponential(1).split('e');
    return `${mantissa}e${Number(exponent)}`;
  }
  if (Math.abs(x) >= 1000) return x.toFixed(0);
  if (Math.abs(x) >= 100) return x.toFixed(1);
  const text = x.toFixed(2);
  return text.includes('.') ? text.replace(/0+$/, '').replace(/\.$/, '') : text;
}
