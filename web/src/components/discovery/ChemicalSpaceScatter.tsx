import React, { useLayoutEffect, useMemo, useRef, useState } from 'react';
import { Compass, Info, ArrowUpRight } from 'lucide-react';
import { BgcMapCaveat } from '../common/BgcMapCaveat';
import { ExportButton } from '../common/ExportButton';
import { ReferenceHost, useReferenceFrame } from '../common/ReferenceFrame';
import { ConsolidatedBGC } from '../../types/bgc';
import { countPartialStructures } from '../../utils/structureCompleteness';
import { chemicalSpacePoints, type SpacePoint } from '../../utils/chemicalSpace';
import { pathwayLegend, pathwayLine, pathwayView } from '../../utils/pathwayColours';
import { SvgFocusRing } from '../common/SvgFocusRing';
import { REFERENCE_PX_PER_UNIT } from '../../utils/exportFrame';
import { SCATTER_REFERENCE_WIDTH, axisGapFor, mwTickValues, placePopover, placeScatterTexts, scatterCanvasFor, scatterPlotArea } from '../../utils/scatterLayout';
import type { ScatterPlotArea, ScatterTexts } from '../../utils/scatterLayout';
import { FOCUS_RING_HALF_WIDTH_PX } from '../../utils/selectedStroke';
import { svgTextMetrics } from '../../utils/svgText';
import type { SvgTextMetrics } from '../../utils/svgText';
import { useElementWidth } from '../../utils/useElementWidth';
import { useSvgPxPerUnit } from '../../utils/useSvgPxPerUnit';
import { bgcLinkProps } from '../../utils/openBgc';

interface ChemicalSpaceScatterProps {
  bgcs: ConsolidatedBGC[];
}

// A point is coloured by the NP-Classifier pathway its record holds (`utils/pathwayColours.ts`: the table, the colour of several pathways and of none, the legend). The fill is
// opaque for a point with a BGC-MAP score: a translucent one is blended with the card, and no single hex holds 3:1 against both the light and the dark card once it is blended.
// A point with no score is hollow: a 0.15 tint inside a full-colour outline.
const SCORED_FILL_OPACITY = 1;
const HOLLOW_FILL_OPACITY = 0.15;

// The point grows by this factor while it is hovered or has the keyboard focus (`hover:scale-[1.3] focus-visible:scale-[1.3]`).
const FOCUS_SCALE = 1.3;

// A point's radius is `5 + min(5, BGC-MAP score x 6)` CSS px, so 10 at most. The plot's top and right margins hold the focus ring of such a
// point: its grown radius, the 5 px gap `onFocus` draws the ring at, and half the ring's widest stroke, its keyline (utils/selectedStroke, T200).
const MAX_POINT_RADIUS = 5 + 5;
const POINT_RING_REACH = MAX_POINT_RADIUS * FOCUS_SCALE + 5 + FOCUS_RING_HALF_WIDTH_PX;
// How far the biggest point reaches from its centre when it is hovered or focused: the grown radius and half its 1.5 px stroke. A point can sit ON an
// axis (QED near 0, MW near 0), so the tick labels are drawn this far and a little more from the axis (T211, board decision 84, "margin"), never
// under a point of any state; the axis itself still starts at 0.
const POINT_STROKE_PX = 1.5;
const MAX_POINT_REACH = MAX_POINT_RADIUS * FOCUS_SCALE + POINT_STROKE_PX / 2;
const TICK_LABEL_GAP = axisGapFor(MAX_POINT_REACH);

// The sizes of the axis texts in CSS px: the 12.33 px floor of the ticks and the 14.33 px of the titles (AGENTS.md: 14.33 to 15.33).
const TITLE_PX = 14.33;
// The ticks of the two axes. The x ticks run to the axis' end, every 200 Da (`mwTickValues`, T211); a label that would touch another is left out
// and counted.
const Y_TICKS = [0, 0.5, 1.0];

/**
 * Everything the plot draws that depends on the canvas and the scale it is drawn at (T202): the live figure's own (the card's width, its
 * measured scale) or the reference one the export draws (`SCATTER_REFERENCE_WIDTH`, `REFERENCE_PX_PER_UNIT`).
 */
interface ScatterFrame {
  canvas: { width: number; height: number };
  tickMetrics: SvgTextMetrics;
  titleMetrics: SvgTextMetrics;
  plot: ScatterPlotArea;
  xScale: (mw: number) => number;
  yScale: (qed: number) => number;
  texts: ScatterTexts;
}

