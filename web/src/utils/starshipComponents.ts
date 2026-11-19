/**
 * The Starship components of a Gene Prediction sequence, in the words the Gene Prediction page prints: the ONE reader of `starship_components` and
 * `starship_components_error` of the summary and of the fields of a `StarshipComponent` (T628, board decision 72, the user's decisions D1 to D7 of
 * 2026-10-31; `docs/data_dictionary.md` §14.AJ and §14.AK).
 *
 * Gene Prediction always runs starfish on its six gene families (the tyrosine recombinase (YR) captain family `tyr`, `duf3723`, `fre`, `myb`, `nlr`, `plp`)
 * and writes one component for each locus of a family, joined from what the step already computes: the profiles that hit it, the kept gene on it, the share
 * of the family profile that gene's protein covers, for `tyr` starfish's captain call, and one state by one ordered rule
 * (`funsuite-heuristic:starship-component-state`): `remnant` (family hits and no kept gene), `disrupted` (a CALLED lesion in the gene's coding sequence, in
 * one of its introns or at its terminal stop codon), `truncated` (its protein covers less of the profile than the floor) or `intact`.
 *
 * This file lists and groups what the record holds and words it (T125, T429): a value the record does not hold is "not recorded", never a default, a zero or a
 * guess, and no state, call or coverage is computed here or inferred from another field. The producer's own sentences (`state_reasons`) are shown verbatim.
 * Starfish calls every YR locus a captain and none is chosen as "the" captain (D4): no row here is a primary one. The words of the six families and the four
 * states are mirrors of the producer's tables, kept equal to `starfish_families.py`, `models.py` and the data dictionary by `starshipComponents.test.mjs`.
 *
 * Pure: types and the one rounding helper only, so the test runs it without a browser.
 */
import type { StarfishFamilyKey, StarshipCaptainCall, StarshipComponentState } from '../types/bgc';
import { percentOfSequence } from './annotationRecord.ts';
import { strandClause } from './geneStrand.ts';

// ---------------------------------------------------------------------------------------------------------------------
// Words (mirrors of the producer's tables)
// ---------------------------------------------------------------------------------------------------------------------

/** The six families, in starfish's order, with the label of `STARFISH_FAMILIES` in `gene_prediction/starfish_families.py`. */
export const FAMILY_WORDS: Readonly<Record<StarfishFamilyKey, string>> = {
  tyr: 'tyrosine recombinase (YR, Starship captain)',
  duf3723: 'DUF3723',
  fre: 'ferric reductase (FRE)',
  myb: 'Myb DNA-binding',
  nlr: 'NLR (NACHT, HET)',
  plp: 'patatin-like phospholipase (PLP)',
};

/** The states in the rule's order (`STARSHIP_COMPONENT_STATES` of `consolidation/models.py`). */
export const STATE_ORDER: readonly StarshipComponentState[] = ['intact', 'disrupted', 'truncated', 'remnant'];

/** The state words a person reads. */
export const STATE_WORDS: Readonly<Record<StarshipComponentState, string>> = {
  intact: 'Intact',
  disrupted: 'Disrupted',
  truncated: 'Truncated',
  remnant: 'Remnant (no gene model)',
};

/** What each state means, one sentence each, after the rule of the data dictionary §14.AJ (D3). */
export const STATE_MEANINGS: Readonly<Record<StarshipComponentState, string>> = {
  intact: 'A gene model covers the family profile, and no called lesion lies in its coding sequence, in one of its introns or at its terminal stop codon.',
  disrupted:
    "A called lesion (a frameshift or an in-frame stop that at least two organisms and the minimum fraction of the covering protein alignments flag) lies in the gene's coding sequence, in one of its introns or at its terminal stop codon.",
  truncated: "The gene's protein covers less of the family profile than the coverage floor.",
  remnant: 'The family profile hits the sequence and no gene model was kept there.',
};

/** The sentence that says where a state is written and what it is not (D5: the name of a component's gene never carries its state). */
export const NAME_NOTE =
  "A component's state is recorded here and in its gene's summary; the gene's product name never carries it, so a disrupted or truncated gene keeps the name of its family.";

