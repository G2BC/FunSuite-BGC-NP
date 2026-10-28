import React, { useId } from 'react';
import type { ConsolidatedSampleReport } from '../../types/bgc';
import { bgcsWithReferenceFamily, readBigscapeMetadata, referenceRun } from '../../utils/bigscapeNetwork';

/**
 * What a single genome shows in place of gene cluster families (T451, audit C12, decision 56): the BGCs whose BiG-SCAPE family holds a MIBiG
 * entry, each with the entries, the pair distance BiG-SCAPE wrote (none where the entry is in the family through another record) and BiG-SCAPE's
 * own family id. Nothing here is computed: every value is the report's. It draws only for a run that compared with MIBiG references; with none
 * it is `null` (the page's statement says why there are no families), and with no BGC in a reference family it is one sentence, never an empty
 * table.
 */
export const ReferenceFamilyTable: React.FC<{ report: ConsolidatedSampleReport }> = ({ report }) => {
  const captionId = useId();
  const run = referenceRun(readBigscapeMetadata(report));
  if (!run) return null;
  const rows = bgcsWithReferenceFamily(report.bgcs ?? []);
  const at = run.cutoff !== null ? ` at cutoff ${run.cutoff}` : '';
  if (rows.length === 0) {
    return (
      <p data-testid="reference-family-none" className="text-xs text-slate-700 dark:text-slate-300 leading-relaxed [overflow-wrap:anywhere]">
        BiG-SCAPE compared the BGCs with MIBiG {run.version} and no entry shares a family with any of them{at}.
      </p>
    );
  }
  return (
    <section aria-labelledby={captionId} data-testid="reference-family-table" className="space-y-2">
      <h4 id={captionId} className="text-xs font-semibold text-slate-900 dark:text-slate-100">
        MIBiG {run.version} reference families{at}: {rows.length} BGC{rows.length === 1 ? '' : 's'}
      </h4>
      <div
        role="region"
        aria-label="BGCs that share a BiG-SCAPE family with a MIBiG entry"
        tabIndex={0}
        className="overflow-x-auto rounded-xl border border-slate-200 dark:border-slate-800 p-1 focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:outline-none"
      >
        <table className="w-full text-left text-xs">
          <thead className="bg-slate-50 dark:bg-dark-800 text-slate-700 dark:text-slate-300">
            <tr>
              <th scope="col" className="px-3 py-2 font-semibold">BGC</th>
              <th scope="col" className="px-3 py-2 font-semibold">MIBiG entry</th>
              <th scope="col" className="px-3 py-2 font-semibold">BiG-SCAPE distance</th>
              <th scope="col" className="px-3 py-2 font-semibold">Family</th>
              <th scope="col" className="px-3 py-2 font-semibold">Found through</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100 dark:divide-slate-800/60 text-slate-800 dark:text-slate-200">
            {rows.flatMap(({ bgcId, family }) =>
              family.entries.map((entry, index) => (
                <tr key={`${bgcId}:${entry.accession}`}>
                  <th scope="row" className="px-3 py-2 font-mono font-semibold whitespace-nowrap text-left">
                    {index === 0 ? bgcId : <span className="sr-only">{bgcId}</span>}
                  </th>
                  <td className="px-3 py-2 font-mono [overflow-wrap:anywhere]">{entry.accession}</td>
                  <td className="px-3 py-2 whitespace-nowrap">{entry.distance !== null ? entry.distance.toFixed(2) : 'in family, no pair below the cutoff'}</td>
                  <td className="px-3 py-2 font-mono whitespace-nowrap">{entry.familyId}</td>
                  <td className="px-3 py-2 [overflow-wrap:anywhere]">{entry.viaTools.length > 0 ? entry.viaTools.join(', ') : 'not recorded'}</td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>
      <p className="text-xs text-slate-700 dark:text-slate-300 leading-relaxed">
        A shared family is BiG-SCAPE's similarity of domain content, order and adjacency. It is not an identification of the BGC and says nothing about
        novelty.
      </p>
    </section>
  );
};
