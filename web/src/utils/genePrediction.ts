/**
 * Gene Prediction (opt-in), in the words a page uses: the ONE reader of `metadata.gene_prediction`, `metadata.parameters.gene_prediction` and
 * `metadata.input_from_step` (T553, board decision 65, `docs/gene_prediction.md` §9, data dictionary §14).
 *
 * Gene Prediction predicts the protein-coding genes of ONE small genomic sequence before BGC Mining, when the launcher's box is ticked (or `funsuite
 * gene-prediction` / `gene_prediction.enabled` ask for it). The server's merge puts a summary of its report into the dataset (`GenePredictionSummary`);
 * this file turns it into what the Gene Prediction page prints and nothing else (T125): a value the summary does not hold is "not recorded", never a default, a
 * zero or a guess, and an empty list is told apart from a field a summary written before T553 does not have. A step the dataset records no run of says
 * so, with the reason the dataset itself gives (the job's own request, `metadata.parameters.gene_prediction`).
 *
 * The decided exception to "no download at run time" (U14) is worded here once (`NETWORK_NOTE`, equal to `gene_prediction_job.NETWORK_NOTE`; a
 * test compares the two), and what a run did with the network is read from the counts the report records (`requests_made`, `answered_from_cache`,
 * `offline`), never assumed.
 *
 * Pure: no rendering and no fetch; the step catalogue and the shape readers are the only imports, so `genePrediction.test.mjs` runs it without a browser.
 */
import type {
  ConsolidatedSampleReport,
  GeneModelSupport,
  GenePredictionHostSummary,
  GenePredictionSummary,
  GenePredictorSummary,
  GeneRejectionSummary,
  GeneStage,
  HostAnnotationSource,
  HostLookupSource,
  HostModelsStatus,
  StepStatusLevel,
  WeakFlagSource,
} from '../types/bgc';
import { isStarship } from './sampleKind.ts';
import { starshipComponentsView, type StarshipComponentsView } from './starshipComponents.ts';
import { GENE_PREDICTION, stepTitle } from './steps.ts';

const TITLE = stepTitle(GENE_PREDICTION);

/** The note on NCBI at run time: the one place FunSuite downloads while it runs. Equal to `gene_prediction_job.NETWORK_NOTE` (`genePrediction.test.mjs`). */
export const NETWORK_NOTE =
  "Gene Prediction asks NCBI for the host genome's gene models while it runs (the NCBI Datasets and E-utilities services, over HTTPS, from this server). " +
  'This is the one place FunSuite downloads at run time. Each answer is cached on the server, recorded in the report with its URL, size and ' +
  'checksum, and a failure is reported, never hidden: the step is then degraded. Choose offline to make no request.';

/** What the launcher and the progress page say Gene Prediction is, in one sentence each. */
export const OPT_IN_SENTENCE = `${TITLE} is opt-in: it runs only when its box is ticked.`;
export const ONE_SEQUENCE_SENTENCE =
  'It predicts the intact protein-coding genes of one genomic sequence per file (one GenBank or FASTA record, up to the size limit), typically one Starship; a whole genome or a file with more than one sequence is refused.';

// ---------------------------------------------------------------------------------------------------------------------
// Words
// ---------------------------------------------------------------------------------------------------------------------

/** The names of the strategies a person reads; a strategy the page has no name for is printed as recorded. */
export const STRATEGY_NAMES: Readonly<Record<string, string>> = {
  combined: 'Combined (the decided default)',
  combined_evm: 'Combined, EVidenceModeler as the consensus',
  geneml: 'geneML alone',
  tiberius: 'Tiberius alone',
};

export const strategyName = (strategy: string): string => STRATEGY_NAMES[strategy] ?? strategy;

/** The role words of the tools of a strategy (`GenePredictionRole`). */
export const ROLE_WORDS: Readonly<Record<string, string>> = {
  predictor: 'Gene predictor',
  protein_evidence: 'Protein evidence',
  consensus: 'Consensus',
  host_curation: 'Host-genome models',
  projection: 'Related-species projection',
  domain_scan: 'Domain scan',
  family_finder: 'Family finder',
};

/** The state words of a tool of the strategy (`GenePredictorState`). */
export const PREDICTOR_STATE_WORDS: Readonly<Record<string, string>> = { answered: 'Answered', failed: 'Failed', not_requested: 'Not requested' };

/** The words of the host-genome models' status (`HostModelsStatus`). */
export const HOST_STATUS_WORDS: Readonly<Record<HostModelsStatus, string>> = {
  used: 'Used',
  not_requested: 'Not requested',
  no_host: 'No host found',
  no_annotation: 'Host found, no annotation',
  unavailable: 'Unavailable',
  placement_failed: 'The sequence did not place on the host',
};

/** What a status means, for the line under it (the producer's statuses, `HostModelsStatus` of `models.py`). */
export const HOST_STATUS_MEANINGS: Readonly<Record<HostModelsStatus, string>> = {
  used: 'The host genome was found, the sequence was placed on it and its gene models were lifted and judged by the intact-model gate.',
  not_requested: 'The run asked for no host-genome models.',
  no_host: 'No host genome could be identified for the sequence.',
  no_annotation: 'A host assembly was found and it carries no annotation.',
  unavailable: 'The fetch failed, or the run was offline and the server\'s cache lacks the entry: no host model was used, and the step is degraded.',
  placement_failed: 'The sequence did not place on the host assembly at the accepted identity, so no host model was used.',
};

/** Where the host was named (`HostLookupSource`). */
export const HOST_NAMED_BY: Readonly<Record<HostLookupSource, string>> = {
  option: 'the host assembly given to the command',
  sample_sheet: "the sample sheet's host_assembly column",
  dblink: "the GenBank record's DBLINK Assembly line",
  starbase_comment: "the Starbase structured comment's Host-Assembly",
  organism_name: 'the organism name searched at NCBI',
  file: 'a host-model file',
};

