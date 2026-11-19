/**
 * The rows of the figure "How the kept gene models are supported" (T801; the function `support_figure` of `docs/redesign/tools/build_sections.py`, `docs/redesign/proposal.md` section 6.15, rule GP-18).
 *
 * `utils/genePrediction.ts` `geneSupportView` reads the producer's per-gene facts (T790: the predictors that proposed the very gene model, the intact protein alignments, the host-genome
 * model, the curation, the flags, and the verdict of `weak_gene_model.py`'s one function) and orders the genes, the weakest first. This file decides WHICH ROWS the figure has and what each
 * gene's cell of a row is; `components/dashboard/starship/SupportFigure.tsx` draws them. A cell says what the producer recorded: a count the report does not record is "not recorded"
 * (hatched), never an empty cell and never a zero; a row no gene has anything in is not drawn.
 *
 * Pure: `supportFigure.test.mjs` runs it over the real support lists of the two Starships of the approved pages.
 */
import type { GeneSupportRow, GeneSupportView } from './genePrediction.ts';

type Recorded = Extract<GeneSupportView, { state: 'recorded' }>;

/** The curation of a kept gene (`CurationKind`) each with the colour of its mark; one mark for each kind, 3:1 or more against a card with the outline every mark draws. */
export const CURATION_TONES: Readonly<Record<string, string>> = {
  supported_rescue: '#2563eb',
  single_source: '#9ca3af',
  homology_projected: '#65a30d',
  family_domain_choice: '#9333ea',
  host_recovered: '#0ea5e9',
  host_corrected: '#4338ca',
  host_confirmed: '#c026d3',
  host_model_conflict: '#475569',
};

/** The intact protein alignments in three shades: 1 to 9, 10 to 99, 100 or more. */
export const ALIGNMENT_STEPS: readonly { from: number; step: 1 | 2 | 3; words: string }[] = [
  { from: 1, step: 1, words: '1 to 9' },
  { from: 10, step: 2, words: '10 to 99' },
  { from: 100, step: 3, words: '100 or more' },
];

/** The shade of a count of intact alignments; `null` for none. */
export function alignmentStep(count: number): 1 | 2 | 3 | null {
  return [...ALIGNMENT_STEPS].reverse().find((s) => count >= s.from)?.step ?? null;
}

/** The other flags of a kept gene, each a row when some gene carries it (the names are shorter than the producer's sentences, which are the tooltips of the Gene Prediction page). */
export const MODEL_FLAG_ROWS: readonly { flag: string; words: string; tone: string }[] = [
  { flag: 'single_source', words: 'Only predictor with a model here', tone: '#f59e0b' },
  { flag: 'possible_truncation_at_lesion', words: 'Possibly truncated at a lesion', tone: '#ea580c' },
  { flag: 'lesion_in_intron', words: 'Lesion in one of its introns', tone: '#ca8a04' },
  { flag: 'boundary_partial', words: 'Cut by the end of the sequence', tone: '#64748b' },
  { flag: 'ambiguous_residues', words: 'Codon with an ambiguity code', tone: '#64748b' },
];

/** A cell of the verdict row. */
export type VerdictCell = 'weak' | 'ok' | 'na';

export type SupportRow =
  | { kind: 'verdict'; name: string; cells: VerdictCell[] }
  /** `height` is a percent of the tallest column; `null` is a count the report does not record. */
  | { kind: 'steps'; name: string; cells: ({ height: number; zero: boolean } | null)[] }
  | { kind: 'dots'; name: string; tool: string; cells: boolean[] }
  /** `step` is the shade, `null` an alignment count of 0 and `'na'` a count the report does not record. */
  | { kind: 'alignments'; name: string; cells: (1 | 2 | 3 | null | 'na')[] }
  | { kind: 'marks'; name: string; cells: (string | null)[] }
  | { kind: 'gap' };

export interface SupportModel {
  rows: SupportRow[];
  /** The tallest column of the predictors-agreeing row, in predictors. */
  top: number;
  /** The shades some gene uses, the curations some gene carries, and whether a count is missing: what the legend names. */
  shades: number[];
  curations: string[];
  anyNotRecorded: boolean;
  anyNotAssessed: boolean;
}

/** Does a host-genome model stand behind the gene, or was one outweighed by the prediction? (the producer's `host_supported`, and the conflict the curation records). */
const hostMark = (gene: GeneSupportRow): string | null => (gene.hostSupported || gene.curation === 'host_model_conflict' ? (CURATION_TONES[gene.curation ?? ''] ?? CURATION_TONES.host_confirmed) : null);

