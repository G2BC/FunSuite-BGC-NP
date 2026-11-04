import type { LicensedToolUse } from '../services/api';

/**
 * The licensed tools this installation uses, worded from what `GET /api/health` reports (T668, board decisions 77 and 78): SignalP 6, DeepLoc 2.1
 * and Phobius are the user's choice at `funsuite setup`, so the launcher says which ones it will use. Nothing is computed in the browser: a row is
 * used when the server says `used`, and its words are the server's label. An installation made before T668 has no recorded choice and its installed
 * copy counts as chosen; the sentence says so for those rows. `null` when no tool is used (the launcher draws nothing: a tool the user did not
 * choose is not the page's business) or the server reported nothing usable.
 */
export const LICENSED_TOOLS_SENTENCE = 'Licensed tools this installation uses (your choice when you ran funsuite setup):';
export const NO_CHOICE_RECORDED = 'installed copy, no choice recorded';

export function licensedToolsInUse(rows: readonly LicensedToolUse[] | null | undefined): { labels: string[]; sentence: string } | null {
  if (!Array.isArray(rows)) return null;
  const labels = rows
    .filter((row) => row && row.used === true && typeof row.label === 'string' && row.label.trim() !== '')
    .map((row) => (row.choice === 'installed_copy' || row.choice === 'explicit_dir' ? `${row.label} (${NO_CHOICE_RECORDED})` : row.label));
  if (labels.length === 0) return null;
  return { labels, sentence: `${LICENSED_TOOLS_SENTENCE} ${labels.join(', ')}.` };
}
