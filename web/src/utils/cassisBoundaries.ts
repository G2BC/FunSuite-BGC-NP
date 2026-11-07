import type { CassisBoundaryEvidence, ConsolidatedBGC, ToolEvidence } from '../types/bgc';
import { formatBp } from './coordinateMath.ts';
import { ruleWords } from './firstDrawableCall.ts';
import { BGC_MINING, stepTitle } from './steps.ts';

/**
 * A BGC's CASSIS boundary evidence, in the words of the record (T318; data dictionary 2.A, `docs/data_dictionary.md`).
 *
 * `ConsolidatedBGC.cassis_boundary_evidence` lists every CASSIS prediction of the BGC's borders around one anchor gene that came
 * with its tool predictions, of two implementations told apart by `method`: antiSMASH's own CASSIS (`upstream:antismash-cassis@<version>`)
 * and the standalone `cassis.pl` (`upstream:cassis@<commit>`). It is boundary evidence only: it adds no tool to the tier and moves no
 * border. The BGC page shows it in one card (`components/inspector/CassisBoundariesCard.tsx`); this module is the ONE reader of the list
 * and of the metadata that says which prediction was kept (`frontendGuidelines.test.mjs` fails any other reader of the fields below).
 *
 * What the card shows, and where each word comes from:
 *
 * - An entry is told apart by its `method`, mechanically: `antismash-cassis` is "antiSMASH's own CASSIS", `cassis` is "cassis.pl,
 *   standalone", any other label is printed as recorded. The two implementations record different numbers (antiSMASH: `abundance`,
 *   `motif_score` as the sum of two border motifs' E-values; `cassis.pl`: one E-value per border motif, and the gene count and abundance
 *   only in its `CASSIS` tool prediction's `boundary_selection`), so a detail is printed under the caption of its own implementation and
 *   there is no shared "score" column and no sort by score.
 * - An entry is SHOWN (visible by default) unless a record says it was set aside: antiSMASH's `in_antismash_region === false` (its
 *   containment filter dropped it) or a `cassis.pl` cluster that is not the one its anchor's `CASSIS` tool prediction names in
 *   `metadata.boundary_selection.kept`. The set-aside entries stay in the list, behind a disclosure per anchor, with their count.
 * - FunSuite's own pick (T369, decision 42, `funsuite-heuristic:most-genes`) is told only where the record says it: for `cassis.pl`
 *   by the `CASSIS` tool prediction of the entry's `source_id` (`boundary_selection.kept` equal to the entry's `metadata.result_dir`);
 *   for an anchor the `icsbgc` locus took from antiSMASH's CASSIS by the `icsbgc` tool prediction whose `boundary_method` is the entry's
 *   `method`, whose first anchor is the entry's anchor and whose `boundary_start_gene` / `boundary_end_gene` are the entry's border
 *   genes, and only when exactly one entry of the anchor fits that. An entry that does not join says nothing about "kept".
 * - Two implementations that do not name the same border genes for one anchor are said so, and the card does not rank them.
 *
 * A BGC without the list (`[]`, absent, or a value that is not a list) gives null: the card is not drawn.
 *
 * Pure: types and sibling pure helpers only, so `cassisBoundaries.test.mjs` runs it without a browser.
 */

export type CassisImplementation = 'antismash' | 'cassis_pl' | 'other';

/** The words of each implementation, from `method` (the two a record may carry; any other label is printed as recorded). */
export const ANTISMASH_WORDS = "antiSMASH's own CASSIS";
export const CASSIS_PL_WORDS = 'cassis.pl, standalone';

