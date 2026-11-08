import React from 'react';
import { Dna } from 'lucide-react';
import { ChemicalClassification } from '../../types/bgc';
import { RuleLink } from '../common/RuleLink';
import { CHAMOIS_LOCAL_STATEMENT, CHAMOIS_MIN_PROBABILITY, chamoisClassesByProbability, chamoisProvenance, chamoisState } from '../../utils/chamois';

const CARD =
  'rounded-2xl border border-slate-200 dark:border-slate-800 bg-white/95 dark:bg-dark-900/90 p-5 shadow-sm space-y-3';

/**
 * The CHAMOIS ChemOnt classes of one BGC (T101; T770, the user's decision of 2026-11-08: a class counts only at probability >= 0.9): the classes CHAMOIS predicts from the BGC's
 * genes, kept apart from ClassyFire's labels (a different input: the genes, not the predicted SMILES). Drawn only when CHAMOIS answered (T429): "not requested" (the default,
 * opt-in) draws nothing, and a requested run that gave this BGC nothing is listed with its recorded reason (`ClassificationTab`, `utils/toolStates.ts`). A run that answered
 * and has no class at the floor is one short line. Every value is CHAMOIS' own (the rows are sorted by probability for reading); the method, the region it read and the
 * citation are the heading's tooltip, and `utils/chamois.ts` holds the floor (a report written under the earlier floor of 0.5 is read at 0.9 too).
 */
export const ChamoisClassesCard: React.FC<{ classification?: ChemicalClassification | null }> = ({ classification }) => {
  const state = chamoisState(classification);
  if (!state || state.kind !== 'available') return null;

  const { prediction } = state;
  const classes = chamoisClassesByProbability(prediction);
  return (
    <section aria-labelledby="chamois-heading" data-testid="chamois-classes" className={CARD}>
      <div className="flex flex-wrap items-center gap-2">
        <Dna className="w-4 h-4 text-cyan-700 dark:text-cyan-400" aria-hidden="true" />
        <h4 id="chamois-heading" title={`${chamoisProvenance(prediction)}. ${CHAMOIS_LOCAL_STATEMENT}`} className="text-sm font-bold text-slate-800 dark:text-slate-100">
          CHAMOIS ChemOnt classes, probability &ge; {CHAMOIS_MIN_PROBABILITY}
        </h4>
        <span className="text-xs">
          <RuleLink id="CC-10" />
        </span>
      </div>
      {classes.length === 0 ? (
        <p data-testid="chamois-none" className="text-xs text-slate-700 dark:text-slate-300">
          No ChemOnt class at this probability.
        </p>
      ) : (
        <div
          role="region"
          aria-label={`CHAMOIS ChemOnt classes of ${classification?.bgc_id ?? 'this BGC'}`}
          tabIndex={0}
          className="overflow-x-auto rounded-lg border border-slate-200 dark:border-slate-800 px-3 py-1 focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:outline-none"
        >
          <table className="w-full min-w-[16rem] text-left text-xs border-collapse">
            <caption className="sr-only">
              ChemOnt classes CHAMOIS predicts for {classification?.bgc_id} at probability {CHAMOIS_MIN_PROBABILITY} or more, most probable first
            </caption>
            <thead>
              <tr className="text-slate-600 dark:text-slate-400 uppercase tracking-wider border-b border-slate-200 dark:border-slate-800">
                <th scope="col" className="py-1.5 pr-3 font-semibold">ChemOnt class</th>
                <th scope="col" className="py-1.5 pr-3 font-semibold">ChemOnt id</th>
                <th scope="col" className="py-1.5 font-semibold">Probability</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 dark:divide-slate-800/60">
              {classes.map((klass) => (
                <tr key={klass.chemont_id} className="align-middle">
                  <th scope="row" className="py-1.5 pr-3 text-left font-semibold text-slate-800 dark:text-slate-200">
                    {klass.name}
                  </th>
                  <td className="py-1.5 pr-3 font-mono text-slate-700 dark:text-slate-300">{klass.chemont_id}</td>
                  <td className="py-1.5 font-mono font-semibold text-slate-900 dark:text-slate-100">{klass.probability.toFixed(3)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
};
