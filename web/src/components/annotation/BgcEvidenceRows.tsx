import React, { useRef, useState } from 'react';
import { ChevronDown, ChevronRight, Rows3 } from 'lucide-react';
import { bgcLevelStates, type AnnotateStatesView, type ContextRowsView } from '../../utils/annotationRecord';
import { EvidenceRowsTable } from './EvidenceRowsTable';
import { RowsStateNote } from './RowsStateNote';

/**
 * Who writes the BGC-level rows, in the section that has none to show (T432): the two annotators that do, each with its recorded state and, for
 * one that did not run, the reason the report records. Nothing is drawn for a dataset that records no tool run.
 */
const BgcLevelAnnotators: React.FC<{ states: AnnotateStatesView }> = ({ states }) => {
  const listed = bgcLevelStates(states);
  if (listed === null) return null;
  return (
    <ul data-testid="bgc-level-annotators" aria-label="The annotators that write BGC-level rows" className="space-y-0.5 list-none text-xs text-slate-700 dark:text-slate-300 [overflow-wrap:anywhere]">
      {listed.map((entry) => (
        <li key={entry.annotator}>
          <span className="font-mono font-semibold text-slate-900 dark:text-slate-100">{entry.annotator}</span>: <span className="font-semibold">{entry.word}</span>
          {entry.reasons.length > 0 && `. ${entry.reasons.join(' ')}`}
        </li>
      ))}
    </ul>
  );
};

/**
 * The BGC-level evidence rows of one BGC (T281, spec §3.2, data dictionary §8.E `context_rows`): what an annotator found about
 * the cluster as a whole (antiSMASH's ClusterBlast, KnownClusterBlast and ClusterCompare hits, CASSIS motifs, the BiG-SCAPE
 * family, the MIBiG and FunBGCs hits, CoreFinder's product class, the captain proximity), grouped by annotator and feature
 * type, each group behind a button: a cluster carries up to a few hundred such rows. antiSMASH's TFBS hits are not rows since
 * T370 (bacterial PWMs); a report written before still carries them, and they are shown as recorded. The rows are not in the
 * dataset (T350): the page asks the server for them (`utils/useBgcContextRows.ts`), and until they are in, when the server
 * refused (its words, with a button to ask again), when the dataset was opened from a file or when the run recorded none, the
 * section says which and shows no row. The button leaves the page as soon as the rows are asked for again (its refusal gives way
 * to "loading"), so the section, which stays through every state, takes the keyboard focus when it is pressed (T412, as the gene
 * drawer does, T352): the focus is never left on `<body>`.
 */
export const BgcEvidenceRows: React.FC<{ rows: ContextRowsView; states: AnnotateStatesView; onRetry: () => void }> = ({ rows, states, onRetry }) => {
  const [open, setOpen] = useState<ReadonlySet<string>>(new Set());
  const sectionRef = useRef<HTMLElement>(null);
  // "Ask the server again" is not drawn once the rows are being asked for again, which would drop the focus on the body (WCAG 2.2 SC 2.4.3):
  // the section, a `tabIndex={-1}` target named by its heading that stays mounted through loading, refusal and rows, takes it. The call
  // that asks comes first and the focus moves in the same event, so no frame is painted with the focus on the body.
  const askAgain = () => {
    onRetry();
    sectionRef.current?.focus();
  };
  const toggle = (key: string) =>
    setOpen((previous) => {
      const next = new Set(previous);
      if (next.has(key)) next.delete(key);
      else next.add(key);
      return next;
    });
  return (
    <section
      ref={sectionRef}
      aria-labelledby="bgc-evidence-rows-heading"
      tabIndex={-1}
      data-testid="bgc-evidence-rows"
      className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white/95 dark:bg-dark-900/90 shadow-sm p-4 sm:p-6 space-y-4 scroll-m-4 focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:ring-offset-2 dark:focus-visible:ring-offset-dark-900 focus-visible:outline-none"
    >
      <div className="space-y-1">
        <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
          <Rows3 className="w-4 h-4 shrink-0 text-cyan-700 dark:text-cyan-400" aria-hidden="true" />
          <h4 id="bgc-evidence-rows-heading" className="text-sm font-bold text-slate-800 dark:text-slate-100">
            Evidence about the cluster as a whole
          </h4>
          {rows.state === 'rows' && (
            <span className="px-2 py-0.5 rounded-full text-caption font-semibold bg-slate-100 dark:bg-dark-800 text-slate-700 dark:text-slate-300 border border-slate-300 dark:border-slate-600">
              {rows.total} {rows.total === 1 ? 'row' : 'rows'}
            </span>
          )}
        </div>
        <p className="text-xs text-slate-600 dark:text-slate-400">
          BGC-level rows: what the annotators recorded about the cluster, not about one of its genes.
        </p>
      </div>

      {rows.state !== 'rows' ? (
        <>
          <RowsStateNote state={rows.state} note={rows.note} testId="bgc-evidence-rows-empty" onRetry={askAgain} />
          {rows.state === 'none' && <BgcLevelAnnotators states={states} />}
        </>
      ) : (
        <ul className="space-y-2 list-none">
          {rows.groups.map((group) => {
            const key = `${group.annotator}/${group.featureType}`;
            const isOpen = open.has(key);
            const id = `bgc-evidence-group-${group.annotator}-${group.featureType}`;
            return (
              <li key={key} className="space-y-2">
                <button
                  type="button"
                  aria-expanded={isOpen}
                  aria-controls={id}
                  onClick={() => toggle(key)}
                  className="inline-flex max-w-full items-center gap-1.5 px-2.5 py-1 rounded-md text-xs font-semibold bg-slate-100 dark:bg-dark-800 hover:bg-slate-200 dark:hover:bg-dark-700 text-slate-800 dark:text-slate-200 border border-slate-300 dark:border-slate-600 transition-colors cursor-pointer focus:outline-none focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400"
                >
                  {isOpen ? <ChevronDown className="w-3.5 h-3.5 shrink-0" aria-hidden="true" /> : <ChevronRight className="w-3.5 h-3.5 shrink-0" aria-hidden="true" />}
                  <span className="min-w-0 font-mono [overflow-wrap:anywhere]">
                    {group.annotator} · {group.featureType}
                  </span>
                  <span className="shrink-0 font-normal text-slate-600 dark:text-slate-400">
                    ({group.rows.length} {group.rows.length === 1 ? 'row' : 'rows'})
                  </span>
                </button>
                {isOpen && (
                  <div id={id}>
                    <EvidenceRowsTable rows={group.rows} label={`${group.featureType} rows of ${group.annotator} for this cluster`} />
                  </div>
                )}
              </li>
            );
          })}
        </ul>
      )}
    </section>
  );
};
