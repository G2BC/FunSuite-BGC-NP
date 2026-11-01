import React from 'react';
import { Info } from 'lucide-react';
import type { BypassNote } from '../../utils/bypassReason';

/**
 * Says why a cluster the Chemical Structure step ran no structure engine for has no predicted structure (T188). A note, not an alert: nothing failed, the
 * route assembles nothing on purpose. T630 (board decision 73): the route's word is the badge in the card's header and this note says the reason the Chemical
 * Structure step recorded ONCE, as written, with no heading that repeats the route, no sentence about the class (the BGC's header has it) and no subtitle; a
 * cluster whose locus holds an iterative PKS core keeps the tools and strings the step recorded, as written (data). A record of an older report
 * (no route) keeps its one sentence that the Tractability Gate bypassed it, as it was written. Drawn by `ChemicalStructureViewer` only, and only
 * while `isBypassed()` (the code keeps the name "bypassed" for "no structure engine ran"; the words say the route).
 */
export const BypassedNotice: React.FC<{ note: BypassNote }> = ({ note }) => {
  const reason = note.recordedReason
    ? `Reason: ${note.recordedReason.replace(/[.\s]+$/, '')}.`
    : 'The Chemical Structure step recorded no reason for it.';
  return (
    <div
      role="note"
      data-testid="bypassed-notice"
      className="flex items-start gap-2 rounded-xl border border-amber-700 dark:border-amber-500 bg-amber-50 dark:bg-amber-950/30 px-3 py-2"
    >
      <Info className="w-4 h-4 mt-0.5 shrink-0 text-amber-800 dark:text-amber-300" aria-hidden="true" />
      <div className="min-w-0 space-y-1 text-xs leading-relaxed text-amber-900 dark:text-amber-200">
        <p className="break-words [overflow-wrap:anywhere]">
          {note.route === null &&
            (note.iterativePks.length > 0 ? (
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
            ))}
          {note.route === null && ' '}
          {reason}
        </p>
        {note.iterativePks.length > 0 && (
          <p className="break-words [overflow-wrap:anywhere]" data-testid="bypassed-iterative-pks-evidence">
            <span className="font-semibold">Tool classes that name an iterative PKS: </span>
            {note.iterativePks.map((entry) => `${entry.tool_name} ${entry.original_id}: ${entry.raw_class}`).join('; ')}.
          </p>
        )}
      </div>
    </div>
  );
};
