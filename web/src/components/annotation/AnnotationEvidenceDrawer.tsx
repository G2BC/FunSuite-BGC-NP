import React from 'react';
import { X } from 'lucide-react';
import {
  GENE_EVIDENCE_NOT_FOUND,
  GENE_NOT_SEARCHED,
  geneEvidenceOf,
  geneHostLocalization,
  geneLocalization,
  geneSecretion,
  geneSelfResistance,
  geneVirulence,
  HOST_LOCALIZATION_TITLE,
  type AnnotateStatesView,
  type GeneEvidenceRowsView,
  type CharacterizedReferenceView,
  type GeneProductView,
  type GeneSymbolView,
  type GeneSummaryView,
  type SecretionRecordView,
} from '../../utils/annotationRecord';
import { familyName } from '../../utils/familyNames';
import type { GeneDetectorSupportView, GeneModelFlagView } from '../../utils/sequenceGenes';
import { RuleLink } from '../common/RuleLink';
import { AnnotationRoleChip, EvidenceLevelBadge } from './AnnotationBadges';
import { CharacterizedReferences } from './CharacterizedReferences';
import { EvidenceRowsTable } from './EvidenceRowsTable';
import { FamilyLabel } from './FamilyNames';
import { HostLocalizationDetail, HostLocalizationEvidenceSection } from './HostLocalization';
import { LocalizationDetail, SecretionDetail } from './LocalizationSecretion';
import { GeneProductDetails } from './GeneProductDetails';
import { RowsStateNote } from './RowsStateNote';
import { ResistanceDetail, ResistanceEvidenceSection } from './ResistanceCandidates';
import { VirulenceDetail, VirulenceEvidenceSection } from './VirulenceAxis';

/**
 * The evidence behind one gene's BGC Annotate summary (T281, spec §2.2, §4.5, §5): every value reconciliation decided (the role and level as a chip and a badge with the
 * level's name, the protein class, the reaction class and EC numbers, the integrity check (named by its kind), the localization and the secretion class with its reasons), the flags and conflicts with
 * their policies and reasons and the evidence rows the values rest on. T769 (board review of 2026-11-08): no sentence explains a rule or a vocabulary term (the meaning of a role,
 * the definition of a level, the note of a flag), none lists the annotators that searched the gene or did not run (a failed annotator is the panel's one line), none repeats the
 * recorded summary the values above already give, and a value the gene has none of is not written. The rows are not in the dataset the page loads: the page asks the server for the rows behind the cluster's gene
 * summaries when a gene is opened (T352, `utils/useBgcGeneEvidenceRows.ts`) and this drawer shows the rows behind the gene's evidence
 * ids, each with its tool, version, method, level hint and qualifiers. While the answer is not in, when the server refused (its
 * words, with a button to ask again) or when the dataset was opened from a file, it says which and lists the ids; an id the tables
 * hold no row for is listed apart, never given a row.
 */

/** A term of the drawer; `rule` is the rule its value rests on, a `RuleLink` element (T772b: a rule is a link to the rules page, never a sentence). */
const Term: React.FC<{ children: React.ReactNode; rule?: React.ReactNode }> = ({ children, rule }) => (
  <dt className="flex flex-wrap items-baseline gap-x-2 text-caption font-bold uppercase tracking-wider text-slate-600 dark:text-slate-400">
    <span>{children}</span>
    {rule}
  </dt>
);
const Value: React.FC<{ children: React.ReactNode }> = ({ children }) => (
  <dd className="text-xs text-slate-800 dark:text-slate-200 [overflow-wrap:anywhere]">{children}</dd>
);

/**
 * The EC numbers of a gene (policy P17, T474, spec §6.2): the accepted ones with the independent method families that support
 * each and ENZYME's name, then the ECs fewer families support ("not accepted") and the rejected ones with the reason the report
 * recorded. A report written before the consensus holds eggNOG-mapper's unfiltered ECs and says so; nothing is inferred.
 */