/** The annotation a host model comes from (`HostAnnotationSource`), RefSeq before GenBank before a file. */
export const ANNOTATION_SOURCE_WORDS: Readonly<Record<HostAnnotationSource, string>> = {
  refseq: 'RefSeq',
  genbank: 'GenBank',
  user_supplied: 'a file the user supplied',
};

/** The routes that placed the sequence on the host (`HostPlacement.route`). */
export const PLACEMENT_ROUTE_WORDS: Readonly<Record<string, string>> = {
  coordinates: 'the element coordinates (only that region was fetched)',
  contig: 'the named contig',
  assembly: "the assembly's genome package",
};

/** The curation events (`CurationKind`), in the report's words. */
export const CURATION_WORDS: Readonly<Record<string, string>> = {
  host_recovered: 'Host model adopted where the consensus had none',
  host_corrected: 'Host model replaced a differently structured prediction',
  host_confirmed: 'Host model agrees with the prediction (the prediction stays)',
  host_model_conflict: 'Host model outweighed by the prediction (the prediction stays; a possible host annotation error)',
  host_model_defect: 'Host model failed the gate on the host sequence (a host annotation error)',
  single_source: 'Single-predictor model kept in an empty locus',
  supported_rescue: 'Model adopted where the consensus left the locus empty or ranked lower (agreeing predictors or protein support)',
  homology_projected: 'Intact projection from a related species',
  family_domain_choice: 'Model chosen at a family locus for its more complete family domain',
};

/** The flags a kept gene carries (`GenePredictionGeneFlag`). */
export const GENE_FLAG_WORDS: Readonly<Record<string, string>> = {
  boundary_partial: 'cut by the end of the sequence (partial)',
  ambiguous_residues: 'holds a codon with an ambiguity code',
  possible_truncation_at_lesion: 'possibly truncated at a lesion',
  lesion_in_intron: 'a called lesion lies in one of its introns',
  single_source: 'the only predictor with a model here (no other predictor overlaps it)',
  weak_gene_model: 'weakly supported (one predictor, no intact protein alignment, no host-genome model)',
};

const BP = (n: number): string => `${n.toLocaleString('en-US')} bp`;

// ---------------------------------------------------------------------------------------------------------------------
// Reading the summary
// ---------------------------------------------------------------------------------------------------------------------

const isObject = (value: unknown): value is Record<string, unknown> => typeof value === 'object' && value !== null && !Array.isArray(value);
const text = (value: unknown): string | null => (typeof value === 'string' && value.trim() !== '' ? value : null);
const count = (value: unknown): number | null => (typeof value === 'number' && Number.isInteger(value) && value >= 0 ? value : null);

/**
 * The summary the dataset holds, or `null` when it holds none (or one that does not follow the contract: it is not repaired). Only the shape
 * that every summary has is required (the strategy, the policy version, the limit, the input record and length, the gene count, the tools); a
 * field added later may be absent and reads as "not recorded".
 */
export function genePredictionSummary(report: Pick<ConsolidatedSampleReport, 'metadata'> | null | undefined): GenePredictionSummary | null {
  const raw: unknown = report?.metadata?.gene_prediction;
  if (!isObject(raw)) return null;
  if (
    text(raw.strategy) === null ||
    text(raw.policy_version) === null ||
    count(raw.max_sequence_bp_used) === null ||
    text(raw.input_record_id) === null ||
    count(raw.input_length_bp) === null ||
    count(raw.gene_count) === null ||
    !Array.isArray(raw.predictors)
  ) {
    return null;
  }
  return raw as unknown as GenePredictionSummary;
}

/**
 * The Starship components of the dataset as the BGC page's Starship Machinery tab reads them (T629): the sample report's own list (`ConsolidatedSampleReport.starship_components`,
 * written for a Gene Prediction input) else the Gene Prediction summary's, with the summary's reason where the components could not be built, through the one reader
 * (`utils/starshipComponents.ts`). This file is where the two fields are handed over.
 */
export function starshipComponentsOfDataset(report: Pick<ConsolidatedSampleReport, 'metadata' | 'starship_components'> | null | undefined): StarshipComponentsView {
  const summary = genePredictionSummary(report);
  return starshipComponentsView(report?.starship_components ?? summary?.starship_components ?? null, summary?.starship_components_error ?? null);
}

/** Does the dataset hold a Gene Prediction record? The navigation shows the Gene Prediction tab only then. */
export const hasGenePrediction = (report: Pick<ConsolidatedSampleReport, 'metadata'> | null | undefined): boolean => genePredictionSummary(report) !== null;

/**
 * Did the dataset's BGC Mining take Gene Prediction's annotated GenBank as its input? Then BGC Annotate annotates every protein Gene Prediction kept, the genes of the
 * BGCs and the genes no BGC lists (T614): `utils/annotationRecord.ts` asks this here and reads no part of the record itself. The record is read by
 * `utils/sampleKind.ts`, the one reader of the kind of a sample (T795): this is the same question, `isStarship`. A dataset with no `metadata` or another input is `false`.
 */
export const readsStepZeroOutput = (report: { metadata?: unknown } | null | undefined): boolean => isStarship(report);

// ---------------------------------------------------------------------------------------------------------------------
// The Gene Prediction page
// ---------------------------------------------------------------------------------------------------------------------

/** One line of facts: a label and its words. */
export interface FactLine {
  label: string;
  value: string;
}

export interface PredictorRow {
  tool: string;
  label: string;
  role: string;
  state: string;
  stateKey: GenePredictorSummary['state'];
  /** The gene models the tool proposed before the gate ("Models proposed"). */
  genesCalled: string;
  /** How many of the KEPT genes resulted from the tool, or which it supports ("Genes kept"): the producer's count, in the words of its role. */
  genesKept: string;
  /** T790: for a protein-evidence tool, the number of models its run record holds (MetaEuk's predictions, miniprot's candidates: never genes); `null` for every other tool and where the summary records none. */
  evidenceModels: number | null;
  method: string;
  note: string | null;
}

