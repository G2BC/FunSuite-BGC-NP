import type { AvailableSample } from '../context/BgcDataContext';

/**
 * Opened results folders (T759): results that are already on the machine the server runs on, outside its own results directory.
 *
 * The server (`server/results_folders.py`) is the one that reads the folder, finds the samples in it and says which of them this version can
 * load; this file only reads its answers into views and words the few sentences the page needs. Nothing is decided here: a sample is
 * `loadable` or not as the server's listing says, and the reason it is not is the server's sentence, printed as recorded.
 *
 * A sample of an opened folder is named `<folder id>/<name>` wherever a sample is named in a request (`folderSampleKey`): the key is what
 * `servedSampleId` holds, what `sessionStorage` keeps and what every fetch of the page sends, so two folders may hold samples of the same
 * name. The server's own samples keep their plain name.
 */

export type ResultsFolderState = 'ok' | 'missing' | 'unreadable';

/** A sample of an opened folder that this version does not load, with the server's reason (listed, never opened). */
export interface UnloadedSample {
  name: string;
  /** Where the sample is inside the folder (`.` for the folder itself). */
  relative: string;
  message: string;
}

/** One opened folder as `GET /api/results/folders` lists it. */
export interface ResultsFolder {
  id: string;
  path: string;
  state: ResultsFolderState;
  /** Why a missing or unreadable folder is not loaded, in the server's words. */
  message: string | null;
  /** A cap the scan hit, in the server's words. */
  note: string | null;
  sampleCount: number;
  loadableCount: number;
  /** The samples the server lists in the folder and will not load, each with its reason. */
  unloaded: UnloadedSample[];
}

/** The answer to opening a folder. `warning` is the server's sentence when the folder is open but could not be remembered. */
export interface OpenedFolder {
  folder: ResultsFolder;
  refreshed: boolean;
  warning: string | null;
}

const FOLDER_STATES: readonly string[] = ['ok', 'missing', 'unreadable'];

const asObject = (value: unknown): Record<string, unknown> | null =>
  typeof value === 'object' && value !== null && !Array.isArray(value) ? (value as Record<string, unknown>) : null;

const asText = (value: unknown): string | null => (typeof value === 'string' && value.trim() ? value : null);

/** One folder of the server's answer, or `null` when it is not the shape the server writes (nothing is made up for a missing field). */
export function parseResultsFolder(raw: unknown): ResultsFolder | null {
  const item = asObject(raw);
  if (!item) return null;
  const id = asText(item.id);
  const path = asText(item.path);
  if (!id || !path || typeof item.state !== 'string' || !FOLDER_STATES.includes(item.state)) return null;
  const sampleCount = typeof item.sample_count === 'number' ? item.sample_count : 0;
  const loadableCount = typeof item.loadable_count === 'number' ? item.loadable_count : 0;
  const unloaded: UnloadedSample[] = [];
  for (const entry of Array.isArray(item.samples) ? item.samples : []) {
    const sample = asObject(entry);
    if (!sample || sample.loadable !== false) continue;
    const name = asText(sample.name);
    if (!name) return null;
    unloaded.push({ name, relative: asText(sample.relative) ?? '.', message: asText(sample.error) ?? 'This version of FunSuite-BGC-NP does not load this sample.' });
  }
  return {
    id,
    path,
    state: item.state as ResultsFolderState,
    message: asText(item.message),
    note: asText(item.note),
    sampleCount,
    loadableCount,
    unloaded,
  };
}

/** The folders of `GET /api/results/folders`; `null` when the answer is not a list of folders. */
export function parseResultsFolders(raw: unknown): ResultsFolder[] | null {
  const body = asObject(raw);
  if (!body || !Array.isArray(body.folders)) return null;
  const folders: ResultsFolder[] = [];
  for (const item of body.folders) {
    const folder = parseResultsFolder(item);
    if (!folder) return null;
    folders.push(folder);
  }
  return folders;
}

/** The answer of `POST /api/results/folders`; `null` when it is not the shape the server writes. */
export function parseOpenedFolder(raw: unknown): OpenedFolder | null {
  const body = asObject(raw);
  const folder = parseResultsFolder(body?.folder);
  if (!body || !folder) return null;
  return { folder, refreshed: body.refreshed === true, warning: asText(body.warning) };
}

/**
 * The runs of `GET /api/samples` as the page keeps them (`AvailableSample`): the server's own samples as before, and the samples of an opened folder
 * with the folder they came from. A folder sample the server lists as `loadable: false` is left out here: it is in its folder's `unloaded`, with the reason
 * (it is never offered as something to open). Anything that is not a list gives none.
 */
