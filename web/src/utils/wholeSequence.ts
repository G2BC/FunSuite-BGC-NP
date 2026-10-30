import type { ConsolidatedBGC, WholeStarshipRuleMetadata } from '../types/bgc';

/**
 * A BGC that is the whole Gene Prediction sequence because no BGC Mining tool called a BGC on it (T589, the user's rule of 2026-10-30), said in the
 * producer's words.
 *
 * `wholeSequence.ts` is the ONE reader of `whole_sequence` of a BGC and of `metadata.whole_starship_bgc` of a report
 * (`frontendGuidelines.test.mjs` fails a read elsewhere): the BGC page's note, the Explorer's and the dashboard's badge, the track's export
 * subtitle and the zero-BGC notice take their words from here. A BGC a detector called, and a report written before the rule, give `null`:
 * nothing is drawn for them, and nothing is worded as "detected" or "not recorded". This BGC is a unit of analysis made by a FunSuite rule,
 * NEVER a detection: no view calls it predicted, shows a tier or counts it as a tool's agreement.
 */
export interface WholeSequenceView {
  /** The words of the badge in a table cell, in place of the tier. */
  tag: string;
  /** The bold first sentence of the page's note. */
  heading: string;
  /** The rest of the note: why, what it spans and the rule's version, as the report recorded them. */
  rest: string;
  reason: string;
  ruleVersion: string;
  method: string;
  detectorsAsked: string[];
  genes: number;
}

export const WHOLE_SEQUENCE_TAG = 'Whole sequence, no detector called it';
export const WHOLE_SEQUENCE_HEADING = 'Whole-sequence BGC, not a detection.';

export function wholeSequenceView(bgc: ConsolidatedBGC): WholeSequenceView | null {
  const record = bgc.whole_sequence;
  if (record === undefined || record === null) return null;
  const reason = typeof record.reason === 'string' ? record.reason.trim() : '';
  const ruleVersion = typeof record.rule_version === 'string' ? record.rule_version : '';
  const parts: string[] = [];
  if (reason !== '') parts.push(reason);
  parts.push(
    `It spans the whole sequence (${record.start.toLocaleString()}-${record.end.toLocaleString()} bp) with ${record.gene_count} gene${record.gene_count === 1 ? '' : 's'} from Gene Prediction; it has no tool prediction, no detector support and no core.`,
  );
  if (ruleVersion !== '') parts.push(`Rule ${record.method}, version ${ruleVersion}.`);
  return {
    tag: WHOLE_SEQUENCE_TAG,
    heading: WHOLE_SEQUENCE_HEADING,
    rest: parts.join(' '),
    reason,
    ruleVersion,
    method: record.method,
    detectorsAsked: [...(record.detectors_asked ?? [])],
    genes: record.gene_count,
  };
}

/** The tail of a row's accessible name for a whole-sequence BGC (`, whole sequence, no detector called it`), `''` for a detected one. */
export function wholeSequenceLabel(bgc: ConsolidatedBGC): string {
  return wholeSequenceView(bgc) === null ? '' : `, ${WHOLE_SEQUENCE_TAG.toLowerCase()}`;
}

/** The track's export subtitle in place of `Consensus: Low (0 Tools)`: nothing predicted this BGC. `null` for a detected BGC. */
export function wholeSequenceSubtitle(bgc: ConsolidatedBGC): string | null {
  return wholeSequenceView(bgc) === null ? null : WHOLE_SEQUENCE_TAG;
}

/** How many of the BGCs are whole-sequence BGCs. */
export function wholeSequenceCount(bgcs: readonly ConsolidatedBGC[]): number {
  return bgcs.filter((bgc) => wholeSequenceView(bgc) !== null).length;
}

/** The tail of the dashboard tile of the BGC count (` · 1 whole sequence, not a detection`), `''` when every BGC was called by a detector. */
export function wholeSequenceTileNote(bgcs: readonly ConsolidatedBGC[]): string {
  const count = wholeSequenceCount(bgcs);
  return count === 0 ? '' : ` · ${count} whole sequence${count === 1 ? '' : 's'}, not a detection`;
}

/** The dashboard's sentence beside the BGC count, `null` when every BGC was called by a detector. */
export function wholeSequenceNote(bgcs: readonly ConsolidatedBGC[]): string | null {
  const count = wholeSequenceCount(bgcs);
  if (count === 0) return null;
  return count === 1 && bgcs.length === 1
    ? 'The one BGC is the whole Gene Prediction sequence: no BGC Mining tool called a BGC, so it is analysed as one BGC by a FunSuite rule. It is not a detection.'
    : `${count} of the ${bgcs.length} BGCs ${count === 1 ? 'is' : 'are'} the whole Gene Prediction sequence analysed as one BGC by a FunSuite rule: no BGC Mining tool called ${count === 1 ? 'it' : 'them'}. Not a detection.`;
}

/**
 * What the report records of the rule (`metadata.whole_starship_bgc`) for a report that has NO BGC: why the rule did not make one for this
 * Gene Prediction input (switched off, or the input holds more than one sequence). `null` when the report records no rule (an input that did not come
 * from Gene Prediction, or a report written before T589) or when the rule did apply (the BGC says it itself).
 */
export function wholeSequenceRuleNote(metadata: unknown): string | null {
  if (typeof metadata !== 'object' || metadata === null) return null;
  const record = (metadata as { whole_starship_bgc?: WholeStarshipRuleMetadata | null }).whole_starship_bgc;
  if (record === undefined || record === null || record.applied) return null;
  const reason = typeof record.reason === 'string' ? record.reason.trim() : '';
  return `This Gene Prediction input has no whole-sequence BGC (rule ${record.method}, version ${record.rule_version}): ${reason === '' ? 'the record gives no reason' : reason}.`;
}
