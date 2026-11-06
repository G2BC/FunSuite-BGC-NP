import React, { useId, useState } from 'react';
import {
  GENE_EVIDENCE_NOT_FOUND,
  SECRETION_CLASS_WORDS,
  VIRULENCE_BESIDE_ROLE_WORDS,
  VIRULENCE_ALSO_NEGATIVE_DETAIL,
  VIRULENCE_ALSO_NEGATIVE_WORDS,
  VIRULENCE_FAMILY_ROLE_TITLE,
  EFFECTOR_CANDIDATE_TITLE,
  EFFECTOR_CANDIDATE_WORDS,
  virulenceCountWords,
  virulenceRowsOf,
  type GeneEvidenceView,
  type GeneVirulenceView,
  type StarshipCargoView,
  type VirulenceBlockView,
  type VirulenceRowFacts,
  type VirulenceRunView,
} from '../../utils/annotationRecord';
import type { SecretionClass } from '../../types/bgc';
import { EvidenceLevelBadge } from './AnnotationBadges';
import { RowsStateNote } from './RowsStateNote';

/**
 * The virulence axis of a gene and the Starship position of a cluster (T687, board decision 79; the user's decision 80 keeps board decision 73 for this panel: the page shows the data and the
 * declared host context as a value, and why a tool that needs a declared host did not run is a tooltip and the About page, never a sentence here; a tool that FAILED keeps the annotator-failure
 * line of the tab). Every word is the helper's (`utils/annotationRecord.ts`: `geneVirulence`, `virulenceRowsOf`, `virulenceRun`, `StarshipCargoView`), which is the one reader of the records.
 * The axis is a property BESIDE the role: nothing here colours a gene by it or says it is a function.
 */

const MUTED = 'text-slate-600 dark:text-slate-400';
const BODY = 'text-slate-700 dark:text-slate-300';

/** The tone of each association, in both themes. The words are the chip's content, the tone only a second cue (the level badges' pairs, contrast measured for them). */
const ASSOCIATION_TONES: Readonly<Record<string, string>> = {
  supported: 'border-rose-700 dark:border-rose-500 bg-rose-50 dark:bg-rose-950/40 text-rose-900 dark:text-rose-200',
  candidate: 'border-amber-700 dark:border-amber-500 bg-amber-50 dark:bg-amber-950/40 text-amber-900 dark:text-amber-200',
  tested_negative: 'border-dashed border-slate-500 dark:border-slate-400 bg-slate-50 dark:bg-dark-950 text-slate-700 dark:text-slate-300',
};
const CHIP = 'inline-block max-w-full px-2 py-0.5 rounded-md border text-caption font-semibold [overflow-wrap:anywhere]';

/** The association as a chip (a statement) or as plain words (`none`, not assessed). */
export const VirulenceChip: React.FC<{ block: VirulenceBlockView }> = ({ block }) => {
  const tone = block.association === null ? undefined : ASSOCIATION_TONES[block.association];
  if (tone === undefined) {
    return (
      <span data-testid="virulence-association" data-association={block.association ?? 'not_assessed'} className="text-slate-800 dark:text-slate-200 [overflow-wrap:anywhere]">
        {block.word}
      </span>
    );
  }
  return (
    <span data-testid="virulence-association" data-association={block.association ?? undefined} title={block.summary === '' ? undefined : block.summary} className={`${CHIP} ${tone}`}>
      {block.word}
    </span>
  );
};

/** The plant track's separate chip. */
export const EffectorCandidateChip: React.FC = () => (
  <span
    data-testid="effector-candidate"
    title={EFFECTOR_CANDIDATE_TITLE}
    className={`${CHIP} border-cyan-700 dark:border-cyan-500 bg-cyan-50 dark:bg-cyan-950/40 text-cyan-800 dark:text-cyan-300`}
  >
    {EFFECTOR_CANDIDATE_WORDS}
  </span>
);

/** A gene's place in its Starship element, as a context chip: a position, never a claim about the gene. */
export const StarshipPositionChip: React.FC<{ words: string; title?: string }> = ({ words, title }) => (
  <span
    data-testid="starship-position-chip"
    title={title}
    className={`${CHIP} font-normal border-teal-700 dark:border-teal-500 bg-teal-50 dark:bg-teal-950/40 text-teal-800 dark:text-teal-300`}
  >
    {words}
  </span>
);

/** The kinds a statement rests on, in words, separated by a middle dot. */
const kindWords = (block: VirulenceBlockView) => block.kinds.map((kind) => kind.word).join(' · ');

