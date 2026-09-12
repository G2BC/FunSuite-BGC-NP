import React, { useRef } from 'react';
import { TOOL_COLORS } from '../../utils/colorScales';
import { ExportButton } from '../common/ExportButton';
import { useBgcData } from '../../context/BgcDataContext';

export const ToolOverlapMatrix: React.FC = () => {
  const { report } = useBgcData();
  const svgRef = useRef<SVGSVGElement>(null);

  const bgcs = report.bgcs || [];

  // Actual pipeline tools detected in sample or across consolidated results
  const standardTools = [
    'antiSMASH_8',
    'CoreFinder',
    'f-BGM',
    'TOUCAN',
    'FunBGCeX',
    'SMIPS',
    'CASSIS',
    'ICSBGC',
    'starfish',
  ];

  // Map tool variants to canonical display
  const canonicalToolName = (raw: string) => {
    if (raw.toLowerCase().includes('antismash')) return 'antiSMASH_8';
    if (raw.toLowerCase().includes('corefinder')) return 'CoreFinder';
    if (raw.toLowerCase().includes('f-bgm') || raw.toLowerCase().includes('fbgm')) return 'f-BGM';
    if (raw.toLowerCase().includes('toucan')) return 'TOUCAN';
    if (raw.toLowerCase().includes('funbgcex')) return 'FunBGCeX';
    if (raw.toLowerCase().includes('smips')) return 'SMIPS';
    if (raw.toLowerCase().includes('cassis')) return 'CASSIS';
    if (raw.toLowerCase().includes('icsbgc')) return 'ICSBGC';
    if (raw.toLowerCase().includes('starfish') || raw.toLowerCase().includes('starship')) return 'starfish';
    return raw;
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

  // Top combinations sorted by count descending
  const topCombos = Object.values(comboCounts)
    .sort((a, b) => b.count - a.count)
    .slice(0, 10);

  // Dimensions for UpSet / matrix layout
  const width = 680;
  const height = 300;
  const leftMargin = 120;
  const topMargin = 100;
  const colWidth = Math.max(36, Math.min(50, (width - leftMargin - 40) / Math.max(1, topCombos.length)));
  const rowHeight = 22;
  const maxBarHeight = 70;
  const maxComboCount = Math.max(1, ...topCombos.map((c) => c.count));

  return (
    <div className="rounded-2xl border border-slate-800 bg-dark-900/80 p-5 shadow-lg backdrop-blur-sm flex flex-col h-full">
      <div className="flex items-center justify-between mb-3">
        <div>
          <h3 className="text-sm font-semibold text-slate-200">Multi-Tool Consensus Overlap Matrix</h3>
          <p className="text-xs text-slate-400">
            Ensemble prediction intersections across {displayTools.length} active mining tools
          </p>
        </div>
        <ExportButton targetRef={svgRef} filename="consensus_overlap_matrix" size="sm" />
      </div>

      <div className="overflow-x-auto">
        <svg
          ref={svgRef}
          width={width}
          height={height}
          viewBox={`0 0 ${width} ${height}`}
          className="min-w-full font-sans select-none"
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
                    className="fill-slate-300 font-mono text-[10px] font-semibold"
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
                  {/* Tool Label */}
                  <circle cx={14} cy={y} r={4} fill={toolColor} />
                  <text
                    x={24}
                    y={y + 3.5}
                    className="fill-slate-300 font-medium text-xs text-left"
                  >
                    {tool}
                  </text>
                  {/* Tool Total Count Pill */}
                  <text
                    x={leftMargin - 12}
                    y={y + 3.5}
                    textAnchor="end"
                    className="fill-slate-400 font-mono text-[11px]"
                  >
                    {count}
                  </text>
                  {/* Alternating Row background */}
                  <line
                    x1={leftMargin - 8}
                    y1={y}
                    x2={leftMargin + topCombos.length * colWidth}
                    y2={y}
                    stroke="#1e293b"
                    strokeWidth={1}
                    strokeDasharray="2 2"
                  />
                </g>
              );
            })}
          </g>

          {/* Matrix Dots & Connecting Lines */}
          <g>
            {topCombos.map((combo, colIdx) => {
              const x = leftMargin + colIdx * colWidth + colWidth / 2;
              const toolIndices = combo.tools
                .map((t) => displayTools.indexOf(t))
                .filter((idx) => idx !== -1)
                .sort((a, b) => a - b);

              if (toolIndices.length === 0) return null;

              const minY = topMargin + toolIndices[0] * rowHeight + rowHeight / 2;
              const maxY = topMargin + toolIndices[toolIndices.length - 1] * rowHeight + rowHeight / 2;

              return (
                <g key={colIdx}>
                  {/* Vertical connecting line */}
                  {toolIndices.length > 1 && (
                    <line
                      x1={x}
                      y1={minY}
                      x2={x}
                      y2={maxY}
                      stroke="#06b6d4"
                      strokeWidth={3}
                      strokeOpacity={0.8}
                    />
                  )}

                  {/* Grid Dots */}
                  {displayTools.map((tool, rIdx) => {
                    const y = topMargin + rIdx * rowHeight + rowHeight / 2;
                    const isActive = combo.tools.includes(tool);

                    return (
                      <circle
                        key={tool}
                        cx={x}
                        cy={y}
                        r={isActive ? 6 : 3.5}
                        fill={isActive ? '#06b6d4' : '#1e293b'}
                        stroke={isActive ? '#ffffff' : '#334155'}
                        strokeWidth={isActive ? 1.5 : 1}
                      />
                    );
                  })}
                </g>
              );
            })}
          </g>
        </svg>
      </div>
    </div>
  );
};
