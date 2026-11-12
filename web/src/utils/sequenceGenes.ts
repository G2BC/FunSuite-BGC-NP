/**
 * Every gene of a Gene Prediction sequence, read from the dataset for BGC Mining's step page and for the count line of BGC Annotate's (T639, T640; the user's requirement of
 * 2026-11-01: every gene shown on the BGC Mining and BGC Annotate pages). With Gene Prediction the unit of analysis is the whole sequence, so the pages list every gene it
 * kept, not only the genes of the BGCs: the genes the consolidated BGCs list, the genes no BGC lists (`genes_outside_bgcs`), the BGC each gene lies in (or none), the BGC
 * Mining detectors that put it there, CoreFinder's label, and the Starship machinery on it (starfish's captains, the Starship components, the Pfam captain-family genes).
 *
 * The join of the two gene lists is `stepZeroGenes` of `utils/annotationRecord.ts` (the one reader of a gene's BGC Annotate summary); this file adds what BGC Mining records of
 * each gene and of the sequence. Nothing is computed beyond that join and counts of it, and nothing is inferred (T125): a detector, a label or a mark the record does not hold is
 * absent, a dataset whose BGC Mining report predates the genes outside the BGCs says so in the existing words (`OUTSIDE_GENES_NOT_RECORDED`) and lists none, a BGC that is the
 * whole sequence (`utils/wholeSequence.ts`, the one reader) is a unit of analysis and never a detection. A dataset whose input did not come from Gene Prediction gives
 * `not_applicable`: no view draws anything new for a genome.
 *
 * Pure: types and the readers above, so `sequenceGenes.test.mjs` runs it without a browser.
 */
import type { ConsolidatedBGC, ConsolidatedSampleReport, DetectorType, GeneFeature } from '../types/bgc';
import { formatToolDisplayName } from './colorScales.ts';
import { detectorTypeGlossary } from './evidenceTier.ts';
import { isAnnotatorTool } from './detectorTools.ts';
import {
  corefinderCell,
  corefinderHeading,
  stepZeroGenes,
  type CorefinderLabels,
  type CorefinderSequenceView,
  type StepZeroGene,
  type StepZeroGenesView,
} from './annotationRecord.ts';
import { captainWords, type CaptainWords } from './captainOrientation.ts';
import { genePredictionSummary, readsStepZeroOutput, starshipComponentsOfDataset } from './genePrediction.ts';
import { strandMark } from './geneStrand.ts';
import { spanWords, type ComponentRow } from './starshipComponents.ts';
import { BGC_ANNOTATE, GENE_PREDICTION, stepTitle } from './steps.ts';
import { WHOLE_SEQUENCE_TAG, wholeSequenceView } from './wholeSequence.ts';

type SequenceReport = Pick<ConsolidatedSampleReport, 'bgcs' | 'genes_outside_bgcs' | 'metadata' | 'starfish_captains' | 'starship_captain_candidates' | 'starship_components'>;

/** A Starship mark on a gene: the starfish captain, a Starship component or a Pfam captain-family gene, as the record holds it. */
export interface SequenceMark {
  kind: 'captain' | 'component' | 'family_domain';
  /** `Captain prometheusFam`, `myb component`, `Captain-family domain DUF3435` */
  text: string;
  /** The component's state on the gene, when it has one. */
  state: { key: string; word: string } | null;
}

export interface SequenceGeneRow {
  locusTag: string;
  start: number;
  end: number;
  strand: number;
  /** `622–3,185 (+)` */
  span: string;
  /** The consolidated BGCs that list the gene; `[]`: it lies in no BGC. */
  bgcIds: string[];
  /** Every BGC that lists it is the whole-sequence BGC no detector called. */
  wholeSequenceOnly: boolean;
  /** The BGC Mining detectors that put the gene inside one of their predictions (display names); `[]` for a gene in no BGC or in the whole-sequence BGC. */
  detectors: string[];
  /** What the gene's CoreFinder cell prints (`corefinderCell`: its label; the run's scope is the column heading's); `null` where it labelled none. */
  corefinder: string | null;
  marks: SequenceMark[];
}

