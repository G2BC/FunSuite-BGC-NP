import React from 'react';
import { Info } from 'lucide-react';
import { classyfireMatch, STEREO_FREE_CLASS_TEXT } from '../../utils/classyfireMatch';
import type { ChemicalClassification } from '../../types/bgc';

/**
 * What a ClassyFire card says about how the service's answer was matched to the structure (T462, board decision 57). Read through
 * `utils/classyfireMatch.ts`, the one reader of `metadata.classyfire.matched_on`: a class of the compound WITHOUT stereochemistry (the service answered
 * the entity of the structure's stereo-free key) gets an amber note with the sentence and both InChIKeys; an exact answer and a report that does not
 * record the match get one plain line; a record with no ClassyFire answer gets nothing (`utils/toolStates.ts` says why a tool answered nothing).
 */
export const ClassyFireMatchNote: React.FC<{ classification: Pick<ChemicalClassification, 'metadata'> | null | undefined }> = ({ classification }) => {
  const view = classyfireMatch(classification);
  if (view.state === 'no_answer') return null;
  if (view.state === 'stereo_free') {
    return (
      <div
        role="note"
        data-testid="classyfire-stereo-free-note"
        className="mb-3 flex items-start gap-2 rounded-xl border border-amber-700 dark:border-amber-500 bg-amber-50 dark:bg-amber-950/30 px-3 py-2"
      >
        <Info className="w-4 h-4 mt-0.5 shrink-0 text-amber-800 dark:text-amber-300" aria-hidden="true" />
        <div className="min-w-0 space-y-1 text-xs leading-relaxed text-amber-900 dark:text-amber-200">
          <p className="font-semibold [overflow-wrap:anywhere]">{view.text}</p>
          {view.keys && <p className="font-mono text-caption [overflow-wrap:anywhere]">{view.keys}</p>}
        </div>
      </div>
    );
  }
  return (
    <p data-testid={`classyfire-match-${view.state === 'exact' ? 'exact' : 'not-recorded'}`} className="mb-3 text-caption text-slate-700 dark:text-slate-300 [overflow-wrap:anywhere]">
      {view.text}
      {view.state === 'exact' && view.keys ? <span className="font-mono"> {view.keys}</span> : null}
    </p>
  );
};

/**
 * The compact form of the same sentence for a card that prints ClassyFire's class in a line of its own (the molecule gallery): the one constant,
 * `STEREO_FREE_CLASS_TEXT`, and nothing else. The caller decides whether it applies (`showsStereoFreeClass`).
 */
export const StereoFreeClassCaption: React.FC = () => (
  <p role="note" data-testid="gallery-stereo-free-class" className="mb-2 text-caption text-amber-900 dark:text-amber-200 [overflow-wrap:anywhere]">
    {STEREO_FREE_CLASS_TEXT}
  </p>
);
