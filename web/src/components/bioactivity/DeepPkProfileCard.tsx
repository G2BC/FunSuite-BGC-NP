import React from 'react';
import { ExternalLink } from 'lucide-react';
import { BioactivityProperties, DeepPKEndpointPrediction } from '../../types/bgc';
import {
  DEEPPK_PRIVACY_STATEMENT,
  deepPkInterpretation,
  deepPkState,
  groupDeepPkEndpoints,
} from '../../utils/deeppk';
import { structureScope } from '../../utils/structureCompleteness';
import { StructureScopeChip } from '../common/StructureScopeChip';

const CARD =
  'rounded-2xl border border-slate-200 dark:border-slate-800 bg-white/95 dark:bg-dark-900/90 p-5 shadow-sm space-y-3';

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

/**
 * The Bioactivity & Properties Deep-PK block of one BGC (T95): the service's own endpoints grouped by the categories it
 * reports, apart from ADMET-AI's fields (same-named properties keep both producers' labels), or
 * a truthful empty state that tells "not requested" (the default, opt-in) from a failure and from
 * a cluster with no structure. Every value is shown as the service returned it.
 */
export const DeepPkProfileCard: React.FC<{ bioactivity?: BioactivityProperties | null }> = ({ bioactivity }) => {
  const state = deepPkState(bioactivity);
  // T429: drawn only when Deep-PK answered. "Not requested" (the default, opt-in) draws nothing but a plain line on the tab; a requested
  // run that gave this structure nothing (failed, withheld, no answer) is listed with its recorded reason (`BioactivityTab`).
  if (!state || state.kind !== 'available') return null;

  const title = (
    <div className="flex flex-wrap items-center gap-2">
      <ExternalLink className="w-4 h-4 text-cyan-700 dark:text-cyan-400" aria-hidden="true" />
      <h4 id="deeppk-heading" className="text-sm font-bold text-slate-800 dark:text-slate-100">
        Deep-PK: pharmacokinetics &amp; toxicity
      </h4>
      {/* T454: the endpoints are predicted for the core scaffold, not for the final metabolite */}
      <StructureScopeChip view={structureScope(bioactivity, 'properties')} />
    </div>
  );

  const { profile } = state;
  const groups = groupDeepPkEndpoints(profile.endpoints);
  return (
    <section aria-labelledby="deeppk-heading" className={CARD}>
      {title}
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
          {/* T629 (decision 73): the paragraph that said where the structure goes is a tooltip of this label; the value beside it is the SMILES that was sent */}
          <dt className="font-semibold text-slate-700 dark:text-slate-300" title={DEEPPK_PRIVACY_STATEMENT}>
            Structure sent
          </dt>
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
