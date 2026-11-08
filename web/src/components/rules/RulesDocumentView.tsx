import React, { useEffect } from 'react';
import { plainText, type Block, type Inline, type MarkdownDocument } from '../../utils/markdownDocument';
import { targetProblem } from '../../utils/rulesDocument';
import { RULE_ANCHOR_PREFIX, SECTION_ANCHOR_PREFIX, anchorIdOf, ruleRoute, sectionRoute, type RulesTarget } from '../../utils/rulesRoute';
import { RULE_LINK_CLASS } from '../common/RuleLink';

/**
 * The features and rules document, drawn (T772a). The tree comes from `utils/markdownDocument.ts` and is turned into React elements here, one element per
 * node: nothing is built from the text as markup, so the document's words can never become an element, an attribute or a script (no HTML sink is used
 * anywhere in this file; `frontendGuidelines.test.mjs` scans for them). A link is a web address (`target="_blank"`, `rel="noopener noreferrer"`), a
 * heading of the document or a rule it defines; every other address lost its link when the document was read.
 *
 * Every rule paragraph has an `id` (`rule-GP-1`) and every heading an `id` (`rules-doc-<slug>`), so the address `#/rules?rule=GP-1` scrolls to the
 * rule below the sticky header (the root's `scroll-padding-top`), moves the keyboard focus to it and marks it (`aria-current="location"` and a 4 px
 * left bar at 3:1, both themes). An address that names something the document does not have gets one line.
 */

const TEXT = 'text-slate-700 dark:text-slate-300 [overflow-wrap:anywhere]';
const SCROLL_REGION =
  'overflow-x-auto rounded-xl border border-slate-200 dark:border-slate-800 focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:outline-none';

const HEADING_CLASS: Record<number, string> = {
  1: 'text-3xl sm:text-4xl font-extrabold tracking-tight text-slate-900 dark:text-white',
  2: 'text-2xl font-bold text-slate-900 dark:text-white pt-2',
  3: 'text-xl font-bold text-slate-900 dark:text-slate-100 pt-1',
  4: 'text-lg font-semibold text-slate-900 dark:text-slate-100',
  5: 'text-base font-semibold text-slate-900 dark:text-slate-100',
  6: 'text-base font-semibold text-slate-900 dark:text-slate-100',
};

const ALIGN_CLASS = { left: 'text-left', right: 'text-right', center: 'text-center' } as const;

const InlineNodes: React.FC<{ nodes: readonly Inline[] }> = ({ nodes }) => (
  <>
    {nodes.map((node, index) => (
      <InlineNode key={index} node={node} />
    ))}
  </>
);

const InlineNode: React.FC<{ node: Inline }> = ({ node }) => {
  switch (node.kind) {
    case 'text':
      return <>{node.text}</>;
    case 'code':
      return <code className="font-mono rounded bg-slate-100 dark:bg-dark-800 text-slate-900 dark:text-slate-100 px-1 py-0.5">{node.text}</code>;
    case 'strong':
      return (
        <strong className="font-semibold text-slate-900 dark:text-slate-100">
          <InlineNodes nodes={node.children} />
        </strong>
      );
    case 'em':
      return (
        <em>
          <InlineNodes nodes={node.children} />
        </em>
      );
    case 'link':
      return (
        <a href={node.url} target="_blank" rel="noopener noreferrer" className={RULE_LINK_CLASS}>
          <InlineNodes nodes={node.children} />
        </a>
      );
    case 'section':
      return (
        <a href={sectionRoute(node.slug)} className={RULE_LINK_CLASS}>
          <InlineNodes nodes={node.children} />
        </a>
      );
    case 'ruleRef':
      return (
        <a href={ruleRoute(node.id)} className={RULE_LINK_CLASS}>
          {node.id}
        </a>
      );
  }
};

/**
 * The mark of the target: a 4 px bar at 3:1 on both themes and a tint. The bar hangs in the margin (`-ml-4`: its 4 px and the 12 px of padding), so the text of a
 * rule or a heading starts where the text of a plain paragraph does; every other element keeps the bar's room, so nothing moves when the target changes.
 */
const markClass = (isTarget: boolean): string =>
  isTarget ? '-ml-4 border-l-4 pl-3 border-cyan-700 dark:border-cyan-500 bg-cyan-50 dark:bg-cyan-950/40' : '-ml-4 border-l-4 pl-3 border-transparent';

