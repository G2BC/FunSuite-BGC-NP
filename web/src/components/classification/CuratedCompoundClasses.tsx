import React from 'react';
import { Info } from 'lucide-react';
import { BENCHMARK_HEADING, type CuratedClassificationView } from '../../utils/curatedClassification';
import { StructureScopeChip } from '../common/StructureScopeChip';

const VOCABULARY_WORDS: Record<string, string> = {
  npclassifier_pathway: 'NP-Classifier pathway',
  npclassifier_class: 'NP-Classifier class',
  classyfire_class: 'ClassyFire class',
  curated_class: 'MIBiG class of the compound',
};

/**
 * The classes of the curated compounds of a cluster (T603, board decision 68 D-C5): one row per compound, the cluster's class as the SET of those
 * (no headline compound), a disagreement said, and the superseded prediction's classes apart as a benchmark. Every label and reason is the producer's, read by
 * `utils/curatedClassification.ts` alone; drawn by `ClassificationTab` only for a record that carries curated compounds, else nothing.
 */
export const CuratedCompoundClasses: React.FC<{ view: CuratedClassificationView | null }> = ({ view }) => {
  if (!view) return null;
  return (
    <section
      role="note"
      aria-label="Classes of the curated compounds"
      data-testid="curated-compound-classes"
      className="rounded-xl border border-cyan-700 dark:border-cyan-500 bg-cyan-50 dark:bg-cyan-950/30 text-cyan-950 dark:text-cyan-100 px-3 py-2 space-y-2 text-xs leading-relaxed"
    >
      <div className="flex items-start gap-2">
        <Info className="w-4 h-4 mt-0.5 shrink-0" aria-hidden="true" />
        <div className="min-w-0 space-y-1">
          <p className="font-semibold [overflow-wrap:anywhere]">
            Classes of the {view.compounds.length} curated compound{view.compounds.length === 1 ? '' : 's'} of this cluster
          </p>
          {view.classSet.map((entry) => (
            <p key={entry.vocabulary} className="[overflow-wrap:anywhere]">
              {VOCABULARY_WORDS[entry.vocabulary] ?? entry.vocabulary}: {entry.labels.join('; ')}
            </p>
          ))}
          {view.disagreement && (
            <p className="font-semibold [overflow-wrap:anywhere]">
              The compounds do not agree in {view.disagreementIn.map((v) => VOCABULARY_WORDS[v] ?? v).join(', ')}.
            </p>
          )}
          {view.kcbClusterType && <p className="[overflow-wrap:anywhere]">KnownClusterBlast class of the top hit (evidence): {view.kcbClusterType}</p>}
        </div>
      </div>
      <ul className="space-y-1 pl-6" aria-label="Curated compounds">
        {view.compounds.map((compound) => (
          <li key={compound.key} className="[overflow-wrap:anywhere]">
            <span className="font-semibold">{compound.name}</span>, {compound.origin}. NP-Classifier: {compound.npclassifier.label ?? compound.npclassifier.why ?? 'no answer recorded'}.
            ClassyFire: {compound.classyfire.label ?? compound.classyfire.why ?? 'no answer recorded'}.
            {compound.curatedClasses.length > 0 ? ` MIBiG: ${compound.curatedClasses.join('; ')}.` : ''}
          </li>
        ))}
      </ul>
      {view.benchmark && (
        <div className="pl-6 space-y-1" data-testid="curated-benchmark">
          <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
            <p className="font-semibold [overflow-wrap:anywhere]">{BENCHMARK_HEADING}</p>
            <StructureScopeChip view={view.benchmark.scope} />
          </div>
          <p className="[overflow-wrap:anywhere]">{view.benchmark.note}</p>
          <p className="[overflow-wrap:anywhere]">NP-Classifier on the predicted structure: {view.benchmark.labels ?? view.benchmark.why ?? 'no answer recorded'}.</p>
        </div>
      )}
    </section>
  );
};
