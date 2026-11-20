import React from 'react';
import { ClipboardList } from 'lucide-react';
import {
  annotatorNotRun,
  OWN_STRAIN_BASIS_WORDS,
  SUPERCLUSTER_KIND_WORDS,
  type AnnotateStatesView,
  type AnnotatorListView,
  type BgcSummaryView,
  type CuratedMatchView,
  type MibigAnalogueView,
} from '../../utils/annotationRecord';
import { AnnotationRoleChip, EvidenceLevelBadge } from './AnnotationBadges';
import { AnnotatorNotRun } from './AnnotatorStates';
import { KnownClusterChip } from '../common/KnownClusterCell';
import { RuleLink } from '../common/RuleLink';
import { KNOWN_CLUSTER_WORDS } from '../../utils/knownCluster';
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
 * The integrity-check fraction (both kinds) in words: not run, none assessed, or the fraction with its parts. Shared with the step page (T351). An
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
          ? `${integrity.parts.competent} of ${integrity.parts.assessed} (${percent(integrity.fraction)})`
          : percent(integrity.fraction)}
    </>
  );
};

/** The share of genes of unknown role in words. Shared with the step page (T351). */
export const unknownWords = (unknown: BgcSummaryView['unknown']): string | null =>
  unknown === null ? null : `${unknown.unknown} of ${unknown.genes} (${percent(unknown.fraction)})`;

