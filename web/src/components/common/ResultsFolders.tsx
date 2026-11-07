import React, { useState } from 'react';
import { FolderOpen } from 'lucide-react';
import type { OpenedFolder, ResultsFolder, UnloadedSample } from '../../utils/resultsFolders';
import { folderCountWords, folderLabel, submitFolderPath } from '../../utils/resultsFolders';

/**
 * The Home page's "Open a results folder" (T759): the field that gives the server the path of a folder of results that is already on its machine,
 * and the parts of the runs list that come from such folders. The server reads the folder; these components draw what it answered, in its words
 * (`utils/resultsFolders.ts` reads the answers). Decision 73 (focus on data): nothing is drawn for a folder that opened without a problem but its
 * heading and its runs; a refusal, a missing folder, a cap the scan hit and a sample this version does not load each keep one short line.
 */

/** The field and its button. `onOpen` throws the server's sentence when it refuses; that sentence is the one line the form keeps. */
export const OpenResultsFolderForm: React.FC<{ onOpen: (path: string) => Promise<OpenedFolder> }> = ({ onOpen }) => {
  const [typed, setTyped] = useState('');
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  const [warning, setWarning] = useState<string | null>(null);

  const submit = async (event: React.FormEvent) => {
    event.preventDefault();
    if (busy) return;
    setBusy(true);
    setProblem(null);
    setWarning(null);
    try {
      const outcome = await submitFolderPath(typed, onOpen);
      if (outcome.kind === 'opened') {
        setTyped('');
        setWarning(outcome.warning);
      } else if (outcome.kind === 'refused') {
        setProblem(outcome.problem);
      }
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="shrink-0 space-y-1" data-testid="open-results-folder">
      <form onSubmit={submit} className="flex flex-wrap items-center gap-x-2 gap-y-1">
        <label htmlFor="open-results-folder-path" className="basis-full sm:basis-auto text-caption font-semibold text-slate-700 dark:text-slate-300 shrink-0">
          Open a results folder
        </label>
        <input
          id="open-results-folder-path"
          type="text"
          value={typed}
          onChange={(e) => setTyped(e.target.value)}
          autoComplete="off"
          spellCheck={false}
          placeholder="Path of a folder on this machine"
          className="min-w-0 grow basis-28 min-h-7 px-2 py-0.5 rounded-lg bg-white dark:bg-dark-900 border border-slate-500 dark:border-slate-500 text-xs font-mono text-slate-900 dark:text-slate-100 placeholder:text-slate-600 dark:placeholder:text-slate-300 focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:outline-none"
        />
        <button
          type="submit"
          disabled={busy}
          className="shrink-0 min-h-7 px-3 rounded-lg bg-cyan-700 hover:bg-cyan-800 dark:bg-cyan-400 dark:hover:bg-cyan-300 text-white dark:text-slate-950 text-caption font-bold cursor-pointer disabled:cursor-wait transition focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:ring-offset-2 dark:focus-visible:ring-offset-dark-900 focus-visible:outline-none"
        >
          {busy ? 'Opening…' : 'Open'}
        </button>
      </form>
      {problem && (
        <p role="alert" className="text-caption text-rose-800 dark:text-rose-300 break-words [overflow-wrap:anywhere]">
          {problem}
        </p>
      )}
      {warning && (
        <p role="status" className="text-caption text-amber-900 dark:text-amber-200 break-words [overflow-wrap:anywhere]">
          {warning}
        </p>
      )}
    </div>
  );
};

/** The heading of one opened folder: where it is, how many samples it holds and the button that forgets it. */
export const ResultsFolderHeading: React.FC<{ folder: ResultsFolder; onRemove: () => void; removing: boolean }> = ({ folder, onRemove, removing }) => (
  <div className="space-y-0.5">
    <div className="flex items-center gap-2 min-h-8 px-2">
      <FolderOpen className="w-3.5 h-3.5 shrink-0 text-cyan-700 dark:text-cyan-400" aria-hidden="true" />
      <span className="min-w-0 truncate font-mono text-xs font-semibold text-slate-800 dark:text-slate-200" title={folder.path}>
        {folderLabel(folder.path)}
      </span>
      {folder.state === 'ok' && <span className="shrink-0 text-caption text-slate-600 dark:text-slate-400">{folderCountWords(folder)}</span>}
      <button
        type="button"
        onClick={onRemove}
        disabled={removing}
        aria-label={`Remove the folder ${folder.path} from the list`}
        className="ml-auto shrink-0 min-h-6 px-2 rounded-lg border border-slate-500 dark:border-slate-500 bg-white dark:bg-dark-900 text-caption font-bold text-slate-800 dark:text-slate-200 hover:border-cyan-700 cursor-pointer disabled:cursor-wait transition focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:outline-none"
      >
        Remove
      </button>
    </div>
    {folder.message && (
      <p className="px-2 text-caption text-rose-800 dark:text-rose-300 break-words [overflow-wrap:anywhere]">{folder.message}</p>
    )}
    {folder.note && <p className="px-2 text-caption text-amber-900 dark:text-amber-200 break-words [overflow-wrap:anywhere]">{folder.note}</p>}
  </div>
);

/** A sample the server lists in an opened folder and will not load: its name and the server's reason, not a button (there is nothing to open). */
export const UnloadedSampleRow: React.FC<{ sample: UnloadedSample }> = ({ sample }) => (
  <div
    data-testid="unloaded-sample"
    className="px-2 py-1 min-h-8 rounded-xl bg-white dark:bg-dark-900 border border-slate-200 dark:border-slate-800"
  >
    <div className="text-xs font-semibold font-mono text-slate-800 dark:text-slate-200 break-words [overflow-wrap:anywhere]">{sample.name}</div>
    <div className="text-caption text-rose-800 dark:text-rose-300 break-words [overflow-wrap:anywhere]">
      <span className="font-bold">Not loaded:</span> {sample.message}
    </div>
  </div>
);
