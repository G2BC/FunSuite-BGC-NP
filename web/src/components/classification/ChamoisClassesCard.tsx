import React from 'react';
import { Dna, Info } from 'lucide-react';
import { ChemicalClassification } from '../../types/bgc';
import {
  CHAMOIS_CITATION,
  CHAMOIS_LOCAL_STATEMENT,
  chamoisClassesByProbability,
  chamoisState,
} from '../../utils/chamois';

const CARD =
  'rounded-2xl border border-slate-200 dark:border-slate-800 bg-white/95 dark:bg-dark-900/90 p-5 shadow-sm space-y-3';

const NOTE =
  'flex items-start gap-2 rounded-xl border border-dashed border-slate-300 dark:border-slate-700 bg-slate-50 dark:bg-dark-950/40 px-3 py-2';

/**
 * The Chemical Classification CHAMOIS block of one BGC (T101): the ChemOnt classes CHAMOIS predicts from the BGC's genes
 * (upstream's own call, probability above `probability_threshold`), kept apart from ClassyFire's
 * labels (a different input: the genes, not the predicted SMILES). Drawn only when CHAMOIS answered (T429): "not requested" (the default,
 * opt-in) draws nothing but a plain line on the tab, and a requested run that gave this BGC nothing is listed with its recorded reason
 * (`ClassificationTab`, `utils/toolStates.ts`). Every value is shown as CHAMOIS returned it (the rows are sorted by probability for reading).
 */
export const ChamoisClassesCard: React.FC<{ classification?: ChemicalClassification | null }> = ({
  classification,
}) => {
  const state = chamoisState(classification);
  if (!state || state.kind !== 'available') return null;

  const title = (
    <div className="flex flex-wrap items-center gap-2">
      <Dna className="w-4 h-4 text-cyan-700 dark:text-cyan-400" aria-hidden="true" />
      <h4 id="chamois-heading" className="text-sm font-bold text-slate-800 dark:text-slate-100">
        CHAMOIS: ChemOnt classes from the BGC genes (local, optional)
      </h4>
    </div>
  );

  const { prediction } = state;
  const classes = chamoisClassesByProbability(prediction);
  return (
    <section aria-labelledby="chamois-heading" className={CARD}>
      {title}
      <p className="text-caption leading-relaxed text-slate-700 dark:text-slate-300">
        Predicted from the genes of this BGC&apos;s region, not from its structure, so it is independent of ClassyFire&apos;s
        labels above (which classify the predicted SMILES). Listed: every class whose probability is above{' '}
        {prediction.probability_threshold}, CHAMOIS&apos;s own call. {CHAMOIS_LOCAL_STATEMENT}
      </p>
      <dl className="grid grid-cols-1 sm:grid-cols-2 gap-x-6 gap-y-1 text-caption">
        <div className="flex gap-2">
          <dt className="font-semibold text-slate-700 dark:text-slate-300">Provenance</dt>
          <dd className="font-mono text-slate-800 dark:text-slate-200 break-all">{prediction.method}</dd>
        </div>
        <div className="flex gap-2">
          <dt className="font-semibold text-slate-700 dark:text-slate-300">Region read</dt>
          <dd className="font-mono text-slate-800 dark:text-slate-200 break-all">
            {prediction.genbank_file} ({prediction.record_name})
          </dd>
        </div>
        <div className="flex gap-2">
          <dt className="font-semibold text-slate-700 dark:text-slate-300">Genes</dt>
          <dd className="font-mono text-slate-800 dark:text-slate-200">{prediction.genes ?? 'not reported'}</dd>
        </div>
        <div className="flex gap-2">
          <dt className="font-semibold text-slate-700 dark:text-slate-300">Information content</dt>
          <dd className="font-mono text-slate-800 dark:text-slate-200">
            {typeof prediction.information_content === 'number' ? prediction.information_content.toFixed(3) : 'not reported'}
          </dd>
        </div>
        <div className="flex gap-2 sm:col-span-2">
          <dt className="font-semibold text-slate-700 dark:text-slate-300">Reference</dt>
          <dd className="text-slate-800 dark:text-slate-200">{CHAMOIS_CITATION}</dd>
        </div>
      </dl>

      {classes.length === 0 ? (
        <div role="note" className={NOTE}>
          <Info className="w-4 h-4 mt-0.5 shrink-0 text-slate-600 dark:text-slate-400" aria-hidden="true" />
          <p className="min-w-0 text-xs leading-relaxed text-slate-700 dark:text-slate-300">
            <span className="font-semibold text-slate-900 dark:text-slate-100">CHAMOIS ran and called no class for this region: </span>
            no ChemOnt class has a probability above {prediction.probability_threshold}.
          </p>
        </div>
      ) : (
        <div
          role="region"
          aria-label={`CHAMOIS ChemOnt classes of ${classification?.bgc_id ?? 'this BGC'}`}
          tabIndex={0}
          className="overflow-x-auto rounded-lg border border-slate-200 dark:border-slate-800 px-3 py-1 focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:outline-none"
        >
          <table className="w-full min-w-[28rem] text-left text-caption border-collapse">
            <caption className="sr-only">
              ChemOnt classes CHAMOIS predicts for {classification?.bgc_id}, most probable first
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
                  <td className="py-1.5">
                    <div className="flex items-center gap-2">
                      <span className="w-16 font-mono font-semibold text-slate-900 dark:text-slate-100">
                        {klass.probability.toFixed(3)}
                      </span>
                      <span
                        aria-hidden="true"
                        className="hidden sm:block h-2 w-24 rounded-full bg-slate-200 dark:bg-slate-800 overflow-hidden"
                      >
                        <span
                          className="block h-full rounded-full bg-cyan-600 dark:bg-cyan-400"
                          style={{ width: `${Math.round(klass.probability * 100)}%` }}
                        />
                      </span>
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
};