/** The sentences the card prints that are not a record's own words; each is pinned to the data dictionary 2.A by `cassisBoundaries.test.mjs`. */
export const CASSIS_BOUNDARY_SENTENCES = {
  /** Under the card's header: what the list is (dictionary: "Boundary evidence only: it adds no tool to `metadata.tools` or the tier"). */
  intro: `Boundary evidence from ${stepTitle(BGC_MINING)}. This list adds no tool to the consensus tier and moves no border of the BGC.`,
  /** An antiSMASH prediction whose `in_antismash_region` is false (dictionary: "its containment filter dropped it"). */
  droppedByAntismash:
    'Not kept by antiSMASH: its containment filter dropped it, because it lies wholly inside a larger prediction for the same anchor.',
  /** An antiSMASH prediction with no `in_antismash_region` (a producer that did not record it). */
  antismashKeptNotRecorded: 'Whether antiSMASH kept it is not recorded.',
  /** A `cassis.pl` cluster that no `CASSIS` tool prediction accounts for (an older report, or a prediction the BGC does not hold). */
  funsuiteKeptNotRecorded: 'Whether FunSuite kept it is not recorded.',
  /** Two implementations that name different border genes for one anchor. */
  bordersDiffer:
    'The two implementations do not name the same border genes. Both are listed as recorded; this list does not rank them.',
  /** Boundary evidence a rule set aside (dictionary: "the others are records of this list only"). */
  evidenceOnly: 'Boundary evidence only.',
  /** A prediction with no gene count recorded. */
  genesNotRecorded: 'not recorded',
} as const;

const ICS_TOOL = 'icsbgc';
const CASSIS_TOOL = 'CASSIS';

/** One row of an entry's details: the caption (the record's own key, or the dictionary's words) and the value as recorded. */
export interface DetailRow {
  caption: string;
  value: string;
}

/** Where the entry's bar lies on the card's common axis, in percent of its width. */
export interface StripBox {
  leftPct: number;
  widthPct: number;
}

/** One CASSIS prediction, ready to print. */
export interface CassisEntryView {
  /** Position in the record's list: a stable key. */
  id: string;
  anchor: string;
  implementation: CassisImplementation;
  /** "antiSMASH's own CASSIS", "cassis.pl, standalone", or the recorded label. */
  implementationWords: string;
  /** `method` as recorded. */
  method: string;
  start: number;
  end: number;
  /** "2,327,495-2,367,679 (40.2 kb)": `rangeWords`, a space and `lengthWords` in parentheses. */
  spanWords: string;
  /** "2,327,495-2,367,679": 1-based inclusive, as the dictionary states it. */
  rangeWords: string;
  /** "40.2 kb". */
  lengthWords: string;
  firstGene: string;
  lastGene: string;
  /** Genes the producer counted in the prediction, or null when it recorded none. */
  genes: number | null;
  /** "16", or "not recorded". */
  genesWords: string;
  /** Visible by default: no record says it was set aside. */
  shown: boolean;
  /** Why it was set aside, in words, when it was (the entry's status sentences carry the rest). */
  setAsideBy: 'antismash' | 'funsuite' | null;
  /** Whether a record says FunSuite kept it (T369). */
  keptByFunsuite: boolean;
  /** Whether antiSMASH kept it in its region (`in_antismash_region`). */
  keptByAntismash: boolean;
  /** What happened to it, in sentences (at least one). */
  statuses: string[];
  /** antiSMASH's `note` as written, else null. */
  note: string | null;
  details: DetailRow[];
  strip: StripBox;
  /** The strip's accessible name: the same numbers in words. */
  stripLabel: string;
}

export interface AnchorGroupView {
  anchor: string;
  /** The entries visible by default: antiSMASH's first, then `cassis.pl`'s, each in the list's order. */
  shown: CassisEntryView[];
  /** The entries a record set aside, in the list's order. */
  setAside: CassisEntryView[];
  /** "41 other predictions for AFUA_5G15060"; null when none was set aside. */
  setAsideWords: string | null;
  /** Who set them aside and how many: "antiSMASH dropped 41"; null when none was set aside. */
  setAsideBreakdown: string | null;
  /** The sentence about the border genes of the two implementations' shown entries, or null when it has nothing to say. */
  borders: string | null;
  /** "2 predictions shown", for the group's heading. */
  countsWords: string;
}

export interface CassisAxis {
  start: number;
  end: number;
  /** "2,273,973-2,410,042 (136.1 kb)". */
  words: string;
  /** A prediction lies outside the BGC's span: the axis is wider than the BGC. */
  widened: boolean;
  /** The BGC's own span in words. */
  bgcWords: string;
  /** Said when the axis is wider than the BGC's span, else null. */
  note: string | null;
}

