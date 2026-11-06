import React, { useId } from 'react';
import {
  GENE_EVIDENCE_NOT_FOUND,
  RESISTANCE_HEADING,
  RESISTANCE_TARGET_BLOCK_LABEL,
  type GeneEvidenceView,
  type GeneSelfResistanceView,
  type ResistanceBlockView,
  type ResistanceCandidateView,
  type ResistanceFamilyView,
  type ResistanceReferenceView,
  type ResistanceRunView,
} from '../../utils/annotationRecord';
import { EvidenceLevelBadge } from './AnnotationBadges';
import { EvidenceRowsTable } from './EvidenceRowsTable';
import { RowsStateNote } from './RowsStateNote';

/**
 * The resistance track of a cluster and of a gene (T695, board decision 79; the user's decision 80 keeps board decision 73 for this panel: the page shows the CANDIDATES as data, and the standing
 * clarification, "No resistance candidate" and "Not assessable" are a tooltip (with the same words for a screen reader) and the About page, never a sentence of the page; a tool that FAILED keeps the
 * annotator-failure line of the tab). Every word is the helper's (`utils/annotationRecord.ts`: `resistanceRun`, the `resistance` view of the cluster, `geneSelfResistance`), which is the one reader of
 * the records. A candidate flags the CLUSTER: nothing here colours a gene by it, calls it a role or says what the protein does, and a documented target family is a configuration documented
 * elsewhere, never this cluster's product acting on it.
 */

const MUTED = 'text-slate-600 dark:text-slate-400';
const BODY = 'text-slate-700 dark:text-slate-300';
const CHIP = 'inline-block max-w-full px-2 py-0.5 rounded-md border text-caption font-semibold [overflow-wrap:anywhere]';
const LINK =
  'underline text-cyan-800 dark:text-cyan-300 focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:outline-none rounded-sm';

/** A statement of the track as a chip: the candidate in a tone of its own, the resemblance to a bacterial profile dashed and neutral (it informs no level). */
export const ResistanceChip: React.FC<{ tone: 'candidate' | 'resemblance' | 'colocation'; children: React.ReactNode; testId?: string }> = ({ tone, children, testId }) => (
  <span
    data-testid={testId ?? `resistance-chip-${tone}`}
    className={`${CHIP} ${
      tone === 'candidate'
        ? 'border-purple-700 dark:border-purple-500 bg-purple-50 dark:bg-purple-950/40 text-purple-900 dark:text-purple-200'
        : 'border-dashed border-slate-500 dark:border-slate-400 bg-slate-50 dark:bg-dark-950 text-slate-700 dark:text-slate-300'
    }`}
  >
    {children}
  </span>
);

/** The references of a documented configuration: the first author and the year as the DOI's link, the PubMed id as the PubMed record's. */
const References: React.FC<{ references: ResistanceReferenceView[] }> = ({ references }) => (
  <>
    {references.map((reference, index) => (
      <React.Fragment key={reference.doi}>
        {index > 0 ? '; ' : ''}
        <a href={reference.doiUrl} target="_blank" rel="noopener noreferrer" className={LINK}>
          {reference.label}
        </a>
        {', PubMed '}
        <a href={reference.pubmedUrl} target="_blank" rel="noopener noreferrer" className={`font-mono ${LINK}`}>
          {reference.pmid}
        </a>
      </React.Fragment>
    ))}
  </>
);

/**
 * A matched family of the curated panel: its name, enzyme and EC number, and one line for each documented configuration (the card's words over the compound and the species) with the kind of
 * evidence in the record's own words and the reference. The record's sentence for the family and the panel's claim are the block's tooltip.
 */
