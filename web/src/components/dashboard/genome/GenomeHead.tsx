import React from 'react';
import type { FinalView } from '../../../utils/finalOutputFiles';
import type { HeadView } from '../../../utils/starshipDashboard';
import { FilesMenu } from '../FilesMenu';
import { HostContextFact } from '../HostContextFact';
import { StepAlerts } from '../StepAlerts';

/**
 * The head of the genome dashboard (T804; `docs/redesign/proposal.md` section 6.3): the organism and strain as its title (the sample's id where the result records neither), the id, the kind of input,
 * the taxon and lineage, the day of the run and the host context the run declared (T813, with its tooltip), the Files menu, and one line for each step that ended degraded or failed. The page's own heading is the visually hidden top heading of the app (`App.tsx`),
 * so the title is text here and no second heading.
 */
export const GenomeHead: React.FC<{ head: HeadView; sampleId: string | null; files: FinalView }> = ({ head, sampleId, files }) => (
  <div>
    <div className="flex items-start justify-between gap-4">
      <div className="min-w-0 flex-1">
        <p data-testid="dashboard-title" className="m-0 text-2xl font-semibold leading-tight text-slate-900 [overflow-wrap:anywhere] dark:text-slate-100">
          {head.organism === null && head.strain === null ? (
            <span className="font-mono">{head.id}</span>
          ) : (
            <>
              {head.organism !== null && <em>{head.organism}</em>} {head.strain}
            </>
          )}
        </p>
        <p className="m-0 mt-1 flex flex-wrap items-baseline gap-x-5 gap-y-1 text-xs text-slate-600 dark:text-slate-400">
          <span className="font-mono">{head.id}</span>
          <span>Genome</span>
          {head.taxon !== null && <span className="font-mono">{head.taxon}</span>}
          {head.lineage !== null && <span title={head.lineage.full}>{head.lineage.short}</span>}
          {head.runDay !== null && <span>Run of {head.runDay}</span>}
          <HostContextFact host={head.hostContext} />
        </p>
      </div>
      <FilesMenu sampleId={sampleId} view={files} />
    </div>
    <StepAlerts alerts={head.alerts} />
  </div>
);
