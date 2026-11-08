import React from 'react';
import { ruleRoute } from '../../utils/rulesRoute';

/**
 * The class of every link to the rules page: a rule's id in a page, and a mention of a rule inside the document itself (T772a). Cyan-700 on white, cyan-400 on
 * the dark surfaces, underlined (a link is told apart by more than its colour), with the keyboard ring pair.
 */
export const RULE_LINK_CLASS =
  'text-cyan-700 hover:text-cyan-800 dark:text-cyan-400 dark:hover:text-cyan-300 underline underline-offset-2 rounded-sm font-semibold focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:outline-none';

/**
 * A page refers to a business rule by its id in `docs/features_and_rules.md` (`GP-1`, `BA-12`, `CS-15`), never by the rule's text: `<RuleLink id="CS-15" />`
 * is "Rule CS-15", a link to the rules page scrolled to that rule (`#/rules?rule=CS-15`), the document of the version the server runs. The id is a string
 * written in the source, so `rulesDocument.test.mjs` can read every one and fail an id the document does not define.
 */
export const RuleLink: React.FC<{ id: string }> = ({ id }) => (
  <a href={ruleRoute(id)} className={RULE_LINK_CLASS}>
    Rule {id}
  </a>
);
