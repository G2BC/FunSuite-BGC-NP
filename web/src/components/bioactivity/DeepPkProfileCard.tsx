import React from 'react';
import { ExternalLink } from 'lucide-react';
import { DEEPPK_PRIVACY_STATEMENT, type DeepPkReading } from '../../utils/deeppk';
import type { ProfileTableView } from '../../utils/curatedProfile';
import { StructureScopeChip } from '../common/StructureScopeChip';

/** The one line that labels every Deep-PK value: they are the predictions of a REST service (`utils/stepStatus.ts` holds the long form of the label). */
export const DEEPPK_REST_LINE = 'Predictions of a REST service, not reproducible';

const NoValue: React.FC = () => (
  <span className="text-slate-600 dark:text-slate-400">
    <span aria-hidden="true">&mdash;</span>
    <span className="sr-only">no value</span>
  </span>
);

/** One endpoint of one compound, in Deep-PK's own words: the prediction, its probability where the service gives one, and what it says beside them. */
const Cell: React.FC<{ reading: DeepPkReading | null }> = ({ reading }) =>
  reading === null ? (
    <NoValue />
  ) : (
    <>
      <span className="font-mono font-semibold text-slate-900 dark:text-slate-100 break-words">{reading.value}</span>
      {reading.probability !== null && <span className="ml-1.5 font-mono text-slate-700 dark:text-slate-300">{reading.probability}</span>}
      {reading.note !== null && <span className="block text-caption text-slate-700 dark:text-slate-300 break-words">{reading.note}</span>}
    </>
  );

/**
 * All of Deep-PK's endpoints for the compounds of a BGC's structure of record (T95; T770, the user's answer of 2026-11-08, "All 73, grouped"): the service's own categories
 * (Absorption, Distribution, Metabolism, Excretion, Toxicity, General Properties), a compact table for each with a row for each endpoint and a column for each compound, every
 * value as the service gave it. One short line says they are the predictions of a REST service (the long label, the privacy statement and the retrieval date are its tooltip).
 * A compound the run asked Deep-PK about and that has no answer is one line with the recorded reason; Deep-PK not asked, or no answer at all, draws nothing here
 * (`BioactivityTab` lists a failure). `utils/curatedProfile.ts` (`profileTableView`) is the one reader of the record, `utils/deeppk.ts` (`deepPkMatrix`) the grouping.
 */
export const DeepPkProfileCard: React.FC<{ view: ProfileTableView | null }> = ({ view }) => {
  const matrix = view?.deeppk ?? null;
  const absent = (view?.rows ?? []).filter((row) => row.deeppkWhy !== null);
  if (!view || (!matrix && absent.length === 0)) return null;
  return (
    <section aria-labelledby="deeppk-heading" data-testid="deeppk-profile" className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white/95 dark:bg-dark-900/90 p-5 shadow-sm space-y-3">
      <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
        <ExternalLink className="w-4 h-4 text-cyan-700 dark:text-cyan-400" aria-hidden="true" />
        <h4 id="deeppk-heading" className="text-sm font-bold text-slate-800 dark:text-slate-100">
          Deep-PK{matrix ? ` (${matrix.endpoints} endpoints)` : ''}
        </h4>
        <StructureScopeChip view={view.scope} />
        {matrix && (
          <p
            data-testid="deeppk-rest-line"
            title={`${DEEPPK_PRIVACY_STATEMENT} ${matrix.methods.join(', ')}; retrieved ${matrix.retrieved.join(', ')}.`}
            className="text-caption text-slate-700 dark:text-slate-300"
          >
            {DEEPPK_REST_LINE}
            <span className="sr-only">
              . {DEEPPK_PRIVACY_STATEMENT} {matrix.methods.join(', ')}; retrieved {matrix.retrieved.join(', ')}.
            </span>
          </p>
        )}
      </div>
      {matrix?.sections.map((section) => (
        <details key={section.category} open data-testid={`deeppk-section-${section.category}`} className="text-xs">
          <summary className="cursor-pointer rounded font-bold text-slate-900 dark:text-slate-100 focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:outline-none">
            {section.category} <span className="font-mono text-caption font-normal text-slate-600 dark:text-slate-400">({section.rows.length})</span>
          </summary>
          <div
            role="region"
            aria-label={`Deep-PK ${section.category} endpoints`}
            tabIndex={0}
            className="mt-1.5 overflow-x-auto rounded-lg border border-slate-200 dark:border-slate-800 px-3 py-1 focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:outline-none"
          >
            <table className="w-full table-fixed text-left text-caption border-collapse" style={{ minWidth: `${9 + 8 * matrix.columns.length}rem` }}>
              <caption className="sr-only">Deep-PK {section.category} endpoints</caption>
              <thead>
                <tr className="text-slate-600 dark:text-slate-400 uppercase tracking-wider border-b border-slate-200 dark:border-slate-800">
                  <th scope="col" className="w-36 py-1.5 pr-3 font-semibold">Endpoint</th>
                  {matrix.columns.map((column) => (
                    <th key={column.key} scope="col" className="py-1.5 pr-3 font-semibold normal-case tracking-normal break-words">
                      {column.name}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 dark:divide-slate-800/60">
                {section.rows.map((row, index) => (
                  <tr key={`${row.name}/${index}`} className="align-top">
                    <th scope="row" className="py-1.5 pr-3 text-left font-semibold text-slate-800 dark:text-slate-200 break-words">
                      {row.name}
                    </th>
                    {row.cells.map((cell, column) => (
                      <td key={matrix.columns[column].key} className="py-1.5 pr-3 text-slate-800 dark:text-slate-200">
                        <Cell reading={cell} />
                      </td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </details>
      ))}
      {absent.length > 0 && (
        <ul data-testid="deeppk-absent" className="space-y-1 text-caption text-slate-800 dark:text-slate-200">
          {absent.map((row) => (
            <li key={row.key} className="[overflow-wrap:anywhere]">
              <span className="font-semibold">{row.name}</span>: Deep-PK gave no answer. {row.deeppkWhy}
            </li>
          ))}
        </ul>
      )}
    </section>
  );
};
