import React from 'react';
import { formatCount } from '../../../utils/chartGeometry';
import { familyIdTone } from '../../../utils/dashboardSections';
import { ChartKeys } from './ChartKeys';
import { PartsBar, Parts, sumParts } from './PartsBar';

export interface FamilyRow {
  readonly key: string;
  /** The family's id (`IPR000001`, `PF00172`, `GH5`): drawn in a chip in the colour of its database. A group with no id (a class, a type) has none. */
  readonly id?: string | null;
  /** What the family is, in the words of its database. */
  readonly description: React.ReactNode;
  /** The genes by part. The first key of `tones` is the part the number at the end counts (the cluster); the others are the rest of the element. */
  readonly parts: Parts;
  /** Stands in place of the bar where the family has no gene to count. */
  readonly note?: React.ReactNode;
}

/**
 * Families (or classes, types) as rows: the id in a chip, the description, and the genes as a bar split by `tones`, with the number of the first part at the end and "of N" when the other
 * parts add genes. A family with nothing to count prints its note in place of the bar, so a row is never an empty line. The legend names the parts and their totals unless `legend` is false.
 */
export const FamilyRows: React.FC<{
  name: string;
  rows: readonly FamilyRow[];
  tones: Readonly<Record<string, string>>;
  words: Readonly<Record<string, string>>;
  legend?: boolean;
}> = ({ name, rows, tones, words, legend = true }) => {
  if (rows.length === 0) return null;
  const top = Math.max(1, ...rows.map((row) => sumParts(row.parts)));
  const here = Object.keys(tones)[0];
  const keys = Object.keys(tones)
    .map((k) => ({ label: words[k] ?? k, tone: tones[k], count: rows.reduce((sum, row) => sum + (row.parts[k] ?? 0), 0) }))
    .filter((key) => key.count > 0);
  return (
    <div>
      <div role="group" aria-label={name} className="grid gap-[7px]">
        {rows.map((row) => {
          const total = sumParts(row.parts);
          const own = row.parts[here] ?? 0;
          return (
            <div key={row.key} className="grid grid-cols-[minmax(0,1fr)_28%_56px] items-center gap-2.5 text-xs max-[699px]:grid-cols-[minmax(0,1fr)_20%_50px]">
              <span className={`grid min-w-0 items-baseline gap-x-2 gap-y-0.5 ${row.id ? 'grid-cols-[max-content_minmax(0,1fr)]' : 'grid-cols-[minmax(0,1fr)]'}`}>
                {row.id && (
                  <span className="dv-id inline-block whitespace-nowrap rounded px-1.5 font-mono text-caption font-semibold leading-[19px]" style={{ '--c': familyIdTone(row.id) } as React.CSSProperties}>
                    {row.id}
                  </span>
                )}
                <span className="min-w-0 font-medium [overflow-wrap:anywhere] text-slate-900 dark:text-slate-100">{row.description}</span>
              </span>
              {total > 0 ? (
                <>
                  <PartsBar parts={row.parts} tones={tones} words={words} top={top} heightClass="h-3" />
                  <span className="whitespace-nowrap text-right">
                    <b className="font-semibold">{formatCount(own)}</b>
                    {total > own && <span className="ml-1 text-caption text-slate-600 dark:text-slate-400">of {formatCount(total)}</span>}
                  </span>
                </>
              ) : (
                <span className="col-span-2 text-caption text-slate-600 dark:text-slate-400">{row.note}</span>
              )}
            </div>
          );
        })}
      </div>
      {legend && <ChartKeys keys={keys} label={`Key: ${name}`} />}
    </div>
  );
};
