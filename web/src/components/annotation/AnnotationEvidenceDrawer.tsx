import React from 'react';
import { X } from 'lucide-react';
import {
  DEGRADED_NOTE,
  FUNCTION_WITHHELD_NOTE,
  GENE_EVIDENCE_NOT_FOUND,
  GENE_EVIDENCE_SCOPE,
  GENE_NOT_SEARCHED,
  GENE_PRODUCT_ROWS_TOGETHER,
  TM_NOT_ASSESSED_UNRECORDED_WORDS,
  geneEvidenceOf,
  geneSelfResistance,
  geneVirulence,
  type AnnotateStatesView,
  type GeneEvidenceRowsView,
  type GeneProductView,
  type GeneSummaryView,
  type OneAnnotatorValue,
  type SecretionRecordView,
  type TmCountView,
} from '../../utils/annotationRecord';
import type { GeneDetectorSupportView } from '../../utils/sequenceGenes';
import { AnnotationRoleChip, EvidenceLevelBadge } from './AnnotationBadges';
import { AnnotatorNotRun, AnnotatorToolStates, NotRunLines } from './AnnotatorStates';
import { EvidenceRowsTable } from './EvidenceRowsTable';
import { LocalizationDetail, SecretionDetail } from './LocalizationSecretion';
import { GeneProductDetails } from './GeneProductDetails';
import { RowsStateNote } from './RowsStateNote';
import { ResistanceDetail, ResistanceEvidenceSection } from './ResistanceCandidates';
import { VirulenceDetail, VirulenceEvidenceSection } from './VirulenceAxis';

/**
 * The evidence behind one gene's BGC Annotate summary (T281, spec §2.2, §4.5, §5): the template summary as the report wrote it,
 * every value reconciliation decided with the vocabulary's words for it, the flags and conflicts with their policies and reasons,
 * the annotators that searched the gene (listed with no row is "searched, no hit", not listed is "not run") and the evidence rows
 * the values rest on. The rows are not in the dataset the page loads: the page asks the server for the rows behind the cluster's gene
 * summaries when a gene is opened (T352, `utils/useBgcGeneEvidenceRows.ts`) and this drawer shows the rows behind the gene's evidence
 * ids, each with its tool, version, method, level hint and qualifiers. While the answer is not in, when the server refused (its
 * words, with a button to ask again) or when the dataset was opened from a file, it says which and lists the ids; an id the tables
 * hold no row for is listed apart, never given a row.
 */

const Term: React.FC<{ children: React.ReactNode }> = ({ children }) => (
  <dt className="text-caption font-bold uppercase tracking-wider text-slate-600 dark:text-slate-400">{children}</dt>
);
const Value: React.FC<{ children: React.ReactNode }> = ({ children }) => (
  <dd className="text-xs text-slate-800 dark:text-slate-200 [overflow-wrap:anywhere]">{children}</dd>
);

function oneAnnotator<T>(
  view: OneAnnotatorValue<T> | Extract<TmCountView, { state: 'not_assessed' }>,
  show: (value: T) => React.ReactNode,
  none: string | null,
  states: AnnotateStatesView,
): React.ReactNode {
  // T501: a count that was never made (`tm_count` null) is "not assessed", in the flag's recorded reason where the gene carries it
  if (view.state === 'not_assessed') {
    return (
      <span className="text-slate-700 dark:text-slate-300">
        {view.flagged || states.state === 'recorded' ? view.words : TM_NOT_ASSESSED_UNRECORDED_WORDS}
      </span>
    );
  }
  if (view.state === 'not_run') {
    return (
      <AnnotatorNotRun
        states={states}
        annotator={view.annotator}
        unit="gene"
        detail
        fallback={
          <span className="text-slate-700 dark:text-slate-300">
            Not run: the <span className="font-mono">{view.annotator}</span> annotator did not search this gene.
          </span>
        }
      />
    );
  }
  if (view.state === 'none') return <span className="text-slate-700 dark:text-slate-300">{none ?? 'None recorded.'}</span>;
  return show(view.value);
}