export function availableSamplesOf(raw: unknown): AvailableSample[] {
  const body = asObject(raw);
  if (!body || !Array.isArray(body.samples)) return [];
  const samples: AvailableSample[] = [];
  for (const entry of body.samples) {
    const s = asObject(entry);
    if (!s || typeof s.id !== 'string' || typeof s.name !== 'string' || s.loadable === false) continue;
    samples.push({
      id: s.id,
      name: s.name,
      organism: typeof s.organism === 'string' ? s.organism : '',
      strain: typeof s.strain === 'string' ? s.strain : '',
      isReal: true,
      ...(s.unreadable ? { unreadable: true, error: asText(s.error) ?? 'The dataset cannot be read.' } : {}),
      ...(typeof s.folder === 'string' && s.folder
        ? { folder: s.folder, folderPath: asText(s.folder_path) ?? undefined, relative: asText(s.relative) ?? undefined }
        : {}),
    });
  }
  return samples;
}

// ----- the key of a sample ----------------------------------------------------------------------------------------------------------------

/** The `sample` a request carries for `name` of the opened folder `folderId` (`<folder id>/<name>`). */
export function folderSampleKey(folderId: string, name: string): string {
  return `${folderId}/${name}`;
}

/** A key read back: `folder` is the opened folder's id, `null` for a sample of the server's own results; `name` the sample's name. */
export function splitSampleKey(key: string): { folder: string | null; name: string } {
  const slash = key.indexOf('/');
  return slash < 0 ? { folder: null, name: key } : { folder: key.slice(0, slash), name: key.slice(slash + 1) };
}

/** Whether the sample `key` is one of the opened folder `folderId` (so that removing the folder closes it). */
export function belongsToFolder(key: string | null, folderId: string): boolean {
  return key !== null && splitSampleKey(key).folder === folderId;
}

/** What a page prints for a sample key and names a downloaded file with: the sample's name, never the folder id. */
export function sampleNameOfKey(key: string): string {
  return splitSampleKey(key).name;
}

// ----- the Home page's list ---------------------------------------------------------------------------------------------------------------

export interface RunGroup {
  folder: ResultsFolder;
  /** The samples of the folder this version loads, as the sample list gives them. */
  samples: AvailableSample[];
}

export interface GroupedRuns {
  /** The server's own results, in the order the server lists them. */
  own: AvailableSample[];
  /** One group for each opened folder, in the order the server lists the folders. */
  groups: RunGroup[];
}

/**
 * The runs of the list, grouped by the folder they came from. A sample whose folder the folder list does not hold (the two answers were
 * read apart) still gets its group, made from the sample's own record of its folder, so no sample is dropped.
 */
export function groupRuns(samples: AvailableSample[], folders: ResultsFolder[] | null): GroupedRuns {
  const own = samples.filter((sample) => !sample.folder);
  const groups: RunGroup[] = (folders ?? []).map((folder) => ({ folder, samples: samples.filter((sample) => sample.folder === folder.id) }));
  const known = new Set(groups.map((group) => group.folder.id));
  for (const sample of samples) {
    if (!sample.folder || known.has(sample.folder)) continue;
    known.add(sample.folder);
    const members = samples.filter((other) => other.folder === sample.folder);
    groups.push({
      folder: {
        id: sample.folder,
        path: sample.folderPath ?? sample.folder,
        state: 'ok',
        message: null,
        note: null,
        sampleCount: members.length,
        loadableCount: members.length,
        unloaded: [],
      },
      samples: members,
    });
  }
  return { own, groups };
}

/** The end of a folder's path, which is what tells folders apart in a narrow list (the whole path is the accessible name and the title). */
export function folderLabel(path: string): string {
  const parts = path.split(/[\\/]+/).filter(Boolean);
  if (parts.length <= 2) return path;
  return `…/${parts.slice(-2).join('/')}`;
}

/** `138 samples`, `1 sample`, or `3 samples, 1 not loaded` when the server lists samples this version will not load. */
export function folderCountWords(folder: ResultsFolder): string {
  const noun = folder.sampleCount === 1 ? 'sample' : 'samples';
  const refused = folder.sampleCount - folder.loadableCount;
  return refused > 0 ? `${folder.sampleCount} ${noun}, ${refused} not loaded` : `${folder.sampleCount} ${noun}`;
}

/** The path as the form sends it: trimmed. `null` when nothing was typed, so the form has nothing to ask the server. */
export function folderPathToOpen(typed: string): string | null {
  const path = typed.trim();
  return path ? path : null;
}

/** What the form does with what was typed: nothing (nothing typed), the folder opened (with the server's warning that it could not be remembered), or the server's refusal. */
export type FolderSubmission =
  | { kind: 'nothing' }
  | { kind: 'opened'; warning: string | null }
  | { kind: 'refused'; problem: string };

export async function submitFolderPath(typed: string, open: (path: string) => Promise<OpenedFolder>): Promise<FolderSubmission> {
  const path = folderPathToOpen(typed);
  if (path === null) return { kind: 'nothing' };
  try {
    const opened = await open(path);
    return { kind: 'opened', warning: opened.warning };
  } catch (err: unknown) {
    return { kind: 'refused', problem: err instanceof Error && err.message ? err.message : 'The folder could not be opened.' };
  }
}
