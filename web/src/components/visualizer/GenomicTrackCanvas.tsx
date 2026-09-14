import React, { useState, useRef, useEffect, useMemo, useCallback } from 'react';
import {
  ZoomIn,
  ZoomOut,
  RotateCcw,
  Sparkles,
  Layers,
  Network,
} from 'lucide-react';
import { ConsolidatedBGC, GeneFeature, ToolEvidence } from '../../types/bgc';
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

// ---------------------------------------------------------------------------
// Memoized Subcomponents to Prevent Unnecessary Re-Renders
// ---------------------------------------------------------------------------

interface GeneArrowProps {
  gene: GeneFeature;
  bpToX: (bp: number) => number;
  trackY: number;
  isSelected: boolean;
  isHovered: boolean;
  onSelect: (gene: GeneFeature) => void;
  onHover: (gene: GeneFeature | null) => void;
}

const GeneArrow: React.FC<GeneArrowProps> = React.memo(
  ({ gene, bpToX, trackY, isSelected, isHovered, onSelect, onHover }) => {
    const gx1 = bpToX(gene.start);
    const gx2 = bpToX(gene.end);
    const xLeft = Math.min(gx1, gx2);
    const xRight = Math.max(gx1, gx2);
    const w = Math.max(12, xRight - xLeft);
    const strand = gene.strand || 1;
    const arrowHeight = 22;
    const headWidth = Math.min(10, w * 0.35);
    const y = trackY - arrowHeight / 2;

    const roleCol = getGeneRoleColor(gene);

    const pathData =
      strand === 1
        ? `M ${xLeft} ${y} L ${xRight - headWidth} ${y} L ${xRight} ${
            y + arrowHeight / 2
          } L ${xRight - headWidth} ${y + arrowHeight} L ${xLeft} ${
            y + arrowHeight
          } Z`
        : `M ${xRight} ${y} L ${xLeft + headWidth} ${y} L ${xLeft} ${
            y + arrowHeight / 2
          } L ${xLeft + headWidth} ${y + arrowHeight} L ${xRight} ${
            y + arrowHeight
          } Z`;

    return (
      <g
        onClick={(e) => {
          e.stopPropagation();
          onSelect(gene);
        }}
        onMouseEnter={() => onHover(gene)}
        onMouseLeave={() => onHover(null)}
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
      </g>
    );
  }
);
GeneArrow.displayName = 'GeneArrow';

interface RulerTrackProps {
  ticks: Array<{ pos: number; label: string }>;
  bpToX: (bp: number) => number;
  rulerY: number;
  canvasWidth: number;
}

const RulerTrack: React.FC<RulerTrackProps> = React.memo(
  ({ ticks, bpToX, rulerY, canvasWidth }) => (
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
  )
);
RulerTrack.displayName = 'RulerTrack';

interface ToolEvidenceTrackProps {
  uniqueTools: string[];
  toolPredictions: ToolEvidence[];
  bpToX: (bp: number) => number;
  trackStartY: number;
  rowHeight: number;
  barHeight: number;
}

