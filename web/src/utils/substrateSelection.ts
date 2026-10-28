import type { SubstrateChoice, SubstrateSelectionBasis } from '../types/bgc';
import { ruleWords } from './firstDrawableCall.ts';

/**
 * Which substrate an A domain was CALLED and which was DRAWN, and why (T453, board decision 56; Chemical Structure guide 4.3c).
 *
 * An A domain collects calls from antiSMASH, Stachelhaus-NN, MASPR and PARAS (on by default). The Chemical Structure step chooses the
 * one the structure uses (`funsuite-heuristic:substrate-selection`: PARAS first while its vote fraction is at or above the provisional
 * floor, then antiSMASH, Stachelhaus-NN, MASPR) and records it on the domain: `substrate_called` (the call the rule prefers, drawable or
 * not), `substrate_drawn` (the call RAIChU drew for the module; absent when the record holds no structure or no call can be drawn)
 * and `selection_basis` (the rules and the sentence the step built from the calls). Every call carries `score_type`: a constant, a rank,
 * a vote fraction and a probability are different quantities, and this file never puts two of them in one column as one number.
 *
 * This file is the ONE reader of those fields (`frontendGuidelines.test.mjs` T453, the same scan as `structureRoute.ts`'s, whose
 * `readCalls` also reads `score_type` and `implausible_for_taxon` of a call): a component gets the views below.
 *
 * - A domain with no `selection_basis` (an AT domain, or a report written before T453) has no view: `domainSelection` is `null` and the
 *   components render exactly what they rendered before.
 * - The words of a reason are the record's, unchanged (T125); the connecting words of `summary` and the sentences of `SCORE_TYPE_WORDS`
 *   are fixed here and checked against the guide (§4.3c quotes them).
 *
 * Pure: types only are imported (and `ruleWords` of the sibling helper), so `substrateSelection.test.mjs` runs it without a browser.
 */

/** What each `score_type` is, in words: the sentence a reader needs to know what the number beside a call means. */
export const SCORE_TYPE_WORDS: Readonly<Record<string, string>> = {
  none: 'a constant or a ranking, not a score',
  match_rank: 'the nearest reference code of the Stachelhaus table, not a probability',
  vote_fraction: 'the share of PARAS trees that vote for the substrate, not a calibrated probability',
  interaction_probability: 'the probability that the domain and the substrate interact',
};

/** A `score_type` with what it means (`vote_fraction: the share of ...`); a type this file does not describe is printed as recorded. */
export function scoreTypeWords(type: string): string {
  const meaning = SCORE_TYPE_WORDS[type];
  return meaning === undefined ? type : `${type}: ${meaning}`;
}

/** The words of the plausibility marker (`implausible_for_taxon`): a review marker, never a veto. */
export const IMPLAUSIBLE_WORDS = 'not met in fungi in the reference table (a review marker, not a veto)';

/** A call's number with what it is. `typed` is false for a call of a report written before `score_type`. */
export interface ScoreWords {
  /** The number as recorded, three decimals at most; null for a call that has none or whose type says it is no score. */
  number: string | null;
  /** The `score_type` as recorded; null for a call written before T453. */
  type: string | null;
  /** The number and its type in one phrase (`0.915 vote fraction`); `no score` for type `none`. */
  text: string;
  /** The type in words (`vote fraction`), for a layout that prints the number and its type apart; null for an untyped call and for type `none`. */
  label: string | null;
  /** What the type means, from `SCORE_TYPE_WORDS`; null for a type this file does not know. */
  meaning: string | null;
  typed: boolean;
}

const nonEmptyString = (value: unknown): string | null =>
  typeof value === 'string' && value.trim() !== '' ? value.trim() : null;

const finiteNumber = (value: unknown): number | null => (typeof value === 'number' && Number.isFinite(value) ? value : null);

const trimNumber = (value: number): string => String(Math.round(value * 1000) / 1000);

