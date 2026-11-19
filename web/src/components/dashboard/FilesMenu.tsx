import React, { useId, useRef, useState } from 'react';
import { ChevronDown, FileText } from 'lucide-react';
import { getFinalOutputFileUrl } from '../../services/api';
import { FINAL_ROLE_WORDS } from '../../utils/finalOutputFiles';
import type { FinalView } from '../../utils/finalOutputFiles';
import { moreKeyAction } from '../../utils/viewMenu';
import type { MoreFocus } from '../../utils/viewMenu';

const ROLE_ORDER = Object.keys(FINAL_ROLE_WORDS);

/**
 * The `Files` menu of the dashboard's head (T801; `docs/redesign/proposal.md` section 6.4): the sample's final output as downloads, one link for each file the server listed, with its size, in the
 * order of the Final output card (`utils/finalOutputFiles.ts`). A button (`aria-expanded`, `aria-controls`) opens a short list of plain links; the keys are the view menu's (`moreKeyAction`: Down opens
 * and moves, Escape closes and returns the focus to the button) and the list closes when the focus leaves it. A listing the server has not given (loading, refused, a dataset opened from a file)
 * is no menu: the head draws no control for a download it cannot offer, and the Final output of the sample keeps saying why.
 */
export const FilesMenu: React.FC<{ sampleId: string | null; view: FinalView; initiallyOpen?: boolean }> = ({ sampleId, view, initiallyOpen = false }) => {
  const [open, setOpen] = useState(initiallyOpen);
  const rootRef = useRef<HTMLDivElement>(null);
  const buttonRef = useRef<HTMLButtonElement>(null);
  const panelRef = useRef<HTMLUListElement>(null);
  const panelId = useId();
  if (sampleId === null || view.state !== 'listed') return null;
  const files = [...view.files].sort((a, b) => ROLE_ORDER.indexOf(a.role) - ROLE_ORDER.indexOf(b.role));

  const links = (): HTMLElement[] => Array.from(panelRef.current?.querySelectorAll<HTMLElement>('a') ?? []);
  const onKeyDown = (event: React.KeyboardEvent<HTMLElement>) => {
    const all = links();
    const at = all.indexOf(document.activeElement as HTMLElement);
    const focus: MoreFocus = at >= 0 ? { on: 'item', index: at } : { on: 'button' };
    const action = moreKeyAction(focus, open, { key: event.key, ctrlKey: event.ctrlKey, metaKey: event.metaKey, altKey: event.altKey, isComposing: event.nativeEvent.isComposing }, files.length);
    if (action === null) return;
    event.preventDefault();
    if (action.type === 'open') {
      setOpen(true);
      window.requestAnimationFrame(() => panelRef.current?.querySelector<HTMLElement>('a')?.focus());
    } else if (action.type === 'focusItem') all[action.index]?.focus();
    else if (action.type === 'focusButton') buttonRef.current?.focus();
    else {
      setOpen(false);
      buttonRef.current?.focus();
    }
  };
  const onBlur = (event: React.FocusEvent<HTMLElement>) => {
    const next = event.relatedTarget as Node | null;
    if (next !== null && rootRef.current?.contains(next)) return;
    if (open) setOpen(false);
  };
  return (
    <div ref={rootRef} className="relative flex-none" onBlur={onBlur} onKeyDown={onKeyDown}>
      <button
        ref={buttonRef}
        type="button"
        aria-expanded={open}
        aria-controls={panelId}
        aria-haspopup="true"
        onClick={() => setOpen((value) => !value)}
        className="inline-flex min-h-8 items-center gap-1.5 rounded-md border border-slate-500 bg-white px-2.5 text-xs font-semibold text-slate-900 hover:bg-slate-100 focus-visible:ring-2 focus-visible:ring-cyan-700 focus-visible:outline-none dark:border-slate-400 dark:bg-dark-900 dark:text-slate-100 dark:hover:bg-dark-800 dark:focus-visible:ring-cyan-400"
      >
        <FileText className="h-3.5 w-3.5" aria-hidden="true" />
        Files
        <ChevronDown className="h-3 w-3" aria-hidden="true" />
      </button>
      {open && (
        <ul
          ref={panelRef}
          id={panelId}
          aria-label="Final output of this sample"
          className="absolute right-0 top-[calc(100%+4px)] z-30 m-0 w-max min-w-[280px] max-w-[calc(100vw-32px)] list-none rounded-lg border border-slate-500 bg-white p-1 text-xs shadow-lg dark:border-slate-400 dark:bg-dark-900"
        >
          {files.map((file) => (
            <li key={file.name}>
              <a
                href={getFinalOutputFileUrl(sampleId, file.name)}
                download
                title={file.meaning === '' ? undefined : file.meaning}
                className="flex min-h-7 items-center justify-between gap-6 rounded-md px-2 py-1.5 text-slate-900 no-underline hover:bg-slate-100 focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-cyan-700 focus-visible:outline-none dark:text-slate-100 dark:hover:bg-dark-800 dark:focus-visible:ring-cyan-400"
              >
                <span>{file.label}</span>
                <span className="font-mono text-caption text-slate-600 dark:text-slate-400">{file.size}</span>
              </a>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
};
