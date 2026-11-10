import React from 'react';
import type { ConsolidatedBGC, ConsolidatedSampleReport } from '../../types/bgc';
import { funbgcsEntryOf } from '../../utils/funbgcs';
import {
  bgcKnownCluster,
  coverageWords,
  type BgcKnownClusterView,
  type KnownClusterStatus,
  type NamedReference,
  type KnownClusterView,
} from '../../utils/knownCluster';
import { mibigSearchContext, miningRowId, miningToolState } from '../../utils/toolStates';
import { FunbgcsEntryChip } from './FunbgcsEntry';

/**
 * What a BGC's MIBiG hit says (T503, board decisions 56 and 61): a status chip, and the hit as evidence beneath it.
 * `utils/knownCluster.ts` is the one place that reads the record; these components only draw its view. A hit that may not name the BGC
 * (weak similarity) is shown by its accession as evidence, never by its compound's name, and its similarity is a number in words, not a bar:
 * a bar would draw a weak hit as a good one. A BGC with no hit says what the report can say of the search, never "novel".
 *
 * Since T524 the cell draws the BGC's level (`bgcKnownCluster`): a curated match says which reference names it and which source said so, with the
 * MIBiG release it records (KnownClusterBlast, or BGC Annotate's similarity to the fungal MIBiG entries; 5.0rc1 is a pre-release), and when BGC
 * Annotate's analogue is another reference than the consolidation's top hit, the top hit is evidence beside it. The synteny tab keeps the top hit's
 * own level (`knownCluster`): its figure is that hit's.
 */

/** The tone of each status (a dual-theme chip with a 3:1 border and 4.5:1 text; the word is always written, colour is only a hint). */
export const KNOWN_CLUSTER_TONES: Readonly<Record<KnownClusterStatus, string>> = {
  curated_match:
    'bg-emerald-50 dark:bg-emerald-950/60 border-emerald-700 dark:border-emerald-500 text-emerald-900 dark:text-emerald-200',
  weak_similarity:
    'bg-amber-50 dark:bg-amber-950/60 border-amber-700 dark:border-amber-500 text-amber-900 dark:text-amber-200',
  no_reference_match: 'bg-slate-100 dark:bg-dark-800 border-slate-500 dark:border-slate-500 text-slate-800 dark:text-slate-200',
  funbgcs_entry_only:
    'bg-slate-50 dark:bg-dark-900 border-dashed border-slate-500 dark:border-slate-500 text-slate-800 dark:text-slate-200',
  not_assessed:
    'bg-slate-50 dark:bg-dark-900 border-dashed border-slate-500 dark:border-slate-500 text-slate-800 dark:text-slate-200',
  not_recorded:
    'bg-slate-50 dark:bg-dark-900 border-dashed border-slate-500 dark:border-slate-500 text-slate-800 dark:text-slate-200',
};

export const KnownClusterChip: React.FC<{ view: Pick<KnownClusterView, 'status' | 'word' | 'wording'>; describedBy?: string }> = ({ view, describedBy }) => (
  <span
    data-testid="known-cluster-chip"
    data-status={view.status}
    title={view.wording}
    aria-describedby={describedBy}
    className={`inline-block max-w-full px-2 py-0.5 rounded-full border text-caption font-semibold whitespace-normal [overflow-wrap:anywhere] ${KNOWN_CLUSTER_TONES[view.status]}`}
  >
    {view.word}
  </span>
);

/** The sentences under a hit's chip on a tab: what the status says, what the rule found (the coverage, the checks it failed), and nothing the record does not hold. */
export const KnownClusterNote: React.FC<{ view: KnownClusterView }> = ({ view }) => {
  const coverage = coverageWords(view.basis);
  return (
    <div data-testid="known-cluster-note" className="space-y-1 text-xs text-slate-700 dark:text-slate-300 [overflow-wrap:anywhere]">
      <p>{view.wording}</p>
      {coverage && <p>{coverage}</p>}
      {view.failed.length > 0 && <p>Checks not met: {view.failed.join('; ')}.</p>}
    </div>
  );
};

/**
 * BGC Annotate's analogue in one sentence, for a tab whose figure is the consolidation's top hit (T524): it says nothing unless BGC Annotate
 * summarised the BGC and NAMED a reference, so a synteny figure of a weak hit is not read as the BGC's whole answer. T630 (board decision 73): a cluster
 * no reference may name says nothing here (the "judged N references and none may name it" and "assessed no analogue" sentences are gone); a real match stays.
 */
export const MibigAnalogueNote: React.FC<{ known: BgcKnownClusterView }> = ({ known }) =>
  known.analogue === null || known.analogue.state !== 'chosen' ? null : (
    <p data-testid="mibig-analogue-note" className="text-xs text-slate-700 dark:text-slate-300 [overflow-wrap:anywhere]">
      {known.analogue.note}
    </p>
  );