export const INTRO_SENTENCE =
  'Gene Prediction runs starfish on its six gene families (the tyrosine recombinase (YR) captain family, DUF3723, FRE, MYB, NLR and PLP). Each locus of a family is one component, with the state of the gene on it.';

export const CAPTAINS_NOT_CHOSEN = 'Starfish calls every YR locus it finds a captain; none of them is chosen as the captain.';

export const NO_GENE_REMNANT = 'No gene model (remnant)';
export const NO_GENE_RECORDED = 'No gene model recorded';
export const NO_FAMILY_HIT = 'no family hit';
export const NO_REASON_RECORDED = 'The report records no reason for this state.';
export const LESIONS_NOT_ASSESSED =
  'This run made no lesion calls (the protein evidence did not answer), so no gene is called disrupted.';

const NOT_RECORDED_HEAD = 'This report records no Starship components';
export const NOT_RECORDED_NOTE = `${NOT_RECORDED_HEAD}: it was written before FunSuite recorded them, or starfish and the Pfam scan gave no answer for this sequence.`;
export const NOT_RECORDED_REASON_PREFIX = `${NOT_RECORDED_HEAD}. Reason recorded: `;
export const NOT_A_LIST_NOTE = "The report's Starship components are not a list, so none is shown.";
export const NONE_NOTE = "starfish and the Pfam scan looked for the six families' loci on this sequence and found none: no component is recorded.";

/** The words of the profile sources (`StarshipComponentProfile.source`). */
export const PROFILE_SOURCE_WORDS: Readonly<Record<string, string>> = { starfish: 'starfish profile', pfam: 'Pfam entry' };

/** The captain call, said in the page's words (`StarshipCaptainCall` of `models.py`; `not_applicable` is every family but the YR one). */
export const CAPTAIN_CALL_WORDS: Readonly<Record<Exclude<StarshipCaptainCall, 'not_applicable'>, string>> = {
  called: 'Captain called by starfish',
  not_called: 'Not a captain call: a Pfam captain-family domain only (starfish called none here)',
  starfish_not_run: 'starfish did not answer for this sequence: no captain call was made',
};

/** Where a called lesion lies (`LesionWhere`). */
export const LESION_WHERE_WORDS: Readonly<Record<string, string>> = {
  cds: 'in the coding sequence',
  intron: 'inside an intron',
  terminal_stop: 'at the terminal stop codon',
};

export const LESION_SIGNAL_WORDS: Readonly<Record<string, string>> = { frameshift: 'frameshift', internal_stop: 'in-frame stop' };

// ---------------------------------------------------------------------------------------------------------------------
// The view
// ---------------------------------------------------------------------------------------------------------------------

export interface ProfileLine {
  source: string;
  name: string;
  accession: string | null;
  /** `bit score 566.2`, or `no score recorded`. */
  score: string;
  /** `E-value 5.9e-174`, or `no E-value recorded`. */
  evalue: string;
  /** Pfam: the domains the entry merges. */
  domains: string | null;
}

export type CoverageView =
  | { state: 'value'; percent: string; profile: string; floor: string }
  /** No value, and why (no gene, or no domain of the family in the protein). */
  | { state: 'none'; note: string };

export interface CaptainView {
  call: string;
  words: string;
  /** Called only: the captain family as recorded, or `no family hit`. */
  family: string | null;
  /** Called only: the family search's score and E-value, when recorded. */
  score: string | null;
}

export interface LesionLine {
  call: string | null;
  signal: string;
  site: string;
  where: string;
  alignments: string;
}

export interface ComponentRow {
  id: string;
  family: string;
  familyWord: string;
  gene: string | null;
  geneWords: string;
  /** `locus 622–3,185 (+ strand)`, then the gene's own span when the record has it. */
  locus: string;
  /** The locus' own span and strand as recorded (1-based inclusive; `strand` is `null` where the record gives none): what a map places the component by, never read back from `locus`. */
  locusStart: number;
  locusEnd: number;
  locusStrand: number | null;
  genePlace: string | null;
  profiles: ProfileLine[];
  coverage: CoverageView;
  /** The captain call of a YR locus; `null` for the five other families. */
  captain: CaptainView | null;
  state: string;
  stateWord: string;
  stateMeaning: string;
  reasons: string[];
  lesions: LesionLine[];
  /** Set when the run made no lesion calls and the component has a gene (so it cannot be `disrupted`). */
  lesionsNote: string | null;
  /** Set when the record gives neither a reason nor a lesion for the state (T125: said, not left blank). */
  noReason: string | null;
}

