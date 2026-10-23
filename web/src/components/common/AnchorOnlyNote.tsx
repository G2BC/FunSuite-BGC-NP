import React from 'react';
import { ToolEvidence } from '../../types/bgc';
import { ANCHOR_ONLY_TEXT, anchorOnlyNotes, evidenceBasis } from '../../utils/boundaryProvenance';

/**
 * Says so when a BGC's whole span rests on anchor-only evidence (T125): every tool that found it
 * recorded `boundary_method = not_computed` (an icsBGC locus without cassis.pl borders, a SMIPS
 * anchor gene), so the span is an anchor gene, not a cluster someone delimited. Renders nothing
 * when any tool computed a span.
 */
export const AnchorOnlyNote: React.FC<{
  predictions: ReadonlyArray<ToolEvidence> | null | undefined;
}> = ({ predictions }) => {
  if (!evidenceBasis(predictions).allAnchorOnly) return null;
  return (
    <span className="mt-1 flex flex-col items-start gap-0.5 whitespace-normal font-sans" title={ANCHOR_ONLY_TEXT}>
      <span className="inline-block px-2 py-0.5 rounded-md border font-semibold text-caption bg-amber-50 text-amber-900 border-amber-700 dark:bg-amber-950/40 dark:text-amber-200 dark:border-amber-500">
        Anchor gene only
      </span>
      <span className="text-caption text-slate-700 dark:text-slate-300">no cluster boundary computed</span>
      {/* the reason the producer recorded for it (T431), verbatim */}
      {anchorOnlyNotes(predictions).map((note) => (
        <span key={note} data-testid="anchor-only-reason" className="max-w-[16rem] text-caption text-slate-600 dark:text-slate-400 [overflow-wrap:anywhere]">
          {note}
        </span>
      ))}
    </span>
  );
};