/** One call's number in the words of its `score_type`; `type` null reads as a call from before T453 (`typed: false`). */
export function scoreWords(confidence: unknown, scoreType: unknown): ScoreWords {
  const type = nonEmptyString(scoreType);
  const value = finiteNumber(confidence);
  const number = value === null ? null : trimNumber(value);
  if (type === null) return { number, type: null, text: number ?? 'no confidence recorded', label: null, meaning: null, typed: false };
  const label = type.replace(/_/g, ' ');
  if (type === 'none') return { number: null, type, text: 'no score', label: null, meaning: SCORE_TYPE_WORDS.none, typed: true };
  return {
    number,
    type,
    text: number === null ? `no ${label}` : `${number} ${label}`,
    label,
    meaning: SCORE_TYPE_WORDS[type] ?? null,
    typed: true,
  };
}

/** One substrate the selection names, as a view. */
export interface ChoiceView {
  substrate: string;
  tool: string;
  score: ScoreWords;
  /** The record's marker: true only when it says so (null: nothing can be said). */
  implausible: boolean;
  /** What RAIChU is told for it; null when it cannot draw it at the domain's module. */
  raichuName: string | null;
}

/** What a domain record is read from: the three fields, whatever they hold (a record from a file is validated here, never trusted). */
export interface SelectionSource {
  substrate_called?: unknown;
  substrate_drawn?: unknown;
  selection_basis?: unknown;
}

function readChoice(raw: unknown): ChoiceView | null {
  if (!raw || typeof raw !== 'object') return null;
  const value = raw as Partial<SubstrateChoice>;
  const substrate = nonEmptyString(value.substrate);
  const tool = nonEmptyString(value.tool);
  if (substrate === null || tool === null) return null;
  return {
    substrate,
    tool,
    score: scoreWords(value.confidence, value.score_type),
    implausible: value.implausible_for_taxon === true,
    raichuName: nonEmptyString(value.raichu_substrate),
  };
}

export const DRAWN_NOT_DRAWN = 'not_drawn';
export const DRAWN_NONE_DRAWABLE = 'no_drawable_call';
const WARNING_DIFFERS = 'drawn_differs_from_called';

/** The note under a row or a module: the rule, the two calls in one sentence, and the step's own reason (exactly as recorded). */
export interface SelectionNote {
  /** The rule's label as recorded, in words ("FunSuite heuristic: substrate selection"). */
  rule: string | null;
  summary: string;
  /** The Chemical Structure step's reason, exactly as recorded; null when the basis has none. */
  reason: string | null;
}

/** What the page says about one A domain's called and drawn substrate. */
export interface DomainSelectionView {
  called: ChoiceView | null;
  drawn: ChoiceView | null;
  /** The structure was assembled (the drawn rule is not `not_drawn`): the domain table then shows a "Drawn" column. */
  assembled: boolean;
  /** The substrate used in the assembly is not the called one (or no call can be drawn): the record's own warning code. */
  differs: boolean;
  /** The called or the drawn substrate carries the plausibility marker. */
  implausible: boolean;
  calledRule: string;
  drawnRule: string;
  floor: number | null;
  version: string | null;
  /** The Chemical Structure step's reason, exactly as recorded; null when the basis has none. */
  reason: string | null;
  /** The note to print under a row or a module; null when the called substrate is the drawn one and nothing needs review. */
  note: SelectionNote | null;
}

const readBasis = (raw: unknown): SubstrateSelectionBasis | null => {
  if (!raw || typeof raw !== 'object') return null;
  const value = raw as Partial<SubstrateSelectionBasis>;
  const calledRule = nonEmptyString(value.called_rule);
  const drawnRule = nonEmptyString(value.drawn_rule);
  if (calledRule === null || drawnRule === null) return null;
  return { ...(value as SubstrateSelectionBasis), called_rule: calledRule, drawn_rule: drawnRule };
};

