import React, { useState, useRef, useEffect, useId, useLayoutEffect, useMemo, useCallback } from 'react';
import {
  ZoomIn,
  ZoomOut,
  RotateCcw,
  Layers,
  Network,
} from 'lucide-react';
import { CaptainProximity, ConsolidatedBGC, GeneFeature, StarfishCaptain, ToolEvidence } from '../../types/bgc';
import {
  DARK_INK_FILL_CLASS,
  INK_FILL_CLASS,
  INK_LIGHT,
  TOOL_COLORS,
  ROLE_COLORS,
  formatToolDisplayName,
  readableTextColor,
} from '../../utils/colorScales';
import { COLOUR_MODE_WORDS, GeneColour, GeneColourMode, MINING_LEGEND_ROLES, colourModes, geneColour, roleLegend } from '../../utils/geneColour';
import { geneIdentity, geneProduct, geneSymbol } from '../../utils/annotationRecord';
import { wholeSequenceSubtitle } from '../../utils/wholeSequence';
import { tierSubtitle } from '../../utils/evidenceTier';
import { formatBp } from '../../utils/coordinateMath';
import { cassisIslandName } from '../../utils/cassisBoundaries';
import { ANCHOR_ONLY_TEXT, boundaryProvenance, boundarySentence, classKeptAsEvidence, evidenceBasis } from '../../utils/boundaryProvenance';
import { detectorToolNames, evidenceToolNames } from '../../utils/detectorTools';
import { toolScoreView } from '../../utils/toolScores';
import { placeAnchorLabels } from '../../utils/trackLabels';
import {
  Area,
  GenomeView,
  RevealRoom,
  RulerLayout,
  ToolRowLayout,
  TRACK_LINE,
  TRACK_REFERENCE_WIDTH,
  ZoomLimits,
  anchorLabelsMinX,
  bpToCanvasX,
  canvasWidthFor,
  dataAreaRect,
  islandGeometry,
  layoutRuler,
  leftBufferBp,
  messageRowSpans,
  placeBarText,
  placeCaptainLabels,
  placeEdgeCounters,
  placeFirstCaption,
  placeLocusTag,
  revealGeneInCanvas,
  tagBodyOf,
  toolGutter,
  toolRowLayout,
  trackRows,
  visibleSpan,
  wrapLines,
  panView,
  zoomKeepingGene,
  zoomView,
} from '../../utils/trackLayout';
import { GENE_HEAD_MAX, geneArrowShape, strandPhrase, strandWords } from '../../utils/geneStrand';
import {
  CAPTAIN_SIDE_SENTENCE,
  CAPTAIN_SIDE_SHORT,
  ORIENTED_MARKER_STROKE_PX,
  captainBadge,
  captainLabel,
  captainMarkerSuffix,
  captainNoneWithin,
  captainOrientation,
  captainThresholdBp,
  captainWords,
  formatBpCount,
  orientationDetail,
  type CaptainWords,
} from '../../utils/captainOrientation';
import { starfishRunStateText } from '../../utils/toolStates';
import { FOCUS_RING_HALF_WIDTH_PX, SELECTED_GENE_STROKE_PX, outsetPolygonPath, ringOffsetPx, ringReachPx } from '../../utils/selectedStroke';
import { REFERENCE_PX_PER_UNIT, referenceView } from '../../utils/exportFrame';
import { keyTargetOf, trackKeyAction } from '../../utils/trackKeys';
import { trackPointerAction } from '../../utils/trackPointer';
import { SvgTextMetrics, svgTextMetrics } from '../../utils/svgText';
import { useElementWidth } from '../../utils/useElementWidth';
import { useSvgPxPerUnit } from '../../utils/useSvgPxPerUnit';
import { useBgcData } from '../../context/BgcDataContext';
import { ExportButton } from '../common/ExportButton';
import { ReferenceHost, useReferenceFrame } from '../common/ReferenceFrame';
import { SvgFocusRing } from '../common/SvgFocusRing';
import { NO_FAMILY_HIT, StarfishRunState, captainsOnContig, starfishRunState } from '../inspector/MobilomeDeepDive';
import { MiniMap } from './MiniMap';
import { TrackToggle } from './TrackToggle';
import { SHOW_STRIP_WORDS } from '../../utils/geneStrip';

interface GenomicTrackCanvasProps {
  bgc: ConsolidatedBGC;
  selectedGene: GeneFeature | null;
  onSelectGene: (gene: GeneFeature) => void;
  onPrevBgc?: () => void;
  onNextBgc?: () => void;
  /** The cluster page opens on a one-row strip and shows this figure when the person asks (T798): the card then holds the button that returns to the strip. */
  onShowStrip?: () => void;
  /** The card takes the keyboard focus when it is mounted: the person's own click on `Show the full track` removed the button that held it, and the track's keys act only while the focus is in this card (T206). */
  focusOnMount?: boolean;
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
  /** The gene's fill, outline and the words of its role and its source in the colour mode the track is in (T281, T371, utils/geneColour). */
  roleCol: GeneColour;
  /** Roving tabindex: 0 on the one gene that is the tab stop, -1 on the others. */
  tabIndex: 0 | -1;
  onSelect: (gene: GeneFeature) => void;
  onHover: (gene: GeneFeature | null) => void;
  /** Keyboard focus: shows the same popover a hover shows, and the gene's ring (a layer after every arrow, T186). */
  onFocusGene: (gene: GeneFeature, element: SVGGElement) => void;
  /** The focus left the gene: its popover and its ring go. */
  onBlurGene: (gene: GeneFeature) => void;
  /** A key pressed on the gene: Chrome turns `:focus-visible` on at the first key after a mouse focus, and the ring follows (T186). */
  onKeyGene: (gene: GeneFeature, element: SVGGElement) => void;
  /** Left / Right / Home / End move the focus along the cluster instead of switching BGC. */
  onNavigate: (gene: GeneFeature, key: string) => void;
  registerRef: (locusTag: string, element: SVGGElement | null) => void;
}

// Keys a focused gene keeps for itself: the page-level handler of the canvas reads Left and Right as
// previous and next BGC (utils/trackKeys), so a gene stops them from reaching it. Enter and Space select the gene and
// are stopped the same way; the handler does not read them at all (T189).
const GENE_KEYS = ['ArrowLeft', 'ArrowRight', 'Home', 'End'];

// Track 1 (T169): a gene arrow is this high, centred on the track's line; the title's baseline is TRACK1_TITLE_OFFSET above
// the line (2 px higher than before, so the island's box has room under it), and the CASSIS island's box starts below it
// (utils/trackLayout `islandGeometry`) with its caption underneath.
const GENE_ARROW_HEIGHT = 22;
// How much further than its offset the ring of a selected gene reaches at the tip of the longest arrowhead (1.35: the mitre of a 95 degree
// corner, utils/selectedStroke `ringReachPx`).
const ARROW_TIP_MITRE = Math.hypot(GENE_HEAD_MAX, GENE_ARROW_HEIGHT / 2) / (GENE_ARROW_HEIGHT / 2);
const TRACK1_TITLE_OFFSET = 16;
const ISLAND_BOX_STROKE = 1.5;
const ISLAND_METRICS = {
  titleOffset: TRACK1_TITLE_OFFSET,
  geneHeight: GENE_ARROW_HEIGHT,
  boxStroke: ISLAND_BOX_STROKE,
  geneStroke: 1,
  clearance: 1.5,
  // Cap height of the 13.33 px monospace face of the caption (0.73 em), and the space under the box line.
  captionCapHeight: 9.8,
  captionGap: 3,
};
// A caption keeps this far from the canvas edge when the island is cut by it.
const ISLAND_CAPTION_MARGIN = 4;

// The size of the track's texts and of the canvas they are drawn on (T197). The canvas is as wide as its card, up to 980 units
// (`utils/trackLayout canvasWidthFor`, measured by `useElementWidth`), so ONE UNIT IS ONE CSS PX at every width and every length
// below (gaps, margins, rows) is a CSS px. Until T197 it was always 980 units drawn in a `width="100%"` SVG, so below 980 px every
// text shrank with the figure (4.3 px at 390 px): now none does. The texts are sized through `svgTextMetrics(pxPerUnit)` all the
// same, from the scale the browser reports (1, but never assumed), so a text is TRACK_TEXT_PX or 12.33 CSS px in whatever the scale.
// TRACK_TEXT_PX is `--fs-xs` (`calc(12px + 1pt)`, the size `text-xs` gives): its monospace advance is exactly 8 units at scale 1.
const TRACK_TEXT_PX = 12 + 4 / 3;
// The titles of the three tracks are bold capitals in the sans face: no exact width, so a line is wrapped by an estimate of
// `TITLE_CHAR_EM` em a character (the widest of Inter and the system faces, letter-spacing included), a little wide, so a title wraps
// a word early rather than runs past the canvas. A title wraps inside TITLE_X .. canvas width - TITLE_MARGIN.
const TITLE_CHAR_EM = 0.76;
const TITLE_X = 12;
const TITLE_MARGIN = 12;
// Track 2's message (the run state, or the nearest captain when none is in view) is centred and wrapped inside this margin.
const MESSAGE_MARGIN = 12;
// The counts of the captains out of view are drawn this far from the canvas edge they belong to, and keep this far from a marker or a label (2 px:
// the ink of a count never touches one; a count beside a marker as close as it was drawn before T197, 7-10 px, stays where it was).
const COUNTER_MARGIN = 12;
const COUNTER_CLEARANCE = 2;

// Text that must not leave the canvas (T178) keeps this far from its edges: the ruler's tick labels, the locus tags on the
// gene arrows (a tag is also kept inside the part of its arrow that is in view) and the labels under the captain markers.
const CANVAS_TEXT_MARGIN = 4;
// The ruler's tick labels are `font-mono` at TRACK_TEXT_PX, 8 px a character like the rest of the track's monospace texts; ticks are
// at 1, 2 or 5 times a power of ten, about RULER_TARGET_TICKS of them over the view unless the labels would come closer than
// RULER_LABEL_GAP (utils/trackLayout `layoutRuler`).
const RULER_TARGET_TICKS = 8;
const RULER_LABEL_GAP = 8;
// The 12.33 px monospace face of a locus tag on a gene arrow: the width the placement assumes for one character is this share of its size.
const LOCUS_TAG_CHAR_RATIO = 0.58;
// A gene that takes the keyboard focus outside the view is brought into it (T184, utils/trackLayout `revealGene`): the view is
// panned, never zoomed, until the gene lies REVEAL_MARGIN canvas px inside the nearer edge. A gene within REVEAL_REACH of an edge
// counts as at it: the focus ring is centred on the arrow's edge, so its widest stroke (the keyline, 4.5 CSS px, T200) is half outside the
// arrow, and the canvas's clip path cuts what is drawn beyond the edge. A gene already inside both stays where it is, so nothing moves
// at the default view. The ring of the SELECTED gene reaches 12.25 CSS px beyond its arrow's edge and 15 at the tip of its head (T181,
// T200), and any gene's 4.5 px are more than REVEAL_REACH canvas px once the figure is drawn smaller than 0.45 (390 px: 12.5 canvas
// px, 320 px: about 18), so for those the reach, and the margin with it, grow to what the ring needs (`revealRoomFor`). The zoom keys
// keep the focused gene in view with the same room (T185, `zoomKeepingGene`).
const REVEAL_MARGIN_PX = 24;
const REVEAL_REACH_PX = 10;
// The zoom keys and buttons never narrow the view below this many bp (and never widen it past 4 times the cluster).
const ZOOM_MIN_SPAN_BP = 1500;
// A captain's label is centred under its marker and kept this far from the canvas edges, as it always was (T184 only moves it,
// to one end of its marker, when the centred one would cover the label of a neighbour).
const CAPTAIN_LABEL_EDGE_KEEP = 60;

