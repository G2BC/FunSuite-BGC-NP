import React, { useEffect, useId, useLayoutEffect, useRef, useState } from 'react';
import type { RefObject } from 'react';
import { ChevronDown } from 'lucide-react';
import { pageLinkProps } from '../../utils/openBgc';
import { fitViews, moreKeyAction } from '../../utils/viewMenu';
import type { Fit, MoreFocus, ViewItem } from '../../utils/viewMenu';
import { buildViewRoute } from '../../utils/viewRoute';
import type { ViewQuery } from '../../utils/viewRoute';

/**
 * The view menu: the second row of the header (T797, `docs/redesign/proposal.md` §6.2, §6.7 and §6.8). One list of views for the scope the address names (the whole sample, or one cluster)
 * and the kind of the sample, each a real link to its address with the current one marked (`aria-current="page"`, bold, a 2 px bar), a step carrying its number in a box and named in full
 * for a screen reader (its badge and title, as the catalogue's `stepLabel` words them). It never scrolls sideways: the views that do not fit the row go into a `More` button, from the end, in the same order for everyone,
 * and the current view never goes (`utils/viewMenu.ts` `fitViews`, pure and tested alone).
 *
 * THE WIDTHS ARE MEASURED. A hidden copy of every item, of the break and of the `More` button sits in the row (`aria-hidden`, no size of its own to the row: absolutely positioned,
 * `invisible`) with the very classes of the real ones, and a layout effect reads its boxes, the gap and the row's own width before the browser paints; a ResizeObserver reads again when
 * the row changes width and the fonts reading again when the web fonts arrive, so a width is never typed here. The bold width of every title is reserved by its own hidden `::after`, so
 * an item is as wide whichever view is current and the menu does not change when the current view does. The first frame, and any render that cannot measure (server-side), shows every
 * item and no `More`.
 *
 * `ViewMenuBar` draws a given fit (the render tests give the fit of real widths); `ViewMenu` measures and chooses it.
 */

/** The classes every item shares: a link of the row, or a link of the `More` list. */
const ITEM_BASE = 'inline-flex items-center gap-1.5 whitespace-nowrap px-2 text-xs no-underline cursor-pointer';

/** The keyboard focus ring of an item: inside its box (a ring outside would be painted over the item beside it), the pair of the whole app. */
const ITEM_RING = 'focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:outline-none';

const ITEM_CURRENT =
  'font-bold text-slate-900 shadow-[inset_0_-2px_0_0_theme(colors.cyan.700)] dark:text-slate-100 dark:shadow-[inset_0_-2px_0_0_theme(colors.cyan.400)]';

const ITEM_OTHER = 'font-medium text-slate-700 hover:bg-slate-100 hover:text-slate-950 dark:text-slate-300 dark:hover:bg-dark-800 dark:hover:text-white';

/** The More button while its list is open. */
const ITEM_OPEN = 'bg-slate-100 font-bold text-slate-900 dark:bg-dark-800 dark:text-slate-100';

/** The box that holds the number of a step: 3:1 against the surface in both themes, the current one in the accent colour. */
const BADGE_BASE = 'inline-flex h-[18px] min-w-[18px] items-center justify-center rounded border px-1 text-caption font-semibold';
const BADGE_CURRENT = 'border-cyan-700 text-cyan-700 dark:border-cyan-400 dark:text-cyan-400';
const BADGE_OTHER = 'border-slate-500 text-slate-700 dark:border-slate-400 dark:text-slate-300';

/** The break between the steps and the views that follow them: 1 px and 6 px of margin each side, measured by the layer and not typed in the fit. */
const BREAK_CLASS = 'mx-1.5 h-5 w-px flex-none bg-slate-300 dark:bg-slate-700';

/** The row's items stand `gap-0.5` apart; the hidden layer has the same gap and `fitViews` reads it from there. */
const ROW_GAP = 'gap-0.5';

