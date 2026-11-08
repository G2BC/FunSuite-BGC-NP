import React from 'react';
import { funbgcsEntryTitle, type FunbgcsEntryView } from '../../utils/funbgcs';

/**
 * FunBGCeX's own "Similar BGC" of a BGC (T134): an entry of the FunBGCs database, shown apart from
 * the MIBiG hit and never labelled MIBiG. Data comes from `funbgcsEntryOf()` (utils/funbgcs). Since T771 the Synteny tab has no card for it: the
 * entry's record is the tab's record block of the FunBGCs source (`utils/syntenyRecord.ts`).
 */

/** Compact tag for a table cell: the entry's id, with the full statement as its tooltip. */
export const FunbgcsEntryChip: React.FC<{ view: FunbgcsEntryView }> = ({ view }) => (
  <span
    className="inline-flex items-center gap-1 px-1.5 py-0.5 rounded border border-slate-500 dark:border-slate-500 bg-slate-50 dark:bg-dark-800 text-caption text-slate-700 dark:text-slate-300 cursor-help"
    title={funbgcsEntryTitle(view.entry)}
  >
    <span>FunBGCs</span>
    <span className="font-mono font-semibold">{view.entry.accession}</span>
  </span>
);
