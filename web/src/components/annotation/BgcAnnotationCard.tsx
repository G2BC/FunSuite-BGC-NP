import React from 'react';
import { ClipboardList } from 'lucide-react';
import {
  annotatorNotRun,
  type AnnotateStatesView,
  type AnnotatorListView,
  type BgcSummaryView,
  type CuratedMatchView,
  type CuratedSourceView,
  type MibigAnalogueView,
} from '../../utils/annotationRecord';
import { AnnotationRoleChip, EvidenceLevelBadge } from './AnnotationBadges';
import { AnnotatorNotRun } from './AnnotatorStates';
import { ResistanceCandidatesSection } from './ResistanceCandidates';
import { StarshipPositionLine } from './VirulenceAxis';

/**
 * BGC Annotate's summary of one BGC (T281, spec §2.2, data dictionary §8.E): its genes per role and per level, the tailoring
 * profile, the TF and transporter families, the integrity and unknown fractions and the annotators that ran. Every number and
 * name is the summary's (`utils/annotationRecord.ts` makes the view); a list only one annotator fills says "not run" when that
 * annotator did not run on the cluster and "none" when it ran and found none, never the one for the other.
 */

const percent = (fraction: number) => `${Math.round(fraction * 100)} %`;

/**
 * The catalytic-integrity fraction in words: not run, none assessed, or the fraction with its parts. Shared with the step page (T351). An
 * annotator that did not run says its recorded state (T432: Failed, Not requested), the reason being the annotator list's; a dataset that
 * records none says what it said before.
 */
export const IntegrityWords: React.FC<{ integrity: BgcSummaryView['integrity']; states: AnnotateStatesView }> = ({ integrity, states }) => {
  if (integrity.state === 'not_run') {
    // T630 (board decision 73): an annotator that did not run says nothing in the cell, except one that FAILED, which keeps its state word
    const run = annotatorNotRun(states, 'catalytic_integrity');
    if (run.state === 'not_recorded' || run.kind !== 'failed') return null;
    return <AnnotatorNotRun states={states} annotator="catalytic_integrity" unit="cluster" fallback={null} />;
  }
  return (
    <>
      {integrity.state === 'none_assessed'
        ? 'None assessed'
        : integrity.parts
          ? `${integrity.parts.competent} of ${integrity.parts.assessed} assessed genes competent (${percent(integrity.fraction)})`
          : `${percent(integrity.fraction)} of the assessed genes competent`}
    </>
  );
};

/** The share of genes of unknown role in words. Shared with the step page (T351). */
export const unknownWords = (unknown: BgcSummaryView['unknown']): string =>
  unknown === null
    ? 'Not recorded: the summary holds no gene.'
    : `${unknown.unknown} of ${unknown.genes} genes are Unknown or Unknown, conserved (${percent(unknown.fraction)})`;

const Heading: React.FC<{ children: React.ReactNode }> = ({ children }) => (
  <h5 className="text-caption font-bold uppercase tracking-wider text-slate-600 dark:text-slate-400">{children}</h5>
);

/** The family names of a list that has values, as chips; nothing for a list with none or not run (the data pages draw no "none" line). */
const FamilyValues: React.FC<{ view: AnnotatorListView }> = ({ view }) =>
  view.state !== 'values' ? null : (
    <ul className="flex flex-wrap gap-1.5 list-none">
      {view.values.map((value) => (
        <li
          key={value}
          className="px-2 py-0.5 rounded-md border border-slate-300 dark:border-slate-600 bg-slate-50 dark:bg-dark-950 font-mono text-caption text-slate-800 dark:text-slate-200 [overflow-wrap:anywhere]"
        >
          {value}
        </li>
      ))}
    </ul>
  );

/**
 * A family list as a table cell or a card block (T630, board decision 73: data first): the families the genes carry; nothing for a cluster whose genes carry none
 * and for an annotator that did not run, except an annotator that FAILED, which keeps its state word.
 */
