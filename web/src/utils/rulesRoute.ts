/**
 * The address of the rules page, and of one rule or section on it (T772a).
 *
 * The app routes by `location.hash` (no router library). The features and rules document of the version the server runs is shown at
 * `#/rules`; a page that refers to a rule by its id links to `#/rules?rule=<ID>` (`components/common/RuleLink.tsx`), and a link of the
 * document's own contents to `#/rules?section=<slug>`.
 *
 * - A rule id is the document's: one to three capital letters, a hyphen and a number (`GP-1`, `BA-12`, `CS-15`, `X-7`).
 * - A section is the GitHub-style slug of a heading (`utils/markdownDocument.ts` `slugify`).
 * - Anything else after `#/rules` is no route of this page (`#/rulesx`, `#/rules/x`) and falls to the app's Home fallback; a query
 *   that names neither a rule nor a section is the page without a target.
 *
 * Pure: nothing is imported, so `rulesDocument.test.mjs` runs it without a browser.
 */

/** The route of the page. */
export const RULES_ROUTE = '#/rules';

/** What a rule id looks like. The document's ids are checked against the document, never against this alone. */
export const RULE_ID_PATTERN = /^[A-Z]{1,3}-\d+$/;

/** What a section slug looks like: letters, digits, hyphens and underscores (what `slugify` leaves). */
export const SECTION_SLUG_PATTERN = /^[\p{L}\p{N}_-]+$/u;

/** The most characters of a target the page repeats back: a hostile address is cut, never printed whole. */
export const TARGET_ECHO_MAX = 60;

export type RulesTarget = { kind: 'rule'; id: string } | { kind: 'section'; slug: string };

/** The `id` of the element that holds a rule on the page; a heading's is `SECTION_ANCHOR_PREFIX` and its slug. */
export const RULE_ANCHOR_PREFIX = 'rule-';
export const SECTION_ANCHOR_PREFIX = 'rules-doc-';

/** The `id` of the element a target scrolls to. */
export function anchorIdOf(target: RulesTarget): string {
  return target.kind === 'rule' ? `${RULE_ANCHOR_PREFIX}${target.id}` : `${SECTION_ANCHOR_PREFIX}${target.slug}`;
}

/** The route of one rule: `#/rules?rule=CS-15`. */
export function ruleRoute(id: string): string {
  return `${RULES_ROUTE}?rule=${encodeURIComponent(id)}`;
}

/** The route of one section: `#/rules?section=<slug>`. */
export function sectionRoute(slug: string): string {
  return `${RULES_ROUTE}?section=${encodeURIComponent(slug)}`;
}

/** The rules page's route for a target (none: the page alone). */
export function rulesRouteFor(target: RulesTarget | null): string {
  if (target === null) return RULES_ROUTE;
  return target.kind === 'rule' ? ruleRoute(target.id) : sectionRoute(target.slug);
}

/** What a rules route names: the target it scrolls to (null: none named). */
export interface RulesRoute {
  target: RulesTarget | null;
}

/** The text of a target as the page repeats it, cut to `TARGET_ECHO_MAX` characters. */
export function echoOf(value: string): string {
  const chars = Array.from(value);
  return chars.length > TARGET_ECHO_MAX ? `${chars.slice(0, TARGET_ECHO_MAX).join('')}…` : value;
}

/**
 * What `route` names when it is the rules page's: `#/rules` or `#/rules?` followed by a query. `rule` wins over `section` when both are
 * given. A value is read as the browser's query decoding gives it.
 */
export function parseRulesRoute(route: string): RulesRoute | null {
  if (route !== RULES_ROUTE && !route.startsWith(`${RULES_ROUTE}?`)) return null;
  const params = new URLSearchParams(route.slice(RULES_ROUTE.length + 1));
  const rule = params.get('rule');
  if (rule !== null && rule.trim() !== '') return { target: { kind: 'rule', id: rule.trim() } };
  const section = params.get('section');
  if (section !== null && section.trim() !== '') return { target: { kind: 'section', slug: section.trim() } };
  return { target: null };
}
