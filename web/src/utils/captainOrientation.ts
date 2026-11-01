/**
 * What the views say about a BGC's nearest candidate captain (T193): whether it is oriented like the BGC's first gene, which side
 * of it the BGC lies on, how far, and which distance threshold the report was consolidated with. Pure: a `CaptainProximity` (or
 * `null`) and the report's `metadata` in, words and a tone out, so every view that shows a captain (the explorer and dashboard
 * table cell, the BGC inspector's Mobilome tab, Track 2) says the same thing and the wording is tested without a browser.
 *
 * The wording is by what the producer recorded (T125), never by what a view would like to claim:
 *  - `same` and `opposite` are the backend's `strand_relation` (T192), and are drawn only when the two recorded strands support
 *    them (a record whose relation contradicts its strands is `undetermined`, never highlighted);
 *  - `undetermined` is a captain whose BGC has no first gene to compare with, or whose first gene's strand is not recorded;
 *  - `not_recorded` is a record written before T192: its `captain_strand` is null or absent (the backend writes 1 or -1 in every
 *    record it produces now, and an older report loaded and written back gets `strand_relation: "undetermined"` from the model's
 *    default, so the relation alone cannot tell the two apart);
 *  - the highlight is for `same` only, and it is a FunSuite heuristic on one genome: no "linked" verdict, no probability. The
 *    state is always carried by its words and by the glyph, never by colour alone.
 */
import type { CaptainProximity } from '../types/bgc';
import { readsStepZeroOutput } from './genePrediction.ts';
import { knownStrand, strandClause } from './geneStrand.ts';
import type { KnownStrand } from './geneStrand.ts';

/**
 * The word for a starfish YR call (T634, board decision 74, the user's decision of 2026-11-01): on a **Starship sequence** (Gene Prediction's output: the dataset's record of its
 * input says so, read by `utils/genePrediction.ts` `readsStepZeroOutput`, the one reader of that record) it is a **captain**; on a **whole genome** it stays a **candidate captain**,
 * because one genome delimits no element. `captainWords(report)` is the ONE place the web decides which, from that record alone (nothing is inferred from the presence of
 * components, of a Gene Prediction summary or of a captain's gene origin); every view that names a captain takes its words from it. It mirrors
 * `src/funsuite_bgc_np/captain_words.py` (`CAPTAIN`, `CANDIDATE_CAPTAIN`), which BGC Annotate's class label and the reconciliation's sentences follow, and `captainWords.test.mjs`
 * keeps the two equal. A report written before T634 keeps whatever its input recorded: the words are the dataset's, not the file's age.
 */
export interface CaptainWords {
  /** The dataset's input was Gene Prediction's output (a Starship sequence). */
  starship: boolean;
  /** `captain` | `candidate captain` */
  singular: string;
  /** `captains` | `candidate captains` */
  plural: string;
  /** `Captain` | `Candidate captain` */
  Singular: string;
  /** `Captains` | `Candidate captains` */
  Plural: string;
}

export const CAPTAIN_WORDS: CaptainWords = { starship: true, singular: 'captain', plural: 'captains', Singular: 'Captain', Plural: 'Captains' };
export const CANDIDATE_CAPTAIN_WORDS: CaptainWords = {
  starship: false,
  singular: 'candidate captain',
  plural: 'candidate captains',
  Singular: 'Candidate captain',
  Plural: 'Candidate captains',
};

/** The words a dataset speaks of a starfish YR call in: `captain` for a Starship sequence, `candidate captain` for anything else (a dataset with no `metadata` included). */
export const captainWords = (report: { metadata?: unknown } | null | undefined): CaptainWords => (readsStepZeroOutput(report) ? CAPTAIN_WORDS : CANDIDATE_CAPTAIN_WORDS);

/** `1 captain` / `3 candidate captains`: a count with its noun. */
export const captainCount = (count: number, words: CaptainWords): string => `${count} ${count === 1 ? words.singular : words.plural}`;

/** The label of a `starfish_captains` record wherever it is shown, in the dataset's words (`Captain (starfish Gene Finder)`; `utils` mirror of `MobilomeDeepDive.CAPTAIN_LABEL`, the genome form). */
export const captainLabel = (words: CaptainWords): string => `${words.Singular} (starfish Gene Finder)`;

/** The heuristic badge wherever the report records the orientation. */
export const HEURISTIC_BADGE_WITH_ORIENTATION = 'FunSuite heuristic: distance and orientation';
/** The badge of a record that does not record it (an older report): only the distance is known. */
export const HEURISTIC_BADGE_DISTANCE_ONLY = 'FunSuite heuristic: distance only';

