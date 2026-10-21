import React from 'react';
import { AlertTriangle, ExternalLink, Info } from 'lucide-react';
import { BioactivityProperties, DeepPKEndpointPrediction } from '../../types/bgc';
import {
  DEEPPK_HOW_TO_ENABLE,
  DEEPPK_PRIVACY_STATEMENT,
  DeepPkState,
  deepPkInterpretation,
  deepPkState,
  deepPkStateCounts,
  groupDeepPkEndpoints,
} from '../../utils/deeppk';

const CARD =
  'rounded-2xl border border-slate-200 dark:border-slate-800 bg-white/95 dark:bg-dark-900/90 p-5 shadow-sm space-y-3';

const NOTE =
  'flex items-start gap-2 rounded-xl border border-dashed border-slate-300 dark:border-slate-700 bg-slate-50 dark:bg-dark-950/40 px-3 py-2';

/** A table cell that holds no value: a dash for sighted users, the reason for screen readers. */
const NoValue: React.FC<{ reason: string }> = ({ reason }) => (
  <span className="text-slate-600 dark:text-slate-400" title={reason}>
    <span aria-hidden="true">&mdash;</span>
    <span className="sr-only">{reason}</span>
  </span>
);

const EndpointRow: React.FC<{ endpoint: DeepPKEndpointPrediction }> = ({ endpoint }) => {
  const interpretation = deepPkInterpretation(endpoint.interpretation);
  return (
    <tr className="align-top">
      <th scope="row" className="py-1.5 pr-3 text-left font-semibold text-slate-800 dark:text-slate-200">
        {endpoint.name}
      </th>
      <td className="py-1.5 pr-3 font-mono font-semibold text-slate-900 dark:text-slate-100">
        {String(endpoint.prediction)}
      </td>
      <td className="py-1.5 pr-3 font-mono text-slate-800 dark:text-slate-200">
        {typeof endpoint.probability === 'number' ? (
          String(endpoint.probability)
        ) : (
          <NoValue
            reason={
              endpoint.task === 'regression'
                ? 'not applicable: a regression endpoint has no probability'
                : 'the service returned no probability'
            }
          />
        )}
      </td>
      <td className="py-1.5 text-slate-700 dark:text-slate-300 break-words">
        {interpretation ?? <NoValue reason="the service gave no interpretation" />}
      </td>
    </tr>
  );
};

const EmptyState: React.FC<{ state: Exclude<DeepPkState, { kind: 'available' }> }> = ({ state }) => {
  if (state.kind === 'failed') {
    return (
      <div
        role="alert"
        className="flex items-start gap-2 rounded-xl border border-rose-300 dark:border-rose-800 bg-rose-50 dark:bg-rose-950/30 px-3 py-2"
      >
        <AlertTriangle className="w-4 h-4 mt-0.5 shrink-0 text-rose-700 dark:text-rose-300" aria-hidden="true" />
        <p className="text-xs leading-relaxed text-rose-900 dark:text-rose-200 break-words">
          <span className="font-semibold">Requested, but Deep-PK did not predict this structure: </span>
          {state.error}
        </p>
      </div>
    );
  }
  return (
    <div role="note" className={NOTE}>
      <Info className="w-4 h-4 mt-0.5 shrink-0 text-slate-600 dark:text-slate-400" aria-hidden="true" />
      <div className="space-y-1 text-xs leading-relaxed text-slate-700 dark:text-slate-300">
        {state.kind === 'withheld' && (
          <p data-testid="deeppk-withheld">
            <span className="font-semibold text-slate-900 dark:text-slate-100">Not sent to Deep-PK: </span>
            {state.reason}. Nothing about this structure left the machine.
          </p>
        )}
        {state.kind === 'not_requested' && (
          <>
            <p>
              <span className="font-semibold text-slate-900 dark:text-slate-100">Deep-PK was not requested for this sample. </span>
              Nothing was sent to the Deep-PK server, and these pharmacokinetic and toxicity predictions were not
              computed. To add them, {DEEPPK_HOW_TO_ENABLE}.
            </p>
            <p>{DEEPPK_PRIVACY_STATEMENT}</p>
          </>
        )}
        {state.kind === 'no_smiles' && (
          <p>
            <span className="font-semibold text-slate-900 dark:text-slate-100">No Deep-PK prediction: </span>
            this cluster has no predicted structure (SMILES), so there was nothing to send.
          </p>
        )}
        {state.kind === 'no_answer' && (
          <p>
            <span className="font-semibold text-slate-900 dark:text-slate-100">Requested, but no answer was recorded: </span>
            the report holds no Deep-PK prediction for this structure and names no error.
          </p>
        )}
        {state.kind === 'unknown' && (
          <p>
            <span className="font-semibold text-slate-900 dark:text-slate-100">No Deep-PK block in this report. </span>
            It was written before Deep-PK became opt-in, so it does not record whether Deep-PK was requested. To add
            it, run funsuite bioactivity-properties --deeppk on the sample.
          </p>
        )}
      </div>
    </div>
  );
};

/**
 * The Bioactivity & Properties Deep-PK block of one BGC (T95): the service's own endpoints grouped by the categories it
 * reports, apart from ADMET-AI's fields (same-named properties keep both producers' labels), or
 * a truthful empty state that tells "not requested" (the default, opt-in) from a failure and from
 * a cluster with no structure. Every value is shown as the service returned it.
 */
