import React, { useState, useRef, useEffect, useMemo, useCallback } from 'react';
import {
  ZoomIn,
  ZoomOut,
  RotateCcw,
  Layers,
  Network,
} from 'lucide-react';
import { CaptainProximity, ConsolidatedBGC, GeneFeature, StarfishCaptain, ToolEvidence } from '../../types/bgc';
import {
  getGeneRoleColor,
  TOOL_COLORS,
  ROLE_COLORS,
  formatToolDisplayName,
} from '../../utils/colorScales';
import { formatBp, calculateTicks } from '../../utils/coordinateMath';
import { useBgcData } from '../../context/BgcDataContext';
import { ExportButton } from '../common/ExportButton';
import {
  CAPTAIN_LABEL,
  ElementNotComputed,
  NO_FAMILY_HIT,
  STARFISH_RUN_STATE_TEXT,
  StarfishRunState,
  captainsOnContig,
  starfishRunState,
} from '../inspector/MobilomeDeepDive';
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

interface CaptainTrackProps {
  runState: StarfishRunState;
  scaffold: string;
  contigCaptains: StarfishCaptain[];
  nearest: CaptainProximity | null;
  bpToX: (bp: number) => number;
  viewStart: number;
  viewEnd: number;
  trackY: number;
  canvasWidth: number;
}

