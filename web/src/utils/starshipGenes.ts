/**
 * The Starship's `Genes` view, as data (T803, `docs/redesign/proposal.md` §6.4 and §6.5, mock-up `a7`): every gene Gene Prediction kept, in one table, in place of the two gene tables the
 * sequence had (BGC Mining's, with the detectors and the Starship marks, and BGC Annotate's, with the roles and the evidence).
 *
 * This file joins what the two readers already give and adds the three decisions the view needs; nothing is read from the record here:
 *
 * - THE ROWS: `stepZeroGenes` (`utils/annotationRecord.ts`, the one join of the genes of the clusters and the genes outside every cluster, with each gene's BGC Annotate summary and CoreFinder
 *   label, which only a gene of a detected cluster has) and `sequenceGenesView` (`utils/sequenceGenes.ts`: the detectors that put a gene inside a cluster and the Starship marks on it). The weak-model flag is `geneModelFlag`'s, the one
 *   reader of `gene_prediction_flags`.
 * - THE COLUMNS: a column nothing fills is not drawn. `Cluster and detectors` exists only when a detector called a cluster (a Starship none did has no cluster to name);
 *   `CoreFinder` and `Starship` only when some gene has a value.
 * - THE CHOICES: which table (all the genes, or the ones outside every cluster: `genes`), the filter (`q`), the page (`page`) and the open gene (`gene`) are the address's
 *   (`utils/viewRoute.ts`, T799). `shownGenes` applies them: a gene named by the address on no page the address chose is brought to the page that holds it, so the link of the
 *   dashboard's map (`genes?gene=<locus tag>`) opens on it.
 *
 * Pure: types and the readers above, so `starshipGenes.test.mjs` runs it over real records without a browser.
 */
import type { ConsolidatedSampleReport, GeneFeature } from '../types/bgc';
import { geneCorefinderLabel, geneProductMatches, geneSymbol, stepZeroGenes, type AllGenesScope } from './annotationRecord.ts';
import { captainWords, type CaptainWords } from './captainOrientation.ts';
import { genePredictionSummary, readsStepZeroOutput } from './genePrediction.ts';
import { geneModelFlag, sequenceGenesView, type GeneModelFlagView, type SequenceMark } from './sequenceGenes.ts';

type GenesReport = Pick<ConsolidatedSampleReport, 'bgcs' | 'genes_outside_bgcs' | 'metadata' | 'starfish_captains' | 'starship_captain_candidates' | 'starship_components'>;

/** Genes per page of the table: the Starships of the batch have 20 to about 400 genes, so most are one page and the largest four. */
export const GENES_PAGE_SIZE = 100;

/**
 * The window in which the gene table's header sticks and its region does not scroll sideways: at least 1280 px wide and more than 500 px high (the app's one short-window query, the
 * sticky header's, `index.css`). `index.css` spells the same query for the rules; a test keeps the two equal.
 */
export const GENES_TABLE_WIDE_QUERY = '(min-width: 1280px) and (min-height: 501px)';

/** The columns of the gene table, in the order the table draws them. */
export type GenesColumn = 'gene' | 'product' | 'role' | 'class' | 'where' | 'virulence' | 'resistance' | 'cluster' | 'corefinder' | 'starship';

/** What each column asks for, in shares: the gene's locus tag fits its share at 1280 px, the product and the protein class are the long texts. */
const COLUMN_WEIGHTS: Readonly<Record<GenesColumn, number>> = { gene: 15, product: 20, role: 16, class: 12, where: 12, virulence: 10, resistance: 10, cluster: 9, corefinder: 11, starship: 11 };

/**
 * The width of each drawn column as a percentage of the table, so the columns drawn always add up to the whole (a column that is not drawn gives its share to the others). In the window where the
 * header sticks (`GENES_TABLE_WIDE_QUERY`) the table has a fixed layout and no sideways scroll, so it must fit whatever columns it has; the percentages are what lets seven columns or ten share a
 * 1,216 px table without one of them making the page wider.
 */
export function columnWidths(columns: readonly GenesColumn[]): Record<string, number> {
  const total = columns.reduce((sum, column) => sum + COLUMN_WEIGHTS[column], 0);
  return Object.fromEntries(columns.map((column) => [column, Math.round((COLUMN_WEIGHTS[column] / total) * 1000) / 10]));
}

