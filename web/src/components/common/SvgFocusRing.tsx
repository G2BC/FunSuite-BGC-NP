import React from 'react';

interface SvgFocusRingProps {
  /** A circle around (cx, cy)... */
  cx?: number;
  cy?: number;
  r?: number;
  /** ...or the outline of any path. */
  d?: string;
}

/**
 * The keyboard focus indicator of a focusable SVG shape (T125). `ring-2` is a box-shadow and does
 * not draw on SVG elements, so the shape draws its own: put `group` on the focusable `<g>` and
 * this ring inside it; it shows only while the `<g>` matches `:focus-visible`, so a mouse click
 * leaves no ring and a keyboard focus always does.
 *
 * Two tones, the same way an AGENTS.md ring is cyan-500: a wide neutral stroke (slate-900 on the
 * light canvas, white on the dark one) under a narrower cyan-500 stroke. The neutral outline is
 * what reaches 3:1 against the canvas (cyan-500 alone is 2.4:1 on white); the cyan keeps the ring
 * in the colour family of every other focus ring. Strokes keep their pixel width at any zoom.
 */
export const SvgFocusRing: React.FC<SvgFocusRingProps> = ({ cx, cy, r, d }) => {
  const common = {
    fill: 'none',
    strokeLinejoin: 'round' as const,
    vectorEffect: 'non-scaling-stroke' as const,
  };
  return (
    <g className="pointer-events-none opacity-0 group-focus-visible:opacity-100" aria-hidden="true">
      {d ? (
        <>
          <path d={d} {...common} strokeWidth={5} className="stroke-slate-900 dark:stroke-white" />
          <path d={d} {...common} strokeWidth={2.5} className="stroke-cyan-500" />
        </>
      ) : (
        <>
          <circle cx={cx} cy={cy} r={r} {...common} strokeWidth={5} className="stroke-slate-900 dark:stroke-white" />
          <circle cx={cx} cy={cy} r={r} {...common} strokeWidth={2.5} className="stroke-cyan-500" />
        </>
      )}
    </g>
  );
};
