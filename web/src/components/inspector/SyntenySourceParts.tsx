import React, { useRef } from 'react';
import { ExternalLink, Award } from 'lucide-react';
import type { FunbgcsMatchView, FunbgcsMatchesView } from '../../utils/annotationRecord';
import { funbgcsEntryUrl } from '../../utils/funbgcs';
import { POSITION_BASIS_WORDS, type CollinearityState } from '../../utils/syntenyPairs';
import { KNOWN_CLUSTER_TONES } from '../common/KnownClusterCell';

/**
 * The parts of the Synteny tab that belong to the second reference source, the entries of FunBGCs (T599): the switch between the sources, the
 * heading of a FunBGCs entry's figure, the entry chooser and the collinearity line both sources draw. The figure itself is `SyntenyTab`'s. Every
 * value is the row's own (`utils/annotationRecord.ts` `funbgcsMatchView`, `utils/syntenyPairs.ts` `collinearityView`); a FunBGCs entry is never
 * worded as a MIBiG hit.
 */

export type SyntenySourceKind = 'mibig' | 'mibig_entry' | 'funbgcs';

interface SwitchProps {
  active: SyntenySourceKind;
  /** The references the report holds for this cluster (T615: up to three); only these get a button. */
  available: readonly SyntenySourceKind[];
  onChange: (kind: SyntenySourceKind) => void;
}

const SOURCES: ReadonlyArray<{ kind: SyntenySourceKind; label: string; detail: string }> = [
  { kind: 'mibig', label: 'MIBiG', detail: 'KnownClusterBlast hit' },
  { kind: 'mibig_entry', label: 'MIBiG entries', detail: 'matched by BGC Annotate' },
  { kind: 'funbgcs', label: 'FunBGCs', detail: 'entries matched by BGC Annotate' },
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
          {label} <span className="font-normal text-slate-700 dark:text-slate-300">({detail})</span>
        </button>
      );
    })}
  </div>
);

/** The collinearity of a match in one line of the record's own numbers, with the rule that made it; or what the report does not record. */
export const CollinearityLine: React.FC<{ state: CollinearityState }> = ({ state }) =>
  state.state === 'not_recorded' ? (
    <p data-testid="synteny-collinearity" data-state="not_recorded" className="text-xs text-slate-700 dark:text-slate-300 [overflow-wrap:anywhere]">
      {state.note}
    </p>
  ) : (
    <p data-testid="synteny-collinearity" data-state="recorded" className="text-xs text-slate-700 dark:text-slate-300 [overflow-wrap:anywhere]">
      <span className="font-semibold text-slate-800 dark:text-slate-200">Collinearity: </span>
      {state.view.summary}
      {state.view.methodWords !== null && <span className="text-slate-600 dark:text-slate-400"> ({state.view.methodWords})</span>}
    </p>
  );

const matchLabel = (match: FunbgcsMatchView): string => {
  const share =
    match.matchedGenes !== null && match.referenceGenes !== null ? `${match.matchedGenes} of ${match.referenceGenes} genes` : 'genes not recorded';
  return `${match.accession}${match.metabolite ? ` · ${match.metabolite}` : ''} · ${share}`;
};

interface HeaderProps {
  match: FunbgcsMatchView;
  matches: readonly FunbgcsMatchView[];
  onSelect: (accession: string) => void;
  exportButton: React.ReactNode;
}