export interface RejectionRow {
  rule: string;
  count: number;
  reason: string | null;
}

export type RejectionsView =
  | { state: 'not_recorded'; note: string }
  | { state: 'none'; note: string }
  | { state: 'rows'; total: number; rows: RejectionRow[]; note: string };

export interface CurationLine {
  kind: string;
  words: string;
  count: number;
}

export type CurationView = { state: 'not_recorded'; note: string } | { state: 'none'; note: string } | { state: 'lines'; lines: CurationLine[] };

export type HostView =
  | { state: 'not_recorded'; note: string }
  /** The report holds no host-model record: the run did not look for the host genome's models. */
  | { state: 'not_asked'; note: string }
  | {
      state: 'recorded';
      status: HostModelsStatus;
      statusWord: string;
      meaning: string;
      /** The reason the report records, verbatim, when the status is not `used`. */
      reason: string | null;
      /** The host found, as lines (assembly, annotation, how named, placement, counts). Empty when no host was used. */
      lines: FactLine[];
      defects: { reason: string; count: number }[];
      /** What the run did with the network, from the counts the report records. */
      network: string;
    };

export interface StepZeroRecorded {
  state: 'recorded';
  /** The level the report records, as `metadata.step_status.gene_prediction` does; the page draws it through the status panel. */
  statusLevel: StepStatusLevel | null;
  /** `true`: BGC Mining read this output; `false`: it did not; `null`: not compared. */
  readByBgcMining: boolean | null;
  readNote: string;
  facts: FactLine[];
  geneWords: string;
  noGene: boolean;
  geneFlags: string[];
  predictors: PredictorRow[];
  rejections: RejectionsView;
  host: HostView;
  curation: CurationView;
  /** The deferred lesion loci and the unsupported candidates, as one line each (empty when the summary does not record them). */
  setAside: string[];
  /** The Starship components of starfish's six gene families (T628), read by `utils/starshipComponents.ts`. */
  components: StarshipComponentsView;
}

export type StepZeroView = StepZeroRecorded;

export const READ_BY_YES = 'BGC Mining read this output: the genes below are the ones it mined.';
export const READ_BY_NO =
  "BGC Mining did not read this output: the dataset's BGC Mining report records no hand-off from this Gene Prediction report (it read the sample's own input, or an earlier or later run of Gene Prediction). The record below describes the Gene Prediction run in the sample's gene_prediction/ folder, not the genes BGC Mining mined.";
export const READ_NOT_COMPARED = "The dataset was not compared with BGC Mining's report, so whether BGC Mining read this output is not recorded.";

export const REJECTIONS_NOT_RECORDED = 'This summary does not record the gate\'s rejections (it was written before FunSuite recorded them).';
export const REJECTIONS_NONE = 'The intact-model gate rejected no candidate model.';
export const HOST_NOT_RECORDED = 'This summary does not record the host-genome models (it was written before FunSuite recorded them).';
export const HOST_NOT_ASKED = "The report holds no host-genome model record: this run did not look for the host genome's gene models, and made no request to NCBI.";
export const CURATION_NOT_RECORDED = 'This summary does not record the curation of the predictions (it was written before FunSuite recorded it).';
export const CURATION_NONE = 'The report holds no curation record: no host model or related-species projection changed a prediction.';

const plural = (n: number, one: string, many: string): string => `${n.toLocaleString('en-US')} ${n === 1 ? one : many}`;

function networkWords(host: GenePredictionHostSummary): string {
  if (host.source === 'file') return 'Read from a file the user supplied: no request was made to NCBI.';
  if (host.source === 'none') return 'No host models were requested: no request was made to NCBI.';
  const made = host.requests_made;
  const cached = host.answered_from_cache;
  if (host.offline) {
    return `Offline: no request was made to NCBI; ${plural(cached, 'answer was', 'answers were')} read from the server's cache.`;
  }
  if (made === 0 && cached === 0) return 'Online: the report records no fetch from NCBI.';
  return `Online: ${plural(made, 'request was', 'requests were')} made to NCBI and ${plural(cached, 'answer was', 'answers were')} read from the server's cache.`;
}

function hostView(summary: GenePredictionSummary): HostView {
  if (summary.host_models === undefined) return { state: 'not_recorded', note: HOST_NOT_RECORDED };
  if (summary.host_models === null) return { state: 'not_asked', note: HOST_NOT_ASKED };
  const host = summary.host_models;
  const lines: FactLine[] = [];
  if (host.status === 'used') {
    if (host.assembly_accession) {
      lines.push({ label: 'Host assembly', value: [host.assembly_accession, host.assembly_name, host.organism, host.strain].filter((part) => part).join(' · ') });
    }
    if (host.annotation_source) {
      const detail = [host.annotation_name, host.annotation_provider ? `provider ${host.annotation_provider}` : null, host.annotation_pipeline ? `pipeline ${host.annotation_pipeline}` : null, host.annotation_release ? `released ${host.annotation_release}` : null].filter((part) => part);
      lines.push({ label: 'Annotation', value: `${ANNOTATION_SOURCE_WORDS[host.annotation_source]}${detail.length > 0 ? `: ${detail.join('; ')}` : ''}` });
    }
    if (host.identified_by) lines.push({ label: 'Host named by', value: `${HOST_NAMED_BY[host.identified_by]}${host.requested ? ` (${host.requested})` : ''}` });
    if (host.placement_route) {
      const where =
        host.placement_accession && host.placement_start !== null && host.placement_end !== null
          ? `${host.placement_accession}:${host.placement_start.toLocaleString('en-US')}-${host.placement_end.toLocaleString('en-US')} (${host.placement_strand === -1 ? 'minus' : host.placement_strand === 1 ? 'plus' : 'strand not recorded'} strand)`
          : null;
      const identity = host.placement_identity !== null ? `full-length identity ${host.placement_identity.toFixed(4)}` : null;
      lines.push({ label: 'Placement', value: [PLACEMENT_ROUTE_WORDS[host.placement_route] ?? host.placement_route, where, identity].filter((part) => part).join('; ') });
    }
    const counts = [
      host.models_in_span !== null ? `${plural(host.models_in_span, 'host transcript', 'host transcripts')} in the placed span` : null,
      host.models_lifted !== null ? `${host.models_lifted.toLocaleString('en-US')} lifted onto the sequence` : null,
      host.models_intact !== null ? `${host.models_intact.toLocaleString('en-US')} intact` : null,
    ].filter((part) => part);
    if (counts.length > 0) lines.push({ label: 'Host models', value: counts.join(', ') });
  }
  return {
    state: 'recorded',
    status: host.status,
    statusWord: HOST_STATUS_WORDS[host.status] ?? host.status,
    meaning: HOST_STATUS_MEANINGS[host.status] ?? '',
    reason: host.reason,
    lines,
    defects: Object.entries(host.defects_by_reason ?? {}).map(([reason, n]) => ({ reason, count: n })),
    network: networkWords(host),
  };
}

