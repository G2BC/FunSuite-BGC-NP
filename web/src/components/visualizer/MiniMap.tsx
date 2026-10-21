import React from 'react';
import { formatBp } from '../../utils/coordinateMath';
import { GeneFeature } from '../../types/bgc';

interface MiniMapProps {
  totalStart: number;
  totalEnd: number;
  viewStart: number;
  viewEnd: number;
  genes: GeneFeature[];
  /** A gene's fill: the colour the track below gives it (T281, T371: the role shown or the BGC Mining tools' alone, utils/geneColour). */
  fillOf: (gene: GeneFeature) => string;
  onSeek: (start: number, end: number) => void;
  width?: number;
  height?: number;
}

export const MiniMap: React.FC<MiniMapProps> = ({
  totalStart,
  totalEnd,
  viewStart,
  viewEnd,
  genes,
  fillOf,
  onSeek,
  width = 720,
  height = 34,
}) => {
  const totalSpan = Math.max(1, totalEnd - totalStart);

  const scaleX = (pos: number) => {
    return Math.max(0, Math.min(width, ((pos - totalStart) / totalSpan) * width));
  };

  const windowX1 = scaleX(viewStart);
  const windowX2 = scaleX(viewEnd);
  const windowWidth = Math.max(12, windowX2 - windowX1);

  const handleMouseDown = (e: React.MouseEvent<SVGSVGElement>) => {
    const rect = e.currentTarget.getBoundingClientRect();
    const clickX = e.clientX - rect.left;
    const viewSpan = viewEnd - viewStart;
    const centerBp = totalStart + (clickX / width) * totalSpan;
    const newStart = Math.max(totalStart, Math.round(centerBp - viewSpan / 2));
    const newEnd = Math.min(totalEnd, newStart + viewSpan);
    onSeek(newStart, newEnd);
  };

  return (
    <div className="w-full bg-slate-100 dark:bg-dark-950/80 rounded-xl border border-slate-200 dark:border-slate-800/80 p-2 select-none">
      <div className="flex items-center justify-between text-xs text-slate-600 dark:text-slate-400 font-mono mb-1 px-1">
        <span>{formatBp(totalStart)}</span>
        <span className="text-slate-700 dark:text-slate-300 font-medium">Mini-Map (Click to navigate viewport)</span>
        <span>{formatBp(totalEnd)}</span>
      </div>

      <svg
        width="100%"
        height={height}
        viewBox={`0 0 ${width} ${height}`}
        className="cursor-crosshair overflow-hidden rounded-lg bg-white dark:bg-dark-900 border border-slate-200 dark:border-slate-800"
        onMouseDown={handleMouseDown}
      >
        {/* Baseline */}
        <line x1={0} y1={height / 2} x2={width} y2={height / 2} stroke="#334155" strokeWidth={1.5} />

        {/* Mini Gene Blocks */}
        {genes.map((g) => {
          const gx = scaleX(g.start);
          const gw = Math.max(2, scaleX(g.end) - gx);
          const color = fillOf(g);

          return (
            <rect
              key={g.locus_tag}
              x={gx}
              y={height / 2 - 5}
              width={gw}
              height={10}
              rx={1}
              fill={color}
              opacity={0.85}
            />
          );
        })}

        {/* Viewport Window Indicator: the range the track below shows, so a state of the figure. Its edge was the
            attribute `#06b6d4` (cyan-500, 2.43:1 on the white card and no `dark:` pair); T174 draws it with the class pair, T181 gives it
            a width in CSS px (it was 0.45 px wide at 390 px, where the strip is drawn at 0.3). */}
        <rect
          x={windowX1}
          y={1}
          width={windowWidth}
          height={height - 2}
          rx={4}
          fill="rgba(6, 182, 212, 0.15)"
          strokeWidth={1.5}
          vectorEffect="non-scaling-stroke"
          className="pointer-events-none stroke-cyan-700 dark:stroke-cyan-500"
        />
      </svg>
    </div>
  );
};
