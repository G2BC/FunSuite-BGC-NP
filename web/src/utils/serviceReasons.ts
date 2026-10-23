/**
 * Why a record has no answer from a tool (T141, T429). The Chemical Classification and Bioactivity & Properties steps write it into the
 * record's `metadata` in the way of `chamois_error`: `<tool>_error` is the tool's own failure message for this BGC's SMILES
 * (e.g. `HTTP 500 from ClassyFire ...`, upstream NP-Classifier's own exception text, a BGC-MAC warning for the BGC),
 * `skipped (--skip-<tool>, or <tool>.enabled: false in the config)` or `no predicted SMILES`, and
 * `<tool>_http_status` the failure's HTTP status when it had one (NP-Classifier runs locally since T191 and records none; an
 * older report's is still shown). It is absent when the tool answered, for a structure withheld on purpose (`metadata.withheld`,
 * `utils/structureCompleteness.ts`) and in a report older than the key (T141 for the two services, T429 for BGC-MAC and
 * ADMET-AI, T430 for BGC-MAP, RAIChU and the RiPP hunter), in which case a view says the record gives no reason. Only what the report recorded is read: nothing is inferred
 * from the SMILES.
 *
 * This is the ONE place a `<tool>_error` key is read (`utils/toolStates.ts` builds the states from it, `chamois.ts` and
 * `deeppk.ts` read their own through it).
 */
export type ClassificationService = 'classyfire' | 'npclassifier';

/** Every tool whose record can carry a `<tool>_error` (Chemical Classification and Bioactivity & Properties). */
export type ToolService = ClassificationService | 'bgc_mac' | 'chamois' | 'molecular_weight' | 'admet_ai' | 'deeppk' | StructureService;

/**
 * The Chemical Structure tools whose record can carry a `<tool>_error` (T430, `metadata.bgc_map_error`, `raichu_error`,
 * `ripp_hunter_error`): `skipped (--skip-bgc-map)`, `skipped (--skip-raichu)` / `skipped (--engine <engine> runs no RAIChU)`,
 * `skipped (--skip-ripp)`, or the Chemical Structure step's own warning for the BGC. Absent when the tool ran and answered, for a tool
 * the route did not ask (the route says why) and in a report written before T430.
 */
export type StructureService = 'bgc_map' | 'raichu' | 'ripp_hunter';

export interface ServiceReason {
  /** The recorded text, verbatim. */
  message: string;
  /** The HTTP status of the failure, when the record has one. */
  httpStatus: number | null;
}

interface WithMetadata {
  metadata?: unknown;
}

export function serviceReason(record: WithMetadata | null | undefined, service: ToolService): ServiceReason | null {
  const metadata = record?.metadata;
  if (!metadata || typeof metadata !== 'object') return null;
  const raw = (metadata as Record<string, unknown>)[`${service}_error`];
  const message = typeof raw === 'string' && raw.trim() !== '' ? raw.trim() : null;
  if (!message) return null;
  const status = (metadata as Record<string, unknown>)[`${service}_http_status`];
  return { message, httpStatus: typeof status === 'number' && Number.isInteger(status) ? status : null };
}

/**
 * The first words of a `<tool>_error` the run wrote because it was told not to run the tool (`chemical_classification.skipped_reason`,
 * `BGC_MAC_SKIPPED_REASON`, `bioactivity_properties.ADMET_AI_SKIPPED_REASON`): `skipped (--skip-<tool>, ...)`. It is the producer's
 * own word, so a record that says it is a skipped tool and one that does not is a failed one (`tests/test_chemical_classification.py`
 * pins the prefix on the Python side and `toolStates.test.mjs` on this one).
 */
export const SKIPPED_PREFIX = 'skipped (';

export const isSkippedReason = (message: string): boolean => message.startsWith(SKIPPED_PREFIX);

/** `chemical_classification.NO_SMILES_REASON`: the text a record with no predicted SMILES carries as its `<service>_error` (T141). */
export const NO_SMILES_REASON = 'no predicted SMILES';
