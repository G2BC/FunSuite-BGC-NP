import React from 'react';
import { ChemicalClassification } from '../../types/bgc';
import { clusterClassesView } from '../../utils/curatedClassification';

/**
 * The classes of the cluster itself, each once (T770): MIBiG's class (of the curated donor entry, or KnownClusterBlast's for a cluster with no curated match), KnownClusterBlast's
 * class of the top hit as evidence where it is not already the MIBiG class, the rule-based class and the scaffold family. A row exists only for a value the record holds
 * (`utils/curatedClassification.ts` `clusterClassesView` is the one reader); a record with none draws nothing. The compounds' own classes are the table's.
 */
export const ClassificationFacts: React.FC<{ classification?: ChemicalClassification | null }> = ({ classification }) => {
  const rows = clusterClassesView(classification);
  if (rows.length === 0) return null;
  return (
    <section
      aria-label="Classes of the cluster"
      data-testid="cluster-classes"
      className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white/95 dark:bg-dark-900/90 p-5 shadow-sm"
    >
      <dl className="grid grid-cols-1 sm:grid-cols-[max-content_1fr] gap-x-6 gap-y-1.5 text-xs">
        {rows.map((row) => (
          <React.Fragment key={row.id}>
            <dt className="font-semibold text-slate-700 dark:text-slate-300">{row.label}</dt>
            <dd className="font-mono font-semibold text-slate-900 dark:text-slate-100 [overflow-wrap:anywhere]">{row.value}</dd>
          </React.Fragment>
        ))}
      </dl>
    </section>
  );
};