/**
 * The EC numbers of a gene (policy P17, T474, spec §6.2): the accepted ones with the independent method families that support
 * each and ENZYME's name, then the ECs fewer families support ("not accepted") and the rejected ones with the reason the report
 * recorded. A report written before the consensus holds eggNOG-mapper's unfiltered ECs and says so; nothing is inferred.
 */
const EcNumbers: React.FC<{ gene: GeneSummaryView }> = ({ gene }) => {
  if (!gene.ecConsensus) {
    return gene.ec.length > 0 ? (
      <>
        <span className="block font-mono">{gene.ec.join(', ')}</span>
        <span className="block mt-1 text-caption text-slate-600 dark:text-slate-400">
          Written before the EC consensus (P17): eggNOG-mapper's EC numbers, not checked by a second method family.
        </span>
      </>
    ) : (
      <span className="block text-slate-700 dark:text-slate-300">No EC number recorded.</span>
    );
  }
  const accepted = gene.ecVotes.filter((vote) => vote.status === 'accepted');
  const rejected = gene.ecVotes.filter((vote) => vote.status === 'rejected');
  const others = gene.ecVotes.filter((vote) => vote.status !== 'accepted' && vote.status !== 'rejected');
  return (
    <>
      {accepted.length > 0 ? (
        <ul aria-label="Accepted EC numbers" className="list-none space-y-0.5">
          {accepted.map((vote) => (
            <li key={vote.ec}>
              <span className="font-mono font-semibold">{vote.ec}</span>
              <span className="text-slate-700 dark:text-slate-300"> supported by {vote.familyWords.join(' and ')}</span>
              {vote.enzymeName && <span className="block text-caption text-slate-600 dark:text-slate-400">{vote.enzymeName}</span>}
            </li>
          ))}
        </ul>
      ) : (
        <span className="block text-slate-700 dark:text-slate-300">No EC number is supported by two independent method families.</span>
      )}
      {others.length > 0 && (
        <span className="block mt-1 text-caption text-slate-700 dark:text-slate-300">
          Not accepted (fewer method families than needed):{' '}
          {others.map((vote, index) => (
            <React.Fragment key={vote.ec}>
              {index > 0 && ', '}
              <span className="font-mono">{vote.ec}</span> ({vote.familyWords.join(' and ')})
            </React.Fragment>
          ))}
        </span>
      )}
      {rejected.length > 0 && (
        <ul aria-label="Rejected EC numbers" className="mt-1 list-none space-y-0.5 text-caption text-slate-700 dark:text-slate-300">
          {rejected.map((vote) => (
            <li key={vote.ec}>
              Rejected <span className="font-mono">{vote.ec}</span> ({vote.familyWords.join(' and ')}): {vote.reason ?? 'The record gives no reason.'}
            </li>
          ))}
        </ul>
      )}
    </>
  );
};

const IdList: React.FC<{ ids: string[]; label: string }> = ({ ids, label }) =>
  ids.length === 0 ? null : (
    <ul aria-label={label} className="flex flex-wrap gap-1 list-none">
      {ids.map((id) => (
        <li key={id} className="px-1.5 py-0.5 rounded border border-slate-300 dark:border-slate-600 bg-slate-50 dark:bg-dark-950 font-mono text-caption text-slate-800 dark:text-slate-200 break-all">
          {id}
        </li>
      ))}
    </ul>
  );

const AnnotatorLine: React.FC<{ label: string; names: string[] }> = ({ label, names }) =>
  names.length === 0 ? null : (
    <p className="text-xs text-slate-800 dark:text-slate-200 [overflow-wrap:anywhere]">
      {label}: <span className="font-mono">{names.join(', ')}</span>
    </p>
  );

