// Which scale reading a figure may use (T518). Pure: a reading and the dependencies of the render go in, a scale comes out, so the rule
// is tested without a browser (web/src/tests/svgScaleReading.test.mjs).
//
// `utils/useSvgPxPerUnit` measures the CSS px one drawing unit of an SVG covers (the `a` of its screen matrix) in a layout effect, and
// measures again whenever the figure's own `deps` change, because a ResizeObserver sees the SVG's box and not its viewBox. The reading
// it holds therefore belongs to the dependencies it was taken under: the genomic track's first render draws a 980-unit viewBox in a
// card 244 px wide (a reading of 0.25), the layout effect then sets the canvas to the 244 units the card holds, and the render that
// follows, which the browser never paints, has the new canvas with the old reading: its texts are four times as wide in units, the
// tool names take more room than the canvas has, and the clip rectangle of the data area gets a negative width, which Chrome logs as
// `<rect> attribute width: A negative value is not valid.` at 320 px of window. A reading taken under other dependencies is not a
// reading of this render, so it is read as no reading: 1, what the hook answers before its first one.

/** One measured scale and the dependencies (the inputs of the figure's viewBox) it was measured under. */
export interface ScaleReading {
  scale: number;
  deps: ReadonlyArray<unknown>;
}

/** Whether two lists of dependencies are the same, element for element (`Object.is`, as React compares a hook's dependencies). */
export function sameDeps(a: ReadonlyArray<unknown>, b: ReadonlyArray<unknown>): boolean {
  return a.length === b.length && a.every((value, index) => Object.is(value, b[index]));
}

/**
 * The scale a render under `deps` may use: the reading's when it was taken under the same dependencies, else 1 (no reading yet, or one
 * taken for another viewBox). A reading that is not a positive finite number is no reading.
 */
export function scaleUnder(reading: ScaleReading | null, deps: ReadonlyArray<unknown>): number {
  if (reading === null || !Number.isFinite(reading.scale) || reading.scale <= 0) return 1;
  return sameDeps(reading.deps, deps) ? reading.scale : 1;
}
