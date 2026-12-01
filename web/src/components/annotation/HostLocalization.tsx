import React, { useId } from 'react';
import {
  GENE_EVIDENCE_NOT_FOUND,
  HOST_LOCALIZATION_HEADING,
  type BgcHostLocalizationView,
  type GeneEvidenceView,
  type GeneHostLocalizationView,
  type HostLocalizationCallView,
} from '../../utils/annotationRecord';
import { EvidenceRowsTable } from './EvidenceRowsTable';
import { RowsStateNote } from './RowsStateNote';

/**
 * Where a secreted protein of a gene, and of a cluster, would go once it is INSIDE A PLANT CELL (T831, the LOCALIZER annotator `host_localization`; board decision 73 stands for this panel: the
 * page shows the data, and the long sentence that says what the prediction is NOT is the heading's tooltip and the About page, never a paragraph here). Every word is the helper's
 * (`utils/annotationRecord.ts`: `geneHostLocalization`, `bgcHostLocalization`, `HOST_COMPARTMENT_WORDS`), which is the one reader of the records.
 *
 * **It is not the fungal cell's localization** (`LocalizationSecretion.tsx` draws that, from `localization_top` / `localization_set` / `secretion_class`): fungi have no chloroplast, so every
 * label here names the compartment as the PLANT's and the column is headed "In the plant cell". A call sets no role and no level, and nothing here colours a gene by it.
 *
 * The three states of the data are told apart: a call is a result (the cell and the drawer), an assessed gene with no call is a result too (the drawer's words), a gene LOCALIZER was not asked
 * about says so with the producer's reason, and a gene whose summary carries no block draws nothing at all (never "none").
 */

const MUTED = 'text-slate-600 dark:text-slate-400';
const BODY = 'text-slate-700 dark:text-slate-300';
const CHIP = 'inline-block max-w-full px-2 py-0.5 rounded-md border text-caption font-semibold [overflow-wrap:anywhere]';

/**
 * The tone of each compartment of the plant cell, in both themes; the words carry the meaning and the tone is only a second cue. A compartment this build does not know keeps the neutral
 * outline (the helper prints its recorded name).
 */
const COMPARTMENT_TONES: Readonly<Record<string, string>> = {
  chloroplast: 'border-emerald-700 dark:border-emerald-500 bg-emerald-50 dark:bg-emerald-950/40 text-emerald-900 dark:text-emerald-200',
  mitochondrion: 'border-amber-700 dark:border-amber-500 bg-amber-50 dark:bg-amber-950/40 text-amber-900 dark:text-amber-200',
  nucleus: 'border-indigo-700 dark:border-indigo-500 bg-indigo-50 dark:bg-indigo-950/40 text-indigo-900 dark:text-indigo-200',
};
const NEUTRAL_TONE = 'border-slate-500 dark:border-slate-400 bg-slate-50 dark:bg-dark-950 text-slate-700 dark:text-slate-300';

/** One compartment of the plant cell as a chip: its words name the plant's compartment, never the fungus's. */
export const HostCompartmentChip: React.FC<{ compartment: string; children: React.ReactNode }> = ({ compartment, children }) => (
  <span data-testid="host-localization-chip" data-compartment={compartment} className={`${CHIP} ${COMPARTMENT_TONES[compartment] ?? NEUTRAL_TONE}`}>
    {children}
  </span>
);

/** The numbers of one call under its chip: the probability as recorded (a nucleus call has none and nothing is written), the window in the protein and, in the drawer, LOCALIZER's own window. */
const CallNumbers: React.FC<{ call: HostLocalizationCallView; mature: boolean }> = ({ call, mature }) => {
  const parts = [
    ...(call.probabilityWords === null ? [] : [call.probabilityWords]),
    ...(call.windowWords === null ? [] : [`transit peptide ${call.windowWords}`]),
    ...(mature && call.matureWindowWords !== null ? [`${call.matureWindowWords} in the mature sequence`] : []),
    ...(call.motifs.length > 0 ? [`${call.motifs.length === 1 ? 'motif' : 'motifs'} ${call.motifs.join(', ')}`] : []),
  ];
  if (parts.length === 0) return null;
  return (
    <span data-testid="host-localization-numbers" className={`block text-caption ${BODY} [overflow-wrap:anywhere]`}>
      {parts.join(' · ')}
    </span>
  );
};

/**
 * The gene table's "In the plant cell" cell: one chip for each compartment LOCALIZER called, with the probability and the window it printed. An assessed gene with no call and a gene it was not
 * asked about write nothing here (the drawer says what the block holds), and a gene whose summary carries no block draws nothing.
 */
