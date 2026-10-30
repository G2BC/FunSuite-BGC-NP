import { GENE_PREDICTION, stepTitle } from './steps.ts';
import { sizeWords } from './annotationExports.ts';

/**
 * Gene Prediction's files as downloads, in the words the page uses (T553; data dictionary §14.Y).
 *
 * Gene Prediction writes the annotated GenBank BGC Mining reads, a GFF3, the proteins, the rejected models and its report into `gene_prediction/` of the
 * sample's results. The server lists the ones that are there (`GET /api/results/gene-prediction-files`, `services/api.ts`,
 * `utils/useGenePredictionFiles.ts`) and sends one by its role as an attachment; this file words the answer exactly as
 * `annotationExports.ts` words BGC Annotate's: loading, the server's refusal in its own words, "opened from a file" (no sample to ask), or the files
 * the folder holds. A file is offered because the server listed it, never because a name was expected.
 *
 * Pure: types and the step catalogue only are imported, so `genePredictionFiles.test.mjs` runs it without a browser.
 */

const STEP = stepTitle(GENE_PREDICTION);

export const FILES_DIR = 'gene_prediction';

export const FILES_LOADING = `Looking for ${STEP}'s files in this sample's results.`;
export const FILES_FAILED = `The server did not list ${STEP}'s files:`;
export const FILES_NOT_SERVED = `This dataset was opened from a file, so there is no sample on the server to download ${STEP}'s files from: they are in ${FILES_DIR}/ of the sample's results tree (the annotated GenBank, the GFF3, the proteins, the rejected models and the report).`;

/** What each file holds, by role (the roles of `gene_prediction_files.FILE_ROLES`). */
export const FILE_MEANINGS: Readonly<Record<string, string>> = {
  genbank: "The input record with the predicted genes added (gene, mRNA and CDS with the locus tag and the translation). BGC Mining reads this file when the job asked for the step.",
  gff3: 'The same genes as GFF3, with the CDS phase and a partial gene marked on the side that is cut.',
  proteins: 'The protein of each kept gene, as FASTA, named by its locus tag.',
  rejected: 'Every candidate model the intact-model gate rejected, with the rule, the value measured and the reason.',
  report: "Gene Prediction's report: the input, the strategy and its tools, every gene with its provenance, the rejections, the host-genome models and the step's status level.",
};

export interface GenePredictionFileView {
  /** The role to send as `file`. */
  role: string;
  /** The file's name in the tree. */
  name: string;
  /** The words of the page ("Annotated GenBank"). */
  label: string;
  meaning: string;
  bytes: number;
  size: string;
}

export type FilesView =
  | { state: 'loading'; note: string }
  | { state: 'error'; note: string }
  | { state: 'not_served'; note: string }
  | { state: 'listed'; dir: string; files: GenePredictionFileView[] };

export const FILES_LOADING_VIEW: FilesView = { state: 'loading', note: FILES_LOADING };
export const FILES_NOT_SERVED_VIEW: FilesView = { state: 'not_served', note: FILES_NOT_SERVED };

/** The server's refusal, or the reason a request failed, in the page's words and the server's own. */
export function filesFailed(reason: string): FilesView {
  const why = reason.trim();
  return { state: 'error', note: why === '' ? FILES_FAILED.replace(/:$/, '.') : `${FILES_FAILED} ${why}` };
}

const isObject = (value: unknown): value is Record<string, unknown> => typeof value === 'object' && value !== null && !Array.isArray(value);
const text = (value: unknown): string | null => (typeof value === 'string' && value !== '' ? value : null);
const whole = (value: unknown): number | null => (typeof value === 'number' && Number.isFinite(value) && value >= 0 ? value : null);

/**
 * The listing in the page's words. An entry that is not what the server writes (no role, name, kind or size) is left out, not guessed at; a listing
 * with nothing left is an error in the page's own words, since the server answers 404 when the folder holds nothing.
 */
export function filesFromResponse(payload: unknown): FilesView {
  if (!isObject(payload) || !Array.isArray(payload.files)) return filesFailed('the answer is not a list of files');
  const files: GenePredictionFileView[] = [];
  for (const entry of payload.files) {
    if (!isObject(entry)) continue;
    const role = text(entry.role);
    const name = text(entry.name);
    const kind = text(entry.kind);
    const bytes = whole(entry.size_bytes);
    if (role === null || name === null || kind === null || bytes === null) continue;
    files.push({ role, name, label: kind, meaning: FILE_MEANINGS[role] ?? '', bytes, size: sizeWords(bytes) });
  }
  if (files.length === 0) return filesFailed('the answer lists no file');
  return { state: 'listed', dir: text(payload.dir) ?? FILES_DIR, files };
}
