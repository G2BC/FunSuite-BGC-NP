import React from 'react';
import { formatCount } from '../../../utils/chartGeometry';
import type { ToolBarKind, ToolBarsView } from '../../../utils/starshipDashboard';
import { ChartKeys } from '../charts/ChartKeys';
import { ChartScroller } from '../charts/ChartScroller';

/** What each bar counts, in the words of the legend, and how it is drawn: a colour, or (for the evidence models) a hatching. Every bar is outlined and prints its number. */
const KIND_WORDS: Readonly<Record<ToolBarKind, string>> = {
  proposed: 'proposed (the consensus: selected; the host: lifted)',
  kept: 'kept genes that resulted',
  supported: 'kept genes its evidence supports',
  evidence: 'evidence models',
};

const KIND_STYLE: Readonly<Record<ToolBarKind, React.CSSProperties>> = {
  proposed: { background: 'var(--dv-tone-3)' },
  kept: { background: 'var(--dv-bar)' },
  supported: { background: '#0f766e' },
  evidence: {},
};

const KIND_TONE: Readonly<Record<ToolBarKind, string>> = {
  proposed: 'var(--dv-tone-3)',
  kept: 'var(--dv-bar)',
  supported: '#0f766e',
  evidence: 'repeating-linear-gradient(135deg, #5eead4 0 3px, #ccfbf1 3px 6px)',
};

/**
 * The gene models each tool of Gene Prediction's strategy proposed and the kept genes that resulted from it, one group of bars for each tool, on one scale (T801; the function `tool_bars` of
 * `docs/redesign/tools/build_sections.py`): the predictors, the consensus, the projection from a related species, the host-genome models; behind a dashed rule the two protein-evidence tools,
 * whose models are hatched because none of them is ever a gene. A tool that failed or was not asked has no bar. Every bar prints its number; the figure is one image named by every bar's words.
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
          {view.groups.map((group) => (
            <div key={group.tool} title={group.full} className={`relative flex h-full min-w-0 flex-1 basis-0 flex-col items-center ${group.evidenceFirst ? 'ml-4 border-l border-dashed border-slate-500 pl-[11px] dark:border-slate-400' : ''}`}>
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
            </div>
          ))}
        </div>
        <div className="h-9" aria-hidden="true" />
      </ChartScroller>
      <ChartKeys keys={keys} label="Key: gene models by tool" className="!mt-1" />
    </div>
  );
};
