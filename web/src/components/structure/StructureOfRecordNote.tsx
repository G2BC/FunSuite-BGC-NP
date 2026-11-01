import React from 'react';
import { Info } from 'lucide-react';
import { SUPERSEDED_WORDS, type StructureOfRecordView } from '../../utils/structureOfRecord';

/**
 * What the structure of this cluster is (T602): the basis the join of Chemical Structure and BGC Annotate gave it, why, the curated A-domain substrates and, when the
 * structure of record is curated, that the predicted structure below is a benchmark and not the chemistry of the cluster (SUPERSEDED_WORDS). Every fact is the join's (read by
 * `utils/structureOfRecord.ts` alone, T125): the page words only the connecting sentences. The curated compounds themselves are the curated-chemistry panel's (T606). Drawn by `ChemicalStructureTab` above the structure card, and only for
 * a record that carries a structure of record; a tree with no join renders as it did before.
 */
export const StructureOfRecordNote: React.FC<{ view: StructureOfRecordView | null }> = ({ view }) => {
  // T629 (decision 73): only a curated structure of record is said; "predicted" and "none" are what the rest of the tab shows
  if (!view || (view.basis !== 'curated' && view.basis !== 'curated_analogue')) return null;
  const tone = view.superseded
    ? 'border-cyan-700 dark:border-cyan-500 bg-cyan-50 dark:bg-cyan-950/30 text-cyan-950 dark:text-cyan-100'
    : 'border-slate-500 dark:border-slate-400 bg-slate-50 dark:bg-dark-800 text-slate-800 dark:text-slate-200';
  return (
    <section
      role="note"
      aria-label="Structure of record"
      data-testid="structure-of-record"
      className={`rounded-xl border px-3 py-2 space-y-2 text-xs leading-relaxed ${tone}`}
    >
      <div className="flex items-start gap-2">
        <Info className="w-4 h-4 mt-0.5 shrink-0" aria-hidden="true" />
        <div className="min-w-0 space-y-1">
          <p className="font-semibold [overflow-wrap:anywhere]">Structure of record: {view.basisWords}</p>
          <p className="[overflow-wrap:anywhere]">{view.reason}</p>
          {view.superseded && (
            <p className="font-semibold [overflow-wrap:anywhere]" data-testid="structure-of-record-superseded">
              {SUPERSEDED_WORDS}
            </p>
          )}
        </div>
      </div>

      {view.substrates.length > 0 && (
        <ul className="space-y-1 pl-6" aria-label="Curated A-domain substrates">
          {view.substrates.map((call) => (
            <li key={call.domainId} className="[overflow-wrap:anywhere]">
              <span className="font-mono">{call.locusTag}</span> {call.domainId}: {call.substrate}
              {call.alternatives.length > 0 ? ` (also listed: ${call.alternatives.join(', ')})` : ''}, curated by {call.entry}
              {call.module ? `, module ${call.module}` : ''}.
            </li>
          ))}
        </ul>
      )}

      {view.architecture && view.substrates.length === 0 && (
        <p className="pl-6 [overflow-wrap:anywhere]">{view.architecture.reason}</p>
      )}
    </section>
  );
};
