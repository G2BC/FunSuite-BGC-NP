import React from 'react';
import { AlertTriangle, Dna, Info } from 'lucide-react';
import { ChemicalClassification } from '../../types/bgc';
import {
  CHAMOIS_CITATION,
  CHAMOIS_HOW_TO_ENABLE,
  CHAMOIS_LOCAL_STATEMENT,
  ChamoisState,
  chamoisClassesByProbability,
  chamoisState,
  chamoisStateCounts,
} from '../../utils/chamois';

const CARD =
  'rounded-2xl border border-slate-200 dark:border-slate-800 bg-white/95 dark:bg-dark-900/90 p-5 shadow-sm space-y-3';

const NOTE =
  'flex items-start gap-2 rounded-xl border border-dashed border-slate-300 dark:border-slate-700 bg-slate-50 dark:bg-dark-950/40 px-3 py-2';

const EmptyState: React.FC<{ state: Exclude<ChamoisState, { kind: 'available' }> }> = ({ state }) => {
  if (state.kind === 'failed') {
    return (
      <div
        role="alert"
        className="flex items-start gap-2 rounded-xl border border-rose-300 dark:border-rose-800 bg-rose-50 dark:bg-rose-950/30 px-3 py-2"
      >
        <AlertTriangle className="w-4 h-4 mt-0.5 shrink-0 text-rose-700 dark:text-rose-300" aria-hidden="true" />
        <p className="min-w-0 text-xs leading-relaxed text-rose-900 dark:text-rose-200 break-words">
          <span className="font-semibold">Requested, but CHAMOIS gave no prediction for this BGC: </span>
          {state.error}
        </p>
      </div>
    );
  }
  return (
    <div role="note" className={NOTE}>
      <Info className="w-4 h-4 mt-0.5 shrink-0 text-slate-600 dark:text-slate-400" aria-hidden="true" />
      <div className="min-w-0 space-y-1 text-xs leading-relaxed text-slate-700 dark:text-slate-300 [overflow-wrap:anywhere]">
        {state.kind === 'not_requested' && (
          <>
            <p>
              <span className="font-semibold text-slate-900 dark:text-slate-100">CHAMOIS was not requested for this sample. </span>
              It did not run, so ChemOnt classes were not predicted from this BGC&apos;s genes. To add them,{' '}
              {CHAMOIS_HOW_TO_ENABLE}.
            </p>
            <p>{CHAMOIS_LOCAL_STATEMENT}</p>
          </>
        )}
        {state.kind === 'no_answer' && (
          <p>
            <span className="font-semibold text-slate-900 dark:text-slate-100">Requested, but no answer was recorded: </span>
            the report holds no CHAMOIS prediction for this BGC and names no error.
          </p>
        )}
        {state.kind === 'unknown' && (
          <p>
            <span className="font-semibold text-slate-900 dark:text-slate-100">No CHAMOIS block in this report. </span>
            It was written before CHAMOIS became opt-in, so it does not record whether CHAMOIS was requested. To add it,
            run funsuite chemical-classification --chamois on the sample.
          </p>
        )}
      </div>
    </div>
  );
};

/**
 * The Chemical Classification CHAMOIS block of one BGC (T101): the ChemOnt classes CHAMOIS predicts from the BGC's genes
 * (upstream's own call, probability above `probability_threshold`), kept apart from ClassyFire's
 * labels (a different input: the genes, not the predicted SMILES), or a truthful empty state that
 * tells "not requested" (the default, opt-in) from a requested run that gave this BGC nothing.
 * Every value is shown as CHAMOIS returned it (the rows are sorted by probability for reading).
 */
export const ChamoisClassesCard: React.FC<{ classification?: ChemicalClassification | null }> = ({
  classification,
}) => {
  const state = chamoisState(classification);
  if (!state) return null;

  const title = (
    <div className="flex flex-wrap items-center gap-2">
      <Dna className="w-4 h-4 text-cyan-700 dark:text-cyan-400" aria-hidden="true" />
      <h4 id="chamois-heading" className="text-sm font-bold text-slate-800 dark:text-slate-100">
        CHAMOIS: ChemOnt classes from the BGC genes (local, optional)
      </h4>
    </div>
  );

  if (state.kind !== 'available') {
    return (
      <section aria-labelledby="chamois-heading" className={CARD}>
        {title}
        <EmptyState state={state} />
      </section>
    );
  }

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

/**
 * One line above the Chemical Classification table (T101): how many BGCs carry CHAMOIS predictions, and why the
 * others do not. When no BGC has any it says CHAMOIS was not requested, never "0 predicted".
 */
export const ChamoisSampleSummary: React.FC<{ records: Array<ChemicalClassification | null | undefined> }> = ({
  records,
}) => {
  const counts = chamoisStateCounts(records);
  const total = records.filter(Boolean).length;
  if (total === 0) return null;

  const clauses: string[] = [];
  if (counts.available) clauses.push(`${counts.available} with CHAMOIS ChemOnt classes`);
  if (counts.failed) clauses.push(`${counts.failed} requested with no prediction (each BGC's Chemical Classification tab says why)`);
  if (counts.no_answer) clauses.push(`${counts.no_answer} requested with no answer recorded`);
  if (counts.unknown) clauses.push(`${counts.unknown} from a report written before the opt-in, which does not record whether CHAMOIS was requested`);

  const notRequested = counts.not_requested === total;
  return (
    <div role="note" className={NOTE}>
      <Info className="w-4 h-4 mt-0.5 shrink-0 text-slate-600 dark:text-slate-400" aria-hidden="true" />
      <p className="min-w-0 text-xs leading-relaxed text-slate-700 dark:text-slate-300 [overflow-wrap:anywhere]">
        <span className="font-semibold text-slate-900 dark:text-slate-100">CHAMOIS (local, optional): </span>
        {notRequested
          ? `not requested for this sample, so no ChemOnt classes were predicted from the BGC genes. To add them, ${CHAMOIS_HOW_TO_ENABLE}.`
          : `${clauses.join('; ')}${counts.not_requested ? `; ${counts.not_requested} not requested` : ''} (of ${total} clusters). Open a cluster's Chemical Classification tab for its classes.`}
      </p>
    </div>
  );
};
