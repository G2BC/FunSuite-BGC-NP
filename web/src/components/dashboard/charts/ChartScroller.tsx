import React from 'react';

/**
 * A figure wider than its panel (a table of many columns, a strip of marks) scrolls inside its own labelled region and never moves the page: `role="region"`, a name, one tab stop and the
 * keyboard ring drawn inside the box (T154, T161). At a width where the figure fits there is nothing to scroll and the region is a plain box.
 */
export const ChartScroller: React.FC<{ label: string; children: React.ReactNode }> = ({ label, children }) => (
  <div
    role="region"
    aria-label={label}
    tabIndex={0}
    className="overflow-x-auto focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:outline-none focus-visible:ring-inset"
  >
    {children}
  </div>
);
