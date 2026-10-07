/**
 * The frame an exported figure is drawn in (T202). Pure: constants and one rule, so they are tested without a browser
 * (web/src/tests/exportSheet.test.mjs).
 *
 * Three figures size their texts and their canvas from the screen (T187 the GCF network: `12.33 / pxPerUnit` units in a fixed
 * 1100 x 900 `viewBox`; T197 the genomic track and T201 the chemical-space scatter: a canvas as wide as its card). Their live layout
 * is therefore the window's, and an export that cloned it was the window's too: the GCF network's labels were stamped 15.81 units
 * from a 1280 px page and 45.51 from a 390 px one, the track was a 314-unit canvas from a phone-width window, the scatter 316 x 190
 * from the same. A figure in a paper must not depend on the window it was exported from, so each of them draws a SECOND instance of
 * itself for the export, off screen and for the length of one synchronous task, at ONE reference frame, from the same state as the
 * live figure (components/common/ReferenceFrame, `utils/exportUtils`). The reference frame of each figure is the one its export had
 * before the figure followed the screen, so the file is, as far as the placement code allows, what it was:
 *
 * - the GCF network: `REFERENCE_PX_PER_UNIT` (1 CSS px per drawing unit, so a text is its 12.33 units and the file shown at 100 % shows
 *   12.33 px text) in the `viewBox` of the page's zoom (1100 x 900 at 100 %, the page's zoom picks the part of the canvas the file shows);
 * - the genomic track: a canvas of `TRACK_REFERENCE_WIDTH` units (980, the width it was always drawn at and still is in a card that wide)
 *   at scale `REFERENCE_PX_PER_UNIT` (`utils/trackLayout`);
 * - the chemical-space scatter: a canvas of `SCATTER_REFERENCE_WIDTH` x its aspect (500 x 280, the viewBox it always had) at scale
 *   `REFERENCE_PX_PER_UNIT` (`utils/scatterLayout`).
 *
 * Every other figure is drawn in fixed units and exports its live SVG as it always did.
 */

import type { GenomeView } from './trackLayout.ts';

/**
 * CSS px per drawing unit of the reference frame: the frame is a file, and a file shown at 100 % draws one unit as one px. The live figure
 * measures its own scale (`utils/useSvgPxPerUnit`, `getScreenCTM().a`) and sizes its texts from it; the reference one is given this.
 */
export const REFERENCE_PX_PER_UNIT = 1;

/**
 * The view the reference instance of the track draws. The page's DEFAULT view is a function of its canvas (its left buffer is the width
 * of the tool names in canvas px, `utils/trackLayout leftBufferBp`), so a view that is the default one is the reference canvas's default
 * one, which is what the base always exported; a view the person zoomed or panned keeps its bp range, the way the live view keeps it
 * through a window resize (the layout effect that follows the default view in `GenomicTrackCanvas`).
 */
export function referenceView(view: GenomeView, standard: GenomeView, referenceStandard: GenomeView): GenomeView {
  return view.start === standard.start && view.end === standard.end ? { ...referenceStandard } : { ...view };
}
