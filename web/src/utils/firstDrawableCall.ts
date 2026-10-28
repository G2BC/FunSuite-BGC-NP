import type { TierAStructurePrediction } from '../types/bgc';

/**
 * The A domains whose module of the structure took the first call RAIChU can draw and not the tool's top call (T239; Chemical Structure guide,
 * 4.11, decision D19 of `docs/chemical_structure_routing.md`).
 *
 * Where the top call of an A domain is a substrate RAIChU has no name for (demo BGC_008: antiSMASH's `4clBza`) and another
 * predictor's call is one it has (Stachelhaus-NN's `Ala`), the headline assembly takes the second one. It is FunSuite's choice
 * (`funsuite-heuristic:first-drawable-call`) over a tool's top call, taken knowingly, and the Chemical Structure step records it where it acts:
 * `metadata.first_drawable_calls`, one entry per such domain (`domain_id`, `locus_tag`, `top_call`, `used_call`, `method`,
 * `reason`). The ribbon prints the call it drew (`predicted_monomer_sequence`) and the domain table prints the top call
 * (`a_domains`), each true; this module turns the record's entry into the words that say why they differ, so the page does not
 * leave the two unexplained (T125: the words are the record's, never a reason of the page's own).
 *
 * This file is the ONE reader of those fields (`frontendGuidelines.test.mjs`, the same scan as `structureRoute.ts`'s: no component
 * reads `first_drawable_calls`, `top_call`, `used_call`, `selection_reason`, `selection_method` or `substrate_source`):
 *
 * - an entry that is not what the Chemical Structure step writes is dropped, and so is a list that is not a list (a note the record cannot back is not
 *   drawn); an entry whose two calls are one substrate is dropped too, because "drawn with X, not the top call X" would be false;
 * - the tool names, substrates, the method label and the reason are passed on as recorded; the only words of the page's own are
 *   the connecting ones of `summary` and the two fixed sentences below, and `ruleWords` rewrites a `funsuite-heuristic:<name>` label
 *   mechanically (`funsuite-heuristic:first-drawable-call` is "FunSuite heuristic: first drawable call"), a label of any other
 *   kind is printed as it is;
 * - a record without `first_drawable_calls` (an older report, or a headline that took every top call) gives an empty map, and the
 *   ribbon and the table render exactly as they did before this module existed.
 *
 * Pure: types only are imported, so `firstDrawableCall.test.mjs` runs it without a browser.
 */

/** The label of the sentence the domain table quotes from the record: `Reason recorded by the Chemical Structure step: <reason>`. */
export const FIRST_DRAWABLE_REASON_LABEL = 'Reason recorded by the Chemical Structure step: ';
/** What the table says when an entry carries no reason (nothing is invented in its place). */
export const FIRST_DRAWABLE_NO_REASON = 'The Chemical Structure step recorded no reason for this choice.';

/** One call as the note names it. */
export interface NotedCall {
  substrate: string;
  tool: string;
}

/** The call the structure used; `rank` is its place among the domain's recorded calls (1 is the top call), or null when not recorded. */
export interface UsedCall extends NotedCall {
  rank: number | null;
}

/** What the page says about one A domain whose module took the first drawable call. */
export interface FirstDrawableNote {
  domainId: string;
  locusTag: string | null;
  /** The call the structure drew. */
  used: UsedCall;
  /** The tool's top call, set aside. */
  top: NotedCall;
  /** The rule's label as recorded, in words ("FunSuite heuristic: first drawable call"); null when the entry names none. */
  rule: string | null;
  /** The Chemical Structure step's reason for the choice, exactly as recorded; null when the entry has none. */
  reason: string | null;
  /** The two calls in one sentence: `Drawn with Ala (Stachelhaus-NN, rank 2), not the top call 4clBza (antiSMASH_NRPSPredictor)`. */
  summary: string;
}

/** The notes of a record, by `domain_id`. */
export type FirstDrawableNotes = ReadonlyMap<string, FirstDrawableNote>;

