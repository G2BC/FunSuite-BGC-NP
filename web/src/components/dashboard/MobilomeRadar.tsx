import React, { useRef } from 'react';
import { Sparkles } from 'lucide-react';
import { ExportButton } from '../common/ExportButton';
import { useBgcData } from '../../context/BgcDataContext';

export const MobilomeRadar: React.FC = () => {
  const { report } = useBgcData();
  const svgRef = useRef<SVGSVGElement>(null);

  const bgcs = report.bgcs || [];

  // Count starship-associated clusters per class
  const starshipCounts: Record<string, number> = {};
  const totalCounts: Record<string, number> = {};

  for (const b of bgcs) {
    const cls = b.consensus_class || 'Other';
    totalCounts[cls] = (totalCounts[cls] || 0) + 1;
    if (b.mobilome?.is_starship_linked) {
      starshipCounts[cls] = (starshipCounts[cls] || 0) + 1;
    }
  }

  const classes = Object.keys(totalCounts).slice(0, 6);
  if (classes.length === 0) classes.push('PKS', 'NRPS', 'Terpene', 'RiPP');

  const size = 260;
  const center = size / 2;
  const radius = 85;
  const levels = 4;
  const angleStep = (2 * Math.PI) / classes.length;

  const maxVal = Math.max(1, ...Object.values(starshipCounts));

  const getCoordinates = (index: number, value: number) => {
    const angle = index * angleStep - Math.PI / 2;
    const r = (value / maxVal) * radius;
    const x = center + r * Math.cos(angle);
    const y = center + r * Math.sin(angle);
    return { x, y };
  };

  const points = classes
    .map((c, i) => {
      const val = starshipCounts[c] || 0;
      const { x, y } = getCoordinates(i, val);
      return `${x},${y}`;
    })
    .join(' ');

  const exportLegend = [
    { label: 'Starship-linked BGCs', color: '#f59e0b', badge: Object.values(starshipCounts).reduce((a, b) => a + b, 0) },
    { label: 'Unlinked BGCs', color: '#64748b' },
  ];

  return (
    <div className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white/95 dark:bg-dark-900/80 p-5 shadow-sm dark:shadow-lg backdrop-blur-xs flex flex-col h-full">
      <div className="flex items-center justify-between mb-2">
        <div className="flex items-center gap-2">
          <Sparkles className="w-4 h-4 text-amber-600 dark:text-amber-400" aria-hidden="true" />
          <h3 className="text-sm font-semibold text-slate-900 dark:text-slate-100">
            Starship Mobilome Radar
          </h3>
        </div>
        <ExportButton
          targetRef={svgRef}
          filename="starship_association_radar"
          size="sm"
          title="Starship Mobilome Association Radar"
          subtitle="BGC classes located inside or within 50 kb of Starfish mobile elements"
          metadata="FunSuite-BGC-Map Mobilome"
          legend={exportLegend}
        />
      </div>
      <p className="text-xs text-slate-600 dark:text-slate-400 mb-3">
        BGC classes located inside or within 50 kb of Starfish mobile elements
      </p>

      <div className="flex-1 flex items-center justify-center">
        {bgcs.length === 0 ? (
          <div className="text-center p-8 text-slate-500 dark:text-slate-400 italic text-xs">
            No BGC mobilome associations to display.
          </div>
        ) : (
          <svg
          ref={svgRef}
          width={size}
          height={size}
          viewBox={`0 0 ${size} ${size}`}
          className="overflow-visible select-none"
          role="img"
          aria-label="Starship mobilome association radar"
        >
          {/* Concentric Web Rings */}
          {Array.from({ length: levels }).map((_, l) => {
            const levelRadius = ((l + 1) / levels) * radius;
            const ringPoints = classes
              .map((_, i) => {
                const angle = i * angleStep - Math.PI / 2;
                const x = center + levelRadius * Math.cos(angle);
                const y = center + levelRadius * Math.sin(angle);
                return `${x},${y}`;
              })
              .join(' ');

            return (
              <polygon
                key={l}
                points={ringPoints}
                fill="none"
                className="stroke-slate-200 dark:stroke-slate-800"
                strokeWidth={1}
                strokeDasharray="3 3"
              />
            );
          })}

          {/* Spokes */}
          {classes.map((_, i) => {
            const angle = i * angleStep - Math.PI / 2;
            const x2 = center + radius * Math.cos(angle);
            const y2 = center + radius * Math.sin(angle);
            return (
              <line
                key={i}
                x1={center}
                y1={center}
                x2={x2}
                y2={y2}
                className="stroke-slate-300 dark:stroke-slate-700"
                strokeWidth={1}
              />
            );
          })}

          {/* Data Polygon */}
          <polygon
            points={points}
            fill="rgba(245, 158, 11, 0.25)"
            stroke="#f59e0b"
            strokeWidth={2}
            className="filter drop-shadow-md"
          />

          {/* Data Points */}
          {classes.map((c, i) => {
            const val = starshipCounts[c] || 0;
            const { x, y } = getCoordinates(i, val);
            return (
              <circle
                key={c}
                cx={x}
                cy={y}
                r={val > 0 ? 5 : 2.5}
                fill={val > 0 ? '#fbbf24' : '#64748b'}
                className="stroke-white dark:stroke-dark-900"
                strokeWidth={1.5}
              />
            );
          })}

          {/* Axis Labels */}
          {classes.map((c, i) => {
            const angle = i * angleStep - Math.PI / 2;
            const labelRadius = radius + 22;
            const x = center + labelRadius * Math.cos(angle);
            const y = center + labelRadius * Math.sin(angle);
            const val = starshipCounts[c] || 0;
            const total = totalCounts[c] || 0;

            return (
              <text
                key={c}
                x={x}
                y={y}
                textAnchor="middle"
                dominantBaseline="central"
                fontSize="12.33"
                fontWeight="600"
                fontFamily="Inter, ui-sans-serif, system-ui, sans-serif"
                className="fill-slate-800 dark:fill-slate-200"
              >
                {c} ({val}/{total})
              </text>
            );
          })}
        </svg>
        )}
      </div>
    </div>
  );
};
