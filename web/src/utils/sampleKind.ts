/**
 * The kind of a sample, read in ONE place (T795, `docs/redesign/proposal.md` §6.1).
 *
 * The app serves two kinds of input and shows each its own way: a **genome** (BGC Mining read the input file itself: many scaffolds, tens of
 * clusters, the clusters are the subject) and a **Starship** (BGC Mining read Gene Prediction's output, `metadata.input_from_step` is
 * `gene_prediction`: one sequence, usually without a cluster, the element is the subject). The dataset decides, and nothing else does: the
 * server's list of samples says no kind, a view never asks the record itself and no setting overrides it.
 *
 * This file is the ONE reader of `metadata.input_from_step` (`frontendGuidelines.test.mjs` fails a read anywhere else but the type). Every
 * other file asks `sampleKind(report)` or `isStarship(report)`: `utils/genePrediction.ts` (`readsStepZeroOutput`, which BGC Annotate's gene lists
 * ask) and `utils/captainOrientation.ts` (the words "captain" and "candidate captain" follow the kind) among them.
 *
 * A dataset with no `metadata`, or with another input, is a genome: "not recorded" is never read as a Starship.
 *
 * Pure: nothing is imported, so `sampleKind.test.mjs` runs it without a browser.
 */

/** The two kinds of input. */
export type SampleKind = 'genome' | 'starship';

/** The value `metadata.input_from_step` holds when BGC Mining read Gene Prediction's annotated GenBank (`consolidate_sample`'s `from_step_0`). */
const GENE_PREDICTION_INPUT = 'gene_prediction';

const isObject = (value: unknown): value is Record<string, unknown> => typeof value === 'object' && value !== null && !Array.isArray(value);

/** The kind of the sample whose report is `report`: a Starship only when the dataset records that BGC Mining took Gene Prediction's output as its input. */
export function sampleKind(report: { metadata?: unknown } | null | undefined): SampleKind {
  const metadata = report?.metadata;
  return isObject(metadata) && metadata.input_from_step === GENE_PREDICTION_INPUT ? 'starship' : 'genome';
}

/** Is the sample a Starship (BGC Mining read Gene Prediction's output)? */
export const isStarship = (report: { metadata?: unknown } | null | undefined): boolean => sampleKind(report) === 'starship';