export const FamilyList: React.FC<{ view: AnnotatorListView; what: string; states: AnnotateStatesView }> = ({ view, states }) => {
  if (view.state === 'not_run') {
    const run = annotatorNotRun(states, view.annotator);
    if (run.state === 'not_recorded' || run.kind !== 'failed') return null;
    return (
      <p className="text-xs text-slate-700 dark:text-slate-300">
        <AnnotatorNotRun states={states} annotator={view.annotator} unit="cluster" fallback={null} />
      </p>
    );
  }
  if (view.state === 'none') return null;
  return (
    <ul className="flex flex-wrap gap-1.5 list-none">
      {view.values.map((value) => (
        <li
          key={value}
          className="px-2 py-0.5 rounded-md border border-slate-300 dark:border-slate-600 bg-slate-50 dark:bg-dark-950 font-mono text-caption text-slate-800 dark:text-slate-200 [overflow-wrap:anywhere]"
        >
          {value}
        </li>
      ))}
    </ul>
  );
};

/**
 * BGC Annotate's analogue of the cluster (T480, drawn since T524; the field is `mibig_analogue`, and since T598 the reference may be a FunBGCs entry): the reference that may name it with its source and release (MIBiG 5.0rc1 is
 * a pre-release; FunBGCs' is its pinned snapshot), the other references that qualify, or why there is none. Similarity of gene content: never an identification, never a novelty claim.
 */
export const MibigAnalogueBlock: React.FC<{ view: MibigAnalogueView }> = ({ view }) => (
  <div data-testid="mibig-analogue-block" data-state={view.state} className="space-y-1.5 text-xs text-slate-800 dark:text-slate-200 [overflow-wrap:anywhere]">
    <p>{view.note}</p>
    {view.state === 'chosen' && view.alternatives.length > 0 && (
      <ul className="space-y-1 list-none">
        {view.alternatives.map((alternative) => (
          <li key={`${alternative.source}-${alternative.accession}`} className="text-slate-700 dark:text-slate-300">
            Also qualifies: {alternative.words}
          </li>
        ))}
      </ul>
    )}
  </div>
);

/**
 * BGC Annotate's curated match of the cluster (T600: S1 `same_cluster` to S4 `weak`, the consolidated record of each locus with both databases' accounts): the label and what it may claim,
 * the entries, each database's own label, taxon relation, coverage, backbone, missing genes with their roles and the gene order, and the notes that change no label. A cluster that was not
 * searched says why and never "no match"; one searched with no record is not a claim of novelty. Similarity to a curated reference, never an identification. The curated-chemistry panel (T606) is drawn on the Chemical Structure tab and reuses this block.
 */
const SourceAccount: React.FC<{ source: CuratedSourceView }> = ({ source }) => (
  <li data-testid="curated-match-source" data-source={source.source} data-label={source.label} className="space-y-0.5 rounded-lg border border-slate-300 dark:border-slate-600 p-2">
    <p className="font-semibold text-slate-800 dark:text-slate-100">
      {source.accession} · {source.databaseWords}: {source.label} {source.labelWord.toLowerCase()}
      {source.decides ? '' : ' (does not decide)'}
    </p>
    {source.entryLabel !== null && <p>{source.entryLabel}</p>}
    {!source.decides && source.notDecidingReason !== null && <p>{source.notDecidingReason}</p>}
    <p>Organism: {source.taxonWords}.</p>
    <p>{source.matchWords}.</p>
    <p>Backbone: {source.backboneWords}.</p>
    {source.missingWords !== null && (
      <p>
        Missing reference genes: {source.missingWords}
        {source.missing.length > 0 && (
          <>
            {' '}
            (<span className="font-mono">{source.missing.slice(0, 6).map((gene) => `${gene.name ?? gene.reference} [${gene.role}]`).join('; ')}</span>
            {source.missing.length > 6 ? `; ${source.missing.length - 6} more` : ''})
          </>
        )}
        .
      </p>
    )}
    <p>Order: {source.orderWords}.</p>
    {source.whyNotBetter.length > 0 && <p>Why not a better label: {source.whyNotBetter.join('; ')}.</p>}
    {source.supercluster !== null && <p>{source.supercluster}.</p>}
  </li>
);