export interface CassisBoundariesView {
  bgcId: string;
  total: number;
  antismash: number;
  cassisPl: number;
  other: number;
  anchors: number;
  /** "5 predictions for 3 anchor genes (antiSMASH 3, cassis.pl 2)": the collapsed header. */
  summary: string;
  intro: string;
  axis: CassisAxis;
  groups: AnchorGroupView[];
  /** Records of the list that were not a prediction (no anchor, no span): left out; 0 for a conforming report. */
  unreadable: number;
  /** Said when `unreadable` is not 0, else null. */
  unreadableWords: string | null;
}

// ---------------------------------------------------------------------------------------------
// Reading the record
// ---------------------------------------------------------------------------------------------

const asObject = (value: unknown): Record<string, unknown> | null =>
  typeof value === 'object' && value !== null && !Array.isArray(value) ? (value as Record<string, unknown>) : null;

const nonEmptyString = (value: unknown): string | null =>
  typeof value === 'string' && value.trim() !== '' ? value.trim() : null;

/** A number the producer wrote as a number or as a numeric string (antiSMASH writes `genes` as 8 and `subregion_number` as "4"). */
const numberOf = (value: unknown): number | null => {
  if (typeof value === 'number') return Number.isFinite(value) ? value : null;
  if (typeof value === 'string' && value.trim() !== '' && Number.isFinite(Number(value))) return Number(value);
  return null;
};

const positionOf = (value: unknown): number | null => {
  const n = numberOf(value);
  return n !== null && Number.isInteger(n) && n >= 1 ? n : null;
};

/** The recorded text of a qualifier: a string, or a number or boolean written out; null for anything else. */
const textOf = (value: unknown): string | null => {
  if (typeof value === 'string') return value.trim() === '' ? null : value.trim();
  if (typeof value === 'number' && Number.isFinite(value)) return String(value);
  if (typeof value === 'boolean') return String(value);
  return null;
};

/** `1234567` as `1,234,567`: the grouping does not follow the browser's locale, so a pinned test text is the page's. */
export function groupedPosition(n: number): string {
  return String(n).replace(/\B(?=(\d{3})+(?!\d))/g, ',');
}

const lengthOf = (start: number, end: number): number => end - start + 1;

/** "2,327,495-2,367,679": 1-based inclusive, as the dictionary states it. */
export function rangeWords(start: number, end: number): string {
  return `${groupedPosition(start)}-${groupedPosition(end)}`;
}

/** "2,327,495-2,367,679 (40.2 kb)". */
export function spanWords(start: number, end: number): string {
  return `${rangeWords(start, end)} (${formatBp(lengthOf(start, end))})`;
}

const plural = (n: number, one: string, many: string): string => `${n} ${n === 1 ? one : many}`;

/** The implementation a `method` label names, mechanically: `upstream:antismash-cassis@8.0.4` or `upstream:cassis@aacb854`. */
export function implementationOf(method: string): CassisImplementation {
  if (!method.startsWith('upstream:')) return 'other';
  const tool = method.slice('upstream:'.length).split('@')[0];
  if (tool === 'antismash-cassis') return 'antismash';
  if (tool === 'cassis') return 'cassis_pl';
  return 'other';
}

const WORDS: Record<CassisImplementation, (method: string) => string> = {
  antismash: () => ANTISMASH_WORDS,
  cassis_pl: () => CASSIS_PL_WORDS,
  other: (method) => method,
};

interface RawEntry {
  index: number;
  anchor: string;
  start: number;
  end: number;
  firstGene: string;
  lastGene: string;
  method: string;
  implementation: CassisImplementation;
  sourceId: string;
  inRegion: boolean | null;
  metadata: Record<string, unknown>;
}

function readEntry(value: unknown, index: number): RawEntry | null {
  const raw = asObject(value);
  if (raw === null) return null;
  const anchor = nonEmptyString(raw.anchor);
  const method = nonEmptyString(raw.method);
  const start = positionOf(raw.start);
  const end = positionOf(raw.end);
  const firstGene = nonEmptyString(raw.first_gene);
  const lastGene = nonEmptyString(raw.last_gene);
  if (anchor === null || method === null || start === null || end === null || end < start) return null;
  if (firstGene === null || lastGene === null) return null;
  return {
    index,
    anchor,
    start,
    end,
    firstGene,
    lastGene,
    method,
    implementation: implementationOf(method),
    sourceId: nonEmptyString(raw.source_id) ?? '',
    inRegion: typeof raw.in_antismash_region === 'boolean' ? raw.in_antismash_region : null,
    metadata: asObject(raw.metadata) ?? {},
  };
}

