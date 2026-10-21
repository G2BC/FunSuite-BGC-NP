import React from 'react';
import { ANNOTATION_ROLE_COLORS, ANNOTATION_ROLE_FALLBACK } from '../../utils/colorScales';
import { LEVEL_NAMES, roleWord } from '../../utils/annotationRecord';
import type { EvidenceLevel } from '../../types/bgc';

/**
 * The two marks of a BGC Annotate summary (T281): a gene's role and its evidence level. Each is words first (the role as
 * reconciliation says it, the level's code and its vocabulary name for assistive technology), the colour only a second cue.
 */

/** The fill, outline and ink of a role (a role the palette does not hold is neutral). */
export const annotationRoleColor = (role: string) => ANNOTATION_ROLE_COLORS[role] ?? ANNOTATION_ROLE_FALLBACK;

/** A role as a chip: its fill, the ink `readableTextColor` gives, and its words. */
export const AnnotationRoleChip: React.FC<{ role: string }> = ({ role }) => {
  const colour = annotationRoleColor(role);
  return (
    <span
      data-testid="annotation-role-chip"
      className="inline-block max-w-full px-2 py-0.5 rounded-md text-caption font-semibold shadow-sm [overflow-wrap:anywhere]"
      style={{ backgroundColor: colour.bg, color: colour.text }}
    >
      {roleWord(role)}
    </span>
  );
};

/** Each level's outline, fill and text in both themes: E1 the strongest evidence, E5 none that informs a role. */
const LEVEL_TONES: Readonly<Record<EvidenceLevel, string>> = {
  E1: 'border-emerald-700 dark:border-emerald-500 bg-emerald-50 dark:bg-emerald-950/40 text-emerald-800 dark:text-emerald-300',
  E2: 'border-teal-700 dark:border-teal-500 bg-teal-50 dark:bg-teal-950/40 text-teal-800 dark:text-teal-300',
  E3: 'border-cyan-700 dark:border-cyan-500 bg-cyan-50 dark:bg-cyan-950/40 text-cyan-800 dark:text-cyan-300',
  E4: 'border-amber-700 dark:border-amber-500 bg-amber-50 dark:bg-amber-950/40 text-amber-900 dark:text-amber-200',
  E5: 'border-dashed border-slate-500 dark:border-slate-400 bg-slate-50 dark:bg-dark-950 text-slate-700 dark:text-slate-300',
};
const NEUTRAL_TONE = 'border-slate-500 dark:border-slate-400 bg-slate-50 dark:bg-dark-950 text-slate-700 dark:text-slate-300';

/** A level as a badge: the code is shown, the vocabulary's name is in the accessible name and the tooltip. */
export const EvidenceLevelBadge: React.FC<{ level: string }> = ({ level }) => {
  const known = (level in LEVEL_NAMES ? level : null) as EvidenceLevel | null;
  const name = known ? LEVEL_NAMES[known] : null;
  return (
    <span
      data-testid="evidence-level-badge"
      title={name ? `${level}: ${name}` : level}
      className={`inline-block px-1.5 py-0.5 rounded-md border font-mono text-caption font-bold ${known ? LEVEL_TONES[known] : NEUTRAL_TONE}`}
    >
      {level}
      {name && <span className="sr-only">: {name}</span>}
    </span>
  );
};
