import type { AnnotationExportsResponse } from '../types/bgc';
import { BGC_ANNOTATE, stepTitle } from './steps.ts';

/**
 * BGC Annotate's annotated exports in the words the page uses (T368, board decision 51; data dictionary §8.N).
 *
 * `consolidated/` stays as BGC Mining wrote it (it is an input of Chemical Structure and BGC Annotate), so the TSV, GFF3 and GenBank
 * that carry the summaries are BGC Annotate's own copies in `bgc_annotate/exports/` (T280). The server lists them
 * (`GET /api/results/annotation-exports`, `services/api.ts`, `utils/useAnnotationExports.ts`) and sends one as an attachment; this
 * file words the answer: loading, the server's refusal in its own words, "opened from a file" (no sample to ask), or the files the
 * directory holds. A file is offered because the server listed it, never because a name was expected, and nothing is invented in
 * place of a file the listing does not hold.
 *
 * Pure: types and the step catalogue only are imported, so `annotationExports.test.mjs` runs it without a browser.
 */

const STEP = stepTitle(BGC_ANNOTATE);

/** The exports' directory in a results tree, as the listing names it (`dir`). */
export const EXPORTS_DIR = 'bgc_annotate/exports';

export const EXPORTS_LOADING = `Looking for ${STEP}'s annotated exports in this sample's results.`;
export const EXPORTS_FAILED = `The server did not list ${STEP}'s annotated exports:`;
export const EXPORTS_NOT_SERVED =
  `This dataset was opened from a file, so there is no sample on the server to download the annotated exports from: they are in ${EXPORTS_DIR}/ of the sample's results tree (the BGC table, the GFF3, the gene table, the curated compounds and clusters/<BGC id>.gbk).`;

/** What each flat export is called on the page. */
export const EXPORT_KIND_WORDS = { bgc_table: 'BGC table (TSV)', gff3: 'GFF3', gene_table: 'Gene table (TSV)', compound_table: 'Curated compounds (TSV)' } as const;

/**
 * What each export holds, in the words of `docs/bgc_annotate.md` §2.1 and data dictionary §8.K, and which consolidated file it is the
 * annotated copy of (the file in `consolidated/` is never rewritten).
 */
export const EXPORT_KIND_MEANINGS = {
  bgc_table: "The consolidation's BGC table with each BGC's counts per role and level (and per level without the hits to references of the same strain or species), integrity and unknown fractions, tailoring profile and TF and TC families after its columns. The annotated copy of consolidated/fungi_bgc_consolidated.tsv.",
  gff3: "The consolidation's GFF3 with each gene's role, class, subclass, level (and its level without the hits to references of the same strain or species), integrity, method and summary on its CDS line. The annotated copy of consolidated/fungi_bgc_consolidated.gff3.",
  gene_table: 'One row per gene of each cluster: its role, protein class, level, integrity, reaction class, EC numbers, localization (top label, label set, share of the sequence read), secretion class and reasons, flags, conflicts, annotators, evidence ids and summary.',
  compound_table: 'One row per cluster, curated record and compound of an S1 to S3 curated match: the compound, its structure and origin, its curated bioactivities and the evidence behind them. Written only for a cluster with a curated match (T601).',
} as const;

/** The GenBank files, in the same words. */
export const GENBANK_WORDS = 'GenBank, one per cluster';
export const GENBANK_MEANING =
  "One GenBank per cluster, cut from the consolidation's GenBank with each gene's summary on its CDS (/fs_role, /fs_class, /fs_level, /fs_level_independent, /note ...), for clinker and BiG-SCAPE. The annotated copy of consolidated/fungi_bgc_consolidated.gbk, a cluster at a time.";
export const ARCHIVE_WORDS = 'All of them in one ZIP';