const BlockNode: React.FC<{ block: Block; target: RulesTarget | null }> = ({ block, target }) => {
  switch (block.kind) {
    case 'heading': {
      const Tag = `h${Math.min(block.level, 6)}` as 'h1' | 'h2' | 'h3' | 'h4' | 'h5' | 'h6';
      const isTarget = target !== null && target.kind === 'section' && target.slug === block.slug;
      return (
        <Tag
          id={`${SECTION_ANCHOR_PREFIX}${block.slug}`}
          tabIndex={-1}
          aria-current={isTarget ? 'location' : undefined}
          className={`${HEADING_CLASS[Math.min(block.level, 6)]} ${markClass(isTarget)} [overflow-wrap:anywhere]`}
        >
          <InlineNodes nodes={block.children} />
        </Tag>
      );
    }
    case 'paragraph': {
      if (block.ruleId === null) {
        return (
          <p className={`text-sm leading-relaxed ${TEXT}`}>
            <InlineNodes nodes={block.children} />
          </p>
        );
      }
      const isTarget = target !== null && target.kind === 'rule' && target.id === block.ruleId;
      return (
        <p
          id={`${RULE_ANCHOR_PREFIX}${block.ruleId}`}
          tabIndex={-1}
          aria-current={isTarget ? 'location' : undefined}
          className={`text-sm leading-relaxed ${TEXT} ${markClass(isTarget)}`}
        >
          <InlineNodes nodes={block.children} />
        </p>
      );
    }
    case 'list': {
      const List = block.ordered ? 'ol' : 'ul';
      return (
        <List className={`${block.ordered ? 'list-decimal' : 'list-disc'} pl-6 space-y-1.5 text-sm leading-relaxed ${TEXT}`}>
          {block.items.map((item, index) => (
            <li key={index}>
              <InlineNodes nodes={item.text} />
              {item.blocks.length > 0 && (
                <div className="mt-1.5 space-y-1.5">
                  {item.blocks.map((inner, innerIndex) => (
                    <BlockNode key={innerIndex} block={inner} target={target} />
                  ))}
                </div>
              )}
            </li>
          ))}
        </List>
      );
    }
    case 'table': {
      const name = `Table: ${block.header.map((cell) => plainText(cell)).join(', ')}`;
      return (
        <div role="region" aria-label={name} tabIndex={0} className={SCROLL_REGION}>
          <table className="w-full min-w-[34rem] border-collapse text-left text-xs">
            <thead className="bg-slate-100 dark:bg-dark-800 text-slate-900 dark:text-slate-100">
              <tr>
                {block.header.map((cell, index) => (
                  <th key={index} scope="col" className={`px-3 py-2 font-semibold align-bottom whitespace-nowrap ${ALIGN_CLASS[block.align[index] ?? 'left']}`}>
                    <InlineNodes nodes={cell} />
                  </th>
                ))}
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-200 dark:divide-slate-800">
              {block.rows.map((row, rowIndex) => (
                <tr key={rowIndex}>
                  {row.map((cell, index) => (
                    <td key={index} className={`px-3 py-2 align-top min-w-[8rem] text-slate-700 dark:text-slate-300 break-words ${ALIGN_CLASS[block.align[index] ?? 'left']}`}>
                      <InlineNodes nodes={cell} />
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      );
    }
    case 'code':
      return (
        <div role="region" aria-label="Preformatted text" tabIndex={0} className={SCROLL_REGION}>
          <pre className="px-3 py-2 font-mono text-xs leading-snug text-slate-900 dark:text-slate-100 bg-slate-100 dark:bg-dark-800">{block.text}</pre>
        </div>
      );
    case 'break':
      return <hr className="border-slate-200 dark:border-slate-800" />;
  }
};

export const RulesDocumentView: React.FC<{
  document: MarkdownDocument;
  target: RulesTarget | null;
  /** The version and commit the document belongs to, in words; null when the server said nothing. */
  sourceLine: string | null;
}> = ({ document: doc, target, sourceLine }) => {
  const anchor = target === null ? null : anchorIdOf(target);
  const problem = targetProblem(doc, target);

  // The address names a rule or a section: bring it into view (below the sticky header: the root's scroll-padding) and give it the keyboard focus, so the
  // next Tab continues from it. Only when the document has it; the line above says so otherwise. With no target the page does not move the window: a click
  // that opens the page lands at the top through `pageLinkProps` (`utils/openBgc.ts`, the one place that scrolls the window), and Back and Forward keep
  // the offset the browser restores.
  useEffect(() => {
    if (anchor === null || problem !== null) return;
    const element = window.document.getElementById(anchor);
    if (element === null) return;
    element.scrollIntoView({ block: 'start' });
    element.focus({ preventScroll: true });
  }, [anchor, problem, doc]);

  const firstHeading = doc.blocks.findIndex((block) => block.kind === 'heading' && block.level === 1);
  return (
    <article className="space-y-4">
      {problem !== null && (
        <p
          role="status"
          className="rounded-xl border border-amber-700 dark:border-amber-500 bg-amber-50 dark:bg-amber-950/30 px-3 py-2 text-xs text-amber-900 dark:text-amber-200 [overflow-wrap:anywhere]"
        >
          {problem}
        </p>
      )}
      {doc.blocks.map((block, index) => (
        <React.Fragment key={index}>
          <BlockNode block={block} target={target} />
          {index === firstHeading && sourceLine !== null && (
            <p className="text-xs text-slate-600 dark:text-slate-400 [overflow-wrap:anywhere]">{sourceLine}</p>
          )}
        </React.Fragment>
      ))}
    </article>
  );
};