export const CuratedMatchBlock: React.FC<{ view: CuratedMatchView }> = ({ view }) => (
  <div data-testid="curated-match-block" data-state={view.state} className="space-y-1.5 text-xs text-slate-800 dark:text-slate-200 [overflow-wrap:anywhere]">
    <p>{view.note}</p>
    {view.state === 'matched' && (
      <>
        <p data-testid="curated-match-label" data-label={view.label} className="font-semibold">
          {view.label} {view.labelWord} · {view.best.recordId}
          {view.best.compounds.length > 0 ? ` · ${view.best.compounds.map((c) => c.name).join(', ')}` : ''}
        </p>
        {view.best.flags.length > 0 && (
          <ul className="list-disc pl-5 space-y-0.5 text-slate-700 dark:text-slate-300">
            {view.best.flags.map((flag) => (
              <li key={flag.id}>{flag.words}</li>
            ))}
          </ul>
        )}
        <ul className="space-y-1.5 list-none">
          {view.best.sources.map((source) => (
            <SourceAccount key={`${source.source}-${source.accession}`} source={source} />
          ))}
        </ul>
        {view.others.length > 0 && (
          <p className="text-slate-700 dark:text-slate-300">
            Other loci: {view.others.map((other) => `${other.recordId} (${other.label})`).join(', ')}
            {view.weakNotListed > 0 ? `; ${view.weakNotListed} weak ${view.weakNotListed === 1 ? 'match' : 'matches'} not listed` : ''}.
          </p>
        )}
      </>
    )}
  </div>
);

/**
 * The card of the BGC Annotate tab (T281, T629: data first, board decision 73): the cluster's genes per role and per evidence level (each a chip or a badge and a
 * count: no meaning, no legend), the tailoring genes by protein class, the integrity and unknown shares, the TF and TC families, a curated match or analogue when
 * the summary records one, and the annotators that ran. A value the cluster has none of is not drawn: there is no "none" line, no "not run" line and no sentence
 * about how the summary was decided (a failed annotator is the one short line the panel draws above the card).
 */