/** The reading of `same`, as a heuristic and never a verdict. */
export const ORIENTATION_CAVEAT =
  "A captain oriented like the BGC's first gene is more consistent with this BGC being the cargo of a Starship, if one existed. This is a FunSuite heuristic on one genome (a Starship call needs a second genome): not a Starship call and not a probability.";

export type OrientationState = 'same' | 'opposite' | 'undetermined' | 'not_recorded';

/** One arrow of the chip's glyph: the strand it stands for, or `unknown` when that strand is not known. */
export type StrandGlyph = 'right' | 'left' | 'unknown';

/** The chip's text, short enough for a table cell. Every state has its own words, so none relies on its colour. */
export const ORIENTATION_CHIP_TEXT: Record<OrientationState, string> = {
  same: 'Oriented like first gene',
  opposite: 'Oriented against first gene',
  undetermined: 'Orientation undetermined',
  not_recorded: 'Orientation not recorded',
};

export interface CaptainOrientation {
  state: OrientationState;
  /** Only `same` is drawn apart from the others. */
  highlighted: boolean;
  chipText: string;
  /** The state as one clause: "Oriented like the BGC's first gene (AFUA_6G00690)". No strands. */
  sentence: string;
  /** Why the state is `undetermined` or `not_recorded`; null for `same` and `opposite`. */
  reason: string | null;
  captainStrand: KnownStrand | null;
  firstGeneId: string | null;
  firstGeneStrand: KnownStrand | null;
  /** The arrows of the chip: the captain's, then the first gene's (a single `unknown` when nothing is recorded). */
  glyph: StrandGlyph[];
}

const arrowOf = (strand: KnownStrand | null): StrandGlyph => (strand === 1 ? 'right' : strand === -1 ? 'left' : 'unknown');

const NOT_RECORDED_REASON =
  "this report was consolidated before FunSuite recorded the captain's orientation; re-run consolidation to compute it";
const NO_FIRST_GENE_REASON = 'the BGC has no gene record to take a first gene from';
const FIRST_STRAND_REASON = "the first gene's strand is not recorded";
const CONTRADICTION_REASON = 'the recorded relation does not agree with the two recorded strands';

/** The orientation of a nearest captain against the BGC's first gene, from what the record holds and nothing else. */
export function captainOrientation(proximity: CaptainProximity): CaptainOrientation {
  const captainStrand = knownStrand(proximity.captain_strand);
  const firstGeneStrand = knownStrand(proximity.first_gene_strand);
  const firstGeneId = proximity.first_gene_id ?? null;
  const named = firstGeneId ? ` (${firstGeneId})` : '';

  const make = (state: OrientationState, sentence: string, reason: string | null, glyph: StrandGlyph[]): CaptainOrientation => ({
    state,
    highlighted: state === 'same',
    chipText: ORIENTATION_CHIP_TEXT[state],
    sentence,
    reason,
    captainStrand,
    firstGeneId,
    firstGeneStrand,
    glyph,
  });

  const notRecorded = () =>
    make('not_recorded', 'Orientation not recorded in this report', NOT_RECORDED_REASON, ['unknown']);
  const undetermined = (reason: string) =>
    make('undetermined', "Orientation vs the BGC's first gene not determinable", reason, [arrowOf(captainStrand), arrowOf(firstGeneStrand)]);

  if (captainStrand === null) return notRecorded();

  const relation = proximity.strand_relation;
  if (relation === 'same' || relation === 'opposite') {
    // Only what both recorded strands support is drawn as a relation.
    if (firstGeneStrand === null || (relation === 'same') !== (captainStrand === firstGeneStrand)) {
      return undetermined(firstGeneStrand === null ? FIRST_STRAND_REASON : CONTRADICTION_REASON);
    }
    return make(
      relation,
      relation === 'same' ? `Oriented like the BGC's first gene${named}` : `Oriented against the BGC's first gene${named}`,
      null,
      [arrowOf(captainStrand), arrowOf(firstGeneStrand)]
    );
  }
  if (relation === 'undetermined') return undetermined(firstGeneId === null ? NO_FIRST_GENE_REASON : FIRST_STRAND_REASON);
  // A captain strand with no relation beside it is not a record this backend writes: nothing to read.
  return notRecorded();
}

/** The orientation in one sentence with both strands, for a tooltip or an accessible name. */
export function orientationDetail(proximity: CaptainProximity): string {
  const orientation = captainOrientation(proximity);
  if (orientation.state === 'same' || orientation.state === 'opposite') {
    return `${orientation.sentence}: captain ${strandClause(orientation.captainStrand)}, first gene ${strandClause(orientation.firstGeneStrand)}`;
  }
  return `${orientation.sentence}: ${orientation.reason}`;
}

