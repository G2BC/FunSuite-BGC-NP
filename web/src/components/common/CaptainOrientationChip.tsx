import React from 'react';
import { ArrowLeft, ArrowRight, CircleQuestionMark } from 'lucide-react';
import { CaptainOrientation, OrientationState, StrandGlyph } from '../../utils/captainOrientation';

// The chip that says whether a nearest candidate captain is oriented like the BGC's first gene (T193). One component for every
// view, so the three states (and the one an older report has) look the same everywhere. `same` is the one drawn apart: a filled
// chip, the pair the active navigation tab uses (slate-950 on cyan-600, 5.48:1; on cyan-400 in the dark theme), with a heavier
// weight; the others are outlined chips on the surface (slate-700 / slate-300 text, slate-500 / slate-400 border, 4.7:1 and
// better). The state is also its words and its arrows (the captain's strand, then the first gene's: two arrows the same way for
// `same`, facing ways for `opposite`, a question mark where a strand is not known), and the undetermined and not-recorded chips
// have a dashed border: nothing here is carried by colour alone. A FunSuite heuristic on one genome, never a Starship call.

const CHIP_STYLE: Record<OrientationState, string> = {
  same: 'bg-cyan-600 dark:bg-cyan-400 text-slate-950 border-cyan-700 dark:border-cyan-400 font-bold',
  opposite: 'bg-white dark:bg-dark-900 text-slate-700 dark:text-slate-300 border-slate-500 dark:border-slate-400 font-semibold',
  undetermined:
    'bg-white dark:bg-dark-900 text-slate-700 dark:text-slate-300 border-dashed border-slate-500 dark:border-slate-400 font-semibold',
  not_recorded:
    'bg-white dark:bg-dark-900 text-slate-700 dark:text-slate-300 border-dashed border-slate-500 dark:border-slate-400 font-semibold',
};

const Glyph: React.FC<{ kind: StrandGlyph }> = ({ kind }) =>
  kind === 'right' ? (
    <ArrowRight className="w-3.5 h-3.5" strokeWidth={3} />
  ) : kind === 'left' ? (
    <ArrowLeft className="w-3.5 h-3.5" strokeWidth={3} />
  ) : (
    <CircleQuestionMark className="w-3.5 h-3.5" strokeWidth={2.5} />
  );

export const CaptainOrientationChip: React.FC<{ orientation: CaptainOrientation }> = ({ orientation }) => (
  <span
    data-captain-orientation={orientation.state}
    className={`inline-flex max-w-full items-center gap-1.5 px-2 py-0.5 rounded-full border text-caption leading-tight ${CHIP_STYLE[orientation.state]}`}
  >
    <span className="inline-flex items-center gap-0.5" aria-hidden="true">
      {orientation.glyph.map((kind, index) => (
        <Glyph key={index} kind={kind} />
      ))}
    </span>
    <span>{orientation.chipText}</span>
  </span>
);
