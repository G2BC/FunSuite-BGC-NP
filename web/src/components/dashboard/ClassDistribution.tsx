import React, { useRef, useState } from 'react';
import { CLASS_COLORS } from '../../utils/colorScales';
import { ExportButton } from '../common/ExportButton';
import { useBgcData } from '../../context/BgcDataContext';

export const ClassDistribution: React.FC<{ onSelectClass?: (c: string) => void }> = ({ onSelectClass }) => {
  const { report } = useBgcData();
  const svgRef = useRef<SVGSVGElement>(null);
  const [hoveredClass, setHoveredClass] = useState<string | null>(null);

  const bgcs = report.bgcs || [];
  const classCounts: Record<string, number> = {};
  for (const b of bgcs) {
    const cls = b.consensus_class || 'Other';
    classCounts[cls] = (classCounts[cls] || 0) + 1;
  }

  const entries = Object.entries(classCounts).sort((a, b) => b[1] - a[1]);
  const total = entries.reduce((acc, [, count]) => acc + count, 0);

  // Math for donut chart
  const size = 260;
  const center = size / 2;
  const radius = 90;
  const innerRadius = 55;

  let startAngle = 0;
  const arcs = entries.map(([cls, count]) => {
    const sliceAngle = total > 0 ? (count / total) * 2 * Math.PI : 0;
    const endAngle = startAngle + sliceAngle;

    const x1 = center + radius * Math.cos(startAngle);
    const y1 = center + radius * Math.sin(startAngle);
    const x2 = center + radius * Math.cos(endAngle);
    const y2 = center + radius * Math.sin(endAngle);

    const ix1 = center + innerRadius * Math.cos(endAngle);
    const iy1 = center + innerRadius * Math.sin(endAngle);
    const ix2 = center + innerRadius * Math.cos(startAngle);
    const iy2 = center + innerRadius * Math.sin(startAngle);

    const largeArc = sliceAngle > Math.PI ? 1 : 0;
    const pathData = `M ${x1} ${y1} A ${radius} ${radius} 0 ${largeArc} 1 ${x2} ${y2} L ${ix1} ${iy1} A ${innerRadius} ${innerRadius} 0 ${largeArc} 0 ${ix2} ${iy2} Z`;

    const arc = {
      cls,
      count,
      pct: total > 0 ? ((count / total) * 100).toFixed(1) : '0',
      pathData,
      color: CLASS_COLORS[cls] || CLASS_COLORS.Other,
    };
    startAngle = endAngle;
    return arc;
  });

  const exportLegend = entries.map(([cls, count]) => ({
    label: cls,
    color: CLASS_COLORS[cls] || CLASS_COLORS.Other,
    badge: `${count} (${total > 0 ? ((count / total) * 100).toFixed(1) : 0}%)`,
  }));

  return (
    <div className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white/95 dark:bg-dark-900/80 p-5 shadow-sm dark:shadow-lg backdrop-blur-sm flex flex-col h-full">
      <div className="flex items-center justify-between mb-4">
        <div>
          <h3 className="text-sm font-semibold text-slate-900 dark:text-slate-100">
            Biosynthetic Class Distribution
          </h3>
          <p className="text-xs text-slate-600 dark:text-slate-400">
            Consolidated product classification breakdown
          </p>
        </div>
        <ExportButton
          targetRef={svgRef}
          filename="bgc_class_distribution"
          size="sm"
          title="Biosynthetic Class Distribution"
          subtitle={`Consolidated product classification breakdown • Total: ${total} BGCs`}
          metadata="FunSuite-BGC-Map Summary"
          legend={exportLegend}
        />
      </div>

      <div className="flex flex-col sm:flex-row items-center justify-around gap-6 flex-1">
        {/* SVG Donut */}
        <div className="relative">
          <svg
            ref={svgRef}
            width={size}
            height={size}
            viewBox={`0 0 ${size} ${size}`}
            className="overflow-visible"
            role="img"
            aria-label="Biosynthetic class distribution donut chart"
          >
            <g>
              {arcs.map((arc) => {
                const isHovered = hoveredClass === arc.cls;
                return (
                  <path
                    key={arc.cls}
                    d={arc.pathData}
                    fill={arc.color}
                    className="cursor-pointer transition-all duration-200 hover:opacity-90 stroke-white dark:stroke-dark-900"
                    strokeWidth={2}
                    style={{
                      transform: isHovered ? 'scale(1.04)' : 'scale(1)',
                      transformOrigin: `${center}px ${center}px`,
                      filter: isHovered ? 'drop-shadow(0 0 8px rgba(0,0,0,0.25))' : 'none',
                    }}
                    onMouseEnter={() => setHoveredClass(arc.cls)}
                    onMouseLeave={() => setHoveredClass(null)}
                    onClick={() => onSelectClass && onSelectClass(arc.cls)}
                    aria-hidden="true"
                  />
                );
              })}
            </g>
            {/* Center Label */}
            <text
              x={center}
              y={center - 6}
              textAnchor="middle"
              fontFamily="Inter, ui-sans-serif, system-ui, sans-serif"
              fontSize="25.33"
              fontWeight="800"
              className="fill-slate-900 dark:fill-white font-mono font-bold"
            >
              {hoveredClass ? classCounts[hoveredClass] : total}
            </text>
            <text
              x={center}
              y={center + 14}
              textAnchor="middle"
              fontFamily="Inter, ui-sans-serif, system-ui, sans-serif"
              fontSize="12.33"
              fontWeight="600"
              className="fill-slate-600 dark:fill-slate-400 font-sans uppercase tracking-wider"
            >
              {hoveredClass || 'Total BGCs'}
            </text>
          </svg>
        </div>

        {/* Legend */}
        <div className="flex flex-col gap-2 max-h-56 overflow-y-auto pr-2 w-full sm:w-auto">
          {entries.map(([cls, count]) => {
            const color = CLASS_COLORS[cls] || CLASS_COLORS.Other;
            const pct = total > 0 ? ((count / total) * 100).toFixed(1) : '0';
            const isHovered = hoveredClass === cls;
            return (
              <button
                type="button"
                key={cls}
                onClick={() => onSelectClass && onSelectClass(cls)}
                onMouseEnter={() => setHoveredClass(cls)}
                onMouseLeave={() => setHoveredClass(null)}
                aria-label={`Filter by class ${cls}: ${count} clusters`}
                className={`flex items-center justify-between gap-4 text-xs px-2.5 py-1.5 rounded-lg text-left transition-colors cursor-pointer focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 focus-visible:outline-none focus-visible:-outline-offset-2 ${
                  isHovered
                    ? 'bg-slate-100 dark:bg-dark-800 ring-1 ring-slate-300 dark:ring-slate-700'
                    : 'hover:bg-slate-50 dark:hover:bg-dark-850'
                }`}
              >
                <div className="flex items-center gap-2">
                  <span className="w-2.5 h-2.5 rounded-full" style={{ backgroundColor: color }} aria-hidden="true" />
                  <span className="text-slate-800 dark:text-slate-200 font-medium">{cls}</span>
                </div>
                <div className="font-mono text-slate-600 dark:text-slate-400 flex items-center gap-2">
                  <span className="text-slate-900 dark:text-slate-100 font-bold">{count}</span>
                  <span className="text-xs text-slate-500 dark:text-slate-400 w-12 text-right font-normal">({pct}%)</span>
                </div>
              </button>
            );
          })}
        </div>
      </div>
    </div>
  );
};