function rejectionsView(summary: GenePredictionSummary): RejectionsView {
  if (summary.rejected_count === undefined || summary.rejected_by_rule === undefined) return { state: 'not_recorded', note: REJECTIONS_NOT_RECORDED };
  if (summary.rejected_count === 0) return { state: 'none', note: REJECTIONS_NONE };
  const rows: RejectionRow[] = summary.rejected_by_rule.map((entry: GeneRejectionSummary) => ({ rule: entry.rule, count: entry.count, reason: entry.reason }));
  return {
    state: 'rows',
    total: summary.rejected_count,
    rows,
    note: `${plural(summary.rejected_count, 'candidate model was', 'candidate models were')} rejected by the intact-model gate. The full list, with the value measured for each, is rejected_models.tsv.`,
  };
}

function curationView(summary: GenePredictionSummary): CurationView {
  if (summary.curation_by_kind === undefined) return { state: 'not_recorded', note: CURATION_NOT_RECORDED };
  const lines = Object.entries(summary.curation_by_kind).map(([kind, n]) => ({ kind, words: CURATION_WORDS[kind] ?? kind, count: n }));
  return lines.length === 0 ? { state: 'none', note: CURATION_NONE } : { state: 'lines', lines };
}

/** What a cell of the tools table says for a tool that did not answer: the state is in its own column, the cell says there is no output. */
export const NO_OUTPUT_WORDS = 'no output';
export const NOT_ASKED_WORDS = 'not asked';
export const NOT_RECORDED_WORDS = 'not recorded';
/** A role that proposes no gene model (protein alignments, family loci, domains): "Models proposed" says so instead of a count. */
export const EVIDENCE_ONLY_WORDS = 'evidence only';
/** What MetaEuk says in "Genes kept" (T766): it selects the OrthoDB proteins miniprot aligns and gives no gene. */
export const METAEUK_KEPT_WORDS = 'evidence for miniprot';
/** What starfish (the family finder) and the Pfam scan (the domain scan) say there: they locate family loci and give no gene. */
export const FAMILY_KEPT_WORDS = 'family-locus evidence';
const FAMILY_ROLES: ReadonlySet<string> = new Set(['family_finder', 'domain_scan']);
/** The host-genome models' run failed (the reason is the status block's line). */
export const HOST_RUN_FAILED_WORDS = 'host run failed';
/** The roles whose tools propose no gene model. */
const EVIDENCE_ROLES: ReadonlySet<string> = new Set(['protein_evidence', 'family_finder', 'domain_scan']);

const isCount = (value: unknown): value is number => typeof value === 'number' && Number.isInteger(value) && value >= 0;
const thousands = (n: number): string => n.toLocaleString('en-US');

/** "Models proposed": the run's `genes_called` for every role that records one (TSEBRA's selected models, the projection's, the host-model run's lifted models), else why there is none. */
function modelsProposedWords(run: GenePredictorSummary): string {
  if (run.state === 'failed') return NO_OUTPUT_WORDS;
  if (run.state === 'not_requested') return NOT_ASKED_WORDS;
  if (isCount(run.genes_called)) return thousands(run.genes_called);
  return EVIDENCE_ROLES.has(run.role) ? EVIDENCE_ONLY_WORDS : NOT_RECORDED_WORDS;
}

/** What the host-genome models say in "Genes kept" when they gave no count: from the status of the host record the summary holds, in two or three words. */
function noHostGenesWords(host: GenePredictionHostSummary | null | undefined): string {
  if (host === undefined) return NOT_RECORDED_WORDS;
  if (host === null) return NOT_ASKED_WORDS;
  switch (host.status) {
    case 'no_host':
      return 'no host found';
    case 'no_annotation':
      return 'host has no annotation';
    case 'placement_failed':
      return 'no sequenced host';
    case 'unavailable':
      return 'host unavailable';
    case 'not_requested':
      return NOT_ASKED_WORDS;
    default:
      return NOT_RECORDED_WORDS;
  }
}

/**
 * "Genes kept": the producer's count of the kept genes (`genes_kept`, `genes_supported`; `gene_prediction/genes_per_tool.py` is the one rule), in the words of the
 * tool's role. Nothing is counted here and a count the summary does not hold is "not recorded", never `0`. A predictor, the consensus and the projection print the
 * genes that resulted from them; miniprot prints "N supported" (the genes an intact alignment supports); the host-genome models print "N from
 * the host, M supported"; a tool with nothing to count says in a few words what it does instead.
 */
