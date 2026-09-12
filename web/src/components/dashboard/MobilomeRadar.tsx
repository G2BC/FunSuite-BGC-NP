import React, { useRef } from 'react';
import { Sparkles } from 'lucide-react';
import { ExportButton } from '../common/ExportButton';
import { useBgcData } from '../../context/BgcDataContext';

export const MobilomeRadar: React.FC = () => {
  const { report } = useBgcData();
  const svgRef = useRef<SVGSVGElement>(null);

  const bgcs = report.bgcs || [];
  const classes = ['Hybrid PKS-NRPS', 'PKS', 'NRPS', 'Terpene', 'RiPP', 'Other'];

  // Count how many BGCs in each class are Starship-associated vs total
  const starshipCounts: Record<string, number> = {};
  const totalCounts: Record<string, number> = {};

  classes.forEach((c) => {
    starshipCounts[c] = 0;
    totalCounts[c] = 0;
  });

  bgcs.forEach((b) => {
    const cls = classes.includes(b.consensus_class) ? b.consensus_class : 'Other';
    totalCounts[cls] = (totalCounts[cls] || 0) + 1;
    if (b.mobilome && b.mobilome.is_starship_linked) {
      starshipCounts[cls] = (starshipCounts[cls] || 0) + 1;
    }
  });

  // Calculate percentages (or absolute counts)
  const maxVal = Math.max(1, ...classes.map((c) => starshipCounts[c] || 0));

  const size = 300;
  const center = size / 2;
  const radius = 95;
  const levels = 3;

  // Compute vertices
  const angleStep = (2 * Math.PI) / classes.length;
  const getCoordinates = (index: number, val: number) => {
    const angle = index * angleStep - Math.PI / 2;
    const r = (val / maxVal) * radius;
    return {
      x: center + r * Math.cos(angle),
      y: center + r * Math.sin(angle),
    };
  };

  // Data polygon points
  const points = classes
    .map((c, i) => {
      const val = starshipCounts[c] || 0;
      const { x, y } = getCoordinates(i, val);
      return `${x},${y}`;
    })
    .join(' ');

  return (
    <div className="rounded-2xl border border-slate-800 bg-dark-900/80 p-5 shadow-lg backdrop-blur-sm flex flex-col h-full">
      <div className="flex items-center justify-between mb-2">
        <div className="flex items-center gap-2">
          <Sparkles className="w-4 h-4 text-amber-400" />
          <h3 className="text-sm font-semibold text-slate-200">Starship Mobilome Radar</h3>
        </div>
        <ExportButton targetRef={svgRef} filename="starship_association_radar" size="sm" />
      </div>
      <p className="text-xs text-slate-400 mb-3">
        BGC classes located inside or within 50 kb of Starfish mobile elements
      </p>

      <div className="flex-1 flex items-center justify-center">
        <svg
          ref={svgRef}
          width={size}
          height={size}
          viewBox={`0 0 ${size} ${size}`}
          className="overflow-visible select-none"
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
                stroke="#1e293b"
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
                stroke="#334155"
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
            className="filter drop-shadow-[0_0_10px_rgba(245,158,11,0.4)]"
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
                r={val > 0 ? 4.5 : 2}
                fill={val > 0 ? '#fbbf24' : '#64748b'}
                stroke="#0a0f18"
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
                className="fill-slate-300 font-sans text-[10px] font-medium"
              >
                {c} ({val}/{total})
              </text>
            );
          })}
        </svg>
      </div>
    </div>
  );
};
