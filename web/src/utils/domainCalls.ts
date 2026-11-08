import type { ADomainFeature } from '../types/bgc';

/**
 * What the domain table says for an A or AT domain no predictor called (T430, decision 52: no "N/A" standing for a tool). The Chemical
 * Structure step records why a domain has no call in the domain's own `metadata`, in the producer's words (T125): `sequence_note` (no
 * protein sequence to match, T167), `maspr_note` (MASPR made no call, T37) and `paras_note` (a PARAS answer that could not be joined to the
 * domain, T243). This is the one place those keys are read.
 */

/** The cell of a domain with no substrate. */
export const NO_CALL = 'No call';

const nonEmptyString = (value: unknown): string | null =>
  typeof value === 'string' && value.trim() !== '' ? value.trim() : null;

/** The reasons the record gives for a domain's missing call, in the order the producers record them; empty when it gives none. */
export function noCallReasons(domain: Pick<ADomainFeature, 'metadata'>): string[] {
  const metadata = domain.metadata ?? {};
  return [metadata.sequence_note, metadata.maspr_note, metadata.paras_note]
    .map(nonEmptyString)
    .filter((reason): reason is string => reason !== null);
}

/** What `chemical_structure.py` writes in `signature_code` for a domain it has no Stachelhaus code for (a domain taken from a BGC Mining domain entry): a placeholder, not a code. */
const NO_SIGNATURE_CODE = 'N/A';

/** The Stachelhaus signature code the record holds for the domain, or null: an empty value and the producer's `N/A` are no code (the table prints a dash, read out). */
export function signatureCodeOf(domain: Pick<ADomainFeature, 'signature_code'>): string | null {
  const code = nonEmptyString(domain.signature_code);
  return code !== null && code.toUpperCase() !== NO_SIGNATURE_CODE ? code : null;
}

/** Does the domain hold a substrate a predictor called? A recorded value is shown as written, whatever it is; only an absent one is "no call". */
export const hasCall = (domain: Pick<ADomainFeature, 'predicted_substrate'>): boolean => nonEmptyString(domain.predicted_substrate) !== null;
