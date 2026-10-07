import React from 'react';
import { Info } from 'lucide-react';
import type { BypassNote } from '../../utils/bypassReason';

/**
 * Says why a Bypassed cluster has no predicted structure (T188). A note, not an alert: nothing failed,
 * Step 2's Tractability Gate routed the cluster's class past structure prediction on purpose. The class
 * and the reason are what Step 2 recorded; the second paragraph is the Step 2 guide's own sentence for
 * the class, labelled as such, and exists only for the classes the guide explains
 * (`utils/bypassReason.ts`). Drawn by `ChemicalStructureViewer` only, and only for the Bypassed tier.
 */
export const BypassedNotice: React.FC<{ note: BypassNote }> = ({ note }) => (
  <div
    role="note"
    data-testid="bypassed-notice"
    className="flex items-start gap-2 rounded-xl border border-amber-700 dark:border-amber-500 bg-amber-50 dark:bg-amber-950/30 px-3 py-2"
  >
    <Info className="w-4 h-4 mt-0.5 shrink-0 text-amber-800 dark:text-amber-300" aria-hidden="true" />
    <div className="min-w-0 space-y-1 text-xs leading-relaxed text-amber-900 dark:text-amber-200">
      <p className="font-semibold">Step 2 did not predict a structure for this cluster.</p>
      <p className="break-words">
        {note.consensusClass ? (
          <>
            The Tractability Gate bypassed its class, <span className="font-semibold">{note.consensusClass}</span>.
          </>
        ) : (
          'The Tractability Gate bypassed this cluster.'
        )}{' '}
        {note.recordedReason
          ? `Reason recorded by Step 2: ${note.recordedReason.replace(/[.\s]+$/, '')}.`
          : 'Step 2 recorded no reason for it.'}
      </p>
      {note.documented && (
        <p className="break-words">
          <span className="font-semibold">
            Step 2 guide, section 2.1 ({note.documented.subject}):{' '}
          </span>
          {note.documented.quote}
        </p>
      )}
    </div>
  </div>
);
