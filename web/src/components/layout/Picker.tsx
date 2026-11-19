import React, { useEffect, useId, useRef, useState } from 'react';
import { ChevronDown, ChevronLeft, ChevronRight } from 'lucide-react';
import { pageLinkProps } from '../../utils/openBgc';
import type { ClickLike } from '../../utils/openBgc';
import { listScrollFor, pickerButtonKeyAction, pickerKeyAction, splitId } from '../../utils/contextBar';
import type { PickerFocus } from '../../utils/contextBar';

/**
 * The two pickers of the context bar share this shell (T796, `docs/redesign/proposal.md` §6.8): a button (`aria-expanded`, `aria-controls`) that opens a panel with a labelled filter
 * field, a line that states the number of matches (`role="status"`) and the list of links. Typing filters; Down and Up move through the links, Home and End jump, Enter follows,
 * Escape closes and returns the focus to the button; the panel also closes when the focus leaves it. The keys are decided by `utils/contextBar.ts` (`pickerKeyAction`, pure and tested
 * alone); this file only reads the focus and moves it.
 *
 * The panel is absolutely positioned inside the bar, never in the top layer: at 1100 px and wider it hangs from its picker, below that it spans the window (`index.css`, `.ctx-panel`),
 * so it stays inside the window at every width (§6.7). A link of its list is `<a data-picker-item>`: the shell closes the panel on a plain click on one (a modified click opens a
 * second browser tab and the panel stays), and the links are not tab stops (`tabIndex={-1}`), so Tab leaves the panel after the field instead of crossing 368 samples.
 */

/** What the list of a panel is for the words typed in its field. */
export interface PickerView {
  /** The number of links in the list now. */
  count: number;
  /** The text of the status line: `369 of 369 samples`. */
  status: string;
  /** The index of the current link in the list, or `-1` when it is not there: where Down from the field goes. */
  startIndex: number;
  list: React.ReactNode;
}

export interface PickerShellProps {
  kind: 'sample' | 'cluster';
  /** The accessible name of the button. */
  name: string;
  /** The small line above the id (the organism and strain, or the position among the clusters). */
  caption: React.ReactNode;
  /** The id as a recorded string: a long one is cut in the middle with its end kept. `mono` is false for words (`Choose a cluster`). */
  value: string;
  mono?: boolean;
  /** The length of the id in characters: the least width the picker keeps (`.ctx-pick` in `index.css`). */
  idChars: number;
  /** The title of the panel. */
  title: string;
  /** The accessible name of the filter field, and its placeholder. */
  filterName: string;
  placeholder: string;
  /** The line shown instead of the list when nothing matches. */
  noMatch: string;
  footer?: React.ReactNode;
  /** The panel is open when the picker is first drawn: for the render tests, which cannot press the button. The app never passes it. */
  initiallyOpen?: boolean;
  children: (query: string) => PickerView;
}

const SAME_LINE = 'Type to filter. Down and Up move through the list, Enter opens, Esc closes.';

