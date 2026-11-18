import type { AvailableSample } from '../context/BgcDataContext';
import type { ConsolidatedSampleReport } from '../types/bgc';

/**
 * The key of a sample the app has open (T122).
 *
 * The server resolves `GET /api/results?sample=<key>` by the EXACT name of a directory under its
 * results root, so the key of the active sample is that directory name: the one the request named
 * and the server answered for. It is what `sessionStorage` (`funsuite_active_sample`) keeps, what
 * `availableSamples` is keyed by, and what a reload asks for again.
 *
 * The report's own `sample_id` is NOT a key: it is what the pipeline wrote inside the file, and it
 * differs from the directory for a copied or renamed results directory, for a directory named like
 * a BGC Mining tool and for a report written by another version. Keyed by it, a reload asked for a
 * directory that does not exist, got a 404 and emptied the app. `sample_id` and the organism are
 * display fields only.
 */

/** The organism and strain a served report names, for the sample lists (empty when it names none). */
export function sampleDisplayFields(report: ConsolidatedSampleReport): { organism: string; strain: string } {
  const organism =
    report.species ||
    report.organism ||
    (report.metadata?.organism as string) ||
    (report.metadata?.species as string) ||
    '';
  const strain = report.strain || (report.metadata?.strain as string) || '';
  return { organism, strain };
}

/**
 * The sample list after the server served `report` for the results directory `key`.
 *
 * The entry is keyed by `key`, never by `report.sample_id`; one that was listed (possibly marked
 * unreadable) is replaced by a readable one, and one the list did not have yet goes first.
 */
export function withServedSample(
  prev: AvailableSample[],
  key: string,
  report: ConsolidatedSampleReport
): AvailableSample[] {
  const { organism, strain } = sampleDisplayFields(report);
  if (prev.some((s) => s.id === key)) {
    // It loaded, so it is readable now: drop a stale unreadable mark.
    // a sample of an opened results folder keeps the folder it came from: dropping it listed the sample among the server's own runs (T795: the sample is opened from its address now)
    return prev.map((s) => (s.id === key ? { id: s.id, name: s.name, organism, strain, isReal: s.isReal, ...(s.folder !== undefined ? { folder: s.folder, folderPath: s.folderPath, relative: s.relative } : {}) } : s));
  }
  return [{ id: key, name: key, organism, strain, isReal: true }, ...prev];
}
