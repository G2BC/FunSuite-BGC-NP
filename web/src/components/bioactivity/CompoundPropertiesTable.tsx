import React from 'react';
import { bgcLinkProps } from '../../utils/openBgc';
import { OBSERVED_LABEL, PROFILE_BENCHMARK_HEADING, type ProfileTableView } from '../../utils/curatedProfile';
import { CHEMICAL_STRUCTURE, stepLabel } from '../../utils/steps';
import { StructureScopeChip } from '../common/StructureScopeChip';

const BASIS_WORDS: Record<string, string> = { curated: 'Curated compounds' };

/**
 * The local properties of the compounds of a BGC's structure of record (T770, the user's review of 2026-11-08): one compact table, a row for each compound (the curated
 * compounds, or the cluster's predicted structure) and a column for each property some compound has a value for (MW, LogP, TPSA, HBD, HBA, RotB, QED, Lipinski violations).
 * Data first (decision 73): a column nobody fills is not drawn; the curated bioactivities are a count with a link to the Chemical Structure tab, which lists them, and only where
 * MIBiG records some; a comparison of a prediction with a curated observation is said only where a rule compared something; a tool that FAILED for a compound is one line under the
 * table; the superseded prediction's properties sit in a disclosure as a benchmark. `utils/curatedProfile.ts` (`profileTableView`) is the one reader of the record.
 */
export const CompoundPropertiesTable: React.FC<{ view: ProfileTableView | null; bgcId: string }> = ({ view, bgcId }) => {
  if (!view) return null;
  const failures = view.rows.flatMap((row) => row.failures.map((f) => ({ row, ...f })));
  const comparisons = view.rows.filter((row) => row.comparison !== null);
  if (view.columns.length === 0 && failures.length === 0 && comparisons.length === 0 && !view.benchmark) return null;
  return (
    <section
      aria-labelledby="compound-properties-heading"
      data-testid="compound-properties"
      className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white/95 dark:bg-dark-900/90 p-5 shadow-sm space-y-3"
    >
      <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
        <h4 id="compound-properties-heading" className="text-sm font-bold text-slate-800 dark:text-slate-100">
          Properties
        </h4>
        {view.basis !== 'predicted' && (
          <span className="inline-flex items-center rounded-xl border border-slate-500 dark:border-slate-400 bg-slate-50 dark:bg-dark-800 px-2 py-0.5 text-caption font-semibold text-slate-800 dark:text-slate-200">
            {BASIS_WORDS[view.basis]}
          </span>
        )}
        <StructureScopeChip view={view.scope} />
      </div>
      {view.columns.length > 0 && (
        <div
          role="region"
          aria-label="Local properties of the compounds"
          tabIndex={0}
          className="overflow-x-auto rounded-lg border border-slate-200 dark:border-slate-800 px-3 py-1 focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:outline-none"
        >
          <table className="w-full min-w-[28rem] text-left text-xs border-collapse">
            <caption className="sr-only">Local properties of each compound</caption>
            <thead>
              <tr className="text-slate-600 dark:text-slate-400 uppercase tracking-wider border-b border-slate-200 dark:border-slate-800">
                <th scope="col" className="py-1.5 pr-3 font-semibold">Compound</th>
                {view.columns.map((column) => (
                  <th key={column.id} scope="col" className="py-1.5 pr-3 text-right font-semibold whitespace-nowrap">
                    {column.label}
                  </th>
                ))}
                {view.hasObservations && (
                  <th scope="col" title={OBSERVED_LABEL} className="py-1.5 text-right font-semibold whitespace-nowrap">
                    Curated bioactivities
                  </th>
                )}
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 dark:divide-slate-800/60">
              {view.rows.map((row) => (
                <tr key={row.key} className="align-top">
                  <th scope="row" title={row.origin ?? undefined} className="min-w-[9rem] py-1.5 pr-3 text-left font-semibold text-slate-900 dark:text-slate-100 break-words">
                    {row.name}
                  </th>
                  {view.columns.map((column) => (
                    <td key={column.id} className="py-1.5 pr-3 text-right font-mono text-slate-800 dark:text-slate-200">
                      {row.values[column.id] ?? (
                        <span className="text-slate-600 dark:text-slate-400">
                          <span aria-hidden="true">&mdash;</span>
                          <span className="sr-only">no value</span>
                        </span>
                      )}
                    </td>
                  ))}
                  {view.hasObservations && (
                    <td className="py-1.5 text-right font-mono text-slate-800 dark:text-slate-200">
                      {row.observationCount > 0 ? (
                        <a
                          {...bgcLinkProps(bgcId, 'structure')}
                          aria-label={`${row.observationCount} curated bioactivities of ${row.name}, listed on the ${stepLabel(CHEMICAL_STRUCTURE)} tab`}
                          className="rounded-sm underline text-cyan-800 dark:text-cyan-300 focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:outline-none"
                        >
                          {row.observationCount}
                        </a>
                      ) : (
                        <span className="text-slate-600 dark:text-slate-400">
                          <span aria-hidden="true">&mdash;</span>
                          <span className="sr-only">none recorded</span>
                        </span>
                      )}
                    </td>
                  )}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {comparisons.length > 0 && (
        <ul data-testid="compound-comparisons" className="space-y-1 text-caption text-slate-800 dark:text-slate-200">
          {comparisons.map((row) => (
            <li key={row.key} className="[overflow-wrap:anywhere]">
              <span className="font-semibold">{row.name}</span>: {row.comparison}
            </li>
          ))}
        </ul>
      )}
      {failures.length > 0 && (
        <ul data-testid="compound-property-failures" className="space-y-1 text-caption text-slate-800 dark:text-slate-200">
          {failures.map((f) => (
            <li key={`${f.row.key}/${f.tool}`} className="[overflow-wrap:anywhere]">
              <span className="font-semibold">{f.row.name}</span>: {f.tool} failed. {f.why}
            </li>
          ))}
        </ul>
      )}
      {view.benchmark && (
        <details data-testid="curated-profile-benchmark" className="text-xs">
          <summary className="cursor-pointer rounded font-semibold text-slate-800 dark:text-slate-200 focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:outline-none">{PROFILE_BENCHMARK_HEADING}</summary>
          <div className="mt-2 space-y-1 pl-4">
            <StructureScopeChip view={view.benchmark.scope} />
            <p className="[overflow-wrap:anywhere]">{view.benchmark.note}</p>
            <p className="[overflow-wrap:anywhere]">Local properties of the predicted structure: {view.benchmark.values.join(', ') || view.benchmark.why || 'no value recorded'}.</p>
          </div>
        </details>
      )}
    </section>
  );
};
