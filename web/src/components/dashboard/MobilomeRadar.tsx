import React, { useLayoutEffect, useMemo, useRef, useState } from 'react';
import { Dna } from 'lucide-react';
import { ExportButton } from '../common/ExportButton';
import { useBgcData } from '../../context/BgcDataContext';
import { NO_FAMILY_HIT } from '../inspector/MobilomeDeepDive';
import { captainCount, captainLabel, captainWords } from '../../utils/captainOrientation';
import { starfishRunState } from '../../utils/toolStates';

// Dashboard mobilome panel (T78): starfish captains per captain family (`captain` on a Starship sequence, `candidate captain` on a whole genome: T634, `captainWords(report)`). It replaced the
// Starship-linked radar, since a single-genome run delimits no element; the name is kept for
// DashboardPage's import. It is drawn only when starfish gave captains (T431): a run that found none, did not ask for
// starfish, or whose report cannot say draws no chart (nothing to show), and the Dashboard's statement of the mining tools says why.

const MIN_WIDTH = 240;
const LABEL_WIDTH = 116;
const COUNT_GUTTER = 36;
const ROW_HEIGHT = 26;
const BAR_HEIGHT = 16;
const PAD_Y = 6;

/** Horizontal bar: square at the baseline, 4px rounded data end. */
function barPath(x0: number, x1: number, y: number, h: number): string {
  const r = Math.min(4, x1 - x0, h / 2);
  return `M ${x0} ${y} H ${x1 - r} A ${r} ${r} 0 0 1 ${x1} ${y + r} V ${y + h - r} A ${r} ${r} 0 0 1 ${x1 - r} ${y + h} H ${x0} Z`;
}

export const MobilomeRadar: React.FC = () => {
  const { report } = useBgcData();
  const svgRef = useRef<SVGSVGElement>(null);
  const wrapRef = useRef<HTMLDivElement>(null);
  const runState = starfishRunState(report);

  // The SVG is drawn at its container's pixel width (width = viewBox width), so its 12.33px text
  // never scales below the typography floor on narrow screens.
  const [width, setWidth] = useState(340);
  useLayoutEffect(() => {
    const el = wrapRef.current;
    if (!el) return;
    const observer = new ResizeObserver(([entry]) =>
      setWidth(Math.max(MIN_WIDTH, Math.floor(entry.contentRect.width)))
    );
    observer.observe(el);
    return () => observer.disconnect();
  }, [runState]);
  const captains = report.starfish_captains ?? [];

  const rows = useMemo(() => {
    const counts = new Map<string, number>();
    for (const captain of captains) {
      const family = captain.captain_family ?? NO_FAMILY_HIT;
      counts.set(family, (counts.get(family) ?? 0) + 1);
    }
    return [...counts.entries()].sort(
      ([a, na], [b, nb]) =>
        Number(a === NO_FAMILY_HIT) - Number(b === NO_FAMILY_HIT) || nb - na || a.localeCompare(b)
    );
  }, [captains]);

  if (runState !== 'captains') return null;

  const maxCount = Math.max(1, ...rows.map(([, n]) => n));
  const plotWidth = width - LABEL_WIDTH - COUNT_GUTTER;
  const height = rows.length * ROW_HEIGHT + PAD_Y * 2;
  const words = captainWords(report);
  const label = captainLabel(words);
  const subtitle = `${label} records in this ${words.starship ? 'sequence' : 'genome'}, by best YRsuperfams profile hit`;

  return (
    <div className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white/95 dark:bg-dark-900/80 p-5 shadow-sm dark:shadow-lg backdrop-blur-sm flex flex-col h-full">
      <div className="flex items-center justify-between mb-2">
        <div className="flex items-center gap-2">
          <Dna className="w-4 h-4 text-purple-700 dark:text-purple-300" aria-hidden="true" />
          <h3 className="text-sm font-semibold text-slate-900 dark:text-slate-100">
            {words.Plural} by family
          </h3>
        </div>
        <ExportButton
          targetRef={svgRef}
          filename="starfish_candidate_captains_by_family"
          size="sm"
          title={`starfish ${words.plural} by captain family`}
          subtitle={subtitle}
          metadata="FunSuite-BGC-NP · starfish Gene Finder"
          legend={[{ label, color: '#9333ea', badge: captains.length }]}
        />
      </div>

      <div className="flex-1 flex items-center justify-center">
        <div
          ref={wrapRef}
          role="region"
          aria-label={`${words.Plural} by family chart (scrolls sideways on a narrow screen)`}
          tabIndex={0}
          className="w-full overflow-x-auto focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:outline-none"
        >
          <svg
            ref={svgRef}
            width={width}
            height={height}
            viewBox={`0 0 ${width} ${height}`}
            className="select-none"
            role="img"
            aria-label={`${label} counts by captain family: ${rows.map(([family, n]) => `${family} ${n}`).join(', ')}`}
          >
            <line
              x1={LABEL_WIDTH}
              y1={PAD_Y - 2}
              x2={LABEL_WIDTH}
              y2={height - PAD_Y + 2}
              className="stroke-slate-400 dark:stroke-slate-600"
              strokeWidth={1}
            />
            {rows.map(([family, count], i) => {
              const y = PAD_Y + i * ROW_HEIGHT + (ROW_HEIGHT - BAR_HEIGHT) / 2;
              const x1 = LABEL_WIDTH + Math.max(2, (count / maxCount) * plotWidth);
              const isNoHit = family === NO_FAMILY_HIT;
              return (
                <g key={family}>
                  <title>{`${family}: ${captainCount(count, words)}`}</title>
                  <text
                    x={LABEL_WIDTH - 8}
                    y={y + BAR_HEIGHT / 2}
                    textAnchor="end"
                    dominantBaseline="central"
                    fontSize="12.33"
                    fontFamily="'JetBrains Mono', Menlo, monospace"
                    fontStyle={isNoHit ? 'italic' : 'normal'}
                    className="fill-slate-800 dark:fill-slate-200"
                  >
                    {family}
                  </text>
                  <path
                    d={barPath(LABEL_WIDTH, x1, y, BAR_HEIGHT)}
                    className="fill-purple-600 dark:fill-purple-400"
                  />
                  <text
                    x={x1 + 6}
                    y={y + BAR_HEIGHT / 2}
                    dominantBaseline="central"
                    fontSize="12.33"
                    fontWeight="600"
                    fontFamily="Inter, ui-sans-serif, system-ui, sans-serif"
                    className="fill-slate-700 dark:fill-slate-300"
                  >
                    {count}
                  </text>
                </g>
              );
            })}
          </svg>
        </div>
      </div>
    </div>
  );
};