const TargetFamily: React.FC<{ family: ResistanceFamilyView; claim: string }> = ({ family, claim }) => {
  const descriptionId = useId();
  const titleLines = [family.documentedWords, claim].filter((line) => line !== '');
  return (
    <div data-testid="resistance-target" title={titleLines.join('\n')} aria-describedby={descriptionId} className="space-y-1">
      <p className={`text-xs ${BODY} [overflow-wrap:anywhere]`}>
        <span className={MUTED}>{RESISTANCE_TARGET_BLOCK_LABEL}: </span>
        <span className="font-semibold text-slate-900 dark:text-slate-100">{family.family}</span>
        {family.enzyme !== '' && <span> ({family.enzyme}{family.ec.length > 0 ? `, EC ${family.ec.join(', ')}` : ''})</span>}
      </p>
      <span id={descriptionId} className="sr-only">
        {titleLines.join(' ')}
      </span>
      <ul className="space-y-1 list-none">
        {family.cases.map((entry) => (
          <li key={`${entry.compound}|${entry.species}|${entry.evidenceType}`} data-testid="resistance-target-case" className={`text-xs ${BODY} [overflow-wrap:anywhere]`}>
            <span className="text-slate-900 dark:text-slate-100">{entry.words}</span>
            <span className={`block text-caption ${MUTED}`}>
              {entry.evidenceWords !== '' && <>Evidence: {entry.evidenceWords}</>}
              {entry.references.length > 0 && (
                <>
                  {entry.evidenceWords !== '' ? ' · ' : ''}
                  <References references={entry.references} />
                </>
              )}
            </span>
          </li>
        ))}
      </ul>
    </div>
  );
};

const CandidateFacts: React.FC<{ candidate: ResistanceCandidateView }> = ({ candidate }) => (
  <div className={`space-y-0.5 text-xs ${BODY} [overflow-wrap:anywhere]`}>
    <p data-testid="resistance-marker">
      BUSCO marker <span className="font-mono">{candidate.buscoModel}</span>
      {candidate.buscoDataset !== null && <span className={MUTED}> ({candidate.buscoDataset})</span>}
    </p>
    <p data-testid="resistance-copies">
      {candidate.copiesWords}
      {candidate.outsideLocusTags.length > 0 && (
        <>
          {' ('}
          <span className="font-mono">{candidate.outsideLocusTags.join(', ')}</span>
          {')'}
        </>
      )}
    </p>
    {candidate.distanceWords !== null && <p data-testid="resistance-distance">{candidate.distanceWords}</p>}
    {candidate.coreWords !== null && <p data-testid="resistance-core">{candidate.coreWords}</p>}
  </div>
);

/**
 * The cluster's Resistance candidates (the BGC Annotate tab's card): one block for each gene that passes the two-allele test, with its BUSCO marker, copy counts, distance to the boundary and,
 * where the curated panel matched, the documented target family. Drawn only for a cluster with a candidate: an assessed cluster with none, a test that is not assessable for the input and a
 * summary that records no block write nothing here (their words are the run's tooltip and the About page). The heading's tooltip holds the standing clarification.
 */
export const ResistanceCandidatesSection: React.FC<{ view: ResistanceBlockView; surfaced: boolean }> = ({ view, surfaced }) => {
  const descriptionId = useId();
  // T696: the cluster's block is a prioritisation signal; it is drawn only while the release gate is open
  if (!surfaced || view.state !== 'assessed' || view.candidates.length === 0) return null;
  return (
    <div className="space-y-1.5" data-testid="bgc-annotation-resistance">
      <h5
        title={view.titleLines.join('\n')}
        aria-describedby={descriptionId}
        className="text-caption font-bold uppercase tracking-wider text-slate-600 dark:text-slate-400"
      >
        {RESISTANCE_HEADING}
      </h5>
      <span id={descriptionId} className="sr-only">
        {view.titleLines.join(' ')}
      </span>
      <ul className="space-y-2 list-none">
        {view.candidates.map((candidate) => (
          <li
            key={candidate.locusTag}
            data-testid="resistance-candidate"
            className="rounded-xl border border-slate-300 dark:border-slate-600 bg-white dark:bg-dark-900 p-3 space-y-1.5 [overflow-wrap:anywhere]"
          >
            <p className="flex flex-wrap items-center gap-x-2 gap-y-1">
              <span className="font-mono text-xs font-bold text-slate-900 dark:text-slate-100">{candidate.locusTag}</span>
              {candidate.level !== null && <EvidenceLevelBadge level={candidate.level} />}
              <ResistanceChip tone="candidate">{candidate.statement}</ResistanceChip>
            </p>
            <CandidateFacts candidate={candidate} />
            {candidate.target?.families.map((family) => <TargetFamily key={family.family} family={family} claim={candidate.target?.claim ?? ''} />)}
          </li>
        ))}
      </ul>
    </div>
  );
};

