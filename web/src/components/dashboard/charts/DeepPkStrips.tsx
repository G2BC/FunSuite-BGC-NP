import React from 'react';
import { CompoundMark } from '../../common/CompoundMark';
import type { CompoundMarkSpec } from '../../../utils/compoundMarks';
import { shortNumber } from '../../../utils/stripScale';
import type { StripScale } from '../../../utils/stripScale';

export interface StripRowView {
  readonly key: string;
  readonly name: string;
  readonly scale: StripScale;
}

export interface StripGroupView {
  readonly category: string;
  readonly rows: readonly StripRowView[];
}

/** The height of one lane of marks, in px: a mark is ten px high and lanes are a little further apart than that. */
const LANE_PX = 13;

/**
 * Deep-PK's measured values, one strip for each endpoint with one mark for each compound (T802; the function `strip` of `docs/redesign/tools/build_sections.py`, the scale is
 * `utils/stripScale.ts`'s). The ends of a strip are the lowest and highest value printed as the service gave them (at most six characters); each mark is the compound's own colour and shape and
 * names its compound and value in its tooltip. Marks that would cover each other take a lane each. A value far outside the others (more than ten median absolute deviations from the median, with
 * five compounds or more) stands past a dashed break at its end of the strip with its number in its title, and the strip is scaled to the others; a strip whose values span more than a thousand
 * times its middle value is logarithmic and says `log` after its name. The categories are the service's own, in two columns where the panel is wide.
 */
export const DeepPkStrips: React.FC<{ groups: readonly StripGroupView[]; names: readonly string[]; marks: readonly CompoundMarkSpec[] }> = ({ groups, names, marks }) => {
  if (groups.length === 0) return null;
  const mark = (index: number, value: number, extra: string, style?: React.CSSProperties) => (
    <CompoundMark key={index} spec={marks[index]} label={`${names[index]}: ${shortNumber(value)}${extra}`} className="absolute" style={style} />
  );
  return (
    <div className="[column-gap:2.25rem] [columns:2_26rem]">
      {groups.map((group) => (
        <div key={group.category} className="mb-3 break-inside-avoid">
          <h4 className="m-0 mb-1 border-b-2 pb-0.5 text-caption font-semibold text-slate-900 dark:text-slate-100" style={{ borderColor: 'var(--dv-bar)' }}>
            {group.category}
          </h4>
          {group.rows.map((row) => {
            const left = row.scale.beyond.filter((b) => b.side === 'l');
            const right = row.scale.beyond.filter((b) => b.side === 'r');
            const said = [...row.scale.marks.map((m) => `${names[m.index]} ${m.value}`), ...row.scale.beyond.map((b) => `${names[b.index]} ${b.value}, past the end of the scale`)].join(', ');
            return (
              <div key={row.key} role="img" aria-label={`${row.name}${row.scale.log ? ' (logarithmic scale)' : ''}: ${said}`} className="grid grid-cols-[minmax(0,10.5rem)_3.5rem_minmax(0,1fr)_3.5rem] items-center gap-x-2 py-[3px] text-xs max-[699px]:grid-cols-[minmax(0,7rem)_3rem_minmax(0,1fr)_3rem]">
                <span className="min-w-0 text-slate-900 [overflow-wrap:anywhere] dark:text-slate-100">
                  {row.name}
                  {row.scale.log && <b className="ml-1.5 rounded border border-slate-500 px-1 text-caption font-semibold text-slate-700 dark:border-slate-400 dark:text-slate-300">log</b>}
                </span>
                <span aria-hidden="true" className="text-right font-mono text-caption text-slate-900 dark:text-slate-100">
                  {shortNumber(row.scale.low)}
                </span>
                <span aria-hidden="true" className="flex min-w-0 items-center gap-1">
                  {left.length > 0 && (
                    <span className="relative flex h-3 flex-none items-center gap-0.5 border-r-2 border-dashed border-slate-500 pr-1 dark:border-slate-400" style={{ width: left.length * 12 + 6 }}>
                      {left.map((b, i) => mark(b.index, b.value, ', past the end of the scale', { left: i * 12 }))}
                    </span>
                  )}
                  <span className="relative block min-w-0 flex-1" style={{ height: row.scale.lanes * LANE_PX }}>
                    <i className="absolute inset-x-0 top-[5px] block h-0.5 bg-slate-300 dark:bg-slate-600" />
                    {row.scale.marks.map((m) => mark(m.index, m.value, '', { left: `${m.left}%`, top: m.lane * LANE_PX, transform: 'translateX(-50%)' }))}
                  </span>
                  {right.length > 0 && (
                    <span className="relative flex h-3 flex-none items-center gap-0.5 border-l-2 border-dashed border-slate-500 pl-1 dark:border-slate-400" style={{ width: right.length * 12 + 6 }}>
                      {right.map((b, i) => mark(b.index, b.value, ', past the end of the scale', { left: i * 12 + 6 }))}
                    </span>
                  )}
                </span>
                <span aria-hidden="true" className="font-mono text-caption text-slate-900 dark:text-slate-100">
                  {shortNumber(row.scale.high)}
                </span>
              </div>
            );
          })}
        </div>
      ))}
    </div>
  );
};
