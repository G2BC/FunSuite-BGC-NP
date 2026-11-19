import React from 'react';
import type { ElementRecordRow } from '../../../utils/starshipElement';

/**
 * What Starbase records of the element beyond the head (T801; the function `element_section` of `docs/redesign/tools/build_dashboards.py`, `docs/redesign/proposal.md` section 6.4): the
 * StarshipID, the direct and terminal inverted repeats, the host assembly, the curation status, the evidence, the source dataset and the release, each as the final output's Starship summary
 * holds it. A field the record leaves empty or writes as "not recorded" is not drawn; no field at all, no section.
 */
export const ElementRecord: React.FC<{ rows: readonly ElementRecordRow[] }> = ({ rows }) => {
  if (rows.length === 0) return null;
  return (
    <section aria-labelledby="element-record-heading" className="mt-6 max-w-full border-t-2 border-slate-900 pt-2 dark:border-slate-100 min-[1100px]:max-w-[calc(50%-20px)]">
      <header className="mb-1 flex flex-wrap items-baseline justify-between gap-x-3">
        <h2 id="element-record-heading" className="m-0 text-sm font-semibold text-slate-900 dark:text-slate-100">
          Element record
        </h2>
        <span className="text-caption text-slate-600 dark:text-slate-400">Starbase</span>
      </header>
      <dl className="m-0 text-xs">
        {rows.map((row) => (
          <div key={row.column} className="flex items-baseline justify-between gap-4 border-b border-slate-200 py-[3px] dark:border-slate-800">
            <dt className="min-w-0 flex-1 text-slate-600 [overflow-wrap:anywhere] dark:text-slate-400">{row.label}</dt>
            <dd className={`m-0 min-w-0 max-w-[64%] text-right font-medium text-slate-900 [overflow-wrap:anywhere] dark:text-slate-100 ${row.mono ? 'font-mono' : ''}`}>{row.value}</dd>
          </div>
        ))}
      </dl>
    </section>
  );
};
