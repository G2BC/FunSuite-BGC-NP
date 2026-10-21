import React from 'react';
import { Info } from 'lucide-react';
import type { BypassNote } from '../../utils/bypassReason';

/**
 * Says why a cluster the Chemical Structure step ran no structure engine for has no predicted structure (T188). A note, not an alert:
 * nothing failed, the route assembles nothing on purpose. The class and the reason are what the Chemical Structure step recorded; a
 * record that carries its structure route opens with the route's word (T244: "Class only: the Chemical Structure step did not predict a
 * structure for this cluster.", `note.heading`, worded by `utils/bypassReason.ts`), and a record of an older report
 * says the Tractability Gate bypassed it, as it was written. For a cluster whose locus holds an iterative PKS core
 * (T204: its consolidated class is `PKS`) the tools and strings the Chemical Structure step recorded are listed as written, instead of
 * saying the class was bypassed. The last paragraph is the Chemical Structure guide's own sentence for the class or the iterative
 * PKS, labelled as such, and exists only for what the guide explains. Drawn by `ChemicalStructureViewer` only, and only
 * while `isBypassed()` (the code keeps the name "bypassed" for "no structure engine ran"; the words say the route).
 */
export const BypassedNotice: React.FC<{ note: BypassNote }> = ({ note }) => (
  <div
    role="note"
    data-testid="bypassed-notice"
    className="flex items-start gap-2 rounded-xl border border-amber-700 dark:border-amber-500 bg-amber-50 dark:bg-amber-950/30 px-3 py-2"
  >
    <Info className="w-4 h-4 mt-0.5 shrink-0 text-amber-800 dark:text-amber-300" aria-hidden="true" />
    <div className="min-w-0 space-y-1 text-xs leading-relaxed text-amber-900 dark:text-amber-200">
      <p className="font-semibold">{note.heading}</p>
      <p className="break-words">
        {note.route !== null ? (
          note.consensusClass && (
            <>
              Its consolidated class is <span className="font-semibold">{note.consensusClass}</span>.
            </>
          )
        ) : note.iterativePks.length > 0 ? (
          <>
            The Tractability Gate bypassed this cluster
            {note.consensusClass && (
              <>
                , whose consolidated class is <span className="font-semibold">{note.consensusClass}</span>
              </>
            )}
            .
          </>
        ) : note.consensusClass ? (
          <>
            The Tractability Gate bypassed its class, <span className="font-semibold">{note.consensusClass}</span>.
          </>
        ) : (
          'The Tractability Gate bypassed this cluster.'
        )}{' '}
        {note.recordedReason
          ? `Reason recorded by the Chemical Structure step: ${note.recordedReason.replace(/[.\s]+$/, '')}.`
          : 'The Chemical Structure step recorded no reason for it.'}
      </p>
      {note.iterativePks.length > 0 && (
        <p className="break-words" data-testid="bypassed-iterative-pks-evidence">
          <span className="font-semibold">Tool classes that name an iterative PKS: </span>
          {note.iterativePks.map((entry) => `${entry.tool_name} ${entry.original_id}: ${entry.raw_class}`).join('; ')}.
        </p>
      )}
      {note.documented && (
        <p className="break-words">
          <span className="font-semibold">
            Chemical Structure guide, section 2.1 ({note.documented.subject}):{' '}
          </span>
          {note.documented.quote}
        </p>
      )}
    </div>
  </div>
);
