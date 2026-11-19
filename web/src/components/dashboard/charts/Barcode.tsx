import React from 'react';
import { ChartKeys } from './ChartKeys';
import { ChartScroller } from './ChartScroller';

export interface BarcodeColumn {
  readonly key: string;
  /** What the column is, with everything it encodes, in words (the figure is one image; this is its tooltip). */
  readonly words: string;
  /** The colour of the class band. */
  readonly band: string;
  /** The names of the detectors that called it. */
  readonly called: readonly string[];
  /** The share of the item's genes in the core extent, 0 to 1; `null` where no core is recorded. */
  readonly share: number | null;
}

/** The height of the core-share row in px. */
const CORE_HEIGHT = 44;

/**
 * Every cluster as a COLUMN of one chart, grouped by class (T804; the barcode of `bgc_prediction` in `docs/redesign/tools/build_sections.py`): a band that is the cluster's class, a row for each detector
 * (a column lit where the detector called the cluster, faint where it did not) and a row of bars, the share of the cluster's genes in its core extent. A column is narrower than a pointer target, so the
 * figure is one image with its numbers in its name and in each cell's tooltip, and the cluster is reachable from the table of clusters and the other charts. A cluster with no core recorded has a hairline.
 */
export const Barcode: React.FC<{
  name: string;
  columns: readonly BarcodeColumn[];
  detectors: readonly { name: string; tone: string }[];
  classKeys: readonly { label: string; tone: string }[];
}> = ({ name, columns, detectors, classKeys }) => {
  if (columns.length === 0) return null;
  const cell = 'flex min-w-[3px] flex-1 basis-0 gap-px';
  return (
    <div>
      <ChartScroller label={name}>
        <div role="img" aria-label={`${name}: ${columns.length} clusters`} className="grid min-w-[300px] grid-cols-[max-content_minmax(0,1fr)] items-center gap-x-2 gap-y-1">
          <span aria-hidden="true" className="text-caption text-slate-600 dark:text-slate-400">
            Class
          </span>
          <span aria-hidden="true" className={cell}>
            {columns.map((column) => (
              <i key={column.key} title={column.words} className="dv-edge block h-3.5 flex-1" style={{ background: column.band }} />
            ))}
          </span>
          {detectors.map((detector) => (
            <React.Fragment key={detector.name}>
              <span aria-hidden="true" className="text-caption text-slate-600 dark:text-slate-400">
                {detector.name}
              </span>
              <span aria-hidden="true" className={cell}>
                {columns.map((column) => {
                  const on = column.called.includes(detector.name);
                  return <i key={column.key} title={`${column.words}: ${detector.name} ${on ? 'called it' : 'did not'}`} className={`block h-3 flex-1 ${on ? 'dv-edge' : 'bg-slate-100 dark:bg-dark-800'}`} style={on ? { background: detector.tone } : undefined} />;
                })}
              </span>
            </React.Fragment>
          ))}
          <span aria-hidden="true" className="text-caption text-slate-600 dark:text-slate-400">
            Core genes
          </span>
          <span aria-hidden="true" className={`${cell} items-end`} style={{ height: CORE_HEIGHT }}>
            {columns.map((column) => (
              <i
                key={column.key}
                title={column.words}
                className={`block flex-1 ${column.share === null ? 'h-px bg-slate-400 dark:bg-slate-500' : 'dv-edge'}`}
                style={column.share === null ? undefined : { height: `${Math.max(4, Math.min(100, column.share * 100))}%`, background: 'var(--dv-bar)' }}
              />
            ))}
          </span>
        </div>
      </ChartScroller>
      <ChartKeys keys={[...detectors.map((detector) => ({ label: detector.name, tone: detector.tone })), { label: 'share of the genes in the core', tone: 'var(--dv-bar)' }]} label={`Key: ${name}`} />
      <ChartKeys keys={classKeys} label={`Key of the class band: ${name}`} className="!mt-1" />
    </div>
  );
};
