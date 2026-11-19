import React from 'react';

/**
 * A shape for the state of a Starship component, drawn beside its word so the state never rests on colour (T801; the function `state_mark` of `docs/redesign/tools/build_dashboards.py`):
 * a filled disc for intact, a disc crossed out for disrupted, a half-filled disc for truncated and a dashed ring for a remnant (a family hit with no gene model, and any state this build does not
 * know). The colour is the mark's text colour with its pair for the dark card (3:1 or more on white and on dark-900); each state is written whole, in an element of its own, so the contrast scan of
 * `frontendGuidelines.test.mjs` can read the colour and Tailwind keeps the class. The glyph is decorative (`aria-hidden`): the words carry the state.
 */
export const StateMark: React.FC<{ state: string; size?: number }> = ({ state, size = 12 }) => {
  switch (state) {
    case 'intact':
      return (
        <svg className="flex-none text-emerald-700 dark:text-emerald-400" width={size} height={size} viewBox="0 0 12 12" aria-hidden="true" focusable="false">
          <circle cx="6" cy="6" r="4.5" fill="currentColor" />
        </svg>
      );
    case 'disrupted':
      return (
        <svg className="flex-none text-rose-700 dark:text-rose-400" width={size} height={size} viewBox="0 0 12 12" aria-hidden="true" focusable="false">
          <circle cx="6" cy="6" r="4.5" fill="none" stroke="currentColor" strokeWidth="1.6" />
          <path d="M3 9l6-6" stroke="currentColor" strokeWidth="1.6" />
        </svg>
      );
    case 'truncated':
      return (
        <svg className="flex-none text-amber-700 dark:text-amber-400" width={size} height={size} viewBox="0 0 12 12" aria-hidden="true" focusable="false">
          <circle cx="6" cy="6" r="4.5" fill="none" stroke="currentColor" strokeWidth="1.6" />
          <path d="M6 1.5a4.5 4.5 0 0 0 0 9z" fill="currentColor" />
        </svg>
      );
    default:
      return (
        <svg className="flex-none text-slate-600 dark:text-slate-400" width={size} height={size} viewBox="0 0 12 12" aria-hidden="true" focusable="false">
          <circle cx="6" cy="6" r="4.5" fill="none" stroke="currentColor" strokeWidth="1.6" strokeDasharray="2 2" />
        </svg>
      );
  }
};