/** The heuristic badge: distance and orientation when the report records the orientation, distance only when it does not. */
export function captainBadge(proximity: CaptainProximity): string {
  return captainOrientation(proximity).state === 'not_recorded' ? HEURISTIC_BADGE_DISTANCE_ONLY : HEURISTIC_BADGE_WITH_ORIENTATION;
}

type CaptainSide = CaptainProximity['bgc_side'];

/** Where the BGC lies relative to the captain, on the captain's strand: the compact form of a table cell. */
export const CAPTAIN_SIDE_SHORT: Record<CaptainSide, string> = {
  '3prime': '3′ of captain',
  '5prime': '5′ of captain',
  overlaps: 'overlaps captain',
};

/** The same fact as a sentence. `3prime` is downstream of the captain, where starfish expects cargo if an element existed. */
export const CAPTAIN_SIDE_SENTENCE: Record<CaptainSide, string> = {
  '3prime': 'The BGC lies downstream (3′) of the captain, the side where starfish expects cargo',
  '5prime': 'The BGC lies upstream (5′) of the captain',
  overlaps: 'The BGC overlaps the captain',
};

/** `1,000 bp`, the way the views write a distance. */
export const formatBpCount = (bp: number): string => `${bp.toLocaleString()} bp`;

/**
 * The distance threshold a report was consolidated with (`metadata.captain_max_distance_bp`, the flat key every path writes since
 * T192), or null for a report that has none (written before T192) or a value that is not a whole number of bp.
 */
export function captainThresholdBp(metadata: { captain_max_distance_bp?: unknown } | null | undefined): number | null {
  const value = metadata?.captain_max_distance_bp;
  return typeof value === 'number' && Number.isInteger(value) && value >= 0 ? value : null;
}

export interface CaptainNone {
  /** The whole sentence: a tooltip, a screen reader, the BGC inspector. */
  text: string;
  /** The words a table cell shows. */
  short: string;
}

const captainsOn = (count: number, scaffold: string, words: CaptainWords) => `${captainCount(count, words)} on contig ${scaffold}`;

/**
 * Why a BGC has no nearest captain although starfish ran and found captains in the genome: the contig has none, or the contig has
 * some and the threshold left them all out. Only the report's own facts are used: the threshold and the captains' contigs. No
 * distance is computed here (the report records one only for a captain kept), so "farther" is the filter's meaning, said only for
 * a report that records its threshold.
 */
export function captainNoneWithin(
  thresholdBp: number | null,
  contigCaptainCount: number,
  scaffold: string,
  words: CaptainWords = CANDIDATE_CAPTAIN_WORDS
): CaptainNone {
  if (contigCaptainCount === 0) {
    return { text: `No ${words.singular} on contig ${scaffold}.`, short: 'None on this contig' };
  }
  if (thresholdBp === null) {
    return {
      text: `No ${words.singular} within the run's distance threshold of this BGC (${captainsOn(contigCaptainCount, scaffold, words)}).`,
      short: 'None within threshold',
    };
  }
  const within = formatBpCount(thresholdBp);
  const touching = thresholdBp === 0 ? ': at 0 bp only a captain that overlaps or touches the BGC counts' : '';
  return {
    text: `No ${words.singular} within ${within} of this BGC${touching} (${captainsOn(contigCaptainCount, scaffold, words)}, all farther).`,
    short: `None within ${within}`,
  };
}

/** The threshold of the report as a sentence for the BGC inspector. */
export function captainThresholdSentence(thresholdBp: number | null): string {
  return thresholdBp === null
    ? 'This report records no distance threshold: it was consolidated before FunSuite had one, so the nearest captain is shown at any distance.'
    : `Distance threshold of this report: ${formatBpCount(thresholdBp)}. A captain farther from the BGC than that is not reported as its nearest.`;
}

/**
 * What Track 2 prints after the name of the nearest captain's marker: the chip's words for a recorded orientation, nothing for a
 * report that does not record one (the marker's tooltip and accessible name still say so).
 */
export function captainMarkerSuffix(orientation: CaptainOrientation): string | null {
  return orientation.state === 'not_recorded' ? null : orientation.chipText;
}

/** CSS px of the outline that draws the marker of a captain oriented like the BGC's first gene apart (width kept at any figure scale). */
export const ORIENTED_MARKER_STROKE_PX = 4;