const EcNumbers: React.FC<{ gene: GeneSummaryView }> = ({ gene }) => {
  if (!gene.ecConsensus) return gene.ec.length > 0 ? <span className="block font-mono">{gene.ec.join(', ')}</span> : null;
  const accepted = gene.ecVotes.filter((vote) => vote.status === 'accepted');
  const rejected = gene.ecVotes.filter((vote) => vote.status === 'rejected');
  const others = gene.ecVotes.filter((vote) => vote.status !== 'accepted' && vote.status !== 'rejected');
  return (
    <>
      {accepted.length > 0 && (
        <ul aria-label="Accepted EC numbers" className="list-none space-y-0.5">
          {accepted.map((vote) => (
            <li key={vote.ec}>
              <span className="font-mono font-semibold">{vote.ec}</span>
              <span className="text-slate-700 dark:text-slate-300"> supported by {vote.familyWords.join(' and ')}</span>
              {vote.enzymeName && <span className="block text-caption text-slate-600 dark:text-slate-400">{vote.enzymeName}</span>}
            </li>
          ))}
        </ul>
      )}
      {others.length > 0 && (
        <span className="block mt-1 text-caption text-slate-700 dark:text-slate-300">
          Not accepted:{' '}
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
              Rejected <span className="font-mono">{vote.ec}</span> ({vote.familyWords.join(' and ')}){vote.reason ? `: ${vote.reason}` : ''}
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

export const AnnotationEvidenceDrawer = React.forwardRef<
  HTMLElement,
  {
    gene: GeneSummaryView;
    /** The name the gene is shown by, in italics (the input's gene name, else the symbol of a characterized gene of the same species, T782; `geneSymbol()`); `null` for a gene with none. */
    symbol: GeneSymbolView | null;
    /** The sources that record the gene as a characterized gene of the same species (T782; `geneCharacterizedReferences()`); `[]` for any other gene. */
    references: CharacterizedReferenceView[];
    /** The gene's coordinates, strand and length as the table writes them (T629: the old "Gene & Domain Features" panel's line moved here). */
    place?: string;
    /** The gene's product, where it comes from and the name FunSuite predicts beside it (T509; `geneProduct()`). */
    productView: GeneProductView;
    /**
     * The BGC Mining detectors that put the gene in its cluster, by type (T467, `geneDetectorSupport()` of `utils/sequenceGenes.ts`, the one reader of
     * the gene's `detector_support`); `null` draws nothing: the report records no support for the gene, or no detector predicted it (decision 73).
     */
    detectorSupport: GeneDetectorSupportView | null;
    /**
     * The flag Gene Prediction recorded on the gene's model (T783, `geneModelFlag()` of `utils/sequenceGenes.ts`, the one reader of `gene_prediction_flags`): `weak_gene_model`, a model one
     * predictor proposed that neither an intact protein alignment nor a host-genome model supports (a weak gene model); `null` draws nothing (the report records no flag for the gene, or none at all: decision 73).
     */
    modelFlag: GeneModelFlagView | null;
    evidence: GeneEvidenceRowsView;
    states: AnnotateStatesView;
    /** The run's record of the secretion calibration (`metadata.reconciliation.secretion`). */
    secretion: SecretionRecordView;
    /** The dataset's metadata (`report.metadata`): the gene's family is named from `reconciliation.family_names` (`utils/familyNames.ts`, T827). */
    metadata: unknown;
    onRetryEvidence: () => void;
    id: string;
    onClose: () => void;
  }
>(({ gene, symbol, references, place, productView, detectorSupport, modelFlag, evidence, states, secretion, metadata, onRetryEvidence, id, onClose }, ref) => {
  const headingId = `${id}-heading`;
  // a report written before the values (T481) has only the call the table prints: the drawer draws a localization block for a call with its values (T769: no "Not recorded")
  const locView = gene.localization.state === 'value' ? geneLocalization(gene, states) : null;
  const localization = locView !== null && locView.state !== 'not_recorded' ? locView : null;
  const secretionView = geneSecretion(gene, states, secretion);
  const tmNotAssessed = gene.tmCount.state === 'not_assessed' && gene.tmCount.flagged ? gene.tmCount.words : null;
  const rows = geneEvidenceOf(evidence, gene.locusTag, gene.evidenceIds);
  // the rows only the predicted name rests on: the same table as the other rows, asked for by their own ids (T509)
  const predicted = productView.state === 'recorded' ? productView.predicted : null;
  const productRows = predicted ? geneEvidenceOf(evidence, gene.locusTag, predicted.evidenceIds) : null;
  // the virulence axis (T687, P19): the rows its statement rests on are not among the gene's `evidence_ids` (a PHI-base hit decides no value of the gene), the block lists them itself
  const virulence = geneVirulence(gene);
  // the reaction class and EC block is drawn only for what it says (T827): a gene the consensus found nothing for has no votes, and an empty term is not drawn
  const ecListed = gene.ecConsensus ? gene.ecVotes.length > 0 : gene.ec.length > 0;
  const virulenceRows = virulence.state === 'block' && virulence.block.evidenceIds.length > 0 ? geneEvidenceOf(evidence, gene.locusTag, virulence.block.evidenceIds) : null;
  // the section that comes first draws the state of the rows (loading, the server's refusal and its button); the later ones do not repeat it
  const virulenceOwnsState = gene.evidenceIds.length === 0 && !(predicted && predicted.evidenceIds.length > 0);
  // the resistance track (T695, P6): the rows of its statement (a candidate, a co-location, a bacterial AMR profile) are not among the gene's `evidence_ids` either; the block lists them itself
  const resistance = geneSelfResistance(gene);
  const resistanceRows = resistance.state === 'block' && resistance.inDrawer && resistance.evidenceIds.length > 0 ? geneEvidenceOf(evidence, gene.locusTag, resistance.evidenceIds) : null;
  const resistanceOwnsState = virulenceOwnsState && !(virulence.state === 'block' && virulence.block.evidenceIds.length > 0);
  // T831: where the protein would go inside a PLANT cell (LOCALIZER); its rows decide no value of the gene either, so the block lists them itself
  const host = geneHostLocalization(gene);
  const hostRows = host.state !== 'not_recorded' && host.evidenceIds.length > 0 ? geneEvidenceOf(evidence, gene.locusTag, host.evidenceIds) : null;
  const hostOwnsState = resistanceOwnsState && resistanceRows === null;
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
            {symbol && (
              <span className="font-normal text-cyan-700 dark:text-cyan-300">
                {' '}
                (<i data-testid="annotation-gene-symbol">{symbol.name}</i>)
              </span>
            )}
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

      <dl className="grid grid-cols-1 sm:grid-cols-2 gap-x-6 gap-y-3">
        {productView.state === 'recorded' && (
          <div className="space-y-1 sm:col-span-2" data-testid="annotation-gene-product">
            <Term>Product</Term>
            <Value>
              <div className="font-semibold text-slate-900 dark:text-slate-100" data-testid="annotation-gene-product-name">{productView.name}</div>
              <div className="mt-1">
                <GeneProductDetails view={productView} />
              </div>
            </Value>
          </div>
        )}
        {references.length > 0 && (
          <div className="space-y-1 sm:col-span-2" data-testid="annotation-gene-characterized">
            <Term rule={<RuleLink id="BA-42" />}>Characterized gene of the same species</Term>
            <Value>
              <CharacterizedReferences references={references} locusTag={gene.locusTag} />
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
        {modelFlag && (
          <div className="space-y-1 sm:col-span-2" data-testid="annotation-gene-model-flag">
            <Term rule={<RuleLink id="GP-18" />}>Gene model</Term>
            <Value>
              <span className="font-semibold" title={modelFlag.code}>
                {modelFlag.word}
              </span>
              <span className="sr-only"> ({modelFlag.code})</span>
            </Value>
          </div>
        )}
        <div className="space-y-1">
          <Term rule={<RuleLink id="BA-11" />}>Role</Term>
          <Value>
            <AnnotationRoleChip role={gene.role} />
          </Value>
        </div>
        <div className="space-y-1">
          <Term rule={<RuleLink id="BA-5" />}>Evidence level</Term>
          <Value>
            <EvidenceLevelBadge level={gene.level} role={gene.role} />
            {gene.levelName && <span className="ml-1.5 font-semibold">{gene.levelName}</span>}
          </Value>
        </div>
        {gene.classWord !== null && (
          <div className="space-y-1">
            <Term>Protein class</Term>
            <Value>
              {gene.classWord}
              {gene.subclass && (
                <span data-testid="annotation-gene-subclass" className="block text-caption text-slate-600 dark:text-slate-400">
                  Subclass <FamilyLabel view={familyName(metadata, gene.subclass)} />
                </span>
              )}
            </Value>
          </div>
        )}
        {(gene.reactionClass || gene.functionWithheld || ecListed) && (
          <div className="space-y-1">
            <Term rule={<RuleLink id="BA-21" />}>Reaction class and EC numbers</Term>
            <Value>
              {gene.reactionClass ? (
                <span className="block">Reaction class: {gene.reactionClass}</span>
              ) : (
                gene.functionWithheld && (
                  <span data-testid="annotation-function-withheld" className="block text-slate-700 dark:text-slate-300 [overflow-wrap:anywhere]">
                    No reaction class: {gene.functionWithheld}
                  </span>
                )
              )}
              <EcNumbers gene={gene} />
            </Value>
          </div>
        )}
        {gene.integrity.state === 'value' && gene.integrity.value.assessed === true && (
          <div className="space-y-1">
            <Term rule={<RuleLink id="BA-9" />}>{gene.integrity.value.title}</Term>
            <Value>
              <span className="font-semibold">{gene.integrity.value.word}</span>
              {gene.integrity.value.sourceWords !== null && (
                <span className="block text-caption text-slate-600 dark:text-slate-400">From {gene.integrity.value.sourceWords}</span>
              )}
            </Value>
          </div>
        )}
        {(localization !== null || gene.tmCount.state === 'value' || tmNotAssessed !== null) && (
          <div className="space-y-1">
            <Term>Localization and transmembrane segments</Term>
            <Value>
              {localization !== null && (
                <span className="block">
                  <LocalizationDetail gene={gene} states={states} />
                </span>
              )}
              {gene.tmCount.state === 'value' && (
                <span className="block" data-testid="annotation-tm-count">
                  {gene.tmCount.value} transmembrane {gene.tmCount.value === 1 ? 'segment' : 'segments'}
                </span>
              )}
              {/* T501: a count that was never made, for a gene the run FLAGGED, says the flag's recorded reason; never zero segments (a protein with no recorded flag says nothing, T769) */}
              {tmNotAssessed !== null && (
                <span className="block text-slate-700 dark:text-slate-300" data-testid="annotation-tm-count">
                  {tmNotAssessed}
                </span>
              )}
            </Value>
          </div>
        )}
        {secretionView.state === 'value' && (
          <div className="space-y-1" data-testid="annotation-gene-secretion">
            <Term rule={<RuleLink id="BA-25" />}>Classical secretion</Term>
            <Value>
              <SecretionDetail secretion={secretionView.secretion} />
            </Value>
          </div>
        )}
        {virulence.state === 'block' && (
          <div className="space-y-1 sm:col-span-2" data-testid="annotation-gene-virulence">
            <Term>Virulence</Term>
            <Value>
              <VirulenceDetail view={virulence} role={gene.role} />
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
        {host.state !== 'not_recorded' && (
          <div className="space-y-1 sm:col-span-2" data-testid="annotation-gene-host-localization">
            <Term>
              <span title={HOST_LOCALIZATION_TITLE}>In the plant cell</span>
            </Term>
            <Value>
              <HostLocalizationDetail view={host} />
            </Value>
          </div>
        )}
      </dl>

      {(gene.flags.length > 0 || gene.conflicts.length > 0) && (
      <div className="space-y-2" data-testid="annotation-gene-flags">
          <h5 className="text-caption font-bold uppercase tracking-wider text-slate-600 dark:text-slate-400">Flags and conflicts</h5>
          {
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
          }
        </div>
      )}

      {gene.searched.length === 0 && (
        <p data-testid="annotation-gene-annotators" className="text-xs text-slate-800 dark:text-slate-200 [overflow-wrap:anywhere]">
          {gene.noTranslation ? `${GENE_NOT_SEARCHED} Its translation is not usable: ${gene.noTranslation}.` : GENE_NOT_SEARCHED}
        </p>
      )}

      {gene.evidenceIds.length > 0 && (
        <div className="space-y-2" data-testid="annotation-gene-evidence">
          <h5 className="text-caption font-bold uppercase tracking-wider text-slate-600 dark:text-slate-400">
            Evidence rows behind these values ({gene.evidenceIds.length})
          </h5>
          {rows.state !== 'rows' ? (
            <>
              <RowsStateNote state={rows.state} note={rows.note} testId="annotation-gene-evidence-state" onRetry={onRetryEvidence} />
              <IdList ids={gene.evidenceIds} label={`Evidence ids of ${gene.locusTag}`} />
            </>
          ) : (
            <>
              {rows.shown.length > 0 && (
                <EvidenceRowsTable rows={rows.shown} label={`Evidence rows behind the summary of ${gene.locusTag}`} testId="annotation-gene-evidence-rows" />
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
      )}

      {virulence.state === 'block' && virulenceRows !== null && (
        <VirulenceEvidenceSection block={virulence.block} rows={virulenceRows} locusTag={gene.locusTag} ownsState={virulenceOwnsState} onRetry={onRetryEvidence} />
      )}

      {resistance.state === 'block' && resistanceRows !== null && (
        <ResistanceEvidenceSection evidenceIds={resistance.evidenceIds} rows={resistanceRows} locusTag={gene.locusTag} ownsState={resistanceOwnsState} onRetry={onRetryEvidence} />
      )}

      {hostRows !== null && host.state !== 'not_recorded' && (
        <HostLocalizationEvidenceSection evidenceIds={host.evidenceIds} rows={hostRows} locusTag={gene.locusTag} ownsState={hostOwnsState} onRetry={onRetryEvidence} />
      )}

      {predicted && productRows && predicted.evidenceIds.length > 0 && (
        <div className="space-y-2" data-testid="annotation-gene-product-evidence">
          <h5 className="text-caption font-bold uppercase tracking-wider text-slate-600 dark:text-slate-400">
            Evidence rows behind the {predicted.relation === 'is_product' ? 'name' : 'predicted name'} ({predicted.evidenceIds.length})
          </h5>
          {productRows.state !== 'rows' ? (
            <>
              {/* T769: the state (loading, refusal, opened from a file) is said once, by the section that comes first; when the gene has no other rows, this one says it */}
              {gene.evidenceIds.length === 0 && (
                <RowsStateNote state={productRows.state} note={productRows.note} testId="annotation-gene-product-evidence-state" onRetry={onRetryEvidence} />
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
