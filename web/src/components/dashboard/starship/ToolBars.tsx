import React from 'react';
import { formatCount } from '../../../utils/chartGeometry';
import { TOOL_BAR_SECTION_WORDS } from '../../../utils/starshipDashboard';
import type { ToolBarKind, ToolBarsView } from '../../../utils/starshipDashboard';
import { ChartKeys } from '../charts/ChartKeys';
import { ChartScroller } from '../charts/ChartScroller';

/** What each bar counts, in the words of the legend, and how it is drawn: a colour, or (for the evidence models) a hatching. Every bar is outlined and prints its number. */
const KIND_WORDS: Readonly<Record<ToolBarKind, string>> = {
  proposed: 'proposed (the consensus: selected; the host: lifted)',
  kept: 'kept genes that resulted',
  supported: 'kept genes its evidence supports',
  evidence: 'evidence models and loci',
  final: 'final gene set',
};

const KIND_STYLE: Readonly<Record<ToolBarKind, React.CSSProperties>> = {
  proposed: { background: 'var(--dv-tone-3)' },
  kept: { background: 'var(--dv-bar)' },
  supported: { background: '#0f766e' },
  evidence: {},
  final: { background: 'var(--dv-ink)' },
};

const KIND_TONE: Readonly<Record<ToolBarKind, string>> = {
  proposed: 'var(--dv-tone-3)',
  kept: 'var(--dv-bar)',
  supported: '#0f766e',
  evidence: 'repeating-linear-gradient(135deg, #5eead4 0 3px, #ccfbf1 3px 6px)',
  final: 'var(--dv-ink)',
};

/**
 * Every source of a kept gene and the final gene set, one group of bars for each tool or stage, on one scale (T801, T815): the predictors; behind a dashed rule the evidence (MetaEuk,
 * miniprot, starfish, the Pfam scan), whose models and loci are hatched because none of them is ever a gene; the stages that combine them (the consensus, the host-genome models, the
 * rescue, the projection from a related species, the family-domain choice), each with the kept genes it decided; and the final gene set. The words of each part stand under its first
 * group. A tool that failed or was not asked has no bar. Every bar prints its number; the figure is one image named by every bar's words.
 */
export const ToolBars: React.FC<{ view: ToolBarsView }> = ({ view }) => {
  const said = view.groups.flatMap((group) => group.bars.map((bar) => bar.title)).join('; ');
  const keys = view.kinds.map((kind) => ({ label: KIND_WORDS[kind], tone: KIND_TONE[kind] }));
  return (
    <div>
      <ChartScroller label="Gene models by tool">
        <div
          role="img"
          aria-label={said}
          className="flex h-[170px] items-end gap-1.5 border-b border-slate-500 pt-[18px] dark:border-slate-400"
          style={{ minWidth: view.groups.length * 66 + 10 }}
        >
          {view.groups.map((group, index) => (
            <div key={group.tool} title={group.full} className={`relative flex h-full min-w-0 flex-1 basis-0 flex-col items-center ${group.sectionFirst && index > 0 ? 'ml-4 border-l border-dashed border-slate-500 pl-[11px] dark:border-slate-400' : ''}`}>
              <div className="flex w-full flex-1 items-end justify-center gap-0.5">
                {group.bars.map((bar) => {
                  const height = `${(bar.value / view.top) * 100}%`;
                  const width = { minWidth: `${formatCount(bar.value).length}ch` };
                  return (
                    // the number stands above its bar, in the card's own ground, not inside the bar's colour
                    <span key={bar.kind} className="relative flex h-full w-[42%] max-w-[22px] items-end" style={width} title={bar.title}>
                      <i className={`dv-edge block min-h-[2px] w-full rounded-t-[3px] ${bar.kind === 'evidence' ? 'dv-hatch-ev' : ''}`} style={{ height, ...KIND_STYLE[bar.kind] }} />
                      <b className="absolute left-1/2 -translate-x-1/2 font-mono text-caption font-medium not-italic leading-[1.3] text-slate-900 dark:text-slate-100" style={{ bottom: height }}>
                        {formatCount(bar.value)}
                      </b>
                    </span>
                  );
                })}
              </div>
              <span className="absolute inset-x-0 top-full mt-1 text-center text-caption leading-[1.2] text-slate-600 dark:text-slate-400">{group.label}</span>
              {group.sectionFirst && (
                // the part's words, under its first group, from its rule rightwards (the groups after it have one or two lines of label above this line);
                // the last part's words end at the figure's right edge, so they never widen it
                <span
                  className={`absolute top-full mt-[2.9rem] whitespace-nowrap text-caption font-semibold leading-[1.2] text-slate-700 dark:text-slate-300 ${
                    index === view.groups.length - 1 ? 'right-0 text-right' : index > 0 ? 'left-[11px]' : 'left-0'
                  }`}
                >
                  {TOOL_BAR_SECTION_WORDS[group.section]}
                </span>
              )}
            </div>
          ))}
        </div>
        <div className="h-[4.5rem]" aria-hidden="true" />
      </ChartScroller>
      <ChartKeys keys={keys} label="Key: gene models by tool" className="!mt-1" />
    </div>
  );
};
