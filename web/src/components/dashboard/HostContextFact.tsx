import React, { useId } from 'react';
import type { HeadView } from '../../utils/starshipDashboard';

/**
 * The host context the run declared, a fact of a dashboard's head beside the day of the run (T813). It is a value, drawn whenever the dataset records the virulence run: the undeclared default
 * ("Not declared (default)") too, because the tooltip is where the reasons are. The tooltip (a `title`, with the same words in an `sr-only` description for a screen reader, the pattern of the
 * resistance components) holds every tool left out for want of a declared host with the reason the report records, the release gates that are not open and the statement of the two host tracks:
 * every word is `utils/annotationRecord.ts`'s (`hostContextLine`), never a sentence of the page (board decision 73). A dataset that records no run draws nothing.
 */
export const HostContextFact: React.FC<{ host: HeadView['hostContext'] }> = ({ host }) => {
  const descriptionId = useId();
  if (host === null) return null;
  return (
    <>
      <span data-testid="host-context" data-host={host.hostContext} title={host.titleLines.join('\n')} aria-describedby={descriptionId}>
        Host context <b className="font-semibold text-slate-900 underline decoration-dotted underline-offset-2 dark:text-slate-100">{host.hostWords}</b>
      </span>
      <span id={descriptionId} className="sr-only">
        {host.titleLines.join(' ')}
      </span>
    </>
  );
};
