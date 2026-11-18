import React from 'react';
import type { CompoundMarkSpec, MarkShape } from '../../utils/compoundMarks';

/** The class of each shape, spelled whole so that Tailwind keeps it in the stylesheet (a class built as `dv-mk-${shape}` would be dropped). */
const SHAPE_CLASS: Readonly<Record<MarkShape, string>> = {
  circle: 'dv-mk-circle',
  square: 'dv-mk-square',
  diamond: 'dv-mk-diamond',
  triangle: 'dv-mk-triangle',
  'triangle-down': 'dv-mk-triangle-down',
  cross: 'dv-mk-cross',
  ring: 'dv-mk-ring',
  frame: 'dv-mk-frame',
};

/**
 * The mark of one compound (T800): ten pixels of its colour in its shape (`utils/compoundMarks.ts` decides both). It stands beside the compound's name, so it is decorative
 * (`aria-hidden`) there; where it stands alone, as the point of a strip, pass `label` and it is an image with that name and a tooltip. The colour is a variable of the active theme: its light
 * and dark tones each hold 3:1 against the card (`frontendGuidelines.test.mjs` computes them), and no compound is told by colour alone.
 */
export const CompoundMark: React.FC<{ spec: CompoundMarkSpec; label?: string; style?: React.CSSProperties; className?: string }> = ({ spec, label, style, className }) => (
  <i
    className={`dv-mk ${SHAPE_CLASS[spec.shape]}${className ? ` ${className}` : ''}`}
    style={{ '--c': spec.tone, ...style } as React.CSSProperties}
    {...(label === undefined ? { 'aria-hidden': true } : { role: 'img', 'aria-label': label, title: label })}
  />
);
