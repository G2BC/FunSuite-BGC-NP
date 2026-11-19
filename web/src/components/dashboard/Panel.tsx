import React, { useId } from 'react';
import { isBlank } from '../../utils/panelFlow';

/**
 * One panel of a dashboard (T800; the function `panel` of `docs/redesign/tools/build_sections.py`): a title, the rule the panel rests on where it rests on one, a unit line that says
 * what its numbers count, and the body, which is a chart or a table. A panel with NO body is not drawn: a section never has a card with only its title.
 *
 * `rule` is a node written at the call site, `<RuleLink id="BA-11" />`, so the rules document can check every id the app cites (`rulesDocument.test.mjs` reads the string); a panel never
 * explains the rule in its own text. The panel's width is its `span` of the section's twelve columns (`utils/panelFlow.ts` stretches it); below 1100 px every panel is the full width.
 */
export interface PanelItem {
  /** An id unique within the section; the title where none is given. */
  readonly key?: string;
  readonly title: string;
  /** What the numbers count: "genes", "one mark is one locus". */
  readonly unit?: string;
  readonly rule?: React.ReactNode;
  /** The columns the panel asks for, 1 to 12. */
  readonly span: number;
  readonly body: React.ReactNode;
}

/** Tailwind finds a class only when it is written whole, so each span is spelled out. */
const SPAN_CLASS: Readonly<Record<number, string>> = {
  1: 'min-[1100px]:col-span-1',
  2: 'min-[1100px]:col-span-2',
  3: 'min-[1100px]:col-span-3',
  4: 'min-[1100px]:col-span-4',
  5: 'min-[1100px]:col-span-5',
  6: 'min-[1100px]:col-span-6',
  7: 'min-[1100px]:col-span-7',
  8: 'min-[1100px]:col-span-8',
  9: 'min-[1100px]:col-span-9',
  10: 'min-[1100px]:col-span-10',
  11: 'min-[1100px]:col-span-11',
  12: 'min-[1100px]:col-span-12',
};

export const Panel: React.FC<{ title: string; unit?: string; rule?: React.ReactNode; span?: number; children?: React.ReactNode }> = ({ title, unit, rule, span = 4, children }) => {
  const headingId = useId();
  if (isBlank(children)) return null;
  return (
    <section
      aria-labelledby={headingId}
      className={`col-span-12 flex min-w-0 flex-col rounded-lg border border-slate-200 bg-white px-3 pb-2.5 pt-2 dark:border-slate-800 dark:bg-dark-900 ${SPAN_CLASS[span] ?? SPAN_CLASS[4]}`}
    >
      <header className="mb-2 flex flex-wrap items-baseline gap-x-2.5">
        <h3 id={headingId} className="m-0 text-xs font-semibold text-slate-900 dark:text-slate-100">
          {title}
        </h3>
        {rule !== undefined && rule !== null && <span className="text-caption">{rule}</span>}
        {unit !== undefined && unit !== '' && <span className="text-caption text-slate-600 dark:text-slate-400">{unit}</span>}
      </header>
      <div className="min-w-0 flex-1">{children}</div>
    </section>
  );
};