const HEURISTIC_PREFIX = 'funsuite-heuristic:';

const nonEmptyString = (value: unknown): string | null =>
  typeof value === 'string' && value.trim() !== '' ? value.trim() : null;

const asObject = (value: unknown): Record<string, unknown> | null =>
  typeof value === 'object' && value !== null && !Array.isArray(value) ? (value as Record<string, unknown>) : null;

function readCall(value: unknown): UsedCall | null {
  const call = asObject(value);
  if (call === null) return null;
  const substrate = nonEmptyString(call.substrate);
  const tool = nonEmptyString(call.tool);
  if (substrate === null || tool === null) return null;
  const rank = typeof call.rank === 'number' && Number.isInteger(call.rank) && call.rank >= 1 ? call.rank : null;
  return { substrate, tool, rank };
}

/**
 * A recorded method label in words: `funsuite-heuristic:first-drawable-call` is "FunSuite heuristic: first drawable call"; any
 * other label is printed as recorded; no label is null.
 */
export function ruleWords(method: unknown): string | null {
  const label = nonEmptyString(method);
  if (label === null) return null;
  if (!label.startsWith(HEURISTIC_PREFIX)) return label;
  const name = label.slice(HEURISTIC_PREFIX.length).replace(/-/g, ' ').trim();
  return name === '' ? 'FunSuite heuristic' : `FunSuite heuristic: ${name}`;
}

/** The sentence that names the call drawn and the call set aside, from the record's two calls. */
export function summaryOf(used: UsedCall, top: NotedCall): string {
  const rank = used.rank === null ? '' : `, rank ${used.rank}`;
  return `Drawn with ${used.substrate} (${used.tool}${rank}), not the top call ${top.substrate} (${top.tool})`;
}

/**
 * The note of each A domain whose module took the first drawable call, by `domain_id`, in the order recorded. Empty for a record
 * without `metadata.first_drawable_calls`; an entry that is not one is dropped, and when a domain is listed twice the first entry
 * stands (the Chemical Structure step writes one per domain).
 */
export function firstDrawableCalls(prediction?: TierAStructurePrediction | null): FirstDrawableNotes {
  const notes = new Map<string, FirstDrawableNote>();
  const recorded: unknown = prediction?.metadata?.first_drawable_calls;
  if (!Array.isArray(recorded)) return notes;
  for (const entry of recorded as unknown[]) {
    const raw = asObject(entry);
    if (raw === null) continue;
    const domainId = nonEmptyString(raw.domain_id);
    const top = readCall(raw.top_call);
    const used = readCall(raw.used_call);
    if (domainId === null || top === null || used === null) continue;
    if (top.substrate === used.substrate) continue;
    if (notes.has(domainId)) continue;
    notes.set(domainId, {
      domainId,
      locusTag: nonEmptyString(raw.locus_tag),
      used,
      top: { substrate: top.substrate, tool: top.tool },
      rule: ruleWords(raw.method),
      reason: nonEmptyString(raw.reason),
      summary: summaryOf(used, top),
    });
  }
  return notes;
}

/**
 * The note for a domain, or null. `drawn` is the monomer the ribbon prints for the module (the ribbon pairs
 * `predicted_monomer_sequence[i]` with `a_domains[i]`, and the Chemical Structure step leaves a domain out of the monomers when nobody named it, so the
 * pairing can slip): with it, the note is returned only when that monomer is the call the record says was drawn, so a module that
 * shows another substrate never carries a sentence that says `Ala`. The domain table passes none.
 */
export function noteFor(notes: FirstDrawableNotes, domainId: string, drawn?: string): FirstDrawableNote | null {
  const note = notes.get(domainId) ?? null;
  if (note === null) return null;
  if (drawn !== undefined && drawn.trim() !== note.used.substrate) return null;
  return note;
}

/** The note in one string for an accessible name: the rule, then the sentence. */
export function noteName(note: Pick<FirstDrawableNote, 'rule' | 'summary'>): string {
  return note.rule === null ? note.summary : `${note.rule}. ${note.summary}`;
}
