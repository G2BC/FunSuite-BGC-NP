import React from 'react';
import { FOCUS_RING_COLOUR_PX, FOCUS_RING_NEUTRAL_PX } from '../../utils/selectedStroke';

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
 * Two tones: a wide neutral stroke (slate-900 on the light canvas, white on the dark one) under a
 * narrower stroke in the `focus` colour of tailwind.config.js (cyan-700 / cyan-400, T143), the colour
 * of every other focus ring. The neutral outline holds 3:1 on any canvas colour (an edge, a node
 * fill) and the focus stroke holds it on the plain canvas by itself. Strokes keep their pixel width
 * at any zoom.
 *
 * The ring of a SELECTED shape does not sit on the shape's own edge: that is where the selected outline (or halo) is, in
 * the ring's neutral colour, so the ring covered it. The caller gives `d` / `r` the shape pushed outwards by
 * `ringOffsetPx(<the stroke's width in CSS px>)` divided by the figure's scale (utils/selectedStroke, T181).
 */
export const SvgFocusRing: React.FC<SvgFocusRingProps> = ({ cx, cy, r, d, visible = false }) => {
  const common = {
    fill: 'none',
    strokeLinejoin: 'round' as const,
    vectorEffect: 'non-scaling-stroke' as const,
  };
  return (
    <g className={visible ? 'pointer-events-none' : 'pointer-events-none opacity-0 group-focus-visible:opacity-100'} aria-hidden="true">
      {d ? (
        <>
          <path d={d} {...common} strokeWidth={FOCUS_RING_NEUTRAL_PX} className="stroke-slate-900 dark:stroke-white" />
          <path d={d} {...common} strokeWidth={FOCUS_RING_COLOUR_PX} className="stroke-focus dark:stroke-focus-dark" />
        </>
      ) : (
        <>
          <circle cx={cx} cy={cy} r={r} {...common} strokeWidth={FOCUS_RING_NEUTRAL_PX} className="stroke-slate-900 dark:stroke-white" />
          <circle cx={cx} cy={cy} r={r} {...common} strokeWidth={FOCUS_RING_COLOUR_PX} className="stroke-focus dark:stroke-focus-dark" />
        </>
      )}
    </g>
  );
};