/**
 * The gene table's Virulence cell: the association as a chip with the level of the strongest positive row and the kinds of evidence it rests on, the claim of a tested negative as evidence against with
 * its species and PubMed id, the plant track's Effector candidate chip and, beside a claim, the gene's Starship position. A gene whose block records no claim writes nothing.
 */
export const VirulenceCell: React.FC<{ view: GeneVirulenceView }> = ({ view }) => {
  if (view.state !== 'block' || !view.inCell) return null;
  const { block } = view;
  return (
    <div data-testid="virulence-cell" className="space-y-1">
      {block.claims && (
        <div className="space-y-0.5">
          <VirulenceChip block={block} />
          {(block.level !== null || block.kinds.length > 0) && (
            <div className={`flex flex-wrap items-center gap-x-1.5 gap-y-0.5 text-caption ${MUTED}`}>
              {block.level !== null && <EvidenceLevelBadge level={block.level} />}
              {block.kinds.length > 0 && <span data-testid="virulence-kinds">{kindWords(block)}</span>}
            </div>
          )}
          {block.againstWords !== null && (
            <div data-testid="virulence-against" className={`text-caption [overflow-wrap:anywhere] ${BODY}`}>
              {block.againstWords}
            </div>
          )}
          {block.alsoTestedNegative && (
            <div data-testid="virulence-also-negative" className={`text-caption ${BODY}`}>
              {VIRULENCE_ALSO_NEGATIVE_WORDS}
            </div>
          )}
          {block.predictedRole !== null && (
            <div data-testid="virulence-role" className={`text-caption [overflow-wrap:anywhere] ${BODY}`}>
              {block.predictedRole}
            </div>
          )}
        </div>
      )}
      {block.effectorChip && (
        <div>
          <EffectorCandidateChip />
        </div>
      )}
      {block.claims && block.cargo !== null && (
        <div>
          <StarshipPositionChip words={block.cargo.words} />
        </div>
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
 * The virulence block of one gene in full, for the evidence drawer: the association (also `none` and not assessed, in the card's words), its level and kinds, the host track, the reference behind
 * it or the evidence against it, the plant track's chip, the gene's Starship position, the producer's own sentence and the rows the statement rests on.
 */
export const VirulenceDetail: React.FC<{ view: GeneVirulenceView }> = ({ view }) => {
  if (view.state !== 'block') return null;
  const { block } = view;
  const raised = block.raisedBySecretion === null ? null : (SECRETION_CLASS_WORDS[block.raisedBySecretion as SecretionClass] ?? block.raisedBySecretion);
  return (
    <span data-testid="virulence-detail" className="block space-y-1">
      <span className="block">
        <VirulenceChip block={block} />
      </span>
      {(block.level !== null || block.kinds.length > 0) && (
        <span className={`flex flex-wrap items-center gap-x-1.5 gap-y-0.5 text-caption ${MUTED}`}>
          {block.level !== null && (
            <>
              <span>Level on this axis</span>
              <EvidenceLevelBadge level={block.level} />
            </>
          )}
          {block.kinds.length > 0 && <span data-testid="virulence-detail-kinds">{kindWords(block)}</span>}
        </span>
      )}
      {block.effectorChip && (
        <span className="block">
          <EffectorCandidateChip />
        </span>
      )}
      {block.hostTrackWords !== null && <Line label="Host track" testId="virulence-host-track">{block.hostTrackWords}</Line>}
      {block.referenceWords !== null && block.againstWords === null && <Line label="Strongest reference" testId="virulence-reference">{block.referenceWords}</Line>}
      {block.againstWords !== null && (
        <span data-testid="virulence-detail-against" className={`block ${BODY} [overflow-wrap:anywhere]`}>
          {block.againstWords}
        </span>
      )}
      {block.alsoTestedNegative && (
        <span data-testid="virulence-detail-also-negative" className={`block ${BODY}`}>
          {VIRULENCE_ALSO_NEGATIVE_DETAIL}
        </span>
      )}
      {block.predictedRole !== null && (
        <Line label="Family role" testId="virulence-detail-role">
          <span title={VIRULENCE_FAMILY_ROLE_TITLE}>{block.predictedRole}</span>
        </Line>
      )}
      {raised !== null && <Line label="Level raised by the secretion class" testId="virulence-raised">{raised}</Line>}
      {block.independentSupports !== null && block.independentSupports > 0 && (
        <Line label="Independent supports" testId="virulence-supports">
          {block.independentSupports}
          {block.correlatedCount > 0 ? ` (${block.correlatedCount} correlated ${block.correlatedCount === 1 ? 'row' : 'rows'} counted once)` : ''}
        </Line>
      )}
      {block.cargo !== null && (
        <span className="block" data-testid="virulence-cargo">
          <StarshipPositionChip words={block.cargo.words} />
          {block.cargo.assembly !== null && <span className={`block text-caption ${MUTED} [overflow-wrap:anywhere]`}>Sequence analysed: {block.cargo.assembly}</span>}
        </span>
      )}
      {block.summary !== '' && (
        // the producer's own sentence: it says what the statement rests on and, for a candidate that would be supported, that the release gate withheld it
        <span data-testid="virulence-summary" className={`block text-caption ${MUTED} [overflow-wrap:anywhere]`}>
          {block.summary}
        </span>
      )}
      <span className={`block text-caption ${MUTED}`}>{VIRULENCE_BESIDE_ROLE_WORDS}</span>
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

const PAGE = 25;
const NONE = (
  <>
    <span aria-hidden="true">—</span>
    <span className="sr-only">not recorded</span>
  </>
);

/** The rows of the axis behind a gene's statement: evidence, tool and database release, level, polarity and reference. A tested negative is a row like the others, marked as evidence against. */
const VirulenceRowsTable: React.FC<{ rows: VirulenceRowFacts[]; label: string }> = ({ rows, label }) => {
  const [shown, setShown] = useState(PAGE);
  const visible = rows.slice(0, shown);
  const more = rows.length - visible.length;
  return (
    <div className="space-y-2" data-testid="virulence-rows">
      <div
        role="region"
        aria-label={`${label} (scrolls sideways on a narrow screen)`}
        tabIndex={0}
        className="overflow-x-auto rounded-lg border border-slate-200 dark:border-slate-800 px-3 py-1 focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:outline-none"
      >
        <table className="w-full min-w-[44rem] text-left text-xs border-collapse">
          <caption className="sr-only">{label}</caption>
          <thead>
            <tr className="border-b border-slate-200 dark:border-slate-800 text-slate-600 dark:text-slate-400 font-semibold uppercase tracking-wider text-caption">
              <th scope="col" className="py-2 pr-3">Evidence</th>
              <th scope="col" className="py-2 pr-3">Tool and database release</th>
              <th scope="col" className="py-2 pr-3">Level</th>
              <th scope="col" className="py-2 pr-3">Polarity</th>
              <th scope="col" className="py-2">Reference</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100 dark:divide-slate-800/60 align-top">
            {visible.map((row) => (
              <tr key={row.evidenceId} data-testid="virulence-row" data-against={row.against ? 'true' : undefined}>
                <th scope="row" className="py-2 pr-3 text-left font-normal min-w-[12rem] max-w-[20rem]">
                  <div className="font-semibold text-slate-900 dark:text-slate-100 [overflow-wrap:anywhere]">{row.kindWord}</div>
                  {row.label !== null && <div className={`${BODY} [overflow-wrap:anywhere]`}>{row.label}</div>}
                  <div className={`font-mono text-caption ${MUTED} [overflow-wrap:anywhere]`}>
                    {row.featureType} · {row.evidenceId}
                  </div>
                </th>
                <td className="py-2 pr-3 min-w-[10rem]">
                  <div className={`${BODY} [overflow-wrap:anywhere]`}>
                    {row.tool} {row.toolVersion}
                  </div>
                  <div className={`${BODY} [overflow-wrap:anywhere]`}>{row.database ?? NONE}</div>
                </td>
                <td className="py-2 pr-3">
                  <EvidenceLevelBadge level={row.levelHint} />
                </td>
                <td
                  data-testid="virulence-row-polarity"
                  className={
                    row.against
                      ? 'py-2 pr-3 min-w-[9rem] [overflow-wrap:anywhere] font-semibold text-rose-900 dark:text-rose-200'
                      : 'py-2 pr-3 min-w-[9rem] [overflow-wrap:anywhere] text-slate-700 dark:text-slate-300'
                  }
                >
                  {row.polarityWords}
                </td>
                <td className={`py-2 min-w-[10rem] [overflow-wrap:anywhere] ${BODY}`}>
                  {row.referenceWords ?? NONE}
                  {row.track !== null && <div className={`text-caption ${MUTED}`}>{row.track} track</div>}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {more > 0 && (
        <button
          type="button"
          onClick={() => setShown(shown + PAGE)}
          className="inline-flex items-center gap-1 px-2.5 py-1 rounded-md text-caption font-semibold bg-slate-100 dark:bg-dark-800 hover:bg-slate-200 dark:hover:bg-dark-700 text-slate-700 dark:text-slate-300 border border-slate-300 dark:border-slate-600 transition-colors cursor-pointer focus:outline-none focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400"
        >
          Show {Math.min(PAGE, more)} more of {more} not shown
        </button>
      )}
    </div>
  );
};

/**
 * The rows the gene's virulence statement rests on (their ids are `virulence.evidence_ids`, served by the same request as the other rows of the gene): each with its tool, version, database release,
 * level and polarity; a tested negative is shown as evidence against with its species and PubMed id, never left out. While the rows are on their way, or the server refused, `ownsState` says whether
 * this section draws the note and the retry button or an earlier section of the drawer already does.
 */
export const VirulenceEvidenceSection: React.FC<{
  block: VirulenceBlockView;
  rows: GeneEvidenceView;
  locusTag: string;
  ownsState: boolean;
  onRetry: () => void;
}> = ({ block, rows, locusTag, ownsState, onRetry }) => {
  const headingId = useId();
  if (block.evidenceIds.length === 0) return null;
  const facts = rows.state === 'rows' ? virulenceRowsOf(rows.shown) : [];
  return (
    <div className="space-y-2" data-testid="annotation-gene-virulence-evidence" aria-labelledby={headingId} role="group">
      <h5 id={headingId} className="text-caption font-bold uppercase tracking-wider text-slate-600 dark:text-slate-400">
        Evidence rows behind the virulence statement ({block.evidenceIds.length})
      </h5>
      {rows.state !== 'rows' ? (
        <>
          {ownsState && <RowsStateNote state={rows.state} note={rows.note} testId="annotation-gene-virulence-evidence-state" onRetry={onRetry} />}
          <IdList ids={block.evidenceIds} label={`Evidence ids of the virulence statement of ${locusTag}`} />
        </>
      ) : (
        <>
          {facts.length > 0 && <VirulenceRowsTable rows={facts} label={`Evidence rows behind the virulence statement of ${locusTag}`} />}
          {rows.notFound.length > 0 && (
            <>
              <p data-testid="annotation-virulence-rows-not-found" className={`text-xs ${BODY} [overflow-wrap:anywhere]`}>
                {GENE_EVIDENCE_NOT_FOUND}
              </p>
              <IdList ids={rows.notFound} label={`Evidence ids of the virulence statement of ${locusTag} with no row in the evidence tables`} />
            </>
          )}
        </>
      )}
    </div>
  );
};

/** The BGC's Starship position: a sentence, drawn only for a cluster whose summary carries the row. */
export const StarshipPositionLine: React.FC<{ view: StarshipCargoView }> = ({ view }) => {
  if (view.state !== 'cargo') return null;
  return (
    <div className="space-y-1.5" data-testid="bgc-annotation-starship">
      <h5 className="text-caption font-bold uppercase tracking-wider text-slate-600 dark:text-slate-400">Starship position</h5>
      <p data-testid="bgc-starship-position" className="text-xs text-slate-800 dark:text-slate-200 [overflow-wrap:anywhere]">
        {view.words}
      </p>
    </div>
  );
};

/**
 * The run's host context as a value, and the genes with a claim on the axis (the step page, under its counts). The tooltip of the host context holds why a tool that needs a declared host did not run, with
 * the reason the report records, the closed release gate and the statement of the two host tracks; a screen reader reads the same text through the description (decision 80: never a sentence of the page).
 */
export const VirulenceRunLine: React.FC<{ run: VirulenceRunView }> = ({ run }) => {
  const descriptionId = useId();
  if (run.state !== 'recorded') return null;
  const counts = virulenceCountWords(run);
  return (
    <div data-testid="virulence-run" className="flex flex-wrap items-center gap-x-3 gap-y-1.5">
      <span
        data-testid="host-context"
        data-host={run.hostContext}
        title={run.titleLines.join('\n')}
        aria-describedby={descriptionId}
        className="inline-block max-w-full px-2 py-0.5 rounded-md border border-slate-500 dark:border-slate-400 bg-slate-50 dark:bg-dark-950 text-caption font-semibold text-slate-800 dark:text-slate-200 [overflow-wrap:anywhere]"
      >
        Host context: {run.hostWords}
      </span>
      <span id={descriptionId} className="sr-only">
        {run.titleLines.join(' ')}
      </span>
      {counts !== null && (
        <span data-testid="virulence-counts" className="text-xs text-slate-700 dark:text-slate-300 [overflow-wrap:anywhere]">
          Virulence: {counts}
          {run.effectorCandidates > 0 ? `; ${run.effectorCandidates} ${EFFECTOR_CANDIDATE_WORDS.toLowerCase()}${run.effectorCandidates === 1 ? '' : 's'}` : ''}
        </span>
      )}
    </div>
  );
};