// The arrow a gene is drawn as on Track 1: its path and its corner points. The arrow itself and the ring of a focused gene
// (`GeneFocusRing`) are drawn from this one shape.
const geneArrowAt = (gene: GeneFeature, bpToX: (bp: number) => number, trackY: number) => {
  const gx1 = bpToX(gene.start);
  const gx2 = bpToX(gene.end);
  const xLeft = Math.min(gx1, gx2);
  const xRight = Math.max(gx1, gx2);
  const arrowHeight = GENE_ARROW_HEIGHT;
  const y = trackY - arrowHeight / 2;
  // T165: an arrow in the gene's own direction; a gene whose report records no strand is a plain box.
  return geneArrowShape(xLeft, xRight, y, arrowHeight, gene.strand);
};

const GeneArrow: React.FC<GeneArrowProps> = React.memo(
  ({ gene, bpToX, trackY, isSelected, isHovered, roleCol, tabIndex, onSelect, onHover, onFocusGene, onBlurGene, onKeyGene, onNavigate, registerRef }) => {
    const { path: pathData } = geneArrowAt(gene, bpToX, trackY);

    const identity = geneIdentity(gene);
    const label = `${identity.nameWithLocusTag}, ${roleCol.named}, ${geneProduct(gene).labelText}, ${gene.start.toLocaleString()} to ${gene.end.toLocaleString()} bp, ${strandWords(gene.strand)}`;

    return (
      <g
        role="button"
        tabIndex={tabIndex}
        aria-label={label}
        aria-current={isSelected ? 'true' : undefined}
        ref={(el) => registerRef(gene.locus_tag, el)}
        onClick={(e) => {
          e.stopPropagation();
          onSelect(gene);
        }}
        onKeyDown={(e) => {
          onKeyGene(gene, e.currentTarget);
          if (e.key === 'Enter' || e.key === ' ') {
            e.preventDefault();
            e.stopPropagation();
            onSelect(gene);
          } else if (GENE_KEYS.includes(e.key)) {
            e.preventDefault();
            e.stopPropagation();
            onNavigate(gene, e.key);
          }
        }}
        onMouseEnter={() => onHover(gene)}
        onMouseLeave={() => onHover(null)}
        onFocus={(e) => onFocusGene(gene, e.currentTarget)}
        onBlur={() => onBlurGene(gene)}
        className="cursor-pointer svg-own-focus-ring"
      >
        {/* The selected gene's outline is a neutral pair (T174): slate-900 on the white canvas (17.9:1), white on the
            dark one (19.9:1 on #06090e). It was a slate-900 hex attribute, which has no `dark:` pair and read 1.12:1
            on the dark canvas, so only the 50 % cyan glow told the selected gene from its neighbours. A class
            beats the `stroke` attribute, which keeps the role border and the hover colour for the other genes, and
            the figure's export reads the computed light-theme stroke (utils/exportUtils `withLightTheme`), so the
            outline survives in the file as the slate-900 one. T181: its width is in CSS px (`vectorEffect`; in drawing units
            it was 0.9 px wide at 390 px, and at a device pixel ratio of 1 the selected gene could not be told from its
            neighbours) and it is painted UNDER the opaque fill (`paintOrder="stroke"`), so what shows is a band of half the
            stroke width outside the arrow and the arrow keeps all of its height (8 px at 390 px, where a stroke centred on
            the edge left about 4 px of role colour). The focus ring is not in this group: a ring inside it was painted over by
            every gene drawn after it, so it is a layer after the last arrow (`GeneFocusRing`, T186), outside that band. */}
        <path
          d={pathData}
          fill={roleCol.bg}
          stroke={isHovered ? '#38bdf8' : roleCol.border}
          strokeWidth={isSelected ? SELECTED_GENE_STROKE_PX : 1}
          vectorEffect={isSelected ? 'non-scaling-stroke' : undefined}
          paintOrder={isSelected ? 'stroke' : undefined}
          className={`transition-all duration-150 hover:brightness-110${isSelected ? ' stroke-slate-900 dark:stroke-white' : ''}`}
          filter={isSelected || isHovered ? 'drop-shadow(0 0 6px rgba(6,182,212,0.5))' : 'none'}
        />
      </g>
    );
  }
);
GeneArrow.displayName = 'GeneArrow';

interface GeneFocusRingProps {
  gene: GeneFeature;
  bpToX: (bp: number) => number;
  trackY: number;
  isSelected: boolean;
  /** CSS px per drawing unit of the figure (`useSvgPxPerUnit`): where the ring of a selected gene goes, outside its outline. */
  pxPerUnit: number;
}

/**
 * The keyboard focus ring of the gene that has it (T186), drawn in a layer after every arrow. Inside the gene's own `<g>` it was
 * painted over by each gene that comes later in `bgc.genes`: a neighbour that abuts the focused gene took the side of the ring it
 * touches (WCAG 2.2 SC 2.4.7), and the ring of the selected gene, which reaches 12.25 px (T181, T200), lost more. The scatter's ring went to
 * a layer of its own in T173 for the same reason. The path is computed from the gene at every render, so the ring follows the arrow
 * through a pan or a zoom.
 */
const GeneFocusRing: React.FC<GeneFocusRingProps> = ({ gene, bpToX, trackY, isSelected, pxPerUnit }) => {
  const { path: pathData, points } = geneArrowAt(gene, bpToX, trackY);
  // The ring of a focused SELECTED gene is the arrow pushed outwards, not the arrow's own edge, where the selected outline
  // is (T181): the offset is in CSS px (the outline's width is), so it is divided by the figure's scale.
  const ringPath = isSelected ? outsetPolygonPath(points, ringOffsetPx(SELECTED_GENE_STROKE_PX) / pxPerUnit) : pathData;
  return <SvgFocusRing visible d={ringPath} />;
};

interface RulerTrackProps {
  /** The ticks and where their labels go (utils/trackLayout `layoutRuler`): no label overlaps another or leaves the canvas. */
  layout: RulerLayout;
  rulerY: number;
  canvasWidth: number;
  /** The track's text (svgTextMetrics at TRACK_TEXT_PX): the size of a tick label in drawing units. */
  metrics: SvgTextMetrics;
}

const RulerTrack: React.FC<RulerTrackProps> = React.memo(
  ({ layout, rulerY, canvasWidth, metrics }) => (
    <g>
      <line
        x1={0}
        y1={rulerY}
        x2={canvasWidth}
        y2={rulerY}
        className="stroke-slate-300 dark:stroke-slate-700"
        strokeWidth={1.5}
      />
      {layout.ticks.map((t) => (
        <g key={t.pos}>
          <line
            x1={t.x}
            y1={rulerY - 5}
            x2={t.x}
            y2={rulerY + 5}
            className="stroke-slate-400 dark:stroke-slate-600"
            strokeWidth={1}
          />
          {t.box && (
            <text
              x={t.box.centre}
              y={rulerY - 9}
              textAnchor="middle"
              fontSize={metrics.fontSize}
              className="fill-slate-600 dark:fill-slate-400 font-mono"
            >
              {t.label}
            </text>
          )}
        </g>
      ))}
    </g>
  )
);
RulerTrack.displayName = 'RulerTrack';

interface ToolEvidenceTrackProps {
  uniqueTools: string[];
  toolPredictions: ToolEvidence[];
  bpToX: (bp: number) => number;
  trackStartY: number;
  /** The vertical layout of a row (T208): its pitch, where its bars and its name's baseline are. */
  rowLayout: ToolRowLayout;
  barHeight: number;
  canvasWidth: number;
  /** The tool names stand above their rows (a narrow canvas, T208): the data area is the whole canvas and the anchor-only words are kept off nothing. */
  stacked: boolean;
  /** The track's text (svgTextMetrics at TRACK_TEXT_PX): the size of a name, of a class text and of the anchor-only words, and the advance the placement assumes for them. */
  metrics: SvgTextMetrics;
  /** Left edge of the data area, right of the longest tool name (T169): a bar is cut here, never drawn under a name. */
  dataMinX: number;
  /** Id of the clip path (declared in the canvas's own `<defs>`, where the export copies it from) that cuts the marks to the data area. */
  clipId: string;
}

const ANCHOR_LABEL = 'anchor gene only';
// The advance of the track's monospace face is `metrics.charWidth` (svgTextMetrics: 0.6 em, 8 units at scale 1: measured in the
// render, ANCHOR_LABEL is 127.97 px wide).
// A tool's name is drawn at this x; the labels of its row stay this far from the end of the name.
const TOOL_NAME_X = 14;
const TOOL_NAME_CLEARANCE = 12;
// Free space between the end of the longest tool name and the first bar (T169).
const TOOL_NAME_BAR_GAP = 8;