/** A BGC drawn as a band over the sequence. */
export interface SequenceBand {
  id: string;
  start: number;
  end: number;
  /** The BGC is the whole sequence, which no detector called. */
  whole: boolean;
  /** The id, or the whole-sequence words for the whole-sequence BGC. */
  label: string;
}

export interface SequenceCounts {
  total: number;
  /** Genes a detected BGC lists. */
  inBgcs: number;
  /** Genes only the whole-sequence BGC lists. */
  inWhole: number;
  outside: number;
}

export type SequenceGenesView =
  | { state: 'not_applicable' }
  | { state: 'not_recorded'; note: string }
  | {
      state: 'genes';
      sequenceId: string;
      length: number;
      /** `The sequence: 35 genes (1 in BGCs, 34 outside every BGC)` */
      heading: string;
      counts: SequenceCounts;
      /** `No BGC detected: 0 of 30 genes in a detected BGC` when no BGC Mining detector called a BGC on the sequence (the whole-sequence BGC of T589, or none, is no detection); `null` when one did. */
      noBgcDetected: string | null;
      rows: SequenceGeneRow[];
      bands: SequenceBand[];
      /** The CoreFinder column's heading: the scope of the run is said here once (`CoreFinder (whole sequence)`). */
      corefinderHeading: string;
      corefinder: CorefinderSequenceView;
      captainWords: CaptainWords;
    };

const GENE_PREDICTION_TITLE = stepTitle(GENE_PREDICTION);
const BGC_ANNOTATE_TITLE = stepTitle(BGC_ANNOTATE);

const plural = (n: number, one: string, many: string): string => `${n.toLocaleString('en-US')} ${n === 1 ? one : many}`;

/** `1 in BGCs, 34 outside every BGC`: only the parts that have a gene, the whole-sequence BGC worded as a unit of analysis and not a detection. */
export function splitWords(counts: SequenceCounts): string {
  const parts: string[] = [];
  if (counts.inBgcs > 0) parts.push(`${counts.inBgcs.toLocaleString('en-US')} in BGCs`);
  if (counts.inWhole > 0) parts.push(`${counts.inWhole.toLocaleString('en-US')} in the whole-sequence BGC, which no detector called`);
  if (counts.outside > 0) parts.push(`${counts.outside.toLocaleString('en-US')} outside every BGC`);
  return parts.join(', ');
}

const countsOf = (genes: ReadonlyArray<{ bgcIds: readonly string[] }>, wholeIds: ReadonlySet<string>): SequenceCounts => {
  const wholeOnly = (ids: readonly string[]): boolean => ids.length > 0 && ids.every((id) => wholeIds.has(id));
  return {
    total: genes.length,
    inBgcs: genes.filter((gene) => gene.bgcIds.length > 0 && !wholeOnly(gene.bgcIds)).length,
    inWhole: genes.filter((gene) => wholeOnly(gene.bgcIds)).length,
    outside: genes.filter((gene) => gene.bgcIds.length === 0).length,
  };
};

const wholeSequenceIds = (bgcs: readonly ConsolidatedBGC[]): Set<string> =>
  new Set(bgcs.filter((bgc) => wholeSequenceView(bgc) !== null).map((bgc) => bgc.consolidated_id));

const detectorsOf = (gene: GeneFeature): string[] => {
  const support = gene.detector_support;
  const names =
    support !== undefined && support !== null
      ? support.detectors.map((detector) => detector.tool_name)
      : (gene.origins ?? []).map((origin) => origin.tool_name).filter((name) => !isAnnotatorTool(name));
  return [...new Set(names.map(formatToolDisplayName))];
};

/** One detector type behind a gene (T467), as the record gives it: the code as it is, its glossary entry and the tools of that type. */
export interface GeneDetectorTypeView {
  /** `rule_hmm`, `curated_homology`, `learned`, `promoter`, `anchor`, or a code this build does not know, shown as recorded. */
  code: string;
  /** The Help page's glossary entry of the code (`Detector type: antiSMASH (profile-HMM rules).`); `null` for a code this build does not know. */
  glossary: string | null;
  /** The display names of the tools that gave the gene this type; `[]` when the record lists the type and no tool for it. */
  tools: string[];
}

