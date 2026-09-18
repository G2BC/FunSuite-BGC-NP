import React, { useRef } from 'react';
import { Shield, Sparkles } from 'lucide-react';
import { ExportButton } from '../common/ExportButton';
import { ConsolidatedBGC } from '../../types/bgc';

interface GenomeBioactivityRadarProps {
  bgcs: ConsolidatedBGC[];
}

export const GenomeBioactivityRadar: React.FC<GenomeBioactivityRadarProps> = ({ bgcs }) => {
  const svgRef = useRef<SVGSVGElement>(null);

  const validBio = bgcs
    .map((b) => b.bioactivity_properties)
    .filter((bp): bp is NonNullable<typeof bp> => !!bp);

  if (validBio.length === 0) {
    return (
      <div className="p-8 rounded-2xl border border-slate-200 dark:border-slate-800 bg-white/95 dark:bg-dark-900/90 text-center text-xs text-slate-500 dark:text-slate-400 italic">
        No bioactivity propensities calculated for this sample.
      </div>
    );
  }

  // Calculate averages across sample
  const n = validBio.length;
  const avgAntibacterial = validBio.reduce((acc, b) => acc + (b.antibacterial_score ?? 0), 0) / n;
  const avgAntifungal = validBio.reduce((acc, b) => acc + (b.antifungal_score ?? 0), 0) / n;
  const avgCytotoxic = validBio.reduce((acc, b) => acc + (b.cytotoxic_anticancer_score ?? 0), 0) / n;
  const avgAntiviral = validBio.reduce((acc, b) => acc + (b.antiviral_score ?? 0), 0) / n;
  const avgImmunosuppressive = validBio.reduce((acc, b) => acc + (b.immunosuppressive_score ?? 0), 0) / n;

  const axes = [
    { label: 'Antibacterial', val: avgAntibacterial, color: '#06b6d4' },
    { label: 'Antifungal', val: avgAntifungal, color: '#10b981' },
    { label: 'Cytotoxic / Anti-cancer', val: avgCytotoxic, color: '#a855f7' },
    { label: 'Antiviral', val: avgAntiviral, color: '#f59e0b' },
    { label: 'Immunosuppressive', val: avgImmunosuppressive, color: '#ec4899' },
  ];

  const size = 260;
  const center = size / 2;
  const radius = 85;
  const levels = 4;
  const angleStep = (2 * Math.PI) / axes.length;

  const getCoordinates = (index: number, value: number) => {
    const angle = index * angleStep - Math.PI / 2;
    const r = Math.min(1, Math.max(0, value)) * radius;
    const x = center + r * Math.cos(angle);
    const y = center + r * Math.sin(angle);
    return { x, y };
  };

  const points = axes
    .map((axis, i) => {
      const { x, y } = getCoordinates(i, axis.val);
      return `${x},${y}`;
    })
    .join(' ');

  const exportLegend = axes.map((a) => ({
    label: a.label,
    color: a.color,
    badge: `${(a.val * 100).toFixed(0)}% avg`,
  }));

  return (
    <div className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white/95 dark:bg-dark-900/90 p-5 shadow-xs flex flex-col justify-between h-full">
      <div className="flex items-center justify-between pb-3 border-b border-slate-100 dark:border-slate-800">
        <div className="flex items-center gap-2">
          <Shield className="w-4 h-4 text-emerald-600 dark:text-emerald-400" />
          <h4 className="text-sm font-bold text-slate-800 dark:text-slate-100">
            Genome Therapeutic Profile
          </h4>
        </div>
        <ExportButton
          targetRef={svgRef}
          filename="genome_therapeutic_profile"
          title="FunSuite-BGC-NP: Genome-Wide Bioactivity Profile"
          legend={exportLegend}
        />
      </div>

      {/* Radar SVG */}
      <div className="py-2 flex items-center justify-center">
        <svg ref={svgRef} width={size} height={size} className="overflow-visible">
          {Array.from({ length: levels }).map((_, l) => {
            const levelRadius = (radius / levels) * (l + 1);
            const levelPoints = axes
              .map((_, i) => {
                const angle = i * angleStep - Math.PI / 2;
                return `${center + levelRadius * Math.cos(angle)},${center + levelRadius * Math.sin(angle)}`;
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

          {axes.map((_, i) => {
            const angle = i * angleStep - Math.PI / 2;
            return (
              <line
                key={i}
                x1={center}
                y1={center}
                x2={center + radius * Math.cos(angle)}
                y2={center + radius * Math.sin(angle)}
                stroke="currentColor"
                strokeWidth="1"
                className="text-slate-200 dark:text-slate-800"
              />
            );
          })}

          <polygon
            points={points}
            fill="rgba(16, 185, 129, 0.25)"
            stroke="#10b981"
            strokeWidth="2.5"
          />

          {axes.map((axis, i) => {
            const { x, y } = getCoordinates(i, axis.val);
            const angle = i * angleStep - Math.PI / 2;
            const labelDist = radius + 20;
            const lx = center + labelDist * Math.cos(angle);
            const ly = center + labelDist * Math.sin(angle);

            return (
              <g key={i}>
                <circle cx={x} cy={y} r="4" fill={axis.color} stroke="#ffffff" strokeWidth="1.5" />
                <text
                  x={lx}
                  y={ly}
                  textAnchor="middle"
                  dominantBaseline="middle"
                  fontSize="12.33"
                  className="font-semibold fill-slate-700 dark:fill-slate-300 select-none"
                >
                  {axis.label.split(' ')[0]} ({(axis.val * 100).toFixed(0)}%)
                </text>
              </g>
            );
          })}
        </svg>
      </div>

      <div className="pt-2 border-t border-slate-100 dark:border-slate-800 text-caption text-slate-500 dark:text-slate-400 flex items-center justify-between">
        <span>Averaged across {n} natural products</span>
        <span className="font-semibold text-emerald-600 dark:text-emerald-400">
          Strain Propensity
        </span>
      </div>
    </div>
  );
};