export const AnnotationEvidenceDrawer = React.forwardRef<
  HTMLElement,
  {
    gene: GeneSummaryView;
    name: string | null;
    /** The gene's coordinates, strand and length as the table writes them (T629: the old "Gene & Domain Features" panel's line moved here). */
    place?: string;
    /** The gene's product, where it comes from and the name FunSuite predicts beside it (T509; `geneProduct()`). */
    productView: GeneProductView;
    /**
     * The BGC Mining detectors that put the gene in its cluster, by type (T467, `geneDetectorSupport()` of `utils/sequenceGenes.ts`, the one reader of
     * the gene's `detector_support`); `null` draws nothing: the report records no support for the gene, or no detector predicted it (decision 73).
     */
    detectorSupport: GeneDetectorSupportView | null;
    evidence: GeneEvidenceRowsView;
    states: AnnotateStatesView;
    /** The run's record of the secretion calibration (`metadata.reconciliation.secretion`). */
    secretion: SecretionRecordView;
    onRetryEvidence: () => void;
    id: string;
    onClose: () => void;
  }
>(({ gene, name, place, productView, detectorSupport, evidence, states, secretion, onRetryEvidence, id, onClose }, ref) => {
  const headingId = `${id}-heading`;
  const rows = geneEvidenceOf(evidence, gene.locusTag, gene.evidenceIds);
  // the rows only the predicted name rests on: the same table as the other rows, asked for by their own ids (T509)
  const predicted = productView.state === 'recorded' ? productView.predicted : null;
  const productRows = predicted ? geneEvidenceOf(evidence, gene.locusTag, predicted.evidenceIds) : null;
  // the virulence axis (T687, P19): the rows its statement rests on are not among the gene's `evidence_ids` (a PHI-base hit decides no value of the gene), the block lists them itself
  const virulence = geneVirulence(gene);
  const virulenceRows = virulence.state === 'block' && virulence.block.evidenceIds.length > 0 ? geneEvidenceOf(evidence, gene.locusTag, virulence.block.evidenceIds) : null;
  // the section that comes first draws the state of the rows (loading, the server's refusal and its button); the later ones do not repeat it
  const virulenceOwnsState = gene.evidenceIds.length === 0 && !(predicted && predicted.evidenceIds.length > 0);
  // the resistance track (T695, P6): the rows of its statement (a candidate, a co-location, a bacterial AMR profile) are not among the gene's `evidence_ids` either; the block lists them itself
  const resistance = geneSelfResistance(gene);
  const resistanceRows = resistance.state === 'block' && resistance.inDrawer && resistance.evidenceIds.length > 0 ? geneEvidenceOf(evidence, gene.locusTag, resistance.evidenceIds) : null;
  const resistanceOwnsState = virulenceOwnsState && !(virulence.state === 'block' && virulence.block.evidenceIds.length > 0);
  return (
    <section
      ref={ref}
      id={id}
      aria-labelledby={headingId}
      tabIndex={-1}
      data-testid="annotation-evidence-drawer"
      className="rounded-2xl border border-cyan-700 dark:border-cyan-500 bg-white dark:bg-dark-900 shadow-sm p-4 sm:p-6 space-y-4 scroll-m-4 focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:ring-offset-2 dark:focus-visible:ring-offset-dark-900 focus-visible:outline-none"
    >
      <div className="flex flex-wrap items-start justify-between gap-x-3 gap-y-2">
        <div className="min-w-0">
          <h4 id={headingId} className="text-sm font-bold text-slate-900 dark:text-slate-100 [overflow-wrap:anywhere]">
            Evidence of <span className="font-mono">{gene.locusTag}</span>
            {name && <span className="font-normal text-cyan-700 dark:text-cyan-300"> ({name})</span>}
          </h4>
          {place && <p data-testid="annotation-gene-place" className="text-caption font-mono text-slate-600 dark:text-slate-400">{place}</p>}
          {gene.proteinId && <p className="text-caption font-mono text-slate-600 dark:text-slate-400 break-all">{gene.proteinId}</p>}
        </div>
        <button
          type="button"
          onClick={onClose}
          aria-label={`Close the evidence of ${gene.locusTag}`}
          className="inline-flex items-center gap-1 px-2.5 py-1 rounded-md text-caption font-semibold bg-slate-100 dark:bg-dark-800 hover:bg-slate-200 dark:hover:bg-dark-700 text-slate-700 dark:text-slate-300 border border-slate-300 dark:border-slate-600 transition-colors cursor-pointer focus:outline-none focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400"
        >
          <X className="w-3.5 h-3.5" aria-hidden="true" />
          <span>Close</span>
        </button>
      </div>

      <div className="rounded-xl bg-slate-50 dark:bg-dark-950/60 border border-slate-200 dark:border-slate-800 p-3 space-y-1">
        <p className="text-caption font-bold uppercase tracking-wider text-slate-600 dark:text-slate-400">Summary recorded by reconciliation</p>
        <p data-testid="annotation-gene-summary" className="text-xs leading-relaxed text-slate-800 dark:text-slate-200 [overflow-wrap:anywhere]">
          {gene.summary}
        </p>
      </div>

      <dl className="grid grid-cols-1 sm:grid-cols-2 gap-x-6 gap-y-3">
        {productView.state === 'recorded' && (
          <div className="space-y-1 sm:col-span-2" data-testid="annotation-gene-product">
            <Term>Product</Term>
            <Value>
              <div className="font-semibold text-slate-900 dark:text-slate-100" data-testid="annotation-gene-product-name">{productView.name}</div>
              <div className="mt-1">
                <GeneProductDetails view={productView} />
              </div>
              {productView.geneName && (
                <div className="mt-1 text-slate-700 dark:text-slate-300">
                  Gene name (the input file&apos;s; FunSuite assigns none): <span className="font-mono">{productView.geneName}</span>
                </div>
              )}
              {predicted && predicted.inferences.length > 0 && (
                <div className="mt-1 text-caption text-slate-600 dark:text-slate-400">
                  Cited in the cluster GenBank export as <span className="font-mono">/inference</span>:{' '}
                  {predicted.inferences.map((value, index) => (
                    <React.Fragment key={value}>
                      {index > 0 && '; '}
                      <span className="font-mono">{value}</span>
                    </React.Fragment>
                  ))}
                </div>
              )}
            </Value>
          </div>
        )}
        {detectorSupport && (
          <div className="space-y-1 sm:col-span-2" data-testid="annotation-gene-detectors">
            <Term>BGC Mining detectors</Term>
            <Value>
              <ul aria-label={`BGC Mining detectors that put ${gene.locusTag} in its cluster, by type`} className="list-none flex flex-wrap gap-x-4 gap-y-1">
                {detectorSupport.types.map((type) => (
                  <li key={type.code}>
                    <span className="font-mono font-semibold" title={type.glossary ?? undefined}>
                      {type.code}
                    </span>
                    {type.tools.length > 0 && <span className="text-slate-700 dark:text-slate-300">: {type.tools.join(', ')}</span>}
                    {type.glossary && <span className="sr-only"> ({type.glossary})</span>}
                  </li>
                ))}
                {detectorSupport.unclassified.length > 0 && (
                  <li>
                    <span className="text-slate-700 dark:text-slate-300">{detectorSupport.unclassified.join(', ')}</span>
                  </li>
                )}
              </ul>
            </Value>
          </div>
        )}
        <div className="space-y-1">
          <Term>Role</Term>
          <Value>
            <AnnotationRoleChip role={gene.role} />
            {gene.roleMeaning && <span className="block mt-1 text-slate-700 dark:text-slate-300">{gene.roleMeaning}</span>}
            {gene.roleMibig.length > 0 && (
              <span className="block text-caption text-slate-600 dark:text-slate-400">MIBiG category: {gene.roleMibig.join('; ')}</span>
            )}
          </Value>
        </div>
        <div className="space-y-1">
          <Term>Evidence level</Term>
          <Value>
            <EvidenceLevelBadge level={gene.level} />
            {gene.levelName && <span className="ml-1.5 font-semibold">{gene.levelName}</span>}
            {gene.levelDefinition && <span className="block mt-1 text-caption text-slate-600 dark:text-slate-400">{gene.levelDefinition}</span>}
            {gene.levelIndependent && <span className="block mt-1 text-caption text-slate-600 dark:text-slate-400">{gene.levelIndependent.words}</span>}
          </Value>
        </div>
        <div className="space-y-1">
          <Term>Protein class</Term>
          <Value>
            {gene.classWord === null ? (
              <span className="text-slate-700 dark:text-slate-300">No protein class recorded.</span>
            ) : (
              <>
                {gene.classWord}
                <span className="block font-mono text-caption text-slate-600 dark:text-slate-400">
                  {gene.classId}
                  {gene.subclass && <> · subclass {gene.subclass}</>}
                </span>
              </>
            )}
          </Value>
        </div>
        <div className="space-y-1">
          <Term>Reaction class and EC numbers</Term>
          <Value>
            {gene.reactionClass ? (
              <span className="block">Reaction class: {gene.reactionClass}</span>
            ) : gene.functionWithheld ? (
              <span data-testid="annotation-function-withheld" className="block text-slate-700 dark:text-slate-300 [overflow-wrap:anywhere]">
                No reaction class: {gene.functionWithheld}. {FUNCTION_WITHHELD_NOTE}
              </span>
            ) : (
              <span className="block text-slate-700 dark:text-slate-300">No reaction class recorded (only an E1 reference gives one, P1).</span>
            )}
            <EcNumbers gene={gene} />
          </Value>
        </div>
        <div className="space-y-1">
          <Term>Catalytic integrity</Term>
          <Value>
            {oneAnnotator(
              gene.integrity,
              (value) => (
                <>
                  <span className="font-semibold">{value.word}</span>
                  {value.meaning && <span className="text-slate-700 dark:text-slate-300">: {value.meaning}</span>}
                  {value.degraded && <span className="block mt-1 text-caption text-slate-600 dark:text-slate-400">{DEGRADED_NOTE}</span>}
                </>
              ),
              'None recorded.',
              states,
            )}
          </Value>
        </div>
        <div className="space-y-1">
          <Term>Localization and transmembrane segments</Term>
          <Value>
            <span className="block">
              {oneAnnotator(
                gene.localization,
                () => (
                  <LocalizationDetail gene={gene} states={states} record={secretion} />
                ),
                states.state === 'recorded'
                  ? 'No localization recorded.'
                  : 'No localization recorded: DeepLoc 2.1 did not run (it needs its licensed copy) or called none that applies to a fungal cell.',
                states,
              )}
            </span>
            {/* the two come from one annotator: when it did not search the gene, it is said once */}
            {!(gene.localization.state === 'not_run' && gene.tmCount.state === 'not_run') && (
              <span className="block" data-testid="annotation-tm-count">
                {/* T501: a count of zero and a count that was never made are different words; a null count is "not assessed", never "0 segments" */}
                {oneAnnotator(gene.tmCount, (value) => `${value} transmembrane ${value === 1 ? 'segment' : 'segments'}`, null, states)}
              </span>
            )}
            {/* a value the annotator searched and recorded none of: each of its tools says whether it ran, or why it did not (T432); a gene
                DeepTMHMM2 gave no full-length topology (the flag) is not in this case: the tool ran, and its record names the protein */}
            {(gene.localization.state === 'none' || (gene.tmCount.state === 'not_assessed' && !gene.tmCount.flagged)) && (
              <AnnotatorToolStates states={states} annotator="localization" />
            )}
          </Value>
        </div>
        <div className="space-y-1" data-testid="annotation-gene-secretion">
          <Term>Classical secretion</Term>
          <Value>
            <SecretionDetail gene={gene} states={states} record={secretion} />
          </Value>
        </div>
        {virulence.state === 'block' && (
          <div className="space-y-1 sm:col-span-2" data-testid="annotation-gene-virulence">
            <Term>Virulence</Term>
            <Value>
              <VirulenceDetail view={virulence} />
            </Value>
          </div>
        )}
        {resistance.state === 'block' && resistance.inDrawer && (
          <div className="space-y-1 sm:col-span-2" data-testid="annotation-gene-resistance">
            <Term>Resistance</Term>
            <Value>
              <ResistanceDetail view={resistance} />
            </Value>
          </div>
        )}
      </dl>

      <div className="space-y-2" data-testid="annotation-gene-flags">
        <h5 className="text-caption font-bold uppercase tracking-wider text-slate-600 dark:text-slate-400">Flags and conflicts</h5>
        {gene.flags.length === 0 && gene.conflicts.length === 0 ? (
          <p className="text-xs text-slate-700 dark:text-slate-300">Reconciliation set no flag and met no conflict for this gene.</p>
        ) : (
          <ul className="space-y-2 list-none">
            {gene.flags.map((flag) => (
              <li key={`flag-${flag.flag}`} className="rounded-lg border border-amber-700 dark:border-amber-500 bg-amber-50 dark:bg-amber-950/30 p-2.5 space-y-1">
                <p className="text-xs text-amber-900 dark:text-amber-200 [overflow-wrap:anywhere]">
                  <span className="font-semibold">Flag</span> <span className="font-mono font-semibold">{flag.flag}</span>
                  {flag.setByWords && <span>, set by {flag.setByWords}</span>}
                </p>
                {flag.reason && <p className="text-xs text-amber-900 dark:text-amber-200 [overflow-wrap:anywhere]">{flag.reason}</p>}
                <IdList ids={flag.evidenceIds} label={`Evidence ids of the flag ${flag.flag}`} />
              </li>
            ))}
            {gene.conflicts.map((conflict, index) => (
              <li key={`conflict-${index}`} className="rounded-lg border border-rose-700 dark:border-rose-500 bg-rose-50 dark:bg-rose-950/30 p-2.5 space-y-1">
                <p className="text-xs text-rose-900 dark:text-rose-200 [overflow-wrap:anywhere]">
                  <span className="font-semibold">Conflict</span> met by {conflict.policyWords}
                </p>
                <p className="text-xs text-rose-900 dark:text-rose-200 [overflow-wrap:anywhere]">{conflict.note}</p>
                <IdList ids={conflict.evidenceIds} label={`Evidence ids of the ${conflict.policy} conflict`} />
              </li>
            ))}
          </ul>
        )}
      </div>

      <div className="space-y-1.5" data-testid="annotation-gene-annotators">
        <h5 className="text-caption font-bold uppercase tracking-wider text-slate-600 dark:text-slate-400">Annotators</h5>
        {gene.searched.length === 0 ? (
          <p className="text-xs text-slate-800 dark:text-slate-200">
            {gene.noTranslation ? `${GENE_NOT_SEARCHED} Its translation is not usable: ${gene.noTranslation}.` : GENE_NOT_SEARCHED}
          </p>
        ) : (
          <AnnotatorLine label="Searched this gene (an annotator with no row for it found nothing)" names={gene.searched} />
        )}
        <AnnotatorLine label="Ran on this cluster but did not search this gene" names={gene.notSearched} />
        {states.state === 'recorded' ? (
          gene.notRun.length > 0 && (
            <div data-testid="annotation-gene-not-run" className="text-xs text-slate-800 dark:text-slate-200">
              Not run on this cluster:
              <NotRunLines names={gene.notRun} states={states} />
            </div>
          )
        ) : (
          <AnnotatorLine label="Not run on this cluster" names={gene.notRun} />
        )}
        <p className="text-caption text-slate-600 dark:text-slate-400 [overflow-wrap:anywhere]">
          Decided by <span className="font-mono">{gene.method}</span>
        </p>
      </div>

      <div className="space-y-2" data-testid="annotation-gene-evidence">
        <h5 className="text-caption font-bold uppercase tracking-wider text-slate-600 dark:text-slate-400">
          Evidence rows behind these values ({gene.evidenceIds.length})
        </h5>
        {gene.evidenceIds.length === 0 ? (
          <p className="text-xs text-slate-700 dark:text-slate-300">No evidence row: no value of this gene rests on one.</p>
        ) : rows.state !== 'rows' ? (
          <>
            <RowsStateNote state={rows.state} note={rows.note} testId="annotation-gene-evidence-state" onRetry={onRetryEvidence} />
            <IdList ids={gene.evidenceIds} label={`Evidence ids of ${gene.locusTag}`} />
          </>
        ) : (
          <>
            {rows.shown.length > 0 && (
              <>
                <p data-testid="annotation-rows-scope" className="text-xs text-slate-700 dark:text-slate-300 [overflow-wrap:anywhere]">
                  {GENE_EVIDENCE_SCOPE}
                </p>
                <EvidenceRowsTable rows={rows.shown} label={`Evidence rows behind the summary of ${gene.locusTag}`} testId="annotation-gene-evidence-rows" />
              </>
            )}
            {rows.notFound.length > 0 && (
              <>
                <p data-testid="annotation-rows-not-found" className="text-xs text-slate-700 dark:text-slate-300 [overflow-wrap:anywhere]">
                  {GENE_EVIDENCE_NOT_FOUND}
                </p>
                <IdList ids={rows.notFound} label={`Evidence ids of ${gene.locusTag} with no row in the evidence tables`} />
              </>
            )}
          </>
        )}
      </div>

      {virulence.state === 'block' && virulenceRows !== null && (
        <VirulenceEvidenceSection block={virulence.block} rows={virulenceRows} locusTag={gene.locusTag} ownsState={virulenceOwnsState} onRetry={onRetryEvidence} />
      )}

      {resistance.state === 'block' && resistanceRows !== null && (
        <ResistanceEvidenceSection evidenceIds={resistance.evidenceIds} rows={resistanceRows} locusTag={gene.locusTag} ownsState={resistanceOwnsState} onRetry={onRetryEvidence} />
      )}

      {predicted && productRows && (
        <div className="space-y-2" data-testid="annotation-gene-product-evidence">
          <h5 className="text-caption font-bold uppercase tracking-wider text-slate-600 dark:text-slate-400">
            Evidence rows behind the {predicted.relation === 'is_product' ? 'name' : 'predicted name'} ({predicted.evidenceIds.length})
          </h5>
          {predicted.evidenceIds.length === 0 ? (
            <p className="text-xs text-slate-700 dark:text-slate-300">The record lists no evidence row for this name.</p>
          ) : productRows.state !== 'rows' ? (
            <>
              {gene.evidenceIds.length === 0 ? (
                <RowsStateNote state={productRows.state} note={productRows.note} testId="annotation-gene-product-evidence-state" onRetry={onRetryEvidence} />
              ) : (
                <p data-testid="annotation-gene-product-evidence-state" className="text-xs text-slate-700 dark:text-slate-300 [overflow-wrap:anywhere]">
                  {GENE_PRODUCT_ROWS_TOGETHER}
                </p>
              )}
              <IdList ids={predicted.evidenceIds} label={`Evidence ids behind the name of ${gene.locusTag}`} />
            </>
          ) : (
            <>
              {productRows.shown.length > 0 && (
                <EvidenceRowsTable
                  rows={productRows.shown}
                  label={`Evidence rows behind the name of ${gene.locusTag}`}
                  testId="annotation-gene-product-evidence-rows"
                />
              )}
              {productRows.notFound.length > 0 && (
                <>
                  <p data-testid="annotation-product-rows-not-found" className="text-xs text-slate-700 dark:text-slate-300 [overflow-wrap:anywhere]">
                    {GENE_EVIDENCE_NOT_FOUND}
                  </p>
                  <IdList ids={productRows.notFound} label={`Evidence ids behind the name of ${gene.locusTag} with no row in the evidence tables`} />
                </>
              )}
            </>
          )}
        </div>
      )}
    </section>
  );
});
AnnotationEvidenceDrawer.displayName = 'AnnotationEvidenceDrawer';
