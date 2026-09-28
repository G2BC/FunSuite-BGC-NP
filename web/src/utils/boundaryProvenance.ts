import type { ToolEvidence } from '../types/bgc';

/**
 * Where the span of one tool's evidence comes from (T71), read only from what its producer
 * recorded; nothing is inferred from the coordinates.
 *
 * - `delimited`: `metadata.boundary_method` names the method that computed the borders, e.g.
 *   `upstream:cassis@<commit>` for an icsBGC locus cassis.pl delimited (T36).
 * - `not_computed`: the producer recorded `metadata.boundary_method = not_computed`: the span is
 *   the anchor gene alone (an icsBGC anchor-only locus, a SMIPS anchor gene), never a cluster.
 * - `tool_span`: nothing about boundaries was recorded, so the span is the tool's own prediction;
 *   `method` is the evidence's provenance label when one was recorded.
 */
export type BoundaryKind = 'delimited' | 'not_computed' | 'tool_span';

export interface BoundaryProvenance {
  kind: BoundaryKind;
  /** `metadata.boundary_method` for the first two kinds, the evidence `method` otherwise. */
  method: string | null;
  /** Why the producer computed no boundary (`metadata.boundary_note`), when it said so. */
  note: string | null;
}

export const BOUNDARY_NOT_COMPUTED = 'not_computed';

const recorded = (value: unknown): string | null =>
  typeof value === 'string' && value.trim() !== '' ? value.trim() : null;

export function boundaryProvenance(
  evidence: Pick<ToolEvidence, 'method' | 'metadata'>
): BoundaryProvenance {
  const boundaryMethod = recorded(evidence.metadata?.boundary_method);
  const note = recorded(evidence.metadata?.boundary_note);
  if (boundaryMethod === BOUNDARY_NOT_COMPUTED) {
    return { kind: 'not_computed', method: boundaryMethod, note };
  }
  if (boundaryMethod !== null) {
    return { kind: 'delimited', method: boundaryMethod, note };
  }
  return { kind: 'tool_span', method: recorded(evidence.method), note };
}
