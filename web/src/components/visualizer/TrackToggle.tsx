import React from 'react';

/**
 * The text button that moves between the one-row gene strip and the full three-track figure (T798): `Show the full track` on the strip, `Show the one-row strip` in the figure's card. One
 * disclosure, so it carries `aria-expanded` (false on the strip, true in the figure), and it is the one place that spells its look: a text link in the accent (cyan-700 on white, 5.36:1;
 * cyan-400 on the dark surfaces), 24 px high at least, with the project's focus ring.
 */
export const TrackToggle = React.forwardRef<HTMLButtonElement, { expanded: boolean; onToggle: () => void; testId: string; children: React.ReactNode }>(
  ({ expanded, onToggle, testId, children }, ref) => (
    <button
      ref={ref}
      type="button"
      onClick={onToggle}
      aria-expanded={expanded}
      data-testid={testId}
      className="inline-flex items-center min-h-6 px-1 rounded-sm text-xs font-semibold underline underline-offset-2 text-cyan-700 hover:text-cyan-900 dark:text-cyan-400 dark:hover:text-cyan-300 cursor-pointer focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:outline-none"
    >
      {children}
    </button>
  ),
);
TrackToggle.displayName = 'TrackToggle';
