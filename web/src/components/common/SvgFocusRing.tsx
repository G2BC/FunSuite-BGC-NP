import React from 'react';
import { FOCUS_RING_STROKES } from '../../utils/selectedStroke';

interface SvgFocusRingProps {
  /** A circle around (cx, cy)... */
  cx?: number;
  cy?: number;
  r?: number;
  /** ...or the outline of any path. */
  d?: string;
  /**
   * Always drawn, for a ring that sits in a layer of its own after every shape (a scatter's focused point is covered
   * by a point drawn later: T173; so is a track gene's by the genes after it: T186). The default ring lives inside the
   * focusable `<g>` and reads its `:focus-visible`, so it is for a shape no neighbour can paint over.
   */
  visible?: boolean;
}

/**
 * The keyboard focus indicator of a focusable SVG shape (T125). `ring-2` is a box-shadow and does
 * not draw on SVG elements, so the shape draws its own: put `group` on the focusable `<g>` and
 * this ring inside it; it shows only while the `<g>` matches `:focus-visible`, so a mouse click
 * leaves no ring and a keyboard focus always does.
 *
 * Three strokes (`FOCUS_RING_STROKES`, utils/selectedStroke): the neutral stroke (slate-900 on the light canvas, white on the dark one) and the narrower
 * stroke in the `focus` colour on top of it, as before, and, under them, a keyline in the canvas colour that is wider than the neutral
 * stroke by `FOCUS_RING_KEYLINE_PX` on each side (T200, the one decision for the Track, the GCF network and the scatter). The neutral
 * tone and the canvas colour are the two ends of the scale, so whatever fill the ring crosses (a neighbour's gene, node or point), one
 * of them holds 3:1 against it, which a single neutral tone cannot (white reads 2.15:1 on an amber gene, slate-900 3.75:1 on a
 * slate-500 one). The focus stroke holds 3:1 on the plain canvas by itself. Strokes keep their pixel width at any zoom.
 *
 * The ring of a SELECTED shape does not sit on the shape's own edge: that is where the selected outline (or halo) is, in
 * the ring's neutral colour, so the ring covered it. The caller gives `d` / `r` the shape pushed outwards by
 * `ringOffsetPx(<the stroke's width in CSS px>)` divided by the figure's scale (utils/selectedStroke, T181): the ring's outermost
 * stroke, the keyline, starts a clear gap beyond the outline.
 */
export const SvgFocusRing: React.FC<SvgFocusRingProps> = ({ cx, cy, r, d, visible = false }) => {
  const common = {
    fill: 'none',
    strokeLinejoin: 'round' as const,
    vectorEffect: 'non-scaling-stroke' as const,
  };
  return (
    <g className={visible ? 'pointer-events-none' : 'pointer-events-none opacity-0 group-focus-visible:opacity-100'} aria-hidden="true">
      {FOCUS_RING_STROKES.map(({ width, className }) =>
        d ? (
          <path key={className} d={d} {...common} strokeWidth={width} className={className} />
        ) : (
          <circle key={className} cx={cx} cy={cy} r={r} {...common} strokeWidth={width} className={className} />
        )
      )}
    </g>
  );
};
