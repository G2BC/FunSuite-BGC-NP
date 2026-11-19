import React from 'react';
import { CompoundMark } from '../../common/CompoundMark';
import { compoundKeys, compoundMarkName } from '../../../utils/compoundMarks';
import type { CompoundKind, CompoundMarkSpec } from '../../../utils/compoundMarks';

/**
 * What the marks of a chart say (T802; the functions `compound_legend` and `symbol_legend` of `docs/redesign/tools/build_sections.py`). Up to six compounds each has its own colour and shape, named
 * here with its mark; with more, the colour says the kind of compound (a curated compound, a predicted core scaffold) with how many there are of each and the SHAPE says which, so the names stay
 * in the rows of the tables. `only` limits the legend to the compounds a chart draws (the ones a tool answered for).
 */
export const CompoundLegend: React.FC<{ names: readonly string[]; marks: readonly CompoundMarkSpec[]; kinds: readonly CompoundKind[]; only?: readonly number[]; label?: string }> = ({ names, marks, kinds, only, label = 'Compounds' }) => {
  const keys = compoundKeys(kinds);
  if (keys.length > 0) {
    return (
      <ul aria-label={label} className="mb-0 mt-2 flex list-none flex-wrap gap-x-3.5 gap-y-0.5 p-0 text-caption text-slate-600 dark:text-slate-400">
        {keys.map((key) => (
          <li key={key.kind} className="inline-flex items-center gap-1.5">
            <span className="dv-key" style={{ '--c': key.tone } as React.CSSProperties} aria-hidden="true" />
            {key.words} {key.count}
          </li>
        ))}
        <li>the shape of a mark says which</li>
      </ul>
    );
  }
  const shown = (only ?? names.map((_, i) => i)).filter((i) => marks[i] !== undefined && names[i] !== undefined);
  if (shown.length === 0) return null;
  return (
    <ul aria-label={label} className="mb-0 mt-2 flex list-none flex-wrap gap-x-3.5 gap-y-0.5 p-0 text-caption text-slate-900 dark:text-slate-100">
      {shown.map((i) => (
        <li key={i} className="inline-flex items-center gap-1.5" title={compoundMarkName(names[i], marks[i])}>
          <CompoundMark spec={marks[i]} />
          {names[i]}
        </li>
      ))}
    </ul>
  );
};
