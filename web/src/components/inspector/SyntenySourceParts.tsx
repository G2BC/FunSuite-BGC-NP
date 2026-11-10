import React, { useRef } from 'react';
import { ExternalLink } from 'lucide-react';
import type { FunbgcsMatchView, FunbgcsMatchesView, MibigEntryMatchView } from '../../utils/annotationRecord';
import type { SyntenyRecordView, SyntenyRule } from '../../utils/syntenyRecord';
import { KnownClusterChip } from '../common/KnownClusterCell';
import { RuleLink } from '../common/RuleLink';

/**
 * The parts of the Synteny tab around its figure (T599, T771): the switch between the sources, the chooser of the entry when a cluster matches
 * several, the record block of the selected reference (`utils/syntenyRecord.ts` builds its rows from the readers' views: `funbgcsMatchView`,
 * `mibigEntryMatchView`, `knownCluster`, `collinearityView`) and the note of the entries' rows while they load or when the server refused them. The
 * figure itself is `SyntenyTab`'s. A FunBGCs entry is never worded as a MIBiG hit.
 */

export type SyntenySourceKind = 'mibig' | 'mibig_entry' | 'funbgcs';

interface SwitchProps {
  active: SyntenySourceKind;
  /** The references the report holds for this cluster (T615: up to three); only these get a button. */
  available: readonly SyntenySourceKind[];
  onChange: (kind: SyntenySourceKind) => void;
}

const SOURCES: ReadonlyArray<{ kind: SyntenySourceKind; label: string; detail: string | null }> = [
  { kind: 'mibig', label: 'MIBiG', detail: 'KnownClusterBlast' },
  { kind: 'mibig_entry', label: 'MIBiG entries', detail: null },
  { kind: 'funbgcs', label: 'FunBGCs', detail: null },
];

/** Which reference the figure compares the BGC with, shown only when the report holds more than one reference for the cluster (a MIBiG hit, MIBiG 5.0rc1 entries, FunBGCs entries). */
export const SyntenySourceSwitch: React.FC<SwitchProps> = ({ active, available, onChange }) => (
  <div role="group" aria-label="Reference of the synteny figure" data-testid="synteny-source-switch" className="flex flex-wrap items-center gap-2">
    <span className="text-xs font-semibold text-slate-700 dark:text-slate-300">Compare with</span>
    {SOURCES.filter(({ kind }) => available.includes(kind)).map(({ kind, label, detail }) => {
      const isSelected = active === kind;
      return (
        <button
          key={kind}
          type="button"
          aria-pressed={isSelected}
          onClick={() => onChange(kind)}
          className={`min-h-6 px-3 py-1 rounded-xl border text-xs font-semibold text-slate-900 dark:text-slate-100 transition-colors focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:outline-none ${
            isSelected
              ? 'bg-cyan-50 dark:bg-cyan-950/40 border-cyan-700 dark:border-cyan-500 ring-2 ring-cyan-700 dark:ring-cyan-500 focus-visible:ring-offset-2 dark:focus-visible:ring-offset-dark-900'
              : 'bg-white dark:bg-dark-900 border-slate-500 dark:border-slate-500 hover:border-slate-700 dark:hover:border-slate-300'
          }`}
        >
          {label}
          {detail !== null && <span className="font-normal text-slate-700 dark:text-slate-300"> ({detail})</span>}
        </button>
      );
    })}
  </div>
);

/** An entry's line in the chooser: its accession, its compound and how many of its genes matched. */
export const funbgcsOptionText = (match: FunbgcsMatchView): string => {
  const share = match.matchedGenes !== null && match.referenceGenes !== null ? `${match.matchedGenes} of ${match.referenceGenes} genes` : 'genes not recorded';
  return `${match.accession}${match.metabolite ? ` · ${match.metabolite}` : ''} · ${share}`;
};

