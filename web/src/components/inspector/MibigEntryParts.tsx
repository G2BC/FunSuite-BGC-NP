import React from 'react';
import { ExternalLink, Award } from 'lucide-react';
import type { MibigEntryMatchView } from '../../utils/annotationRecord';
import { POSITION_BASIS_WORDS } from '../../utils/syntenyPairs';
import { KNOWN_CLUSTER_TONES } from '../common/KnownClusterCell';

/**
 * The heading of a MIBiG 5.0rc1 entry's synteny figure (T615), the sibling of `FunbgcsSyntenyHeader` for the `mibig_entry_similarity` rows of BGC Annotate: the entry, what
 * the rule says of it, its release and the basis of its gene places, the entry chooser when the cluster matches several, and the link to the entry on the MIBiG repository.
 * Every value is the row's own (`utils/annotationRecord.ts` `mibigEntryMatchView`); the figure itself is `SyntenyTab`'s.
 */

const matchLabel = (match: MibigEntryMatchView): string => {
  const share =
    match.matchedGenes !== null && match.referenceGenes !== null ? `${match.matchedGenes} of ${match.referenceGenes} genes` : 'genes not recorded';
  return `${match.accession}${match.compounds ? ` · ${match.compounds}` : ''} · ${share}`;
};

interface HeaderProps {
  match: MibigEntryMatchView;
  matches: readonly MibigEntryMatchView[];
  onSelect: (accession: string) => void;
  exportButton: React.ReactNode;
}

export const MibigEntrySyntenyHeader: React.FC<HeaderProps> = ({ match, matches, onSelect, exportButton }) => {
  const tone = KNOWN_CLUSTER_TONES[match.mayName === true ? 'curated_match' : match.mayName === false ? 'weak_similarity' : 'not_recorded'];
  return (
    <div className="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-2">
      <div className="min-w-0 w-full sm:w-auto sm:flex-1 space-y-1.5">
        <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
          <div className="flex min-w-0 items-center gap-2">
            <Award className="w-4 h-4 shrink-0 text-cyan-600 dark:text-cyan-400" aria-hidden="true" />
            <h4 className="min-w-0 break-words text-sm font-semibold text-slate-800 dark:text-slate-200">
              MIBiG Entry Synteny: {match.compounds ?? match.accession}
            </h4>
          </div>
          <span
            data-testid="mibig-entry-match-chip"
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
        </p>
        {matches.length > 1 && (
          <div className="flex flex-wrap items-center gap-2">
            <label htmlFor="synteny-mibig-entry" className="text-xs font-semibold text-slate-700 dark:text-slate-300">
              MIBiG entry
            </label>
            <select
              id="synteny-mibig-entry"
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
        <a
          href={`https://mibig.secondarymetabolites.org/repository/${match.accession}`}
          target="_blank"
          rel="noreferrer"
          aria-label={`MIBiG Entry ${match.accession}, page of the MIBiG repository (opens in a new tab)`}
          className="inline-flex items-center gap-1 whitespace-nowrap text-xs text-cyan-700 dark:text-cyan-400 hover:text-cyan-900 dark:hover:text-cyan-300 transition-colors focus:outline-none focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 rounded"
        >
          <span>MIBiG Entry</span>
          <ExternalLink className="w-3.5 h-3.5" aria-hidden="true" />
        </a>
        {exportButton}
      </div>
    </div>
  );
};
