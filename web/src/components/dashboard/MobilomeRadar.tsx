import React, { useLayoutEffect, useMemo, useRef, useState } from 'react';
import { Dna } from 'lucide-react';
import { ExportButton } from '../common/ExportButton';
import { useBgcData } from '../../context/BgcDataContext';
import {
  CAPTAIN_LABEL,
  ElementNotComputed,
  NO_FAMILY_HIT,
  STARFISH_RUN_STATE_TEXT,
  starfishRunState,
} from '../inspector/MobilomeDeepDive';

// Dashboard mobilome panel (T78): starfish candidate captains per captain family. It replaced the
// Starship-linked radar, since a single-genome run delimits no element; the name is kept for
// DashboardPage's import.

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

  const maxCount = Math.max(1, ...rows.map(([, n]) => n));
  const plotWidth = width - LABEL_WIDTH - COUNT_GUTTER;
  const height = rows.length * ROW_HEIGHT + PAD_Y * 2;
  const subtitle = `${CAPTAIN_LABEL} records in this genome, by best YRsuperfams profile hit`;

  return (
    <div className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white/95 dark:bg-dark-900/80 p-5 shadow-sm dark:shadow-lg backdrop-blur-xs flex flex-col h-full">
      <div className="flex items-center justify-between mb-2">
        <div className="flex items-center gap-2">
          <Dna className="w-4 h-4 text-purple-700 dark:text-purple-300" aria-hidden="true" />
          <h3 className="text-sm font-semibold text-slate-900 dark:text-slate-100">
            Candidate captains by family
          </h3>
        </div>
        {runState === 'captains' && (
          <ExportButton
            targetRef={svgRef}
            filename="starfish_candidate_captains_by_family"
            size="sm"
            title="starfish candidate captains by captain family"
            subtitle={subtitle}
            metadata="FunSuite-BGC-NP · starfish Gene Finder"
            legend={[{ label: CAPTAIN_LABEL, color: '#9333ea', badge: captains.length }]}
          />
        )}
      </div>
      <p className="text-xs text-slate-600 dark:text-slate-400 mb-3">
        {runState === 'captains' ? `${captains.length} ${subtitle}.` : `${subtitle}.`}
      </p>

      <div className="flex-1 flex items-center justify-center">
        {runState !== 'captains' ? (
          <p className="text-center p-6 text-xs text-slate-600 dark:text-slate-400">
            {STARFISH_RUN_STATE_TEXT[runState]}
          </p>
        ) : (
          <div
            ref={wrapRef}
            role="region"
            aria-label="Candidate captains by family chart (scrolls sideways on a narrow screen)"
            tabIndex={0}
            className="w-full overflow-x-auto focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:outline-hidden"
          >
            <svg
              ref={svgRef}
              width={width}
              height={height}
              viewBox={`0 0 ${width} ${height}`}
              className="select-none"
              role="img"
              aria-label={`${CAPTAIN_LABEL} counts by captain family: ${rows.map(([family, n]) => `${family} ${n}`).join(', ')}`}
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
                    <title>{`${family}: ${count} candidate captain${count === 1 ? '' : 's'}`}</title>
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
        )}
      </div>

      <div className="mt-3">
        <ElementNotComputed compact what="Starship elements and the BGCs inside them" />
      </div>
    </div>
  );
};