/** The heading of a FunBGCs entry's figure: the entry, what the rule says of it, its release and basis, the entry chooser when the cluster matches several. */
export const FunbgcsSyntenyHeader: React.FC<HeaderProps> = ({ match, matches, onSelect, exportButton }) => {
  const url = funbgcsEntryUrl(match.accession);
  const tone = KNOWN_CLUSTER_TONES[match.mayName === true ? 'curated_match' : match.mayName === false ? 'weak_similarity' : 'not_recorded'];
  return (
    <div className="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-2">
      <div className="min-w-0 w-full sm:w-auto sm:flex-1 space-y-1.5">
        <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
          <div className="flex min-w-0 items-center gap-2">
            <Award className="w-4 h-4 shrink-0 text-cyan-600 dark:text-cyan-400" aria-hidden="true" />
            <h4 className="min-w-0 break-words text-sm font-semibold text-slate-800 dark:text-slate-200">
              FunBGCs Synteny: {match.metabolite ?? match.accession}
            </h4>
          </div>
          <span
            data-testid="funbgcs-match-chip"
            data-may-name={String(match.mayName)}
            className={`inline-block max-w-full px-2 py-0.5 rounded-full border text-caption font-semibold whitespace-normal [overflow-wrap:anywhere] ${tone}`}
          >
            {match.eligibilityWords}
          </span>
          {match.oneToOne !== null && (
            <span className="px-2 py-0.5 rounded-full bg-cyan-500/10 dark:bg-cyan-500/15 text-cyan-700 dark:text-cyan-300 border border-cyan-500/30 font-mono text-xs font-bold">
              {match.oneToOne}% one-to-one
            </span>
          )}
          {match.matchedGenes !== null && match.referenceGenes !== null && (
            <span className="text-xs text-slate-600 dark:text-slate-400 font-mono">
              ({match.matchedGenes}/{match.referenceGenes} genes of the entry)
            </span>
          )}
        </div>
        <p className="text-xs text-slate-700 dark:text-slate-300 [overflow-wrap:anywhere]">
          {match.accession}
          {match.organism ? ` · ${match.organism}` : ''} · {match.releaseWords}
          {match.positionBasis !== null ? ` · ${POSITION_BASIS_WORDS[match.positionBasis].short}` : ''}
          {match.isAnalogue ? " · BGC Annotate's analogue for this cluster" : ''}
          {match.funbgcexCallIsThisEntry === true ? " · FunBGCeX's own call" : ''}
        </p>
        {matches.length > 1 && (
          <div className="flex flex-wrap items-center gap-2">
            <label htmlFor="synteny-funbgcs-entry" className="text-xs font-semibold text-slate-700 dark:text-slate-300">
              FunBGCs entry
            </label>
            <select
              id="synteny-funbgcs-entry"
              value={match.accession}
              onChange={(event) => onSelect(event.target.value)}
              className="min-h-6 min-w-0 w-full sm:w-auto max-w-full rounded-lg border border-slate-500 dark:border-slate-500 bg-white dark:bg-dark-900 px-2 py-1 text-xs text-slate-900 dark:text-slate-100 focus:outline-none focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus:border-cyan-700 dark:focus:border-cyan-400"
            >
              {matches.map((candidate) => (
                <option key={candidate.accession} value={candidate.accession}>
                  {matchLabel(candidate)}
                </option>
              ))}
            </select>
            <span className="text-xs text-slate-600 dark:text-slate-400">{matches.length} entries matched, best first</span>
          </div>
        )}
      </div>
      <div className="flex shrink-0 items-center gap-2">
        {url !== null && (
          <a
            href={url}
            target="_blank"
            rel="noreferrer"
            aria-label={`FunBGCs Entry ${match.accession}, page of the FunBGCs database (opens in a new tab)`}
            className="inline-flex items-center gap-1 whitespace-nowrap text-xs text-cyan-700 dark:text-cyan-400 hover:text-cyan-900 dark:hover:text-cyan-300 transition-colors focus:outline-none focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 rounded"
          >
            <span>FunBGCs Entry</span>
            <ExternalLink className="w-3.5 h-3.5" aria-hidden="true" />
          </a>
        )}
        {exportButton}
      </div>
    </div>
  );
};

/** The genes of the entry no pair reaches (where an entry holds a second pathway they are that pathway's), listed behind a native disclosure. */
export const FunbgcsUnmatchedGenes: React.FC<{ match: FunbgcsMatchView }> = ({ match }) =>
  match.unmatched.length === 0 ? null : (
    <details data-testid="funbgcs-unmatched" className="text-xs text-slate-700 dark:text-slate-300">
      <summary className="cursor-pointer rounded font-semibold text-slate-800 dark:text-slate-200 focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:outline-none">
        {match.unmatched.length} {match.unmatched.length === 1 ? 'gene' : 'genes'} of the entry with no pair (not drawn)
      </summary>
      <p className="mt-1 max-w-3xl [overflow-wrap:anywhere]">
        The entry has genes that no gene of this cluster matches one to one. They are listed as the entry records them (the number is the gene&apos;s place in the entry); where one
        FunBGCs entry holds two pathways, the genes of the other pathway are here.
      </p>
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