export interface CaptainCallRow {
  id: string;
  gene: string;
  place: string;
  family: string;
  score: string | null;
  stateWord: string;
}

export type CaptainCallsView =
  | { state: 'calls'; note: string; calls: CaptainCallRow[] }
  | { state: 'none'; note: string };

export interface FamilyCount {
  family: string;
  familyWord: string;
  /** `1 intact, 1 disrupted`. */
  parts: string;
}

export interface LegendLine {
  state: string;
  word: string;
  meaning: string;
}

export type StarshipComponentsView =
  | { state: 'not_recorded'; note: string }
  | { state: 'none'; note: string }
  | {
      state: 'rows';
      intro: string;
      /** `3 components.` */
      total: string;
      byFamily: FamilyCount[];
      /** The families (in starfish's order) with no locus in the record, as words; `null` when every family has one. */
      noLocus: string | null;
      /** Entries of the list that do not follow the contract and are not shown, as a sentence; `null` when none. */
      skipped: string | null;
      captains: CaptainCallsView;
      rows: ComponentRow[];
      legend: LegendLine[];
      nameNote: string;
    };

// ---------------------------------------------------------------------------------------------------------------------
// Reading
// ---------------------------------------------------------------------------------------------------------------------

const isObject = (value: unknown): value is Record<string, unknown> => typeof value === 'object' && value !== null && !Array.isArray(value);
const text = (value: unknown): string | null => (typeof value === 'string' && value.trim() !== '' ? value : null);
const whole = (value: unknown): number | null => (typeof value === 'number' && Number.isInteger(value) && value >= 1 ? value : null);
const finite = (value: unknown): number | null => (typeof value === 'number' && Number.isFinite(value) ? value : null);
const fraction = (value: unknown): number | null => {
  const n = finite(value);
  return n !== null && n >= 0 && n <= 1 ? n : null;
};
const n0 = (value: number): string => value.toLocaleString('en-US');
const plural = (n: number, one: string, many: string): string => `${n0(n)} ${n === 1 ? one : many}`;
const own = (table: Readonly<Record<string, string>>, key: string | null): string | null =>
  key !== null && Object.prototype.hasOwnProperty.call(table, key) ? table[key] : null;

/** A span as the page writes it: `622–3,185`, or a single position. */
export const spanWords = (start: number, end: number): string => (start === end ? n0(start) : `${n0(start)}–${n0(end)}`);

/** An E-value as recorded: exponent notation under 0.01 (`5.9e-174`), else the number itself. */
export function evalueWords(value: number): string {
  return value === 0 ? '0' : value < 0.01 ? value.toExponential() : String(value);
}

function profileLine(raw: unknown): ProfileLine | null {
  if (!isObject(raw)) return null;
  const name = text(raw.name);
  const source = text(raw.source);
  if (name === null || source === null) return null;
  const score = finite(raw.bitscore);
  const evalue = finite(raw.evalue);
  const hits = whole(raw.hits);
  return {
    source: own(PROFILE_SOURCE_WORDS, source) ?? source,
    name,
    accession: text(raw.accession),
    score: score === null ? 'no score recorded' : `bit score ${score}`,
    evalue: evalue === null ? 'no E-value recorded' : `E-value ${evalueWords(evalue)}`,
    domains: source === 'pfam' && hits !== null ? plural(hits, 'domain', 'domains') : null,
  };
}

function lesionLine(raw: unknown): LesionLine | null {
  if (!isObject(raw)) return null;
  const signal = text(raw.signal);
  const start = whole(raw.start);
  const end = whole(raw.end);
  const where = text(raw.where);
  if (signal === null || start === null || end === null || where === null) return null;
  const introns = whole(raw.intron_start) !== null && whole(raw.intron_end) !== null ? `inside the intron ${spanWords(raw.intron_start as number, raw.intron_end as number)}` : null;
  const alignments = whole(raw.alignments);
  return {
    call: text(raw.call),
    signal: own(LESION_SIGNAL_WORDS, signal) ?? signal,
    site: spanWords(start, end),
    where: where === 'intron' ? (introns ?? `${LESION_WHERE_WORDS.intron} (span not recorded)`) : (own(LESION_WHERE_WORDS, where) ?? where),
    alignments: alignments === null ? 'alignments not recorded' : `flagged by ${plural(alignments, 'protein alignment', 'protein alignments')}`,
  };
}

