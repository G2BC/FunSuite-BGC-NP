/**
 * What the rules page says around the document (T772a): which code the document belongs to, and the one line for an address that names a
 * rule or section the document does not have. Pure: `rulesDocument.test.mjs` runs it without a browser.
 */
import type { MarkdownDocument } from './markdownDocument';
import { echoOf, type RulesTarget } from './rulesRoute.ts';

/** The code that wrote the document, from the headers `GET /api/docs/features-and-rules` sends. `null` is "the server did not say". */
export interface RulesDocumentSource {
  version: string | null;
  /** The full commit, or `not_available`. */
  commit: string | null;
  /** `true`, `false`, or `null` when not known. */
  dirty: boolean | null;
}

/** The server's value of a header, read as it sent it: a text, or null when it sent none or sent `not_available`. */
function known(value: string | null): string | null {
  return value === null || value.trim() === '' ? null : value.trim();
}

/** The source as the server's headers state it. */
export function rulesDocumentSource(headers: { get(name: string): string | null }): RulesDocumentSource {
  const dirty = known(headers.get('X-FunSuite-Dirty'));
  return {
    version: known(headers.get('X-FunSuite-Version')),
    commit: known(headers.get('X-FunSuite-Commit')),
    dirty: dirty === 'true' ? true : dirty === 'false' ? false : null,
  };
}

/** "FunSuite-BGC-NP 0.2.0, commit 6f857f15a1b2": the version of the document in front of the person; null when the server said nothing. */
export function sourceWords(source: RulesDocumentSource | null): string | null {
  if (source === null) return null;
  const parts: string[] = [];
  if (source.version !== null) parts.push(`FunSuite-BGC-NP ${source.version}`);
  if (source.commit !== null && source.commit !== 'not_available') parts.push(`commit ${source.commit.slice(0, 12)}${source.dirty === true ? ' (uncommitted changes)' : ''}`);
  return parts.length === 0 ? null : parts.join(', ');
}

/** Is `target` a rule or section the document has? */
export function hasTarget(document: MarkdownDocument, target: RulesTarget): boolean {
  return target.kind === 'rule' ? document.ruleIds.includes(target.id) : document.headings.some((heading) => heading.slug === target.slug);
}

/** The one line for an address that names something the document does not have; null when there is no target or the document has it. */
export function targetProblem(document: MarkdownDocument, target: RulesTarget | null): string | null {
  if (target === null || hasTarget(document, target)) return null;
  return target.kind === 'rule' ? `Rule "${echoOf(target.id)}" is not in this document.` : `Section "${echoOf(target.slug)}" is not in this document.`;
}
