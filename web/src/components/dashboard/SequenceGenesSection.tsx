import React, { useMemo } from 'react';
import { Dna, Info } from 'lucide-react';
import { useBgcData } from '../../context/BgcDataContext';
import { sequenceGenesView } from '../../utils/sequenceGenes';
import { viewLinkProps } from '../../utils/openBgc';
import { CorefinderSequenceNote } from '../genes/CorefinderSequenceNote';
import { SequenceTrack } from './SequenceTrack';

/**
 * The sequence of a Gene Prediction dataset on the dashboard (T639; T803): the whole-sequence track, with the BGCs as bands and the Starship machinery marked under the genes, and a link to the
 * Starship's `Genes` view, which lists every gene in ONE table (`pages/StarshipGenesPage.tsx`; this section had a table of its own before T803, beside BGC Annotate's, with different columns). Drawn only
 * for a dataset whose BGC Mining input came from Gene Prediction; a genome draws nothing new, and a Gene Prediction dataset whose report predates the genes outside the BGCs says so in the existing
 * words and lists none. Everything is read by `utils/sequenceGenes.ts`; nothing is computed or explained here (board decision 73: data first), and CoreFinder's own line appears only where it skipped or
 * failed. The Starship dashboard (the element map) takes the track's place.
 */

const NOTE_CLASSES = 'flex items-start gap-2 rounded-2xl border border-dashed border-slate-400 dark:border-slate-600 bg-slate-50 dark:bg-dark-950/40 p-4';

export const SequenceGenesSection: React.FC = () => {
  const { report } = useBgcData();
  const view = useMemo(() => sequenceGenesView(report), [report]);

  if (view.state === 'not_applicable') return null;
  if (view.state === 'not_recorded') {
    return (
      <section aria-labelledby="sequence-genes-heading" data-testid="sequence-genes-section" className="space-y-3">
        <h2 id="sequence-genes-heading" className="text-lg font-bold text-slate-900 dark:text-slate-100 tracking-tight">
          The sequence
        </h2>
        <div role="note" data-testid="sequence-genes-note" className={NOTE_CLASSES}>
          <Info className="w-4 h-4 mt-0.5 shrink-0 text-slate-600 dark:text-slate-400" aria-hidden="true" />
          <p className="min-w-0 text-xs leading-relaxed text-slate-700 dark:text-slate-300 [overflow-wrap:anywhere]">{view.note}</p>
        </div>
      </section>
    );
  }

  return (
    <section aria-labelledby="sequence-genes-heading" data-testid="sequence-genes-section" className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white/95 dark:bg-dark-900/90 shadow-sm p-4 sm:p-6 space-y-4">
      <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
        <Dna className="w-5 h-5 shrink-0 text-cyan-700 dark:text-cyan-400" aria-hidden="true" />
        <h2 id="sequence-genes-heading" data-testid="sequence-genes-heading" className="text-lg font-bold text-slate-900 dark:text-slate-100 tracking-tight [overflow-wrap:anywhere]">
          {view.heading}
        </h2>
      </div>
      <p data-testid="sequence-genes-sequence" className="font-mono text-xs text-slate-700 dark:text-slate-300 [overflow-wrap:anywhere]">
        {view.sequenceId === '' ? 'Sequence' : view.sequenceId}, {view.length.toLocaleString('en-US')} bp
      </p>
      {view.noBgcDetected !== null && (
        <p data-testid="sequence-genes-no-bgc" className="text-xs font-semibold text-slate-900 dark:text-slate-100 [overflow-wrap:anywhere]">
          {view.noBgcDetected}
        </p>
      )}
      <CorefinderSequenceNote view={view.corefinder} />

      {view.rows.length > 0 && <SequenceTrack view={view} />}

      {view.rows.length > 0 && (
        <p>
          <a
            {...viewLinkProps('genes')}
            data-testid="sequence-genes-link"
            className="inline-flex min-h-6 items-center rounded-sm text-xs font-semibold text-cyan-800 dark:text-cyan-300 underline underline-offset-2 hover:text-cyan-950 dark:hover:text-cyan-200 cursor-pointer focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:outline-none"
          >
            All {view.counts.total.toLocaleString('en-US')} {view.counts.total === 1 ? 'gene' : 'genes'} in one table
          </a>
        </p>
      )}
    </section>
  );
};
