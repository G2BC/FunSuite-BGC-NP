import type { ChemicalClassification } from '../types/bgc';

/**
 * Why a Chemical Classification record has no answer from ClassyFire or NPClassifier (T141). The Chemical Classification step writes it into
 * the record's `metadata` in the way of `chamois_error`: `<service>_error` is the report's own
 * warning for this BGC's SMILES (the tool's failure message, e.g. `HTTP 500 from ClassyFire ...` or
 * upstream NP-Classifier's own exception text),
 * `skipped (--skip-<service>, or <service>.enabled: false in the config)` or `no predicted SMILES`,
 * and `<service>_http_status` the failure's HTTP status when it had one (NP-Classifier runs locally
 * since T191 and records none; an older report's is still shown). It is absent when the
 * service answered, for a structure withheld as partial (T113: `metadata.withheld` holds that reason,
 * `utils/structureCompleteness.ts`) and in a report older than T141, in which case a view keeps its
 * generic sentence. Only what the report recorded is read: nothing is inferred from the SMILES.
 */
export type ClassificationService = 'classyfire' | 'npclassifier';

export interface ServiceReason {
  /** The recorded text, verbatim. */
  message: string;
  /** The HTTP status of the failure, when the record has one. */
  httpStatus: number | null;
}

interface WithMetadata {
  metadata?: ChemicalClassification['metadata'];
}

export function serviceReason(
  record: WithMetadata | null | undefined,
  service: ClassificationService
): ServiceReason | null {
  const metadata = record?.metadata;
  if (!metadata || typeof metadata !== 'object') return null;
  const raw = (metadata as Record<string, unknown>)[`${service}_error`];
  const message = typeof raw === 'string' && raw.trim() !== '' ? raw.trim() : null;
  if (!message) return null;
  const status = (metadata as Record<string, unknown>)[`${service}_http_status`];
  return { message, httpStatus: typeof status === 'number' && Number.isInteger(status) ? status : null };
}
