import React, { useMemo, useState } from 'react';
import { ChevronLeft, ChevronRight, Dna, Info, Search } from 'lucide-react';
import { useBgcData } from '../../context/BgcDataContext';
import { sequenceGenesView, type SequenceGeneRow } from '../../utils/sequenceGenes';
import { WHOLE_SEQUENCE_TAG } from '../../utils/wholeSequence';
import { CorefinderSequenceNote } from '../annotation/OutsideGenesSection';
import { ComponentStateChip } from '../genePrediction/StarshipComponentsSection';
import { SequenceTrack } from './SequenceTrack';

/**
 * Every gene of a Gene Prediction sequence on BGC Mining's step page (T639; the user's requirement of 2026-11-01: every gene shown on the BGC Mining and BGC Annotate pages): the whole-sequence track and a table of the same genes, with the BGC each lies in (or none, a link to the BGC page), the BGC Mining detectors that put it there,
 * CoreFinder's label and its scope, and the Starship machinery on it. Drawn only for a dataset whose BGC Mining input came from Gene Prediction; a genome draws nothing new,
 * and a Gene Prediction dataset whose report predates the genes outside the BGCs says so in the existing words and lists none. Everything is read by
 * `utils/sequenceGenes.ts`; nothing is computed or explained here (board decision 73: data first), and CoreFinder's own line appears only where it skipped or failed.
 */

/** Genes per page of the table: a Starship of 35 genes is one page, the largest curated one (about 400 genes) is eight. */
export const SEQUENCE_PAGE_SIZE = 50;

const NOTE_CLASSES = 'flex items-start gap-2 rounded-2xl border border-dashed border-slate-400 dark:border-slate-600 bg-slate-50 dark:bg-dark-950/40 p-4';
const HEAD_ROW = 'border-b border-slate-200 dark:border-slate-800 text-slate-600 dark:text-slate-400 font-semibold uppercase tracking-wider text-caption';
const PAGER_BUTTON =
  'inline-flex items-center gap-1 min-h-6 px-2.5 py-1 rounded-lg border border-slate-400 dark:border-slate-500 bg-white dark:bg-dark-900 text-xs font-semibold text-slate-900 dark:text-slate-100 hover:bg-slate-100 dark:hover:bg-dark-800 disabled:cursor-not-allowed disabled:text-slate-700 dark:disabled:text-slate-300 transition-colors cursor-pointer';

const BgcCell: React.FC<{ row: SequenceGeneRow; onInspectBgc: (id: string) => void }> = ({ row, onInspectBgc }) => {
  if (row.bgcIds.length === 0) return <span>none</span>;
  return (
    <div className="flex flex-col items-start gap-0.5">
      {row.bgcIds.map((id) => (
        <button
          key={id}
          type="button"
          onClick={() => onInspectBgc(id)}
          aria-label={`Open ${id} on its BGC page`}
          className="inline-flex items-center min-h-6 px-1 -mx-1 rounded-sm font-mono font-bold underline underline-offset-2 text-left text-cyan-800 hover:text-cyan-950 dark:text-cyan-300 dark:hover:text-cyan-200 cursor-pointer [overflow-wrap:anywhere] focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:outline-none"
        >
          {id}
        </button>
      ))}
    </div>
  );
};

