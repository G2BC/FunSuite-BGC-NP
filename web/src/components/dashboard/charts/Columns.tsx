import React from 'react';
import { formatCount, partsWords } from '../../../utils/chartGeometry';
import { ChartKey, ChartKeys } from './ChartKeys';
import { Parts, sumParts } from './PartsBar';

export interface ColumnItem {
  readonly key: string;
  /** The item's name, in plain text: it is the column's accessible name and tooltip. */
  readonly title: string;
  readonly parts: Parts;
  /** Where the column goes: a column that names an item (a cluster) is a link to it. */
  readonly href?: string;
  /** A band of one colour under the column (for example the class of the cluster), told by `bandKeys`. */
  readonly band?: string;
}

/**
 * Stacked columns on ONE scale, one for each item (every cluster, side by side): the height of a column is its total, its segments the parts. A column with an address is a link named by its
 * numbers, so the chart is both a picture and a way to open the item; its band is the item's category and the legend names it. At 80 columns a column is narrower than the 24 px target
 * of a pointer, which is why the item is also reachable from the cluster picker and the cluster table. A column whose parts are all 0 is not drawn.
 */
export const Columns: React.FC<{
  name: string;
  items: readonly ColumnItem[];
  tones: Readonly<Record<string, string>>;
  words: Readonly<Record<string, string>>;
  bandKeys?: readonly ChartKey[];
}> = ({ name, items, tones, words, bandKeys = [] }) => {
  const kept = items.filter((item) => sumParts(item.parts) > 0);
  if (kept.length === 0) return null;
  const top = Math.max(...kept.map((item) => sumParts(item.parts)));
  const keys = Object.keys(tones)
    .map((k) => ({ label: words[k] ?? k, tone: tones[k], count: kept.reduce((sum, item) => sum + (item.parts[k] ?? 0), 0) }))
    .filter((key) => key.count > 0);
  return (
    <div>
      <div role="group" aria-label={name} className="flex h-[150px] items-stretch gap-0.5">
        {kept.map((item) => {
          const present = Object.keys(tones).filter((k) => (item.parts[k] ?? 0) > 0);
          const said = `${item.title}: ${partsWords(present.map((k) => ({ label: words[k] ?? k, count: item.parts[k] })))}`;
          const inner = (
            <>
              <span className="flex min-h-0 flex-1 flex-col-reverse">
                {present.map((k) => (
                  <i key={k} className="dv-edge block flex-none" style={{ height: `${(item.parts[k] / top) * 100}%`, background: tones[k] }} title={`${words[k] ?? k}: ${formatCount(item.parts[k])}`} />
                ))}
              </span>
              {item.band !== undefined && <b className="dv-edge mt-0.5 block h-1 flex-none" style={{ background: item.band }} />}
            </>
          );
          return item.href !== undefined ? (
            <a key={item.key} href={item.href} title={said} aria-label={said} className="flex min-w-0 flex-1 basis-0 flex-col no-underline hover:bg-slate-100 dark:hover:bg-slate-800">
              {inner}
            </a>
          ) : (
            <span key={item.key} role="img" title={said} aria-label={said} className="flex min-w-0 flex-1 basis-0 flex-col">
              {inner}
            </span>
          );
        })}
      </div>
      <ChartKeys keys={keys} label={`Key: ${name}`} />
      <ChartKeys keys={bandKeys} label={`Key of the band: ${name}`} className="!mt-1" />
    </div>
  );
};