/** What a `CASSIS` tool prediction recorded about the clusters `cassis.pl` reported for its anchor (`metadata.boundary_selection`). */
interface CassisSelection {
  rule: string | null;
  kept: string | null;
  keptRank: number | null;
  keptGenes: number | null;
  candidates: Array<{ resultDir: string; start: number | null; end: number | null; genes: number | null; abundance: string | null; rank: number }>;
}

function readSelection(prediction: ToolEvidence): CassisSelection | null {
  const selection = asObject(asObject(prediction.metadata)?.boundary_selection);
  if (selection === null) return null;
  const candidates = Array.isArray(selection.candidates) ? (selection.candidates as unknown[]) : [];
  return {
    rule: ruleWords(selection.method),
    kept: nonEmptyString(selection.kept),
    keptRank: numberOf(selection.kept_rank),
    keptGenes: numberOf(selection.kept_genes),
    candidates: candidates.flatMap((value, index) => {
      const candidate = asObject(value);
      const resultDir = nonEmptyString(candidate?.result_dir);
      if (candidate === null || resultDir === null) return [];
      const abundance = Array.isArray(candidate.abundance) ? candidate.abundance.map((n) => textOf(n) ?? '?').join(' / ') : null;
      return [{ resultDir, start: positionOf(candidate.start), end: positionOf(candidate.end), genes: numberOf(candidate.genes), abundance, rank: index + 1 }];
    }),
  };
}

/** The `icsbgc` locus that took its borders from an antiSMASH CASSIS prediction, as the tool prediction records it. */
interface IcsLocus {
  anchor: string;
  method: string | null;
  startGene: string;
  endGene: string;
  rule: string | null;
  rank: number | null;
}

function readIcsLoci(predictions: ReadonlyArray<ToolEvidence>): IcsLocus[] {
  const loci: IcsLocus[] = [];
  for (const prediction of predictions) {
    if (prediction.tool_name !== ICS_TOOL) continue;
    const md = asObject(prediction.metadata);
    if (md === null) continue;
    const rule = ruleWords(md.boundary_selection);
    const startGene = nonEmptyString(md.boundary_start_gene);
    const endGene = nonEmptyString(md.boundary_end_gene);
    if (rule === null || startGene === null || endGene === null) continue;
    const coAnchors = new Set((Array.isArray(md.co_anchor_locus_tags) ? md.co_anchor_locus_tags : []).map(String));
    const cores = (Array.isArray(md.core_genes) ? md.core_genes : []).map(String).filter((gene) => !coAnchors.has(gene));
    if (cores.length === 0) continue;
    const rank = numberOf(md.boundary_rank);
    loci.push({
      anchor: cores[0],
      method: nonEmptyString(md.boundary_method) ?? nonEmptyString(prediction.method),
      startGene,
      endGene,
      rule,
      rank: rank !== null && Number.isInteger(rank) && rank >= 1 ? rank : null,
    });
  }
  return loci;
}

// ---------------------------------------------------------------------------------------------
// Details
// ---------------------------------------------------------------------------------------------

/** The qualifiers of antiSMASH's CASSIS prediction, under the keys antiSMASH wrote them (data dictionary 2.A, `metadata`). */
const ANTISMASH_DETAILS: ReadonlyArray<readonly [string, string]> = [
  ['abundance', 'abundance'],
  ['abundance_left', 'abundance_left'],
  ['abundance_right', 'abundance_right'],
  ['motif_left', 'motif_left'],
  ['motif_right', 'motif_right'],
  ['motif_score', "motif_score (the sum of the two border motifs' MEME E-values, lower is better)"],
  ['motif_score_left', 'motif_score_left'],
  ['motif_score_right', 'motif_score_right'],
  ['promoters', 'promoters'],
  ['promoter_left', 'promoter_left'],
  ['promoter_right', 'promoter_right'],
  ['subregion_number', 'subregion_number'],
  ['location', 'location (antiSMASH, 0-based and end-exclusive)'],
  ['contig_edge', 'contig_edge'],
];

