import React from 'react';
import { CompoundMark } from '../../common/CompoundMark';
import { HEAT_CLASS, heatStep } from '../../../utils/chartGeometry';
import type { CompoundMarkSpec } from '../../../utils/compoundMarks';
import { ChartScroller } from './ChartScroller';

export interface FingerprintCellView {
  /** 0 to 100, the percentile: the cell is shaded by it with the heat steps of the page. */
  readonly shade: number | null;
  /** The number or glyph the cell prints. */
  readonly text: string;
  /** A call of Deep-PK: `toxic`, `safe`, `positive`, `negative` or `other`; `null` for a percentile. */
  readonly call: string | null;
  readonly title: string;
}

export interface FingerprintGroup {
  readonly group: string;
  readonly columns: readonly { key: string; label: string }[];
}

export interface FingerprintRow {
  readonly key: string;
  readonly name: string;
  readonly mark: CompoundMarkSpec;
  readonly cells: Readonly<Record<string, FingerprintCellView | null>>;
}

/** The look of a call: a fill and its text colour in each theme, and a glyph (a toxic call is `!`, a positive one `●`: the colour is never the only way to tell). */
const CALL_CLASS: Readonly<Record<string, string>> = {
  toxic: 'bg-red-700 text-white dark:bg-red-400 dark:text-slate-950',
  safe: 'bg-emerald-100 text-slate-900 dark:bg-emerald-900 dark:text-slate-100',
  positive: 'bg-blue-700 text-white dark:bg-blue-400 dark:text-slate-950',
  negative: 'bg-slate-100 text-slate-900 dark:bg-dark-800 dark:text-slate-100',
  other: 'bg-slate-200 text-slate-900 dark:bg-slate-700 dark:text-slate-100',
};

/**
 * Endpoints as columns grouped by category and one row for each compound (T802; the function `fingerprint` of `docs/redesign/tools/build_sections.py`): ADMET-AI's percentile among approved drugs,
 * or Deep-PK's call, in each cell. The column names stand upright to keep the table narrow, each category has a name over its columns, and the table scrolls inside its own labelled region
 * where the panel is narrower than it. A cell with no answer is left blank, never a 0.
 */
export const Fingerprint: React.FC<{ caption: string; groups: readonly FingerprintGroup[]; rows: readonly FingerprintRow[]; narrow?: boolean }> = ({ caption, groups, rows, narrow = false }) => {
  const shown = groups.filter((group) => group.columns.length > 0);
  if (shown.length === 0 || rows.length === 0) return null;
  const cell = narrow ? 18 : 22;
  /** A category with few endpoints is narrower than its own name: it gets one blank column as wide as the name needs, so every name is whole and none touches the next. */
  const pad = new Map(shown.map((group) => [group.group, Math.max(0, Math.round(group.group.length * 7 + 12) - (group.columns.length * (cell + 3) + 4))] as const));
  const head = Math.min(250, Math.max(...shown.flatMap((group) => group.columns.map((column) => column.label.length))) * 7 + 10);
  return (
    <ChartScroller label={caption}>
      <table className="border-separate border-spacing-px text-xs" style={{ minWidth: 150 + shown.reduce((sum, group) => sum + group.columns.length * (cell + 1) + (pad.get(group.group) ?? 0) + 6, 0) }}>
        <caption className="sr-only">{caption}</caption>
        <thead>
          <tr>
            <td />
            {shown.map((group) => (
              <th key={group.group} scope="colgroup" colSpan={group.columns.length + ((pad.get(group.group) ?? 0) > 0 ? 1 : 0)} className="border-b-2 px-0.5 pb-0.5 text-left text-caption font-semibold text-slate-900 dark:text-slate-100" style={{ borderColor: 'var(--dv-bar)' }}>
                {group.group}
              </th>
            ))}
          </tr>
          <tr>
            <td />
            {shown.flatMap((group) => [
              ...group.columns.map((column) => (
                <th key={`${group.group}:${column.key}`} scope="col" title={column.label} className="p-0 align-bottom font-normal text-slate-900 dark:text-slate-100" style={{ height: head, width: cell }}>
                  <span className="dv-upright mx-auto block whitespace-nowrap text-caption" style={{ width: 16 }}>
                    {column.label}
                  </span>
                </th>
              )),
              ...((pad.get(group.group) ?? 0) > 0 ? [<td key={`${group.group}:pad`} aria-hidden="true" style={{ width: pad.get(group.group) }} />] : []),
            ])}
          </tr>
        </thead>
        <tbody>
          {rows.map((row) => (
            <tr key={row.key}>
              <th scope="row" title={row.name} className="max-w-[10rem] whitespace-nowrap pr-2 text-left font-normal text-slate-900 dark:text-slate-100">
                <span className="inline-flex max-w-full items-center gap-1.5">
                  <CompoundMark spec={row.mark} />
                  <span className="overflow-hidden text-ellipsis">{row.name}</span>
                </span>
              </th>
              {shown.flatMap((group) => [
                ...group.columns.map((column) => {
                  const value = row.cells[column.key];
                  if (value === null || value === undefined) return <td key={`${group.group}:${column.key}`} className="h-[22px] p-0" style={{ width: cell }} />;
                  const cls = value.call !== null ? CALL_CLASS[value.call] ?? CALL_CLASS.other : value.shade === null ? '' : HEAT_CLASS[heatStep(value.shade / 100)];
                  return (
                    <td key={`${group.group}:${column.key}`} title={value.title} className={`dv-edge h-[22px] rounded-[3px] p-0 text-center font-mono text-caption font-medium ${cls}`} style={{ width: cell }}>
                      {value.text}
                    </td>
                  );
                }),
                ...((pad.get(group.group) ?? 0) > 0 ? [<td key={`${group.group}:pad`} aria-hidden="true" className="p-0" />] : []),
              ])}
            </tr>
          ))}
        </tbody>
      </table>
    </ChartScroller>
  );
};

/** The key under a table of Deep-PK's calls: what each glyph and fill says. */
export const CallKeys: React.FC = () => (
  <ul aria-label="Key: Deep-PK's calls" className="mb-0 mt-2 flex list-none flex-wrap gap-x-3.5 gap-y-0.5 p-0 text-caption text-slate-600 dark:text-slate-400">
    {(
      [
        ['toxic', 'Toxic (!)'],
        ['safe', 'Safe'],
        ['positive', 'Inhibitor, substrate, absorbed, bioavailable or penetrable (●)'],
        ['negative', 'Not'],
      ] as const
    ).map(([call, words]) => (
      <li key={call} className="inline-flex items-center gap-1.5">
        <i aria-hidden="true" className={`dv-edge inline-block h-2.5 w-2.5 rounded-sm ${CALL_CLASS[call]}`} />
        {words}
      </li>
    ))}
  </ul>
);
