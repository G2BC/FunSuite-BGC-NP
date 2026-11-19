import React from 'react';
import { ANNOTATION_ROLE_COLORS, ANNOTATION_ROLE_FALLBACK } from '../../../utils/colorScales';

/**
 * The colour of a role beside its words, with the second cue the figures give it (the map's arrows, the legend): a gene of unknown role is an outline, a gene of scaffold biosynthesis is taller.
 * Decorative (`aria-hidden`): the role's words stand beside it.
 */
export const RoleSwatch: React.FC<{ role: string }> = ({ role }) => {
  const colour = ANNOTATION_ROLE_COLORS[role] ?? ANNOTATION_ROLE_FALLBACK;
  const open = role === 'unknown';
  return (
    <i
      aria-hidden="true"
      className={`inline-block w-2.5 flex-none rounded-sm border-[1.5px] align-[-1px] ${role === 'scaffold_biosynthesis' ? 'h-[15px]' : 'h-2.5'} ${open ? 'border-dashed' : ''}`}
      style={{ background: open ? 'transparent' : colour.bg, borderColor: open ? 'var(--dv-edge)' : colour.border }}
    />
  );
};