/** The words of an item and, before them, its number. The title reserves its bold width with a hidden `::after` of the same text (it holds no text of its own: nothing is read twice). */
const ItemBody: React.FC<{ item: ViewItem; current: boolean }> = ({ item, current }) => (
  <>
    {item.badge !== null && (
      <span aria-hidden="true" className={`${BADGE_BASE} ${current ? BADGE_CURRENT : BADGE_OTHER}`}>
        {item.badge}
      </span>
    )}
    <span data-t={item.title} className="flex flex-col after:invisible after:block after:h-0 after:select-none after:overflow-hidden after:font-bold after:content-[attr(data-t)]">
      {item.title}
    </span>
  </>
);

export interface ViewMenuBarProps {
  /** The key of the sample and the cluster the places of the links name (`null`: the whole sample). */
  sample: string;
  cluster: string | null;
  /** The accessible name of the menu: `Views of BGC_003_Redu_c0002`. */
  label: string;
  items: readonly ViewItem[];
  /** The index of the current item, or `null`. */
  current: number | null;
  /** The items that stay in the row and the items in `More`, as indices (`fitViews`). */
  fit: Fit;
  /** The row and the hidden layer, for the container that measures them. */
  navRef?: RefObject<HTMLElement>;
  layerRef?: RefObject<HTMLDivElement>;
  /** What a link to a view of a cluster keeps of the address (the full track and the colour of the genes, `carriedQuery`, T799); none for the whole sample. */
  carried?: ViewQuery;
  /** The `More` list is open when the bar is first drawn: for the render tests, which cannot press the button. The app never passes it. */
  moreInitiallyOpen?: boolean;
}

export const ViewMenuBar: React.FC<ViewMenuBarProps> = ({ sample, cluster, label, items, current, fit, navRef, layerRef, carried, moreInitiallyOpen = false }) => {
  const hrefOf = (item: ViewItem) => buildViewRoute({ sample, cluster, view: item.view, query: cluster === null ? undefined : carried });
  return (
    <nav ref={navRef} aria-label={label} className={`relative flex min-h-10 min-w-0 items-center ${ROW_GAP}`}>
      {fit.row.map((index, position) => {
        const item = items[index];
        const isCurrent = current === index;
        return (
          <React.Fragment key={item.view}>
            {item.startsGroup && position > 0 && <span aria-hidden="true" className={BREAK_CLASS} />}
            <a
              {...pageLinkProps(hrefOf(item))}
              aria-label={item.badge !== null ? item.name : undefined}
              aria-current={isCurrent ? 'page' : undefined}
              className={`${ITEM_BASE} ${ITEM_RING} h-10 flex-none ${isCurrent ? ITEM_CURRENT : ITEM_OTHER}`}
            >
              <ItemBody item={item} current={isCurrent} />
            </a>
          </React.Fragment>
        );
      })}
      {/* keyed by the place, so a list left open is closed by a change of view (Back and Forward, a link elsewhere) */}
      {fit.more.length > 0 && <MoreMenu key={`${sample}|${cluster ?? ''}|${current ?? ''}`} items={fit.more.map((index) => items[index])} hrefOf={hrefOf} initiallyOpen={moreInitiallyOpen} />}
      {/* The hidden copy the widths are measured on: every item, every break, the More button. Never read, never focused, never in the way of the row. */}
      <div ref={layerRef} aria-hidden="true" data-view-menu-layer="" className={`pointer-events-none invisible absolute left-0 top-0 flex h-0 w-max overflow-hidden ${ROW_GAP}`}>
        {items.map((item, index) => (
          <React.Fragment key={item.view}>
            {item.startsGroup && <span data-vm-break={index} className={BREAK_CLASS} />}
            <span data-vm-item={index} className={`${ITEM_BASE} h-10 flex-none ${ITEM_OTHER}`}>
              <ItemBody item={item} current={false} />
            </span>
          </React.Fragment>
        ))}
        <span data-vm-more="" className={`${ITEM_BASE} h-10 flex-none ${ITEM_OTHER}`}>
          More
          <ChevronDown className="h-3 w-3 shrink-0" aria-hidden="true" />
        </span>
      </div>
    </nav>
  );
};

