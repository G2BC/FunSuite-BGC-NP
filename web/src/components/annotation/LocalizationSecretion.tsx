import React from 'react';
import {
  GPI_PROXY_NEVER_MEASURED,
  GPI_PROXY_OPTIMISM_NOTE,
  GPI_PROXY_RULE_WORDS,
  SECRETION_RECORD_NO_PROXY,
  LOCALIZATION_FAST_MODEL_NOTE,
  LOCALIZATION_PLASTID_NOTE,
  SECRETION_APART_NOTE,
  SECRETION_HINT_NOTE,
  annotatorNotRun,
  annotatorToolNotRun,
  geneLocalization,
  geneSecretion,
  partialRuleWords,
  type AnnotateStatesView,
  type GeneSummaryView,
  type SecretionRecordView,
  type SecretionView,
} from '../../utils/annotationRecord';
import { SecretionChip } from './AnnotationBadges';
import { AnnotatorNotRun } from './AnnotatorStates';

/**
 * Where a protein goes, as far as it is known (T505, spec §14.10): the localization call with its top label, its label set and the share of the
 * protein DeepLoc's Fast model read, and the classical-secretion class with its reasons and the GPI proxy's calibration. Every value is read by
 * `utils/annotationRecord.ts` (`geneLocalization`, `geneSecretion`, `secretionRecord`); the words are the producer's. A report written before the
 * values says "Not recorded" with its vocabulary version, a gene SignalP did not run on says the state the run recorded, and nothing is drawn empty (T432).
 */

const MUTED = 'text-slate-600 dark:text-slate-400';
const BODY = 'text-slate-700 dark:text-slate-300';
const WARN = 'font-semibold text-amber-900 dark:text-amber-200';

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

/**
 * The secretion cell of the gene table: the class as a chip and its reasons under it; a gene SignalP did not run on says the state the run recorded
 * for SignalP (T432), a gene the localization annotator did not search the annotator's.
 */
export const SecretionCell: React.FC<{ gene: GeneSummaryView; states: AnnotateStatesView; record: SecretionRecordView }> = ({ gene, states, record }) => {
  const view = geneSecretion(gene, states, record);
  if (view.state === 'not_recorded') return <span className={BODY}>Not recorded</span>;
  if (view.state === 'not_run') return <SecretionNotRun view={view} states={states} />;
  const { secretion } = view;
  return (
    <>
      <SecretionChip klass={secretion.klass} word={secretion.word} meaning={secretion.meaning} />
      {secretion.reasons.length > 0 && (
        <ul aria-label={`Why ${secretion.word}`} className={`mt-1 space-y-0.5 list-none text-caption ${BODY}`}>
          {secretion.reasons.map((reason) => (
            <li key={reason.reason} data-reason={reason.reason} className="[overflow-wrap:anywhere]">
              {reason.words}
            </li>
          ))}
        </ul>
      )}
    </>
  );
};

/** A gene with no class: SignalP (or the localization annotator) did not run on it, in the state the run recorded. */
const SecretionNotRun: React.FC<{ view: Extract<SecretionView, { state: 'not_run' }>; states: AnnotateStatesView; detail?: boolean }> = ({ view, states, detail = false }) => {
  const tool = view.tool === null ? null : annotatorToolNotRun(states, view.annotator, view.tool);
  if (view.tool !== null && tool !== null) {
    return (
      <span data-testid="secretion-not-run" data-state={tool.status} className={BODY}>
        <span className={`font-semibold ${tool.status === 'failed' ? 'text-rose-800 dark:text-rose-300' : 'text-slate-900 dark:text-slate-100'}`}>{tool.word}</span>
        {': '}
        <span className="font-mono">{tool.tool}</span>
        {detail && tool.reason !== null && <span className="block text-caption [overflow-wrap:anywhere]">{tool.reason}</span>}
      </span>
    );
  }
  if (view.tool === null && annotatorNotRun(states, view.annotator).state === 'recorded') {
    return <AnnotatorNotRun states={states} annotator={view.annotator} unit="gene" detail={detail} fallback={<span className={BODY}>Not run</span>} />;
  }
  return (
    <span data-testid="secretion-not-run" className={BODY}>
      Not run: <span className="font-mono">{view.tool ?? view.annotator}</span> {view.tool === null ? 'did not search this gene.' : 'did not run on this gene (it needs its licensed copy).'}
    </span>
  );
};