/** What each column of the table holds, in the words of the table's caption (T827: the caption lists the columns that are drawn, never a column the table has no value for). */
const CAPTION_WORDS: Readonly<Record<GenesColumn, string>> = {
  gene: 'locus tag',
  product: 'product',
  role: 'role and evidence level',
  class: 'protein class and integrity',
  where: 'localization and secretion',
  virulence: 'virulence',
  resistance: 'resistance',
  cluster: 'cluster',
  corefinder: 'CoreFinder label',
  starship: 'Starship machinery',
};

/** The table's caption for the columns it draws, in their order: "Every gene Gene Prediction kept on the sequence, in coordinate order, with its locus tag, product and role and evidence level". */
export function genesTableCaption(drawn: readonly GenesColumn[]): string {
  const words = drawn.map((column) => CAPTION_WORDS[column]);
  const list = words.length < 2 ? words.join('') : `${words.slice(0, -1).join(', ')} and ${words[words.length - 1]}`;
  return `Every gene Gene Prediction kept on the sequence, in coordinate order, with its ${list}`;
}

/** The words of the weak-model flag in a row (the evidence drawer's line has the term `Gene model`): the flag's own word and what it flags. */
export const weakModelWords = (flag: GeneModelFlagView): string => `${flag.word} model`;

/** One gene of the table. */
export interface StarshipGeneRow {
  gene: GeneFeature;
  locusTag: string;
  /** The clusters (BGCs a detector called) that list the gene, as ids; `[]`: the gene lies in no cluster. */
  clusterIds: string[];
  /** The BGC Mining detectors that put the gene inside a detected cluster (display names). */
  detectors: string[];
  /** CoreFinder's label of the gene; `null` where it labelled none (a gene outside every cluster is none). */
  corefinder: string | null;
  /** The starfish captain, the Starship components and the Pfam captain-family domains on the gene. */
  marks: SequenceMark[];
  /** Gene Prediction's flag on the gene's model (`weak_gene_model`), or `null`. */
  modelFlag: GeneModelFlagView | null;
}

export type StarshipGenesView =
  /** The dataset did not come through Gene Prediction: it has no Starship's genes. */
  | { state: 'not_applicable' }
  /** The report predates the record of the genes outside the clusters: the genes of the clusters alone were annotated, and the record says so. */
  | { state: 'not_recorded'; note: string }
  | {
      state: 'genes';
      /** The sequence Gene Prediction analysed and its length when the Gene Prediction record gives it. */
      sequenceId: string;
      lengthBp: number | null;
      rows: StarshipGeneRow[];
      /** The genes no BGC lists (`genes=outside`), and the genes a detected cluster lists. */
      outsideCount: number;
      inClusterCount: number;
      /** The table of every gene, as BGC Annotate's gene readers take it (`geneAnnotation`, `geneColumns`): the BGCs of each gene and the key of its evidence rows. */
      scope: AllGenesScope;
      /** A detector called a cluster: the `Cluster and detectors` column is drawn. */
      showClusterColumn: boolean;
      showCorefinderColumn: boolean;
      showStarshipColumn: boolean;
      captainWords: CaptainWords;
    };

/** The Starship's genes of a dataset: every gene Gene Prediction kept, with what the two gene tables of the sequence said of each. */
export function starshipGenesView(report: GenesReport | null | undefined): StarshipGenesView {
  if (!report) return { state: 'not_applicable' };
  const all = stepZeroGenes(report, readsStepZeroOutput(report));
  if (all.state !== 'genes') return all;
  const sequence = sequenceGenesView(report);
  const detail = new Map(sequence.state === 'genes' ? sequence.rows.map((row) => [row.locusTag, row] as const) : []);
  const rows: StarshipGeneRow[] = all.genes.map((entry) => {
    const found = detail.get(entry.gene.locus_tag);
    return {
      gene: entry.gene,
      locusTag: entry.gene.locus_tag,
      clusterIds: [...entry.bgcIds],
      detectors: found?.detectors ?? [],
      corefinder: geneCorefinderLabel(entry.gene),
      marks: found?.marks ?? [],
      modelFlag: geneModelFlag(entry.gene),
    };
  });
  const summary = genePredictionSummary(report);
  return {
    state: 'genes',
    sequenceId: summary?.input_record_id ?? all.genes[0]?.scaffold ?? '',
    lengthBp: summary?.input_length_bp ?? null,
    rows,
    outsideCount: rows.filter((row) => row.clusterIds.length === 0).length,
    inClusterCount: rows.filter((row) => row.clusterIds.length > 0).length,
    scope: all.scope,
    showClusterColumn: rows.some((row) => row.clusterIds.length > 0),
    showCorefinderColumn: rows.some((row) => row.corefinder !== null),
    showStarshipColumn: rows.some((row) => row.marks.length > 0),
    captainWords: captainWords(report),
  };
}