const ToolEvidenceTrack: React.FC<ToolEvidenceTrackProps> = React.memo(
  ({ uniqueTools, toolPredictions, bpToX, trackStartY, rowHeight, barHeight }) => (
    <g>
      {uniqueTools.map((toolName, tIdx) => {
        const ty = trackStartY + tIdx * rowHeight + 6;
        const toolColor = TOOL_COLORS[toolName] || '#06b6d4';
        const preds = toolPredictions.filter(
          (t) => formatToolDisplayName(t.tool_name) === toolName
        );

        return (
          <g key={toolName}>
            <text
              x={14}
              y={ty + barHeight / 2 + 4}
              className="fill-slate-700 dark:fill-slate-300 font-mono text-xs font-semibold"
            >
              {toolName}
            </text>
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
                    height={barHeight}
                    rx={3}
                    fill={toolColor}
                    fillOpacity={0.85}
                    stroke="#ffffff"
                    strokeWidth={1}
                  />
                  {pw > 60 && (
                    <text
                      x={px1 + pw / 2}
                      y={ty + barHeight / 2 + 4}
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
  )
);
ToolEvidenceTrack.displayName = 'ToolEvidenceTrack';

// ---------------------------------------------------------------------------
// Main Component
// ---------------------------------------------------------------------------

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
  const rafIdRef = useRef<number | null>(null);

  // Buffer around BGC coordinates
  const clusterStart = bgc.max_start;
  const clusterEnd = bgc.max_end;
  const clusterSpan = Math.max(1, clusterEnd - clusterStart);
  const bufferBp = Math.max(2000, Math.round(clusterSpan * 0.1));

  const totalStart = Math.max(0, clusterStart - bufferBp);
  const totalEnd = clusterEnd + bufferBp;
  const totalSpan = totalEnd - totalStart;

  const canvasWidth = 980;

  // Labeled genes on Track 1 (locus_tag is shown for non-Unknown genes)
  const labeledGenes = useMemo(
    () => bgc.genes.filter((g) => getGeneRoleColor(g).label !== 'Unknown'),
    [bgc.genes]
  );

  // Compute standard viewport so that labeled genes are wide enough to fit their locus_tag at standard zoom
  const { standardStart, standardEnd } = useMemo(() => {
    if (labeledGenes.length === 0) {
      return { standardStart: totalStart, standardEnd: totalEnd };
    }

    // Required width in pixels for a locus tag: ~6.2px per char + 18px margin
    // We compute the allowable viewport span for each gene to fit its label comfortably
    const allowableSpans = labeledGenes
      .map((g) => {
        const geneSpan = Math.max(300, Math.abs(g.end - g.start));
        const neededWidth = g.locus_tag.length * 6.2 + 18;
        return (geneSpan / neededWidth) * canvasWidth;
      })
      .sort((a, b) => a - b);

    // Use a robust percentile (25th percentile) so typical genes fit without extreme exon fragments
    const targetSpan = allowableSpans[Math.floor(allowableSpans.length * 0.25)] || totalSpan;

    // If the entire cluster already fits labels without zooming, display full cluster
    if (targetSpan >= totalSpan) {
      return { standardStart: totalStart, standardEnd: totalEnd };
    }

    // Otherwise zoom into standardSpan, centered on the core biosynthetic or labeled genes
    const standardSpan = Math.max(8000, Math.min(totalSpan, Math.round(targetSpan)));

    const coreGenes = labeledGenes.filter((g) => g.is_core || getGeneRoleColor(g).label === 'Core Biosynthetic');
    const focalGenes = coreGenes.length > 0 ? coreGenes : labeledGenes;
    const fStart = Math.min(...focalGenes.map((g) => g.start));
    const fEnd = Math.max(...focalGenes.map((g) => g.end));
    const focalMid = Math.round((fStart + fEnd) / 2);

    let start = Math.max(0, Math.round(focalMid - standardSpan / 2));
    let end = start + standardSpan;

    if (end > totalEnd) {
      end = totalEnd;
      start = Math.max(0, end - standardSpan);
    }
    if (start < totalStart) {
      start = totalStart;
      end = start + standardSpan;
    }

    return { standardStart: start, standardEnd: end };
  }, [labeledGenes, totalStart, totalEnd, totalSpan, canvasWidth]);

  // Viewport state (single unified object to halve re-renders)
  const [viewport, setViewport] = useState<{ start: number; end: number }>({
    start: standardStart,
    end: standardEnd,
  });

  // Pan state
  const [isDragging, setIsDragging] = useState<boolean>(false);
  const [dragStartX, setDragStartX] = useState<number>(0);
  const [dragStartView, setDragStartView] = useState<{ start: number; end: number }>({
    start: standardStart,
    end: standardEnd,
  });

  // Hover state
  const [hoveredGene, setHoveredGene] = useState<GeneFeature | null>(null);
  const [mousePos, setMousePos] = useState<{ x: number; y: number }>({ x: 0, y: 0 });

  // Reset viewport when BGC or standard viewport changes
  useEffect(() => {
    setViewport({ start: standardStart, end: standardEnd });
  }, [bgc.consolidated_id, standardStart, standardEnd]);

  const viewSpan = Math.max(1, viewport.end - viewport.start);

  // Memoized coordinate mapper
  const bpToX = useCallback(
    (bp: number) => {
      return ((bp - viewport.start) / viewSpan) * canvasWidth;
    },
    [viewport.start, viewSpan, canvasWidth]
  );

  const zoomFactor = clusterSpan / viewSpan;
  const isZoomedIn = zoomFactor >= 2.0;

  // Zoom function centered on midpoint
  const handleZoom = useCallback(
    (factor: number) => {
      const mid = (viewport.start + viewport.end) / 2;
      const newSpan = Math.max(1500, Math.min(clusterSpan * 4, viewSpan * factor));
      const newStart = Math.max(0, Math.round(mid - newSpan / 2));
      const newEnd = Math.round(newStart + newSpan);
      setViewport({ start: newStart, end: newEnd });
    },
    [viewport.start, viewport.end, clusterSpan, viewSpan]
  );

  const handleResetZoom = useCallback(() => {
    setViewport({ start: standardStart, end: standardEnd });
  }, [standardStart, standardEnd]);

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
  }, [handleZoom, handleResetZoom, onPrevBgc, onNextBgc]);

  // Mouse pan handlers with requestAnimationFrame throttling
  const handleMouseDown = (e: React.MouseEvent) => {
    setIsDragging(true);
    setDragStartX(e.clientX);
    setDragStartView({ start: viewport.start, end: viewport.end });
  };

  const handleMouseMove = (e: React.MouseEvent) => {
    const canvasRect = canvasBoxRef.current?.getBoundingClientRect();
    if (canvasRect) {
      setMousePos({
        x: e.clientX - canvasRect.left,
        y: e.clientY - canvasRect.top,
      });
    }

    if (!isDragging) return;

    if (rafIdRef.current !== null) {
      cancelAnimationFrame(rafIdRef.current);
    }

    const clientX = e.clientX;
    rafIdRef.current = requestAnimationFrame(() => {
      const dx = clientX - dragStartX;
      const currentSpan = dragStartView.end - dragStartView.start;
      const bpDelta = (dx / canvasWidth) * currentSpan;
      const newStart = Math.max(0, Math.round(dragStartView.start - bpDelta));
      const newEnd = Math.round(newStart + currentSpan);
      setViewport({ start: newStart, end: newEnd });
    });
  };

  const handleMouseUp = () => {
    setIsDragging(false);
    if (rafIdRef.current !== null) {
      cancelAnimationFrame(rafIdRef.current);
      rafIdRef.current = null;
    }
  };

  // Track Layout Positions
  const rulerY = 32;
  const comBgcTrackY = 80;
  const starshipTrackY = isZoomedIn ? 195 : 170;
  const toolTrackStartY = isZoomedIn ? 260 : 225;

  // Tool predictions memoized
  const uniqueTools = useMemo(
    () =>
      Array.from(
        new Set((bgc.tool_predictions || []).map((t) => formatToolDisplayName(t.tool_name)))
      ),
    [bgc.tool_predictions]
  );

  const toolBarHeight = 16;
  const toolRowHeight = 24;
  const totalSvgHeight = toolTrackStartY + uniqueTools.length * toolRowHeight + 45;

  // Ruler ticks memoized
  const ticks = useMemo(
    () => calculateTicks(viewport.start, viewport.end, 8),
    [viewport.start, viewport.end]
  );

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
      {/* Top Header / View Controls */}
      <div className="flex flex-wrap items-center justify-between gap-4 mb-4 pb-3 border-b border-slate-100 dark:border-slate-800/80">
        <div>
          <div className="flex items-center gap-2.5">
            <span className="font-mono text-base sm:text-lg font-bold text-slate-900 dark:text-slate-100">
              {bgc.consolidated_id}
            </span>
            <span className="px-2 py-0.5 rounded-full text-xs font-semibold bg-cyan-500/10 text-cyan-600 dark:text-cyan-400 border border-cyan-500/20">
              {bgc.consensus_class}
            </span>
            {isStarshipLinked && (
              <span className="flex items-center gap-1 px-2.5 py-0.5 rounded-full text-xs font-semibold bg-amber-500/15 text-amber-600 dark:text-amber-400 border border-amber-500/30 shadow-xs animate-pulse">
                <Sparkles className="w-3 h-3 text-amber-500" />
                <span>Starship Mobilome Cargo</span>
              </span>
            )}
          </div>
          <p className="text-xs text-slate-500 dark:text-slate-400 mt-1 font-mono">
            {bgc.scaffold}:{bgc.max_start.toLocaleString()}–{bgc.max_end.toLocaleString()} bp (
            {formatBp(clusterSpan)}) • {bgc.genes.length} Genes
          </p>
        </div>

        {/* Action Buttons: Zoom, Reset, Export */}
        <div className="flex items-center gap-2">
          <div className="flex items-center rounded-lg border border-slate-300 dark:border-slate-700/80 bg-slate-50 dark:bg-dark-800 p-0.5">
            <button
              onClick={() => handleZoom(0.75)}
              className="p-1.5 hover:bg-white dark:hover:bg-dark-700 text-slate-600 dark:text-slate-300 rounded-md transition-colors cursor-pointer"
              title="Zoom In (+)"
            >
              <ZoomIn className="w-4 h-4" />
            </button>
            <button
              onClick={() => handleZoom(1.33)}
              className="p-1.5 hover:bg-white dark:hover:bg-dark-700 text-slate-600 dark:text-slate-300 rounded-md transition-colors cursor-pointer"
              title="Zoom Out (-)"
            >
              <ZoomOut className="w-4 h-4" />
            </button>
            <button
              onClick={handleResetZoom}
              className="p-1.5 hover:bg-white dark:hover:bg-dark-700 text-slate-600 dark:text-slate-300 rounded-md transition-colors cursor-pointer"
              title="Reset Zoom (Space)"
            >
              <RotateCcw className="w-4 h-4" />
            </button>
          </div>

          <ExportButton
            targetRef={svgRef}
            filename={`${bgc.consolidated_id}_multitrack`}
            size="sm"
            title={`Consolidated BGC Architecture: ${bgc.consolidated_id} (${bgc.consensus_class})`}
            subtitle={`Scaffold: ${bgc.scaffold} (${bgc.max_start.toLocaleString()} – ${bgc.max_end.toLocaleString()} bp, ${formatBp(
              clusterSpan
            )}) • Consensus: ${bgc.consensus_tier || 'High'} (${uniqueTools.length} Tools)`}
            metadata="FunSuite-BGC-Map Multi-Track"
            legend={[
              { label: 'Core Biosynthetic', color: '#6366f1' },
              { label: 'Additional / Tailoring', color: '#06b6d4' },
              { label: 'Transport / Efflux', color: '#f59e0b' },
              { label: 'Regulator / TF', color: '#10b981' },
              { label: 'Resistance', color: '#ec4899' },
              { label: 'Unknown', color: '#64748b' },
              ...(isStarshipLinked
                ? [{ label: 'Starship Mobilome (starfish)', color: '#f59e0b' }]
                : []),
            ]}
          />
        </div>
      </div>

      {/* Mini-Map Strip */}
      <div className="mb-4">
        <MiniMap
          totalStart={totalStart}
          totalEnd={totalEnd}
          viewStart={viewport.start}
          viewEnd={viewport.end}
          genes={bgc.genes}
          onSeek={(s, e) => {
            setViewport({ start: s, end: e });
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
          <RulerTrack
            ticks={ticks}
            bpToX={bpToX}
            rulerY={rulerY}
            canvasWidth={canvasWidth}
          />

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
                      CASSIS Co-regulated Island [
                      {formatBp(bgc.cassis_boundaries[1] - bgc.cassis_boundaries[0])}]
                    </text>
                  </>
                );
              })()}
            </g>
          )}

          {/* Track 1: Consolidated Gene Features (CDS Arrows) */}
          <g>
            {bgc.genes.map((gene) => (
              <GeneArrow
                key={gene.locus_tag}
                gene={gene}
                bpToX={bpToX}
                trackY={comBgcTrackY}
                isSelected={selectedGene?.locus_tag === gene.locus_tag}
                isHovered={hoveredGene?.locus_tag === gene.locus_tag}
                onSelect={onSelectGene}
                onHover={setHoveredGene}
              />
            ))}
          </g>

          {/* Track 1 Locus Tag Labels - Guaranteed Always in the Front (Occulted for Unknown genes), fitted inside respective genes */}
          <g className="pointer-events-none select-none">
            {bgc.genes.map((gene) => {
              const role = getGeneRoleColor(gene);
              if (role.label === 'Unknown') return null;

              const gx1 = bpToX(gene.start);
              const gx2 = bpToX(gene.end);
              const xLeft = Math.min(gx1, gx2);
              const xRight = Math.max(gx1, gx2);
              const w = Math.max(12, xRight - xLeft);
              const strand = gene.strand || 1;
              const arrowHeight = 22;
              const headWidth = Math.min(10, w * 0.35);
              const isSel = selectedGene?.locus_tag === gene.locus_tag;
              const isHov = hoveredGene?.locus_tag === gene.locus_tag;
              const cx = xLeft + w / 2 - (strand === 1 ? headWidth / 4 : -headWidth / 4);
              const cy = comBgcTrackY + 4;

              if (cx < -50 || cx > canvasWidth + 50) return null;

              // Fit text inside available body width of arrow
              const availableWidth = Math.max(8, w - headWidth - 4);
              const maxFontSize = isSel || isHov ? 11 : 10;
              const minFontSize = 6.5;
              const charWidthRatio = 0.58;
              const naturalTextWidth = gene.locus_tag.length * (maxFontSize * charWidthRatio);
              const fitsAtMax = naturalTextWidth <= availableWidth;
              const calcFontSize = fitsAtMax
                ? maxFontSize
                : Math.max(
                    minFontSize,
                    Math.min(maxFontSize, availableWidth / (gene.locus_tag.length * charWidthRatio))
                  );
              const currentTextWidth = gene.locus_tag.length * (calcFontSize * charWidthRatio);
              const needsCompress = currentTextWidth > availableWidth;

              return (
                <text
                  key={`lbl_${gene.locus_tag}`}
                  x={cx}
                  y={cy}
                  textAnchor="middle"
                  dominantBaseline="central"
                  fontSize={calcFontSize.toFixed(1)}
                  fontWeight={isSel || isHov ? '800' : '700'}
                  fontFamily="'JetBrains Mono', Menlo, monospace"
                  className="fill-white drop-shadow-[0_1px_2px_rgba(0,0,0,0.9)]"
                  textLength={needsCompress ? availableWidth : undefined}
                  lengthAdjust="spacingAndGlyphs"
                >
                  {gene.locus_tag}
                </text>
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
                const tirStart = bgc.mobilome.tir_boundaries
                  ? bgc.mobilome.tir_boundaries[0]
                  : bgc.max_start - 10000;
                const tirEnd = bgc.mobilome.tir_boundaries
                  ? bgc.mobilome.tir_boundaries[1]
                  : bgc.max_end + 10000;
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
                      points={`${sx1},${starshipTrackY - 12} ${sx1 + 8},${starshipTrackY} ${sx1},${
                        starshipTrackY + 12
                      }`}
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
                      points={`${sx2},${starshipTrackY - 12} ${sx2 - 8},${starshipTrackY} ${sx2},${
                        starshipTrackY + 12
                      }`}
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
                      className="fill-amber-800 dark:fill-amber-200 font-mono text-xs font-bold tracking-wide"
                    >
                      {bgc.mobilome.element_id || 'Element'}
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

          <ToolEvidenceTrack
            uniqueTools={uniqueTools}
            toolPredictions={bgc.tool_predictions || []}
            bpToX={bpToX}
            trackStartY={toolTrackStartY}
            rowHeight={toolRowHeight}
            barHeight={toolBarHeight}
          />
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
