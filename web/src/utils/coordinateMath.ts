/**
 * A length or position as the views print it: `2.33 Mb` from one million bases up, `102.0 kb` from one thousand,
 * `500 bp` below. `extraDecimals` adds digits to the Mb and kb forms (and to a fractional bp one) for a caller that
 * needs two different values to read differently: a ruler's tick labels (T178). Left at 0, the text is what it
 * always was for every other caller.
 */
export function formatBp(bp: number, extraDecimals: number = 0): string {
  if (bp >= 1_000_000) {
    return `${(bp / 1_000_000).toFixed(2 + extraDecimals)} Mb`;
  }
  if (bp >= 1_000) {
    return `${(bp / 1_000).toFixed(1 + extraDecimals)} kb`;
  }
  return `${bp.toLocaleString(undefined, { maximumFractionDigits: 3 + extraDecimals })} bp`;
}

export function formatCoords(start: number, end: number): string {
  const len = Math.abs(end - start + 1);
  return `${start.toLocaleString()} – ${end.toLocaleString()} bp (${formatBp(len)})`;
}

// ---------------------------------------------------------------------------------------------
// Ruler ticks (T178)
// ---------------------------------------------------------------------------------------------

/** The nice tick step (1, 2 or 5 times a power of ten) at or below `roughStep`, never above it by more than a factor of 2.5. */
export function niceTickStep(roughStep: number): number {
  const power = Math.pow(10, Math.floor(Math.log10(roughStep)));
  const ratio = roughStep / power;
  if (ratio >= 5) return power * 5;
  if (ratio >= 2) return power * 2;
  return power;
}

/** The nice step after `step` (1 -> 2 -> 5 -> 10 times a power of ten). */
export function nextTickStep(step: number): number {
  const power = Math.pow(10, Math.floor(Math.log10(step) + 1e-9));
  const ratio = step / power;
  if (ratio < 1.5) return power * 2;
  if (ratio < 3.5) return power * 5;
  return power * 10;
}

/** The multiples of `step` in `[start, end]`, each computed as an integer times the step so no rounding error builds up. */
export function tickPositions(start: number, end: number, step: number): number[] {
  const first = Math.ceil(start / step - 1e-9);
  const last = Math.floor(end / step + 1e-9);
  const positions: number[] = [];
  for (let k = first; k <= last; k += 1) positions.push(Number((k * step).toPrecision(12)));
  return positions;
}

/** Most extra digits tried: a Mb label with 6 more decimals names one base. */
const MAX_EXTRA_DECIMALS = 6;

/** Value in bp of one unit of the label `formatBp` writes for `pos`, and the unit's name. */
const unitOf = (pos: number): { name: 'Mb' | 'kb' | 'bp'; size: number } =>
  pos >= 1_000_000 ? { name: 'Mb', size: 1_000_000 } : pos >= 1_000 ? { name: 'kb', size: 1_000 } : { name: 'bp', size: 1 };

/**
 * The tick labels of one ruler: `formatBp`'s text, with the fewest extra decimals (per unit: Mb, kb, bp) at which
 * the labels of that unit are all different and each one says its position to within half a base. A tick of
 * 2,325,000 is `2.325 Mb`, not `2.33 Mb`, and a ruler with ticks every 5 kb over 2.3 Mb never repeats a label. A
 * ruler whose labels are already exact keeps the text `formatBp` gives.
 */
export function tickLabels(positions: ReadonlyArray<number>): string[] {
  const labels: string[] = positions.map((pos) => formatBp(pos));
  const groups = new Map<string, number[]>();
  positions.forEach((pos, i) => {
    const name = unitOf(pos).name;
    groups.set(name, [...(groups.get(name) ?? []), i]);
  });
  for (const indices of groups.values()) {
    const { size } = unitOf(positions[indices[0]]);
    for (let extra = 0; extra <= MAX_EXTRA_DECIMALS; extra += 1) {
      const text = indices.map((i) => formatBp(positions[i], extra));
      const distinct = new Set(text).size === text.length;
      const exact = indices.every((i, k) => Math.abs(parseFloat(text[k].replace(/,/g, '')) * size - positions[i]) <= 0.5);
      if ((distinct && exact) || extra === MAX_EXTRA_DECIMALS) {
        indices.forEach((i, k) => {
          labels[i] = text[k];
        });
        break;
      }
    }
  }
  return labels;
}