function genesKeptWords(run: GenePredictorSummary, host: GenePredictionHostSummary | null | undefined): string {
  if (run.state === 'failed') return run.role === 'host_curation' ? HOST_RUN_FAILED_WORDS : NO_OUTPUT_WORDS;
  if (run.state === 'not_requested') return NOT_ASKED_WORDS;
  const kept = run.genes_kept;
  const supported = run.genes_supported;
  if (run.role === 'host_curation') {
    if (isCount(kept) && isCount(supported)) return `${thousands(kept)} from the host, ${thousands(supported)} supported`;
    return host?.status === 'used' ? NOT_RECORDED_WORDS : noHostGenesWords(host);
  }
  if (run.tool === 'miniprot') return isCount(supported) ? `${thousands(supported)} supported` : NOT_RECORDED_WORDS;
  if (isCount(kept)) return thousands(kept);
  if (run.tool === 'metaeuk') return METAEUK_KEPT_WORDS;
  if (FAMILY_ROLES.has(run.role)) return FAMILY_KEPT_WORDS;
  return EVIDENCE_ROLES.has(run.role) ? EVIDENCE_ONLY_WORDS : NOT_RECORDED_WORDS;
}

function predictorRows(summary: GenePredictionSummary): PredictorRow[] {
  return summary.predictors.map((run) => ({
    tool: run.tool,
    label: run.label,
    role: ROLE_WORDS[run.role] ?? run.role,
    state: PREDICTOR_STATE_WORDS[run.state] ?? run.state,
    stateKey: run.state,
    genesCalled: modelsProposedWords(run),
    genesKept: genesKeptWords(run, summary.host_models),
    evidenceModels: isCount(run.evidence_models) ? run.evidence_models : null,
    method: run.method ?? 'not recorded',
    note: run.note ?? null,
  }));
}

// ---------------------------------------------------------------------------------------------------------------------
// How the kept gene models are supported (T790)
// ---------------------------------------------------------------------------------------------------------------------

/** The verdict of `weak_gene_model.py`'s one function on a kept gene (`GeneModelSupport.weak`): weak, supported (or proposed by no predictor), or not assessed (a count the report does not record). */
export type GeneVerdict = 'weak' | 'not_weak' | 'not_assessed';

/** One kept gene as the support figure reads it: the producer's own facts and verdict, renamed for a view and never counted or judged here. */
export interface GeneSupportRow {
  locusTag: string;
  /** 1-based inclusive span of the CDS. */
  start: number;
  end: number;
  /** The tool ids of the models that became the gene (a predictor, `host_models`, `homology_projected`). */
  sources: string[];
  /** `null`: the report records no count (not assessed), never zero. */
  predictorsAgreeing: number | null;
  alignmentsIntact: number | null;
  curation: string | null;
  hostSupported: boolean;
  projected: boolean;
  flags: string[];
  verdict: GeneVerdict;
}

/** The two columns of the grid that hold a recorded count (`none`: no intact protein alignment, `some`: one or more) and the one for a count the report does not record. */
export type SupportGridColumn = 'none' | 'some' | 'not_recorded';

/** One cell of the grid: how many kept genes it holds and how many of them are weak (the others are `genes - weak`). */
export interface SupportGridCell {
  genes: number;
  weak: number;
}

/** One row of the grid: the number of predictors that proposed the very gene model (`null`: the report records no count) and a cell for each column. */
export interface SupportGridRow {
  predictorsAgreeing: number | null;
  cells: SupportGridCell[];
}

export type GeneSupportView =
  /** The summary holds no support list although it holds genes: a summary written before T790. */
  | { state: 'not_recorded'; geneCount: number | null }
  /** The report holds no kept gene: nothing to draw. */
  | { state: 'none' }
  | {
      state: 'recorded';
      total: number;
      /** The three figures. `weak + notWeak + notAssessed` is `total`. */
      weak: number;
      notWeak: number;
      notAssessed: number;
      /** `recorded`: Gene Prediction stamped the flag; `derived`: the summary derived it from the recorded counts (a report written before the flag); `null`: not stated. */
      flagSource: WeakFlagSource | null;
      /** The predictors of the run that answered, in the strategy's order: the rows of the dots of the figure. */
      predictors: { tool: string; label: string }[];
      /** The kept genes, weakest first: weak before the others, then the fewest predictors agreeing, then the fewest intact alignments (a count not recorded first), then the start. */
      genes: GeneSupportRow[];
      /** The grid of the same genes: predictors agreeing (rows, the most first, a row for a count not recorded last) against intact protein alignments (columns). */
      grid: { columns: SupportGridColumn[]; rows: SupportGridRow[]; largestCell: number };
    };

const optionalCount = (value: unknown): number | null | undefined => (value === null ? null : count(value) ?? undefined);

/** A support entry as the contract states it, or `null` when it does not follow it (a list holding one is not read: it is not repaired). */
function supportEntry(raw: unknown): GeneModelSupport | null {
  if (!isObject(raw)) return null;
  const agreeing = optionalCount(raw.predictors_agreeing);
  const intact = optionalCount(raw.protein_alignments_intact);
  if (
    text(raw.locus_tag) === null ||
    count(raw.start) === null ||
    count(raw.end) === null ||
    !Array.isArray(raw.sources) ||
    !raw.sources.every((source) => typeof source === 'string') ||
    !Array.isArray(raw.flags) ||
    !raw.flags.every((flag) => typeof flag === 'string') ||
    agreeing === undefined ||
    intact === undefined ||
    typeof raw.host_supported !== 'boolean' ||
    typeof raw.projected !== 'boolean' ||
    (raw.weak !== null && typeof raw.weak !== 'boolean') ||
    (raw.curation !== null && typeof raw.curation !== 'string')
  ) {
    return null;
  }
  return raw as unknown as GeneModelSupport;
}

const verdictOf = (weak: boolean | null): GeneVerdict => (weak === true ? 'weak' : weak === false ? 'not_weak' : 'not_assessed');