/** A block's heading; `rule` is the rule it rests on, a `RuleLink` element (T772b: a rule is a link to the rules page, never a sentence). */
const Heading: React.FC<{ children: React.ReactNode; rule?: React.ReactNode }> = ({ children, rule }) => (
  <div className="flex flex-wrap items-baseline gap-x-2 gap-y-0.5 text-caption">
    <h5 className="font-bold uppercase tracking-wider text-slate-600 dark:text-slate-400">{children}</h5>
    {rule}
  </div>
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
 * BGC Annotate's analogue of the cluster (T480, drawn since T524; the field is `mibig_analogue`, and since T598 the reference may be a FunBGCs entry): the one reference that may name
 * it, as one line (name, accession, how much of its gene set matches one-to-one, its source and release; MIBiG 5.0rc1 is a pre-release, FunBGCs' is its pinned snapshot). T769 (board
 * review of 2026-11-08): the other references that qualify, the sentence that this is similarity and the notes of the rule are not drawn (the rules document holds them, rule BA-31).
 */
export const MibigAnalogueBlock: React.FC<{ view: MibigAnalogueView }> = ({ view }) =>
  view.state !== 'chosen' ? null : (
    <p data-testid="mibig-analogue-block" data-state={view.state} className="text-xs text-slate-800 dark:text-slate-200 [overflow-wrap:anywhere]">
      {view.analogue.words}
    </p>
  );

/**
 * BGC Annotate's curated match of the cluster (T600: S1 `same_cluster` to S4 `weak`, the consolidated record of each locus with both databases' accounts): the label, the entries that
 * give it with their database release and the compounds, in three short lines. T769 (board review of 2026-11-08): each database's account (organism, matched genes, backbone, missing
 * genes, gene order), the notes that change no label and the sentence that a label is similarity are not drawn on this tab: the synteny tab holds the reference gene by gene and the rules
 * document the label (rules BA-31 to BA-37). A cluster that was not searched or has no record draws nothing here (the Explorer's facets and the dashboard say it).
 */
export const CuratedMatchBlock: React.FC<{ view: CuratedMatchView }> = ({ view }) => {
  if (view.state !== 'matched') return null;
  const { best } = view;
  return (
    <div data-testid="curated-match-block" data-state={view.state} className="space-y-0.5 text-xs text-slate-800 dark:text-slate-200 [overflow-wrap:anywhere]">
      {/* T772b: each rule the line rests on is a link beside the fact it governs: the status follows the label (BA-35), the own-strain basis (BA-32), a supercluster source (BA-33), the one record of the locus (BA-34) */}
      <p data-testid="curated-match-label" data-label={view.label} className="flex flex-wrap items-center gap-x-2 gap-y-1 font-semibold">
        <span>
          {view.label} {view.labelWord}
        </span>
        {best.labelBasis === 'own_strain_near_identical' && (
          <span data-testid="curated-match-own-strain" className="font-normal">
            {OWN_STRAIN_BASIS_WORDS} <RuleLink id="BA-32" />
          </span>
        )}
        {view.knownCluster !== null && (
          <>
            <KnownClusterChip view={{ status: view.knownCluster, word: KNOWN_CLUSTER_WORDS[view.knownCluster], wording: `${KNOWN_CLUSTER_WORDS[view.knownCluster]}: ${view.label} ${view.labelWord}` }} />
            <RuleLink id="BA-35" />
          </>
        )}
      </p>
      <div className="flex flex-wrap items-baseline gap-x-2 gap-y-0.5" data-testid="curated-match-entries">
        <ul className="min-w-0 list-none space-y-0.5" data-testid="curated-match-sources">
          {best.sources.map((source) => (
            <li key={`${source.source}-${source.accession}`} data-testid="curated-match-source" data-source={source.source} data-label={source.label}>
              <span className="font-mono">{source.accession}</span> · {source.databaseWords}
              {source.label !== view.label ? `, ${source.label} ${source.labelWord.toLowerCase()}` : ''}
              {source.decides ? '' : ' (does not decide)'}
              {source.superclusterKind !== null && (
                <span data-testid="curated-match-supercluster" data-kind={source.superclusterKind}>
                  {' · '}
                  {SUPERCLUSTER_KIND_WORDS[source.superclusterKind]} <RuleLink id="BA-33" />
                </span>
              )}
            </li>
          ))}
        </ul>
        <RuleLink id="BA-34" />
      </div>
      {best.compounds.length > 0 && <p data-testid="curated-match-compounds">{best.compounds.map((compound) => compound.name).join(', ')}</p>}
      {view.others.length > 0 && (
        <p className="text-slate-700 dark:text-slate-300" data-testid="curated-match-others">
          Other loci: {view.others.map((other) => `${other.recordId} (${other.label})`).join(', ')}
          {view.weakNotListed > 0 ? `; ${view.weakNotListed} weak ${view.weakNotListed === 1 ? 'match' : 'matches'} not listed` : ''}
        </p>
      )}
    </div>
  );
};

/**
 * The card of the BGC Annotate tab (T281, T629: data first, board decision 73; T769, board review of 2026-11-08: less text): the cluster's genes per role and per evidence level
 * (each a chip or a badge and a count; a level no gene has is not drawn, as a role none has is not), the tailoring genes by protein class, the integrity check, the TF and TC
 * families, the curated match as three short lines or, when the cluster has none, the one analogue as one line. No sentence repeats a count the chips give (the share of genes of
 * unknown role), none lists the annotators that ran, and none explains a rule (the rules document holds them). A failed annotator is the one short line the panel draws above the card.
 */
export const BgcAnnotationCard: React.FC<{ summary: BgcSummaryView; resistanceSurfaced: boolean }> = ({ summary, resistanceSurfaced }) => {
  const integrity = summary.integrity;
  const showIntegrity = integrity.state === 'fraction';
  const tfShown = summary.tfFamilies.state === 'values';
  const tcShown = summary.tcFamilies.state === 'values';
  const curated = summary.curatedMatch.state === 'matched';
  const analogue = !curated && summary.mibigAnalogue.state === 'chosen';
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
              <Heading rule={<RuleLink id="BA-11" />}>Genes per role</Heading>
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
              <Heading rule={<RuleLink id="BA-5" />}>Genes per evidence level</Heading>
              <ul className="flex flex-wrap gap-x-4 gap-y-1.5 list-none">
                {summary.levels.filter((level) => level.count > 0).map((level) => (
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

        {showIntegrity && (
          <div className="space-y-1.5" data-testid="bgc-annotation-integrity">
            <Heading rule={<RuleLink id="BA-9" />}>Integrity check</Heading>
            <p className="text-xs text-slate-800 dark:text-slate-200">
              {integrity.parts
                ? `${integrity.parts.competent} of ${integrity.parts.assessed} assessed genes competent (${percent(integrity.fraction)})`
                : `${percent(integrity.fraction)} of the assessed genes competent`}
            </p>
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
          <Heading rule={<RuleLink id="BA-31" />}>Curated match</Heading>
          <CuratedMatchBlock view={summary.curatedMatch} />
        </div>
      )}

      {analogue && (
        <div className="space-y-1.5" data-testid="bgc-annotation-mibig-analogue">
          <Heading rule={<RuleLink id="BA-31" />}>Curated analogue</Heading>
          <MibigAnalogueBlock view={summary.mibigAnalogue} />
        </div>
      )}

      <StarshipPositionLine view={summary.starshipCargo} />

      <ResistanceCandidatesSection view={summary.resistanceBlock} surfaced={resistanceSurfaced} />
    </section>
  );
};