/** The BGC Mining detectors that put one gene inside one of their predictions (T467, board decision 84), by type. */
export interface GeneDetectorSupportView {
  types: GeneDetectorTypeView[];
  /** The display names of detectors the support rule does not classify (`detector_type` null); they count nowhere. */
  unclassified: string[];
}

const DETECTOR_TYPE_ORDER: readonly string[] = ['rule_hmm', 'curated_homology', 'learned', 'promoter', 'anchor'];

/**
 * The detector support of a gene (`GeneFeature.detector_support`, T443 a), for the evidence drawer's line (T467, board decision 84, option B):
 * the type codes as recorded, in the order of the glossary (`rule_hmm` to `anchor`; a code this build does not know after them), each with the tools
 * that gave it. `null` draws nothing (decision 73): a gene whose support is not recorded (a report written before T443) and a gene no detector
 * predicted (an envelope gene that only overlaps its edge, or a gene outside every BGC) have no detector to name. Read here and nowhere else, like the
 * detector names of the Gene Prediction sequence table (`detectorsOf`).
 */
export function geneDetectorSupport(gene: Pick<GeneFeature, 'detector_support'>): GeneDetectorSupportView | null {
  const support = gene.detector_support;
  if (support === undefined || support === null || !Array.isArray(support.detectors) || support.detectors.length === 0) return null;
  const detectors = support.detectors;
  const recorded = new Set<string>([...(support.support_types ?? []), ...detectors.flatMap((detector) => (detector.detector_type ? [detector.detector_type] : []))]);
  const rank = (code: string): number => {
    const at = DETECTOR_TYPE_ORDER.indexOf(code);
    return at < 0 ? DETECTOR_TYPE_ORDER.length : at;
  };
  const types = [...recorded]
    .sort((a, b) => rank(a) - rank(b) || a.localeCompare(b))
    .map((code) => ({
      code,
      glossary: DETECTOR_TYPE_ORDER.includes(code) ? detectorTypeGlossary(code as DetectorType) : null,
      tools: [...new Set(detectors.filter((detector) => detector.detector_type === code).map((detector) => formatToolDisplayName(detector.tool_name)))],
    }));
  const unclassified = [...new Set(detectors.filter((detector) => !detector.detector_type).map((detector) => formatToolDisplayName(detector.tool_name)))];
  return { types, unclassified };
}

/** The flag Gene Prediction records on a gene model that one predictor proposed and no intact protein alignment supports (T783; `GenePredictionGeneFlag`, rule GP-18). */
export const SINGLE_SOURCE_MODEL_FLAG = 'single_source_model';
/** What the evidence drawer's "Gene model" line says of it. */
export const SINGLE_SOURCE_MODEL_WORD = 'Single-source model';

/** The Gene Prediction flag a gene's evidence drawer draws (T783): the code as recorded and the words. */
export interface GeneModelFlagView {
  code: typeof SINGLE_SOURCE_MODEL_FLAG;
  word: typeof SINGLE_SOURCE_MODEL_WORD;
}

/**
 * The gene model flag of a gene (`GeneFeature.gene_prediction_flags`, T783, the one reader): the view when Gene Prediction flagged the gene `single_source_model`, `null` otherwise, so
 * the drawer draws a line only where there is something to name (decision 73). A gene whose flags the report does not record (`null` or absent: a genome input, or a report written before
 * the flags) and a gene it records with no flag are both `null`; the flag is derived by Gene Prediction from the support counts it records, and the browser derives nothing.
 */
export function geneModelFlag(gene: Pick<GeneFeature, 'gene_prediction_flags'>): GeneModelFlagView | null {
  const flags = gene.gene_prediction_flags;
  if (!Array.isArray(flags) || !flags.includes(SINGLE_SOURCE_MODEL_FLAG)) return null;
  return { code: SINGLE_SOURCE_MODEL_FLAG, word: SINGLE_SOURCE_MODEL_WORD };
}

