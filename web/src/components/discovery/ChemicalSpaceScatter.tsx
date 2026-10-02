import React, { useRef, useState } from 'react';
import { Compass, Info, ArrowUpRight } from 'lucide-react';
import { ExportButton } from '../common/ExportButton';
import { BioactivityNotComputed } from '../bioactivity/BioactivityNotComputed';
import { ConsolidatedBGC } from '../../types/bgc';
import { countPartialStructures } from '../../utils/structureCompleteness';
import { SvgFocusRing } from '../common/SvgFocusRing';

interface ChemicalSpaceScatterProps {
  bgcs: ConsolidatedBGC[];
  onInspectBgc: (id: string) => void;
}

const PATHWAY_COLORS: Record<string, string> = {
  Polyketide: '#3b82f6',
  'Non-ribosomal peptide': '#a855f7',
  NRP: '#a855f7',
  Terpenoid: '#10b981',
  Terpene: '#10b981',
  RiPP: '#ec4899',
  Alkaloid: '#f59e0b',
  Hybrid: '#06b6d4',
  Other: '#64748b',
};

// The point grows by this factor while it is hovered or has the keyboard focus (`hover:scale-[1.3] focus-visible:scale-[1.3]`).
const FOCUS_SCALE = 1.3;

export const ChemicalSpaceScatter: React.FC<ChemicalSpaceScatterProps> = ({
  bgcs,
  onInspectBgc,
}) => {
  const svgRef = useRef<SVGSVGElement>(null);
  // The keyboard focus ring of a point (T173). It is drawn after every point, in a layer of its own: a ring inside the point
  // (or the global outline of its box) was covered by any neighbour drawn later, and BGCs of one family sit on top of each
  // other in this plot (the ring of a focused point read 1.7:1 at a corner behind its neighbour).
  const [focusRing, setFocusRing] = useState<{ cx: number; cy: number; r: number } | null>(null);
  const [hoveredPoint, setHoveredPoint] = useState<{
    bgc: ConsolidatedBGC;
    x: number;
    y: number;
  } | null>(null);

  // Filter clusters with MW and QED
  const validPoints = bgcs.filter((b) => {
    const bp = b.bioactivity_properties;
    return (
      bp?.molecular_weight !== null &&
      bp?.molecular_weight !== undefined &&
      bp?.qed !== null &&
      bp?.qed !== undefined
    );
  });

  const partialCount = countPartialStructures(bgcs);

  if (validPoints.length === 0) {
    return (
      <div className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white/95 dark:bg-dark-900/90 p-5 shadow-sm space-y-3">
        <h4 className="flex items-center gap-2 text-sm font-bold text-slate-800 dark:text-slate-100">
          <Compass className="w-4 h-4 text-cyan-600 dark:text-cyan-400" aria-hidden="true" />
          Chemical Space: QED Drug-Likeness vs. MW
        </h4>
        <BioactivityNotComputed reason="no cluster has both a PIKAChU molecular weight and an ADMET-AI QED" />
      </div>
    );
  }

  // Plot geometry
  const width = 500;
  const height = 280;
  const padding = { top: 20, right: 30, bottom: 40, left: 50 };

  const minMw = 0;
  const maxMw = Math.max(800, ...validPoints.map((b) => b.bioactivity_properties!.molecular_weight!));
  const minQed = 0;
  const maxQed = 1.0;

  const xScale = (mw: number) =>
    padding.left + ((mw - minMw) / (maxMw - minMw)) * (width - padding.left - padding.right);

  const yScale = (qed: number) =>
    height - padding.bottom - ((qed - minQed) / (maxQed - minQed)) * (height - padding.top - padding.bottom);

  const exportLegend = Object.entries(PATHWAY_COLORS).map(([label, color]) => ({
    label,
    color,
  }));

  return (
    <div className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white/95 dark:bg-dark-900/90 p-5 shadow-sm flex flex-col justify-between h-full relative">
      <div className="flex items-center justify-between pb-3 border-b border-slate-100 dark:border-slate-800">
        <div className="flex items-center gap-2">
          <Compass className="w-4 h-4 text-cyan-600 dark:text-cyan-400" />
          <h4 className="text-sm font-bold text-slate-800 dark:text-slate-100">
            Chemical Space: QED Drug-Likeness vs. MW
          </h4>
        </div>
        <ExportButton
          targetRef={svgRef}
          filename="chemical_space_scatter"
          title="FunSuite-BGC-NP: Chemical Space Map"
          legend={exportLegend}
        />
      </div>

      {/* SVG Scatter Plot */}
      <div className="py-2 flex items-center justify-center overflow-x-auto">
        <svg
          ref={svgRef}
          viewBox={`0 0 ${width} ${height}`}
          className="w-full max-w-lg overflow-visible"
        >
          {/* Grid lines */}
          {[0.25, 0.5, 0.75, 1.0].map((q) => (
            <line
              key={q}
              x1={padding.left}
              y1={yScale(q)}
              x2={width - padding.right}
              y2={yScale(q)}
              stroke="currentColor"
              strokeDasharray="3 3"
              strokeWidth="0.75"
              className="text-slate-200 dark:text-slate-800"
            />
          ))}

          {/* Axes */}
          <line
            x1={padding.left}
            y1={height - padding.bottom}
            x2={width - padding.right}
            y2={height - padding.bottom}
            stroke="currentColor"
            strokeWidth="1.5"
            className="text-slate-500 dark:text-slate-400"
          />
          <line
            x1={padding.left}
            y1={padding.top}
            x2={padding.left}
            y2={height - padding.bottom}
            stroke="currentColor"
            strokeWidth="1.5"
            className="text-slate-500 dark:text-slate-400"
          />

          {/* X Axis Labels (MW) */}
          {[0, 200, 400, 600, 800].map((mw) => (
            <text
              key={mw}
              x={xScale(mw)}
              y={height - padding.bottom + 16}
              textAnchor="middle"
              fontSize="12.33"
              className="fill-slate-500 dark:fill-slate-400 font-mono select-none"
            >
              {mw}
            </text>
          ))}
          <text
            x={width / 2}
            y={height - 5}
            textAnchor="middle"
            fontSize="14.33"
            className="font-semibold fill-slate-600 dark:fill-slate-400 select-none"
          >
            Molecular Weight (Da)
          </text>

          {/* Y Axis Labels (QED) */}
          {[0, 0.5, 1.0].map((qed) => (
            <text
              key={qed}
              x={padding.left - 8}
              y={yScale(qed) + 3}
              textAnchor="end"
              fontSize="12.33"
              className="fill-slate-500 dark:fill-slate-400 font-mono select-none"
            >
              {qed.toFixed(1)}
            </text>
          ))}
          <text
            x={-height / 2}
            y={14}
            transform="rotate(-90)"
            textAnchor="middle"
            fontSize="14.33"
            className="font-semibold fill-slate-600 dark:fill-slate-400 select-none"
          >
            Drug-Likeness (QED)
          </text>

          {/* Data Points */}
          {validPoints.map((b) => {
            const mw = b.bioactivity_properties!.molecular_weight!;
            const qed = b.bioactivity_properties!.qed!;
            const pathway =
              b.chemical_classification?.npclassifier_pathway || b.consensus_class || 'Other';
            const color = PATHWAY_COLORS[pathway] || PATHWAY_COLORS.Other;
            const cx = xScale(mw);
            const cy = yScale(qed);
            // No BGC-MAP score: base size, drawn hollow, never sized as if it had one.
            const mapScore = b.structure_prediction?.bgc_map_match_score;
            const hasMapScore = mapScore !== null && mapScore !== undefined;
            const r = hasMapScore ? 5 + Math.min(5, mapScore * 6) : 5;

            return (
              <circle
                key={b.consolidated_id}
                cx={cx}
                cy={cy}
                r={r}
                fill={color}
                fillOpacity={hasMapScore ? 0.75 : 0.15}
                stroke={hasMapScore ? '#ffffff' : color}
                strokeWidth="1.5"
                role="button"
                tabIndex={0}
                aria-label={`BGC ${b.consolidated_id}: MW ${mw.toFixed(1)} Da, QED ${qed.toFixed(2)}, ${pathway}`}
                className="svg-own-focus-ring cursor-pointer origin-center [transform-box:fill-box] hover:scale-[1.3] focus-visible:scale-[1.3] transition-transform duration-150 motion-reduce:transition-none"
                onFocus={(e) =>
                  setFocusRing(e.currentTarget.matches(':focus-visible') ? { cx, cy, r: r * FOCUS_SCALE + 5 } : null)
                }
                onBlur={() => setFocusRing(null)}
                onClick={() => onInspectBgc(b.consolidated_id)}
                onKeyDown={(e) => {
                  if (e.key === 'Enter' || e.key === ' ') {
                    e.preventDefault();
                    onInspectBgc(b.consolidated_id);
                  }
                }}
                onMouseEnter={() => setHoveredPoint({ bgc: b, x: cx, y: cy })}
                onMouseLeave={() => setHoveredPoint(null)}
              />
            );
          })}

          {/* Keyboard focus ring: two-tone, both themes (components/common/SvgFocusRing), above every point */}
          {focusRing && <SvgFocusRing visible cx={focusRing.cx} cy={focusRing.cy} r={focusRing.r} />}
        </svg>
      </div>

      {/* Hover Card Popover */}
      {hoveredPoint && (
        <div
          className="absolute z-20 p-2.5 rounded-xl bg-slate-900 text-white text-xs shadow-xl border border-slate-700 pointer-events-none transform -translate-x-1/2 -translate-y-full mb-2"
          style={{
            left: `${hoveredPoint.x}px`,
            top: `${hoveredPoint.y}px`,
          }}
        >
          <div className="font-mono font-bold text-cyan-400">
            {hoveredPoint.bgc.consolidated_id}
          </div>
          <div>MW: {hoveredPoint.bgc.bioactivity_properties?.molecular_weight?.toFixed(1)} Da</div>
          <div>QED: {hoveredPoint.bgc.bioactivity_properties?.qed?.toFixed(2)}</div>
          <div>
            Class: {hoveredPoint.bgc.chemical_classification?.npclassifier_pathway || hoveredPoint.bgc.consensus_class}
          </div>
        </div>
      )}

      {partialCount > 0 && (
        <p className="pb-2 text-caption text-amber-800 dark:text-amber-300" data-testid="scatter-partial-note">
          {partialCount} partial structure{partialCount === 1 ? ' is' : 's are'} not plotted: a fragment with a wildcard atom has no
          molecular weight or QED (withheld, not zero).
        </p>
      )}

      {/* Legend Bar */}
      <div className="pt-2 border-t border-slate-100 dark:border-slate-800 flex items-center justify-between text-caption">
        <span className="text-slate-500 dark:text-slate-400">Points sized by BGC-MAP match score; hollow points have none</span>
        <div className="flex items-center gap-2 flex-wrap">
          {Object.entries(PATHWAY_COLORS).slice(0, 4).map(([p, col]) => (
            <span key={p} className="flex items-center gap-1 font-medium text-slate-600 dark:text-slate-300">
              <span className="w-2 h-2 rounded-full" style={{ backgroundColor: col }} />
              <span>{p}</span>
            </span>
          ))}
        </div>
      </div>
    </div>
  );
};