// What a tool's span is, drawn as what it is (T125). A span the tool, or cassis.pl, computed is a
// filled bar. A `not_computed` span is the anchor gene alone: a hollow dashed marker with a diamond
// on the gene and the words "anchor gene only", never a bar a reader could take for cluster
// borders. Every mark has a text alternative that says which it is, with the method label or the
// anchor-only sentence, and the tool's own score under the caption of that tool (utils/toolScores).
// The words sit at a marker's right or, when another mark of the row is in the way, at its left; a
// marker with room on neither side is drawn without them (T158, utils/trackLabels): its text
// alternative and the legend line still say what it is, and the label never covers another mark.
// The tool names own the left of the track (T169, utils/trackLayout), or, on a narrow canvas, stand above their rows (T208): the marks are cut at the data
// area's edge, right of the longest name, so a name is never drawn under a bar (the default view leaves
// room for it, so nothing is cut there), and the class text of a bar is centred on the part of the bar
// in the data area and left out when it does not fit there, so it never leaves the bar or the canvas.
const ToolEvidenceTrack: React.FC<ToolEvidenceTrackProps> = React.memo(
  ({ uniqueTools, toolPredictions, bpToX, trackStartY, rowLayout, barHeight, canvasWidth, stacked, metrics, dataMinX, clipId }) => {
    const dataArea = { minX: dataMinX, maxX: canvasWidth };
    const anchorLabelWidth = ANCHOR_LABEL.length * metrics.charWidth;
    return (
      <g>
        {uniqueTools.map((toolName, tIdx) => {
          const rowTop = trackStartY + tIdx * rowLayout.rowHeight;
          const ty = rowTop + rowLayout.barTop;
          const toolColor = TOOL_COLORS[toolName] || '#06b6d4';
          // The bar is drawn at 0.85 over the page: white in light mode, dark-950 in dark mode. One ink per theme.
          const toolInkLight = readableTextColor(toolColor, { alpha: 0.85, surfaces: ['#ffffff'] });
          const toolInkDark = readableTextColor(toolColor, { alpha: 0.85, surfaces: ['#06090e'] });
          const preds = toolPredictions.filter(
            (t) => formatToolDisplayName(t.tool_name) === toolName
          );
          // Every mark of the row as drawn, and the part of it that is in the data area.
          const rowMarks = preds.map((p) => {
            const anchorOnly = boundaryProvenance(p).kind === 'not_computed';
            const x1 = bpToX(p.start);
            const x2 = x1 + Math.max(anchorOnly ? 10 : 4, bpToX(p.end) - x1);
            return { x1, x2, anchorOnly, visible: visibleSpan({ x1, x2 }, dataArea) };
          });
          // Where each anchor-only label goes without covering a mark that is in view (a mark cut away is no obstacle).
          const inView = rowMarks.flatMap((mark, i) => (mark.visible ? [{ i, ...mark.visible, labelled: mark.anchorOnly }] : []));
          const placed = placeAnchorLabels(inView, {
            width: anchorLabelWidth,
            minX: anchorLabelsMinX(stacked, toolName, { nameX: TOOL_NAME_X, charWidth: metrics.charWidth, gap: TOOL_NAME_BAR_GAP }, TOOL_NAME_CLEARANCE, CANVAS_TEXT_MARGIN),
            maxX: canvasWidth,
          });
          const anchorLabels = new Map(inView.map((mark, k) => [mark.i, placed[k]]));

          return (
            <g key={toolName}>
              <text
                x={TOOL_NAME_X}
                y={rowTop + rowLayout.nameBaseline}
                fontSize={metrics.fontSize}
                className="fill-slate-700 dark:fill-slate-300 font-mono font-semibold"
              >
                {toolName}
              </text>
              {preds.map((p, pIdx) => {
                const provenance = boundaryProvenance(p);
                const anchorOnly = provenance.kind === 'not_computed';
                const px1 = rowMarks[pIdx].x1;
                const pw = rowMarks[pIdx].x2 - px1;
                const score = toolScoreView(p.tool_name, p.score);
                const description = [
                  `${toolName} ${p.original_id}`,
                  p.raw_class ? `class ${p.raw_class}` : null,
                  classKeptAsEvidence(p),
                  `${p.start.toLocaleString()} to ${p.end.toLocaleString()} bp`,
                  boundarySentence(provenance, toolName),
                  anchorOnly && provenance.note ? provenance.note : null,
                  score.recorded ? `${score.label}: ${score.value}` : null,
                ]
                  .filter((part): part is string => part !== null)
                  .join('; ');

                if (anchorOnly) {
                  const cx = px1 + pw / 2;
                  const cy = ty + barHeight / 2;
                  const labelBox = anchorLabels.get(pIdx) ?? null;
                  return (
                    <g key={pIdx} role="img" aria-label={description}>
                      <title>{description}</title>
                      <g clipPath={`url(#${clipId})`}>
                        <rect
                          x={px1}
                          y={ty}
                          width={pw}
                          height={barHeight}
                          rx={3}
                          fill={toolColor}
                          fillOpacity={0.3}
                          strokeWidth={1.5}
                          strokeDasharray="4 3"
                          className="stroke-slate-700 dark:stroke-slate-300"
                        />
                        <path
                          d={`M ${cx} ${cy - 5} L ${cx + 5} ${cy} L ${cx} ${cy + 5} L ${cx - 5} ${cy} Z`}
                          className="fill-slate-700 dark:fill-slate-300"
                        />
                      </g>
                      {labelBox && (
                        <text
                          x={labelBox.side === 'right' ? labelBox.x1 : labelBox.x2}
                          y={cy + 4}
                          textAnchor={labelBox.side === 'right' ? 'start' : 'end'}
                          fontSize={metrics.fontSize}
                          className="fill-slate-700 dark:fill-slate-300 font-mono pointer-events-none"
                        >
                          {ANCHOR_LABEL}
                        </text>
                      )}
                    </g>
                  );
                }

                // The class text: centred on the part of the bar in the data area, and only where it fits there.
                const classBox =
                  pw > 60 && p.raw_class
                    ? placeBarText({ x1: px1, x2: px1 + pw }, p.raw_class.length * metrics.charWidth, dataArea)
                    : null;

                return (
                  <g key={pIdx} role="img" aria-label={description}>
                    <title>{description}</title>
                    <g clipPath={`url(#${clipId})`}>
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
                    </g>
                    {classBox && (
                      <text
                        x={classBox.centre}
                        y={ty + barHeight / 2 + 4}
                        textAnchor="middle"
                        fontSize={metrics.fontSize}
                        className={`font-mono font-semibold pointer-events-none ${INK_FILL_CLASS[toolInkLight]} ${DARK_INK_FILL_CLASS[toolInkDark]}`}
                      >
                        {p.raw_class}
                      </text>
                    )}
                  </g>
                );
              })}
            </g>
          );
        })}
      </g>
    );
  }
);
ToolEvidenceTrack.displayName = 'ToolEvidenceTrack';

interface CaptainTrackProps {
  /** The words the dataset speaks of a starfish YR call in (T634): `captain` on a Starship sequence, `candidate captain` on a genome. */
  words: CaptainWords;
  scaffold: string;
  contigCaptains: StarfishCaptain[];
  nearest: CaptainProximity | null;
  /** The lines of the message that stands where the markers would be (`captainMessage`, wrapped to the canvas), and of its second sentence; none when markers are drawn. */
  messageLines: string[];
  detailLines: string[];
  bpToX: (bp: number) => number;
  viewStart: number;
  viewEnd: number;
  trackY: number;
  canvasWidth: number;
  /** The track's text (svgTextMetrics at TRACK_TEXT_PX): the size of every text of the row and the advance the label placement assumes. */
  metrics: SvgTextMetrics;
  /** Id of the clip path (in the canvas's own `<defs>`) that cuts the markers to the canvas (T178). */
  clipId: string;
}

interface CaptainMessageInput {
  words: CaptainWords;
  runState: StarfishRunState;
  scaffold: string;
  contigCaptains: StarfishCaptain[];
  /** How many of the contig's captains the view holds. */
  inView: number;
  nearest: CaptainProximity | null;
  /** The report's `metadata.captain_max_distance_bp`, or null for a report that records none (T193). */
  thresholdBp: number | null;
}

/**
 * What Track 2 says in place of markers: the run state when no captain was computed, that the contig has none, the nearest captain's
 * place and orientation when the view holds none (T193), or that none lies within the threshold. `null` when markers are drawn. The
 * words are the same at every width; the Track wraps them to its canvas (T197), and counts the lines for the rows under them.
 */
function captainMessage({ words, runState, scaffold, contigCaptains, inView, nearest, thresholdBp }: CaptainMessageInput): { message: string | null; detail: string | null } {
  // The nearest captain's orientation against the BGC's first gene (T193): said in its marker's label and tooltip, and in the
  // message of a view that holds no captain, where Track 2 would otherwise have nothing to say about it.
  const orientation = nearest ? captainOrientation(nearest) : null;
  if (runState !== 'captains') return { message: starfishRunStateText(runState, words), detail: null };
  if (contigCaptains.length === 0) return { message: `No ${words.singular} on contig ${scaffold}.`, detail: null };
  if (inView === 0 && nearest && orientation) {
    return {
      message: `Nearest ${words.singular}: ${nearest.gene_id} (${nearest.captain_family ?? NO_FAMILY_HIT}), ${formatBpCount(nearest.distance_bp)}, BGC ${CAPTAIN_SIDE_SHORT[nearest.bgc_side]}`,
      detail: `${orientation.chipText} · ${captainBadge(nearest)}`,
    };
  }
  if (inView === 0) return { message: captainNoneWithin(thresholdBp, contigCaptains.length, scaffold, words).text, detail: null };
  return { message: null, detail: null };
}

/** What Track 1 and Track 3 say when the cluster has no gene record or no tool prediction (T431): the track is never a title over nothing. */
const NO_GENE_RECORDS_TEXT = 'No gene records for this BGC';
const NO_TOOL_PREDICTIONS_TEXT = 'No tool prediction is recorded for this cluster';