export const mibigEntryOptionText = (match: MibigEntryMatchView): string => {
  const share = match.matchedGenes !== null && match.referenceGenes !== null ? `${match.matchedGenes} of ${match.referenceGenes} genes` : 'genes not recorded';
  return `${match.accession}${match.compounds ? ` · ${match.compounds}` : ''} · ${share}`;
};

interface ChooserProps {
  id: string;
  label: string;
  value: string;
  options: ReadonlyArray<{ accession: string; text: string }>;
  onSelect: (accession: string) => void;
}

/** The entry chooser of a source whose cluster matches several entries, the best first: a labelled select (the label carries the count). */
export const EntryChooser: React.FC<ChooserProps> = ({ id, label, value, options, onSelect }) => (
  <div className="flex flex-col gap-1">
    <label htmlFor={id} className="text-xs font-semibold text-slate-700 dark:text-slate-300">
      {label} ({options.length})
    </label>
    <select
      id={id}
      aria-label={`${label} (${options.length})`}
      value={value}
      onChange={(event) => onSelect(event.target.value)}
      className="min-h-6 min-w-0 w-full max-w-full rounded-lg border border-slate-500 dark:border-slate-500 bg-white dark:bg-dark-900 px-2 py-1 text-xs text-slate-900 dark:text-slate-100 focus:outline-none focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus:border-cyan-700 dark:focus:border-cyan-400"
    >
      {options.map((option) => (
        <option key={option.accession} value={option.accession}>
          {option.text}
        </option>
      ))}
    </select>
  </div>
);

interface RecordProps {
  view: SyntenyRecordView;
  chooser?: React.ReactNode;
  exportButton?: React.ReactNode;
  /** The block's own width where it is not a column beside a figure. */
  className?: string;
  children?: React.ReactNode;
}

/** A row's rule as a link; each id is a literal of its own, so `rulesDocument.test.mjs` can check it against the document. */
const RuleRef: React.FC<{ rule: SyntenyRule }> = ({ rule }) => {
  switch (rule) {
    case 'BM-11':
      return <RuleLink id="BM-11" />;
    case 'BA-30':
      return <RuleLink id="BA-30" />;
    case 'BA-31':
      return <RuleLink id="BA-31" />;
    case 'BA-32':
      return <RuleLink id="BA-32" />;
    case 'BA-33':
      return <RuleLink id="BA-33" />;
  }
};

/**
 * The record of the selected reference beside the figure (T771): its accession and page, the label the rule gave it and the recorded rows (compounds, organism,
 * release and status, the numbers of the match, where its genes are, the collinearity), as data. A rule is a link by its id, never described.
 */
export const SyntenyRecordBlock: React.FC<RecordProps> = ({ view, chooser, exportButton, className, children }) => {
  const headingId = `synteny-record-${view.source}`;
  return (
    <section
      aria-labelledby={headingId}
      data-testid="synteny-record"
      data-source={view.source}
      className={`min-w-0 self-start rounded-xl border border-slate-300 dark:border-slate-700 bg-slate-50 dark:bg-dark-950/40 p-3 space-y-2.5${className ? ` ${className}` : ''}`}
    >
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h4 id={headingId} className="text-sm font-semibold text-slate-800 dark:text-slate-200">
          {view.heading}
        </h4>
        {exportButton}
      </div>
      <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
        {view.link !== null ? (
          <a
            href={view.link.href}
            target="_blank"
            rel="noreferrer"
            aria-label={view.link.label}
            className="inline-flex items-center gap-1 font-mono text-xs font-semibold text-cyan-700 dark:text-cyan-300 underline hover:text-cyan-900 dark:hover:text-cyan-200 focus:outline-none focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 rounded"
          >
            <span>{view.accession}</span>
            <ExternalLink className="w-3.5 h-3.5" aria-hidden="true" />
          </a>
        ) : (
          <span className="font-mono text-xs font-semibold text-slate-800 dark:text-slate-200">{view.accession}</span>
        )}
        {view.status !== null && <KnownClusterChip view={{ status: view.status.status, word: view.status.word, wording: view.status.title }} />}
      </div>
      {chooser}
      {view.rows.length > 0 && (
        <dl className="space-y-1.5">
          {view.rows.map((row) => (
            <div key={row.id} data-row={row.id} data-basis={row.id === 'places' ? (view.placesBasis ?? 'mixed') : undefined}>
              <dt className="text-caption text-slate-600 dark:text-slate-400">{row.label}</dt>
              <dd className="text-xs text-slate-800 dark:text-slate-200 [overflow-wrap:anywhere]" title={row.title}>
                {row.value}
                {row.rule !== undefined && (
                  <span className="text-caption"> · <RuleRef rule={row.rule} /></span>
                )}
              </dd>
            </div>
          ))}
        </dl>
      )}
      {children}
    </section>
  );
};

