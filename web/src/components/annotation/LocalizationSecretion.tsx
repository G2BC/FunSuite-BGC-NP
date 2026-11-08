import React from 'react';
import {
  LOCALIZATION_PLASTID_NOTE,
  geneLocalization,
  type AnnotateStatesView,
  type GeneSummaryView,
  type SecretionValueView,
} from '../../utils/annotationRecord';
import { SecretionChip } from './AnnotationBadges';

/**
 * Where a protein goes, as far as it is known (T505, spec §14.10): the localization call with its top label, its label set and the share of the
 * protein DeepLoc's Fast model read, and the classical-secretion class with its reasons. Every value is read by `utils/annotationRecord.ts`
 * (`geneLocalization`, `geneSecretion`); the words are the producer's. T769 (board review of 2026-11-08): only a value is drawn: no "Not recorded" and no state of a tool that
 * did not run (a failed annotator is the panel's one line), no meaning of the class, no note on the Fast model, the GPI proxy's calibration or the rule that the class is a hint
 * (the rules document holds them, rule BA-25).
 */

const MUTED = 'text-slate-600 dark:text-slate-400';
const BODY = 'text-slate-700 dark:text-slate-300';
const WARN = 'font-semibold text-amber-900 dark:text-amber-200';
// T629: the gene table's cell is `LocalizationCell` plus the class chip (`GeneRoleTable`); the secretion class's reasons, the proxy's reading and the gene panel's two blocks are the drawer's

/** The localization cell of the gene table: the top label, the label set behind it and, for a call from under half of the protein, the share in words. */
export const LocalizationCell: React.FC<{ gene: GeneSummaryView; states: AnnotateStatesView }> = ({ gene, states }) => {
  const view = geneLocalization(gene, states);
  if (view === null || gene.localization.state !== 'value') return null;
  if (view.state === 'not_recorded') return <>{gene.localization.value}</>;
  const { detail } = view;
  return (
    <>
      <span data-testid="localization-top" className="block">
        {detail.top ?? detail.value}
      </span>
      {detail.labels.length > 1 && (
        <span data-testid="localization-set" className={`block text-caption ${MUTED}`}>
          Called: {detail.set}
        </span>
      )}
      {detail.plastidOnly && <span className={`block text-caption ${BODY}`}>{LOCALIZATION_PLASTID_NOTE}</span>}
      {detail.partialWords !== null && (
        <span data-testid="localization-partial" className={`block text-caption ${WARN}`}>
          {detail.partialWords}
        </span>
      )}
    </>
  );
};

const Line: React.FC<{ label: string; testId?: string; children: React.ReactNode }> = ({ label, testId, children }) => (
  <span data-testid={testId} className="block">
    <span className={MUTED}>{label}: </span>
    {children}
  </span>
);

/**
 * The localization call of a gene in full (the evidence drawer): the label of the highest probability, the called labels when there are several and the share of the
 * protein DeepLoc's Fast model read with the partial-sequence flag. A report written before the values draws nothing here (the table's cell prints the call as it was).
 */
export const LocalizationDetail: React.FC<{ gene: GeneSummaryView; states: AnnotateStatesView }> = ({ gene, states }) => {
  const view = geneLocalization(gene, states);
  if (view === null || gene.localization.state !== 'value' || view.state === 'not_recorded') return null;
  const { detail } = view;
  return (
    <span data-testid="localization-detail" className="block space-y-0.5">
      {detail.top !== null ? (
        <Line label="Top label" testId="localization-detail-top">
          <span className="font-semibold">{detail.top}</span>
        </Line>
      ) : (
        <span data-testid="localization-detail-value" className="block">
          {detail.value}
        </span>
      )}
      {detail.labels.length > 1 && (
        <Line label="Called" testId="localization-detail-set">
          {detail.set}
        </Line>
      )}
      {detail.plastidOnly && <span className={`block text-caption ${BODY}`}>{LOCALIZATION_PLASTID_NOTE}</span>}
      {detail.shareWords !== null && (
        <Line label="Read by DeepLoc" testId="localization-detail-share">
          {detail.shareWords}
          {detail.partial ? (
            <>
              {' '}
              <span className={WARN}>Partial sequence</span>
            </>
          ) : null}
        </Line>
      )}
    </span>
  );
};

/** The classical-secretion class of a gene in full: the class, its reasons and the GPI proxy's reading. */
export const SecretionDetail: React.FC<{ secretion: SecretionValueView }> = ({ secretion }) => (
  <span data-testid="secretion-detail" className="block space-y-1">
    <span className="block">
      <SecretionChip klass={secretion.klass} word={secretion.word} />
    </span>
    {secretion.reasons.length > 0 && (
      <ul aria-label={`Why ${secretion.word}`} className={`list-none space-y-0.5 text-xs ${BODY}`}>
        {secretion.reasons.map((reason) => (
          <li key={reason.reason} data-reason={reason.reason} className="[overflow-wrap:anywhere]">
            <span className="font-mono text-caption">{reason.reason}</span>: {reason.words}
          </li>
        ))}
      </ul>
    )}
    {secretion.gpiProxy !== null && (
      <span data-testid="secretion-gpi-proxy" className="block text-xs">
        <span className={MUTED}>GPI proxy: </span>
        <span className="font-semibold">{secretion.gpiProxy}</span>
      </span>
    )}
  </span>
);
