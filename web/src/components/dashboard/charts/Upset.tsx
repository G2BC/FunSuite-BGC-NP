import React from 'react';
import { formatCount } from '../../../utils/chartGeometry';
import { ChartScroller } from './ChartScroller';

export interface UpsetCombo {
  readonly key: string;
  /** The names that join in this combination. */
  readonly members: readonly string[];
  readonly count: number;
}

/** The height of the tallest bar in px, the room above it for its number and the size of a mark of the matrix. */
const BAR_AREA = 92;

/**
 * An UpSet plot (T804; the function `upset` of `docs/redesign/tools/build_visual.py`): the clusters counted by the combination of detectors that called them. A bar for each combination, the commonest first,
 * its number above it; under the bars a matrix with a row for each detector (with the number of clusters it took part in) and a mark for each combination: a filled circle where the detector is in it, a ring
 * where it is not, so the join never rests on a colour. The whole figure is ONE image whose name lists every combination and its number; it scrolls inside its own region where the panel is narrower.
 */
export const Upset: React.FC<{ name: string; combos: readonly UpsetCombo[]; members: readonly { name: string; count: number }[] }> = ({ name, combos, members }) => {
  if (combos.length === 0 || members.length === 0) return null;
  const top = Math.max(...combos.map((combo) => combo.count));
  const said = combos.map((combo) => `${combo.members.join(' + ')}: ${formatCount(combo.count)}`).join('; ');
  const columns = `max-content repeat(${combos.length}, minmax(22px, 1fr))`;
  return (
    <ChartScroller label={name}>
      <div role="img" aria-label={`${name}. ${said}`} className="grid items-center gap-x-1 gap-y-1.5 pr-1" style={{ gridTemplateColumns: columns }}>
        <span aria-hidden="true" />
        {combos.map((combo) => (
          <span key={combo.key} aria-hidden="true" className="flex flex-col items-center justify-end" style={{ height: BAR_AREA }} title={`${combo.members.join(' + ')}: ${formatCount(combo.count)}`}>
            <b className="font-mono text-caption font-semibold leading-tight text-slate-900 dark:text-slate-100">{formatCount(combo.count)}</b>
            <i className="dv-edge mt-0.5 block w-[70%] min-w-[6px] max-w-[22px] rounded-t-[3px]" style={{ height: `${Math.max(3, (combo.count / top) * (BAR_AREA - 18))}px`, background: 'var(--dv-bar)' }} />
          </span>
        ))}
        {members.map((member) => (
          <React.Fragment key={member.name}>
            <span aria-hidden="true" className="flex items-baseline gap-2 pr-2 text-xs text-slate-900 dark:text-slate-100">
              <span>{member.name}</span>
              <b className="ml-auto font-mono text-caption font-semibold">{formatCount(member.count)}</b>
            </span>
            {combos.map((combo) => {
              const joined = combo.members.includes(member.name);
              return (
                <span key={combo.key} aria-hidden="true" className="flex justify-center">
                  <i
                    className={`block h-2.5 w-2.5 rounded-full ${joined ? 'bg-slate-900 dark:bg-slate-100' : 'border border-slate-500 dark:border-slate-400'}`}
                    title={`${combo.members.join(' + ')}: ${member.name} ${joined ? 'called it' : 'did not'}`}
                  />
                </span>
              );
            })}
          </React.Fragment>
        ))}
      </div>
    </ChartScroller>
  );
};