// Track 2: starfish captains (candidate captains on a whole genome, T634) on this BGC's contig (T78). A captain is a gene, so it
// is drawn like one; starfish gives no element extent in a single-genome run. A marker the view cuts is cut at the
// canvas's edge by the clip path, and its label stays inside the canvas and clear of the labels of the markers next to it (T178,
// T184, utils/trackLayout `placeCaptainLabels`).
const CaptainTrack: React.FC<CaptainTrackProps> = React.memo(
  ({ words, scaffold, contigCaptains, nearest, messageLines, detailLines, bpToX, viewStart, viewEnd, trackY, canvasWidth, metrics, clipId }) => {
    const inView = contigCaptains.filter((c) => c.end >= viewStart && c.start <= viewEnd);
    const lower = contigCaptains.filter((c) => c.end < viewStart).length;
    const higher = contigCaptains.filter((c) => c.start > viewEnd).length;
    const markerHeight = 14;

    // The nearest captain's orientation against the BGC's first gene (T193): said in its marker's label and tooltip.
    const orientation = nearest ? captainOrientation(nearest) : null;

    // The marker of each captain in view as drawn (cut at the canvas's edge by the clip path), and the label that names it.
    const drawn = inView.map((captain) => {
      const x1 = Math.max(-20, bpToX(captain.start));
      const x2 = Math.min(canvasWidth + 20, bpToX(captain.end));
      const w = Math.max(10, x2 - x1);
      const family = captain.captain_family ?? NO_FAMILY_HIT;
      // Only the nearest captain of this BGC has an orientation to say; its label carries the chip's words after its name.
      const isNearest = nearest !== null && nearest.gene_id === captain.gene_id;
      const suffix = isNearest && orientation ? captainMarkerSuffix(orientation) : null;
      const labelText = suffix ? `${captain.gene_id} (${family}) · ${suffix}` : `${captain.gene_id} (${family})`;
      return { captain, x1, w, family, labelText, isNearest };
    });
    // Each label is centred under its marker, as it always was, moved inwards at the canvas's edge, and held to one end of its marker
    // or left out when the centred one would cover a neighbour's (T184, utils/trackLayout `placeCaptainLabels`): the labels of close
    // markers never overlap. A marker left without one still says the same words in its tooltip and accessible name.
    const labelBoxes = placeCaptainLabels(
      drawn.map((d) => ({ x1: d.x1, x2: d.x1 + d.w, width: d.labelText.length * metrics.charWidth })),
      { canvasWidth, margin: CANVAS_TEXT_MARGIN, edgeKeep: CAPTAIN_LABEL_EDGE_KEEP }
    );

    // The counts of the captains out of view at either end (`◀ 30`, `12 ▶`) are drawn at the canvas's edge on the markers' row, unless a
    // marker is there (a captain cut by the edge, or one near it on a narrow canvas), then on the labels' row, unless a label is: never over
    // either, nor over the first two lines of Track 2's message, which stand on those two rows (T197, T746, utils/trackLayout `placeEdgeCounters`). The words are
    // the same, and so is the place where nothing is in the way.
    const lowerText = `◀ ${lower}`;
    const higherText = `${higher} ▶`;
    const counterBoxes = placeEdgeCounters(
      [
        { side: 'left', width: lower > 0 ? lowerText.length * metrics.charWidth : 0 },
        { side: 'right', width: higher > 0 ? higherText.length * metrics.charWidth : 0 },
      ],
      drawn.map((d) => ({ x1: Math.max(0, d.x1), x2: Math.min(canvasWidth, d.x1 + d.w) })),
      labelBoxes.flatMap((box) => (box ? [{ x1: box.x1, x2: box.x2 }] : [])),
      { canvasWidth, margin: COUNTER_MARGIN, clearance: COUNTER_CLEARANCE },
      // the message's first two lines are on the two rows a count can take (T746): a count the first reaches takes the second row, and is left out when both are in its way
      messageRowSpans([...messageLines, ...detailLines], canvasWidth, metrics.charWidth)
    );
    const counterY = (row: 'marker' | 'label') => trackY + (row === 'marker' ? 4 : 21);

    return (
      <g>
        {drawn.map(({ captain, x1, w, family, labelText, isNearest }, i) => {
          const head = Math.min(8, w * 0.35);
          const y = trackY - markerHeight / 2;
          const path =
            captain.strand === 1
              ? `M ${x1} ${y} L ${x1 + w - head} ${y} L ${x1 + w} ${trackY} L ${x1 + w - head} ${y + markerHeight} L ${x1} ${y + markerHeight} Z`
              : `M ${x1 + w} ${y} L ${x1 + head} ${y} L ${x1} ${trackY} L ${x1 + head} ${y + markerHeight} L ${x1 + w} ${y + markerHeight} Z`;
          const labelBox = labelBoxes[i];
          const base = `${captainLabel(words)}: ${captain.gene_id} · ${family} · ${captain.contig}:${captain.start.toLocaleString()}–${captain.end.toLocaleString()} (${captain.strand === 1 ? '+' : '−'}) · sketch neighbourhood ${captain.neighbourhood_id}`;
          const description =
            isNearest && nearest
              ? `${base} · Nearest ${words.singular} of this BGC, ${formatBpCount(nearest.distance_bp)}. ${CAPTAIN_SIDE_SENTENCE[nearest.bgc_side]}. ${orientationDetail(nearest)}. ${captainBadge(nearest)}`
              : base;
          // The captain oriented like the BGC's first gene is drawn apart (T193): an outline in CSS px at any figure scale, a class
          // pair (dark slate on the light canvas, white on the dark one: never a hex attribute, T174), painted under the opaque
          // fill so the marker keeps its height (T181). The legend and the label's words say the same: the outline is never the
          // only cue.
          const isOriented = isNearest && orientation?.highlighted === true;
          return (
            <g key={captain.gene_id} role="img" aria-label={description}>
              <g clipPath={`url(#${clipId})`}>
                <path
                  d={path}
                  className={isOriented ? 'fill-purple-600 dark:fill-purple-400 stroke-slate-900 dark:stroke-white' : 'fill-purple-600 dark:fill-purple-400'}
                  stroke={isOriented ? undefined : 'none'}
                  strokeWidth={isOriented ? ORIENTED_MARKER_STROKE_PX : undefined}
                  vectorEffect={isOriented ? 'non-scaling-stroke' : undefined}
                  paintOrder={isOriented ? 'stroke' : undefined}
                  strokeLinejoin={isOriented ? 'round' : undefined}
                  data-captain-orientation={isNearest && orientation ? orientation.state : undefined}
                >
                  <title>{description}</title>
                </path>
              </g>
              {labelBox && (
                <text
                  x={labelBox.centre}
                  y={trackY + 21}
                  textAnchor="middle"
                  fontSize={metrics.fontSize}
                  className="fill-purple-700 dark:fill-purple-300 font-mono font-semibold pointer-events-none"
                >
                  {labelText}
                </text>
              )}
            </g>
          );
        })}

        {/* The message, a line to a <text>, centred, `TRACK_LINE` apart from the first line at `trackY + 4` (the two lines it always had
            were 17 apart); the rows under Track 2 move down for every line past the two its band holds (utils/trackLayout `trackRows`). */}
        {[...messageLines, ...detailLines].map((line, k) => (
          <text
            key={`message-${k}`}
            x={canvasWidth / 2}
            y={trackY + 4 + k * TRACK_LINE}
            textAnchor="middle"
            fontSize={metrics.fontSize}
            className="fill-slate-600 dark:fill-slate-400"
          >
            {line}
          </text>
        ))}

        {lower > 0 && counterBoxes[0] && (
          <text
            x={counterBoxes[0].x1}
            y={counterY(counterBoxes[0].row)}
            fontSize={metrics.fontSize}
            className="fill-purple-700 dark:fill-purple-300 font-mono font-semibold"
          >
            ◀ {lower}
            <title>{`${lower} ${words.singular}(s) at lower coordinates on ${scaffold}`}</title>
          </text>
        )}
        {higher > 0 && counterBoxes[1] && (
          <text
            x={counterBoxes[1].x2}
            y={counterY(counterBoxes[1].row)}
            textAnchor="end"
            fontSize={metrics.fontSize}
            className="fill-purple-700 dark:fill-purple-300 font-mono font-semibold"
          >
            {higher} ▶
            <title>{`${higher} ${words.singular}(s) at higher coordinates on ${scaffold}`}</title>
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

/**
 * Everything the canvas draws that depends on its width, the scale it is drawn at and the view it shows (T202): the live figure's own (the
 * card's width, its measured scale, the viewport the page holds) or the reference one the export draws (`TRACK_REFERENCE_WIDTH` units at
 * `REFERENCE_PX_PER_UNIT`, the view of `referenceView`). The texts and where they go, the rows that stack them, the map from bp to x.
 */
interface TrackFrame {
  canvasWidth: number;
  pxPerUnit: number;
  textMetrics: SvgTextMetrics;
  tagMetrics: SvgTextMetrics;
  /** The view drawn. */
  view: GenomeView;
  bpToX: (bp: number) => number;
  /** Left edge of Track 3's data area, right of the longest tool name (0 when the names stand above their rows). */
  toolDataMinX: number;
  /** The tool names stand above their rows (T208). */
  stackedNames: boolean;
  /** The layout of a row of Track 3: its pitch, the top of its bars and the baseline of its name. */
  toolRows: ToolRowLayout;
  titleLines: readonly [string[], string[], string[]];
  /** Whether Track 2 (starfish's candidate captains) is drawn: only when starfish gave captains (T431); the tool-evidence track is then Track 3, else Track 2. */
  captainTrack: boolean;
  messageLines: string[];
  detailLines: string[];
  rulerY: number;
  consensusTrackY: number;
  captainTrackY: number;
  toolTrackStartY: number;
  totalSvgHeight: number;
  tagArea: Area;
  rulerLayout: RulerLayout;
}

/** The suffix of the clip path ids of the reference instance: fixed, so the file is the same each time (the live ones come from `useId`). */
const REFERENCE_CLIP_SUFFIX = 'export';

/** A reference instance registers no gene ref: the live arrows' refs are the keyboard's. */
const ignoreGeneRef = () => undefined;

export const GenomicTrackCanvas: React.FC<GenomicTrackCanvasProps> = ({
  bgc,
  selectedGene,
  onSelectGene,
  onPrevBgc,
  onNextBgc,
  onShowStrip,
  focusOnMount = false,
}) => {
  const { report } = useBgcData();
  const containerRef = useRef<HTMLDivElement>(null);
  // Opened by the person's own click (T798): the focus is the card's, where the track's keys act (T206), not <body>.
  useEffect(() => {
    if (focusOnMount) containerRef.current?.focus({ preventScroll: true });
  }, [focusOnMount]);
  const canvasBoxRef = useRef<HTMLDivElement>(null);
  const svgRef = useRef<SVGSVGElement>(null);
  const rafIdRef = useRef<number | null>(null);
  // The export draws a second instance of the canvas at the reference frame (T202, utils/exportFrame), off screen, for one synchronous task.
  const reference = useReferenceFrame();
  // The canvas is as wide as its card, up to 980 units (T197): the SVG is `width="100%"`, so its box is the card's width, and the viewBox
  // is that width rounded down, so the drawing fills the box and its height (a px attribute, equal to the viewBox's) is what limits it:
  // the scale is exactly 1, one unit is one CSS px at every width, and a text keeps its size. It was always 980 units, drawn at 0.32 at 390 px.
  const svgBoxWidth = useElementWidth(svgRef);
  const canvasWidth = canvasWidthFor(svgBoxWidth);
  // CSS px per drawing unit of the canvas (T181), measured again whenever the viewBox changes (a ResizeObserver sees the box, not the viewBox).
  // 1 at every width (above); it sizes the texts and the focus ring of the selected gene all the same, so neither depends on that being so.
  const pxPerUnit = useSvgPxPerUnit(svgRef, [canvasWidth]);
  // The sizes of the track's texts in drawing units (utils/svgText): the 13.33 px face of the ruler, names, labels and titles, and the
  // 12.33 px face of a locus tag. Each is that many CSS px at the measured scale; `charWidth` is the advance the placement assumes.
  const textMetrics = useMemo(() => svgTextMetrics(pxPerUnit, TRACK_TEXT_PX), [pxPerUnit]);
  const tagMetrics = useMemo(() => svgTextMetrics(pxPerUnit), [pxPerUnit]);

  // Buffer around BGC coordinates
  const clusterStart = bgc.max_start;
  const clusterEnd = bgc.max_end;
  const clusterSpan = Math.max(1, clusterEnd - clusterStart);
  const bufferBp = Math.max(2000, Math.round(clusterSpan * 0.1));

  // The tools of Track 3, one row each (T169: their names decide how much room the left of the track keeps).
  const uniqueTools = useMemo(
    () => evidenceToolNames(bgc),
    [bgc.tool_predictions]
  );
  // The consensus label counts the tools that detected the BGC; Track 3 keeps a row for every tool with evidence, annotators included (T461).
  const detectorCount = detectorToolNames(bgc).length;
  // Track 3's data area starts right of the longest tool name (or at the canvas's left edge when the names stand above their rows, T208). The
  // default view's left buffer is at least that wide, so the bars of a cluster that begin at its start are not cut there, and every track keeps one mapping.
  // The default view at a canvas `width` units wide whose monospace text is `text` (the live canvas, or the reference one, T202): Track 3's
  // data area starts right of the longest tool name, and the left buffer is at least that wide.
  const defaultViewAt = (width: number, text: SvgTextMetrics) => {
    // T208: on a narrow canvas the names stand above their rows, so there is no gutter and the view keeps the buffer it always had.
    const gutter = toolGutter(uniqueTools, { nameX: TOOL_NAME_X, charWidth: text.charWidth, gap: TOOL_NAME_BAR_GAP }, width);
    const leftBufferBpValue = leftBufferBp(clusterSpan, bufferBp, gutter.dataStart, width);
    return { toolDataMinX: gutter.dataStart, stackedNames: gutter.stacked, start: Math.max(0, clusterStart - leftBufferBpValue), end: clusterEnd + bufferBp };
  };
  const clipSuffix = useId().replace(/[^A-Za-z0-9_-]/g, '');

  const defaultView = defaultViewAt(canvasWidth, textMetrics);
  const totalStart = defaultView.start;
  const totalEnd = defaultView.end;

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
  // The gene whose keyboard focus ring is drawn (T186): set by a keyboard focus only, cleared by the blur. The ring is a layer of its
  // own after every arrow (`GeneFocusRing`), so a neighbour drawn later cannot cover it.
  const [focusRingTag, setFocusRingTag] = useState<string | null>(null);
  const [mousePos, setMousePos] = useState<{ x: number; y: number }>({ x: 0, y: 0 });
  // T281, T371: what the genes are coloured by. The role shown (the first mode, so the one the track starts in: BGC Annotate's where it
  // has a summary of the gene, else the BGC Mining tools', utils/geneColour), and, beside a BGC Annotate summary, the BGC Mining tools'
  // role alone; a mode chosen on one BGC that the next does not offer falls back to the first it does.
  const [chosenColourMode, setColourMode] = useState<GeneColourMode | null>(null);
  const modes = useMemo(() => colourModes(bgc), [bgc]);
  const colourMode: GeneColourMode = chosenColourMode && modes.includes(chosenColourMode) ? chosenColourMode : modes[0];
  const colours = useMemo(() => new Map(bgc.genes.map((gene) => [gene.locus_tag, geneColour(gene, bgc, colourMode)])), [bgc, colourMode]);
  const colourOf = (gene: GeneFeature): GeneColour => colours.get(gene.locus_tag) ?? geneColour(gene, bgc, colourMode);
  // T509: the product the popover prints, with where it comes from (BGC Annotate's, else the input file's label)
  const hoveredProduct = hoveredGene ? geneProduct(hoveredGene) : null;
  const hoveredIdentity = hoveredGene ? geneIdentity(hoveredGene) : null;
  // T782: a gene's name (the input's, or the symbol of a characterized gene of the same species) is a gene symbol and is written in italics; a locus tag is not
  const hoveredNamed = hoveredGene ? geneSymbol(hoveredGene) !== null : false;

  // Keyboard access to the gene arrows (T125): a roving tabindex (the selected gene, else the first,
  // is the one tab stop) and Left / Right / Home / End along the cluster in coordinate order.
  const geneOrder = useMemo(
    () => [...bgc.genes].sort((a, b) => a.start - b.start || a.end - b.end),
    [bgc.genes]
  );
  const geneRefs = useRef<Map<string, SVGGElement>>(new Map());
  const registerGeneRef = useCallback((locusTag: string, element: SVGGElement | null) => {
    if (element) geneRefs.current.set(locusTag, element);
    else geneRefs.current.delete(locusTag);
  }, []);
  const tabStopTag =
    selectedGene && geneOrder.some((g) => g.locus_tag === selectedGene.locus_tag)
      ? selectedGene.locus_tag
      : geneOrder[0]?.locus_tag;
  const handleGeneNavigate = useCallback(
    (gene: GeneFeature, key: string) => {
      const index = geneOrder.findIndex((g) => g.locus_tag === gene.locus_tag);
      if (index < 0) return;
      const target =
        key === 'ArrowRight' ? index + 1 : key === 'ArrowLeft' ? index - 1 : key === 'Home' ? 0 : geneOrder.length - 1;
      const next = geneOrder[Math.max(0, Math.min(geneOrder.length - 1, target))];
      geneRefs.current.get(next.locus_tag)?.focus();
    },
    [geneOrder]
  );
  // A focused gene shows the popover a hovered one shows, placed under the gene instead of the pointer.
  const placePopover = useCallback((element: SVGGElement, centreClientX?: number) => {
    const box = canvasBoxRef.current?.getBoundingClientRect();
    // The popover goes under the ARROW, the `<g>`'s one path. Until T186 the `<g>` also held the focus ring, hidden but with a box, bigger
    // for the selected gene (T181: the popover of a selected, focused gene sat 5.75 px lower and 0.65 px to the left of where it always
    // was); the ring is a layer of its own now, and the arrow is still what the popover is placed from.
    const rect = (element.querySelector('path') ?? element).getBoundingClientRect();
    if (box) setMousePos({ x: (centreClientX ?? rect.left + rect.width / 2) - box.left, y: rect.bottom - box.top });
  }, []);
  // A gene that takes the keyboard focus outside the view (Tab into the track, Left / Right / Home / End along it) is brought
  // into it before anything else (T184): the clip path of Tracks 1 and 2 draws nothing outside the canvas, so a focus left on
  // such a gene would be on something that is not drawn. The view is panned by the least that puts the gene REVEAL_MARGIN_PX
  // inside the nearer edge (utils/trackLayout `revealGene`; the zoom does not change), and the popover is placed in a layout
  // effect after that move: under the gene's new place in the canvas (an arrow's `d` has a 150 ms CSS transition, so its
  // rectangle still reads the old place at that moment), at the arrow's own height. A mouse focus (`:focus-visible` does not
  // match) and a hover never move the view: that is the pointer's own drag.
  const viewportRef = useRef(viewport);
  viewportRef.current = viewport;
  // What the focus handler needs of the selection and the scale, read at the moment of the focus (the callback stays stable).
  const selectionRef = useRef({ locusTag: selectedGene?.locus_tag, pxPerUnit });
  selectionRef.current = { locusTag: selectedGene?.locus_tag, pxPerUnit };
  const popoverAfterPanRef = useRef<{ element: SVGGElement; gene: GeneFeature } | null>(null);
  // The room a gene keeps inside the view's ends, in canvas px: REVEAL_MARGIN_PX and REVEAL_REACH_PX, grown to what the gene's ring
  // reaches at the figure's scale: the SELECTED gene's is pushed out of its outline (`ringReachPx`, the arrow's tip mitred), any other
  // gene's sits on its arrow's edge (`FOCUS_RING_HALF_WIDTH_PX`, T200). The one place those numbers are read: the focus handler below
  // (T184) and the zoom keys (T185) both bring a gene into the view with it.
  const revealRoomFor = useCallback((gene: GeneFeature): RevealRoom => {
    const ringPx =
      gene.locus_tag === selectionRef.current.locusTag ? ringReachPx(SELECTED_GENE_STROKE_PX, ARROW_TIP_MITRE) : FOCUS_RING_HALF_WIDTH_PX;
    const ringUnits = ringPx / selectionRef.current.pxPerUnit;
    return { marginPx: Math.max(REVEAL_MARGIN_PX, ringUnits + 1), reachPx: Math.max(REVEAL_REACH_PX, ringUnits) };
  }, []);
  const handleGeneFocus = useCallback(
    (gene: GeneFeature, element: SVGGElement) => {
      setHoveredGene(gene);
      setFocusRingTag(element.matches(':focus-visible') ? gene.locus_tag : null);
      const view = viewportRef.current;
      const next = element.matches(':focus-visible') ? revealGeneInCanvas(view, gene, canvasWidth, revealRoomFor(gene)) : null;
      if (next) {
        popoverAfterPanRef.current = { element, gene };
        setViewport(next);
      } else {
        placePopover(element);
      }
    },
    [canvasWidth, placePopover, revealRoomFor]
  );
  // The hover and the ring of a gene that lost the focus go with it. The ring is cleared only when it is that gene's: the blur of one
  // gene and the focus of the next are two events, and a late blur must not take the ring the next gene has just been given.
  const handleGeneBlur = useCallback((gene: GeneFeature) => {
    setHoveredGene(null);
    setFocusRingTag((tag) => (tag === gene.locus_tag ? null : tag));
  }, []);
  // A key on a focused gene: a gene focused with the mouse has no ring, and Chrome turns `:focus-visible` on at the first key pressed
  // on it (at the keydown itself), so the ring appears then, as the CSS ring did before it moved to its layer (T186).
  const handleGeneKey = useCallback((gene: GeneFeature, element: SVGGElement) => {
    if (element.matches(':focus-visible')) setFocusRingTag(gene.locus_tag);
  }, []);
  // The gene that holds the keyboard focus, when one does (T185): a gene arrow of this track that matches :focus-visible, which a
  // click on it does not (the same test as the focus handler's: a mouse never moves the view, and a gene it focused draws no ring).
  const keyboardFocusedGene = useCallback((): { element: SVGGElement; gene: GeneFeature } | null => {
    const active = document.activeElement;
    if (!(active instanceof SVGGElement) || !active.matches(':focus-visible')) return null;
    const gene = geneOrder.find((g) => geneRefs.current.get(g.locus_tag) === active);
    return gene ? { element: active, gene } : null;
  }, [geneOrder]);

  // The view returns to the default one when the BGC changes, and follows it when it changes under the same BGC (the canvas is as wide as
  // its card, T197: a window resized, or a phone turned, changes the default view, whose left buffer depends on the canvas's width) as
  // long as the person has not moved the view away from it: a zoomed or panned view keeps its bp range through a resize. A layout
  // effect, so no frame is drawn with a view that belongs to another width.
  const standardRef = useRef({ id: bgc.consolidated_id, start: standardStart, end: standardEnd });
  useLayoutEffect(() => {
    const previous = standardRef.current;
    standardRef.current = { id: bgc.consolidated_id, start: standardStart, end: standardEnd };
    setViewport((view) =>
      previous.id !== bgc.consolidated_id || (view.start === previous.start && view.end === previous.end)
        ? { start: standardStart, end: standardEnd }
        : view
    );
  }, [bgc.consolidated_id, standardStart, standardEnd]);
  // The gene that had the focus is not in the next BGC's track: a ring kept for it would be drawn on a gene that has no focus.
  useEffect(() => {
    setFocusRingTag(null);
  }, [bgc.consolidated_id]);

  const viewSpan = Math.max(1, viewport.end - viewport.start);

  // Memoized coordinate mapper
  const bpToX = useCallback(
    (bp: number) => {
      return bpToCanvasX(viewport, canvasWidth, bp);
    },
    [viewport.start, viewSpan, canvasWidth]
  );

  // The popover of a gene the keyboard focus just brought into the view (handleGeneFocus), or whose view a zoom key changed (handleZoom),
  // placed once the view has moved, when the popover is that gene's (it is another's while the pointer is over another arrow).
  useLayoutEffect(() => {
    const pending = popoverAfterPanRef.current;
    if (!pending) return;
    popoverAfterPanRef.current = null;
    if (hoveredGene?.locus_tag !== pending.gene.locus_tag) return;
    const toClient = svgRef.current?.getScreenCTM();
    const centre = (bpToX(pending.gene.start) + bpToX(pending.gene.end)) / 2;
    placePopover(pending.element, toClient ? toClient.a * centre + toClient.e : undefined);
  }, [viewport, bpToX, placePopover, hoveredGene]);

  // Zoom function centered on the midpoint of the view (utils/trackLayout `zoomView`). While a gene holds the keyboard focus the zoomed
  // view is panned by the least that keeps that gene in it (T185, `zoomKeepingGene`, with the room of `revealRoomFor`): the midpoint
  // zoom carries a gene that is off the midpoint toward an end, where the clip path draws nothing, and left the focus on an arrow
  // that is not drawn. The span, its limits and the zoom with no focused gene are the same, and the popover follows the gene to its
  // new place (the layout effect above). The zoom buttons share this function: a click on one takes the focus from a gene in Chrome,
  // and a browser that leaves the focus on the gene keeps it in view too.
  const handleZoom = useCallback(
    (factor: number) => {
      const limits: ZoomLimits = { minSpan: ZOOM_MIN_SPAN_BP, maxSpan: clusterSpan * 4 };
      const focused = keyboardFocusedGene();
      if (!focused) {
        setViewport(zoomView(viewport, factor, limits));
        return;
      }
      popoverAfterPanRef.current = focused;
      setViewport(zoomKeepingGene(viewport, factor, limits, focused.gene, canvasWidth, revealRoomFor(focused.gene)));
    },
    [viewport, clusterSpan, canvasWidth, keyboardFocusedGene, revealRoomFor]
  );

  const handleResetZoom = useCallback(() => {
    setViewport({ start: standardStart, end: standardEnd });
  }, [standardStart, standardEnd]);

  // Keyboard shortcuts of the track (T189, T206). WHICH key means what, and where, is decided by one pure function (utils/trackKeys
  // `trackKeyAction`): `+ = - _ 0` and Left / Right act only while the focus is inside this card (WCAG 2.2 SC 2.1.4: a character key
  // is active only while its component has the focus), never with nothing focused, never with Ctrl / Meta / Alt (the browser's own
  // zoom), never on a control outside the card or on a field that uses the key, and Space and Enter are no track keys (a focused
  // control owns them; Space also scrolls the page). The card takes the focus when it is clicked (`tabIndex={-1}` below), so a click or
  // a drag on the canvas, which is no focusable element, leaves the focus in the card and the keys answer from then on (without it
  // the nearest focusable ancestor is <main tabIndex={-1}>, the skip link's target, outside the card: the keys then did nothing after a
  // click). The listener is the one `window` listener of T189, which asks where the target is (`keyTargetOf`); no other component may
  // add one. The handler never calls preventDefault().
  useEffect(() => {
    const handleKeyDown = (e: KeyboardEvent) => {
      const action = trackKeyAction({
        key: e.key,
        ctrlKey: e.ctrlKey,
        metaKey: e.metaKey,
        altKey: e.altKey,
        isComposing: e.isComposing,
        defaultPrevented: e.defaultPrevented,
        target: keyTargetOf(e.target, containerRef.current),
      });
      if (action === 'zoomIn') {
        handleZoom(0.75);
      } else if (action === 'zoomOut') {
        handleZoom(1.33);
      } else if (action === 'reset') {
        handleResetZoom();
      } else if (action === 'prev') {
        onPrevBgc?.();
      } else if (action === 'next') {
        onNextBgc?.();
      }
    };

    window.addEventListener('keydown', handleKeyDown);
    return () => window.removeEventListener('keydown', handleKeyDown);
  }, [handleZoom, handleResetZoom, onPrevBgc, onNextBgc]);

  // The mouse position the hover popover is placed from. A mouse event of its own, not a pointer event: the browser's compatibility mouse events
  // after a tap on a gene (a finger) place the popover too.
  const handleMouseMove = (e: React.MouseEvent) => {
    const canvasRect = canvasBoxRef.current?.getBoundingClientRect();
    if (canvasRect) {
      setMousePos({
        x: e.clientX - canvasRect.left,
        y: e.clientY - canvasRect.top,
      });
    }
  };

  // Drag pan with Pointer Events (T209: the mouse, a finger and a pen), requestAnimationFrame-throttled. Which pointer holds the drag and when it ends is
  // utils/trackPointer `trackPointerAction`; where the view goes is utils/trackLayout `panView` (one canvas px for one px dragged, T197). The box's
  // `touch-action` (pan-y pinch-zoom) leaves a vertical drag and the page's pinch-zoom to the browser, so only a horizontal finger drag arrives here;
  // the pointer is NOT captured by hand: a touch pointer is captured by the element it landed on, and capturing the box would send the `click` of a tap on
  // a gene arrow to the box, so a tap would no longer select the gene.
  const activePointerRef = useRef<number | null>(null);
  const endDrag = () => {
    activePointerRef.current = null;
    setIsDragging(false);
    if (rafIdRef.current !== null) {
      cancelAnimationFrame(rafIdRef.current);
      rafIdRef.current = null;
    }
  };
  const pointerAction = (phase: 'down' | 'move' | 'up' | 'cancel' | 'leave', e: React.PointerEvent) =>
    trackPointerAction({ phase, pointerType: e.pointerType, pointerId: e.pointerId, activeId: activePointerRef.current });

  const handlePointerDown = (e: React.PointerEvent) => {
    const action = pointerAction('down', e);
    if (action === 'start') {
      activePointerRef.current = e.pointerId;
      setIsDragging(true);
      setDragStartX(e.clientX);
      setDragStartView({ start: viewport.start, end: viewport.end });
    } else if (action === 'end') {
      endDrag();
    }
  };

  const handlePointerMove = (e: React.PointerEvent) => {
    if (pointerAction('move', e) !== 'pan') return;

    if (rafIdRef.current !== null) {
      cancelAnimationFrame(rafIdRef.current);
    }

    const clientX = e.clientX;
    rafIdRef.current = requestAnimationFrame(() => {
      setViewport(panView(dragStartView, clientX - dragStartX, canvasWidth));
    });
  };

  const handlePointerEnd = (phase: 'up' | 'cancel' | 'leave') => (e: React.PointerEvent) => {
    if (pointerAction(phase, e) === 'end') endDrag();
  };

  // Anchor-only evidence (T125): drawn as markers, and named in the legend only when present.
  const hasAnchorOnlyEvidence = useMemo(
    () => evidenceBasis(bgc.tool_predictions).anchorOnlyTools.length > 0,
    [bgc.tool_predictions]
  );

  const toolBarHeight = 16;
  const toolRowHeight = 24;

  // The words of the figure that are longer than a line of a narrow canvas are wrapped to it (T197), a line to a <text>, and the rows
  // under them move down for each extra line (utils/trackLayout `trackRows`), so nothing is drawn over a text and none is shrunk. The three
  // titles are bold capitals in a proportional face: their width is an estimate (TITLE_CHAR_EM), a little wide. With one line each and a
  // message of at most two lines (every canvas above ~520 units) the rows are the ones the figure always had.
  const captainRunState = starfishRunState(report);
  const starfishWords = captainWords(report);
  const nearestCaptain = bgc.mobilome?.nearest_captain ?? null;
  const contigCaptains = useMemo(() => captainsOnContig(report, bgc.scaffold), [report, bgc.scaffold]);

  // The same layout runs for the live canvas (its width, its measured scale, the page's view) and, in `referenceFrame`, for the reference instance
  // the export draws (T202); the parameters shadow the live values the statements below read, so they are the statements the figure always had.
  const frameAt = (
    canvasWidth: number,
    pxPerUnit: number,
    textMetrics: SvgTextMetrics,
    tagMetrics: SvgTextMetrics,
    viewport: GenomeView,
    bpToX: (bp: number) => number
  ): TrackFrame => {
    const isZoomedIn = clusterSpan / Math.max(1, viewport.end - viewport.start) >= 2.0;
    // Track 2 is starfish's, and is drawn only when starfish gave candidate captains (T431, decision 52): with none, or with no starfish in
    // the run, it would be a title and a sentence, and the Mobilome tab and the Dashboard say it. The tool-evidence track is then the second.
    const captainTrack = captainRunState === 'captains';
    const titleLines = (() => {
      const titleChar = TITLE_CHAR_EM * textMetrics.fontSize;
      const room = canvasWidth - TITLE_X - TITLE_MARGIN;
      return [
        wrapLines('Track 1: Consolidated Consensus Architecture', room, titleChar),
        captainTrack ? wrapLines(`Track 2: ${captainLabel(starfishWords)}`, room, titleChar) : [],
        wrapLines(`Track ${captainTrack ? 3 : 2}: Individual Tool Evidence (${uniqueTools.length} tool${uniqueTools.length === 1 ? '' : 's'})`, room, titleChar),
      ] as const;
    })();
    const captainWords = captainTrack ? captainMessage({
      words: starfishWords,
      runState: captainRunState,
      scaffold: bgc.scaffold,
      contigCaptains,
      inView: contigCaptains.filter((c) => c.end >= viewport.start && c.start <= viewport.end).length,
      nearest: nearestCaptain,
      thresholdBp: captainThresholdBp(report.metadata),
    }) : { message: null, detail: null };
    const messageRoom = canvasWidth - 2 * MESSAGE_MARGIN;
    const messageLines = captainWords.message ? wrapLines(captainWords.message, messageRoom, textMetrics.charWidth) : [];
    const detailLines = captainWords.message && captainWords.detail ? wrapLines(captainWords.detail, messageRoom, textMetrics.charWidth) : [];
    const defaultAtWidth = defaultViewAt(canvasWidth, textMetrics);
    const toolRows = toolRowLayout(defaultAtWidth.stackedNames, toolRowHeight, toolBarHeight);
    const { rulerY, consensusTrackY, captainTrackY, toolTrackStartY, totalHeight: totalSvgHeight } = trackRows(
      {
        titleLines: [titleLines[0].length, titleLines[1].length, titleLines[2].length],
        messageLines: messageLines.length + detailLines.length,
        zoomedIn: isZoomedIn,
        toolRows: uniqueTools.length,
        captainTrack,
      },
      toolRows.rowHeight
    );

    // Where a locus tag may be drawn: inside the canvas, with its margin (T178)
    const tagArea = { minX: CANVAS_TEXT_MARGIN, maxX: canvasWidth - CANVAS_TEXT_MARGIN };

    // Ruler ticks: the labels never overlap, repeat or leave the canvas (T178)
    const rulerLayout = layoutRuler(viewport.start, viewport.end, canvasWidth, {
      charWidth: textMetrics.charWidth,
      gap: RULER_LABEL_GAP,
      margin: CANVAS_TEXT_MARGIN,
      targetTicks: RULER_TARGET_TICKS,
    });
    return {
      canvasWidth,
      pxPerUnit,
      textMetrics,
      tagMetrics,
      view: viewport,
      bpToX,
      toolDataMinX: defaultAtWidth.toolDataMinX,
      stackedNames: defaultAtWidth.stackedNames,
      toolRows,
      titleLines,
      captainTrack,
      messageLines,
      detailLines,
      rulerY,
      consensusTrackY,
      captainTrackY,
      toolTrackStartY,
      totalSvgHeight,
      tagArea,
      rulerLayout,
    };
  };
  const frame = useMemo(
    () => frameAt(canvasWidth, pxPerUnit, textMetrics, tagMetrics, viewport, bpToX),
    [canvasWidth, pxPerUnit, textMetrics, tagMetrics, viewport, bpToX, bgc, report, uniqueTools, contigCaptains, nearestCaptain, captainRunState]
  );
  // The gene whose ring is drawn after the arrows (T186): found at every render, so the ring follows its arrow through a pan or a zoom.
  const ringGene = focusRingTag ? bgc.genes.find((gene) => gene.locus_tag === focusRingTag) : undefined;
  // The reference instance (T202), from the same state: the view the export draws is the page's view when the person moved it, and the default view
  // of the reference canvas when it is the default one (`referenceView`). It is worked out at every render, because the legend of the export is
  // written for it too (below): the page's own default view follows its card, so a captain in the reference view can be out of the page's.
  const referenceText = svgTextMetrics(REFERENCE_PX_PER_UNIT, TRACK_TEXT_PX);
  const referenceStandard = defaultViewAt(TRACK_REFERENCE_WIDTH, referenceText);
  const exportedView = referenceView(viewport, { start: standardStart, end: standardEnd }, { start: referenceStandard.start, end: referenceStandard.end });
  // Built only while the export holds the instance.
  const referenceFrame = (): TrackFrame =>
    frameAt(TRACK_REFERENCE_WIDTH, REFERENCE_PX_PER_UNIT, referenceText, svgTextMetrics(REFERENCE_PX_PER_UNIT), exportedView, (bp) =>
      bpToCanvasX(exportedView, TRACK_REFERENCE_WIDTH, bp)
    );

  const nearestOrientation = nearestCaptain ? captainOrientation(nearestCaptain) : null;
  // The tool-evidence track is the third when starfish's Track 2 is drawn and the second when it is not (T431).
  const toolTrackNumber = captainRunState === 'captains' ? 3 : 2;
  // The export's legend names the captain marker when the figure it draws shows one: the exported view, not the page's (T202).
  const captainsInView = contigCaptains.some((c) => c.end >= exportedView.start && c.start <= exportedView.end);

  const currentBoxWidth = canvasBoxRef.current?.clientWidth || canvasWidth;
  const tooltipWidth = 330;
  const tooltipHeight = 190;
  const tooltipLeft = Math.max(12, Math.min(currentBoxWidth - tooltipWidth - 12, mousePos.x + 16));
  const tooltipTop = mousePos.y > 180 ? Math.max(10, mousePos.y - tooltipHeight - 10) : mousePos.y + 18;

  // The SVG of the canvas at one frame (T202): the live figure's in the page, the reference instance's in the host the export draws while
  // it reads it. The same JSX from the same state, so the file is the figure the page shows, laid out at the width and scale the file is
  // drawn at. The reference instance registers no gene ref (the live arrows' refs are the keyboard's), draws no focus ring (a keyboard state of
  // the page) and carries clip path ids of its own, fixed, so the file is the same each time.
  const renderCanvas = (frame: TrackFrame, mode: 'live' | 'reference') => {
    const live = mode === 'live';
    const {
      canvasWidth,
      pxPerUnit,
      textMetrics,
      tagMetrics,
      bpToX,
      toolDataMinX,
      stackedNames,
      toolRows,
      titleLines,
      captainTrack,
      messageLines,
      detailLines,
      rulerY,
      consensusTrackY,
      captainTrackY,
      toolTrackStartY,
      totalSvgHeight,
      tagArea,
      rulerLayout,
    } = frame;
    const viewport = frame.view;
    const idSuffix = live ? clipSuffix : REFERENCE_CLIP_SUFFIX;
    const toolClipId = `track3-data-area-${idSuffix}`;
    // Tracks 1 and 2 are cut at the canvas's edge, so a view that is zoomed in or panned never draws a gene arrow, a captain
    // marker or the island's box outside it (T178).
    const canvasClipId = `track12-canvas-${idSuffix}`;
    const toolArea = dataAreaRect(canvasWidth, toolDataMinX);
    return (
      <svg
        ref={live ? svgRef : reference.svgRef}
        width={live ? '100%' : canvasWidth}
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

        {/* The data area of Track 3: right of the longest tool name, left of the canvas edge (T169), and the canvas itself, for the
            marks of Tracks 1 and 2 (T178). Both in the canvas's own defs, which the export copies once. */}
        <defs>
          <clipPath id={toolClipId}>
            <rect
              x={toolArea.x}
              y={toolTrackStartY}
              width={toolArea.width}
              height={uniqueTools.length * toolRows.rowHeight}
            />
          </clipPath>
          <clipPath id={canvasClipId}>
            <rect x={0} y={0} width={canvasWidth} height={totalSvgHeight} />
          </clipPath>
        </defs>

        {/* Genomic Ruler Track */}
        <RulerTrack layout={rulerLayout} rulerY={rulerY} canvasWidth={canvasWidth} metrics={textMetrics} />

        {/* Track 1 Label: Consolidated consensus CDS Arrows. The title's last line is TRACK1_TITLE_OFFSET above the track's line; a
            title wrapped to a narrow canvas grows upwards from it (T197). */}
        {titleLines[0].map((line, k) => (
          <text
            key={`title1-${k}`}
            x={TITLE_X}
            y={consensusTrackY - TRACK1_TITLE_OFFSET - (titleLines[0].length - 1 - k) * TRACK_LINE}
            fontSize={textMetrics.fontSize}
            className="fill-slate-700 dark:fill-slate-300 font-bold uppercase tracking-wider"
          >
            {line}
          </text>
        ))}
        <line
          x1={10}
          y1={consensusTrackY}
          x2={canvasWidth - 10}
          y2={consensusTrackY}
          className="stroke-slate-200 dark:stroke-slate-800"
          strokeWidth={1}
          strokeDasharray="3 3"
        />

        {/* CASSIS Refined Boundary Bracket: the box starts below the Track 1 title, the caption sits under it (T169) */}
        {bgc.cassis_boundaries && (
          <g>
            {(() => {
              const cx1 = bpToX(bgc.cassis_boundaries[0]);
              const cx2 = bpToX(bgc.cassis_boundaries[1]);
              const island = islandGeometry(consensusTrackY, ISLAND_METRICS);
              // Which prediction the box is, in the record's words (T418): the helper reads the list, the canvas only prints the name.
              const islandName = cassisIslandName(bgc);
              // The caption in full, or in a shorter wording when the full one does not fit the canvas (T197: a card of a phone's width).
              const islandSize = formatBp(bgc.cassis_boundaries[1] - bgc.cassis_boundaries[0]);
              const captionBox = placeFirstCaption(
                { x1: cx1, x2: cx2 },
                [`CASSIS Co-regulated Island [${islandSize}]`, `CASSIS island [${islandSize}]`].map((text) => ({
                  text,
                  width: text.length * textMetrics.charWidth,
                })),
                canvasWidth,
                ISLAND_CAPTION_MARGIN
              );
              return (
                <>
                  <g clipPath={`url(#${canvasClipId})`}>
                    <rect
                      x={cx1}
                      y={island.boxY}
                      width={Math.max(4, cx2 - cx1)}
                      height={island.boxHeight}
                      fill="rgba(244, 63, 94, 0.08)"
                      stroke="#f43f5e"
                      strokeWidth={ISLAND_BOX_STROKE}
                      strokeDasharray="4 3"
                      rx={6}
                      role={islandName ? 'img' : undefined}
                      aria-label={islandName ?? undefined}
                    >
                      {islandName && <title>{islandName}</title>}
                    </rect>
                  </g>
                  {captionBox && (
                    <text
                      x={captionBox.centre}
                      y={island.captionY}
                      textAnchor="middle"
                      fontSize={textMetrics.fontSize}
                      className="fill-rose-700 dark:fill-rose-400 font-mono font-bold"
                    >
                      {captionBox.text}
                    </text>
                  )}
                </>
              );
            })()}
          </g>
        )}

        {/* A BGC with no gene record has nothing on Track 1 but its title: say so on the track (T431) */}
        {bgc.genes.length === 0 && (
          <text
            x={canvasWidth / 2}
            y={consensusTrackY + 4}
            textAnchor="middle"
            fontSize={textMetrics.fontSize}
            className="fill-slate-600 dark:fill-slate-400"
          >
            {NO_GENE_RECORDS_TEXT}
          </text>
        )}

        {/* Track 1: Consolidated Gene Features (CDS Arrows), cut at the canvas's edge (T178) */}
        <g clipPath={`url(#${canvasClipId})`}>
          {bgc.genes.map((gene) => (
            <GeneArrow
              key={gene.locus_tag}
              gene={gene}
              bpToX={bpToX}
              trackY={consensusTrackY}
              isSelected={selectedGene?.locus_tag === gene.locus_tag}
              isHovered={hoveredGene?.locus_tag === gene.locus_tag}
              roleCol={colourOf(gene)}
              tabIndex={gene.locus_tag === tabStopTag ? 0 : -1}
              onSelect={onSelectGene}
              onHover={setHoveredGene}
              onFocusGene={handleGeneFocus}
              onBlurGene={handleGeneBlur}
              onKeyGene={handleGeneKey}
              onNavigate={handleGeneNavigate}
              registerRef={live ? registerGeneRef : ignoreGeneRef}
            />
          ))}
          {/* The keyboard focus ring of a gene, after the last arrow so no neighbour covers it, and inside the canvas's clip group
              like the arrows (T186). */}
          {live && ringGene && (
            <GeneFocusRing
              gene={ringGene}
              bpToX={bpToX}
              trackY={consensusTrackY}
              isSelected={selectedGene?.locus_tag === ringGene.locus_tag}
              pxPerUnit={pxPerUnit}
            />
          )}
        </g>

        {/* Track 1 Locus Tag Labels - Guaranteed Always in the Front (Occulted for Unknown genes), fitted inside respective genes */}
        <g className="pointer-events-none select-none">
          {bgc.genes.map((gene) => {
            const role = colourOf(gene);
            if (role.hideTag) return null;

            const gx1 = bpToX(gene.start);
            const gx2 = bpToX(gene.end);
            const xLeft = Math.min(gx1, gx2);
            const xRight = Math.max(gx1, gx2);
            const arrowHeight = GENE_ARROW_HEIGHT;
            const shape = geneArrowShape(xLeft, xRight, 0, arrowHeight, gene.strand);
            const isSel = selectedGene?.locus_tag === gene.locus_tag;
            const isHov = hoveredGene?.locus_tag === gene.locus_tag;
            const cy = consensusTrackY + 4;

            // The tag is laid out in the part of the arrow's body that is in the canvas (utils/trackLayout
            // `placeLocusTag`): an arrow cut by the edge keeps its tag inside what is drawn of it, and an arrow
            // wholly out of view has none. An arrow wholly in view gets the tag it always got. An arrow whose body in view is
            // narrower than TAG_MIN_ROOM has none either, a selected, hovered or focused one too (T207: its squeezed tag lay
            // over its neighbours): that gene keeps its outline and ring, its popover (hover and focus), its accessible name
            // and, once selected, the gene panel's heading with its locus tag, and zooming in gives its body the room.
            const naturalTextWidth = gene.locus_tag.length * (tagMetrics.fontSize * LOCUS_TAG_CHAR_RATIO);
            const tag = placeLocusTag(tagBodyOf(shape, xLeft, xRight), naturalTextWidth, tagArea, isSel || isHov);
            if (!tag) return null;

            return (
              <text
                key={`lbl_${gene.locus_tag}`}
                x={tag.centre}
                y={cy}
                textAnchor="middle"
                dominantBaseline="central"
                fontSize={tagMetrics.fontSize}
                fontWeight={isSel || isHov ? '800' : '700'}
                fontFamily="'JetBrains Mono', Menlo, monospace"
                fill={role.text}
                className={role.text === INK_LIGHT ? 'drop-shadow-[0_1px_2px_rgba(0,0,0,0.9)]' : undefined}
                textLength={tag.squeezed ? tag.width : undefined}
                lengthAdjust="spacingAndGlyphs"
              >
                {gene.locus_tag}
              </text>
            );
          })}
        </g>

        {/* Track 2: starfish candidate captains on this contig (no element extent, T78) */}
        {captainTrack && (
        <>
        {titleLines[1].map((line, k) => (
          <text
            key={`title2-${k}`}
            x={TITLE_X}
            y={captainTrackY - 14 - (titleLines[1].length - 1 - k) * TRACK_LINE}
            fontSize={textMetrics.fontSize}
            className="fill-purple-700 dark:fill-purple-300 font-bold uppercase tracking-wider"
          >
            {line}
          </text>
        ))}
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
          words={starfishWords}
          scaffold={bgc.scaffold}
          contigCaptains={contigCaptains}
          nearest={nearestCaptain}
          messageLines={messageLines}
          detailLines={detailLines}
          bpToX={bpToX}
          viewStart={viewport.start}
          viewEnd={viewport.end}
          trackY={captainTrackY}
          canvasWidth={canvasWidth}
          metrics={textMetrics}
          clipId={canvasClipId}
        />
        </>
        )}

        {/* Track 3: Tool Prediction Interval Range Bars */}
        {titleLines[2].map((line, k) => (
          <text
            key={`title3-${k}`}
            x={TITLE_X}
            y={toolTrackStartY - 14 - (titleLines[2].length - 1 - k) * TRACK_LINE}
            fontSize={textMetrics.fontSize}
            className="fill-cyan-700 dark:fill-cyan-400 font-bold uppercase tracking-wider"
          >
            {line}
          </text>
        ))}
        <line
          x1={10}
          y1={toolTrackStartY}
          x2={canvasWidth - 10}
          y2={toolTrackStartY}
          className="stroke-slate-200 dark:stroke-slate-800"
          strokeWidth={1}
          strokeDasharray="3 3"
        />

        {uniqueTools.length === 0 && (
          <text
            x={canvasWidth / 2}
            y={toolTrackStartY + 4}
            textAnchor="middle"
            fontSize={textMetrics.fontSize}
            className="fill-slate-600 dark:fill-slate-400"
          >
            {NO_TOOL_PREDICTIONS_TEXT}
          </text>
        )}

        <ToolEvidenceTrack
          uniqueTools={uniqueTools}
          toolPredictions={bgc.tool_predictions || []}
          bpToX={bpToX}
          trackStartY={toolTrackStartY}
          rowLayout={toolRows}
          barHeight={toolBarHeight}
          canvasWidth={canvasWidth}
          stacked={stackedNames}
          metrics={textMetrics}
          dataMinX={toolDataMinX}
          clipId={toolClipId}
        />
      </svg>
    );
  };

  return (
    <div
      ref={containerRef}
      tabIndex={-1}
      className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white/90 dark:bg-dark-900 shadow-sm dark:shadow-xl backdrop-blur-sm p-5 transition-all duration-500 select-none focus:outline-none"
    >
      {/* Top Header / View Controls. The cluster's id, class, span and gene count are the page's heading (T798), said once above the strip; the card holds the way back to the strip and the controls. */}
      <div className="flex flex-wrap items-center justify-between gap-4 mb-4 pb-3 border-b border-slate-100 dark:border-slate-800/80">
        <div>
          {onShowStrip && (
            <TrackToggle expanded onToggle={onShowStrip} testId="show-strip">
              {SHOW_STRIP_WORDS}
            </TrackToggle>
          )}
        </div>

        {/* Action Buttons: Zoom, Reset, Export */}
        <div className="flex items-center gap-2">
          <div className="flex items-center rounded-lg border border-slate-300 dark:border-slate-700/80 bg-slate-50 dark:bg-dark-800 p-0.5">
            <button
              type="button"
              onClick={() => handleZoom(0.75)}
              className="p-1.5 hover:bg-white dark:hover:bg-dark-700 text-slate-600 dark:text-slate-300 rounded-md transition-colors cursor-pointer focus:outline-none focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400"
              title="Zoom In (+)"
              aria-label="Zoom in genomic track"
            >
              <ZoomIn className="w-4 h-4" />
            </button>
            <button
              type="button"
              onClick={() => handleZoom(1.33)}
              className="p-1.5 hover:bg-white dark:hover:bg-dark-700 text-slate-600 dark:text-slate-300 rounded-md transition-colors cursor-pointer focus:outline-none focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400"
              title="Zoom Out (-)"
              aria-label="Zoom out genomic track"
            >
              <ZoomOut className="w-4 h-4" />
            </button>
            <button
              type="button"
              onClick={handleResetZoom}
              className="p-1.5 hover:bg-white dark:hover:bg-dark-700 text-slate-600 dark:text-slate-300 rounded-md transition-colors cursor-pointer focus:outline-none focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400"
              title="Reset Zoom (0)"
              aria-label="Reset zoom on genomic track"
            >
              <RotateCcw className="w-4 h-4" />
            </button>
          </div>

          <ExportButton
            targetRef={svgRef}
            referenceFrame={reference.control}
            filename={`${bgc.consolidated_id}_multitrack`}
            size="sm"
            title={`Consolidated BGC Architecture: ${bgc.consolidated_id} (${bgc.consensus_class})`}
            subtitle={`Scaffold: ${bgc.scaffold} (${bgc.max_start.toLocaleString()} – ${bgc.max_end.toLocaleString()} bp, ${formatBp(
              clusterSpan
            )}) • ${wholeSequenceSubtitle(bgc) ?? `Consensus: ${tierSubtitle(bgc)} (${detectorCount} Tools)`}`}
            metadata="FunSuite-BGC-Map Multi-Track"
            legend={[
              ...(colourMode === 'role'
                ? roleLegend(bgc.genes, bgc).map((entry) => ({ ...entry, label: `${COLOUR_MODE_WORDS.role}: ${entry.label}` }))
                : [
                    { label: 'Core Biosynthetic', color: '#6366f1' },
                    { label: 'Additional / Tailoring', color: '#06b6d4' },
                    { label: 'Transport / Efflux', color: '#f59e0b' },
                    { label: 'Regulator / TF', color: '#10b981' },
                    { label: 'Resistance', color: '#ec4899' },
                    { label: 'Unknown', color: '#64748b' },
                  ]),
              ...(captainsInView ? [{ label: captainLabel(starfishWords), color: '#9333ea' }] : []),
              ...(hasAnchorOnlyEvidence ? [{ label: `Dashed Track ${toolTrackNumber} marker: ${ANCHOR_ONLY_TEXT}`, color: '#334155' }] : []),
            ]}
          />
        </div>
      </div>

      {/* Mini-Map Strip: a baseline with no gene on it is not drawn (T431) */}
      {bgc.genes.length > 0 && (
        <div className="mb-4">
          <MiniMap
            totalStart={totalStart}
            totalEnd={totalEnd}
            viewStart={viewport.start}
            viewEnd={viewport.end}
            genes={bgc.genes}
            fillOf={(gene) => colourOf(gene).bg}
            onSeek={(s, e) => {
              setViewport({ start: s, end: e });
            }}
            width={canvasWidth}
          />
        </div>
      )}

      {/* Main Interactive SVG Canvas */}
      <div
        ref={canvasBoxRef}
        className={`relative rounded-xl bg-slate-50 dark:bg-dark-950 border border-slate-200 dark:border-slate-800/80 cursor-grab touch-pan-y touch-pinch-zoom ${
          isDragging ? 'cursor-grabbing' : ''
        }`}
        onMouseMove={handleMouseMove}
        onPointerDown={handlePointerDown}
        onPointerMove={handlePointerMove}
        onPointerUp={handlePointerEnd('up')}
        onPointerCancel={handlePointerEnd('cancel')}
        onPointerLeave={handlePointerEnd('leave')}
      >
        {renderCanvas(frame, 'live')}

        {/* Rich Hover Popover - Positioned Smartly with Zero Clipping */}
        {hoveredGene && (
          <div
            className="absolute z-50 pointer-events-none bg-white/[0.98] dark:bg-dark-900/[0.98] border border-slate-200 dark:border-slate-700 rounded-xl p-3.5 shadow-2xl backdrop-blur-md max-w-sm text-xs text-slate-800 dark:text-slate-200"
            style={{
              left: tooltipLeft,
              top: tooltipTop,
            }}
          >
            <div className="flex items-center justify-between gap-2 border-b border-slate-200 dark:border-slate-800 pb-2 mb-2">
              <span className={`font-mono font-bold text-cyan-700 dark:text-cyan-300 text-sm${hoveredNamed ? ' italic' : ''}`}>
                {hoveredIdentity?.name}
              </span>
              <span
                className="px-2 py-0.5 rounded text-xs font-semibold shadow-sm"
                style={{
                  backgroundColor: colourOf(hoveredGene).bg,
                  color: colourOf(hoveredGene).text,
                }}
              >
                {colourOf(hoveredGene).label}
              </span>
            </div>

            <div className="space-y-1.5 font-sans text-xs">
              {hoveredIdentity?.locusTagBeside && (
                <div className="font-mono text-slate-700 dark:text-slate-300">
                  <span className="text-slate-500 dark:text-slate-400 font-sans font-medium">Locus tag: </span>
                  <span className="break-all">{hoveredIdentity.locusTagBeside}</span>
                </div>
              )}
              <div>
                <span className="text-slate-500 dark:text-slate-400 font-medium">Role from: </span>
                <span className="text-slate-800 dark:text-slate-200 font-medium">{colourOf(hoveredGene).sourceWords}</span>
              </div>
              <div>
                <span className="text-slate-500 dark:text-slate-400 font-medium">Product: </span>
                <span className="text-slate-800 dark:text-slate-200 font-medium">
                  {hoveredProduct?.name}
                </span>
                {hoveredProduct?.state === 'recorded' && (
                  <span className="block text-slate-600 dark:text-slate-400">{hoveredProduct.sourceShort}</span>
                )}
              </div>
              <div className="font-mono text-slate-700 dark:text-slate-300">
                <span className="text-slate-500 dark:text-slate-400 font-sans">Coordinates: </span>
                {hoveredGene.start.toLocaleString()} – {hoveredGene.end.toLocaleString()} bp ({strandPhrase(hoveredGene.strand)})
              </div>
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
          {/* T281, T371: what the gene colours say: the role shown, each legend entry naming its source; beside a BGC Annotate
              summary the BGC Mining tools' role alone can be chosen instead */}
          {modes.length > 1 ? (
            <div role="group" aria-label="Colour the genes by" className="flex flex-wrap items-center gap-1.5" data-testid="gene-colour-modes">
              <span className="text-slate-700 dark:text-slate-300 text-xs font-medium">Colour by:</span>
              {modes.map((mode) => {
                const isSelected = colourMode === mode;
                return (
                  <button
                    key={mode}
                    type="button"
                    aria-pressed={isSelected}
                    onClick={() => setColourMode(mode)}
                    className={`px-2 py-0.5 rounded-md border text-xs transition-colors cursor-pointer focus:outline-none focus-visible:ring-2 focus-visible:ring-cyan-700 dark:focus-visible:ring-cyan-400 ${
                      isSelected
                        ? 'bg-cyan-50 dark:bg-cyan-950/40 border-cyan-700 dark:border-cyan-500 text-cyan-800 dark:text-cyan-200 font-bold'
                        : 'bg-white dark:bg-dark-900 border-slate-300 dark:border-slate-700 text-slate-700 dark:text-slate-300 font-medium hover:bg-slate-50 dark:hover:bg-dark-800'
                    }`}
                  >
                    {COLOUR_MODE_WORDS[mode]}
                  </button>
                );
              })}
            </div>
          ) : (
            <span className="text-slate-700 dark:text-slate-300 text-xs font-medium" data-testid="gene-colour-modes">
              Coloured by the role the BGC Mining tools record
            </span>
          )}
          {colourMode === 'role'
            ? roleLegend(bgc.genes, bgc).map((entry) => (
                <div key={entry.label} className="flex items-center gap-1.5">
                  <span className="w-3.5 h-3.5 rounded-sm" style={{ backgroundColor: entry.color }} />
                  <span className="text-slate-700 dark:text-slate-300 text-xs font-medium">{entry.label}</span>
                </div>
              ))
            : Object.entries(ROLE_COLORS)
                .filter(([k]) => MINING_LEGEND_ROLES.includes(k))
                .map(([role, cfg]) => (
                  <div key={role} className="flex items-center gap-1.5">
                    <span className="w-3.5 h-3.5 rounded-sm" style={{ backgroundColor: cfg.bg }} />
                    <span className="text-slate-700 dark:text-slate-300 text-xs font-medium">{cfg.label}</span>
                  </div>
                ))}
          {captainRunState === 'captains' && (
            <div className="flex items-center gap-1.5">
              <span className="w-3.5 h-3.5 rounded-sm bg-purple-600 dark:bg-purple-400" />
              <span className="text-slate-700 dark:text-slate-300 text-xs font-medium">{starfishWords.Singular}</span>
            </div>
          )}
          {captainRunState === 'captains' && nearestOrientation?.highlighted && (
            <div className="flex items-center gap-1.5">
              <span
                className="w-3.5 h-3.5 rounded-sm bg-purple-600 dark:bg-purple-400 border-2 border-slate-900 dark:border-white"
                aria-hidden="true"
              />
              <span className="text-slate-700 dark:text-slate-300 text-xs font-medium">
                Outlined: the nearest captain, oriented like the BGC&apos;s first gene
              </span>
            </div>
          )}
          {uniqueTools.length > 0 && (
            <div className="flex items-center gap-1.5">
              <span className="w-6 h-3.5 rounded-sm bg-slate-500 dark:bg-slate-400" aria-hidden="true" />
              <span className="text-slate-700 dark:text-slate-300 text-xs font-medium">
                Track {toolTrackNumber} filled bar: the span the tool reported
              </span>
            </div>
          )}
          {hasAnchorOnlyEvidence && (
            <div className="flex items-center gap-1.5">
              <span
                className="w-6 h-3.5 rounded-sm border-2 border-dashed border-slate-700 dark:border-slate-300 bg-slate-300/60 dark:bg-slate-600/60"
                aria-hidden="true"
              />
              <span className="text-slate-700 dark:text-slate-300 text-xs font-medium">
                Track {toolTrackNumber} dashed marker: {ANCHOR_ONLY_TEXT}
              </span>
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
            0 Reset
          </span>
          <span className="px-2 py-0.5 rounded-md bg-slate-100 dark:bg-dark-950 border border-slate-300 dark:border-slate-800 text-slate-700 dark:text-slate-300">
            ← / → Prev / next BGC
          </span>
          <span className="px-2 py-0.5 rounded-md bg-slate-100 dark:bg-dark-950 border border-slate-300 dark:border-slate-800 text-slate-700 dark:text-slate-300">
            On a gene: ← / → move, Enter select
          </span>
          <span>Active only while the focus is in this track: click it or Tab in.</span>
        </div>
      </div>

      {/* The reference instance of the canvas, while the export reads it (T202): off screen, never in a frame */}
      <ReferenceHost active={reference.active}>{reference.active && renderCanvas(referenceFrame(), 'reference')}</ReferenceHost>
    </div>
  );
};