export const SequenceGenesSection: React.FC<{ onInspectBgc: (id: string) => void }> = ({ onInspectBgc }) => {
  const { report } = useBgcData();
  const view = useMemo(() => sequenceGenesView(report), [report]);
  const [page, setPage] = useState(0);
  const [search, setSearch] = useState('');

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

  const term = search.trim().toLowerCase();
  const shown = term === '' ? view.rows : view.rows.filter((row) => row.locusTag.toLowerCase().includes(term) || row.bgcIds.some((id) => id.toLowerCase().includes(term)));
  const pages = Math.max(1, Math.ceil(shown.length / SEQUENCE_PAGE_SIZE));
  const current = Math.min(page, pages - 1);
  const first = current * SEQUENCE_PAGE_SIZE;
  const pageRows = shown.slice(first, first + SEQUENCE_PAGE_SIZE);
  const showDetectors = view.rows.some((row) => row.detectors.length > 0 || row.wholeSequenceOnly);
  const showCorefinder = view.rows.some((row) => row.corefinder !== null);
  const showMarks = view.rows.some((row) => row.marks.length > 0);
  const failed = view.corefinder.state === 'skipped' || view.corefinder.state === 'failed';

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
      {failed && <CorefinderSequenceNote view={view.corefinder} />}

      {view.rows.length > 0 && <SequenceTrack view={view} />}

      {view.rows.length > 0 && (
        <div className="space-y-3">
          <div className="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-3">
            <p data-testid="sequence-genes-range" className="text-xs text-slate-700 dark:text-slate-300">
              {shown.length === 0 ? 'No gene matches' : `Genes ${(first + 1).toLocaleString('en-US')}–${(first + pageRows.length).toLocaleString('en-US')} of ${shown.length.toLocaleString('en-US')}`}
            </p>
            <div className="relative w-full sm:w-72 sm:shrink-0">
              <Search className="w-3.5 h-3.5 text-slate-600 dark:text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" aria-hidden="true" />
              <input
                type="text"
                aria-label="Search locus tag or BGC id"
                placeholder="Search locus tag or BGC id..."
                value={search}
                onChange={(event) => {
                  setSearch(event.target.value);
                  setPage(0);
                }}
                className="w-full pl-9 pr-3 py-1.5 rounded-lg bg-slate-100 dark:bg-dark-950 border border-slate-300 dark:border-slate-600 text-xs text-slate-900 dark:text-slate-200 focus:outline-none focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus:border-cyan-700 dark:focus:border-cyan-400 placeholder-slate-600 dark:placeholder-slate-400"
              />
            </div>
          </div>

          <div role="region" aria-label="Genes of the sequence in coordinate order (scrolls sideways on a narrow screen)" tabIndex={0} className="overflow-x-auto rounded-lg border border-slate-200 dark:border-slate-800 px-3 py-1 focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:outline-none">
            <table data-testid="sequence-genes-table" className="w-full min-w-[40rem] text-left text-xs border-collapse">
              <caption className="sr-only">Every gene Gene Prediction kept on the sequence, in coordinate order, with its BGC, the detectors that put it there, CoreFinder&apos;s label and its Starship machinery</caption>
              <thead>
                <tr className={HEAD_ROW}>
                  <th scope="col" className="py-2 pr-3">Gene</th>
                  <th scope="col" className="py-2 pr-3">BGC</th>
                  {showDetectors && <th scope="col" className="py-2 pr-3">Detectors</th>}
                  {showCorefinder && <th scope="col" className="py-2 pr-3">CoreFinder</th>}
                  {showMarks && <th scope="col" className="py-2">Starship</th>}
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 dark:divide-slate-800/60 align-top text-slate-800 dark:text-slate-200">
                {pageRows.map((row) => (
                  <tr key={row.locusTag} data-testid="sequence-gene-row" data-bgc={row.bgcIds.length > 0 ? 'true' : 'false'}>
                    <th scope="row" className="py-2.5 pr-3 text-left font-normal min-w-[10rem]">
                      <div className="font-mono font-bold text-cyan-800 dark:text-cyan-300 break-all">{row.locusTag}</div>
                      <div data-testid="sequence-gene-span" className="font-mono text-caption text-slate-600 dark:text-slate-400 whitespace-nowrap">{row.span}</div>
                    </th>
                    <td className="py-2.5 pr-3 min-w-[9rem]">
                      <BgcCell row={row} onInspectBgc={onInspectBgc} />
                    </td>
                    {showDetectors && (
                      <td className="py-2.5 pr-3 min-w-[8rem] [overflow-wrap:anywhere]">
                        {row.detectors.length > 0 ? row.detectors.join(', ') : row.wholeSequenceOnly ? WHOLE_SEQUENCE_TAG : row.bgcIds.length === 0 ? 'none' : ''}
                      </td>
                    )}
                    {showCorefinder && (
                      <td className="py-2.5 pr-3 min-w-[8rem]" data-testid="sequence-gene-corefinder">
                        {row.corefinder !== null && (
                          <>
                            <div className="[overflow-wrap:anywhere]">{row.corefinder.label}</div>
                            {row.corefinder.scope !== null && <div className="text-caption text-slate-600 dark:text-slate-400">{row.corefinder.scope} scope</div>}
                          </>
                        )}
                      </td>
                    )}
                    {showMarks && (
                      <td className="py-2.5 min-w-[11rem]">
                        {row.marks.length > 0 && (
                          <ul className="space-y-1 list-none">
                            {row.marks.map((mark) => (
                              <li key={`${mark.kind}-${mark.text}`} data-testid="sequence-gene-mark" className="flex flex-wrap items-center gap-1.5">
                                <span className="[overflow-wrap:anywhere]">{mark.text}</span>
                                {mark.state && <ComponentStateChip state={mark.state.key} word={mark.state.word} />}
                              </li>
                            ))}
                          </ul>
                        )}
                      </td>
                    )}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          {pages > 1 && (
            <nav aria-label="Pages of genes" className="flex flex-wrap items-center gap-2" data-testid="sequence-genes-pager">
              <button type="button" onClick={() => setPage(current - 1)} disabled={current === 0} aria-label="Previous page of genes" className={`${PAGER_BUTTON} focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:outline-none`}>
                <ChevronLeft className="w-3.5 h-3.5" aria-hidden="true" />
                <span>Previous</span>
              </button>
              <span className="text-xs text-slate-700 dark:text-slate-300">
                Page {current + 1} of {pages}
              </span>
              <button type="button" onClick={() => setPage(current + 1)} disabled={current >= pages - 1} aria-label="Next page of genes" className={`${PAGER_BUTTON} focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:outline-none`}>
                <span>Next</span>
                <ChevronRight className="w-3.5 h-3.5" aria-hidden="true" />
              </button>
            </nav>
          )}
        </div>
      )}
    </section>
  );
};