export const HostLocalizationCell: React.FC<{ view: GeneHostLocalizationView }> = ({ view }) => {
  if (view.state !== 'assessed' || !view.inCell) return null;
  return (
    <div data-testid="host-localization-cell" className="space-y-1">
      {view.calls.map((call) => (
        <div key={call.compartment}>
          <HostCompartmentChip compartment={call.compartment}>{call.word}</HostCompartmentChip>
          <CallNumbers call={call} mature={false} />
        </div>
      ))}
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
 * The host-localization block of one gene in full, for the evidence drawer: each compartment with its probability, its window in the protein and LOCALIZER's own window in the mature sequence,
 * the site the mature sequence was cut at with the tool that recorded it, and the producer's own sentence. A gene LOCALIZER was not asked about says so with the recorded reason; an assessed
 * gene with no call says that, which is a result.
 */
export const HostLocalizationDetail: React.FC<{ view: GeneHostLocalizationView }> = ({ view }) => {
  if (view.state === 'not_recorded') return null;
  return (
    <span data-testid="host-localization-detail" data-state={view.state} className="block space-y-1">
      {view.state === 'assessed' && view.calls.length > 0 ? (
        <span className="block space-y-1">
          {view.calls.map((call) => (
            <span key={call.compartment} className="block">
              <HostCompartmentChip compartment={call.compartment}>{call.word}</HostCompartmentChip>
              <CallNumbers call={call} mature />
            </span>
          ))}
        </span>
      ) : (
        <span data-testid="host-localization-words" className={`block ${BODY} [overflow-wrap:anywhere]`}>
          {view.words}
          {view.state === 'not_assessed' && view.reason !== null && <>: {view.reason}</>}
        </span>
      )}
      {view.signalPeptideWords !== null && <Line label="Signal peptide" testId="host-localization-cut">{view.signalPeptideWords}</Line>}
      {view.summary !== '' && (
        // the producer's own sentence: what LOCALIZER found, where the sequence was cut and that this is not the fungal cell's localization
        <span data-testid="host-localization-summary" className={`block text-caption ${MUTED} [overflow-wrap:anywhere]`}>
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
 * The rows the gene's host-localization block rests on (their ids are `host_localization.evidence_ids`, served by the same request as the other rows of the gene): the same table as the other
 * rows of the drawer. While the rows are on their way, or the server refused, `ownsState` says whether this section draws the note and the retry button or an earlier section already does.
 */
export const HostLocalizationEvidenceSection: React.FC<{
  evidenceIds: readonly string[];
  rows: GeneEvidenceView;
  locusTag: string;
  ownsState: boolean;
  onRetry: () => void;
}> = ({ evidenceIds, rows, locusTag, ownsState, onRetry }) => {
  const headingId = useId();
  if (evidenceIds.length === 0) return null;
  return (
    <div className="space-y-2" data-testid="annotation-gene-host-localization-evidence" aria-labelledby={headingId} role="group">
      <h5 id={headingId} className="text-caption font-bold uppercase tracking-wider text-slate-600 dark:text-slate-400">
        Evidence rows behind the plant-cell prediction ({evidenceIds.length})
      </h5>
      {rows.state !== 'rows' ? (
        <>
          {ownsState && <RowsStateNote state={rows.state} note={rows.note} testId="annotation-gene-host-localization-evidence-state" onRetry={onRetry} />}
          <IdList ids={evidenceIds} label={`Evidence ids of the plant-cell prediction of ${locusTag}`} />
        </>
      ) : (
        <>
          {rows.shown.length > 0 && (
            <EvidenceRowsTable rows={rows.shown} label={`Evidence rows behind the plant-cell prediction of ${locusTag}`} testId="annotation-gene-host-localization-evidence-rows" />
          )}
          {rows.notFound.length > 0 && (
            <>
              <p data-testid="annotation-host-localization-rows-not-found" className={`text-xs ${BODY} [overflow-wrap:anywhere]`}>
                {GENE_EVIDENCE_NOT_FOUND}
              </p>
              <IdList ids={rows.notFound} label={`Evidence ids of the plant-cell prediction of ${locusTag} with no row in the evidence tables`} />
            </>
          )}
        </>
      )}
    </div>
  );
};

/**
 * The cluster's "Inside the plant cell" block (the BGC Annotate card): the genes called per compartment and the genes themselves, each with its compartments and the probabilities LOCALIZER
 * printed. Drawn only for a cluster some gene of which was called: an assessed cluster with none, and a summary that records no block, write nothing here (the producer's sentence and the
 * standing clarification are the heading's tooltip, with the same words for a screen reader).
 */
export const HostLocalizationSection: React.FC<{ view: BgcHostLocalizationView }> = ({ view }) => {
  const descriptionId = useId();
  if (view.state !== 'recorded' || !view.hasCalls) return null;
  return (
    <div className="space-y-1.5" data-testid="bgc-annotation-host-localization">
      <h5
        title={view.titleLines.join('\n')}
        aria-describedby={descriptionId}
        className="text-caption font-bold uppercase tracking-wider text-slate-600 dark:text-slate-400"
      >
        {HOST_LOCALIZATION_HEADING}
      </h5>
      <span id={descriptionId} className="sr-only">
        {view.titleLines.join(' ')}
      </span>
      <p data-testid="host-localization-counts" className="flex flex-wrap items-center gap-x-2 gap-y-1">
        {view.byCompartment.map((entry) => (
          <HostCompartmentChip key={entry.compartment} compartment={entry.compartment}>
            {entry.word} {entry.genes.toLocaleString('en-US')}
          </HostCompartmentChip>
        ))}
      </p>
      <ul className="space-y-1 list-none">
        {view.genes.map((gene) => (
          <li key={gene.locusTag} data-testid="host-localization-gene" className={`text-xs ${BODY} [overflow-wrap:anywhere]`}>
            <span className="font-mono font-bold text-slate-900 dark:text-slate-100">{gene.locusTag}</span>
            <span> {gene.words}</span>
            {gene.probabilityWords.length > 0 && <span className={`block text-caption ${MUTED}`}>{gene.probabilityWords.join(' · ')}</span>}
          </li>
        ))}
      </ul>
    </div>
  );
};