export const ChemicalSpaceScatter: React.FC<ChemicalSpaceScatterProps> = ({
  bgcs,
}) => {
  const svgRef = useRef<SVGSVGElement>(null);
  // The export draws a second instance of the SVG at the reference canvas (T202, utils/exportFrame), off screen, for one synchronous task.
  const reference = useReferenceFrame();
  // The keyboard focus ring of a point (T173). It is drawn after every point, in a layer of its own: a ring inside the point
  // (or the global outline of its box) was covered by any neighbour drawn later, and BGCs of one family sit on top of each
  // other in this plot (the ring of a focused point read 1.7:1 at a corner behind its neighbour).
  const [focusRing, setFocusRing] = useState<{ cx: number; cy: number; r: number } | null>(null);
  // The card of the point under the pointer or holding the keyboard focus (T210): its centre and its grown radius in the box the scatter card's
  // `absolute` offsets are measured from, CSS px, read from the screen when the pointer enters or the focus arrives (`pointInCard`), never from drawing units.
  const cardRef = useRef<HTMLDivElement>(null);
  const popoverRef = useRef<HTMLDivElement>(null);
  const [hoveredPoint, setHoveredPoint] = useState<{
    point: SpacePoint;
    x: number;
    y: number;
    radius: number;
    source: 'hover' | 'focus';
  } | null>(null);
  // Where the card goes (`placePopover`, utils/scatterLayout), decided in a layout effect from the card's own measured size, so no frame is
  // painted with it anywhere else.
  const [popoverAt, setPopoverAt] = useState<{ left: number; top: number } | null>(null);

  // The points: a cluster's own MW and QED, or, for a cluster whose structure of record is curated, one point for each curated compound (T772b, `utils/chemicalSpace.ts`)
  const validPoints = chemicalSpacePoints(bgcs);

  const partialCount = countPartialStructures(bgcs);

  // The canvas is as wide as its card, up to 512 units (T201, utils/scatterLayout): the SVG is `w-full max-w-lg`, so its box is the card's
  // width, and the viewBox is that width rounded down with a `height` attribute equal to the viewBox's, so the drawing fills the box and
  // its scale is exactly 1: one unit is one CSS px at every width and a text keeps its size. It was always 500 x 280 units, drawn at
  // 0.49 to 0.9 of that in a card narrower than 500 px, so every text was 6 to 14.7 px high. The scale is measured all the same (the
  // viewBox changes, and the SVG is not mounted while no point can be plotted), and the texts are sized from it (utils/svgText).
  const hasPlot = validPoints.length > 0;
  const mapScoreOf = (p: SpacePoint): number | null => {
    const score = p.compound === null ? p.bgc.structure_prediction?.bgc_map_match_score : null;
    return typeof score === 'number' && Number.isFinite(score) ? score : null;
  };
  const hasMapScore = validPoints.some((p) => mapScoreOf(p) !== null);
  const svgBoxWidth = useElementWidth(svgRef, [hasPlot]);
  const canvas = scatterCanvasFor(svgBoxWidth);
  const pxPerUnit = useSvgPxPerUnit(svgRef, [hasPlot, canvas.width, canvas.height]);
  const tickMetrics = useMemo(() => svgTextMetrics(pxPerUnit), [pxPerUnit]);
  const titleMetrics = useMemo(() => svgTextMetrics(pxPerUnit, TITLE_PX), [pxPerUnit]);

  useLayoutEffect(() => {
    const popover = popoverRef.current;
    const card = cardRef.current;
    if (!hoveredPoint || !popover || !card) return;
    const placed = placePopover(
      hoveredPoint,
      { width: popover.offsetWidth, height: popover.offsetHeight },
      { width: card.clientWidth, height: card.clientHeight },
    );
    setPopoverAt({ left: placed.left, top: placed.top });
  }, [hoveredPoint]);

  // A point's centre in the box the card's `absolute` offsets are measured from (inside its border), from the point's own box on the screen, and its
  // radius as it is drawn while hovered or focused: the radius in the figure's measured scale, grown by FOCUS_SCALE.
  const pointInCard = (circle: Element, point: SpacePoint, r: number, source: 'hover' | 'focus') => {
    const card = cardRef.current;
    if (!card) return null;
    const box = circle.getBoundingClientRect();
    const cardBox = card.getBoundingClientRect();
    return {
      point,
      x: box.left + box.width / 2 - cardBox.left - card.clientLeft,
      y: box.top + box.height / 2 - cardBox.top - card.clientTop,
      radius: r * FOCUS_SCALE * pxPerUnit,
      source,
    };
  };

  // T429: a plot with no point is never drawn; the page's ToolStatesPanel says which tool (PIKAChU molecular weight, ADMET-AI QED) gave none.
  if (!hasPlot) return null;

  const minMw = 0;
  const maxMw = Math.max(800, ...validPoints.map((p) => p.mw));
  const minQed = 0;
  const maxQed = 1.0;

  // The plot at one canvas and one pair of text sizes: the live figure's (below) and the reference instance's (`referenceFrame`). The margins
  // hold the texts at the sizes they are drawn in (utils/scatterLayout), and each text goes where it fits, from the ink up.
  const frameAt = (cvs: { width: number; height: number }, tick: SvgTextMetrics, title: SvgTextMetrics): ScatterFrame => {
    const area = scatterPlotArea(cvs, tick, title, POINT_RING_REACH, TICK_LABEL_GAP);
    const toX = (mw: number) => area.left + ((mw - minMw) / (maxMw - minMw)) * (area.right - area.left);
    const toY = (qed: number) => area.bottom - ((qed - minQed) / (maxQed - minQed)) * (area.bottom - area.top);
    return {
      canvas: cvs,
      tickMetrics: tick,
      titleMetrics: title,
      plot: area,
      xScale: toX,
      yScale: toY,
      texts: placeScatterTexts(
        cvs,
        area,
        tick,
        title,
        mwTickValues(maxMw).map((mw) => ({ label: String(mw), at: toX(mw) })),
        Y_TICKS.map((qed) => ({ label: qed.toFixed(1), at: toY(qed) })),
        TICK_LABEL_GAP,
      ),
    };
  };
  const frame = frameAt(canvas, tickMetrics, titleMetrics);
  // The reference instance the export reads (T202): the 500 x 280 canvas the scatter always had, texts at 12.33 / 14.33 units, drawn only
  // while the export holds it.
  const referenceFrame = reference.active
    ? frameAt(
        scatterCanvasFor(SCATTER_REFERENCE_WIDTH),
        svgTextMetrics(REFERENCE_PX_PER_UNIT),
        svgTextMetrics(REFERENCE_PX_PER_UNIT, TITLE_PX)
      )
    : null;

  // The pathway of every point, and the legend of the colours the plot draws: the page's legend and the export's (the reference instance draws the same points).
  const pathways = validPoints.map((p) => pathwayView(p.pathway));
  const legendEntries = pathwayLegend(pathways);
  const exportLegend = legendEntries.map(({ label, colour }) => ({ label, color: colour, shape: 'circle' as const }));

  // The SVG of the plot at one frame (T202): the live figure's in the page, the reference instance's in the host the export draws while it
  // reads it. The same JSX from the same data, so the file is the plot the page shows, at the canvas the file is drawn at. The reference
  // instance draws no focus ring (a keyboard state of the page, not part of the figure).
  const renderPlot = (frame: ScatterFrame, mode: 'live' | 'reference') => {
    const live = mode === 'live';
    const { canvas, tickMetrics, titleMetrics, plot, xScale, yScale, texts } = frame;
    // What had no room (countable on the SVG: the labels of a regular scale, or a title wider than the card). The points keep their values in
    // their accessible names and tooltips, so nothing a person needs is only in a text that was left out.
    const leftOutTexts = texts.xTicksLeftOut + (texts.xTitle ? 0 : 1) + (texts.yTitle ? 0 : 1);
    return (
      <svg
        ref={live ? svgRef : reference.svgRef}
        width={live ? undefined : canvas.width}
        height={canvas.height}
        viewBox={`0 0 ${canvas.width} ${canvas.height}`}
        data-left-out-texts={leftOutTexts}
        className={live ? 'w-full max-w-lg overflow-visible' : 'overflow-visible'}
      >
        {/* Grid lines */}
        {[0.25, 0.5, 0.75, 1.0].map((q) => (
          <line
            key={q}
            x1={plot.left}
            y1={yScale(q)}
            x2={plot.right}
            y2={yScale(q)}
            stroke="currentColor"
            strokeDasharray="3 3"
            strokeWidth="0.75"
            className="text-slate-200 dark:text-slate-800"
          />
        ))}

        {/* Axes */}
        <line
          x1={plot.left}
          y1={plot.bottom}
          x2={plot.right}
          y2={plot.bottom}
          stroke="currentColor"
          strokeWidth="1.5"
          className="text-slate-500 dark:text-slate-400"
        />
        <line
          x1={plot.left}
          y1={plot.top}
          x2={plot.left}
          y2={plot.bottom}
          stroke="currentColor"
          strokeWidth="1.5"
          className="text-slate-500 dark:text-slate-400"
        />

        {/* X Axis Labels (MW) */}
        {texts.xTicks.map((t) => (
          <text
            key={t.label}
            x={t.x}
            y={t.y}
            textAnchor="middle"
            fontSize={tickMetrics.fontSize}
            className="fill-slate-500 dark:fill-slate-400 font-mono select-none"
          >
            {t.label}
          </text>
        ))}
        {texts.xTitle && (
          <text
            x={texts.xTitle.x}
            y={texts.xTitle.y}
            textAnchor="middle"
            fontSize={titleMetrics.fontSize}
            className="font-semibold fill-slate-600 dark:fill-slate-400 select-none"
          >
            Molecular Weight (Da)
          </text>
        )}

        {/* Y Axis Labels (QED) */}
        {texts.yTicks.map((t) => (
          <text
            key={t.label}
            x={t.x}
            y={t.y}
            textAnchor="end"
            fontSize={tickMetrics.fontSize}
            className="fill-slate-500 dark:fill-slate-400 font-mono select-none"
          >
            {t.label}
          </text>
        ))}
        {texts.yTitle && (
          <text
            x={-texts.yTitle.y}
            y={texts.yTitle.x}
            transform="rotate(-90)"
            textAnchor="middle"
            fontSize={titleMetrics.fontSize}
            className="font-semibold fill-slate-600 dark:fill-slate-400 select-none"
          >
            Drug-Likeness (QED)
          </text>
        )}

        {/* Data Points */}
        {validPoints.map((b, index) => {
          const { mw, qed } = b;
          const pathway = pathways[index];
          const color = pathway.colour;
          const cx = xScale(mw);
          const cy = yScale(qed);
          // No BGC-MAP score: base size, drawn hollow, never sized as if it had one.
          const mapScore = mapScoreOf(b);
          const hasMapScore = mapScore !== null;
          const r = hasMapScore ? 5 + Math.min(5, mapScore * 6) : 5;

          // The hover card of a point (T210) shows for the keyboard focus as it does for the pointer (WCAG 2.2 SC 1.4.13), not for a click, and
          // Escape dismisses it without moving the pointer or the focus; it comes back with the next hover or focus.
          // A point that opens its cluster is a real link (T794): an `<a href>` in the SVG, so it opens in a new tab with the middle button and shows its
          // address; the circle inside grows with the link (`group-hover`, `group-focus-visible`). The reference instance of the export (T202) draws the
          // circle alone, named as the exported file has always named it (`role="img"` and its label): a link means nothing in a file.
          const name = `BGC ${b.bgcId}${b.compound !== null ? `, compound ${b.compound}` : ''}: MW ${mw.toFixed(1)} Da, QED ${qed.toFixed(2)}, ${pathwayLine(pathway)}${b.consensusClass !== null ? `, Class: ${b.consensusClass}` : ''}`;
          const point = {
            cx,
            cy,
            r,
            fill: color,
            fillOpacity: hasMapScore ? SCORED_FILL_OPACITY : HOLLOW_FILL_OPACITY,
            stroke: hasMapScore ? '#ffffff' : color,
            strokeWidth: POINT_STROKE_PX,
          };
          if (!live) return <circle key={b.key} {...point} role="img" aria-label={name} />;
          return (
            <a
              key={b.key}
              {...bgcLinkProps(b.bgcId)}
              aria-label={name}
              className="group svg-own-focus-ring cursor-pointer"
              onFocus={(e) => {
                const keyboard = e.currentTarget.matches(':focus-visible');
                setFocusRing(keyboard ? { cx, cy, r: r * FOCUS_SCALE + 5 } : null);
                if (keyboard) setHoveredPoint(pointInCard(e.currentTarget, b, r, 'focus'));
              }}
              onBlur={() => {
                setFocusRing(null);
                setHoveredPoint((shown) => (shown?.source === 'focus' ? null : shown));
              }}
              onKeyDown={(e) => {
                if (e.key === 'Escape') setHoveredPoint(null);
              }}
              onMouseEnter={(e) => setHoveredPoint(pointInCard(e.currentTarget, b, r, 'hover'))}
              onMouseLeave={() => setHoveredPoint(null)}
            >
              <circle
                {...point}
                aria-hidden="true"
                className="origin-center [transform-box:fill-box] group-hover:scale-[1.3] group-focus-visible:scale-[1.3] transition-transform duration-150 motion-reduce:transition-none"
              />
            </a>
          );
        })}

        {/* Keyboard focus ring: three strokes, both themes (components/common/SvgFocusRing), above every point */}
        {live && focusRing && <SvgFocusRing visible cx={focusRing.cx} cy={focusRing.cy} r={focusRing.r} />}
      </svg>
    );
  };

  return (
    <div
      ref={cardRef}
      className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white/95 dark:bg-dark-900/90 p-5 shadow-sm flex flex-col justify-between h-full relative"
    >
      <div className="flex items-center justify-between pb-3 border-b border-slate-100 dark:border-slate-800">
        <div className="flex items-center gap-2">
          <Compass className="w-4 h-4 text-cyan-600 dark:text-cyan-400" />
          <h4 className="text-sm font-bold text-slate-800 dark:text-slate-100">
            Chemical Space: QED Drug-Likeness vs. MW
          </h4>
        </div>
        <ExportButton
          targetRef={svgRef}
          referenceFrame={reference.control}
          filename="chemical_space_scatter"
          title="FunSuite-BGC-NP: Chemical Space Map"
          legend={exportLegend}
        />
      </div>

      {/* SVG Scatter Plot */}
      <div className="py-2 flex items-center justify-center overflow-x-auto">
        {renderPlot(frame, 'live')}
      </div>

      {/* Hover and focus card of a point, placed at the point and kept inside this card (T210); the same values are the point's accessible name */}
      {hoveredPoint && (
        <div
          ref={popoverRef}
          aria-hidden="true"
          data-testid="scatter-popover"
          className="absolute z-20 w-max max-w-full p-2.5 rounded-xl bg-slate-900 text-white text-xs shadow-xl border border-slate-700 pointer-events-none"
          style={{ left: `${popoverAt?.left ?? 0}px`, top: `${popoverAt?.top ?? 0}px` }}
        >
          <div className="font-mono font-bold text-cyan-400">
            {hoveredPoint.point.bgcId}
          </div>
          {hoveredPoint.point.compound !== null && <div data-testid="scatter-popover-compound">{hoveredPoint.point.compound}</div>}
          <div>MW: {hoveredPoint.point.mw.toFixed(1)} Da</div>
          <div>QED: {hoveredPoint.point.qed.toFixed(2)}</div>
          <div className="break-words">{pathwayLine(pathwayView(hoveredPoint.point.pathway))}</div>
          {hoveredPoint.point.consensusClass !== null && <div>Class: {hoveredPoint.point.consensusClass}</div>}
        </div>
      )}

      {partialCount > 0 && (
        <p className="pb-2 text-caption text-amber-800 dark:text-amber-300" data-testid="scatter-partial-note">
          {partialCount} partial structure{partialCount === 1 ? ' is' : 's are'} not plotted: a fragment with a wildcard atom has no
          molecular weight or QED (withheld, not zero).
        </p>
      )}

      {/* Legend Bar */}
      <div className="pt-2 border-t border-slate-100 dark:border-slate-800 flex flex-wrap items-center justify-between gap-x-4 gap-y-2 text-caption">
        <span className="text-slate-500 dark:text-slate-400">Points sized by BGC-MAP match score; hollow points have none</span>
        <ul aria-label="NP-Classifier pathway of the points" data-testid="scatter-legend" className="flex items-center gap-x-3 gap-y-1 flex-wrap">
          {legendEntries.map(({ label, colour }) => (
            <li key={label} className="flex items-center gap-1 font-medium text-slate-600 dark:text-slate-300">
              <span aria-hidden="true" className="w-2.5 h-2.5 shrink-0 rounded-full" style={{ backgroundColor: colour }} />
              <span>{label}</span>
            </li>
          ))}
        </ul>
      </div>

      {/* the user's decision of 2026-10-28 (T455): the point sizes are BGC-MAP scores, never shown without what is known of their correctness */}
      {hasMapScore && <BgcMapCaveat className="pt-2" />}

      {/* The reference instance of the plot, while the export reads it (T202): off screen, never in a frame */}
      <ReferenceHost active={reference.active}>{referenceFrame && renderPlot(referenceFrame, 'reference')}</ReferenceHost>
    </div>
  );
};
