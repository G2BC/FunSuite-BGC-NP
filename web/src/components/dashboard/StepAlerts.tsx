import React from 'react';
import type { StepAlert } from '../../utils/starshipDashboard';

/**
 * One line for each step that ended degraded or failed, with the tools that lack a result (`utils/starshipDashboard.ts` `stepAlerts`); a step that completed says nothing. A note, not an alert: the run
 * went on and the page draws what it has. Both dashboards' heads draw it (the genome's and the Starship's), so a degraded step is worded in one place.
 */
export const StepAlerts: React.FC<{ alerts: readonly StepAlert[] }> = ({ alerts }) => (
  <>
    {alerts.map((alert) => (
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
  </>
);