/**
 * The reference that names the BGC in the form the FunBGCs entry line has (T772b, the user's request of 2026-11-08): `<database> <accession>`, a chip like the entry's. What kind of match it is
 * (the label), the release, the source and whether the entry is of the genome's own strain or species are the chip's tooltip and its screen-reader text, not a line of the cell.
 */
const NamedReferenceChip: React.FC<{ named: NamedReference }> = ({ named }) => (
  <span
    data-testid="known-cluster-named-by"
    className="inline-flex items-center gap-1 px-1.5 py-0.5 rounded border border-slate-500 dark:border-slate-500 bg-slate-50 dark:bg-dark-800 text-caption text-slate-700 dark:text-slate-300 cursor-help"
    title={named.detailWords}
  >
    <span>{named.database}</span>
    <span className="font-mono font-semibold">{named.accession}</span>
    <span className="sr-only">. {named.detailWords}</span>
  </span>
);

const barWidth = (value: number) => `${Math.min(100, Math.max(0, value))}%`;

interface KnownClusterCellProps {
  bgc: ConsolidatedBGC;
  report: ConsolidatedSampleReport;
  /** A skipped or unrecorded search points at the row of the page's statement of the mining tools; the network's drawer has none. */
  pointToPage?: boolean;
  /** FunBGCeX's own FunBGCs entry is drawn beside the status; a view that has a row for it (the network's drawer) passes false. */
  showFunbgcs?: boolean;
}

/** The "Top MIBiG hit" cell of the dashboard's table and the BGC Explorer (T503, T524): the BGC's status, the reference that names it and who said so, and the hit as evidence. */
export const KnownClusterCell: React.FC<KnownClusterCellProps> = ({ bgc, report, pointToPage = true, showFunbgcs = true }) => {
  const known = bgcKnownCluster(bgc, mibigSearchContext(report));
  const view = known.hit;
  const named = known.named;
  const funbgcs = funbgcsEntryOf(bgc);
  // the dashboard's statement of the mining tools has a row for a search that failed and for no other state (T630)
  const pointsAtPage = pointToPage && known.status === 'not_assessed' && view.hit === null && miningToolState(report, 'mibig_blast').kind === 'failed';
  const hit = view.hit;
  const title = [
    known.wording,
    named?.via === 'consolidation' ? coverageWords(view.basis) : null,
    named?.via === 'consolidation' && view.failed.length > 0 ? `Checks not met: ${view.failed.join('; ')}.` : null,
  ]
    .filter(Boolean)
    .join(' ');
  return (
    <div className="flex flex-col items-start gap-1" data-testid="known-cluster-cell" data-status={known.status}>
      <KnownClusterChip view={known} describedBy={pointsAtPage ? miningRowId('mibig_blast') : undefined} />
      {named === null && view.cause && <span className="text-caption text-slate-700 dark:text-slate-300">{view.cause}</span>}
      {named !== null ? (
        <>
          <div className="inline-flex items-center gap-2 cursor-help" title={`${named.name ?? named.accession} (${named.accession}) • ${title}`}>
            {named.oneToOne !== null ? (
              <>
                <div className="w-20 bg-slate-200 dark:bg-dark-950 h-2 rounded-full overflow-hidden border border-slate-300 dark:border-slate-800">
                  <div className="h-full bg-gradient-to-r from-cyan-500 to-indigo-500 rounded-full" style={{ width: barWidth(named.oneToOne) }} />
                </div>
                <span className="font-mono text-xs text-slate-700 dark:text-slate-300 font-semibold">{named.oneToOne}%</span>
              </>
            ) : (
              <span className="font-mono text-xs text-slate-700 dark:text-slate-300">score not reported</span>
            )}
          </div>
          <NamedReferenceChip named={named} />
        </>
      ) : (
        hit !== null && (
          <span className="font-mono text-xs text-slate-700 dark:text-slate-300 cursor-help" title={title}>
            {view.status === 'weak_similarity' ? 'Evidence only: ' : 'Hit: '}
            {view.accession}
            {view.score !== null ? ` · ${view.score.value}%` : ''}
          </span>
        )
      )}
      {known.otherHit !== null && (
        <span data-testid="known-cluster-other-hit" className="text-caption text-slate-700 dark:text-slate-300 [overflow-wrap:anywhere]">
          Top KnownClusterBlast hit: {known.otherHit.accession} · {known.otherHit.word}
        </span>
      )}
      {showFunbgcs && funbgcs && !(named !== null && named.database === 'FunBGCs' && named.accession === funbgcs.entry.accession) && <FunbgcsEntryChip view={funbgcs} />}
    </div>
  );
};