function marksByGene(report: SequenceReport, words: CaptainWords): Map<string, SequenceMark[]> {
  const marks = new Map<string, SequenceMark[]>();
  const add = (locusTag: string, mark: SequenceMark) => marks.set(locusTag, [...(marks.get(locusTag) ?? []), mark]);
  const componentsView = starshipComponentsOfDataset(report);
  const components: ComponentRow[] = componentsView.state === 'rows' ? componentsView.rows : [];
  const stateOf = (row: ComponentRow) => ({ key: row.state, word: row.stateWord });
  const captainGenes = new Set<string>();
  for (const captain of [...(report.starfish_captains ?? [])].sort((a, b) => a.start - b.start || a.end - b.end)) {
    if (captainGenes.has(captain.gene_id)) continue;
    captainGenes.add(captain.gene_id);
    const yr = components.find((row) => row.family === 'tyr' && row.gene === captain.gene_id) ?? null;
    add(captain.gene_id, {
      kind: 'captain',
      text: captain.captain_family ? `${words.Singular} ${captain.captain_family}` : `${words.Singular}, no family hit`,
      state: yr === null ? null : stateOf(yr),
    });
  }
  for (const row of components) {
    if (row.gene === null || (row.family === 'tyr' && captainGenes.has(row.gene))) continue;
    add(row.gene, { kind: 'component', text: `${row.family} component`, state: stateOf(row) });
  }
  for (const candidate of report.starship_captain_candidates ?? []) {
    if (marks.has(candidate.locus_tag)) continue;
    add(candidate.locus_tag, { kind: 'family_domain', text: `Captain-family domain${candidate.profile ? ` ${candidate.profile}` : ''}`, state: null });
  }
  return marks;
}

function rowOf(entry: StepZeroGene, wholeIds: ReadonlySet<string>, labels: CorefinderLabels, marks: ReadonlyMap<string, SequenceMark[]>): SequenceGeneRow {
  const { gene, bgcIds } = entry;
  const detected = bgcIds.filter((id) => !wholeIds.has(id));
  return {
    locusTag: gene.locus_tag,
    start: gene.start,
    end: gene.end,
    strand: gene.strand,
    span: `${spanWords(gene.start, gene.end)} (${strandMark(gene.strand)})`,
    bgcIds: [...bgcIds],
    wholeSequenceOnly: bgcIds.length > 0 && detected.length === 0,
    detectors: detected.length > 0 ? detectorsOf(gene) : [],
    corefinder: corefinderCell(gene, labels),
    marks: marks.get(gene.locus_tag) ?? [],
  };
}

/** The BGC Mining page's view of the sequence: every gene Gene Prediction kept, the BGCs as bands, the Starship machinery on them. */
export function sequenceGenesView(report: SequenceReport | null | undefined): SequenceGenesView {
  if (!report) return { state: 'not_applicable' };
  const all: StepZeroGenesView = stepZeroGenes(report, readsStepZeroOutput(report));
  if (all.state !== 'genes') return all;
  const bgcs: readonly ConsolidatedBGC[] = report.bgcs ?? [];
  const wholeIds = wholeSequenceIds(bgcs);
  const words = captainWords(report);
  const marks = marksByGene(report, words);
  const rows = all.genes.map((entry) => rowOf(entry, wholeIds, all.labels, marks));
  const summary = genePredictionSummary(report);
  const sequenceId = summary?.input_record_id ?? all.genes[0]?.scaffold ?? '';
  const bands: SequenceBand[] = bgcs
    .filter((bgc) => sequenceId === '' || bgc.scaffold === sequenceId)
    .map((bgc) => ({
      id: bgc.consolidated_id,
      start: bgc.max_start,
      end: bgc.max_end,
      whole: wholeIds.has(bgc.consolidated_id),
      label: wholeIds.has(bgc.consolidated_id) ? WHOLE_SEQUENCE_TAG : bgc.consolidated_id,
    }))
    .sort((a, b) => a.start - b.start || a.end - b.end);
  const counts = countsOf(rows, wholeIds);
  const farthest = Math.max(0, ...rows.map((row) => row.end), ...bands.map((band) => band.end));
  const split = splitWords(counts);
  const detected = bgcs.filter((bgc) => !wholeIds.has(bgc.consolidated_id)).length;
  return {
    state: 'genes',
    noBgcDetected: detected === 0 ? `No BGC detected: 0 of ${plural(counts.total, 'gene', 'genes')} in a detected BGC` : null,
    sequenceId,
    length: summary?.input_length_bp ?? farthest,
    heading: `The sequence: ${plural(counts.total, 'gene', 'genes')}${split === '' ? '' : ` (${split})`}`,
    counts,
    rows,
    bands,
    corefinderHeading: corefinderHeading(all.labels),
    corefinder: all.corefinder,
    captainWords: words,
  };
}

