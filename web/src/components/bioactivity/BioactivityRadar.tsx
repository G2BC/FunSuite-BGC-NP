import React, { useRef } from 'react';
import { Shield, Sparkles, Activity } from 'lucide-react';
import { ExportButton } from '../common/ExportButton';
import { BioactivityProperties } from '../../types/bgc';

interface BioactivityRadarProps {
  bioactivity?: BioactivityProperties | null;
  bgcId: string;
}

export const BioactivityRadar: React.FC<BioactivityRadarProps> = ({ bioactivity, bgcId }) => {
  const svgRef = useRef<SVGSVGElement>(null);

  if (!bioactivity) {
    return (
      <div className="p-8 rounded-2xl border border-slate-200 dark:border-slate-800 bg-white/90 dark:bg-dark-900/80 text-center shadow-xs">
        <Activity className="w-12 h-12 text-slate-300 dark:text-slate-600 mx-auto mb-3 animate-pulse" />
        <h4 className="text-sm font-semibold text-slate-700 dark:text-slate-300">
          No Bioactivity Predictions Available
        </h4>
        <p className="text-xs text-slate-500 dark:text-slate-400 mt-1 max-w-md mx-auto">
          This natural product has not been profiled across the 5 therapeutic propensity models.
        </p>
      </div>
    );
  }

  const axes = [
    { label: 'Antibacterial', val: bioactivity.antibacterial_score ?? 0, color: '#06b6d4' },
    { label: 'Antifungal', val: bioactivity.antifungal_score ?? 0, color: '#10b981' },
    { label: 'Cytotoxic / Anti-cancer', val: bioactivity.cytotoxic_anticancer_score ?? 0, color: '#a855f7' },
    { label: 'Antiviral', val: bioactivity.antiviral_score ?? 0, color: '#f59e0b' },
    { label: 'Immunosuppressive', val: bioactivity.immunosuppressive_score ?? 0, color: '#ec4899' },
  ];

  // Radar geometry
  const size = 280;
  const center = size / 2;
  const radius = 95;
  const levels = 4;
  const angleStep = (2 * Math.PI) / axes.length;

  const getCoordinates = (index: number, value: number) => {
    const angle = index * angleStep - Math.PI / 2;
    const r = Math.min(1, Math.max(0, value)) * radius;
    const x = center + r * Math.cos(angle);
    const y = center + r * Math.sin(angle);
    return { x, y };
  };

  const polygonPoints = axes
    .map((axis, i) => {
      const { x, y } = getCoordinates(i, axis.val);
      return `${x},${y}`;
    })
    .join(' ');

  // Top therapeutic class
  const topAxis = [...axes].sort((a, b) => b.val - a.val)[0];

  const exportLegend = axes.map((a) => ({
    label: a.label,
    color: a.color,
    badge: `${(a.val * 100).toFixed(0)}%`,
  }));

  return (
    <div className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white/95 dark:bg-dark-900/90 p-5 shadow-xs flex flex-col justify-between h-full">
      {/* Header */}
      <div className="flex items-center justify-between pb-3 border-b border-slate-100 dark:border-slate-800">
        <div className="flex items-center gap-2">
          <Shield className="w-4 h-4 text-emerald-600 dark:text-emerald-400" />
          <h4 className="text-sm font-bold text-slate-800 dark:text-slate-100">
            5-Axis Bioactivity Propensity Radar
          </h4>
        </div>
        <ExportButton
          targetRef={svgRef}
          filename={`${bgcId}_bioactivity_radar`}
          title={`FunSuite-BGC-NP: Bioactivity Radar (${bgcId})`}
          legend={exportLegend}
        />
      </div>

      {/* Radar Canvas */}
      <div className="py-2 flex items-center justify-center">
        <svg ref={svgRef} width={size} height={size} className="overflow-visible">
          {/* Concentric Polygons */}
          {Array.from({ length: levels }).map((_, l) => {
            const levelRadius = (radius / levels) * (l + 1);
            const levelPoints = axes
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
                points={levelPoints}
                fill="none"
                stroke="currentColor"
                strokeWidth="1"
                className="text-slate-200 dark:text-slate-800"
              />
            );
          })}

          {/* Axis Spoke Lines */}
          {axes.map((_, i) => {
            const angle = i * angleStep - Math.PI / 2;
            const x = center + radius * Math.cos(angle);
            const y = center + radius * Math.sin(angle);
            return (
              <line
                key={i}
                x1={center}
                y1={center}
                x2={x}
                y2={y}
                stroke="currentColor"
                strokeWidth="1"
                className="text-slate-200 dark:text-slate-800"
              />
            );
          })}

          {/* Data Polygon */}
          <polygon
            points={polygonPoints}
            fill="rgba(6, 182, 212, 0.25)"
            stroke="#06b6d4"
            strokeWidth="2.5"
            className="transition-all duration-700 ease-out"
          />

          {/* Axis Data Points & Labels */}
          {axes.map((axis, i) => {
            const { x, y } = getCoordinates(i, axis.val);
            const angle = i * angleStep - Math.PI / 2;
            const labelDist = radius + 22;
            const lx = center + labelDist * Math.cos(angle);
            const ly = center + labelDist * Math.sin(angle);

            return (
              <g key={i}>
                <circle
                  cx={x}
                  cy={y}
                  r="4.5"
                  fill={axis.color}
                  stroke="#ffffff"
                  strokeWidth="1.5"
                  className="shadow-xs"
                />
                <text
                  x={lx}
                  y={ly}
                  textAnchor="middle"
                  dominantBaseline="middle"
                  fontSize="12.33"
                  className="font-semibold fill-slate-600 dark:fill-slate-300 select-none"
                >
                  {axis.label.split(' ')[0]} ({(axis.val * 100).toFixed(0)}%)
                </text>
              </g>
            );
          })}
        </svg>
      </div>

      {/* Dominant Class Callout */}
      <div className="pt-3 border-t border-slate-100 dark:border-slate-800 flex items-center justify-between text-xs">
        <span className="text-slate-500 dark:text-slate-400">Dominant Propensity:</span>
        <span className="px-2.5 py-0.5 rounded-lg bg-cyan-50 dark:bg-cyan-950/60 text-cyan-700 dark:text-cyan-300 font-bold border border-cyan-200 dark:border-cyan-800">
          {topAxis.label} ({(topAxis.val * 100).toFixed(0)}%)
        </span>
      </div>
    </div>
  );
};
