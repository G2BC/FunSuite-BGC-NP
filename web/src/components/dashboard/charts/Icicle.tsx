import React from 'react';
import { formatCount, icicleBusiest, icicleColumns } from '../../../utils/chartGeometry';
import { tally } from '../../../utils/dashboardTallies';

/** How much of the tone each level holds over the card: the first level is the tone itself (paper text on it), the deeper ones are lighter (ink text). */
const LEVEL_MIX = [100, 45, 30, 20, 12] as const;

/**
 * A hierarchy as columns, one for each level (NP-Classifier's pathway, superclass, class; ClassyFire's): a block is as tall as the number of items under it and stands level with its
 * parent. `paths` is one list of names, from the top down, for each item. Each block prints its name and its count; the figure's name lists every path with its count. A path that stops
 * above a level leaves a gap there, so no block is drawn under a parent it does not belong to.
 */
export const Icicle: React.FC<{ name: string; paths: readonly (readonly (string | null | undefined)[])[]; tone: string }> = ({ name, paths, tone }) => {
  const columns = icicleColumns(paths);
  if (columns.length === 0) return null;
  const said = tally(
    paths
      .map((path) => {
        const names: string[] = [];
        for (const part of path) {
          if (part === null || part === undefined || String(part).trim() === '') break;
          names.push(String(part));
        }
        return names.join(' > ');
      })
      .filter((line) => line !== ''),
  )
    .map(([line, n]) => `${line}: ${formatCount(n)}`)
    .join('; ');
  return (
    <div role="img" aria-label={`${name}: ${said}`} className="flex gap-[3px]" style={{ height: Math.max(112, icicleBusiest(columns) * 42) }}>
      {columns.map((blocks, level) => (
        <div key={level} className="flex min-w-0 flex-1 flex-col gap-[3px]">
          {blocks.map((block, i) =>
            block.path.length === 0 ? (
              <div key={i} aria-hidden="true" style={{ flex: `${block.weight} 0 0` }} />
            ) : (
              <div
                key={i}
                title={`${block.path.join(' > ')}: ${formatCount(block.weight)}`}
                className={`dv-ic dv-edge flex min-h-0 items-start justify-between gap-1.5 overflow-hidden rounded px-2 py-1 text-caption font-medium ${level === 0 ? 'dv-ic-0' : ''}`}
                style={{ flex: `${block.weight} 0 0`, '--tone': tone, '--mix': `${LEVEL_MIX[Math.min(level, LEVEL_MIX.length - 1)]}%` } as React.CSSProperties}
              >
                <span className="[overflow-wrap:anywhere]">{block.path[block.path.length - 1]}</span>
                <b className="font-semibold">{formatCount(block.weight)}</b>
              </div>
            ),
          )}
        </div>
      ))}
    </div>
  );
};