function captainView(family: string, raw: Record<string, unknown>): CaptainView | null {
  if (family !== 'tyr') return null;
  const call = text(raw.captain_call);
  if (call === null) return { call: 'not_recorded', words: 'The record gives no captain call for this YR locus.', family: null, score: null };
  const words = own(CAPTAIN_CALL_WORDS, call) ?? `Recorded as ${call}`;
  if (call !== 'called') return { call, words, family: null, score: null };
  const bit = finite(raw.captain_bitscore);
  const evalue = finite(raw.captain_evalue);
  const score = bit === null && evalue === null ? null : [bit === null ? null : `bit score ${bit}`, evalue === null ? null : `E-value ${evalueWords(evalue)}`].filter((part) => part !== null).join(', ');
  return { call, words, family: text(raw.captain_family) ?? NO_FAMILY_HIT, score };
}

function coverageView(raw: Record<string, unknown>, hasGene: boolean): CoverageView {
  const coverage = fraction(raw.domain_coverage);
  if (coverage === null) {
    return { state: 'none', note: hasGene ? 'The protein has no included domain of the family profile.' : 'No gene, so no protein to measure.' };
  }
  const floor = fraction(raw.coverage_floor);
  return {
    state: 'value',
    percent: `${percentOfSequence(coverage)}%`,
    profile: text(raw.coverage_profile) ?? 'the family profile',
    floor: floor === null ? 'floor not recorded' : `floor ${percentOfSequence(floor)}%`,
  };
}

function row(raw: unknown): ComponentRow | null {
  if (!isObject(raw)) return null;
  const id = text(raw.component_id);
  const family = text(raw.family);
  const state = text(raw.state);
  const start = whole(raw.start);
  const end = whole(raw.end);
  if (id === null || family === null || state === null || start === null || end === null) return null;
  const gene = text(raw.locus_tag);
  const geneStart = whole(raw.gene_start);
  const geneEnd = whole(raw.gene_end);
  const known = (STATE_ORDER as readonly string[]).includes(state) ? (state as StarshipComponentState) : null;
  const strand = typeof raw.strand === 'number' ? raw.strand : null;
  const assessed = raw.lesions_assessed === true;
  const reasons = (Array.isArray(raw.state_reasons) ? raw.state_reasons : []).map(text).filter((reason): reason is string => reason !== null);
  const lesions = (Array.isArray(raw.lesions) ? raw.lesions : []).map(lesionLine).filter((line): line is LesionLine => line !== null);
  return {
    id,
    family,
    familyWord: own(FAMILY_WORDS, family) ?? family,
    gene,
    geneWords: gene ?? (state === 'remnant' ? NO_GENE_REMNANT : NO_GENE_RECORDED),
    locus: `locus ${spanWords(start, end)} (${strandClause(strand)})`,
    locusStart: start,
    locusEnd: end,
    locusStrand: strand,
    genePlace: geneStart !== null && geneEnd !== null ? `gene ${spanWords(geneStart, geneEnd)}` : null,
    profiles: (Array.isArray(raw.profiles) ? raw.profiles : []).map(profileLine).filter((line): line is ProfileLine => line !== null),
    coverage: coverageView(raw, gene !== null),
    captain: captainView(family, raw),
    state,
    stateWord: known === null ? state : STATE_WORDS[known],
    stateMeaning: known === null ? '' : STATE_MEANINGS[known],
    reasons,
    lesions,
    lesionsNote: !assessed && gene !== null ? LESIONS_NOT_ASSESSED : null,
    noReason: reasons.length === 0 && lesions.length === 0 ? NO_REASON_RECORDED : null,
  };
}

