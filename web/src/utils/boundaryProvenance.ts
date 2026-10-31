import type { ToolEvidence } from '../types/bgc';
import { formatToolDisplayName } from './colorScales.ts';

/**
 * Where the span of one tool's evidence comes from (T71), read only from what its producer
 * recorded; nothing is inferred from the coordinates.
 *
 * - `delimited`: `metadata.boundary_method` names the method that computed the borders, e.g.
 *   `upstream:cassis@<commit>` for an icsBGC locus cassis.pl delimited (T36).
 * - `not_computed`: the producer recorded `metadata.boundary_method = not_computed`: the span is
 *   the anchor gene alone (an icsBGC anchor-only locus, a SMIPS anchor gene), never a cluster.
 * - `tool_span`: nothing about boundaries was recorded, so the span is the tool's own prediction;
 *   `method` is the evidence's provenance label when one was recorded. With `scope` (below) the span is the whole sequence the tool read.
 */
export type BoundaryKind = 'delimited' | 'not_computed' | 'tool_span';

export interface BoundaryProvenance {
  kind: BoundaryKind;
  /** `metadata.boundary_method` for the first two kinds, the evidence `method` otherwise. */
  method: string | null;
  /** Why the producer computed no boundary (`metadata.boundary_note`), when it said so. */
  note: string | null;
  /** Only when the producer recorded `metadata.scope` `whole_sequence` (T614: CoreFinder's answer for a whole Gene Prediction sequence, which a BGC a detector called takes as its
   * tool prediction): the span is the sequence's and the answer is not a call about this BGC alone. */
  scope?: typeof COREFINDER_WHOLE_SEQUENCE_SCOPE;
}

export const BOUNDARY_NOT_COMPUTED = 'not_computed';

/** `ToolEvidence.metadata.scope` of an answer for a whole sequence: `COREFINDER_WHOLE_SEQUENCE_SCOPE` of `consolidation/models.py` (a test keeps the two equal). */
export const COREFINDER_WHOLE_SEQUENCE_SCOPE = 'whole_sequence';

/** The one sentence every view uses for a span that is an anchor gene (T125). */
export const ANCHOR_ONLY_TEXT = 'anchor gene only: no cluster boundary computed';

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
  const wholeSequence = recorded(evidence.metadata?.scope) === COREFINDER_WHOLE_SEQUENCE_SCOPE;
  return {
    kind: 'tool_span',
    method: recorded(evidence.method),
    note,
    ...(wholeSequence ? { scope: COREFINDER_WHOLE_SEQUENCE_SCOPE } : {}),
  };
}

/**
 * What one evidence span is, in words, for a tooltip or an accessible name (the track, T125):
 * an anchor-only span says so; a delimited span names the method that computed the borders;
 * any other span is the tool's own prediction, named with its provenance label when it has one.
 */
export function boundarySentence(provenance: BoundaryProvenance, toolDisplayName: string): string {
  if (provenance.kind === 'not_computed') return ANCHOR_ONLY_TEXT;
  if (provenance.kind === 'delimited') return `cluster span, borders computed by ${provenance.method}`;
  if (provenance.scope !== undefined) {
    return `${toolDisplayName}'s answer for the whole sequence, not for this BGC alone (${provenance.method ?? 'method not recorded'})`;
  }
  return `${toolDisplayName}'s own predicted span (${provenance.method ?? 'method not recorded'})`;
}

export interface EvidenceBasis {
  /** Distinct tools by display name, first-seen order: what the consensus tier counts. */
  tools: string[];
  /** Tools whose every row in this BGC is an anchor-only span: they locate a gene, not a cluster. */
  anchorOnlyTools: string[];
  /** The other tools: at least one row carries a span the tool (or cassis.pl) computed. */
  spanTools: string[];
  /** Every tool is anchor-only: the BGC's span is an anchor gene and no tool computed a boundary. */
  allAnchorOnly: boolean;
}

/**
 * Splits the distinct tools of one BGC by whether any of their rows carries a computed span. The
 * consolidation counts every distinct tool name toward the tier, anchor-only ones included
 * (`ConsolidatedBGC.consensus_tier`); this only says how many of the counted tools are anchor-only.
 */
export function evidenceBasis(
  predictions: ReadonlyArray<Pick<ToolEvidence, 'tool_name' | 'method' | 'metadata'>> | null | undefined
): EvidenceBasis {
  const hasSpan = new Map<string, boolean>();
  for (const evidence of predictions ?? []) {
    const name = formatToolDisplayName(evidence.tool_name);
    const computed = boundaryProvenance(evidence).kind !== 'not_computed';
    hasSpan.set(name, (hasSpan.get(name) ?? false) || computed);
  }
  const tools = [...hasSpan.keys()];
  const anchorOnlyTools = tools.filter((name) => hasSpan.get(name) === false);
  const spanTools = tools.filter((name) => hasSpan.get(name) === true);
  return { tools, anchorOnlyTools, spanTools, allAnchorOnly: tools.length > 0 && spanTools.length === 0 };
}

/**
 * The reasons the producers recorded for an anchor-only span (`metadata.boundary_note`, T431), verbatim, each once, in the order of the
 * evidence: why no boundary was computed, which an anchor-only mark must say beside the words "anchor gene only". Empty when no
 * anchor-only evidence recorded one (nothing is inferred).
 */
export function anchorOnlyNotes(predictions: ReadonlyArray<Pick<ToolEvidence, 'method' | 'metadata'>> | null | undefined): string[] {
  const notes: string[] = [];
  for (const evidence of predictions ?? []) {
    const provenance = boundaryProvenance(evidence);
    if (provenance.kind === 'not_computed' && provenance.note !== null && !notes.includes(provenance.note)) notes.push(provenance.note);
  }
  return notes;
}
