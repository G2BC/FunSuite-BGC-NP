import React from 'react';
import { Info } from 'lucide-react';

/**
 * The one line that says what an address asked for when the app showed another place (T795, `docs/redesign/proposal.md` §6.2: "an unknown cluster, or a view this scope, kind or
 * sample does not have: the dashboard opens and one line at the top says what the address asked for. Never a silent change of page"). The words are `utils/sampleViews.ts`'s.
 */
export const RouteNotice: React.FC<{ text: string }> = ({ text }) => (
  <p
    role="status"
    data-testid="route-notice"
    className="mb-3 flex items-start gap-2 rounded-xl border border-slate-400 dark:border-slate-600 bg-slate-100 dark:bg-dark-900 px-3 py-2 text-xs text-slate-800 dark:text-slate-200 break-words [overflow-wrap:anywhere]"
  >
    <Info className="w-3.5 h-3.5 mt-0.5 shrink-0 text-slate-700 dark:text-slate-300" aria-hidden="true" />
    <span className="min-w-0">{text}</span>
  </p>
);
