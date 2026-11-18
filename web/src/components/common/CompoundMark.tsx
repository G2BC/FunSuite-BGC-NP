import React from 'react';
import type { CompoundMarkSpec } from '../../utils/compoundMarks';

/**
 * The mark of one compound (T800): ten pixels of its colour in its shape (`utils/compoundMarks.ts` decides both). It stands beside the compound's name, so it is decorative
 * (`aria-hidden`) there; where it stands alone, as the point of a strip, pass `label` and it is an image with that name and a tooltip. The colour is a variable of the active theme: its light
 * and dark tones each hold 3:1 against the card (`frontendGuidelines.test.mjs` computes them), and no compound is told by colour alone.
 */
export const CompoundMark: React.FC<{ spec: CompoundMarkSpec; label?: string; style?: React.CSSProperties; className?: string }> = ({ spec, label, style, className }) => (
  <i
    className={`dv-mk dv-mk-${spec.shape}${className ? ` ${className}` : ''}`}
    style={{ '--c': spec.tone, ...style } as React.CSSProperties}
    {...(label === undefined ? { 'aria-hidden': true } : { role: 'img', 'aria-label': label, title: label })}
  />
);