export const DeepPkProfileCard: React.FC<{ bioactivity?: BioactivityProperties | null }> = ({ bioactivity }) => {
  const state = deepPkState(bioactivity);
  if (!state) return null;

  const title = (
    <div className="flex flex-wrap items-center gap-2">
      <ExternalLink className="w-4 h-4 text-cyan-700 dark:text-cyan-400" aria-hidden="true" />
      <h4 id="deeppk-heading" className="text-sm font-bold text-slate-800 dark:text-slate-100">
        Deep-PK: pharmacokinetics &amp; toxicity (external server, optional)
      </h4>
    </div>
  );

  if (state.kind !== 'available') {
    return (
      <section aria-labelledby="deeppk-heading" className={CARD}>
        {title}
        <EmptyState state={state} />
      </section>
    );
  }

  const { profile } = state;
  const groups = groupDeepPkEndpoints(profile.endpoints);
  return (
    <section aria-labelledby="deeppk-heading" className={CARD}>
      {title}
      <p className="text-caption leading-relaxed text-slate-700 dark:text-slate-300">
        Deep-PK&apos;s own predictions ({profile.endpoints.length} endpoints), kept apart from the ADMET-AI values above:
        where both cover a property (BBB, hERG, solubility, logP) each keeps its own label. {DEEPPK_PRIVACY_STATEMENT}
      </p>
      <dl className="grid grid-cols-1 sm:grid-cols-2 gap-x-6 gap-y-1 text-caption">
        <div className="flex gap-2">
          <dt className="font-semibold text-slate-700 dark:text-slate-300">Provenance</dt>
          <dd className="font-mono text-slate-800 dark:text-slate-200 break-all">{profile.method}</dd>
        </div>
        <div className="flex gap-2">
          <dt className="font-semibold text-slate-700 dark:text-slate-300">Job</dt>
          <dd className="font-mono text-slate-800 dark:text-slate-200 break-all">
            {profile.job_id} ({profile.pred_type})
          </dd>
        </div>
        <div className="flex gap-2">
          <dt className="font-semibold text-slate-700 dark:text-slate-300">Retrieved</dt>
          <dd className="font-mono text-slate-800 dark:text-slate-200">{profile.retrieved_at.slice(0, 10)}</dd>
        </div>
        <div className="flex gap-2 sm:col-span-2">
          <dt className="font-semibold text-slate-700 dark:text-slate-300">Structure sent</dt>
          <dd className="font-mono text-slate-800 dark:text-slate-200 break-all">{profile.submitted_smiles}</dd>
        </div>
      </dl>

      <div className="space-y-4">
        {groups.map((group) => (
          <div key={group.category} className="space-y-1.5">
            <h5 className="text-xs font-bold text-slate-900 dark:text-slate-100">
              {group.category}{' '}
              <span className="font-mono text-caption font-normal text-slate-600 dark:text-slate-400">
                ({group.endpoints.length})
              </span>
            </h5>
            <div
              role="region"
              aria-label={`Deep-PK ${group.category} endpoints`}
              tabIndex={0}
              className="overflow-x-auto rounded-lg border border-slate-200 dark:border-slate-800 px-3 py-1 focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:outline-none"
            >
              <table className="w-full min-w-[32rem] text-left text-caption border-collapse">
                <caption className="sr-only">Deep-PK {group.category} endpoints of {bioactivity?.bgc_id}</caption>
                <thead>
                  <tr className="text-slate-600 dark:text-slate-400 uppercase tracking-wider border-b border-slate-200 dark:border-slate-800">
                    <th scope="col" className="py-1.5 pr-3 font-semibold">Endpoint</th>
                    <th scope="col" className="py-1.5 pr-3 font-semibold">Prediction</th>
                    <th scope="col" className="py-1.5 pr-3 font-semibold">Probability</th>
                    <th scope="col" className="py-1.5 font-semibold">Interpretation</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100 dark:divide-slate-800/60">
                  {group.endpoints.map((endpoint) => (
                    <EndpointRow key={`${endpoint.category}/${endpoint.name}`} endpoint={endpoint} />
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        ))}
      </div>
    </section>
  );
};

/**
 * One line above the Bioactivity & Properties table (T95): how many clusters carry Deep-PK predictions, and why the
 * others do not. When no cluster has any it says Deep-PK was not requested, never "0 profiled".
 */
export const DeepPkSampleSummary: React.FC<{ records: Array<BioactivityProperties | null | undefined> }> = ({ records }) => {
  const counts = deepPkStateCounts(records);
  const total = records.filter(Boolean).length;
  if (total === 0) return null;

  const clauses: string[] = [];
  if (counts.available) clauses.push(`${counts.available} with Deep-PK predictions`);
  if (counts.withheld) clauses.push(`${counts.withheld} not sent (a partial structure with a wildcard atom, or a route that predicts no structure)`);
  if (counts.failed) clauses.push(`${counts.failed} the service could not process`);
  if (counts.no_answer) clauses.push(`${counts.no_answer} requested with no answer recorded`);
  if (counts.no_smiles) clauses.push(`${counts.no_smiles} without a predicted structure`);
  if (counts.unknown) clauses.push(`${counts.unknown} in a report that does not record whether Deep-PK was requested`);

  const notRequested = counts.not_requested === total;
  return (
    <div role="note" className={NOTE}>
      <Info className="w-4 h-4 mt-0.5 shrink-0 text-slate-600 dark:text-slate-400" aria-hidden="true" />
      <p className="text-xs leading-relaxed text-slate-700 dark:text-slate-300">
        <span className="font-semibold text-slate-900 dark:text-slate-100">Deep-PK (external service, optional): </span>
        {notRequested
          ? `not requested for this sample, so nothing was sent and no pharmacokinetic or toxicity endpoints were predicted. To add them, ${DEEPPK_HOW_TO_ENABLE}.`
          : `${clauses.join('; ')}${counts.not_requested ? `; ${counts.not_requested} not requested` : ''} (of ${total} clusters). Open a cluster's Bioactivity & Properties tab for its endpoints.`}
      </p>
    </div>
  );
};