const Line: React.FC<{ label: string; testId?: string; children: React.ReactNode }> = ({ label, testId, children }) => (
  <span data-testid={testId} className="block">
    <span className={MUTED}>{label}: </span>
    {children}
  </span>
);

/**
 * The localization call of a gene in full (the gene panel and the evidence drawer): the label of the highest probability, the called labels
 * and their alphabetical set when there are several, the share of the protein DeepLoc's Fast model read and the partial-sequence flag. A report
 * written before the values prints the call as it was and says "Not recorded".
 */
export const LocalizationDetail: React.FC<{ gene: GeneSummaryView; states: AnnotateStatesView; record: SecretionRecordView }> = ({ gene, states, record }) => {
  const view = geneLocalization(gene, states);
  if (view === null || gene.localization.state !== 'value') return null;
  if (view.state === 'not_recorded') {
    return (
      <span className="block space-y-0.5">
        <span data-testid="localization-detail-value" className="block">
          {gene.localization.value}
        </span>
        <span data-testid="localization-not-recorded" className={`block text-caption ${BODY}`}>
          {view.note}
        </span>
      </span>
    );
  }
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
        <>
          <Line label="Called labels, most probable first" testId="localization-detail-order">
            {detail.value}
          </Line>
          <Line label="Label set, alphabetical" testId="localization-detail-set">
            {detail.set}
          </Line>
        </>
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
      {detail.partial && (
        <span data-testid="localization-partial-note" className={`block text-caption ${BODY}`}>
          {LOCALIZATION_FAST_MODEL_NOTE}
          {partialRuleWords(record) !== null ? ` ${partialRuleWords(record)}` : ''}
        </span>
      )}
    </span>
  );
};

/**
 * The classical-secretion class of a gene in full: the class and its meaning, the reasons, DeepLoc's Extracellular reported apart, the GPI proxy's
 * reading and, where the dataset carries the run's record, the proxy's calibration and the run's own sentences on its use.
 */
export const SecretionDetail: React.FC<{ gene: GeneSummaryView; states: AnnotateStatesView; record: SecretionRecordView }> = ({ gene, states, record }) => {
  const view = geneSecretion(gene, states, record);
  if (view.state === 'not_recorded') {
    return (
      <span data-testid="secretion-not-recorded" className={`block text-caption ${BODY}`}>
        {view.note}
      </span>
    );
  }
  if (view.state === 'not_run') {
    return (
      <span className="block space-y-0.5">
        <SecretionNotRun view={view} states={states} detail />
      </span>
    );
  }
  const { secretion } = view;
  return (
    <span data-testid="secretion-detail" className="block space-y-1">
      <span className="block">
        <SecretionChip klass={secretion.klass} word={secretion.word} />
      </span>
      {secretion.meaning !== null && (
        <span data-testid="secretion-meaning" className={`block text-caption ${MUTED}`}>
          {secretion.meaning}
        </span>
      )}
      {secretion.reasons.length > 0 && (
        <ul aria-label={`Why ${secretion.word}`} className={`list-none space-y-0.5 text-xs ${BODY}`}>
          {secretion.reasons.map((reason) => (
            <li key={reason.reason} data-reason={reason.reason} className="[overflow-wrap:anywhere]">
              <span className="font-mono text-caption">{reason.reason}</span>: {reason.words}
            </li>
          ))}
        </ul>
      )}
      {secretion.reportedApart && <span className={`block text-caption ${BODY}`}>{SECRETION_APART_NOTE}</span>}
      {secretion.gpiProxy !== null && (
        <span data-testid="secretion-gpi-proxy" className="block text-xs">
          <span className={MUTED}>GPI proxy: </span>
          <span className="font-semibold">{secretion.gpiProxy}</span>
          <GpiProxyRecord record={record} />
        </span>
      )}
      <span className={`block text-caption ${MUTED}`}>{SECRETION_HINT_NOTE}</span>
    </span>
  );
};