/** The rows of the figure, in order, and what its legend must say. `hostUsed`: the run used host-genome models, so the row of the host model is drawn. */
export function supportModel(view: Recorded, hostUsed: boolean): SupportModel {
  const genes = view.genes;
  const top = Math.max(view.predictors.length, ...genes.map((gene) => gene.predictorsAgreeing ?? 0), 1);
  const rows: SupportRow[] = [];
  rows.push({ kind: 'verdict', name: 'Gene model', cells: genes.map((gene) => (gene.verdict === 'weak' ? 'weak' : gene.verdict === 'not_assessed' ? 'na' : 'ok')) });
  rows.push({
    kind: 'steps',
    name: 'Predictors agreeing',
    cells: genes.map((gene) => (gene.predictorsAgreeing === null ? null : { height: (gene.predictorsAgreeing / top) * 100, zero: gene.predictorsAgreeing === 0 })),
  });
  for (const predictor of view.predictors) rows.push({ kind: 'dots', name: predictor.label, tool: predictor.tool, cells: genes.map((gene) => gene.sources.includes(predictor.tool)) });
  rows.push({ kind: 'gap' });
  rows.push({ kind: 'alignments', name: 'Intact protein alignments', cells: genes.map((gene) => (gene.alignmentsIntact === null ? 'na' : alignmentStep(gene.alignmentsIntact))) });
  if (hostUsed) rows.push({ kind: 'marks', name: 'Host-genome model', cells: genes.map(hostMark) });
  const curations = Object.keys(CURATION_TONES).filter((kind) => genes.some((gene) => gene.curation === kind));
  if (curations.length > 0) rows.push({ kind: 'marks', name: 'Curation', cells: genes.map((gene) => (gene.curation !== null && gene.curation in CURATION_TONES ? CURATION_TONES[gene.curation] : null)) });
  rows.push({ kind: 'gap' });
  for (const { flag, words, tone } of MODEL_FLAG_ROWS) {
    if (genes.some((gene) => gene.flags.includes(flag))) rows.push({ kind: 'marks', name: words, cells: genes.map((gene) => (gene.flags.includes(flag) ? tone : null)) });
  }
  return {
    rows,
    top,
    shades: ALIGNMENT_STEPS.filter(({ step }) => genes.some((gene) => gene.alignmentsIntact !== null && alignmentStep(gene.alignmentsIntact) === step)).map(({ step }) => step),
    curations,
    anyNotRecorded: genes.some((gene) => gene.alignmentsIntact === null || gene.predictorsAgreeing === null),
    anyNotAssessed: genes.some((gene) => gene.verdict === 'not_assessed'),
  };
}

/** What a column says when it is hovered: the gene, its place, who proposed it, its alignments, its curation and the verdict, in words (the tooltip of the verdict and the predictors row). */
export function geneSupportWords(gene: GeneSupportRow, labelOf: ReadonlyMap<string, string>, curationWords: Readonly<Record<string, string>>): string {
  const proposers = gene.sources.flatMap((tool) => labelOf.get(tool) ?? []);
  const others = gene.sources.filter((tool) => !labelOf.has(tool)).map((tool) => (tool === 'host_models' ? 'a host-genome model' : tool === 'homology_projected' ? 'a related-species projection' : tool.replace(/_/g, ' ')));
  const made = `${proposers.length > 0 ? `proposed by ${proposers.join(', ')}` : 'proposed by no predictor'}${others.length > 0 ? `; from ${others.join(' and ')}` : ''}`;
  const intact = gene.alignmentsIntact;
  const verdict = gene.verdict === 'weak' ? 'weak gene model' : gene.verdict === 'not_assessed' ? 'not assessed: the report records no count' : 'not weak';
  const curation = gene.curation !== null && curationWords[gene.curation] !== undefined ? `; ${curationWords[gene.curation].toLowerCase()}` : '';
  const alignments = intact === null ? 'alignment count not recorded' : `${intact.toLocaleString('en-US')} intact protein alignment${intact === 1 ? '' : 's'}`;
  return `${gene.locusTag}, ${gene.start.toLocaleString('en-US')} to ${gene.end.toLocaleString('en-US')} bp: ${made}; ${alignments}${curation}; ${verdict}`;
}
