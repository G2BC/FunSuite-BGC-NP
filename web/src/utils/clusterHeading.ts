/**
 * The heading of a cluster page, as data (T798, `docs/redesign/proposal.md` §6.2 and §6.12, mock-up `a1`): the cluster's id, its class, its evidence tier, where it lies and how many genes it has,
 * said ONCE, on one line, above the strip. The track's own card no longer says them. Every value is the report's: the tier is a code printed as recorded (`utils/evidenceTier.ts`), the class
 * is the consensus class, the place is the span of the consensus BGC (`max_start` to `max_end`, 1-based inclusive) and the genes are the cluster's own. A BGC that is the whole Gene
 * Prediction sequence has no tier (nothing predicted it: `utils/wholeSequence.ts`) and says that in its place.
 *
 * Pure, so `clusterHeading.test.mjs` runs it over real records without a browser.
 */
import type { ConsolidatedBGC } from '../types/bgc';
import { CLASS_COLORS } from './colorScales.ts';
import { formatBp } from './coordinateMath.ts';
import { evidenceBasis } from './boundaryProvenance.ts';
import { tierView } from './evidenceTier.ts';
import { wholeSequenceView } from './wholeSequence.ts';

export interface ClusterHeadingView {
  /** The cluster's id: the page's one top heading. */
  id: string;
  /** The consensus class as recorded, and its swatch (a second cue beside the words; the swatch is the class palette's, `Other` for a class it does not hold). */
  className: string;
  classColour: string;
  /** The evidence tier: the code as recorded, how it was counted (`3 types`, or `4 tools` for a report written before the evidence tier) and its explanation (a tooltip). `null` for a whole-sequence BGC and for a report that records no tier. */
  tier: { code: string; counted: string | null; title: string } | null;
  /** A BGC that is the whole Gene Prediction sequence: no tier, the tag the Explorer's badge carries and its explanation. */
  wholeSequence: { tag: string; title: string } | null;
  /** `Redu_c0002:279,646-351,228 (71.6 kb)`. */
  location: string;
  /** `22 genes`. */
  genes: string;
}

const bp = (value: number): string => value.toLocaleString('en-US');

export function clusterHeadingView(bgc: ConsolidatedBGC): ClusterHeadingView {
  const whole = wholeSequenceView(bgc);
  const view = tierView(bgc);
  const toolCount = evidenceBasis(bgc.tool_predictions).tools.length;
  const counted = view.kind === 'evidence' ? view.countWords : toolCount > 0 ? `${toolCount} tool${toolCount > 1 ? 's' : ''}` : null;
  const genes = bgc.genes?.length ?? 0;
  const span = Math.max(1, bgc.max_end - bgc.max_start + 1);
  return {
    id: bgc.consolidated_id,
    className: bgc.consensus_class,
    classColour: Object.prototype.hasOwnProperty.call(CLASS_COLORS, bgc.consensus_class) ? CLASS_COLORS[bgc.consensus_class] : CLASS_COLORS.Other,
    tier: whole !== null || view.code === '' ? null : { code: view.code, counted, title: view.title },
    wholeSequence: whole === null ? null : { tag: whole.tag, title: whole.rest },
    location: `${bgc.scaffold}:${bp(bgc.max_start)}-${bp(bgc.max_end)} (${formatBp(span)})`,
    genes: `${genes} ${genes === 1 ? 'gene' : 'genes'}`,
  };
}