const DISCLOSURE =
  'cursor-pointer rounded text-cyan-700 dark:text-cyan-300 underline focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:outline-none';

/**
 * The run's record of the proxy: the sentences the run wrote on its use, each as recorded, and, behind a disclosure, how it was measured: its
 * rule, calibration, minimum PPV and the caution that the PPV is optimistic. A proxy the report never measured says so.
 */
const GpiProxyRecord: React.FC<{ record: SecretionRecordView }> = ({ record }) => {
  if (record.state !== 'recorded') return <span className={`block text-caption ${MUTED}`}>{record.note}</span>;
  const { proxy } = record;
  if (proxy === null) return <span className={`block text-caption ${MUTED}`}>{SECRETION_RECORD_NO_PROXY}</span>;
  return (
    <span data-testid="gpi-proxy-record" className="block space-y-0.5">
      {proxy.calibration === null && <span className={`block text-caption ${BODY}`}>{GPI_PROXY_NEVER_MEASURED}</span>}
      {proxy.usability.map((entry) => (
        <span key={entry.sentence} className={`block text-caption ${BODY} [overflow-wrap:anywhere]`}>
          The run recorded: {entry.sentence} ({entry.genes} {entry.genes === 1 ? 'gene' : 'genes'}).
        </span>
      ))}
      <details className="text-caption">
        <summary className={`${DISCLOSURE} min-h-6 w-fit py-0.5`}>How the GPI proxy was measured</summary>
        <span className={`block space-y-0.5 pt-1 ${BODY}`}>
          <span className="block">The proxy is {GPI_PROXY_RULE_WORDS}.</span>
          {proxy.calibration !== null && (
            <>
              <span className="block">
                Measured: {proxy.calibration.words}
                {proxy.minimumPpv !== null ? `; the minimum PPV to be used is ${proxy.minimumPpv.toFixed(2)}` : ''}.
              </span>
              <span className={`block ${MUTED}`}>{GPI_PROXY_OPTIMISM_NOTE}</span>
            </>
          )}
        </span>
      </details>
    </span>
  );
};

/**
 * The two blocks side by side for the gene panel of the Genes tab (T505): where the protein goes, and its classical-secretion class. The localization
 * block names the state the run recorded for a gene the annotator did not search (T432) and says "None recorded" for one it searched and got no call for.
 */
export const GeneLocalizationSecretion: React.FC<{ gene: GeneSummaryView; states: AnnotateStatesView; record: SecretionRecordView }> = ({ gene, states, record }) => (
  <dl data-testid="gene-panel-localization" className="grid grid-cols-1 sm:grid-cols-2 gap-x-6 gap-y-3">
    <div className="space-y-1">
      <dt className="text-caption font-bold uppercase tracking-wider text-slate-600 dark:text-slate-400">Localization</dt>
      <dd className="text-xs text-slate-800 dark:text-slate-200 [overflow-wrap:anywhere]">
        {gene.localization.state === 'value' ? (
          <LocalizationDetail gene={gene} states={states} record={record} />
        ) : gene.localization.state === 'none' ? (
          <span className={BODY}>None recorded</span>
        ) : (
          <AnnotatorNotRun states={states} annotator={gene.localization.annotator} unit="gene" detail fallback={<span className={BODY}>Not run</span>} />
        )}
      </dd>
    </div>
    <div className="space-y-1">
      <dt className="text-caption font-bold uppercase tracking-wider text-slate-600 dark:text-slate-400">Classical secretion</dt>
      <dd className="text-xs text-slate-800 dark:text-slate-200 [overflow-wrap:anywhere]">
        <SecretionDetail gene={gene} states={states} record={record} />
      </dd>
    </div>
  </dl>
);