/** The genes of the entry no pair reaches, as the entry records them (the number is the gene's place in the entry), listed behind a native disclosure. */
export const FunbgcsUnmatchedGenes: React.FC<{ match: FunbgcsMatchView }> = ({ match }) =>
  match.unmatched.length === 0 ? null : (
    <details data-testid="funbgcs-unmatched" className="text-xs text-slate-700 dark:text-slate-300">
      <summary className="cursor-pointer rounded font-semibold text-slate-800 dark:text-slate-200 focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:outline-none">
        {match.unmatched.length} {match.unmatched.length === 1 ? 'gene' : 'genes'} of the entry with no pair
      </summary>
      <ul className="mt-1 flex flex-wrap gap-x-3 gap-y-0.5 font-mono">
        {match.unmatched.map((gene, index) => (
          <li key={`${gene.order ?? 'x'}-${index}`} className="[overflow-wrap:anywhere]">
            {gene.order !== null ? `${gene.order}. ` : ''}
            {gene.label}
            {gene.searchable === false ? ' (not searchable)' : ''}
          </li>
        ))}
      </ul>
    </details>
  );

/** What the Synteny tab says of the curated entries (FunBGCs; the MIBiG 5.0rc1 entries come with the same request) while it has none to draw: on its way, or refused. T630 (board decision 73): a cluster with no matching entry, and a dataset opened from a file, say nothing (the sentences "BGC Annotate recorded no match to an entry of FunBGCs ..." are gone); a refusal keeps its one line and its retry. */
export const FunbgcsRowsNote: React.FC<{ view: FunbgcsMatchesView; onRetry: () => void }> = ({ view, onRetry }) => {
  // the note is the one element of every state, so the focus the retry button held can go to it in the same event (WCAG 2.2 SC 2.4.3, as T412 did for the rows of the BGC Annotate tab)
  const noteRef = useRef<HTMLDivElement>(null);
  if (view.state !== 'loading' && view.state !== 'error') return null;
  return (
    <div
      ref={noteRef}
      tabIndex={-1}
      data-testid="funbgcs-rows-note"
      data-state={view.state}
      role={view.state === 'error' ? 'alert' : 'status'}
      className="rounded-xl border border-slate-300 dark:border-slate-700 bg-slate-50 dark:bg-dark-950/40 p-3 text-xs text-slate-700 dark:text-slate-300 [overflow-wrap:anywhere] focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:ring-offset-2 dark:focus-visible:ring-offset-dark-900 focus-visible:outline-none"
    >
      <p>
        <span className="font-semibold text-slate-800 dark:text-slate-200">Curated entries: </span>
        {view.note}
      </p>
      {view.state === 'error' && (
        <button
          type="button"
          onClick={() => {
            onRetry();
            noteRef.current?.focus();
          }}
          className="mt-2 min-h-6 rounded-lg border border-cyan-700 dark:border-cyan-500 px-3 py-1 text-xs font-semibold text-cyan-700 dark:text-cyan-300 focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:outline-none"
        >
          Ask the server again
        </button>
      )}
    </div>
  );
};