export const BgcAnnotationCard: React.FC<{ summary: BgcSummaryView; resistanceSurfaced: boolean }> = ({ summary, resistanceSurfaced }) => {
  const integrity = summary.integrity;
  const showIntegrity = integrity.state === 'fraction';
  const showUnknown = summary.unknown !== null;
  const tfShown = summary.tfFamilies.state === 'values';
  const tcShown = summary.tcFamilies.state === 'values';
  const curated = summary.curatedMatch.state === 'matched';
  const analogue = summary.mibigAnalogue.state === 'chosen';
  return (
    <section
      aria-labelledby="bgc-annotation-heading"
      data-testid="bgc-annotation-card"
      className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white/95 dark:bg-dark-900/90 shadow-sm p-4 sm:p-6 space-y-5"
    >
      <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
        <ClipboardList className="w-4 h-4 shrink-0 text-cyan-700 dark:text-cyan-400" aria-hidden="true" />
        <h4 id="bgc-annotation-heading" className="text-sm font-bold text-slate-800 dark:text-slate-100">
          Genes of this cluster
        </h4>
        <span className="px-2 py-0.5 rounded-full text-caption font-semibold bg-slate-100 dark:bg-dark-800 text-slate-700 dark:text-slate-300 border border-slate-300 dark:border-slate-600">
          {summary.genes} {summary.genes === 1 ? 'gene' : 'genes'}
        </span>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 gap-5">
        {summary.genes > 0 && (
          <>
            <div className="space-y-2" data-testid="bgc-annotation-roles">
              <Heading>Genes per role</Heading>
              <ul className="flex flex-wrap gap-x-4 gap-y-1.5 list-none">
                {summary.roles.map((role) => (
                  <li key={role.key} className="flex items-center gap-1.5">
                    <AnnotationRoleChip role={role.key} />
                    <span className="font-mono text-xs font-semibold text-slate-900 dark:text-slate-100">{role.count}</span>
                  </li>
                ))}
              </ul>
            </div>

            <div className="space-y-2" data-testid="bgc-annotation-levels">
              <Heading>Genes per evidence level</Heading>
              <ul className="flex flex-wrap gap-x-4 gap-y-1.5 list-none">
                {summary.levels.map((level) => (
                  <li key={level.key} className="flex items-center gap-1.5">
                    <EvidenceLevelBadge level={level.key} />
                    <span className="font-mono text-xs font-semibold text-slate-900 dark:text-slate-100">{level.count}</span>
                  </li>
                ))}
              </ul>
            </div>

            {summary.tailoring.length > 0 && (
              <div className="space-y-2" data-testid="bgc-annotation-tailoring">
                <Heading>Tailoring genes by protein class</Heading>
                <ul className="space-y-1 list-none">
                  {summary.tailoring.map((entry) => (
                    <li key={entry.classId} className="text-xs text-slate-800 dark:text-slate-200 [overflow-wrap:anywhere]">
                      <span className="font-mono font-semibold">{entry.count}</span> {entry.word}
                    </li>
                  ))}
                </ul>
              </div>
            )}
          </>
        )}

        {(showIntegrity || showUnknown) && (
          <div className="space-y-3">
            {integrity.state === 'fraction' && (
              <div className="space-y-1.5" data-testid="bgc-annotation-integrity">
                <Heading>Catalytic integrity</Heading>
                <p className="text-xs text-slate-800 dark:text-slate-200">
                  {integrity.parts
                    ? `${integrity.parts.competent} of ${integrity.parts.assessed} assessed genes competent (${percent(integrity.fraction)})`
                    : `${percent(integrity.fraction)} of the assessed genes competent`}
                </p>
              </div>
            )}
            {summary.unknown !== null && (
              <div className="space-y-1.5" data-testid="bgc-annotation-unknown">
                <Heading>Genes of unknown role</Heading>
                <p className="text-xs text-slate-800 dark:text-slate-200">{unknownWords(summary.unknown)}</p>
              </div>
            )}
          </div>
        )}

        {tfShown && (
          <div className="space-y-2" data-testid="bgc-annotation-tf">
            <Heading>Transcription-factor families</Heading>
            <FamilyValues view={summary.tfFamilies} />
          </div>
        )}

        {tcShown && (
          <div className="space-y-2" data-testid="bgc-annotation-tc">
            <Heading>Transporter families (TCDB)</Heading>
            <FamilyValues view={summary.tcFamilies} />
          </div>
        )}
      </div>

      {curated && (
        <div className="space-y-1.5" data-testid="bgc-annotation-curated-match">
          <Heading>Curated match (MIBiG and FunBGCs)</Heading>
          <CuratedMatchBlock view={summary.curatedMatch} />
        </div>
      )}

      {analogue && (
        <div className="space-y-1.5" data-testid="bgc-annotation-mibig-analogue">
          <Heading>Curated analogue (MIBiG and FunBGCs)</Heading>
          <MibigAnalogueBlock view={summary.mibigAnalogue} />
        </div>
      )}

      <StarshipPositionLine view={summary.starshipCargo} />

      <ResistanceCandidatesSection view={summary.resistanceBlock} surfaced={resistanceSurfaced} />

      {summary.annotatorsRun.length > 0 && (
        <div className="space-y-1.5" data-testid="bgc-annotation-annotators">
          <Heading>Annotators</Heading>
          <p className="text-xs text-slate-800 dark:text-slate-200 [overflow-wrap:anywhere]">
            Ran on this cluster: <span className="font-mono">{summary.annotatorsRun.join(', ')}</span>
          </p>
        </div>
      )}
    </section>
  );
};