/** The sort key of the figure: weak genes first, then the fewest predictors agreeing, then the fewest intact alignments (a count not recorded first), then the start. */
const weakestFirst = (a: GeneSupportRow, b: GeneSupportRow): number => {
  const key = (row: GeneSupportRow): number[] => [row.verdict === 'weak' ? 0 : 1, row.predictorsAgreeing ?? 99, row.alignmentsIntact ?? -1, row.start];
  const left = key(a);
  const right = key(b);
  for (let i = 0; i < left.length; i += 1) if (left[i] !== right[i]) return left[i] - right[i];
  return 0;
};

/**
 * How the kept gene models are supported (T790, `GenePredictionSummary.gene_support`, data dictionary §14.AL; the Starship dashboard's support figure): the three figures (weak, not
 * weak, not assessed), the genes weakest first and the grid of predictors agreeing against intact protein alignments. Every fact and every verdict is the producer's (`weak_gene_model.py`
 * is the one function that judges, in Python); this reads them, orders the genes and tallies the verdicts, and a count the summary does not hold is "not recorded", never `0`. A summary
 * with no list although it holds genes is `not_recorded` (written before T790), a report with no kept gene is `none`, and a list that does not follow the contract is not read.
 */
export function geneSupportView(summary: GenePredictionSummary | null | undefined): GeneSupportView {
  if (!summary) return { state: 'not_recorded', geneCount: null };
  const raw: unknown = summary.gene_support;
  const entries = Array.isArray(raw) ? raw.map(supportEntry) : null;
  if (entries === null || entries.length === 0 || entries.some((entry) => entry === null)) {
    return summary.gene_count === 0 ? { state: 'none' } : { state: 'not_recorded', geneCount: summary.gene_count };
  }
  const genes: GeneSupportRow[] = (entries as GeneModelSupport[])
    .map((entry) => ({
      locusTag: entry.locus_tag,
      start: entry.start,
      end: entry.end,
      sources: entry.sources,
      predictorsAgreeing: entry.predictors_agreeing,
      alignmentsIntact: entry.protein_alignments_intact,
      curation: entry.curation,
      hostSupported: entry.host_supported,
      projected: entry.projected,
      flags: entry.flags,
      verdict: verdictOf(entry.weak),
    }))
    .sort(weakestFirst);
  const weak = genes.filter((gene) => gene.verdict === 'weak').length;
  const notAssessed = genes.filter((gene) => gene.verdict === 'not_assessed').length;
  const predictors = summary.predictors.filter((run) => run.role === 'predictor' && run.state === 'answered').map((run) => ({ tool: run.tool, label: run.label }));
  const top = Math.max(predictors.length, ...genes.map((gene) => gene.predictorsAgreeing ?? 0));
  const columns: SupportGridColumn[] = genes.some((gene) => gene.alignmentsIntact === null) ? ['none', 'some', 'not_recorded'] : ['none', 'some'];
  const inColumn = (gene: GeneSupportRow, column: SupportGridColumn): boolean =>
    column === 'none' ? gene.alignmentsIntact === 0 : column === 'some' ? (gene.alignmentsIntact ?? 0) > 0 : gene.alignmentsIntact === null;
  const levels: (number | null)[] = Array.from({ length: top + 1 }, (_, i) => top - i);
  if (genes.some((gene) => gene.predictorsAgreeing === null)) levels.push(null);
  const rows: SupportGridRow[] = levels.map((level) => ({
    predictorsAgreeing: level,
    cells: columns.map((column) => {
      const here = genes.filter((gene) => gene.predictorsAgreeing === level && inColumn(gene, column));
      return { genes: here.length, weak: here.filter((gene) => gene.verdict === 'weak').length };
    }),
  }));
  return {
    state: 'recorded',
    total: genes.length,
    weak,
    notWeak: genes.length - weak - notAssessed,
    notAssessed,
    flagSource: summary.weak_flag_source ?? null,
    predictors,
    genes,
    grid: { columns, rows, largestCell: Math.max(0, ...rows.flatMap((row) => row.cells.map((cell) => cell.genes))) },
  };
}

// ---------------------------------------------------------------------------------------------------------------------
// The tools' bars of the Starship dashboard (T801, T815)
// ---------------------------------------------------------------------------------------------------------------------

/** One bar of the figure of the tools: what it counts decides its colour. */
export type ToolBarKind = 'proposed' | 'kept' | 'supported' | 'evidence' | 'final';

/** The four parts of the figure, in the order the genes are made (T815): the predictors' models, the evidence, the stages that combine them, the genes kept. */
export type ToolBarSection = 'predictors' | 'evidence' | 'combination' | 'final';

/** The words of each part, printed under the first group of the part. */
export const TOOL_BAR_SECTION_WORDS: Readonly<Record<ToolBarSection, string>> = {
  predictors: 'Predictors',
  evidence: 'Evidence',
  combination: 'Combination',
  final: 'Final gene set',
};

export interface ToolBar {
  value: number;
  kind: ToolBarKind;
  title: string;
}

export interface ToolBarGroup {
  tool: string;
  /** The label under the bars: the short word of a tool the page abbreviates. */
  label: string;
  full: string;
  bars: ToolBar[];
  section: ToolBarSection;
  /** The first group of its part: a dashed rule stands before it (but before the first part) and the part's words are printed under it. */
  sectionFirst: boolean;
}

export interface ToolBarsView {
  groups: ToolBarGroup[];
  /** The tallest bar: every bar is a share of it. */
  top: number;
  /** The kinds the figure draws, for its legend. */
  kinds: ToolBarKind[];
}

/** The stages of the strategy that decide a kept gene, in the order it runs them (`GeneStage`; equal to `genes_per_tool.GENE_STAGES`, `genePrediction.test.mjs`). */
export const GENE_STAGES: readonly GeneStage[] = ['consensus', 'host_model', 'rescue', 'projection', 'family_domain_choice'];

const SHORT_TOOL_LABEL: Readonly<Record<string, string>> = { projection: 'Projection', host_curation: 'Host models' };