function antismashDetails(metadata: Record<string, unknown>): DetailRow[] {
  const rows: DetailRow[] = [];
  for (const [key, caption] of ANTISMASH_DETAILS) {
    const value = textOf(metadata[key]);
    if (value !== null) rows.push({ caption, value });
  }
  return rows;
}

function cassisPlDetails(metadata: Record<string, unknown>, candidate: CassisSelection['candidates'][number] | null): DetailRow[] {
  const rows: DetailRow[] = [];
  const resultDir = textOf(metadata.result_dir);
  if (resultDir !== null) rows.push({ caption: 'result_dir', value: resultDir });
  const upstream = textOf(metadata.upstream_border_motif);
  if (upstream !== null) rows.push({ caption: 'upstream_border_motif', value: upstream });
  const downstream = textOf(metadata.downstream_border_motif);
  if (downstream !== null) rows.push({ caption: 'downstream_border_motif', value: downstream });
  const scores = asObject(metadata.motif_scores);
  if (scores !== null) {
    // The caption is the record's own (`motif_score_type`): cassis.pl scores each border motif, there is no one score of the prediction.
    const type = textOf(metadata.motif_score_type) ?? 'motif_scores';
    const value = Object.entries(scores)
      .map(([motif, score]) => `${motif}: ${textOf(score) ?? 'not recorded'}`)
      .join('; ');
    if (value !== '') rows.push({ caption: `motif_scores (${type})`, value });
  }
  const promoterCount = textOf(metadata.promoter_count);
  if (promoterCount !== null) rows.push({ caption: 'promoter_count', value: promoterCount });
  const firstPromoter = textOf(metadata.first_promoter);
  if (firstPromoter !== null) rows.push({ caption: 'first_promoter', value: firstPromoter });
  const lastPromoter = textOf(metadata.last_promoter);
  if (lastPromoter !== null) rows.push({ caption: 'last_promoter', value: lastPromoter });
  if (candidate?.abundance) {
    rows.push({
      caption: "abundance (upstream / downstream: the rows of cassis.pl's table naming each border, in its CASSIS tool prediction)",
      value: candidate.abundance,
    });
  }
  return rows;
}

// ---------------------------------------------------------------------------------------------
// The view
// ---------------------------------------------------------------------------------------------

const roundPct = (n: number): number => Math.round(n * 1000) / 1000;

type BgcInput = Pick<ConsolidatedBGC, 'consolidated_id' | 'max_start' | 'max_end' | 'tool_predictions'> & {
  cassis_boundary_evidence?: ReadonlyArray<CassisBoundaryEvidence> | null;
};

/**
 * The CASSIS boundary evidence of a BGC for the card, or null when the BGC has none (the list is absent, empty, not a list, or holds
 * nothing readable): the card is then not drawn and the page is what it was.
 */