/** The sentence that names the two calls: `Called anthranilic acid (PARAS, 0.915 vote fraction); drawn Ala (Stachelhaus-NN)`. */
export function selectionSummary(called: ChoiceView | null, drawn: ChoiceView | null, assembled: boolean): string {
  const name = (choice: ChoiceView) => `${choice.substrate} (${choice.tool}${choice.score.typed && choice.score.number !== null ? `, ${choice.score.text}` : ''})`;
  if (called === null) return 'No predictor called a substrate';
  const head = `Called ${name(called)}`;
  if (!assembled) return head;
  return drawn === null ? `${head}; no call RAIChU can draw at this module` : `${head}; drawn ${name(drawn)}`;
}

/**
 * The selection of one A domain. `null` for a domain whose record holds no `selection_basis` (an AT domain, a report written before
 * T453): the components then show the domain exactly as they did.
 */
export function domainSelection(domain: SelectionSource | null | undefined): DomainSelectionView | null {
  const basis = readBasis(domain?.selection_basis);
  if (basis === null) return null;
  const called = readChoice(domain?.substrate_called);
  const drawn = readChoice(domain?.substrate_drawn);
  const assembled = basis.drawn_rule !== DRAWN_NOT_DRAWN;
  const warnings = Array.isArray(basis.warnings) ? basis.warnings : [];
  const differs = called !== null && assembled && (warnings.includes(WARNING_DIFFERS) || basis.drawn_rule === DRAWN_NONE_DRAWABLE);
  const implausible = (called?.implausible ?? false) || (drawn?.implausible ?? false);
  const reason = nonEmptyString(basis.reason);
  const flagged = [...new Set([called, drawn].filter((choice): choice is ChoiceView => choice !== null && choice.implausible).map((choice) => choice.substrate))];
  const summary = selectionSummary(called, drawn, assembled) + (flagged.length > 0 ? `; ${flagged.join(' and ')}: ${IMPLAUSIBLE_WORDS}` : '');
  return {
    called,
    drawn,
    assembled,
    differs,
    implausible,
    calledRule: basis.called_rule,
    drawnRule: basis.drawn_rule,
    floor: finiteNumber(basis.floor),
    version: nonEmptyString(basis.version),
    reason,
    note: differs || implausible ? { rule: ruleWords(basis.method), summary, reason } : null,
  };
}

/** Does any A domain of the table carry a selection (so the table says "Called" and, when assembled, shows its "Drawn" column)? */
export function tableSelection(domains: readonly SelectionSource[]): { selected: boolean; drawnColumn: boolean } {
  const views = domains.map((domain) => domainSelection(domain));
  return { selected: views.some((view) => view !== null), drawnColumn: views.some((view) => view !== null && view.assembled) };
}

/**
 * The note of an assembly-ribbon module: only while the monomer the module prints is the substrate the record says was drawn (or, for a
 * domain nothing could be drawn for, the called one): the ribbon pairs `predicted_monomer_sequence[i]` with `a_domains[i]` by position.
 */
export function selectionNoteFor(view: DomainSelectionView | null, monomer: string): SelectionNote | null {
  if (view === null || view.note === null) return null;
  const printed = (view.drawn ?? view.called)?.substrate;
  return printed === monomer ? view.note : null;
}

/** The number the ribbon prints beside a module's monomer: the score of the call printed there, with its type; null when the module's call carries no number. */
export function ribbonScore(view: DomainSelectionView | null, monomer: string): ScoreWords | null {
  if (view === null) return null;
  const choice = view.drawn ?? view.called;
  if (choice === null || choice.substrate !== monomer || choice.score.number === null) return null;
  return choice.score;
}

/** The lines the core table prints under a domain's calls: what was called, what was drawn, and the step's reason as recorded. */
export function selectionLines(view: DomainSelectionView | null): string[] {
  if (view === null) return [];
  return [selectionSummary(view.called, view.drawn, view.assembled), ...(view.reason !== null ? [view.reason] : [])];
}