/**
 * The gene table's Resistance cell: the card's words for a candidate and for a bacterial AMR profile (a resemblance that informs no level) as chips, and the documented configuration of a matched
 * family beneath. A co-located single-copy gene and a gene of a test that is not assessable write nothing (the drawer lists the first; the second is the run's state).
 */
export const ResistanceCell: React.FC<{ view: GeneSelfResistanceView }> = ({ view }) => {
  if (view.state !== 'block' || !view.inCell) return null;
  return (
    <div data-testid="resistance-cell" className="space-y-1">
      {view.statements.map((statement) =>
        statement.key === 'self_resistance_candidate' ? (
          <div key={statement.key}>
            <ResistanceChip tone="candidate">{statement.words}</ResistanceChip>
          </div>
        ) : statement.key === 'bacterial_amr_model_hit' ? (
          <div key={statement.key}>
            <ResistanceChip tone="resemblance">{statement.words}</ResistanceChip>
          </div>
        ) : statement.key === 'target_family' ? (
          <div key={`${statement.key}-${statement.words}`} data-testid="resistance-cell-target" className={`text-caption ${BODY}`}>
            {statement.words}
          </div>
        ) : null,
      )}
    </div>
  );
};

const Line: React.FC<{ label: string; testId: string; children: React.ReactNode }> = ({ label, testId, children }) => (
  <span data-testid={testId} className="block">
    <span className={MUTED}>{label}: </span>
    {children}
  </span>
);

/**
 * The resistance block of one gene in full, for the evidence drawer: the card's words for each statement (a candidate, a co-located single-copy gene, a bacterial AMR profile), the marker, the
 * copy counts and the distance, the documented configuration of a matched family and the producer's own sentence. Recorded beside the role: it sets none.
 */
export const ResistanceDetail: React.FC<{ view: GeneSelfResistanceView }> = ({ view }) => {
  if (view.state !== 'block' || !view.inDrawer) return null;
  const candidate = view.clusterCandidate;
  return (
    <span data-testid="resistance-detail" className="block space-y-1">
      <span className="flex flex-wrap items-center gap-1.5">
        {view.statements.map((statement) =>
          statement.key === 'target_family' ? null : (
            <ResistanceChip key={statement.key} tone={statement.key === 'self_resistance_candidate' ? 'candidate' : statement.key === 'bgc_colocation' ? 'colocation' : 'resemblance'}>
              {statement.words}
            </ResistanceChip>
          ),
        )}
        {candidate?.level != null && <EvidenceLevelBadge level={candidate.level} />}
      </span>
      {view.buscoModel !== null && (
        <Line label="BUSCO marker" testId="resistance-detail-marker">
          <span className="font-mono">{view.buscoModel}</span>
          {candidate?.buscoDataset != null && <span className={MUTED}> ({candidate.buscoDataset})</span>}
        </Line>
      )}
      {view.copiesWords !== null && <Line label="Copies" testId="resistance-detail-copies">{view.copiesWords}</Line>}
      {view.distanceWords !== null && <Line label="Position" testId="resistance-detail-distance">{view.distanceWords}</Line>}
      {view.coreWords !== null && <Line label="Core extent" testId="resistance-detail-core">{view.coreWords}</Line>}
      {candidate?.target?.families.map((family) => <TargetFamily key={family.family} family={family} claim={candidate.target?.claim ?? ''} />)}
      {view.summary !== '' && (
        // the producer's own sentence: what the block says and that it sets no role, level or class
        <span data-testid="resistance-summary" className={`block text-caption ${MUTED} [overflow-wrap:anywhere]`}>
          {view.summary}
        </span>
      )}
    </span>
  );
};

