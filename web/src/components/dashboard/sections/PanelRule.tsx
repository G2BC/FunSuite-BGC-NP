import React from 'react';
import { RuleLink } from '../../common/RuleLink';

/**
 * The rule a panel of sections 4 to 7 rests on, as its link (T802). A page cites a rule by an id that is a STRING WRITTEN IN THE SOURCE, so `rulesDocument.test.mjs` can read it and fail an id the
 * rules document does not define; the view models name the rule as a string (`rule: 'BA-11'`) and this switch is the one place each id is written as a link. An id no case names draws no link
 * (`frontendGuidelines.test.mjs` fails a view model that names one).
 */
export function panelRule(rule: string | null): React.ReactNode {
  switch (rule) {
    case 'BA-9':
      return <RuleLink id="BA-9" />;
    case 'BA-11':
      return <RuleLink id="BA-11" />;
    case 'BA-14':
      return <RuleLink id="BA-14" />;
    case 'BA-19':
      return <RuleLink id="BA-19" />;
    case 'BA-22':
      return <RuleLink id="BA-22" />;
    case 'BA-27':
      return <RuleLink id="BA-27" />;
    case 'BA-28':
      return <RuleLink id="BA-28" />;
    case 'BA-31':
      return <RuleLink id="BA-31" />;
    case 'BA-54':
      return <RuleLink id="BA-54" />;
    case 'VX-5':
      return <RuleLink id="VX-5" />;
    case 'RS-2':
      return <RuleLink id="RS-2" />;
    case 'CS-5':
      return <RuleLink id="CS-5" />;
    case 'CS-9':
      return <RuleLink id="CS-9" />;
    case 'CS-12':
      return <RuleLink id="CS-12" />;
    case 'CJ-1':
      return <RuleLink id="CJ-1" />;
    case 'CC-10':
      return <RuleLink id="CC-10" />;
    default:
      return undefined;
  }
}