/** The kept genes of one stage as the summary records them (`genes_by_stage`, T815); `null` for a summary written before it or a count that is not a whole number. */
function stageCount(summary: GenePredictionSummary, stage: GeneStage): number | null {
  const value = summary.genes_by_stage?.[stage];
  return isCount(value) ? value : null;
}

/** "29 from TSEBRA's consensus, 13 from the rescue, ...": the stages that gave genes, in the strategy's order; `null` when the summary records no stage. */
function stageWords(summary: GenePredictionSummary, consensusLabel: string | null): string | null {
  if (summary.genes_by_stage == null) return null;
  const words: Readonly<Record<GeneStage, string>> = {
    consensus: consensusLabel === null ? 'the predictors' : `${consensusLabel}'s consensus`,
    host_model: 'the host-genome models',
    rescue: 'the rescue',
    projection: 'the related-species projection',
    family_domain_choice: 'the family-domain choice',
  };
  const parts = GENE_STAGES.flatMap((stage) => {
    const n = stageCount(summary, stage);
    return n !== null && n > 0 ? [`${thousands(n)} from ${words[stage]}`] : [];
  });
  return parts.length > 0 ? parts.join(', ') : null;
}

/**
 * Every source of a kept gene and the final gene set, on one scale, in four parts (T801, T815):
 *
 *  - the predictors: the gene models each proposed and the kept genes that resulted from it;
 *  - the evidence, behind a rule: MetaEuk's predictions and miniprot's candidate models with the kept genes an intact alignment supports, starfish's family loci and the Pfam scan's
 *    domain loci (none of them is ever a gene: hatched);
 *  - the combination, in the order the strategy runs it: the consensus (models selected, genes kept), the host-genome models (lifted, kept, agreeing), the rescue, the related-species
 *    projection and the family-domain choice, each with the kept genes it decided (`genes_by_stage`: every kept gene is in one stage, so these add up to the final set);
 *  - the final gene set: the kept genes.
 *
 * A tool that failed or was not asked has no bar: the head's line names a failure. The numbers are the producer's (`genes_called`, `genes_kept`, `genes_supported`, `evidence_models`,
 * `evidence_loci`, `genes_by_stage` and `gene_count` of the summary). A summary written before T815 has no stage counts and no loci: the consensus, host and projection keep their
 * `genes_kept`, and the rescue, the family-domain choice, starfish and the Pfam scan have no bar.
 */
export function toolBars(summary: GenePredictionSummary): ToolBarsView | null {
  const groups: Omit<ToolBarGroup, 'sectionFirst'>[] = [];
  const total = summary.gene_count;
  const answered = (role: GenePredictorSummary['role']) => summary.predictors.filter((p) => p.role === role && p.state === 'answered');

  for (const run of answered('predictor')) {
    if (!isCount(run.genes_called) || !isCount(run.genes_kept)) continue;
    groups.push({
      tool: run.tool,
      label: run.label,
      full: run.label,
      section: 'predictors',
      bars: [
        { value: run.genes_called, kind: 'proposed', title: `${run.label}: ${thousands(run.genes_called)} gene models proposed` },
        { value: run.genes_kept, kind: 'kept', title: `${run.label}: ${thousands(run.genes_kept)} kept genes resulted from it` },
      ],
    });
  }

  for (const run of answered('protein_evidence')) {
    const bars: ToolBar[] = [];
    if (isCount(run.evidence_models)) {
      bars.push({
        value: run.evidence_models,
        kind: 'evidence',
        title: `${run.label}: ${thousands(run.evidence_models)} ${run.tool === 'metaeuk' ? 'predictions; it selects the proteins miniprot aligns' : 'candidate models'}, and none of its models is a gene`,
      });
    }
    if (run.tool === 'miniprot' && isCount(run.genes_supported)) {
      bars.push({ value: run.genes_supported, kind: 'supported', title: `${run.label}: an intact alignment supports ${thousands(run.genes_supported)} of the ${thousands(total)} kept genes` });
    }
    if (bars.length > 0) groups.push({ tool: run.tool, label: run.label, full: run.label, section: 'evidence', bars });
  }
  for (const [role, short, words] of [
    ['family_finder', 'starfish', 'family loci of the six Starship families'],
    ['domain_scan', 'Pfam', 'domain loci at the gathering thresholds'],
  ] as const) {
    for (const run of answered(role)) {
      if (!isCount(run.evidence_loci)) continue;
      groups.push({ tool: run.tool, label: short, full: run.label, section: 'evidence', bars: [{ value: run.evidence_loci, kind: 'evidence', title: `${run.label}: ${thousands(run.evidence_loci)} ${words}; none is a gene` }] });
    }
  }

  const consensus = answered('consensus')[0] ?? null;
  const keptOf = (stage: GeneStage, run: GenePredictorSummary | null): number | null => stageCount(summary, stage) ?? (run !== null && isCount(run.genes_kept) ? run.genes_kept : null);
  if (consensus !== null && isCount(consensus.genes_called)) {
    const kept = keptOf('consensus', consensus);
    const bars: ToolBar[] = [{ value: consensus.genes_called, kind: 'proposed', title: `${consensus.label}: ${thousands(consensus.genes_called)} models selected from the predictors' transcripts` }];
    if (kept !== null) bars.push({ value: kept, kind: 'kept', title: `${consensus.label}: ${thousands(kept)} kept genes resulted from it` });
    groups.push({ tool: consensus.tool, label: consensus.label, full: consensus.label, section: 'combination', bars });
  }
  for (const run of answered('host_curation')) {
    const kept = keptOf('host_model', run);
    if (!isCount(run.genes_called) || kept === null) continue;
    const bars: ToolBar[] = [
      { value: run.genes_called, kind: 'proposed', title: `${run.label}: ${thousands(run.genes_called)} host models lifted onto the sequence` },
      { value: kept, kind: 'kept', title: `${run.label}: ${thousands(kept)} kept genes are host models` },
    ];
    if (isCount(run.genes_supported)) bars.push({ value: run.genes_supported, kind: 'supported', title: `${run.label}: a host model agrees with ${thousands(run.genes_supported)} more kept genes` });
    groups.push({ tool: run.tool, label: SHORT_TOOL_LABEL.host_curation, full: run.label, section: 'combination', bars });
  }
  const rescued = stageCount(summary, 'rescue');
  if (consensus !== null && rescued !== null) {
    groups.push({ tool: 'rescue', label: 'Rescue', full: 'Relaxed rescue', section: 'combination', bars: [{ value: rescued, kind: 'kept', title: `Relaxed rescue: ${thousands(rescued)} kept genes it adopted` }] });
  }
  for (const run of answered('projection')) {
    const kept = keptOf('projection', run);
    if (!isCount(run.genes_called) || kept === null) continue;
    groups.push({
      tool: run.tool,
      label: SHORT_TOOL_LABEL.projection,
      full: run.label,
      section: 'combination',
      bars: [
        { value: run.genes_called, kind: 'proposed', title: `${run.label}: ${thousands(run.genes_called)} projected models adopted` },
        { value: kept, kind: 'kept', title: `${run.label}: ${thousands(kept)} kept genes resulted from it` },
      ],
    });
  }
  const chosen = stageCount(summary, 'family_domain_choice');
  if (consensus !== null && chosen !== null) {
    groups.push({ tool: 'family_domain_choice', label: 'Family domains', full: 'Family-domain choice', section: 'combination', bars: [{ value: chosen, kind: 'kept', title: `Family-domain choice: ${thousands(chosen)} kept genes it put in place` }] });
  }

  if (groups.length === 0) return null;
  const from = stageWords(summary, consensus?.label ?? null);
  groups.push({
    tool: 'final',
    label: 'Kept genes',
    full: TOOL_BAR_SECTION_WORDS.final,
    section: 'final',
    bars: [{ value: total, kind: 'final', title: `${TOOL_BAR_SECTION_WORDS.final}: ${thousands(total)} kept genes${from === null ? '' : `: ${from}`}` }],
  });

  const placed = groups.map((group, i) => ({ ...group, sectionFirst: i === 0 || groups[i - 1].section !== group.section }));
  const kinds = (['proposed', 'kept', 'supported', 'evidence', 'final'] as const).filter((kind) => placed.some((group) => group.bars.some((bar) => bar.kind === kind)));
  return { groups: placed, top: Math.max(1, ...placed.flatMap((group) => group.bars.map((bar) => bar.value))), kinds };
}