// Track 2: starfish candidate captains on this BGC's contig (T78). A captain is a gene, so it
// is drawn like one; starfish gives no element extent in a single-genome run.
const CaptainTrack: React.FC<CaptainTrackProps> = React.memo(
  ({ runState, scaffold, contigCaptains, nearest, bpToX, viewStart, viewEnd, trackY, canvasWidth }) => {
    const inView = contigCaptains.filter((c) => c.end >= viewStart && c.start <= viewEnd);
    const lower = contigCaptains.filter((c) => c.end < viewStart).length;
    const higher = contigCaptains.filter((c) => c.start > viewEnd).length;
    const markerHeight = 14;

    let message: string | null = null;
    if (runState !== 'captains') {
      message = STARFISH_RUN_STATE_TEXT[runState];
    } else if (contigCaptains.length === 0) {
      message = `No candidate captain on contig ${scaffold}.`;
    } else if (inView.length === 0 && nearest) {
      const side = nearest.bgc_side === 'overlaps' ? 'overlapping this BGC' : `on its ${nearest.bgc_side === '3prime' ? '3′' : '5′'} side`;
      message = `Nearest candidate captain: ${nearest.gene_id} (${nearest.captain_family ?? NO_FAMILY_HIT}), ${nearest.distance_bp.toLocaleString()} bp, ${side} · FunSuite heuristic: distance only`;
    }

    return (
      <g>
        {inView.map((captain) => {
          const x1 = Math.max(-20, bpToX(captain.start));
          const x2 = Math.min(canvasWidth + 20, bpToX(captain.end));
          const w = Math.max(10, x2 - x1);
          const head = Math.min(8, w * 0.35);
          const y = trackY - markerHeight / 2;
          const path =
            captain.strand === 1
              ? `M ${x1} ${y} L ${x1 + w - head} ${y} L ${x1 + w} ${trackY} L ${x1 + w - head} ${y + markerHeight} L ${x1} ${y + markerHeight} Z`
              : `M ${x1 + w} ${y} L ${x1 + head} ${y} L ${x1} ${trackY} L ${x1 + head} ${y + markerHeight} L ${x1 + w} ${y + markerHeight} Z`;
          const family = captain.captain_family ?? NO_FAMILY_HIT;
          return (
            <g key={captain.gene_id}>
              <path d={path} className="fill-purple-600 dark:fill-purple-400" stroke="none">
                <title>
                  {`${CAPTAIN_LABEL}: ${captain.gene_id} · ${family} · ${captain.contig}:${captain.start.toLocaleString()}–${captain.end.toLocaleString()} (${captain.strand === 1 ? '+' : '−'}) · sketch neighbourhood ${captain.neighbourhood_id}`}
                </title>
              </path>
              <text
                x={Math.min(Math.max(x1 + w / 2, 60), canvasWidth - 60)}
                y={trackY + 21}
                textAnchor="middle"
                className="fill-purple-700 dark:fill-purple-300 font-mono text-xs font-semibold pointer-events-none"
              >
                {captain.gene_id} ({family})
              </text>
            </g>
          );
        })}

        {message && (
          <text
            x={canvasWidth / 2}
            y={trackY + 4}
            textAnchor="middle"
            className="fill-slate-600 dark:fill-slate-400 text-xs"
          >
            {message}
          </text>
        )}

        {lower > 0 && (
          <text x={12} y={trackY + 4} className="fill-purple-700 dark:fill-purple-300 font-mono text-xs font-semibold">
            ◀ {lower}
            <title>{`${lower} candidate captain(s) at lower coordinates on ${scaffold}`}</title>
          </text>
        )}
        {higher > 0 && (
          <text
            x={canvasWidth - 12}
            y={trackY + 4}
            textAnchor="end"
            className="fill-purple-700 dark:fill-purple-300 font-mono text-xs font-semibold"
          >
            {higher} ▶
            <title>{`${higher} candidate captain(s) at higher coordinates on ${scaffold}`}</title>
          </text>
        )}
      </g>
    );
  }
);
CaptainTrack.displayName = 'CaptainTrack';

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
  const { report } = useBgcData();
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

  // Standard viewport fits the complete cluster with buffer in the canvas
  const standardStart = totalStart;
  const standardEnd = totalEnd;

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
  const consensusTrackY = 80;
  const captainTrackY = isZoomedIn ? 195 : 170;
  const toolTrackStartY = isZoomedIn ? 272 : 237;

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

  const captainRunState = starfishRunState(report);
  const contigCaptains = useMemo(() => captainsOnContig(report, bgc.scaffold), [report, bgc.scaffold]);
  const captainsInView = contigCaptains.some((c) => c.end >= viewport.start && c.start <= viewport.end);

  const currentBoxWidth = canvasBoxRef.current?.clientWidth || canvasWidth;
  const tooltipWidth = 330;
  const tooltipHeight = 190;
  const tooltipLeft = Math.max(12, Math.min(currentBoxWidth - tooltipWidth - 12, mousePos.x + 16));
  const tooltipTop = mousePos.y > 180 ? Math.max(10, mousePos.y - tooltipHeight - 10) : mousePos.y + 18;

  return (
    <div
      ref={containerRef}
      className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white/90 dark:bg-dark-900 shadow-sm dark:shadow-xl backdrop-blur-xs p-5 transition-all duration-500 select-none"
    >
      {/* Top Header / View Controls */}
      <div className="flex flex-wrap items-center justify-between gap-4 mb-4 pb-3 border-b border-slate-100 dark:border-slate-800/80">
        <div>
          <div className="flex flex-wrap items-center gap-x-2.5 gap-y-1">
            <span className="font-mono text-base sm:text-lg font-bold text-slate-900 dark:text-slate-100 [overflow-wrap:anywhere]">
              {bgc.consolidated_id}
            </span>
            <span className="px-2 py-0.5 rounded-full text-xs font-semibold bg-cyan-500/10 text-cyan-600 dark:text-cyan-400 border border-cyan-500/20">
              {bgc.consensus_class}
            </span>
          </div>
          <p className="text-xs text-slate-500 dark:text-slate-400 mt-1 font-mono [overflow-wrap:anywhere]">
            {bgc.scaffold}:{bgc.max_start.toLocaleString()}–{bgc.max_end.toLocaleString()} bp (
            {formatBp(clusterSpan)}) • {bgc.genes.length} Genes
          </p>
        </div>

        {/* Action Buttons: Zoom, Reset, Export */}
        <div className="flex items-center gap-2">
          <div className="flex items-center rounded-lg border border-slate-300 dark:border-slate-700/80 bg-slate-50 dark:bg-dark-800 p-0.5">
            <button
              type="button"
              onClick={() => handleZoom(0.75)}
              className="p-1.5 hover:bg-white dark:hover:bg-dark-700 text-slate-600 dark:text-slate-300 rounded-md transition-colors cursor-pointer focus:outline-hidden focus-visible:ring-2 focus-visible:ring-cyan-500"
              title="Zoom In (+)"
              aria-label="Zoom in genomic track"
            >
              <ZoomIn className="w-4 h-4" />
            </button>
            <button
              type="button"
              onClick={() => handleZoom(1.33)}
              className="p-1.5 hover:bg-white dark:hover:bg-dark-700 text-slate-600 dark:text-slate-300 rounded-md transition-colors cursor-pointer focus:outline-hidden focus-visible:ring-2 focus-visible:ring-cyan-500"
              title="Zoom Out (-)"
              aria-label="Zoom out genomic track"
            >
              <ZoomOut className="w-4 h-4" />
            </button>
            <button
              type="button"
              onClick={handleResetZoom}
              className="p-1.5 hover:bg-white dark:hover:bg-dark-700 text-slate-600 dark:text-slate-300 rounded-md transition-colors cursor-pointer focus:outline-hidden focus-visible:ring-2 focus-visible:ring-cyan-500"
              title="Reset Zoom (Space)"
              aria-label="Reset zoom on genomic track"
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
              ...(captainsInView ? [{ label: CAPTAIN_LABEL, color: '#9333ea' }] : []),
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

          {/* Track 1 Label: Consolidated consensus CDS Arrows */}
          <text
            x={12}
            y={consensusTrackY - 14}
            className="fill-slate-700 dark:fill-slate-300 font-bold text-xs uppercase tracking-wider"
          >
            Track 1: Consolidated Consensus Architecture
          </text>
          <line
            x1={10}
            y1={consensusTrackY}
            x2={canvasWidth - 10}
            y2={consensusTrackY}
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
                      y={consensusTrackY - 26}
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
                      y={consensusTrackY - 30}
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
                trackY={consensusTrackY}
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
              const cy = consensusTrackY + 4;

              if (cx < -50 || cx > canvasWidth + 50) return null;

              // Fit text inside available body width of arrow
              const availableWidth = Math.max(8, w - headWidth - 4);
              if (availableWidth < 14 && !isSel && !isHov) return null;

              const fontSize = 12.33;
              const charWidthRatio = 0.58;
              const naturalTextWidth = gene.locus_tag.length * (fontSize * charWidthRatio);
              const needsCompress = naturalTextWidth > availableWidth;
              if (needsCompress && availableWidth < 20 && !isSel && !isHov) return null;

              return (
                <text
                  key={`lbl_${gene.locus_tag}`}
                  x={cx}
                  y={cy}
                  textAnchor="middle"
                  dominantBaseline="central"
                  fontSize="12.33"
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

          {/* Track 2: starfish candidate captains on this contig (no element extent, T78) */}
          <text
            x={12}
            y={captainTrackY - 14}
            className="fill-purple-700 dark:fill-purple-300 font-bold text-xs uppercase tracking-wider"
          >
            Track 2: {CAPTAIN_LABEL}
          </text>
          <line
            x1={10}
            y1={captainTrackY}
            x2={canvasWidth - 10}
            y2={captainTrackY}
            className="stroke-slate-200 dark:stroke-slate-800"
            strokeWidth={1}
            strokeDasharray="3 3"
          />
          <CaptainTrack
            runState={captainRunState}
            scaffold={bgc.scaffold}
            contigCaptains={contigCaptains}
            nearest={bgc.mobilome?.nearest_captain ?? null}
            bpToX={bpToX}
            viewStart={viewport.start}
            viewEnd={viewport.end}
            trackY={captainTrackY}
            canvasWidth={canvasWidth}
          />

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

      <div className="mt-3">
        <ElementNotComputed compact what="Starship element boundaries and DR/TIR on Track 2" />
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
          {captainRunState === 'captains' && (
            <div className="flex items-center gap-1.5">
              <span className="w-3.5 h-3.5 rounded-sm bg-purple-600 dark:bg-purple-400" />
              <span className="text-slate-700 dark:text-slate-300 text-xs font-medium">Candidate captain</span>
            </div>
          )}
        </div>

        {/* Keyboard navigation tip */}
        <div className="flex flex-wrap items-center gap-2 text-xs text-slate-600 dark:text-slate-400 font-mono">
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