const IdList: React.FC<{ ids: readonly string[]; label: string }> = ({ ids, label }) => (
  <ul aria-label={label} className="flex flex-wrap gap-1 list-none">
    {ids.map((id) => (
      <li key={id} className="px-1.5 py-0.5 rounded border border-slate-300 dark:border-slate-600 bg-slate-50 dark:bg-dark-950 font-mono text-caption text-slate-800 dark:text-slate-200 break-all">
        {id}
      </li>
    ))}
  </ul>
);

/**
 * The rows the gene's resistance statement rests on (their ids are `self_resistance.evidence_ids`, served by the same request as the other rows of the gene): the same table as the other rows
 * of the drawer, so the marker's OrthoDB group description stays in the row's own label ("OrthoDB group: ..."), a description of the group and never of the gene. While the rows are on
 * their way, or the server refused, `ownsState` says whether this section draws the note and the retry button or an earlier section of the drawer already does.
 */
export const ResistanceEvidenceSection: React.FC<{
  evidenceIds: readonly string[];
  rows: GeneEvidenceView;
  locusTag: string;
  ownsState: boolean;
  onRetry: () => void;
}> = ({ evidenceIds, rows, locusTag, ownsState, onRetry }) => {
  const headingId = useId();
  if (evidenceIds.length === 0) return null;
  return (
    <div className="space-y-2" data-testid="annotation-gene-resistance-evidence" aria-labelledby={headingId} role="group">
      <h5 id={headingId} className="text-caption font-bold uppercase tracking-wider text-slate-600 dark:text-slate-400">
        Evidence rows behind the resistance statement ({evidenceIds.length})
      </h5>
      {rows.state !== 'rows' ? (
        <>
          {ownsState && <RowsStateNote state={rows.state} note={rows.note} testId="annotation-gene-resistance-evidence-state" onRetry={onRetry} />}
          <IdList ids={evidenceIds} label={`Evidence ids of the resistance statement of ${locusTag}`} />
        </>
      ) : (
        <>
          {rows.shown.length > 0 && <EvidenceRowsTable rows={rows.shown} label={`Evidence rows behind the resistance statement of ${locusTag}`} testId="annotation-gene-resistance-evidence-rows" />}
          {rows.notFound.length > 0 && (
            <>
              <p data-testid="annotation-resistance-rows-not-found" className={`text-xs ${BODY} [overflow-wrap:anywhere]`}>
                {GENE_EVIDENCE_NOT_FOUND}
              </p>
              <IdList ids={rows.notFound} label={`Evidence ids of the resistance statement of ${locusTag} with no row in the evidence tables`} />
            </>
          )}
        </>
      )}
    </div>
  );
};

/**
 * The run's value on the step page: the number of candidate genes ("17 candidate genes in 14 clusters"), "0" for a run that was assessed and found none, "not assessable" when the test is undefined
 * for the input. The tooltip holds the state in the card's words (an empty result, or a test that is undefined for the input, with the producer's reason) and the standing clarification, with the same
 * words for a screen reader (decision 80: never a sentence of the page). Drawn only for a run that records the track; an annotator that failed is the tab's annotator-failure line.
 */
export const ResistanceRunLine: React.FC<{ run: ResistanceRunView }> = ({ run }) => {
  const descriptionId = useId();
  if (run.state !== 'recorded' || run.valueWords === null || !run.surfaced) return null;
  return (
    <div data-testid="resistance-run" className="flex flex-wrap items-center gap-x-3 gap-y-1.5">
      <span
        data-testid="resistance-run-value"
        data-status={run.status}
        title={run.titleLines.join('\n')}
        aria-describedby={descriptionId}
        className="inline-block max-w-full px-2 py-0.5 rounded-md border border-slate-500 dark:border-slate-400 bg-slate-50 dark:bg-dark-950 text-caption font-semibold text-slate-800 dark:text-slate-200 [overflow-wrap:anywhere]"
      >
        {RESISTANCE_HEADING}: {run.valueWords}
      </span>
      <span id={descriptionId} className="sr-only">
        {run.titleLines.join(' ')}
      </span>
    </div>
  );
};
