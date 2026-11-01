/**
 * The gene coverage check of the final output (T638, the user's requirement of 2026-11-01: every gene Gene Prediction kept is annotated by BGC Annotate and CoreFinder
 * and exported): `final_report.gene_coverage` of the final output's JSON, written by `funsuite export` for a Gene Prediction input (data dictionary §16). The dataset the page
 * loads holds the counts of the genes it lists (`utils/sequenceGenes.ts` `geneCountView`); this file adds what only the written files can say, whether `genes.tsv`, the GenBank
 * and the GFF3 hold every gene, in the exporter's own sentence. A shortfall is degraded (never a failure: the user's decision of 2026-11-01) and one line; a complete check
 * says nothing more than the count line does. `null`: the JSON records none (a final output written before T638, or an input that did not come from Gene Prediction): not
 * recorded, never inferred.
 *
 * Pure: the text of the file in, a small view out, so `geneCoverage.test.mjs` runs it without a browser.
 */
export type GeneCoverageStatus = 'complete' | 'degraded' | 'failed';

export interface GeneCoverageView {
  status: GeneCoverageStatus;
  /** The exporter's own sentence (`Gene coverage incomplete: of the 35 gene(s) ... kept, ... Missing: ...`). */
  summary: string;
}

const STATUS_OF: Readonly<Record<string, GeneCoverageStatus>> = { complete: 'complete', degraded: 'degraded', failed: 'failed' };
const isObject = (value: unknown): value is Record<string, unknown> => typeof value === 'object' && value !== null && !Array.isArray(value);

/** The coverage record of a final output's JSON text; `null` when the file is not JSON or records none. */
export function geneCoverageOf(text: string): GeneCoverageView | null {
  let parsed: unknown;
  try {
    parsed = JSON.parse(text);
  } catch {
    return null;
  }
  const report = isObject(parsed) ? parsed.final_report : undefined;
  const coverage = isObject(report) ? report.gene_coverage : undefined;
  if (!isObject(coverage) || typeof coverage.summary !== 'string' || coverage.summary.trim() === '') return null;
  const level = typeof coverage.status === 'string' ? Object.prototype.hasOwnProperty.call(STATUS_OF, coverage.status) : false;
  return level ? { status: STATUS_OF[coverage.status as string], summary: coverage.summary.trim() } : null;
}

/** The line a shortfall is said in, `null` for a complete check (the count line already said it) or none recorded. */
export const coverageShortfall = (view: GeneCoverageView | null): string | null => (view === null || view.status === 'complete' ? null : `Final output: ${view.summary}`);