export const PickerShell: React.FC<PickerShellProps> = ({ kind, name, caption, value, mono = true, idChars, title, filterName, placeholder, noMatch, footer, initiallyOpen = false, children }) => {
  const [open, setOpen] = useState(initiallyOpen);
  const [query, setQuery] = useState('');
  const rootRef = useRef<HTMLDivElement>(null);
  const buttonRef = useRef<HTMLButtonElement>(null);
  const panelRef = useRef<HTMLDivElement>(null);
  const fieldRef = useRef<HTMLInputElement>(null);
  const listRef = useRef<HTMLDivElement>(null);
  const panelId = useId();

  const view = open ? children(query) : null;

  const close = (returnFocus: boolean) => {
    setOpen(false);
    setQuery('');
    if (returnFocus) buttonRef.current?.focus();
  };

  // On opening, the focus goes to the field (typing filters at once) and the list shows the current link without moving the page.
  useEffect(() => {
    if (!open) return;
    fieldRef.current?.focus();
    const list = listRef.current;
    const current = list?.querySelector<HTMLElement>('[aria-current="true"]');
    if (list && current) list.scrollTop = listScrollFor(current.offsetTop - list.offsetTop, current.offsetHeight, list.clientHeight);
  }, [open]);

  const items = (): HTMLElement[] => Array.from(panelRef.current?.querySelectorAll<HTMLElement>('[data-picker-item]') ?? []);

  const onPanelKeyDown = (event: React.KeyboardEvent<HTMLDivElement>) => {
    if (view === null) return;
    const all = items();
    const at = all.indexOf(document.activeElement as HTMLElement);
    const focus: PickerFocus = at >= 0 ? { on: 'item', index: at } : { on: 'field' };
    const action = pickerKeyAction(
      focus,
      { key: event.key, ctrlKey: event.ctrlKey, metaKey: event.metaKey, altKey: event.altKey, isComposing: event.nativeEvent.isComposing },
      { count: all.length, query, startIndex: view.startIndex },
    );
    if (action === null) return;
    switch (action.type) {
      case 'focusItem':
        event.preventDefault();
        all[action.index]?.focus();
        break;
      case 'focusField':
        event.preventDefault();
        fieldRef.current?.focus();
        break;
      case 'close':
        event.preventDefault();
        close(true);
        break;
      case 'openFirst':
        event.preventDefault();
        all[0]?.click();
        break;
      case 'typeInField':
        // no preventDefault: the field takes the focus now and the browser delivers the character to it
        fieldRef.current?.focus();
        break;
    }
  };

  const onButtonKeyDown = (event: React.KeyboardEvent<HTMLButtonElement>) => {
    const action = pickerButtonKeyAction(open, { key: event.key, ctrlKey: event.ctrlKey, metaKey: event.metaKey, altKey: event.altKey, isComposing: event.nativeEvent.isComposing });
    if (action === 'open') {
      event.preventDefault();
      setOpen(true);
    } else if (action === 'close') {
      event.preventDefault();
      close(true);
    }
  };

  // A plain click on a link of the list closes the panel and leaves the focus on the picker's button, so Prev or Next can be pressed again (`proposal.md` §6.8); the address changes
  // by the link itself. A modified click opens a second tab and leaves the panel as it is.
  const onListClick = (event: React.MouseEvent<HTMLDivElement>) => {
    const link = (event.target as HTMLElement).closest('[data-picker-item]');
    if (link === null) return;
    if (event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
    close(true);
  };

  // The panel closes when the focus leaves it and its button (Tab out, a click elsewhere). A click inside the panel on text focuses the panel itself (`tabIndex={-1}`), which is inside.
  const onBlur = (event: React.FocusEvent<HTMLDivElement>) => {
    const next = event.relatedTarget as Node | null;
    if (next !== null && rootRef.current?.contains(next)) return;
    if (open) {
      setOpen(false);
      setQuery('');
    }
  };

  const { head, tail } = mono ? splitId(value) : { head: value, tail: '' };

  return (
    <div ref={rootRef} className={`ctx-pick ctx-pick-${kind}`} style={{ '--id-ch': idChars } as React.CSSProperties} onBlur={onBlur}>
      <button
        ref={buttonRef}
        type="button"
        aria-label={name}
        aria-expanded={open}
        aria-controls={panelId}
        aria-haspopup="true"
        onClick={() => (open ? close(false) : setOpen(true))}
        onKeyDown={onButtonKeyDown}
        className={`flex h-10 w-full items-center gap-2 overflow-hidden rounded-md border bg-white py-0 pl-2.5 pr-2 text-left cursor-pointer dark:bg-dark-900 focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:outline-none ${
          open ? 'border-cyan-700 ring-1 ring-cyan-700 dark:border-cyan-400 dark:ring-cyan-400' : 'border-slate-500 dark:border-slate-400'
        }`}
      >
        <span className="flex min-w-0 flex-1 flex-col">
          <span className="block truncate text-caption leading-4 text-slate-600 dark:text-slate-400">{caption}</span>
          <span className={`flex min-w-0 text-xs font-semibold leading-[18px] text-slate-900 dark:text-slate-100 ${mono ? 'font-mono' : ''}`}>
            <span className="min-w-[2ch] truncate">{head}</span>
            {tail !== '' && <span className="shrink-0">{tail}</span>}
          </span>
        </span>
        <ChevronDown className="h-3 w-3 shrink-0 text-slate-600 dark:text-slate-400" aria-hidden="true" />
      </button>
      {view !== null && (
        <div
          ref={panelRef}
          id={panelId}
          role="group"
          aria-label={title}
          tabIndex={-1}
          onKeyDown={onPanelKeyDown}
          className={`ctx-panel ctx-panel-${kind} absolute z-30 rounded-lg border border-slate-500 bg-white p-2 text-xs text-slate-900 shadow-lg dark:border-slate-400 dark:bg-dark-900 dark:text-slate-100`}
        >
          <p className="mx-1 mb-1.5 text-caption font-semibold text-slate-600 [overflow-wrap:anywhere] dark:text-slate-400">{title}</p>
          <input
            ref={fieldRef}
            type="search"
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            aria-label={filterName}
            placeholder={placeholder}
            autoComplete="off"
            spellCheck={false}
            className="h-8 w-full rounded-md border border-slate-500 bg-white px-2.5 text-xs text-slate-900 placeholder:text-slate-700 dark:border-slate-400 dark:bg-dark-900 dark:text-slate-100 dark:placeholder:text-slate-300 focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:outline-none focus:border-cyan-700 dark:focus:border-cyan-400"
          />
          <p className="m-0 flex flex-wrap justify-between gap-x-3 gap-y-1 px-1 pb-0.5 pt-1.5 text-caption text-slate-600 dark:text-slate-400">
            <span>{SAME_LINE}</span>
            <span role="status">{view.status}</span>
          </p>
          <div ref={listRef} tabIndex={-1} onClick={onListClick} className="mt-1.5 max-h-[420px] scroll-pt-8 overflow-y-auto border-t border-slate-200 dark:border-slate-800">
            {view.count === 0 && <p className="m-0 px-2 py-2 text-xs text-slate-600 dark:text-slate-400">{noMatch}</p>}
            {view.list}
          </div>
          {footer}
        </div>
      )}
    </div>
  );
};

/** The classes of a link of a panel's list: a row, with the current one marked by a bar at its start and a tint, and the focus ring drawn inside (the list clips it, T161). */
export const PICKER_ITEM_CLASS =
  'grid min-h-[30px] items-baseline gap-x-2.5 gap-y-0.5 border-b border-slate-200 px-2 py-1 text-slate-900 no-underline hover:bg-slate-100 dark:border-slate-800 dark:text-slate-100 dark:hover:bg-dark-800 focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:outline-none';

/** The extra classes of the current link of a list. */
export const PICKER_CURRENT_CLASS = 'bg-cyan-50 font-semibold shadow-[inset_3px_0_0_0_theme(colors.cyan.700)] dark:bg-cyan-950/50 dark:shadow-[inset_3px_0_0_0_theme(colors.cyan.400)]';

/** One link of a Prev or Next pair: a real link, or its stand-in at the end of the list (dashed, still in the keyboard order, named `No previous cluster`). */
export interface StepLink {
  /** The address and the click handler of the link, or `null` at the end of the list. */
  link: { href: string; onClick: (event: ClickLike) => void } | null;
  name: string;
}

const STEP_CLASS =
  'inline-flex h-7 w-7 shrink-0 items-center justify-center rounded-md border bg-white no-underline dark:bg-dark-900 focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:outline-none';

/** Prev and Next beside a picker: two links; at the first or the last the same element, dashed, `aria-disabled`, which no click follows. No wrap-around. */
export const Stepper: React.FC<{ previous: StepLink; next: StepLink }> = ({ previous, next }) => {
  const render = (step: StepLink, Icon: React.ComponentType<{ className?: string }>, key: string) =>
    step.link !== null ? (
      <a
        key={key}
        href={step.link.href}
        onClick={step.link.onClick}
        aria-label={step.name}
        className={`${STEP_CLASS} cursor-pointer border-slate-500 text-slate-800 hover:bg-slate-100 dark:border-slate-400 dark:text-slate-200 dark:hover:bg-dark-800`}
      >
        <Icon className="h-3 w-3" aria-hidden="true" />
      </a>
    ) : (
      <a
        key={key}
        role="link"
        tabIndex={0}
        aria-disabled="true"
        aria-label={step.name}
        className={`${STEP_CLASS} cursor-not-allowed border-dashed border-slate-500 text-slate-600 dark:border-slate-400 dark:text-slate-400`}
      >
        <Icon className="h-3 w-3" aria-hidden="true" />
      </a>
    );
  return (
    <span className="flex shrink-0 items-center gap-0.5">
      {render(previous, ChevronLeft, 'previous')}
      {render(next, ChevronRight, 'next')}
    </span>
  );
};

/** The link of a panel's footer that goes Home, where the list of samples is managed (a plain link that lands at the top). */
export const HomeFootLink: React.FC = () => (
  <p className="mx-1 mt-1.5 text-caption">
    <a
      {...pageLinkProps('#/')}
      className="inline-block py-1 font-semibold text-cyan-700 underline underline-offset-2 dark:text-cyan-400 focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:outline-none rounded-sm"
    >
      Open another results folder, or start a job (Home)
    </a>
  </p>
);