/** The families in starfish's order first, then any family the page has no words for in the order it appears. */
function familiesOf(rows: ComponentRow[]): string[] {
  const order: string[] = Object.keys(FAMILY_WORDS);
  const extra = rows.map((r) => r.family).filter((family, index, all) => !order.includes(family) && all.indexOf(family) === index);
  return [...order, ...extra];
}

function stateParts(rows: ComponentRow[]): string {
  const states = [...STATE_ORDER.map(String), ...rows.map((r) => r.state).filter((s) => !(STATE_ORDER as readonly string[]).includes(s))];
  return states
    .filter((state, index) => states.indexOf(state) === index)
    .map((state) => [state, rows.filter((r) => r.state === state).length] as const)
    .filter(([, count]) => count > 0)
    .map(([state, count]) => `${count} ${state}`)
    .join(', ');
}

function captainCalls(rows: ComponentRow[]): CaptainCallsView {
  const yr = rows.filter((r) => r.family === 'tyr');
  const calls: CaptainCallRow[] = yr
    .filter((r) => r.captain?.call === 'called')
    .map((r) => ({
      id: r.id,
      gene: r.geneWords,
      place: [r.locus, r.genePlace].filter((part) => part !== null).join(', '),
      family: r.captain?.family ?? NO_FAMILY_HIT,
      score: r.captain?.score ?? null,
      stateWord: r.stateWord,
    }));
  if (calls.length > 0) return { state: 'calls', note: CAPTAINS_NOT_CHOSEN, calls };
  if (yr.length === 0) return { state: 'none', note: 'No tyrosine recombinase (YR) locus was found on this sequence, so starfish called no captain.' };
  if (yr.some((r) => r.captain?.call === 'starfish_not_run')) return { state: 'none', note: CAPTAIN_CALL_WORDS.starfish_not_run + '.' };
  return { state: 'none', note: 'Starfish called no captain on this sequence: the YR locus listed below is a Pfam captain-family domain, not a captain call.' };
}

/**
 * The Gene Prediction page's view of the Starship components: `components` and `error` are the summary's `starship_components` and
 * `starship_components_error`. `null` / absent is "not recorded" (with the producer's reason when it wrote one, verbatim), `[]` is recorded and none.
 */
export function starshipComponentsView(components: unknown, error: unknown): StarshipComponentsView {
  if (components === undefined || components === null) {
    const reason = text(error);
    return { state: 'not_recorded', note: reason === null ? NOT_RECORDED_NOTE : `${NOT_RECORDED_REASON_PREFIX}${reason}` };
  }
  if (!Array.isArray(components)) return { state: 'not_recorded', note: NOT_A_LIST_NOTE };
  if (components.length === 0) return { state: 'none', note: NONE_NOTE };
  const rows = components.map(row).filter((r): r is ComponentRow => r !== null);
  const skipped = components.length - rows.length;
  if (rows.length === 0) return { state: 'not_recorded', note: `${plural(skipped, 'entry of', 'entries of')} the report's Starship components do not follow the contract, so none is shown.` };
  const families = familiesOf(rows);
  const noLocus = families.filter((family) => !rows.some((r) => r.family === family) && own(FAMILY_WORDS, family) !== null).map((family) => FAMILY_WORDS[family as StarfishFamilyKey]);
  return {
    state: 'rows',
    intro: INTRO_SENTENCE,
    total: `${plural(rows.length, 'component', 'components')}.`,
    byFamily: families
      .filter((family) => rows.some((r) => r.family === family))
      .map((family) => ({ family, familyWord: own(FAMILY_WORDS, family) ?? family, parts: stateParts(rows.filter((r) => r.family === family)) })),
    noLocus: noLocus.length === 0 ? null : `No locus recorded for: ${noLocus.join('; ')}.`,
    skipped: skipped === 0 ? null : `${plural(skipped, 'entry', 'entries')} of the list ${skipped === 1 ? 'does' : 'do'} not follow the contract and ${skipped === 1 ? 'is' : 'are'} not shown.`,
    captains: captainCalls(rows),
    rows,
    legend: STATE_ORDER.map((state) => ({ state, word: STATE_WORDS[state], meaning: STATE_MEANINGS[state] })),
    nameNote: NAME_NOTE,
  };
}
