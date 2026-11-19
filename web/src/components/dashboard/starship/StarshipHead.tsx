import React from 'react';
import type { FinalView } from '../../../utils/finalOutputFiles';
import type { HeadView } from '../../../utils/starshipDashboard';
import { FilesMenu } from '../FilesMenu';

/**
 * The head of the Starship dashboard (T801; `docs/redesign/proposal.md` section 6.4): the element's id, what Starbase records of it where it records it (family, navis, haplotype), its host organism and
 * strain, its taxon and lineage and the day of the run, the Files menu, and one line for each step that ended degraded or failed (the tools that lack a result); a step that completed says nothing.
 * The page's own heading is the visually hidden top heading of the app (`App.tsx`), so the id is drawn as text here and is no second heading.
 */
export const StarshipHead: React.FC<{ head: HeadView; sampleId: string | null; files: FinalView }> = ({ head, sampleId, files }) => (
  <div>
    <div className="flex items-start justify-between gap-4">
      <div className="min-w-0 flex-1">
        <p data-testid="dashboard-title" className="m-0 font-mono text-2xl font-semibold leading-tight text-slate-900 [overflow-wrap:anywhere] dark:text-slate-100">
          {head.id}
        </p>
        <p className="m-0 mt-1 flex flex-wrap items-baseline gap-x-5 gap-y-1 text-xs text-slate-600 dark:text-slate-400">
          {head.starbase.map((fact) => (
            <span key={fact.label}>
              {fact.label} <b className="font-semibold text-slate-900 dark:text-slate-100">{fact.value}</b>
            </span>
          ))}
          {(head.organism !== null || head.strain !== null) && (
            <span>
              {head.organism !== null && <em>{head.organism}</em>} {head.strain}
            </span>
          )}
          <span>Starship</span>
          {head.taxon !== null && <span className="font-mono">{head.taxon}</span>}
          {head.lineage !== null && <span title={head.lineage.full}>{head.lineage.short}</span>}
          {head.runDay !== null && <span>Run of {head.runDay}</span>}
        </p>
      </div>
      <FilesMenu sampleId={sampleId} view={files} />
    </div>
    {head.alerts.map((alert) => (
      <p
        key={alert.step}
        role="note"
        className="m-0 mt-3 flex flex-wrap gap-x-3 gap-y-0.5 rounded-md border border-amber-700 bg-amber-50 px-2.5 py-1.5 text-xs text-amber-900 dark:border-amber-500 dark:bg-amber-950/30 dark:text-amber-200"
      >
        <strong className="font-semibold">
          {alert.title}: {alert.levelWord}
        </strong>
        {alert.tools.length > 0 && <span>{alert.tools.join('; ')}</span>}
      </p>
    ))}
  </div>
);
