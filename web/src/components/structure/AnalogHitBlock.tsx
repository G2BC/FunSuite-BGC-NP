import React from 'react';
import { Library } from 'lucide-react';
import type { TierAStructurePrediction } from '../../types/bgc';
import { ANALOG_NONE, ANALOG_NOT_RECORDED, ANALOG_NO_STRUCTURE, analogHits } from '../../utils/structureRoute';

/**
 * The closest characterised cluster of the BGC, by name only (T236, decision D4): the MIBiG KnownClusterBlast top hit and/or
 * FunBGCeX's Similar BGC, each with its accession, compound name and the tool's own similarity, as recorded. It is a reference, not
 * a structure and not a claim that this cluster makes the compound: the block says that no structure is recorded for it. The two
 * similarities are different numbers and are never put side by side as one scale. Nothing is shown for a record without a route
 * (an older report).
 */
export const AnalogHitBlock: React.FC<{ prediction?: TierAStructurePrediction | null }> = ({ prediction }) => {
  const view = analogHits(prediction);
  if (!view) return null;
  return (
    <section
      aria-labelledby="analog-hit-heading"
      data-testid="analog-hit"
      className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white/95 dark:bg-dark-900/90 shadow-sm p-4 sm:p-6 space-y-3"
    >
      <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
        <Library className="w-4 h-4 shrink-0 text-indigo-700 dark:text-indigo-400" aria-hidden="true" />
        <h4 id="analog-hit-heading" className="text-sm font-bold text-slate-800 dark:text-slate-100">
          Closest characterised cluster
        </h4>
      </div>

      {view.state !== 'hits' ? (
        <p className="text-xs italic text-slate-700 dark:text-slate-300 break-words" data-testid="analog-hit-empty">
          {view.state === 'none' ? ANALOG_NONE : ANALOG_NOT_RECORDED}
        </p>
      ) : (
        <>
          <p className="text-xs text-slate-700 dark:text-slate-300" data-testid="analog-hit-no-structure">
            {ANALOG_NO_STRUCTURE}
          </p>
          <ul className="list-none space-y-3">
            {view.hits.map((hit, index) => (
              <li
                key={index}
                data-testid="analog-hit-entry"
                className="rounded-xl border border-slate-200 dark:border-slate-800 bg-slate-50 dark:bg-dark-950/60 p-3 space-y-1"
              >
                <p className="text-caption font-bold uppercase tracking-wider text-slate-600 dark:text-slate-400 break-words">
                  {hit.source}
                </p>
                <dl className="grid grid-cols-1 sm:grid-cols-[auto_1fr] gap-x-4 gap-y-0.5 text-xs">
                  <dt className="text-slate-600 dark:text-slate-400">Accession</dt>
                  <dd className="min-w-0 font-mono font-semibold text-slate-800 dark:text-slate-200 break-all">
                    {hit.accession ?? 'Not recorded'}
                  </dd>
                  <dt className="text-slate-600 dark:text-slate-400">Compound</dt>
                  <dd className="min-w-0 text-slate-800 dark:text-slate-200 break-words [overflow-wrap:anywhere]">
                    {hit.name ?? 'No compound name recorded'}
                  </dd>
                  {hit.clusterType && (
                    <>
                      <dt className="text-slate-600 dark:text-slate-400">MIBiG cluster type</dt>
                      <dd className="min-w-0 text-slate-800 dark:text-slate-200 break-words [overflow-wrap:anywhere]">{hit.clusterType}</dd>
                    </>
                  )}
                  <dt className="text-slate-600 dark:text-slate-400">Similarity</dt>
                  <dd className="min-w-0 text-slate-800 dark:text-slate-200 break-words [overflow-wrap:anywhere]">
                    {hit.similarity === null ? (
                      'No similarity recorded'
                    ) : (
                      <>
                        <span className="font-mono font-semibold">{hit.similarity}</span>
                        {hit.basis && <span className="text-slate-600 dark:text-slate-400"> ({hit.basis})</span>}
                      </>
                    )}
                  </dd>
                </dl>
              </li>
            ))}
          </ul>
        </>
      )}
    </section>
  );
};