// ---------------------------------------------------------------------------------------------------------------------
// The count line of BGC Annotate's step page (T640)
// ---------------------------------------------------------------------------------------------------------------------

/** How many locus tags a warning names before it says how many more there are. */
export const NAMED_TAGS_MAX = 10;

const named = (tags: readonly string[]): string =>
  tags.length <= NAMED_TAGS_MAX ? tags.join(', ') : `${tags.slice(0, NAMED_TAGS_MAX).join(', ')} and ${(tags.length - NAMED_TAGS_MAX).toLocaleString('en-US')} more`;

export interface GeneCountView {
  /** `Gene Prediction kept 35 genes; BGC Annotate annotated 35 (1 in BGCs, 34 outside every BGC); CoreFinder labelled 35.` */
  line: string;
  /** A shortfall, worded from the record and naming the locus tags it knows. */
  warnings: string[];
}

/**
 * The line at the top of BGC Annotate's step page that reconciles the counts of a Gene Prediction dataset: the genes Gene Prediction kept (the summary's `gene_count`), the genes
 * the dataset lists with a BGC Annotate summary of their own (the genes of the BGCs and the genes outside every BGC), and the genes CoreFinder labelled. A count that falls short
 * is a warning naming the locus tags the dataset can name (a gene with no summary, a gene with no label); a gene Gene Prediction kept that the dataset does not list at all has no
 * name here, only the two counts. `null` for a dataset that did not come through Gene Prediction or whose report predates the genes outside the BGCs (the page says that itself).
 */
export function geneCountView(report: SequenceReport | null | undefined): GeneCountView | null {
  if (!report) return null;
  const all = stepZeroGenes(report, readsStepZeroOutput(report));
  if (all.state !== 'genes') return null;
  const kept = genePredictionSummary(report)?.gene_count ?? null;
  const total = all.genes.length;
  // the parenthesis splits the genes that carry a summary, so it adds up to the number it follows
  const unsummarised = new Set(all.withoutSummary);
  const counts = countsOf(all.genes.filter((row) => !unsummarised.has(row.gene.locus_tag)), wholeSequenceIds(report.bgcs ?? []));
  const split = splitWords(counts);
  const line =
    `${kept === null ? '' : `${GENE_PREDICTION_TITLE} kept ${plural(kept, 'gene', 'genes')}; `}${BGC_ANNOTATE_TITLE} annotated ${all.annotated.toLocaleString('en-US')}` +
    `${split === '' ? '' : ` (${split})`}; CoreFinder labelled ${all.labelled.toLocaleString('en-US')}.`;
  const warnings: string[] = [];
  if (kept !== null && kept !== total) warnings.push(`${GENE_PREDICTION_TITLE} kept ${plural(kept, 'gene', 'genes')} and this dataset lists ${total.toLocaleString('en-US')}.`);
  if (all.withoutSummary.length > 0) {
    warnings.push(`${BGC_ANNOTATE_TITLE} has no summary of ${plural(all.withoutSummary.length, 'gene', 'genes')}: ${named(all.withoutSummary)}.`);
  }
  if (all.corefinder.state === 'ran' && all.withoutLabel.length > 0) {
    warnings.push(`CoreFinder gave no label to ${plural(all.withoutLabel.length, 'gene', 'genes')}: ${named(all.withoutLabel)}.`);
  }
  return { line, warnings };
}
