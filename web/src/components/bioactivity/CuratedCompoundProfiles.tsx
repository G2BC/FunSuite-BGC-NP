import React from 'react';
import { Info } from 'lucide-react';
import { OBSERVED_LABEL, PROFILE_BENCHMARK_HEADING, type CuratedProfileView } from '../../utils/curatedProfile';

/**
 * The properties of the curated compounds of a cluster (T604, board decision 68 D-C1 and D-C6 A): one row per compound with its PREDICTED properties, MIBiG's curated
 * bioactivities beside them as observations (`observed (curated)`, with their references), what the comparison found, and the superseded prediction's local properties
 * apart as a benchmark. Every value and reason is the producer's, read by `utils/curatedProfile.ts` alone; drawn by `BioactivityTab` only for a record that carries
 * curated compounds, else nothing. The panel of the Chemistry tab is T606.
 */
export const CuratedCompoundProfiles: React.FC<{ view: CuratedProfileView | null }> = ({ view }) => {
  if (!view) return null;
  return (
    <section
      role="note"
      aria-label="Properties and curated bioactivities of the curated compounds"
      data-testid="curated-compound-profiles"
      className="rounded-xl border border-cyan-700 dark:border-cyan-500 bg-cyan-50 dark:bg-cyan-950/30 text-cyan-950 dark:text-cyan-100 px-3 py-2 space-y-2 text-xs leading-relaxed"
    >
      <div className="flex items-start gap-2">
        <Info className="w-4 h-4 mt-0.5 shrink-0" aria-hidden="true" />
        <p className="font-semibold [overflow-wrap:anywhere]">
          Properties of the {view.compounds.length} curated compound{view.compounds.length === 1 ? '' : 's'} of this cluster. The values are predictions; the bioactivities are {OBSERVED_LABEL}.
        </p>
      </div>
      <ul className="space-y-2 pl-6" aria-label="Curated compounds">
        {view.compounds.map((compound) => (
          <li key={compound.key} className="space-y-0.5 [overflow-wrap:anywhere]">
            <p>
              <span className="font-semibold">{compound.name}</span>, {compound.origin}.
            </p>
            {compound.predicted.length > 0 && (
              <p>Predicted: {compound.predicted.map((p) => `${p.label} ${p.value}`).join(', ')}{compound.deeppkEndpoints !== null ? `, Deep-PK ${compound.deeppkEndpoints} endpoints` : ''}.</p>
            )}
            {compound.missing.map((m) => (
              <p key={m.tool}>
                {m.tool}: no value. {m.why ?? 'The record gives no reason.'}
              </p>
            ))}
            {compound.observations.length > 0 ? (
              <p>
                Curated bioactivities ({OBSERVED_LABEL}):{' '}
                {compound.observations.map((o) => `${o.name}, ${o.state}${o.references.length ? ` [${o.references.join(', ')}]` : ''}`).join('; ')}.
              </p>
            ) : (
              <p>MIBiG records no bioactivity for this compound.</p>
            )}
            <p>{compound.comparison.words}</p>
          </li>
        ))}
      </ul>
      {view.benchmark && (
        <div className="pl-6 space-y-1" data-testid="curated-profile-benchmark">
          <p className="font-semibold [overflow-wrap:anywhere]">{PROFILE_BENCHMARK_HEADING}</p>
          <p className="[overflow-wrap:anywhere]">{view.benchmark.note}</p>
          <p className="[overflow-wrap:anywhere]">Local properties of the predicted structure: {view.benchmark.values.join(', ') || view.benchmark.why || 'no value recorded'}.</p>
        </div>
      )}
    </section>
  );
};
