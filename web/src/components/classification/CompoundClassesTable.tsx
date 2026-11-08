import React from 'react';
import { BENCHMARK_HEADING, type ClassRowView, type ClassificationTableView } from '../../utils/curatedClassification';
import { STEREO_FREE_CLASS_TEXT } from '../../utils/classyfireMatch';
import { StructureScopeChip } from '../common/StructureScopeChip';

/** The basis chip of a curated table: the producer's claim, in two words. */
const BASIS_WORDS: Record<string, string> = { curated: 'Curated compounds', curated_analogue: 'Curated analogue compounds' };

/**
 * A class cell: the hierarchy the tool answered, level by level; a dash (and its words for a screen reader) where the tool gave this compound no label. `stereoFree` is the
 * title of the dagger a class of the compound without stereochemistry carries (the one sentence and, when the record holds them, the InChIKey asked and the entity answered).
 */
const ClassCell: React.FC<{ levels: string[]; stereoFree?: string | null }> = ({ levels, stereoFree = null }) =>
  levels.length === 0 ? (
    <span className="text-slate-600 dark:text-slate-400">
      <span aria-hidden="true">&mdash;</span>
      <span className="sr-only">no label</span>
    </span>
  ) : (
    <span className="break-words">
      {levels.join(' / ')}
      {stereoFree !== null && (
        <sup title={stereoFree} className="ml-0.5 font-bold text-amber-800 dark:text-amber-300">
          †<span className="sr-only">: {stereoFree}</span>
        </sup>
      )}
    </span>
  );

const Row: React.FC<{ row: ClassRowView; showCurated: boolean }> = ({ row, showCurated }) => (
  <tr className="align-top">
    <th scope="row" title={row.origin ?? undefined} className="min-w-[8rem] py-1.5 pr-3 text-left font-semibold text-slate-900 dark:text-slate-100 break-words">
      {row.name}
    </th>
    <td className="py-1.5 pr-3 text-slate-800 dark:text-slate-200">
      <ClassCell levels={row.npclassifier} />
    </td>
    <td className="py-1.5 pr-3 text-slate-800 dark:text-slate-200">
      <ClassCell levels={row.classyfire} stereoFree={row.stereoFree === null ? null : [STEREO_FREE_CLASS_TEXT, row.stereoFree.keys].filter(Boolean).join('. ')} />
    </td>
    {showCurated && (
      <td className="py-1.5 text-slate-800 dark:text-slate-200 [overflow-wrap:anywhere]">{row.curatedClasses.length > 0 ? row.curatedClasses.join('; ') : <ClassCell levels={[]} />}</td>
    )}
  </tr>
);

/**
 * The classes of the compounds of a BGC's structure of record (T770, the user's review of 2026-11-08): one table, one row for each compound (the curated compounds, or the
 * cluster's predicted structure), NP-Classifier's pathway / superclass / class and ClassyFire's superclass / class / subclass in a column each. Data first (decision 73):
 * no sentence repeats the table; a class that ClassyFire gave for the compound without stereochemistry carries a dagger and its one footnote only where it applies; a tool
 * that FAILED for a compound is one line under the table; the superseded prediction's classes sit in a disclosure as a benchmark. `utils/curatedClassification.ts`
 * (`classificationTableView`) is the one reader of the record; nothing is drawn without a view.
 */
export const CompoundClassesTable: React.FC<{ view: ClassificationTableView | null }> = ({ view }) => {
  if (!view || view.rows.length === 0) return null;
  const failures = view.rows.flatMap((row) => row.failures.map((f) => ({ row, ...f })));
  return (
    <section
      aria-labelledby="compound-classes-heading"
      data-testid="compound-classes"
      className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white/95 dark:bg-dark-900/90 p-5 shadow-sm space-y-3"
    >
      <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
        <h4 id="compound-classes-heading" className="text-sm font-bold text-slate-800 dark:text-slate-100">
          Chemical classes
        </h4>
        {view.basis !== 'predicted' && (
          <span className="inline-flex items-center rounded-xl border border-slate-500 dark:border-slate-400 bg-slate-50 dark:bg-dark-800 px-2 py-0.5 text-caption font-semibold text-slate-800 dark:text-slate-200">
            {BASIS_WORDS[view.basis]}
          </span>
        )}
        <StructureScopeChip view={view.scope} />
      </div>
      <div
        role="region"
        aria-label="Chemical classes of the compounds"
        tabIndex={0}
        className="overflow-x-auto rounded-lg border border-slate-200 dark:border-slate-800 px-3 py-1 focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:outline-none"
      >
        <table className="w-full min-w-[18rem] text-left text-xs border-collapse">
          <caption className="sr-only">NP-Classifier and ClassyFire classes of each compound</caption>
          <thead>
            <tr className="text-slate-600 dark:text-slate-400 uppercase tracking-wider border-b border-slate-200 dark:border-slate-800">
              <th scope="col" className="py-1.5 pr-3 font-semibold">Compound</th>
              <th scope="col" className="py-1.5 pr-3 font-semibold">NP-Classifier</th>
              <th scope="col" className="py-1.5 pr-3 font-semibold">ClassyFire</th>
              {view.hasCuratedClasses && <th scope="col" className="py-1.5 font-semibold">MIBiG class</th>}
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100 dark:divide-slate-800/60">
            {view.rows.map((row) => (
              <Row key={row.key} row={row} showCurated={view.hasCuratedClasses} />
            ))}
          </tbody>
        </table>
      </div>
      {view.anyStereoFree && (
        <p data-testid="classyfire-stereo-free-note" className="text-caption text-amber-900 dark:text-amber-200 [overflow-wrap:anywhere]">
          <span aria-hidden="true">†</span> {STEREO_FREE_CLASS_TEXT}
        </p>
      )}
      {failures.length > 0 && (
        <ul data-testid="compound-class-failures" className="space-y-1 text-caption text-slate-800 dark:text-slate-200">
          {failures.map((f) => (
            <li key={`${f.row.key}/${f.tool}`} className="[overflow-wrap:anywhere]">
              <span className="font-semibold">{f.row.name}</span>: {f.tool} failed. {f.why}
            </li>
          ))}
        </ul>
      )}
      {view.benchmark && (
        <details data-testid="curated-benchmark" className="text-xs">
          <summary className="cursor-pointer rounded font-semibold text-slate-800 dark:text-slate-200 focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:outline-none">{BENCHMARK_HEADING}</summary>
          <div className="mt-2 space-y-1 pl-4">
            <StructureScopeChip view={view.benchmark.scope} />
            <p className="[overflow-wrap:anywhere]">{view.benchmark.note}</p>
            <p className="[overflow-wrap:anywhere]">NP-Classifier on the predicted structure: {view.benchmark.labels ?? view.benchmark.why ?? 'no answer recorded'}.</p>
          </div>
        </details>
      )}
    </section>
  );
};
