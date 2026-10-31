import { sizeWords } from './annotationExports.ts';

/**
 * The final output of a sample as downloads, in the words the page uses (T621, T620's `GET /api/results/final-output`; data dictionary §8.P).
 *
 * `funsuite export` (and a web job, after the merge) writes `h_final_output/`: the merged JSON, the whole sequence as GenBank and GFF3, the TSV
 * tables and the README, each in `manifest.tsv` with its size and sha256. The server lists the files of the manifest that are there and sends one
 * by its name as an attachment, after checking its bytes against the manifest. This file words the answer as `genePredictionFiles.ts` words
 * Gene Prediction's: loading, the server's refusal in its own words (a 404 names the command that writes the folder), "opened from a file" (no
 * sample to ask), or the files listed. A file is offered because the server listed it; its meaning is the role's, never invented.
 *
 * Pure: the size helper only is imported, so `finalOutputFiles.test.mjs` runs it without a browser.
 */

export const FINAL_DIR = 'h_final_output';

export const FINAL_LOADING = "Looking for this sample's final output.";
export const FINAL_FAILED = "The server did not list this sample's final output:";
export const FINAL_NOT_SERVED = `This dataset was opened from a file, so there is no sample on the server to download the final output from: it is in ${FINAL_DIR}/ of the sample's results tree (the merged JSON, the GenBank, the GFF3 and the TSV tables).`;

/** What each file holds, by role (the roles of `final_output.ROLES`). */
export const FINAL_ROLE_WORDS: Readonly<Record<string, { label: string; meaning: string }>> = {
  json: { label: 'Merged report (JSON)', meaning: 'The merged report of every step that ran, with the final_report block (the files, their hashes and the versions) and, for a Starship, the starship block.' },
  gbk: { label: 'Whole sequence (GenBank)', meaning: "The whole sequence with the BGCs as antiSMASH-style regions and every step's qualifiers, the curated label and compounds, and the Starship elements. A cluster's own GenBank is cut from it on request." },
  gff3: { label: 'Genes and BGCs (GFF3)', meaning: 'The BGCs and every gene with its mRNA, exon and phased CDS lines, and the Starship elements; GFF3 1.26, checked with GenomeTools.' },
  bgc_summary: { label: 'BGC summary (TSV)', meaning: 'One row per BGC across the five steps, with the curated-match label and compounds.' },
  compounds: { label: 'Compounds (TSV)', meaning: 'One row per BGC and structure: curated (a MIBiG or FunBGCs compound) or predicted.' },
  genes: { label: 'Genes (TSV)', meaning: 'One row per gene of a BGC with its role, level and product.' },
  genome_summary: { label: 'Genome summary (TSV)', meaning: 'One wide row for the sample.' },
  starship_summary: {
    label: 'Starship summary (TSV)',
    meaning: 'One row per Starship element: the curated Starbase record, every starfish captain call with its family and state (none is chosen as the captain), and the Starship components by family and state.',
  },
  starship_components: {
    label: 'Starship components (TSV)',
    meaning: "One row per Starship component: a locus of one of starfish's six gene families with its gene, profiles, domain coverage and state (intact, disrupted, truncated or remnant).",
  },
  readme: { label: 'README', meaning: "This folder's description." },
  manifest: { label: 'Manifest (TSV)', meaning: 'Every file here with its size and sha256.' },
};

export interface FinalFileView {
  /** The name to send as `file` (the manifest's row). */
  name: string;
  role: string;
  label: string;
  meaning: string;
  bytes: number;
  size: string;
}

export type FinalView =
  | { state: 'loading'; note: string }
  | { state: 'error'; note: string }
  | { state: 'not_served'; note: string }
  | { state: 'listed'; dir: string; files: FinalFileView[] };

export const FINAL_LOADING_VIEW: FinalView = { state: 'loading', note: FINAL_LOADING };
export const FINAL_NOT_SERVED_VIEW: FinalView = { state: 'not_served', note: FINAL_NOT_SERVED };

/** The server's refusal, or the reason a request failed, in the page's words and the server's own. */
export function finalFailed(reason: string): FinalView {
  const why = reason.trim();
  return { state: 'error', note: why === '' ? FINAL_FAILED.replace(/:$/, '.') : `${FINAL_FAILED} ${why}` };
}

const isObject = (value: unknown): value is Record<string, unknown> => typeof value === 'object' && value !== null && !Array.isArray(value);
const text = (value: unknown): string | null => (typeof value === 'string' && value !== '' ? value : null);
const whole = (value: unknown): number | null => (typeof value === 'number' && Number.isFinite(value) && value >= 0 ? value : null);

/** The line a BGC's own GenBank is offered with: a cluster's GenBank is cut from the sample's whole-sequence GenBank on request, never stored (T623). */
export const FINAL_BGC_GENBANK_LABEL = 'GenBank of this cluster, cut from the final GenBank';
export const FINAL_BGC_GENBANK_ABSENT = `The final output lists no GenBank to cut this cluster from: ${FINAL_DIR}/ holds none.`;
export const FINAL_BGC_GENBANK_SIZE = 'cut on request';

/** Whether a listed final output holds the whole-sequence GenBank a cluster's own file is cut from (role gbk). */
export function finalHasGenbank(view: FinalView): boolean {
  return view.state === 'listed' && view.files.some((file) => file.role === 'gbk');
}

/** The listing in the page's words; an entry that is not what the server writes is left out, not guessed at, and a listing with nothing left is an error. */
export function finalFromResponse(payload: unknown): FinalView {
  if (!isObject(payload) || !Array.isArray(payload.files)) return finalFailed('the answer is not a list of files');
  const files: FinalFileView[] = [];
  for (const entry of payload.files) {
    if (!isObject(entry)) continue;
    const name = text(entry.name);
    const role = text(entry.role);
    const bytes = whole(entry.size_bytes);
    if (name === null || role === null || bytes === null) continue;
    const words = FINAL_ROLE_WORDS[role];
    files.push({ name, role, label: words?.label ?? name, meaning: words?.meaning ?? '', bytes, size: sizeWords(bytes) });
  }
  if (files.length === 0) return finalFailed('the answer lists no file');
  return { state: 'listed', dir: text(payload.dir) ?? FINAL_DIR, files };
}
