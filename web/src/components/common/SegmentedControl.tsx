import React from 'react';

/**
 * The one switch of the app (T799, `docs/redesign/proposal.md` §6.2 and §6.8): a short group of options, one of them shown, each a REAL LINK to the address of the place with that option
 * chosen (`utils/useViewChoices.ts` `hrefWith`). It replaces the four switches the app had in three looks (the curated chemistry's `Show`, the synteny figure's `Compare with`, the
 * genes' `All genes / Outside every BGC`, the track's `Colour by`) and the fifth, the network's `Orbits / Grid`, which had no pressed state.
 *
 * - A choice is an address, so it survives a reload and a copied link, a Ctrl or Cmd click opens it in another tab, and the browser's Back and Forward step through the choices.
 * - A plain click does not move the page: the options are links to an address of the same place, which has no element to scroll to (a switch lands where it was, `proposal.md` §6.2).
 * - The option shown carries `aria-current="true"`, a border and a ring (3:1 against the surface in both themes, never colour alone: the ring is a second outline); the others have a plain
 *   border. Every option is 24 px high at least and has the project's keyboard ring.
 * - The group is named (`aria-label`) and a caption before it says what it switches (`Show`, `Compare with`).
 */
export interface SegmentOption<Id extends string = string> {
  id: Id;
  /** What the option says. */
  label: React.ReactNode;
  /** The address of the place with this option chosen. */
  href: string;
  /** An accessible name when the label is not enough (a count, a detail drawn in the label). */
  ariaLabel?: string;
  /** A tooltip with more than the label says. */
  title?: string;
}

const OPTION_BASE =
  'inline-flex min-h-6 items-center px-3 py-1 rounded-xl border text-xs font-semibold text-slate-900 dark:text-slate-100 no-underline transition-colors cursor-pointer focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:outline-none';
const OPTION_SELECTED =
  'bg-cyan-50 dark:bg-cyan-950/40 border-cyan-700 dark:border-cyan-500 ring-2 ring-cyan-700 dark:ring-cyan-500 focus-visible:ring-offset-2 dark:focus-visible:ring-offset-dark-900';
const OPTION_OTHER = 'bg-white dark:bg-dark-900 border-slate-500 dark:border-slate-500 hover:border-slate-700 dark:hover:border-slate-300';

export function SegmentedControl<Id extends string>({
  label,
  caption,
  value,
  options,
  testId,
  className = '',
}: {
  /** The accessible name of the group. */
  label: string;
  /** The word before the options (`Show`, `Compare with`, `Colour by`), or none. */
  caption?: string;
  /** The id of the option shown. */
  value: Id;
  options: ReadonlyArray<SegmentOption<Id>>;
  testId?: string;
  className?: string;
}): React.ReactElement {
  return (
    <div role="group" aria-label={label} data-testid={testId} className={`flex flex-wrap items-center gap-2 ${className}`.trim()}>
      {caption !== undefined && <span className="text-xs font-semibold text-slate-700 dark:text-slate-300">{caption}</span>}
      {options.map((option) => {
        const isSelected = option.id === value;
        return (
          <a
            key={option.id}
            href={option.href}
            aria-current={isSelected ? 'true' : undefined}
            aria-label={option.ariaLabel}
            title={option.title}
            data-option={option.id}
            className={`${OPTION_BASE} ${isSelected ? OPTION_SELECTED : OPTION_OTHER}`}
          >
            {option.label}
          </a>
        );
      })}
    </div>
  );
}
