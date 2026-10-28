import type { ConsolidatedBGC } from '../types/bgc';

/**
 * A BGC the consolidation cut out of a larger consensus BGC (T443 part c, board decisions 56 and 57), said in the producer's words.
 *
 * `bgcSplit.ts` is the ONE reader of `split_from`, `anchors` and `split_rule_version` (`frontendGuidelines.test.mjs` fails a read
 * elsewhere): the BGC page's header note and the Explorer's tag take a view from here. A BGC that is whole, and a report written
 * before the split rule (no field), give `null`: nothing is drawn for them, and nothing is worded as "not split" or "not recorded".
 */
export interface SplitView {
  /** The id the BGC had before the split rule cut it (`BGC_050_NC_007201.1` for `BGC_050a_NC_007201.1`). */
  from: string;
  /** The words of the tag in a table cell. */
  tag: string;
  /** The rest of the page's sentence, after "Split from <id>.": why, and the anchors and rule version the report recorded. */
  rest: string;
  anchors: string[];
  ruleVersion: string | null;
}

export function splitView(bgc: ConsolidatedBGC): SplitView | null {
  const from = typeof bgc.split_from === 'string' ? bgc.split_from.trim() : '';
  if (from === '') return null;
  const anchors = (bgc.anchors ?? []).map((anchor) => anchor.locus_tag);
  const ruleVersion = typeof bgc.split_rule_version === 'string' && bgc.split_rule_version !== '' ? bgc.split_rule_version : null;
  const parts = [`The consolidation found more than one independent core anchor in ${from} and cut it between them: this is one part.`];
  if (anchors.length > 0) parts.push(`Its anchor ${anchors.length === 1 ? 'gene' : 'genes'}: ${anchors.join(', ')}.`);
  if (ruleVersion !== null) parts.push(`Split rule ${ruleVersion}.`);
  return { from, tag: `Split from ${from}`, rest: parts.join(' '), anchors, ruleVersion };
}

/** The tail of a row's accessible name for a split BGC (`, split from BGC_050_NC_007201.1`), `''` for a whole one. */
export function splitLabel(bgc: ConsolidatedBGC): string {
  const view = splitView(bgc);
  return view === null ? '' : `, split from ${view.from}`;
}