/** A size in words: bytes below 1 KiB, else KiB or MiB with one decimal. */
export function sizeWords(bytes: number): string {
  if (!Number.isFinite(bytes) || bytes < 0) return 'size not recorded';
  if (bytes < 1024) return `${bytes} ${bytes === 1 ? 'byte' : 'bytes'}`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KiB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MiB`;
}

/** One file of the listing as the page shows it: the `file` that asks for it, its words and its size. */
export interface ExportFileView {
  /** The name to send as `file` (`fungi_bgc_annotated.tsv`, `clusters/<id>.gbk`). */
  file: string;
  /** The file's name without its directory, as the download is saved (`<sample>_<name>` by the server). */
  base: string;
  label: string;
  meaning: string;
  bytes: number;
  size: string;
  /** The consolidated id of a GenBank's cluster; null for a flat file. */
  bgcId: string | null;
}

export type ExportsView =
  | { state: 'loading'; note: string }
  | { state: 'error'; note: string }
  | { state: 'not_served'; note: string }
  | { state: 'listed'; dir: string; files: ExportFileView[]; genbank: ExportFileView[]; archive: string; bytes: number };

export const EXPORTS_LOADING_VIEW: ExportsView = { state: 'loading', note: EXPORTS_LOADING };
export const EXPORTS_NOT_SERVED_VIEW: ExportsView = { state: 'not_served', note: EXPORTS_NOT_SERVED };

/** The server's refusal, or the reason a request failed, in the page's words and the server's own. */
export function exportsFailed(reason: string): ExportsView {
  const why = reason.trim();
  return { state: 'error', note: why === '' ? EXPORTS_FAILED.replace(/:$/, '.') : `${EXPORTS_FAILED} ${why}` };
}

const isObject = (value: unknown): value is Record<string, unknown> => typeof value === 'object' && value !== null && !Array.isArray(value);
const text = (value: unknown): string | null => (typeof value === 'string' && value !== '' ? value : null);
const whole = (value: unknown): number | null => (typeof value === 'number' && Number.isFinite(value) && value >= 0 ? value : null);
const baseOf = (file: string): string => file.slice(file.lastIndexOf('/') + 1);

/**
 * The listing in the page's words. An entry that is not what the server writes (no name, no size, a kind the page has no words for, a
 * GenBank without its cluster) is left out, not guessed at; a listing with nothing left is an error in the page's own words, since the
 * server answers 404 when the directory holds nothing.
 */
export function exportsFromResponse(payload: unknown): ExportsView {
  if (!isObject(payload) || !Array.isArray(payload.files) || !Array.isArray(payload.genbank)) {
    return exportsFailed('the answer is not a list of exports');
  }
  const files: ExportFileView[] = [];
  for (const entry of payload.files) {
    if (!isObject(entry)) continue;
    const file = text(entry.name);
    const kind = entry.kind;
    const bytes = whole(entry.size_bytes);
    if (file === null || bytes === null || (kind !== 'bgc_table' && kind !== 'gff3' && kind !== 'gene_table' && kind !== 'compound_table')) continue;
    files.push({ file, base: baseOf(file), label: EXPORT_KIND_WORDS[kind], meaning: EXPORT_KIND_MEANINGS[kind], bytes, size: sizeWords(bytes), bgcId: null });
  }
  const genbank: ExportFileView[] = [];
  for (const entry of payload.genbank) {
    if (!isObject(entry)) continue;
    const file = text(entry.name);
    const bgcId = text(entry.bgc_id);
    const bytes = whole(entry.size_bytes);
    if (file === null || bgcId === null || bytes === null) continue;
    genbank.push({ file, base: baseOf(file), label: GENBANK_WORDS, meaning: GENBANK_MEANING, bytes, size: sizeWords(bytes), bgcId });
  }
  const archive = text(payload.archive);
  if (archive === null || files.length + genbank.length === 0) return exportsFailed('the answer lists no export');
  return {
    state: 'listed',
    dir: text(payload.dir) ?? EXPORTS_DIR,
    files,
    genbank,
    archive,
    bytes: [...files, ...genbank].reduce((sum, entry) => sum + entry.bytes, 0),
  };
}

/** The cluster's own GenBank in a listed view, or null (the listing holds none for it, or the view is not a listing). */
export function genbankOf(view: ExportsView, bgcId: string): ExportFileView | null {
  return view.state === 'listed' ? (view.genbank.find((entry) => entry.bgcId === bgcId) ?? null) : null;
}

/** The listing's typed shape, for the callers that build a view from a response they already hold. */
export type ExportsResponse = AnnotationExportsResponse;
