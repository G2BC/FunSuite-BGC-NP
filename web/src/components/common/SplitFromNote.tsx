import React from 'react';
import { ConsolidatedBGC } from '../../types/bgc';
import { splitView } from '../../utils/bgcSplit';
import { Breakable } from './Breakable';

/**
 * The BGC page's note for a BGC the consolidation cut out of a larger consensus BGC (T443 part c): what it was cut from, the anchor
 * genes and the rule's version, all as the report recorded them (`utils/bgcSplit.ts` reads the record). A whole BGC, and a report
 * written before the split rule, draw nothing (decision 52: no empty component).
 */
export function SplitFromNote({ bgc }: { bgc: ConsolidatedBGC }) {
  const view = splitView(bgc);
  if (view === null) return null;
  return (
    <p
      role="note"
      data-testid="split-from-note"
      className="mt-1 max-w-3xl text-xs leading-relaxed text-slate-700 dark:text-slate-300 [overflow-wrap:anywhere]"
    >
      <span className="font-semibold">Split from {view.from}.</span> {view.rest}
    </p>
  );
}

/** The Explorer's tag under a split BGC's id (T443 part c); nothing for a whole BGC, so no cell is drawn empty. */
export function SplitFromTag({ bgc }: { bgc: ConsolidatedBGC }) {
  const view = splitView(bgc);
  if (view === null) return null;
  return (
    <span data-testid="split-from-tag" className="block font-sans text-xs font-normal text-slate-700 dark:text-slate-300 pr-3">
      <Breakable text={view.tag} />
    </span>
  );
}
