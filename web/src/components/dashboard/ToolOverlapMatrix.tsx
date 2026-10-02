import React, { useRef } from 'react';
import { TOOL_COLORS, formatToolDisplayName } from '../../utils/colorScales';
import { ExportButton } from '../common/ExportButton';
import { useBgcData } from '../../context/BgcDataContext';
import { ToolRunsList } from '../common/ToolRunsList';
import { hasToolRuns, toolRunRows } from '../../utils/toolRuns';

export const ToolOverlapMatrix: React.FC = () => {
  const { report } = useBgcData();
  const svgRef = useRef<SVGSVGElement>(null);

  const bgcs = report.bgcs || [];

  // Actual pipeline tools detected in sample or across consolidated results
  const standardTools = [
    'antiSMASH',
    'CoreFinder',
    'f-BGM',
    'FunBGCeX',
    'SMIPS',
    'CASSIS',
    'ICSBGC',
    'starfish',
  ];

  // Map tool variants to canonical display
  const canonicalToolName = (raw: string) => {
    return formatToolDisplayName(raw);
  };

  // Calculate per-tool detection count
  const toolCounts: Record<string, number> = {};
  for (const b of bgcs) {
    const tools = new Set((b.tool_predictions || []).map((t) => canonicalToolName(t.tool_name)));
    tools.forEach((t) => {
      toolCounts[t] = (toolCounts[t] || 0) + 1;
    });
  }

  // Active tools (with >= 1 prediction, or top standard tools)
  const activeTools = standardTools.filter((t) => (toolCounts[t] || 0) > 0);
  const displayTools = activeTools.length > 0 ? activeTools : standardTools.slice(0, 5);

  // Group BGCs by tool combination set
  const comboCounts: Record<string, { tools: string[]; count: number }> = {};
  for (const b of bgcs) {
    const tools = Array.from(
      new Set((b.tool_predictions || []).map((t) => canonicalToolName(t.tool_name)))
    ).sort();
    if (tools.length === 0) continue;
    const key = tools.join('__');
    if (!comboCounts[key]) {
      comboCounts[key] = { tools, count: 0 };
    }
    comboCounts[key].count += 1;
  }

  const topCombos = Object.values(comboCounts)
    .sort((a, b) => b.count - a.count)
    .slice(0, 12);

  if (topCombos.length === 0) {
    return (
      <div className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white/95 dark:bg-dark-900/80 p-5 shadow-sm dark:shadow-lg backdrop-blur-sm flex flex-col items-center justify-center min-h-[220px] text-center">
        <h3 className="text-sm font-semibold text-slate-900 dark:text-slate-100 mb-1">
          Multi-Tool Consensus Overlap Matrix
        </h3>
        <p className="text-xs text-slate-500 dark:text-slate-400">
          No multi-tool prediction overlaps detected in the active dataset.
        </p>
      </div>
    );
  }

  const maxComboCount = Math.max(1, ...topCombos.map((c) => c.count));

  // Layout geometry
  const leftMargin = 140;
  const topMargin = 95;
  const colWidth = 38;
  const rowHeight = 24;
  const maxBarHeight = 65;

  const width = Math.max(500, leftMargin + topCombos.length * colWidth + 25);
  const height = topMargin + displayTools.length * rowHeight + 35;

  const exportLegend = displayTools.map((t) => ({
    label: t,
    color: TOOL_COLORS[t] || '#06b6d4',
    badge: toolCounts[t] || 0,
  }));

  return (
    <div className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white/95 dark:bg-dark-900/80 p-5 shadow-sm dark:shadow-lg backdrop-blur-sm flex flex-col h-full">
      <div className="flex items-center justify-between mb-3">
        <div>
          <h3 className="text-sm font-semibold text-slate-900 dark:text-slate-100">
            Multi-Tool Consensus Overlap Matrix
          </h3>
          <p className="text-xs text-slate-600 dark:text-slate-400">
            Ensemble prediction intersections across {displayTools.length} active mining tools
          </p>
        </div>
        <ExportButton
          targetRef={svgRef}
          filename="consensus_overlap_matrix"
          size="sm"
          title="Multi-Tool Consensus Overlap Matrix"
          subtitle={`Ensemble prediction intersections across ${displayTools.length} mining tools`}
          metadata="FunSuite-BGC-Map UpSet Matrix"
          legend={exportLegend}
        />
      </div>

      <div
        role="region"
        aria-label="Multi-tool consensus overlap matrix (scrolls sideways on a narrow screen)"
        tabIndex={0}
        className="overflow-x-auto focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:outline-none"
      >
        <svg
          ref={svgRef}
          width={width}
          height={height}
          viewBox={`0 0 ${width} ${height}`}
          className="min-w-full font-sans select-none overflow-visible"
          role="img"
          aria-label="Multi-tool consensus overlap intersection matrix"
        >
          {/* Top Bar Chart (Frequency of each intersection combination) */}
          <g>
            {topCombos.map((combo, idx) => {
              const x = leftMargin + idx * colWidth + colWidth / 2;
              const barH = (combo.count / maxComboCount) * maxBarHeight;
              const y = topMargin - barH - 12;
              const isMulti = combo.tools.length >= 3;
              const barColor = isMulti ? '#10b981' : combo.tools.length === 2 ? '#06b6d4' : '#64748b';

              return (
                <g key={idx}>
                  <rect
                    x={x - colWidth * 0.35}
                    y={y}
                    width={colWidth * 0.7}
                    height={barH}
                    rx={3}
                    fill={barColor}
                    fillOpacity={0.85}
                  />
                  <text
                    x={x}
                    y={y - 4}
                    textAnchor="middle"
                    fontSize="12.33"
                    fontWeight="700"
                    className="fill-slate-800 dark:fill-slate-200 font-mono"
                  >
                    {combo.count}
                  </text>
                </g>
              );
            })}
          </g>

          {/* Left: Tool Names and Total Counts */}
          <g>
            {displayTools.map((tool, rIdx) => {
              const y = topMargin + rIdx * rowHeight + rowHeight / 2;
              const count = toolCounts[tool] || 0;
              const toolColor = TOOL_COLORS[tool] || '#38bdf8';

              return (
                <g key={tool}>
                  {/* Tool Dot Swatch */}
                  <circle cx={14} cy={y} r={4.5} fill={toolColor} />
                  {/* Tool Label */}
                  <text
                    x={26}
                    y={y + 4}
                    fontSize="12.33"
                    fontWeight="600"
                    className="fill-slate-900 dark:fill-slate-100 font-semibold text-xs"
                  >
                    {tool}
                  </text>
                  {/* Tool Total Count Pill */}
                  <text
                    x={leftMargin - 12}
                    y={y + 4}
                    textAnchor="end"
                    fontSize="12.33"
                    fontWeight="500"
                    className="fill-slate-600 dark:fill-slate-400 font-mono text-xs"
                  >
                    {count}
                  </text>
                </g>
              );
            })}
          </g>

          {/* Horizontal Row Striping Gridlines */}
          <g>
            {displayTools.map((_, rIdx) => {
              const y = topMargin + rIdx * rowHeight;
              return (
                <line
                  key={rIdx}
                  x1={leftMargin}
                  y1={y + rowHeight / 2}
                  x2={leftMargin + topCombos.length * colWidth}
                  y2={y + rowHeight / 2}
                  className="stroke-slate-200 dark:stroke-slate-800"
                  strokeWidth={1}
                />
              );
            })}
          </g>

          {/* Intersection Matrix: Connected Dots */}
          <g>
            {topCombos.map((combo, cIdx) => {
              const colX = leftMargin + cIdx * colWidth + colWidth / 2;
              const activeRowIndices = combo.tools
                .map((t) => displayTools.indexOf(t))
                .filter((i) => i !== -1)
                .sort((a, b) => a - b);

              if (activeRowIndices.length === 0) return null;

              const minY = topMargin + activeRowIndices[0] * rowHeight + rowHeight / 2;
              const maxY = topMargin + activeRowIndices[activeRowIndices.length - 1] * rowHeight + rowHeight / 2;

              return (
                <g key={cIdx}>
                  {/* Vertical connecting line, in the colour of the active dots it joins (T174: it was a cyan-500 hex,
                      2.43:1 on the white card, with no dark: pair) */}
                  {activeRowIndices.length > 1 && (
                    <line
                      x1={colX}
                      y1={minY}
                      x2={colX}
                      y2={maxY}
                      strokeWidth={3}
                      strokeLinecap="round"
                      className="stroke-cyan-600 dark:stroke-cyan-400"
                    />
                  )}

                  {/* All dots for this combination */}
                  {displayTools.map((tool, rIdx) => {
                    const rowY = topMargin + rIdx * rowHeight + rowHeight / 2;
                    const isActive = combo.tools.includes(tool);

                    return (
                      <circle
                        key={tool}
                        cx={colX}
                        cy={rowY}
                        r={isActive ? 6 : 3.5}
                        className={isActive ? 'fill-cyan-600 dark:fill-cyan-400 stroke-white dark:stroke-dark-900' : 'fill-slate-300 dark:fill-slate-700'}
                        strokeWidth={isActive ? 1.5 : 0}
                      />
                    );
                  })}
                </g>
              );
            })}
          </g>
        </svg>
      </div>

      <div className="mt-3 pt-2.5 border-t border-slate-200 dark:border-slate-800 flex flex-wrap items-center justify-between gap-x-4 gap-y-2 text-xs text-slate-600 dark:text-slate-400">
        <div className="flex flex-wrap items-center gap-x-4 gap-y-1">
          <span className="flex items-center gap-1.5">
            <span className="w-2.5 h-2.5 rounded-full bg-emerald-600 dark:bg-emerald-500" aria-hidden="true" />
            <span>High Agreement (&ge;3 tools)</span>
          </span>
          <span className="flex items-center gap-1.5">
            <span className="w-2.5 h-2.5 rounded-full bg-cyan-600 dark:bg-cyan-500" aria-hidden="true" />
            <span>2-tool agreement</span>
          </span>
          <span className="flex items-center gap-1.5">
            <span className="w-2.5 h-2.5 rounded-full bg-slate-400" aria-hidden="true" />
            <span>Single tool</span>
          </span>
        </div>
        <span className="text-xs font-mono">
          Top {topCombos.length} of {Object.keys(comboCounts).length} patterns
        </span>
      </div>

      {/* T141: what each tool's output gave before consolidation (a tool that ran and called nothing is
          not a row of the matrix above); only when the report recorded it (metadata.tool_runs). */}
      {hasToolRuns(report) && (
        <section aria-labelledby="tool-runs-heading" className="mt-3 pt-2.5 border-t border-slate-200 dark:border-slate-800">
          <h4 id="tool-runs-heading" className="text-sm font-semibold text-slate-900 dark:text-slate-100">
            Tool runs
          </h4>
          <p className="text-xs text-slate-600 dark:text-slate-400 mt-0.5 mb-2">
            Raw predictions each tool&apos;s output gave before they were merged into BGCs. A tool that ran and called
            nothing is listed too, with the notes its run recorded.
          </p>
          <ToolRunsList rows={toolRunRows(report)} labelledBy="tool-runs-heading" className="md:grid md:grid-cols-2 md:gap-x-8 md:gap-y-2 md:space-y-0" />
        </section>
      )}
    </div>
  );
};
