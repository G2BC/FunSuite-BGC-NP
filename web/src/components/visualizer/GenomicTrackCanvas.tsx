import React, { useState, useRef, useEffect } from 'react';
import {
  ZoomIn,
  ZoomOut,
  RotateCcw,
  Sparkles,
  Layers,
  Network,
} from 'lucide-react';
import { ConsolidatedBGC, GeneFeature } from '../../types/bgc';
import {
  getGeneRoleColor,
  TOOL_COLORS,
  ROLE_COLORS,
  formatToolDisplayName,
} from '../../utils/colorScales';
import { formatBp, calculateTicks } from '../../utils/coordinateMath';
import { ExportButton } from '../common/ExportButton';
import { MiniMap } from './MiniMap';

interface GenomicTrackCanvasProps {
  bgc: ConsolidatedBGC;
  selectedGene: GeneFeature | null;
  onSelectGene: (gene: GeneFeature) => void;
  onPrevBgc?: () => void;
  onNextBgc?: () => void;
}

export const GenomicTrackCanvas: React.FC<GenomicTrackCanvasProps> = ({
  bgc,
  selectedGene,
  onSelectGene,
  onPrevBgc,
  onNextBgc,
}) => {
  const containerRef = useRef<HTMLDivElement>(null);
  const canvasBoxRef = useRef<HTMLDivElement>(null);
  const svgRef = useRef<SVGSVGElement>(null);

  // Buffer around BGC coordinates
  const clusterStart = bgc.max_start;
  const clusterEnd = bgc.max_end;
  const clusterSpan = Math.max(1, clusterEnd - clusterStart);
  const bufferBp = Math.max(2000, Math.round(clusterSpan * 0.1));

  const defaultStart = Math.max(0, clusterStart - bufferBp);
  const defaultEnd = clusterEnd + bufferBp;

  // Viewport state (in bp)
  const [viewStart, setViewStart] = useState<number>(defaultStart);
  const [viewEnd, setViewEnd] = useState<number>(defaultEnd);

  // Pan state
  const [isDragging, setIsDragging] = useState<boolean>(false);
  const [dragStartX, setDragStartX] = useState<number>(0);
  const [dragStartView, setDragStartView] = useState<{ start: number; end: number }>({
    start: defaultStart,
    end: defaultEnd,
  });

  // Hover state
  const [hoveredGene, setHoveredGene] = useState<GeneFeature | null>(null);
  const [mousePos, setMousePos] = useState<{ x: number; y: number }>({ x: 0, y: 0 });

  // Reset viewport when BGC changes
  useEffect(() => {
    setViewStart(defaultStart);
    setViewEnd(defaultEnd);
  }, [bgc.consolidated_id]);

  // Keyboard navigation
  useEffect(() => {
    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.target instanceof HTMLInputElement || e.target instanceof HTMLTextAreaElement) return;

      if (e.key === '+' || e.key === '=') {
        handleZoom(0.75);
      } else if (e.key === '-' || e.key === '_') {
        handleZoom(1.33);
      } else if (e.key === ' ' || e.key === '0') {
        e.preventDefault();
        handleResetZoom();
      } else if (e.key === 'ArrowLeft' && onPrevBgc) {
        onPrevBgc();
      } else if (e.key === 'ArrowRight' && onNextBgc) {
        onNextBgc();
      }
    };

    window.addEventListener('keydown', handleKeyDown);
    return () => window.removeEventListener('keydown', handleKeyDown);
  }, [viewStart, viewEnd, onPrevBgc, onNextBgc]);

  const viewSpan = Math.max(1, viewEnd - viewStart);
  const canvasWidth = 980;

  // Coordinate mapper
  const bpToX = (bp: number) => {
    return ((bp - viewStart) / viewSpan) * canvasWidth;
  };

  const zoomFactor = clusterSpan / viewSpan;
  const isZoomedIn = zoomFactor >= 2.0;

  // Zoom function centered on midpoint
  const handleZoom = (factor: number) => {
    const mid = (viewStart + viewEnd) / 2;
    const newSpan = Math.max(1500, Math.min(clusterSpan * 4, viewSpan * factor));
    const newStart = Math.max(0, Math.round(mid - newSpan / 2));
    const newEnd = Math.round(newStart + newSpan);
    setViewStart(newStart);
    setViewEnd(newEnd);
  };

  const handleResetZoom = () => {
    setViewStart(defaultStart);
    setViewEnd(defaultEnd);
  };

  // Mouse pan handlers
  const handleMouseDown = (e: React.MouseEvent) => {
    setIsDragging(true);
    setDragStartX(e.clientX);
    setDragStartView({ start: viewStart, end: viewEnd });
  };

  const handleMouseMove = (e: React.MouseEvent) => {
    // Measure coordinates relative to the actual canvas box
    const canvasRect = canvasBoxRef.current?.getBoundingClientRect();
    if (canvasRect) {
      setMousePos({
        x: e.clientX - canvasRect.left,
        y: e.clientY - canvasRect.top,
      });
    }

    if (!isDragging) return;
    const dx = e.clientX - dragStartX;
    const bpDelta = (dx / canvasWidth) * (dragStartView.end - dragStartView.start);
    const newStart = Math.max(0, Math.round(dragStartView.start - bpDelta));
    const newEnd = Math.round(newStart + (dragStartView.end - dragStartView.start));
    setViewStart(newStart);
    setViewEnd(newEnd);
  };

  const handleMouseUp = () => {
    setIsDragging(false);
  };

  // Track Layout Positions
  const rulerY = 32;
  const comBgcTrackY = 80;
  const domainTrackY = isZoomedIn ? 145 : 125;
  const starshipTrackY = isZoomedIn ? 195 : 170;
  const toolTrackStartY = isZoomedIn ? 260 : 225;

  // Tool predictions
  const uniqueTools = Array.from(
    new Set((bgc.tool_predictions || []).map((t) => formatToolDisplayName(t.tool_name)))
  );
  const toolBarHeight = 16;
  const toolRowHeight = 24;
  const totalSvgHeight = toolTrackStartY + uniqueTools.length * toolRowHeight + 45;

  // Ruler ticks
  const ticks = calculateTicks(viewStart, viewEnd, 8);
  const isStarshipLinked = bgc.mobilome && bgc.mobilome.is_starship_linked;

  const currentBoxWidth = canvasBoxRef.current?.clientWidth || canvasWidth;
  const tooltipWidth = 330;
  const tooltipHeight = 190;
  const tooltipLeft = Math.max(12, Math.min(currentBoxWidth - tooltipWidth - 12, mousePos.x + 16));
  const tooltipTop = mousePos.y > 180 ? Math.max(10, mousePos.y - tooltipHeight - 10) : mousePos.y + 18;

  return (
    <div
      ref={containerRef}
      className={`rounded-2xl border bg-white/90 dark:bg-dark-900 shadow-sm dark:shadow-xl backdrop-blur-xs p-5 transition-all duration-500 select-none ${
        isStarshipLinked
          ? 'border-amber-500/50 shadow-[0_0_35px_-5px_rgba(245,158,11,0.2)] ring-1 ring-amber-500/30'
          : 'border-slate-200 dark:border-slate-800'
      }`}
    >
      {/* Top Banner & Controls */}
      <div className="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-3 mb-4 pb-3 border-b border-slate-200 dark:border-slate-800/80">
        <div>
          <div className="flex items-center gap-2.5 flex-wrap">
            <h2 className="text-lg sm:text-xl font-bold font-mono text-slate-900 dark:text-white tracking-tight">
              {bgc.consolidated_id}
            </h2>
            <span className="text-xs px-2.5 py-0.5 rounded-md bg-slate-100 dark:bg-dark-800 border border-slate-300 dark:border-slate-700 font-semibold text-cyan-700 dark:text-cyan-300">
              {bgc.consensus_class}
            </span>
            {bgc.gcf_id ? (
              <span className="text-xs px-2.5 py-0.5 rounded-md bg-purple-500/10 border border-purple-500/30 font-semibold font-mono text-purple-700 dark:text-purple-300 flex items-center gap-1 shadow-2xs">
                <Network className="w-3 h-3 text-purple-500" />
                <span>GCF: {bgc.gcf_id}</span>
              </span>
            ) : (
              <span className="text-xs px-2 py-0.5 rounded-md bg-slate-100 dark:bg-dark-800/80 border border-slate-300 dark:border-slate-700/60 font-mono text-slate-500 dark:text-slate-400">
                Singleton
              </span>
            )}
            <span className="text-xs font-mono text-slate-500 dark:text-slate-400">
              {bgc.scaffold}:{bgc.max_start.toLocaleString()} – {bgc.max_end.toLocaleString()} bp (
              {formatBp(clusterSpan)})
            </span>
          </div>

          {/* Starship Context Banner */}
          {isStarshipLinked && (
            <div className="mt-2 flex items-center gap-2 text-xs text-amber-800 dark:text-amber-300 bg-amber-500/10 border border-amber-500/30 px-3 py-1 rounded-lg">
              <Sparkles className="w-4 h-4 text-amber-500 dark:text-amber-400 animate-pulse" />
              <span className="font-semibold">
                🌟 Mobilome Dispersal Flag: Starship {bgc.mobilome.element_id}
              </span>
              {bgc.mobilome.captain_gene && (
                <span className="text-purple-700 dark:text-purple-300 hidden md:inline">
                  (Captain: {bgc.mobilome.captain_gene} | {bgc.mobilome.captain_family || 'Tyr-Recombinase'})
                </span>
              )}
            </div>
          )}
        </div>

        {/* Action Controls */}
        <div className="flex items-center gap-2 self-end sm:self-auto">
          <button
            onClick={() => handleZoom(0.75)}
            className="p-1.5 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-dark-800 hover:bg-slate-100 dark:hover:bg-dark-750 text-slate-700 dark:text-slate-300 hover:text-cyan-600 dark:hover:text-cyan-400 transition-colors shadow-xs cursor-pointer"
            title="Zoom In (+)"
          >
            <ZoomIn className="w-4 h-4" />
          </button>
          <button
            onClick={() => handleZoom(1.33)}
            className="p-1.5 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-dark-800 hover:bg-slate-100 dark:hover:bg-dark-750 text-slate-700 dark:text-slate-300 hover:text-cyan-600 dark:hover:text-cyan-400 transition-colors shadow-xs cursor-pointer"
            title="Zoom Out (-)"
          >
            <ZoomOut className="w-4 h-4" />
          </button>
          <button
            onClick={handleResetZoom}
            className="p-1.5 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-dark-800 hover:bg-slate-100 dark:hover:bg-dark-750 text-slate-700 dark:text-slate-300 hover:text-cyan-600 dark:hover:text-cyan-400 transition-colors shadow-xs cursor-pointer"
            title="Reset Zoom (Space)"
          >
            <RotateCcw className="w-4 h-4" />
          </button>
          <ExportButton
            targetRef={svgRef}
            filename={`${bgc.consolidated_id}_multitrack`}
            size="sm"
            title={`Consolidated BGC Architecture: ${bgc.consolidated_id} (${bgc.consensus_class})`}
            subtitle={`Scaffold: ${bgc.scaffold} (${bgc.max_start.toLocaleString()} – ${bgc.max_end.toLocaleString()} bp, ${formatBp(clusterSpan)}) • Consensus: ${bgc.consensus_tier || 'High'} (${uniqueTools.length} Tools)`}
            metadata="FungiBGC-View Multi-Track"
            legend={[
              { label: 'Core Biosynthetic', color: '#6366f1' },
              { label: 'Additional / Tailoring', color: '#06b6d4' },
              { label: 'Transport / Efflux', color: '#f59e0b' },
              { label: 'Regulator / TF', color: '#10b981' },
              { label: 'Resistance', color: '#ec4899' },
              { label: 'Other / Unknown', color: '#64748b' },
              ...(isStarshipLinked ? [{ label: 'Starship Mobilome (starfish)', color: '#f59e0b' }] : []),
            ]}
          />
        </div>
      </div>

      {/* Mini-Map Strip */}
      <div className="mb-4">
        <MiniMap
          totalStart={defaultStart}
          totalEnd={defaultEnd}
          viewStart={viewStart}
          viewEnd={viewEnd}
          genes={bgc.genes}
          onSeek={(s, e) => {
            setViewStart(s);
            setViewEnd(e);
          }}
          width={canvasWidth}
        />
      </div>

      {/* Main Interactive SVG Canvas */}
      <div
        ref={canvasBoxRef}
        className={`relative rounded-xl bg-slate-50 dark:bg-dark-950 border border-slate-200 dark:border-slate-800/80 cursor-grab ${
          isDragging ? 'cursor-grabbing' : ''
        }`}
        onMouseDown={handleMouseDown}
        onMouseMove={handleMouseMove}
        onMouseUp={handleMouseUp}
        onMouseLeave={handleMouseUp}
      >
        <svg
          ref={svgRef}
          width="100%"
          height={totalSvgHeight}
          viewBox={`0 0 ${canvasWidth} ${totalSvgHeight}`}
          className="select-none font-sans overflow-visible"
        >
          {/* Canvas Background Rect */}
          <rect
            x={0}
            y={0}
            width={canvasWidth}
            height={totalSvgHeight}
            className="fill-white dark:fill-[#06090e]"
          />

          {/* Genomic Ruler Track */}
          <g>
            <line
              x1={0}
              y1={rulerY}
              x2={canvasWidth}
              y2={rulerY}
              className="stroke-slate-300 dark:stroke-slate-700"
              strokeWidth={1.5}
            />
            {ticks.map((t) => {
              const tx = bpToX(t.pos);
              if (tx < 0 || tx > canvasWidth) return null;
              return (
                <g key={t.pos}>
                  <line
                    x1={tx}
                    y1={rulerY - 5}
                    x2={tx}
                    y2={rulerY + 5}
                    className="stroke-slate-400 dark:stroke-slate-600"
                    strokeWidth={1}
                  />
                  <text
                    x={tx}
                    y={rulerY - 9}
                    textAnchor="middle"
                    className="fill-slate-600 dark:fill-slate-400 font-mono text-xs"
                  >
                    {t.label}
                  </text>
                </g>
              );
            })}
          </g>

          {/* Track 1 Label: Consolidated comBGC CDS Arrows */}
          <text
            x={12}
            y={comBgcTrackY - 14}
            className="fill-slate-700 dark:fill-slate-300 font-bold text-xs uppercase tracking-wider"
          >
            Track 1: Consolidated comBGC Architecture
          </text>
          <line
            x1={10}
            y1={comBgcTrackY}
            x2={canvasWidth - 10}
            y2={comBgcTrackY}
            className="stroke-slate-200 dark:stroke-slate-800"
            strokeWidth={1}
            strokeDasharray="3 3"
          />

          {/* CASSIS Refined Boundary Bracket */}
          {bgc.cassis_boundaries && (
            <g>
              {(() => {
                const cx1 = bpToX(bgc.cassis_boundaries[0]);
                const cx2 = bpToX(bgc.cassis_boundaries[1]);
                return (
                  <>
                    <rect
                      x={cx1}
                      y={comBgcTrackY - 26}
                      width={Math.max(4, cx2 - cx1)}
                      height={40}
                      fill="rgba(244, 63, 94, 0.08)"
                      stroke="#f43f5e"
                      strokeWidth={1.5}
                      strokeDasharray="4 3"
                      rx={6}
                    />
                    <text
                      x={(cx1 + cx2) / 2}
                      y={comBgcTrackY - 30}
                      textAnchor="middle"
                      className="fill-rose-500 dark:fill-rose-400 font-mono text-xs font-bold"
                    >
                      CASSIS Co-regulated Island [{formatBp(bgc.cassis_boundaries[1] - bgc.cassis_boundaries[0])}]
                    </text>
                  </>
                );
              })()}
            </g>
          )}

          {/* CDS Directed Arrow Glyphs */}
          <g>
            {bgc.genes.map((gene) => {
              const gx1 = bpToX(gene.start);
              const gx2 = bpToX(gene.end);
              const xLeft = Math.min(gx1, gx2);
              const xRight = Math.max(gx1, gx2);
              const w = Math.max(12, xRight - xLeft);
              const strand = gene.strand || 1;
              const arrowHeight = 22;
              const headWidth = Math.min(10, w * 0.35);
              const y = comBgcTrackY - arrowHeight / 2;

              const roleCol = getGeneRoleColor(gene);
              const isSelected = selectedGene?.locus_tag === gene.locus_tag;
              const isHovered = hoveredGene?.locus_tag === gene.locus_tag;

              // Polygon path for directed arrow
              let pathData = '';
              if (strand === 1) {
                pathData = `
                  M ${xLeft} ${y}
                  L ${xRight - headWidth} ${y}
                  L ${xRight} ${y + arrowHeight / 2}
                  L ${xRight - headWidth} ${y + arrowHeight}
                  L ${xLeft} ${y + arrowHeight}
                  Z
                `;
              } else {
                pathData = `
                  M ${xRight} ${y}
                  L ${xLeft + headWidth} ${y}
                  L ${xLeft} ${y + arrowHeight / 2}
                  L ${xLeft + headWidth} ${y + arrowHeight}
                  L ${xRight} ${y + arrowHeight}
                  Z
                `;
              }

              return (
                <g
                  key={gene.locus_tag}
                  onClick={(e) => {
                    e.stopPropagation();
                    onSelectGene(gene);
                  }}
                  onMouseEnter={() => setHoveredGene(gene)}
                  onMouseLeave={() => setHoveredGene(null)}
                  className="cursor-pointer"
                >
                  <path
                    d={pathData}
                    fill={roleCol.bg}
                    stroke={isSelected ? '#0f172a' : isHovered ? '#38bdf8' : roleCol.border}
                    strokeWidth={isSelected ? 2.5 : 1}
                    className="transition-all duration-150 hover:brightness-110"
                    filter={isSelected || isHovered ? 'drop-shadow(0 0 6px rgba(6,182,212,0.5))' : 'none'}
                  />

                  {/* Gene Locus Tag Text (shown if wide enough) */}
                  {w >= 36 && (
                    <text
                      x={xLeft + w / 2 - (strand === 1 ? headWidth / 4 : -headWidth / 4)}
                      y={y + arrowHeight / 2 + 4}
                      textAnchor="middle"
                      className="fill-white font-mono text-xs font-semibold pointer-events-none"
                    >
                      {gene.gene_name || gene.locus_tag.replace('GENE_', '')}
                    </text>
                  )}
                </g>
              );
            })}
          </g>

          {/* Track 2: starfish Mobilome Track */}
          <text
            x={12}
            y={starshipTrackY - 14}
            className="fill-amber-600 dark:fill-amber-400 font-bold text-xs uppercase tracking-wider"
          >
            Track 2: starfish Mobilome Context (Starship Transposons & TIRs)
          </text>
          <line
            x1={10}
            y1={starshipTrackY}
            x2={canvasWidth - 10}
            y2={starshipTrackY}
            className="stroke-slate-200 dark:stroke-slate-800"
            strokeWidth={1}
            strokeDasharray="3 3"
          />

          {isStarshipLinked && (
            <g>
              {(() => {
                const tirStart = bgc.mobilome.tir_boundaries ? bgc.mobilome.tir_boundaries[0] : bgc.max_start - 10000;
                const tirEnd = bgc.mobilome.tir_boundaries ? bgc.mobilome.tir_boundaries[1] : bgc.max_end + 10000;
                const sx1 = bpToX(tirStart);
                const sx2 = bpToX(tirEnd);
                const sw = Math.max(20, sx2 - sx1);

                return (
                  <>
                    {/* Starship Outer Bracket / Shading */}
                    <rect
                      x={sx1}
                      y={starshipTrackY - 10}
                      width={sw}
                      height={20}
                      rx={5}
                      fill="rgba(245, 158, 11, 0.12)"
                      stroke="#f59e0b"
                      strokeWidth={1.5}
                      strokeDasharray="5 3"
                    />

                    {/* Flanking TIR Markers */}
                    <polygon
                      points={`${sx1},${starshipTrackY - 12} ${sx1 + 8},${starshipTrackY} ${sx1},${starshipTrackY + 12}`}
                      fill="#fbbf24"
                    />
                    <text
                      x={sx1 + 12}
                      y={starshipTrackY + 4}
                      className="fill-amber-700 dark:fill-amber-300 font-mono text-xs font-bold"
                    >
                      5'-TIR
                    </text>

                    <polygon
                      points={`${sx2},${starshipTrackY - 12} ${sx2 - 8},${starshipTrackY} ${sx2},${starshipTrackY + 12}`}
                      fill="#fbbf24"
                    />
                    <text
                      x={sx2 - 44}
                      y={starshipTrackY + 4}
                      className="fill-amber-700 dark:fill-amber-300 font-mono text-xs font-bold"
                    >
                      3'-TIR
                    </text>

                    {/* Center Mobilome Label */}
                    <text
                      x={(sx1 + sx2) / 2}
                      y={starshipTrackY + 4}
                      textAnchor="middle"
                      className="fill-amber-800 dark:fill-amber-200 font-sans text-xs font-bold tracking-wide"
                    >
                      Starship {bgc.mobilome.element_id || 'Element'} ({formatBp(tirEnd - tirStart)})
                    </text>
                  </>
                );
              })()}
            </g>
          )}

          {/* Track 3: Tool Prediction Interval Range Bars */}
          <text
            x={12}
            y={toolTrackStartY - 14}
            className="fill-cyan-700 dark:fill-cyan-400 font-bold text-xs uppercase tracking-wider"
          >
            Track 3: Individual Tool Boundary Comparison ({uniqueTools.length} tools)
          </text>
          <line
            x1={10}
            y1={toolTrackStartY}
            x2={canvasWidth - 10}
            y2={toolTrackStartY}
            className="stroke-slate-200 dark:stroke-slate-800"
            strokeWidth={1}
            strokeDasharray="3 3"
          />

          <g>
            {uniqueTools.map((toolName, tIdx) => {
              const ty = toolTrackStartY + tIdx * toolRowHeight + 6;
              const toolColor = TOOL_COLORS[toolName] || '#06b6d4';
              const preds = (bgc.tool_predictions || []).filter(
                (t) => formatToolDisplayName(t.tool_name) === toolName
              );

              return (
                <g key={toolName}>
                  {/* Tool Label */}
                  <text
                    x={14}
                    y={ty + toolBarHeight / 2 + 4}
                    className="fill-slate-700 dark:fill-slate-300 font-mono text-xs font-semibold"
                  >
                    {toolName}
                  </text>

                  {/* Horizontal Range Bars */}
                  {preds.map((p, pIdx) => {
                    const px1 = bpToX(p.start);
                    const px2 = bpToX(p.end);
                    const pw = Math.max(4, px2 - px1);

                    return (
                      <g key={pIdx}>
                        <rect
                          x={px1}
                          y={ty}
                          width={pw}
                          height={toolBarHeight}
                          rx={3}
                          fill={toolColor}
                          fillOpacity={0.85}
                          stroke="#ffffff"
                          strokeWidth={1}
                        />
                        {pw > 60 && (
                          <text
                            x={px1 + pw / 2}
                            y={ty + toolBarHeight / 2 + 4}
                            textAnchor="middle"
                            className="fill-white font-mono text-xs font-semibold pointer-events-none"
                          >
                            {p.raw_class} {p.score ? `(${p.score.toFixed(2)})` : ''}
                          </text>
                        )}
                      </g>
                    );
                  })}
                </g>
              );
            })}
          </g>
        </svg>

        {/* Rich Hover Popover - Positioned Smartly with Zero Clipping */}
        {hoveredGene && (
          <div
            className="absolute z-50 pointer-events-none bg-white/98 dark:bg-dark-900/98 border border-slate-200 dark:border-slate-700 rounded-xl p-3.5 shadow-2xl backdrop-blur-md max-w-sm text-xs text-slate-800 dark:text-slate-200 animate-in fade-in zoom-in-95 duration-75"
            style={{
              left: tooltipLeft,
              top: tooltipTop,
            }}
          >
            <div className="flex items-center justify-between gap-2 border-b border-slate-200 dark:border-slate-800 pb-2 mb-2">
              <span className="font-mono font-bold text-cyan-600 dark:text-cyan-300 text-sm">
                {hoveredGene.gene_name || hoveredGene.locus_tag}
              </span>
              <span
                className="px-2 py-0.5 rounded text-xs font-semibold text-white shadow-xs"
                style={{ backgroundColor: getGeneRoleColor(hoveredGene).bg }}
              >
                {getGeneRoleColor(hoveredGene).label}
              </span>
            </div>

            <div className="space-y-1.5 font-sans text-xs">
              <div>
                <span className="text-slate-500 dark:text-slate-400 font-medium">Product: </span>
                <span className="text-slate-800 dark:text-slate-200 font-medium">
                  {hoveredGene.product || 'Uncharacterized protein'}
                </span>
              </div>
              <div className="font-mono text-slate-700 dark:text-slate-300">
                <span className="text-slate-500 dark:text-slate-400 font-sans">Coordinates: </span>
                {hoveredGene.start.toLocaleString()} – {hoveredGene.end.toLocaleString()} bp (Strand:{' '}
                {hoveredGene.strand > 0 ? '+' : '-'})
              </div>
              {hoveredGene.ec_numbers && hoveredGene.ec_numbers.length > 0 && (
                <div>
                  <span className="text-slate-500 dark:text-slate-400 font-medium">EC Number: </span>
                  <span className="text-emerald-600 dark:text-emerald-400 font-mono font-medium">
                    {hoveredGene.ec_numbers.join(', ')}
                  </span>
                </div>
              )}
              {hoveredGene.pfam && hoveredGene.pfam.length > 0 && (
                <div>
                  <span className="text-slate-500 dark:text-slate-400 font-medium">Pfam: </span>
                  <span className="text-purple-600 dark:text-purple-300 font-mono">
                    {hoveredGene.pfam.join(', ')}
                  </span>
                </div>
              )}
              {hoveredGene.cazyme && hoveredGene.cazyme.length > 0 && (
                <div>
                  <span className="text-slate-500 dark:text-slate-400 font-medium">CAZyme: </span>
                  <span className="text-amber-600 dark:text-amber-400 font-mono font-medium">
                    {hoveredGene.cazyme.join(', ')}
                  </span>
                </div>
              )}
              {hoveredGene.secreted && hoveredGene.secreted.length > 0 && (
                <div>
                  <span className="text-slate-500 dark:text-slate-400 font-medium">Secreted: </span>
                  <span className="text-pink-600 dark:text-pink-400 font-mono">
                    {hoveredGene.secreted.join(', ')}
                  </span>
                </div>
              )}
            </div>
          </div>
        )}
      </div>

      {/* Legend & Navigation Helper Bar */}
      <div className="mt-4 flex flex-wrap items-center justify-between gap-4 pt-3 border-t border-slate-200 dark:border-slate-800/80 text-xs">
        {/* Enzymatic Role Legend */}
        <div className="flex flex-wrap items-center gap-3">
          <span className="text-slate-500 dark:text-slate-400 font-bold uppercase tracking-wider text-xs">
            Legend:
          </span>
          {Object.entries(ROLE_COLORS)
            .filter(([k]) => ['core', 'tailoring', 'transport', 'regulator', 'other'].includes(k))
            .map(([role, cfg]) => (
              <div key={role} className="flex items-center gap-1.5">
                <span className="w-3.5 h-3.5 rounded-sm" style={{ backgroundColor: cfg.bg }} />
                <span className="text-slate-700 dark:text-slate-300 text-xs font-medium">{cfg.label}</span>
              </div>
            ))}
        </div>

        {/* Keyboard navigation tip */}
        <div className="flex items-center gap-2 text-xs text-slate-500 font-mono">
          <span>Shortcuts:</span>
          <span className="px-2 py-0.5 rounded-md bg-slate-100 dark:bg-dark-950 border border-slate-300 dark:border-slate-800 text-slate-700 dark:text-slate-300">
            Drag pan
          </span>
          <span className="px-2 py-0.5 rounded-md bg-slate-100 dark:bg-dark-950 border border-slate-300 dark:border-slate-800 text-slate-700 dark:text-slate-300">
            + / - Zoom
          </span>
          <span className="px-2 py-0.5 rounded-md bg-slate-100 dark:bg-dark-950 border border-slate-300 dark:border-slate-800 text-slate-700 dark:text-slate-300">
            Space Reset
          </span>
          <span className="px-2 py-0.5 rounded-md bg-slate-100 dark:bg-dark-950 border border-slate-300 dark:border-slate-800 text-slate-700 dark:text-slate-300">
            ← / → Next
          </span>
        </div>
      </div>
    </div>
  );
};