/** `BGC_001` of `BGC_001_SSB000683.1`: the counter and its part letter, which name a cluster within one sample (the full id is the link's name and tooltip). */
export function shortClusterId(id: string): string {
  const match = /^(BGC_\d+[a-z]?)(?:_|$)/.exec(id);
  return match ? match[1] : id;
}

/** The table a view shows: every gene, or the genes no BGC lists. */
export type GenesTable = 'all' | 'outside';

/** What the address chose for the table, as `useViewChoices` reads it. */
export interface GenesChoice {
  table: GenesTable;
  /** The filter, as typed; matched without regard to case and surrounding blanks. */
  q: string;
  /** The page the address names, from 1; `null` when it names none. */
  page: number | null;
  /** The locus tag of the gene whose evidence is open, or `''`. */
  gene: string;
}

/** The part of the rows the table draws. */
export interface ShownGenes {
  /** The number of genes of the chosen table, before the filter. */
  chosenCount: number;
  /** The rows of the chosen table that match the filter, in coordinate order. */
  matching: StarshipGeneRow[];
  /** The rows of the page. */
  pageRows: StarshipGeneRow[];
  /** The page shown and the number of pages, from 1. */
  page: number;
  pages: number;
  /** The 1-based numbers of the first and last row of the page among the matching ones; `0` and `0` for none. */
  first: number;
  last: number;
}

/** A row matches a word when its locus tag, gene name, product, cluster id or Starship mark has it (case does not matter). */
export function rowMatches(row: StarshipGeneRow, term: string): boolean {
  const needle = term.trim().toLowerCase();
  if (needle === '') return true;
  return (
    row.locusTag.toLowerCase().includes(needle) ||
    (geneSymbol(row.gene)?.name ?? '').toLowerCase().includes(needle) ||
    geneProductMatches(row.gene, needle) ||
    row.clusterIds.some((id) => id.toLowerCase().includes(needle)) ||
    row.marks.some((mark) => mark.text.toLowerCase().includes(needle))
  );
}

/**
 * The rows the address asks for: the chosen table, filtered, and one page of it. A page past the end is the last page. When the address names a gene and no page, the page that holds the gene
 * is shown (a link to a gene, `genes?gene=<locus tag>`, opens where the gene is); a page the address names is respected.
 */
export function shownGenes(rows: readonly StarshipGeneRow[], choice: GenesChoice, pageSize: number = GENES_PAGE_SIZE): ShownGenes {
  const chosen = choice.table === 'outside' ? rows.filter((row) => row.clusterIds.length === 0) : rows;
  const matching = chosen.filter((row) => rowMatches(row, choice.q));
  const pages = Math.max(1, Math.ceil(matching.length / pageSize));
  const atGene = choice.gene === '' ? -1 : matching.findIndex((row) => row.locusTag === choice.gene);
  const wanted = choice.page ?? (atGene >= 0 ? Math.floor(atGene / pageSize) + 1 : 1);
  const page = Math.min(Math.max(1, wanted), pages);
  const pageRows = matching.slice((page - 1) * pageSize, page * pageSize);
  return { chosenCount: chosen.length, matching, pageRows, page, pages, first: pageRows.length === 0 ? 0 : (page - 1) * pageSize + 1, last: pageRows.length === 0 ? 0 : (page - 1) * pageSize + pageRows.length };
}

const n = (value: number): string => value.toLocaleString('en-US');

/** `Showing 58 of 58 genes`; `Showing 101–200 of 387 genes` when the table is paged; `Showing 3 of 58 genes` and `Showing 1–100 of 187 matching genes (387 in all)` under a filter; `No gene matches`. */
export function showingWords(shown: ShownGenes): string {
  if (shown.matching.length === 0) return 'No gene matches';
  const noun = shown.chosenCount === 1 ? 'gene' : 'genes';
  if (shown.pages === 1) return `Showing ${n(shown.matching.length)} of ${n(shown.chosenCount)} ${noun}`;
  const range = `${n(shown.first)}–${n(shown.last)} of ${n(shown.matching.length)}`;
  return shown.matching.length === shown.chosenCount ? `Showing ${range} ${noun}` : `Showing ${range} matching genes (${n(shown.chosenCount)} in all)`;
}