/** The number of kept genes an intact protein alignment of miniprot supports, as the summary counts them (`genes_supported` of the miniprot run); `null` when it is not recorded or miniprot did not answer. */
export function miniprotSupportedGenes(summary: GenePredictionSummary | null | undefined): number | null {
  const run = summary?.predictors.find((p) => p.tool === 'miniprot');
  return run !== undefined && run.state === 'answered' && isCount(run.genes_supported) ? run.genes_supported : null;
}

/** The Gene Prediction page's view of a dataset: the record, or `null` for a dataset that holds none (the view is not offered for it, `utils/viewMenu.ts`). */
export function stepZeroView(report: Pick<ConsolidatedSampleReport, 'metadata'> | null | undefined): StepZeroView | null {
  const summary = genePredictionSummary(report);
  if (summary === null) return null;
  const facts: FactLine[] = [
    { label: 'Strategy', value: strategyName(summary.strategy) },
    { label: 'Policy version', value: summary.policy_version },
    { label: 'Size limit applied', value: BP(summary.max_sequence_bp_used) },
    { label: 'Input record', value: `${summary.input_record_id}, ${BP(summary.input_length_bp)}` },
  ];
  if (summary.input_format) facts.push({ label: 'Input format', value: summary.input_format === 'genbank' ? 'GenBank' : 'FASTA' });
  if (summary.input_organism) facts.push({ label: 'Organism', value: [summary.input_organism, summary.input_strain].filter((part) => part).join(' · ') });
  if (typeof summary.non_acgt_bp === 'number') facts.push({ label: 'N and ambiguity-code bases', value: BP(summary.non_acgt_bp) });
  if (summary.locus_tag_scheme) facts.push({ label: 'Locus tags', value: summary.locus_tag_scheme });
  const noGene = summary.flags.includes('no_gene_predicted');
  const flags = Object.entries(summary.gene_flags ?? {}).map(([flag, n]) => `${plural(n, 'gene', 'genes')} ${GENE_FLAG_WORDS[flag] ?? flag}`);
  const setAside: string[] = [];
  if (typeof summary.deferred_lesion_loci === 'number' && summary.deferred_lesion_loci > 0) {
    setAside.push(`${plural(summary.deferred_lesion_loci, 'locus', 'loci')} with a lesion (a frameshift or an internal stop in a protein alignment) and no intact model, listed in the report and written as no feature.`);
  }
  if (typeof summary.unsupported_candidates === 'number' && summary.unsupported_candidates > 0) {
    setAside.push(`${plural(summary.unsupported_candidates, 'candidate passed', 'candidates passed')} the gate and ${summary.unsupported_candidates === 1 ? 'was' : 'were'} not kept.`);
  }
  const readNote = summary.read_by_bgc_mining === true ? READ_BY_YES : summary.read_by_bgc_mining === false ? READ_BY_NO : READ_NOT_COMPARED;
  return {
    state: 'recorded',
    statusLevel: summary.status_level,
    readByBgcMining: summary.read_by_bgc_mining ?? null,
    readNote,
    facts,
    geneWords: noGene ? 'No gene was predicted (the report is flagged no_gene_predicted).' : `${plural(summary.gene_count, 'intact gene model', 'intact gene models')} kept.`,
    noGene,
    geneFlags: flags,
    predictors: predictorRows(summary),
    rejections: rejectionsView(summary),
    host: hostView(summary),
    curation: curationView(summary),
    setAside,
    components: starshipComponentsView(summary.starship_components, summary.starship_components_error),
  };
}
