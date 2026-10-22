import React, { useId, useState } from 'react';
import { ChevronDown, ChevronRight } from 'lucide-react';
import type { EvidenceRowView } from '../../utils/annotationRecord';
import { EvidenceLevelBadge } from './AnnotationBadges';

/**
 * Evidence rows as BGC Annotate wrote them (T281, spec §3.1-§3.2): each row's feature, the annotator and the tool with its
 * version, the `method` (provenance), the database searched, the annotator's level hint, the evidence class with its ECO id and,
 * behind a button under its feature, the row's qualifiers (T352: the keys the annotator's card documents, as recorded). Every value is the row's own
 * (`utils/annotationRecord.ts` makes the view); a value the row does not record is said so, never filled in. The table pages
 * client-side, `PAGE` rows at a time, like the app's other tables.
 */

const PAGE = 25;

const NONE = (
  <>
    <span aria-hidden="true">—</span>
    <span className="sr-only">not recorded</span>
  </>
);

/**
 * A row's qualifiers behind a button under its feature (a row has up to a few dozen, some a few KB), one key and value a line. They sit
 * in the first column, whose width is fixed, so opening them never pushes text past the table's scroll region; a row with none says so.
 */
const Qualifiers: React.FC<{ row: EvidenceRowView }> = ({ row }) => {
  const [open, setOpen] = useState(false);
  const listId = useId();
  if (row.qualifiers.length === 0) {
    return <div className="mt-1.5 text-caption text-slate-600 dark:text-slate-400">No qualifiers recorded.</div>;
  }
  return (
    <div className="mt-1.5 space-y-1.5">
      <button
        type="button"
        aria-expanded={open}
        aria-controls={listId}
        onClick={() => setOpen(!open)}
        className="inline-flex max-w-full items-center gap-1 px-2 py-0.5 rounded text-caption font-semibold bg-slate-100 dark:bg-dark-800 hover:bg-slate-200 dark:hover:bg-dark-700 text-slate-700 dark:text-slate-300 border border-slate-300 dark:border-slate-600 transition-colors cursor-pointer focus:outline-none focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400"
      >
        {open ? <ChevronDown className="w-3 h-3 shrink-0" aria-hidden="true" /> : <ChevronRight className="w-3 h-3 shrink-0" aria-hidden="true" />}
        <span>
          Qualifiers ({row.qualifiers.length})<span className="sr-only"> of {row.featureId}</span>
        </span>
      </button>
      {open && (
        <dl id={listId} className="space-y-1">
          {row.qualifiers.map((qualifier) => (
            <div key={qualifier.key}>
              <dt className="font-mono text-caption font-semibold text-slate-800 dark:text-slate-200 [overflow-wrap:anywhere]">{qualifier.key}</dt>
              <dd className="font-mono text-caption text-slate-700 dark:text-slate-300 [overflow-wrap:anywhere]">{qualifier.value}</dd>
            </div>
          ))}
        </dl>
      )}
    </div>
  );
};

export const EvidenceRowsTable: React.FC<{ rows: EvidenceRowView[]; label: string; testId?: string }> = ({ rows, label, testId }) => {
  const [shown, setShown] = useState(PAGE);
  const visible = rows.slice(0, shown);
  const more = rows.length - visible.length;
  return (
    <div className="space-y-2" data-testid={testId}>
      <div
        role="region"
        aria-label={`${label} (scrolls sideways on a narrow screen)`}
        tabIndex={0}
        className="overflow-x-auto rounded-lg border border-slate-200 dark:border-slate-800 px-3 py-1 focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:outline-none"
      >
        <table className="w-full min-w-[52rem] text-left text-xs border-collapse">
          <caption className="sr-only">{label}</caption>
          <thead>
            <tr className="border-b border-slate-200 dark:border-slate-800 text-slate-600 dark:text-slate-400 font-semibold uppercase tracking-wider text-caption">
              <th scope="col" className="py-2 pr-3">Feature</th>
              <th scope="col" className="py-2 pr-3">Annotator and tool</th>
              <th scope="col" className="py-2 pr-3">Method</th>
              <th scope="col" className="py-2 pr-3">Database</th>
              <th scope="col" className="py-2 pr-3">Level hint</th>
              <th scope="col" className="py-2 pr-3">Evidence class</th>
              <th scope="col" className="py-2">Score and position</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100 dark:divide-slate-800/60 align-top">
            {visible.map((row) => (
              <tr key={row.evidenceId}>
                <th scope="row" className="py-2 pr-3 text-left font-normal min-w-[14rem] max-w-[22rem]">
                  <div className="font-mono font-semibold text-slate-900 dark:text-slate-100 [overflow-wrap:anywhere]">{row.featureId}</div>
                  {row.label && <div className="text-slate-700 dark:text-slate-300 [overflow-wrap:anywhere]">{row.label}</div>}
                  <div className="font-mono text-caption text-slate-600 dark:text-slate-400 [overflow-wrap:anywhere]">
                    {row.featureType} · {row.evidenceId}
                  </div>
                  <Qualifiers row={row} />
                </th>
                <td className="py-2 pr-3 min-w-[9rem]">
                  <div className="font-mono text-slate-800 dark:text-slate-200 [overflow-wrap:anywhere]">{row.annotator}</div>
                  <div className="text-slate-700 dark:text-slate-300 [overflow-wrap:anywhere]">
                    {row.tool} {row.toolVersion}
                  </div>
                </td>
                <td className="py-2 pr-3 font-mono text-caption text-slate-700 dark:text-slate-300 min-w-[9rem] [overflow-wrap:anywhere]">
                  {row.method || NONE}
                </td>
                <td className="py-2 pr-3 text-slate-700 dark:text-slate-300 min-w-[8rem] [overflow-wrap:anywhere]">{row.database ?? NONE}</td>
                <td className="py-2 pr-3">
                  <EvidenceLevelBadge level={row.levelHint} />
                </td>
                <td className="py-2 pr-3 min-w-[9rem]">
                  <div className="font-mono text-caption text-slate-800 dark:text-slate-200 [overflow-wrap:anywhere]">{row.evidenceClass}</div>
                  {row.ecoId && <div className="font-mono text-caption text-slate-600 dark:text-slate-400">{row.ecoId}</div>}
                </td>
                <td className="py-2 min-w-[9rem] text-slate-700 dark:text-slate-300">
                  {row.score === null && row.position === null ? (
                    NONE
                  ) : (
                    <>
                      {row.score && <div className="[overflow-wrap:anywhere]">{row.score}</div>}
                      {row.position && <div className="[overflow-wrap:anywhere]">{row.position}</div>}
                    </>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {more > 0 && (
        <button
          type="button"
          onClick={() => setShown(shown + PAGE)}
          className="inline-flex items-center gap-1 px-2.5 py-1 rounded-md text-caption font-semibold bg-slate-100 dark:bg-dark-800 hover:bg-slate-200 dark:hover:bg-dark-700 text-slate-700 dark:text-slate-300 border border-slate-300 dark:border-slate-600 transition-colors cursor-pointer focus:outline-none focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400"
        >
          Show {Math.min(PAGE, more)} more of {more} not shown
        </button>
      )}
    </div>
  );
};