/** The `More` button and the short list of the same links it opens. A button (`aria-expanded`, `aria-controls`), keys by `moreKeyAction`, closed when the focus leaves it. */
const MoreMenu: React.FC<{ items: readonly ViewItem[]; hrefOf: (item: ViewItem) => string; initiallyOpen: boolean }> = ({ items, hrefOf, initiallyOpen }) => {
  const [open, setOpen] = useState(initiallyOpen);
  const rootRef = useRef<HTMLDivElement>(null);
  const buttonRef = useRef<HTMLButtonElement>(null);
  const panelRef = useRef<HTMLDivElement>(null);
  const panelId = useId();

  const links = (): HTMLElement[] => Array.from(panelRef.current?.querySelectorAll<HTMLElement>('a') ?? []);
  const close = (returnFocus: boolean) => {
    setOpen(false);
    if (returnFocus) buttonRef.current?.focus();
  };

  const onKeyDown = (event: React.KeyboardEvent<HTMLElement>) => {
    const all = links();
    const at = all.indexOf(document.activeElement as HTMLElement);
    const focus: MoreFocus = at >= 0 ? { on: 'item', index: at } : { on: 'button' };
    const action = moreKeyAction(focus, open, { key: event.key, ctrlKey: event.ctrlKey, metaKey: event.metaKey, altKey: event.altKey, isComposing: event.nativeEvent.isComposing }, items.length);
    if (action === null) return;
    event.preventDefault();
    switch (action.type) {
      case 'open':
        setOpen(true);
        // the list is drawn by this render; the first link takes the focus once it is there
        window.requestAnimationFrame(() => panelRef.current?.querySelector<HTMLElement>('a')?.focus());
        break;
      case 'focusItem':
        all[action.index]?.focus();
        break;
      case 'focusButton':
        buttonRef.current?.focus();
        break;
      case 'close':
        close(true);
        break;
    }
  };

  // The list closes when the focus leaves the button and the list (Tab out, a click elsewhere). A click on text of the panel focuses the panel itself (`tabIndex={-1}`), which is inside.
  const onBlur = (event: React.FocusEvent<HTMLElement>) => {
    const next = event.relatedTarget as Node | null;
    if (next !== null && rootRef.current?.contains(next)) return;
    if (open) setOpen(false);
  };

  // A plain click on a link of the list closes it: the address changes by the link itself. A modified click opens a second tab and leaves the list as it is.
  const onListClick = (event: React.MouseEvent<HTMLElement>) => {
    if ((event.target as HTMLElement).closest('a') === null) return;
    if (event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
    setOpen(false);
  };

  return (
    <div ref={rootRef} className="relative flex-none max-[1099px]:static" onBlur={onBlur} onKeyDown={onKeyDown}>
      <button
        ref={buttonRef}
        type="button"
        aria-expanded={open}
        aria-controls={panelId}
        aria-haspopup="true"
        onClick={() => setOpen((value) => !value)}
        className={`${ITEM_BASE} h-10 focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:outline-none ${open ? ITEM_OPEN : ITEM_OTHER}`}
      >
        More
        <ChevronDown className="h-3 w-3 shrink-0" aria-hidden="true" />
      </button>
      {open && (
        <div
          ref={panelRef}
          id={panelId}
          role="group"
          aria-label="More views"
          tabIndex={-1}
          onClick={onListClick}
          className="absolute right-0 top-[calc(100%+2px)] z-30 w-max min-w-[240px] max-w-[calc(100vw-32px)] rounded-lg border border-slate-500 bg-white p-1 text-xs shadow-lg dark:border-slate-400 dark:bg-dark-900 max-[1099px]:left-0 max-[1099px]:right-0 max-[1099px]:w-auto max-[1099px]:max-w-none"
        >
          <ul className="m-0 list-none p-0">
            {items.map((item) => (
              <li key={item.view}>
                <a {...pageLinkProps(hrefOf(item))} aria-label={item.badge !== null ? item.name : undefined} className={`${ITEM_BASE} ${ITEM_RING} h-8 w-full rounded-md ${ITEM_OTHER}`}>
                  <ItemBody item={item} current={false} />
                </a>
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
};

/** What the layer measured: the widths of the real elements, in px. */
interface Measured {
  widths: number[];
  breaks: number[];
  more: number;
  gap: number;
  available: number;
}

const sameMeasure = (a: Measured | null, b: Measured): boolean =>
  a !== null &&
  Math.abs(a.available - b.available) < 0.05 &&
  Math.abs(a.more - b.more) < 0.05 &&
  Math.abs(a.gap - b.gap) < 0.05 &&
  a.widths.length === b.widths.length &&
  a.widths.every((width, index) => Math.abs(width - b.widths[index]) < 0.05 && Math.abs(a.breaks[index] - b.breaks[index]) < 0.05);

const px = (value: string): number => {
  const parsed = parseFloat(value);
  return Number.isFinite(parsed) ? parsed : 0;
};

export interface ViewMenuProps {
  sample: string;
  cluster: string | null;
  label: string;
  items: readonly ViewItem[];
  current: number | null;
  carried?: ViewQuery;
}

/** The menu that measures its own row and chooses what goes into `More`. */
export const ViewMenu: React.FC<ViewMenuProps> = ({ sample, cluster, label, items, current, carried }) => {
  const navRef = useRef<HTMLElement>(null);
  const layerRef = useRef<HTMLDivElement>(null);
  const [measured, setMeasured] = useState<Measured | null>(null);

  const measureRef = useRef<() => void>(() => undefined);
  measureRef.current = () => {
    const nav = navRef.current;
    const layer = layerRef.current;
    if (nav === null || layer === null) return;
    const available = nav.getBoundingClientRect().width;
    const itemBoxes = Array.from(layer.querySelectorAll<HTMLElement>('[data-vm-item]'));
    const moreBox = layer.querySelector<HTMLElement>('[data-vm-more]');
    if (!(available > 0) || itemBoxes.length !== items.length || moreBox === null) return;
    const gap = px(getComputedStyle(layer).columnGap);
    const breaks = items.map((_, index) => {
      const box = layer.querySelector<HTMLElement>(`[data-vm-break="${index}"]`);
      if (box === null) return 0;
      const style = getComputedStyle(box);
      return box.getBoundingClientRect().width + px(style.marginLeft) + px(style.marginRight) + gap;
    });
    const next: Measured = {
      widths: itemBoxes.map((box) => box.getBoundingClientRect().width),
      breaks,
      more: moreBox.getBoundingClientRect().width,
      gap,
      available,
    };
    setMeasured((previous) => (sameMeasure(previous, next) ? previous : next));
  };

  // Before the browser paints, whenever the items change: the first frame is already the fitted one.
  const itemsKey = items.map((item) => `${item.view}|${item.title}|${item.badge ?? ''}|${item.startsGroup ? 1 : 0}`).join(';');
  useLayoutEffect(() => {
    measureRef.current();
  }, [itemsKey]);

  // Whenever the row changes width, and when the web fonts arrive (the titles are wider in the face the page asks for).
  useEffect(() => {
    const nav = navRef.current;
    if (nav === null) return undefined;
    const measure = () => measureRef.current();
    const observer = typeof ResizeObserver === 'undefined' ? null : new ResizeObserver(measure);
    observer?.observe(nav);
    const fonts = typeof document !== 'undefined' ? document.fonts : undefined;
    let live = true;
    fonts?.ready.then(() => {
      if (live) measure();
    });
    fonts?.addEventListener?.('loadingdone', measure);
    return () => {
      live = false;
      observer?.disconnect();
      fonts?.removeEventListener?.('loadingdone', measure);
    };
  }, []);

  // widths measured for another list of items (the items changed in this render, the layout effect has not read the new ones yet) are not used: every item, no More, until it has
  const fit: Fit =
    measured === null || measured.widths.length !== items.length
      ? { row: items.map((_, index) => index), more: [] }
      : fitViews({ widths: measured.widths, breaks: measured.breaks, more: measured.more, gap: measured.gap, available: measured.available, current });

  return <ViewMenuBar sample={sample} cluster={cluster} label={label} items={items} current={current} fit={fit} navRef={navRef} layerRef={layerRef} carried={carried} />;
};
