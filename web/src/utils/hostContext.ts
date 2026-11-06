/**
 * The host context of a job (T677 D2, board decision 79): where the host of the organism lives, a sample-level input the
 * launcher sends and BGC Annotate records (`funsuite bgc-annotate --host-context`, `host_context` of the job JSON,
 * `metadata.parameters.bgc_annotate.host_context`). The values and their order are `HOST_CONTEXTS` of
 * `src/funsuite_bgc_np/host_context.py`; `hostContext.test.mjs` keeps the two equal. The host is never inferred
 * from the organism or the genome: `unknown` (nothing declared) is the default, and the launcher sends a value only when
 * the person picks another.
 */

export type HostContext = 'unknown' | 'plant' | 'animal' | 'both';

/** The four values, the default first. */
export const HOST_CONTEXTS: readonly HostContext[] = ['unknown', 'plant', 'animal', 'both'];

/** What the launcher starts at and what the Defaults button and a replaced genome return to. */
export const DEFAULT_HOST_CONTEXT: HostContext = 'unknown';

/** The words of each value in the launcher's list. "Animal" includes humans (the user, 2026-11-04). */
export const HOST_CONTEXT_WORDS: Readonly<Record<HostContext, string>> = {
  unknown: 'Not declared (default)',
  plant: 'Plant host',
  animal: 'Animal host (humans included)',
  both: 'Both plant and animal hosts',
};

/** `value` as a host context, or null when it is none of the four (a select's value is a string the page does not trust). */
export const readHostContext = (value: string): HostContext | null => (HOST_CONTEXTS as readonly string[]).includes(value) ? (value as HostContext) : null;