export function cassisBoundaries(bgc: BgcInput | null | undefined): CassisBoundariesView | null {
  const recorded: unknown = bgc?.cassis_boundary_evidence;
  if (!bgc || !Array.isArray(recorded)) return null;
  const entries = (recorded as unknown[]).flatMap((value, index) => {
    const entry = readEntry(value, index);
    return entry === null ? [] : [entry];
  });
  const unreadable = recorded.length - entries.length;
  if (entries.length === 0) return null;

  const predictions: ToolEvidence[] = Array.isArray(bgc.tool_predictions) ? bgc.tool_predictions : [];
  const selections = new Map<string, CassisSelection>();
  for (const prediction of predictions) {
    if (prediction.tool_name !== CASSIS_TOOL) continue;
    const selection = readSelection(prediction);
    if (selection !== null && !selections.has(prediction.original_id)) selections.set(prediction.original_id, selection);
  }
  const icsLoci = readIcsLoci(predictions);

  // The antiSMASH entries an icsbgc locus took its borders from: one locus, one entry, and only when exactly one entry fits.
  const icsKept = new Map<number, IcsLocus>();
  for (const locus of icsLoci) {
    const fits = entries.filter(
      (entry) =>
        entry.implementation === 'antismash' &&
        entry.anchor === locus.anchor &&
        entry.method === locus.method &&
        entry.firstGene === locus.startGene &&
        entry.lastGene === locus.endGene,
    );
    if (fits.length === 1 && !icsKept.has(fits[0].index)) icsKept.set(fits[0].index, locus);
  }

  // The axis: the BGC's span, widened (never clipped) to hold every prediction.
  const bgcStart = positionOf(bgc.max_start);
  const bgcEnd = positionOf(bgc.max_end);
  const lowest = Math.min(...entries.map((entry) => entry.start));
  const highest = Math.max(...entries.map((entry) => entry.end));
  const hasBgcSpan = bgcStart !== null && bgcEnd !== null && bgcEnd >= bgcStart;
  const axisStart = hasBgcSpan ? Math.min(bgcStart, lowest) : lowest;
  const axisEnd = hasBgcSpan ? Math.max(bgcEnd, highest) : highest;
  const axisLength = lengthOf(axisStart, axisEnd);
  const widened = hasBgcSpan && (axisStart !== bgcStart || axisEnd !== bgcEnd);

  const views = entries.map((entry): CassisEntryView => {
    const metadata = entry.metadata;
    const statuses: string[] = [];
    let genes: number | null = null;
    let details: DetailRow[] = [];
    let note: string | null = null;
    let shown = true;
    let setAsideBy: CassisEntryView['setAsideBy'] = null;
    let keptByFunsuite = false;
    let keptByAntismash = false;

    if (entry.implementation === 'antismash') {
      genes = numberOf(metadata.genes);
      note = textOf(metadata.note);
      details = antismashDetails(metadata);
      if (entry.inRegion === true) {
        keptByAntismash = true;
        const subregion = textOf(metadata.subregion_number);
        statuses.push(
          subregion === null ? `Kept by antiSMASH in ${entry.sourceId}.` : `Kept by antiSMASH as subregion ${subregion} of ${entry.sourceId}.`,
        );
      } else if (entry.inRegion === false) {
        shown = false;
        setAsideBy = 'antismash';
        statuses.push(CASSIS_BOUNDARY_SENTENCES.droppedByAntismash);
      } else {
        statuses.push(CASSIS_BOUNDARY_SENTENCES.antismashKeptNotRecorded);
      }
      const locus = icsKept.get(entry.index);
      if (locus) {
        keptByFunsuite = true;
        shown = true;
        setAsideBy = null;
        const rank = locus.rank === null ? '' : `; rank ${locus.rank} in antiSMASH's order`;
        statuses.push(`Kept by FunSuite as the icsBGC locus of this anchor (${locus.rule}${rank}).`);
      }
    } else if (entry.implementation === 'cassis_pl') {
      const selection = selections.get(entry.sourceId) ?? null;
      const resultDir = textOf(metadata.result_dir);
      const candidate =
        selection && resultDir !== null
          ? (selection.candidates.find((c) => c.resultDir === resultDir && (c.start === null || c.start === entry.start) && (c.end === null || c.end === entry.end)) ?? null)
          : null;
      genes = candidate?.genes ?? null;
      details = cassisPlDetails(metadata, candidate);
      // The place in cassis.pl's order is the candidate's position in the list the tool prediction records; said only when the
      // prediction's own `kept_rank` agrees with it.
      const rank =
        candidate && (selection?.keptRank == null || selection.kept !== resultDir || selection.keptRank === candidate.rank)
          ? `rank ${candidate.rank} in cassis.pl's order`
          : null;
      if (selection === null || selection.kept === null || resultDir === null) {
        statuses.push(CASSIS_BOUNDARY_SENTENCES.funsuiteKeptNotRecorded);
      } else if (selection.kept === resultDir) {
        keptByFunsuite = true;
        const rule = [selection.rule, rank].filter((part): part is string => part !== null).join('; ');
        statuses.push(`Kept by FunSuite as this anchor's CASSIS prediction${rule === '' ? '' : ` (${rule})`}.`);
      } else {
        shown = false;
        setAsideBy = 'funsuite';
        const kept = selection.candidates.find((c) => c.resultDir === selection.kept) ?? null;
        const keptCount = selection.keptGenes ?? kept?.genes ?? null;
        const counts =
          keptCount === null ? '' : ` (${plural(keptCount, 'gene', 'genes')}${genes === null ? '' : `; this one has ${genes}`})`;
        const rule = selection.rule === null ? '' : ` under its rule, ${selection.rule}`;
        statuses.push(
          `Not kept as this anchor's CASSIS prediction: FunSuite kept ${selection.kept}${counts}${rule}. ${CASSIS_BOUNDARY_SENTENCES.evidenceOnly}`,
        );
      }
    } else {
      statuses.push('Which implementation made it, and whether it was kept, is not recorded.');
    }

    const words = WORDS[entry.implementation](entry.method);
    const span = spanWords(entry.start, entry.end);
    return {
      id: `e${entry.index}`,
      anchor: entry.anchor,
      implementation: entry.implementation,
      implementationWords: words,
      method: entry.method,
      start: entry.start,
      end: entry.end,
      spanWords: span,
      rangeWords: rangeWords(entry.start, entry.end),
      lengthWords: formatBp(lengthOf(entry.start, entry.end)),
      firstGene: entry.firstGene,
      lastGene: entry.lastGene,
      genes,
      genesWords: genes === null ? CASSIS_BOUNDARY_SENTENCES.genesNotRecorded : String(genes),
      shown,
      setAsideBy,
      keptByFunsuite,
      keptByAntismash,
      statuses,
      note,
      details,
      strip: {
        leftPct: roundPct(((entry.start - axisStart) / axisLength) * 100),
        widthPct: roundPct((lengthOf(entry.start, entry.end) / axisLength) * 100),
      },
      stripLabel: `${words}, anchor ${entry.anchor}: ${span}, on an axis of ${groupedPosition(axisStart)}-${groupedPosition(axisEnd)}`,
    };
  });

  // Groups by anchor, in the order their first prediction comes in the list (sorted by start, end, anchor, method).
  const byAnchor = new Map<string, CassisEntryView[]>();
  for (const view of views) {
    const list = byAnchor.get(view.anchor);
    if (list) list.push(view);
    else byAnchor.set(view.anchor, [view]);
  }
  const ORDER: Record<CassisImplementation, number> = { antismash: 0, cassis_pl: 1, other: 2 };
  const groups = [...byAnchor.entries()].map(([anchor, list]): AnchorGroupView => {
    const shownEntries = list.filter((entry) => entry.shown).sort((a, b) => ORDER[a.implementation] - ORDER[b.implementation]);
    const setAside = list.filter((entry) => !entry.shown);
    const antismashDropped = setAside.filter((entry) => entry.setAsideBy === 'antismash').length;
    const clustersNotKept = setAside.filter((entry) => entry.setAsideBy === 'funsuite').length;
    const breakdown = [
      antismashDropped > 0 ? `antiSMASH dropped ${antismashDropped}` : null,
      clustersNotKept > 0 ? `${plural(clustersNotKept, 'cassis.pl cluster', 'cassis.pl clusters')} not kept by FunSuite` : null,
    ].filter((part): part is string => part !== null);
    return {
      anchor,
      shown: shownEntries,
      setAside,
      setAsideWords: setAside.length === 0 ? null : `${plural(setAside.length, 'other prediction', 'other predictions')} for ${anchor}`,
      setAsideBreakdown: setAside.length === 0 ? null : breakdown.join('; '),
      borders: bordersSentence(shownEntries),
      countsWords: `${plural(shownEntries.length, 'prediction', 'predictions')} shown${setAside.length > 0 ? `, ${setAside.length} set aside` : ''}`,
    };
  });

  const count = (implementation: CassisImplementation) => views.filter((view) => view.implementation === implementation).length;
  const antismash = count('antismash');
  const cassisPl = count('cassis_pl');
  const other = count('other');
  const parts = [
    antismash > 0 ? `antiSMASH ${antismash}` : null,
    cassisPl > 0 ? `cassis.pl ${cassisPl}` : null,
    other > 0 ? `other ${other}` : null,
  ].filter((part): part is string => part !== null);
  return {
    bgcId: bgc.consolidated_id,
    total: views.length,
    antismash,
    cassisPl,
    other,
    anchors: groups.length,
    summary: `${plural(views.length, 'prediction', 'predictions')} for ${plural(groups.length, 'anchor gene', 'anchor genes')} (${parts.join(', ')})`,
    intro: CASSIS_BOUNDARY_SENTENCES.intro,
    axis: {
      start: axisStart,
      end: axisEnd,
      words: spanWords(axisStart, axisEnd),
      widened,
      bgcWords: hasBgcSpan ? spanWords(bgcStart, bgcEnd) : '',
      note: widened
        ? `The axis is wider than the BGC's span, ${spanWords(bgcStart, bgcEnd)}, to hold a prediction outside it.`
        : null,
    },
    groups,
    unreadable,
    unreadableWords:
      unreadable === 0
        ? null
        : `${plural(unreadable, 'record', 'records')} of this list ${unreadable === 1 ? 'is' : 'are'} not a readable prediction and ${unreadable === 1 ? 'is' : 'are'} not shown.`,
  };
}

/**
 * The name of the CASSIS island that Track 1 of the BGC page draws (T418): the box is the span `ConsolidatedBGC.cassis_boundaries`, which
 * the merger copies from the first `CASSIS` (cassis.pl) tool prediction of the BGC, and the card under the track lists every prediction,
 * so the box is one of several and says which. Its words are the record's: the anchor gene, the implementation in the words of the card,
 * the `method` as recorded and the span, taken from the entries of `cassis_boundary_evidence` that are cassis.pl's and have exactly that
 * span (antiSMASH's own CASSIS may have the same span and is never the box: the dictionary says it is not copied into `cassis_boundaries`).
 * Two cassis.pl predictions with one span are both named; a report that lists none (written before T259, or the list is unreadable) names
 * the span and the implementation the dictionary gives for the field, and nothing it does not record. It says nothing of the box being
 * "the" prediction of the BGC. Null when the BGC has no `cassis_boundaries` (no box is drawn).
 */
export const CASSIS_ISLAND_WORDS = 'CASSIS island';

export function cassisIslandName(
  bgc: { cassis_boundaries?: readonly number[] | null; cassis_boundary_evidence?: ReadonlyArray<CassisBoundaryEvidence> | null } | null | undefined,
): string | null {
  const span = bgc?.cassis_boundaries;
  if (!Array.isArray(span) || span.length !== 2) return null;
  const start = positionOf(span[0]);
  const end = positionOf(span[1]);
  if (start === null || end === null || end < start) return null;
  const recorded: unknown = bgc?.cassis_boundary_evidence;
  const entries = Array.isArray(recorded) ? (recorded as unknown[]).flatMap((value, index) => readEntry(value, index) ?? []) : [];
  const drawn = entries.filter((entry) => entry.implementation === 'cassis_pl' && entry.start === start && entry.end === end);
  const words = spanWords(start, end);
  if (drawn.length === 0) return `${CASSIS_ISLAND_WORDS}: a prediction of ${CASSIS_PL_WORDS}, ${words}`;
  if (drawn.length === 1) {
    return `${CASSIS_ISLAND_WORDS}: a prediction of ${CASSIS_PL_WORDS}, anchor gene ${drawn[0].anchor}, method ${drawn[0].method}, ${words}`;
  }
  const each = drawn.map((entry) => `anchor gene ${entry.anchor}, method ${entry.method}`).join('; ');
  return `${CASSIS_ISLAND_WORDS}: ${drawn.length} predictions of ${CASSIS_PL_WORDS} have this span, ${words}: ${each}`;
}

/**
 * What to say about the border genes of the entries of one anchor that are shown, when both implementations made one: that they do not
 * name the same border genes (both are listed as recorded, none is ranked), or, when they do, the fact. Null with only one
 * implementation among the shown entries.
 */
export function bordersSentence(shown: ReadonlyArray<Pick<CassisEntryView, 'implementation' | 'firstGene' | 'lastGene'>>): string | null {
  const borders = (implementation: CassisImplementation) =>
    new Set(shown.filter((entry) => entry.implementation === implementation).map((entry) => `${entry.firstGene}\u0000${entry.lastGene}`));
  const antismash = borders('antismash');
  const cassisPl = borders('cassis_pl');
  if (antismash.size === 0 || cassisPl.size === 0) return null;
  const same = antismash.size === cassisPl.size && [...antismash].every((pair) => cassisPl.has(pair));
  if (!same) return CASSIS_BOUNDARY_SENTENCES.bordersDiffer;
  const [first, last] = [...antismash][0].split('\u0000');
  return antismash.size === 1
    ? `Both implementations name the same border genes: ${first} and ${last}.`
    : 'Both implementations name the same border genes.';
}
